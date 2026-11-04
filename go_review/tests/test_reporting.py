"""Reporting regressions, including parity with the offline browser module."""

import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_demo
import report
from report.charts import _games_data_js
from report.data import analysis_coverage
from report.pages import _game_recency_key
from report.trajectory import classify_trajectory
from report.trends import _improve_banner_html, improvement_metric


def game(losses, expected=None):
    return {"filename": "fixture.sgf", "date": "2026-09-01", "user_color": "B",
            "moves": [["B", "D4"]] * (expected if expected is not None else len(losses)),
            "all_user_moves": [{"points_lost": loss, "phase": "opening"} for loss in losses]}


def test_point_loss_comparison_is_move_weighted():
    earlier = [game([10]), game([0] * 9), game([0] * 10)]
    recent = [game([1] * 4), game([1] * 4), game([1] * 4)]
    result = improvement_metric(earlier + recent)
    assert result["earlier"] == 0.5
    assert result["recent"] == 1
    assert result["earlier_moves"] == 20
    assert result["recent_moves"] == 12
    assert result["verdict"] == "bad"


def test_sparse_and_zero_baseline_windows_have_no_comparison():
    assert improvement_metric([game([1])] * 5) is None
    assert improvement_metric([game([])] * 3 + [game([1])] * 3) is None
    assert improvement_metric([game([0])] * 3 + [game([1])] * 3) is None


def test_coverage_excludes_passes_and_keeps_unknown_denominators_separate():
    partial = game([2, 4], expected=4)
    partial["moves"].append(["B", "pass"])
    legacy = {"all_user_moves": [{"points_lost": 1}]}
    assert analysis_coverage([partial, legacy]) == {
        "analyzed": 2, "expected": 4, "unknown_games": 1, "unknown_moves": 1}


def test_sparse_coverage_is_visible_without_claiming_strength_change():
    games = [game([2])] * 3 + [game([1], expected=10)] * 3
    html = _improve_banner_html(games)
    assert "Lower measured loss" in html
    assert "3 evaluated moves recently and 3 earlier" in html
    assert "coverage is incomplete or unknown" in html
    assert "does not establish improvement or decline" in html


def test_unknown_game_result_is_not_classified_as_a_loss():
    assert classify_trajectory({"won": None, "user_color": "B", "timeline": [
        {"black_winrate": 0.7} for _ in range(10)]}) is None


def test_mixed_sources_use_actual_time_for_same_day_order():
    fox = {"date": "2026-08-05", "filename": "20260805_A_VS_B_1785920400030031220.sgf"}
    lizzie = {"date": "2026-08-05", "filename": "A_Vs_B_20260805230922.sgf"}
    assert _game_recency_key(fox) < _game_recency_key(lizzie)


def test_demo_can_be_rebuilt_and_loaded_without_private_data(tmp_path):
    page = build_demo.build_demo(tmp_path)
    games = report.load_games(str(tmp_path))
    assert len(games) == 8
    assert all(g["synthetic_demo"] for g in games)
    html = page.read_text()
    assert "Synthetic demo." in html
    assert "not KataGo analysis" in html
    assert "Analysis coverage:" in html
    assert "id='homeImprove'" in html
    assert "Lower measured loss" in html
    assert "__GAMES__" not in html and "__META__" not in html
    assert "<script src=" not in html
    for page_id in ("home", "trajectory", "practice", "summary", "games"):
        assert f"id='page-{page_id}'" in html
    c = analysis_coverage(games)
    assert c["analyzed"] < c["expected"]
    node = shutil.which("node")
    if node:
        scripts = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
        assert scripts
        subprocess.run([node, "-e", "const fs=require('fs'),vm=require('vm'); "
                        "JSON.parse(fs.readFileSync(0,'utf8')).forEach(s=>new vm.Script(s));"],
                       input=json.dumps(scripts), text=True, capture_output=True,
                       check=True, timeout=10)


def test_python_and_browser_metrics_and_coverage_agree():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is only needed for browser/Python parity checks")
    cases = [
        [game([2])] * 3 + [game([1], expected=5)] * 3,
        [game([1])] * 3 + [game([2])] * 3,
        [game([1.23456789, 0.05])] * 8,
        [game([])] * 6,
        [game([0])] * 3 + [game([1])] * 3,
        build_demo.demo_games(),
        [game([1])] * 5,
        [game([2])] * 3 + [{"all_user_moves": [{"points_lost": 1}]}] * 3,
    ]
    js_path = Path(__file__).resolve().parents[1] / "report/static/date_filter.js"
    runner = """
const fs=require('fs'), vm=require('vm');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const elements={homeImprove:{},homeCoverage:{}};
console.log(JSON.stringify(input.cases.map(g=>{
  const context={window:{},document:{getElementById:id=>elements[id]||null,addEventListener:()=>{}}};
  vm.runInNewContext(input.source.replace('__GAMES__',JSON.stringify(g)).replace('__META__','{}'),context);
  context.window.GR.renderHome();
  return {metric:context.window.GR.improvementMetric(g),coverage:context.window.GR.analysisCoverage(g),
          html:elements.homeImprove.innerHTML,coverageText:elements.homeCoverage.textContent};
})));
"""
    payload = {"source": js_path.read_text(),
               "cases": [json.loads(_games_data_js(gs)) for gs in cases]}
    proc = subprocess.run([node, "-e", runner], input=json.dumps(payload),
                          text=True, capture_output=True, check=True, timeout=10)
    results = json.loads(proc.stdout)
    for games, actual in zip(cases, results):
        expected = improvement_metric(games)
        assert actual["coverage"] == analysis_coverage(games)
        if expected is None:
            assert actual["metric"] is None
            assert "Comparison unavailable" in actual["html"]
        else:
            for key, value in expected.items():
                if isinstance(value, float):
                    assert math.isclose(actual["metric"][key], value, abs_tol=1e-9)
                else:
                    assert actual["metric"][key] == value
            assert "does not establish improvement or decline" in actual["html"]
        assert actual["coverageText"] == report.data.coverage_text(analysis_coverage(games))

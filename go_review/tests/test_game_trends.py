"""Corpus coverage, per-game denominators, chronology and chart regressions."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from webapp import game_trends
from webapp.shell import dashboard_page
from test_http import request


def save(base, folder, name, day, losses, **extra):
    directory = base / folder
    directory.mkdir(exist_ok=True)
    game = dict(filename=name, date=day, user_color="B", opponent="Opponent",
                all_user_moves=[dict(points_lost=loss, winrate_lost=0.25) for loss in losses])
    game.update(extra)
    (directory / (name + ".json")).write_text(json.dumps(game))


def test_all_rounds_including_5d_are_ordered_by_play_date_and_same_day_time(tmp_path):
    # Directory, upload and filename order must not decide play order.
    save(tmp_path, "yehu_4d_r7", "A_Vs_B_20261116212434.sgf", "2026-11-16", [2])
    save(tmp_path, "yehu_3d", "early.sgf", "2026-06-02", [1])
    save(tmp_path, "yehu_5d_r2", "A_Vs_B_20260805230922.sgf", "2026-08-05", [3])
    save(tmp_path, "yehu_4d", "20260805_A_VS_B_1785920400030031220.sgf", "2026-08-05", [4])
    save(tmp_path, "demo", "synthetic.sgf", "2026-01-01", [0])
    rows, skipped = game_trends.load_game_trends(tmp_path)
    assert skipped == 0
    assert [r["report"] for r in rows] == ["yehu_3d", "yehu_4d", "yehu_5d_r2", "yehu_4d_r7"]
    assert [r["number"] for r in rows] == [1, 2, 3, 4]


def test_metrics_use_each_games_evaluations_and_the_screenshots_points_threshold(tmp_path):
    save(tmp_path, "yehu_3d", "first.sgf", "2026-06-02", [0, 2, 6, 8, None])
    save(tmp_path, "yehu_3d", "missing.sgf", "2026-06-03", [])
    save(tmp_path, "yehu_3d", "clean.sgf", "2026-06-04", [0] * 8)
    rows, _ = game_trends.load_game_trends(tmp_path)
    assert rows[0]["n"] == 4
    assert rows[0]["apl"] == 4
    # All moves in this fixture lose 25% WR; the requested rate is >=6 points.
    assert rows[0]["blunder_rate"] == 50
    assert rows[1]["apl"] is None and rows[1]["blunder_rate"] is None
    with patch.object(game_trends, "load_game_trends", return_value=(rows, 0)):
        page = game_trends.game_trends_page(embed=True)
    assert "<strong>1.33</strong>" in page  # 16 / 12 moves, not mean of game averages.
    assert "<strong>16.7%</strong>" in page
    assert page.count('class="game-dot"') == 2
    assert "excluded from group averages, not counted as zeroes" in page
    group = game_trends.average_game_groups(rows)[0]
    assert group["apl"] == 2 and group["blunder_rate"] == 25


def test_ten_game_averages_keep_chronology_partial_group_and_outlier_gaps(tmp_path):
    for number in range(1, 24):
        losses = ([0] * 100 if number == 1 else [] if number == 2 else
                  [2] if number <= 10 else [6] if number <= 20 else [number - 19])
        save(tmp_path, "yehu_3d", f"game{number}.sgf", f"2026-06-{number:02}", losses)
    rows, skipped = game_trends.load_game_trends(tmp_path)
    groups = game_trends.average_game_groups(rows)
    assert [(g["first"], g["last"], g["games"]) for g in groups] == [(1, 10, 10), (11, 20, 10), (21, 23, 3)]
    # Each game has equal weight, regardless of its evaluated move count.
    assert groups[0]["apl"] == pytest.approx(16 / 9)
    assert groups[0]["apl_count"] == groups[0]["blunder_rate_count"] == 9
    assert groups[1]["apl"] is None and groups[1]["apl_count"] == 0
    assert groups[1]["blunder_rate"] == 100
    assert groups[2]["apl"] == 3 and groups[2]["apl_count"] == 3
    assert [g["day"] for g in groups] == ["2026-06-10", "2026-06-20", "2026-06-23"]
    chart = game_trends._chart(groups, "apl", "blue", "pts/move")
    assert re.findall(r'class="y-tick"[^>]*>(.*?)</text>', chart) == [f"{i / 2:g}" for i in range(11)]
    assert chart.count('class="game-dot"') == 2
    assert "<polyline" not in chart  # Do not connect across an empty group.
    assert 'data-game-start="21" data-game-end="23" data-count="3"' in chart
    assert "Games 21–23 · 3 games" in chart
    with patch.object(game_trends, "load_game_trends", return_value=(rows, skipped)):
        page = game_trends.game_trends_page(embed=True)
    assert page.count('class="game-dot"') == 5
    assert page.count("<tr><td>") == 23
    assert "10 games above 5 pts/move are excluded before averaging" in page


def test_duplicate_exports_use_most_complete_review_and_ignore_practice_state(tmp_path):
    moves = [["B", "D4"], ["W", "Q16"], ["B", "D16"]]
    save(tmp_path, "yehu_3d", "original.sgf", "2026-06-02", [2], moves=moves)
    save(tmp_path, "yehu_4d", "renamed.sgf", "2026-06-02", [2, 6], moves=moves)
    (tmp_path / "yehu_3d" / "practice_hidden.json").write_text('["original.sgf#3"]')
    (tmp_path / "yehu_3d" / "broken.sgf.json").write_text('{broken')
    rows, skipped = game_trends.load_game_trends(tmp_path)
    assert len(rows) == 1 and skipped == 1
    assert rows[0]["reports"] == ["yehu_3d", "yehu_4d"]
    assert rows[0]["n"] == 2 and rows[0]["apl"] == 4


@pytest.mark.parametrize("losses, expected_dots", [([], 0), ([0], 2), ([6], 1)])
def test_single_game_and_zero_metrics_render_safely(tmp_path, losses, expected_dots):
    save(tmp_path, "yehu_4d_r7", "latest.sgf", "2026-11-16", losses,
         opponent='</script><img src=x onerror="alert(1)">')
    rows, skipped = game_trends.load_game_trends(tmp_path)
    with patch.object(game_trends, "load_game_trends", return_value=(rows, skipped)):
        page = game_trends.game_trends_page()
    assert '<img src=x' not in page
    assert "nan" not in page.lower() and "inf," not in page.lower()
    assert page.count('class="game-dot"') == expected_dots
    assert 'viewBox="0 0 1100 460"' in page


def test_navigation_route_empty_state_and_browser_script():
    shell = dashboard_page()
    assert "btn-game-trends" in shell and "/game-trends?embed=1" in shell
    assert "btn-openings" not in shell and "Opening repertoire" not in shell
    with patch("webapp.handler.game_trends_page", return_value="all games") as render:
        assert request("GET", "/game-trends?embed=1", {}) == (200, "all games")
        render.assert_called_once_with(embed=True)
    with patch.object(game_trends, "load_game_trends", return_value=([], 0)):
        assert "No uploaded Fox reviews yet" in game_trends.game_trends_page()
    node = shutil.which("node")
    if node:
        scripts = re.findall(r"<script>(.*?)</script>", shell + game_trends.TOOLTIP_JS, re.DOTALL)
        subprocess.run([node, "-e", "const vm=require('vm'); "
                        "JSON.parse(require('fs').readFileSync(0,'utf8')).forEach(s=>new vm.Script(s))"],
                       input=json.dumps(scripts), text=True, capture_output=True, check=True, timeout=10)

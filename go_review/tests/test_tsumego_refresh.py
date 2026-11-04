"""Fetch scopes use the incremental crawler without making network requests."""

import json
import datetime
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from webapp import tsumego_page as page
from tsumego import crawl


@pytest.mark.parametrize("body, expected", [
    ({"limit": "all"}, None), ({}, 10), ({"limit": 5}, 5),
    ({"limit": "25"}, 25), ({"limit": 500}, 50), ({"limit": -1}, 1),
])
def test_refresh_passes_selected_scope_to_crawler(body, expected):
    crawler = Mock()
    client = SimpleNamespace(delay=6)
    with patch.object(page, "_import_tsumego", return_value=({"crawl": crawler}, None)), \
            patch.object(page, "reload_tsumego"), \
            patch("tsumego.api.Client", return_value=client):
        page.do_tsumego_refresh(None, body)
    crawler.crawl.assert_called_once_with(
        client, limit=expected, since=1767196800.0, until=1798732800.0, log=print)


def test_all_fetches_past_fifty_and_skips_cached_runs_on_resume(tmp_path):
    data, runs, diagrams = tmp_path, tmp_path / "runs", tmp_path / "diagrams"
    runs.mkdir()
    cached = {"guanid": 61, "number": 13, "t": crawl.MIN_RUN_TIMESTAMP + 61, "questions": []}
    (runs / "61.json").write_text(json.dumps(cached))
    client = Mock(delay=6)
    client.levels.return_value = []
    client.records.return_value = [
        {"guanid": i, "number": 13, "t": crawl.MIN_RUN_TIMESTAMP + i} for i in range(1, 62)]
    client.run_result.return_value = {"questioncount": 1}
    client.question.return_value = {"myan": {"st": 2, "result": 1}}
    with patch.multiple(crawl, DATA=str(data), RUNS=str(runs), DIAGRAMS=str(diagrams)):
        result = crawl.crawl(client, limit=None, log=lambda *args: None)
        assert len(result) == 61
        assert client.run_result.call_count == 60
        assert [call.args[1] for call in client.run_result.call_args_list] == list(range(60, 0, -1))
        assert json.loads((runs / "61.json").read_text()) == cached
        client.run_result.reset_mock()
        client.question.reset_mock()
        crawl.crawl(client, limit=None, log=lambda *args: None)
    client.run_result.assert_not_called()
    client.question.assert_not_called()


def test_menu_and_browser_payload_for_all_and_numeric_scopes():
    html = page._bar_html("cached", True)
    assert "value='all'>All 2026 runs (skip cached)</option>" in html
    assert "value='10' selected" in html
    assert "tzScope" not in page._bar_html("cached", True, can_refresh=False)
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is needed for toolbar interaction checks")
    # Simulate the toolbar, capturing requests without starting a real job.
    harness = r"""
const vm = require('vm'), assert = require('assert');
const script = JSON.parse(process.argv[1]);
(async function(){
  for (const [scope, expected, status] of [
    ['all', 'all', 'Fetching all uncached 2026 runs'],
    ['25', 25, 'Fetching 25 newest 2026 runs']]) {
    const elements = {tzRefresh: {}, tzStat: {}, tzScope: {value: scope},
      tzLog: {classList: {add() {}}, textContent: ''}};
    let sent;
    vm.runInNewContext(script, {
      document: {getElementById: id => elements[id]},
      fetch(url, options) {
        sent = {url, body: JSON.parse(options.body)};
        return Promise.resolve({ok: false, json: () => Promise.resolve({error: 'Busy'})});
      }
    });
    elements.tzRefresh.onclick();
    assert.deepStrictEqual(sent, {url: '/api/tsumego_refresh', body: {limit: expected}});
    assert(elements.tzStat.textContent.startsWith(status));
    await new Promise(resolve => setImmediate(resolve));
    assert.strictEqual(elements.tzRefresh.disabled, false);
    assert.strictEqual(elements.tzStat.textContent, 'Busy');
  }
})().catch(error => { console.error(error); process.exit(1); });
"""
    script = page.BAR_JS.split("<script>", 1)[1].split("</script>", 1)[0]
    subprocess.run([node, "-e", harness, json.dumps(script)], check=True,
                   capture_output=True, text=True)


@pytest.mark.parametrize("limit", [None, 50])
def test_year_filter_bounds_runs_and_crowd_data_before_count_limit(tmp_path, limit):
    since = datetime.datetime(2026, 1, 1, tzinfo=page.REFRESH_TIMEZONE).timestamp()
    until = datetime.datetime(2027, 1, 1, tzinfo=page.REFRESH_TIMEZONE).timestamp()
    runs = tmp_path / "runs"
    runs.mkdir()
    records = [{"guanid": i, "number": 13, "t": ts}
               for i, ts in enumerate([since - 1, since, until - 1, until], 1)]
    # Keep older and future cached runs to ensure their missing trees stay unfetched.
    for rec in (records[0], records[-1]):
        saved = dict(rec, questions=[{"qid": rec["guanid"]}])
        (runs / (str(rec["guanid"]) + ".json")).write_text(json.dumps(saved))
    client = Mock(delay=6)
    client.levels.return_value = []
    client.records.return_value = records
    client.run_result.return_value = {"questioncount": 1}
    client.question.side_effect = lambda number, gid, n: {
        "qid": gid, "myan": {"st": 2, "result": 1}}
    client.diagram.return_value = {"test": True}
    with patch.multiple(crawl, DATA=str(tmp_path), RUNS=str(runs),
                        DIAGRAMS=str(tmp_path / "diagrams")):
        crawl.crawl(client, limit=limit, since=since, until=until, log=lambda *args: None)
    assert [c.args[1] for c in client.run_result.call_args_list] == [3, 2]
    assert [c.args[0] for c in client.diagram.call_args_list] == [2, 3]
    assert len(list(runs.glob("*.json"))) == 4  # older saved runs remain intact


@pytest.mark.parametrize("since", [None, 0, 1700000000])
def test_permanent_cutoff_applies_without_web_year_filter(tmp_path, since):
    client = Mock(delay=6)
    client.levels.return_value = []
    client.records.return_value = [
        {"guanid": 1, "number": 13, "t": crawl.MIN_RUN_TIMESTAMP - 1},
        {"guanid": 2, "number": 13, "t": crawl.MIN_RUN_TIMESTAMP},
        {"guanid": 3, "number": 13, "t": 1798732800},  # 2027 stays eligible
        {"guanid": 4, "number": 13},  # unknown date cannot bypass cutoff
    ]
    client.run_result.return_value = {"questioncount": 1}
    client.question.return_value = {"myan": {"st": 2, "result": 1}}
    with patch.multiple(crawl, DATA=str(tmp_path), RUNS=str(tmp_path / "runs"),
                        DIAGRAMS=str(tmp_path / "diagrams")):
        crawl.crawl(client, since=since, log=lambda *args: None)
        assert crawl.missing_diagram_qids(runs=[
            {"t": crawl.MIN_RUN_TIMESTAMP - 1, "questions": [{"qid": 1}]},
            {"t": crawl.MIN_RUN_TIMESTAMP, "questions": [{"qid": 2}]},
        ]) == [2]
    assert [c.args[1] for c in client.run_result.call_args_list] == [3, 2]

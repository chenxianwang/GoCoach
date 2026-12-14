"""Endgame study regressions against the 108 source records."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from webapp.endgames import SOURCE, exercise, territory, GoBoard


def test_repeated_setup_and_first_branch(tmp_path):
    path = tmp_path / "999-2.sgf"
    path.write_text("(;SZ[9]AB[ab][ba]AW[bb]AB[cb];B[bc](;W[ee])(;W[ff]))")
    game = exercise(path)
    assert game["frames"][0].count("1") == 3
    assert game["moves"] == [["B", 19], ["W", 40]]
    assert game["captures"] == [1, 0]
    assert game["frames"][-1][10] == "0"
    assert game["margin"] == 2


def test_shared_region_is_neutral():
    board = GoBoard(9)
    board.g[0][1] = board.g[1][0] = 1
    board.g[8][8] = 2
    assert territory(board) == [1] + [0] * 80


@pytest.mark.skipif(not SOURCE.exists(), reason="Local SGF collection absent")
def test_review_and_trends():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to check the browser scoring functions")
    page = (Path(__file__).resolve().parents[1] / "webapp/endgames.html").read_text()
    functions = page[
        page.index("function boardCount(") : page.index("function renderTrends(")
    ]
    games = [exercise(p) for p in sorted(SOURCE.glob("*.sgf"))]
    script = r"""
const assert = require('node:assert/strict');
const games = JSON.parse(require('fs').readFileSync(0, 'utf8'));
for (const g of games) {
    const breakdown = boardCount(g);
    if (!g.marks) { assert.equal(breakdown, null); continue; }
    assert.equal(breakdown.points[0] - breakdown.points[1], g.margin);
}
assert.deepEqual(boardCount(games[1]).points, [31,18]);
const attempt = {
    reference: {lead:13, points:[31,18]},
    estimate: {lead:12, points:[30,18]},
    count: {lead:13, points:[32,19]}
};
assert.equal(difference(attemptDelta(attempt,'estimate',1)), '1 low');
assert.equal(difference(attemptDelta(attempt,'estimate',2)), 'Exact');
assert.equal(difference(attemptDelta(attempt,'count',0)), 'Exact');
for (const side of [1,2]) {
    assert.equal(difference(attemptDelta(attempt,'count',side)), '1 high');
}
const manual = {...attempt, estimate:{lead:13, points:null}};
const unresolved = {...attempt, reference:{lead:13, points:null}};
assert.deepEqual(errorSeries([manual,attempt,unresolved],'estimate',1),
                 {errors:[1], averages:[null,1,null]});
assert.deepEqual(errorSeries([manual,attempt,unresolved],'estimate',0).errors, [0,1,1]);
const history = [attempt, ...Array(6).fill(manual)];
assert.deepEqual(errorSeries(history,'estimate',0).averages, [1,1/2,1/3,1/4,1/5,1/6,0]);
const scores = {'010':{error:4,countError:1},'002':{error:1,countError:0}};
const data = {scores,earlier:Object.values(scores),attempts:[]};
const earlier = earlierGames(data);
assert.deepEqual(earlier.map(a=>a.id), ['002','010']);
assert.deepEqual(errorSeries(earlier,'estimate',0).errors, [1,4]);
assert.deepEqual(errorSeries(earlier,'count',0).errors, [0,1]);
assert.deepEqual(errorSeries(earlier,'count',1).errors, []);
data.attempts.push({...attempt,id:'002'});
scores['002'] = {error:0,countError:0};
assert.deepEqual(earlierGames(data), earlier);
assert.equal(pointError(earlier[0],'estimate',0),1);
const retry = {...manual,id:'002'};
const latest = latestGames(earlier,[...data.attempts,{...attempt,id:'018'},retry]);
assert.deepEqual(latest.map(a=>a.id),['002','010','018']);
assert.deepEqual(errorSeries(latest,'estimate',0).errors,[0,4,1]);
assert.deepEqual(errorSeries(latest,'estimate',1).errors,[1]);
assert.deepEqual(orderResults(latest,'estimate',0).map(a=>a.id),['010','018','002']);
assert.deepEqual(orderResults(latest,'estimate',1).map(a=>a.id),['018','002','010']);
assert.equal(orderResults(earlier,'count',0)[0].id,'010');
assert.equal(orderResults(latest,'estimate',0)[2].attemptIndex,2);
assert.equal(latest[0].attemptIndex,2);
assert.equal(latest[0].previous,data.attempts[0]);
assert.deepEqual(latestGames(earlier,data.attempts)[0].previous,earlier[0]);
assert.equal(retryChange(14,2),'14 → 2 off (12 pts better)');
assert.equal(retryChange(0,1),'0 → 1 off (1 pt worse)');
assert.match(retryChange(2,2),/unchanged/);
const rows=gameHistory({earlierGames:earlier,attempts:[data.attempts[0],{...attempt,id:'018'},retry]},'002');
assert.deepEqual(rows.map(r=>r.index),[2,0,-1]);
assert.deepEqual(rows.map(r=>historyError(r.attempt,'estimate',0)),['Exact','1 low','1 off']);
assert.deepEqual(rows.map(r=>historyError(r.attempt,'count',1)),['1 high','1 high','—']);
assert.equal(historyError(retry,'estimate',2),'—');
const margin = n=>'Black +'+n;
const oldReview = reviewBody(games[1],earlier[0],'pastOverlay');
assert.match(oldReview,/Points off<\/td><td>1<\/td><td>0/);
assert.doesNotMatch(oldReview,/1 low|1 high/);
assert.match(reviewBody(games[1],attempt,'pastOverlay'),/cancel out/);
"""
    subprocess.run(
        [node, "-e", functions + script], input=json.dumps(games), text=True, check=True
    )


@pytest.mark.skipif(not SOURCE.exists(), reason="Local SGF collection absent")
def test_collection_scores_and_overlays():
    games = [exercise(p) for p in sorted(SOURCE.glob("*.sgf"))]
    assert [int(g["id"]) for g in games] == list(range(1, 109))
    assert games[9]["margin"] == 2
    assert games[47]["margin"] == games[8]["margin"] == 0
    assert [g["id"] for g in games if not g["marks"]] == ["013", "044", "069", "094"]
    for g in games:
        assert len(g["frames"]) == len(g["moves"]) + 1
        if not g["marks"]:
            continue
        board = g["frames"][-1]
        for k in g["dead"]:
            assert g["marks"][k] == 3 - int(board[k])
        totals = [
            g["marks"].count(c)
            + g["captures"][c - 1]
            + sum(board[k] == str(3 - c) for k in g["dead"])
            for c in (1, 2)
        ]
        assert totals[0] - totals[1] == g["margin"]

"""Exercise local variation legality and cloud integration without credentials."""
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from webapp import endgame_engine as study


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "SOURCE", tmp_path)
    # B C7 captures C8. W cannot immediately recapture at C8.
    (tmp_path / "999-0.sgf").write_text(
        "(;SZ[9]AB[bb][ca][db]AW[cb][bc][dc][cd];B[cc];W[ee])"
    )
    return {"id": "999", "ply": 0, "line": []}


def test_try_moves_and_ko_across_replay_boundary(game):
    result = study.study_request(dict(game, line=[20]), False)
    assert result[0] == 200
    assert result[1]["frame"][11] == "0"
    assert result == study.study_request(dict(game, ply=1), False)
    for ply, line in [(0, [20, 11]), (1, [11])]:
        status, body = study.study_request(dict(game, ply=ply, line=line), False)
        assert status == 400 and "Ko" in body["error"]
    assert study.study_request(dict(game, ply=1, line=[40, 41, 11]), False)[0] == 200


@pytest.mark.parametrize(
    "changes",
    [
        {"line": [10]},
        {"line": [-1, -1]},
        {"line": [-1, 71, 70, 79, 80]},
        {"line": [81]},
        {"id": "../"},
        {"line": [False]},
        {"ply": 3},
        {"line": ["A1\nquit"]},
    ],
)
def test_reject_invalid_positions_before_engine(game, changes, monkeypatch):
    engine = Mock()
    monkeypatch.setattr(study, "ENGINE", engine)
    assert study.study_request(dict(game, **changes), True)[0] == 400
    engine.check.assert_not_called()


def test_score_normalization_and_history(game, monkeypatch):
    mock = Mock()
    mock.analyze.side_effect = [
        [dict(move="C7", scoreLead=5.1, visits=120)],
        [dict(move="E5", scoreLead=-5, visits=100)],
        [dict(move="pass", scoreMean=4.9, visits=87)],
    ]
    monkeypatch.setattr(
        study.appconfig, "load_config", lambda: dict(ikatago_command="test")
    )
    monkeypatch.setattr(study, "IkatagoEngine", lambda *a, **kw: mock)
    engine = study.StudyEngine()
    monkeypatch.setattr(study, "ENGINE", engine)
    try:
        status, data = study.study_request(dict(game, ply=1), True)
        assert status == 200
        assert data["before"] == dict(point=20, lead=5.1, visits=120)
        assert data["options"][0] == dict(
            point=40, lead=5, visits=100, steps=[{"point": 40}]
        )
        status, data = study.study_request(dict(game, ply=1, line=[40]), True)
        assert status == 200 and data["options"][0]["point"] == -1
        assert [c.kwargs["color"] for c in mock.analyze.call_args_list] == [
            "B",
            "W",
            "B",
        ]
        assert [c.args[0] for c in mock.send.call_args_list] == [
            "boardsize 9",
            "kata-set-rules japanese",
            "komi 0",
            "clear_board",
            "set_position B C9 B B8 W C8 B D8 W B7 W D7 W C6",
            "play B C7",
            "play W E5",
        ]
    finally:
        engine.close()
    mock.close.assert_called_once()


def test_login_errors_stay_private(game, monkeypatch):
    mock = Mock()
    mock.start.side_effect = RuntimeError("private login")
    monkeypatch.setattr(
        study.appconfig, "load_config", lambda: dict(ikatago_command="test")
    )
    monkeypatch.setattr(study, "IkatagoEngine", lambda *a, **kw: mock)
    monkeypatch.setattr(study, "ENGINE", study.StudyEngine())
    status, data = study.study_request(game, True)
    assert status == 503 and "private login" not in data["error"]
    mock.close.assert_called_once()


def test_slow_start_and_stale_connection_recovery(game, monkeypatch):
    cold, fresh = Mock(), Mock()
    cold.analyze.side_effect = [
        [dict(move="C7", scoreLead=5)],
        study.GtpError("session lost"),
    ]
    fresh.analyze.return_value = [dict(move="E5", scoreLead=-4)]
    clients = Mock(side_effect=[cold, fresh])
    monkeypatch.setattr(study, "IkatagoEngine", clients)
    monkeypatch.setattr(
        study.appconfig,
        "load_config",
        lambda: dict(ikatago_command="test", ready_timeout=20, max_time_per_move=1),
    )
    engine = study.StudyEngine()
    monkeypatch.setattr(study, "ENGINE", engine)
    try:
        assert study.study_request(game, True)[0] == 200
        assert clients.call_args.kwargs["ready_timeout"] >= 90
        assert cold.analyze.call_args.kwargs["max_time"] == 12
        status, data = study.study_request(dict(game, line=[20]), True)
        assert status == 200 and data["before"]["lead"] == 5
        assert data["options"][0]["lead"] == 4
        cold.close.assert_called_once()
        assert any(
            c.args[0].startswith("set_position ") for c in fresh.send.call_args_list
        )
        fresh.send.assert_called_with("play B C7")
        assert clients.call_count == 2
    finally:
        engine.close()


@pytest.mark.parametrize(
    "stage,expected",
    [
        ("start", "starting iKataGo"),
        ("play", "playing B C7"),
        ("analyze", "No score"),
    ],
)
def test_failure_reports_stage_without_private_output(
    game, monkeypatch, stage, expected
):
    client = Mock()
    if stage == "start":
        client.start.side_effect = study.GtpTimeout("secret")
    elif stage == "play":

        def reject(cmd):
            if cmd.startswith("play "):
                raise study.GtpRejected("secret")

        client.send.side_effect = reject
        client.analyze.return_value = [dict(move="C7", scoreLead=1)]
    else:
        client.analyze.return_value = []
    monkeypatch.setattr(study, "IkatagoEngine", lambda *a, **kw: client)
    monkeypatch.setattr(
        study.appconfig, "load_config", lambda: dict(ikatago_command="secret")
    )
    monkeypatch.setattr(study, "ENGINE", study.StudyEngine())
    status, data = study.study_request(dict(game, ply=1), True)
    assert status == 503
    assert expected in data["error"]
    assert "secret" not in data["error"]
    client.close.assert_called_once()


def test_silent_engine_does_not_acknowledge_play():
    engine = study.IkatagoEngine("unused", verbose=False)
    engine.proc = Mock()
    engine.proc.poll.return_value = None
    with pytest.raises(study.GtpTimeout):
        engine.send("play B H4", timeout=0)

    def acknowledge():
        engine._stdout_q.put("=")
        engine._stdout_q.put("")

    engine.proc.stdin.flush.side_effect = acknowledge
    assert engine.send("play B H4") == ""


def test_candidate_pv_and_per_move_ownership_are_separate():
    from gtp_engine import _parse_analyze_line

    line = (
        "info move H5 visits 500 winrate 0.6 scoreLead 1.8 scoreStdev 2.4 prior 0.5 "
        "order 0 pv H5 H4 H6 G4 pass movesOwnership "
        + "0.25 " * 81
        + "info move J4 visits 4 winrate 0.25 scoreLead -2 order 1 pv J4 H4 ownership 0.3"
    )
    infos = _parse_analyze_line(line)
    assert infos[0]["pv"] == ["H5", "H4", "H6", "G4", "pass"]
    a, b = study.candidates(infos, "W")
    assert a["pv"] == [43, 52, 34, 51, -1] and b["pv"] == [53, 52]
    assert a["ownership"] == [-0.25] * 81 and "ownership" not in b
    assert a["lead"] == -1.8 and a["winrate"] == 0.6 and a["scoreStdev"] == 2.4
    assert b["lead"] == 2


def test_preview_respects_capture_and_reoccupation(game):
    original = study.position(game)[0]
    steps = study.continuation(
        original, 1, dict(point=20, pv=[20, 40, 41, 11, -1, -1, 30])
    )
    assert steps[0]["removed"] == [11]
    assert steps[3]["removed"] == [20]
    assert len(steps) == 6
    assert study.position(game)[0] == original


def test_atari_explanation_counts_distinct_liberties():
    # White A9,B9 have A8 and B8 as liberties before Black plays A8.
    frame = "221" + "0" * 78
    steps = study.continuation(frame, 1, dict(point=9, pv=[9, 10, 10]))
    assert steps[0]["atari"] == dict(size=2, liberty=10)
    assert len(steps) == 2


def test_ownership_optional_on_older_engine(game, monkeypatch):
    client = Mock()
    client.analyze.side_effect = [
        study.GtpRejected("unknown option"),
        [dict(move="C7", pv=["C7", "E5"], scoreLead=1, visits=92)],
    ]
    monkeypatch.setattr(study, "IkatagoEngine", lambda *a, **kw: client)
    monkeypatch.setattr(
        study.appconfig, "load_config", lambda: dict(ikatago_command="test")
    )
    engine = study.StudyEngine()
    monkeypatch.setattr(study, "ENGINE", engine)
    try:
        status, result = study.study_request(game, True)
        assert status == 200
        assert client.analyze.call_args_list[0].kwargs["moves_ownership"]
        assert not client.analyze.call_args_list[1].kwargs.get("moves_ownership")
        assert result["options"][0]["steps"][0]["removed"] == [11]
    finally:
        engine.close()


def run_preview_checks(checks):
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required for browser preview tests")
    script = Path(study.__file__).with_name("endgame_preview.js").read_text()
    harness = """
const assert = require('node:assert');
const $ = () => ({addEventListener(){}});
const document = $();
const coord = k => k===-1?'Pass':'ABCDEFGHJ'[k%9]+(9-Math.floor(k/9));
let trial={line:[52]},move=0;
"""
    subprocess.run([node, "-e", harness + script + checks], check=True)


def test_wheel_steps_only_the_hovered_candidate():
    run_preview_checks(
        """
const steps=[{point:43},{point:51},{point:-1}];
trial.options=[{point:43,steps},{point:52,steps:steps.slice(1)}];
trial.preview={steps,depth:2,pixels:0};
preview=(index,n)=>{assert.equal(index,0);trial.preview.depth=n;};
function wheel(deltaY,extras={},index=0){
 let prevented=false;
 wheelPreview({deltaY,deltaX:0,deltaMode:0,timeStamp:1,...extras,
   preventDefault(){prevented=true;}},index);
 return [prevented,trial.preview.depth];
}
assert.deepEqual(wheel(100,{},-1),[false,2]);
assert.deepEqual(wheel(100,{},1),[false,2]);
assert.deepEqual(wheel(100,{ctrlKey:true}),[false,2]);
assert.deepEqual(wheel(1,{deltaX:50}),[false,2]);
assert.deepEqual(wheel(120),[true,3]);
assert.deepEqual(wheel(120),[true,3]);
assert.deepEqual(wheel(-16),[true,3]);
assert.deepEqual(wheel(-16),[true,2]);
assert.deepEqual(wheel(-1,{deltaMode:1}),[true,1]);
assert.deepEqual(wheel(-120),[true,1]);
trial.pinned=0;
restorePreview=()=>preview(trial.pinned,trial.depth);
assert.deepEqual(wheel(100),[true,2]);
assert.equal(trial.depth,2);
assert.deepEqual(trial.line,[52]);
"""
    )


def test_preview_explains_shared_reply_and_later_difference():
    run_preview_checks(
        """
const a={point:43,pv:[43,51,34,61,52],ownership:Array(81).fill(1)};
const b={point:51,pv:[51,44,35,34,43],ownership:Array(81).fill(1)};
b.ownership[34]=-1;
const text=comparePlayed(a,52,b);
assert.match(text,/White plays G4 in both lines/);
assert.match(text,/Black plays H6 after H5 and plays J5 after H4/);
assert.match(text,/White takes H5 on move 6/);
assert.match(text,/toward White at H6/);
assert.equal(comparePlayed({point:43},52,{point:51}),'');
move=1;
assert.match(comparePlayed(a,52,b),/Black plays G4 in both lines/);
assert.doesNotMatch(comparePlayed(a,52,b),/toward Black at H6/);
"""
    )

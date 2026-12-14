"""Regression checks for local swings, initiative and turn reversal."""
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from webapp import endgame_engine as study, endgame_value as value


@pytest.mark.skipif(not study.SOURCE.exists(), reason="Local SGF collection absent")
@pytest.mark.parametrize("ply,swing,initiative", [
    (1, 2, "sente"), (3, 10, "gote"), (4, 6, "gote"), (7, 3, "gote"),
])
def test_worked_swings(ply, swing, initiative):
    status, result = value.value_request(dict(id="009", ply=ply, line=[], localOnly=True))
    assert status == 200 and result["worked"]
    assert (result["swing"], result["initiative"]) == (swing, initiative)
    played, other = result["lines"]
    if ply == 3:
        assert played["points"] == [5, 0] and other["points"] == [0, 5]
        assert played["captures"][0] == [study.intersection("B2")]
        assert set(map(study.coord, other["land"][1])) == {"C2", "D2", "E1"}
    if ply == 4:
        assert other["points"] == [6, 0]
        assert other["land"][0] == other["captures"][0]
        assert len(other["captures"][0]) == 3


def test_trial_compares_two_searches_at_same_root(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "SOURCE", tmp_path)
    (tmp_path / "999-0.sgf").write_text("(;SZ[9]AB[ab][ba]AW[bb]AB[cb];B[bc])")
    body = dict(id="999", ply=0, line=[19], radius=2)
    client = Mock()
    client.analyze.side_effect = [
        [dict(move="J1", pv=["J1", "pass"], visits=80, scoreLead=17)],
        [dict(move="B7", pv=["B7", "J1"], visits=90, scoreLead=24)],
    ]
    monkeypatch.setattr(study, "IkatagoEngine", lambda *a, **kw: client)
    monkeypatch.setattr(study.appconfig, "load_config", lambda: dict(ikatago_command="test"))
    engine = study.StudyEngine()
    monkeypatch.setattr(value, "ENGINE", engine)
    try:
        assert value.value_request(dict(body, localOnly=True))[1]["needsEngine"]
        assert value.value_request(dict(body, line=[-1]))[0] == 400
        assert value.value_request(dict(body, radius=True))[0] == 400
        assert value.value_request(dict(body, line=[10]))[0] == 400
        client.start.assert_not_called()
        status, result = value.value_request(body)
        assert status == 200 and not result["worked"]
        assert result["initiative"] == "gote"
        assert result["swing"] == 2
        assert result["lines"][0]["steps"][0]["removed"] == [10]
        played, alternative = client.analyze.call_args_list
        assert played.kwargs["color"] == alternative.kwargs["color"] == "W"
        assert "allow_first" not in played.kwargs
        assert "B7" in alternative.kwargs["allow_first"]
        assert "J1" not in alternative.kwargs["allow_first"]
        assert client.send.call_args.args[0].startswith("set_position ")
        assert value.value_request(body)[1] == result
        assert client.analyze.call_count == 2
    finally:
        engine.close()


def test_incomplete_reading_and_outside_alternative():
    frame = "0" * 81
    a = dict(point=40, pv=[40, 41], visits=10)
    b = dict(point=40, pv=[40, 39], visits=50)
    data = value.compare_lines(frame, 2, 2, a, b)
    assert data["initiative"] == "unclear" and data["warnings"]
    assert "error" in value.compare_lines(frame, 2, 2, a, dict(point=0))

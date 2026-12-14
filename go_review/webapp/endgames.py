"""9x9 endgame study. Preserve repeated AB properties and follow first branches."""
import json
from pathlib import Path

from sgfparse import scan_nodes, main_line_text
from report.board import GoBoard
from .paths import HERE

SOURCE = Path(HERE).parent / "108 endgames(9x9 board)"


# Inferred dead chains, one SGF intersection per chain. These hypotheses
# explain the filename margins but are not life-and-death adjudications.
DEAD = {
    1: "dd",
    3: "ge",
    5: "de cg",
    6: "fb gg",
    8: "fc",
    9: "ae de fh",
    16: "fh",
    17: "ge bf hf cg",
    19: "df",
    21: "gg",
    22: "bf",
    24: "de",
    25: "fb ic gd",
    27: "gg",
    28: "hg",
    29: "hf",
    30: "ec",
    31: "cg gh",
    34: "cf",
    35: "dc",
    38: "gd",
    42: "dc ah",
    43: "hc ee bi",
    45: "fd",
    46: "fd hd eg",
    47: "db",
    48: "bf dg",
    49: "fh",
    51: "fc",
    52: "bb bf hf cg",
    53: "cf hh",
    54: "ce",
    60: "cb gf",
    61: "ec dg hg",
    62: "bc",
    63: "hf eh",
    64: "hh",
    65: "dd",
    66: "fh",
    68: "gc fd",
    70: "db bd dd",
    71: "ed",
    72: "hf",
    74: "cd",
    78: "ga hb",
    79: "ha ee af",
    81: "ga",
    82: "dd",
    83: "hg hi",
    84: "ge",
    86: "bb hc if",
    87: "gf",
    88: "ee eh",
    89: "fc",
    90: "hc",
    91: "cg",
    93: "fe",
    95: "bc",
    96: "ch",
    100: "fc bf",
    101: "fc bf ff",
    102: "bd ed",
    103: "bb",
    104: "dd",
    105: "ei",
    106: "cg",
    107: "ah",
    108: "ab",
}


def point(value):
    x, y = (ord(c) - 97 for c in value)
    assert 0 <= x < 9 and 0 <= y < 9
    return x, y


def snapshot(board):
    return "".join(str(v) for row in board.g for v in row)


def territory(board):
    marks = [0] * 81
    seen = set()
    for y, row in enumerate(board.g):
        for x, stone in enumerate(row):
            if stone or (x, y) in seen:
                continue
            region = {(x, y)}
            stack = [(x, y)]
            while stack:
                for i, j in board._neighbors(*stack.pop()):
                    if not board.g[j][i] and (i, j) not in region:
                        region.add((i, j))
                        stack.append((i, j))
            seen.update(region)
            border = {
                board.g[j][i] for a, b in region for i, j in board._neighbors(a, b)
            } - {0}
            if len(border) == 1:
                owner = border.pop()
                for i, j in region:
                    marks[j * 9 + i] = owner
    return marks


def exercise(path):
    nodes = scan_nodes(main_line_text(path.read_text(encoding="latin1")))
    board = GoBoard(9)
    assert dict(nodes[0])["SZ"] == ["9"]
    for key, values in nodes[0]:
        if key in ("AB", "AW"):
            for value in values:
                x, y = point(value)
                assert not board.g[y][x]
                board.g[y][x] = 1 if key == "AB" else 2
    frames = [snapshot(board)]
    moves = []
    captures = [0, 0]
    for node in nodes[1:]:
        for color, values in node:
            if color not in ("B", "W"):
                continue
            x, y = point(values[0])
            assert not board.g[y][x], path
            board.play(color, x, y)
            assert board.g[y][x]
            frames.append(snapshot(board))
            moves.append([color, 9 * y + x])
            captures[color == "W"] += frames[-1].count("0") - frames[-2].count("0") + 1
    number, label = path.stem.split("-")
    margin = 0 if label == "平" else int(label)
    dead = []
    for seed in DEAD.get(int(number), "").split():
        group, _ = board._group(*point(seed))
        for x, y in group:
            dead.append(9 * y + x)
            board.g[y][x] = 0
    marks = territory(board)
    totals = [
        marks.count(c)
        + captures[c - 1]
        + sum(frames[-1][k] == str(3 - c) for k in dead)
        for c in (1, 2)
    ]
    matched = totals[0] - totals[1] == margin
    return dict(
        id=number,
        frames=frames,
        moves=moves,
        margin=margin,
        captures=captures,
        marks=marks if matched else None,
        dead=dead,
    )


def endgame_page():
    games = [exercise(p) for p in sorted(SOURCE.glob("*.sgf"))]
    if len(games) != 108:
        return "<p>Endgame Study needs all 108 SGFs in 108 endgames(9x9 board).</p>"
    # Start with short lines and simple counts. Keep unresolved counts for review.
    games.sort(key=lambda g: (g["marks"] is None, len(g["moves"]) + 2 * len(g["dead"])))
    template = Path(__file__).with_name("endgames.html").read_text(encoding="utf-8")
    preview = Path(__file__).with_name("endgame_preview.js").read_text(encoding="utf-8")
    value = Path(__file__).with_name("endgame_value.js").read_text(encoding="utf-8")
    return template.replace("__PREVIEW_JS__", preview).replace("__VALUE_JS__", value).replace(
        "__GAMES__", json.dumps(games, separators=(",", ":"))
    )

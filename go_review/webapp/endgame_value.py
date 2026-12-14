"""Compare two lines from one position using Japanese local swing counting."""

from collections import Counter

from report.board import GoBoard
from .endgames import territory
from .endgame_engine import (
    ENGINE, PASS, InvalidMove, continuation, coord, intersection, position,
)


# The worked examples are tied to the actual position and move history. The
# contest for the right edge starts at J5 for White and J9 for Black.
GAME_009 = "000211110020222122222011120011000112201220120111111220012222000121121200000000000"
MAIN_009 = "D7 C9 B1 J5 D1 E1 A6 J7".split()
# Each entry holds the radius, the two readings and any local dead stones.
READINGS = {
    1: (3, "D7 C9 B1", "D7 D6", ("D5", "E5"), ("D5", "E5")),
    3: (3, "B1 J5 D1 E1 A6 J7", "B1 A3 D1 A1 C1 A6 J5 J9 J7", ("F2",), ("F2",)),
    4: (4, "J5 D1 E1 A6 J7", "J9 J5 J7", (), ()),
    7: (2, "A6 J7", "A6", ("A5",), ()),
}


def distance(a, b):
    return abs(a % 9 - b % 9) + abs(a // 9 - b // 9)


def board_from(frame):
    board = GoBoard(9)
    board.g = [list(map(int, frame[i:i + 9])) for i in range(0, 81, 9)]
    return board


def read_line(frame, first, option, zone, dead=()):
    """Replay the whole PV so returning to the area after tenuki is counted."""
    steps = continuation(frame, first, option)
    stones = list(frame)
    prisoners = Counter()
    seen = {frame}
    repeat = False
    for i, step in enumerate(steps):
        owner = first if i % 2 == 0 else 3 - first
        if step["point"] == PASS:
            continue
        stones[step["point"]] = str(owner)
        for k in step.get("removed", []):
            stones[k] = "0"
            prisoners[owner, k] += 1
        key = "".join(stones)
        repeat |= key in seen
        seen.add(key)

    board = board_from(stones)
    # Ownership only helps adjudicate surviving chains. Summing ownership
    # deltas would count live stones as points under Japanese rules.
    removed = set(map(intersection, dead))
    ownership = option.get("ownership")
    if ownership:
        checked = set()
        for k, stone in enumerate(stones):
            if stone == "0" or k in checked:
                continue
            group, _ = board._group(k % 9, k // 9)
            chain = {9 * y + x for x, y in group}
            checked.update(chain)
            sign = 1 if stone == "1" else -1
            if all(sign * ownership[j] <= -0.8 for j in chain):
                removed.update(chain)
    for k in removed:
        prisoners[3 - int(stones[k]), k] += 1
        board.g[k // 9][k % 9] = 0
    marks = territory(board)
    land = Counter((marks[k], k) for k in zone if marks[k])
    captures = Counter({key: n for key, n in prisoners.items() if key[1] in zone})
    return dict(steps=steps, dead=sorted(removed & zone), land=land,
                captures=captures, repeat=repeat, visits=option.get("visits"))


def compare_lines(frame, color, radius, played, other, worked=False, dead=((), ())):
    center = played["point"]
    zone = {k for k in range(81) if distance(k, center) <= radius}
    if other["point"] not in zone:
        return {"error": "No local alternative found. Try a wider area."}
    lines = [
        read_line(frame, color, played, zone, dead[0]),
        read_line(frame, 3 - color, other, zone, dead[1]),
    ]
    for line, option in zip(lines, (played, other)):
        if not line["steps"] or len(line["steps"]) < len(option.get("pv", [])):
            return {"error": "The continuation could not be replayed. Try another move."}

    # Cancel common points by location, owner and scoring category.
    for field in ("land", "captures"):
        a, b = (line[field] for line in lines)
        for line, extra in zip(lines, (a - b, b - a)):
            line[field] = [sorted(k for c, k in extra.elements() if c == side)
                           for side in (1, 2)]
    for line in lines:
        line["points"] = [len(a) + len(b) for a, b in zip(line["land"], line["captures"])]
    a, b = (line["points"][0] - line["points"][1] for line in lines)
    swing = (a - b) * (1 if color == 1 else -1)
    # The first player who leaves the local exchange has the initiative.
    # Later re-entry still matters to the count but not to this classification.
    exit_at = next((i for i, s in enumerate(lines[0]["steps"])
                    if s["point"] not in zone), None)
    initiative = "unclear"
    if exit_at is not None:
        initiative = "gote" if exit_at % 2 else "sente"
    warnings = []
    if not worked:
        if not all(o.get("ownership") for o in (played, other)):
            warnings.append("No ownership map. Only actual captures and enclosed territory count.")
        if min(o.get("visits", 0) for o in (played, other)) < 30:
            warnings.append("Light search. The reading may change with more visits.")
        if any(len(line["steps"]) < 2 for line in lines):
            warnings.append("A continuation is missing. The area may still be open.")
        if any(distance(center, k) == radius for line in lines
               for field in ("land", "captures") for points in line[field] for k in points):
            warnings.append("The count reaches the edge of the area. Check a wider radius.")
    if any(line["repeat"] for line in lines):
        warnings.append("A position repeats. Ko threats may change the result.")
        initiative = "unclear"
        swing = None
    return dict(frame=frame, first=color, lines=lines, radius=radius, worked=worked,
                swing=swing, initiative=initiative, exitAt=exit_at, warnings=warnings)


def value_request(body):
    try:
        setup, moves, _ = position(body)
        if not moves or moves[-1][1] == PASS:
            raise InvalidMove("Select a stone play to study.")
        radius = body.get("radius", 3)
        if type(radius) is not int or not 1 <= radius <= 6:
            raise InvalidMove("Choose a radius between 1 and 6.")
        # Reconstruct the common starting frame, preserving ko checks on the
        # selected move even when it is the first trial after an SGF position.
        before = dict(body)
        if body["line"]:
            before["line"] = body["line"][:-1]
        else:
            before["ply"] -= 1
        _, _, frame = position(before)
    except InvalidMove as err:
        return 400, {"error": str(err)}

    color = 1 if moves[-1][0] == "B" else 2
    center = moves[-1][1]
    n = len(moves)
    if (setup == GAME_009 and n in READINGS and
            [coord(k) for _, k in moves] == MAIN_009[:n] and "radius" not in body):
        radius, a, b, dead_a, dead_b = READINGS[n]

        def option(line):
            pv = list(map(intersection, line.split()))
            return dict(point=pv[0], pv=pv)

        return 200, compare_lines(frame, color, radius, option(a), option(b),
                                  worked=True, dead=(dead_a, dead_b))
    if body.get("localOnly") is True:
        return 200, {"needsEngine": True, "frame": frame}

    def evaluate(setup, moves):
        choices = tuple(k for k in range(81) if frame[k] == "0"
                        and distance(k, center) <= radius)
        reply = ENGINE.evaluate(setup, moves)[0]
        played = dict(reply, point=center, pv=[center] + reply.get("pv", [reply["point"]]))
        other = ENGINE.evaluate(setup, moves[:-1], choices)[0]
        return compare_lines(frame, color, radius, played, other)

    return ENGINE.check(setup, moves, evaluate)

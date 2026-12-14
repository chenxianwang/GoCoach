"""Local 9x9 variations and on-demand KataGo checks for Endgame Study."""

import atexit
import math
import re
import threading
from functools import lru_cache

import appconfig
from gtp_engine import IkatagoEngine, GtpError, GtpTimeout, GtpRejected
from report.board import GoBoard
from .endgames import SOURCE, exercise, snapshot
from .jobs import JOBS

COLS = "ABCDEFGHJ"
PASS = -1
MAX_LINE = 81
# Interactive analysis has to tolerate cloud startup and network latency.
# The batch review settings can be as short as 20 s and 1 s respectively.
STARTUP_SECONDS = 90
SEARCH_SECONDS = 12


class NoScore(GtpError):
    pass


class InvalidMove(ValueError):
    pass


def coord(k):
    return "pass" if k == PASS else COLS[k % 9] + str(9 - k // 9)


def position(body):
    """Rebuild from the trusted SGF. The browser only supplies point indices."""
    if not isinstance(body, dict):
        raise InvalidMove("Missing position.")
    number, ply, line = (body.get(k) for k in ("id", "ply", "line"))
    if not isinstance(number, str) or not re.fullmatch("[0-9]{3}", number):
        raise InvalidMove("Invalid game.")
    path = next(SOURCE.glob(number + "-*.sgf"), None)
    if path is None:
        raise InvalidMove("Game not found.")
    game = exercise(path)
    if type(ply) is not int or not 0 <= ply < len(game["frames"]):
        raise InvalidMove("Invalid replay position.")
    if not isinstance(line, list) or len(line) > MAX_LINE:
        raise InvalidMove("Start a new variation after 81 moves.")
    frames = game["frames"][: ply + 1]
    moves = [tuple(m) for m in game["moves"][:ply]]
    board = GoBoard(9)
    board.g = [list(map(int, frames[-1][i : i + 9])) for i in range(0, 81, 9)]
    for k in line:
        if type(k) is not int or not PASS <= k < 81:
            raise InvalidMove("Invalid intersection.")
        color = "W" if len(moves) % 2 else "B"
        if k == PASS:
            if moves and moves[-1][1] == PASS:
                raise InvalidMove("Two passes end play. Undo or try another move.")
        else:
            x, y = k % 9, k // 9
            if board.g[y][x]:
                raise InvalidMove("That point is occupied.")
            board.play(color, x, y)
            if not board.g[y][x]:
                raise InvalidMove("That move has no liberties.")
            if len(frames) > 1 and snapshot(board) == frames[-2]:
                raise InvalidMove("Ko — play elsewhere before recapturing.")
        moves.append((color, k))
        frames.append(snapshot(board))
    return frames[0], tuple(moves), frames[-1]


def intersection(name):
    name = name.upper()
    if name == "PASS":
        return PASS
    if re.fullmatch("[A-HJ][1-9]", name):
        return COLS.index(name[0]) + (9 - int(name[1])) * 9
    return None


def candidates(infos, color):
    """Use Black's perspective for leads and ownership, the mover's for win rate."""
    out = []
    sign = 1 if color == "B" else -1
    for item in infos:
        k = intersection(item["move"])
        lead = item.get("scoreLead", item.get("scoreMean"))
        if k is None or lead is None or not math.isfinite(lead):
            continue
        option = dict(point=k, lead=round(sign * lead, 1), visits=item.get("visits", 0))
        for key in ("winrate", "scoreStdev", "prior"):
            value = item.get(key)
            if value is not None and math.isfinite(value) and value >= 0:
                if key == "scoreStdev" or value <= 1:
                    option[key] = round(value, 5)
        own = item.get("movesOwnership", [])
        if len(own) == 81 and all(-1 <= v <= 1 for v in own):
            option["ownership"] = [round(sign * v, 3) for v in own]
        pv = []
        for token in item.get("pv", [])[:81]:
            point = intersection(token)
            if point is None:
                break
            pv.append(point)
        if pv and pv[0] == k:
            option["pv"] = pv
        out.append(option)
        if len(out) == 3:
            break
    if not out:
        raise NoScore("No score estimates.")
    return out


def continuation(frame, first, option):
    """Simulate the reported line locally, recording removals for numbered replay."""
    board = GoBoard(9)
    board.g = [list(map(int, frame[i : i + 9])) for i in range(0, 81, 9)]
    steps = []
    for i, k in enumerate(option.get("pv") or [option["point"]]):
        color = first if i % 2 == 0 else 3 - first
        step = {"point": k}
        if k != PASS:
            x, y = k % 9, k // 9
            if board.g[y][x]:
                break
            board.play("BW"[color - 1], x, y)
            updated = snapshot(board)
            if updated[k] == "0":
                break
            removed = [j for j, c in enumerate(frame) if c != "0" and updated[j] == "0"]
            if removed:
                step["removed"] = removed
            frame = updated
            # Count distinct liberties. Several stones may share one liberty.
            for a, b in board._neighbors(x, y):
                if board.g[b][a] != 3 - color:
                    continue
                chain, _ = board._group(a, b)
                libs = {
                    (u, v)
                    for s, t in chain
                    for u, v in board._neighbors(s, t)
                    if not board.g[v][u]
                }
                if len(libs) == 1:
                    u, v = next(iter(libs))
                    step["atari"] = dict(size=len(chain), liberty=9 * v + u)
                    break
        steps.append(step)
        if i and k == PASS and steps[-2]["point"] == PASS:
            break
    return steps


class StudyEngine:
    """Serialize access and release the cloud session after a short idle period."""

    def __init__(self):
        self.lock = threading.Lock()
        self.engine = self.timer = self.current = None
        self.moves_ownership = True
        self.stage = "loading the configuration"
        self.evaluate = lru_cache(maxsize=128)(self._evaluate)

    def _close(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.engine:
            self.engine.close()
            self.engine = self.current = None

    def close(self):
        with self.lock:
            self._close()

    def _idle(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self._close()

    def _evaluate(self, setup, moves, opponent_choices=()):
        self.stage = "loading the configuration"
        cfg = appconfig.load_config()
        if not self.engine:
            self.engine = IkatagoEngine(
                cfg["ikatago_command"],
                ready_timeout=max(
                    STARTUP_SECONDS, cfg.get("ready_timeout", STARTUP_SECONDS)
                ),
                verbose=False,
            )
            self.stage = "starting iKataGo"
            self.engine.start()
            self.stage = "setting 9×9 Japanese rules"
            self.engine.send("boardsize 9")
            self.engine.send("kata-set-rules japanese")
            self.engine.send("komi 0")
        engine = self.engine
        self.stage = "loading the setup stones"
        # Reuse the exact prefix only. Replaying keeps prisoners and ko history.
        start = 0
        if (
            self.current
            and self.current[0] == setup
            and moves[: len(self.current[1])] == self.current[1]
        ):
            start = len(self.current[1])
        else:
            engine.send("clear_board")
            stones = " ".join(
                "BW"[int(c) - 1] + " " + coord(k)
                for k, c in enumerate(setup)
                if c != "0"
            )
            engine.send("set_position " + stones)
        for color, k in moves[start:]:
            self.stage = f"playing {color} {coord(k)}"
            engine.send(f"play {color} {coord(k)}")
        self.current = (setup, moves)
        color = "W" if len(moves) % 2 else "B"
        if opponent_choices:
            color = "B" if color == "W" else "W"
            # An out-of-turn search can reset the engine's history.
            self.current = None
        self.stage = "evaluating " + ("Black" if color == "B" else "White") + " to play"
        settings = dict(
            color=color, max_visits=cfg.get("max_visits", 300), max_time=SEARCH_SECONDS
        )
        if opponent_choices:
            settings["allow_first"] = tuple(map(coord, opponent_choices))
        try:
            infos = engine.analyze(**settings, moves_ownership=self.moves_ownership)
        except GtpRejected:
            if not self.moves_ownership:
                raise
            # Older proxies can still give us the continuation and score.
            infos = engine.analyze(**settings)
            self.moves_ownership = False
        return candidates(infos, color)

    def _failure(self, err):
        # Do not put provider output, command arguments or credentials in the page.
        if isinstance(err, NoScore):
            return f"No score arrived within {SEARCH_SECONDS} seconds while {self.stage}. Try Analyze again."
        if isinstance(err, GtpTimeout):
            return (
                f"Timed out while {self.stage}. Check the cloud connection and retry."
            )
        if isinstance(err, GtpRejected):
            return f"KataGo rejected the request while {self.stage}. Check the position and engine settings."
        if isinstance(err, (FileNotFoundError, PermissionError)):
            return f"Cannot access a required file while {self.stage}. Check the iKataGo path in config.json."
        if self.stage == "starting iKataGo":
            return "iKataGo did not start. Check the client, account and network connection."
        if isinstance(err, (GtpError, ConnectionError)):
            return f"Lost the iKataGo connection while {self.stage}. Try Analyze again."
        return f"Endgame Study failed while {self.stage}. Check the configuration and restart the app."

    def _compare(self, setup, moves):
        before = self.evaluate(setup, moves[:-1])[0] if moves else None
        return dict(before=before, options=self.evaluate(setup, moves))

    def check(self, setup, moves, operation=None):
        run = operation or self._compare
        if JOBS.busy() or not self.lock.acquire(blocking=False):
            return 409, {"error": "Analysis is busy. Try again when it finishes."}
        try:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            reused = self.engine is not None
            try:
                result = run(setup, moves)
            except (GtpError, ConnectionError) as err:
                # A warm proxy can lose its cloud session between button clicks.
                # Rebuild from the SGF once. Never replay a rejected command.
                if not reused or isinstance(err, GtpRejected):
                    raise
                self._close()
                result = run(setup, moves)
            if self.engine:
                self.timer = threading.Timer(90, self._idle)
                self.timer.daemon = True
                self.timer.start()
            return 200, result
        except Exception as err:
            message = self._failure(err)
            self._close()
            return 503, {"error": message}
        finally:
            self.lock.release()


ENGINE = StudyEngine()
atexit.register(ENGINE.close)


def study_request(body, analyze):
    try:
        setup, moves, frame = position(body)
    except InvalidMove as err:
        return 400, {"error": str(err)}
    if analyze:
        status, result = ENGINE.check(setup, moves)
        if status == 200:
            first = 1 + len(moves) % 2
            options = [
                dict(opt, steps=continuation(frame, first, opt))
                for opt in result["options"]
            ]
            return status, dict(before=result["before"], options=options)
        return status, result
    return 200, dict(frame=frame)

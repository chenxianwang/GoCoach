"""Build the public, synthetic demo without an engine, credentials, or network."""

import argparse
import json
import random
from pathlib import Path

import analyze
import report


def demo_games():
    """Illustrative records, explicitly marked as invented rather than analysis."""
    games = []
    for number in range(8):
        rng = random.Random(20261004 + number)
        points = [f"{column}{row}" for column in "BEHLOQ" for row in range(2, 19)]
        rng.shuffle(points)
        moves = [("B" if i % 2 == 0 else "W", point)
                 for i, point in enumerate(points[:80])]
        won = number % 3 != 0
        game = {"filename": f"demo_{number + 1:02d}.sgf",
                "date": f"2026-09-{number + 1:02d}",
                "pb": "Demo player", "pw": f"Practice partner {number % 3 + 1}",
                "user_color": "B", "result": "B+R" if won else "W+R",
                "komi": 7.5, "board_size": 19, "setup": [], "moves": moves}
        timeline, per_move = [], []
        for i, (color, point) in enumerate(moves, 1):
            fraction = i / len(moves)
            wr = (0.4 + 0.5 * fraction) if won else (0.8 - 0.7 * fraction)
            wr = min(0.99, max(0.01, wr + rng.uniform(-0.08, 0.08)))
            timeline.append({"move_number": i, "black_winrate": round(wr, 4),
                             "black_score_lead": round((wr - 0.5) * 20, 2)})
            if color != "B":
                continue
            # Leave one recent record partly evaluated to demonstrate coverage.
            if number == 7 and i > 50:
                continue
            loss = round(rng.uniform(0, 3) * (1.2 if number < 4 else 0.8), 2)
            if i in (15, 43, 67):
                loss += 6
            per_move.append({"move_number": i, "played": point,
                             "best": points[80], "best_pv": " ".join(points[80:83]),
                             "points_lost": loss,
                             "winrate_lost": round(min(0.4, loss / 30), 4),
                             "phase": analyze.phase_of(i, len(moves)),
                             "score_after_black": timeline[-1]["black_score_lead"]})
        summary = analyze.summarize_game(game, timeline, per_move, per_move, {})
        summary["synthetic_demo"] = True
        games.append(summary)
    return games


def build_demo(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    games = demo_games()
    for game in games:
        (output / (game["filename"] + ".json")).write_text(
            json.dumps(game, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    agg = report.aggregate(games)
    page = output / "review_report.html"
    page.write_text(report.build_html(games, agg, report.recommendations(agg),
                                      report_dir=str(output)), encoding="utf-8")
    return page


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, default=Path(__file__).parent / "demo")
    print(build_demo(ap.parse_args().output))

"""Export the local GoCoach progress curves as a shareable JSON snapshot."""

import json
import sys
from collections import Counter
from datetime import datetime
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from zoneinfo import ZoneInfo

from report.constants import PTS_BLUNDER
from webapp.game_trends import average_game_groups, load_game_trends
from webapp.ratings import _rank_value, load_ratings


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "progress" / "go-progress.json"
CHINA_TIME = ZoneInfo("Asia/Shanghai")


def review_progress():
    rows, skipped = load_game_trends()
    evaluated = sum(row["n"] for row in rows)
    return {
        "games": len(rows),
        "evaluated_moves": evaluated,
        "skipped_reviews": skipped,
        "points_lost_per_move": sum(row["loss"] for row in rows) / evaluated if evaluated else None,
        "blunder_rate_pct": 100 * sum(row["blunders"] for row in rows) / evaluated if evaluated else None,
        "blunder_threshold_points": PTS_BLUNDER,
        "groups": [
            {
                "first_game": group["first"],
                "last_game": group["last"],
                "start_date": group["start_day"] if group["start_day"] != "0000-00-00" else None,
                "end_date": group["day"] if group["day"] != "0000-00-00" else None,
                "games": group["games"],
                "points_lost_per_move": group["apl"],
                "points_metric_games": group["apl_count"],
                "blunder_rate_pct": group["blunder_rate"],
                "blunder_metric_games": group["blunder_rate_count"],
            }
            for group in average_game_groups(rows)
        ],
    }


def rating_progress():
    archives, unreadable = load_ratings()
    counts = Counter()
    platforms = {}
    for platform, games in archives.items():
        daily = []
        for day, same_day in groupby(games, key=itemgetter("day")):
            day_games = list(same_day)
            counts[day] += len(day_games)
            point = {
                "date": day,
                "cumulative_games": day_games[-1]["number"],
                "rank": None,
                "rank_value": None,
            }
            for game in reversed(day_games):
                value = _rank_value(game["rank"])
                if value is not None:
                    point.update(rank=game["rank"], rank_value=value)
                    break
            daily.append(point)
        platforms[platform.lower()] = {"games": len(games), "daily": daily}

    cumulative = 0
    daily = []
    for day, count in sorted(counts.items()):
        cumulative += count
        daily.append({"date": day, "cumulative_games": cumulative})
    return {"unreadable_records": unreadable, "platforms": platforms, "daily": daily}


def tsumego_progress():
    # The launcher puts go_review/ on the module path. The crawler is a sibling.
    sys.path.insert(0, str(ROOT))
    from tsumego import analyze, crawl

    aggregate = analyze.analyse(crawl.load_runs(), crawl.load_diagram)
    accuracy = aggregate["accuracy"]
    return {
        "runs": aggregate["n_runs"],
        "attempts": aggregate["n"],
        "accuracy_pct": 100 * accuracy if accuracy is not None else None,
        "window_questions": 40,
        "rolling_accuracy": [
            {
                "attempt_number": point["i"] + 1,
                "date": datetime.fromtimestamp(point["t"], CHINA_TIME).date().isoformat() if point["t"] else None,
                "accuracy_pct": 100 * point["accuracy"],
            }
            for point in aggregate["trend"]
        ],
    }


def main():
    snapshot = {
        "schema_version": 1,
        "game_review": review_progress(),
        "rank_history": rating_progress(),
        "tsumego": tsumego_progress(),
    }
    if not (snapshot["game_review"]["games"] or snapshot["rank_history"]["daily"] or snapshot["tsumego"]["runs"]):
        raise SystemExit("No local GoCoach history found. The snapshot was left in place.")
    snapshot_json = json.dumps(snapshot, indent=2, ensure_ascii=False, allow_nan=False)
    OUTPUT.write_text(snapshot_json + "\n", encoding="utf-8")
    print(OUTPUT.relative_to(ROOT))


if __name__ == "__main__":
    main()

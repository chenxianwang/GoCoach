"""Chronological ten-game averages across all uploaded Fox review rounds."""

import hashlib
import json
import math
import re
from pathlib import Path
from urllib.parse import quote

from report.constants import PTS_BLUNDER
from report.data import date_key, game_time

from .htmlutil import _esc
from .paths import HERE
from .shell import _page


ROUND_RE = re.compile(r"yehu_\d+d(?:_r\d+)?$")


def _identity(game):
    """A complete game exported under a second filename is still one game."""
    if not game.get("moves"):
        return ("filename", game.get("user_color"), game["filename"])
    payload = [date_key(game), game.get("user_color"), game.get("opponent"),
               game.get("board_size", 19), game.get("komi", 7.5),
               sorted(game.get("setup", [])), game["moves"]]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def load_game_trends(base=None):
    """Read saved reviews only; never run analysis or count a report as a dot."""
    base = Path(base) if base is not None else Path(HERE)
    unique = {}
    skipped = 0
    for folder in sorted(base.iterdir()):
        if not folder.is_dir() or not ROUND_RE.fullmatch(folder.name):
            continue
        for path in sorted(folder.glob("*.json")):
            if path.name in ("index.json", "notes.json", "practice_hidden.json"):
                continue
            try:
                game = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(game, dict) or not game.get("filename"):
                    raise ValueError("Not a saved game")
                key = _identity(game)
                losses = [m["points_lost"] for m in game.get("all_user_moves", [])
                          if isinstance(m.get("points_lost"), (int, float))
                          and math.isfinite(m["points_lost"]) and m["points_lost"] >= 0]
                n = len(losses)
                row = dict(filename=game["filename"], day=date_key(game),
                           time=game_time(game), opponent=game.get("opponent") or "Unknown opponent",
                           color=game.get("user_color") or "?", report=folder.name,
                           reports=[folder.name], n=n, loss=sum(losses),
                           blunders=sum(loss >= PTS_BLUNDER for loss in losses))
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                skipped += 1
                continue
            previous = unique.get(key)
            if previous:
                sources = sorted(set(previous["reports"] + row["reports"]))
                # Keep the more complete review; duplicated exports add no moves.
                if previous["n"] >= n:
                    previous["reports"] = sources
                    continue
                row["reports"] = sources
            unique[key] = row
    rows = sorted(unique.values(), key=lambda r: (r["day"], r["time"], r["filename"]))
    for number, row in enumerate(rows, 1):
        row.update(number=number,
                   apl=row["loss"] / row["n"] if row["n"] else None,
                   blunder_rate=row["blunders"] / row["n"] * 100 if row["n"] else None,
                   href="/r/" + quote(row["report"], safe="") + "?embed=1")
    return rows, skipped


def average_game_groups(rows, size=10):
    """Average game metrics in consecutive groups, retaining a partial last group."""
    groups = []
    for start in range(0, len(rows), size):
        games = rows[start:start + size]
        group = dict(first=games[0]["number"], last=games[-1]["number"],
                     start_day=games[0]["day"], day=games[-1]["day"],
                     games=len(games), reports=sorted({name for game in games for name in game["reports"]}))
        for metric in ("apl", "blunder_rate"):
            values = [game[metric] for game in games if game[metric] is not None
                      and (metric != "apl" or game[metric] <= 5)]
            group[metric] = sum(values) / len(values) if values else None
            group[metric + "_count"] = len(values)
        groups.append(group)
    return groups


def _chart(rows, metric, color, unit):
    """One dot per ten-game group; groups without valid values leave gaps."""
    width, height = 1100, 460
    left, right, top, bottom = 52, 22, 20, 56
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [r[metric] for r in rows if r[metric] is not None]
    maximum = max(values, default=0)
    if metric == "apl":
        step, intervals, ymax = 0.5, 10, 5
    else:
        raw_step = maximum / 10 if maximum else 0.5
        magnitude = 10 ** math.floor(math.log10(raw_step))
        step = next(v * magnitude for v in (1, 2, 5, 10) if v * magnitude >= raw_step)
        intervals = max(1, math.ceil(maximum / step))
        ymax = intervals * step

    def px(i):
        return left + (i / (len(rows) - 1) if len(rows) > 1 else 0.5) * plot_w

    def py(value):
        return top + (1 - value / ymax) * plot_h

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" '
             f'aria-label="{_esc(metric)} averaged every 10 games, oldest to newest">']
    for k in range(intervals + 1):
        value = step * k
        y = py(value)
        label = f"{value:g}" + ("%" if metric == "blunder_rate" else "")
        parts.append(f'<line x1="{left}" y1="{y:.2f}" x2="{width-right}" '
                     f'y2="{y:.2f}" stroke="#e9dfce"/>'
                     f'<text class="y-tick" x="{left-8}" y="{y+4:.2f}" text-anchor="end">{label}</text>')
    ticks = sorted({round(i * (len(rows) - 1) / min(8, len(rows) - 1))
                    for i in range(min(8, len(rows) - 1) + 1)}) if len(rows) > 1 else [0]
    for i in ticks:
        day = rows[i]["day"] if rows[i]["day"] != "0000-00-00" else "Undated"
        anchor = "start" if i == 0 else ("end" if i == len(rows) - 1 else "middle")
        parts.append(f'<text x="{px(i):.2f}" y="{height-bottom+23}" '
                     f'text-anchor="{anchor}">{_esc(day)}</text>')
    parts.append(f'<text x="{left}" y="{height-5}">Group end date · one point per 10 games · {unit}</text>')
    segment = []

    def flush():
        if len(segment) > 1:
            points = " ".join(segment)
            parts.append(f'<polyline fill="none" stroke="{color}" stroke-opacity=".55" '
                         f'stroke-width="1.3" points="{points}"/>')
        segment.clear()

    for i, row in enumerate(rows):
        if row[metric] is None or row[metric] > ymax:
            flush()
        else:
            segment.append(f'{px(i):.2f},{py(row[metric]):.2f}')
    flush()
    for i, row in enumerate(rows):
        value = row[metric]
        if value is None or value > ymax:
            continue
        included = row[metric + "_count"]
        tip = (f"Games {row['first']}–{row['last']} · {row['games']} games\n"
               f"{row['start_day']} to {row['day']} · {', '.join(row['reports'])}\n"
               f"Average: {value:.2f} {unit} · {included} games included")
        parts.append(f'<circle class="game-dot" tabindex="0" role="img" '
                     f'aria-label="{_esc(tip)}" data-game-start="{row["first"]}" '
                     f'data-game-end="{row["last"]}" data-count="{included}" '
                     f'data-tip="{_esc(tip)}" cx="{px(i):.2f}" cy="{py(value):.2f}" '
                     f'r="3.2" fill="{color}"><title>{_esc(tip)}</title></circle>')
    parts.append('</svg>')
    return "".join(parts)


CSS = """
.intro{color:var(--ink-soft);font-size:14px;line-height:1.7}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:20px 0}
.stat{padding:18px;border:1px solid var(--line);border-radius:12px;background:var(--card)}
.stat strong{display:block;font-size:26px;margin-bottom:5px;font-variant-numeric:tabular-nums}
.stat span,.chart-note{font-size:12px;color:var(--ink-soft)}
.chart-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.chart-head h2{font-size:18px;margin:0}
.chart-head p{font-size:12px;color:var(--ink-soft);margin:8px 0 14px}
.chart-scroll{overflow-x:auto;padding-bottom:4px}
.chart-scroll svg{display:block;width:100%;min-width:780px}
.chart-scroll text{font-size:11px;fill:var(--ink-soft)}
.game-dot{cursor:help;stroke:var(--card);stroke-width:.6;transition:r .1s}
.game-dot:hover,.game-dot:focus{r:6;stroke:var(--ink);stroke-width:1.5}
.chart-note{line-height:1.6;margin:10px 0 0}
summary{cursor:pointer;font-size:15px;font-weight:700}
.table-scroll{overflow:auto;max-height:520px;margin-top:16px}
table{width:100%;border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums}
th,td{padding:10px 8px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{position:sticky;top:0;background:var(--card)}
.trend-tip{position:fixed;z-index:10;pointer-events:none;background:var(--espresso);color:#fff;
  padding:10px 12px;border-radius:8px;max-width:min(460px,calc(100vw - 20px));font-size:12px;
  line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere;box-shadow:0 4px 18px #0003}
@media(max-width:600px){.stats{grid-template-columns:1fr}.stat strong{font-size:23px}}
"""


TOOLTIP_JS = """
<div class='trend-tip' id='trend-tip' hidden></div>
<script>
(function(){
  var tip=document.getElementById('trend-tip');
  function show(dot,x,y){
    tip.textContent=dot.getAttribute('data-tip'); tip.hidden=false;
    tip.style.left=Math.max(10,Math.min(x+12,innerWidth-tip.offsetWidth-10))+'px';
    tip.style.top=Math.max(10,Math.min(y+12,innerHeight-tip.offsetHeight-10))+'px';
  }
  document.addEventListener('pointerover',function(e){
    if(e.target.matches('.game-dot')) show(e.target,e.clientX,e.clientY);
  });
  document.addEventListener('pointerout',function(e){
    if(e.target.matches('.game-dot')) tip.hidden=true;
  });
  document.addEventListener('focusin',function(e){
    var dot=e.target.matches('.game-dot') ? e.target : null;
    if(dot){ var r=dot.getBoundingClientRect(); show(dot,r.left,r.bottom); }
  });
  document.addEventListener('focusout',function(){tip.hidden=true;});
  document.addEventListener('scroll',function(){tip.hidden=true;},true);
})();
</script>
"""


def game_trends_page(embed=False):
    rows, skipped = load_game_trends()
    groups = average_game_groups(rows)
    back = "" if embed else "<a class='back' href='/'>&larr; Back to dashboard</a>"
    hero = (f"<div class='hero'>{back}<h1>All-game trends</h1>"
            "<p class='sub'>Average points lost per move &middot; blunder rate &middot; all uploaded rounds</p></div>")
    if not rows:
        return _page("All-game trends", hero + "<main><section class='card'>"
                     "No uploaded Fox reviews yet. Analyse or import games to see your trends."
                     "</section></main>", CSS)
    count = sum(row["n"] for row in rows)
    total_loss = sum(row["loss"] for row in rows)
    total_blunders = sum(row["blunders"] for row in rows)
    apl = f"{total_loss/count:.2f}" if count else "—"
    rate = f"{total_blunders/count*100:.1f}%" if count else "—"
    rounds = {name for row in rows for name in row["reports"]}
    missing = sum(row["n"] == 0 for row in rows)
    note = (f" {missing} games have no evaluated moves and are excluded from group averages, not counted as zeroes." if missing else "")
    if skipped:
        note += f" {skipped} unreadable saved files were skipped."
    body = (hero + "<main><p class='intro'>"
            f"<b>{len(rows)} games across {len(rounds)} reports</b> &middot; "
            f"{_esc(rows[0]['day'])} to {_esc(rows[-1]['day'])}. "
            "Each point averages a consecutive group of 10 games, ordered by the date played, oldest first; "
            "games on the same day use their recorded play time. Includes every uploaded dan round. "
            "The final group includes any remaining games. Hover or focus a point for its game range, dates and average. "
            "Open individual source reports from the table below."
            f"{note}</p><div class='stats'>"
            f"<div class='stat'><strong>{len(rows)}</strong><span>Games &middot; {count:,} evaluated moves</span></div>"
            f"<div class='stat'><strong>{apl}</strong><span>Points lost / move &middot; all moves pooled</span></div>"
            f"<div class='stat'><strong>{rate}</strong><span>Blunder rate &middot; lost &ge; {PTS_BLUNDER:g} pts</span></div></div>")
    for metric, title, color, unit, headline in (
        ("apl", "Average points lost per move", "#2b6cb0", "pts/move", apl + " pts/move"),
        ("blunder_rate", f"Blunder rate — lost ≥ {PTS_BLUNDER:g} pts", "#c53030", "%", rate),
    ):
        body += (f"<section class='card'><div class='chart-head'><h2>{_esc(title)}</h2>"
                 f"<p>All moves: <b>{headline}</b></p></div><div class='chart-scroll'>"
                 + _chart(groups, metric, color, unit) + "</div>")
        if metric == "apl":
            outliers = sum(row["apl"] is not None and row["apl"] > 5 for row in rows)
            body += ("<p class='chart-note'>Y-axis: 0–5 pts/move, in 0.5-point intervals. "
                     f"{outliers} games above 5 pts/move are excluded before averaging; "
                     "all games remain in the totals and table.</p>")
        body += "</section>"
    body += ("<p class='chart-note'>Metrics use your evaluated moves only. Average loss is the sum of "
             "points lost divided by evaluated moves in that game. Blunder rate is the percentage "
             f"of those moves losing at least {PTS_BLUNDER:g} points, matching the points-loss chart in each report. "
             "Chart points are equal-weight averages of the available per-game values in each group; "
             "groups without eligible values appear as gaps. The headline averages pool all evaluated moves across games.</p>"
             "<details class='card' style='margin-top:22px'><summary>Game-by-game values &middot; oldest first</summary>"
             "<div class='table-scroll'><table><thead><tr><th>Game</th><th>Played</th><th>Report</th>"
             "<th>Opponent</th><th>Evaluated moves</th><th>Pts / move</th><th>Blunder rate</th></tr></thead><tbody>")
    for row in rows:
        loss = f"{row['apl']:.2f}" if row["apl"] is not None else "—"
        br = f"{row['blunder_rate']:.1f}%" if row["blunder_rate"] is not None else "—"
        body += (f"<tr><td>{row['number']}</td><td>{_esc(row['day'])}</td>"
                 f"<td><a href='{_esc(row['href'])}'>{_esc(', '.join(row['reports']))}</a></td>"
                 f"<td>{_esc(row['opponent'])}</td><td>{row['n']}</td><td>{loss}</td><td>{br}</td></tr>")
    body += "</tbody></table></div></details></main>" + TOOLTIP_JS
    return _page("All-game trends · Mirror of Go", body, CSS)

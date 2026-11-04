"""Self-contained repertoire viewer and a concise, reproducible study plan."""

import html
import json
from pathlib import Path


def markdown(data):
    lines = ['# Your opening repertoire', '',
        f"Built from **{data['evaluated_games']} analyzed games / {data['games']} unique games**, "
        f"across {len(data['rounds'])} rounds of yehu_3d and yehu_4d.", '',
        'The opening window is moves 1–40, counting both players. Black and White are studied separately. '
        'Games without opening analysis contribute to coverage, never to zero-loss averages. '
        'Handicap/setup and non-19×19 games are excluded from the repertoire.', '',
        'Keep familiar opening choices with repeated low measured loss. Spend your study time on '
        'the costly decisions that follow, rather than replacing a sound first move just to match '
        'KataGo’s first-ranked coordinate.', '',
        '## Round coverage', '', '| Round | Unique games | Evaluated / recorded opening moves | Mean loss / move |',
        '|---|---:|---:|---:|']
    for name, r in data['rounds'].items():
        mean = '—' if r['mean_loss'] is None else f"{r['mean_loss']:.3f}"
        lines.append(f"| {name} | {r['games']} | {r['evaluated']} / {r['expected']} | {mean} |")
    lines += ['', 'Round counts can overlap when the same game appears in multiple rounds; pooled counts are deduplicated.', '']
    for color, name in [('B', 'Black'), ('W', 'White')]:
        profile = data['profiles'][color]
        stats = profile['stats']
        mean = '—' if stats['mean_loss'] is None else f"{stats['mean_loss']:.3f}"
        lines += [f'## {name}', '', f"{profile['analyzed_games']} analyzed / {profile['games']} games; "
                  f"{stats['n']} / {profile['expected']} user opening moves evaluated; "
                  f"mean loss {mean} points per evaluated move.", '', '### Foundations to keep', '']
        keep_cards = [c for c in data['cards'] if c['color'] == color and c['keep']]
        for c in keep_cards:
            e, s = c['example'], c['stats']
            choice = next(x for x in c['choices'] if x['move'] == c['keep'])
            lines.append(f"- **Before move {e['move_number']}: keep {c['keep']}** in the illustrated position "
                         f"([{c['id']}](lines/{c['id']}.sgf)). Played {choice['n']} times; "
                         f"mean loss {choice['mean_loss']:.3f}, maximum {choice['max_loss']:.2f} points. "
                         'Coordinates refer to the example’s orientation.')
        if not keep_cards:
            lines.append('No repeated foundation meets the keep threshold yet; inspect the examples before choosing a fixed move.')
        lines += ['', '### Responses to learn first (moves 5–24)', '']
        for i, c in enumerate([c for c in data['cards'] if c['color'] == color and c.get('focus') == 'repertoire'], 1):
            e, s = c['example'], c['stats']
            pv = ' → '.join(q for _, q in e['pv'])
            lines += [f"{i}. **{c['title']}** — {s['games']} game(s), {s['n']} occurrences; "
                      f"{s['total_loss']:.2f} recorded points lost in this shape/decision group. "
                      f"Example move {e['move_number']}: **{e['played']} → {e['best']}**, "
                      f"{e['points_lost']:.2f} points lost. Stored line: {pv}. "
                      f"[Open {c['id']}](lines/{c['id']}.sgf)."]
        lines += ['', '### Early-fight study (moves 25–40)', '']
        for c in [c for c in data['cards'] if c['color'] == color and c.get('focus') == 'early_fight']:
            e = c['example']
            lines.append(f"- [{c['id']}](lines/{c['id']}.sgf): move {e['move_number']}, "
                         f"{e['played']} → {e['best']} ({e['points_lost']:.2f} points). "
                         'Study the full position; this is a tactical example, not a universal opening line.')
        lines += ['', '| Opening window | Evaluated moves | Mean loss |', '|---|---:|---:|']
        for band in profile['bands']:
            lines.append(f"| {band['name']} | {band['n']} | {band['mean_loss']:.3f} |")
        lines += ['', '### Where the opening loss occurs', '',
                  '| Pattern (geometric label) | Occurrences | Mean loss | Total recorded loss |',
                  '|---|---:|---:|---:|']
        for f in profile['families']:
            lines.append(f"| {f['name']} | {f['n']} | {f['mean_loss']:.3f} | {f['total_loss']:.2f} |")
        lines.append('')
    lines += ['## Practice over your next 20 games', '',
        '1. Before playing: rehearse three repair cards for your colour. Hide the answer, choose a move, '
        'then reveal the stored KataGo suggestion and play through its short line.',
        '2. At the board: keep the established foundation when the full position matches. At a familiar '
        'corner, check ladders, nearby support, weak groups and the next large point before following a line.',
        '3. After playing: import the analyzed game, rebuild this repertoire, and review your first '
        'opening decision losing at least 1 point. Explain what changed in the position; repeat the card next day.',
        '4. After 20 games: compare opening coverage and point loss within each colour. Opponent choices '
        'and search settings can change the measurements; a lower average alone does not prove improved strength.',
        '', '## How this repertoire is selected', '',
        '- Foundations: identical whole-board positions and move histories up to the eight rotations/reflections, same user colour '
        'and komi, appearing in at least three games before move 13. Keep a move only with at least three '
        'observations, mean loss ≤0.30 points and maximum loss <1 point.',
        '- Repairs: moves 5–40 with at least 0.50 recorded points lost and a different suggested move. '
        'Group the same 7×7 corner stones, played point and suggested point up to reflection; when both '
        'points are not in one corner, group exact whole-board positions. Select eight responses from '
        'moves 5–24 and four early-fight studies from moves 25–40 per colour. Groups occurring in at least '
        'two games come first, then rank by summed qualifying loss and frequency. Early-fight study '
        'keeps two recurring groups and adds the two largest single-position losses from the other groups.',
        '- Pattern labels come from geometry, not a strategic explanation by KataGo. Matching corner shapes '
        'do not establish that their continuations are interchangeable in different whole-board positions.',
        '- Each SGF includes the actual prefix, a Keep variation when available, the stored KataGo PV, and your move. '
        'A Keep variation contains only the established first move; no continuation is inferred. '
        'A PV is an analyzed continuation, not a forced opponent reply. Illegal stored '
        'continuations are truncated; no extra moves are invented.',
        '- Most cached reviews store only the first six PV moves and no visit count, engine version, '
        'network or rules metadata. Search noise can produce small nonzero losses even when played equals '
        'best. These are recorded estimates, not a fresh search or certified joseki.',
        '- When the matching analyzed SGF is available and its first-ranked move agrees with the saved '
        'review, recover up to 12 PV moves and that candidate’s visit count. The original point-loss '
        'measurements remain unchanged; no fresh search is run.',
        '', 'Open **index.html** for the board viewer and recall practice. Individual SGFs are in **lines/**; '
        '**black.sgf** and **white.sgf** are multi-game SGF collections (some editors open only the first game).', '']
    if data['excluded'] or data['issues']:
        lines += ['## Data checks', '', f"Excluded setup/non-19×19 games: {len(data['excluded'])}.", '']
        lines.extend('- ' + issue for issue in data['issues'])
    return '\n'.join(lines)


def render(data, embed=False):
    here = Path(__file__).resolve().parent / 'opening_static'
    css = (here / 'repertoire.css').read_text(encoding='utf-8')
    js = (here / 'repertoire.js').read_text(encoding='utf-8')
    encoded = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    rounds = ''.join(f"<tr><td>{html.escape(name)}</td><td>{r['games']}</td>"
                     f"<td>{r['evaluated']} / {r['expected']}</td><td>"
                     f"{r['mean_loss']:.3f}</td></tr>" if r['mean_loss'] is not None else
                     f"<tr><td>{html.escape(name)}</td><td>{r['games']}</td><td>{r['evaluated']} / {r['expected']}</td><td>—</td></tr>"
                     for name, r in data['rounds'].items())
    back = '' if embed else "<a class='back' href='../index.html'>← Reports</a>"
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Your opening repertoire · Mirror of Go</title>
<style>{css}</style></head><body><header>{back}<div class="eyebrow">MIRROR OF GO · PERSONAL STUDY</div>
<h1>Your opening repertoire</h1><p class="intro">Keep the opening choices that work. Repair the decisions that cost you points.</p>
<p class="scope">{data['evaluated_games']} analyzed / {data['games']} unique games · {len(data['rounds'])} rounds · moves 1–40</p>
<nav><a href="study_plan.md" download>Study plan</a><a href="black.sgf" download>Black SGFs</a>
<a href="white.sgf" download>White SGFs</a></nav></header><main>
<section class="filters" aria-label="Repertoire filters"><div><button id="black" class="active">● Black</button><button id="white">○ White</button></div>
<div><label>Show <select id="kind"><option value="all">Foundations + repairs</option><option value="foundation">Foundations</option><option value="repair">Repairs</option></select></label></div>
<button id="quiz">Practice repairs</button></section><div id="metrics" class="metrics"></div>
<div class="workspace"><aside><h2 id="list-title">Your positions</h2><div id="cards"></div></aside>
<article id="detail"><div class="detail-head"><span id="badge" class="badge"></span><h2 id="title"></h2><p id="context" class="muted"></p></div>
<div class="study"><div class="board-wrap"><div id="turn" class="turn"></div><div id="board"></div>
<div class="playback"><button id="prev" aria-label="Previous move">←</button><button id="position">Decision position</button><button id="next" aria-label="Next move">→</button></div>
<input id="step" type="range" min="0" aria-label="Move number"><p id="progress" class="muted"></p></div>
<div class="explanation"><div id="question"></div><p id="feedback" aria-live="polite"></p>
<button id="reveal" class="primary">Reveal KataGo’s move</button><div id="answer"></div>
<div id="line-controls"><button id="ai" class="active">KataGo line</button><button id="actual">Your move</button></div>
<div class="source"><h3>Game evidence</h3><select id="example" aria-label="Example game"></select><p id="source"></p>
<a id="sgf" download>Download this position as SGF</a></div><button id="next-card">Next position →</button></div></div></article></div>
<details class="coverage"><summary>Coverage by round &amp; how to use this repertoire</summary><div class="scroll"><table><thead><tr><th>Round</th><th>Unique games</th><th>Evaluated / recorded user moves</th><th>Mean loss</th></tr></thead><tbody>{rounds}</tbody></table></div>
<p>Opening means the first 40 moves by both players. Duplicate complete games count once in pooled stats; round counts may overlap. Missing evaluations are excluded from averages. Setup and non-19×19 games are excluded ({len(data['excluded'])}). Data warnings: {len(data['issues'])}.</p>
<p>Foundation choices need ≥3 observations, mean loss ≤0.30 points and maximum loss &lt;1 point to receive a “Keep” label. Opening responses prioritize patterns seen in multiple games, then cumulative measured loss. Early-fight study adds the largest individual losses. A card can come from one game.</p>
<p>Corner groups match a 7×7 shape, your play and the suggested point. The other stones can differ: check the full position, ladders and nearby support. Pattern names are geometric labels. The stored KataGo line is a continuation to study; opponent replies are not forced.</p>
<p>Cached analysis often contains only six PV moves and no search depth, rules or engine version. Small point differences may reflect search noise. Recall practice checks the stored first-ranked coordinate; other moves may also be sound.</p>
<p>Before each game, rehearse three repairs. Afterwards, review your first opening move losing ≥1 point. Rebuild after importing new analysis: <code>python3 go_review/opening_repertoire.py</code>.</p></details>
<p id="empty" hidden>No analyzed opening positions match this selection.</p></main>
<script id="repertoire-data" type="application/json">{encoded}</script><script>{js}</script></body></html>'''

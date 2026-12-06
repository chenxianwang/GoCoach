"""Read local game archives and show each platform's recorded rank history."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sgfparse import parse_sgf

from .htmlutil import _esc
from .paths import HERE
from .shell import _page


PLATFORMS = ("Yike", "Fox")
YIKE_DIR = Path.home() / "Documents" / "yikeweiqi-games copy"
FOX_DIR = Path(HERE).parent / "My games"
FOX_SCREENSHOTS = FOX_DIR / "yehu_more_earlier_games" / "records.json"
YIKE_PLAYER = "\u9648\u8d24\u65fa"
FOX_PLAYER = "cxw1990"
CHINA_TIME = timezone(timedelta(hours=8))
ANALYSIS_EXPORT = re.compile(r"_Analyzed_\d{14}$", re.IGNORECASE)


def _read_archive(platform, paths, player, id_pattern):
    records = {}
    unreadable = 0
    for path in paths:
        # Review exports can store the analysis date as DT and end in a
        # timestamp. Neither field identifies a newly played game.
        if ANALYSIS_EXPORT.search(path.stem):
            continue
        match = id_pattern.search(path.stem)
        if not match:
            continue
        game_id = match[1]
        if game_id in records:
            continue
        try:
            sgf = parse_sgf(path)
            if platform == "Fox":
                # The downloader's date prefix and the timestamp in the ID
                # agree in this archive. SGF DT sometimes rolls into the next day.
                played = datetime.fromtimestamp(int(game_id[:10]), CHINA_TIME)
                played_at = played.isoformat(sep=" ", timespec="seconds")[:19]
            else:
                played_at = sgf["date"] or ""
                date.fromisoformat(played_at[:10])
        except (OSError, ValueError, OverflowError):
            unreadable += 1
            continue

        if sgf["pb"] == player and sgf["pw"] != player:
            color, rank, opponent = "Black", sgf["br"], sgf["pw"]
        elif sgf["pw"] == player and sgf["pb"] != player:
            color, rank, opponent = "White", sgf["wr"], sgf["pb"]
        else:
            continue
        rank = (rank or "").strip().upper().translate(str.maketrans({
            "\u6bb5": "D", "\u7ea7": "K", "\u7d1a": "K",
        }))
        records[game_id] = dict(id=game_id, platform=platform, played_at=played_at,
                                day=played_at[:10], color=color, rank=rank,
                                opponent=opponent or "", result=sgf["result"] or "")

    return sorted(records.values(), key=lambda g: (g["day"], int(g["id"]))), unreadable


def _number_games(history):
    previous = ""
    for number, game in enumerate(history, 1):
        rank = game["rank"]
        game["number"] = number
        game["previous"] = previous if rank and rank != previous else ""
        previous = rank


def _fox_screenshot_games(fox):
    if not FOX_SCREENSHOTS.is_file():
        return []
    snapshots = json.loads(FOX_SCREENSHOTS.read_text(encoding="utf-8"))

    def match_key(game, period):
        return game["day"], period, game["opponent"].casefold()

    # Prefer the SGF when a screenshot shows the same game. Match one-to-one
    # so two games against the same opponent can still be counted.
    matches = {}
    for game in fox:
        period = "AM" if game["played_at"][11:13] < "12" else "PM"
        key = match_key(game, period)
        matches.setdefault(key, []).append(game)
    extra = []
    for index, snapshot in enumerate(snapshots, 1):
        day, period = snapshot["day"], snapshot["period"]
        candidates = matches.get(match_key(snapshot, period), [])
        for position, game in enumerate(candidates):
            if all(not snapshot[field] or snapshot[field] == game[field] for field in ("color", "rank")):
                candidates.pop(position)
                break
        else:
            extra.append(dict(snapshot, id=f"Photo {index}", platform="Fox",
                              played_at=f"{day} {period}"))
    return extra


def load_ratings():
    yike, yike_errors = _read_archive(
        "Yike", sorted(YIKE_DIR.glob("*.sgf")), YIKE_PLAYER, re.compile(r"_(\d+)$"))
    fox_paths = sorted(path for folder in FOX_DIR.glob("yehu*") if folder.is_dir()
                       for path in folder.rglob("*.sgf"))
    fox, fox_errors = _read_archive(
        "Fox", fox_paths, FOX_PLAYER, re.compile(r"_(\d{19})$"))
    fox.extend(_fox_screenshot_games(fox))
    # The photo list retains the observed order within each half day.
    def fox_order(game):
        clock = game["played_at"][11:]
        period = game.get("period") or ("AM" if clock < "12" else "PM")
        return game["day"], period, "" if "photo" in game else clock

    fox.sort(key=fox_order)
    for history in (yike, fox):
        _number_games(history)
    return {"Yike": yike, "Fox": fox}, yike_errors + fox_errors


def _rank_value(rank):
    if re.fullmatch(r"\d+(?:\.\d+)?[DK]", rank):
        return float(rank[:-1]) * (1 if rank.endswith("D") else -1)
    return None


def _platform_summary(platform, games):
    if not games:
        return ""
    ranked = [g for g in games if _rank_value(g["rank"]) is not None]
    peak = max(ranked, key=lambda g: _rank_value(g["rank"])) if ranked else None
    latest = _esc(games[-1]["rank"] or "unavailable")
    peak_label = f' &middot; Peak {peak["rank"]} on {peak["day"]}' if peak else ""
    return (f"<div class='ratings-key {platform.lower()}'>"
            f"<strong>{platform}</strong> <span>{len(games):,} games</span>"
            f"<small>Latest {latest} on {games[-1]['day']}{peak_label}</small></div>")


CSS = """
.ratings h2{font-size:17px;margin:0 0 8px}
.ratings p{margin:8px 0;color:var(--ink-soft);line-height:1.5}
.ratings .card{margin-bottom:15px}
.ratings-controls,.ratings-nav{display:flex;align-items:center;flex-wrap:wrap;gap:10px 18px}
.ratings-controls input,.ratings-controls select,.ratings-nav button{
  font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--line);
  border-radius:6px;padding:5px 8px}
.ratings-controls input[type=checkbox]{accent-color:var(--amber-ink)}
.ratings-nav{margin-top:12px}
.ratings-nav button:disabled{opacity:.45}
.ratings-scroll{overflow-x:auto}
.ratings table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
.ratings th,.ratings td{text-align:left;white-space:nowrap;padding:7px 9px;border-bottom:1px solid var(--line-soft)}
.ratings th{background:var(--paper)}
.ratings tr.changed td{background:var(--amber-soft)}
.ratings .rank-change{font-weight:700;color:var(--amber-ink)}
.ratings{max-width:1320px}
.ratings-chart{--yike:#9a580f;--fox:#17675e}
.ratings-chart .card-h{flex-wrap:wrap;gap:10px}
.ratings-chart .card-h h2{margin:0;font-size:21px}
.ratings-keys{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,245px),1fr));gap:8px;margin:14px 0}
.ratings-key{padding:10px 12px;background:var(--paper);border-radius:8px;font-size:14px}
.ratings-key strong::before{content:"";display:inline-block;width:17px;height:3px;
  border-radius:2px;background:var(--series);margin:0 8px 3px 0}
.ratings-key span,.ratings-key small{color:var(--ink-soft)}
.ratings-key span{margin-left:4px}
.ratings-key small{display:block;margin:4px 0 0 25px}
.ratings-chart .yike{--series:var(--yike)}
.ratings-chart .fox{--series:var(--fox)}
.ratings-chart .cumulative{--series:#38699a}
.ratings-chart .count-axis{fill:var(--series)}
.ratings-chart .count-tick{stroke:var(--series);stroke-opacity:.55}
.ratings-chart .cumulative.series{stroke-dasharray:4 3}
.ratings-chart svg{width:100%;height:328px;display:block}
.ratings-chart text{fill:var(--ink-soft);font-size:12px;font-variant-numeric:tabular-nums}
.ratings-chart .plot{fill:#fcf8f0}
.ratings-chart .gridline{stroke:var(--line);stroke-width:1}
.ratings-chart .minor-gridline{stroke-opacity:.58}
.ratings-chart .series{stroke:var(--series);stroke-width:2;fill:none;
  stroke-linecap:round;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.ratings-chart .endpoint{fill:var(--series);stroke:var(--card);stroke-width:1.5}
.ratings-chart .milestone{fill:var(--card);stroke:var(--series);stroke-width:2;cursor:help}
.ratings-chart .milestone-date{fill:var(--series);stroke:#fcf8f0;stroke-width:3;
  paint-order:stroke;font-size:11px;font-weight:650;pointer-events:none}
.ratings-chart .guide{stroke:var(--ink-soft);stroke-dasharray:4 4;pointer-events:none}
.ratings-chart .inspection{fill:var(--series);stroke:var(--card);stroke-width:2;pointer-events:none}
.ratings-chart svg:focus-visible{outline:2px solid var(--amber-ink);outline-offset:-2px}
.ratings-chart #rating-chart-readout{font-size:13px;min-height:1.5em;margin:3px 0 0}
.ratings-chart .chart-note{font-size:12px;margin:5px 0 0}
.ratings summary{cursor:pointer;font-weight:650}
.ratings #rating-summary{font-weight:650}
"""


SCRIPT = """
<script>
(() => {
  const find = id => document.getElementById(id);
  const games = JSON.parse(find('rating-data').textContent);
  const platform = find('rating-platform');
  const cutoff = find('rating-cutoff');
  const changes = find('rating-changes');
  const previous = find('rating-prev');
  const next = find('rating-next');
  const pageSize = 40;
  const fmt = new Intl.NumberFormat('en-US');
  let page = 0;

  const chart = find('rating-chart');
  const range = find('rating-chart-range');
  const readout = find('rating-chart-readout');
  const dayMs = 86400000;
  const milestoneStart = Date.parse('2019-01-01');
  const rankLabel = rank => rank < 0 ? `${-rank}K` : `${rank}D`;
  const elapsedLabel = days => `${fmt.format(days)} day${days === 1 ? '' : 's'}`;
  const milestoneLabel = ({rank, game, elapsed}) =>
    `(${game.day}, ${rankLabel(rank)}, ${fmt.format(game.total)} games, ${elapsedLabel(elapsed)})`;
  const monthLabel = new Intl.DateTimeFormat('en', {month: 'short', year: 'numeric', timeZone: 'UTC'});
  const series = {Yike: new Map(), Fox: new Map()};
  const dailyTotals = new Map();
  for (const game of games) {
    dailyTotals.set(Date.parse(game.day), game.total);
    if (game.rank_value === null) continue;
    const day = series[game.platform].get(game.day);
    series[game.platform].set(game.day, {
      date: game.day, time: Date.parse(game.day), rank: game.rank, value: game.rank_value,
      changes: (day ? day.changes : 0) + Number(Boolean(game.previous))
    });
  }

  const firstInBand = new Map();
  for (const game of games) {
    const time = Date.parse(game.day);
    if (game.rank_value === null || time < milestoneStart) continue;
    // A fractional rank such as 1.9K belongs to the 1K band.
    const rank = Math.trunc(game.rank_value);
    if (!rank || firstInBand.has(rank)) continue;
    firstInBand.set(rank, {rank, game, time, elapsed: (time - milestoneStart) / dayMs});
  }
  const milestones = Array.from(firstInBand.values()).sort((a, b) => a.rank - b.rank);

  function svg(tag, attrs, parent, label) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (label) node.textContent = label;
    parent.appendChild(node);
    return node;
  }

  function drawChart() {
    chart.replaceChildren();
    if (!games.length) {
      readout.textContent = 'No ranked games in the local archives.';
      return;
    }
    const end = Date.parse(games[games.length - 1].day);
    const months = Number(range.value);
    const cutoff = new Date(end);
    cutoff.setUTCDate(1);
    cutoff.setUTCMonth(cutoff.getUTCMonth() - months);
    const monthEnd = new Date(Date.UTC(cutoff.getUTCFullYear(), cutoff.getUTCMonth() + 1, 0));
    cutoff.setUTCDate(Math.min(new Date(end).getUTCDate(), monthEnd.getUTCDate()));
    const start = months ? Math.max(Date.parse(games[0].day), +cutoff) : Date.parse(games[0].day);
    const visible = Object.entries(series).map(([name, points]) => [
      name, Array.from(points.values()).filter(point => point.time >= start)
    ]);
    const visibleMilestones = milestones.filter(milestone => milestone.time >= start);
    const ranks = visible.flatMap(([, points]) => points.map(point => point.value));
    ranks.push(...visibleMilestones.map(milestone => milestone.rank));
    if (!ranks.length) {
      readout.textContent = 'No ranked games in this time range.';
      return;
    }

    const width = Math.max(260, Math.round(chart.clientWidth));
    const firstRank = Math.floor(Math.min(...ranks)), lastRank = Math.ceil(Math.max(...ranks));
    // Put 1K and 1D one step apart. There is no rank zero between them.
    const level = rank => rank > 0 ? rank - 1 : rank;
    const min = level(firstRank) - .55, max = level(lastRank) + .55;
    const left = 46, right = width - 60, top = 21;
    const bottom = top + Math.max(279, Math.ceil((max - min) * 24));
    const height = bottom + 34;
    const span = Math.max(dayMs, end - start);
    const x = time => left + (right - left) * (time - start) / span;
    const y = rank => top + (bottom - top) * (max - level(rank)) / (max - min);
    const countPoints = Array.from(dailyTotals).filter(([time]) => time >= start);
    const before = games.findIndex(game => Date.parse(game.day) >= start);
    const idealStep = Math.max(1, (games.length - before) / 5);
    const unit = 10 ** Math.floor(Math.log10(idealStep));
    const countStep = [1, 2, 5, 10].find(step => step * unit >= idealStep) * unit;
    const countMin = Math.floor(before / countStep) * countStep;
    const countMax = Math.ceil(games.length / countStep) * countStep;
    const countY = count => top + (bottom - top) * (countMax - count) / (countMax - countMin);
    chart.style.height = `${height}px`;
    chart.setAttribute('viewBox', `0 0 ${width} ${height}`);
    svg('rect', {x: left, y: top, width: right - left, height: bottom - top, rx: 7, class: 'plot'}, chart);

    for (let rank = firstRank; rank <= lastRank; rank++) {
      if (!rank) continue;
      const yy = y(rank);
      const gridline = rank === 1 || rank % 5 === 0 ? 'gridline' : 'gridline minor-gridline';
      svg('line', {x1: left, x2: right, y1: yy, y2: yy, class: gridline}, chart);
      svg('text', {x: left - 8, y: yy + 4, 'text-anchor': 'end'}, chart, rankLabel(rank));
    }

    const yearly = span > 730 * dayMs;
    const step = yearly
      ? 12 * Math.max(1, Math.ceil(span / (365 * dayMs) * 62 / (right - left)))
      : Math.max(1, Math.ceil(span / (30 * dayMs) * 78 / (right - left)));
    const tick = new Date(start);
    tick.setUTCDate(1);
    if (yearly) tick.setUTCMonth(0);
    if (yearly && +tick < start) tick.setUTCMonth(tick.getUTCMonth() + 12);
    let lastLabelX = -Infinity;
    for (; +tick <= end; tick.setUTCMonth(tick.getUTCMonth() + step)) {
      const xx = x(Math.max(+tick, start));
      const labelX = Math.max(36, Math.min(width - 36, xx));
      if (labelX - lastLabelX < (yearly ? 38 : 66)) continue;
      lastLabelX = labelX;
      svg('line', {x1: xx, x2: xx, y1: top, y2: bottom, class: 'gridline'}, chart);
      svg('text', {x: labelX, y: bottom + 21, 'text-anchor': 'middle'},
          chart, yearly ? String(tick.getUTCFullYear()) : monthLabel.format(tick));
    }

    svg('text', {x: width - 5, y: top - 7, 'text-anchor': 'end', class: 'count-axis cumulative'},
      chart, 'Cumulative games');
    svg('line', {x1: right, x2: right, y1: top, y2: bottom, class: 'count-tick cumulative'}, chart);
    for (let count = countMin; count <= countMax; count += countStep) {
      const yy = countY(count);
      svg('line', {x1: right, x2: right + 5, y1: yy, y2: yy, class: 'count-tick cumulative'}, chart);
      svg('text', {x: right + 8, y: yy + 4, class: 'count-axis cumulative'}, chart, fmt.format(count));
    }
    let countPath = `M${left} ${countY(before)}`;
    for (const [time, total] of countPoints) {
      countPath += `H${x(time).toFixed(2)}V${countY(total).toFixed(2)}`;
    }
    svg('path', {d: countPath, class: 'series cumulative'}, chart);

    const byDate = new Map(countPoints.map(([time]) => [time, []]));
    for (const [name, points] of visible) {
      const css = name.toLowerCase();
      let path = '';
      let previousPoint;
      for (const point of points) {
        const xx = x(point.time).toFixed(2), yy = y(point.value).toFixed(2);
        const gap = !previousPoint || point.time - previousPoint.time > 45 * dayMs;
        path += gap ? `M${xx} ${yy}` : name === 'Fox' ? `H${xx}V${yy}` : `L${xx} ${yy}`;
        if (gap) svg('circle', {cx: xx, cy: yy, r: 2.8, class: `endpoint ${css}`}, chart);
        previousPoint = point;
        byDate.get(point.time).push([name, point]);
      }
      svg('path', {d: path, class: `series ${css}`}, chart);
      if (previousPoint) svg('circle', {
        cx: x(previousPoint.time), cy: y(previousPoint.value), r: 3.4, class: `endpoint ${css}`
      }, chart);
    }

    const markers = new Map();
    for (const milestone of visibleMilestones) {
      const {rank, game, time} = milestone;
      const xx = x(time), yy = y(rank), css = game.platform.toLowerCase();
      const marker = svg('circle', {cx: xx, cy: yy, r: 5, class: `milestone ${css}`}, chart);
      markers.set(marker, milestone);
      if (width >= 600) {
        const label = svg('text', {y: yy + 4, class: `milestone-date ${css}`},
          chart, milestoneLabel(milestone));
        const alignLeft = xx - left >= label.getComputedTextLength() + 10;
        label.setAttribute('x', xx + (alignLeft ? -10 : 10));
        label.setAttribute('text-anchor', alignLeft ? 'end' : 'start');
      }
    }

    const days = Array.from(byDate.keys()).sort((a,b) => a-b);
    const overlay = svg('g', {'aria-hidden': 'true', 'pointer-events': 'none'}, chart);
    const dateLabel = time => new Date(time).toISOString().slice(0, 10);
    const idle = `${dateLabel(start)} to ${dateLabel(end)} · Hover over the chart to inspect a date.`;
    let selectedDay = -1;
    readout.textContent = idle;

    function inspect(index) {
      if (index === selectedDay) return;
      selectedDay = index;
      const time = days[index], xx = x(time);
      overlay.replaceChildren();
      svg('line', {x1: xx, x2: xx, y1: top, y2: bottom, class: 'guide'}, overlay);
      const labels = byDate.get(time).map(([name, point]) => {
        svg('circle', {cx: xx, cy: y(point.value), r: 5, class: `inspection ${name.toLowerCase()}`}, overlay);
        const changes = point.changes ? ` (${point.changes} rank change${point.changes === 1 ? '' : 's'})` : '';
        return `${name} ${point.rank}${changes}`;
      });
      const total = dailyTotals.get(time);
      svg('circle', {cx: xx, cy: countY(total), r: 5, class: 'inspection cumulative'}, overlay);
      readout.textContent = [dateLabel(time), ...labels, `${fmt.format(total)} cumulative games`].join(' · ');
    }

    chart.onpointermove = event => {
      const milestone = markers.get(event.target);
      if (milestone) {
        const {game} = milestone;
        selectedDay = -1;
        overlay.replaceChildren();
        readout.textContent = `${milestoneLabel(milestone)} · ${game.platform} ${game.rank}`;
        return;
      }
      const box = chart.getBoundingClientRect();
      const px = (event.clientX - box.left) * width / box.width;
      const time = start + span * (px - left) / (right - left);
      const nearest = days.reduce((best, day, index) =>
        Math.abs(day - time) < Math.abs(days[best] - time) ? index : best, 0);
      inspect(nearest);
    };
    chart.onpointerleave = () => {
      selectedDay = -1;
      overlay.replaceChildren();
      readout.textContent = idle;
    };
    chart.onkeydown = event => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      event.preventDefault();
      const index = selectedDay < 0 ? 0 : selectedDay + (event.key === 'ArrowRight' ? 1 : -1);
      inspect(Math.max(0, Math.min(days.length - 1, index)));
    };
  }

  range.addEventListener('change', drawChart);
  let chartWidth = chart.clientWidth;
  drawChart();
  new ResizeObserver(() => {
    if (chartWidth === chart.clientWidth) return;
    chartWidth = chart.clientWidth;
    drawChart();
  }).observe(chart);

  function addRow(body, values, changed = false) {
    const row = body.insertRow();
    if (changed) row.className = 'changed';
    for (const value of values) row.insertCell().textContent = value;
    return row;
  }

  const milestoneRows = find('rating-milestones');
  for (const {rank, game, elapsed} of milestones) {
    addRow(milestoneRows, [game.day, rankLabel(rank), fmt.format(game.total),
      elapsedLabel(elapsed), game.platform, game.rank]);
  }
  if (!milestones.length) {
    const cell = milestoneRows.insertRow().insertCell();
    cell.colSpan = 6;
    cell.textContent = 'No rank milestones in the local archives.';
  }

  function render() {
    const selected = games.filter(game => (!platform.value || game.platform === platform.value) &&
                                         (!cutoff.value || game.day <= cutoff.value));
    const entries = selected.filter(game => !changes.checked || game.previous).reverse();
    const numberOfPages = Math.ceil(entries.length / pageSize);
    previous.disabled = page === 0;
    next.disabled = page + 1 >= numberOfPages;
    find('rating-position').textContent = numberOfPages ? `Page ${page + 1} of ${numberOfPages}` : 'No matches';
    const changeCount = selected.filter(game => game.previous).length;
    const latest = new Map();
    for (const game of selected) latest.set(game.platform, game);
    const ranks = Array.from(latest, ([name, game]) =>
      `${name} ${game.rank || 'rank unavailable'} on ${game.day}`).join(' · ');
    find('rating-summary').textContent = `${fmt.format(selected.length)} archived games` +
      (cutoff.value ? ` through ${cutoff.value}` : '') +
      ` · ${fmt.format(changeCount)} recorded rank changes` + (ranks ? ` · Latest: ${ranks}` : '');
    const body = find('rating-rows');
    body.replaceChildren();
    for (const game of entries.slice(page * pageSize, (page + 1) * pageSize)) {
      const transition = game.previous ? `${game.previous} → ${game.rank}` : '—';
      const row = addRow(body, [game.played_at, game.platform, game.total, game.number,
        game.rank || '—', transition, game.color, game.opponent, game.result, game.id], !!game.previous);
      if (game.previous) row.cells[5].className = 'rank-change';
      if (game.photo) row.cells[9].title = game.photo;
    }
    if (!entries.length) {
      const cell = body.insertRow().insertCell();
      cell.colSpan = 10;
      cell.textContent = 'No archived games match these filters.';
    }

    const months = new Map();
    for (const game of selected) {
      const month = game.day.slice(0, 7);
      if (!months.has(month)) months.set(month, {count: 0, last: {}});
      const entry = months.get(month);
      entry.count += 1;
      entry.total = game[platform.value ? 'number' : 'total'];
      entry.last[game.platform] = game.rank;
    }
    const monthly = find('rating-months');
    monthly.replaceChildren();
    for (const [month, entry] of Array.from(months).reverse()) {
      addRow(monthly, [month, entry.count, entry.total, entry.last.Yike || '—', entry.last.Fox || '—']);
    }
  }

  for (const control of [platform, cutoff, changes]) {
    control.addEventListener('change', () => { page = 0; render(); });
  }
  previous.addEventListener('click', () => { page -= 1; render(); });
  next.addEventListener('click', () => { page += 1; render(); });
  render();
})();
</script>
"""


def ratings_page(embed=False):
    archives, unreadable = load_ratings()
    games = sorted((game for history in archives.values() for game in history),
                   key=lambda g: (g["day"], g["platform"], g["number"]))
    for number, game in enumerate(games, 1):
        game["total"] = number
        game["rank_value"] = _rank_value(game["rank"])
    payload = json.dumps(games, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    back = "" if embed else "<a class='back' href='/'>&larr; Back to dashboard</a>"
    keys = "".join(_platform_summary(platform, archives[platform]) for platform in PLATFORMS)
    warning = f"<p>{unreadable} archive files could not be read.</p>" if unreadable else ""
    return _page("Games and Ratings Review", f"""
<div class='hero'>{back}<h1>Games and Ratings Review</h1>
<p class='sub'>Your Yike and Fox game archives, with each platform's rank history.</p></div>
<main class='ratings'>
<section class='card ratings-chart'>
<div class='card-h'><h2>Rating history</h2>
<div class='ratings-controls'><label>Chart range <select id='rating-chart-range'>
<option value='0'>Full history</option><option value='12'>Last 12 months</option>
<option value='3'>Last 3 months</option></select></label></div></div>
<div class='ratings-keys'>{keys}
<div class='ratings-key cumulative'><strong>Cumulative games</strong> <span>{len(games):,} total</span>
<small>Yike + Fox &middot; right axis</small></div></div>
<div class='ratings-scroll'><svg id='rating-chart' viewBox='0 0 1000 350' role='img' tabindex='0'
aria-label='Yike and Fox rank history and cumulative games. Use the arrow keys to inspect archived dates.'
aria-describedby='rating-chart-readout'></svg></div>
<p id='rating-chart-readout' aria-live='polite'></p>
<p class='chart-note'>Circles mark the first recorded game in each rank band. Hover over one for
the source platform and recorded rank. Lines show the last recorded rank on each play date, with breaks
after gaps longer than 45 days. Each platform uses its own rating scale. The blue step line
shows cumulative games through the end of each date and uses the right axis.</p>
</section>
<section class='card'>
<h2>Rank milestones</h2>
<p>Elapsed time starts on January 1, 2019. Cumulative games include both platforms through
the milestone game. Fractional ranks belong to their whole-number band, for example 1.9K
counts as 1K. Each milestone uses a game actually recorded in that band.</p>
<div class='ratings-scroll'><table>
<thead><tr><th>First recorded</th><th>Rank</th><th>Cumulative games</th>
<th>Elapsed since Jan 1, 2019</th><th>Platform</th><th>Recorded rank</th></tr></thead>
<tbody id='rating-milestones'></tbody></table></div>
</section>
<section class='card'>
<h2>Game history</h2>
<div class='ratings-controls'>
<label>Platform <select id='rating-platform'><option value=''>Both platforms</option>
<option>Yike</option><option>Fox</option></select></label>
<label>Through <input type='date' id='rating-cutoff'></label>
<label><input type='checkbox' id='rating-changes'> Rank changes only</label>
</div>
<p id='rating-summary' aria-live='polite'></p>{warning}
<div class='ratings-scroll'><table>
<thead><tr><th>Played</th><th>Platform</th><th>Total #</th><th>Platform #</th><th>Rank</th>
<th>Rank change</th><th>Color</th><th>Opponent</th><th>Result</th><th>Game ID / source</th></tr></thead>
<tbody id='rating-rows'></tbody></table></div>
<div class='ratings-nav'>
<button id='rating-prev' type='button'>Previous</button><span id='rating-position'></span>
<button id='rating-next' type='button'>Next</button>
</div></section>
<section class='card'>
<details><summary>Monthly counts and last recorded ranks</summary>
<div class='ratings-scroll'><table>
<thead><tr><th>Month</th><th>Games</th><th>Cumulative</th><th>Yike rank</th><th>Fox rank</th></tr></thead>
<tbody id='rating-months'></tbody></table></div>
</details></section>
<section class='card'><h2>How ranks are recorded</h2>
<p>Highlighted game rows mark the first recorded game at a different rank from the preceding
game on that platform, including decimal changes on Yike. The first archived game on each
platform establishes its starting rank.</p>
<p>Ranks come from the side you played in each original SGF or Fox history screenshot. Yike and Fox use separate
scales. These are local archives, so gaps may contain unrecorded games or changes.
The SGFs give no separate promotion or demotion timestamp.</p>
<p>Sources: the Yike archive in Documents and the original numbered Fox SGFs under
My games, including nested batches. The Fox history screenshots add games with AM/PM
precision. Overlapping records use the SGF when available.</p>
<p>Fox times come from the game IDs and are shown in China Standard Time. Yike uses
the SGF date and orders games on the same date by game ID. Fox screenshot games keep their
list order and appear before timed SGFs within the same half day. When both platforms have
games on the same date, combined row numbers use platform order within that date.</p>
</section></main>
<script id='rating-data' type='application/json'>{payload}</script>{SCRIPT}
""", CSS)

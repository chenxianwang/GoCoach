"""Reusable SVG chart building blocks and client-side data blobs."""

import json
from pathlib import Path

from .constants import PHASES, PHASE_COLOR, PHASE_LABEL, PTS_BLUNDER, WR_BLUNDER
from .data import esc, parse_date


# ---- text measurement -------------------------------------------------------
# SVG has no way to measure text before it is laid out, so the phase-mean row
# used to be built on a fixed 74px slot per entry. "Middlegame 2.44" needs ~91,
# so the long labels ran into the next entry ("Middlegame 2.44Yose 3.78").
# Approximating the advance width per character fixes it for any label: the
# estimate only has to be close, since erring high just leaves a little more air.
_NARROW = set(".,:;'|!iljtfrI ")     # ~0.30 em
_WIDE = set("mMWw@")                 # ~0.87 em
_CAPS = set("ABCDEFGHJKLNOPQRSTUVXYZ")   # ~0.68 em (M and W are in _WIDE)


def text_width(s, size, bold=False):
    """Approximate rendered width of `s` at `size` px, in px."""
    w = 0.0
    for ch in str(s):
        if ch in _NARROW:
            w += 0.30
        elif ch in _WIDE:
            w += 0.87
        elif ch in _CAPS:
            w += 0.68
        else:
            w += 0.55
    return w * size * (1.06 if bold else 1.0)


# ---- per-game data embedded for the JS date-range filter --------------------

def _games_data_js(chron):
    """Compact per-game records (oldest->newest) the in-page JS uses to
    recompute the overview cards/charts/histogram for any date range.
    Each phase carries raw [n, sum_points_lost, n_blunders_pts, n_blunders_wr]
    so move-weighted pooled averages can be recomputed client-side."""
    rows = []
    for g in chron:
        d = parse_date(g)
        won = g.get("won")
        ph = {}
        allm = g.get("all_user_moves", [])
        for phase in PHASES:
            sub = allm if phase == "overall" else [
                m for m in allm if m.get("phase") == phase]
            n = len(sub)
            loss = sum((m.get("points_lost", 0) or 0) for m in sub)
            nbp = sum(1 for m in sub
                      if (m.get("points_lost", 0) or 0) >= PTS_BLUNDER)
            nbw = sum(1 for m in sub
                      if (m.get("winrate_lost", 0) or 0) >= WR_BLUNDER)
            nbe = sum(1 for m in sub
                      if (m.get("points_lost", 0) or 0) >= PTS_BLUNDER
                      or (m.get("winrate_lost", 0) or 0) >= WR_BLUNDER)
            ph[phase] = [n, loss, nbp, nbw, nbe]
        # per-move [points_lost, winrate_lost%] for move-level distribution plots
        pm = [[round(m.get("points_lost", 0) or 0, 1),
               round((m.get("winrate_lost", 0) or 0) * 100, 1)]
              for m in allm]
        rows.append({
            "d": d.isoformat() if d else None,
            "w": 1 if won is True else (0 if won is False else -1),
            "mv": len(g.get("moves", [])),
            "expected": (sum(1 for c, move in g["moves"] if c == g.get("user_color") and move.lower() != "pass")
                         if g.get("moves") and g.get("user_color") in ("B", "W")
                         else None),
            "p": ph,
            "pm": pm,
        })
    return json.dumps(rows, ensure_ascii=False, separators=(",", ":"))


def _date_filter_bar():
    """Shared date-range control inserted at the top of every module. All bars
    are kept in sync by the GR JS module (they share class names)."""
    return (
        "<div class='datebar'>"
        "<span class='navlbl' style='width:auto'>Date range</span>"
        "<input type='date' class='dffrom' "
        "onchange=\"GR.manual(this)\">"
        "<span class='dfsep'>—</span>"
        "<input type='date' class='dfto' "
        "onchange=\"GR.manual(this)\">"
        "<button class='navbtn dfp' data-days='30' "
        "onclick=\"GR.preset(30,this)\">Last 30 days</button>"
        "<button class='navbtn dfp' data-days='90' "
        "onclick=\"GR.preset(90,this)\">Last 90 days</button>"
        "<button class='navbtn dfp on dfreset' data-days='all' "
        "onclick=\"GR.preset(null,this)\">All</button>"
        "</div>")


# ---- trend chart (multi-series line) ---------------------------------------

def trend_chart(title, labels, series, ylabel, width=760, height=250,
                tip_labels=None, avg_overrides=None):
    """series: list of (name, color, [values aligned with labels, None=gap]).

    labels     -- short x-axis tick text (e.g. game number 1,2,3...).
    tip_labels -- richer text shown in the hover tooltip (e.g. "Game 3  06-18");
                  falls back to `labels` when not given.
    """
    tips = tip_labels or labels
    pad_l, pad_r, pad_t, pad_b = 46, 14, 54, 50
    n = len(labels)
    allv = [v for _, _, vals in series for v in vals if v is not None]
    ymax = max(allv) * 1.18 if allv and max(allv) > 0 else 1.0

    def px(i):
        if n <= 1:
            return (pad_l + width - pad_r) / 2
        return pad_l + i * (width - pad_l - pad_r) / (n - 1)

    def py(v):
        return pad_t + (1 - v / ymax) * (height - pad_t - pad_b)

    p = [f'<svg viewBox="0 0 {width} {height}" width="100%" '
         f'preserveAspectRatio="xMidYMid meet" '
         f'style="background:#fff;border:1px solid #e3e3e3;border-radius:8px">']
    p.append(f'<text x="{pad_l}" y="20" font-size="14" font-weight="700" '
             f'fill="#1a202c">{esc(title)}</text>')

    # per-phase averages, in the title band (top-right) so each phase's typical
    # level reads at a glance without hovering. Laid out as one horizontal row,
    # above the plot, so it never overlaps the curves. Colour-matched.
    avgs = []
    for si, (sname, scolor, svals) in enumerate(series):
        if avg_overrides is not None and si < len(avg_overrides):
            # caller supplies the headline (move-weighted) figure as a string so
            # the chart's phase mean matches the overview cards exactly.
            txt = avg_overrides[si]
        else:
            nums = [v for v in svals if v is not None]
            av = (sum(nums) / len(nums)) if nums else 0.0
            txt = f"{av:.1f}"
        avgs.append((sname, scolor, txt))
    # Each entry is measured rather than given a fixed slot -- see text_width.
    lead_w = text_width("phase mean", 9.5) + 10
    entry_ws = [11 + text_width(f"{sname} {txt}", 10) for sname, _, txt in avgs]
    gap = 14
    row_w = lead_w + sum(entry_ws) + gap * max(0, len(entry_ws) - 1)
    ax = max(pad_l, width - pad_r - row_w)
    # If the row would run into the title, drop it onto its own line underneath
    # rather than letting the two collide. Still above the plot (pad_t = 54).
    ay = 20
    if ax < pad_l + text_width(title, 14, bold=True) + 12:
        ay = 38
    p.append(f'<text x="{ax:.1f}" y="{ay}" font-size="9.5" fill="#aaa" '
             f'font-weight="600">phase mean</text>')
    ax += lead_w
    for (sname, scolor, txt), ew in zip(avgs, entry_ws):
        p.append(f'<circle cx="{ax+3:.1f}" cy="{ay-3:.1f}" r="3" '
                 f'fill="{scolor}"/>')
        p.append(f'<text x="{ax+11:.1f}" y="{ay}" font-size="10" '
                 f'fill="#444">{esc(sname)} {esc(txt)}</text>')
        ax += ew + gap

    # y gridlines + labels
    for k in range(5):
        yval = ymax * k / 4
        y = py(yval)
        p.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width-pad_r}" '
                 f'y2="{y:.1f}" stroke="#eee"/>')
        p.append(f'<text x="{pad_l-6}" y="{y+3:.1f}" font-size="10" '
                 f'text-anchor="end" fill="#888">{yval:.1f}</text>')
    p.append(f'<text x="12" y="{pad_t-30}" font-size="10" fill="#888">'
             f'{esc(ylabel)}</text>')

    # x ticks (sequence numbers are short -> render horizontally centered)
    step = max(1, n // 12)
    for i in range(0, n, step):
        x = px(i)
        p.append(f'<text x="{x:.1f}" y="{height-pad_b+16:.1f}" font-size="10" '
                 f'fill="#888" text-anchor="middle">{esc(labels[i])}</text>')

    # series (each wrapped in a toggleable group keyed by index)
    for si, (name, color, vals) in enumerate(series):
        p.append(f'<g class="tser" data-si="{si}">')
        seg = []
        for i, v in enumerate(vals):
            if v is None:
                _flush_segment(p, seg, color)
                seg = []
            else:
                seg.append((px(i), py(v)))
        _flush_segment(p, seg, color)
        for i, v in enumerate(vals):
            if v is not None:
                p.append(f'<circle cx="{px(i):.1f}" cy="{py(v):.1f}" r="2.6" '
                         f'fill="{color}"/>')
                # larger transparent hit area so the value is easy to hover;
                # data-tip is read by the floating tooltip script.
                tip = f"{name} &middot; {tips[i]}: {v}"
                p.append(f'<circle class="pt" cx="{px(i):.1f}" '
                         f'cy="{py(v):.1f}" r="9" fill="transparent" '
                         f'data-tip="{esc(tip)}"></circle>')
        p.append('</g>')

    # legend — click an entry to show/hide that series.
    lx = pad_l
    ly = height - 8
    for si, (name, color, _) in enumerate(series):
        w = 20 + len(name) * 6.6
        p.append(f'<g class="tleg" data-si="{si}" '
                 f'onclick="toggleSeries(this)" style="cursor:pointer">')
        p.append(f'<rect x="{lx-2:.1f}" y="{ly-11:.1f}" width="{w:.1f}" '
                 f'height="16" fill="transparent"/>')
        p.append(f'<line x1="{lx}" y1="{ly-4}" x2="{lx+16}" y2="{ly-4}" '
                 f'stroke="{color}" stroke-width="2.5"/>')
        p.append(f'<text x="{lx+20}" y="{ly}" font-size="10" fill="#444">'
                 f'{esc(name)}</text>')
        p.append('</g>')
        lx += 26 + len(name) * 6.4
    p.append("</svg>")
    return "".join(p)


def _flush_segment(parts, seg, color):
    if len(seg) >= 2:
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
        parts.append(f'<polyline fill="none" stroke="{color}" '
                     f'stroke-width="2" points="{pts}"/>')


def moves_hist_svg(counts, width=760, height=260, bin_size=20):
    """Histogram of game length (total moves), binned into 20-move buckets."""
    counts = [c for c in counts if c and c > 0]
    if not counts:
        return ""
    pad_l, pad_r, pad_t, pad_b = 46, 14, 40, 46
    lo = (min(counts) // bin_size) * bin_size
    hi = ((max(counts) // bin_size) + 1) * bin_size
    nbins = max(1, (hi - lo) // bin_size)
    bins = [0] * nbins
    for c in counts:
        idx = min(nbins - 1, (c - lo) // bin_size)
        bins[idx] += 1
    ymax = max(bins) if bins else 1
    yscale = (ymax * 1.18) or 1
    avg = sum(counts) / len(counts)

    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    bw = plot_w / nbins

    def py(v):
        return pad_t + (1 - v / yscale) * plot_h

    p = [f'<svg viewBox="0 0 {width} {height}" width="100%" '
         f'preserveAspectRatio="xMidYMid meet" '
         f'style="background:#fff;border:1px solid #e3e3e3;border-radius:8px">']
    p.append(f'<text x="{pad_l}" y="20" font-size="14" font-weight="700" '
             f'fill="#1a202c">Game length distribution</text>')
    # y gridlines + labels
    for k in range(5):
        yval = yscale * k / 4
        y = py(yval)
        p.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width-pad_r}" '
                 f'y2="{y:.1f}" stroke="#eee"/>')
        p.append(f'<text x="{pad_l-6}" y="{y+3:.1f}" font-size="10" '
                 f'text-anchor="end" fill="#888">{yval:.0f}</text>')
    p.append(f'<text x="12" y="{pad_t-18}" font-size="10" fill="#888">games</text>')
    # bars
    for i, c in enumerate(bins):
        x = pad_l + i * bw
        y = py(c)
        h = (pad_t + plot_h) - y
        b0 = lo + i * bin_size
        b1 = b0 + bin_size
        tip = f"{b0}-{b1} moves: {c} game(s)"
        p.append(f'<rect x="{x+1.5:.1f}" y="{y:.1f}" width="{bw-3:.1f}" '
                 f'height="{max(0,h):.1f}" fill="#4c6ef5" fill-opacity="0.82" '
                 f'rx="2" data-tip="{esc(tip)}"></rect>')
        if c > 0:
            p.append(f'<text x="{x+bw/2:.1f}" y="{y-4:.1f}" font-size="10" '
                     f'fill="#444" text-anchor="middle">{c}</text>')
        # x tick at left edge of each bar
        p.append(f'<text x="{x:.1f}" y="{height-pad_b+15:.1f}" font-size="9.5" '
                 f'fill="#888" text-anchor="middle">{b0}</text>')
    # final right edge tick
    p.append(f'<text x="{pad_l+plot_w:.1f}" y="{height-pad_b+15:.1f}" '
             f'font-size="9.5" fill="#888" text-anchor="middle">{hi}</text>')
    # average line
    ax = pad_l + ((avg - lo) / (hi - lo)) * plot_w
    ax = max(pad_l, min(pad_l + plot_w, ax))
    p.append(f'<line x1="{ax:.1f}" y1="{pad_t:.1f}" x2="{ax:.1f}" '
             f'y2="{pad_t+plot_h:.1f}" stroke="#e8590c" stroke-width="1.6" '
             f'stroke-dasharray="5 4"/>')
    p.append(f'<text x="{ax+4:.1f}" y="{pad_t+12:.1f}" font-size="10" '
             f'fill="#e8590c" font-weight="700">mean {avg:.0f}</text>')
    p.append(f'<text x="{pad_l}" y="{height-8}" font-size="10" fill="#888">'
             f'x-axis: total moves per game ({bin_size} moves per bin)</text>')
    p.append("</svg>")
    return "".join(p)


def metric_hist_svg(values, title, bin_size, x_note, thresh=None,
                    thresh_label=None, cap=None, pct=False, color="#4c6ef5",
                    width=760, height=260):
    """Move-level distribution histogram of a float metric (points lost / winrate
    drop) across every analysed move.  `cap` clamps a long tail into an overflow
    bin; `thresh` draws the blunder threshold line.  y-axis counts moves."""
    vals = [v for v in values if v is not None]
    if not vals:
        return ""
    mean = sum(vals) / len(vals)
    if cap is not None:
        vals = [min(v, cap) for v in vals]
        hi = cap
    else:
        hi = (int(max(vals) / bin_size) + 1) * bin_size
    lo = 0.0
    nbins = max(1, int((hi - lo) / bin_size + 0.5))
    bins = [0] * nbins
    for v in vals:
        idx = int((v - lo) / bin_size)
        if idx < 0:
            idx = 0
        if idx >= nbins:
            idx = nbins - 1
        bins[idx] += 1
    ymax = max(bins) or 1
    yscale = ymax * 1.18 or 1
    pad_l, pad_r, pad_t, pad_b = 46, 14, 40, 46
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    bw = plot_w / nbins

    def fmt(v):
        s = f"{v:.0f}" if abs(v - round(v)) < 1e-9 else f"{v:.1f}"
        return s + ("%" if pct else "")

    def py(v):
        return pad_t + (1 - v / yscale) * plot_h

    def px(v):  # value -> x
        x = pad_l + ((v - lo) / (hi - lo)) * plot_w
        return max(pad_l, min(pad_l + plot_w, x))

    p = [f'<svg viewBox="0 0 {width} {height}" width="100%" '
         f'preserveAspectRatio="xMidYMid meet" '
         f'style="background:#fff;border:1px solid #e3e3e3;border-radius:8px">']
    p.append(f'<text x="{pad_l}" y="20" font-size="14" font-weight="700" '
             f'fill="#1a202c">{esc(title)}</text>')
    for k in range(5):
        yval = yscale * k / 4
        y = py(yval)
        p.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width-pad_r}" '
                 f'y2="{y:.1f}" stroke="#eee"/>')
        p.append(f'<text x="{pad_l-6}" y="{y+3:.1f}" font-size="10" '
                 f'text-anchor="end" fill="#888">{yval:.0f}</text>')
    p.append(f'<text x="12" y="{pad_t-18}" font-size="10" fill="#888">moves</text>')
    # frequency-polygon / area curve through the bin centres
    base = pad_t + plot_h
    pts = [(pad_l + (i + 0.5) * bw, py(bins[i])) for i in range(nbins)]
    area = (f"M {pts[0][0]:.1f},{base:.1f} "
            + " ".join(f"L {x:.1f},{y:.1f}" for x, y in pts)
            + f" L {pts[-1][0]:.1f},{base:.1f} Z")
    p.append(f'<path d="{area}" fill="{color}" fill-opacity="0.16"/>')
    p.append('<path d="M ' + " L ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
             + f'" fill="none" stroke="{color}" stroke-width="2" '
             f'stroke-linejoin="round"/>')
    # x ticks
    step = max(1, nbins // 10)
    for i in range(0, nbins + 1, step):
        xx = pad_l + i * bw
        p.append(f'<text x="{xx:.1f}" y="{height-pad_b+15:.1f}" font-size="9" '
                 f'fill="#888" text-anchor="middle">{fmt(lo + i * bin_size)}</text>')
    p.append(f'<text x="{pad_l+plot_w:.1f}" y="{height-pad_b+15:.1f}" '
             f'font-size="9" fill="#888" text-anchor="middle">'
             f'{fmt(hi)}{"+" if cap is not None else ""}</text>')
    # threshold line (the blunder line)
    if thresh is not None and lo <= thresh <= hi:
        tx = px(thresh)
        p.append(f'<line x1="{tx:.1f}" y1="{pad_t:.1f}" x2="{tx:.1f}" '
                 f'y2="{pad_t+plot_h:.1f}" stroke="#e03131" stroke-width="1.4" '
                 f'stroke-dasharray="4 3"/>')
        if thresh_label:
            p.append(f'<text x="{tx+4:.1f}" y="{pad_t+24:.1f}" font-size="10" '
                     f'fill="#e03131" font-weight="700">{esc(thresh_label)}</text>')
    # mean line
    mx = px(mean)
    p.append(f'<line x1="{mx:.1f}" y1="{pad_t:.1f}" x2="{mx:.1f}" '
             f'y2="{pad_t+plot_h:.1f}" stroke="#e8590c" stroke-width="1.6" '
             f'stroke-dasharray="5 4"/>')
    p.append(f'<text x="{mx+4:.1f}" y="{pad_t+12:.1f}" font-size="10" '
             f'fill="#e8590c" font-weight="700">mean {fmt(mean)}</text>')
    p.append(f'<text x="{pad_l}" y="{height-8}" font-size="10" fill="#888">'
             f'{esc(x_note)}</text>')
    p.append("</svg>")
    return "".join(p)


def _date_filter_js(chron):
    """The global GR module: shared date-range state, synced date bars, and a
    full client-side recompute of the overview cards / 4 trend charts /
    histogram for the selected range (JS ports of trend_chart & moves_hist)."""
    data = _games_data_js(chron)
    meta = json.dumps({
        "phases": PHASES,
        "labels": [PHASE_LABEL[p] for p in PHASES],
        "colors": [PHASE_COLOR[p] for p in PHASES],
    }, ensure_ascii=False, separators=(",", ":"))
    source = Path(__file__).parent / "static" / "date_filter.js"
    js = "<script>\n" + source.read_text(encoding="utf-8") + "</script>"
    return js.replace("__GAMES__", data).replace("__META__", meta)


def game_wr_chart(g, marks=(), width=760, height=210):
    """One game's win rate from the user's side, with its blunders marked.

    Used by the Blunder Set once its filters have narrowed the cards down to a
    single game: the curve is the context the cropped diagrams cannot give you —
    whether a blunder threw the game or merely dented a won position.

    `marks` is a list of `(move_number, card_id, tooltip)`.  Each dot carries the
    card's id so the practice filter can hide the ones it has filtered out; the
    chart has to mark exactly what is on screen, or it misreports the filter.
    """
    tl = [t for t in g.get("timeline", [])
          if t.get("black_winrate") is not None
          and t.get("move_number") is not None]
    if len(tl) < 2:
        return ""                      # unanalysed or a stub — no curve to draw
    flip = g.get("user_color") != "B"
    xs = [t["move_number"] for t in tl]
    ys = [(1.0 - t["black_winrate"]) if flip else t["black_winrate"] for t in tl]
    x0, x1 = min(xs), max(xs)
    span = (x1 - x0) or 1
    pad_l, pad_r, pad_t, pad_b = 40, 14, 12, 28
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b

    def px(mv):
        return pad_l + (mv - x0) / span * pw

    def py(v):
        return pad_t + (1 - v) * ph

    p = [f'<svg viewBox="0 0 {width} {height}" width="100%" '
         f'preserveAspectRatio="xMidYMid meet" '
         f'style="background:#fff;border:1px solid #e3e3e3;border-radius:8px">']
    # Winning half tinted green, losing half red, so "above the line" reads
    # without consulting the axis.
    p.append(f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph/2:.1f}" '
             f'fill="#2f855a" fill-opacity="0.05"/>')
    p.append(f'<rect x="{pad_l}" y="{pad_t+ph/2:.1f}" width="{pw}" '
             f'height="{ph/2:.1f}" fill="#c53030" fill-opacity="0.05"/>')
    for k in range(5):
        v = k / 4
        y = py(v)
        p.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width-pad_r}" '
                 f'y2="{y:.1f}" stroke="{"#b7a98f" if k == 2 else "#eee"}"'
                 + (' stroke-dasharray="3 3"' if k == 2 else '') + '/>')
        p.append(f'<text x="{pad_l-6}" y="{y+3:.1f}" font-size="10" '
                 f'text-anchor="end" fill="#888">{v*100:.0f}%</text>')

    step = max(1, len(tl) // 12)
    for i in range(0, len(tl), step):
        p.append(f'<text x="{px(xs[i]):.1f}" y="{height-pad_b+15:.1f}" '
                 f'font-size="10" fill="#888" text-anchor="middle">{xs[i]}</text>')
    p.append(f'<text x="{width-pad_r}" y="{height-4}" font-size="9.5" '
             f'fill="#aaa" text-anchor="end">move number</text>')

    pts = [(px(mv), py(v)) for mv, v in zip(xs, ys)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    p.append(f'<polyline fill="none" stroke="#2d3748" stroke-width="1.6" '
             f'stroke-linejoin="round" points="{line}"/>')

    # Blunder markers: a red square, the same "this is the move you played"
    # convention the card diagrams use.
    wr_at = dict(zip(xs, ys))
    for mv, card_id, tip in marks:
        if mv is None:
            continue
        v = wr_at.get(mv)
        if v is None:                  # not on the curve — snap to the nearest ply
            near = min(xs, key=lambda t: abs(t - mv))
            v = wr_at[near]
        x, y = px(mv), py(v)
        p.append(f'<g class="wrmk" data-go="{esc(card_id)}" '
                 f'style="cursor:pointer">')
        p.append(f'<rect x="{x-3.5:.1f}" y="{y-3.5:.1f}" width="7" height="7" '
                 f'fill="#e02424" stroke="#fff" stroke-width="1.2"/>')
        p.append(f'<circle class="pt" cx="{x:.1f}" cy="{y:.1f}" r="10" '
                 f'fill="transparent" data-tip="{esc(tip)}"></circle>')
        p.append('</g>')
    p.append("</svg>")
    return "".join(p)


def all_games_wr_section(curves):
    """Every game's win-rate curve on one pair of axes, plus their average.

    The per-game score graphs further down say where a single game turned; this
    says what the games look like *as a group* -- whether you tend to lead early
    and hand it back, or start slow and grind.  Drawn client-side because the
    filters above it decide which games are in it: the chart has to show exactly
    the games that "Showing N game(s)" is counting, including the date range.

    `curves` is one record per game in page order -- the index is that game
    card's `data-gi`.  Win rates are whole percents from the user's own side.
    """
    if sum(1 for c in curves if len(c["w"]) > 1) < 2:
        return ""            # a single curve is not an overlay; its card has it
    js = r"""
<div class='wrall'>
  <div class='wrhd'>All games &middot; win-rate curves<span class='wrsub'
   id='wrAllSub'></span></div>
  <div id='wrAllBox'></div>
  <p class='wrft' id='wrAllNote'></p>
</div>
<script>
(function(){
  var C=__WRC__;
  var box=document.getElementById('wrAllBox');
  var sub=document.getElementById('wrAllSub');
  var note=document.getElementById('wrAllNote');
  if(!box) return;
  var W=880,H=300,PL=44,PR=16,PT=14,PB=30;
  var pw=W-PL-PR, ph=H-PT-PB;
  var COL={win:'#2f855a',loss:'#c53030',na:'#718096'};
  function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
  function pctl(a,f){ return a[Math.round(f*(a.length-1))]; }
  // KataGo's evaluation bounces from ply to ply in a fight -- at 300 visits one
  // reading can swing it 30 points -- and 35 raw curves stack up into a
  // hairball. A five-move centred average drops that jitter while keeping every
  // real cliff: at this scale a blunder is still a cliff three moves wide.
  function smooth(a,k){
    var o=[];
    for(var i=0;i<a.length;i++){
      var s=0,n=0;
      for(var j=Math.max(0,i-k);j<=Math.min(a.length-1,i+k);j++){ s+=a[j]; n++; }
      o.push(s/n);
    }
    return o;
  }
  // Cached on the record: it does not depend on which games are selected, and
  // every filter click redraws every curve.
  function wOf(c){ if(!c.s) c.s=smooth(c.w,2); return c.s; }
  // A curve carries one sample per analysed ply, so sample i sits at move
  // m0 + i*(m1-m0)/(n-1): exact for the usual unbroken timeline, and evenly
  // spread rather than wrong when the analysis skipped a ply.
  function mvAt(c,i){
    return c.w.length>1 ? c.m0+i*(c.m1-c.m0)/(c.w.length-1) : c.m0;
  }
  function valAt(c,m){
    if(m<c.m0||m>c.m1) return null;
    var i = (c.m1>c.m0) ? Math.round((m-c.m0)/(c.m1-c.m0)*(c.w.length-1)) : 0;
    return wOf(c)[i]/100;
  }
  function draw(sel){
    var gs=[];
    for(var k=0;k<sel.length;k++){
      var c=C[sel[k]];
      if(c && c.w && c.w.length>1) gs.push({gi:sel[k], c:c});
    }
    if(!gs.length){
      box.innerHTML="<p class='sub'>No games in this selection.</p>";
      if(sub) sub.textContent='';
      if(note) note.textContent='';
      return;
    }
    var maxMv=1, minMv=1e9;
    gs.forEach(function(g){
      if(g.c.m1>maxMv) maxMv=g.c.m1;
      if(g.c.m0<minMv) minMv=g.c.m0;
    });
    function px(mv){ return PL+mv/maxMv*pw; }
    function py(v){ return PT+(1-v)*ph; }
    var p=['<svg viewBox="0 0 '+W+' '+H+'" width="100%" '+
      'preserveAspectRatio="xMidYMid meet" style="background:#fff;'+
      'border:1px solid #e3e3e3;border-radius:8px">'];
    // Winning half tinted green, losing half red, the same as the single-game
    // curve on the Blunders page -- "above the line" reads without the axis.
    p.push('<rect x="'+PL+'" y="'+PT+'" width="'+pw+'" height="'+(ph/2).toFixed(1)+
      '" fill="#2f855a" fill-opacity="0.05"/>');
    p.push('<rect x="'+PL+'" y="'+(PT+ph/2).toFixed(1)+'" width="'+pw+'" height="'+
      (ph/2).toFixed(1)+'" fill="#c53030" fill-opacity="0.05"/>');
    for(var k=0;k<5;k++){
      var v=k/4, y=py(v);
      p.push('<line x1="'+PL+'" y1="'+y.toFixed(1)+'" x2="'+(W-PR)+'" y2="'+
        y.toFixed(1)+'" stroke="'+(k===2?'#b7a98f':'#eee')+'"'+
        (k===2?' stroke-dasharray="3 3"':'')+'/>');
      p.push('<text x="'+(PL-6)+'" y="'+(y+3).toFixed(1)+'" font-size="10" '+
        'text-anchor="end" fill="#888">'+(v*100)+'%</text>');
    }
    var step = maxMv>240?50:(maxMv>120?25:10);
    for(var mk=step;mk<maxMv;mk+=step){
      var gx=px(mk);
      p.push('<line x1="'+gx.toFixed(1)+'" y1="'+PT+'" x2="'+gx.toFixed(1)+
        '" y2="'+(PT+ph).toFixed(1)+'" stroke="#f2f2f2"/>');
      p.push('<text x="'+gx.toFixed(1)+'" y="'+(H-PB+15)+'" font-size="10" '+
        'fill="#888" text-anchor="middle">'+mk+'</text>');
    }
    p.push('<text x="'+(W-PR)+'" y="'+(H-4)+'" font-size="9.5" fill="#aaa" '+
      'text-anchor="end">move number</text>');
    // The individual games. Faint enough that sixty of them still read as one
    // shape, strong enough that three are followable.
    var op=Math.max(0.14, Math.min(0.55, 7/gs.length));
    gs.forEach(function(g){
      var c=g.c, w=wOf(c), pts=[];
      for(var i=0;i<w.length;i++)
        pts.push(px(mvAt(c,i)).toFixed(1)+','+py(w[i]/100).toFixed(1));
      p.push('<polyline class="pt wrl" data-gi="'+g.gi+'" data-tip="'+esc(c.t)+
        '" fill="none" stroke="'+(COL[c.r]||COL.na)+'" stroke-width="1.3" '+
        'stroke-opacity="'+op.toFixed(2)+'" stroke-linejoin="round" points="'+
        pts.join(' ')+'"/>');
    });
    // The integrated curve: the average over the games still running at that
    // move, with the middle half of them shaded.  It stops once fewer than
    // three games are left, so the tail cannot be one long game posing as a
    // trend -- and the games that run longest are exactly the close ones.
    var segs=[], cur=null, endMv=0;
    for(var m=minMv;m<=maxMv;m++){
      var vals=[];
      for(var j=0;j<gs.length;j++){
        var v2=valAt(gs[j].c,m);
        if(v2!=null) vals.push(v2);
      }
      if(vals.length>=3){
        vals.sort(function(a,b){ return a-b; });
        var s=0;
        for(var q=0;q<vals.length;q++) s+=vals[q];
        if(!cur){ cur=[]; segs.push(cur); }
        cur.push([m, s/vals.length, pctl(vals,0.25), pctl(vals,0.75)]);
        endMv=m;
      } else { cur=null; }
    }
    segs.forEach(function(sg){
      if(sg.length<2) return;
      var xs=sg.map(function(r){ return px(r[0]); });
      var mid=smooth(sg.map(function(r){ return r[1]; }),2);
      var lo=smooth(sg.map(function(r){ return r[2]; }),2);
      var hi=smooth(sg.map(function(r){ return r[3]; }),2);
      var up=[], dn=[];
      for(var i=0;i<xs.length;i++) up.push(xs[i].toFixed(1)+','+py(hi[i]).toFixed(1));
      for(var i=xs.length-1;i>=0;i--) dn.push(xs[i].toFixed(1)+','+py(lo[i]).toFixed(1));
      p.push('<path d="M '+up.concat(dn).join(' L ')+' Z" fill="#2d3748" '+
        'fill-opacity="0.09"/>');
      p.push('<polyline fill="none" stroke="#1a202c" stroke-width="2.6" '+
        'stroke-linejoin="round" points="'+xs.map(function(x,i){
          return x.toFixed(1)+','+py(mid[i]).toFixed(1); }).join(' ')+'"/>');
    });
    p.push('</svg>');
    box.innerHTML=p.join('');
    var nw=0, nl=0;
    gs.forEach(function(g){ if(g.c.r==='win') nw++; else if(g.c.r==='loss') nl++; });
    if(sub) sub.textContent=gs.length+' game'+(gs.length===1?'':'s')+
      ' · '+nw+'W – '+nl+'L';
    if(note) note.textContent='Every game above, on one pair of axes, as your '+
      'own win rate: green = a game you won, red = one you lost. The dark line '+
      'is the average across the games still being played at that move'+
      (endMv? ' (it stops at move '+endMv+', where fewer than three are left)':'')+
      ', and the grey band is the middle half of them. Above the dashed line '+
      'you are winning. Every curve is averaged over five moves so that this '+
      'many of them can be read at once -- the game cards below have each one '+
      'move by move. Hover a curve to see which game it is, click it to jump '+
      'to that game.';
  }
  box.addEventListener('click', function(e){
    var t=e.target;
    var gi=(t && t.getAttribute) ? t.getAttribute('data-gi') : null;
    if(gi===null) return;
    var card=document.querySelector("#page-games .game[data-gi='"+gi+"']");
    if(card) card.scrollIntoView({behavior:'smooth', block:'start'});
  });
  window.GWR={draw:draw};
  // Drawn once with everything, so the chart is never blank if the filter
  // script is not there; the filter redraws it with its own selection.
  var all=[];
  for(var i=0;i<C.length;i++) all.push(i);
  draw(all);
})();
</script>
"""
    return js.replace("__WRC__", json.dumps(curves, separators=(",", ":")))


def _traj_spark(w, won, width=200, height=54):
    """Small win-rate sparkline (user perspective, 0..1) with a 50% guide."""
    if not w:
        return ""
    pl, pr, pt, pb = 4, 4, 6, 6
    pw, ph = width - pl - pr, height - pt - pb
    n = len(w)
    col = "#2f855a" if won else "#c53030"

    def px(i):
        return pl + (i / (n - 1) * pw if n > 1 else pw / 2)

    def py(v):
        return pt + (1 - v) * ph
    pts = [(px(i), py(v)) for i, v in enumerate(w)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = (f"M {pts[0][0]:.1f},{pt+ph:.1f} "
            + " ".join(f"L {x:.1f},{y:.1f}" for x, y in pts)
            + f" L {pts[-1][0]:.1f},{pt+ph:.1f} Z")
    mid = py(0.5)
    p = [f'<svg viewBox="0 0 {width} {height}" width="100%" '
         f'preserveAspectRatio="none" style="display:block">']
    p.append(f'<rect x="0" y="{pt:.1f}" width="{width}" height="{ph/2:.1f}" '
             f'fill="#2f855a" fill-opacity="0.05"/>')
    p.append(f'<rect x="0" y="{mid:.1f}" width="{width}" height="{ph/2:.1f}" '
             f'fill="#c53030" fill-opacity="0.05"/>')
    p.append(f'<line x1="0" y1="{mid:.1f}" x2="{width}" y2="{mid:.1f}" '
             f'stroke="#b7a98f" stroke-width="1" stroke-dasharray="3 3"/>')
    p.append(f'<path d="{area}" fill="{col}" fill-opacity="0.10"/>')
    p.append(f'<polyline fill="none" stroke="{col}" stroke-width="1.8" '
             f'points="{line}"/>')
    p.append(f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="2.6" '
             f'fill="{col}"/>')
    p.append("</svg>")
    return "".join(p)

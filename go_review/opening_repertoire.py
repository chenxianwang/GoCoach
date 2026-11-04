"""Personal opening repertoire from saved analysis and SGFs; no engine calls."""

import argparse
import collections
import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path

import analyze
import import_lizzie
import sgfparse
from report.board import GoBoard, board_before, gtp_to_xy

ROUND_RE = re.compile(r"yehu_[34]d(?:_r\d+)?$")
LIMIT = 40
COLS = sgfparse.GTP_COLS


def identity(game):
    """Recognize the same complete game exported under different names."""
    payload = [game.get('board_size', 19), game.get('komi', 7.5),
               sorted(game.get('setup', [])), game.get('moves', []),
               game.get('user_color'), game.get('opponent') or
               game.get('pw' if game.get('user_color') == 'B' else 'pb', '')]
    # Identical very short records can be separate games on different days.
    if len(game.get('moves', [])) < 40:
        payload.append(str(game.get('date', ''))[:10])
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def load_corpus(project, user_names):
    """Include every round, preferring analysis over unanalysed duplicate SGFs."""
    project = Path(project)
    games, issues, raw_paths = {}, [], {}
    rounds = sorted({p.name for root in (project / 'go_review', project / 'My games')
                     for p in root.glob('yehu_*') if p.is_dir() and ROUND_RE.fullmatch(p.name)})
    filenames = {}

    def add(g, round_name, source):
        if not g.get('moves') or g.get('user_color') not in ('B', 'W'):
            issues.append(f"{round_name}/{g.get('filename', '?')}: no moves or user colour")
            return
        key = identity(g)
        previous = games.get(key)
        sources = set(previous.get('rounds', [])) if previous else set()
        sources.add(round_name)
        # A duplicate never contributes a second set of observations.
        if previous and len(previous.get('all_user_moves', [])) >= len(g.get('all_user_moves', [])):
            previous['rounds'] = sorted(sources)
        else:
            g = dict(g)
            g.update(id=key, rounds=sorted(sources), analysis_source=source)
            games[key] = g
        filenames[(round_name, g['filename'])] = key

    for round_name in rounds:
        for path in sorted((project / 'go_review' / round_name).glob('*.sgf.json')):
            try:
                g = json.loads(path.read_text(encoding='utf-8'))
                add(g, round_name, 'Saved KataGo review; search depth not recorded')
            except (ValueError, OSError) as e:
                issues.append(f'{round_name}/{path.name}: {type(e).__name__}')

    for round_name in rounds:
        for path in sorted((project / 'My games' / round_name).rglob('*.sgf')):
            if any(part.startswith('.') for part in path.parts):
                continue
            try:
                text = path.read_text(encoding='utf-8', errors='replace')
                has_analysis = 'LZ[' in text or 'LZOP[' in text
                known = filenames.get((round_name, path.name))
                if known:
                    if has_analysis:
                        raw_paths[known] = path
                    continue
                if has_analysis:
                    g, before, after, last = import_lizzie.extract_analysis(str(path))
                    g['user_color'] = sgfparse.detect_user_color(g, user_names)
                    if not g['user_color']:
                        issues.append(f'{round_name}/{path.name}: user not found')
                        continue
                    summary = import_lizzie.build_summary(g, before, after, last, {})
                    # Keep full available PV and visit evidence for this fresh import.
                    for m in summary['all_user_moves']:
                        candidates = before[m['move_number'] - 1]['cands']
                        if candidates:
                            m['best_pv'] = ' '.join(candidates[0]['pv'][:12])
                            m['best_visits'] = candidates[0]['visits']
                    add(summary, round_name, 'Embedded KataGo analysis in SGF')
                    raw_paths[identity(summary)] = path
                else:
                    g = sgfparse.parse_sgf(str(path))
                    g['user_color'] = sgfparse.detect_user_color(g, user_names)
                    g['opponent'] = g['pw'] if g['user_color'] == 'B' else g['pb']
                    g['all_user_moves'] = []
                    add(g, round_name, 'No saved analysis')
            except (ValueError, OSError, KeyError) as e:
                issues.append(f'{round_name}/{path.name}: {type(e).__name__}')
    return list(games.values()), rounds, issues, raw_paths


def transform(xy, size, symmetry):
    x, y = xy
    if symmetry >= 4:
        x = size - 1 - x
    for _ in range(symmetry % 4):
        x, y = size - 1 - y, x
    return x, y


def inverse(xy, size, symmetry):
    x, y = xy
    for _ in range(symmetry % 4):
        x, y = y, size - 1 - x
    if symmetry >= 4:
        x = size - 1 - x
    return x, y


def coord(xy, size=19):
    return f'{COLS[xy[0]]}{size - xy[1]}'


def mapped(move, size, symmetry, undo=False):
    xy = gtp_to_xy(move, size)
    if xy is None:
        return 'pass'
    return coord((inverse if undo else transform)(xy, size, symmetry), size)


def canonical(board, history=()):
    variants = []
    for symmetry in range(8):
        stones = tuple(sorted((*transform((x, y), board.size, symmetry), board.g[y][x])
                              for y in range(board.size) for x in range(board.size)
                              if board.g[y][x]))
        sequence = tuple((c, mapped(q, board.size, symmetry)) for c, q in history)
        variants.append((stones, sequence, symmetry))
    stones, sequence, symmetry = min(variants)
    return (stones, sequence), symmetry


def local_pattern(board, played, best, user_color):
    """7x7 corner shape, normalized by reflection. Global context stays separate."""
    a, b = gtp_to_xy(played, board.size), gtp_to_xy(best, board.size)
    if a is None or b is None:
        return None
    options = []
    for symmetry in range(8):
        pa, pb = transform(a, board.size, symmetry), transform(b, board.size, symmetry)
        if max(*pa, *pb) >= 7:
            continue
        stones = tuple(sorted((tx, ty, 'own' if v == (1 if user_color == 'B' else 2) else 'opp')
                              for y in range(board.size) for x in range(board.size)
                              if (v := board.g[y][x])
                              for tx, ty in [transform((x, y), board.size, symmetry)]
                              if tx < 7 and ty < 7))
        # Include the actual and suggested points so distinct decisions stay distinct.
        options.append((stones, pa, pb, symmetry))
    return min(options) if options else None


def family(board, played, best, color):
    local = local_pattern(board, played, best, color)
    if not local:
        return 'Side / centre decisions (whole-board context)'
    stones, a, b, _ = local
    lookup = {(x, y): c for x, y, c in stones}
    if lookup.get((3, 3)) == 'opp' and (a == (2, 2) or b == (2, 2)):
        return '3–3 invasion of a star-point corner'
    if lookup.get((3, 3)) == 'own' and lookup.get((2, 2)) == 'opp':
        return 'Defending a star-point corner after a 3–3 invasion'
    if (lookup.get((2, 3)) or lookup.get((3, 2))) and len(stones) <= 4:
        return 'Approach / enclosure around a 3–4 corner'
    if lookup.get((3, 3)) and len(stones) <= 4:
        return 'Approach / enclosure around a star-point corner'
    return 'Corner continuation / local shape'


def valid_evaluations(game):
    """Never infer zero loss for missing, non-finite, or misaligned evaluations."""
    seen = set()
    size = game.get('board_size', 19)
    for m in game.get('all_user_moves', []):
        n, loss = m.get('move_number'), m.get('points_lost')
        if (not isinstance(n, int) or n in seen or not 1 <= n <= min(LIMIT, len(game['moves']))
                or not isinstance(loss, (int, float)) or not math.isfinite(loss) or loss < 0):
            continue
        c, played = game['moves'][n - 1]
        if c != game['user_color'] or played.upper() != str(m.get('played', '')).upper():
            continue
        for q in (played, m.get('best')):
            xy = gtp_to_xy(q, size)
            if xy is None or not (0 <= xy[0] < size and 0 <= xy[1] < size):
                break
        else:
            seen.add(n)
            yield m


def _stats(observations):
    losses = [o['move']['points_lost'] for o in observations]
    return dict(n=len(losses), games=len({o['game']['id'] for o in observations}),
                mean_loss=round(sum(losses) / len(losses), 3),
                total_loss=round(sum(losses), 2),
                mistakes=sum(x >= 1 for x in losses),
                max_loss=round(max(losses), 2))


def _line(game, move):
    """Use only a legal prefix of the stored PV, never invent a continuation."""
    size, n = game.get('board_size', 19), move['move_number']
    b = board_before(game, n)
    pv = str(move.get('best_pv', '')).split()[:12]
    if not pv or pv[0].upper() != move['best'].upper():
        pv = [move['best']]
    line, history = [], {tuple(tuple(r) for r in b.g)}
    color = game['user_color']
    for q in pv:
        if q.lower() == 'pass':
            line.append([color, 'pass'])
        else:
            xy = gtp_to_xy(q, size)
            if xy is None or not (0 <= xy[0] < size and 0 <= xy[1] < size) or b.g[xy[1]][xy[0]]:
                break
            b.play(color, *xy)
            state = tuple(tuple(r) for r in b.g)
            if not b.g[xy[1]][xy[0]] or state in history:
                break
            history.add(state)
            line.append([color, q.upper()])
        color = 'W' if color == 'B' else 'B'
    return line


def _example(observation):
    g, m = observation['game'], observation['move']
    wr = m.get('winrate_lost')
    wr = wr if isinstance(wr, (int, float)) and math.isfinite(wr) else None
    return dict(game_id=g['id'], filename=g['filename'], rounds=g['rounds'],
                date=g.get('date', ''), opponent=g.get('opponent', ''),
                color=g['user_color'], board_size=g.get('board_size', 19),
                komi=g.get('komi', 7.5), setup=g.get('setup', []),
                prefix=g['moves'][:m['move_number'] - 1],
                move_number=m['move_number'], played=m['played'], best=m['best'],
                points_lost=m['points_lost'], winrate_lost=wr,
                pv=_line(g, m), best_visits=m.get('best_visits'),
                analysis_source=g['analysis_source'])


def _examples(representative, others):
    selected = [representative]
    for o in sorted(others, key=lambda o: -o['move']['points_lost']):
        if o['game']['id'] == representative['game']['id'] and o['move']['move_number'] == representative['move']['move_number']:
            continue
        selected.append(o)
        if len(selected) == 4:
            break
    return selected


def build_repertoire(games, rounds=None, issues=None):
    observations, per_round, excluded = [], {}, []
    eligible = [g for g in games if g.get('board_size', 19) == 19 and not g.get('setup')]
    excluded = [g['filename'] for g in games if g not in eligible]
    for g in eligible:
        for m in valid_evaluations(g):
            b = board_before(g, m['move_number'])
            stones, symmetry = canonical(b, g['moves'][:m['move_number'] - 1])
            local = local_pattern(b, m['played'], m['best'], g['user_color'])
            observations.append(dict(game=g, move=m, symmetry=symmetry,
                position=(g['user_color'], g.get('komi', 7.5), stones),
                local=(g['user_color'], g.get('komi', 7.5), local[:3]) if local else None,
                family=family(b, m['played'], m['best'], g['user_color'])))
    for round_name in rounds or sorted({r for g in games for r in g['rounds']}):
        gs = [g for g in games if round_name in g['rounds']]
        obs = [o for o in observations if round_name in o['game']['rounds']]
        expected = sum(c == g['user_color'] and q.lower() != 'pass'
                       for g in gs if g in eligible for c, q in g['moves'][:LIMIT])
        per_round[round_name] = dict(games=len(gs), evaluated=len(obs), expected=expected,
                                   mean_loss=_stats(obs)['mean_loss'] if obs else None)
    cards, profiles = [], {}
    for color in ('B', 'W'):
        sub = [o for o in observations if o['game']['user_color'] == color]
        positions, locals_, families = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
        for o in sub:
            positions[o['position']].append(o)
            if o['move']['move_number'] >= 5:
                locals_[o['local'] or o['position']].append(o)
                families[o['family']].append(o)
        skeleton = [(key, os) for key, os in positions.items()
                    if len({o['game']['id'] for o in os}) >= 3
                    and max(o['move']['move_number'] for o in os) <= 12]
        skeleton.sort(key=lambda pair: (-len(pair[1]), min(o['move']['move_number'] for o in pair[1])))
        for _, os in skeleton[:8]:
            representative = os[0]
            by_move = collections.defaultdict(list)
            for o in os:
                by_move[mapped(o['move']['played'], 19, o['symmetry'])].append(o)
            choices = [dict(move=mapped(q, 19, representative['symmetry'], undo=True),
                            **_stats(samples)) for q, samples in by_move.items()]
            choices.sort(key=lambda choice: -choice['n'])
            keep = [c for c in choices if c['n'] >= 3 and c['mean_loss'] <= 0.3 and c['max_loss'] < 1]
            example = _example(representative)
            examples = []
            for o in _examples(representative, os):
                e = _example(o)
                if keep:
                    normalized = mapped(keep[0]['move'], 19, representative['symmetry'])
                    e['keep_move'] = mapped(normalized, 19, o['symmetry'], undo=True)
                examples.append(e)
            example = examples[0]
            n = example['move_number']
            title = ('First corner' if n <= 2 else 'Second corner' if n <= 4 else representative['family'])
            cards.append(dict(kind='foundation', focus='foundation', color=color, title=title,
                stats=_stats(os), choices=choices, keep=keep[0]['move'] if keep else None,
                example=example, examples=examples,
                context='Equivalent whole-board positions under rotation/reflection; same colour and komi.'))

        def candidates(lower, upper):
            groups = []
            for os in locals_.values():
                os = [o for o in os if lower <= o['move']['move_number'] <= upper]
                errors = [o for o in os if o['move']['points_lost'] >= 0.5
                          and o['move']['best'].upper() != o['move']['played'].upper()]
                if errors:
                    groups.append((os, errors))
            # Repeated decisions take precedence over single-game tactical losses.
            return sorted(groups, key=lambda pair: (
                len({o['game']['id'] for o in pair[0]}) < 2,
                -sum(o['move']['points_lost'] for o in pair[1]), -len(pair[0])))

        late = candidates(25, 40)
        recurring = [pair for pair in late if len({o['game']['id'] for o in pair[0]}) >= 2][:2]
        supplemental = sorted([pair for pair in late if pair not in recurring],
                              key=lambda pair: -max(o['move']['points_lost'] for o in pair[1]))[:4 - len(recurring)]
        for focus, groups in [('repertoire', candidates(5, 24)[:8]),
                              ('early_fight', recurring + supplemental)]:
            for os, errors in groups:
                representative = max(errors, key=lambda o: o['move']['points_lost'])
                examples = [_example(o) for o in _examples(representative, errors)]
                cards.append(dict(kind='repair', focus=focus, color=color, title=representative['family'],
                    stats=_stats(os), keep=None, choices=[], example=_example(representative),
                    examples=examples,
                    context=('Matching 7×7 corner shape and decision; other stones may differ. '
                             'Use the full-board example before applying the line.' if representative['local']
                             else 'Equivalent whole-board positions and move histories under rotation/reflection.')))
        gs = [g for g in eligible if g['user_color'] == color]
        expected = sum(c == color and q.lower() != 'pass' for g in gs for c, q in g['moves'][:LIMIT])
        profiles[color] = dict(games=len(gs), analyzed_games=len({o['game']['id'] for o in sub}),
            expected=expected, stats=_stats(sub) if sub else dict(n=0, mean_loss=None, total_loss=0, mistakes=0),
            families=sorted([dict(name=name, **_stats(os)) for name, os in families.items()],
                            key=lambda f: -f['total_loss']),
            bands=[dict(name=name, **_stats(band)) for name, lower, upper in
                   [('First four moves', 1, 4), ('Opening continuations', 5, 24), ('Early fights', 25, 40)]
                   for band in [[o for o in sub if lower <= o['move']['move_number'] <= upper]] if band])
    for i, card in enumerate(cards):
        card['id'] = f"{card['color'].lower()}-{i + 1:02d}"
    return dict(version=1, opening_limit=LIMIT, rounds=per_round, games=len(games),
                evaluated_games=len({o['game']['id'] for o in observations}),
                excluded=excluded, issues=issues or [], profiles=profiles, cards=cards,
                sources=[dict(filename=g['filename'], rounds=g['rounds'], color=g['user_color'],
                              analysis_source=g['analysis_source'],
                              evaluated_opening=len(list(valid_evaluations(g)))) for g in games])


def sgf_escape(text):
    return str(text).replace('\\', '\\\\').replace(']', '\\]')


def enrich_lines(data, raw_paths):
    """Recover a longer PV and visits only when the saved first move still matches.

    Aggregate point losses remain the recorded review estimates. This function
    never makes an engine call and never replaces a repertoire move with a guess.
    """
    by_game = collections.defaultdict(list)
    for card in data['cards']:
        for e in card['examples']:
            if e['game_id'] in raw_paths:
                by_game[e['game_id']].append(e)
    for key, examples in by_game.items():
        try:
            g, before, _, _ = import_lizzie.extract_analysis(str(raw_paths[key]))
            g['user_color'] = examples[0]['color']
            if identity(g) != key:
                continue
            for e in examples:
                candidates = before[e['move_number'] - 1]['cands']
                if not candidates or candidates[0]['move'].upper() != e['best'].upper():
                    continue
                m = dict(move_number=e['move_number'], best=e['best'],
                         best_pv=' '.join(candidates[0]['pv'][:12]))
                e['pv'] = _line(g, m)
                e['best_visits'] = candidates[0]['visits']
        except (ValueError, OSError, KeyError, IndexError) as error:
            data['issues'].append(f"PV recovery {examples[0]['filename']}: {type(error).__name__}")
    for card in data['cards']:
        card['example'] = card['examples'][0]
    return data


def sgf_line(card, example=None):
    e = example or card['example']
    size = e['board_size']

    def node(color, move):
        xy = gtp_to_xy(move, size)
        q = '' if xy is None else chr(97 + xy[0]) + chr(97 + xy[1])
        return f';{color}[{q}]'

    comment = (f"{card['title']}. {'Black' if e['color'] == 'B' else 'White'} repertoire. "
               f"Source: {e['filename']} ({', '.join(e['rounds'])}). "
               f"Move {e['move_number']}: played {e['played']}, KataGo {e['best']}; "
               f"recorded loss {e['points_lost']:.2f} points. {card['context']} "
               "The KataGo variation is a stored PV, not a forced sequence.")
    root = f"(;GM[1]FF[4]CA[UTF-8]SZ[{size}]KM[{e['komi']}]C[{sgf_escape(comment)}]"
    for color, move in e['setup']:
        xy = gtp_to_xy(move, size)
        if xy:
            root += f"A{color}[{chr(97 + xy[0])}{chr(97 + xy[1])}]"
    root += ''.join(node(c, q) for c, q in e['prefix'])
    ai = (''.join(node(c, q) for c, q in e['pv']) + 'C[Stored KataGo continuation ends here.]'
          if e['pv'] else ';C[No legal stored continuation available.]')
    actual = node(e['color'], e['played']) + 'C[Your recorded move.]'
    keep = e.get('keep_move')
    foundation = '(' + node(e['color'], keep) + 'C[Repertoire foundation: repeated low-loss choice. No continuation is inferred.])' if keep else ''
    return root + foundation + '(' + ai + ')(' + actual + '))'


def write_repertoire(data, output):
    from opening_view import render, markdown
    output = Path(output)
    (output / 'lines').mkdir(parents=True, exist_ok=True)

    def write(path, text):
        # Readers see a complete artifact while a background refresh is running.
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.' + path.name, delete=False) as f:
            f.write(text)
            temporary = f.name
        try:
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    for card in data['cards']:
        write(output / 'lines' / (card['id'] + '.sgf'), sgf_line(card))
    for color, name in [('B', 'black'), ('W', 'white')]:
        write(output / (name + '.sgf'), '\n'.join(sgf_line(c) for c in data['cards'] if c['color'] == color))
    write(output / 'repertoire.json', json.dumps(data, ensure_ascii=False, indent=2))
    write(output / 'study_plan.md', markdown(data))
    page = output / 'index.html'
    write(page, render(data))
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    import appconfig
    names = appconfig.load_config().get('user_names', ['cxw1990'])
    games, rounds, issues, raw_paths = load_corpus(args.project, names)
    data = build_repertoire(games, rounds, issues)
    enrich_lines(data, raw_paths)
    path = write_repertoire(data, args.output or args.project / 'go_review' / 'opening_repertoire')
    print(f"Built {len(data['cards'])} repertoire cards from {data['evaluated_games']} analyzed / "
          f"{data['games']} unique games across {len(rounds)} rounds: {path}")


if __name__ == '__main__':
    main()

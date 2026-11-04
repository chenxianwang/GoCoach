"""Repertoire data integrity, legal export, and offline study interactions."""

import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import opening_repertoire as op
import opening_view
import import_lizzie
import sgfparse
from report.board import GoBoard, board_before, gtp_to_xy
from webapp import openings
from test_http import request


def game(index=0, symmetry=0):
    moves = [('B', 'Q16'), ('W', 'D16'), ('B', 'Q4'), ('W', 'D4'),
             ('B', 'C3'), ('W', 'C4'), ('B', 'D3'), ('W', 'E3'),
             ('B', ['G17', 'H17', 'J17'][index % 3])]
    evaluations = [dict(move_number=n, played=q, best=best, points_lost=loss,
                        winrate_lost=0.01, best_pv=f'{best} R17', phase='opening')
                   for n, q, best, loss in [(1, 'Q16', 'R16', .02), (3, 'Q4', 'Q4', .03),
                                            (5, 'C3', 'D3', 1.4), (7, 'D3', 'D3', 0)]]
    for m in evaluations:
        for key in ('played', 'best'):
            m[key] = op.mapped(m[key], 19, symmetry)
        m['best_pv'] = ' '.join(op.mapped(q, 19, symmetry) for q in m['best_pv'].split())
    g = dict(filename=f'fixture-{index}-{symmetry}.sgf', date='2026-10-01',
             opponent='Fixture', user_color='B', board_size=19, setup=[], komi=7.5,
             moves=[[c, op.mapped(q, 19, symmetry)] for c, q in moves],
             all_user_moves=evaluations, rounds=['yehu_3d'], analysis_source='Fixture analysis')
    g['id'] = op.identity(g)
    return g


def dataset():
    return op.build_repertoire([game(i) for i in range(3)], ['yehu_3d'])


def test_all_symmetries_invert_coordinates_and_keep_canonical_history():
    base = game()
    canonical, _ = op.canonical(board_before(base, 5), base['moves'][:4])
    for symmetry in range(8):
        transformed = game(symmetry=symmetry)
        assert op.canonical(board_before(transformed, 5), transformed['moves'][:4])[0] == canonical
        for x in range(19):
            for y in range(19):
                assert op.inverse(op.transform((x, y), 19, symmetry), 19, symmetry) == (x, y)


def test_foundations_preserve_common_low_loss_moves_and_examples_align():
    data = dataset()
    first = next(c for c in data['cards'] if c['example']['move_number'] == 1)
    assert first['keep'] == 'Q16'
    assert first['example']['best'] == 'R16'
    for card in data['cards']:
        assert card['example'] == card['examples'][0]
        assert card['stats']['games'] == 3
        if card['keep']:
            for example in card['examples']:
                b = GoBoard(19)
                for c, q in example['prefix']:
                    b.play(c, *gtp_to_xy(q, 19))
                x, y = gtp_to_xy(example['keep_move'], 19)
                assert b.g[y][x] == 0


def test_missing_misaligned_nonfinite_and_duplicate_evaluations_are_excluded():
    g = game()
    g['all_user_moves'] += [g['all_user_moves'][0],
                           dict(move_number=9, played='G17', best='K17', points_lost=float('nan')),
                           dict(move_number=4, played='D4', best='R4', points_lost=20),
                           dict(move_number=9, played='WRONG', best='R4', points_lost=20),
                           dict(move_number=9, played='G17', best='Z30', points_lost=20)]
    data = op.build_repertoire([g])
    assert data['profiles']['B']['expected'] == 5
    assert data['profiles']['B']['stats']['n'] == 4
    assert data['profiles']['B']['stats']['total_loss'] == 1.45
    assert data['profiles']['W']['stats']['mean_loss'] is None


def test_same_opening_is_not_a_duplicate_of_a_different_complete_game():
    assert op.identity(game(0)) != op.identity(game(1))
    g = copy.deepcopy(game())
    g['filename'] = 'another-export.sgf'
    assert op.identity(g) == op.identity(game())


def test_corpus_deduplicates_raw_exports_across_rounds_without_discarding_analysis(tmp_path):
    g = game()
    report = tmp_path / 'go_review' / 'yehu_3d'
    report.mkdir(parents=True)
    (report / 'one.sgf.json').write_text(json.dumps(g))
    for round_name in ('yehu_3d', 'yehu_4d_r5'):
        root = tmp_path / 'My games' / round_name
        root.mkdir(parents=True)
        nodes = ''.join(f';{c}[{chr(97+gtp_to_xy(q,19)[0])}{chr(97+gtp_to_xy(q,19)[1])}]' for c, q in g['moves'])
        (root / 'different-name.sgf').write_text('(;SZ[19]KM[7.5]PB[me]PW[Fixture]DT[2026-10-01]' + nodes + ')')
    corpus, rounds, issues, _ = op.load_corpus(tmp_path, ['me'])
    assert len(corpus) == 1 and not issues
    assert corpus[0]['rounds'] == ['yehu_3d', 'yehu_4d_r5']
    data = op.build_repertoire(corpus, rounds)
    assert data['profiles']['B']['stats']['n'] == 4
    assert data['rounds']['yehu_4d_r5']['evaluated'] == 4


def test_fresh_embedded_analysis_uses_after_position_and_keeps_visits(tmp_path):
    root = tmp_path / 'My games' / 'yehu_4d_r5' / 'Analyzed'
    root.mkdir(parents=True)
    # Root candidate says score 2; the resulting board says opponent score 1,
    # so the played move loses 3 points, not an invented zero.
    (root / 'fresh.sgf').write_text('(;SZ[19]KM[7.5]PB[me]PW[other]'
        'LZOP[move Q16 visits 900 winrate 6000 scoreMean 2 pv Q16 D16 Q4]'
        ';B[dd]LZ[move Q16 visits 700 winrate 5500 scoreMean 1 pv Q16 D4])')
    corpus, _, issues, _ = op.load_corpus(tmp_path, ['me'])
    assert not issues and len(corpus) == 1
    m = corpus[0]['all_user_moves'][0]
    assert m['points_lost'] == 3
    assert m['best_visits'] == 900
    assert op.build_repertoire(corpus)['profiles']['B']['stats']['n'] == 1


def test_setup_and_non_19_board_are_excluded_and_colours_stay_separate():
    normal = game()
    white = copy.deepcopy(normal)
    white.update(user_color='W', all_user_moves=[])
    white['id'] = op.identity(white)
    setup = copy.deepcopy(normal)
    setup['setup'] = [['B', 'K10']]
    small = copy.deepcopy(normal)
    small['board_size'] = 13
    data = op.build_repertoire([normal, white, setup, small])
    assert len(data['excluded']) == 2
    assert data['profiles']['B']['games'] == 1
    assert data['profiles']['W']['games'] == 1
    assert data['profiles']['W']['stats']['n'] == 0


def test_corner_groups_keep_the_exact_decision_but_do_not_pretend_global_context_matches():
    g1, g2 = game(), game(1)
    # Change distant support while leaving the local corner untouched.
    g2['moves'][2] = ['B', 'K10']
    g2['all_user_moves'] = [m for m in g2['all_user_moves'] if m['move_number'] == 5]
    g2['id'] = op.identity(g2)
    data = op.build_repertoire([g1, g2])
    repair = next(c for c in data['cards'] if c['kind'] == 'repair')
    assert repair['stats']['games'] == 2
    assert 'other stones may differ' in repair['context']
    assert repair['examples'][0]['prefix'] != repair['examples'][1]['prefix']


def test_pv_ends_before_an_occupied_point_and_sgf_exports_keep_separately(tmp_path):
    g = game()
    m = dict(move_number=5, best='D3', best_pv='D3 D16 F17')
    assert op._line(g, m) == [['B', 'D3']]
    data = dataset()
    page = op.write_repertoire(data, tmp_path)
    assert page.exists() and len(list((tmp_path / 'lines').glob('*.sgf'))) == len(data['cards'])
    for card in data['cards']:
        path = tmp_path / 'lines' / (card['id'] + '.sgf')
        parsed = sgfparse.parse_sgf(str(path))
        expected = card['example']['prefix'] + (
            [['B', card['example']['keep_move']]] if card['keep'] else card['example']['pv'])
        assert [list(m) for m in parsed['moves']] == [list(m) for m in expected]
        assert 'Your recorded move.' in path.read_text()


def test_repertoire_metadata_is_not_mistaken_for_a_per_game_report(tmp_path):
    op.write_repertoire(dataset(), tmp_path / 'opening_repertoire')
    normal = tmp_path / 'yehu_3d'
    normal.mkdir()
    (normal / 'fixture.sgf.json').write_text(json.dumps(game()))
    assert import_lizzie.list_report_dirs(str(tmp_path)) == [str(normal)]


def test_html_escapes_untrusted_game_text_and_live_links_have_a_base(tmp_path):
    data = dataset()
    data['cards'][0]['example']['filename'] = '</script><script>alert(1)</script>'
    page = op.write_repertoire(data, tmp_path)
    doc = page.read_text()
    assert '<script>alert(1)</script>' not in doc
    assert '\\u003c/script' in doc
    with patch.object(openings, 'opening_file', return_value=(doc.encode(), 'text/html')):
        rendered = openings.openings_page(embed=True)
    assert '<base href="/openings/">' in rendered
    assert 'rebuild-openings' in rendered


def test_generated_downloads_reject_traversal_and_symlink_escape(tmp_path):
    root = tmp_path / 'opening_repertoire'
    root.mkdir()
    (root / 'study_plan.md').write_text('safe')
    outside = tmp_path / 'private.md'
    outside.write_text('private')
    (root / 'black.sgf').symlink_to(outside)
    with patch.object(openings, 'HERE', str(tmp_path)):
        assert openings.opening_file('study_plan.md')[0] == b'safe'
        for name in ('../private.md', 'black.sgf', 'lines/../../private.md', 'config.json'):
            assert openings.opening_file(name) is None


def test_foreign_origin_cannot_trigger_rebuild_and_safe_gets_work():
    with patch('webapp.handler.JOBS.start') as start:
        assert request('POST', '/api/openings_build', {'Origin': 'https://foreign.example'})[0] == 403
        start.assert_not_called()
    with patch('webapp.handler.openings_page', return_value='viewer'):
        assert request('GET', '/openings/?embed=1', {}) == (200, 'viewer')
    with patch('webapp.handler.opening_file', return_value=(b'fixture', 'application/x-go-sgf')):
        assert request('GET', '/openings/lines/b-01.sgf', {}) == (200, b'fixture')


def test_offline_browser_replay_capture_and_study_controls():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is needed for offline browser interaction checks')
    data = dataset()
    script = (Path(op.__file__).parent / 'opening_static' / 'repertoire.js').read_text()
    harness = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const input=JSON.parse(fs.readFileSync(0,'utf8')),elements={};
class Element {
 constructor(){this.textContent='';this.value='all';this.children=[];this.dataset={};this.hidden=false;this.classList={toggle(){}};}
 appendChild(e){this.children.push(e);}
 set innerHTML(value){this.html=value;this.children=[];}
 get innerHTML(){return this.html||'';}
 querySelectorAll(){return [];}
}
const document={getElementById(id){return elements[id]||(elements[id]=new Element());},createElement(){return new Element();}};
document.getElementById('repertoire-data').textContent=JSON.stringify(input.data);
const context={document,window:{},console};vm.createContext(context);vm.runInContext(input.script,context);
assert(elements.board.innerHTML.includes('<svg'));assert(elements.answer.innerHTML.includes('Keep Q16'));
elements.next.onclick();assert(elements.progress.textContent.includes('Stored KataGo line'));
elements.position.onclick();assert(elements.progress.textContent.includes('Decision position'));
elements.quiz.onclick();assert(elements.answer.hidden);assert(elements.board.innerHTML.includes('board-hit'));
elements.reveal.onclick();assert(!elements.answer.hidden);assert(!elements['line-controls'].hidden);
elements.actual.onclick();elements.next.onclick();assert(elements.progress.textContent.includes('Your recorded move'));
elements.white.onclick();assert(elements.detail.hidden && !elements.empty.hidden);
const replay=context.window.OpeningBoard;
const capture=[['B','A2'],['W','B2'],['B','B1'],['W','pass'],['B','C2'],['W','pass'],['B','B3']];
assert(replay.board(5,[],capture)[3][1]===0);assert(replay.xy('I4',19)===null);assert(replay.xy('Z30',19)===null);
new vm.Script(input.script);
'''
    subprocess.run([node, '-e', harness], input=json.dumps(dict(data=data, script=script)),
                   text=True, capture_output=True, check=True, timeout=10)

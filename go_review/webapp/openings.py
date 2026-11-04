"""Serve and rebuild the cumulative personal opening repertoire."""

import re
from pathlib import Path

import opening_repertoire
from .config_jobs import _safe_cfg
from .paths import HERE
from .shell import _page


def opening_file(relative):
    """Only explicitly named generated artifacts may be downloaded."""
    if not (relative in ('index.html', 'study_plan.md', 'black.sgf', 'white.sgf', 'repertoire.json')
            or re.fullmatch(r'lines/[bw]-\d+\.sgf', relative)):
        return None
    root = (Path(HERE) / 'opening_repertoire').resolve()
    path = root / relative
    # Do not allow symlinks to escape the generated folder either.
    if root not in path.resolve().parents or not path.is_file():
        return None
    types = {'.html': 'text/html; charset=utf-8', '.md': 'text/markdown; charset=utf-8',
             '.sgf': 'application/x-go-sgf', '.json': 'application/json; charset=utf-8'}
    return path.read_bytes(), types[path.suffix]


REFRESH = '''<div style="padding:12px 24px;background:#eaece2;display:flex;gap:15px;align-items:center">
<button id="rebuild-openings">Refresh from all rounds</button><span id="build-status" aria-live="polite">Uses saved analysis. No engine call.</span></div>
<script>(function(){const button=document.getElementById('rebuild-openings'),status=document.getElementById('build-status');
function fail(e){status.textContent=e.message;button.disabled=false;}
button.onclick=async function(){button.disabled=true;status.textContent='Reading all rounds…';try{
const r=await fetch('/api/openings_build',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}),d=await r.json();
if(!r.ok)throw Error(d.error||'Build failed');
async function poll(){try{const response=await fetch('/api/job/'+encodeURIComponent(d.job)),job=await response.json();
if(!response.ok)throw Error(job.error||'Cannot read build status');
if(job.done){if(job.ok)location.reload();else fail(Error(job.text||'Build failed'));}
else setTimeout(poll,1000);}catch(e){fail(e);}}poll();}catch(e){fail(e);}};})();</script>'''


def openings_page(embed=False):
    result = opening_file('index.html')
    if result:
        doc = result[0].decode('utf-8').replace('<head>', '<head><base href="/openings/">', 1)
        if not embed:
            doc = doc.replace("href='../index.html'", "href='/'", 1)
        else:
            doc = doc.replace("<a class='back' href='../index.html'>← Reports</a>", '', 1)
        return doc.replace('<body>', '<body>' + REFRESH, 1)
    return _page('Opening repertoire', REFRESH +
                 '<main><h1>Your opening repertoire</h1><p>Build separate Black and White repertoires '
                 'from all yehu_3d and yehu_4d rounds. Use <b>Refresh from all rounds</b> above.</p></main>')


def do_build_openings(job):
    cfg = _safe_cfg()
    print('Reading saved reviews and SGFs from every yehu_3d / yehu_4d round…')
    games, rounds, issues, raw_paths = opening_repertoire.load_corpus(
        Path(HERE).parent, cfg.get('user_names', ['cxw1990']))
    data = opening_repertoire.build_repertoire(games, rounds, issues)
    print('Recovering available KataGo continuations and candidate visit counts…')
    opening_repertoire.enrich_lines(data, raw_paths)
    path = opening_repertoire.write_repertoire(data, Path(HERE) / 'opening_repertoire')
    from .static_export import write_static_index
    write_static_index()
    print(f"Built {len(data['cards'])} positions from {data['evaluated_games']} analyzed / "
          f"{data['games']} unique games. Saved {path}")

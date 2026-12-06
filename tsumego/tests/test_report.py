"""Exercise category resume bookmarks across navigation, filtering and reloads."""

import json
import shutil
import subprocess

import pytest

from tsumego.report import _drill_js


def test_resume_last_problem():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is needed for dashboard interaction checks")
    rows = [dict(qid=n, publicid=100+n, hidden=False, kind="trap")
            for n in range(1, 4)]
    kinds = {"trap": rows, "depth": [dict(rows[0], kind="depth")],
             "off_book": [], "timeout": []}
    script = _drill_js({"by_kind": kinds}, True).removeprefix("\n<script>")
    script = script.removesuffix("\n</script>\n")
    harness = r"""
const vm=require('vm'), assert=require('assert');
const source=JSON.parse(process.argv[1]);
function page(storage={}, blocked=false){
  const elements={}, listeners={};
  function el(){
    const classes=new Set();
    return {classList:{add:c=>classes.add(c), remove:c=>classes.delete(c),
      toggle(c,on){on?classes.add(c):classes.delete(c);}, contains:c=>classes.has(c)},
      setAttribute(k,v){this[k]=v;}, focus(){this.focused=true;},
      scrollIntoView(){this.scrolled=true;}};
  }
  ['drill','seen-reset','f-todo','f-done','f-all'].forEach(id=>elements[id]=el());
  Object.defineProperty(elements.drill,'innerHTML',{set(html){
    Object.keys(elements).forEach(id=>{if(id.startsWith('row-')) delete elements[id];});
    delete elements['resume-last'];
    if(html.includes('id="resume-last"')) elements['resume-last']=el();
    for(const m of html.matchAll(/<tr id="(row-\d+)"/g)) elements[m[1]]=el();
  }});
  const ctx={document:{getElementById:id=>elements[id]||null,
    querySelectorAll:s=>s==='#drill tr.current'
      ? Object.values(elements).filter(e=>e.classList.contains('current')) : [],
    addEventListener:(name,fn)=>listeners[name]=fn},
    localStorage:{getItem(k){if(blocked) throw Error('blocked');return storage[k]||null;},
      setItem(k,v){if(blocked) throw Error('blocked');storage[k]=v;}},
    fetch:()=>Promise.resolve({json:()=>Promise.resolve({ok:true})})};
  vm.createContext(ctx); vm.runInContext(source,ctx);
  function open(id,type='click',button=0,inDrill=true){
    const a={getAttribute:()=>String(id),closest:s=>s==='#drill'&&inDrill};
    listeners[type]({type,button,target:{closest:()=>a}});
  }
  return {ctx,elements,open};
}
(async()=>{
  const storage={}; let {ctx:c,elements:e,open}=page(storage);
  c.showKind('trap'); assert(e['resume-last'].disabled);
  open(101); open(102); open(101); // reopening an already coloured link counts
  assert.strictEqual(c.lastProblem('trap').qid,1);
  c.showKind('depth'); open(101);
  c.showKind('trap'); open(103,'auxclick',1);
  assert.strictEqual(c.lastProblem('trap').qid,3);
  assert.strictEqual(c.lastProblem('depth').qid,1); // shared qid, separate places
  open(102,'auxclick',2); // context menu is not an open
  open(102,'click',0,false); // summary table must not advance this bookmark
  assert.strictEqual(c.lastProblem('trap').qid,3);
  c.mark(2,true); await new Promise(resolve=>setImmediate(resolve));
  assert.strictEqual(c.lastProblem('trap').qid,2);
  assert(!e['row-2']); // Understood removes it from the todo filter
  c.resumeLast();
  assert.strictEqual(c.drillFilter,'all');
  assert(e['row-2'].focused && e['row-2'].scrolled);
  assert(e['row-2'].classList.contains('current'));
  assert.strictEqual(c.lastProblem('depth').qid,1);
  c.resetSeen(); assert.strictEqual(c.lastProblem('trap').qid,2);
  ({ctx:c,elements:e}=page(storage)); c.showKind('trap');
  assert.strictEqual(c.lastProblem('trap').qid,2); // persists after reload
  c.setDrillFilter('done'); c.resumeLast();
  assert.strictEqual(c.drillFilter,'all'); // saved todo row was hidden by Done
  c.showKind('off_book'); assert(e['resume-last'].disabled); c.resumeLast();
  // Old opened marks provide a useful initial place; removed saved rows are safe.
  ({ctx:c}=page({tsumego_seen:'[101,103]',tsumego_last_problem:'{"trap":999}'}));
  assert.strictEqual(c.lastProblem('trap').qid,3);
  for(const bad of ['not json','null','[]','"text"']){
    ({ctx:c,open}=page({tsumego_last_problem:bad}));
    c.showKind('trap'); open(101); assert.strictEqual(c.lastProblem('trap').qid,1);
  }
  ({ctx:c,open}=page({},true)); c.showKind('trap'); open(102); c.resumeLast();
  assert.strictEqual(c.lastProblem('trap').qid,2); // memory works if storage blocked
  c.fetch=()=>Promise.resolve({json:()=>Promise.resolve({ok:false})});
  c.mark(1,true); await new Promise(resolve=>setImmediate(resolve));
  assert.strictEqual(c.lastProblem('trap').qid,2); // failed saves do not advance
  let finish;
  c.fetch=()=>new Promise(resolve=>finish=()=>resolve({json:()=>Promise.resolve({ok:true})}));
  c.mark(3,true); c.showKind('depth'); finish();
  await new Promise(resolve=>setImmediate(resolve));
  assert.strictEqual(c.lastProblem('trap').qid,3); // save completes after switching
  assert.strictEqual(c.PROGRESS.depth,undefined);
  c.mark(1,true); c.showKind('depth'); finish();
  await new Promise(resolve=>setImmediate(resolve));
  assert.strictEqual(c.openKind,null); // closing a list while saving stays closed
  assert.strictEqual(c.lastProblem('depth').qid,1);
})().catch(e=>{console.error(e);process.exit(1);});
"""
    result = subprocess.run([node, "-e", harness, json.dumps(script)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

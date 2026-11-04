/* Offline study viewer. No network, engine or external libraries. */
(function () {
  'use strict';
  const data = JSON.parse(document.getElementById('repertoire-data').textContent);
  const cols = 'ABCDEFGHJKLMNOPQRST';
  const el = id => document.getElementById(id);
  const escape = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let color = 'B', selected = null, exampleIndex = 0, quiz = false, revealed = true, line = 'ai', step = 0;

  function xy(move, size) {
    if (!move || move.toLowerCase() === 'pass') return null;
    const x = cols.indexOf(move[0].toUpperCase()), y = size - Number(move.slice(1));
    return x >= 0 && x < size && Number.isInteger(y) && y >= 0 && y < size ? [x, y] : null;
  }
  function board(size, setup, moves) {
    const grid = Array.from({length:size}, () => Array(size).fill(0));
    const neighbors = (x,y) => [[x-1,y],[x+1,y],[x,y-1],[x,y+1]].filter(([a,b]) => a>=0 && b>=0 && a<size && b<size);
    function group(x,y) {
      const c = grid[y][x], stones = [], stack = [[x,y]], seen = new Set(), liberties = new Set();
      while (stack.length) {
        const [a,b] = stack.pop(), key = a+','+b;
        if (seen.has(key)) continue;
        seen.add(key); stones.push([a,b]);
        neighbors(a,b).forEach(([u,v]) => {
          if (!grid[v][u]) liberties.add(u+','+v);
          else if (grid[v][u] === c && !seen.has(u+','+v)) stack.push([u,v]);
        });
      }
      return {stones, liberties};
    }
    setup.forEach(([c,q]) => { const p=xy(q,size); if(p) grid[p[1]][p[0]]=c==='B'?1:2; });
    moves.forEach(([c,q]) => {
      const p=xy(q,size); if(!p) return;
      const [x,y]=p, value=c==='B'?1:2; grid[y][x]=value;
      neighbors(x,y).forEach(([u,v]) => {
        if(grid[v][u] && grid[v][u]!==value) {
          const g=group(u,v); if(!g.liberties.size) g.stones.forEach(([a,b])=>{grid[b][a]=0;});
        }
      });
      const own=group(x,y); if(!own.liberties.size) own.stones.forEach(([a,b])=>{grid[b][a]=0;});
    });
    return grid;
  }
  // Exposed for deterministic board-replay tests; the app itself uses the same functions.
  window.OpeningBoard = {xy, board};

  function filtered() { return data.cards.filter(c=>c.color===color && (quiz ? c.kind==='repair' : el('kind').value==='all' || c.kind===el('kind').value)); }
  function example() { return selected.examples[exampleIndex] || selected.example; }
  function sequence() {
    const e=example(), continuation=quiz && !revealed ? [] : line==='ai' ? e.pv : [[e.color,e.played]];
    return e.prefix.concat(continuation);
  }
  function metrics() {
    const p=data.profiles[color], s=p.stats;
    el('metrics').innerHTML=[
      [p.analyzed_games+' / '+p.games,'games with opening analysis'],
      [s.n+' / '+p.expected,'user opening moves evaluated'],
      [s.mean_loss===null?'—':s.mean_loss.toFixed(3),'points lost / evaluated move'],
      [s.mistakes,'moves losing ≥1 point']
    ].map(([n,label])=>'<div class="metric"><strong>'+n+'</strong><span>'+label+'</span></div>').join('');
  }
  function list() {
    metrics(); el('black').classList.toggle('active',color==='B'); el('white').classList.toggle('active',color==='W');
    el('quiz').textContent=quiz?'Exit practice':'Practice repairs'; el('quiz').classList.toggle('active',quiz);
    el('kind').disabled=quiz;
    const cs=filtered(); if(!cs.includes(selected)) selected=cs[0] || null;
    el('cards').innerHTML='';
    cs.forEach((c,i)=>{
      const button=document.createElement('button'); button.className='position-card'+(c===selected?' selected':'');
      button.innerHTML='<span class="type">'+(c.kind==='foundation'?'Foundation':c.focus==='early_fight'?'Early-fight study':c.stats.games>=2?'Recurring response':'Opening repair')+'</span><strong>'+(i+1)+'. '+escape(c.title)+'</strong><small>Before move '+c.example.move_number+' · '+c.stats.games+' game(s) · '+c.stats.n+' observations · '+c.stats.total_loss.toFixed(2)+' pts total loss</small>';
      button.onclick=()=>choose(c); el('cards').appendChild(button);
    });
    el('detail').hidden=!selected; el('empty').hidden=!!selected;
  }
  function choose(c) {
    selected=c; exampleIndex=0; revealed=!quiz; line='ai'; step=example().prefix.length;
    el('feedback').textContent=''; list(); detail();
  }
  function detail() {
    if(!selected) return;
    const c=selected, e=example();
    el('badge').textContent=(color==='B'?'Black':'White')+' · '+(c.kind==='foundation'?'Foundation':c.focus==='early_fight'?'Early-fight study':c.stats.games>=2?'Recurring response':'Single-game repair');
    el('title').textContent=c.title; el('context').textContent=c.context;
    el('question').textContent=quiz&&!revealed ? 'Your move. Choose the stored KataGo first move on the board.' : c.kind==='foundation'?'Keep a familiar, low-loss foundation.':'Study this decision before your next game.';
    el('reveal').hidden=!quiz||revealed; el('answer').hidden=quiz&&!revealed; el('line-controls').hidden=quiz&&!revealed;
    el('answer').innerHTML=(c.keep ? '<p class="answer-move">Keep '+escape(e.keep_move)+'</p><p class="muted">'+escape(c.choices.find(x=>x.move===c.keep).n)+' observations of this move in equivalent positions.</p>' : '')+
      '<p class="answer-move">KataGo: '+escape(e.best)+'</p><div class="measure">You played <b>'+escape(e.played)+'</b>, losing <b>'+e.points_lost.toFixed(2)+' points</b>'+
      (typeof e.winrate_lost==='number'?' · '+(e.winrate_lost*100).toFixed(1)+' percentage-point win-rate drop':'')+'.</div>'+
      '<p class="muted">'+e.pv.length+' stored continuation moves'+(e.best_visits?' · '+e.best_visits+' visits for this candidate':' · search depth not recorded')+'. Use the arrows to replay. Green ring: stored suggestion. Red square: your move.</p>';
    if(c.kind==='foundation') {
      el('answer').innerHTML+='<p class="muted">Observed choices (main example’s orientation): '+c.choices.map(x=>escape(x.move)+' × '+x.n+' · mean '+x.mean_loss.toFixed(3)+' pts').join('; ')+'.</p>';
    }
    el('ai').classList.toggle('active',line==='ai'); el('actual').classList.toggle('active',line==='actual');
    const select=el('example'); select.innerHTML='';
    c.examples.forEach((x,i)=>{const option=document.createElement('option'); option.value=i; option.textContent=(i+1)+'. '+x.date+' · '+x.rounds.join(', ')+(quiz&&!revealed?'':' · '+x.points_lost.toFixed(2)+' pts'); select.appendChild(option);});
    select.value=exampleIndex;
    el('source').textContent=e.filename+' · '+e.analysis_source;
    el('sgf').href='lines/'+c.id+'.sgf'; el('sgf').hidden=exampleIndex!==0;
    draw();
  }
  function draw() {
    const e=example(), size=e.board_size, moves=sequence(); step=Math.min(step,moves.length);
    const grid=board(size,e.setup,moves.slice(0,step)), cell=28, pad=34, side=pad*2+(size-1)*cell;
    const at=n=>pad+n*cell;
    let svg='<svg viewBox="0 0 '+side+' '+side+'" role="img" aria-label="Go board before move '+(step+1)+'"><rect x="15" y="15" width="'+(side-30)+'" height="'+(side-30)+'" rx="7" fill="#e4be80"/>';
    for(let i=0;i<size;i++){
      svg+='<path d="M '+at(0)+' '+at(i)+' H '+at(size-1)+' M '+at(i)+' '+at(0)+' V '+at(size-1)+'" stroke="#6d593d" stroke-width=".7"/>';
      svg+='<text x="'+at(i)+'" y="12" font-size="11" text-anchor="middle" fill="#5b604f">'+cols[i]+'</text><text x="8" y="'+(at(i)+4)+'" font-size="11" text-anchor="middle" fill="#5b604f">'+(size-i)+'</text>';
    }
    [3,9,15].forEach(x=>[3,9,15].forEach(y=>{svg+='<circle cx="'+at(x)+'" cy="'+at(y)+'" r="2.5" fill="#6d593d"/>';}));
    const last=step ? xy(moves[step-1][1],size) : null;
    for(let y=0;y<size;y++)for(let x=0;x<size;x++)if(grid[y][x]){
      const black=grid[y][x]===1;
      svg+='<circle cx="'+at(x)+'" cy="'+at(y)+'" r="12.8" fill="'+(black?'#202522':'#fffdf5')+'" stroke="'+(black?'#111':'#817965')+'" stroke-width=".8"/>';
      if(last&&last[0]===x&&last[1]===y)svg+='<circle cx="'+at(x)+'" cy="'+at(y)+'" r="3.5" fill="'+(black?'#eee':'#222')+'"/>';
    }
    if(revealed&&step===e.prefix.length){
      const best=xy(e.best,size), actual=xy(e.played,size);
      if(best)svg+='<circle cx="'+at(best[0])+'" cy="'+at(best[1])+'" r="12" fill="none" stroke="#167441" stroke-width="3"/>';
      if(actual)svg+='<rect x="'+(at(actual[0])-10)+'" y="'+(at(actual[1])-10)+'" width="20" height="20" fill="none" stroke="#c3493b" stroke-width="2.5"/>';
    }
    if(quiz&&!revealed&&step===e.prefix.length)for(let y=0;y<size;y++)for(let x=0;x<size;x++)if(!grid[y][x]){
      const q=cols[x]+(size-y);
      svg+='<circle class="board-hit" data-coord="'+q+'" tabindex="0" role="button" aria-label="Play '+q+'" cx="'+at(x)+'" cy="'+at(y)+'" r="13" fill="transparent"/>';
    }
    el('board').innerHTML=svg+'</svg>';
    el('board').querySelectorAll('.board-hit').forEach(hit=>{
      const attempt=()=>{
        if(hit.dataset.coord===e.best.toUpperCase()) { el('feedback').textContent='Matched the stored suggestion. Replay the line, then recall it again tomorrow.'; revealed=true; detail(); }
        else el('feedback').textContent=hit.dataset.coord+' differs from the stored first move. That alone does not establish its value. Try again or reveal the suggestion.';
      };
      hit.onclick=attempt; hit.onkeydown=event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();attempt();}};
    });
    const nextColor=step<moves.length?moves[step][0]:step?moves[step-1][0]==='B'?'W':'B':e.color;
    el('turn').textContent=(nextColor==='B'?'● Black':'○ White')+' to play · move '+(step+1);
    el('progress').textContent=step===e.prefix.length?'Decision position: move '+e.move_number:step<e.prefix.length?'Original opening · after move '+step:(line==='ai'?'Stored KataGo line':'Your recorded move')+' · '+(step-e.prefix.length)+' / '+(moves.length-e.prefix.length);
    el('step').max=moves.length; el('step').value=step; el('prev').disabled=step===0; el('next').disabled=step===moves.length;
  }
  el('black').onclick=()=>{color='B';selected=null;list();if(selected)choose(selected);};
  el('white').onclick=()=>{color='W';selected=null;list();if(selected)choose(selected);};
  el('kind').onchange=()=>{selected=null;list();if(selected)choose(selected);};
  el('quiz').onclick=()=>{quiz=!quiz;selected=null;list();if(selected)choose(selected);};
  el('reveal').onclick=()=>{revealed=true;detail();};
  el('ai').onclick=()=>{line='ai';step=example().prefix.length;detail();};
  el('actual').onclick=()=>{line='actual';step=example().prefix.length;detail();};
  el('prev').onclick=()=>{if(step)step--;draw();};
  el('next').onclick=()=>{step=Math.min(step+1,sequence().length);draw();};
  el('position').onclick=()=>{step=example().prefix.length;draw();};
  el('step').oninput=()=>{step=Number(el('step').value);draw();};
  el('example').onchange=()=>{exampleIndex=Number(el('example').value);step=example().prefix.length;revealed=!quiz;el('feedback').textContent='';detail();};
  el('next-card').onclick=()=>{const cs=filtered();if(cs.length)choose(cs[(cs.indexOf(selected)+1)%cs.length]);};
  list(); if(selected)choose(selected);
})();

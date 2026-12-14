// Hover uses its own non-interactive SVG layer. The underlying hit targets stay
// fixed as preview stones appear, get captured or are played again.
const previewHint='Hover a suggestion · Scroll ↑ back or ↓ forward · Click to play';
const pct=x=>(100*x).toFixed(1)+'%';
const blackStarts=()=> (move+trial.line.length)%2===0;
const sideAt=i=>blackStarts()===(i%2===0)?'Black':'White';
const pointLabel=k=>k===-1?'passes':'plays '+coord(k);

// Align both continuations after the move under review. The earlier search
// starts with the preferred move, the new one starts with the opponent's reply.
function comparePlayed(before,last,now){
 const preferred=coord(before.point),actual=coord(last);
 const expected=before.pv?.slice(1)||[],observed=now.pv||[now.point];
 const limit=Math.min(expected.length,observed.length);
 let i=0;
 while(i<limit&&expected[i]===observed[i])i++;
 const facts=[];
 if(i>0)facts.push(sideAt(0)+' '+pointLabel(expected[0])+' in both lines.');
 if(i<limit){
   const timing=i>1?'On move '+(i+2)+', ':'';
   facts.push(timing+sideAt(i)+' '+pointLabel(expected[i])+' after '+preferred+
     ' and '+pointLabel(observed[i])+' after '+actual+'.');
 }
 // Find cases where the opponent occupies the point the player skipped.
 const takes=observed.findIndex(k=>k===before.point);
 if(before.point!==-1&&takes>i&&takes%2===0&&takes<8){
   facts.push(sideAt(0)+' takes '+preferred+' on move '+(takes+2)+' in the '+actual+' line.');
 }
 const opponent=blackStarts()?1:-1;
 const weaker=ownershipShifts(now,before).filter(s=>s.delta*opponent>0).slice(0,2);
 if(weaker.length)facts.push('After '+actual+', control shifts toward '+sideAt(0)+' at '+
   weaker.map(s=>coord(s.k)).join(' and ')+'.');
 return facts.length?' '+facts.join(' '):'';
}

function tacticalNote(step,i){
 const who=sideAt(i);
 if(step.removed){
   return who+' captures '+step.removed.length+' at '+step.removed.map(coord).join(', ')+'.';
 }
 if(step.atari){
   const {size,liberty}=step.atari;
   return who+' puts '+size+' '+sideAt(i+1).toLowerCase()+' stone'+(size===1?'':'s')+
     ' in atari. The only liberty is '+coord(liberty)+'.';
 }
 return '';
}

function describeLine(option){
 const steps=option.steps;
 let text=coord(option.point)+' — ';
 if(!steps.length)return text+'No legal preview available.';
 if(steps.length<2)return text+tacticalNote(steps[0],0)+' No further reply returned.';
 text+=sideAt(1)+' '+pointLabel(steps[1].point)+'.';
 const i=steps.slice(0,5).findIndex(s=>s.removed||s.atari);
 if(i>=0){
   text+=' Move '+(i+1)+' ('+coord(steps[i].point)+') · '+tacticalNote(steps[i],i);
   if(steps[i].atari&&steps[i].atari.liberty===steps[i+1]?.point){
     text+=' '+sideAt(i+1)+' extends there.';
   }
 }
 else if(steps.length>2)text+=' '+sideAt(2)+' '+pointLabel(steps[2].point)+' next.';
 return text;
}

// Ownership is an expected color in [-1,1], not a count of points won.
function ownershipShifts(a,b){
 if(!a.ownership||!b?.ownership)return [];
 return a.ownership.map((value,k)=>({k,delta:value-b.ownership[k]}))
   .filter(v=>Math.abs(v.delta)>=0.4)
   .sort((x,y)=>Math.abs(y.delta)-Math.abs(x.delta)).slice(0,4);
}

function compareCandidate(index){
 const panel=$('comparison'),a=trial.options[index],b=trial.options[index===0?1:0];
 const shifts=ownershipShifts(a,b);
 panel.hidden=false;
 panel.replaceChildren();
 function write(text,style='',tag='p'){
   const el=document.createElement(tag);
   el.textContent=text;el.className=style;panel.append(el);
 }
 let title=coord(a.point)+' · '+margin(a.lead);
 if(b){
   const advantage=(a.lead-b.lead)*(blackStarts()?1:-1);
   title=coord(a.point)+' vs '+coord(b.point)+' · '+(Math.abs(advantage)<.05?
     'Same estimated score':Math.abs(advantage).toFixed(1)+' pts '+(advantage>0?'better':'worse')+' for '+sideAt(0));
 }
 write(title,'','h3');
 write(describeLine(a));
 if(b)write(describeLine(b));
 if(shifts.length){
   const facts=[];
   for(const color of ['Black','White']){
     const points=shifts.filter(s=>(s.delta>0)===(color==='Black')).map(s=>coord(s.k));
     if(points.length)facts.push(points.join(', ')+' toward '+color);
   }
   write('Compared with '+coord(b.point)+', '+coord(a.point)+' shifts expected control of '+facts.join(' and ')+'.');
 }
 const stats=[];
 if(a.winrate!=null&&b?.winrate!=null){
   const diff=(a.winrate-b.winrate)*100;
   stats.push(sideAt(0)+' win rate '+pct(a.winrate)+' vs '+pct(b.winrate)+' ('+(diff>0?'+':'')+diff.toFixed(1)+' percentage points)');
 }
 if(a.scoreStdev!=null&&b?.scoreStdev!=null){
   const spread=a.scoreStdev.toFixed(1)+' vs '+b.scoreStdev.toFixed(1);
   stats.push('Score spread (standard deviation) '+spread+' pts. A larger spread means more varied outcomes in the search');
 }
 if(stats.length)write(stats.join('. ')+'.','hint');
 const thin=[a,b].filter(m=>m&&m.visits<30);
 if(thin.length)write('Light search on '+thin.map(m=>coord(m.point)+' ('+m.visits+(m.visits===1?' visit)':' visits)')).join(' and ')+
   '. Treat the comparison as tentative. Play that move and analyze again to check the reply.','warn');
 return shifts;
}

function selectRow(index){
 $('analysis').querySelectorAll('.candidate').forEach((row,i)=>{
   row.classList.toggle('selected',i===index);
   const pin=row.querySelector('.pin'),active=trial.pinned===i;
   pin.setAttribute('aria-pressed',String(active));
   pin.textContent=active?'Unpin':'Pin';
 });
}

function preview(index,depth){
 if(!trial?.options[index]||trial.pending)return;
 const option=trial.options[index],steps=option.steps;
 if(!steps.length){compareCandidate(index);return;}
 const pinned=index===trial.pinned;
 const n=Math.max(1,Math.min(steps.length,depth??(pinned?trial.depth:10)));
 if(trial.preview?.steps!==steps){
   trial.preview={steps,shifts:compareCandidate(index),pixels:0};
 }
 const state=trial.preview;
 const {shifts}=state;
 if(state.pinned!==pinned)selectRow(index);
 state.pinned=pinned;
 state.depth=n;
 const stones=[...trial.frame],numbers=[];
 for(let i=0;i<n;i++){
   const {point,removed}=steps[i];
   if(point===-1)continue;
   for(const k of removed||[]){stones[k]='0';numbers[k]=0;}
   stones[point]=sideAt(i)==='Black'?'1':'2';
   numbers[point]=i+1;
 }
 let svg='';
 stones.forEach((c,k)=>{
   const mark=shifts.find(s=>s.k===k);
   if(c==='0'&&!mark)return;
   svg+='<g transform="translate('+(44+44*(k%9))+' '+(44+44*Math.floor(k/9))+')">';
   if(c!=='0')svg+=stone(c);
   if(numbers[k]){
     if(numbers[k]===1)svg+='<circle r="19" fill="none" stroke="#f49b42" stroke-width="3"/>';
     svg+='<text text-anchor="middle" y="6" font-size="18" font-weight="700" fill="'+(c==='1'?'#fff':'#171613')+'">'+numbers[k]+'</text>';
   }
   if(mark)svg+='<rect x="10" y="-20" width="10" height="10" stroke="#875527" fill="'+(mark.delta>0?'#111':'#fff')+'"/>';
   svg+='</g>';
 });
 $('pvLayer').innerHTML=svg;
 $('board').classList.add('previewing');
 $('legend').textContent=shifts.length?'Small squares show shifts toward Black ■ or White □ vs '+coord(trial.options[index===0?1:0].point):
   'Numbers show move order · Orange ring marks the first move';
 $('continuation').hidden=false;
 $('pvName').textContent=sideAt(0)+' '+coord(option.point)+' · '+margin(option.lead);
 $('pvDepth').textContent='Showing '+n+' of '+steps.length+' moves';
 $('pvTools').hidden=!pinned;
 $('pvRange').max=steps.length;$('pvRange').value=n;
 $('pvBack').disabled=n===1;$('pvNext').disabled=n===steps.length;
 const strip=$('pvSteps');
 if(strip.line!==steps){
   strip.line=steps;strip.replaceChildren();
   steps.forEach((step,i)=>{
     const b=document.createElement('button');
     b.textContent=(i+1)+' '+coord(step.point);
     b.title=sideAt(i)+' '+pointLabel(step.point);
     b.onclick=()=>pinAt(index,i+1);
     strip.append(b);
   });
 }
 [...strip.children].forEach((b,i)=>b.classList.toggle('current',i===n-1));
 const current=steps[n-1];
 $('pvLegend').textContent=steps.length===1?'Only the candidate move was returned.':
   'Move '+n+' · '+sideAt(n-1)+' '+pointLabel(current.point)+'. '+tacticalNote(current,n-1);
}

function restorePreview(){
 if(!trial?.options.length)return;
 if(trial.pinned!=null){preview(trial.pinned,trial.depth);return;}
 trial.preview=null;
 $('board').classList.remove('previewing');
 $('pvLayer').replaceChildren();
 $('continuation').hidden=true;
 $('legend').textContent=previewHint;
 selectRow(null);
 compareCandidate(0);
}
function pinAt(index,n){
 trial.pinned=index;
 trial.depth=Math.max(1,Math.min(n,trial.options[index].steps.length));
 restorePreview();
}
function unpin(){
 trial.pinned=null;
 restorePreview();
}
function togglePin(i){
 if(trial.pinned===i)unpin();
 else pinAt(i,trial.preview?.steps===trial.options[i].steps?trial.preview.depth:10);
}

function wheelPreview(e,index){
 const state=trial?.preview;
 if(!state||trial.pending||state.steps!==trial.options[index]?.steps||state.steps.length<2)return;
 if(e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||!e.deltaY||Math.abs(e.deltaX)>Math.abs(e.deltaY))return;
 // Keep the target under the pointer even at the ends of the line.
 e.preventDefault();
 // Accumulate fine trackpad motion, but never skip moves on a large wheel tick.
 if(e.deltaMode===0){
   if(e.timeStamp-state.time>180||state.pixels*e.deltaY<0)state.pixels=0;
   state.time=e.timeStamp;
   state.pixels+=e.deltaY;
   if(Math.abs(state.pixels)<32)return;
 }
 state.pixels=0;
 const n=state.depth+Math.sign(e.deltaY);
 if(n<1||n>state.steps.length)return;
 if(index===trial.pinned)pinAt(index,n);
 else preview(index,n);
}
$('pvRange').oninput=e=>pinAt(trial.pinned,+e.target.value);
$('pvNext').onclick=()=>pinAt(trial.pinned,trial.depth+1);
$('pvBack').onclick=()=>pinAt(trial.pinned,trial.depth-1);
$('pvClose').onclick=unpin;
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!$('past').open&&trial?.options.length)unpin();
});
function boardCandidate(e){
 return trial?.options.findIndex(m=>m.point===Number(e.target.dataset.k))??-1;
}
function boardPreview(e){
 if(e.pointerType==='touch')return;
 const index=boardCandidate(e);
 if(index>=0)preview(index);
}
$('board').addEventListener('wheel',e=>wheelPreview(e,boardCandidate(e)),{passive:false});
$('board').addEventListener('pointerover',boardPreview);
$('board').addEventListener('focusin',boardPreview);
$('board').addEventListener('pointerout',e=>{
 if($('board').classList.contains('previewing')&&e.target.hasAttribute('data-k'))restorePreview();
});
$('board').addEventListener('focusout',restorePreview);

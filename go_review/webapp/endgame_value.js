// Keep the study board independent of the exercise, trial and hover preview.
(() => {
 const dialog=$('valueDialog'), picker=$('valueMove'), radius=$('valueRadius');
 const range=$('valueRange'), sides=[$('valuePlayed'),$('valueOther')];
 const colorName=c=>c===1?'Black':'White';
 const signed=n=>n>0?'+'+n:String(n);
 let selected, result, branch, request;
 const cache=new Map();

 $('studyMove').onclick=()=>{
   picker.replaceChildren();
   cache.clear();
   $('valueTitle').textContent='Game '+game.id+' · Move value';
   function add(n,k,isTrial){
     if(k===-1)return;
     const label=(isTrial?'Trial ':'Move ')+n+' · '+colorName(1+(n-1)%2)+' '+coord(k);
     picker.add(new Option(label,(isTrial?'trial':'replay')+n));
   }
   game.moves.forEach(([,k],i)=>add(i+1,k,false));
   trial?.line.forEach((k,i)=>add(move+i+1,k,true));
   if(trial?.line.some(k=>k!==-1))picker.selectedIndex=picker.options.length-1;
   else if(move)picker.value='replay'+move;
   dialog.showModal();
   choose();
 };
 $('valueClose').onclick=()=>dialog.close();
 dialog.addEventListener('close',()=>{request=null;});
 picker.onchange=choose;
 radius.onchange=()=>{
   result=null;
   showStart();
 };
 $('valueRun').onclick=()=>loadValue(false);

 function choose(){
   const isTrial=picker.value.startsWith('trial');
   const n=Number(picker.value.replace(/^\D+/,''));
   const ply=isTrial?move:n;
   const line=isTrial?trial.line.slice(0,n-move):[];
   const k=isTrial?line.at(-1):game.moves[n-1][1];
   selected={body:{id:game.id,ply,line},k,n};
   radius.value='3';
   result=null;
   showStart();
   loadValue(true);
 }

 function showStart(){
   $('valueReport').hidden=$('valueTools').hidden=true;
   $('valueSearch').hidden=$('valueHint').hidden=false;
   $('valueStatus').textContent='Compare '+colorName(1+(selected.n-1)%2)+' '+coord(selected.k)+
     ' with the opponent playing first in this area.';
   $('valueMoves').replaceChildren();
   $('valueCaption').textContent='Orange ring · Selected move';
   // A trial may have captures that are absent from the SGF. The server
   // returns its actual before-frame with the local lookup.
   const frame=selected.frame??(selected.body.line.length?null:game.frames[selected.n-1]);
   $('valueBoard').innerHTML=frame?diagram(frame,[],[],[],0):'';
 }

 async function loadValue(localOnly){
   const key=picker.value+':'+(localOnly?'worked':radius.value);
   if(cache.has(key)){
     picker.disabled=radius.disabled=$('valueRun').disabled=false;
     showResult(cache.get(key));
     return;
   }
   const current=request={};
   const body={...selected.body,localOnly};
   if(!localOnly)body.radius=Number(radius.value);
   const status=$('valueStatus');
   const started=Date.now();
   const progress=()=>{
     if(current===request)status.textContent='Reading both lines with iKataGo… '+
       Math.floor((Date.now()-started)/1000)+' s';
   };
   const timer=localOnly?null:setInterval(progress,1000);
   if(!localOnly)progress();
   picker.disabled=radius.disabled=$('valueRun').disabled=true;
   try{
     const response=await fetch('/api/endgames/value',{
       method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
     });
     if(response.status===404)throw new Error('Restart Mirror of Go to enable move values.');
     const data=await response.json();
     if(request!==current)return;
     if(data.error)throw new Error(data.error);
     if(data.needsEngine){
       selected.frame=data.frame;
       showStart();
       return;
     }
     cache.set(key,data);
     showResult(data);
   }catch(err){
     if(request===current)status.textContent=err.message||'Could not read the position. Try again.';
   }finally{
     clearInterval(timer);
     if(current===request)picker.disabled=radius.disabled=$('valueRun').disabled=false;
   }
 }

 function lineName(i){
   const first=i?3-result.first:result.first;
   return colorName(first)+' '+coord(result.lines[i].steps[0].point);
 }

 function showResult(data){
   result=data;
   selected.frame=data.frame;
   radius.value=String(data.radius);
   $('valueSearch').hidden=$('valueHint').hidden=data.worked;
   $('valueReport').hidden=$('valueTools').hidden=false;
   $('valueStatus').textContent='';
   $('valueSource').textContent=data.worked?'Worked example · Local swing':'KataGo estimate · Local swing';
   const points=data.swing===null?'Unresolved':data.swing+(Math.abs(data.swing)===1?' point':' points');
   $('valueScore').textContent=points+' · '+(data.initiative==='unclear'?'initiative unclear':data.initiative);
   const exit=data.exitAt;
   const mover=colorName(data.first);
   if(exit===null||data.initiative==='unclear'){
     $('valueWhy').textContent='The line does not establish who can leave the area first.';
   }else{
     const who=colorName(exit%2?3-data.first:data.first);
     const k=data.lines[0].steps[exit].point;
     $('valueWhy').textContent='After '+lineName(0)+', '+who+(k===-1?' passes':' plays elsewhere at '+coord(k))+
       ' on step '+(exit+1)+'. '+mover+(exit%2?' gives up':' keeps')+' the initiative in this line.';
   }
   $('valueRows').replaceChildren();
   data.lines.forEach((line,i)=>{
     sides[i].textContent=lineName(i)+' first';
     const row=$('valueRows').insertRow();
     const [black,white]=line.points;
     for(const value of [lineName(i),black,white,signed(black-white)])row.insertCell().textContent=value;
   });
   const margins=data.lines.map(({points})=>points[0]-points[1]);
   if(data.first===2)margins.reverse();
   const term=n=>n<0?'('+n+')':String(n);
   $('valueMath').textContent=data.swing===null?'':'Swing = '+margins.map(term).join(' − ')+' = '+data.swing;
   $('valueWarning').textContent=data.warnings.join(' ');
   selectLine(0);
 }

 function selectLine(index){
   branch=index;
   sides.forEach((button,i)=>{
     button.setAttribute('aria-pressed',String(i===index));
     $('valueRows').rows[i].classList.toggle('chosen',i===index);
   });
   const line=result.lines[index], details=$('valueCount');
   details.replaceChildren();
   for(const i of [0,1]){
     const land=line.land[i], captures=line.captures[i];
     if(!land.length&&!captures.length)continue;
     const row=document.createElement('div');
     const parts=[];
     if(land.length)parts.push(land.length+' territory ('+land.map(coord).join(', ')+')');
     if(captures.length)parts.push(captures.length+' prisoner'+(captures.length===1?'':'s')+' ('+captures.map(coord).join(', ')+')');
     row.textContent=colorName(i+1)+' · '+parts.join(' + ')+' = '+line.points[i]+(line.points[i]===1?' point':' points');
     details.append(row);
   }
   if(!details.children.length)details.textContent='No extra territory or prisoners in this line.';
   if(line.dead.length){
     const dead=document.createElement('div');
     dead.textContent='Counted as dead · '+line.dead.map(coord).join(', ');
     details.append(dead);
   }
   range.max=line.steps.length;
   $('valueMoves').replaceChildren();
   line.steps.forEach((step,i)=>{
     const button=document.createElement('button');
     button.textContent=(i+1)+' '+coord(step.point);
     button.onclick=()=>replay(i+1);
     $('valueMoves').append(button);
   });
   replay(line.steps.length);
 }
 sides.forEach((button,i)=>button.onclick=()=>selectLine(i));
 range.oninput=()=>replay(+range.value);
 $('valuePrev').onclick=()=>replay(+range.value-1);
 $('valueNext').onclick=()=>replay(+range.value+1);

 function diagram(frame,numbers,land,dead,depth){
   const board={frames:[frame],moves:[]};
   let svg=boardSvg(board,0,null,false,'value');
   const center=selected.k;
   for(let k=0;k<81;k++){
     const distance=Math.abs(k%9-center%9)+Math.abs(Math.floor(k/9)-Math.floor(center/9));
     const x=44+44*(k%9),y=44+44*Math.floor(k/9);
     svg+='<g transform="translate('+x+' '+y+')">';
     if(distance>+radius.value)svg+='<rect x="-22" y="-22" width="44" height="44" fill="#fff6e3" opacity=".56"/>';
     else if(frame[k]==='0')svg+='<rect x="-22" y="-22" width="44" height="44" fill="#237758" opacity=".13"/>';
     if(numbers[k])svg+='<text text-anchor="middle" y="6" fill="'+(frame[k]==='1'?'white':'#171613')+'" font-weight="700" font-size="18">'+numbers[k]+'</text>';
     if((!depth&&k===center)||(depth&&numbers[k]===depth))svg+='<circle r="18" fill="none" stroke="#e26531" stroke-width="3"/>';
     const owner=land.findIndex(points=>points.includes(k));
     if(owner>=0)svg+='<rect x="-8" y="-8" width="16" height="16" fill="'+(owner?'white':'#1c1915')+'" stroke="#654421"/>';
     if(dead.includes(k))svg+='<path d="M-12 -12L12 12M12 -12L-12 12" stroke="#dc4a26" stroke-width="3"/>';
     svg+='</g>';
   }
   return svg;
 }

 function replay(n){
   const line=result.lines[branch], end=n===line.steps.length;
   const frame=[...result.frame], numbers=[];
   const first=branch?3-result.first:result.first;
   const side=i=>i%2?3-first:first;
   for(let i=0;i<n;i++){
     const step=line.steps[i];
     if(step.point===-1)continue;
     frame[step.point]=String(side(i));
     numbers[step.point]=i+1;
     for(const k of step.removed||[]){frame[k]='0';numbers[k]=0;}
   }
   $('valueBoard').innerHTML=diagram(frame.join(''),numbers,end?line.land:[],end?line.dead:[],n);
   range.value=n;
   $('valuePrev').disabled=!n;
   $('valueNext').disabled=end;
   [...$('valueMoves').children].forEach((button,i)=>button.classList.toggle('active',i===n-1));
   const step=line.steps[n-1];
   let text=n?n+' / '+line.steps.length+' · '+colorName(side(n-1))+' '+coord(step.point):'Before either side plays';
   if(step?.removed)text+=' · Captures '+step.removed.map(coord).join(', ');
   else if(step?.atari)text+=' · Atari at '+coord(step.atari.liberty);
   if(end&&line.land.some(points=>points.length))text+=' · Squares mark extra territory';
   $('valueCaption').textContent=text;
 }
})();

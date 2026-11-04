(function(){
  var GAMES = __GAMES__;       // oldest -> newest
  var META  = __META__;
  var GR = window.GR = window.GR || {};
  GR.games = GAMES;
  GR.range = {from:null, to:null};

  function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');}

  // Approximate text width -- the twin of text_width() in report/charts.py.
  // Keep the two in step: they lay out the same chart.
  var NARROW=".,:;'|!iljtfrI ", WIDE="mMWw@", CAPS="ABCDEFGHJKLNOPQRSTUVXYZ";
  function textW(s, size, bold){
    var w=0;
    String(s).split('').forEach(function(c){
      w += NARROW.indexOf(c)>=0 ? 0.30
         : WIDE.indexOf(c)>=0   ? 0.87
         : CAPS.indexOf(c)>=0   ? 0.68 : 0.55;
    });
    return w*size*(bold?1.06:1);
  }

  GR.inRange = function(d){
    if(!d) return !(GR.range.from || GR.range.to);   // undated: only when "All"
    if(GR.range.from && d < GR.range.from) return false;
    if(GR.range.to   && d > GR.range.to)   return false;
    return true;
  };
  function syncInputs(){
    document.querySelectorAll('.dffrom').forEach(function(e){
      e.value = GR.range.from || '';});
    document.querySelectorAll('.dfto').forEach(function(e){
      e.value = GR.range.to || '';});
  }
  function markPreset(days){
    document.querySelectorAll('.dfp').forEach(function(b){
      b.classList.toggle('on', b.getAttribute('data-days') === days);});
  }
  function fire(){ document.dispatchEvent(new CustomEvent('grdate')); }

  GR.setRange = function(f,t){
    GR.range.from = f || null; GR.range.to = t || null;
    syncInputs(); fire();
  };
  GR.manual = function(el){
    var bar = el.closest('.datebar');
    var f = bar.querySelector('.dffrom').value;
    var t = bar.querySelector('.dfto').value;
    GR.range.from = f || null; GR.range.to = t || null;
    syncInputs();
    markPreset(null);                       // manual edit clears preset highlight
    fire();
  };
  GR.preset = function(days, btn){
    if(days === null){ GR.range.from = null; GR.range.to = null; markPreset('all'); }
    else {
      var to = new Date();
      var from = new Date(); from.setDate(from.getDate() - days);
      function iso(x){ return x.toISOString().slice(0,10); }
      GR.range.from = iso(from); GR.range.to = iso(to);
      markPreset(String(days));
    }
    syncInputs(); fire();
  };
  GR.filtered = function(){
    return GAMES.filter(function(g){ return GR.inRange(g.d); });
  };

  // ---- overview recompute (cards + charts + histogram) ---------------------
  function pooled(fg){
    var st = {}; META.phases.forEach(function(p){
      st[p] = {cnt:0, loss:0, nbp:0, nbw:0, nbe:0}; });
    fg.forEach(function(g){
      META.phases.forEach(function(p){
        var a = g.p[p]; st[p].cnt += a[0]; st[p].loss += a[1];
        st[p].nbp += a[2]; st[p].nbw += a[3]; st[p].nbe += (a[4]||0);
      });
    });
    return st;
  }
  function renderCards(fg){
    var el = document.getElementById('homeCards'); if(!el) return;
    var wins=0, losses=0;
    fg.forEach(function(g){ if(g.w===1) wins++; else if(g.w===0) losses++; });
    var o = pooled(fg).overall;
    var apl = o.cnt ? (o.loss/o.cnt) : 0;
    var brate = o.cnt ? (o.nbe/o.cnt*100) : 0;
    var mvSum=0, mvCnt=0;
    fg.forEach(function(g){ mvSum += g.mv; mvCnt++; });
    var amoves = mvCnt ? Math.round(mvSum/mvCnt) : 0;
    var rows = [
      [wins+'\u2013'+losses, 'Win \u2013 Loss'],
      [apl.toFixed(2), 'Avg points lost per move'],
      [brate.toFixed(1)+'%', 'Blunder rate (\u22656 pts or WR \u221215%)'],
      [String(o.nbe), 'Total blunders'],
      [String(amoves), 'Avg moves per game'],
    ];
    el.innerHTML = rows.map(function(r){
      return "<div class='card'><div class='v'>"+esc(r[0])+
             "</div><div class='l'>"+esc(r[1])+"</div></div>"; }).join('');
  }

  function trendChartSVG(title, labels, series, ylabel, tips, avgOv){
    var W=760, H=250, pl=46, pr=14, pt=54, pb=50;
    var n=labels.length;
    var allv=[]; series.forEach(function(s){ s[2].forEach(function(v){
      if(v!==null && v!==undefined) allv.push(v); }); });
    var mx = allv.length ? Math.max.apply(null, allv) : 0;
    var ymax = (allv.length && mx>0) ? mx*1.18 : 1.0;
    function px(i){ return n<=1 ? (pl+W-pr)/2 : pl + i*(W-pl-pr)/(n-1); }
    function py(v){ return pt + (1 - v/ymax)*(H-pt-pb); }
    var p=['<svg viewBox="0 0 '+W+' '+H+'" width="100%" '+
      'preserveAspectRatio="xMidYMid meet" '+
      'style="background:#fff;border:1px solid #e3e3e3;border-radius:8px">'];
    p.push('<text x="'+pl+'" y="20" font-size="14" font-weight="700" '+
      'fill="#1a202c">'+esc(title)+'</text>');
    // phase-mean row (top-right). Must lay out identically to the Python
    // renderer in report/charts.py -- this redraws the same chart after a date
    // filter, so any disagreement shows up as the row jumping on first use.
    var leadW=textW('phase mean',9.5)+10, gap=14;
    var entryWs=series.map(function(s,si){
      return 11+textW(s[0]+' '+avgOv[si],10); });
    var rowW=leadW+entryWs.reduce(function(a,b){return a+b;},0)+
             gap*Math.max(0,entryWs.length-1);
    var ax=Math.max(pl, W-pr-rowW), ay=20;
    if(ax < pl+textW(title,14,true)+12) ay=38;   // would hit the title
    p.push('<text x="'+ax.toFixed(1)+'" y="'+ay+'" font-size="9.5" fill="#aaa" '+
      'font-weight="600">phase mean</text>');
    ax+=leadW;
    series.forEach(function(s,si){
      p.push('<circle cx="'+(ax+3).toFixed(1)+'" cy="'+(ay-3).toFixed(1)+
        '" r="3" fill="'+s[1]+'"/>');
      p.push('<text x="'+(ax+11).toFixed(1)+'" y="'+ay+'" font-size="10" '+
        'fill="#444">'+esc(s[0])+' '+esc(avgOv[si])+'</text>');
      ax+=entryWs[si]+gap;
    });
    for(var k=0;k<5;k++){
      var yval=ymax*k/4, y=py(yval);
      p.push('<line x1="'+pl+'" y1="'+y.toFixed(1)+'" x2="'+(W-pr)+'" y2="'+
        y.toFixed(1)+'" stroke="#eee"/>');
      p.push('<text x="'+(pl-6)+'" y="'+(y+3).toFixed(1)+'" font-size="10" '+
        'text-anchor="end" fill="#888">'+yval.toFixed(1)+'</text>');
    }
    p.push('<text x="12" y="'+(pt-30)+'" font-size="10" fill="#888">'+
      esc(ylabel)+'</text>');
    var step=Math.max(1, Math.floor(n/12));
    for(var i=0;i<n;i+=step){
      p.push('<text x="'+px(i).toFixed(1)+'" y="'+(H-pb+16).toFixed(1)+
        '" font-size="10" fill="#888" text-anchor="middle">'+esc(labels[i])+
        '</text>');
    }
    series.forEach(function(s,si){
      p.push('<g class="tser" data-si="'+si+'">');
      var seg=[];
      function flush(){ if(seg.length>=2){
        p.push('<polyline fill="none" stroke="'+s[1]+'" stroke-width="2" '+
          'points="'+seg.map(function(q){return q[0].toFixed(1)+','+
          q[1].toFixed(1);}).join(' ')+'"/>'); } seg=[]; }
      s[2].forEach(function(v,ii){
        if(v===null||v===undefined){ flush(); } else { seg.push([px(ii),py(v)]); }
      });
      flush();
      s[2].forEach(function(v,ii){
        if(v===null||v===undefined) return;
        p.push('<circle cx="'+px(ii).toFixed(1)+'" cy="'+py(v).toFixed(1)+
          '" r="2.6" fill="'+s[1]+'"/>');
        var tip=s[0]+' \u00b7 '+tips[ii]+': '+v;
        p.push('<circle class="pt" cx="'+px(ii).toFixed(1)+'" cy="'+
          py(v).toFixed(1)+'" r="9" fill="transparent" data-tip="'+esc(tip)+
          '"></circle>');
      });
      p.push('</g>');
    });
    var lx=pl, ly=H-8;
    series.forEach(function(s,si){
      var w=20+s[0].length*6.6;
      p.push('<g class="tleg" data-si="'+si+'" onclick="toggleSeries(this)" '+
        'style="cursor:pointer">');
      p.push('<rect x="'+(lx-2).toFixed(1)+'" y="'+(ly-11).toFixed(1)+
        '" width="'+w.toFixed(1)+'" height="16" fill="transparent"/>');
      p.push('<line x1="'+lx+'" y1="'+(ly-4)+'" x2="'+(lx+16)+'" y2="'+(ly-4)+
        '" stroke="'+s[1]+'" stroke-width="2.5"/>');
      p.push('<text x="'+(lx+20)+'" y="'+ly+'" font-size="10" fill="#444">'+
        esc(s[0])+'</text>');
      p.push('</g>');
      lx += 26 + s[0].length*6.4;
    });
    p.push('</svg>');
    return p.join('');
  }

  function movesHistSVG(counts){
    counts = counts.filter(function(c){ return c && c>0; });
    if(!counts.length) return '';
    var W=760,H=260,bin=20,pl=46,pr=14,pt=40,pb=46;
    var mn=Math.min.apply(null,counts), mxc=Math.max.apply(null,counts);
    var lo=Math.floor(mn/bin)*bin, hi=(Math.floor(mxc/bin)+1)*bin;
    var nbins=Math.max(1,Math.floor((hi-lo)/bin));
    var bins=[]; for(var b=0;b<nbins;b++) bins.push(0);
    counts.forEach(function(c){
      var idx=Math.min(nbins-1, Math.floor((c-lo)/bin)); bins[idx]++; });
    var ymax=Math.max.apply(null,bins)||1, yscale=(ymax*1.18)||1;
    var avg=counts.reduce(function(a,b){return a+b;},0)/counts.length;
    var plotW=W-pl-pr, plotH=H-pt-pb, bw=plotW/nbins;
    function py(v){ return pt + (1 - v/yscale)*plotH; }
    var p=['<svg viewBox="0 0 '+W+' '+H+'" width="100%" '+
      'preserveAspectRatio="xMidYMid meet" '+
      'style="background:#fff;border:1px solid #e3e3e3;border-radius:8px">'];
    p.push('<text x="'+pl+'" y="20" font-size="14" font-weight="700" '+
      'fill="#1a202c">Game length distribution</text>');
    for(var k=0;k<5;k++){
      var yval=yscale*k/4, y=py(yval);
      p.push('<line x1="'+pl+'" y1="'+y.toFixed(1)+'" x2="'+(W-pr)+'" y2="'+
        y.toFixed(1)+'" stroke="#eee"/>');
      p.push('<text x="'+(pl-6)+'" y="'+(y+3).toFixed(1)+'" font-size="10" '+
        'text-anchor="end" fill="#888">'+yval.toFixed(0)+'</text>');
    }
    p.push('<text x="12" y="'+(pt-18)+'" font-size="10" fill="#888">games</text>');
    bins.forEach(function(c,i){
      var x=pl+i*bw, y=py(c), h=(pt+plotH)-y, b0=lo+i*bin, b1=b0+bin;
      var tip=b0+'\u2013'+b1+' moves: '+c+' game(s)';
      p.push('<rect x="'+(x+1.5).toFixed(1)+'" y="'+y.toFixed(1)+'" width="'+
        (bw-3).toFixed(1)+'" height="'+Math.max(0,h).toFixed(1)+
        '" fill="#4c6ef5" fill-opacity="0.82" rx="2" data-tip="'+esc(tip)+
        '"></rect>');
      if(c>0) p.push('<text x="'+(x+bw/2).toFixed(1)+'" y="'+(y-4).toFixed(1)+
        '" font-size="10" fill="#444" text-anchor="middle">'+c+'</text>');
      p.push('<text x="'+x.toFixed(1)+'" y="'+(H-pb+15).toFixed(1)+
        '" font-size="9.5" fill="#888" text-anchor="middle">'+b0+'</text>');
    });
    p.push('<text x="'+(pl+plotW).toFixed(1)+'" y="'+(H-pb+15).toFixed(1)+
      '" font-size="9.5" fill="#888" text-anchor="middle">'+hi+'</text>');
    var axp=pl+((avg-lo)/(hi-lo))*plotW;
    axp=Math.max(pl, Math.min(pl+plotW, axp));
    p.push('<line x1="'+axp.toFixed(1)+'" y1="'+pt.toFixed(1)+'" x2="'+
      axp.toFixed(1)+'" y2="'+(pt+plotH).toFixed(1)+
      '" stroke="#e8590c" stroke-width="1.6" stroke-dasharray="5 4"/>');
    p.push('<text x="'+(axp+4).toFixed(1)+'" y="'+(pt+12).toFixed(1)+
      '" font-size="10" fill="#e8590c" font-weight="700">mean '+
      avg.toFixed(0)+'</text>');
    p.push('<text x="'+pl+'" y="'+(H-8)+'" font-size="10" fill="#888">'+
      'x-axis: total moves per game ('+
      bin+' moves per bin)</text>');
    p.push('</svg>');
    return p.join('');
  }

  function distHistSVG(values, title, bin, xNote, thresh, threshLabel, cap, pct, color){
    var vals=values.filter(function(v){return v!==null&&v!==undefined;});
    if(!vals.length) return '';
    var mean=vals.reduce(function(a,b){return a+b;},0)/vals.length;
    var hi;
    if(cap!=null){ vals=vals.map(function(v){return Math.min(v,cap);}); hi=cap; }
    else { hi=(Math.floor(Math.max.apply(null,vals)/bin)+1)*bin; }
    var lo=0, nbins=Math.max(1, Math.round((hi-lo)/bin));
    var bins=[]; for(var b=0;b<nbins;b++) bins.push(0);
    vals.forEach(function(v){ var idx=Math.floor((v-lo)/bin);
      if(idx<0)idx=0; if(idx>=nbins)idx=nbins-1; bins[idx]++; });
    var ymax=Math.max.apply(null,bins)||1, yscale=ymax*1.18||1;
    var W=760,H=260,pl=46,pr=14,pt=40,pb=46;
    var plotW=W-pl-pr, plotH=H-pt-pb, bw=plotW/nbins;
    function fmt(v){ var s=(Math.abs(v-Math.round(v))<1e-9)?v.toFixed(0):v.toFixed(1);
      return s+(pct?'%':''); }
    function py(v){ return pt+(1-v/yscale)*plotH; }
    function px(v){ var x=pl+((v-lo)/(hi-lo))*plotW; return Math.max(pl,Math.min(pl+plotW,x)); }
    var p=['<svg viewBox="0 0 '+W+' '+H+'" width="100%" '+
      'preserveAspectRatio="xMidYMid meet" '+
      'style="background:#fff;border:1px solid #e3e3e3;border-radius:8px">'];
    p.push('<text x="'+pl+'" y="20" font-size="14" font-weight="700" '+
      'fill="#1a202c">'+esc(title)+'</text>');
    for(var k=0;k<5;k++){ var yv=yscale*k/4, y=py(yv);
      p.push('<line x1="'+pl+'" y1="'+y.toFixed(1)+'" x2="'+(W-pr)+'" y2="'+
        y.toFixed(1)+'" stroke="#eee"/>');
      p.push('<text x="'+(pl-6)+'" y="'+(y+3).toFixed(1)+'" font-size="10" '+
        'text-anchor="end" fill="#888">'+yv.toFixed(0)+'</text>'); }
    p.push('<text x="12" y="'+(pt-18)+'" font-size="10" fill="#888">moves</text>');
    var base=pt+plotH;
    var pts=bins.map(function(c,i){ return [pl+(i+0.5)*bw, py(c)]; });
    var area='M '+pts[0][0].toFixed(1)+','+base.toFixed(1)+' '+
      pts.map(function(q){return 'L '+q[0].toFixed(1)+','+q[1].toFixed(1);}).join(' ')+
      ' L '+pts[pts.length-1][0].toFixed(1)+','+base.toFixed(1)+' Z';
    p.push('<path d="'+area+'" fill="'+color+'" fill-opacity="0.16"/>');
    p.push('<path d="M '+pts.map(function(q){return q[0].toFixed(1)+','+q[1].toFixed(1);}).join(' L ')+
      '" fill="none" stroke="'+color+'" stroke-width="2" stroke-linejoin="round"/>');
    var step=Math.max(1, Math.floor(nbins/10));
    for(var t=0;t<=nbins;t+=step){
      p.push('<text x="'+(pl+t*bw).toFixed(1)+'" y="'+(H-pb+15).toFixed(1)+
        '" font-size="9" fill="#888" text-anchor="middle">'+fmt(lo+t*bin)+'</text>'); }
    p.push('<text x="'+(pl+plotW).toFixed(1)+'" y="'+(H-pb+15).toFixed(1)+
      '" font-size="9" fill="#888" text-anchor="middle">'+fmt(hi)+((cap!=null)?'+':'')+'</text>');
    if(thresh!=null && thresh>=lo && thresh<=hi){ var tx=px(thresh);
      p.push('<line x1="'+tx.toFixed(1)+'" y1="'+pt.toFixed(1)+'" x2="'+tx.toFixed(1)+
        '" y2="'+(pt+plotH).toFixed(1)+'" stroke="#e03131" stroke-width="1.4" stroke-dasharray="4 3"/>');
      if(threshLabel) p.push('<text x="'+(tx+4).toFixed(1)+'" y="'+(pt+24).toFixed(1)+
        '" font-size="10" fill="#e03131" font-weight="700">'+esc(threshLabel)+'</text>'); }
    var mx=px(mean);
    p.push('<line x1="'+mx.toFixed(1)+'" y1="'+pt.toFixed(1)+'" x2="'+mx.toFixed(1)+
      '" y2="'+(pt+plotH).toFixed(1)+'" stroke="#e8590c" stroke-width="1.6" stroke-dasharray="5 4"/>');
    p.push('<text x="'+(mx+4).toFixed(1)+'" y="'+(pt+12).toFixed(1)+
      '" font-size="10" fill="#e8590c" font-weight="700">mean '+fmt(mean)+'</text>');
    p.push('<text x="'+pl+'" y="'+(H-8)+'" font-size="10" fill="#888">'+esc(xNote)+'</text>');
    p.push('</svg>');
    return p.join('');
  }

  function renderCharts(fg){
    var box=document.getElementById('homeCharts');
    if(box){
      if(!fg.length){
        box.innerHTML="<p class='sub'>No games in this date range.</p>";
      } else {
        var seq=fg.map(function(_,i){return String(i+1);});
        var tips=fg.map(function(g,i){
          return 'Game '+(i+1)+'  '+(g.d?g.d.slice(5):'?'); });
        function seriesFor(key){
          return META.phases.map(function(p,pi){
            return [META.labels[pi], META.colors[pi],
              fg.map(function(g){
                var a=g.p[p], nn=a[0];
                if(key==='apl')    return nn? (a[1]/nn) : null;
                if(key==='br_pts') return nn? (a[2]/nn*100) : null;
                if(key==='br_wr')  return nn? (a[3]/nn*100) : null;
                if(key==='blunders') return (a[4]||0);
                return null;
              })];
          });
        }
        var st=pooled(fg), ng=Math.max(1,fg.length);
        function ov(metric){
          return META.phases.map(function(p){
            var s=st[p], c=s.cnt;
            if(metric==='apl')    return c? (s.loss/c).toFixed(2) : '—';
            if(metric==='br_pts') return c? (s.nbp/c*100).toFixed(1)+'%' : '—';
            if(metric==='br_wr')  return c? (s.nbw/c*100).toFixed(1)+'%' : '—';
            if(metric==='blunders') return (s.nbe/ng).toFixed(1);
            return '';
          });
        }
        var charts=[
          trendChartSVG('Average points lost per move',
            seq, seriesFor('apl'), 'pts/move', tips, ov('apl')),
          trendChartSVG('Blunder rate \u2014 lost \u2265 6 pts',
            seq, seriesFor('br_pts'), 'share %', tips, ov('br_pts')),
          trendChartSVG('Blunder rate \u2014 win-rate drop \u2265 15%',
            seq, seriesFor('br_wr'), 'share %', tips, ov('br_wr')),
          trendChartSVG('Blunders per game (\u22656 pts or WR \u221215%)',
            seq, seriesFor('blunders'), 'count', tips, ov('blunders')),
        ];
        box.innerHTML=charts.map(function(c){
          return "<div class='chart'>"+c+"</div>"; }).join('');
      }
    }
    var emptyMsg="<p class='sub'>No games to summarise in this date range.</p>";
    // move-level distributions (points lost / winrate drop across every move)
    var plAll=[], wlAll=[];
    fg.forEach(function(g){ (g.pm||[]).forEach(function(m){
      plAll.push(m[0]); wlAll.push(m[1]); }); });
    var hboxA=document.getElementById('homeHistApl');
    if(hboxA) hboxA.innerHTML = distHistSVG(plAll,'Points lost per move (distribution)',0.5,
      'x-axis: points lost on a single move (0.5-pt bins, 15+ pooled); the red dashed line is the 6-pt blunder line',
      6,'blunder line 6 pts',15,false,'#4c6ef5') || emptyMsg;
    var hboxW=document.getElementById('homeHistWr');
    if(hboxW) hboxW.innerHTML = distHistSVG(wlAll,'Win-rate lost per move (distribution)',2.5,
      'x-axis: win-rate drop on a single move (2.5% bins, 50%+ pooled); the red dashed line is the 15% blunder line',
      15,'blunder line 15%',50,true,'#7048e8') || emptyMsg;
    var hbox=document.getElementById('homeHist');
    if(hbox){
      var hist=movesHistSVG(fg.map(function(g){return g.mv;}));
      hbox.innerHTML = hist || emptyMsg;
    }
  }

  // ---- improvement banner recompute (avg points lost per move, recent vs earlier) ----
  function windowApl(games){
    var loss=0, cnt=0;
    games.forEach(function(g){ var o=g.p.overall; cnt+=o[0]; loss+=o[1]; });
    return cnt ? (loss/cnt) : null;
  }
  function coverage(games){
    var c={analyzed:0, expected:0, unknown_games:0, unknown_moves:0};
    games.forEach(function(g){
      var count=g.p.overall[0];
      if(g.expected===null || g.expected===undefined){
        c.unknown_games++; c.unknown_moves+=count;
      } else { c.analyzed+=count; c.expected+=g.expected; }
    });
    return c;
  }
  GR.analysisCoverage = coverage;
  function coverageText(c){
    var text='Analysis coverage: '+c.analyzed+' of '+c.expected+' recorded user moves evaluated';
    if(c.expected) text+=' ('+Math.round(c.analyzed/c.expected*100)+'%)';
    text+='.';
    if(c.unknown_games) text+=' Coverage unknown for '+c.unknown_games+
      ' game(s) with '+c.unknown_moves+' evaluated moves.';
    return text+' Passes and missing evaluations are excluded from averages.';
  }
  GR.improvementMetric = function(fg){
    var G=fg.length;
    if(G<6) return null;
    var n=Math.min(10, Math.floor(G/2));
    var recent=fg.slice(G-n), earlier=fg.slice(G-2*n, G-n);
    var r=windowApl(recent), e=windowApl(earlier);
    if(r===null || e===null || e===0) return null;
    var delta=r-e, pct=delta/e*100;
    return {n:n, recent:r, earlier:e, delta:delta, pct:pct,
      verdict:pct<=-10?'good':(pct>=10?'bad':'flat'),
      recent_moves:recent.reduce(function(n,g){return n+g.p.overall[0];},0),
      earlier_moves:earlier.reduce(function(n,g){return n+g.p.overall[0];},0),
      recent_coverage:coverage(recent), earlier_coverage:coverage(earlier)};
  };
  function renderImprove(fg){
    var cov=document.getElementById('homeCoverage');
    if(cov) cov.textContent=coverageText(coverage(fg));
    var el=document.getElementById('homeImprove'); if(!el) return;
    var m=GR.improvementMetric(fg);
    if(!m){
      el.className='improve imp-na';
      el.innerHTML="<div class='impl'>Point-loss trend</div>"+
        "<div class='impv'>Comparison unavailable</div>"+
        "<div class='impd'>With at least 6 games, evaluated moves in both "+
        "windows, and a nonzero earlier average, this compares the average "+
        "points lost per move in your recent games against the games before them. "+
        "It describes measured loss, not a change in playing strength.</div>";
      return;
    }
    var clsMap={good:'imp-good',bad:'imp-bad',flat:'imp-flat'};
    var titleMap={good:'Lower measured loss',bad:'Higher measured loss',flat:'Similar measured loss'};
    var arMap={good:'▼',bad:'▲',flat:'→'};
    var direction = m.delta<0 ? 'down' : (m.delta>0 ? 'up' : 'flat');
    var lessMore = m.delta<0 ? 'losing' : 'losing an extra';
    var pcttxt = Math.abs(m.pct).toFixed(0)+'%';
    var desc = 'Your last '+m.n+' games lose <b>'+m.recent.toFixed(2)+'</b> pts per move, '+
      direction+' '+pcttxt+' from <b>'+m.earlier.toFixed(2)+'</b> pts in the '+m.n+
      ' games before them ('+lessMore+' '+Math.abs(m.delta).toFixed(2)+
      ' pts/move). Based on '+m.recent_moves+' evaluated moves recently and '+
      m.earlier_moves+' earlier. Changes of at least 10% are labeled lower or higher; '+
      'this is a descriptive threshold. Different opponents, positions, and analysis '+
      'settings can change this measure. It does not establish improvement or decline '+
      'in playing strength.';
    if([m.recent_coverage,m.earlier_coverage].some(function(c){
      return c.unknown_games || c.analyzed<c.expected;
    })) desc+=' Analysis coverage is incomplete or unknown in these windows.';
    el.className='improve '+clsMap[m.verdict];
    el.innerHTML="<div class='impl'>Point-loss trend &middot; avg points lost per move</div>"+
      "<div class='impv'><span class='ar'>"+arMap[m.verdict]+"</span>"+
      titleMap[m.verdict]+"<span class='pct'>"+pcttxt+"</span></div>"+
      "<div class='impd'>"+desc+"</div>";
  }
  GR.renderImprove = renderImprove;

  // Drop the "worst game" -- the one with the highest avg points lost per move --
  // so a single collapse does not drag the averages up.
  function gApl(g){ var o=g.p.overall; return o[0] ? (o[1]/o[0]) : 0; }
  function dropWorst(fg){
    if(fg.length<=1) return {list:fg, dropped:null};
    var wi=0, wv=-1;
    fg.forEach(function(g,i){ var a=gApl(g); if(a>wv){ wv=a; wi=i; } });
    var kept=fg.slice(0,wi).concat(fg.slice(wi+1));
    return {list:kept, dropped:fg[wi], apl:wv};
  }
  GR.renderHome = function(){
    var fg=GR.filtered();
    var ex=document.getElementById('exWorst');
    var note=document.getElementById('exWorstNote');
    if(ex && ex.checked){
      var d=dropWorst(fg); fg=d.list;
      if(note) note.textContent = d.dropped
        ? ('Worst game excluded: '+(d.dropped.d||'?')+' ('+d.apl.toFixed(2)+' pts lost per move)')
        : '(Too few games -- nothing excluded.)';
    } else if(note){ note.textContent=''; }
    renderCards(fg);
    renderCharts(fg);
    renderImprove(fg);
  };
  document.addEventListener('grdate', GR.renderHome);
  (function attachEx(){
    var ex=document.getElementById('exWorst');
    if(ex){ ex.addEventListener('change', GR.renderHome); }
    else { document.addEventListener('DOMContentLoaded', attachEx); }
  })();
})();

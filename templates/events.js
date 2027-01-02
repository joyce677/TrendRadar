'use strict';
const $ = selector => document.querySelector(selector);
let {scans, events, stale, platforms} = JSON.parse($('#data').textContent);
const icon = (id, cls='') => `<svg aria-hidden="true" class="ico ${cls}"><use href="#i-${id}"/></svg>`;
const esc = text => text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const stamp = i => scans[i].at.slice(5,16).replace('-','/').replace('T',' ');
const distinct = rows => [...new Set(rows.map(row => row.source))];
const badges = new Map([
  ['澎湃新闻',['澎','#098ca2']], ['今日头条',['头','#ee4841']], ['百度热搜',['百','#4566e2']],
  ['凤凰网',['凤','#c92a39']], ['华尔街见闻',['华','#22558c']], ['财联社热门',['财','#dc3933']],
  ['微博',['微','#f38537']], ['bilibili 热搜',['哔','#e56995']], ['贴吧',['贴','#4289f1']],
  ['抖音',['抖','#26282b']], ['知乎',['知','#1873ec']]
]);
function avatar(source) {
  const [letter,color] = badges.get(source) || [source.slice(0,1),'#80675c'];
  return `<span class="avatar" style="--source:${color}" title="${esc(source)}" aria-hidden="true">${esc(letter)}</span>`;
}

const saveKey = 'trendradar.tracked-events';
let saved = new Set();
try { saved = new Set(JSON.parse(localStorage.getItem(saveKey) || '[]')); } catch {}
let t = scans.length-1, tab = 'timeline', newest = true;
let visible, story, steps, moments, rows, groups, noticeTimer;
const dialog = $('#dialog');
function modal(title, html) {
  $('#dialog-title').textContent = title;
  $('#dialog-body').innerHTML = html;
  dialog.showModal();
  dialog.scrollTop = 0;
}
function notify(text) {
  $('#notice').textContent = text;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => $('#notice').textContent='',2100);
}

function library() {
  const mode = $('#filter').value;
  const term = $('#query').value.trim().toLowerCase();
  const picks = visible.filter(e => (mode==='all' || (mode==='new' ? e.added : saved.has(e.id)))
    && (!term || [e.title,...e.items.map(a=>a.title)].some(x=>x.toLowerCase().includes(term))));
  $('#filter-label').innerHTML = $('#filter').selectedOptions[0].text + `<small>${picks.length}</small>`;
  $('#events').innerHTML = picks.map((e,i) => `
    <button class="event" data-event="${esc(e.id)}" aria-current="${e===story}">
      <span class="num">${String(i+1).padStart(2,'0')}</span><span class="name">${esc(e.title)}${saved.has(e.id)?icon('star'):''}</span>
      <span class="note">${distinct(e.items).length} 家平台 · ${e.items.length} 条报道${e.added?`<b title="本轮新收录 ${e.added} 条">+${e.added}</b>`:''}</span>
    </button>`).join('') || `<div class="empty">${term?'没有匹配的事件':mode==='saved'?'在事件标题旁点星标，即可加入关注。':'本轮没有新增报道。'}<button data-clear>返回全部事件</button></div>`;
  $('#chips').innerHTML = visible.map(e=>`<button data-event="${esc(e.id)}" aria-current="${e===story}">${esc(e.title)}</button>`).join('');
  const chip = $('#chips [aria-current=true]');
  $('#chips').scrollLeft = chip.offsetLeft - $('#chips').offsetLeft - 5;
}
function star() {
  const active = saved.has(story.id);
  $('#save').innerHTML = icon('star')+(active?'已关注':'关注');
  $('#save').setAttribute('aria-pressed',active);
}
function selectEvent(id) {
  if (dialog.open) dialog.close();
  tab = 'timeline';
  $('#stats').classList.remove('open');
  $('#stats-toggle').setAttribute('aria-expanded','false');
  refresh(id);
  if ($('.grid').getBoundingClientRect().top < $('.topbar').offsetHeight) {
    $('.grid').scrollIntoView({block:'start'});
  }
}

function timeline(steps) {
  const nodes = new Map();
  for (const s of steps) {
    if (s.coverage_of) nodes.get(s.coverage_of).reports.push(...s.reports);
    else nodes.set(s.at, {...s, reports: s.reports.slice()});
  }
  return [...nodes.values()];
}

function refresh(id) {
  const at = scans[t].at;
  visible = events.map(e=>{
    const past = e.steps.filter(s=>s.at<=at);
    const latest = past.at(-1);
    return {id:e.id, title:e.title, past, items:past.flatMap(s=>s.reports),
      added:latest?.at===at ? latest.reports.length : 0};
  }).filter(e=>e.past.length).sort((a,b)=>
    b.past.at(-1).at.localeCompare(a.past.at(-1).at) || b.added-a.added || b.items.length-a.items.length);
  $('#date').textContent = scans[t].at.slice(0,16).replaceAll('-','.').replace('T',' ');
  $('#subtitle').innerHTML = `追踪 ${visible.length} 个事件，本轮 <strong>${visible.filter(e=>e.added).length}</strong> 个有新增报道`;
  story = visible.find(e=>e.id===id) || visible[0];
  $('#no-events').hidden = Boolean(story);
  $('.grid').hidden = !story;
  if (!story) return;
  rows = story.items;
  steps = story.past;
  moments = timeline(steps);
  const latest = moments.at(-1);
  const lastBatch = steps.at(-1);
  groups = distinct(rows).map(source=>({source,n:rows.filter(a=>a.source===source).length})).sort((a,b)=>b.n-a.n);
  $('#title').textContent = story.title;
  $('#meta').innerHTML = `<span>首次收录 ${stamp(steps[0].index)}</span>` +
    (moments.length>1 ? `<span>最近进展 ${stamp(latest.index)}</span>` : '') +
    (lastBatch.coverage_of ? `<span>补充收录 ${stamp(lastBatch.index)}</span>` : '');
  $('#count').textContent = rows.length;
  document.title = story.title + ' · 事件追踪 · TrendRadar';
  library();
  star();
  $('#brief').textContent = latest.brief;
  renderStats();
  $('#platform').replaceChildren(new Option('全部平台',''), ...groups.map(g=>new Option(g.source,g.source)));
  $('#period').replaceChildren(new Option('全部时间',''), ...steps.slice().reverse().map(s=>new Option(stamp(s.index)+' 新增','n'+s.index)),
    ...scans.slice(0,t+1).map((_,i)=>new Option(stamp(i)+' 在榜','r'+i)).reverse());
  renderView();
}

function sourceRows(all=false) {
  return groups.slice(0,all?groups.length:5).map(g=>`
    <button class="source-row" data-source="${esc(g.source)}">${avatar(g.source)}
      <span>${esc(g.source)}</span><span class="track"><i style="--w:${g.n/groups[0].n*100}%"></i></span><b>${g.n}</b>
    </button>`).join('');
}
function plot() {
  const start = Math.max(steps[0].index,t-5);
  const counts = scans.slice(start,t+1).map(s=>rows.filter(a=>a.ranks[s.at]).length);
  const max = Math.max(1,...counts);
  const pts = counts.map((n,i)=>({x:t>start ? 6+88*i/(t-start) : 50, y:82-56*n/max,n}));
  const line = pts.map(p=>p.x+','+p.y).join(' ');
  return `<div class="plot">
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#ed5550" stop-opacity=".22"/><stop offset="1" stop-color="#f5756d" stop-opacity=".01"/></linearGradient></defs>
      <path d="M0 26H100 M0 54H100 M0 82H100" fill="none" stroke="#e7e1dd" stroke-dasharray="2 3" vector-effect="non-scaling-stroke"/>
      <polygon points="${pts[0].x},90 ${line} ${pts.at(-1).x},90" fill="url(#wash)"/>
      <polyline points="${line}" stroke="#df4642" stroke-width="2" vector-effect="non-scaling-stroke" fill="none" stroke-linejoin="round"/>
    </svg>
    ${pts.map((p,i)=>`<button data-scan="${i+start}" style="left:${p.x}%;width:16%" title="${stamp(i+start)} · ${p.n} 条在榜" aria-label="查看 ${stamp(i+start)} 在榜的 ${p.n} 条报道"><span style="top:${p.y}%">${p.n}</span><i style="top:${p.y}%"></i></button>`).join('')}
  </div><div class="axis">${stamp(start)}<span>${t>start?stamp(t):''}</span></div>`;
}
function renderStats() {
  const failure = scans[t].failed.map(k=>platforms[k] || k).join('、');
  $('#stats-toggle').innerHTML = `${icon('chart')}${groups.length} 家平台 · 累计 ${rows.length} 条 · 本轮新增 ${story.added}${icon('chevron','down')}`;
  $('#stats').innerHTML = `
    <section class="stat-card">
      <div class="metric-title"><h3>事件概览</h3>${icon('chart')}</div>
      <div class="counts"><span>累计报道<strong>${rows.length}<small>条</small></strong></span><span>本轮新增<strong>${story.added}<small>条</small></strong></span></div>
      <div class="trend"><div class="legend">在榜报道走势<small>近 ${Math.min(6,t-steps[0].index+1)} 轮</small></div>${plot()}</div>
      ${failure?`<button data-info class="warning">${icon('info')}本轮未更新 · ${esc(failure)}</button>`:''}
    </section>
    <section class="platforms"><div class="metric-title"><h3>报道来源</h3><button data-all>${groups.length} 家平台 ${icon('next')}</button></div>${sourceRows()}</section>`;
}
function report(a, at=a.first, supplemental=false) {
  const title = esc(a.title);
  const headline = /^https?:\/\//i.test(a.url)
    ? `<a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">${title} ${icon('out')}</a>`
    : `<span class="report-title">${title}</span>`;
  return `<li class="report"><div class="byline">${avatar(a.source)}<strong>${esc(a.source)}</strong><span>${stamp(at)}</span><span class="rank">第 ${a.ranks[scans[at].at]} 名</span>${supplemental?'<span class="coverage-note">补充报道</span>':''}</div>
    ${headline}<button class="reason" data-ref="${rows.indexOf(a)}">上榜记录 ${icon('next')}</button></li>`;
}
function renderView() {
  const isTimeline = tab==='timeline';
  $('#filters').hidden = isTimeline;
  $('#timeline').setAttribute('aria-pressed',isTimeline);
  $('#reports').setAttribute('aria-pressed',!isTimeline);
  $('#order').innerHTML = icon('sort')+(newest?'最新在前':'最早在前');
  $('#order').hidden = !isTimeline && $('#period').value!=='';
  if (!isTimeline) {
    const period = $('#period').value;
    const type = period[0], index = Number(period.slice(1));
    const source = $('#platform').value;
    const articles = rows.filter(a=>(!source || a.source===source) &&
      (!type || (type==='n' ? a.first===index : a.ranks[scans[index].at])));
    articles.sort((a,b)=>type ? a.ranks[scans[index].at]-b.ranks[scans[index].at] :
      (newest?-1:1)*(a.first-b.first) || a.ranks[scans[a.first].at]-b.ranks[scans[b.first].at]);
    $('#reset').disabled = !type && !source;
    $('#content').innerHTML = articles.length ? `<div class="result-note">${articles.length} 条报道 · ${type==='r'?'本轮排名':'首次收录排名'}</div><ul class="articles">${articles.map(a=>report(a,type==='r'?index:a.first)).join('')}</ul>` :
      '<div class="empty">这次筛选没有匹配的报道。<button data-reset>查看全部报道</button></div>';
    return;
  }
  const list = newest ? moments.slice().reverse() : moments;
  $('#content').innerHTML = '<ol class="moments">'+list.map(s=>{
    const names = distinct(s.reports);
    const caption = names.slice(0,2).join('、')+(names.length>2?`等 ${names.length} 家平台`:'');
    const first = s===moments[0], latest = s.index===t;
    const thisRound = s.reports.filter(a=>a.first===t && a.first!==s.index).length;
    const supplemental = s.reports.filter(a=>a.first!==s.index).length;
    const note = thisRound ? `本轮补充 ${thisRound} 条报道` : supplemental ? `后续补充 ${supplemental} 条报道` : '';
    const [day,time] = stamp(s.index).split(' ');
    return `<li class="moment${latest?' latest':''}">
      <div class="entry-head"><time datetime="${s.at}">${day.replace('/','月')}日 <b>${time}</b>${first?'<small>首次收录</small>':latest?'<small>新进展</small>':''}</time>
        <button class="more" aria-expanded="false" aria-controls="list-${s.index}" data-expand="${s.index}">${s.reports.length} 条报道 ${icon('chevron','down')}</button></div>
      <button class="moment-title" data-expand="${s.index}" aria-controls="list-${s.index}" aria-expanded="false">${esc(s.label)}</button>
      <div class="byline"><span class="avatars">${names.slice(0,3).map(avatar).join('')}</span><span>${esc(caption)}</span>${note?`<span class="coverage-note">${note}</span>`:''}</div>
      <div id="list-${s.index}" class="expand" hidden></div></li>`;
  }).join('')+'</ol>';
}
function expand(n) {
  const panel = $('#list-'+n);
  panel.hidden = !panel.hidden;
  const picks = moments.find(s=>s.index===n).reports.slice().sort((a,b)=>b.first-a.first);
  panel.innerHTML = panel.hidden ? '' : `<ul class="articles">${picks.map(a=>report(a,a.first,a.first!==n)).join('')}</ul>`;
  for (const b of document.querySelectorAll(`[data-expand="${n}"]`)) b.setAttribute('aria-expanded',!panel.hidden);
}
function showReports(source='',period='',move=true) {
  if (dialog.open) dialog.close();
  tab='reports';
  $('#platform').value = source;
  $('#period').value = period;
  renderView();
  if (move) $('.toolbar').scrollIntoView({block:'start'});
}
function showRank(a) {
  const log = scans.slice(0,t+1).map((s,i)=>{
    const rank = a.ranks[s.at];
    return rank?`<span>${stamp(i).replace(' ','<br>')}<b>第 ${rank} 名</b></span>`:'';
  }).join('');
  modal('上榜记录',`<ul class="articles">${report(a)}</ul><div class="rank-log">${log}</div>`);
}
function explain() {
  modal('数据说明',`
    <p><b>事件与摘要</b>新事实会形成时间线节点。不同媒体补充报道同一进展时，归入原节点，仍保留各自的收录时间。AI 根据榜单标题归纳，可能误分或遗漏。展开节点可核对来源。</p>
    <p><b>近 7 天记录 · 北京时间</b>收录时间是抓取时间。同平台同标题在保留期内只计一次，跨平台分别统计。回看快照可查看当时的摘要和来源。</p>
    <p><b>在榜与新增</b>折线按抓取批次等距排列，最多展示最近 6 轮。点击圆点查看该轮在榜的相关报道。未更新平台不计入该轮在榜数。</p>
    <p><b>我的关注</b>星标保存在当前浏览器，不影响新闻推送。</p>`);
}

function indexEvents() {
  const scanIndex = new Map(scans.map((s,i)=>[s.at,i]));
  for (const e of events) {
    for (const step of e.steps) {
      step.index = scanIndex.get(step.at);
      for (const row of step.reports) row.first = step.index;
    }
  }
  $('#stale').hidden=!stale;
  if (stale) {
    $('#stale').textContent='本轮尚未更新事件分析。最近一次分析于 '+stamp(scans.length-1)+'（北京时间）。';
  }
  $('#time').replaceChildren(...scans.map((s,i)=>new Option(s.at.slice(0,16).replace('T',' ')+(i===scans.length-1?' · 最新':''),i)).reverse());
  $('#time').value = t;
}
indexEvents();
$('#time').onchange = e=>{
  t=Number(e.target.value);
  $('#query').value='';
  $('#filter').value='all';
  selectEvent(story?.id);
};
$('#find').onclick = ()=>{
  const query = $('#query');
  query.hidden=!query.hidden;
  $('#find').setAttribute('aria-expanded', !query.hidden);
  if (query.hidden) {query.value='';library();} else query.focus();
};
$('#filter').onchange=library;
$('#query').oninput=library;
$('#save').onclick=()=>{
  if (saved.has(story.id)) saved.delete(story.id); else saved.add(story.id);
  star();
  library();
  try {
    localStorage.setItem(saveKey,JSON.stringify([...saved]));
    notify(saved.has(story.id)?'已加入我的关注，仅保存在此浏览器':'已取消关注');
  } catch {notify('当前浏览器限制储存，选择仅在本页生效');}
};
$('#basis').onclick=()=>{
  const latest = moments.at(-1);
  modal('进展摘要依据',`<ul class="articles">${latest.reports.filter(a=>a.first===latest.index).map(a=>report(a)).join('')}</ul>`);
};
$('#explain').onclick=explain;
$('#close').onclick=()=>dialog.close();
dialog.onclick=e=>{
  if (e.target!==dialog) return;
  const r=dialog.getBoundingClientRect();
  if (e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom) dialog.close();
};
$('#browse').onclick=()=>{
  modal('选择事件','');
  $('#dialog-body').append($('.library'));
  $('#close').focus();
};
dialog.onclose=()=>{
  const lib=$('#dialog-body .library');
  if (lib) $('.grid').prepend(lib);
};
$('#stats-toggle').onclick=e=>e.currentTarget.setAttribute('aria-expanded',$('#stats').classList.toggle('open'));
$('#order').onclick=()=>{newest=!newest;renderView()};
$('#timeline').onclick=()=>{tab='timeline';renderView()};
$('#reports').onclick=$('#reset').onclick=()=>showReports('','',false);
$('#platform').onchange=$('#period').onchange=renderView;
document.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if (!b) return;
  const d=b.dataset;
  if ('event' in d) selectEvent(d.event);
  if ('clear' in d) {$('#filter').value='all';$('#query').value='';library();}
  if ('expand' in d) expand(+d.expand);
  if ('ref' in d) showRank(rows[d.ref]);
  if ('scan' in d) showReports('','r'+d.scan);
  if ('source' in d) showReports(d.source);
  if ('all' in d) modal('全部报道来源',sourceRows(true));
  if ('info' in d) explain();
  if ('reset' in d) showReports();
});
refresh(location.hash.slice(1));

window.trendLive?.subscribe(async (next, changed)=>{
  if (!next.hasEvents) { location.replace('index.html'); return; }
  if (!changed('events','trends','config')) return;
  const fresh = await window.trendLive.read('/events');
  if (dialog.open) return false;
  const pinned = t === scans.length-1 ? null : scans[t].at;
  const source = $('#platform').value, period = $('#period').value;
  const time = period && scans[Number(period.slice(1))]?.at;
  const expanded = [...document.querySelectorAll('.more[aria-expanded=true]')].map(el=>scans[+el.dataset.expand].at);
  const scroll = $('#events').scrollTop;
  const id = story?.id;
  ({scans,events,stale,platforms}=fresh);
  t = pinned ? scans.findIndex(s=>s.at===pinned) : scans.length-1;
  if (t<0) {t=scans.length-1;notify('所选快照已过期，已切换到最新一轮');}
  indexEvents();
  refresh(id);
  if (story && story.id===id){
    if (tab==='reports'){
      const index = scans.findIndex(s=>s.at===time);
      const choice=period[0]+index;
      showReports(groups.some(g=>g.source===source)?source:'',
        [...$('#period').options].some(o=>o.value===choice)?choice:'',false);
    } else {
      for (const moment of moments) if (expanded.includes(moment.at)) expand(moment.index);
    }
    $('#events').scrollTop = scroll;
  }
});

'use strict';
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const data = JSON.parse($('#data').textContent);
const server = data.server;
let topicsEnabled = !server || data.topicsEnabled;
const pane = $('#workspace'),
  dialog = $('#dialog'),
  body = $('#inside');
const icons = {
  trash: 'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  book: 'M6 4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4Z',
  gear: 'm9 3 .7-1h4.6L15 4l2 .9 2.3-.2 2.2 4-1.5 2v2.6l1.5 2-2.2 4-2.3-.2-2 .9-.7 2H9.7L9 20l-2-.9-2.3.2-2.2-4 1.5-2v-2.6l-1.5-2 2.2-4 2.3.2L9 4Z M16 12a4 4 0 1 0-8 0 4 4 0 0 0 8 0Z',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3.5 2.5',
  down: 'm6 9 6 6 6-6',
  right: 'm9 6 6 6-6 6',
  close: 'm6 6 12 12M6 18 18 6',
  search: 'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM16 16l5 5',
  arrow: 'M6 18 18 6M7 6h11v11',
  copy: 'M9 9h11v12H9zM5 15H3V3h11v2',
  file: 'M14 3H5v18h14V8ZM14 3v5h5M9 12h6M9 16h4',
  trend: 'm3 17 6-7 4 4 8-9M15 5h6v6',
  bolt: 'M14 2 4 14h7l-1 8 10-12h-7Z',
  flame: 'M13 2c2 7-2.5 7 .5 11 2-1 3-3 3-5 7 7 2 14-4.5 14C4 22 1 13 8 7c0 3 1 4 1 4 1-4 2-5 4-9Z',
  layers: 'm2 7 10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',
  bulb: 'M9 18c0-3.5-4-4.5-4-9a7 7 0 1 1 14 0c0 4.5-4 5.5-4 9ZM10 22h4',
  check: 'm4 13 5 5L20 6',
  plus: 'M5 12h14M12 5v14',
  download: 'M12 2v13M7 10l5 5 5-5M4 15v6h16v-6',
  rss: 'M4 4a16 16 0 0 1 16 16M4 10a10 10 0 0 1 10 10M5 17a1 1 0 1 1-.01 0',
  graph: 'M4 3v17h17M9 15v-4m5 4V5m5 10V8',
  edit: 'M14 5l5 5M4 20l1-5L17 3l4 4-12 12Z',
};
const ic = (k) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[k]}"/></svg>`;
const esc = (x) =>
  String(x ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
const fmt = (t) => (t ? t.slice(5, 16).replace('-', '/').replace('T', ' ') : '—');
const date = (t) => (t ? t.slice(0, 16).replace('T', ' ') : '暂无数据');
const option = (v, t, on = false) => `<option value="${esc(v)}" ${on ? 'selected' : ''}>${esc(t)}</option>`;
const link = (url, t) =>
  /^https?:\/\/[^\s]+$/i.test(url)
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(t)} ${ic('arrow')}</a>`
    : esc(t);
const sortKeys = ['全网热议', '跨平台扩散', '快速崛起', '突然上榜'];
const states = ['待研究', '准备创作', '已发布', '已放弃'];
const badges = ['flame', 'layers', 'trend', 'bolt'];
const badge = (t) =>
  `<span class="tag t${sortKeys.indexOf(t)}">${ic(badges[sortKeys.indexOf(t)] || 'check')}${esc(t)}</span>`;
const sourceColors = {
  今日头条: ['头', '#e94b41'],
  微博: ['微', '#f28c29'],
  百度热搜: ['百', '#4267ed'],
  抖音: ['抖', '#282a30'],
  'bilibili 热搜': ['哔', '#ed78a3'],
  华尔街见闻: ['华', '#375d86'],
  财联社热门: ['财', '#d93d3c'],
  知乎: ['知', '#1677ea'],
  澎湃新闻: ['澎', '#0e99aa'],
  贴吧: ['贴', '#408bf4'],
  凤凰网: ['凤', '#bf273b'],
};
function avatar(s) {
  const [letter, color] = sourceColors[s] || [s.slice(0, 1), '#746560'];
  return `<span title="${esc(s)}" class="avatar" style="--avatar:${color}">${esc(letter)}</span>`;
}
function stored(k, def) {
  try {
    return JSON.parse(localStorage.getItem(k)) ?? def;
  } catch {
    return def;
  }
}
const storageKey = 'trendradar.topics.v1';
let session = { admin: false },
  saved = server ? [] : stored(storageKey, []);
let view,
  selected,
  scanKey = '',
  sourceData = data,
  candidates = [],
  cards = [],
  query = '',
  filter = '全部',
  expanded = false,
  page = 0,
  source = '',
  onlyMatch = false,
  days = 90;
let serial = 0,
  timer,
  lastView;
const getSaved = (id) => saved.find((s) => s.id === id);
const personal = stored('trendradar.navigation-keywords', { all: true });
const follows = (c) =>
  (c.words || []).some((w) => personal.all || (personal.ids || personal).includes?.(data.groupIds?.[w] || w));

function toast(t) {
  $('#toast').textContent = t;
  $('#toast').hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($('#toast').hidden = true), 2700);
}
async function api(path, method = 'GET', value) {
  const res = await fetch('/api/' + path, {
    method,
    headers: { 'X-TrendRadar': 'studio', 'Content-Type': 'application/json' },
    body: JSON.stringify(value),
  });
  const result = await res.json().catch(() => ({}));
  if (res.status === 401 && path !== 'session') {
    session.admin = false;
    saved = [];
    navigation();
  }
  if (!res.ok) throw Error(result.error || '操作未完成，请检查服务状态');
  return result;
}
function modal(title, html) {
  $('#dialog-title').textContent = title;
  body.innerHTML = html;
  if (!dialog.open) dialog.showModal();
  body.scrollTop = 0;
}
$('#close').innerHTML = ic('close');
$('#close').onclick = () => dialog.close();
dialog.onclick = (e) => {
  if (
    e.target === dialog &&
    (e.clientX < dialog.getBoundingClientRect().left || e.clientX > dialog.getBoundingClientRect().right)
  )
    dialog.close();
};
function navigation() {
  const a = (id, url, label) => `<a href="${url}" ${view === id ? 'aria-current="page"' : ''}>${label}</a>`;
  $('#nav').innerHTML =
    (topicsEnabled ? a('topics', 'topics.html', '热点选题') : '') +
    a('news', 'index.html', '热门新闻') +
    (data.events ? a('events', 'events.html', '事件追踪') : '') +
    (server ? a('early', '/early', '早期发现') + a('history', '/history', '历史复盘') : '');
  $('#tools').innerHTML =
    (topicsEnabled
      ? `<a class="library ${view === 'library' ? 'active' : ''}" href="topics.html#library">${ic('book')}我的选题${saved.length ? `<b>${saved.length}</b>` : ''}</a>`
      : '') +
    (server
      ? `<a class="gear ${view === 'admin' ? 'active' : ''}" href="/admin" aria-label="管理后台" title="管理后台">${ic('gear')}</a>`
      : '');
  $('#edition').textContent =
    `TrendRadar   /   ${server ? '服务器版 · SQLite' : 'GitHub 版 · 静态页面'}   /   北京时间`;
}
function hero(label, title, sub) {
  $('#kicker').textContent = label;
  $('#title').textContent = title;
  $('#intro').innerHTML = sub;
  document.title = title + ' · TrendRadar';
}
function empty(text) {
  return `<div class="empty">${ic('layers')}<p>${esc(text)}</p></div>`;
}
function search(ph = '搜索选题或来源') {
  return `<label class="search">${ic('search')}<input type="search" aria-label="${ph}" id="query" placeholder="${ph}" value="${esc(query)}"></label>`;
}
function tabs(list) {
  return list
    .map((t) => `<button class="tab" data-filter="${t}" aria-pressed="${t === filter}">${t}</button>`)
    .join('');
}
let wait;
function bindSearch(fn, delay = 0) {
  clearTimeout(wait);
  $('#query').oninput = (e) => {
    query = e.target.value;
    page = 0;
    clearTimeout(wait);
    wait = setTimeout(() => fn().catch?.((err) => toast(err.message)), delay);
  };
}
function saveIcon(c) {
  if (!topicsEnabled) return '';
  const yes = !!getSaved(c.id);
  return `<button class="save ${yes ? 'chosen' : ''}" data-save="${c.id}" aria-label="${yes ? '已收藏，编辑选题' : '加入选题库'}" title="${yes ? '编辑选题' : '加入选题库'}">${ic('book')}</button>`;
}
function followed(c) {
  return follows(c) ? '<span class="follow">关注</span>' : '';
}
function row(c, i) {
  const r = c.reports;
  return `<article class="candidate ${c.id === selected ? 'active' : ''}" data-row="${c.id}">
 <button data-pick="${c.id}" class="pick"><span class="number">${(i + 1 + '').padStart(2, '0')}</span>
 <span class="item"><span class="headline">${esc(c.title)}${followed(c)}</span>
 <span class="rowmeta">${badge(c.tags[0])}<span class="source-stack">${r
   .slice(0, 4)
   .map((x) => avatar(x.source))
   .join('')}</span>
 <span>${c.count} 家平台</span><i></i><span>最高第 ${c.best} 名</span><time>${fmt(c.at)}</time></span></span></button>
 ${saveIcon(c)}</article>`;
}
function rankChart(points) {
  if (!points.length) return '';
  if (points.length === 1)
    return `<section class="first-seen"><h3>${ic('graph')}在榜平台变化</h3><p>首轮观测到 ${points[0][1]} 家平台在榜，下一次上榜后可查看走势。</p></section>`;
  const list = points.slice(-48),
    hi = Math.max(...list.map((p) => p[1]));
  const w = 300,
    x = (i) => 8 + (i * 284) / (list.length - 1),
    y = (v) => 60 - (v / hi) * 47;
  const path = list.map((p, i) => `${x(i)},${y(p[1])}`).join(' ');
  return `<section><h3>${ic('graph')}在榜平台变化<small>最近 ${list.length} 次在榜采样</small></h3>
 <svg class="spark" viewBox="0 0 ${w} 68" aria-label="在榜平台数趋势">
 <defs><linearGradient id="slope" x2="0" y2="1"><stop stop-color="#df362b" stop-opacity=".2"/><stop offset="1" stop-color="#df362b" stop-opacity="0"/></linearGradient></defs>
 <path d="M8 60H292M8 35H292M8 10H292" stroke="#edeae6" stroke-dasharray="3 3"/>
 <polygon points="8,60 ${path} 292,60" fill="url(#slope)"/><polyline points="${path}" fill="none" stroke="#db392e" stroke-width="2"/>
 ${list.map((p, i) => `<circle cx="${x(i)}" cy="${y(p[1])}" r="${list.length > 20 ? 2 : 3}" fill="#fff" stroke="#db392e" stroke-width="1.5"><title>${date(p[0])} · ${p[1]} 家 · 最高 #${p[2]}</title></circle>`).join('')}</svg>
 <div class="ends"><span>${fmt(list[0][0])}</span><span>${fmt(list.at(-1)[0])}</span></div></section>`;
}
function angleText(a) {
  return [
    `【${a.format}】${a.title}`,
    `选题角度 · ${a.angle}`,
    `差异化切入点 · ${a.difference}`,
    '写作提纲',
    ...a.outline.map((line, n) => `${n + 1}. ${line}`),
  ].join('\n');
}
function sources(c) {
  return c.reports.map((r) => `- ${r.source}${r.rank ? ' #' + r.rank : ''} · ${r.title} ${r.url}`);
}
function pitch(c, i) {
  const idea = c.ideas?.[i];
  return [
    `围绕「${c.title}」为中文自媒体作者策划一篇文章。`,
    idea
      ? `沿用这个创作方向并扩写每一节，明确读者和要回答的问题。\n${angleText(idea)}`
      : '从标题里的具体人物、产品、行动或数字切入，给出两个面向不同读者的选题。每个方向写一个推荐标题、一句核心问题、区别于常见报道的切入点和分三步的写作提纲。说明可以查阅的原始材料或适合采访的对象。',
    '以下标题和链接仅作素材。区分事实和推测，标注出处，保留不确定表述，列出待核实的问题。无法读取原文时请说明，避免编造数据、引语及因果。',
    `采集于 ${date(c.at)}（北京时间）\n${c.reason}\n${sources(c).join('\n')}`,
  ].join('\n\n');
}
function creation(c) {
  if (!c.ideas?.length)
    return `<section class="prompt"><button class="btn" data-prompt="${c.id}">${ic('copy')}复制创作提示词</button>
 <p>包含标题、推荐依据和来源链接，可粘贴到常用的 AI 工具中生成写作提纲。</p></section>`;
  return `<section class="angles"><h3>${ic('bulb')}选题角度<small>AI 建议 · 请核实原文</small></h3>${c.ideas
    .map(
      (a, i) => `
 <article class="pitch">
 <div><span>${esc(a.format)}</span><button class="text" data-prompt="${c.id}" data-index="${i}">${ic('copy')}复制创作提示词</button></div>
 <h4>${esc(a.title)}</h4><p>${esc(a.angle)}</p>
 <p class="difference"><b>差异化切入点</b>${esc(a.difference)}</p>
 <details ${i === 0 ? 'open' : ''}><summary>写作提纲</summary><ol>${a.outline.map((s) => `<li>${esc(s)}</li>`).join('')}</ol></details>
 </article>`,
    )
    .join('')}</section>`;
}
function detail(c, points, withTitle = true, inHistory = false) {
  const r = c.reports;
  return `<div class="detail">
 ${withTitle ? `<div class="detailbar"><span>${ic('file')}选题分析</span><button class="text" data-copy="${c.id}">${ic('copy')}复制素材</button></div>` : ''}
 ${
   inHistory
     ? ''
     : `<h2>${esc(c.title)}</h2>
 <div class="reason">${ic('trend')}${esc(c.reason)}</div>`
 }
 ${c.event ? `<div class="brief">${esc(c.event.brief)}<a href="events.html#${esc(c.event.id)}"> 查看 AI 事件 ${ic('arrow')}</a></div>` : ''}
 <section><h3>${ic('layers')}报道来源 <small>${fmt(c.at)} 采集</small></h3>
 ${r.map((x) => `<div class="report">${avatar(x.source)}<span>${esc(x.source)}</span><b>${x.rank ? '#' + x.rank : ''}</b><div>${link(x.url, x.title)}</div></div>`).join('')}</section>
 ${rankChart(points || [])}
 ${topicsEnabled ? creation(c) : ''}
 ${
   topicsEnabled
     ? `<div class="actions"><button class="primary" data-save="${c.id}">${ic(getSaved(c.id) ? 'edit' : 'book')}${getSaved(c.id) ? '编辑选题' : '加入选题库'}</button>
 <button class="btn" data-download="${c.id}">${ic('download')}导出</button>${withTitle ? '' : `<button class="btn" data-copy="${c.id}">${ic('copy')}复制</button>`}</div>`
     : ''
 }
 ${server && !c.feed && !inHistory ? `<button data-story="${c.id}" class="text historyLink">查看完整传播记录 ${ic('right')}</button>` : ''}
 </div>`;
}
function choose(id, mobile = false) {
  const c = cards.find((c) => c.id === id);
  if (!c) return;
  selected = c.id;
  const points = (sourceData.tracks?.[id] || []).filter((p) => p[0] <= c.at);
  const content = detail(c, points);
  if ($('#panel')) {
    $('#panel').innerHTML = content;
    $('#panel').scrollTop = 0;
  }
  $$('[data-row]').forEach((el) => el.classList.toggle('active', el.dataset.row === id));
  if (mobile && matchMedia('(max-width:940px)').matches) modal('选题详情', detail(c, points, false));
}
async function showCards() {
  const q = query.trim().toLowerCase();
  const list = candidates.filter(
    (c) =>
      (filter === '全部' || (filter === '我的关注' ? follows(c) : c.tags.includes(filter))) &&
      [c.title, ...c.words, ...c.reports.flatMap((x) => [x.title, x.source])].some((t) =>
        t.toLowerCase().includes(q),
      ),
  );
  cards = expanded ? list : list.slice(0, 10);
  if (!cards.some((c) => c.id === selected)) selected = cards[0]?.id;
  $('#results').innerHTML = cards.length
    ? cards.map(row).join('') +
      (list.length > 10
        ? `<button class="more" data-action="more">${expanded ? '收起列表' : `查看全部 ${list.length} 条选题`}${ic('down')}</button>`
        : '')
    : empty('没有匹配的选题，换个时间或筛选条件试试。');
  $('#panel').innerHTML = '';
  if (cards.length) choose(selected);
  else
    $('#panel').innerHTML =
      `<div class="detail"><h2>如何挑选？</h2><p class="muted">切换采集时间，或在热门新闻里设置你关注的关键词。</p><a class="text" href="index.html#following">查看我的关注 ${ic('right')}</a></div>`;
}
function timeOptions(times) {
  return option('', '近 24 小时') + times.map((t) => option(t, fmt(t), t === scanKey)).join('');
}
async function topics(id) {
  const turn = ++serial;
  sourceData = server && scanKey ? await api('topics.json?at=' + encodeURIComponent(scanKey)) : data;
  if (turn !== serial) return;
  const times = data.times || data.scans.map((s) => s.at).reverse();
  const end = scanKey || data.scans.at(-1)?.at;
  const recent = sourceData.scans.filter((s) =>
    scanKey ? s.at === scanKey : new Date(end) - new Date(s.at) <= 86400000,
  );
  const scan = recent.at(-1);
  const map = new Map(recent.flatMap((s) => s.cards).map((c) => [c.id, c]));
  candidates = [...map.values()].sort(
    (a, b) =>
      Number(follows(b)) - Number(follows(a)) ||
      b.burst - a.burst ||
      b.at.localeCompare(a.at) ||
      b.count - a.count ||
      a.best - b.best,
  );
  const isOld = scan && (Date.now() - new Date(scan.at)) / 36e5 > 2;
  hero(
    'TOPIC RADAR',
    '热点选题',
    scan
      ? `<span>${scanKey ? '本轮' : '近 24 小时'}精选 <strong>${candidates.length}</strong> 个选题</span><i></i><span>${ic('clock')}${fmt(scan.at)} ${scanKey ? '快照' : '采集'}</span>`
      : '等待首轮采集',
  );
  const sameView = Boolean($('#period'));
  if (!sameView)
    pane.innerHTML = `<div class="controls">
 <div class="tabs">${tabs(['全部', '我的关注', ...sortKeys])}</div>
 <div class="filters">${search()}<label class="select">${ic('clock')}<select id="period" aria-label="选择采集快照">${timeOptions(times)}</select>${ic('down')}</label></div>
 </div>
 <div class="columns"><div><div class="box list" id="results"></div>
 <div class="footnote"></div></div>
 <aside id="panel" class="box"></aside></div>`;
  if (sameView) {
    $('#period').innerHTML = timeOptions(times);
    $('#query').value = query;
    $$('[data-filter]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.filter === filter));
  }
  $('.footnote').innerHTML = [
    server
      ? data.paused
        ? '已暂停采集'
        : `${data.mode === 'github' ? 'GitHub 榜单' : 'NewsNow 热榜'} · 每 ${data.minutes} 分钟检查`
      : 'GitHub Actions · 每小时计划采集',
    isOld && !scanKey ? '数据距今超过 2 小时' : '',
    scan?.failed.length ? '未更新平台 ' + esc(scan.failed.join('、')) : '',
    scan && !scan.timely ? '最近两次采样间隔过长或缺少上轮数据，本轮仅判断跨平台信号' : '',
  ]
    .filter(Boolean)
    .join('　·　');
  $('#period').onchange = (e) => {
    scanKey = e.target.value;
    reset();
    topics();
  };
  bindSearch(showCards);
  if (id) {
    selected = id;
    expanded = candidates.findIndex((c) => c.id === id) >= 10;
  }
  await showCards();
  if (id) {
    if (map.has(id)) choose(id, true);
    else if (server) await showStory(id);
    else toast('该选题已超出七天归档');
  }
}
let detailCard;
dialog.addEventListener('close', () => {
  detailCard = null;
});
function findCard(id) {
  return [detailCard, ...cards, ...saved.map((x) => x.card), ...candidates].find((c) => c?.id === id);
}
function markdown(c) {
  const item = getSaved(c.id);
  return [
    '# ' + c.title,
    date(c.at) + ' 北京时间',
    c.reason,
    c.event?.brief ? 'AI 标题摘要 · ' + c.event.brief : '',
    '## 报道来源',
    ...sources(c),
    ...(c.ideas?.length ? ['## AI 选题建议', ...c.ideas.map(angleText)] : []),
    '## 创作提示词',
    pitch(c),
    item ? `## ${item.status}\n${item.tags}\n${item.note}` : '',
  ]
    .filter(Boolean)
    .join('\n\n');
}
function download(name, content) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], { type: 'text/plain;charset=utf-8' }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
async function persist(item, remove = false) {
  if (server) saved = await api('saved', remove ? 'DELETE' : 'PUT', item);
  else {
    const next = saved.filter((x) => x.id !== item.id);
    if (!remove) next.unshift(item);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      throw Error('浏览器无法保存，请允许本地存储或清理空间');
    }
    saved = next;
  }
  navigation();
}
function updated(item) {
  const c =
    item.latest ||
    data.scans
      .flatMap((x) => x.cards)
      .reverse()
      .find((c) => c.id === item.id);
  return c &&
    c.at > item.card.at &&
    (c.count > item.card.count ||
      c.best < item.card.best ||
      c.reports.some((r) => !item.card.reports.some((o) => o.source === r.source && o.title === r.title)) ||
      (c.event?.at || '') > (item.card.event?.at || ''))
    ? c
    : null;
}
function edit(c) {
  if (server && !session.admin) return login(() => edit(c));
  const prev = getSaved(c.id),
    original = prev?.card || c;
  modal(
    prev ? '编辑选题' : '加入选题库',
    `<form id="edit" class="form"><div class="edit-scroll">
 <h2>${esc(original.title)}</h2>
 <div class="muted">${server ? '保存至私人选题库，可跨设备查看' : '仅保存在此浏览器，可在我的选题导出备份'}</div>
 <label>创作状态<span class="selectbox"><select name="status">${states.map((t) => option(t, t, prev?.status === t)).join('')}</select>${ic('down')}</span></label>
 <label>标签<input name="tags" maxlength="120" placeholder="如 科技、深度稿" value="${esc(prev?.tags)}"></label>
 <label>私人备注<textarea name="note" maxlength="5000" rows="4" placeholder="记录灵感、采访对象或待查资料…">${esc(prev?.note)}</textarea></label>
 </div><div class="edit-footer">
 ${prev ? `<button class="text danger" type="button" data-remove="${c.id}">${ic('trash')}删除</button>` : ''}
 <button class="btn" type="button" data-action="cancel">取消</button>
 <button class="primary" type="submit">保存选题</button></div></form>`,
  );
  $('#edit').onsubmit = async (e) => {
    e.preventDefault();
    const button = $('[type=submit]', e.target);
    button.disabled = true;
    try {
      await persist({ id: c.id, card: original, ...Object.fromEntries(new FormData(e.target)) });
      dialog.close();
      toast('选题已保存');
      await refreshAfterEdit();
    } catch (err) {
      button.disabled = false;
      $('.form-error', body)?.remove();
      const msg = document.createElement('p');
      msg.className = 'error form-error';
      msg.textContent = err.message;
      $('.edit-scroll').prepend(msg);
    }
  };
}
async function refreshAfterEdit() {
  if (view === 'topics') await showCards();
  else if (view === 'library') library();
  else if (view === 'early') await listFeeds();
}
function removeTopic(id) {
  const item = getSaved(id);
  if (!item) return;
  modal(
    '删除选题',
    `<div class="form"><h2>${esc(item.card.title)}</h2>
 <p class="muted">删除后，选题库中的收藏、标签和私人备注将一并移除。原始报道和热榜记录会保留。</p>
 <div class="actions confirm"><button class="btn" data-action="cancel">取消</button><button class="primary" id="confirm-delete">确认删除</button></div>
 <span class="error" role="alert"></span></div>`,
  );
  $('#confirm-delete').onclick = async (e) => {
    const button = e.currentTarget;
    button.disabled = true;
    try {
      await persist({ id }, true);
      dialog.close();
      toast('已删除选题');
      await refreshAfterEdit();
    } catch (err) {
      button.disabled = false;
      $('.error', body).textContent = err.message;
    }
  };
}
async function libraryList() {
  cards = saved.map((x) => x.card);
  const list = saved.filter(
    (x) =>
      (filter === '全部' || x.status === filter) &&
      [x.card.title, x.tags, x.note].join(' ').toLowerCase().includes(query.toLowerCase()),
  );
  $('#library-list').innerHTML =
    list
      .map(
        (x) => `<article class="entry">
 <div class="line"><span class="pill">${x.status}</span><time>${fmt(x.card.at)} 收藏快照</time>${updated(x) ? `<button class="text" data-update="${x.id}">有新进展 ${ic('arrow')}</button>` : ''}</div>
 <h2><button data-view="${x.id}">${esc(x.card.title)}</button></h2>
 <p>${esc(x.note || x.card.reason)}</p><div class="entryfoot"><span>${esc(x.tags || '未添加标签')}</span><div class="actions">
 <button class="text" data-save="${x.id}">${ic('edit')}编辑</button><button class="text" data-copy="${x.id}">${ic('copy')}复制素材</button>
 <button class="text" data-download="${x.id}">${ic('download')}导出</button>
 <button class="text danger" data-remove="${x.id}">${ic('trash')}删除</button></div></div></article>`,
      )
      .join('') ||
    empty(saved.length ? '没有符合当前筛选的选题' : '还没有收藏。打开热点选题，点击标题旁的书签即可保存。');
}
function library() {
  hero(
    'MY COLLECTION',
    '我的选题',
    `已收藏 <strong>${saved.length}</strong> 条　·　${server ? '私人选题库' : '保存在此浏览器'}`,
  );
  if (server && !session.admin) return authPage();
  pane.innerHTML = `<div class="controls"><div class="tabs">${tabs(['全部', ...states])}</div>
 <div class="filters">${search('搜索选题、标签和备注')}<button data-action="export" class="btn" ${saved.length ? '' : 'disabled'}>${ic('download')}导出备份</button></div></div>
 <div id="library-list" class="box"></div>`;
  bindSearch(libraryList);
  libraryList();
}
function paging(total) {
  return `<div class="pages"><span>共 ${total} 条</span><button class="btn" data-page="-1" ${page ? '' : 'disabled'}>上一页</button>${page + 1} / ${Math.max(1, Math.ceil(total / 30))}<button class="btn" data-page="1" ${(page + 1) * 30 >= total ? 'disabled' : ''}>下一页</button></div>`;
}
function feedCard(x) {
  return {
    id: x.id,
    feed: true,
    title: x.title,
    at: x.seen,
    words: x.words,
    reason: x.source + ' · 官方订阅',
    reports: [{ title: x.title, url: x.url, source: x.source }],
  };
}
async function listFeeds() {
  const turn = ++serial;
  const res = await api(
    'feeds?' + new URLSearchParams({ q: query, source, match: onlyMatch ? '1' : '0', page }),
  );
  if (turn !== serial) return;
  if (!res.sources.includes(source)) source = '';
  cards = res.rows.map(feedCard);
  $('#sources').innerHTML =
    option('', '全部订阅') + res.sources.map((x) => option(x, x, x === source)).join('');
  $('#feeds').innerHTML =
    (res.rows
      .map(
        (x, i) => `<article class="entry">
 <div class="line">${avatar(x.source)}<strong>${esc(x.source)}</strong><time>${x.published ? date(x.published) + ' 发布' : date(x.seen) + ' 采集'}</time>
 ${x.words.length ? '<span class="follow">关注</span>' : ''}${saveIcon(cards[i])}</div>
 <h2>${link(x.url, x.title)}</h2>
 <div class="entryfoot"><span>${x.baseline ? '首次导入' : '首次发现'} · ${fmt(x.seen)}</span><div class="actions">
 ${x.topic ? `<button class="text" data-story="${x.topic}">查看关联热点 ${ic('right')}</button>` : ''}
 ${topicsEnabled ? `<button class="text" data-view="${x.id}">查看素材</button>` : ''}<button class="text" data-link="${x.id}">${x.topic ? '修改关联' : '关联热点'}</button>
 ${topicsEnabled ? `<button class="text" data-copy="${x.id}">${ic('copy')}复制</button>` : ''}</div></div></article>`,
      )
      .join('') || empty('暂无匹配的订阅条目。')) + paging(res.total);
}
async function early() {
  hero('EARLY SIGNALS', '早期发现', '从官方博客与公告中，提前发现值得跟进的线索');
  pane.innerHTML = `<div class="controls"><div class="tabs">${tabs(['全部', '我的关注'])}</div><div class="filters">
 ${search('搜索订阅标题')}<label class="select">${ic('rss')}<select id="sources" aria-label="筛选订阅源"></select>${ic('down')}</label></div></div>
 <div class="box" id="feeds"></div>`;
  bindSearch(listFeeds, 220);
  $('#sources').onchange = (e) => {
    source = e.target.value;
    page = 0;
    listFeeds();
  };
  await listFeeds();
}
async function connect(id) {
  if (!session.admin) return login(() => connect(id));
  modal(
    '关联热点',
    `<div class="form"><h2>${esc(findCard(id).title)}</h2><label>搜索历史标题<input id="lookup" placeholder="输入关键词、公司或产品名"></label><div id="link-results"></div>
 <button class="btn" data-unlink="${id}">解除关联</button></div>`,
  );
  let timer,
    round = 0;
  async function load() {
    const n = ++round;
    const res = await api('history?q=' + encodeURIComponent($('#lookup').value));
    if (!$('#link-results') || n !== round) return;
    $('#link-results').innerHTML =
      res.rows
        .map(
          (x) =>
            `<button class="linkrow" data-connect="${x.id}" data-id="${id}">${esc(x.title)} ${ic('plus')}</button>`,
        )
        .join('') || '暂无结果';
  }
  $('#lookup').oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(load, 250);
  };
  await load();
}
async function historyList() {
  const turn = ++serial;
  const res = await api('history?' + new URLSearchParams({ q: query, page, days }));
  if (turn !== serial) return;
  $('#history-list').innerHTML =
    (res.rows
      .map(
        (r) => `<button class="record" data-story="${r.id}"><span><strong>${esc(r.title)}</strong>
 <small>${fmt(r.first)} 首见　·　${fmt(r.last)} 最近在榜</small></span><span>最多 ${r.peak} 家　最高 #${r.best}</span>${ic('right')}</button>`,
      )
      .join('') || empty('暂无相关热点')) + paging(res.total);
}
async function past() {
  hero('TREND ARCHIVE', '历史复盘', '回看近 90 天采样，追踪各平台上榜时间和热度变化');
  pane.innerHTML = `<div class="controls"><div class="tabs">${[7, 30, 90].map((n) => `<button class="tab" data-days="${n}" aria-pressed="${days === n}">近 ${n} 天</button>`).join('')}</div>${search('搜索历史新闻')}</div>
 <div class="${topicsEnabled ? 'columns' : ''}"><div class="box" id="history-list"></div>${topicsEnabled ? '<div class="box detail" id="week"></div>' : ''}</div>`;
  bindSearch(historyList, 220);
  await updateHistory();
}
async function updateHistory() {
  if (!topicsEnabled) return historyList();
  const [week] = await Promise.all([api('week'), historyList()]);
  if (!$('#week')) return;
  const rows = (pairs) =>
    pairs.map(([name, n]) => `<div class="stat">${esc(name)}<strong>${n}</strong></div>`).join('') ||
    '暂无记录';
  $('#week').innerHTML =
    `<h2>一周选题回顾</h2><p class="muted">7 天内共 ${week.total} 个不同选题</p><section><h3>${ic('graph')}最早采集到的平台</h3>${rows(week.sources)}</section><section><h3>${ic('book')}关注词命中</h3>${rows(week.words)}</section>`;
}
async function showStory(id) {
  const x = await api('history/' + id);
  detailCard = x.card;
  const sources = new Map();
  let peakAt,
    lowest = x.peak,
    rebound = false;
  for (const [at, n, , names] of x.points) {
    for (const name of names) if (!sources.has(name)) sources.set(name, at);
    if (n === x.peak && !peakAt) peakAt = at;
    if (peakAt) {
      lowest = Math.min(lowest, n);
      if (n > lowest) rebound = true;
    }
  }
  modal(
    '传播记录',
    `<div class="detail"><h2>${esc(x.card.title)}</h2>
 <div class="reason">${ic('graph')}最多 ${x.peak} 家 · 最高 #${x.best} · ${x.points.length} 次在榜${rebound ? ' · 二次升温' : ''}</div>
 <p class="muted">${fmt(x.first)} 首见　${fmt(peakAt)} 覆盖峰值　${fmt(x.last)} 末见</p>
 <p class="muted">首次采集到峰值相隔 ${Math.round((new Date(peakAt) - new Date(x.first)) / 60000)} 分钟，首末采样跨度 ${Math.round((new Date(x.last) - new Date(x.first)) / 60000)} 分钟</p>
 ${rankChart(x.points)}<section><h3>${ic('clock')}各平台首次采集</h3>${[...sources].map(([k, t]) => `<div class="stat">${esc(k)}<span>${date(t)}</span></div>`).join('')}</section>
 ${x.feeds.length ? `<section><h3>${ic('rss')}关联的一手线索</h3>${x.feeds.map((f) => `<p>${fmt(f.seen)} · ${link(f.url, f.title)}</p>`).join('')}</section>` : ''}
 <details><summary>逐轮采样记录</summary>${x.points.map(([at, n, b]) => `<div class="stat">${fmt(at)}<span>${n} 家 · 最高 #${b}</span></div>`).join('')}</details></div>
 ${detail(x.card, [], false, true)}`,
  );
}
function authPage() {
  pane.innerHTML = `<div class="box gate">${ic('book')}<h2>${session.setup ? '设置本机管理员密码' : '登录后查看私人内容'}</h2>
 <p>${session.setup ? '首次使用，在本机创建一个管理员密码。' : '登录后可以管理采集设置和监控规则。'}</p>
 <button class="primary" data-action="login">${session.setup ? '设置密码' : '管理员登录'}</button></div>`;
}
function login(done) {
  modal(
    session.setup ? '设置管理员密码' : '管理员登录',
    `<form id="login" class="form">
 <p class="muted">${session.setup ? '仅本地首次设置。登录后可访问管理后台。' : '输入此服务器的管理员密码。'}</p>
 <input type="text" hidden autocomplete="username" value="admin">
 <label>密码<input name="password" minlength="10" maxlength="128" type="password" placeholder="至少 10 个字符" autocomplete="${session.setup ? 'new-password' : 'current-password'}" required></label>
 ${session.setup ? '<label>再次输入密码<input name="confirm" type="password" autocomplete="new-password" required></label>' : ''}
 <button class="primary" type="submit">${session.setup ? '创建并登录' : '登录'}</button><span class="error" role="alert"></span></form>`,
  );
  $('#login').onsubmit = async (e) => {
    e.preventDefault();
    const input = Object.fromEntries(new FormData(e.target));
    try {
      if (session.setup && input.confirm !== input.password) throw Error('两次输入的密码不一致');
      session = await api('session', 'POST', { password: input.password, setup: session.setup });
      if (topicsEnabled) saved = await api('saved');
      dialog.close();
      navigation();
      await done();
    } catch (err) {
      $('.error', e.target).textContent = err.message;
    }
  };
}
const checked = (on) => (on ? 'checked' : '');
function feedForm(f = {}) {
  return `<fieldset class="subscription"><input name="name" required aria-label="订阅名称" placeholder="名称" maxlength="40" value="${esc(f.name)}">
 <input name="url" aria-label="RSS 地址" type="url" required placeholder="https://…" value="${esc(f.url)}">
 <input name="interval" title="间隔分钟" aria-label="间隔分钟" type="number" required min="5" max="1440" value="${f.minutes || 15}">
 <label class="inline"><input name="enabled" type="checkbox" ${checked(f.enabled !== false)}>启用</label>
 <button type="button" data-action="delete-feed" aria-label="移除订阅">${ic('close')}</button></fieldset>`;
}
function logs(x) {
  if (!$('#logs')) return;
  $('#logs').innerHTML =
    `<h2>运行记录</h2><p class="muted" id="status">${x.running ? '正在采集…' : x.queued ? '已加入采集队列' : `上次执行 ${date(x.lastRun)}`}</p>
 <div class="actions"><button class="btn" type="button" data-action="run" ${x.running || x.queued ? 'disabled' : ''}>立即采集</button>
 <button class="text" data-action="logout" type="button">退出登录</button></div>
 ${x.logs.map((l) => `<div class="log"><div><b>${esc(l.task)}</b><time>${fmt(l.at)}</time></div><span class="${l.level === 'error' ? 'error' : ''}">${esc(l.detail)}</span></div>`).join('')}`;
}
async function admin(update) {
  hero('CONTROL CENTER', '管理后台', '管理采集周期、订阅源和可选功能');
  if (!session.admin) return authPage();
  const x = update || (await api('admin')),
    cfg = x.config;
  pane.innerHTML = `<div class="columns admin"><form id="settings" class="box form">
 <div class="features">
 <label class="inline"><input type="checkbox" name="topics" ${checked(cfg.topics)}>启用热点选题</label>
 <p>无需模型即可查看上榜依据、传播走势和来源，复制创作提示词。启用 AI 事件分析后，可使用同一模型获取推荐标题与提纲。关闭选题会保留收藏和备注。</p>
 </div>
 <div class="inline spread"><h2>热榜监控</h2><label class="inline"><input type="checkbox" name="paused" ${checked(cfg.paused)}>暂停全部自动任务</label></div>
 <div class="pair"><label>数据源<span class="selectbox"><select name="mode">${option('github', 'GitHub 已发布榜单', cfg.mode === 'github')}${option('direct', 'NewsNow 直接采集', cfg.mode === 'direct')}</select>${ic('down')}</span></label>
 <label>检查间隔（分钟）<input name="minutes" type="number" min="5" max="1440" required value="${cfg.minutes}"></label></div>
 <div class="checks">${cfg.platforms.map((p) => `<label class="inline"><input name="platforms" type="checkbox" value="${esc(p.id)}" ${checked(p.enabled)}>${esc(p.name)}</label>`).join('')}</div>
 <label>关注词<textarea name="words" rows="6">${esc(cfg.words)}</textarea></label><p class="hint">空行分组，同组词任选一个。+ 表示必须包含，! 表示全局排除。新榜单按保存后的规则匹配。</p>
 <div class="inline spread"><h2>RSS 与 Atom 订阅</h2><button type="button" class="text" data-action="add-feed">${ic('plus')}添加订阅</button></div>
 <p class="hint">依次填写名称、公开 HTTPS 订阅地址和检查间隔（分钟）。首次采集仅建档。</p>
 <div id="subscriptions">${cfg.feeds.map(feedForm).join('')}</div>
 <h2>事件与提醒</h2>
 <label class="inline"><input type="checkbox" name="ai" ${checked(cfg.ai)} ${x.preview ? 'disabled' : ''}>AI 事件分析</label>
 <div id="topic-options" class="form-options">
 <label class="inline"><input type="checkbox" name="push" ${checked(cfg.push)} ${x.preview ? 'disabled' : ''}>飞书精选与爆发提醒</label>
 <div class="pair">${[
   ['group', '飞书群'],
   ['private', '飞书私聊'],
 ]
   .map(
     ([key, name]) =>
       `<label>${name} · ${x[key] ? '已配置' : '未配置'}<input name="${key}" placeholder="留空接收全部，或输入关键词" value="${esc(cfg.routes[key])}"></label>`,
   )
   .join('')}</div>
 <p class="hint">渠道关键词用空格分隔，任一命中即可。</p></div>
 <p class="hint">凭据由服务端环境变量提供。${x.preview ? '本地预览已锁定真实推送和模型调用。' : ''}</p>
 <div class="actions"><button class="primary" type="submit">保存设置</button><button class="btn" type="button" data-action="test">预览飞书卡片</button></div>
 </form><aside id="logs" class="box detail"></aside></div>`;
  const toggle = $('#settings [name=topics]');
  function displayOptions() {
    $('#topic-options').hidden = !toggle.checked;
    $('#settings [data-action=test]').hidden = !toggle.checked || !topicsEnabled;
  }
  toggle.onchange = displayOptions;
  $('#settings').oninput = (e) => {
    e.currentTarget.dataset.edited = '1';
  };
  displayOptions();
  logs(x);
  $('#settings').onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const feeds = $$('.subscription').map((a) => ({
      name: $('[name=name]', a).value,
      url: $('[name=url]', a).value,
      minutes: +$('[name=interval]', a).value,
      enabled: $('[name=enabled]', a).checked,
    }));
    try {
      const next = await api('admin', 'PUT', {
        platforms: f.getAll('platforms'),
        mode: f.get('mode'),
        minutes: +f.get('minutes'),
        words: f.get('words'),
        feeds,
        topics: f.has('topics'),
        paused: f.has('paused'),
        ai: f.has('ai'),
        push: f.has('push'),
        routes: { group: f.get('group'), private: f.get('private') },
      });
      delete e.target.dataset.edited;
      topicsEnabled = next.config.topics;
      $('#settings [name=push]').checked = next.config.push;
      if (!topicsEnabled) saved = [];
      navigation();
      displayOptions();
      logs(next);
      toast('设置已保存');
    } catch (err) {
      toast(err.message);
    }
  };
}
function reset() {
  query = '';
  filter = '全部';
  page = 0;
  expanded = false;
  selected = null;
  source = '';
  onlyMatch = false;
  detailCard = null;
}
function help() {
  if (!topicsEnabled)
    return modal(
      '数据说明',
      '<div class="detail explanation"><p>时间均为北京时间。早期发现展示订阅源提供的发布时间，历史复盘显示实际采集时间。平台排名不能代表阅读量，最早采集时间也无法确定首发。</p></div>',
    );
  modal(
    '数据说明',
    `<div class="detail explanation">
 <h3>选题是怎样筛出的？</h3>
 <p>同轮至少 3 家平台在榜标记为全网热议。2 家及以上平台同时上榜，且至少一个进入前 5，标记为跨平台扩散。</p>
 <p>同平台同标题升至少 8 位且进入前 10，标记为快速崛起。过去 24 小时的同平台采样没出现过、这轮直接进入前 3，标记为突然上榜。</p>
 <p>没有可比的上轮数据、相隔超过两小时或来源缺失时，不判断该平台的速度。近 24 小时视图以最近一次采集为截止时间，每个选题显示最后一次入选时的排名。</p>
 <h3>如何使用</h3><p>在热门新闻的「自选」勾选关键词，匹配的选题会优先显示。书签可保存当时的素材，已收藏的选题可编辑状态、标签与备注。</p>
 <p>时间均为北京时间。平台排名不能代表阅读量，最早采集时间也无法确定首发。创作提示词由浏览器本地整理。仅在模型返回有效建议时显示 AI 选题角度和提纲，请核对原文。原链接可能是报道、平台话题或搜索结果。</p></div>`,
  );
}
async function route() {
  if (dialog.open) dialog.close();
  clearTimeout(wait);
  const [key, id] = location.hash.slice(1).split('/');
  const path = location.pathname.slice(1);
  view =
    server && ['admin', 'early', 'history'].includes(path)
      ? path
      : server && ['early', 'history'].includes(key)
        ? key
        : key === 'library' && topicsEnabled
          ? 'library'
          : 'topics';
  ++serial;
  reset();
  navigation();
  scanKey = '';
  if (id && key === 'topic' && !server && !data.scans.slice(-1)[0]?.cards.some((c) => c.id === id)) {
    scanKey =
      data.scans
        .slice()
        .reverse()
        .find((s) => s.cards.some((c) => c.id === id))?.at || '';
  }
  if (lastView !== view) window.scrollTo(0, 0);
  lastView = view;
  if (server && session.admin && view === 'library') {
    saved = await api('saved');
    navigation();
  }
  await { admin, history: past, early, topics, library }[view](view === 'topics' ? id : undefined);
}
async function click(b) {
  const d = b.dataset;
  if (d.filter) {
    filter = d.filter;
    expanded = false;
    page = 0;
    $$('[data-filter]').forEach((t) => t.setAttribute('aria-pressed', t === b));
    if (view === 'library') return libraryList();
    if (view === 'early') {
      onlyMatch = filter !== '全部';
      return listFeeds();
    }
    return showCards();
  }
  if (d.pick) {
    detailCard = null;
    choose(d.pick, true);
  }
  if (d.save) return edit(findCard(d.save));
  if (d.remove) return removeTopic(d.remove);
  if (d.copy || d.prompt) {
    const text = d.prompt ? pitch(findCard(d.prompt), d.index) : markdown(findCard(d.copy));
    try {
      await navigator.clipboard.writeText(text);
      toast(d.prompt ? '创作提示词已复制' : '素材已复制');
    } catch {
      modal(
        d.prompt ? '复制创作提示词' : '复制素材',
        `<div class="form"><textarea rows="15" readonly>${esc(text)}</textarea></div>`,
      );
      $('textarea', body).select();
    }
  }
  if (d.download)
    download(
      findCard(d.download)
        .title.replace(/[\\/:*?"<>|]/g, '')
        .slice(0, 70) + '.md',
      markdown(findCard(d.download)),
    );
  if (d.view || d.update) {
    const x = getSaved(d.view || d.update);
    detailCard = d.update ? updated(x) : view === 'early' ? cards.find((c) => c.id === d.view) : x.card;
    modal(d.update ? '最近进展' : view === 'early' ? '一手线索' : '收藏快照', detail(detailCard, [], false));
  }
  if (d.story) return showStory(d.story);
  if (d.link) return connect(d.link);
  if (d.connect || d.unlink) {
    await api('link', 'PUT', { id: d.id || d.unlink, topic: d.connect || null });
    dialog.close();
    return listFeeds();
  }
  if (d.page) {
    page += Number(d.page);
    window.scrollTo(0, 0);
    return view === 'early' ? listFeeds() : historyList();
  }
  if (d.days) {
    days = Number(d.days);
    page = 0;
    return past();
  }
  switch (d.action) {
    case 'cancel':
      return dialog.close();
    case 'help':
      return help();
    case 'more':
      expanded = !expanded;
      return showCards();
    case 'login':
      return login(route);
    case 'logout':
      session = await api('session', 'DELETE');
      saved = [];
      return route();
    case 'export':
      return download('TrendRadar-选题库.json', JSON.stringify(saved, null, 2));
    case 'add-feed':
      $('#settings').dataset.edited = '1';
      $('#subscriptions').insertAdjacentHTML('beforeend', feedForm());
      break;
    case 'delete-feed':
      $('#settings').dataset.edited = '1';
      b.closest('fieldset').remove();
      break;
    case 'run':
      b.disabled = true;
      await api('admin/run', 'POST', {});
      logs(await api('admin'));
      break;
    case 'test': {
      const card = await api('admin/test', 'POST', {});
      modal(
        '飞书精选预览 · 未发送',
        `<div class="detail">${card.body.elements.map((e) => (e.tag === 'hr' ? '<hr>' : `<p>${esc(e.content.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replaceAll('**', ''))}</p>`)).join('')}<details><summary>查看卡片 JSON</summary><pre>${esc(JSON.stringify(card, null, 2))}</pre></details></div>`,
      );
      break;
    }
  }
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (b) click(b).catch((err) => toast(err.message));
});
function failure(err) {
  pane.innerHTML = empty(err.message);
}
addEventListener('hashchange', () => route().catch(failure));
async function start() {
  if (server) {
    session = await api('session');
    if (session.admin && topicsEnabled) saved = await api('saved');
  }
  await route();
  window.trendLive?.subscribe(refreshStudio);
}
start().catch(failure);
async function refreshStudio(next, changed) {
  const startView = view,
    before = topicsEnabled;
  const news = changed('trends', 'history', 'events');
  const signedIn = changed('signedIn');
  if (!next.topicsEnabled && (view === 'library' || view === 'topics')) {
    location.replace('/index.html');
    return;
  }
  if (signedIn) session = await api('session');
  if (startView !== view || dialog.open) return false;
  topicsEnabled = next.topicsEnabled;
  data.events = next.hasEvents;
  if (!topicsEnabled || !session.admin) saved = [];
  else if (changed('saved', 'topicsEnabled', 'signedIn') || (news && view === 'library')) {
    const updates = await api('saved');
    if (startView !== view || dialog.open) return false;
    saved = updates;
  }
  if (changed('hasEvents', 'topicsEnabled', 'saved', 'signedIn')) navigation();
  if (view === 'admin') {
    if (signedIn && !session.admin) return authPage();
    if (session.admin && changed('config', 'admin', 'signedIn')) {
      const update = await api('admin');
      if (view !== 'admin' || dialog.open) return false;
      const form = $('#settings');
      if (!form || (changed('config') && !form.dataset.edited)) await admin(update);
      else {
        const top = $('#logs').scrollTop;
        logs(update);
        $('#logs').scrollTop = top;
        if (changed('config') && form.dataset.edited) toast('配置已变化，当前编辑内容已保留');
      }
    }
    return;
  }
  if (view === 'early' && (changed('feeds', 'config', 'saved', 'signedIn') || before !== topicsEnabled)) {
    await listFeeds();
  } else if (view === 'history' && (news || changed('feeds', 'config'))) {
    if (before !== topicsEnabled) await past();
    else await updateHistory();
  } else if (view === 'library' || view === 'topics') {
    if (news || changed('config')) {
      const nextData = await api('topics.json');
      if (startView !== view || dialog.open) return false;
      Object.assign(data, nextData);
    }
    if (view === 'library') {
      if (!session.admin) return library();
      if (news || changed('config', 'saved', 'signedIn')) library();
    } else if (news || changed('config', 'saved', 'signedIn')) {
      const scroll = $('#panel')?.scrollTop || 0;
      const chosen = selected;
      if (scanKey && !data.times.includes(scanKey)) {
        scanKey = '';
        toast('所选快照已过期，已切回最新榜单');
      }
      const old = $('#period');
      if (scanKey && old && !changed('config')) {
        old.innerHTML = timeOptions(data.times);
        return;
      }
      await topics();
      if ($('#panel') && chosen === selected) $('#panel').scrollTop = scroll;
    }
  }
}

let trends = JSON.parse(document.getElementById("trends-data").textContent);
let history = JSON.parse(document.getElementById("history-data").textContent);
const dailyReport = document.body.classList.contains("daily-report");
let newsGroups, historySeries, configuredKeywords, groupsByKeyword, groupIds, allNews, rising, keywordIds;
const idOf = keyword => groupIds.get(keyword) || keyword;
const gain = article => article.current_rank && article.previous_rank ? article.previous_rank - article.current_rank : 0;
function indexNews() {
  newsGroups = trends.trends || [];
  historySeries = (history.series || []).slice().sort((a, b) => {
    const sum = (series) => series.points.reduce((total, point) => total + point.match_count, 0);
    return sum(b) - sum(a) || a.keyword_group.localeCompare(b.keyword_group, "zh-CN");
  });
  configuredKeywords = trends.keyword_groups.slice();
  groupsByKeyword = new Map(newsGroups.map((group) => [group.keyword_group, group]));
  groupIds = new Map(historySeries.map(({ keyword_group, id }) => [keyword_group, id]));
  for (const group of newsGroups) {
    for (const article of group.titles) article.keyword = group.keyword_group;
  }
  allNews = newsGroups.flatMap(group => group.titles).concat(trends.other_titles || []);
  rising = allNews.filter(article => gain(article) > 0)
    .sort((a, b) => gain(b) - gain(a) || a.current_rank - b.current_rank);
  configuredKeywords.sort((a, b) => (groupsByKeyword.get(b)?.match_count || 0) - (groupsByKeyword.get(a)?.match_count || 0) || a.localeCompare(b, "zh-CN"));
  keywordIds = new Map(configuredKeywords.map((keyword, index) => [keyword, `keyword-${index}`]));
}
indexNews();
const views = [...document.querySelectorAll(".view")];
const mergeSimilar = document.getElementById("merge-similar");
const searchAll = document.getElementById("search-all");
const comparison = document.getElementById("comparison");
const firstSort = { following: "按匹配数", all: "按平台数", rising: "按上升名次" };
const stamp = iso => iso.slice(5, 16).replace("-", "/").replace("T", " ");
let view;
const searchInput = document.getElementById("search");
const sourceFilter = document.getElementById("source-filter");
const sortOrder = document.getElementById("sort-order");
const newOnly = document.getElementById("new-only");
const resetButton = document.getElementById("reset-filters");
const trendList = document.getElementById("trend-list");
const siteHeader = document.querySelector(".site-header");
const rankingPanel = document.querySelector(".ranking-panel");
const rankingHeading = document.querySelector(".ranking-heading");
const historyPanel = document.getElementById("history-panel");
const emptyState = document.getElementById("empty-state");
const keywordNav = document.getElementById("keyword-nav");
const keywordOptions = document.getElementById("keyword-options");
const keywordScroll = document.getElementById("keyword-scroll");
const keywordScrollbar = document.querySelector(".keyword-scrollbar");
const customizeButton = document.getElementById("customize-keywords");
const historySelect = document.getElementById("history-keyword");
const svgNamespace = "http://www.w3.org/2000/svg";
const preferenceKey = "trendradar.navigation-keywords";
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
function readKeywords() {
  const all = new Set(configuredKeywords);
  if (dailyReport) return all;
  let saved;
  try {
    saved = JSON.parse(localStorage.getItem(preferenceKey));
  } catch { return all; }
  if (!saved || saved.all) return all;

  // 老版本将“全选”存为当时的完整词表，不能直接与改名后的新词表求交集。
  if (Array.isArray(saved)) {
    const original = history.legacy_keywords;
    if (original?.length && original.every(key => saved.includes(key))) return all;
    return new Set(configuredKeywords.filter(key => saved.includes(idOf(key)) || saved.includes(key)));
  }
  if (!Array.isArray(saved.ids)) return all;
  return new Set(configuredKeywords.filter(key => saved.ids.includes(idOf(key))));
}

let selectedKeywords = readKeywords();
let selectedGroups = [];
let pendingNavigation = null;

function addText(parent, tag, className, value) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = value;
  parent.appendChild(element);
  return element;
}

function safeLink(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : "";
  } catch { return ""; }
}

function rankOf(title) {
  const ranks = (title.ranks || []).map(Number).filter(Number.isFinite);
  return ranks.length ? Math.min(...ranks) : Infinity;
}

function setActiveKeyword(keyword) {
  for (const link of keywordNav.children) {
    if (link.dataset.keyword === keyword) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}

function updateActiveKeyword() {
  const sections = [...trendList.children];
  const activationLine = siteHeader.offsetHeight + rankingHeading.offsetHeight + 24;
  if (pendingNavigation) {
    const target = document.getElementById(keywordIds.get(pendingNavigation));
    if (target && target.getBoundingClientRect().top > activationLine) {
      setActiveKeyword(pendingNavigation);
      return;
    }
    pendingNavigation = null;
  }
  let active = sections[0];
  for (const section of sections) {
    if (section.getBoundingClientRect().top <= activationLine) active = section;
  }
  if (window.scrollY > 0 && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 3) active = sections.at(-1);
  setActiveKeyword(active?.dataset.keyword);
}

function resetFilters() {
  searchInput.value = "";
  sourceFilter.value = "";
  newOnly.checked = false;
  sortOrder.value = "count";
  renderResults();
}

const keywordResize = new ResizeObserver(() => {
  const max = keywordScroll.scrollHeight - keywordScroll.clientHeight;
  keywordScrollbar.hidden = max <= 0;
  keywordScrollbar.max = max;
  keywordScrollbar.value = keywordScroll.scrollTop;
});
keywordResize.observe(keywordScroll);
for (const child of keywordScroll.children) keywordResize.observe(child);
keywordScroll.addEventListener("scroll", () => { keywordScrollbar.value = keywordScroll.scrollTop; });
keywordScrollbar.addEventListener("input", () => { keywordScroll.scrollTop = keywordScrollbar.valueAsNumber; });

function renderNavigation() {
  keywordNav.replaceChildren();
  let number = 0;
  for (const keyword of configuredKeywords) {
    if (!selectedKeywords.has(keyword)) continue;
    const count = groupsByKeyword.get(keyword)?.titles.length || 0;
    const link = document.createElement("a");
    link.className = "keyword-link";
    link.href = `#${keywordIds.get(keyword)}`;
    link.dataset.keyword = keyword;
    addText(link, "span", "nav-number", String(++number).padStart(2, "0"));
    addText(link, "span", "nav-label", keyword);
    addText(link, "span", "nav-count", String(count));
    if (!count) {
      link.setAttribute("aria-disabled", "true");
      link.title = "今日暂无匹配新闻";
    }
    link.addEventListener("click", (event) => {
      event.preventDefault();
      if (!count) return;
      if (view !== "following") switchView("following");
      let target = document.getElementById(keywordIds.get(keyword));
      if (!target) {
        resetFilters();
        target = document.getElementById(keywordIds.get(keyword));
      }
      window.history.replaceState(null, "", `#${keywordIds.get(keyword)}`);
      pendingNavigation = keyword;
      setActiveKeyword(keyword);
      target.scrollIntoView({ behavior: reducedMotion.matches ? "instant" : "smooth", block: "start" });
    });
    keywordNav.appendChild(link);
  }
  document.getElementById("keyword-empty").hidden = number > 0;
}

function switchView(next, changeHash = true, preserveSort = false) {
  view = next;
  pendingNavigation = null;
  for (const button of views) button.setAttribute("aria-pressed", String(button.dataset.view === view));
  if (changeHash) window.history.replaceState(null, "", "#" + view);
  const isRising = view === "rising";
  newOnly.closest("label").hidden = isRising;
  if (isRising) newOnly.checked = false;
  sortOrder.options[0].textContent = firstSort[view];
  sortOrder.options[1].textContent = isRising ? "按当前排名" : "按最佳排名";
  if (!preserveSort) sortOrder.value = "count";
  searchInput.placeholder = view === "all" ? "搜索全部热点、关键词或来源…" :
    isRising ? "搜索排名上升的新闻或来源…" : "搜索关注的新闻、关键词或来源…";
  comparison.hidden = !isRising || !trends.compared_at;
  if (!comparison.hidden) {
    comparison.textContent = "同平台排名对比　" + stamp(trends.compared_at) + " → " + stamp(trends.generated_at);
  }
  renderSelection();
}

function renderSelection() {
  selectedGroups = newsGroups.filter(group => selectedKeywords.has(group.keyword_group));
  const titles = selectedGroups.flatMap(group => group.titles);
  const options = view === "following" ? titles : view === "all" ? allNews : rising;
  const previousSource = sourceFilter.value;
  const sources = [...new Set(options.map(t => t.source))].sort((a, b) => a.localeCompare(b, "zh-CN"));
  sourceFilter.replaceChildren(sourceFilter.options[0], ...sources.map(source => new Option(source, source)));
  if (sources.includes(previousSource)) sourceFilter.value = previousSource;

  const all = view !== "following" || (selectedKeywords.size === configuredKeywords.length && selectedKeywords.size > 0);
  const total = all ? trends.total_titles_processed : titles.length;
  const added = all ? trends.total_new_titles : titles.filter(t => t.is_new).length;
  document.getElementById("total-titles").textContent = total.toLocaleString("zh-CN");
  document.getElementById("new-titles").textContent = added.toLocaleString("zh-CN");
  document.getElementById("total-note").textContent = all ? "各平台当日累计新闻" : "已选关键词的当日新闻";
  document.getElementById("new-note").textContent = all ? "相较上次同步 · 全部来源" : "已选关键词的本次新增";
  document.getElementById("matched-keywords").textContent = selectedGroups.length + " / " + selectedKeywords.size;
  document.getElementById("matched-titles").textContent = titles.length + " 条";
  renderNavigation();
  renderResults();
}

function saveKeywords() {
  const saved = selectedKeywords.size === configuredKeywords.length
    ? { all: true } : { ids: [...selectedKeywords].map(idOf) };
  try { localStorage.setItem(preferenceKey, JSON.stringify(saved)); } catch { /* 无存储权限时保持当前选择。 */ }
  if (view !== "following") switchView("following");
  else renderSelection();
}

function renderOptions() {
  keywordOptions.replaceChildren();
  for (const keyword of configuredKeywords) {
    const label = document.createElement("label");
    label.className = "keyword-option";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.value = keyword;
    input.checked = selectedKeywords.has(keyword);
    input.addEventListener("change", () => {
      if (input.checked) selectedKeywords.add(keyword);
      else selectedKeywords.delete(keyword);
      saveKeywords();
    });
    label.appendChild(input);
    addText(label, "span", "", keyword);
    keywordOptions.appendChild(label);
  }
}
renderOptions();

function toggleKeywordSettings(open) {
  customizeButton.setAttribute("aria-expanded", String(open));
  document.getElementById("keyword-settings").hidden = !open;
  keywordScroll.scrollTop = 0;
}
customizeButton.addEventListener("click", () => toggleKeywordSettings(customizeButton.getAttribute("aria-expanded") !== "true"));
document.getElementById("finish-keywords").addEventListener("click", () => { toggleKeywordSettings(false); customizeButton.focus(); });
document.getElementById("select-all-keywords").addEventListener("click", () => {
  selectedKeywords = new Set(configuredKeywords);
  keywordOptions.querySelectorAll("input").forEach((input) => { input.checked = true; });
  saveKeywords();
});

function addHeadline(parent, article) {
  const href = safeLink(article.url);
  const node = addText(parent, href ? "a" : "span", "", article.title);
  if (rankOf(article) === 1) node.append(document.getElementById("rank-fire").content.cloneNode(true));
  if (href) {
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";
  }
  return node;
}

function addDelta(parent, article) {
  const delta = addText(parent, "span", "delta", gain(article));
  delta.prepend(document.getElementById("arrow").content.cloneNode(true));
  delta.setAttribute("aria-label", "上升 " + gain(article) + " 名");
}

function renderRisingPreview() {
  document.getElementById("rise-preview").hidden = !rising.length;
  const list = document.getElementById("top-rising");
  list.replaceChildren();
  for (const article of rising.slice(0, 3)) {
    const item = addText(list, "li", "", "");
    addDelta(item, article);
    addHeadline(item, article).title = article.title;
  }
}
if (!dailyReport) {
  document.getElementById("open-rising").addEventListener("click", () => {
    searchInput.value = sourceFilter.value = "";
    switchView("rising");
    rankingPanel.scrollIntoView({block: "start"});
  });
}

function rankLabel(article) {
  if (view === "rising") return "第 " + article.previous_rank + " → 第 " + article.current_rank + " 名";
  const best = rankOf(article);
  return Number.isFinite(best) ? "最高排名 " + best : "";
}

function renderRelated(parent, articles) {
  const details = addText(parent, "details", "related", "");
  const summary = addText(details, "summary", "", articles.length + " 家平台报道");
  summary.prepend(document.getElementById("layers").content.cloneNode(true));
  const list = addText(details, "ul", "", "");
  for (const article of articles) {
    const entry = addText(list, "li", "", "");
    addText(entry, "span", "", [article.source, rankLabel(article), article.time_info].filter(Boolean).join(" · "));
    addHeadline(entry, article);
  }
}

function renderItem(list, articles, index) {
  const lead = articles[0];
  const item = addText(list, "li", "news-item", "");
  item.dataset.identity = lead.source + "\n" + lead.title;
  const number = addText(item, "span", "news-rank" + (index < 3 ? " top-rank" : ""), index + 1);
  number.setAttribute("aria-hidden", "true");
  const body = addText(item, "div", "news-body", "");
  const row = addText(body, "div", "news-row", "");
  const headline = addText(row, "div", "news-title", "");
  addHeadline(headline, lead);
  if (articles.some(t => t.is_new)) {
    const badge = addText(headline, "span", "new-badge", "NEW");
    badge.setAttribute("aria-label", "本次新增新闻");
    badge.title = "本次同步有新增报道";
  }
  if (view === "rising") addDelta(row, lead);
  const meta = addText(body, "div", "news-meta", "");
  addText(meta, "span", "news-source", lead.source);
  const rank = rankLabel(lead);
  if (rank) addText(meta, "span", "", rank);
  if (view === "rising" && lead.run) {
    addText(meta, "span", "run", "自 " + stamp(lead.run.since) + " 连续上榜 " + lead.run.samples + " 次");
  } else {
    if (lead.time_info) addText(meta, "span", "", lead.time_info);
    if (lead.appearance_count > 1) addText(meta, "span", "", "上榜 " + lead.appearance_count + " 次");
  }
  if (articles.length > 1) renderRelated(body, articles);
}

function rowsFor(titles) {
  const byRank = view === "rising"
    ? (a, b) => a.current_rank - b.current_rank
    : (a, b) => rankOf(a) - rankOf(b);
  const byGain = view === "rising" && sortOrder.value === "count";
  const compare = byGain ? (a, b) => gain(b) - gain(a) || byRank(a, b) : byRank;
  const groups = new Map();
  for (const article of titles.sort(compare)) {
    const key = mergeSimilar.checked ? article.cluster ?? article : article;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(article);
  }
  const rows = [...groups.values()];
  if (view === "all" && sortOrder.value === "count" && mergeSimilar.checked) {
    rows.sort((a, b) => b.length - a.length || byRank(a[0], b[0]));
  }
  return rows;
}

function renderResults() {
  const query = searchInput.value.trim().toLocaleLowerCase();
  const following = view === "following";
  const ungrouped = view === "all" && !mergeSimilar.checked;
  sortOrder.options[0].disabled = ungrouped;
  if (ungrouped) sortOrder.value = "rank";
  sortOrder.closest("label").hidden = ungrouped;
  const matches = t => {
    if (sourceFilter.value && sourceFilter.value !== t.source) return false;
    if (newOnly.checked && !t.is_new) return false;
    return !query || [t.title, t.source, t.keyword].some(text => text?.toLocaleLowerCase().includes(query));
  };

  // 在过滤后再聚合，筛选到的每个标题和来源都能直接看到。
  const groups = following ? selectedGroups : [{ titles: view === "all" ? allNews : rising }];
  const visible = [];
  let count = 0, rowCount = 0;
  for (const group of groups) {
    const titles = group.titles.filter(matches);
    if (!titles.length) continue;
    const rows = rowsFor(titles);
    visible.push({ group, rows, matched: titles.length });
    count += titles.length;
    rowCount += rows.length;
  }
  if (following) {
    visible.sort((a, b) => {
      const rank = sortOrder.value === "rank" ? rankOf(a.rows[0][0]) - rankOf(b.rows[0][0]) : 0;
      return rank || b.matched - a.matched || a.group.keyword_group.localeCompare(b.group.keyword_group, "zh-CN");
    });
  }
  const list = document.createDocumentFragment();
  for (const { group, rows, matched } of visible) {
    const section = addText(list, "section", "trend-group", "");
    if (following) {
      section.id = keywordIds.get(group.keyword_group);
      section.dataset.keyword = group.keyword_group;
      const heading = addText(section, "div", "trend-heading", "");
      const title = addText(heading, "div", "group-title", "");
      addText(title, "span", "group-mark", "").setAttribute("aria-hidden", "true");
      addText(title, "h3", "", group.keyword_group).id = section.id + "-title";
      section.setAttribute("aria-labelledby", section.id + "-title");
      const label = matched === group.match_count ? matched : matched + " / " + group.match_count;
      addText(heading, "span", "match-count", label + " 条新闻");
    } else {
      section.classList.add("flat");
    }
    const items = addText(section, "ol", "news-list", "");
    rows.forEach((articles, index) => renderItem(items, articles, index));
  }
  trendList.replaceChildren(list);
  const extra = query && view !== "all" ? allNews.filter(matches).length : 0;
  searchAll.hidden = extra <= count;
  searchAll.textContent = "查看全部热点中的 " + extra + " 条匹配新闻 →";
  emptyState.hidden = count > 0;
  emptyState.textContent = "暂时没有符合条件的新闻，试试调整关键词或清除筛选。";
  if (following && !selectedKeywords.size) emptyState.textContent = "还没有选择关键词。点击「自选」勾选你关注的关键词。";
  if (dailyReport) emptyState.textContent = "今日暂无关注新闻。";
  if (view === "rising" && !rising.length) {
    emptyState.textContent = trends.compared_at ? "与上次同步相比，没有同平台排名上升的新闻。" : "还没有可对比的上一批数据，下一次同步后再来看。";
  }
  resetButton.hidden = !(query || sourceFilter.value || newOnly.checked || (!ungrouped && sortOrder.value !== "count"));
  const summary = ["共 " + count + " 条新闻"];
  if (following) summary.push(visible.length + " 个关键词");
  if (rowCount < count) summary.push("合并后显示 " + rowCount + " 条");
  document.getElementById("results-summary").textContent = summary.join(" · ");
  updateActiveKeyword();
}

function svgElement(name, attributes = {}) {
  const element = document.createElementNS(svgNamespace, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  return element;
}

function dateWindow(endDate, days) {
  const [year, month, day] = endDate.split("-").map(Number);
  const end = Date.UTC(year, month - 1, day);
  return Array.from({ length: days }, (_, index) => new Date(end - (days - index - 1) * 86400000).toISOString().slice(0, 10));
}

function renderHistory() {
  const chart = document.getElementById("history-chart");
  const note = document.getElementById("history-note");
  chart.replaceChildren();
  const series = historySeries.find((item) => item.keyword_group === historySelect.value);
  if (!series || !series.points.length) {
    note.textContent = "趋势数据将在抓取运行后开始积累。";
    return;
  }
  chart.setAttribute("aria-label", `${series.keyword_group}近七天每日匹配新闻数量折线图`);
  const dates = dateWindow(history.generated_at.slice(0, 10), 7);
  const byDate = new Map(series.points.map((point) => [point.date, point]));
  const points = dates.map((date) => byDate.get(date));
  const maxValue = Math.max(1, Math.ceil(Math.max(0, ...points.filter(Boolean).map((point) => point.match_count)) / 4)) * 4;
  const width = Math.max(chart.clientWidth, 280);
  const height = 240;
  const left = 30;
  const right = 20;
  const top = 20;
  const baseline = height - 32;
  chart.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const yFor = (value) => baseline - (value / maxValue) * (baseline - top);
  for (let step = 0; step <= 4; step++) {
    const value = maxValue * step / 4;
    const y = yFor(value);
    chart.appendChild(svgElement("line", { x1: left, y1: y, x2: width - right, y2: y, class: "chart-grid" }));
    const label = svgElement("text", { x: left - 10, y: y + 3, "text-anchor": "end", class: "chart-label" });
    label.textContent = String(value);
    chart.appendChild(label);
  }
  const lines = svgElement("g");
  const markers = svgElement("g");
  chart.append(lines, markers);
  let segment = [];
  function finishSegment() {
    if (segment.length > 1) {
      const area = [[segment[0][0], baseline], ...segment, [segment.at(-1)[0], baseline]];
      lines.appendChild(svgElement("polygon", { points: area.map((point) => point.join(",")).join(" "), class: "chart-area" }));
      lines.appendChild(svgElement("polyline", { points: segment.map((point) => point.join(",")).join(" "), class: "chart-line" }));
    }
    segment = [];
  }
  points.forEach((point, index) => {
    const x = left + index * (width - left - right) / 6;
    const dateLabel = svgElement("text", { x, y: height - 7, "text-anchor": "middle", class: "chart-label" });
    dateLabel.textContent = dates[index].slice(5).replace("-", "/");
    chart.appendChild(dateLabel);
    if (!point) { finishSegment(); return; }
    const y = yFor(point.match_count);
    segment.push([x, y]);
    const marker = svgElement("circle", { cx: x, cy: y, r: 4, class: point.complete ? "chart-point" : "chart-point partial" });
    const title = svgElement("title");
    title.textContent = `${point.date}：${point.match_count} 条${point.complete ? "" : "（部分来源失败）"}`;
    marker.appendChild(title);
    markers.appendChild(marker);
  });
  finishSegment();
  const partialDays = points.filter((point) => point && !point.complete).length;
  note.textContent = `${points.filter(Boolean).length} / 7 天有记录 · 缺失日期不连线${partialDays ? ` · ${partialDays} 天部分来源失败（空心点）` : ""}`;
}

function renderOverview() {
  const generatedAt = new Date(trends.generated_at);
  const validTime = !Number.isNaN(generatedAt.getTime());
  const generatedTime = document.getElementById("generated-at");
  if (validTime) {
    generatedTime.dateTime = trends.generated_at;
    generatedTime.textContent = generatedAt.toLocaleTimeString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false });
    document.getElementById("sync-date").textContent = generatedAt.toLocaleDateString("zh-CN", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).replaceAll("/", ".");
    document.getElementById("header-date").textContent = generatedAt.toLocaleDateString("zh-CN", { timeZone: "Asia/Shanghai", month: "long", day: "numeric", weekday: "long" });
  } else generatedTime.textContent = "时间未知";

  const failedSources = trends.failed_sources || [];
  const status = document.getElementById("data-status");
  const statusParts = [];
  if (!validTime) statusParts.push(window.trendLive ? "等待首次采集，请在「更多」查看运行记录" : "同步时间未知");
  else if (!dailyReport && Date.now() - generatedAt.getTime() > 3 * 60 * 60 * 1000) statusParts.push("数据可能已超过 3 小时未更新");
  if (failedSources.length) statusParts.push(`部分来源失败：${failedSources.join("、")}`);
  status.textContent = statusParts.length ? statusParts.join(" · ") : "所有配置来源均已更新";
  status.classList.toggle("warning", statusParts.length > 0);

  const previous = historySelect.value;
  historySelect.replaceChildren();
  for (const series of historySeries) {
    const option = addText(historySelect, "option", "", series.keyword_group);
    option.value = series.keyword_group;
  }
  if (historySeries.some(s => s.keyword_group === previous)) historySelect.value = previous;
  historySelect.disabled = !historySeries.length;
}
renderOverview();
[searchInput, sourceFilter, sortOrder, newOnly].forEach((control) => control.addEventListener("input", renderResults));
resetButton.addEventListener("click", resetFilters);
historySelect.addEventListener("change", renderHistory);
historyPanel.addEventListener("toggle", () => { if (historyPanel.open) renderHistory(); });
window.addEventListener("resize", () => { if (historyPanel.open) renderHistory(); updateActiveKeyword(); });
let scrollQueued = false;
window.addEventListener("scroll", () => {
  if (scrollQueued) return;
  scrollQueued = true;
  requestAnimationFrame(() => { updateActiveKeyword(); scrollQueued = false; });
}, { passive: true });
mergeSimilar.addEventListener("change", () => {
  if (view === "all") sortOrder.value = "count";
  renderResults();
});
for (const button of views) button.addEventListener("click", () => {
  const scrolled = rankingPanel.getBoundingClientRect().top < siteHeader.offsetHeight;
  switchView(button.dataset.view);
  if (scrolled) rankingPanel.scrollIntoView({ behavior: "instant", block: "start" });
});
searchAll.addEventListener("click", () => switchView("all"));
function route() {
  const chosen = views.find(button => button.dataset.view === location.hash.slice(1));
  switchView(chosen?.dataset.view || "following", false);
}
if (dailyReport) {
  for (const button of views) button.disabled = true;
  switchView("following", false);
} else {
  window.addEventListener("hashchange", route);
  renderRisingPreview();
  route();
  if (historyPanel.open) renderHistory();
}

window.trendLive?.subscribe(async (_, changed) => {
  if (!changed("trends", "history")) return;
  const next = await window.trendLive.read("/news");
  const items = [...trendList.querySelectorAll(".news-item")];
  const open = new Set(items.filter(i => i.querySelector(".related[open]")).map(i => i.dataset.identity));
  const anchor = scrollY > 0 && items.find(i => i.getBoundingClientRect().bottom > siteHeader.offsetHeight + rankingHeading.offsetHeight);
  const top = anchor && anchor.getBoundingClientRect().top;
  const left = keywordScroll.scrollLeft;
  const scroll = keywordScroll.scrollTop;
  trends = next.trends;
  history = next.history;
  indexNews();
  selectedKeywords = readKeywords();
  renderOptions();
  renderOverview();
  renderRisingPreview();
  switchView(view, false, true);
  if (historyPanel.open) renderHistory();
  keywordScroll.scrollLeft = left;
  keywordScroll.scrollTop = scroll;
  for (const item of trendList.querySelectorAll(".news-item")) {
    if (open.has(item.dataset.identity)) item.querySelector(".related")?.setAttribute("open", "");
    if (anchor && anchor.dataset.identity === item.dataset.identity)
      window.scrollBy({top:item.getBoundingClientRect().top-top, behavior:"instant"});
  }
});

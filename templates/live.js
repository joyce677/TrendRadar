// 仅由服务器渲染时加载。每轮只有一个进行中的检查，页面不可见时暂停。
(() => {
  const interval = 8000;
  let state = JSON.parse(document.currentScript.dataset.state);
  let apply,
    timer,
    running = false,
    queued = false,
    failures = 0,
    indicator;

  function status(message) {
    if (!indicator) return;
    indicator.dataset.offline = String(failures > 0);
    indicator.textContent = message || (state.paused ? '采集已暂停' : '自动更新');
    indicator.title = failures
      ? '保留当前数据，稍后自动重试'
      : `页面每 8 秒检查更新 · 热榜采集间隔 ${state.interval} 分钟`;
  }
  async function read(path) {
    const res = await fetch('/api/live' + path, { cache: 'no-store', signal: AbortSignal.timeout(12000) });
    if (!res.ok) throw Error(`HTTP ${res.status}`);
    return res.json();
  }
  function syncLinks(next) {
    const menu = document.querySelector('.header-meta .server-menu');
    const actions = document.querySelector('.topbar .actions');
    function toggle(selector, enabled, label, href, style, before) {
      const old = document.querySelector(selector);
      if (!enabled) {
        old?.remove();
        return;
      }
      if (!before || old) return;
      const a = document.createElement('a');
      a.href = href;
      a.className = style;
      a.textContent = label;
      before.before(a);
    }
    if (menu) {
      toggle('.header-meta .topic-link', next.topicsEnabled, '热点选题', 'topics.html', 'topic-link', menu);
      toggle('.header-meta .event-link', next.hasEvents, '事件追踪 ↗', 'events.html', 'event-link', menu);
    }
    if (actions)
      toggle(
        '.topbar a[href="topics.html"]',
        next.topicsEnabled,
        '热点选题',
        'topics.html',
        'long',
        actions.querySelector('.snapshot'),
      );
  }
  function schedule(delay = interval) {
    clearTimeout(timer);
    if (!document.hidden && apply) timer = setTimeout(check, delay);
  }
  async function check() {
    clearTimeout(timer);
    if (document.hidden || !apply) return;
    if (running) {
      queued = true;
      return;
    }
    running = true;
    try {
      const next = await read('');
      const changed = (...keys) => keys.some((k) => state[k] !== next[k]);
      failures = 0;
      if (changed(...Object.keys(next), ...Object.keys(state))) {
        if (document.querySelector('dialog[open]') || document.hidden) {
          status('有新数据');
          return;
        }
        const accepted = await apply(next, changed);
        if (accepted === false) {
          status('有新数据');
          return;
        }
        state = next;
        syncLinks(next);
      }
      status();
    } catch {
      failures++;
      status('同步重试中');
    } finally {
      running = false;
      schedule(queued ? 0 : Math.min(60000, interval * 2 ** failures));
      queued = false;
    }
  }
  function subscribe(fn) {
    apply = fn;
    indicator = document.querySelector('.live-label');
    if (!indicator) {
      indicator = document.createElement('span');
      document.querySelector('footer').prepend(indicator);
    }
    indicator.classList.add('live-sync');
    indicator.setAttribute('role', 'status');
    status();
    schedule();
    document.addEventListener('visibilitychange', () => schedule(0));
    document.addEventListener('close', () => schedule(0), true);
    window.addEventListener('online', () => schedule(0));
    window.addEventListener('pageshow', (e) => {
      if (e.persisted) schedule(0);
    });
    window.addEventListener('focus', () => schedule(0));
  }
  window.trendLive = { subscribe, read };
})();

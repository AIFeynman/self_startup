// 外壳：侧边栏（图标导航 + 最近对话）+ 页面路由（#<module>/...）+ 右侧 Agent 对话。
// 板块页面约定：web/modules/<id>.js 导出 default { render(container, ctx) }
//   ctx = { api, h, md, toast, field, ui, openChat, ask, refresh, module, sub }
//   - ask(text)：直接把一句话发给本板块 Agent（打开右侧对话并发送）
//   - refresh()：只重绘页面主体；Agent 回复结束会触发 document 'agent-done' 事件
//   - 页面自己用 ui.pageHead() 渲染标题，用 ui.composer() 提供便捷输入
import { api, h, md, toast, field, setTz, nowLocal } from './api.js';
import { initChat, openChat, chatBusy, chatSnapshot } from './chat.js';
import * as ui from './ui.js';
import { voiceBusy } from './voice.js';

const ICONS = { review: 'review', plan: 'plan', feed: 'feed', research: 'research', learn: 'learn', practice: 'bolt', kb: 'kb', agents: 'robot', intel: 'radar', vision: 'globe', teen: 'bulb', wealth: 'wallet', talk: 'mic', notes: 'bulb', absorb: 'box' };
let meta;
const page = document.getElementById('page');

async function boot() {
  initChat(document.getElementById('chat'));
  meta = await api.get('/api/meta');
  setTz(meta.tz);
  const nav = document.getElementById('nav');
  nav.innerHTML = '';
  nav.append(
    h('div.brand', {}, [ui.icon('leaf'), '学习平台']),
    h('button.new-chat', { onclick: () => openChat({ module: currentId(), title: titleOf(currentId()), fresh: true }) }, [ui.icon('plus'), '新对话']),
    h('nav#nav-links', {}, meta.modules.filter((m) => !m.page).map((m) => h('a', { href: '#' + m.id, 'data-id': m.id }, [ui.icon(ICONS[m.id] || 'spark'), h('span', {}, m.title)]))),
    h('div.nav-sec#recent'),
    h('div.nav-msg', {}, h('a#nav-inbox', { href: '#inbox', title: '弹过的提醒都在这里' }, [ui.icon('bell'), h('span', {}, '消息')])),
    h('div.nav-foot', {}, [h('a', { href: '#settings' }, [ui.icon('settings'), h('span', {}, '设置')]),
      h('span#engine-status', {}, Object.entries(meta.engines).map(([k, v]) => `${k}${v ? '✓' : '✗'}`).join(' '))]),
  );
  window.addEventListener('hashchange', (e) => { trackOrigin(e); keepReadingTop(e); route().then(paintBackRead); });
  document.addEventListener('keydown', backReadKey);
  document.addEventListener('agent-done', loadRecent);
  document.addEventListener('chat-sessions-changed', loadRecent);
  await route();
  paintBackRead();
  loadRecent();
  watchJobs();
  watchApprovals();
  watchUpdates();
  watchNotifications();
  watchInbox();
  restoreChat();
}

// ---------- 改动自动生效 ----------
// 前端文件变了 / 后端重启过 → 自动刷新页面（正在输入或对话进行中时改为提示条）；
// 后端改动在等对话结束才重启（supervisor；后台任务在独立进程里，不受影响）→ 显示等待提示。
function watchUpdates() {
  let base = null;
  const bar = h('div.update-bar');
  document.body.append(bar);
  const typing = () => [...document.querySelectorAll('textarea, input[type=text], input:not([type])')]
    .some((e) => e.value && e.value.trim() && !e.closest('.chat-head')) || chatBusy() || voiceBusy();
  const reload = () => {
    try { sessionStorage.setItem('chat-restore', JSON.stringify(chatSnapshot())); } catch { /* 无痕模式 */ }
    location.reload();
  };
  const show = (html, act) => { bar.replaceChildren(...html); bar.classList.toggle('on', !!html.length); if (act) bar.onclick = act; };
  setInterval(async () => {
    if (document.hidden) return;
    const s = await api.get('/api/dev/status').catch(() => null);
    if (!s) { show([h('span', {}, '服务重启中…')]); return; }
    if (!base) base = s;
    const updated = s.static_version !== base.static_version || s.started !== base.started;
    if (updated) {
      if (!typing()) return reload();
      return show([ui.icon('refresh'), h('span', {}, '平台已更新，'), h('a', { href: '#' }, '点此刷新'), h('span.muted', {}, '（正在输入 / 对话中，没有自动刷新）')], (e) => { e.preventDefault(); reload(); });
    }
    const p = s.reload_pending;
    if (p) {
      const b = p.busy || s.busy;
      return show([ui.icon('clock'), h('span', {}, `后端有更新（${(p.files || []).length} 个文件），${b.chats ? `等 ${b.chats} 个对话结束后` : '即将'}自动重启`),
        h('span.muted', {}, '后台任务不受影响')]);
    }
    show([]);
  }, 3000);
}

function restoreChat() {
  let c;
  try { c = JSON.parse(sessionStorage.getItem('chat-restore') || 'null'); sessionStorage.removeItem('chat-restore'); } catch { return; }
  if (!c?.module || !(c.open || c.sessionId)) return;
  openChat({ module: c.module, ref: c.ref, title: c.title, sessionId: c.sessionId, expand: c.open, prefill: c.draft });
}

// 后台任务结束 → 弹通知（点击打开结果）、刷新最近对话；chat.js 收到 job-done 会刷新正在看的那个对话
function watchJobs() {
  let since = nowLocal(Date.now() - 5000);
  setInterval(async () => {
    if (document.hidden) return;
    const js = await api.get(`/api/jobs/finished?since=${encodeURIComponent(since)}`).catch(() => null);
    if (!js?.length) return;
    since = js[js.length - 1].finished_at;
    for (const j of js) {
      document.dispatchEvent(new CustomEvent('job-done', { detail: j }));
      notice(j);
    }
    loadRecent();
  }, 6000);
}

// 侧栏「规划」「复盘」上的待审批数
function watchApprovals() {
  const paint = async () => {
    if (document.hidden) return;
    const list = await api.get('/api/jobs/approvals').catch(() => null);
    if (!list) return;
    for (const id of ['plan', 'review']) {
      const a = document.querySelector(`#nav-links a[data-id="${id}"]`);
      if (!a) continue;
      a.querySelector('.nav-badge')?.remove();
      if (list.length) a.append(h('span.nav-badge', { title: `${list.length} 项待你审批` }, String(list.length)));
    }
  };
  paint();
  setInterval(paint, 15000);
  document.addEventListener('job-done', paint);
}

// 通用通知（app/notify.py）：每 10 秒拉一次新通知，弹页内提醒（标题 + 正文 + 可展开的理由 + 查看链接）。
// Mac 系统通知由后端发；这里只管页内，并广播 notify 事件给打开的板块。
function watchNotifications() {
  let last = null;
  const poll = async () => {
    if (document.hidden && last !== null) return;
    const r = await api.get(`/api/notify/since?after=${last ?? -1}`).catch(() => null);
    if (!r) return;
    if (last !== null) r.items.forEach(notifyToast);
    last = r.last;
  };
  poll();
  setInterval(poll, 10000);
}

function notifyToast(n) {
  const reasons = n.reasons || [];
  const t = h('div.toast.notice.notify', {}, [
    h('div.notify-main', {}, [
      h('b', {}, n.title),
      n.body ? h('span', {}, n.body) : null,
      reasons.length ? h('details', {}, [h('summary', {}, `理由（${reasons.length}）`), h('ul', {}, reasons.map((x) => h('li', {}, x)))]) : null,
      n.subtitle ? h('span.muted', {}, n.subtitle) : null,
    ]),
    n.link ? h('a', { href: n.link, onclick: () => t.remove() }, '查看 →') : null,
    h('button.icon', { onclick: () => t.remove(), title: '关闭' }, ui.icon('x')),
  ]);
  let stack = document.getElementById('notify-stack');
  if (!stack) { stack = h('div#notify-stack'); document.body.append(stack); }
  stack.append(t);
  window.dispatchEvent(new CustomEvent('notify', { detail: n }));
  let timer = setTimeout(() => t.remove(), 30000);
  t.addEventListener('mouseenter', () => clearTimeout(timer));
  t.addEventListener('mouseleave', () => { timer = setTimeout(() => t.remove(), 10000); });
}

function notice(j) {
  const ok = j.status === 'done';
  const t = h('div.toast.notice' + (ok ? '' : '.err'), {}, [
    h('b', {}, `${j.kind}${ok ? '完成' : '失败'}`), h('span', {}, j.title),
    h('a', { href: j.link, onclick: () => t.remove() }, '查看 →'),
    j.chat_session_id ? h('a', { href: '#', onclick: (e) => { e.preventDefault(); t.remove(); openChat({ module: j.module, sessionId: j.chat_session_id, title: titleOf(j.module) }); } }, '看对话') : null,
    h('button.icon', { onclick: () => t.remove(), title: '关闭' }, ui.icon('x')),
  ]);
  document.body.append(t);
  setTimeout(() => t.remove(), 15000);
}

const currentId = () => location.hash.slice(1).split('/')[0] || meta.modules[0]?.id || 'settings';
const titleOf = (id) => meta.modules.find((m) => m.id === id)?.title || id;

async function loadRecent() {
  const box = document.getElementById('recent');
  const rs = await api.get('/api/chat/recent?limit=8').catch(() => []);
  box.replaceChildren(...(rs.length ? [h('h4', {}, '最近对话'), ...rs.map((s) => h('a', {
    href: '#' + s.module, title: `${titleOf(s.module)} · ${s.title}`,
    onclick: () => setTimeout(() => openChat({ module: s.module, ref: s.ref, title: titleOf(s.module), sessionId: s.id }), 50),
  }, [ui.icon('chat'), (s.title || '对话')]))] : []));
}

// 最近读的一篇（深读、学习章节、调研、知识库…带划线讨论的页面）：切到别的板块后，左下角一键回去（⌥←），回到原来读到的位置
const LAST_READ = 'last-read';
const lastRead = () => { try { return JSON.parse(sessionStorage.getItem(LAST_READ) || 'null'); } catch { return null; } };
const saveLastRead = (v) => { try { sessionStorage.setItem(LAST_READ, JSON.stringify(v)); } catch { /* 只是返回入口 */ } };
window.__markReading = (title) => {
  const old = lastRead();
  saveLastRead(old?.hash === location.hash ? { ...old, title } : { hash: location.hash, title });
};
function keepReadingTop(e) {
  const r = lastRead();
  if (r && e.oldURL && new URL(e.oldURL).hash === r.hash) saveLastRead({ ...r, top: page.scrollTop });
}
function paintBackRead() {
  document.getElementById('back-read')?.remove();
  const r = lastRead();
  if (!r) return;
  if (r.hash === location.hash) {
    if (r.top) restoreTop(r.top);
    return;
  }
  document.body.append(h('a#back-read', { href: r.hash, title: `回到最近读的：${r.title}（快捷键 ⌥←）` },
    [ui.icon('arrow'), h('span', {}, `回到：${r.title}`), h('kbd', {}, '⌥←')]));
}
function restoreTop(top) {
  const until = Date.now() + 3000;
  const tick = () => {
    if (page.scrollHeight - page.clientHeight >= top || Date.now() > until) { page.scrollTop = top; return; }
    setTimeout(tick, 100);
  };
  tick();
}
function backReadKey(e) {
  if (!e.altKey || e.metaKey || e.ctrlKey || e.shiftKey || e.code !== 'ArrowLeft') return;
  const a = document.activeElement;
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(a?.tagName) || a?.isContentEditable) return;
  const r = lastRead();
  if (!r || r.hash === location.hash) return;
  e.preventDefault();
  location.hash = r.hash;
}

window.__navOrigin = null;
function trackOrigin(e) {
  const mod = (u) => new URL(u).hash.slice(1).split('/')[0];
  const from = e.oldURL && mod(e.oldURL);
  if (from && from !== currentId() && from !== 'chat') window.__navOrigin = { hash: new URL(e.oldURL).hash, title: titleOf(from) };
}

const IMPORT_TRIES = 10, IMPORT_WAIT_MS = 2000;
// 合并上线后服务会自动重启几秒，这时切板块会取不到文件：等一会儿换个版本号重取，切走了就不再取
async function importModule(id, wrap) {
  for (let i = 1; ; i++) {
    try {
      const mod = await import(`./modules/${id}.js?v=${Date.now()}`);
      wrap.replaceChildren();
      return mod;
    } catch (e) {
      if (e.name !== 'TypeError' || i >= IMPORT_TRIES || !wrap.isConnected) throw e;
      wrap.replaceChildren(h('div.muted', {}, '服务可能在重启，稍等几秒自动重试…'));
      await new Promise((r) => setTimeout(r, IMPORT_WAIT_MS));
      if (!wrap.isConnected) throw e;
    }
  }
}

let chatAfterRoute = null;
async function route() {
  const jump = /^#chat\/(\d+)$/.exec(location.hash); // 便签出处里的对话链接：回到那个板块，打开那段对话
  if (jump) {
    const s = await api.get(`/api/chat/session/${jump[1]}`).catch(() => null);
    if (!s) toast('这段对话已经删了', true);
    chatAfterRoute = s;
    location.replace(`#${s?.module || 'notes'}`);
    return;
  }
  const id = currentId();
  document.querySelectorAll('#nav-links a, .nav-msg a, .nav-foot a').forEach((a) => a.classList.toggle('active', a.getAttribute('href') === '#' + id));
  page.innerHTML = '';
  const wrap = h('div.page-wrap');
  page.append(wrap);
  page.scrollTop = 0;
  if (id === 'settings') return renderSettings(wrap);
  if (id === 'inbox') return renderInbox(wrap);
  const m = meta.modules.find((x) => x.id === id);
  if (!m) { wrap.append(ui.empty('未知页面')); return; }
  if (m.page) { location.replace('#' + m.page); return; }
  let mod;
  const ask = (text) => openChat({ module: id, title: m.title, send: text });
  // 只重绘页面主体，不重置右侧（可能绑定了某个对象的）对话
  const refresh = async () => { wrap.innerHTML = ''; await mod.default.render(wrap, ctx); };
  const ctx = { api, h, md, toast, field, ui, openChat, ask, refresh, module: id, title: m.title, sub: location.hash.slice(1).split('/').slice(1) };
  try {
    mod = await importModule(id, wrap);
    if (chatAfterRoute) { const s = chatAfterRoute; chatAfterRoute = null; openChat({ module: s.module, ref: s.ref, title: titleOf(s.module), sessionId: s.id }); }
    else openChat({ module: id, title: m.title, expand: false });
    await mod.default.render(wrap, ctx);
  } catch (e) {
    console.error(e);
    wrap.append(h('pre.error', {}, `加载板块 ${id} 失败：${e.message}`));
  }
}

// 消息中心：弹过的提醒（通知 + 后台任务完成 / 失败）都留一份，点开跳过去；侧栏「消息」上显示没看过的条数
const INBOX_SEEN = 'inbox-seen';
const inboxSeen = () => { try { return localStorage.getItem(INBOX_SEEN) || ''; } catch { return ''; } };
async function paintInboxBadge() {
  const a = document.getElementById('nav-inbox');
  const items = await api.get('/api/notify/history?limit=100').catch(() => null);
  if (!a || !items) return;
  a.querySelector('.nav-badge')?.remove();
  const seen = inboxSeen();
  if (!seen) { try { if (items[0]) localStorage.setItem(INBOX_SEEN, items[0].at); } catch { /* 只是未读标记 */ } return; }
  const n = items.filter((x) => x.at > seen).length;
  if (n && currentId() !== 'inbox') a.append(h('span.nav-badge', { title: `${n} 条没看过` }, n > 99 ? '99+' : String(n)));
}
function watchInbox() {
  paintInboxBadge();
  window.addEventListener('notify', paintInboxBadge);
  document.addEventListener('job-done', paintInboxBadge);
  setInterval(() => { if (!document.hidden) paintInboxBadge(); }, 60000);
}

async function renderInbox(wrap) {
  const items = await api.get('/api/notify/history?limit=200');
  const seen = inboxSeen();
  try { if (items[0]) localStorage.setItem(INBOX_SEEN, items[0].at); } catch { /* 只是未读标记 */ }
  paintInboxBadge();
  const day = (t) => (t || '').slice(0, 10);
  const days = [...new Set(items.map((x) => day(x.at)))];
  wrap.append(ui.pageHead('消息', '弹过的提醒都在这里：信息推荐、名人发声、深读完成、后台任务……点一条直接打开'),
    items.length ? h('div.inbox', {}, days.map((d) => h('div.inbox-day', {}, [h('div.inbox-date', {}, d),
      ...items.filter((x) => day(x.at) === d).map((x) => h(`${x.link ? 'a' : 'div'}.inbox-it${x.at > seen ? '.new' : ''}${x.failed ? '.err' : ''}`, {
        href: x.link || undefined }, [
        h('span.inbox-time', {}, (x.at || '').slice(11, 16)),
        h('div.inbox-txt', {}, [h('b', {}, x.title), x.body ? h('span', {}, x.body) : null]),
        x.link ? h('span.inbox-go', {}, '打开 →') : null,
      ]))]))) : ui.empty('还没有消息', '信息推荐、深读、后台任务的提醒都会留在这里'));
}

async function renderSettings(wrap) {
  const s = await api.get('/api/settings');
  const focus = h('input', { value: s.focus_windows.map((w) => `${w.start}-${w.end}`).join(', ') });
  const conc = h('input', { type: 'number', value: s.max_agent_concurrency, min: 1, max: 10 });
  const autoRun = h('input', { type: 'checkbox', checked: s.plan_auto_dispatch !== false });
  const tz = h('input', { value: s.timezone || '', placeholder: `留空 = 按作息自动推断（当前 ${s.timezone_effective || '系统'}）` });
  const eng = h('select', {}, [['codex', 'Codex（本机登录）'], ['claude', 'Claude Code（本机登录）'], ['antigravity', 'Antigravity（本机登录）']].map(([e, label]) => h('option', { value: e, selected: s.engines.default === e }, label)));
  const ENGINE_NAMES = [['codex', 'Codex'], ['claude', 'Claude'], ['antigravity', 'Antigravity']];
  const TIERS = [['light', '轻（抽取 / 初判）'], ['standard', '标准（分析 / 精讲）'], ['strong', '强（讨论 / 综合）']];
  const tierInputs = Object.fromEntries(ENGINE_NAMES.map(([e]) => [e, Object.fromEntries(TIERS.map(([t]) => [t, h('input', { value: ((s.engines[e] || {}).models || {})[t] || '' })]))]));
  const claudeBin = h('input', { value: s.engines.claude.bin || 'claude', placeholder: 'reclaude / claude' });
  const repos = h('textarea', { rows: 3, value: (s.repos || []).join('\n'), placeholder: '每行一个目录：复盘时分析的代码库 / 文档' });
  const { timezone_effective: _tzEff, ...stored } = s;
  const raw = h('textarea.mono', { rows: 16, value: JSON.stringify(stored, null, 2) });
  const save = async (body) => { await api.put('/api/settings', body); toast('已保存'); route(); };
  wrap.append(ui.pageHead('设置', '全局时间窗、引擎和目录；数据都在本地 data/ 下'),
    h('div.card', {}, [
      h('div.grid', {}, [field('人重度干预时间窗（专注时间）', focus), field('Agent 并发度', conc), field('本机大模型引擎（其余做备选）', eng), field('你所在的时区（如 Asia/Shanghai）', tz), field('自动任务到点自动派发', autoRun)]),
      h('div.grid', {}, [field('Claude 启动命令', claudeBin), ...ENGINE_NAMES.flatMap(([e, name]) => TIERS.map(([t, label]) => field(`${name} · ${label}`, tierInputs[e][t])))]),
      field('复盘分析目录', repos),
      h('button.primary', { onclick: () => save({
        focus_windows: focus.value.split(',').map((x) => x.trim()).filter(Boolean).map((x) => { const [start, end] = x.split('-'); return { start: start.trim(), end: end.trim() }; }),
        max_agent_concurrency: +conc.value,
        timezone: tz.value.trim(),
        plan_auto_dispatch: autoRun.checked,
        engines: { default: eng.value, ...Object.fromEntries(ENGINE_NAMES.map(([e]) => [e, { models: Object.fromEntries(TIERS.map(([t]) => [t, tierInputs[e][t].value.trim()]).filter(([, v]) => v)) }])),
          claude: { bin: claudeBin.value.trim() || 'claude', models: Object.fromEntries(TIERS.map(([t]) => [t, tierInputs.claude[t].value.trim()]).filter(([, v]) => v)) } },
        repos: repos.value.split('\n').map((x) => x.trim()).filter(Boolean),
      }) }, [ui.icon('check'), '保存']),
    ]),
    h('details.card.flat', {}, [h('summary', {}, '全部设置（JSON）'), raw,
      h('div', { style: { marginTop: '10px' } }, h('button', { onclick: () => { try { save(JSON.parse(raw.value)); } catch (e) { toast('JSON 错误：' + e.message, true); } } }, '保存 JSON'))]));
}

boot();

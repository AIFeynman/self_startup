// 信息推荐：按热度/新鲜度/兴趣/反馈排序的 AI 信息流；只展示标题 + 简介 + 链接 + 推荐理由。
// 页面：深度完成待看 + 今日精选（前 5 条，编号行）+ 之前的精选（折叠）+ 分类 pill + 紧凑列表（无限加载）+ 一个多模式输入框（筛选 / 加兴趣 / 问 Agent）。
// 键盘：↑↓ 移动选中，→ 详情（没解析过就开始深读），← 原文，j/k 切换类型，l 赞，s 收藏，x 隐藏。
import { nowLocal, toMs, today } from '../api.js';
import { peopleTab } from './_people.js';

const TABS = [['', '全部'], ['paper', '论文'], ['blog', '博客'], ['podcast', '播客'], ['product', '产品'], ['repo', '项目'], ['discussion', '讨论'], ['hn', 'HN 精读'], ['video', '视频'], ['x_article', 'X 长文'], ['cn', '国内'], ['people', '名人'], ['saved', '已收藏']];
const REFRESHABLE = ['paper', 'blog', 'podcast', 'product', 'repo', 'discussion', 'hn', 'video', 'x_article', 'cn'];
const TYPE_NAME = { paper: '论文', blog: '博客', podcast: '播客', product: '产品', repo: '项目', discussion: '讨论', video: '视频' };
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return ''; } };
const fmtDur = (s) => s ? (s >= 3600 ? `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, '0')}` : `${Math.round(s / 60)} 分钟`) : '';
const PAGE = 40;
const TOP_N = 5;
const DAYS = [['0', '不限时间'], ['1', '24 小时内'], ['3', '3 天内'], ['7', '7 天内'], ['30', '30 天内']];
const fmtN = (n) => (n >= 10000 ? (n / 10000).toFixed(1) + ' 万' : String(n || 0));
const SORTS = [['day', '按天 · 天内按推荐'], ['score', '综合排序'], ['new', '最新发布'], ['hot', '最热（同源比）'], ['views', 'X 按阅读量'], ['followers', 'X 按作者粉丝']];
const st = { tab: '', q: '', mode: 'filter', days: '0', sort: 'day', hnView: 'posts', read: 'unread', earlierOpen: false };
const READS = [['unread', '未读'], ['', '含已读'], ['read', '已读'], ['deep', '深读过']];
const HN_ITEM = (id) => `https://news.ycombinator.com/item?id=${id}`;
const SENT = { pos: ['好评', 'ok'], neg: ['差评', 'err'], mixed: ['褒贬不一', 'warn'], neutral: ['提及', 'gray'] };

const CSS = `
.fd-refresh { position: relative; }
.fd-pop { display: none; position: absolute; right: 0; top: calc(100% + 8px); z-index: 20; width: 300px; padding: 12px 14px;
  background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); font-size: 12px; }
.fd-refresh:hover .fd-pop, .fd-refresh:focus-within .fd-pop { display: block; }
.fd-pop h5 { margin: 0 0 6px; font: 600 12px var(--font); color: var(--muted); }
.fd-pop .fd-src { display: flex; justify-content: space-between; gap: 8px; padding: 2px 0; }
.fd-pop .fd-src .err { color: var(--err); }
.fd-pop .fd-src .ok { color: var(--ok); }
.fd-top { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 6px; }
.fd-row { display: grid; grid-template-columns: 58px minmax(0, 1fr) auto; gap: 6px 14px; align-items: center; padding: 14px 16px 14px 10px;
  border-radius: 11px; position: relative; border: 1px solid transparent; }
.fd-top .fd-row + .fd-row::before { content: ''; position: absolute; left: 16px; right: 16px; top: -1px; height: 1px; background: var(--line); }
.fd-row.first { background: var(--focus); border-color: var(--accent-soft); }
.fd-row.first::after { content: ''; position: absolute; left: 0; top: 14px; bottom: 14px; width: 3px; border-radius: 3px; background: var(--accent); }
.fd-row.first + .fd-row::before { display: none; }
.fd-n { font: 400 34px/1 var(--serif); color: var(--muted); text-align: center; align-self: start; padding-top: 4px; font-variant-numeric: lining-nums; }
.fd-row.first .fd-n { color: var(--accent); }
.fd-lv { font: 600 13px/1 var(--sans, inherit); align-self: start; margin-top: 6px; padding: 5px 0; border-radius: 6px; text-align: center; border: 1px solid var(--line); color: var(--muted); white-space: nowrap; }
.fd-lv.S { color: #fff; background: var(--accent); border-color: var(--accent); }
.fd-lv.A { color: var(--accent); border-color: var(--accent); }
.fd-t { font: 700 17px/1.4 var(--serif); color: var(--text); }
.fd-t:hover { color: var(--accent); text-decoration: none; }
.fd-best { display: inline-block; margin-left: 8px; padding: 0 8px; border-radius: 6px; background: var(--accent-soft); color: var(--accent);
  font: 600 12px/20px var(--font); vertical-align: 2px; }
.fd-new { display: inline-block; margin-left: 6px; padding: 0 6px; border-radius: 6px; background: var(--ok-soft); color: var(--ok);
  font: 600 11.5px/18px var(--font); vertical-align: 2px; }
.fd-readtag { display: inline-block; margin-left: 6px; padding: 0 6px; border-radius: 6px; background: var(--bg-2); color: var(--muted); font: 400 11.5px/18px var(--font); vertical-align: 2px; white-space: nowrap; }
.fd-isread .fd-t { color: var(--muted); font-weight: 500; }
.fd-day { margin: 14px 0 2px; padding-bottom: 4px; border-bottom: 1px solid var(--line); color: var(--muted); font: 600 12.5px/18px var(--font); }
.fd-day:first-child { margin-top: 0; }
.fd-old { display: inline-block; margin-left: 6px; color: var(--muted); font: 400 11.5px/18px var(--font); vertical-align: 2px; white-space: nowrap; }
.fd-sum { color: var(--text); opacity: .82; font-size: 13.5px; margin-top: 3px; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }
.fd-gist { color: var(--text); font-size: 14.5px; font-weight: 500; line-height: 1.5; margin-top: 4px; }
.fd-gist + .fd-sum { opacity: .6; font-size: 12.5px; }
.fd-pa { display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; font-size: 13px; line-height: 1.5; margin-top: 6px; padding: 6px 10px; border-left: 2px solid var(--accent, #6b8afd); background: color-mix(in srgb, var(--text) 4%, transparent); border-radius: 4px; }
.fd-pa b { font-weight: 600; opacity: .6; white-space: nowrap; }
.fd-pa .rev { font-variant-numeric: tabular-nums; }
details.fd-pa-d { margin-top: 5px; font-size: 13px; }
details.fd-pa-d > summary { cursor: pointer; list-style: none; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
details.fd-pa-d > summary b { font-weight: 600; opacity: .55; margin-right: 4px; }
details.fd-pa-d > summary .sep { opacity: .35; margin: 0 8px; }
details.fd-pa-d > summary:hover { color: var(--accent); }
details.fd-pa-d[open] > summary { opacity: .6; }
details.fd-pa-d > summary::-webkit-details-marker { display: none; }
details.fd-pa-d > summary::before { content: '▸ '; }
details.fd-pa-d[open] > summary::before { content: '▾ '; }
.fd-why { color: var(--muted); font-size: 12.5px; margin-top: 2px; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }
.fd-why b { font-weight: 500; color: var(--muted); margin-right: 4px; }
.fd-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 7px; }
.fd-chip { display: inline-flex; align-items: center; gap: 4px; padding: 0 9px; border: 1px solid var(--line-2); border-radius: 7px;
  font-size: 12px; line-height: 21px; color: var(--muted); background: var(--panel); white-space: nowrap; }
.fd-chip svg { width: 13px; height: 13px; }
.fd-chip.type { background: var(--bg-2); border-color: transparent; }
a.fd-chip:hover { color: var(--accent); border-color: var(--accent); text-decoration: none; }
.fd-acts { display: flex; gap: 6px; align-items: center; }
.fd-acts button { padding: 5px 12px; font-size: 13px; }
.fd-acts button.on { background: var(--accent-soft); color: var(--accent); border-color: var(--accent); }
.fd-acts .fd-deep { border-color: var(--accent); color: var(--accent); background: transparent; padding: 5px 16px; }
.fd-acts .fd-deep:hover { background: var(--accent-soft); }
.fd-acts .fd-deep.busy { border-color: var(--line-2); color: var(--muted); cursor: default; }
.fd-acts .fd-deep.busy:hover { background: transparent; }
.fd-acts .fd-deep.done { border-color: var(--ok); color: var(--ok); }
.fd-acts .fd-deep.failed { border-color: var(--err); color: var(--err); }
.fd-acts .fd-more { opacity: 0; transition: opacity .12s; }
.fd-row:hover .fd-more, .fd-item:hover .fd-more, .fd-sel .fd-more, .fd-acts .fd-more.on { opacity: 1; }
.fd-sel { box-shadow: 0 0 0 2px var(--accent-ring); border-color: var(--accent) !important; }
.fd-bar { display: flex; align-items: center; gap: 8px; flex-wrap: nowrap; margin: 26px 0 10px; }
.fd-bar .tabs { margin: 0; flex: 1; min-width: 0; flex-wrap: nowrap; gap: 4px; overflow-x: auto; scrollbar-width: none; }
.fd-bar .tabs::-webkit-scrollbar { display: none; }
.fd-bar .tabs button { flex: none; white-space: nowrap; padding: 4px 10px; font-size: 13px; }
.fd-bar .fd-tabref { padding: 4px 8px; font-size: 12.5px; }
.fd-kbd { font-size: 12px; color: var(--muted); white-space: nowrap; }
.fd-opts { display: flex; gap: 6px; margin-left: auto; flex: none; }
@media (max-width: 1500px) { .fd-bar .fd-kbd { display: none; } }   /* 窄屏下快捷键提示让位给分类和筛选，避免分类折行 */
.fd-chip.art { background: var(--accent-soft); color: var(--accent); border-color: transparent; }
.fd-opts select { width: auto; font-size: 12px; padding: 3px 6px; border-radius: 8px; }
.fd-opts select.on { border-color: var(--accent); color: var(--accent); }
.fd-kbd kbd { margin: 0 1px; }
.fd-event { margin-top: 6px; font-size: 12.5px; }
.fd-event > summary { cursor: pointer; color: var(--muted); }
.fd-event ul { margin: 6px 0 0; padding-left: 18px; }
.fd-event li { margin: 4px 0; overflow-wrap: anywhere; }
.fd-earlier { margin-top: 10px; }
.fd-earlier > summary { cursor: pointer; font-weight: 600; font-size: 13.5px; padding: 4px 2px; }
.fd-earlier > summary span { margin-left: 10px; font-weight: 400; font-size: 12px; color: var(--muted); }
.fd-earlier > .fd-list { margin-top: 6px; }
.fd-list { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 4px 6px; }
.fd-item { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 10px 10px; border-radius: 9px; border: 1px solid transparent; }
.fd-list .fd-item + .fd-item { border-top-color: var(--line); border-radius: 0; }
.fd-list .fd-item.fd-sel { border-radius: 9px; }
.fd-item .fd-t { font: 600 14.5px/1.45 var(--font); }
.fd-item .fd-line { display: flex; gap: 8px; align-items: center; min-width: 0; margin-top: 2px; font-size: 12px; color: var(--muted); }
.fd-verdict { font-size: 13px; margin-top: 4px; display: flex; gap: 6px; align-items: baseline; }
.fd-verdict b { color: var(--accent); font-weight: 600; white-space: nowrap; }
.fd-verdict.edit { align-items: center; }
.fd-verdict.edit input { flex: 1; min-width: 0; }
.fd-item .fd-line .fd-why { margin: 0; flex: 1; min-width: 0; font-size: 12px; }
.fd-item .fd-acts button { padding: 3px 9px; font-size: 12px; }
.fd-item .fd-acts .fd-deep { padding: 3px 12px; }
.fd-ints { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: -4px 0 10px; font-size: 12px; color: var(--muted); }
.fd-int { display: inline-flex; align-items: center; gap: 2px; padding: 1px 4px 1px 10px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); font-size: 12px; }
.fd-int button { border: none; background: none; padding: 1px 3px; color: inherit; border-radius: 50%; }
.fd-int button:hover { background: rgba(0,0,0,.06); }
.fd-int button svg { width: 12px; height: 12px; }
.fd-tabref { white-space: nowrap; }
/* HN 精读：评论区提炼（帖子内折叠块 + 经验库） */
details.fd-hn { margin-top: 6px; font-size: 13px; border-left: 2px solid var(--warn); padding: 2px 0 2px 10px; }
details.fd-hn > summary { cursor: pointer; list-style: none; line-height: 1.5; }
details.fd-hn > summary::-webkit-details-marker { display: none; }
details.fd-hn > summary b { color: var(--warn); font-weight: 600; margin-right: 6px; white-space: nowrap; }
details.fd-hn > summary .n { color: var(--muted); font-size: 12px; margin-left: 6px; white-space: nowrap; }
details.fd-hn > summary:hover { color: var(--accent); }
.fd-hn-sec { margin-top: 8px; }
.fd-hn-sec > h6 { margin: 0 0 3px; font: 600 12px var(--font); color: var(--muted); }
.fd-hn-sec ul { margin: 0; padding-left: 0; list-style: none; }
.fd-hn-sec li { padding: 2px 0; line-height: 1.5; }
.fd-hn-sec li .k { display: inline-block; min-width: 34px; margin-right: 6px; padding: 0 5px; border-radius: 5px; background: var(--bg-2); color: var(--muted); font-size: 11.5px; text-align: center; }
.fd-hn-sec li .k.ok { background: var(--ok-soft); color: var(--ok); } .fd-hn-sec li .k.err { background: var(--err-soft); color: var(--err); }
.fd-hn-sec li .k.warn { background: var(--warn-soft); color: var(--warn); }
.fd-hn-sec .d { color: var(--muted); }
.fd-cid { font-size: 11px; color: var(--muted); margin-left: 3px; vertical-align: 1px; }
a.fd-cid:hover { color: var(--accent); }
.fd-ents { display: flex; flex-wrap: wrap; gap: 5px; }
.fd-ent { padding: 0 8px; border-radius: 6px; font-size: 12px; line-height: 21px; background: var(--bg-2); color: var(--text); cursor: default; }
.fd-ent.ok { background: var(--ok-soft); color: var(--ok); } .fd-ent.err { background: var(--err-soft); color: var(--err); } .fd-ent.warn { background: var(--warn-soft); color: var(--warn); }
.fd-hn-none { margin-top: 4px; font-size: 12px; color: var(--muted); display: flex; gap: 8px; align-items: center; }
.fd-hnbar { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin: -2px 0 10px; font-size: 12.5px; color: var(--muted); }
.fd-seg { display: inline-flex; border: 1px solid var(--line-2); border-radius: 8px; overflow: hidden; }
.fd-seg button { border: none; border-radius: 0; padding: 4px 14px; white-space: nowrap; font-size: 12.5px; background: var(--panel); color: var(--muted); }
.fd-seg button.on { background: var(--accent-soft); color: var(--accent); }
.fd-lib { display: grid; gap: 14px; }
.fd-lib section { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; }
.fd-lib section > h4 { margin: 0 0 8px; font: 600 14px var(--font); } .fd-lib section > h4 span { font-weight: 400; color: var(--muted); font-size: 12px; margin-left: 6px; }
.fd-lib details { border-top: 1px solid var(--line); padding: 6px 0; font-size: 13px; }
.fd-lib details:first-of-type { border-top: none; }
.fd-lib details > summary { cursor: pointer; list-style: none; display: flex; gap: 8px; align-items: baseline; min-width: 0; }
.fd-lib details > summary::-webkit-details-marker { display: none; }
.fd-lib details > summary .nm { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fd-lib details > summary .ct { margin-left: auto; white-space: nowrap; color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.fd-lib details > summary .ct .ok { color: var(--ok); } .fd-lib details > summary .ct .err { color: var(--err); } .fd-lib details > summary .ct .warn { color: var(--warn); }
.fd-lib details ul { margin: 6px 0 2px; padding-left: 14px; } .fd-lib details li { padding: 2px 0; line-height: 1.5; }
.fd-lib .src { color: var(--muted); font-size: 12px; }
.fd-exps { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }
.fd-exp { border: 1px solid var(--line); border-radius: 9px; padding: 9px 11px; font-size: 13px; line-height: 1.5; }
.fd-exp .who { font-size: 12px; color: var(--muted); } .fd-exp .res { margin-top: 3px; color: var(--ok); }
.fd-exp .src { display: block; margin-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fd-lib .more { color: var(--muted); font-size: 12px; margin-top: 6px; }
.fd-tabref svg { width: 13px; height: 13px; }
.fd-fresh { font-size: 13px; color: var(--muted); white-space: nowrap; }
.fd-fresh.ok { color: var(--ok); }
.fd-follow { margin: 0 0 16px; padding: 16px 20px; }
.fd-evo .top { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; }
.fd-evo .top .sp { flex: 1; }
.fd-evo .trend { font-size: 15px; font-weight: 600; margin-top: 10px; }
.fd-evo .note { font-size: 12px; color: var(--muted); margin-top: 3px; }
.fd-evo .legend { display: flex; gap: 12px; font-size: 12px; color: var(--muted); margin-top: 12px; }
.fd-evo .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 4px; }
.fd-evo { --evo-like: #c4552f; --evo-dislike: #2f7fb8; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) .fd-evo { --evo-like: #d9683e; --evo-dislike: #4a9bd6; } }
:root[data-theme="dark"] .fd-evo { --evo-like: #d9683e; --evo-dislike: #4a9bd6; }
.fd-evo .like { background: var(--evo-like); } .fd-evo .dislike { background: var(--evo-dislike); }
.fd-evo .chart { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 6px; margin: 6px 0 12px; }
.fd-evo .col { text-align: center; font-size: 11px; color: var(--muted); border-radius: 6px; padding: 2px 0 4px; }
.fd-evo .col:hover { background: var(--bg-2); }
.fd-evo .col .rate { height: 16px; font-size: 12px; font-weight: 600; color: var(--text); }
.fd-evo .col .bar { height: 72px; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 2px; border-bottom: 1px solid var(--line-2); margin-bottom: 4px; }
.fd-evo .col .bar span { width: min(28px, 60%); }
.fd-evo .col .bar span:first-child { border-radius: 4px 4px 0 0; }
.fd-evo .col .ver { color: var(--text); }
.fd-evo .summary { font-size: 14px; line-height: 1.6; padding: 10px 0 12px; border-top: 1px solid var(--line); }
.fd-evo .diff { display: grid; grid-template-columns: 90px minmax(0, 1fr) minmax(0, 1fr); gap: 6px 14px; font-size: 13px; line-height: 1.5; }
.fd-evo .diff .th { font-size: 12px; color: var(--muted); } .fd-evo .diff .lab { display: none; color: var(--muted); }
@media (max-width: 640px) { .fd-evo .diff { grid-template-columns: minmax(0, 1fr); } .fd-evo .diff .th { display: none; } .fd-evo .diff .lab { display: inline; } .fd-evo .col .cnt { font-size: 10px; } }
.fd-follow .fg { display: grid; grid-template-columns: 130px minmax(0, 1fr); gap: 8px 14px; padding: 12px 0; border-top: 1px solid var(--line); }
.fd-follow .fg:first-of-type { border-top: none; padding-top: 4px; }
.fd-follow .fg > b { font-size: 13px; padding-top: 4px; }
.fd-follow .fg > b small { display: block; font-weight: 400; color: var(--muted); font-size: 11px; margin-top: 2px; }
.fd-follow .chips { display: flex; flex-wrap: wrap; gap: 5px; }
.fd-follow .fd-int { background: var(--bg-2); color: var(--ink); }
.fd-follow .fd-int.custom { background: var(--accent-soft); color: var(--accent); }
.fd-follow .fd-int a { color: inherit; text-decoration: none; }
.fd-follow .more { border: none; background: none; color: var(--accent); font-size: 12px; padding: 1px 6px; }
.fd-follow form { display: flex; gap: 6px; margin-top: 8px; grid-column: 2; }
.fd-follow form input { flex: 1; min-width: 0; font-size: 13px; }
.fd-follow .head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; margin-bottom: 4px; }
.fd-follow .head .muted { font-size: 12px; }
@media (max-width: 640px) { .fd-follow .fg { grid-template-columns: 1fr; } .fd-follow form { grid-column: 1; } }
.fd-kw .chips { justify-content: flex-start; }
.fd-kw .fd-int small { margin-left: 5px; opacity: .7; font-size: 11px; }
.fd-kw .fd-int.good { background: var(--ok-soft); color: var(--ok); }
.fd-kw .fd-int.bad { background: var(--err-soft); color: var(--err); }
.fd-kw .fd-int.off { opacity: .5; }
.fd-kw .fd-int i { font-style: normal; font-size: 10.5px; opacity: .65; margin-left: 4px; }
.fd-kw .fg > b button { display: block; border: none; background: none; padding: 2px 0 0; font-size: 11.5px; color: var(--muted); cursor: pointer; }
.fd-kw .fg > b button:hover { color: var(--accent); }
.fd-kw .srcs { font-size: 12px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 4px 12px; margin: 2px 0 6px; }
.fd-kw .srcs span { cursor: help; border-bottom: 1px dotted var(--line-2); }
.fd-kw .sug { padding: 8px 10px; border: 1px solid var(--line); border-radius: var(--radius-sm); margin-top: 6px; font-size: 13px; }
.fd-kw .sug .why { color: var(--muted); font-size: 12px; margin-top: 2px; }
.fd-kw .sug .acts { display: flex; gap: 6px; margin-top: 6px; }
.fd-sentinel { text-align: center; padding: 14px 0 4px; }
.fd-hidden { display: none !important; }
@media (max-width: 900px) {
  .fd-row { grid-template-columns: 44px minmax(0, 1fr); } .fd-row .fd-acts { grid-column: 2; }
  .fd-n { font-size: 26px; } .fd-item { grid-template-columns: 1fr; } .fd-acts .fd-more { opacity: 1; }
  .fd-acts { flex-wrap: wrap; } .fd-acts button { white-space: nowrap; }
}
`;

const fmtDate = (s) => {
  const ms = /^\d{4}-\d{2}-\d{2}[T ]\d/.test(s || '') ? toMs(s) : NaN;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(Number.isNaN(ms) ? s || '' : nowLocal(ms));
  return m ? `${+m[2]}月${+m[3]}日` : '';
};
const dayName = (d) => {
  const ago = Math.round((Date.parse(today()) - Date.parse(d)) / 864e5);
  return (['今天 · ', '昨天 · '][ago] || '') + fmtDate(d) + ` 周${'日一二三四五六'[new Date(Date.parse(d)).getUTCDay()]}`;
};
const fmtTime = (s) => (s ? s.replace('T', ' ').slice(5, 16) : '');
const ago = (s) => {
  if (!s) return '';
  const t = toMs(s);   // 发布时间带时区；平台自己的时间（刷新完成等）不带，按平台时区
  if (Number.isNaN(t)) return fmtTime(s);
  const m = Math.round((Date.now() - t) / 60000);
  return m < 1 ? '刚刚' : m < 60 ? `${m} 分钟前` : m < 1440 ? `${Math.round(m / 60)} 小时前` : fmtTime(s);
};
const norm = (s) => String(s || '').toLowerCase();

export default {
  async render(el, ctx) {
    const { api, h, toast, ui, ask } = ctx;
    let backTo = history.state?.feedBack || null;
    if (backTo) { Object.assign(st, backTo.st); history.replaceState(null, '', location.href); }
    if (ctx.sub?.[0] === 'people') st.tab = 'people';
    const [settings, status0] = await Promise.all([api.get('/api/settings'), api.get('/api/feed/status')]);
    let interests = [...(settings.feed?.interests || [])];
    let status = status0;
    let entries = []; // [{x, el, kind:'must'|'wait'|'reading'|'top'|'earlier'|'list', i}]
    let sel = -1;
    let listOffset = 0, listTotal = 0, loading = false, loadSeq = 0;

    // ---------- 页头 ----------
    const subEl = h('div.sub');
    const pop = h('div.fd-pop');
    const refreshBtn = h('button.outline', { onclick: doRefresh }, [ui.icon('refresh'), h('span', {}, '刷新')]);
    const followBtn = h('button.ghost', { onclick: () => toggleFollow() }, [ui.icon('user'), h('span', {}, '关注源')]);
    const kwBtn = h('button.ghost', { onclick: () => toggleKw() }, [ui.icon('search'), h('span', {}, '关键词')]);
    const evoBtn = h('button.ghost', { onclick: () => toggleEvo() }, [ui.icon('spark'), h('span', {}, '兴趣进化')]);
    const head = ui.pageHead('今天值得看', '', [evoBtn, kwBtn, followBtn, h('div.fd-refresh', {}, [refreshBtn, pop])]);
    const followBox = h('div');
    const kwBox = h('div');
    const evoBox = h('div');
    head.querySelector('.titles').append(subEl);

    // ---------- 输入框 ----------
    const MODES = [
      { id: 'filter', label: '筛选', placeholder: '输入即筛选标题 / 简介 / 来源，回车联网搜…', hint: '边输边筛 · 回车联网搜 YouTube / X / 网页 / HN · Esc 清空' },
      { id: 'interest', label: '加兴趣', placeholder: '输入兴趣词，回车加入（逗号分隔可一次加多个）', hint: '兴趣词影响排序' },
      { id: 'ask', label: '问 Agent', placeholder: '比如：最近有什么 agent 评测相关的新论文？', hint: '发给信息推荐 Agent' },
    ];
    const comp = ui.composer({
      modes: MODES, mode: st.mode, placeholder: MODES.find((m) => m.id === st.mode).placeholder,
      hint: MODES.find((m) => m.id === st.mode).hint, value: st.mode === 'filter' ? st.q : '',
      onSubmit: async (t, mode) => {
        if (mode === 'ask') { ask(t); return; }
        if (mode === 'interest') { await addInterests(t); return; }
        setFilter(t, true); webSearch(t); return false; // 筛选：保留文字
      },
    });
    const ta = comp.querySelector('textarea');
    comp.querySelector('.modes').addEventListener('click', () => setTimeout(() => {
      if (comp.mode === st.mode) return;
      const prev = st.mode; st.mode = comp.mode;
      const m = MODES.find((x) => x.id === st.mode);
      comp.setHint(m.hint);
      if (prev === 'filter' && st.q) { ta.value = ''; setFilter(''); }
      if (st.mode === 'filter' && ta.value.trim()) setFilter(ta.value);
    }));
    ta.addEventListener('input', () => { if (st.mode === 'filter') setFilter(ta.value); });
    ta.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { ta.value = ''; ta.dispatchEvent(new Event('input')); ta.blur(); }
      if (e.key === 'ArrowDown' && st.mode === 'filter') { e.preventDefault(); ta.blur(); move(1); }
    });

    const intsEl = h('div.fd-ints');
    const quick = ui.chips([
      { label: '今天最值得看的 5 条', icon: 'spark', onClick: () => ask('今天最值得看的 5 条') },
      { label: '有什么新论文？', icon: 'doc', onClick: () => ask('最近有什么值得看的新论文？') },
      { label: '只看 Agent 相关', icon: 'search', onClick: () => { switchMode('filter'); comp.setValue('agent'); setFilter('agent'); } },
    ], { left: true });

    // ---------- 精选 + 列表 ----------
    const waitBox = h('div');
    const mustBox = h('div');
    const readingBox = h('div');
    const topBox = h('div');
    const earlierBox = h('div');
    const tabs = h('div.tabs');
    const listBox = h('div.fd-list');
    const hnBar = h('div.fd-hnbar');
    const webBar = h('div.fd-hnbar.fd-web');
    let web = null;   // 最近一次联网搜：{ q, busy, counts, new, errors }
    const libBox = h('div.fd-lib');
    const peopleBox = h('div.fd-people');
    const sentinel = h('div.fd-sentinel');
    const kbd = h('span.fd-kbd', { title: '↑↓ 选择 · → 详情（没解析过就开始深读）· ← 原文 · j/k 切换类型 · l 赞 · s 收藏 · / 输入' }, [h('kbd', {}, '↑'), h('kbd', {}, '↓'), ' 选择 · ', h('kbd', {}, '→'), ' 详情 · ',
      h('kbd', {}, '←'), ' 原文 · ', h('kbd', {}, 'j'), h('kbd', {}, 'k'), ' 切类型 · ', h('kbd', {}, 'l'), ' 赞 · ', h('kbd', {}, 's'), ' 收藏 · ', h('kbd', {}, '/'), ' 输入']);

    // 时间筛选 + 排序：只作用于下面的列表（今日精选固定按综合分）
    const optSel = (opts, key, title) => {
      const s = h('select', { title, onchange: (e) => { st[key] = e.target.value; clearFresh(); s.classList.toggle('on', st[key] !== opts[0][0]); loadList(); } },
        opts.map(([v, name]) => h('option', { value: v, selected: st[key] === v }, name)));
      return s;
    };
    const opts = h('div.fd-opts', {}, [optSel(READS, 'read', '按是否读过筛选（搜索和已收藏不受影响）'), optSel(DAYS, 'days', '按发布时间筛选'), optSel(SORTS, 'sort', '列表排序方式')]);

    const tabRefresh = h('button.ghost.sm.fd-tabref', { onclick: () => doRefresh(st.tab) });
    // 刚刷完的结果常驻在按钮旁；有新增时本次新收的排到列表最前（否则按综合分常落到几十名开外，看着像没刷）
    const freshNote = h('span.fd-fresh');
    let fresh = null;   // { since, added, label }
    el.append(h('style', {}, CSS), head, evoBox, kwBox, followBox, comp, intsEl, quick, mustBox, readingBox, waitBox,
      ui.section('今日精选', '按热度 · 新鲜度 · 兴趣词 · 你的反馈 · 每个来源最多 1 条 · 不含已读和必看'), topBox, earlierBox,
      h('div.fd-bar', {}, [tabs, tabRefresh, freshNote, opts, kbd]), hnBar, webBar, listBox, libBox, peopleBox, sentinel);

    // ---------- 状态 / 刷新 ----------
    function renderStatus() {
      const s = status;
      const last = s.running ? `刷新中（${fmtTime(s.started_at).slice(6)} 开始）…` : `上次刷新 ${ago(s.finished_at || s.last_fetched) || '—'}`;
      subEl.textContent = `从 ${s.total} 条里按你的兴趣挑出 · ${last}`;
      refreshBtn.disabled = !!s.running;
      refreshBtn.lastChild.textContent = s.running && !s.scope ? '刷新中…' : '刷新';
      renderTabRefresh();
      const res = s.results || {};
      const srcs = Object.keys({ ...s.by_source, ...res }).sort((a, b) => (s.by_source?.[b] || 0) - (s.by_source?.[a] || 0));
      pop.replaceChildren(
        h('h5', {}, Object.keys(res).length ? `本次刷新 · ${fmtTime(s.finished_at) || '进行中'}` : '各来源库存（本次启动后未刷新）'),
        ...srcs.map((k) => {
          const r = res[k];
          const errs = r?.errors || [];
          return h('div.fd-src', { title: errs.join('\n') }, [h('span', {}, k),
            h('span', {}, [r ? h('span.' + (errs.length ? 'err' : 'ok'), {}, `+${r.count}${errs.length ? ` ⚠ ${errs.length}` : ''}  `) : null,
              h('span.muted', {}, `库内 ${s.by_source?.[k] || 0}`),
              s.sources?.[k]?.stale ? h('span.err', { title: `最新条目 ${s.sources[k].latest || '无日期'}` }, ' 停更') : null])]);
        }),
        h('div.muted', { style: { marginTop: '6px' } }, `反馈：👍 ${s.feedback?.likes || 0} · ★ ${s.feedback?.saved || 0} · 隐藏 ${s.feedback?.hidden || 0} · 打开 ${s.feedback?.clicks || 0} · 进深读 ${s.feedback?.deep_reads || 0}`));
    }
    // 分类页的「刷新本类」：只跑这个分类的来源（论文 → HF / AlphaXiv …）；已入库的同一条只更新不重复
    function renderTabRefresh() {
      const name = TABS.find(([id]) => id === st.tab)?.[1];
      tabRefresh.style.display = REFRESHABLE.includes(st.tab) ? '' : 'none';
      const busy = status.running && status.scope === st.tab;
      tabRefresh.disabled = !!status.running;
      tabRefresh.title = status.running ? '正在刷新，稍等' : `只抓「${name}」的来源，抓新的、合并重复的`;
      tabRefresh.replaceChildren(ui.icon('refresh'), busy ? '刷新中…' : '刷新');
    }
    async function doRefresh(type = '') {
      status = await api.post('/api/feed/refresh', type ? { type } : {});
      renderStatus();
      await watchRefresh(type ? TABS.find(([id]) => id === type)?.[1] : '');
    }
    function renderFresh() {
      freshNote.classList.toggle('ok', !!fresh?.added);
      freshNote.textContent = !fresh ? '' : fresh.added ? `+${fresh.added} 新` : '无新内容';
      freshNote.title = !fresh ? '' : fresh.added ? `${fresh.label}刚刷新 · 新增 ${fresh.added} 条，已排在最前` : `${fresh.label}刚刷新 · 没有新内容`;
    }
    function clearFresh() { if (fresh) { fresh = null; renderFresh(); } }
    async function watchRefresh(label) {
      const since = status.started_utc;
      while (status.running) {
        await new Promise((r) => setTimeout(r, 2000));
        if (!el.isConnected) return;
        status = await api.get('/api/feed/status');
        renderStatus();
      }
      const res = Object.entries(status.results || {}).filter(([k]) => !['judge', 'gist', 'product_analysis'].includes(k));
      const added = res.reduce((n, [, r]) => n + (r.new || 0), 0);
      const errs = res.filter(([, r]) => r.errors?.length).map(([k]) => k);
      toast(`${label ? label + '：' : ''}刷新完成，新增 ${added} 条${errs.length ? `（${errs.join('、')} 有报错，悬停「刷新」看详情）` : ''}`);
      fresh = { since, added, label: label ? label + ' · ' : '' };
      renderFresh();
      reloadAll();
    }

    // ---------- 关注源 ----------
    let followOpen = false;
    const followMore = {};
    async function toggleFollow(force) {
      followOpen = force ?? !followOpen;
      followBtn.classList.toggle('on', followOpen);
      if (!followOpen) { followBox.replaceChildren(); return; }
      const r = await api.get('/api/feed/sources').catch(() => null);
      if (r) renderFollow(r.groups);
    }
    function renderFollow(groups) {
      if (!followOpen) return;
      const total = groups.reduce((n, g) => n + g.items.length, 0);
      followBox.replaceChildren(h('div.card.fd-follow', {}, [
        h('div.head', {}, [h('b', {}, `关注源 · ${total}`), h('span.muted', {}, '加进来的会马上抓一次；高亮的是你加的，删掉默认的也能再加回来')]),
        ...groups.map((g) => {
          const LIMIT = 24;
          const all = followMore[g.id] ? g.items : g.items.slice(0, LIMIT);
          const input = h('input', { placeholder: g.hint });
          const add = h('button.sm', { type: 'submit' }, [ui.icon('plus'), '关注']);
          return h('div.fg', {}, [
            h('b', {}, [g.label, h('small', {}, `${g.items.length} 个`)]),
            h('div', {}, [
              h('div.chips', {}, [
                ...all.map((x) => h('span.fd-int' + (x.custom ? '.custom' : ''), { title: x.url || x.key }, [
                  x.url ? h('a', { href: x.url, target: '_blank', rel: 'noopener' }, x.label) : x.label,
                  h('button', { title: '取消关注', onclick: async () => {
                    const r = await api.post('/api/feed/sources/remove', { list: x.list, key: x.key }).catch((e) => { toast(String(e.message).replace(/^"|"$/g, '')); return null; });
                    if (r) { toast(`已取消关注 ${x.label}`); renderFollow(r.groups); }
                  } }, ui.icon('x'))])),
                g.items.length > LIMIT ? h('button.more', { onclick: () => { followMore[g.id] = !followMore[g.id]; renderFollow(groups); } },
                  followMore[g.id] ? '收起' : `展开全部 ${g.items.length} 个`) : null]),
              h('form', { onsubmit: async (e) => {
                e.preventDefault();
                const value = input.value.trim();
                if (!value) return;
                add.disabled = true; add.lastChild.textContent = '识别中…';
                const r = await api.post('/api/feed/sources', { group: g.id, value }).catch((err) => { toast(String(err.message || '加不上').replace(/^"|"$/g, '')); return null; });
                add.disabled = false; add.lastChild.textContent = '关注';
                if (!r) return;
                toast(r.exists ? `${r.label} 已在关注里` : `已关注 ${r.label}${r.refreshing ? '，正在抓取…' : ''}`);
                renderFollow(r.groups);
                if (r.refreshing) { status = await api.get('/api/feed/status'); renderStatus(); watchRefresh(r.label); }
              } }, [input, add])])]);
        })]));
    }

    // ---------- 关键词（主题表） ----------
    let kwOpen = false, kw = null, kwBusy = false;
    const KW_LISTS = ['en', 'zh', 'hn', 'github', 'reddit', 'youtube', 'zhihu', 'x'];
    async function toggleKw(force) {
      kwOpen = force ?? !kwOpen;
      kwBtn.classList.toggle('on', kwOpen);
      if (!kwOpen) { kwBox.replaceChildren(); return; }
      kw = await api.get('/api/feed/topics').catch(() => null);
      renderKw();
    }
    const errMsg = (e) => String(e.message || e).replace(/^"|"$/g, '').replace(/^\{"detail":"|"\}$/g, '');
    async function saveTopics(topics, msg) {
      const r = await api.put('/api/feed/topics', { topics }).catch((e) => { toast(errMsg(e)); return null; });
      if (r) { kw = r; renderKw(); if (msg) toast(msg); }
    }
    // 一个词可能被几个来源用：合计各来源的数字；有一个来源有效就算有效
    function termInfo(tp, term) {
      const t = term.toLowerCase(), rows = [];
      for (const s of Object.keys(kw.langs)) {
        const used = s in tp ? tp[s] : tp[kw.langs[s]];
        if (!(used || []).some((x) => x.toLowerCase() === t) || kw.explicit.includes(s)) continue;
        const r = kw.stats[`${s}|${t}`];
        const inUse = (kw.queries[s] || []).some((x) => x.toLowerCase() === t);
        rows.push({ s, r, inUse });
      }
      const sum = (k) => rows.reduce((n, x) => n + (x.r?.[k] || 0), 0);
      const vs = rows.map((x) => x.r?.verdict).filter(Boolean);
      const verdict = vs.includes('有效') ? '有效' : vs.find((v) => v === '低效' || v === '没搜到') || '';
      const good = sum('liked') + sum('saved') + sum('deep');
      const title = rows.map(({ s, r, inUse }) => `${kw.labels[s]}：` + (r ? `搜到 ${r.found} · 留下 ${r.kept} · 赞 ${r.liked} 藏 ${r.saved} 深读 ${r.deep} · 搜过 ${r.runs} 次 · ${r.verdict}` : '还没数据')
        + (inUse ? '' : '（超出上限，这次不搜）')).join('\n') || '没有来源用这个词（对应来源用自己的列表）';
      return { found: sum('found'), kept: sum('kept'), good, verdict, title, srcs: rows.map((x) => kw.labels[x.s]) };
    }
    function renderKw() {
      if (!kwOpen) return;
      if (!kw) { kwBox.replaceChildren(h('div.card.fd-follow', {}, '关键词加载失败')); return; }
      const topics = kw.topics;
      const bad = [];
      const termChip = (tp, ti, term, key) => {
        const x = termInfo(tp, term);
        if ((x.verdict === '低效' || x.verdict === '没搜到') && !bad.some((b) => b.term.toLowerCase() === term.toLowerCase())) bad.push({ ti, term, x });
        const cls = x.verdict === '有效' ? '.good' : x.verdict ? '.bad' : '';
        return h('span.fd-int' + cls + (tp.off ? '.off' : ''), { title: x.title }, [
          term, key !== 'en' && key !== 'zh' ? h('i', {}, `仅${kw.labels[key]}`) : null,
          x.found ? h('small', {}, `${x.found}→${x.kept}${x.good ? ` ♥${x.good}` : ''}`) : null,
          h('button', { title: '删掉这个词', onclick: () => removeTerm(ti, term) }, ui.icon('x'))]);
      };
      const rows = topics.map((tp, ti) => {
        const input = h('input', { placeholder: '加词：中文进知乎，英文进 HN / Reddit / YouTube / GitHub' });
        const chips = [];
        for (const k of KW_LISTS) for (const t of tp[k] || []) chips.push(termChip(tp, ti, t, k));
        return h('div.fg', {}, [
          h('b', {}, [tp.name, h('small', {}, tp.off ? '已停用' : `${chips.length} 个词`),
            h('button', { onclick: () => saveTopics(topics.map((x, i) => i === ti ? { ...x, off: !x.off } : x), tp.off ? `已启用「${tp.name}」` : `已停用「${tp.name}」`) }, tp.off ? '启用' : '停用'),
            h('button', { onclick: () => saveTopics(topics.filter((_, i) => i !== ti), `已删除主题「${tp.name}」`) }, '删除主题')]),
          h('div', {}, [h('div.chips', {}, chips),
            h('form', { onsubmit: (e) => {
              e.preventDefault();
              const add = input.value.split(/[,，、\n]/).map((x) => x.trim()).filter(Boolean);
              if (!add.length) return;
              const next = { ...tp };
              for (const t of add) {
                const k = /[一-鿿]/.test(t) ? 'zh' : 'en';
                if (!(next[k] || []).some((x) => x.toLowerCase() === t.toLowerCase())) next[k] = [...(next[k] || []), t];
              }
              saveTopics(topics.map((x, i) => i === ti ? next : x), `已加入：${add.join('、')}`);
            } }, [input, h('button.sm', { type: 'submit' }, [ui.icon('plus'), '加词'])])])]);
      });
      const nameIn = h('input', { placeholder: '新主题名，比如「推理加速」' });
      const addTopic = h('div.fg', {}, [h('b', {}, '新主题'), h('form', { style: 'margin-top:0; grid-column:auto', onsubmit: (e) => {
        e.preventDefault();
        const name = nameIn.value.trim();
        if (!name) return;
        if (topics.some((x) => x.name.toLowerCase() === name.toLowerCase())) { toast('已有这个主题'); return; }
        saveTopics([...topics, { name }], `已加主题「${name}」，再给它加几个词`);
      } }, [nameIn, h('button.sm', { type: 'submit' }, [ui.icon('plus'), '加主题'])])]);

      const srcs = h('div.srcs', {}, ['这次各来源搜：', ...Object.keys(kw.langs).map((s) => kw.explicit.includes(s)
        ? h('span', { title: (kw.queries[s] || []).join('\n') }, `${kw.labels[s]} 用自己的列表`)
        : h('span', { title: (kw.queries[s] || []).join('\n') || '不搜' }, `${kw.labels[s]} ${(kw.queries[s] || []).length - (kw.auto?.[s] || []).length}/${kw.caps[s]}${kw.auto?.[s]?.length ? ` +${kw.auto[s].length} 自动` : ''}`))]);
      const badBox = bad.length ? h('div.fg', {}, [h('b', {}, ['建议换掉', h('small', {}, `近 ${kw.days} 天`)]), h('div.chips', {},
        bad.map(({ ti, term, x }) => h('span.fd-int.bad', { title: x.title }, [term, h('small', {}, x.verdict === '没搜到' ? '没搜到' : `${x.found}→${x.kept}`),
          h('button', { title: '从所有主题里删掉这个词', onclick: () => removeTerm(null, term) }, ui.icon('x'))])))]) : null;

      const sugBtn = h('button.sm.outline', { disabled: kwBusy, onclick: async () => {
        kwBusy = true; renderKw();
        const r = await api.post('/api/feed/topics/suggest', {}).catch((e) => { toast(errMsg(e)); return null; });
        kwBusy = false;
        if (r) { kw = r; toast(r.added ? `推荐了 ${r.added} 个候选主题` : '没有新的候选'); }
        renderKw();
      } }, [ui.icon('spark'), kwBusy ? '分析中…' : '根据我的反馈推荐']);
      const sugBox = h('div.fg', {}, [h('b', {}, ['候选', h('small', {}, '赞 / 收藏 / 深读过的')]), h('div', {}, [sugBtn,
        ...(kw.suggestions || []).map((x) => h('div.sug', {}, [h('b', {}, x.name), ' ',
          h('span.muted', {}, [...(x.en || []), ...(x.zh || [])].join(' · ')), x.reason ? h('div.why', {}, x.reason) : null,
          h('div.acts', {}, [
            h('button.sm', { onclick: () => answerSug(x.name, 'accept', `已加入「${x.name}」`) }, [ui.icon('plus'), '加入']),
            h('button.sm.ghost', { onclick: () => answerSug(x.name, 'dismiss', '已忽略，以后不再推荐这些词') }, '忽略')])]))])]);

      kwBox.replaceChildren(h('div.card.fd-follow.fd-kw', {}, [
        h('div.head', {}, [h('b', {}, `关键词 · ${topics.length} 个主题`),
          h('span.muted', {}, `一份主题表派生各来源的搜索词；词后数字是近 ${kw.days} 天「搜到→留下 ♥赞藏深读」，悬停看各来源`)]),
        srcs, ...rows, addTopic, badBox, sugBox]));
    }
    function removeTerm(ti, term) {
      const t = term.toLowerCase();
      const topics = kw.topics.map((x, i) => ti !== null && i !== ti ? x : Object.fromEntries(Object.entries(x).map(([k, v]) =>
        [k, Array.isArray(v) ? v.filter((y) => y.toLowerCase() !== t) : v])));
      saveTopics(topics, `已删掉「${term}」`);
    }
    async function answerSug(name, action, msg) {
      const r = await api.post('/api/feed/topics/suggestion', { name, action }).catch((e) => { toast(errMsg(e)); return null; });
      if (r) { kw = r; renderKw(); toast(msg); }
    }

    // ---------- 兴趣进化（每周偏好提炼 + 赞踩比例） ----------
    let evoOpen = false, evo = null, evoBusy = false;
    async function toggleEvo() {
      evoOpen = !evoOpen;
      evoBtn.classList.toggle('on', evoOpen);
      if (!evoOpen) { evoBox.replaceChildren(); return; }
      evo = await api.get('/api/feed/profile').catch((e) => { toast(errMsg(e)); return null; });
      renderEvo();
    }
    async function evoPost(path, body, msg) {
      const r = await api.post(path, body).catch((e) => { toast(errMsg(e)); return null; });
      if (r) { evo = r; if (msg) toast(msg); reloadAll(); }
      return r;
    }
    function renderEvo() {
      if (!evoOpen || !evo) return;
      const md = (s) => (s || '').slice(5, 10).replace('-', '/');
      const pct = (r) => `${Math.round(r * 100)}%`;
      const p = evo.profile, sa = evo.samples, t = evo.trend;
      const running = evoBusy || evo.running;
      const runBtn = h('button.sm.outline', { disabled: running || !sa.enough, title: sa.enough ? '用本地 Sonnet 重新提炼一版，约一两分钟' : '样本不够', onclick: async () => {
        evoBusy = true; renderEvo();
        await evoPost('/api/feed/profile/run', {}, '已提炼新一版，列表已按它重排');
        evoBusy = false; renderEvo();
      } }, [ui.icon('spark'), running ? '提炼中…' : '立即提炼']);
      const onBox = h('input', { type: 'checkbox', checked: evo.on, onchange: async () => {
        await evoPost('/api/feed/profile/toggle', { on: onBox.checked }, onBox.checked ? '已开启：提炼结果参与排序和搜索' : '已关闭：提炼结果不再影响排序和搜索');
        renderEvo();
      } });
      const sub = [p ? `第 ${evo.version_count} 版 · ${fmtTime(p.created_at)} 提炼（${p.model || '默认模型'}，喜欢 ${p.n_liked} / 不喜欢 ${p.n_disliked} 条）` : '还没有提炼过',
        evo.on ? (evo.next_at ? `下次 ${md(evo.next_at)} 之后` : '每周自动更新') : '已关闭'].join(' · ');

      const max = Math.max(1, ...evo.weeks.map((w) => w.likes + w.dislikes));
      const seg = (n, cls) => (n ? h(`span.${cls}`, { style: `height:${Math.max(3, (n / max) * 64)}px` }) : null);
      const col = (w) => {
        const total = w.likes + w.dislikes;
        return h('div.col', { title: `${w.week} 这一周\n赞 ${w.likes} · 踩 ${w.dislikes}` + (w.rate === null ? '' : `\n赞的比例 ${pct(w.rate)}${w.thin ? '（样本少，不比较）' : ''}`) + (w.versions.length ? '\n这周提炼过新一版' : '') }, [
          h('div.rate', {}, w.thin ? '' : pct(w.rate)),
          h('div.bar', {}, [seg(w.dislikes, 'dislike'), seg(w.likes, 'like')]),
          h('div', {}, md(w.week)),
          h('div.cnt', {}, total ? `${w.likes} / ${w.dislikes}` : '—'),
          w.versions.length ? h('div.ver', {}, '提炼') : null]);
      };
      const trend = t
        ? `赞的比例 ${pct(t.from_rate)} → ${pct(t.to_rate)}（${t.delta >= 0 ? '+' : ''}${Math.round(t.delta * 100)} 个百分点，${md(t.to_week)} 那周对比 ${md(t.from_week)} 那周）`
        : '样本还少，暂不比较：要有两周各 5 次以上赞踩';
      const chips = (arr) => h('div.chips', {}, arr.map((x) => h('span.fd-int', typeof x === 'string' ? {} : { title: x.why }, typeof x === 'string' ? x : x.name)));
      const group = (label, small, arr, node) => ((arr || []).length ? h('div.fg', {}, [h('b', {}, [label, h('small', {}, small)]), node || chips(arr)]) : null);
      const recall = p ? [...(p.recall?.en || []), ...(p.recall?.zh || [])] : [];

      evoBox.replaceChildren(h('div.card.fd-follow.fd-evo', {}, [
        h('div.top', {}, [h('b', {}, '兴趣进化'), h('span.muted', {}, sub), h('span.sp'),
          h('label.muted', { title: '关掉后不再自动提炼，已有结果也不影响排序和搜索' }, [onBox, ' 参与排序和搜索']), runBtn]),
        evo.error ? h('div.note', { style: 'color:var(--err)' }, `上次提炼失败：${evo.error}`) : null,
        !p && !sa.enough ? h('div.note', {}, `样本不够：至少要 ${sa.min_liked} 条喜欢、${sa.min_disliked} 条不喜欢，现在 ${sa.liked} / ${sa.disliked}`) : null,
        h('div.trend', {}, trend),
        h('div.note', {}, '只算你点过赞或踩的内容，每条按最后一次操作计。比例要和当周次数一起看：点得少时波动不说明什么。'),
        h('div.legend', {}, [h('span', {}, [h('i.like'), '赞']), h('span', {}, [h('i.dislike'), '踩']), h('span', {}, '柱下数字：赞 / 踩')]),
        h('div.chart', {}, evo.weeks.map(col)),
        p?.summary ? h('div.summary', {}, p.summary) : null,
        p ? group('赞和踩的区别', '模型对比两边样本', p.differences, h('div.diff', {}, [
          h('div.th'), h('div.th', {}, '赞的内容'), h('div.th', {}, '踩的内容'),
          ...(p.differences || []).flatMap((d) => [h('b', {}, d.dimension), h('div', {}, [h('span.lab', {}, '赞：'), d.liked]), h('div', {}, [h('span.lab', {}, '踩：'), d.disliked])])])) : null,
        p ? group('兴趣提炼', '悬停看依据', p.interests) : null,
        p ? group('排序加分', '标题或简介出现就加分', p.boost) : null,
        p ? group('排序减分', '标题或简介出现就减分', p.penalize) : null,
        p ? group('多搜的词', '下次刷新起，每来源最多 2 个', recall) : null]));
    }

    // ---------- 兴趣词 ----------
    function renderInterests() {
      intsEl.replaceChildren(h('span', {}, '兴趣词'),
        ...interests.map((w) => h('span.fd-int', {}, [w, h('button', { title: '移除', onclick: () => saveInterests(interests.filter((x) => x !== w), `已移除「${w}」`) }, ui.icon('x'))])),
        h('button.ghost.sm', { onclick: () => { switchMode('interest'); comp.focus(); } }, [ui.icon('plus'), '加']));
    }
    async function saveInterests(arr, msg) {
      interests = arr;
      renderInterests();
      await api.put('/api/settings', { feed: { interests: arr } });
      toast(msg); reloadAll();
    }
    async function addInterests(text) {
      const add = text.split(/[,，、\n]/).map((x) => x.trim()).filter((x) => x && !interests.some((y) => norm(y) === norm(x)));
      if (!add.length) { toast('已在兴趣词里'); return; }
      await saveInterests([...interests, ...add], `已加入：${add.join('、')}`);
    }
    function switchMode(id) {
      const b = [...comp.querySelectorAll('.modes button')][MODES.findIndex((m) => m.id === id)];
      if (b && comp.mode !== id) b.click();
    }

    // ---------- 行渲染 ----------
    const metaChips = (x) => [
      TYPE_NAME[x.type] && h('span.fd-chip.type', {}, TYPE_NAME[x.type]),
      h('span.fd-chip', {}, [ui.icon('doc'), x.source_label + (fmtDate(x.date) ? ' · ' + fmtDate(x.date) : '')]),
      (x.extra?.feed || x.extra?.subreddit || x.extra?.channel) && h('span.fd-chip', {}, x.extra.channel || x.extra.feed || `r/${x.extra.subreddit}`),
      x.extra?.flair && h('span.fd-chip', {}, x.extra.flair),
      x.extra?.duration && h('span.fd-chip', {}, fmtDur(x.extra.duration)),
      x.source === 'reddit' && x.extra?.comments ? h('span.fd-chip', {}, [ui.icon('chat'), `评论 ${x.extra.comments}`]) : null,
      x.extra?.link && h('a.fd-chip', { href: x.extra.link, target: '_blank', rel: 'noopener', title: '帖子指向的外部链接' }, [ui.icon('arrow'), host(x.extra.link) || '外链']),
      x.source === 'twitter' && x.extra?.author && h('span.fd-chip', {}, `@${x.extra.author} · ${fmtN(x.extra.followers)} 粉丝 · ${fmtN(x.extra.views)} 阅读`),
      x.extra?.x_article && h('span.fd-chip.art', { title: '长文正文未抓取，点标题去 X 上看' }, x.extra.x_article === 'own' ? 'X 长文' : '引用 X 长文'),
      x.extra?.origin === 'learn_evolve' && h('span.fd-chip', {}, 'learn_evolve'),
      x.extra?.oss?.t?.length && h('a.fd-chip', { href: '#kb/repo/' + encodeURIComponent(x.extra.oss.t[0]), title: `知识库 GitHub 项目里按「${x.extra.oss.t[0]}」找同类` }, [ui.icon('radar'), '同类项目']),
      x.extra?.hn_url && h('a.fd-chip', { href: x.extra.hn_url, target: '_blank', rel: 'noopener' }, [ui.icon('chat'), `HN 讨论${x.extra.comments ? ' ' + x.extra.comments : ''}`]),
      ...Object.entries((x.also || []).reduce((m, a) => { const k = a.source_label || a.source || a; m[k] = (m[k] || 0) + 1; return m; }, {}))
        .slice(0, 2).map(([k, n]) => h('span.fd-chip', {}, `也见 ${k}${n > 1 ? '×' + n : ''}`)),
    ];
    const deepBtn = (entry) => {
      const s = entry.x.deep?.status;
      if (s === 'done' && entry.x.deep.reading) return h('button.fd-deep.done', { title: '回到上次读到的位置 (→)', onclick: () => deep(entry) }, [`接着读 ${Math.round(entry.x.deep.pos * 100)}%`, ui.icon('arrow')]);
      if (s === 'done') return h('button.fd-deep.done', { title: '打开解析结果 (→)', onclick: () => deep(entry) }, ['深度完成', ui.icon('arrow')]);
      if (s === 'failed') return h('button.fd-deep.failed', { title: '上次解析失败，点击重试 (→)', onclick: () => deep(entry) }, '解析失败，重试');
      if (s) return h('button.fd-deep.busy', { disabled: true, title: '后台解析中，完成后会提醒，可以继续看别的' }, '解析中');
      return h('button.fd-deep', { title: '后台开始深度解析，不离开当前页 (→)', onclick: () => deep(entry) }, '深读');
    };
    const actions = (entry) => {
      const { x } = entry;
      const f = x.feedback || {};
      return h('div.fd-acts', {}, [
        h('button.icon.fd-more' + (f.vote < 0 ? '.on' : ''), { title: '踩（不想看到类似的）', onclick: () => fb(entry, { vote: f.vote < 0 ? 0 : -1 }) }, f.vote < 0 ? '👎' : h('span', { style: { opacity: 0.55 } }, '👎')),
        h('button.icon.fd-more', { title: f.hidden ? '取消隐藏 (x)' : '隐藏 (x)', onclick: () => fb(entry, { hidden: !f.hidden }) }, ui.icon(f.hidden ? 'refresh' : 'x')),
        h('button' + (f.vote > 0 ? '.on' : ''), { title: '赞 (l)', onclick: () => fb(entry, { vote: f.vote > 0 ? 0 : 1 }) }, '👍'),
        h('button' + (f.saved ? '.on' : ''), { title: '收藏 (s)', onclick: () => fb(entry, { saved: !f.saved }) }, f.saved ? '★' : '☆'),
        h('button' + (f.verdict ? '.on' : ''), { title: '读完写一句话判断（进知识库的论文笔记）', onclick: () => { entry.judging = !entry.judging; mount(entry); entry.el.querySelector('.fd-verdict input')?.focus(); } }, ui.icon('edit')),
        x.read ? null : h('button', { title: '标为已读（不打开原文）', onclick: () => markRead(entry, '/api/feed/read') }, [ui.icon('check'), '读完']),
        deepBtn(entry),
      ]);
    };
    const unreadOnly = () => !st.q && st.tab !== 'saved' && st.read === 'unread';
    const markRead = (entry, path = '/api/feed/click') => {
      api.post(path, { id: entry.x.id }).catch(() => {});
      if (entry.x.read) return;
      if (unreadOnly()) {
        listOffset = Math.max(0, listOffset - 1); listTotal = Math.max(0, listTotal - 1);
        renderSentinel();
      }
      for (const e of entries) if (e.x.id === entry.x.id) { e.x.read = true; setTimeout(() => mount(e)); }
    };
    const levelTag = (x) => {
      const lv = x.radar?.level || '';
      const name = lv ? `${lv} 级` : (x.why || '').startsWith('大事件') ? '大事件' : '官方';
      return h('div.fd-lv' + (lv ? '.' + lv : ''), { title: lv ? `产品雷达 ${lv} 级事件` : (name === '官方' ? '官方重要发布' : '多个来源同时在讨论') }, name);
    };
    const readTag = (x) => x.read ? h('span.fd-readtag', {}, '已读') : null;
    // 新增 / 在榜天数：第一次收进来不到 24 小时标「新」，在榜 3 天以上标天数，长期霸榜的一眼能看出来
    const ageTag = (x) => x.new ? h('span.fd-new', { title: '24 小时内新收录' }, '新')
      : x.seen_days >= 3 ? h('span.fd-old', { title: '第一次收录到现在的天数（10-31 之前收的从 10-31 算起）' }, `在榜 ${x.seen_days} 天`) : null;
    const titleLink = (x) => h('a.fd-t', { href: x.url, target: '_blank', rel: 'noopener' }, x.title);
    // 一句话判断：已写的直接显示，点「编辑」展开输入框；论文每天写 1–2 篇是学习习惯之一
    const verdictBox = (entry) => {
      const { x } = entry;
      const v = x.feedback?.verdict || '';
      if (!entry.judging) return v ? h('div.fd-verdict', {}, [h('b', {}, '我的判断'), v]) : null;
      const inp = h('input', { value: v, placeholder: '一句话判断：增量在哪、证据可不可信、值不值得跟（Enter 保存，清空 = 删除）',
        onkeydown: (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); save(); } if (e.key === 'Escape') { entry.judging = false; mount(entry); } } });
      const save = async () => {
        try {
          const r = await api.post('/api/feed/verdict', { id: x.id, text: inp.value });
          for (const e of entries) if (e.x.id === x.id) { e.x.feedback = { ...(e.x.feedback || {}), verdict: r.verdict, verdict_at: r.verdict_at }; e.judging = false; mount(e); }
          toast(r.verdict ? '已存进今天的论文笔记' : '已删除判断');
        } catch (e) { toast('保存失败：' + e.message, true); }
      };
      return h('div.fd-verdict.edit', {}, [inp, h('button.sm.primary', { onclick: save }, '保存')]);
    };
    // 产品分析（产品分类）：收入 / 商业模式 / 定位 / 价值 / 痛点；TrustMRR 收入是支付渠道验证的数字，没分析时也先显示
    const PA = [['revenue', '收入'], ['model', '商业模式'], ['position', '产品定位'], ['value', '用户价值'], ['pain', '解决痛点']];
    // 折叠时的一行：收入取前三项（MRR / 近 30 天 / 环比），没公开就用定位；商业模式取第一个分句
    const clause = (t, n) => { const c = String(t || '').replace(/^推测：/, '推测 ').split(/[，；。,;]/)[0]; return c.length > n ? c.slice(0, n) + '…' : c; };
    const paBox = (entry) => {
      const { x } = entry;
      const pa = { revenue: x.extra?.revenue || '', ...(x.extra?.pa || {}) };
      const rows = PA.filter(([k]) => pa[k]);
      if (!rows.length) return null;
      const grid = h('div.fd-pa', { title: x.extra?.pa ? '收入来自数据源（TrustMRR 为支付渠道验证）；其余由模型根据标题、简介和数据生成' : '' },
        rows.flatMap(([k, n]) => [h('b', {}, n), h('span' + (k === 'revenue' ? '.rev' : ''), {}, pa[k])]));
      const rev = pa.revenue && pa.revenue !== '未公开';
      const line = [rev ? ['收入', pa.revenue.split('，').slice(0, 3).join(' · ')] : pa.position && ['定位', clause(pa.position, 40)],
        pa.model && ['模式', clause(pa.model, 30)]].filter(Boolean);
      const d = h('details.fd-pa-d', { title: '点击展开 / 收起产品分析' }, [
        h('summary', {}, line.flatMap(([k, v], j) => [j ? h('span.sep', {}, '|') : null, h('b', {}, k), v])), grid]);
      d.open = !!entry.paOpen;
      d.addEventListener('toggle', () => { entry.paOpen = d.open; });
      return d;
    };
    // HN 评论区提炼：一句话总结常显，展开看链接 / 技术产品 / 观点 / 经验；每条后面的小编号点开是 HN 上的原评论
    const cids = (ids) => (ids || []).slice(0, 3).map((id, j) => h('a.fd-cid', { href: HN_ITEM(id), target: '_blank', rel: 'noopener', title: '打开这条 HN 评论' }, `#${j + 1}`));
    const hnSec = (title, rows) => rows.length ? h('div.fd-hn-sec', {}, [h('h6', {}, title), h('ul', {}, rows)]) : null;
    async function redigest(entry) {
      entry.digesting = true; mount(entry);
      try {
        const r = await api.post('/api/feed/hn/digest', { id: entry.x.id });
        for (const e of entries) if (e.x.id === entry.x.id) { e.x.extra = { ...(e.x.extra || {}), hn: r.hn }; e.hnOpen = true; }
        toast('评论区已提炼');
      } catch (e) { toast('提炼失败：' + e.message, true); }
      for (const e of entries) if (e.x.id === entry.x.id) { e.digesting = false; mount(e); }
    }
    const hnBox = (entry) => {
      const { x } = entry;
      if (x.source !== 'hn') return null;
      const d = x.extra?.hn;
      const btn = (label) => h('button.ghost.sm', { disabled: !!entry.digesting, title: '读评论区（前若干条高赞楼）并提炼', onclick: (e) => { e.stopPropagation(); redigest(entry); } }, entry.digesting ? '提炼中…' : label);
      if (!d) {
        if (st.tab !== 'hn') return null;
        const n = x.extra?.comments || 0;
        return h('div.fd-hn-none', {}, [h('span', {}, n < 30 ? `评论 ${n} 条，不到 30 条不自动提炼` : `评论 ${n} 条 · 还没提炼（刷新时按热度挑前 30 帖）`), btn('现在提炼')]);
      }
      const links = (d.links || []).map((l) => h('li', {}, [h('span.k', {}, l.kind),
        h('a', { href: l.url, target: '_blank', rel: 'noopener' }, l.title || host(l.url) || l.url), ' ', h('span.d', {}, [host(l.url), l.mentions > 1 ? ` · 提到 ${l.mentions} 次` : '', l.why ? ' · ' + l.why : '']), ...cids(l.cids)]));
      const ents = (d.entities || []).length ? h('div.fd-hn-sec', {}, [h('h6', {}, '提到的技术 / 产品（悬停看评价）'),
        h('div.fd-ents', {}, d.entities.map((e) => h('span.fd-ent.' + SENT[e.sentiment][1], { title: `${e.kind} · ${SENT[e.sentiment][0]}${e.note ? '：' + e.note : ''}` }, e.name)))]) : null;
      const ops = (d.opinions || []).map((o) => h('li', {}, [h('span.k' + (o.stance === '主流' ? '.ok' : o.stance === '反对' ? '.err' : o.stance === '少数' ? '.warn' : ''), {}, o.stance),
        o.claim, o.n ? h('span.d', {}, ` · 约 ${o.n} 条`) : null, ...cids(o.cids)]));
      const exps = (d.experiences || []).map((e) => h('li', {}, [h('b', {}, e.who), '：', e.did, e.result ? h('span.d', {}, ' → ' + e.result) : null, ...cids(e.cids)]));
      const box = h('details.fd-hn', {}, [
        h('summary', { title: '点击展开 / 收起评论区提炼' }, [h('b', {}, '评论区'), d.tldr || '（无总结）',
          h('span.n', {}, `读了 ${d.read}/${d.total} 条 · 链接 ${(d.links || []).length} · 经验 ${(d.experiences || []).length}`)]),
        hnSec('观点与判断', ops), hnSec('实战经验', exps), hnSec('评论里推荐的链接', links), ents,
        h('div.fd-hn-none', {}, [h('span', {}, `提炼于 ${fmtTime(x.extra?.hn_at) || '—'}，模型根据评论原文生成；链接都在评论里出现过`), btn('重新提炼')]),
      ]);
      box.open = !!entry.hnOpen;
      box.addEventListener('toggle', () => { entry.hnOpen = box.open; });
      return box;
    };
    const why = (x) => (x.why ? h('div.fd-why', { title: x.why }, [h('b', {}, '推荐理由'), x.why]) : null);

    const eventBox = (x) => (x.event ? h('details.fd-event', {}, [
      h('summary', {}, [h('b', {}, '同一事件'), ` · ${x.event.title} · 另有 ${x.event.n - 1} 条`]),
      h('ul', {}, x.event.items.map((m) => h('li', {}, [h('a', { href: m.url, target: '_blank', rel: 'noopener' }, m.title), m.gist ? h('div.fd-gist', {}, m.gist) : null])))]) : null);

    function build(entry) {
      const { x, kind, i } = entry;
      let node;
      if (kind === 'must' && x.source === 'intel') {
        // 信息流没抓到的雷达事件：点开去雷达看解读卡，雷达里看过就从必看移出
        const seen = () => api.post(`/api/intel/events/${x.radar.id}/read`).catch(() => {});
        node = h('div.fd-row', {}, [
          levelTag(x),
          h('div', { style: { minWidth: 0 } }, [
            h('div', {}, [h('a.fd-t', { href: x.url, onclick: seen }, x.title)]),
            x.summary ? h('div.fd-sum', { title: x.summary }, x.summary) : null,
            why(x),
            x.also?.length ? h('div.fd-meta', {}, [h('span.muted', {}, '来源：' + x.also.filter(Boolean).join(' · '))]) : null,
          ]),
          h('div.fd-acts', {}, [h('button', { title: '标为已读', onclick: async () => { await seen(); loadTop(); } }, [ui.icon('check'), '读完'])]),
        ]);
      } else if (kind === 'top' || kind === 'must') {
        node = h('div.fd-row' + (kind === 'top' && i === 0 ? '.first' : ''), {}, [
          kind === 'must' ? levelTag(x) : h('div.fd-n', {}, String(i + 1).padStart(2, '0')),
          h('div', { style: { minWidth: 0 } }, [
            h('div', {}, [titleLink(x), readTag(x), ageTag(x), kind === 'top' && i === 0 ? h('span.fd-best', {}, '最推荐') : null]),
            x.gist ? h('div.fd-gist', { title: '模型根据标题和简介生成的一句话概括' }, x.gist) : null,
            x.summary ? h('div.fd-sum', { title: x.summary }, x.summary) : null,
            paBox(entry),
            hnBox(entry),
            eventBox(x),
            why(x),
            verdictBox(entry),
            h('div.fd-meta', {}, metaChips(x)),
          ]),
          actions(entry),
        ]);
      } else {
        node = h('div.fd-item', {}, [
          h('div', { style: { minWidth: 0 } }, [
            titleLink(x), readTag(x), ageTag(x),
            x.gist ? h('div.fd-gist', { title: '模型根据标题和简介生成的一句话概括' }, x.gist) : null,
            x.summary ? h('div.fd-sum', { title: x.summary, style: { fontSize: '13px' } }, x.summary) : null,
            paBox(entry),
            hnBox(entry),
            eventBox(x),
            h('div.fd-line', {}, [TYPE_NAME[x.type] && h('span.fd-chip.type', {}, TYPE_NAME[x.type]),
              x.extra?.x_article && h('span.fd-chip.art', {}, x.extra.x_article === 'own' ? 'X 长文' : '引用 X 长文'),
              x.source === 'twitter' && x.extra?.author && h('span.fd-chip', {}, `@${x.extra.author} · ${fmtN(x.extra.followers)} 粉丝 · ${fmtN(x.extra.views)} 阅读`),
              h('span', { style: { whiteSpace: 'nowrap' } }, x.source_label + (fmtDate(x.date) ? ' · ' + fmtDate(x.date) : '')),
              x.extra?.hn_url && h('a.muted', { href: x.extra.hn_url, target: '_blank', rel: 'noopener', style: { whiteSpace: 'nowrap' } }, 'HN 讨论'),
              (x.extra?.channel || x.extra?.subreddit) && h('span', { style: { whiteSpace: 'nowrap' } }, x.extra.channel || `r/${x.extra.subreddit}`),
              x.extra?.link && h('a.muted', { href: x.extra.link, target: '_blank', rel: 'noopener', style: { whiteSpace: 'nowrap' } }, host(x.extra.link) || '外链'),
              x.why ? h('span.fd-why', { title: x.why }, '· ' + x.why) : null]),
            verdictBox(entry),
          ]),
          actions(entry),
        ]);
      }
      node.addEventListener('mousedown', (e) => { if (!e.target.closest('button, a')) select(entries.indexOf(entry), false); });
      const onOpen = (e) => { if (e.button <= 1 && e.target.closest('a[target=_blank]')) markRead(entry); };
      node.addEventListener('click', onOpen);
      node.addEventListener('auxclick', onOpen);
      if (x.read) node.classList.add('fd-isread');
      node._hay = norm([x.title, x.gist, x.summary, x.source_label, x.why, x.extra?.feed, x.extra?.channel, x.extra?.subreddit, x.extra?.flair, TYPE_NAME[x.type],
        x.extra?.revenue, ...Object.values(x.extra?.pa || {}), x.extra?.hn?.tldr, ...(x.extra?.hn?.entities || []).map((e) => e.name)].join(' '));
      if (st.q && !matches(node)) node.classList.add('fd-hidden');
      return node;
    }
    function mount(entry) {
      const old = entry.el;
      entry.el = build(entry);
      if (old) old.replaceWith(entry.el);
      if (entries[sel] === entry) entry.el.classList.add('fd-sel');
      return entry.el;
    }

    async function fb(entry, patch) {
      try {
        const r = await api.post('/api/feed/feedback', { id: entry.x.id, ...patch });
        entry.x.feedback = { ...(entry.x.feedback || {}), ...r };
        // 同一条可能同时出现在精选和列表里
        for (const e of entries) if (e !== entry && e.x.id === entry.x.id) { e.x.feedback = { ...(e.x.feedback || {}), ...r }; mount(e); }
        if (r.hidden && st.tab !== 'saved') {
          const idx = entries.indexOf(entry);
          entry.el.remove(); entries.splice(idx, 1);
          if (sel >= entries.length) sel = entries.length - 1;
          if (entries[sel]) entries[sel].el.classList.add('fd-sel');
          if (['must', 'wait', 'reading', 'earlier'].includes(entry.kind)) loadTop();
          toast('已隐藏，可在「已收藏」或 Agent 里恢复');
          return;
        }
        mount(entry);
        if ('vote' in patch) toast({ 1: '已赞，下次加载列表时这条和相似内容排前；再点取消', '-1': '已踩，下次加载列表时这条和相似内容排后；再点取消', 0: '已取消' }[r.vote]);
      } catch (e) { toast('操作失败：' + e.message, true); }
    }
    // 深读 = 深度学习里的一个条目：Agent 写成本地文档（可划线评论、追问），追问对话绑在条目上，关掉再开能续上；
    // 点了不跳转，按钮显示进度，人继续往下看；解析完 job-done 触发提醒（app.js）和这里的状态更新，再点才打开
    const setDeep = (id, state) => { for (const e of entries) if (e.x.id === id) { e.x.deep = state; mount(e); } };
    const deep = async ({ x }) => {
      const old = x.deep;
      if (old?.status === 'done') {
        const backTo = { st: { ...st }, id: x.id, kind: entries.find((e) => e.x === x)?.kind, index: entries.findIndex((e) => e.x.id === x.id), count: listOffset, top: document.getElementById('page').scrollTop };
        history.replaceState({ feedBack: backTo }, '', location.href);
        location.hash = `#learn/item/${old.id}`;
        return;
      }
      if (old && old.status !== 'failed') { toast('正在解析，完成后会提醒'); return; }
      setDeep(x.id, { status: 'queued' });
      try {
        const it = await api.post('/api/learn/items', { url: x.url, reuse: true });
        setDeep(x.id, { id: it.id, status: it.status });
        if (it.status !== 'done') toast('已开始深度解析，完成后会提醒');
      } catch (e) { setDeep(x.id, old); toast('开始深读失败：' + e.message, true); }
    };
    const onDeepDone = async ({ detail: j }) => {
      if (!el.isConnected) return document.removeEventListener('job-done', onDeepDone);
      const iid = +/^learn:item:(\d+)$/.exec(j.ref || '')?.[1];
      const hit = iid && entries.find((e) => e.x.deep?.id === iid);
      if (!hit) return;
      // 任务标记结束后，条目状态还要等收尾写回
      for (let tries = 0; tries < 10; tries++) {
        const it = await api.get(`/api/learn/items/${iid}`);
        if (it.status === 'done' || it.status === 'failed') return setDeep(hit.x.id, { id: iid, status: it.status });
        await new Promise((r) => setTimeout(r, 1000));
      }
    };
    document.addEventListener('job-done', onDeepDone);

    // ---------- 选择与键盘 ----------
    const visible = () => entries.map((e, i) => [e, i]).filter(([e]) => e.el.isConnected && !e.el.classList.contains('fd-hidden') && !e.el.closest('details.fd-earlier:not([open])')).map(([, i]) => i);
    function select(i, scroll = true) {
      entries[sel]?.el.classList.remove('fd-sel');
      sel = i;
      const e = entries[sel];
      if (!e) return;
      e.el.classList.add('fd-sel');
      if (scroll) e.el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
    function move(d) {
      const vis = visible();
      if (!vis.length) return;
      const pos = vis.indexOf(sel);
      const next = pos < 0 ? (d > 0 ? vis[0] : vis[vis.length - 1]) : vis[Math.max(0, Math.min(vis.length - 1, pos + d))];
      select(next);
      if (vis.indexOf(next) >= vis.length - 3) loadMore();
    }
    const onKey = (e) => {
      if (!el.isConnected) return document.removeEventListener('keydown', onKey);
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = document.activeElement?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || document.activeElement?.isContentEditable) return;
      const cur = entries[sel];
      const f = cur?.x.feedback || {};
      const act = {
        ArrowDown: () => move(1), ArrowUp: () => move(-1),
        ArrowRight: () => cur && deep(cur),
        ArrowLeft: () => { if (cur) { markRead(cur); window.open(cur.x.url, '_blank', 'noopener'); } },
        j: () => stepTab(1), k: () => stepTab(-1),
        l: () => cur && fb(cur, { vote: f.vote > 0 ? 0 : 1 }),
        s: () => cur && fb(cur, { saved: !f.saved }),
        x: () => cur && fb(cur, { hidden: !f.hidden }),
      }[e.key];
      if (act) { e.preventDefault(); act(); }
    };
    document.addEventListener('keydown', onKey);

    // ---------- 筛选 ----------
    const matches = (node) => {
      const words = norm(st.q).split(/\s+/).filter(Boolean);
      return words.every((w) => node._hay.includes(w));
    };
    let qTimer;
    function setFilter(q, now = false) {
      st.q = q.trim();
      // 即时：只在已加载的行上隐藏/显示
      for (const e of entries) e.el.classList.toggle('fd-hidden', !!st.q && !matches(e.el));
      if (entries[sel]?.el.classList.contains('fd-hidden')) select(-1);
      // 稍后：去服务端拿全量匹配
      clearTimeout(qTimer);
      qTimer = setTimeout(loadList, now ? 0 : 280);
    }

    // ---------- 数据 ----------
    function renderTabs() {
      tabs.replaceChildren(...TABS.map(([id, name]) => h('button' + (st.tab === id ? '.active' : ''), {
        onclick: () => switchTab(id),
      }, name)));
      tabs.querySelector('.active')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
    function switchTab(id) {
      if (st.tab === id) return;
      st.tab = id; clearFresh(); renderTabs(); renderTabRefresh();
      if (id !== 'people' && location.hash.startsWith('#feed/people')) history.replaceState(history.state, '', '#feed');
      return loadList();
    }
    async function stepTab(d) {
      const id = TABS[(TABS.findIndex(([t]) => t === st.tab) + d + TABS.length) % TABS.length][0];
      await switchTab(id);
      if (st.tab !== id) return;
      select(entries.findIndex((e) => e.kind === 'list'), false);
      tabs.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }
    async function loadTop() {
      const r = await api.get('/api/feed/picks');
      const cur = entries[sel];
      const picked = entries.filter((e) => e.kind !== 'list');
      for (const e of picked) e.el.remove();
      const row = (kind) => (x, i) => ({ x, kind, i });
      const musts = (r.must || []).map(row('must'));
      const waits = r.waiting.map(row('wait')), readings = r.reading.map(row('reading')), tops = r.top.map(row('top')), earlier = r.earlier.map(row('earlier'));
      entries = [...musts, ...readings, ...waits, ...tops, ...earlier, ...entries.filter((e) => e.kind === 'list')];
      if (cur && cur.kind !== 'list') sel = entries.findIndex((e) => e.kind === cur.kind && e.x.id === cur.x.id);
      else if (cur) sel = entries.indexOf(cur);
      mustBox.replaceChildren(...(musts.length ? [ui.section(`必看 ${musts.length}`, '近 48 小时：产品雷达 S/A 级大事 · 官方重要发布 · 多来源大事件 · 不按个人偏好排 · 看过即移出'), h('div.fd-top', {}, musts.map(mount))] : []));
      readingBox.replaceChildren(...(readings.length ? [ui.section(`在读 ${readings.length}`, '点开回到上次读到的位置，读到底或点「读完」后移出'), h('div.fd-list', {}, readings.map(mount))] : []));
      waitBox.replaceChildren(...(waits.length ? [ui.section(`深度完成，待看 ${waits.length}`, '读了一部分进「在读」，读完的在列表筛选「深读过」里'), h('div.fd-list', {}, waits.map(mount))] : []));
      topBox.replaceChildren(tops.length ? h('div.fd-top', {}, tops.map(mount)) : ui.empty('还没有内容', '点右上角「刷新」抓取信息源'));
      earlierBox.replaceChildren(...(earlier.length ? [h('details.fd-earlier', {
        open: st.earlierOpen, ontoggle: (e) => { st.earlierOpen = e.target.open; },
      }, [h('summary', {}, [`之前的精选 ${earlier.length}`, h('span', {}, `被换下但还没处理 · 打开、深读、踩或隐藏后移除 · 7 天没处理退回列表`)]), h('div.fd-list', {}, earlier.map(mount))])] : []));
      if (st.q) for (const e of [...musts, ...waits, ...tops, ...earlier]) e.el.classList.toggle('fd-hidden', !matches(e.el));
    }
    // 「全部」、综合排序、不限时间且无筛选时，列表从第 6 条开始，避免与精选重复
    const baseOffset = () => (!st.tab && !st.q && st.days === '0' && st.sort === 'score' && st.read === 'unread' && !fresh?.added ? TOP_N : 0);
    function params(offset, limit = PAGE) {
      const p = new URLSearchParams({ limit, offset, q: st.q, days: st.days, sort: st.sort, read: st.q ? '' : st.read });
      if (st.tab === 'saved') p.set('saved', 'true'); else if (st.tab) p.set('type', st.tab);
      if (fresh?.added && fresh.since) p.set('since', fresh.since);
      return p;
    }
    // HN 精读：按帖子（普通列表 + 评论区提炼）/ 经验库（跨帖累计）
    const libView = () => st.tab === 'hn' && st.hnView === 'lib';
    function renderHnBar() {
      if (st.tab !== 'hn') { hnBar.replaceChildren(); hnBar.style.display = 'none'; return; }
      hnBar.style.display = '';
      const seg = (id, name) => h('button' + (st.hnView === id ? '.on' : ''), { onclick: () => { if (st.hnView === id) return; st.hnView = id; renderHnBar(); loadList(); } }, name);
      hnBar.replaceChildren(h('div.fd-seg', {}, [seg('posts', '按帖子'), seg('lib', '经验库')]),
        h('span', {}, st.hnView === 'lib' ? '已提炼帖子的跨帖累计：技术与产品口碑、被反复推荐的链接、经验卡片；上面的筛选框和时间筛选也作用于这里'
          : '评论 ≥30 的帖子每次刷新按热度提炼前 30 帖；点「评论区」展开'));
    }
    const postLink = (p) => h('a.src', { href: p.hn_url || '#', target: '_blank', rel: 'noopener', title: p.title }, `${p.date ? p.date.slice(5) + ' · ' : ''}${p.title}`);
    const capNote = (n, cap) => (n > cap ? h('div.more', {}, `还有 ${n - cap} 个，用筛选框缩小范围`) : null);
    async function loadLib(seq) {
      const r = await api.get('/api/feed/hn/library?' + new URLSearchParams({ q: st.q, days: st.days }));
      if (seq !== loadSeq) return;
      listOffset = listTotal = 0; renderSentinel();
      if (!r.posts) {
        libBox.replaceChildren(ui.empty(st.q ? `经验库里没有匹配「${st.q}」的内容` : '还没有提炼过的帖子', '切到「按帖子」点「现在提炼」，或刷新 HN 精读'));
        return;
      }
      const sentCt = (g) => h('span.ct', {}, [`${g.posts} 帖 · `, g.pos ? h('span.ok', {}, `好 ${g.pos} `) : null, g.neg ? h('span.err', {}, `差 ${g.neg} `) : null,
        g.mixed ? h('span.warn', {}, `褒贬 ${g.mixed} `) : null, g.neutral ? `提及 ${g.neutral}` : null]);
      const E = 40, L = 30, X = 60;
      const ents = r.entities.slice(0, E).map((g) => h('details', {}, [h('summary', {}, [h('span.nm', {}, g.name), h('span.fd-chip.type', {}, g.kind), sentCt(g)]),
        h('ul', {}, g.notes.map((n) => h('li', {}, [h('span.fd-ent.' + SENT[n.sentiment][1], {}, SENT[n.sentiment][0]), ' ', n.note || '—', ...cids(n.cids), ' ', postLink(n)])))]));
      const links = r.links.slice(0, L).map((g) => h('details', {}, [h('summary', {}, [h('span.fd-chip.type', {}, g.kind),
        h('a.nm', { href: g.url, target: '_blank', rel: 'noopener', onclick: (e) => e.stopPropagation() }, g.title || host(g.url) || g.url),
        h('span.src', {}, host(g.url)), h('span.ct', {}, `${g.posts} 帖 · 提到 ${g.mentions} 次`)]),
        h('ul', {}, g.whys.map((w) => h('li', {}, [w.why || '—', ...cids(w.cids), ' ', postLink(w)])))]));
      const exps = r.experiences.slice(0, X).map((x) => h('div.fd-exp', {}, [h('div.who', {}, x.who), h('div', {}, x.did),
        x.result ? h('div.res', {}, '→ ' + x.result) : null, h('span.src', {}, [postLink(x.post), ...cids(x.cids)])]));
      libBox.replaceChildren(
        h('div.muted', { style: { fontSize: '12.5px' } }, `已提炼 ${r.posts} / ${r.total} 帖${st.q ? ` · 匹配「${st.q}」` : ''}`),
        h('section', {}, [h('h4', {}, ['技术与产品', h('span', {}, `${r.entities.length} 个 · 按被几帖讨论排序，展开看每帖的评价`)]), ...(ents.length ? ents : [h('div.muted', {}, '无')]), capNote(r.entities.length, E)]),
        h('section', {}, [h('h4', {}, ['被推荐的链接', h('span', {}, `${r.links.length} 个 · 博客 / 视频 / 仓库 / 产品…`)]), ...(links.length ? links : [h('div.muted', {}, '无')]), capNote(r.links.length, L)]),
        h('section', {}, [h('h4', {}, ['经验卡片', h('span', {}, `${r.experiences.length} 条 · 评论者亲身做过的事和结果`)]), exps.length ? h('div.fd-exps', {}, exps) : h('div.muted', {}, '无'), capNote(r.experiences.length, X)]));
    }
    const WEB_SRC = { youtube: 'YouTube', x: 'X', web: '网页', hn: 'HN' };
    function renderWebBar() {
      const q = st.q;
      if (!q || st.tab === 'people' || libView()) { webBar.replaceChildren(); webBar.style.display = 'none'; return; }
      webBar.style.display = '';
      const mine = web && web.q.toLowerCase() === q.toLowerCase().split(/\s+/).join(' ') ? web : null;
      const btn = h('button.ghost.sm', { disabled: !!mine?.busy, onclick: () => webSearch(q) }, [ui.icon('search'), h('span', {}, mine?.busy ? '联网搜索中…' : mine ? '再搜一次' : `联网搜「${q}」`)]);
      const note = mine?.busy ? '正在搜 YouTube / X / 网页 / HN，约 15 秒'
        : mine ? `搜到 ${Object.entries(mine.counts).map(([k, n]) => `${WEB_SRC[k] || k} ${n}`).join(' · ')}，新收 ${mine.new} 条，已并入下面列表${mine.errors.length ? `（${mine.errors.map((e) => e.split(':')[0]).join('、')} 报错）` : ''}`
          : '本地没找到想要的？回车或点这里，现搜 YouTube / X / 网页 / HN 并收进来';
      webBar.replaceChildren(btn, h('span', { title: mine?.errors?.join('\n') || '' }, note));
    }
    async function webSearch(q) {
      q = q.trim();
      if (!q || web?.busy) return;
      web = { q: q.split(/\s+/).join(' '), busy: true };
      renderWebBar();
      try {
        web = { ...(await api.post('/api/feed/search_web', { q })), busy: false };
      } catch (e) {
        web = null;
        toast('联网搜索失败：' + e.message);
      }
      renderWebBar();
      if (st.q) loadList();
    }
    async function loadList() {
      const seq = ++loadSeq;
      renderHnBar();
      renderWebBar();
      const people = st.tab === 'people';
      peopleBox.style.display = people ? '' : 'none';
      opts.style.display = kbd.style.display = people ? 'none' : '';
      if (people) {
        listBox.style.display = libBox.style.display = 'none';
        entries = entries.filter((e) => e.kind !== 'list');
        if (sel >= entries.length) sel = -1;
        listBox.replaceChildren();
        listOffset = listTotal = 0; renderSentinel();
        return peopleTab(peopleBox, ctx, ctx.sub?.[0] === 'people' ? ctx.sub.slice(1) : []);
      }
      listBox.style.display = libView() ? 'none' : '';
      libBox.style.display = libView() ? '' : 'none';
      if (libView()) {
        entries = entries.filter((e) => e.kind !== 'list');
        if (sel >= entries.length) sel = -1;
        listBox.replaceChildren();
        return loadLib(seq);
      }
      const off = baseOffset();
      const r = await api.get('/api/feed/items?' + params(off, Math.max(PAGE, (backTo?.count || 0) - off)));
      if (seq !== loadSeq) return;
      const selId = entries[sel]?.kind === 'list' ? entries[sel].x.id : null;
      entries = entries.filter((e) => e.kind !== 'list');
      if (sel >= entries.length) sel = -1;
      listOffset = off + r.items.length; listTotal = r.total;
      const rows = r.items.map((x) => ({ x, kind: 'list' }));
      entries.push(...rows);
      listBox.replaceChildren(...(rows.length ? withDays(rows, '')
        : [ui.empty(st.q ? `没有匹配「${st.q}」的内容` : st.tab === 'saved' ? '还没有收藏' : st.read === 'read' ? '这里还没有读过的内容' : st.days !== '0' ? '这段时间内没有内容' : unreadOnly() ? '这里的都读过了' : '暂无内容', st.q ? '换个词，或切到「问 Agent」' : st.tab === 'saved' ? '按 ☆ 或 s 收藏' : unreadOnly() ? '右上角选「含已读」能再看，或点「刷新」抓新的' : '点右上角「刷新」抓取')]));
      if (selId) { const i = entries.findIndex((e) => e.kind === 'list' && e.x.id === selId); if (i >= 0) select(i, false); else sel = -1; }
      renderSentinel();
    }
    function withDays(rows, prev) {
      const out = [];
      for (const e of rows) {
        if (st.sort === 'day' && !st.q && e.x.day && e.x.day !== prev) out.push(h('div.fd-day', {}, dayName(e.x.day)));
        prev = e.x.day;
        out.push(mount(e));
      }
      return out;
    }
    async function loadMore() {
      if (loading || listOffset >= listTotal || libView()) return;
      loading = true; renderSentinel();
      const seq = loadSeq;
      try {
        const r = await api.get('/api/feed/items?' + params(listOffset));
        if (seq !== loadSeq) return;
        listOffset += r.items.length; listTotal = r.total;
        const prev = entries.filter((e) => e.kind === 'list').at(-1)?.x.day || '';
        const rows = r.items.map((x) => ({ x, kind: 'list' }));
        entries.push(...rows);
        listBox.append(...withDays(rows, prev));
      } finally { loading = false; renderSentinel(); }
    }
    function renderSentinel() {
      const left = listTotal - listOffset;
      sentinel.replaceChildren(left > 0
        ? h('button.ghost', { onclick: loadMore, disabled: loading }, loading ? '加载中…' : `加载更多 · 还有 ${left} 条`)
        : (listTotal > PAGE ? h('span.muted', {}, `已全部加载（${listTotal} 条）`) : ''));
    }
    const io = new IntersectionObserver((es) => {
      if (!el.isConnected) return io.disconnect();
      if (es.some((e) => e.isIntersecting)) loadMore();
    }, { root: document.getElementById('page'), rootMargin: '300px' });
    io.observe(sentinel);

    async function reloadAll() { await Promise.all([loadTop(), loadList()]); }

    const onAgent = () => {
      if (!el.isConnected) return document.removeEventListener('agent-done', onAgent);
      api.get('/api/settings').then((s) => { interests = [...(s.feed?.interests || [])]; renderInterests(); });
      api.get('/api/feed/status').then((s) => { status = s; renderStatus(); });
      reloadAll();
    };
    document.addEventListener('agent-done', onAgent);

    renderStatus();
    renderInterests();
    renderTabs();
    await reloadAll();
    if (backTo) {
      const same = (e) => e.x.id === backTo.id;
      const i = [entries.findIndex((e) => same(e) && e.kind === backTo.kind), entries.findIndex(same)].find((n) => n >= 0) ?? -1;
      select(i >= 0 ? i : Math.min(backTo.index, entries.length - 1), false);
      document.getElementById('page').scrollTop = backTo.top;
      backTo = null;
    }
    if (status.running) doRefresh();
  },
};

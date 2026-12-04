// 实践：知识讲解 + 可运行代码交替的课程（类 Colab）。路由 #practice / #practice/<课程> / #practice/<课程>/<课>。
// 代码在运行环境里执行（阿里云 GPU 用时才开机 / 本机），输出由后端收集、这里轮询；ss 库的可视化在这里原生渲染。
// 每一步包一层批注组件：可以问本机 Claude（带上讲解 + 代码 + 最新输出 / 报错），讨论会保存、同步进知识库。
import { annotate } from './_annotate.js';
import { codeEditor, codeView, enhanceMd, langOf, CODE_CSS } from './_code.js';

const VIZ = 'application/vnd.ssviz+json';
const CELL_ASKS = [
  ['举个例子', '换一个更贴近日常的小例子说明这段代码在做什么，给出可以直接替换进这一格运行的改写版。'],
  ['模拟执行过程', '不真跑，按执行顺序一步步模拟这段代码：每一步调用了什么、关键变量和中间结果是什么、最后会输出什么。还没运行就预测输出；已经运行过就对照真实输出说明哪里一致。'],
  ['逐行解释', '逐行（或按小段）解释这段代码，每段写它对应课程里的哪个概念，容易误解的地方单独点出来。'],
  ['改一改试试', '给 2–3 个值得动手改的点（改哪一行、改成什么、预期会看到什么变化、说明了什么），按「改动 → 预期 → 说明」列出。'],
  ['常见报错', '这段代码最容易在哪些地方出错（环境、参数、网络、权限等），每条写现象和怎么修。'],
];
const STEP_ASKS = [
  ['讲透这一步', '用通俗的话把这一步讲透：它要解决什么问题、核心机制是什么、和上一步是什么关系。'],
  ['举个例子', '给这一步的概念举 2 个具体例子：一个生活化类比，一个真实工程里的场景。'],
  ['模拟执行过程', '把这一步的代码按时间顺序模拟一遍执行过程（不真跑）：画出调用链和每一步的数据，预测输出。'],
  ['出道小测', '针对这一步出 3 道小测（选择或简答），先只给题目，我答完再给答案和解析。'],
];
const RT_NAME = { cloud: 'Google Colab Pro', colab: 'Google Colab Pro', local: '本机 Mac' };
const GPU_COURSES = new Set(['minimind', 'multimodal', 'verl-rl', 'llm-eval']);
const ST_NAME = { stopped: '未开机', starting: '开机中', ready: '已就绪', stopping: '释放中', failed: '出错' };

const CSS = `
.pr-wrap { display: grid; grid-template-columns: 210px minmax(0, 1fr); gap: 18px; align-items: start; }
.pr-wrap.pr-toc-col { grid-template-columns: 36px minmax(0, 1fr); gap: 12px; }
.pr-toc { position: sticky; top: 12px; max-height: calc(100vh - 48px); display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); overflow: hidden; }
.pr-toc .hd { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 12px; color: var(--muted); padding: 8px 8px 8px 12px; border-bottom: 1px solid var(--line); flex: none; }
.pr-toc .hd-t { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.pr-toc-btn { flex: none; border: 0; background: transparent; color: var(--muted); cursor: pointer; padding: 2px 6px; border-radius: 6px; font-size: 14px; line-height: 1.2; }
.pr-toc-btn:hover { background: var(--bg-2); color: var(--text); }
.pr-toc-list { overflow-y: auto; flex: 1; min-height: 0; padding: 6px 0; overscroll-behavior: contain; scrollbar-width: thin; }
.pr-toc a { display: block; padding: 6px 12px; font-size: 13.5px; color: var(--text); text-decoration: none; border-left: 3px solid transparent; }
.pr-toc a.on { background: var(--accent-soft); border-left-color: var(--accent); color: var(--accent); }
.pr-toc a.done::before { content: '✓ '; color: var(--ok); }
.pr-toc a.pr-toc-sum { font-weight: 600; border-bottom: 1px solid var(--line); margin-bottom: 4px; padding-bottom: 8px; }
.pr-sum .pr-sum-hd { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
.pr-sum .pr-sum-hd h2 { margin: 0; font-size: 18px; }
.pr-sum .md { font-size: 14.5px; line-height: 1.75; }
.pr-sum .md table { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: 13.5px; }
.pr-sum .md th, .pr-sum .md td { border-bottom: 1px solid var(--line); padding: 6px 8px; text-align: left; vertical-align: top; }
.pr-sum .md th { color: var(--muted); font-weight: 600; }
.pr-wrap.pr-toc-col .pr-toc .hd { justify-content: center; padding: 6px 0; border-bottom: 0; }
.pr-wrap.pr-toc-col .pr-toc .hd-t, .pr-wrap.pr-toc-col .pr-toc-list { display: none; }
.pr-rts { position: sticky; top: 0; z-index: 5; margin: 0 0 14px; display: grid; gap: 6px; }
.pr-rt { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel);
  padding: 7px 12px; font-size: 13px; }
.pr-rt .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--muted); }
.pr-rt .dot.ready { background: var(--ok); } .pr-rt .dot.starting, .pr-rt .dot.stopping { background: var(--warn); animation: prb 1s infinite alternate; }
.pr-rt .dot.failed { background: var(--err); }
@keyframes prb { to { opacity: .3; } }
.pr-rt .log { flex-basis: 100%; font: 12px/1.5 var(--mono); color: var(--muted); white-space: pre-wrap; max-height: 9em; overflow: auto; margin: 4px 0 0; }
.pr-know { display: flex; gap: 6px; flex-wrap: wrap; margin: 6px 0 4px; align-items: center; }
.pr-know button { border: 1px solid var(--line-2); background: var(--panel); border-radius: 999px; padding: 1px 10px; font-size: 12.5px; color: var(--text); }
.pr-know button.on { border-color: var(--accent); color: var(--accent); }
.pr-kpop { border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); padding: 8px 12px; margin: 6px 0; font-size: 13.5px; }
.pr-kpop a { display: block; padding: 2px 0; }
.pr-step { border-top: 1px solid var(--line); padding: 14px 0 6px; }
.pr-step > h3 { margin: 0 0 6px; font-size: 17px; }
.pr-step .md { font-size: 15px; line-height: 1.75; }
.pr-cell { border: 1px solid var(--line); border-radius: 10px; margin: 10px 0; overflow: hidden; background: var(--panel); }
.pr-cell .bar { display: flex; gap: 8px; align-items: center; padding: 4px 8px; font-size: 12px; color: var(--muted); border-bottom: 1px solid var(--line); flex-wrap: wrap; }
.pr-cell .bar button { padding: 1px 10px; font-size: 12px; }
.pr-cell .bar .st.run { color: var(--warn); } .pr-cell .bar .st.ok { color: var(--ok); } .pr-cell .bar .st.err { color: var(--err); }
.pr-cell .cv { border-radius: 0; max-height: 640px; overflow-y: auto; }
.pr-cell .bar .hint { font-size: 11.5px; }
.pr-quick { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; padding: 5px 8px; border-top: 1px solid var(--line); font-size: 12px; color: var(--muted); }
.pr-quick button, .pr-stepq button { border: 1px solid var(--line-2); background: var(--panel); border-radius: 999px; padding: 1px 10px; font-size: 12px; color: var(--text); }
.pr-quick button:hover, .pr-stepq button:hover { border-color: var(--accent); color: var(--accent); }
.pr-stepq { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; align-items: center; font-size: 12px; color: var(--muted); }
.vz-code .cv { max-height: 520px; overflow-y: auto; }
.pr-lab { border: 1px dashed var(--line-2); border-radius: 10px; padding: 8px 10px; margin: 12px 0 8px; background: var(--bg-2); }
.pr-lab-hd { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; font-size: 13px; }
.pr-lab-hd .muted { font-size: 12px; }
.pr-askbox { display: grid; gap: 6px; margin: 12px 0 6px; border: 1px solid var(--accent-ring, var(--line)); border-radius: 10px; padding: 8px 10px; background: var(--panel); }
.pr-askbox textarea { width: 100%; box-sizing: border-box; font-size: 14px; border: 0; resize: vertical; background: transparent; }
.pr-askbox .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.pr-lab-title { border: 0; border-bottom: 1px dashed var(--line-2); background: transparent; font-size: 12.5px; padding: 0 2px; min-width: 0; width: 14em; color: var(--text); }
.pr-labfix { display: flex; gap: 6px; padding: 5px 8px; border-top: 1px solid var(--line); }
.pr-labfix input { flex: 1; min-width: 0; font-size: 12.5px; }
.an-code-act { margin: 2px 0 8px; border: 1px solid var(--accent) !important; color: var(--accent) !important; background: var(--panel) !important; }
.an-code-act::before { content: '▶ '; }
.pr-out { padding: 6px 12px 10px; font-size: 13px; }
.pr-out:empty { display: none; }
.pr-out pre { margin: 6px 0; white-space: pre-wrap; word-break: break-word; font: 12.5px/1.5 var(--mono); max-height: 360px; overflow: auto; }
.pr-out pre.err { color: var(--err); background: var(--err-soft); padding: 6px 8px; border-radius: 6px; }
.pr-out pre.stderr { color: var(--muted); }
.pr-out img { max-width: 100%; }
.pr-ask { border-left: 3px solid var(--accent); background: var(--accent-soft); border-radius: 0 8px 8px 0; padding: 8px 12px; margin: 10px 0; font-size: 14.5px; display: flex; gap: 10px; align-items: flex-start; flex-wrap: wrap; }
.pr-ask > b { color: var(--accent); }
.pr-ask > .pr-ask-body { flex: 1; min-width: 200px; }
.pr-ask > .pr-ask-body .md { font-size: inherit; line-height: 1.65; }
.pr-ask > .pr-ask-body .md > :first-child { margin-top: 0; }
.pr-ask > .pr-ask-body .md > :last-child { margin-bottom: 0; }
.vz { margin: 8px 0; } .vz > .t { font-weight: 600; font-size: 13px; margin: 0 0 4px; }
.vz-kv { display: grid; grid-template-columns: max-content 1fr; gap: 2px 14px; font-size: 13.5px; } .vz-kv dt { color: var(--muted); } .vz-kv dd { margin: 0; font-variant-numeric: tabular-nums; }
.vz-tb { overflow-x: auto; } .vz-tb table { border-collapse: collapse; font-size: 12.5px; min-width: 100%; }
.vz-tb td, .vz-tb th { border-bottom: 1px solid var(--line); padding: 3px 8px; text-align: left; vertical-align: top; } .vz-tb th { color: var(--muted); font-weight: 600; white-space: nowrap; }
.vz-bars div.r { display: grid; grid-template-columns: minmax(70px, 30%) 1fr auto; gap: 8px; align-items: center; font-size: 12.5px; margin: 2px 0; }
.vz-bars i { display: block; height: 12px; background: var(--accent); border-radius: 3px; min-width: 2px; }
.vz-stack { display: flex; height: 22px; border-radius: 5px; overflow: hidden; } .vz-stack i { display: block; height: 100%; }
.vz-leg { display: flex; gap: 12px; flex-wrap: wrap; font-size: 12px; margin-top: 4px; } .vz-leg span::before { content: ''; display: inline-block; width: 9px; height: 9px; border-radius: 2px; background: var(--c); margin-right: 4px; }
.vz-tok span { display: inline-block; border-radius: 3px; padding: 1px 3px; margin: 1px; font: 13px/1.5 var(--mono); color: #222; white-space: pre; }
.vz-cmp { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; } .vz-cmp > div { border: 1px solid var(--line); border-radius: 8px; padding: 6px 10px; }
.vz-cmp b { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; } .vz-cmp pre { margin: 0; white-space: pre-wrap; font: 12.5px/1.55 var(--mono); }
.vz-img { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 10px; align-items: start; }
.vz-img.one { grid-template-columns: 1fr; }
.vz-img figure { margin: 0; min-width: 0; } .vz-img .fr { position: relative; line-height: 0; }
.vz-img .fr img { display: block; width: 100%; height: auto; border-radius: 4px; background: var(--bg-2); }
.vz-img .bx, .vz-img .bx > div, .vz-img .bx svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.vz-img .bx span { position: absolute; transform: translateY(-100%); color: #fff; font: 600 11px/1.4 var(--mono); padding: 0 4px; border-radius: 3px 3px 0 0; white-space: nowrap; max-width: 60%; overflow: hidden; text-overflow: ellipsis; }
.vz-img .bx span.in { transform: none; border-radius: 0 0 3px 0; }
.vz-img figcaption, .vz-imgb > .cap { font-size: 12.5px; color: var(--muted); margin-top: 4px; line-height: 1.45; }
.vz-heat { display: grid; gap: 1px; font-size: 10px; overflow-x: auto; } .vz-heat i { display: block; min-width: 14px; height: 14px; }
.vz-line svg { width: 100%; height: auto; max-height: 260px; } .vz-line svg text { fill: var(--muted); font-size: 10px; }
.vz-sweep svg { width: 100%; height: auto; max-height: 260px; } .vz-sweep svg text { fill: var(--muted); font-size: 10px; }
.vz-sweep-ctl { display: flex; align-items: center; gap: 10px; margin: 2px 0 4px; flex-wrap: wrap; } .vz-sweep-ctl b { font: 600 13px var(--mono); min-width: 7.5em; }
.vz-sweep-ctl input { flex: 1; min-width: 140px; max-width: 360px; accent-color: var(--accent); }
.vz-sweep-stops { display: flex; flex-wrap: wrap; gap: 4px; }
.vz-sweep-stops button { border: 1px solid var(--line-2); background: var(--panel); border-radius: 999px; padding: 1px 8px; font: 12px var(--mono); color: var(--muted); cursor: pointer; }
.vz-sweep-stops button:hover { border-color: var(--accent); color: var(--accent); }
.vz-sweep-stops button.on { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.vz-legend { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; } .vz-sweep .muted { font-size: 12.5px; margin-top: 2px; }
.vz-line pre { font: 11.5px/1.45 var(--mono); color: var(--muted); max-height: 18em; overflow: auto; margin: 6px 0 0; white-space: pre-wrap; background: var(--bg-2); padding: 6px 8px; border-radius: 6px; }
.vz-prog { display: flex; align-items: center; gap: 10px; margin: 4px 0 6px; font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
.vz-prog-bar { flex: 1; height: 8px; background: var(--bg-2); border-radius: 999px; overflow: hidden; }
.vz-prog-bar > i { display: block; height: 100%; background: var(--accent); transition: width .3s; }
.vz-trace > div { border-left: 3px solid var(--line-2); padding: 3px 10px; margin: 4px 0; font-size: 13px; white-space: pre-wrap; word-break: break-word; }
.vz-trace .user { border-color: var(--muted); } .vz-trace .thought { border-color: var(--warn); } .vz-trace .tool { border-color: var(--accent); font-family: var(--mono); font-size: 12px; }
.vz-trace .assistant { border-color: var(--ok); font-weight: 600; } .vz-trace small { color: var(--muted); margin-right: 6px; font-weight: 400; }
.vz-note { border-radius: 6px; padding: 6px 10px; background: var(--bg-2); font-size: 12.5px; white-space: pre-wrap; font-family: var(--mono); max-height: 16em; overflow: auto; } .vz-note.warn { background: var(--warn-soft); }
.pr-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
.pr-card { border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); padding: 12px 14px; cursor: pointer; }
.pr-card:hover { border-color: var(--accent); } .pr-card h3 { margin: 0 0 4px; font-size: 16px; }
.pr-card .meta { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; font-size: 12.5px; color: var(--muted); margin-top: 8px; }
.pr-modal { position: fixed; inset: 0; background: rgba(0,0,0,.35); display: flex; align-items: center; justify-content: center; z-index: 50; padding: 16px; }
.pr-modal > div { background: var(--panel); border-radius: 12px; padding: 18px 20px; max-width: 460px; width: 100%; box-shadow: var(--shadow); }
.pr-modal dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; font-size: 14px; } .pr-modal dt { color: var(--muted); } .pr-modal dd { margin: 0; }
.pr-nav { display: flex; justify-content: space-between; gap: 10px; margin: 20px 0 40px; }
@media (max-width: 760px) {
  .pr-wrap, .pr-wrap.pr-toc-col { grid-template-columns: 1fr; }
  .pr-toc { position: static; max-height: none; display: block; } .pr-toc .hd { display: none; }
  .pr-toc-list { display: flex !important; overflow-x: auto; overflow-y: hidden; padding: 0; }
  .pr-toc a { white-space: nowrap; border-left: 0; border-bottom: 3px solid transparent; } .pr-toc a.on { border-bottom-color: var(--accent); }
  .vz-cmp { grid-template-columns: 1fr; }
}
`;

const enc = encodeURIComponent;
const ansi = (s) => String(s).replace(/\x1b\[[0-9;]*m/g, '');
const PALETTE = ['#b8432f', '#2f7a4a', '#c9a96e', '#4a6fa5', '#8a5aa8', '#3a9a9a', '#a5664a', '#777'];

export default {
  async render(el, ctx) {
    const { h } = ctx;
    el.append(h('style', {}, CSS + CODE_CSS));
    const [cid, lid] = ctx.sub || [];
    if (cid && lid === 'summary') return summaryPage(el, ctx, cid);
    if (cid && lid) return lessonPage(el, ctx, cid, lid);
    if (cid) return coursePage(el, ctx, cid);
    return homePage(el, ctx);
  },
};

// ---------- 可视化 ----------

function viz(ctx, d) {
  const { h } = ctx;
  const title = d.title ? h('div.t', {}, d.title) : null;
  const box = (cls, kids) => h('div.vz.' + cls, {}, [title, ...kids]);
  switch (d.kind) {
    case 'kv':
      return box('vz-kvb', [h('dl.vz-kv', {}, d.items.flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]))]);
    case 'table':
      return box('vz-tb', [h('table', {}, [h('tr', {}, d.cols.map((c) => h('th', {}, c))), ...d.rows.map((r) => h('tr', {}, r.map((x) => h('td', {}, x))))])]);
    case 'bars': {
      const mx = Math.max(1e-9, ...d.items.map((x) => Math.abs(x[1])));
      if (d.stacked) {
        const sum = d.items.reduce((a, x) => a + x[1], 0) || 1;
        return box('vz-bars', [h('div.vz-stack', {}, d.items.map((x, i) => h('i', { title: `${x[0]} ${x[1]}${d.unit}`, style: { width: `${(x[1] / sum) * 100}%`, background: PALETTE[i % 8] } }))),
          h('div.vz-leg', {}, d.items.map((x, i) => h('span', { style: { '--c': PALETTE[i % 8] } }, `${x[0]} ${x[1]}${d.unit}（${Math.round((x[1] / sum) * 100)}%）`)))]);
      }
      return box('vz-bars', d.items.map((x) => h('div.r', {}, [h('span', {}, x[0]), h('i', { style: { width: `${(Math.abs(x[1]) / mx) * 100}%` } }), h('span', {}, `${x[1]}${d.unit}`)])));
    }
    case 'tokens':
      return box('vz-tok', [h('div', {}, d.items.map(([t, id, on], i) => h('span', { title: `#${i} · id ${id}`, style: { background: on === false ? 'var(--bg-2)' : `hsl(${(i * 67) % 360} 70% 84%)`, color: on === false ? 'var(--muted)' : '' } }, t.replace(/\n/g, '↵'))))]);
    case 'compare':
      return box('vz-cmp-b', [h('div.vz-cmp', {}, [d.a, d.b].map(([t, x]) => h('div', {}, [h('b', {}, t), h('pre', {}, x)])))]);
    case 'heat': {
      const flat = d.values.flat(), mx = Math.max(...flat), mn = Math.min(...flat);
      return box('vz-heatb', [h('div.vz-heat', { style: { gridTemplateColumns: `max-content repeat(${d.cols.length}, minmax(14px, 1fr))` } }, [
        h('span'), ...d.cols.map((c) => h('span', { style: { writingMode: 'vertical-rl' } }, c)),
        ...d.values.flatMap((r, i) => [h('span', {}, d.rows[i]), ...r.map((v) => h('i', { title: v, style: { background: `rgba(184,67,47,${mx > mn ? (v - mn) / (mx - mn) : 0})` } }))])])]);
    }
    case 'image':
      return box('vz-imgb', [h('div.vz-img' + (d.items.length === 1 ? '.one' : ''), {}, d.items.map((it) => h('figure', {}, [
        h('div.fr', { style: { maxWidth: `${it.w}px` } }, [h('img', { src: it.src, alt: it.caption || d.title || '图片', width: it.w, height: it.h }), it.boxes?.length ? boxSvg(ctx, it) : null]),
        it.caption ? h('figcaption', {}, it.caption) : null]))), d.caption ? h('div.cap', {}, d.caption) : null]);
    case 'line': {
      const fmtDur = (s) => (s >= 3600 ? `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m` : s >= 60 ? `${Math.floor(s / 60)}m${s % 60}s` : `${s}s`);
      const pr = d.progress ? h('div.vz-prog', {}, [
        h('div.vz-prog-bar', {}, h('i', { style: { width: `${d.progress.pct}%` } })),
        h('span', {}, `${d.progress.step}/${d.progress.total} (${d.progress.pct}%) · 已用 ${fmtDur(d.progress.elapsed)}${d.progress.eta ? ` · 预计剩 ${fmtDur(d.progress.eta)}` : ''}`),
      ]) : null;
      const pre = d.tail?.length ? h('pre', {}, d.tail.map(ansi).join('\n')) : null;
      if (pre) requestAnimationFrame(() => { pre.scrollTop = pre.scrollHeight; });
      return box('vz-line', [pr, lineSvg(ctx, d), d.samples?.length ? h('div.vz-trace', {}, d.samples.map(([s, t]) => h('div.assistant', {}, [h('small', {}, `step ${s}`), t]))) : null, pre]);
    }
    case 'sweep': {
      // 参数的每个取值都在内核里先算好，拖滑块只是换一组曲线；坐标范围全程固定，才看得出曲线怎么变
      // 用 step="any" 让拖动立即跟手（避免离散档位少、滑轨宽时拖几十像素完全不动），松手再吸附到整数档位
      const num = (v) => (typeof v === 'number' ? String(+v.toPrecision(4)) : String(v));
      const max = Math.max(0, d.values.length - 1);
      const val = h('b'), chart = h('div'), legend = h('div.vz-legend'), note = h('div.muted');
      const slider = h('input', { type: 'range', min: 0, max, step: 'any', value: d.start ?? 0, 'aria-label': d.param });
      const stopBtns = d.values.length <= 12 ? d.values.map((v, k) => h('button', { type: 'button', onclick: () => setIdx(k) }, num(v))) : [];
      let cur = -1;
      const draw = (i) => {
        if (i === cur) return;
        cur = i;
        const f = d.frames[i];
        val.textContent = `${d.param} = ${num(d.values[i])}`;
        chart.replaceChildren(lineSvg(ctx, { x: d.x, y: d.y, series: f, range: d.range }));
        legend.replaceChildren(...(f.length > 1 ? f.map(([n], k) => h('span', { style: { color: PALETTE[k % 8] } }, '● ' + n)) : []));
        note.textContent = d.notes?.[i] || '';
        stopBtns.forEach((b, k) => b.classList.toggle('on', k === i));
      };
      const snap = () => Math.max(0, Math.min(max, Math.round(+slider.value)));
      const setIdx = (i) => { const k = Math.max(0, Math.min(max, i)); slider.value = k; draw(k); };
      slider.oninput = () => draw(snap());
      slider.onchange = () => { slider.value = snap(); draw(snap()); };
      slider.onkeydown = (e) => {
        const delta = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key];
        if (delta) { e.preventDefault(); setIdx(snap() + delta); }
        else if (e.key === 'Home') { e.preventDefault(); setIdx(0); }
        else if (e.key === 'End') { e.preventDefault(); setIdx(max); }
      };
      draw(snap());
      return box('vz-sweep', [h('div.vz-sweep-ctl', {}, [val, slider, stopBtns.length ? h('div.vz-sweep-stops', {}, stopBtns) : null]), chart, legend, note]);
    }
    case 'trace':
      return box('vz-trace', d.steps.map((s) => h('div.' + (s.role || 'user'), {}, [h('small', {}, { user: '任务', thought: '决定调用', tool: '工具返回', assistant: '最终答案' }[s.role] || s.role),
        s.name ? h('small', {}, s.name) : null, s.text])));
    case 'code':
      return box('vz-code', [codeView(d.code, { lang: d.lang || langOf(d.title || ''), start: d.start || 1, mark: d.mark || [] })]);
    case 'note':
      return h('div.vz.vz-note' + (d.level === 'warn' ? '.warn' : ''), {}, d.text);
    default:
      return h('pre', {}, JSON.stringify(d).slice(0, 2000));
  }
}

function boxSvg(ctx, it) {
  // 框画在与图片像素同尺寸的 viewBox 上，随图片缩放；标签用百分比定位的 HTML，字号不随缩放变小
  const pct = (v, n) => `${(v / n) * 100}%`;
  const rects = it.boxes.map(([x1, y1, x2, y2], i) => `<rect x="${x1}" y="${y1}" width="${Math.max(0, x2 - x1)}" height="${Math.max(0, y2 - y1)}" fill="none" stroke="${PALETTE[i % 8]}" stroke-width="2.5" vector-effect="non-scaling-stroke"/>`).join('');
  return ctx.h('div.bx', {}, [ctx.h('div', { html: `<svg viewBox="0 0 ${it.w} ${it.h}" preserveAspectRatio="none" aria-hidden="true">${rects}</svg>` }),
    ...it.boxes.map(([x1, y1, , , label], i) => (label ? ctx.h('span' + (y1 < it.h * 0.06 ? '.in' : ''), { style: { left: pct(x1, it.w), top: pct(y1, it.h), background: PALETTE[i % 8] } }, label) : null))]);
}

function lineSvg(ctx, d) {
  const W = 600, H = 220, L = 44, B = 22;
  const pts = d.series.flatMap((s) => s[1]);
  if (!pts.length) return ctx.h('div.muted', {}, '等第一批日志…');
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const [x0, x1, y0, y1] = d.range ? [d.range[0], Math.max(d.range[1], d.range[0] + 1e-9), d.range[2], Math.max(d.range[3], d.range[2] + 1e-6)]
    : [Math.min(...xs), Math.max(...xs, Math.min(...xs) + 1), Math.min(...ys), Math.max(...ys, Math.min(...ys) + 1e-6)];
  const X = (x) => L + ((x - x0) / (x1 - x0)) * (W - L - 8), Y = (y) => 8 + (1 - (y - y0) / (y1 - y0)) * (H - B - 8);
  const ticks = [y0, (y0 + y1) / 2, y1];
  const svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${d.y} 曲线">
${ticks.map((t) => `<line x1="${L}" x2="${W}" y1="${Y(t)}" y2="${Y(t)}" stroke="currentColor" opacity=".12"/><text x="${L - 4}" y="${Y(t) + 3}" text-anchor="end">${t.toFixed(2)}</text>`).join('')}
<text x="${L}" y="${H - 4}">${d.x} ${x0}</text><text x="${W - 8}" y="${H - 4}" text-anchor="end">${x1}</text>
${d.series.map((s, i) => `<polyline fill="none" stroke="${PALETTE[i % 8]}" stroke-width="2" points="${s[1].map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' ')}"/>`).join('')}
<text x="${W - 8}" y="14" text-anchor="end">${d.y} ${ys[ys.length - 1].toFixed(3)}</text></svg>`;
  return ctx.h('div', { html: svg });
}

function renderOutputs(ctx, box, outputs) {
  const { h } = ctx;
  box.replaceChildren(...outputs.map((o) => {
    if (o.type === 'stream') return h('pre' + (o.name === 'stderr' ? '.stderr' : ''), {}, ansi(o.text));
    if (o.type === 'error') return h('pre.err', {}, [`${o.ename}: ${o.evalue}\n`, ansi((o.traceback || []).slice(-6).join('\n'))]);
    const d = o.data || {};
    if (d[VIZ]) return viz(ctx, d[VIZ]);
    if (d['image/png']) return h('img', { src: 'data:image/png;base64,' + d['image/png'], alt: '输出图' });
    if (d['image/svg+xml']) return h('div', { html: d['image/svg+xml'] });
    if (d['text/html']) return h('iframe', { sandbox: '', srcdoc: d['text/html'], style: { width: '100%', border: 0, minHeight: '120px' } });
    return h('pre', {}, d['text/plain'] || '');
  }));
}

const outText = (outputs) => outputs.map((o) => (o.type === 'stream' ? o.text : o.type === 'error' ? `${o.ename}: ${o.evalue}\n${ansi((o.traceback || []).slice(-4).join('\n'))}`
  : o.data?.[VIZ] ? JSON.stringify(o.data[VIZ]).slice(0, 1500) : o.data?.['text/plain'] || '')).join('\n').slice(-6000);

// ---------- 运行环境条 ----------

function runtimeBar(ctx, kind, cid) {
  const { h, api, toast } = ctx;
  const bar = h('div.pr-rt');
  let v = null, timer = null, showLog = false, waiters = [], starting = null, first = null;
  let colabGpu = cid === 'verl-rl' ? 'A100' : 'L4';
  const fmtMin = (s) => `${Math.max(0, Math.round((Date.now() / 1000 - s) / 60))} 分钟`;
  const paint = () => {
    const st = v?.status || 'stopped';
    const parts = [h('span.dot.' + st), h('b', {}, RT_NAME[kind]), h('span', {}, ST_NAME[st] || st)];
    if (kind === 'cloud' && v?.started_at && ['starting', 'ready'].includes(st)) parts.push(h('span.muted', {}, `已开 ${fmtMin(v.started_at)} · 约 ${v.cost} 元 · ${v.price} 元/小时`));
    if (kind === 'cloud' && st === 'ready') parts.push(h('span.muted', {}, `空闲 ${v.idle_min} 分钟或满 ${v.cap} 元自动释放`));
    if (kind === 'colab' && ['starting', 'ready'].includes(st)) parts.push(h('span.muted', {}, `${v?.gpu || colabGpu} GPU${v?.started_at ? ` · 已开 ${fmtMin(v.started_at)}` : ''} · 空闲 ${v?.idle_min || 30} 分钟自动释放`));
    if (st === 'starting' || st === 'failed') parts.push(h('span.muted', {}, (v?.error || (v?.log || '').trim().split('\n').pop() || '').slice(0, 120)));
    parts.push(h('span.grow'));
    if (kind === 'colab' && ['stopped', 'failed'].includes(st)) {
      const sel = h('select', { style: { fontSize: '12px', padding: '1px 6px' }, onchange: (e) => { colabGpu = e.target.value; } },
        [['L4', 'L4 (24GB)'], ['A100', 'A100 (40GB)'], ['T4', 'T4 (16GB)']].map(([val, lab]) => h('option', { value: val, selected: val === colabGpu }, lab)));
      parts.push(sel);
    }
    if (v?.log) parts.push(h('button.sm.ghost', { onclick: () => { showLog = !showLog; paint(); } }, showLog ? '收起日志' : '日志'));
    if (st === 'ready' && cid) parts.push(h('button.sm.ghost', { title: '清空这门课的变量，从头再跑', onclick: async () => { await api.post('/api/practice/restart', { course: cid, kind }); toast('内核已重启，变量已清空'); } }, '重启内核'));
    if (['stopped', 'failed'].includes(st)) parts.push(h('button.sm.primary', { onclick: () => start() }, kind === 'local' ? '启动' : '开机'));
    if (['ready', 'starting'].includes(st)) parts.push(h('button.sm.ghost', { onclick: async () => { if (kind !== 'local' && !confirm(`释放 ${RT_NAME[kind]}？训出的权重会先自动拉回本机。`)) return; v = await api.post('/api/practice/runtime/stop', { kind }); paint(); poll(); } }, kind === 'local' ? '停止' : '释放'));
    if (showLog && v?.log) parts.push(h('pre.log', {}, v.log));
    bar.replaceChildren(...parts);
  };
  const poll = async () => {
    clearTimeout(timer);
    if (!bar.isConnected && v) return;
    try { v = (await api.get('/api/practice/runtime'))[kind]; } catch { /* 下次再试 */ }
    paint();
    if (v?.status === 'ready') { const w = waiters; waiters = []; w.forEach((f) => f()); }
    if (['failed', 'stopped'].includes(v?.status)) { const w = waiters; waiters = []; w.forEach((f) => f(new Error(v.error || '运行环境没开起来（已停止）'))); }
    timer = setTimeout(poll, ['starting', 'stopping'].includes(v?.status) ? 2500 : 20000);
  };
  const quoteBox = (q) => new Promise((resolve) => {
    const close = (ok) => { m.remove(); resolve(ok); };
    const m = h('div.pr-modal', { onclick: (e) => { if (e.target === m) close(false); } }, h('div', {}, [
      h('h3', { style: { marginTop: 0 } }, '开一台阿里云 GPU？'),
      h('dl', {}, [['机器', `${q.instance_type}（NVIDIA A10 24GB）抢占式`], ['可用区', q.zone], ['价格', `约 ${q.price} 元/小时（含云盘）`],
        ['准备时间', '首次约 5–8 分钟（开机 + 装 PyTorch）'], ['自动释放', `空闲 ${q.idle_min} 分钟，或满 ${q.cap} 元（约 ${q.hours} 小时）`],
        ['释放前', '训练出的权重自动拉回本机']].flatMap(([k, x]) => [h('dt', {}, k), h('dd', {}, x)])),
      h('p.muted', { style: { fontSize: '12.5px' } }, '抢占式价格随供需浮动，极少数情况会被回收；按实际使用时长计费。'),
      h('div.row', { style: { justifyContent: 'flex-end', gap: '8px' } }, [h('button.ghost', { onclick: () => close(false) }, '取消'), h('button.primary', { onclick: () => close(true) }, '开机')]),
    ]));
    document.body.append(m);
  });
  function start() {
    starting ||= doStart().finally(() => { starting = null; });
    return starting;
  }
  async function doStart() {
    try {
      if (kind === 'cloud') {
        const r = await api.post('/api/practice/runtime/start', { kind });
        if (r.quote && !(await quoteBox(r.quote))) return false;
        v = await api.post('/api/practice/runtime/start', { kind, confirm: true });
      } else if (kind === 'colab') {
        v = await api.post('/api/practice/runtime/start', { kind, gpu: colabGpu });
      } else v = await api.post('/api/practice/runtime/start', { kind });
      paint();
      poll();
      return true;
    } catch (e) { toast(e.message, true); return false; }
  }
  const ready = async () => {
    await first;
    if (v?.status === 'ready') return;
    if (v?.status === 'stopping') throw new Error(`${RT_NAME[kind]}正在释放，等它停下后再运行`);
    if (v?.status !== 'starting' && !(await start())) throw new Error('没开运行环境');
    if (v?.status === 'ready') return;
    await new Promise((res, rej) => waiters.push((err) => (err ? rej(err) : res())));
  };
  first = poll();
  return { el: bar, ready, state: () => v };
}

// ---------- 课程首页 ----------

const ts = (at) => (at ? at.slice(0, 16).replace('T', ' ') : '');
function courseStatus(h, completedAt, doneN) {
  if (completedAt) return h('span.tag.ok', { title: '已有总复习，整门课算完成' }, `✓ 已完成 · ${ts(completedAt)}`);
  return doneN ? h('span.tag.warn', {}, '学习中') : h('span.tag.gray', {}, '未开始');
}

async function homePage(el, ctx) {
  const { h, api, ui, toast } = ctx;
  const d = await api.get('/api/practice/courses');
  const card = (c) => h('div.pr-card', { onclick: () => { location.hash = `#practice/${c.id}`; } }, [
    h('h3', {}, c.title), h('div.muted', {}, c.summary),
    h('div.meta', {}, [courseStatus(h, c.completed_at, c.done), h('span.tag', {}, c.topic || '实践'), h('span.tag.line', {}, RT_NAME[c.runtime] || c.runtime), h('span', {}, `${c.done}/${c.lessons} 课`),
      c.minutes ? h('span', {}, `约 ${c.minutes} 分钟`) : null, c.mine ? h('span.tag.gray', {}, '生成的') : null]),
    c.done ? ui.progress((c.done / c.lessons) * 100) : null,
  ]);
  const topic = h('input', { placeholder: '想实践的主题，比如：RAG 检索增强、LoRA 微调、多 Agent 协作' });
  const repo = h('input', { placeholder: '围绕的 GitHub 仓库（可选）' });
  const rt = h('select', {}, [h('option', { value: 'local' }, '本机运行（不需要 GPU）'), h('option', { value: 'cloud' }, 'Google Colab Pro（GPU 训练类）')]);
  el.append(
    ui.pageHead('实践', '讲解和代码交替，在页面里逐格运行、当场看到结果；每一步都能问 Claude。'),
    h('div.pr-cards', {}, d.courses.map(card)),
    ui.section('生成一门新实践课', 'Claude 按主题读资料、写讲解和可运行代码，写完出现在上面'),
    h('div.card', {}, [h('div.row', { style: { gap: '8px', flexWrap: 'wrap' } }, [topic, repo, rt,
      h('button.primary', { onclick: async () => {
        if (!topic.value.trim()) return toast('先写主题', true);
        try { await api.post('/api/practice/generate', { topic: topic.value.trim(), repo: repo.value.trim(), runtime: rt.value }); toast('已开始生成，约 10–20 分钟，完成后刷新这里'); topic.value = ''; repo.value = ''; } catch (e) { toast(e.message, true); }
      } }, '生成')])]),
  );
}

// ---------- 课程总结与左侧目录共用 ----------

function buildToc(ctx, c, cid, activeId) {
  const { h } = ctx;
  let tocCol = localStorage.getItem('practice.toc.collapsed') === '1';
  const tocBtn = h('button.pr-toc-btn', { type: 'button' });
  const sumLink = c.summary_doc
    ? h('a.pr-toc-sum' + (activeId === 'summary' ? '.on' : ''), { href: `#practice/${cid}/summary` }, '★ 课程总结与复盘')
    : null;
  const tocList = h('div.pr-toc-list', {}, [
    sumLink,
    ...c.lessons.map((x) => h('a' + (x.id === activeId ? '.on' : '') + (c.done[x.id] ? '.done' : ''), { href: `#practice/${cid}/${x.id}`, title: c.done[x.id] ? `完成于 ${ts(c.done[x.id])}` : '' }, x.title)),
  ]);
  const toc = h('nav.pr-toc', { 'aria-label': '课程目录' }, [
    h('div.hd', {}, [h('span.hd-t', { title: c.title }, c.title), tocBtn]),
    tocList,
  ]);
  const main = h('div');
  const wrapEl = h('div.pr-wrap', {}, [toc, main]);
  const syncToc = () => {
    wrapEl.classList.toggle('pr-toc-col', tocCol);
    tocBtn.textContent = tocCol ? '»' : '«';
    tocBtn.title = tocCol ? '展开目录' : '收起目录';
    tocBtn.setAttribute('aria-label', tocCol ? '展开目录' : '收起目录');
    tocBtn.setAttribute('aria-expanded', String(!tocCol));
  };
  tocBtn.onclick = () => {
    tocCol = !tocCol;
    localStorage.setItem('practice.toc.collapsed', tocCol ? '1' : '0');
    syncToc();
  };
  syncToc();
  requestAnimationFrame(() => tocList.querySelector('a.on')?.scrollIntoView({ block: 'nearest' }));
  return { wrapEl, toc, main };
}

function summaryCard(ctx, cid, initialDoc, { collapsible = true, generating = false, onDoc = null } = {}) {
  const { h, api, md, toast } = ctx;
  const box = h('div.card.pr-sum');
  let doc = initialDoc;
  let open = true;
  let busy = generating;
  const wait = async () => {
    while (busy && box.isConnected !== false) {
      await new Promise((res) => setTimeout(res, 3000));
      let r;
      try { r = await api.get('/api/practice/courses/' + enc(cid)); } catch { continue; }
      if (!r.summary_busy) { busy = false; doc = r.summary_doc; paint(); onDoc?.(r); }
    }
  };
  if (generating) wait();
  const gen = async () => {
    if (busy) return;
    busy = true;
    paint();
    try {
      const r = await api.post(`/api/practice/courses/${enc(cid)}/summary`, {});
      doc = r.summary_doc;
      open = true;
      toast('课程总结已更新');
      onDoc?.(await api.get('/api/practice/courses/' + enc(cid)));
    } catch (e) {
      toast(e.message, true);
    } finally {
      busy = false;
      paint();
    }
  };
  const paint = () => {
    if (!doc) {
      box.replaceChildren(
        h('div.pr-sum-hd', {}, [
          h('h2', {}, '★ 课程总结与复盘'),
          h('span.muted', {}, '整理全链路核心知识、前沿演进，并结合你的问答诊断薄弱点'),
          h('span.grow'),
          h('button.sm.primary', { disabled: busy, onclick: gen }, busy ? '生成中…' : '生成课程总结'),
        ]),
      );
      return;
    }
    const meta = [doc.at ? `更新于 ${doc.at.slice(0, 16).replace('T', ' ')}` : '', doc.qa_count ? `结合 ${doc.qa_count} 组问答` : ''].filter(Boolean).join(' · ');
    const hd = h('div.pr-sum-hd', { style: open ? {} : { marginBottom: '0' } }, [
      h('h2', {}, '★ 课程总结与复盘'),
      meta ? h('span.muted', { style: { fontSize: '12.5px' } }, meta) : null,
      h('span.grow'),
      h('button.sm.ghost', { disabled: busy, onclick: gen }, busy ? '生成中…' : '刷新总结'),
      collapsible ? h('button.sm.ghost', { onclick: () => { open = !open; paint(); } }, open ? '收起' : '展开') : null,
    ]);
    box.replaceChildren(...(open ? [hd, h('div.md', {}, enhanceMd(md(doc.content)))] : [hd]));
  };
  paint();
  return { el: box, gen };
}

// ---------- 课程页 ----------

async function coursePage(el, ctx, cid) {
  const { h, api, ui, md } = ctx;
  const c = await api.get('/api/practice/courses/' + enc(cid));
  const first = c.lessons.find((x) => !c.done[x.id]) || c.lessons[0];
  const sum = summaryCard(ctx, cid, c.summary_doc, { collapsible: true, generating: c.summary_busy });
  const doneN = Object.keys(c.done).length;
  el.append(...[
    ui.pageHead(c.title, c.summary, [
      c.summary_doc ? h('button.ghost', { onclick: () => { location.hash = `#practice/${cid}/summary`; } }, '★ 复习总结') : null,
      h('button.primary', { onclick: () => { location.hash = `#practice/${cid}/${first.id}`; } }, c.done[first.id] ? '从头复习' : Object.keys(c.done).length ? '继续' : '开始'),
    ].filter(Boolean)),
    h('div.row', { style: { gap: '6px', flexWrap: 'wrap', margin: '0 0 12px' } }, [courseStatus(h, c.completed_at, doneN), h('span.muted', {}, `${doneN}/${c.lessons.length} 节完成`), h('span.tag', {}, c.topic), h('span.tag.line', {}, RT_NAME[c.runtime]),
      c.repo ? h('a', { href: c.repo, target: '_blank', rel: 'noopener' }, c.repo.replace('https://github.com/', '')) : null,
      ...(c.know || []).map((k) => h('span.tag.gray', {}, k))]),
    c.summary_doc || c.summary_busy || doneN ? sum.el : null,
    c.lessons.some((x) => x.cloud) ? h('div.card.flat', { style: { marginBottom: '12px' } }, md('代码默认都在**本机 Mac** 上跑（用 Apple GPU）。标了「Colab Pro GPU · 可选」的格子（以及较重的本机格）点击「▶ 运行」或「▶ Colab 跑」会直接通过官方 `google-colab-cli` 自动申请 **Google Colab Pro（L4 / A100）**在页面内无缝运行并实时画曲线，空闲 30 分钟自动释放，训出的权重自动拉回本机。')) : null,
    h('div.card', {}, h('div.list', {}, c.lessons.map((x) => h('a.item', { href: `#practice/${cid}/${x.id}`, style: { display: 'block', textDecoration: 'none', color: 'inherit' } }, [
      h('div.row', {}, [h('span.item-title.grow', {}, (c.done[x.id] ? '✓ ' : '') + x.title), x.cloud ? h('span.tag.line', { title: '含可导出到 Google Colab Pro 运行的重型 GPU 格' }, '含 Colab 可选') : null,
        c.done[x.id] ? h('span.tag.ok', {}, `完成于 ${ts(c.done[x.id])}`) : null, h('span.muted', {}, `${x.cells} 格 · ${x.minutes} 分钟`)]),
      x.know.length ? h('div.muted', {}, x.know.join(' · ')) : null])))),
  ].filter(Boolean));
}

// ---------- 课程总结页（左侧带目录，方便跳回章节复习） ----------

async function summaryPage(el, ctx, cid) {
  const { h, api } = ctx;
  const c = await api.get('/api/practice/courses/' + enc(cid));
  const { wrapEl, main } = buildToc(ctx, c, cid, 'summary');
  el.append(wrapEl);
  const first = c.lessons[0];
  const status = h('div.row', { style: { gap: '6px', flexWrap: 'wrap', margin: '0 0 12px' } });
  const paintStatus = (cc) => status.replaceChildren(...[courseStatus(h, cc.completed_at, Object.keys(cc.done).length),
    h('span.muted', {}, `${Object.keys(cc.done).length}/${cc.lessons.length} 节完成`),
    cc.completed_at ? null : h('span.muted', {}, '生成总复习后整门课记为完成')].filter(Boolean));
  paintStatus(c);
  main.append(
    h('h1', { style: { margin: '0 0 10px', fontSize: '24px' } }, `${c.title} · 课程总结与复盘`),
    status,
    summaryCard(ctx, cid, c.summary_doc, { collapsible: false, generating: c.summary_busy, onDoc: paintStatus }).el,
    h('div.pr-nav', {}, [
      h('button.ghost', { onclick: () => { location.hash = `#practice/${cid}`; } }, '← 课程首页'),
      first ? h('button.primary', { onclick: () => { location.hash = `#practice/${cid}/${first.id}`; } }, `进入第 1 课：${first.title} →`) : h('span'),
    ]),
  );
}

// ---------- 一课 ----------

async function lessonPage(el, ctx, cid, lid) {
  const { h, api, md, toast } = ctx;
  const [c, L] = await Promise.all([api.get('/api/practice/courses/' + enc(cid)), api.get(`/api/practice/courses/${enc(cid)}/lessons/${enc(lid)}`)]);
  const hasCloud = L.steps.some((s) => s.parts.some((p) => p.cloud));
  const hasColabBar = hasCloud || (GPU_COURSES.has(cid) && L.steps.some((s) => s.parts.some((p) => p.long)));
  const rts = { local: runtimeBar(ctx, 'local', cid), colab: hasColabBar ? runtimeBar(ctx, 'colab', cid) : null };
  const idx = c.lessons.findIndex((x) => x.id === lid);
  const { wrapEl, main } = buildToc(ctx, c, cid, lid);
  el.append(wrapEl);
  const cells = [];   // {n, ta, out, st, outputs}

  // 相关概念：查知识库 / 让 Claude 讲
  const know = (L.meta.know || '').split(',').map((x) => x.trim()).filter(Boolean);
  const kpop = h('div');
  let introWrap = null;
  const openKnow = async (k, btn) => {
    main.querySelectorAll('.pr-know button').forEach((b) => b.classList.toggle('on', b === btn && !b.classList.contains('on')));
    if (!btn.classList.contains('on')) { kpop.replaceChildren(); return; }
    kpop.replaceChildren(h('div.pr-kpop', {}, '查知识库…'));
    let rs = [];
    try { rs = await api.get(`/api/kb/search?q=${enc(k)}&limit=5`); } catch { /* 知识库没建好也能用 */ }
    kpop.replaceChildren(h('div.pr-kpop', {}, [
      h('div.row', { style: { gap: '8px', alignItems: 'center' } }, [h('b', {}, k), h('span.grow'),
        h('button.sm.primary', { onclick: () => introWrap?._ask(`用通俗的方式讲透「${k}」：它解决什么问题、怎么工作、常见误区，并结合这门课的代码举例。`) }, '让 Claude 讲透')]),
      rs.length ? h('div', {}, [h('div.muted', { style: { margin: '4px 0' } }, '知识库里相关的：'), ...rs.map((d) => h('a', { href: d.type === 'concept' ? '#kb/c/' + enc(d.title) : '#kb/doc/' + enc(d.path) }, `${d.title}${d.summary ? ' · ' + d.summary.slice(0, 60) : ''}`))])
        : h('div.muted', {}, '知识库里还没有这个概念，可以先让 Claude 讲，讨论会自动存进知识库。')]));
  };
  const introBody = h('div', {}, [h('h1', { style: { margin: '0 0 4px', fontSize: '24px' } }, L.title), L.intro ? enhanceMd(md(L.intro)) : null,
    know.length ? h('div.pr-know', {}, [h('span.muted', {}, '相关知识：'), ...know.map((k) => { const b = h('button', { onclick: () => openKnow(k, b) }, k); return b; })]) : null, kpop]);
  introWrap = annotate(ctx, introBody, { doc: `practice:${cid}:${lid}:intro`, title: `${c.title} · ${L.title}`, link: `#practice/${cid}/${lid}`,
    source: () => `课程：${c.title}\n本课：${L.title}\n${L.intro}`, compact: true });
  main.append(h('div.pr-rts', {}, [rts.local.el, rts.colab?.el]), introWrap);

  const stepText = (i) => {
    const s = L.steps[i];
    return [`课程：${c.title}`, `本课：${L.title}`, `这一步：${s.title}`, ...s.parts.map((p) => {
      if (p.type === 'md') return p.text;
      if (p.type === 'ask') return `思考题：${p.text}`;
      const cl = cells[p.n];
      return `代码格 [${p.n + 1}]：\n\`\`\`python\n${cl?.ta.value || p.code}\n\`\`\`\n${cl?.outputs.length ? '运行输出：\n' + outText(cl.outputs) : '（还没运行）'}`;
    }), ...(labs[i] || []).map((cl) => `${cl.tag}（学员的实验）：\n\`\`\`python\n${cl.ta.value}\n\`\`\`\n${cl.outputs.length ? '运行输出：\n' + outText(cl.outputs) : '（还没运行）'}`),
    '（页面说明：每一步下面有「实验区」，回答里给出的 ```python 代码块，学员能一键放进实验格、在课程内核里直接运行并保存结果。需要动手验证时直接给完整可运行的代码块，不要让学员去改课程文件。）'].join('\n\n');
  };

  const setSt = (cl, st, secs, parallel = false) => {
    const map = { queued: ['准备中…', 'run'], running: [parallel ? '⚡ 并行中' : '运行中', 'run'], done: [parallel ? '✓ 完成（并行）' : '✓ 完成', 'ok'], error: ['✗ 出错', 'err'], failed: ['✗ 失败', 'err'] };
    const [t, k] = map[st] || ['', ''];
    cl.st.className = 'st ' + k;
    cl.st.textContent = t + (secs ? ` · ${secs}s` : '');
    cl.stop.style.display = ['queued', 'running'].includes(st) ? '' : 'none';
    cl.fix.style.display = ['error', 'failed'].includes(st) ? '' : 'none';
  };
  const follow = async (cl, eid) => {
    cl.eid = eid;
    let ver = -1, fails = 0;
    for (;;) {
      if (!cl.ta.isConnected) return;
      let r;
      try { r = await api.get(`/api/practice/exec/${eid}?ver=${ver}`); fails = 0; } catch (e) {
        if (++fails < 6 && !/没有这次执行/.test(e.message)) { await new Promise((res) => setTimeout(res, 2000)); continue; }
        setSt(cl, 'failed'); return toast(e.message, true);
      }
      if (!r.same) { cl.outputs = r.outputs; renderOutputs(ctx, cl.out, r.outputs); ver = r.ver; }
      setSt(cl, r.status, r.secs, !!r.parallel);
      if (!['queued', 'running'].includes(r.status)) {
        cl.ok = r.status === 'done';
        return;
      }
      await new Promise((res) => setTimeout(res, r.status === 'running' ? 500 : 1200));
    }
  };
  const runCell = async (cl, kindOverride = '') => {
    const kind = kindOverride || cl.kind;
    cl.activeKind = kind;
    setSt(cl, 'queued');
    try { await rts[kind].ready(); } catch (e) { setSt(cl, 'failed'); cl.out.replaceChildren(h('pre.err', {}, e.message)); return; }
    try {
      const r = await api.post('/api/practice/run', { course: cid, lesson: lid, cell: cl.n, code: cl.ta.value, kind });
      follow(cl, r.id);
    } catch (e) { setSt(cl, 'failed'); toast(e.message, true); }
  };

  // 一个可编辑、可运行的代码格：课程格和实验格共用
  const makeCell = ({ n, code, orig = null, tag, kind = 'local', optional = false, getWrap, head = [], extra = [], below = null }) => {
    const saved = L.cells[String(n)];
    const ed = codeEditor(saved?.code || code);
    const ta = ed.ta;
    const out = h('div.pr-out');
    const st = h('span.st');
    const cl = { n, ta, ed, out, st, kind, tag, outputs: saved?.outputs || [], ok: saved?.status === 'done' || optional };
    cl.stop = h('button.sm.ghost', { style: { display: 'none' }, onclick: () => api.post('/api/practice/interrupt', { course: cid, kind: cl.activeKind || cl.kind, exec_id: cl.eid || '' }) }, '■ 中断');
    cl.fix = h('button.sm.ghost', { style: { display: 'none' }, onclick: () => getWrap()._ask(`${cl.tag}运行出错了，帮我看看原因，并给出改好的代码。`) }, '让 Claude 看报错');
    ta.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && e.shiftKey) { e.preventDefault(); runCell(cl); }
      if (e.key === 'Tab') { e.preventDefault(); const a = ta.selectionStart; ta.setRangeText('    ', a, ta.selectionEnd, 'end'); ed.refresh(); }
    });
    const quick = h('div.pr-quick', {}, [h('span', {}, '问 Claude：'), ...CELL_ASKS.map(([label, q]) => h('button', { title: q, onclick: () => getWrap()._askNow(`关于${cl.tag}：${q}`, cl.tag) }, label))]);
    const el = h('div.pr-cell', {}, [
      h('div.bar', {}, [h('button.sm.primary', { title: 'Shift+Enter', onclick: () => runCell(cl) }, kind === 'colab' ? '▶ Colab 运行' : '▶ 运行'), cl.stop, ...head, st, h('span.grow'), cl.fix,
        h('span.muted.hint', {}, '可直接改代码 · Shift+Enter 运行'),
        orig != null ? h('button.sm.ghost', { title: '恢复成课程里的原始代码', onclick: () => { ta.value = orig; ed.refresh(); } }, '还原') : null, ...extra]),
      ed.el, below, quick, out]);
    cl.el = el;
    if (saved) { renderOutputs(ctx, out, saved.outputs); setSt(cl, saved.status, saved.secs); }
    if (L.live[String(n)]) follow(cl, L.live[String(n)]);
    return { el, cl };
  };

  // 实验区：每一步下面，学员说想验证什么 → 本机 Claude 写代码 → 直接运行，代码和输出都存着
  const labs = L.steps.map(() => []);
  const labArea = (i, getWrap) => {
    const list = h('div');
    const addLab = (x, { run = false, focus = false } = {}) => {
      const title = h('input.pr-lab-title', { value: x.title, title: '实验名，可改' });
      title.onchange = () => api.patch(`/api/practice/lab/${x.id}`, { title: title.value });
      const fixIn = h('input', { placeholder: '让 Claude 改这一格：例如「把 B 改成 4 再比一次」' });
      const { el, cl } = makeCell({ n: x.id, code: x.code, tag: `实验格「${x.title}」`, getWrap, head: [h('span.tag', {}, '实验'), title],
        extra: [
          rts.colab ? h('button.sm.ghost', { title: '在 Colab Pro GPU 上运行这个实验格（共享当前课程目录和环境）', onclick: () => runCell(cl, 'colab') }, '▶ Colab 跑') : null,
          h('button.sm.ghost', { title: '删除这个实验格（代码和输出一起删）', onclick: async () => {
            if (!confirm(`删除实验格「${title.value}」？代码和输出都会删掉。`)) return;
            await api.del(`/api/practice/lab/${x.id}`); el.remove(); labs[i] = labs[i].filter((y) => y !== cl); syncEdit(i);
          } }, '删除'),
        ].filter(Boolean),
        below: h('div.pr-labfix', {}, [fixIn, h('button.sm.ghost', { onclick: () => write(fixIn.value, cl, fixIn) }, '让 Claude 改')]) });
      cl.title = title;
      cl.ta.addEventListener('change', () => api.patch(`/api/practice/lab/${x.id}`, { code: cl.ta.value }));
      fixIn.onkeydown = (e) => { if (e.key === 'Enter' && !e.isComposing) write(fixIn.value, cl, fixIn); };
      labs[i].push(cl);
      list.append(el);
      syncEdit(i);
      if (focus) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (run) runCell(cl);
      return cl;
    };
    const auto = h('input', { type: 'checkbox', checked: true });
    const busy = h('div.muted', { style: { display: 'none' } });
    // 改已有格子时 Claude 只给改动的几行；勾了「写完直接运行」就先在内核里跑，出错由 Claude 在原代码上修好再交回来
    const report = (x) => {
      if (x.miss) toast('Claude 的改动没对上原代码，代码没改：' + x.miss.slice(0, 80), true);
      else if (x.status === 'error') toast(`修了 ${x.fixes} 次还在报错，看格子下面的输出，可以接着让 Claude 改`, true);
      else if (x.fixes) toast(`第一次运行出错，Claude 已在原代码上修好（${x.fixes} 次）`);
    };
    const write = async (ask, target = null, input = null) => {
      ask = (ask || '').trim();
      if (!ask) { input?.focus(); return toast('先写想做的实验', true); }
      const run = auto.checked;
      if (run) { try { await rts.local.ready(); } catch (e) { return toast(e.message, true); } }
      if (input) input.disabled = true;
      busy.style.display = '';
      busy.textContent = (target ? `Claude 正在改「${target.title.value}」（只改需要改的几行）` : 'Claude 正在写实验代码')
        + (run ? '，先跑一遍，出错会自己修好再放上来…' : '…');
      try {
        const x = await api.post('/api/practice/lab/write', { course: cid, lesson: lid, step: i, ask, title: 'Claude 给的实验', context: stepText(i), lab_id: target ? target.n : '', run });
        if (input) input.value = '';
        const cl = target || addLab(x, { focus: true });
        if (target) { cl.ta.value = x.code; cl.ed.refresh(); cl.title.value = x.title; cl.el?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
        if (x.exec) follow(cl, x.exec);
        report(x);
        return cl;
      } catch (e) { toast(e.message, true); } finally { if (input) input.disabled = false; busy.style.display = 'none'; }
    };
    // 已放好的格子交给服务端跑、出错由 Claude 修；跑的过程中按格子盯住内核里的执行，输出实时显示
    const runAndFix = async (cl) => {
      try { await rts.local.ready(); } catch (e) { return toast(e.message, true); }
      setSt(cl, 'queued');
      let pending = true, seen = '';
      (async () => {
        while (pending && cl.ta.isConnected) {
          try { const eid = (await api.get(`/api/practice/courses/${enc(cid)}/lessons/${enc(lid)}`)).live[cl.n]; if (eid && eid !== seen) { seen = eid; follow(cl, eid); } } catch { /* 下一轮再看 */ }
          await new Promise((res) => setTimeout(res, 1500));
        }
      })();
      try {
        const x = await api.post('/api/practice/lab/write', { course: cid, lesson: lid, step: i, code: cl.ta.value, lab_id: cl.n, run: true });
        if (x.code !== cl.ta.value) { cl.ta.value = x.code; cl.ed.refresh(); }
        cl.title.value = x.title;
        if (x.exec && x.exec !== seen) follow(cl, x.exec);
        report(x);
      } catch (e) { setSt(cl, 'failed'); toast(e.message, true); } finally { pending = false; }
    };
    labAdders[i] = (code, title) => api.post('/api/practice/lab', { course: cid, lesson: lid, step: i, title, code }).then((x) => addLab(x, { focus: true }));
    (L.lab || []).filter((x) => x.step === i).forEach((x) => addLab(x));
    labWriters[i] = (ask, input, target = null) => write(ask, target, input);
    // 讨论里 Claude 给的代码：同一步第二次再放，替换上次放进来的那一格，不再一格格叠上去
    labPickers[i] = async (code) => {
      const same = labs[i].find((x) => x.ta.value.trim() === code.trim());
      if (same) return same.el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (picking[i]) return;
      picking[i] = true;
      const prev = picked[i] || [...labs[i]].reverse().find((x) => x.title.value === 'Claude 给的实验');
      try {
        const target = prev?.ta.isConnected ? prev : null;
        const x = await api.post('/api/practice/lab/write', { course: cid, lesson: lid, step: i, code, title: 'Claude 给的实验', lab_id: target ? target.n : '' });
        const cl = target || addLab(x, { focus: true });
        if (target) { cl.ta.value = x.code; cl.ed.refresh(); cl.el.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
        picked[i] = cl;
        if (auto.checked) await runAndFix(cl);
      } catch (e) { toast(e.message, true); } finally { picking[i] = false; }
    };
    const colabQuick = (title, code) => async () => {
      const cl = await api.post('/api/practice/lab', { course: cid, lesson: lid, step: i, title, code }).then((x) => addLab(x, { focus: true }));
      runCell(cl, 'colab');
    };
    return h('div.pr-lab', {}, [
      h('div.pr-lab-hd', {}, [h('b', {}, '实验区'), h('span.muted', {}, '想改参数验证或查数据时，可让 Claude 写实验格或直接新建，支持本机 / Colab GPU 运行'),
        h('span.grow'), h('label.muted', { style: { fontSize: '12px' } }, [auto, ' 写完直接运行']),
        rts.colab ? h('button.sm.ghost', { title: '在 Colab 上查看 GPU 显存与利用率', onclick: colabQuick('Colab GPU 状态', 'import subprocess\nprint(subprocess.check_output(["nvidia-smi"], text=True))\n') }, 'Colab GPU') : null,
        rts.colab ? h('button.sm.ghost', { title: '列出 Colab 当前课程目录、dataset/ 和 out/ 里的文件', onclick: colabQuick('Colab 文件与权重', 'from pathlib import Path\nrows = []\nfor d in (".", "dataset", "out"):\n    p = Path(d)\n    if p.exists():\n        for f in sorted(p.iterdir()):\n            if f.is_file(): rows.append([f"{d}/{f.name}", f"{f.stat().st_size/1e6:.2f} MB"])\nss.table(rows, cols=["路径", "大小"], title="Colab 当前课程文件")\n') }, 'Colab 文件') : null,
        h('button.sm.ghost', { onclick: () => labAdders[i]('# 在这里写实验代码（点「▶ 运行」走本机，点「▶ Colab 跑」走 Colab GPU）\n', '我的实验') }, '+ 空白实验格')]),
      list, busy,
    ]);
  };
  const labWriters = [], labPickers = [], picked = [], picking = [], editBtns = [];
  const syncEdit = (i) => {
    const last = labs[i].at(-1);
    if (!editBtns[i]) return;
    editBtns[i].style.display = last ? '' : 'none';
    if (last) editBtns[i].textContent = `改实验格「${last.title.value}」`;
  };
  // 每一步的提问框：默认问 Claude（回答进这一步的讨论，可追问）；想动手验证再点「写成实验并运行」
  const askBox = (i, getWrap) => {
    const ta = h('textarea', { rows: 2, placeholder: '问 Claude 这一步：哪里没看懂、为什么这样设计…（Enter 发送）' });
    const send = () => {
      const q = ta.value.trim();
      if (!q) { ta.focus(); return toast('先写想问的', true); }
      getWrap()._askNow(q);
      ta.value = '';
    };
    ta.onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } };
    return h('div.pr-askbox', {}, [ta, h('div.row', {}, [
      h('button.sm.primary', { onclick: send }, [ctx.ui.icon('spark'), '问 Claude']),
      editBtns[i] = h('button.sm.ghost', { style: { display: 'none' }, title: '在这一步最新的实验格上改：Claude 只改需要改的几行，跑通再放回来',
        onclick: () => labWriters[i](ta.value, ta, labs[i].at(-1)) }, '改实验格'),
      h('button.sm.ghost', { title: '让 Claude 把这个问题写成新的代码格，先跑通再放进下面的实验区', onclick: () => labWriters[i](ta.value, ta) }, '写成新实验'),
      h('span.grow'),
      h('span.pr-stepq', {}, [h('span', {}, '常用：'), ...STEP_ASKS.map(([label, q]) => h('button', { title: q, onclick: () => getWrap()._askNow(q) }, label))])])]);
  };
  const labAdders = [];

  L.steps.forEach((s, i) => {
    const body = h('div.pr-step', {}, [h('h3', {}, s.title)]);
    let wrap = null;
    for (const p of s.parts) {
      if (p.type === 'md') body.append(enhanceMd(md(p.text)));
      else if (p.type === 'ask') body.append(h('div.pr-ask', {}, [h('b', {}, '思考'), h('div.pr-ask-body', {}, md(p.text)),
        h('button.sm.ghost', { onclick: () => wrap._ask(`思考题：${p.text}\n我的想法：`) }, '和 Claude 对答案')]));
      else {
        const extraBtns = [];
        let cellRef = null;
        if (!p.cloud && p.long && rts.colab) {
          extraBtns.push(h('button.sm.ghost', { title: '直接调用 Colab Pro GPU 加速运行这一格', onclick: () => runCell(cellRef, 'colab') }, '▶ Colab 跑'));
        }
        const { el: cellEl, cl } = makeCell({ n: p.n, code: p.code, orig: p.code, tag: `代码格 [${p.n + 1}]`, kind: p.cloud ? 'colab' : 'local', optional: p.optional,
          getWrap: () => wrap, head: [h('span', {}, `[${p.n + 1}]`),
            p.cloud ? h('span.tag', { title: '点击直接调用 google-colab-cli 在 Colab Pro GPU 上运行' }, 'Colab Pro GPU · 可选') : h('span.muted', {}, p.optional ? '本机 · 可选' : '本机'),
            p.long ? h('span.tag.line', {}, '要跑几分钟') : null], extra: extraBtns });
        cellRef = cl;
        body.append(cellEl);
        cells[p.n] = cl;
      }
    }
    body.append(askBox(i, () => wrap), labArea(i, () => wrap));
    wrap = annotate(ctx, body, { doc: `practice:${cid}:${lid}:${i}`, title: `${c.title} · ${L.title} · ${s.title}`, link: `#practice/${cid}/${lid}`,
      source: () => stepText(i), compact: true, codeAction: { label: '放进实验区', onPick: (code) => labPickers[i](code) } });
    main.append(wrap);
  });

  const prev = c.lessons[idx - 1], next = c.lessons[idx + 1];
  const go = (hash) => () => { location.hash = hash; };
  const finish = (hash) => async (e) => {
    e.currentTarget.disabled = true;
    try {
      const fresh = !c.done[lid];
      await api.post(`/api/practice/courses/${enc(cid)}/lessons/${enc(lid)}/done`, {});
      if (fresh) toast('这一节完成了，已记进学习进度');
    } catch (err) { toast(err.message, true); }
    location.hash = hash;
  };
  main.append(h('div.pr-nav', {}, [prev ? h('button.ghost', { onclick: go(`#practice/${cid}/${prev.id}`) }, '← ' + prev.title) : h('span'),
    next ? h('button.primary', { onclick: finish(`#practice/${cid}/${next.id}`) }, '下一章：' + next.title + ' →')
      : h('button.primary', { onclick: finish(`#practice/${cid}/summary`) }, '完成本课，去总复习 →')]));
}

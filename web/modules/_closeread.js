// 文章精读：#learn/close/<id> 或 #learn/close/<id>/sec/<idx>
// 整篇论文连续下滑（从第 1 页直滑到底，无需反复翻节）；目录默认收起为顶栏浮层；
// 左栏论文为主体，支持点击弹出高清放大灯箱与顶栏缩放；中间带可左右拖拽的分割线；
// 右栏紧贴对应页与高亮段落展示「译文 + 解读 + 背景知识 + 例子/类比」，支持单节生成与一键生成全文。
import { annotate } from './_annotate.js';

export const CLOSEREAD_CSS = `
/* 突破平台默认 1120px 容器限制，让论文精读占满整个工作区 */
.page-wrap:has(.cr-wrap) { max-width: none !important; padding: 10px 16px 48px !important; }

.cr-new { margin-bottom: 16px; padding: 16px 18px; }
.cr-new-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
.cr-new-head h4 { margin: 0; font-size: 15px; font-weight: 600; }
.cr-new-row { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; flex-wrap: wrap; }
.cr-new-row input { flex: 1; min-width: 220px; }
.cr-new textarea { width: 100%; min-height: 82px; font-size: 13.5px; line-height: 1.65; }
.cr-card { cursor: pointer; display: flex; flex-direction: column; transition: border-color .12s; }
.cr-card:hover { border-color: var(--accent); }
.cr-card h3 { font-family: var(--serif); font-size: 17px; line-height: 1.4; margin: 6px 0 6px; }
.cr-card .sum { font-size: 13px; color: var(--muted); line-height: 1.6; flex: 1; margin-bottom: 10px; }
.cr-card .foot { display: flex; align-items: center; gap: 8px; padding-top: 10px; border-top: 1px solid var(--line); }

/* 精读顶部紧凑吸顶工具栏 */
.cr-wrap { width: 100%; --cr-split: 62%; }
.cr-topbar { position: sticky; top: 0; z-index: 35; display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  padding: 8px 12px; margin: 0 0 12px; background: color-mix(in srgb, var(--panel) 96%, transparent);
  backdrop-filter: blur(8px); border: 1px solid var(--line); border-radius: var(--radius-sm); box-shadow: 0 2px 10px rgba(0,0,0,.04); }
.cr-topbar .cr-back-btn { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; font-size: 13px; color: var(--muted); border-radius: 6px; text-decoration: none; }
.cr-topbar .cr-back-btn:hover { background: var(--bg); color: var(--text); }
.cr-topbar .cr-back-btn svg { width: 14px; height: 14px; transform: rotate(180deg); }
.cr-title-inline { font-family: var(--serif); font-size: 14.5px; font-weight: 700; max-width: 280px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cr-sep { width: 1px; height: 18px; background: var(--line-2); margin: 0 2px; }

/* 收起式目录浮层抽屉 */
.cr-toc-wrap { position: relative; }
.cr-toc-btn { display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; font-size: 12.5px; font-weight: 500;
  border: 1px solid var(--line-2); border-radius: 7px; background: var(--bg); color: var(--text); cursor: pointer; }
.cr-toc-btn:hover, .cr-toc-btn.on { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
.cr-toc-pop { position: absolute; top: calc(100% + 6px); left: 0; z-index: 50; width: 340px; max-height: 72vh; overflow-y: auto;
  padding: 8px; background: var(--panel); border: 1px solid var(--line-2); border-radius: 10px; box-shadow: 0 12px 32px rgba(0,0,0,.16); }
.cr-toc-pop[hidden] { display: none; }
.cr-toc-pop a { display: flex; gap: 8px; align-items: flex-start; padding: 6px 9px; border-radius: 7px; color: var(--text); font-size: 12.5px; line-height: 1.4; text-decoration: none; cursor: pointer; }
.cr-toc-pop a:hover { background: var(--bg); }
.cr-toc-pop a.on { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.cr-toc-pop .sec-t { flex: 1; min-width: 0; }
.cr-toc-pop .sec-n { font: 500 11px var(--mono); color: var(--muted); flex: none; margin-top: 2px; }
.cr-dot { width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid var(--line-2); flex: none; margin-top: 4px; }
.cr-dot.ready { background: var(--ok, #2e8b57); border-color: var(--ok, #2e8b57); }
.cr-dot.generating { border-color: var(--warn, #c90); animation: crpulse 1.2s infinite; }
.cr-dot.failed { background: var(--err, #c0392b); border-color: var(--err, #c0392b); }
@keyframes crpulse { 50% { opacity: .25; } }

.cr-toggles { display: inline-flex; gap: 4px; flex-wrap: wrap; align-items: center; }
.cr-tog { font-size: 12px; padding: 3px 9px; border-radius: 99px; border: 1px solid var(--line-2); background: var(--bg); color: var(--muted); cursor: pointer; }
.cr-tog.on { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); font-weight: 500; }
.cr-zoom { display: inline-flex; align-items: center; border: 1px solid var(--line-2); border-radius: 7px; overflow: hidden; background: var(--bg); }
.cr-zoom button { border: 0; background: none; padding: 3px 8px; font-size: 13px; cursor: pointer; color: var(--text); }
.cr-zoom button:hover { background: var(--accent-soft); color: var(--accent); }
.cr-zoom span { font: 600 11.5px var(--mono); padding: 0 5px; color: var(--muted); min-width: 40px; text-align: center; }
.cr-modes { display: inline-flex; border: 1px solid var(--line-2); border-radius: 7px; overflow: hidden; }
.cr-modes button { border: 0; border-radius: 0; padding: 3px 9px; font-size: 12px; background: var(--bg); color: var(--muted); cursor: pointer; }
.cr-modes button.on { background: var(--accent); color: #fff; font-weight: 500; }

/* 前置知识与背景脉络面板（位于正文第 1 页上方，按章节顺序组织，可整块或逐概念折叠） */
.cr-prereq { margin: 0 0 16px; background: var(--panel); border: 1.5px solid color-mix(in srgb, var(--accent) 32%, var(--line));
  border-radius: 10px; box-shadow: 0 2px 12px rgba(0,0,0,.04); overflow: hidden; }
.cr-prereq > summary { cursor: pointer; list-style: none; display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  padding: 11px 16px; background: color-mix(in srgb, var(--accent-soft) 65%, var(--panel)); user-select: none; }
.cr-prereq > summary::-webkit-details-marker { display: none; }
.cr-prereq > summary .chev { font-size: 12px; color: var(--accent); transition: transform .15s; }
.cr-prereq[open] > summary .chev { transform: rotate(90deg); }
.cr-prereq > summary b { font-family: var(--serif); font-size: 15.5px; color: var(--text); }
.cr-prereq > summary .pl { font-size: 12px; color: var(--accent); font-weight: 500; }
.cr-prereq[open] > summary .pl::after { content: '收起前置知识'; }
.cr-prereq:not([open]) > summary .pl::after { content: '展开前置知识'; }
.cr-pr-body { padding: 14px 18px 18px; }
.cr-pr-ov { padding: 10px 14px; margin-bottom: 14px; background: var(--bg); border-left: 3px solid var(--accent);
  border-radius: 0 8px 8px 0; font-size: 14px; line-height: 1.8; color: var(--text); }
.cr-pr-tabs { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 14px; }
.cr-pr-tab { padding: 5px 12px; font-size: 12.5px; border-radius: 99px; border: 1px solid var(--line-2);
  background: var(--bg); color: var(--muted); cursor: pointer; }
.cr-pr-tab:hover { border-color: var(--accent); color: var(--accent); }
.cr-pr-tab.on { background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 500; }
.cr-pr-ch { margin-bottom: 16px; }
.cr-pr-ch-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 0 0 10px; padding-bottom: 6px; border-bottom: 1px solid var(--line); }
.cr-pr-ch-head h3 { margin: 0; font-family: var(--serif); font-size: 16.5px; color: var(--text); }
.cr-pr-grid { display: flex; flex-direction: column; gap: 10px; }
.cr-pr-item { border: 1px solid var(--line); border-radius: 8px; background: var(--bg); overflow: hidden; }
.cr-pr-item > summary { cursor: pointer; list-style: none; display: flex; align-items: center; gap: 8px; padding: 9px 13px;
  font-weight: 600; font-size: 14px; color: var(--text); background: var(--panel); user-select: none; }
.cr-pr-item > summary::-webkit-details-marker { display: none; }
.cr-pr-item > summary:hover { background: color-mix(in srgb, var(--accent-soft) 45%, var(--panel)); }
.cr-pr-item > summary .num { font: 700 11px var(--mono); color: var(--accent); background: var(--accent-soft); padding: 1px 6px; border-radius: 5px; flex: none; }
.cr-pr-item > summary .cname { flex: 1; min-width: 0; }
.cr-pr-item > summary .ctog { font-size: 11.5px; color: var(--muted); font-weight: 400; flex: none; }
.cr-pr-item[open] > summary .ctog::after { content: '收起'; }
.cr-pr-item:not([open]) > summary .ctog::after { content: '展开'; }
.cr-pr-cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; padding: 12px 14px 14px; border-top: 1px solid var(--line); }
.cr-pr-col { padding: 11px 13px; border-radius: 7px; font-size: 13.5px; line-height: 1.8; background: var(--panel); border: 1px solid var(--line); overflow-x: auto; }
.cr-pr-col .clbl { font-size: 12px; font-weight: 700; margin-bottom: 6px; letter-spacing: .02em; }
.cr-pr-col.what .clbl { color: var(--text); }
.cr-pr-col.mech { background: var(--bg); }
.cr-pr-col.mech .clbl { color: var(--text); }
.cr-pr-col.ex { background: color-mix(in srgb, var(--ok, #2e8b57) 7%, var(--panel)); border-color: color-mix(in srgb, var(--ok, #2e8b57) 26%, var(--line)); }
.cr-pr-col.ex .clbl { color: var(--ok, #2e8b57); }
.cr-pr-col.pain { background: color-mix(in srgb, var(--warn, #c90) 6%, var(--panel)); border-color: color-mix(in srgb, var(--warn, #c90) 24%, var(--line)); }
.cr-pr-col.pain .clbl { color: var(--warn, #b7791f); }
.cr-pr-col.how { background: var(--accent-soft); border-color: color-mix(in srgb, var(--accent) 28%, var(--line)); }
.cr-pr-col.how .clbl { color: var(--accent); }
.cr-pr-col .md > :first-child { margin-top: 0; } .cr-pr-col .md > :last-child { margin-bottom: 0; }
.cr-pr-col .md table { font-size: 12.5px; }
@media (max-width: 1020px) { .cr-pr-cols { grid-template-columns: minmax(0, 1fr); } }

/* 连续论文流 + 中间可左右拖拽分割线 */
.cr-stage { position: relative; width: 100%; }
.cr-sheet-list { display: flex; flex-direction: column; gap: 22px; }
.cr-sheet { display: grid; grid-template-columns: calc(var(--cr-split, 62%) - 8px) 16px minmax(260px, 1fr); align-items: start; }

/* 可拖拽分割线 */
.cr-divider { position: relative; align-self: stretch; cursor: col-resize; display: flex; justify-content: center; user-select: none; touch-action: none; }
.cr-divider::before { content: ''; width: 2px; height: 100%; background: var(--line); border-radius: 2px; transition: background .12s, width .12s; }
.cr-divider::after { content: ''; position: sticky; top: 48vh; width: 6px; height: 42px; margin-left: -4px; border-radius: 3px;
  background: var(--line-2); opacity: .85; transition: background .12s, height .12s; }
.cr-divider:hover::before, body.cr-dragging .cr-divider::before { background: var(--accent); width: 2px; }
.cr-divider:hover::after, body.cr-dragging .cr-divider::after { background: var(--accent); height: 64px; opacity: 1; }
body.cr-dragging { cursor: col-resize !important; user-select: none !important; }

.cr-paper-col { position: sticky; top: 56px; align-self: start; max-height: calc(100vh - 72px); overflow: auto; min-width: 0; padding-right: 4px; }
.cr-paper-frame { position: relative; background: #fff; border: 1px solid var(--line-2); border-radius: 8px;
  box-shadow: 0 2px 14px rgba(0,0,0,.06); overflow: hidden; width: var(--cr-zoom, 100%); transition: width .12s ease; }
.cr-paper-pgbar { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 5px 12px;
  background: var(--panel); border-bottom: 1px solid var(--line); font-size: 12px; color: var(--muted); }
.cr-paper-pgbar .pg-zoom-hint { font-size: 11px; color: var(--accent); cursor: pointer; }
.cr-paper-pgbar .pg-zoom-hint:hover { text-decoration: underline; }
.cr-paper-canvas { position: relative; width: 100%; background: #fff; }
.cr-paper-canvas img { display: block; width: 100%; height: auto; user-select: none; cursor: zoom-in; }

/* 论文原页上的精确段落定位高亮带 */
.cr-hl-band { position: absolute; left: 4.5%; right: 4.5%; border-radius: 4px; cursor: pointer;
  border-left: 3px solid color-mix(in srgb, var(--accent) 55%, transparent);
  background: color-mix(in srgb, var(--accent) 5%, transparent); transition: background .14s, border-color .14s, box-shadow .14s; }
.cr-hl-band:hover, .cr-hl-band.active {
  border-left-width: 4px; border-left-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 16%, transparent);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 35%, transparent);
}
.cr-hl-tag { position: absolute; right: 2px; top: 2px; font: 700 10.5px var(--mono); padding: 1px 6px; border-radius: 4px;
  background: var(--accent); color: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.15); opacity: .82; }
.cr-hl-band.active .cr-hl-tag, .cr-hl-band:hover .cr-hl-tag { opacity: 1; }

/* 右侧边栏评论流：紧贴对应 PDF 页面 */
.cr-margin-col { position: sticky; top: 56px; align-self: start; display: flex; flex-direction: column; gap: 11px; min-width: 0; padding-left: 4px; }
.cr-sec-banner { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 6px 10px;
  background: var(--bg); border: 1px solid var(--line); border-radius: 7px; font-size: 12.5px; }
.cr-sec-banner b { font-family: var(--serif); font-size: 13.5px; color: var(--text); }
.cr-mcard { padding: 11px 13px; background: var(--panel); border: 1.5px solid var(--line); border-radius: 9px;
  transition: border-color .14s, box-shadow .14s; cursor: pointer; }
.cr-mcard:hover { border-color: color-mix(in srgb, var(--accent) 55%, var(--line)); }
.cr-mcard.active { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-ring), 0 4px 14px rgba(0,0,0,.06); }
.cr-mcard-head { display: flex; align-items: center; gap: 7px; margin-bottom: 6px; }
.cr-pnum { font: 700 11px var(--mono); color: var(--accent); background: var(--accent-soft); padding: 1px 6px; border-radius: 5px; }
.cr-mcard.active .cr-pnum { background: var(--accent); color: #fff; }
.cr-loc-hint { font-size: 11px; color: var(--muted); }
.cr-ask-btn { opacity: 0; font-size: 11.5px; padding: 2px 7px; transition: opacity .12s; }
.cr-mcard:hover .cr-ask-btn, .cr-mcard.active .cr-ask-btn, .cr-row:hover .cr-ask-btn { opacity: 1; }
.cr-quote { margin: 0 0 7px; font-size: 12px; color: var(--muted); }
.cr-quote summary { cursor: pointer; list-style: none; display: flex; align-items: baseline; gap: 6px; padding: 4px 8px;
  border-radius: 5px; background: var(--bg); border: 1px solid var(--line); }
.cr-quote summary::-webkit-details-marker { display: none; }
.cr-quote summary .qt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--serif); font-style: italic; }
.cr-quote summary .ql { flex: none; font-size: 11px; color: var(--accent); }
.cr-quote .qfull { padding: 8px 10px; background: var(--bg); border: 1px solid var(--line); border-top: 0; border-radius: 0 0 5px 5px;
  font-family: var(--serif); font-size: 13px; line-height: 1.75; color: var(--text); white-space: pre-wrap; }

.cr-anno { display: flex; flex-direction: column; gap: 7px; font-size: 13.5px; line-height: 1.75; }
.cr-blk { padding: 7px 10px; border-radius: 6px; }
.cr-blk-lbl { font-size: 11px; font-weight: 700; letter-spacing: .03em; margin-bottom: 2px; }
.cr-blk p { margin: 0; }
.cr-blk.tr { padding: 0; background: var(--bg); border: 1px solid var(--line); border-radius: 6px; }
.cr-blk.tr > summary { cursor: pointer; list-style: none; display: flex; align-items: center; gap: 6px; padding: 5px 10px;
  font-size: 11.5px; font-weight: 700; letter-spacing: .02em; color: var(--muted); user-select: none; }
.cr-blk.tr > summary::-webkit-details-marker { display: none; }
.cr-blk.tr > summary .chev { flex: none; display: inline-block; transition: transform .14s; font-size: 11px; }
.cr-blk.tr[open] > summary .chev { transform: rotate(90deg); }
.cr-blk.tr > summary .tprev { flex: 1; min-width: 0; font-weight: 400; color: var(--text); opacity: .82;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cr-blk.tr[open] > summary .tprev { display: none; }
.cr-blk.tr > summary .tl { flex: none; margin-left: auto; font-weight: 500; font-size: 11px; opacity: .85; }
.cr-blk.tr[open] > summary .tl::after { content: '收起'; }
.cr-blk.tr:not([open]) > summary .tl::after { content: '展开'; }
.cr-blk.tr .cr-blk-body { font-size: 14px; color: var(--text); padding: 0 10px 8px; }
.cr-blk.tr .cr-blk-body .md > :first-child { margin-top: 0; }
.cr-blk.tr .cr-blk-body .md > :last-child { margin-bottom: 0; }
.cr-blk.exp { background: var(--accent-soft); border-left: 3px solid var(--accent); border-radius: 0 6px 6px 0; padding: 0; }
.cr-blk.exp > summary { cursor: pointer; list-style: none; display: flex; align-items: center; gap: 6px; padding: 6px 10px;
  font-size: 12px; font-weight: 700; letter-spacing: .02em; color: var(--accent); user-select: none; }
.cr-blk.exp > summary::-webkit-details-marker { display: none; }
.cr-blk.exp > summary .chev { flex: none; display: inline-block; transition: transform .14s; font-size: 11px; }
.cr-blk.exp[open] > summary .chev { transform: rotate(90deg); }
.cr-blk.exp > summary .eprev { flex: 1; min-width: 0; font-weight: 400; color: var(--text); opacity: .82;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cr-blk.exp[open] > summary .eprev { display: none; }
.cr-blk.exp > summary .el { flex: none; margin-left: auto; font-weight: 500; font-size: 11px; opacity: .85; }
.cr-blk.exp[open] > summary .el::after { content: '收起'; }
.cr-blk.exp:not([open]) > summary .el::after { content: '展开'; }
.cr-blk.exp .cr-exp-body { padding: 0 10px 8px; }
.cr-blk.exp .cr-exp-body .md > :first-child { margin-top: 0; }
.cr-blk.exp .cr-exp-body .md > :last-child { margin-bottom: 0; }
.cr-blk.bg { background: var(--bg); border: 1px solid var(--line); }
.cr-blk.bg .cr-blk-lbl { color: var(--muted); }
.cr-blk.ex { background: color-mix(in srgb, var(--ok, #2e8b57) 8%, var(--bg)); border: 1px solid color-mix(in srgb, var(--ok, #2e8b57) 26%, var(--line)); }
.cr-blk.ex .cr-blk-lbl { color: var(--ok, #2e8b57); }
.cr-empty-anno { color: var(--muted); font-size: 12.5px; padding: 8px 10px; background: var(--bg); border: 1px dashed var(--line-2); border-radius: 7px; }
.cr-margin-note { padding: 10px 12px; color: var(--muted); font-size: 12.5px; background: var(--panel); border: 1px dashed var(--line-2); border-radius: 8px; }

/* 段落追问记录：外层可折叠、每条问答也可独立折叠（默认收起回答，一眼看清问了哪些问题） */
.cr-qa-box { margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--line-2); }
.cr-qa-box > summary { cursor: pointer; list-style: none; display: flex; align-items: center; gap: 7px; font-size: 12px; font-weight: 700; color: var(--accent); padding: 2px 0 6px; user-select: none; }
.cr-qa-box > summary::-webkit-details-marker { display: none; }
.cr-qa-box > summary .chev { display: inline-block; transition: transform .14s; font-size: 11px; }
.cr-qa-box[open] > summary .chev { transform: rotate(90deg); }
.cr-qa-list { display: flex; flex-direction: column; gap: 6px; }
.cr-qa-item { background: var(--bg); border: 1px solid var(--line); border-radius: 7px; font-size: 13px; line-height: 1.65; overflow: hidden; }
.cr-qa-item > summary { cursor: pointer; list-style: none; display: flex; align-items: baseline; gap: 6px; padding: 7px 10px; font-weight: 600; color: var(--text); user-select: none; }
.cr-qa-item > summary::-webkit-details-marker { display: none; }
.cr-qa-item > summary:hover { background: color-mix(in srgb, var(--accent-soft) 50%, var(--bg)); }
.cr-qa-item > summary .qb { flex: none; font: 700 10.5px var(--mono); color: #fff; background: var(--accent); padding: 0 5px; border-radius: 4px; }
.cr-qa-item > summary .qt { flex: 1; min-width: 0; white-space: pre-wrap; word-break: break-word; }
.cr-qa-item > summary .at { flex: none; font: 400 11px var(--mono); color: var(--muted); }
.cr-qa-item > summary .ql { flex: none; font: 500 11px var(--font); color: var(--accent); }
.cr-qa-item[open] > summary .ql::after { content: '收起'; }
.cr-qa-item:not([open]) > summary .ql::after { content: '展开'; }
.cr-qa-a { padding: 8px 10px 10px; border-top: 1px solid var(--line); color: var(--text); font-size: 13px; background: var(--panel); }
.cr-qa-a .md > :first-child { margin-top: 0; } .cr-qa-a .md > :last-child { margin-bottom: 0; }
.cr-ask-inline { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.cr-ask-inline .cr-ask-live:empty { display: none; }
.cr-ask-row { display: flex; gap: 6px; align-items: flex-end; }
.cr-ask-row textarea { flex: 1; min-height: 34px; max-height: 160px; resize: vertical; font: inherit; font-size: 13px; line-height: 1.5;
  padding: 6px 9px; border: 1px solid var(--line-2); border-radius: 7px; background: var(--bg); color: var(--text); }
.cr-ask-row textarea:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 18%, transparent); }
.cr-ask-row button { flex: none; }

/* 点击论文全屏高清放大灯箱 */
.cr-lightbox { position: fixed; inset: 0; z-index: 120; background: rgba(15, 14, 12, .84); backdrop-filter: blur(4px);
  display: flex; flex-direction: column; }
.cr-lb-bar { flex: none; display: flex; align-items: center; gap: 10px; padding: 10px 18px; background: rgba(25, 24, 22, .92);
  color: #f4f1ea; border-bottom: 1px solid rgba(255,255,255,.12); font-size: 13px; }
.cr-lb-bar button { background: rgba(255,255,255,.12); color: #fff; border: 1px solid rgba(255,255,255,.18); padding: 4px 10px; border-radius: 6px; cursor: pointer; font-size: 12.5px; }
.cr-lb-bar button:hover { background: var(--accent); border-color: var(--accent); }
.cr-lb-body { flex: 1; overflow: auto; display: flex; justify-content: center; align-items: flex-start; padding: 20px; cursor: zoom-out; }
.cr-lb-body img { background: #fff; border-radius: 6px; box-shadow: 0 12px 48px rgba(0,0,0,.5); transition: width .12s ease; cursor: default; }

/* 纯文本 / 博客全文连续逐段对照视图（同样支持图片展示与中间可拖拽分割线） */
.cr-col-heads { display: grid; grid-template-columns: calc(var(--cr-split, 62%) - 8px) 16px minmax(260px, 1fr);
  padding: 4px 4px 8px; font-size: 12px; font-weight: 600; color: var(--muted); }
.cr-rows { display: flex; flex-direction: column; gap: 14px; }
.cr-row { display: grid; grid-template-columns: calc(var(--cr-split, 62%) - 8px) 16px minmax(260px, 1fr); align-items: stretch;
  padding: 14px 16px; background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius-sm); }
.cr-orig { padding-right: 8px; min-width: 0; }
.cr-phead { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
.cr-orig-txt { font-family: var(--serif); font-size: 15.5px; line-height: 1.85; color: var(--text); white-space: pre-wrap; word-break: break-word; }
.cr-orig-txt img { display: block; max-width: 100%; height: auto; margin: 10px 0; border-radius: 6px; border: 1px solid var(--line); cursor: zoom-in; }

@media (max-width: 960px) {
  .cr-sheet { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .cr-paper-col, .cr-margin-col { position: static; }
  .cr-divider { display: none; }
  .cr-col-heads { display: none; }
  .cr-row { grid-template-columns: minmax(0, 1fr); }
  .cr-orig { padding-right: 0; padding-bottom: 12px; border-right: 0; border-bottom: 1px dashed var(--line); }
  .cr-ask-btn { opacity: 1; }
}
/* 图解：原理长图画廊 + 每节开头的图解缩略条 */
.cr-figs > summary .pl::after { content: '展开图解'; }
.cr-figs[open] > summary .pl::after { content: '收起图解'; }
.cr-fig-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; padding: 14px 16px; }
.cr-fig-card { border: 1px solid var(--line); border-radius: 8px; background: var(--bg); cursor: zoom-in; overflow: hidden; display: flex; flex-direction: column; }
.cr-fig-card:hover { border-color: var(--accent); box-shadow: 0 2px 10px rgba(0,0,0,.08); }
.cr-fig-card img { width: 100%; height: 150px; object-fit: cover; object-position: top; background: #fff; border-bottom: 1px solid var(--line); }
.cr-fig-card .fc-t { padding: 7px 9px 2px; font-size: 13px; font-weight: 600; color: var(--text); }
.cr-fig-card .fc-q { padding: 0 9px 8px; font-size: 11.5px; color: var(--muted); line-height: 1.45; }
.cr-fig-strip { display: flex; gap: 8px; flex-wrap: wrap; margin: 2px 0 10px; }
.cr-fig-chip { display: flex; align-items: center; gap: 8px; border: 1px solid color-mix(in srgb, var(--accent) 40%, var(--line)); border-radius: 8px;
  background: var(--panel); padding: 5px 9px 5px 5px; cursor: zoom-in; max-width: 100%; }
.cr-fig-chip:hover { border-color: var(--accent); }
.cr-fig-chip img { width: 64px; height: 44px; object-fit: cover; object-position: top; border-radius: 4px; border: 1px solid var(--line); background: #fff; }
.cr-fig-chip span { font-size: 12.5px; color: var(--text); }
.cr-fig-chip b { color: var(--accent); margin-right: 4px; }
@media (max-width: 720px) { .cr-fig-grid { grid-template-columns: 1fr 1fr; padding: 10px; gap: 8px; } .cr-fig-card img { height: 110px; } }
`;

const VIS_KEY = 'cr-vis';
const VIEW_KEY = 'cr-view';
const ZOOM_KEY = 'cr-zoom';
const SPLIT_KEY = 'cr-split';
const store = {
  get: (k, def = '') => { try { return localStorage.getItem(k) ?? def; } catch { return def; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* ignore */ } },
};
const loadVis = () => {
  try { return { tr: true, exp: true, ...JSON.parse(store.get(VIS_KEY, '{}')) }; }
  catch { return { tr: true, exp: true }; }
};
const later = new Set();
function poll(key, fn, ms = 3500) {
  if (later.has(key)) return;
  later.add(key);
  setTimeout(() => { later.delete(key); fn(); }, ms);
}

// ---------- 深度学习「精读」Tab 面板 ----------
export function closeReadTab(docs, ctx) {
  const { api, h, toast, ui } = ctx;
  const srcInp = h('input', { placeholder: '文章链接（https://...）或本地 PDF/TXT/MD 路径（如 file:///Users/.../paper.pdf）' });
  const titleInp = h('input', { placeholder: '可选：自定义标题（留空则自动识别）', style: { maxWidth: '280px' } });
  const textArea = h('textarea', { placeholder: '或者直接粘贴文章原文（支持中英文 / Markdown，按空行或 # 标题自动分段分节）…' });
  const submitBtn = h('button.primary', {}, [ui.icon('spark'), '开始精读']);

  const submit = async () => {
    const source = srcInp.value.trim();
    const text = textArea.value.trim();
    const title = titleInp.value.trim();
    if (!source && !text) { toast('请输入链接、本地文件路径，或粘贴文章正文', true); srcInp.focus(); return; }
    submitBtn.disabled = true;
    try {
      const r = await api.post('/api/learn/closereads', { source, text, title });
      toast(r.existing ? '这篇文章已在精读列表，直接打开' : '已提交精读，正在分段解析并生成首节翻译解读');
      location.hash = `#learn/close/${r.id}`;
    } catch (e) {
      toast('提交失败：' + e.message, true);
      submitBtn.disabled = false;
    }
  };
  submitBtn.onclick = submit;
  srcInp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); submit(); } });
  textArea.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submit(); } });

  const form = h('div.card.cr-new', {}, [
    h('div.cr-new-head', {}, [
      h('h4', {}, '新建精读文章'),
      h('span.muted', { style: { fontSize: '12.5px' } }, '全文连续下滑 · 左论文点击放大 · 中间可拖拽调宽 · 右侧定位到具体段落解读'),
    ]),
    h('div.cr-new-row', {}, [srcInp, titleInp, submitBtn]),
    textArea,
  ]);

  const delDoc = async (e, d, card) => {
    e.stopPropagation();
    if (!confirm(`删除精读文章「${d.title || d.source}」？`)) return;
    try { await api.del(`/api/learn/closereads/${d.id}`); card.remove(); toast('已删除'); } catch (err) { toast(err.message, true); }
  };

  const cards = docs.length ? h('div.grid', {}, docs.map((d) => {
    const ready = d.sections_ready || 0;
    const total = d.sections_total || 0;
    const statusTag = d.status === 'ingesting' ? h('span.tag.warn', {}, '解析中')
      : d.status === 'failed' ? h('span.tag.err', {}, '解析失败')
        : h('span.tag.ok', {}, `已精读 ${ready}/${total} 节`);
    const badgeTxt = d.has_pdf ? `PDF 精读 · ${d.pdf_pages || '?'}页` : d.source_type === 'url' ? '网页精读' : '文本精读';
    const card = h('div.card.cr-card', { onclick: () => { location.hash = `#learn/close/${d.id}`; } }, [
      h('div.row', {}, [
        h('span.ln-badge.paper', {}, badgeTxt),
        statusTag,
        h('span.grow'),
        h('span.muted', { style: { fontSize: '12px' } }, (d.created_at || '').slice(0, 10)),
        h('button.ghost.sm.ln-pdel', { title: '删除', onclick: (e) => delDoc(e, d, card) }, ui.icon('trash')),
      ]),
      h('h3', {}, d.title || d.source),
      h('div.sum.clamp3', {}, d.summary || (d.status === 'failed' ? d.error : `共 ${total} 节 · ${d.paras_total || 0} 段 · 点击进入论文精读视图`)),
      h('div.foot', {}, [
        h('button.sm.outline', { onclick: (e) => { e.stopPropagation(); location.hash = `#learn/close/${d.id}`; } }, [ui.icon('doc'), '打开精读']),
        h('span.grow'),
        h('span.muted', { style: { fontSize: '12px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '55%' } }, d.source === 'text' ? '直接粘贴正文' : d.source),
      ]),
    ]);
    return card;
  })) : ui.empty('还没有精读文章', '在上方粘贴链接、本地 PDF 路径或文章正文即可开始逐段对照精读');

  return h('div', {}, [form, cards]);
}

function renderAnnoBlocks(ctx, a, sec, vis, triggerSecGen) {
  const { h, md } = ctx;
  if (!a) {
    if (sec.status === 'generating') return [h('div.cr-empty-anno.dots', {}, '本节后台精读生成中，完成后自动显示')];
    if (sec.status === 'failed') return [h('div.cr-empty-anno', { style: { color: 'var(--err)' } }, `生成失败：${sec.error || '点击重试'}`)];
    return [h('div.cr-empty-anno', {}, [
      '本段尚未生成解读 · ',
      h('a', { href: '#', onclick: (e) => { e.preventDefault(); e.stopPropagation(); triggerSecGen(sec.idx, false); } }, `点击生成「${sec.title.slice(0, 18)}」全部段落解读`),
    ])];
  }
  const blocks = [];
  if (vis.tr && a.translation) {
    const trLine = (a.translation.split('\n').find((l) => l.trim()) || '').replace(/[*_`#]/g, '').trim();
    const trPrev = trLine.length > 42 ? trLine.slice(0, 42) + '…' : trLine;
    blocks.push(h('details.cr-blk.tr', { open: true, onclick: (e) => e.stopPropagation() }, [
      h('summary', {}, [
        h('span.chev', {}, '▸'),
        h('span', { style: { flex: 'none' } }, '译文'),
        trPrev ? h('span.tprev', { title: trLine }, trPrev) : null,
        h('span.tl'),
      ]),
      h('div.cr-blk-body', {}, md(a.translation)),
    ]));
  }
  if (vis.exp && a.explanation) {
    const firstLine = (a.explanation.split('\n').find((l) => l.trim()) || '')
      .replace(/^[-*#>\d.\s]+/, '')
      .replace(/[*_`]/g, '')
      .trim();
    const preview = firstLine.length > 42 ? firstLine.slice(0, 42) + '…' : firstLine;
    blocks.push(h('details.cr-blk.exp', { onclick: (e) => e.stopPropagation() }, [
      h('summary', {}, [
        h('span.chev', {}, '▸'),
        h('span', { style: { flex: 'none' } }, '解读'),
        preview ? h('span.eprev', { title: firstLine }, preview) : null,
        h('span.el'),
      ]),
      h('div.cr-exp-body', {}, md(a.explanation)),
    ]));
  }
  if (!blocks.length) blocks.push(h('div.cr-empty-anno', {}, '当前已隐藏本段右栏内容，请在顶栏打开「译文 / 解读」开关'));
  return blocks;
}

function renderFollowups(ctx, turns, onContinue, { openLast = false } = {}) {
  const { h, md } = ctx;
  if (!turns?.length) return null;
  const itemEls = turns.map((t, idx) => {
    const isOpen = openLast && idx === turns.length - 1;
    return h('details.cr-qa-item', isOpen ? { open: true } : {}, [
      h('summary', {}, [
        h('span.qb', {}, `问${idx + 1}`),
        h('span.qt', {}, t.question),
        t.at ? h('span.at', {}, t.at.slice(5, 16).replace('T', ' ')) : null,
        h('span.ql'),
      ]),
      h('div.cr-qa-a', {}, t.answer ? md(t.answer) : h('div.muted', { style: { fontSize: '12px' } }, '等待回复…')),
    ]);
  });
  const toggleAllBtn = h('button.sm.ghost', {
    onclick: (e) => {
      e.preventDefault();
      e.stopPropagation();
      const anyClosed = itemEls.some((el) => !el.open);
      itemEls.forEach((el) => { el.open = anyClosed; });
      toggleAllBtn.textContent = anyClosed ? '全部收起' : '全部展开';
    },
  }, openLast && turns.length === 1 ? '全部收起' : '全部展开');

  return h('details.cr-qa-box', { open: true, onclick: (e) => e.stopPropagation() }, [
    h('summary', {}, [
      h('span.chev', {}, '▸'),
      h('span', {}, `追问记录（${turns.length}）`),
      h('span.grow'),
      toggleAllBtn,
      h('button.sm.ghost', { onclick: (e) => { e.preventDefault(); e.stopPropagation(); onContinue(e); } }, '继续追问 ↓'),
    ]),
    h('div.cr-qa-list', {}, itemEls),
  ]);
}

// ---------- 点击论文全屏高清放大灯箱 ----------
function openLightbox(h, docId, startPage, totalPages) {
  let pg = startPage;
  let pct = 115;
  const img = h('img', { style: { width: `${pct}%`, maxWidth: 'none' } });
  const pgSpan = h('span', { style: { fontVariantNumeric: 'tabular-nums' } });
  const zmSpan = h('span', { style: { fontVariantNumeric: 'tabular-nums' } });
  const paint = () => {
    img.src = `/api/learn/closereads/${docId}/page/${pg}.png`;
    pgSpan.textContent = `第 ${pg} / ${totalPages} 页`;
    zmSpan.textContent = `${pct}%`;
    img.style.width = `${pct}%`;
  };
  const close = () => {
    document.removeEventListener('keydown', onKey);
    lb.remove();
  };
  const onKey = (e) => {
    if (e.key === 'Escape') close();
    if (e.key === 'ArrowLeft' && pg > 1) { pg--; paint(); }
    if (e.key === 'ArrowRight' && pg < totalPages) { pg++; paint(); }
    if (e.key === '+' || e.key === '=') { pct = Math.min(240, pct + 20); paint(); }
    if (e.key === '-') { pct = Math.max(60, pct - 20); paint(); }
  };
  const body = h('div.cr-lb-body', {
    onclick: (e) => { if (e.target === body) close(); },
  }, [img]);
  const lb = h('div.cr-lightbox', {}, [
    h('div.cr-lb-bar', {}, [
      h('b', {}, '论文原页高清放大'),
      pgSpan,
      h('button', { onclick: () => { if (pg > 1) { pg--; paint(); } } }, '← 上一页'),
      h('button', { onclick: () => { if (pg < totalPages) { pg++; paint(); } } }, '下一页 →'),
      h('span', { style: { flex: 1 } }),
      h('button', { onclick: () => { pct = Math.max(60, pct - 20); paint(); } }, '− 缩小'),
      zmSpan,
      h('button', { onclick: () => { pct = Math.min(240, pct + 20); paint(); } }, '+ 放大'),
      h('button', { onclick: () => { pct = 100; paint(); } }, '100%'),
      h('button', { onclick: () => { pct = 150; paint(); } }, '150%'),
      h('button', { onclick: close }, '关闭 (Esc)'),
    ]),
    body,
  ]);
  document.addEventListener('keydown', onKey);
  paint();
  document.body.append(lb);
}

// ---------- 图解长图灯箱（上一张 / 下一张、缩放） ----------
function openFigLightbox(h, figs, start) {
  let i = start;
  let pct = 100;
  const img = h('img', { style: { maxWidth: 'none' } });
  const title = h('b');
  const zmSpan = h('span', { style: { fontVariantNumeric: 'tabular-nums' } });
  const body = h('div.cr-lb-body', { onclick: (e) => { if (e.target === body) close(); } }, [img]);
  const paint = () => {
    const f = figs[i];
    img.src = f.url;
    img.style.width = `min(${pct * 12}px, ${pct}%)`;
    title.textContent = `图解 ${i + 1} / ${figs.length} · ${f.id} ${f.title}`;
    zmSpan.textContent = `${pct}%`;
    body.scrollTop = 0;
  };
  const step = (d) => { i = (i + d + figs.length) % figs.length; paint(); };
  const close = () => { document.removeEventListener('keydown', onKey); lb.remove(); };
  const onKey = (e) => {
    if (e.key === 'Escape') close();
    if (e.key === 'ArrowLeft') step(-1);
    if (e.key === 'ArrowRight') step(1);
    if (e.key === '+' || e.key === '=') { pct = Math.min(200, pct + 20); paint(); }
    if (e.key === '-') { pct = Math.max(40, pct - 20); paint(); }
  };
  const lb = h('div.cr-lightbox', {}, [
    h('div.cr-lb-bar', {}, [
      title,
      h('button', { onclick: () => step(-1) }, '← 上一张'),
      h('button', { onclick: () => step(1) }, '下一张 →'),
      h('span', { style: { flex: 1 } }),
      h('button', { onclick: () => { pct = Math.max(40, pct - 20); paint(); } }, '− 缩小'),
      zmSpan,
      h('button', { onclick: () => { pct = Math.min(200, pct + 20); paint(); } }, '+ 放大'),
      h('button', { onclick: () => window.open(figs[i].url, '_blank') }, '原图'),
      h('button', { onclick: close }, '关闭 (Esc)'),
    ]),
    body,
  ]);
  document.addEventListener('keydown', onKey);
  paint();
  document.body.append(lb);
}

// ---------- 精读详情页（整篇连续下滑 + 可拖拽分割线 + 点击放大 + 收起式目录） ----------
export async function renderCloseRead(el, ctx, docId, secIdxArg, { back, refresh, watchJob }) {
  const { api, h, toast, ui, openChat } = ctx;
  let doc;
  try { doc = await api.get(`/api/learn/closereads/${docId}/all`); } catch { el.append(back(h, ui), ui.empty('精读文章不存在')); return; }

  const wrap = h('div.cr-wrap');
  el.append(wrap);

  if (doc.status === 'ingesting') {
    wrap.append(back(h, ui, '#learn/closeread', '返回精读列表'),
      ui.pageHead(doc.title || doc.source, '正在提取原文并划分章节与自然段…'),
      h('div.card', {}, h('div.muted.dots', {}, '后台解析中，完成后自动刷新')));
    poll(`cr:doc:${docId}`, refresh, 2500);
    return;
  }
  if (doc.status === 'failed') {
    wrap.append(back(h, ui, '#learn/closeread', '返回精读列表'),
      ui.pageHead(doc.title || doc.source, '解析失败'),
      h('div.card', {}, ui.empty('原文解析失败', doc.error || '请检查链接或文件路径后重试')));
    return;
  }

  const secs = doc.sections || [];
  const generatingSecs = secs.filter((s) => s.status === 'generating');
  if (generatingSecs.length) {
    generatingSecs.forEach((s) => { if (s.job_id) watchJob(ctx, s.job_id, 'running'); });
    poll(`cr:all:${docId}`, refresh, 4000);
  }

  // 初始分割比例（默认 62% 论文 / 38% 评论）
  let splitPct = Math.min(82, Math.max(36, Number(store.get(SPLIT_KEY, '62')) || 62));
  wrap.style.setProperty('--cr-split', `${splitPct}%`);

  const vis = loadVis();
  let viewMode = doc.has_pdf ? (store.get(VIEW_KEY) || 'pdf') : 'text';
  if (!doc.has_pdf) viewMode = 'text';
  let zoomPct = Math.min(160, Math.max(80, Number(store.get(ZOOM_KEY, '100')) || 100));
  wrap.style.setProperty('--cr-zoom', `${zoomPct}%`);

  const triggerSecGen = async (sidx, force = false) => {
    try {
      await api.post(`/api/learn/closereads/${docId}/sections/${sidx}/generate`, { force });
      toast('已加入后台精读队列，完成后自动刷新');
      refresh();
    } catch (e) { toast('生成失败：' + e.message, true); }
  };

  const triggerGenAll = async () => {
    const pending = secs.filter((s) => s.status !== 'ready' && s.status !== 'generating' && s.para_count > 0).length;
    if (!pending) { toast('所有章节均已生成或正在生成中'); return; }
    if (!confirm(`将为剩余 ${pending} 个章节批量启动后台逐段精读生成，继续？`)) return;
    try {
      const r = await api.post(`/api/learn/closereads/${docId}/generate-all`, {});
      toast(`已启动 ${r.started} 个章节的后台精读生成，完成后逐节自动刷新`);
      refresh();
    } catch (e) { toast('批量生成失败：' + e.message, true); }
  };

  let lastAskedKey = null;
  const triggerPrereqsGen = async (force = false) => {
    try {
      await api.post(`/api/learn/closereads/${docId}/prereqs/generate`, { force });
      toast(force ? '正在后台重新生成前置知识与背景脉络…' : '正在后台整理前置知识与背景脉络…');
      refresh();
    } catch (e) { toast('生成失败：' + e.message, true); }
  };

  if (doc.prereqs_status === 'generating') {
    if (doc.prereqs_job) watchJob(ctx, doc.prereqs_job, 'running');
    poll(`cr:pr:${docId}`, refresh, 4000);
  }

  const chatDoc = (sidx = 0, prefill = '', pidx = null, sessionId = null) => {
    if (pidx !== null) lastAskedKey = `${sidx}:${pidx}`;
    openChat({
      module: 'learn',
      ref: pidx !== null ? `learn:close:${docId}:sec:${sidx}:p:${pidx}` : `learn:close:${docId}:sec:${sidx}`,
      title: '精读追问：' + (doc.title || '').slice(0, 18),
      prefill,
      ...(sessionId ? { sessionId } : {}),
    });
  };
  let followups = doc.followups || {};
  const qaSlots = new Map(); // key -> { slot, badge, askBtn, asker, sec, para, pg }

  const paraIntro = (s, p, pg) => `请帮我更深入讲一下「${s.title}」第 P${p.idx + 1} 段${pg ? `（第 ${pg} 页）` : ''}：\n\n> ${p.text.slice(0, 360)}${p.text.length > 360 ? '…' : ''}\n\n`;
  const paintSlot = (key, openLast = false) => {
    const info = qaSlots.get(key);
    if (!info) return;
    const turns = followups[key] || [];
    const box = renderFollowups(ctx, turns, () => info.asker.focus(), { openLast });
    info.slot.replaceChildren(...(box ? [box] : []));
    if (info.badge) {
      info.badge.hidden = !turns.length;
      info.badge.textContent = turns.length ? `追问 ${turns.length}` : '';
    }
    if (info.askBtn) info.askBtn.replaceChildren(ui.icon('chat'), turns.length ? '继续追问' : '追问');
  };
  const makeAsker = (key, s, p, pg) => {
    const live = h('div.cr-ask-live');
    const ta = h('textarea', { rows: 1, placeholder: '就这段继续追问，Enter 发送 · Shift+Enter 换行（留空直接发送＝讲深一点）' });
    let busy = false, sid = null;
    const sendBtn = h('button.sm.primary', {}, '发送');
    const send = async () => {
      if (busy) { if (sid) fetch(`/api/chat/stop/${sid}`, { method: 'POST' }).catch(() => {}); return; }
      const q = ta.value.trim();
      const turns = followups[key] || [];
      sid = turns.length ? turns[turns.length - 1].session_id : null;
      const message = sid ? (q || '请再讲深一点') : paraIntro(s, p, pg) + q;
      busy = true; ta.value = ''; ta.disabled = true; sendBtn.textContent = '停止';
      const body = h('div.cr-qa-a', {}, h('span.dots.muted', {}, '思考中'));
      live.replaceChildren(h('div.cr-qa-item', {}, [
        h('div', { style: { display: 'flex', gap: '6px', padding: '7px 10px', fontWeight: 600 } }, [h('span.qb', { style: { font: '700 10.5px var(--mono)', color: '#fff', background: 'var(--accent)', padding: '0 5px', borderRadius: '4px' } }, `问${turns.length + 1}`), h('span', { style: { whiteSpace: 'pre-wrap' } }, q || '请更深入讲一下这一段')]),
        body,
      ]));
      try {
        const r = await fetch('/api/chat/learn', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message, session_id: sid, ref: `learn:close:${docId}:sec:${s.idx}:p:${p.idx}`, engine: '', images: [] }),
        });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || '发送失败');
        const reader = r.body.getReader();
        const dec = new TextDecoder();
        let buf = '', cur = '';
        const texts = [];
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let i;
          while ((i = buf.indexOf('\n\n')) >= 0) {
            const line = buf.slice(0, i); buf = buf.slice(i + 2);
            if (!line.startsWith('data: ')) continue;
            const ev = JSON.parse(line.slice(6));
            if (ev.type === 'meta') sid = ev.session_id;
            else if (ev.type === 'delta') { cur += ev.text; body.replaceChildren(ctx.md([...texts, cur].join('\n\n'))); }
            else if (ev.type === 'text') { cur = ''; texts.push(ev.text); body.replaceChildren(ctx.md(texts.join('\n\n'))); }
            else if (ev.type === 'done' && ev.text) body.replaceChildren(ctx.md(ev.text));
            else if (ev.type === 'error' || ev.type === 'engine') body.append(h('div.muted', { style: { fontSize: '12px' } }, ev.text));
          }
        }
        const fresh = await api.get(`/api/learn/closereads/${docId}/all`);
        followups = fresh.followups || {};
        live.replaceChildren();
        paintSlot(key, true);
      } catch (e) {
        body.replaceChildren('出错：' + e.message);
        if (!ta.value) ta.value = q;
      } finally {
        busy = false; ta.disabled = false; sendBtn.textContent = '发送';
      }
    };
    sendBtn.onclick = (e) => { e.stopPropagation(); send(); };
    ta.onkeydown = (e) => {
      e.stopPropagation();
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
    };
    const el = h('div.cr-ask-inline', { onclick: (e) => e.stopPropagation() }, [live, h('div.cr-ask-row', {}, [ta, sendBtn])]);
    return { el, focus: () => { ta.scrollIntoView({ behavior: 'smooth', block: 'center' }); ta.focus({ preventScroll: true }); } };
  };
  let highlightKeyFn = null;

  // 追问回复结束后：原地局部更新该段追问记录（不重绘 PDF 原页、不丢失滚动位置），并自动定位高亮到刚追问的那一段
  window.__crRefreshFollowups = (detail) => {
    if (!wrap.isConnected) { window.__crRefreshFollowups = null; return false; }
    (async () => {
      let fresh;
      try { fresh = await api.get(`/api/learn/closereads/${docId}/all`); } catch { return; }
      followups = fresh.followups || {};
      let focusKey = lastAskedKey;
      const m = (detail?.ref || '').match(/^learn:close:\d+:sec:(\d+):p:(\d+)$/);
      if (m) focusKey = `${m[1]}:${m[2]}`;

      for (const k of qaSlots.keys()) paintSlot(k, k === focusKey);

      if (focusKey && qaSlots.has(focusKey)) {
        highlightKeyFn?.(focusKey);
        const target = qaSlots.get(focusKey).slot.lastElementChild || qaSlots.get(focusKey).card;
        target?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    })();
    return true;
  };

  // 页面锚点映射（用于目录跳转）
  const pageElMap = new Map();
  const secElMap = new Map();

  // 收起式目录浮层（默认收起，点章节平滑滚到对应页）
  const tocPop = h('div.cr-toc-pop', { hidden: true }, secs.map((s) => {
    const pRange = s.pages?.length
      ? (s.pages.length === 1 ? `p.${s.pages[0]}` : `p.${s.pages[0]}-${s.pages[s.pages.length - 1]}`)
      : `${s.para_count}段`;
    return h('a', {
      onclick: () => {
        tocPop.hidden = true;
        tocBtn.classList.remove('on');
        const target = (s.pages?.[0] && pageElMap.get(s.pages[0])) || secElMap.get(s.idx);
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      },
    }, [
      h('span.cr-dot' + (s.status ? '.' + s.status : '')),
      h('span.sec-t', {}, s.title),
      h('span.sec-n', {}, pRange),
    ]);
  }));
  const tocBtn = h('button.cr-toc-btn', {
    onclick: (e) => { e.stopPropagation(); tocPop.hidden = !tocPop.hidden; tocBtn.classList.toggle('on', !tocPop.hidden); },
  }, [`目录 (${secs.length}节) ▾`]);
  const closeTocOutside = (e) => {
    if (!tocPop.isConnected) { document.removeEventListener('click', closeTocOutside); return; }
    if (!tocPop.hidden && !e.target.closest('.cr-toc-wrap')) { tocPop.hidden = true; tocBtn.classList.remove('on'); }
  };
  document.addEventListener('click', closeTocOutside);

  const zoomLabel = h('span', {}, `${zoomPct}%`);
  const setZoom = (next) => {
    zoomPct = Math.min(160, Math.max(80, next));
    store.set(ZOOM_KEY, String(zoomPct));
    zoomLabel.textContent = `${zoomPct}%`;
    wrap.style.setProperty('--cr-zoom', `${zoomPct}%`);
  };
  const zoomBox = h('div.cr-zoom', { title: '缩放左侧论文原页（也可直接点击论文任意页全屏放大）' }, [
    h('button', { onclick: () => setZoom(zoomPct - 15) }, '−'),
    zoomLabel,
    h('button', { onclick: () => setZoom(zoomPct + 15) }, '+'),
  ]);

  const modeBar = h('div.cr-modes');
  const toggleBar = h('div.cr-toggles');
  const stageHost = h('div.cr-stage');
  const TOGS = [['tr', '译文'], ['exp', '解读']];

  // 分割线拖拽逻辑
  const startResize = (e) => {
    e.preventDefault();
    document.body.classList.add('cr-dragging');
    const rect = stageHost.getBoundingClientRect();
    const onMove = (ev) => {
      const clientX = ev.touches ? ev.touches[0].clientX : ev.clientX;
      const pct = ((clientX - rect.left) / rect.width) * 100;
      splitPct = Math.min(82, Math.max(36, Math.round(pct * 10) / 10));
      wrap.style.setProperty('--cr-split', `${splitPct}%`);
    };
    const onUp = () => {
      document.body.classList.remove('cr-dragging');
      store.set(SPLIT_KEY, String(splitPct));
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      window.removeEventListener('touchmove', onMove);
      window.removeEventListener('touchend', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    window.addEventListener('touchmove', onMove, { passive: true });
    window.addEventListener('touchend', onUp);
  };

  const pendingCount = secs.filter((s) => s.status !== 'ready' && s.status !== 'generating' && s.para_count > 0).length;

  const paintControls = () => {
    zoomBox.style.display = (doc.has_pdf && viewMode === 'pdf') ? '' : 'none';
    if (doc.has_pdf) {
      modeBar.style.display = '';
      modeBar.replaceChildren(
        h('button' + (viewMode === 'pdf' ? '.on' : ''), { onclick: () => { viewMode = 'pdf'; store.set(VIEW_KEY, 'pdf'); paintControls(); paintStage(); } }, '论文 PDF'),
        h('button' + (viewMode === 'text' ? '.on' : ''), { onclick: () => { viewMode = 'text'; store.set(VIEW_KEY, 'text'); paintControls(); paintStage(); } }, '纯文本'),
      );
    } else {
      modeBar.style.display = 'none';
    }
    toggleBar.replaceChildren(
      ...TOGS.map(([k, label]) => h('button.cr-tog' + (vis[k] ? '.on' : ''), {
        onclick: () => { vis[k] = !vis[k]; store.set(VIS_KEY, JSON.stringify(vis)); paintControls(); paintStage(); },
      }, label)),
    );
  };

  // ---------- 前置知识与背景脉络面板（位于正文第 1 页上方） ----------
  const prData = doc.prereqs && Array.isArray(doc.prereqs.chapters) ? doc.prereqs : null;
  const prChapters = prData?.chapters || [];
  const prTotalConcepts = prChapters.reduce((sum, ch) => sum + (ch.concepts?.length || 0), 0);
  let activePrTab = 0; // 0..N-1 单章，-1 全部章节
  const prBody = h('div.cr-pr-body');
  const prPanel = h('details.cr-prereq', prData ? {} : {}, [
    h('summary', {}, [
      h('span.chev', {}, '▸'),
      h('b', {}, '前置知识与背景脉络（按章节顺序）'),
      prData ? h('span.tag.ok', { style: { fontSize: '11px' } }, `${prChapters.length} 章 · ${prTotalConcepts} 个核心概念`)
        : doc.prereqs_status === 'generating' ? h('span.tag.warn.dots', { style: { fontSize: '11px' } }, '后台整理中')
          : h('span.tag.gray', { style: { fontSize: '11px' } }, '未生成'),
      h('span.grow'),
      doc.prereqs_status !== 'generating'
        ? h('button.sm.ghost', { onclick: (e) => { e.preventDefault(); e.stopPropagation(); triggerPrereqsGen(!!prData); } }, prData ? '重新生成' : '生成前置知识')
        : null,
      h('span.pl'),
    ]),
    prBody,
  ]);

  const figs = doc.figures || [];
  const figStrip = (secIdx) => {
    const list = figs.map((f, k) => [f, k]).filter(([f]) => (f.sec_idx || []).includes(secIdx));
    return list.length ? h('div.cr-fig-strip', {}, list.map(([f, k]) => h('div.cr-fig-chip', {
      title: f.q, onclick: (ev) => { ev.stopPropagation(); openFigLightbox(h, figs, k); },
    }, [h('img', { src: f.url, loading: 'lazy', alt: f.title }), h('span', {}, [h('b', {}, `图解 ${f.id}`), f.title])]))) : null;
  };
  const figPanel = figs.length ? h('details.cr-prereq.cr-figs', {}, [
    h('summary', {}, [
      h('span.chev', {}, '▸'),
      h('b', {}, '图解：一张图看懂一个机制'),
      h('span.tag.ok', { style: { fontSize: '11px' } }, `${figs.length} 张原理长图`),
      h('span.grow'),
      h('span.pl'),
    ]),
    h('div.cr-fig-grid', {}, figs.map((f, k) => h('div.cr-fig-card', { title: '点击放大', onclick: () => openFigLightbox(h, figs, k) }, [
      h('img', { src: f.url, loading: 'lazy', alt: f.title }),
      h('div.fc-t', {}, `${f.id} · ${f.title}`),
      h('div.fc-q', {}, f.q),
    ]))),
  ]) : null;

  const paintPrereqs = () => {
    if (doc.prereqs_status === 'generating') {
      prBody.replaceChildren(h('div.muted.dots', { style: { padding: '8px 0' } }, '正在深入梳理全文按章节顺序的前置知识、痛点与演进脉络…'));
      return;
    }
    if (!prData) {
      prBody.replaceChildren(h('div.muted', { style: { padding: '6px 0' } }, [
        '尚未生成本文的前置知识与背景脉络 · ',
        h('a', { href: '#', onclick: (e) => { e.preventDefault(); triggerPrereqsGen(false); } }, '点击立即按章节顺序生成'),
      ]));
      return;
    }
    const tabsEl = h('div.cr-pr-tabs', {}, [
      ...prChapters.map((ch, i) => h('button.cr-pr-tab' + (activePrTab === i ? '.on' : ''), {
        onclick: () => { activePrTab = i; paintPrereqs(); },
      }, `${ch.chapter} (${ch.concepts?.length || 0})`)),
      h('button.cr-pr-tab' + (activePrTab === -1 ? '.on' : ''), {
        onclick: () => { activePrTab = -1; paintPrereqs(); },
      }, '查看全部章节'),
    ]);

    const shownChapters = activePrTab === -1 ? prChapters : [prChapters[activePrTab]].filter(Boolean);
    const chNodes = shownChapters.map((ch) => {
      const jumpChapter = () => {
        const s = secs.find((x) => x.idx === Number(ch.sec_idx));
        const target = (s?.pages?.[0] && pageElMap.get(s.pages[0])) || secElMap.get(Number(ch.sec_idx));
        if (target) {
          prPanel.open = false;
          target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      };
      const items = (ch.concepts || []).map((c, ci) => h('details.cr-pr-item', { open: true }, [
        h('summary', {}, [
          h('span.num', {}, `#${ci + 1}`),
          h('span.cname', {}, c.name),
          h('button.sm.ghost', {
            title: '向右侧 Agent 深入追问这个前置概念',
            onclick: (e) => {
              e.preventDefault();
              e.stopPropagation();
              chatDoc(Number(ch.sec_idx) || 0, `关于前置知识「${c.name}」，请再结合本文帮我讲透一点：\n`);
            },
          }, [ui.icon('chat'), '追问']),
          h('span.ctog'),
        ]),
        h('div.cr-pr-cols', {}, c.mechanism || c.example || c.pain_and_how ? [
          c.what ? h('div.cr-pr-col.what', {}, [h('div.clbl', {}, '① 核心原理与公式'), ctx.md(c.what)]) : null,
          c.mechanism ? h('div.cr-pr-col.mech', {}, [h('div.clbl', {}, '② 具体做法与流程'), ctx.md(c.mechanism)]) : null,
          c.example ? h('div.cr-pr-col.ex', {}, [h('div.clbl', {}, '③ 数值算例 / 直观例子'), ctx.md(c.example)]) : null,
          c.pain_and_how ? h('div.cr-pr-col.how', {}, [h('div.clbl', {}, '④ 痛点、相关工作 & 本文怎么改'), ctx.md(c.pain_and_how)]) : null,
        ].filter(Boolean) : [
          h('div.cr-pr-col.what', {}, [h('div.clbl', {}, '① 是什么 & 怎么算'), ctx.md(c.what || '')]),
          h('div.cr-pr-col.pain', {}, [h('div.clbl', {}, '② 来龙去脉、相关工作与痛点'), ctx.md(c.pain || '')]),
          h('div.cr-pr-col.how', {}, [h('div.clbl', {}, '③ 本文怎么改 & 读正文重点'), ctx.md(c.how_used || '')]),
        ]),
      ]));
      return h('div.cr-pr-ch', {}, [
        h('div.cr-pr-ch-head', {}, [
          h('h3', {}, ch.chapter),
          ch.pages ? h('span.muted', { style: { fontSize: '12px', fontFamily: 'var(--mono)' } }, ch.pages) : null,
          h('span.grow'),
          ch.sec_idx !== undefined ? h('button.sm.outline', { onclick: jumpChapter }, '跳到本章原文 →') : null,
        ]),
        h('div.cr-pr-grid', {}, items),
      ]);
    });

    prBody.replaceChildren(
      prData.overview ? h('div.cr-pr-ov', {}, ctx.md(prData.overview)) : null,
      tabsEl,
      ...chNodes,
    );
  };
  paintPrereqs();

  wrap.append(h('div.cr-topbar', {}, [
    h('a.cr-back-btn', { href: '#learn/closeread', title: '返回精读列表' }, [ui.icon('arrow'), '精读']),
    h('div.cr-toc-wrap', {}, [tocBtn, tocPop]),
    h('button.cr-toc-btn', {
      title: '展开/跳转到顶部的按章节前置知识与背景脉络',
      onclick: () => { prPanel.open = true; prPanel.scrollIntoView({ behavior: 'smooth', block: 'start' }); },
    }, `前置知识${prTotalConcepts ? ` (${prTotalConcepts})` : ''}`),
    figPanel ? h('button.cr-toc-btn', {
      title: '展开全部图解（原理长图）',
      onclick: () => { figPanel.open = true; figPanel.scrollIntoView({ behavior: 'smooth', block: 'start' }); },
    }, `图解 (${figs.length})`) : null,
    h('span.cr-title-inline', { title: doc.title }, doc.title),
    h('span.cr-sep'),
    modeBar,
    zoomBox,
    h('span.cr-sep'),
    toggleBar,
    h('span.grow'),
    generatingSecs.length ? h('span.tag.warn.dots', {}, `${generatingSecs.length} 节生成中`) : null,
    pendingCount > 0 ? h('button.sm.outline', { title: `还有 ${pendingCount} 节未生成精读，点击批量后台生成`, onclick: triggerGenAll }, [ui.icon('spark'), `生成全文 (${pendingCount}节)`]) : null,
    doc.has_pdf ? h('button.sm.ghost', { onclick: () => window.open(`/api/learn/closereads/${docId}/pdf`, '_blank') }, '原PDF') : null,
    h('button.sm.primary', { onclick: () => chatDoc(0) }, [ui.icon('chat'), '追问']),
  ]), prPanel, figPanel || '');

  const paintStage = () => {
    pageElMap.clear();
    secElMap.clear();
    qaSlots.clear();
    highlightKeyFn = null;

    // ---------- 模式 A：整篇论文 PDF 连续下滑 + 可拖拽分割线 + 点击放大 + 右侧段落精准锚定 ----------
    if (viewMode === 'pdf' && doc.has_pdf) {
      const totalPages = doc.pdf_pages || 1;
      // 把全文所有章节的段落按页码归组，保留所属 section 与全局唯一 key
      const pageToEntries = new Map();
      let maxBodyPage = 1;
      for (const s of secs) {
        const annoMap = new Map((s.annotations || []).map((a) => [Number(a.idx), a]));
        for (const p of (s.paragraphs || [])) {
          const pg = Number(p.page) || 1;
          if (pg > maxBodyPage) maxBodyPage = pg;
          if (!pageToEntries.has(pg)) pageToEntries.set(pg, []);
          pageToEntries.get(pg).push({ sec: s, para: p, anno: annoMap.get(Number(p.idx)), key: `${s.idx}:${p.idx}` });
        }
      }
      const lastPage = Math.min(totalPages, Math.max(maxBodyPage, 1));
      const pageList = Array.from({ length: lastPage }, (_, i) => i + 1);

      const bandEls = new Map();
      const cardEls = new Map();
      let activeKey = null;

      const setActive = (key, scrollTarget = null) => {
        if (activeKey && activeKey !== key) {
          bandEls.get(activeKey)?.classList.remove('active');
          cardEls.get(activeKey)?.classList.remove('active');
        }
        activeKey = key;
        bandEls.get(key)?.classList.add('active');
        cardEls.get(key)?.classList.add('active');
        if (scrollTarget === 'card') cardEls.get(key)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        if (scrollTarget === 'band') bandEls.get(key)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      };
      highlightKeyFn = (key) => setActive(key);

      const seenSecBanner = new Set();
      const sheets = pageList.map((pg) => {
        const entries = pageToEntries.get(pg) || [];
        const img = h('img', {
          src: `/api/learn/closereads/${docId}/page/${pg}.png`,
          alt: `第 ${pg} 页`,
          title: '点击全屏高清放大查看',
          loading: pg <= 3 ? 'eager' : 'lazy',
          onclick: () => openLightbox(h, docId, pg, totalPages),
        });

        const overlays = entries.filter((e) => e.para.bbox).map((e) => {
          const topPct = (e.para.bbox.top * 100).toFixed(2);
          const heightPct = Math.max(2.6, (e.para.bbox.bottom - e.para.bbox.top) * 100).toFixed(2);
          const band = h('div.cr-hl-band', {
            style: { top: `${topPct}%`, height: `${heightPct}%` },
            title: `P${e.para.idx + 1} · 点击定位右侧解读`,
            onmouseenter: () => setActive(e.key),
            onclick: (ev) => { ev.stopPropagation(); setActive(e.key, 'card'); },
          }, [h('span.cr-hl-tag', {}, `P${e.para.idx + 1}`)]);
          bandEls.set(e.key, band);
          return band;
        });

        const paperCol = h('div.cr-paper-col', {}, [
          h('div.cr-paper-frame', {}, [
            h('div.cr-paper-pgbar', {}, [
              h('span', {}, `第 ${pg} / ${totalPages} 页`),
              h('span.pg-zoom-hint', { onclick: () => openLightbox(h, docId, pg, totalPages) }, '点击原页全屏放大 ⤢'),
            ]),
            h('div.cr-paper-canvas', {}, [img, ...overlays]),
          ]),
        ]);

        const divider = h('div.cr-divider', {
          title: '左右拖动调整论文与评论宽度',
          onmousedown: startResize,
          ontouchstart: startResize,
        });

        const marginItems = [];
        if (entries.length) {
          entries.forEach((e, k) => {
            const { sec: s, para: p, anno: a, key } = e;
            // 每当本页首次出现新章节，插入简洁章节条（带单节生成/重生成按钮）
            if (!seenSecBanner.has(s.idx)) {
              seenSecBanner.add(s.idx);
              const banner = h('div.cr-sec-banner', {}, [
                h('b', {}, s.title),
                s.status === 'generating' ? h('span.tag.warn.dots', {}, '生成中')
                  : h('button.sm.ghost', {
                    onclick: (ev) => { ev.stopPropagation(); triggerSecGen(s.idx, s.status === 'ready'); },
                  }, s.status === 'ready' ? '重生成本节' : `生成本节 (${s.para_count}段)`),
              ]);
              secElMap.set(s.idx, banner);
              marginItems.push(banner);
              const strip = figStrip(s.idx);
              if (strip) marginItems.push(strip);
            }
            const pTurns = followups[key] || [];
            const asker = makeAsker(key, s, p, pg);
            const askPara = (ev) => { ev?.stopPropagation?.(); asker.focus(); };
            const snippet = p.text.length > 90 ? p.text.slice(0, 90) + '…' : p.text;
            const topOffset = k === 0 && marginItems.length === 0 && p.bbox && p.bbox.top > 0.14
              ? `${Math.round(Math.min(p.bbox.top * 420, 160))}px` : '0px';
            const badgeEl = h('span.tag.ok', { hidden: !pTurns.length, style: { fontSize: '10.5px', padding: '0 6px' } }, pTurns.length ? `追问 ${pTurns.length}` : '');
            const askBtn = h('button.ghost.sm.cr-ask-btn', { title: '在这段解读下方直接追问', onclick: askPara }, [ui.icon('chat'), pTurns.length ? '继续追问' : '追问']);
            const qaBox = renderFollowups(ctx, pTurns, askPara);
            const qaSlot = h('div.cr-qa-slot', {}, qaBox ? [qaBox] : []);
            const card = h('div.cr-mcard', {
              style: { marginTop: topOffset },
              onmouseenter: () => setActive(key),
              onclick: (ev) => {
                if (ev.target.closest('summary, a, button, .cr-qa-box, .cr-ask-inline')) return;
                setActive(key, 'band');
              },
            }, [
              h('div.cr-mcard-head', {}, [
                h('span.cr-pnum', {}, `P${p.idx + 1}`),
                h('span.cr-loc-hint', {}, p.bbox ? `第 ${pg} 页 · 对应左图高亮段` : `第 ${pg} 页`),
                badgeEl,
                h('span.grow'),
                askBtn,
              ]),
              h('details.cr-quote', {}, [
                h('summary', {}, [h('span.qt', {}, snippet), h('span.ql', {}, '原文')]),
                h('div.qfull', {}, p.text),
              ]),
              h('div.cr-anno', {}, renderAnnoBlocks(ctx, a, s, vis, triggerSecGen)),
              qaSlot,
              asker.el,
            ]);
            cardEls.set(key, card);
            qaSlots.set(key, { slot: qaSlot, badge: badgeEl, askBtn, asker, card, sec: s, para: p, pg });
            marginItems.push(card);
          });
        } else {
          marginItems.push(h('div.cr-margin-note', {}, `第 ${pg} 页为目录、图表或跨页插图页，继续向下滑动阅读正文与精读。`));
        }

        const sheet = h('div.cr-sheet', {}, [paperCol, divider, h('div.cr-margin-col', {}, marginItems)]);
        pageElMap.set(pg, sheet);
        return sheet;
      });

      stageHost.replaceChildren(h('div.cr-sheet-list', {}, sheets));

      // 如果路由指定了某个章节，自动滚过去
      if (Number.isInteger(secIdxArg)) {
        const s = secs.find((x) => x.idx === secIdxArg);
        const target = (s?.pages?.[0] && pageElMap.get(s.pages[0])) || secElMap.get(secIdxArg);
        if (target) setTimeout(() => target.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
      }
      return;
    }

    // ---------- 模式 B：纯文本全文连续逐段对照视图 ----------
    const allNodes = [];
    for (const s of secs) {
      const annoMap = new Map((s.annotations || []).map((a) => [Number(a.idx), a]));
      const secHead = h('div.cr-sec-banner', { style: { marginTop: '14px', marginBottom: '8px' } }, [
        h('b', { style: { fontSize: '16px' } }, s.title),
        s.status === 'generating' ? h('span.tag.warn.dots', {}, '生成中')
          : h('button.sm.outline', { onclick: () => triggerSecGen(s.idx, s.status === 'ready') }, s.status === 'ready' ? '重新生成本节' : `生成本节 (${s.para_count}段)`),
      ]);
      secElMap.set(s.idx, secHead);
      allNodes.push(secHead);
      const strip = figStrip(s.idx);
      if (strip) allNodes.push(strip);
      for (const p of (s.paragraphs || [])) {
        const a = annoMap.get(Number(p.idx));
        const key = `${s.idx}:${p.idx}`;
        const pTurns = followups[key] || [];
        const asker = makeAsker(key, s, p, p.page || null);
        const askPara = () => asker.focus();
        const hasMdImg = /!\[[^\]]*\]\(https?:\/\/[^)]+\)/.test(p.text);
        const origBody = hasMdImg ? ctx.md(p.text) : h('div.cr-orig-txt', {}, p.text);
        if (hasMdImg) {
          origBody.classList.add('cr-orig-txt');
          origBody.querySelectorAll('img').forEach((im) => {
            im.onclick = () => window.open(im.src, '_blank');
          });
        }
        const askBtn = h('button.ghost.sm.cr-ask-btn', { title: '在这段解读下方直接追问', onclick: askPara }, [ui.icon('chat'), pTurns.length ? '继续追问' : '追问本段']);
        const origEl = h('div.cr-orig', {}, [
          h('div.cr-phead', {}, [
            h('span', { style: { display: 'inline-flex', gap: '6px', alignItems: 'center' } }, [
              h('span.cr-pnum', {}, `P${p.idx + 1}`),
              p.page ? h('span.muted', { style: { fontSize: '11.5px' } }, `第 ${p.page} 页`) : null,
            ]),
            askBtn,
          ]),
          annotate(ctx, origBody, {
            doc: `learn:close:${docId}:sec:${s.idx}`, title: `${doc.title} · ${s.title}`, link: `#learn/close/${docId}/sec/${s.idx}`, source: p.text,
          }),
        ]);
        const divider = h('div.cr-divider', { title: '左右拖动调整原文与评论宽度', onmousedown: startResize, ontouchstart: startResize });
        const qaBox = renderFollowups(ctx, pTurns, askPara);
        const qaSlot = h('div.cr-qa-slot', {}, qaBox ? [qaBox] : []);
        const rowEl = h('div.cr-row', {}, [origEl, divider, h('div.cr-anno', { style: { paddingLeft: '6px' } }, [...renderAnnoBlocks(ctx, a, s, vis, triggerSecGen), qaSlot, asker.el])]);
        qaSlots.set(key, { slot: qaSlot, badge: null, askBtn, asker, card: rowEl, sec: s, para: p, pg: p.page || 1 });
        allNodes.push(rowEl);
      }
    }
    stageHost.replaceChildren(
      h('div.cr-col-heads', {}, [h('span', {}, '原文 Original（含插图）'), h('span'), h('span', {}, '逐段翻译 · 解读 · 背景 · 例子')]),
      h('div.cr-rows', {}, allNodes),
    );
  };

  paintControls();
  paintStage();
  wrap.append(stageHost);
}

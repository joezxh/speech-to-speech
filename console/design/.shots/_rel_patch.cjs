/* Rel-view prototype patcher: byte-level edits, keeps the original file intact.
   Usage: node _rel_patch.cjs <html-path> <i18n-json-path> */
const fs = require('fs');

const target = process.argv[2];
const i18nFile = process.argv[3];
let html = fs.readFileSync(target, 'utf8');
const dict = JSON.parse(fs.readFileSync(i18nFile, 'utf8'));

function must(needle, label) {
  const n = html.split(needle).length - 1;
  if (n !== 1) {
    console.error('ANCHOR NOT UNIQUE (' + n + '): ' + label);
    process.exit(2);
  }
}
function insertAfter(needle, payload, label) {
  must(needle, label);
  html = html.replace(needle, needle + '\n' + payload);
}
function insertBefore(needle, payload, label) {
  must(needle, label);
  html = html.replace(needle, payload + '\n' + needle);
}
function replaceOnce(needle, payload, label) {
  must(needle, label);
  html = html.replace(needle, payload);
}

/* ------------------------------------------------------------------ CSS */
const CSS = [
  '  /* machine relation view (design 2026-12-03): filters, badges, row panel, drawer */',
  '  .rel-filters { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 0 0 14px; }',
  '  .rel-filters select, .rel-filters input[type=search] {',
  '    background: var(--surface-2); border: 1px solid var(--border-strong); color: var(--text);',
  '    font: inherit; font-size: 12.5px; border-radius: var(--radius-sm); padding: 5px 9px; outline: none; }',
  '  .rel-filters select:focus, .rel-filters input[type=search]:focus { border-color: var(--accent); }',
  '  .rel-filters label { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }',
  '  .rel-badges { display: flex; gap: 5px; flex-wrap: wrap; }',
  '  .rel-badge { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px;',
  '    font-size: 11px; border: 1px solid var(--border-strong); background: var(--surface-2); color: var(--muted); cursor: help; }',
  '  .rel-badge.unregistered { color: var(--orange); border-color: rgba(240,160,92,.4); background: rgba(240,160,92,.1); }',
  '  .rel-badge.snapshot_offline, .rel-badge.snapshot_unknown { color: var(--faint); background: var(--surface-3); }',
  '  .rel-badge.snapshot_stale { color: var(--warning); border-color: rgba(232,179,57,.4); background: rgba(232,179,57,.1); }',
  '  .rel-badge.pipeline_drift, .rel-badge.config_drift { color: var(--orange); border-color: rgba(240,160,92,.45); background: rgba(240,160,92,.12); }',
  '  .rel-badge.config_pending { color: var(--warning); border-color: rgba(232,179,57,.45); background: rgba(232,179,57,.12); }',
  '  .rel-badge.service_unverified { color: var(--cyan); border-color: rgba(34,211,238,.4); background: rgba(34,211,238,.1); }',
  '  .rel-badge.model_unlinked { color: var(--purple); border-color: rgba(167,139,250,.4); background: rgba(167,139,250,.1); }',
  '  .rel-badge.pending { animation: relPulse 1.1s ease-out 1; }',
  '  @keyframes relPulse { 0% { box-shadow: 0 0 0 0 rgba(232,179,57,.5); } 100% { box-shadow: 0 0 0 7px rgba(232,179,57,0); } }',
  '  .rel-sum { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: 0 0 14px; }',
  '  .rel-sum > div { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-md); padding: 11px 13px; }',
  '  .rel-sum .label { font-size: 11.5px; color: var(--muted); }',
  '  .rel-sum .value { font-size: 20px; font-weight: 680; margin-top: 3px; font-variant-numeric: tabular-nums; }',
  '  .rel-sum .sub { font-size: 11px; color: var(--faint); margin-top: 3px; }',
  '  .rel-panel { border-top: 1px solid var(--border); background: var(--surface-2); }',
  '  .rel-panel-in { padding: 12px 14px; display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }',
  '  .rel-box { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 10px 12px; }',
  '  .rel-box h5 { margin: 0 0 8px; font-size: 11.5px; letter-spacing: .06em; text-transform: uppercase; color: var(--faint); }',
  '  .rel-box .kv { font-size: 12.5px; gap: 4px 12px; }',
  '  .rel-box .kv dt { color: var(--muted); }',
  '  .rel-note { font-size: 11.5px; color: var(--faint); margin: 6px 0 0; }',
  '  .rel-warn { font-size: 11.5px; color: var(--warning); background: rgba(232,179,57,.08); border: 1px solid rgba(232,179,57,.32);',
  '    border-radius: var(--radius-sm); padding: 7px 10px; margin: 0 0 10px; }',
  '  .sheet-mask { position: fixed; inset: 0; background: rgba(5,8,18,.55); backdrop-filter: blur(2px); z-index: 40;',
  '    opacity: 0; pointer-events: none; transition: opacity .22s cubic-bezier(.22,1,.36,1); }',
  '  .sheet-mask.show { opacity: 1; pointer-events: auto; }',
  '  .sheet { position: fixed; top: 0; right: 0; bottom: 0; width: min(920px, 78vw); background: var(--surface);',
  '    border-left: 1px solid var(--border-strong); z-index: 41; display: flex; flex-direction: column;',
  '    transform: translateX(24px); opacity: 0; pointer-events: none;',
  '    transition: transform .22s cubic-bezier(.22,1,.36,1), opacity .22s ease; box-shadow: -24px 0 60px rgba(0,0,0,.45); }',
  '  .sheet.show { transform: none; opacity: 1; pointer-events: auto; }',
  '  .sheet-head { display: flex; align-items: center; gap: 12px; padding: 14px 18px; border-bottom: 1px solid var(--border); }',
  '  .sheet-head h3 { margin: 0; font-size: 15px; }',
  '  .sheet-head .sub { font-size: 11.5px; color: var(--faint); }',
  '  .sheet-body { flex: 1; overflow-y: auto; padding: 16px 18px 40px; }',
  '  .sheet-sec { margin-bottom: 18px; }',
  '  .sheet-sec > h4 { margin: 0 0 9px; font-size: 12.5px; display: flex; align-items: center; gap: 8px; }',
  '  .sheet-sec > h4::before { content: ""; width: 3px; height: 13px; border-radius: 2px; background: var(--accent); }',
  '  .sheet-sec > h4 .hint { font-weight: 400; font-size: 11.5px; color: var(--faint); }',
  '  .sheet-sec > h4.warn::before { background: var(--warning); }',
  '  .sheet-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 12px; }',
  '  .rel-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }',
  '  .rel-table th { text-align: left; color: var(--faint); font-weight: 500; font-size: 11.5px; padding: 6px 8px; border-bottom: 1px solid var(--border-strong); }',
  '  .rel-table td { padding: 7px 8px; border-bottom: 1px solid var(--border); vertical-align: top; }',
  '  .rel-table tr:last-child td { border-bottom: 0; }',
  '  .rel-ro { color: var(--faint); }',
  '  .rel-acts { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }',
  '  .rel-pill { display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: 10.5px; border: 1px solid var(--border-strong); color: var(--muted); }',
  '  .rel-pill.hot { color: var(--cyan); border-color: rgba(34,211,238,.4); background: rgba(34,211,238,.1); }',
  '  .rel-pill.restart { color: var(--warning); border-color: rgba(232,179,57,.4); background: rgba(232,179,57,.1); }',
  '  @media (max-width: 900px) { .sheet { width: 100vw; } }',
].join('\n');

insertAfter(
  '  .rowline { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }',
  CSS,
  'css anchor'
);

//__P3__

CSS = r"""
:root {
  --bg:#12141a; --side-bg:#171a21; --surface:#171a21; --raised:#222632; --line:#272c38; --line2:#20242e; --text:#e7e9ef; --muted:#8c94a7;
  --accent:#6fcf97; --accent-ink:#0b1d12; --danger:#ef6b6b; --warn:#f2c94c; --info:#7aa7ff; --side:240px;
  --mono:ui-monospace,SFMono-Regular,Menlo,monospace;
}
* { box-sizing:border-box; }
html, body { height:100%; margin:0; }
body { background:var(--bg); color:var(--text); font:13px/1.35 system-ui,-apple-system,"Segoe UI",sans-serif; overflow:hidden; }
a { color:var(--info); text-decoration:none; }
h1 { font-size:16px; margin:0; font-weight:650; }
h2 { font-size:11px; margin:0; font-weight:600; letter-spacing:.07em; text-transform:uppercase; color:var(--muted); }
h3 { font-size:11px; margin:0 0 6px; font-weight:600; letter-spacing:.07em; text-transform:uppercase; color:var(--muted); }
.muted { color:var(--muted); } .good { color:var(--accent); } .bad { color:var(--danger); } .warn { color:var(--warn); }
.small { font-size:12px; } .mono { font-family:var(--mono); }

#app { display:flex; height:100%; }
#side { width:var(--side); flex:none; background:var(--side-bg); border-right:1px solid var(--line); padding:10px 8px; overflow:auto; display:flex; flex-direction:column; gap:1px; }
.brand { display:flex; align-items:center; gap:10px; padding:4px 4px 14px; margin-bottom:4px; border-bottom:1px solid var(--line); }
.brand .logo { width:44px; height:44px; flex:none; }
.brand .who { min-width:0; } .brand .name { font-weight:700; font-size:15px; }
#brandver { font-weight:400; font-size:11px; color:#7d8599; white-space:nowrap; }
#machine { font-size:13px; color:var(--accent); overflow-wrap:anywhere; }
.group { margin:10px 6px 3px; font-size:10px; letter-spacing:.09em; text-transform:uppercase; color:#7d8599; }
.navitem { display:flex; align-items:center; justify-content:space-between; gap:6px; height:27px; padding:0 8px; border-radius:6px; color:#d6d9e2; cursor:pointer; border:0; background:none; font:inherit; text-align:left; width:100%; }
.navitem:hover { background:#1f2430; } .navitem.on { background:#232837; box-shadow:inset 2px 0 0 var(--accent); color:#fff; }
.navitem span:first-child { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.dot { width:6px; height:6px; border-radius:50%; background:var(--line); flex:none; } .dot.run { background:var(--warn); }
.sidefoot { margin-top:auto; padding:10px 6px 0; font-size:11px; color:#7d8599; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }

#content { flex:1; min-width:0; display:flex; flex-direction:column; height:100%; }
#problem { background:#3a1518; color:#ffb4b4; padding:8px 14px; font-size:13px; border-bottom:1px solid #6b2a2f; } #problem a { color:#fff; }
#banner { background:#3a2f10; color:var(--warn); padding:5px 14px; font-size:12px; border-bottom:1px solid #54451a; }
#top { height:40px; flex:none; display:flex; align-items:center; gap:10px; padding:0 14px; border-bottom:1px solid var(--line); }
#burger { display:none; }
#pill { display:inline-flex; align-items:center; gap:6px; height:22px; padding:0 9px; border-radius:99px; background:var(--raised); font-size:12px; color:var(--muted); max-width:46vw; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
#pill.busy { color:var(--warn); } #pill.busy .dot { background:var(--warn); } #pill.idle .dot { background:var(--accent); }
#spacer { flex:1; }
#view { flex:1; min-height:0; padding:12px 14px; display:flex; flex-direction:column; gap:10px; overflow:auto; }
#view.pane { overflow:hidden; }
.pagehead { display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; flex:none; }
.pagehead p { margin:0; color:var(--muted); font-size:12px; }

.card { background:var(--surface); border:1px solid var(--line); border-radius:8px; min-height:0; flex:none; }
.card:not(.fill):not(.body) { padding:10px 12px; } .card:not(.fill):not(.body) > .head { margin:-10px -12px 8px; }
.card.fill { flex:1; display:flex; flex-direction:column; overflow:hidden; }
.card > .head { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:7px 10px; border-bottom:1px solid var(--line); flex-wrap:wrap; }
.card > .body { padding:10px; }
.scroll { flex:1; min-height:0; overflow-y:auto; scrollbar-width:thin; scrollbar-color:#323849 transparent; }
.cols { display:flex; gap:10px; flex:1; min-height:0; }
.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(180px,1fr)); gap:8px; }
.strip { display:flex; align-items:baseline; flex-wrap:wrap; gap:4px 18px; }
.strip .t b { font-size:18px; font-variant-numeric:tabular-nums; margin-right:5px; } .strip .t span { color:var(--muted); font-size:12px; }

button, input, select, textarea { font:inherit; color:var(--text); }
button { height:26px; padding:0 10px; border-radius:6px; border:1px solid #2d3240; background:var(--raised); font-size:12px; cursor:pointer; display:inline-flex; align-items:center; gap:5px; white-space:nowrap; }
button:hover:not(:disabled) { border-color:#444c60; background:#2a3040; }
button:focus-visible, input:focus-visible, textarea:focus-visible, select:focus-visible { outline:2px solid var(--info); outline-offset:1px; }
button.primary { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); font-weight:600; } button.primary:hover:not(:disabled) { background:#86dba8; }
button.danger { background:var(--danger); color:#2a0a0a; border-color:var(--danger); font-weight:600; }
button.ghost { background:none; } button.sm { height:22px; padding:0 8px; font-size:11.5px; } button.lg { height:34px; padding:0 18px; font-size:13px; }
button:disabled { opacity:.45; cursor:not-allowed; }
input[type=text], input[type=number], input[type=password], input[type=file], select { height:24px; background:#0f1116; border:1px solid #2d3240; border-radius:5px; padding:0 7px; min-width:0; font-size:12px; }
input[type=file] { height:auto; padding:3px 6px; }
input[type=checkbox] { width:15px; height:15px; accent-color:var(--accent); margin:0; }
textarea { width:100%; flex:1; min-height:200px; background:#0f1116; border:1px solid #2d3240; border-radius:6px; padding:10px; font:12px/1.5 var(--mono); resize:none; }
.row { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
.stack { display:flex; flex-direction:column; gap:8px; }

.item { display:flex; align-items:center; justify-content:space-between; gap:10px; min-height:38px; padding:0 10px; border-top:1px solid var(--line2); }
.item:first-child { border-top:0; }
.striped .item:nth-child(even) { background:#1e222d; } .striped .item:hover { background:#272d3b; }      /* to follow a row across to its buttons */
.item .name { display:flex; align-items:center; gap:8px; min-width:0; } .item .name > span:first-child { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.item .meta { color:var(--muted); font-size:12px; }
.item.link { cursor:pointer; } .item.link:hover { background:#1c202a; }
.badge { display:inline-flex; align-items:center; height:16px; font-size:10.5px; padding:0 7px; border-radius:99px; background:var(--raised); color:var(--muted); }
.badge.ok { background:#1d3a2a; color:var(--accent); } .badge.run { background:#40361a; color:var(--warn); }

.set { display:grid; grid-template-columns:minmax(120px,170px) minmax(90px,150px) 1fr auto; align-items:center; gap:10px; min-height:30px; padding:2px 10px; border-top:1px solid var(--line2); }
.set:first-child { border-top:0; } .set.changed { background:rgba(111,207,151,.07); } .set.reset .inp { opacity:.4; }
.set .k { font:12px var(--mono); color:#d6d9e2; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.set .d { color:#7d8599; font-size:12px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.set .inp input[type=text], .set .inp input[type=number] { width:100%; font-family:var(--mono); }
.set .rs { font-size:11px; color:#7d8599; white-space:nowrap; display:flex; align-items:center; gap:4px; }

.findings div { padding:2px 0; font-size:12.5px; }
.gauge { height:8px; background:var(--raised); border-radius:99px; position:relative; margin:12px 0 4px; }
.gauge .mk { position:absolute; top:-4px; width:4px; height:16px; border-radius:2px; background:var(--accent); transform:translateX(-2px); transition:left .15s; }
.angle { font-size:48px; font-weight:700; text-align:center; font-variant-numeric:tabular-nums; line-height:1.1; }
input[type=range] { width:100%; accent-color:var(--accent); }
canvas { width:100%; height:200px; background:#0f1116; border:1px solid var(--line); border-radius:6px; touch-action:none; display:block; }
.mouthcard:focus { outline:none; }
.helpq { width:26px; justify-content:center; padding:0; border-radius:99px; font-weight:700; }
#modal .box.help { max-width:620px; } .help h3 { margin:14px 0 4px; font-size:13px; } .help ul { margin:0; padding-left:18px; } .help li { margin:3px 0; line-height:1.45; }
.mouthedit { display:flex; flex-wrap:wrap; gap:14px; align-items:flex-start; padding:0 12px 12px; }
.mouthside { width:220px; display:flex; flex-direction:column; align-items:center; gap:6px; margin:0 auto; }
.mouthmain { flex:1; min-width:320px; }
.mouthface { width:220px; cursor:ns-resize; touch-action:none; user-select:none; } .mouthface svg { width:100%; display:block; }
.mouthhint { color:var(--accent); margin-bottom:4px; }
.mouthruler { position:relative; height:28px; margin-bottom:4px; cursor:pointer; touch-action:none; user-select:none; font-size:11px; color:#c3c9d6; background:var(--raised); border:1px solid #3d4559; border-radius:6px; }
.mouthruler:hover { border-color:var(--accent); }
.mouthruler span { position:absolute; top:6px; border-left:1px solid #5b6479; padding-left:3px; white-space:nowrap; pointer-events:none; }
.mouthat, .mouthhover { position:absolute; top:0; bottom:0; width:2px; margin-left:-1px; pointer-events:none; font-style:normal; }
.mouthat { background:#fff; } .mouthat::after { content:""; position:absolute; left:-6px; top:-1px; border:7px solid transparent; border-top:10px solid #fff; }
.mouthhover { display:none; background:var(--accent); line-height:26px; padding-left:6px; white-space:nowrap; color:var(--accent); font-weight:700; text-shadow:0 0 4px #000, 0 0 4px #000; }
.mouthhover.end { padding-left:0; text-indent:-52px; }
.mouthruler:hover .mouthhover { display:block; }
.mouthmove { margin-top:8px; flex-wrap:wrap; } .mouthclock { font-variant-numeric:tabular-nums; margin-left:8px; }
.tabs { display:flex; align-items:flex-end; justify-content:space-between; margin-bottom:-11px; flex:none; gap:8px; flex-wrap:wrap; }
.tabs .t { display:flex; gap:2px; }
.tab { padding:0 12px; height:28px; display:inline-flex; align-items:center; gap:6px; border-radius:6px 6px 0 0; color:var(--muted); background:none; border:1px solid transparent; border-bottom:0; }
.tab.on { background:var(--surface); border-color:var(--line); color:#fff; position:relative; }
.tab.on::after { content:""; position:absolute; left:0; right:0; bottom:-1px; height:1px; background:var(--surface); }

#drawer { height:33vh; flex:none; background:#0c0e12; border-top:1px solid var(--line); display:flex; flex-direction:column; }
#drawer.min { height:28px; } #drawer.min #log { display:none; } #drawer.tall { height:60vh; }
#drawbar { display:flex; align-items:center; justify-content:space-between; padding:0 14px; height:28px; flex:none; font-size:11px; color:#7d8599; }
#drawbar .row { gap:2px; }
#log { flex:1; overflow:auto; margin:0; padding:0 14px 8px; font:11px/1.45 var(--mono); white-space:pre-wrap; color:#9aa1b3; scrollbar-width:thin; scrollbar-color:#323849 transparent; }
#log .cmd { color:var(--accent); } #log .err { color:var(--danger); } #log .wb { color:var(--info); }

#toasts { position:fixed; right:12px; top:48px; display:flex; flex-direction:column; gap:6px; z-index:60; max-width:min(380px,calc(100vw - 24px)); }
.toast { background:var(--raised); border:1px solid #2d3240; border-left:3px solid var(--info); border-radius:6px; padding:7px 11px; box-shadow:0 8px 24px rgba(0,0,0,.45); white-space:pre-wrap; font-size:12.5px; }
.toast.good { border-left-color:var(--accent); } .toast.bad { border-left-color:var(--danger); } .toast.warn { border-left-color:var(--warn); }
#modal { position:fixed; inset:0; background:rgba(0,0,0,.6); display:none; align-items:center; justify-content:center; z-index:70; padding:14px; }
#modal.on { display:flex; }
#modal .box { background:var(--surface); border:1px solid var(--line); border-radius:10px; padding:16px; max-width:460px; width:100%; max-height:90vh; overflow:auto; }
#modal .box.wide { max-width:560px; }
#modal p { color:var(--muted); white-space:pre-wrap; margin:6px 0 14px; }
.login { max-width:340px; margin:12vh auto 0; }

@media (max-width:860px) {
  body { overflow:auto; } #app { height:auto; min-height:100%; } #content { height:auto; min-height:100vh; }
  #side { position:fixed; left:0; top:0; bottom:0; z-index:50; transform:translateX(-100%); transition:transform .2s; box-shadow:8px 0 30px rgba(0,0,0,.5); }
  #side.open { transform:none; } #burger { display:inline-flex; }
  #view, #view.pane { overflow:visible; padding:10px; } .cols { flex-direction:column; } .card.fill { overflow:visible; } .scroll { overflow:visible; }
  #drawer { position:sticky; bottom:0; height:30vh; } #drawer.tall { height:60vh; }
  .set { grid-template-columns:1fr 130px; } .set .d { display:none; } .set .rs { grid-column:1 / -1; }
  #top { position:sticky; top:0; background:var(--bg); z-index:20; }
}

.msgs .link { cursor:pointer; }
.tlitem.bad .tlsolid { border-color:var(--danger); }
.field { display:grid; grid-template-columns:120px minmax(90px,170px) 1fr; gap:8px; align-items:center; }
.field .k { color:var(--muted); font-size:12.5px; } .field input[type=text], .field input[type=number], .field select { width:100%; }
.field > .k + input, .field > .k + button { grid-column:2 / 4; }
.addrow { gap:6px; margin-top:2px; }
.msgs .bad { color:var(--danger); font-size:12.5px; } .msgs .warn { color:var(--warn); font-size:12.5px; }
.item.on { background:#232837; box-shadow:inset 2px 0 0 var(--accent); }
select.mini { width:auto; }
textarea.yaml { min-height:300px; }
@media (max-width:760px) { .field { grid-template-columns:1fr; } .field > .k + input, .field > .k + button { grid-column:auto; } }

.tlbox { display:flex; gap:12px; align-items:flex-start; } .tlmain { flex:1; min-width:0; }
.tlscrollx, .tlscroll { overflow-x:auto; scrollbar-width:thin; }
.tlpanel { width:250px; flex:none; border-left:1px solid var(--line); padding:0 0 0 12px; display:flex; flex-direction:column; gap:10px; }
.tltitle { font-size:15px; font-weight:650; } .tlfield { display:flex; flex-direction:column; gap:4px; } .tlfield select, .tlfield input { width:100%; }
.lbl { font-size:10px; letter-spacing:.09em; text-transform:uppercase; color:#7d8599; }
.tlh { font-size:11px; color:#7d8599; text-align:center; height:18px; }
.tlname { display:flex; flex-direction:column; justify-content:flex-start; gap:2px; padding:6px 8px; background:var(--surface); border:1px solid var(--line2); border-radius:8px; font-size:12.5px; }
.tlt { display:flex; align-items:flex-start; } .tllabels { width:150px; flex:none; display:flex; flex-direction:column; gap:4px; } .tlscroll { flex:1; min-width:0; }
.tlarea { position:relative; display:flex; flex-direction:column; gap:4px; } .tlruler { position:relative; height:18px; } .tlruler span { position:absolute; font-size:11px; color:#7d8599; transform:translateX(-50%); } .tlruler span:first-child { transform:none; }
.tllane { position:relative; background:var(--surface); border:1px solid var(--line2); border-radius:8px; }
.tlitem { position:absolute; height:38px; display:flex; cursor:pointer; user-select:none; } .tlitem.movable { cursor:grab; } .tlpart { display:flex; height:100%; }
.tlplus { position:absolute; height:38px; padding:0 10px; border:1px dashed #3d4559; border-radius:6px; background:none; color:#8c94a7; cursor:pointer; font-size:12px; } .tlplus:hover { border-color:#5b6479; }
.tlsolid { box-sizing:border-box; height:100%; display:flex; align-items:center; padding:0 6px; font-size:12px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; border-radius:6px 0 0 6px; border:1px solid transparent; }
.tlpart > .tlsolid:last-child { border-radius:6px; }
.tlsolid.snd { background:#2a3550; border-color:#3d4d78; color:#cfdcff; } .tlsolid.act { background:#1d3a2c; border-color:#3a6b52; color:#c9f0d8; }
.tlitem.sel .tlsolid { border-color:var(--accent); box-shadow:0 0 0 3px rgba(111,207,151,.2); }

.tltail { box-sizing:border-box; height:100%; border:1px dashed #3d4d78; border-left:0; border-radius:0 6px 6px 0; }
.tltail.snd { background:repeating-linear-gradient(135deg, rgba(122,167,255,.28) 0 4px, rgba(122,167,255,.08) 4px 8px); } .tltail.act { border-color:#3a6b52; background:repeating-linear-gradient(135deg, rgba(111,207,151,.28) 0 4px, rgba(111,207,151,.07) 4px 8px); }
.tltag { position:absolute; box-sizing:border-box; height:16px; line-height:14px; padding:0 6px; font-size:11px; white-space:nowrap; color:#c3c9d6; background:var(--raised); border:1px solid #3d4559; border-radius:4px; cursor:pointer; user-select:none; }
.tltag:hover { border-color:#8c94a7; color:#fff; } .tltag.sel { border-color:var(--accent); color:#fff; } .tltag.bad { border-color:var(--danger); }
.tlline { position:absolute; width:1px; background:#5b6479; pointer-events:none; } .tlline::before { content:""; position:absolute; left:-2px; top:-2px; width:5px; height:5px; border-radius:99px; background:inherit; }
.tlline.sel { background:var(--accent); } .tlline.bad { background:var(--danger); }
.tlgrip { width:6px; margin-left:-6px; border-radius:3px; background:var(--accent); cursor:ew-resize; align-self:center; height:18px; }
"""

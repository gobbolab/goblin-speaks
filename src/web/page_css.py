CSS = r"""
:root {
  --bg:#12141a; --surface:#1a1d25; --raised:#222632; --line:#2d3240; --text:#e7e9ef; --muted:#8c94a7;
  --accent:#6fcf97; --accent-ink:#0b1d12; --danger:#ef6b6b; --warn:#f2c94c; --info:#7aa7ff;
  --radius:12px; --side:236px;
}
* { box-sizing:border-box; }
html, body { height:100%; }
body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif; }
a { color:var(--info); text-decoration:none; }
h1 { font-size:22px; margin:0 0 4px; font-weight:650; letter-spacing:-.01em; }
h2 { font-size:15px; margin:0; font-weight:650; }
h3 { font-size:13px; margin:0 0 8px; font-weight:600; color:var(--muted); text-transform:uppercase; letter-spacing:.06em; }
.muted { color:var(--muted); } .good { color:var(--accent); } .bad { color:var(--danger); } .warn { color:var(--warn); }
.small { font-size:13px; }

#app { display:flex; min-height:100%; }
#side { width:var(--side); flex:none; background:var(--surface); border-right:1px solid var(--line); padding:16px 12px;
  position:sticky; top:0; height:100vh; overflow:auto; display:flex; flex-direction:column; gap:2px; }
.brand { display:flex; align-items:center; gap:10px; padding:4px 8px 16px; font-weight:700; font-size:16px; }
.brand .logo { width:30px; height:30px; border-radius:9px; background:var(--accent); color:var(--accent-ink);
  display:grid; place-items:center; font-weight:800; }
.group { margin:14px 8px 4px; font-size:11px; letter-spacing:.09em; text-transform:uppercase; color:var(--muted); }
.navitem { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:8px 10px; border-radius:8px;
  color:var(--text); cursor:pointer; border:0; background:none; font:inherit; text-align:left; width:100%; min-height:38px; }
.navitem:hover { background:var(--raised); }
.navitem.on { background:var(--raised); box-shadow:inset 3px 0 0 var(--accent); }
.dot { width:8px; height:8px; border-radius:50%; background:var(--line); flex:none; }
.dot.run { background:var(--warn); }
.sidefoot { margin-top:auto; padding:12px 8px 0; font-size:12px; color:var(--muted); }

#content { flex:1; min-width:0; display:flex; flex-direction:column; }
#top { display:flex; align-items:center; gap:12px; padding:12px 24px; border-bottom:1px solid var(--line);
  position:sticky; top:0; background:rgba(18,20,26,.92); backdrop-filter:blur(8px); z-index:20; }
#burger { display:none; }
#pill { display:inline-flex; align-items:center; gap:8px; padding:4px 12px; border-radius:999px; background:var(--raised);
  font-size:13px; color:var(--muted); }
#pill.busy { color:var(--warn); } #pill.busy .dot { background:var(--warn); }
#pill.idle .dot { background:var(--accent); }
#spacer { flex:1; }
#banner { background:#3a2f10; color:var(--warn); padding:8px 24px; font-size:13px; border-bottom:1px solid #54451a; }
#view { padding:24px; max-width:1040px; width:100%; margin:0 auto; padding-bottom:300px; }
.pagehead { margin-bottom:20px; }
.pagehead p { margin:0; color:var(--muted); }

.card { background:var(--surface); border:1px solid var(--line); border-radius:var(--radius); padding:16px 18px; margin-bottom:16px; }
.card > .head { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:12px; flex-wrap:wrap; }
.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(210px,1fr)); gap:12px; }
.tile { background:var(--raised); border-radius:10px; padding:12px 14px; }
.tile .n { font-size:26px; font-weight:700; font-variant-numeric:tabular-nums; line-height:1.2; }
.tile .l { font-size:12px; color:var(--muted); }
.linkcard { display:block; background:var(--raised); border:1px solid transparent; border-radius:10px; padding:12px 14px;
  color:var(--text); cursor:pointer; text-align:left; font:inherit; width:100%; }
.linkcard:hover { border-color:var(--accent); }
.linkcard .t { font-weight:600; } .linkcard .s { color:var(--muted); font-size:13px; margin-top:2px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }

button, input, select, textarea { font:inherit; color:var(--text); }
button { background:var(--raised); border:1px solid var(--line); border-radius:8px; padding:7px 14px; cursor:pointer; min-height:36px; }
button:hover:not(:disabled) { border-color:#3d4456; background:#292e3c; }
button:focus-visible, input:focus-visible, textarea:focus-visible { outline:2px solid var(--info); outline-offset:1px; }
button.primary { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); font-weight:600; }
button.primary:hover:not(:disabled) { background:#86dba8; }
button.danger { background:var(--danger); color:#2a0a0a; border-color:var(--danger); font-weight:600; }
button.ghost { background:none; }
button.big { padding:14px 20px; font-size:16px; min-height:52px; }
button:disabled { opacity:.45; cursor:not-allowed; }
input[type=text], input[type=number], input[type=password], input[type=file], select {
  background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:7px 10px; min-height:36px; min-width:0; }
input[type=checkbox] { width:18px; height:18px; accent-color:var(--accent); }
textarea { width:100%; min-height:420px; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:12px;
  font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace; resize:vertical; }
.row { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
.stack { display:flex; flex-direction:column; gap:10px; }

.list { display:flex; flex-direction:column; }
.item { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:10px 0; border-top:1px solid var(--line); flex-wrap:wrap; }
.item:first-child { border-top:0; }
.item .name { font-weight:550; } .item .meta { color:var(--muted); font-size:13px; }
.badge { display:inline-block; font-size:11px; padding:1px 8px; border-radius:999px; background:var(--raised); color:var(--muted); margin-left:6px; vertical-align:middle; }
.badge.ok { background:#1d3a2a; color:var(--accent); } .badge.run { background:#40361a; color:var(--warn); }

.settings { width:100%; border-collapse:collapse; }
.settings td { padding:10px 8px; border-top:1px solid var(--line); vertical-align:top; }
.settings tr:first-child td { border-top:0; }
.settings .k { width:42%; } .settings .k b { font-weight:600; }
.settings input[type=text], .settings input[type=number] { width:100%; }
.settings tr.changed td { background:rgba(111,207,151,.07); }
.settings tr.reset .inp { opacity:.4; }

.findings div { padding:3px 0; font-size:14px; }
.gauge { height:10px; background:var(--raised); border-radius:999px; position:relative; margin:14px 0 6px; }
.gauge .mk { position:absolute; top:-4px; width:4px; height:18px; border-radius:2px; background:var(--accent); transform:translateX(-2px); transition:left .15s; }
.angle { font-size:64px; font-weight:700; text-align:center; font-variant-numeric:tabular-nums; line-height:1.1; }
input[type=range] { width:100%; accent-color:var(--accent); }
canvas { width:100%; height:240px; background:var(--bg); border:1px solid var(--line); border-radius:8px; touch-action:none; display:block; }

#drawer { position:fixed; left:var(--side); right:0; bottom:0; height:220px; background:#0c0e12; border-top:1px solid var(--line); z-index:15; display:flex; flex-direction:column; }
#drawer.min { height:38px; } #drawer.min #log { display:none; } #drawer.tall { height:62vh; }
#drawbar { display:flex; align-items:center; justify-content:space-between; padding:0 16px; height:38px; flex:none; cursor:default; font-size:13px; color:var(--muted); }
#log { flex:1; overflow:auto; margin:0; padding:2px 16px 10px; font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace; white-space:pre-wrap; color:#c9ceda; }
#log .cmd { color:var(--accent); } #log .err { color:var(--danger); } #log .wb { color:var(--info); }

#toasts { position:fixed; right:16px; top:16px; display:flex; flex-direction:column; gap:8px; z-index:60; max-width:min(420px,calc(100vw - 32px)); }
.toast { background:var(--raised); border:1px solid var(--line); border-left:4px solid var(--info); border-radius:8px; padding:10px 14px; box-shadow:0 8px 24px rgba(0,0,0,.4); white-space:pre-wrap; }
.toast.good { border-left-color:var(--accent); } .toast.bad { border-left-color:var(--danger); } .toast.warn { border-left-color:var(--warn); }
#modal { position:fixed; inset:0; background:rgba(0,0,0,.6); display:none; align-items:center; justify-content:center; z-index:70; padding:16px; }
#modal.on { display:flex; }
#modal .box { background:var(--surface); border:1px solid var(--line); border-radius:var(--radius); padding:20px; max-width:440px; width:100%; }
#modal p { color:var(--muted); white-space:pre-wrap; margin:8px 0 18px; }
.login { max-width:380px; margin:12vh auto; }

@media (max-width:860px) {
  #side { position:fixed; left:0; top:0; z-index:50; transform:translateX(-100%); transition:transform .2s; box-shadow:8px 0 30px rgba(0,0,0,.5); }
  #side.open { transform:none; }
  #burger { display:inline-block; }
  #drawer { left:0; }
  #top, #view, #banner { padding-left:14px; padding-right:14px; }
  .angle { font-size:52px; }
}
"""

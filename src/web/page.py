"""The web page: one HTML document with its style and script, so that there is nothing else to serve or install."""

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Goblin Speaks</title>
<style>
:root { --bg:#16161d; --panel:#20202b; --line:#34344a; --text:#e8e8f0; --dim:#9a9ab0; --accent:#8ab4ff; --good:#7bd88f; --bad:#ff7b7b; --warn:#ffd479; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text); font:16px/1.4 system-ui, sans-serif; padding-bottom:230px; }
header { display:flex; flex-wrap:wrap; gap:8px; align-items:center; padding:10px 14px; background:var(--panel); border-bottom:1px solid var(--line); position:sticky; top:0; z-index:5; }
header h1 { font-size:18px; margin:0 8px 0 0; }
nav { display:flex; flex-wrap:wrap; gap:4px; }
nav button { background:none; border:1px solid transparent; }
nav button.on { border-color:var(--accent); color:var(--accent); }
main { max-width:960px; margin:0 auto; padding:12px; }
#banner { background:#4a3b12; color:var(--warn); padding:8px 14px; font-size:14px; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px; margin:0 0 12px; }
.card h2, .card h3 { margin:0 0 8px; font-size:16px; }
.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
button, input, select, textarea { font:inherit; color:var(--text); background:#2c2c3c; border:1px solid var(--line); border-radius:8px; padding:8px 12px; }
button { cursor:pointer; min-height:40px; }
button:hover { border-color:var(--accent); }
button.primary { background:#27407a; border-color:var(--accent); }
button.danger { background:#5a2323; border-color:var(--bad); }
button:disabled { opacity:.45; cursor:default; }
textarea { width:100%; min-height:380px; font-family:ui-monospace, monospace; font-size:13px; }
input[type=text], input[type=number], input[type=password] { min-width:0; }
.dim { color:var(--dim); } .good { color:var(--good); } .bad { color:var(--bad); } .warn { color:var(--warn); }
table { width:100%; border-collapse:collapse; } td, th { text-align:left; padding:6px 4px; border-bottom:1px solid var(--line); vertical-align:top; }
#logbox { position:fixed; left:0; right:0; bottom:0; height:210px; background:#0d0d12; border-top:1px solid var(--line); z-index:6; display:flex; flex-direction:column; }
#logbox.small { height:34px; } #logbox.small #log { display:none; }
#logbar { padding:4px 12px; font-size:13px; color:var(--dim); display:flex; justify-content:space-between; }
#log { flex:1; overflow:auto; margin:0; padding:0 12px 8px; font:12px/1.35 ui-monospace, monospace; white-space:pre-wrap; }
.big { font-size:56px; text-align:center; margin:8px 0; font-variant-numeric:tabular-nums; }
canvas { width:100%; height:240px; background:#0d0d12; border:1px solid var(--line); border-radius:8px; touch-action:none; }
.findings div { padding:2px 0; font-size:14px; }
@media (max-width:600px) { body { font-size:15px; } }
</style></head><body>
<div id="banner" hidden></div>
<header><h1>Goblin Speaks</h1><nav id="nav"></nav><span id="who" class="dim"></span></header>
<main id="main"></main>
<div id="logbox"><div id="logbar"><span>Log</span><span><button id="logtoggle">Hide</button></span></div><pre id="log"></pre></div>
<script>
"use strict";
const $ = (s) => document.querySelector(s);
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "on") for (const [ev, fn] of Object.entries(v)) e.addEventListener(ev, fn);
    else if (k === "class") e.className = v;
    else if (v === true) e.setAttribute(k, ""); else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return e;
}
async function api(method, path, body, raw) {
  const opts = { method, headers: { "X-Goblin": "1" } };
  if (raw) { opts.body = raw; opts.headers["Content-Type"] = "application/octet-stream"; }
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  const r = await fetch("/api/" + path, opts);
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (r.status === 401 && path !== "login") { showLogin(); throw new Error("Log in first."); }
  if (!r.ok) throw new Error(data.error || ("Error " + r.status));
  return data;
}
function say(text, cls) { const m = $("#message"); if (m) { m.textContent = text; m.className = cls || ""; } }
async function guard(fn) { try { await fn(); } catch (e) { say(e.message, "bad"); } }

let session = {}, state = {}, tab = "control";
const TABS = [["control", "Control"], ["config", "Config file"], ["sounds", "Sounds"], ["backups", "Backups"], ["update", "Updates"]];

function drawNav() {
  const nav = $("#nav"); nav.replaceChildren();
  for (const [id, label] of TABS) nav.append(h("button", { class: tab === id ? "on" : "", on: { click: () => { tab = id; draw(); } } }, label));
  if (session.auth === "password") nav.append(h("button", { on: { click: async () => { await api("POST", "logout"); location.reload(); } } }, "Log out"));
}
function draw() {
  drawNav();
  const main = $("#main"); main.replaceChildren(h("div", { id: "message" }));
  ({ control: drawControl, config: drawConfigFile, sounds: drawSounds, backups: drawBackups, update: drawUpdate })[tab]();
}

// ---------- login ----------
function showLogin() {
  const pw = h("input", { type: "password", placeholder: "Password", autofocus: true });
  const go = async () => { try { await api("POST", "login", { password: pw.value }); init(); } catch (e) { say(e.message, "bad"); } };
  pw.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  $("#main").replaceChildren(h("div", { class: "card" }, h("h2", {}, "Log in"), h("div", { id: "message" }), h("div", { class: "row" }, pw, h("button", { class: "primary", on: { click: go } }, "Log in"))));
  $("#nav").replaceChildren();
}

// ---------- control ----------
async function drawControl() {
  const main = $("#main");
  await refresh();
  const box = h("div", { id: "control" });
  main.append(box); renderControl();
}
async function refresh() { try { state = await api("GET", "state"); } catch (e) { say(e.message, "bad"); } }
function renderControl() {
  const box = $("#control"); if (!box) return;
  box.replaceChildren(
    h("div", { class: "card" }, h("div", { class: "row" },
      h("button", { class: "danger", on: { click: () => guard(async () => { await api("POST", "stop"); }) } }, "Stop"),
      h("span", { class: state.busy || state.playing ? "warn" : "dim" }, state.busy ? "Running: " + state.busy : state.playing ? "Playing sequence: " + state.playing : state.reloading ? "Reloading…" : "Idle"),
      h("span", { class: "dim" }, state.status || ""))),
    h("div", { id: "stats" }),
    (state.entries || []).map((entry, ei) => h("div", { class: "card" }, h("h3", {}, entry.name), entry.status ? h("div", { class: "dim" }, entry.status) : null,
      h("div", { class: "row" }, entry.actions.map((a, ai) => actionButton(entry, ei, a, ai))))),
    h("div", { id: "panel" }));
  loadStats();
}
function actionButton(entry, ei, a, ai) {
  const go = {
    run: () => api("POST", "run", { entry: entry.name, index: ai }),
    sequence: () => api("POST", "run", { entry: entry.name, index: ai }),
    servo: () => openServo(entry.name, ai),
    config: () => openSettings(entry.name),
    browse: () => { tab = "sounds"; draw(); }, lipsync: () => { tab = "sounds"; draw(); }, mouth: () => { tab = "sounds"; draw(); },
  }[a.kind];
  return h("button", { class: a.kind === "sequence" ? "primary" : "", disabled: !go, title: go ? "" : "Needs a terminal: run it from goblin-speaks menu", on: { click: () => guard(async () => { await go(); setTimeout(refresh_and_render, 400); }) } }, a.label);
}
async function refresh_and_render() { await refresh(); if (tab === "control") renderControl(); }
async function loadStats() {
  const box = $("#stats"); if (!box) return;
  try {
    const s = await api("GET", "stats");
    if (!s.enabled) { box.replaceChildren(h("div", { class: "card dim" }, "The play log is not available.")); return; }
    box.replaceChildren(h("div", { class: "card" }, h("h3", {}, "Plays"),
      h("div", { class: "row" }, h("span", {}, "Today ", h("b", {}, s.today)), h("span", {}, "7 days ", h("b", {}, s.last_7_days)), h("span", {}, "Total ", h("b", {}, s.total)),
        s.refill_at ? h("span", {}, "Since refill ", h("b", {}, s.since_refill)) : h("span", { class: "dim" }, "No refill marked")),
      h("div", { class: "dim" }, s.last_play ? "Last: " + new Date(s.last_play.at).toLocaleString() + " (" + s.last_play.sequence + ")" : "No plays yet", s.clock_unsynced ? " · some times were logged with an unsynchronised clock" : ""),
      h("div", { class: "row", style: "margin-top:8px" },
        h("button", { on: { click: () => guard(async () => { if (confirm("Mark the cards as refilled now?")) { await api("POST", "mark", { label: "refill" }); loadStats(); } }) } }, "Mark refill"),
        h("a", { href: "/api/plays.csv" }, h("button", {}, "Download CSV")))));
  } catch (e) {}
}

// ---------- settings of one component ----------
async function openSettings(name) {
  const panel = $("#panel");
  const data = await api("GET", "config/component/" + encodeURIComponent(name));
  const rows = data.settings.map((s) => {
    const kind = typeof s.default === "boolean" ? "bool" : typeof s.default === "number" ? "num" : typeof s.default === "string" ? "str" : "json";
    let input;
    const value = s.set ? s.value : s.default;
    if (kind === "bool") input = h("input", { type: "checkbox", checked: !!value });
    else if (kind === "num") input = h("input", { type: "number", step: "any", value: value ?? "" });
    else if (kind === "str") input = h("input", { type: "text", value: value ?? "" });
    else input = h("input", { type: "text", value: JSON.stringify(value ?? null) });
    const reset = h("input", { type: "checkbox", disabled: !s.set });
    const limit = s.limit ? " (" + s.limit[0] + " to " + s.limit[1] + ")" : "";
    return { s, kind, input, reset, tr: h("tr", {}, h("td", {}, h("b", {}, s.key), h("div", { class: "dim" }, s.text + limit)), h("td", {}, input), h("td", {}, reset)) };
  });
  const save = async () => {
    const values = {}, reset = [];
    for (const r of rows) {
      if (r.reset.checked) { reset.push(r.s.key); continue; }
      let v;
      if (r.kind === "bool") v = r.input.checked;
      else if (r.kind === "num") { if (r.input.value === "") continue; v = Number(r.input.value); }
      else if (r.kind === "str") v = r.input.value;
      else { try { v = JSON.parse(r.input.value); } catch (e) { throw new Error(r.s.key + ": write it as JSON, like [1, 2] or {\"a\": 1}"); } }
      const before = r.s.set ? r.s.value : r.s.default;
      if (JSON.stringify(v) !== JSON.stringify(before)) values[r.s.key] = v;
    }
    if (!Object.keys(values).length && !reset.length) { say("Nothing changed."); return; }
    say("Saving and reloading the components…");
    const result = await api("PUT", "config/component/" + encodeURIComponent(name), { values, reset });
    say(result.message, "good"); await refresh(); renderControl();
  };
  panel.replaceChildren(h("div", { class: "card" }, h("h2", {}, "Settings: " + name),
    h("div", { class: "dim" }, "Saving keeps your comments and a .bak copy, then reloads the components. The default applies to anything you reset."),
    h("table", {}, h("tr", {}, h("th", {}, "Setting"), h("th", {}, "Value"), h("th", {}, "Reset")), rows.map((r) => r.tr)),
    h("div", { class: "row", style: "margin-top:8px" }, h("button", { class: "primary", on: { click: () => guard(save) } }, "Save"), h("button", { on: { click: () => panel.replaceChildren() } }, "Close"))));
  panel.scrollIntoView();
}

// ---------- servo ----------
async function openServo(entry, index) {
  const panel = $("#panel");
  const info = await api("GET", "servo?entry=" + encodeURIComponent(entry) + "&index=" + index);
  let angle = info.angle, moved = info.sent; const marked = {};
  const big = h("div", { class: "big" }, angle + "°");
  const slider = h("input", { type: "range", min: 0, max: info.top, value: angle, style: "width:100%" });
  const markInfo = h("div", {});
  const showMarks = () => markInfo.replaceChildren(info.marks.map((m) => h("div", {}, m.name + ": ", h("b", {}, marked[m.config_key] ?? "not marked"), h("span", { class: "dim" }, "   (config has " + m.current + ")"))));
  const go = (a) => guard(async () => { a = Math.max(0, Math.min(info.top, Math.round(a))); const r = await api("POST", "servo/go", { entry, index, angle: a }); angle = r.angle; moved = true; big.textContent = angle + "°"; slider.value = angle; });
  slider.addEventListener("change", () => go(Number(slider.value)));
  const step = (d) => h("button", { on: { click: () => go(angle + d) } }, (d > 0 ? "+" : "") + d);
  showMarks();
  panel.replaceChildren(h("div", { class: "card" }, h("h2", {}, info.title), info.channel != null ? h("div", { class: "dim" }, "Servo channel " + info.channel) : null,
    info.sent ? null : h("div", { class: "warn" }, "The servo has not been moved yet; it will jump to the first angle you pick."),
    big, slider, h("div", { class: "row" }, [-10, -5, -1, 1, 5, 10].map(step)),
    h("div", { class: "row", style: "margin-top:8px" }, info.marks.map((m) => h("button", { on: { click: () => { if (!moved) { say("Move the servo first, so the angle is one it has really been at.", "warn"); return; } marked[m.config_key] = angle; showMarks(); } } }, "Mark " + m.name))),
    markInfo,
    h("div", { class: "row", style: "margin-top:8px" },
      h("button", { class: "primary", on: { click: () => guard(async () => { say("Saving and reloading…"); const r = await api("POST", "servo/save", { entry, index, marked }); say(r.message, "good"); panel.replaceChildren(); await refresh(); renderControl(); }) } }, "Save marked angles"),
      h("button", { on: { click: () => panel.replaceChildren() } }, "Close"))));
  panel.scrollIntoView();
}

// ---------- config file ----------
async function drawConfigFile() {
  const main = $("#main");
  const data = await api("GET", "config/text");
  const area = h("textarea", { spellcheck: "false" }); area.value = data.text;
  const found = h("div", { class: "findings" });
  const check = async () => { const r = await api("POST", "config/check", { text: area.value }); found.replaceChildren(r.findings.length ? r.findings.map((f) => h("div", { class: f.level === "error" ? "bad" : "warn" }, f.text)) : h("div", { class: "good" }, "No problems found.")); return r; };
  main.append(h("div", { class: "card" }, h("h2", {}, data.path), h("div", { class: "dim" }, "Saving writes exactly this text, keeps the old file as .bak and reloads the machine. A file with errors is not saved."), area, found,
    h("div", { class: "row", style: "margin-top:8px" },
      h("button", { on: { click: () => guard(check) } }, "Check"),
      h("button", { class: "primary", on: { click: () => guard(async () => { say("Saving and reloading…"); const r = await api("PUT", "config/text", { text: area.value, stamp: data.stamp }); say(r.message, "good"); data.stamp = (await api("GET", "config/text")).stamp; await check(); }) } }, "Save and reload"))));
}

// ---------- sounds ----------
async function drawSounds() {
  const main = $("#main");
  const data = await api("GET", "sounds");
  for (const bank of data.banks) {
    const file = h("input", { type: "file", accept: ".mp3,.wav,.flac" });
    main.append(h("div", { class: "card" }, h("h3", {}, bank.name + " (" + bank.mode + ")"),
      h("table", {}, bank.sounds.map((s) => h("tr", {}, h("td", {}, s.file), h("td", { class: "dim" }, s.seconds + " s"),
        h("td", {}, h("div", { class: "row" },
          h("button", { on: { click: () => guard(() => api("POST", "sounds/play", { bank: bank.name, file: s.file })) } }, "Play"),
          data.lip_sync.map((l) => h("button", { on: { click: () => guard(() => api("POST", "sounds/lipsync", { entry: l.entry, index: l.index, bank: bank.name, file: s.file })) } }, "Lip-sync")),
          s.mouth ? h("button", { on: { click: () => guard(() => openMouth(bank.name, s.file)) } }, "Mouth") : null,
          h("a", { href: "/api/sounds/file?bank=" + encodeURIComponent(bank.name) + "&file=" + encodeURIComponent(s.file) }, h("button", {}, "Download"))))))),
      h("div", { class: "row", style: "margin-top:8px" }, file, h("button", { on: { click: () => guard(async () => {
        const f = file.files[0]; if (!f) throw new Error("Choose a file first.");
        if (!bank.sounds.every((s) => s.file !== f.name) && !confirm(f.name + " is already in this bank. Replace it?")) return;
        say("Uploading…"); await api("PUT", "sounds/upload?bank=" + encodeURIComponent(bank.name) + "&file=" + encodeURIComponent(f.name), undefined, f); say("Added " + f.name, "good"); draw(); }) } }, "Upload"))));
  }
  if (!data.banks.length) main.append(h("div", { class: "card dim" }, "No sound banks are configured."));
  main.append(h("div", { id: "mouthpanel" }));
}
async function openMouth(bank, file) {
  const data = await api("GET", "mouth?bank=" + encodeURIComponent(bank) + "&file=" + encodeURIComponent(file));
  const levels = data.levels.slice(); const canvas = h("canvas", {}); const hist = [];
  const draw2 = () => {
    const w = canvas.width = canvas.clientWidth * devicePixelRatio, hgt = canvas.height = canvas.clientHeight * devicePixelRatio, c = canvas.getContext("2d");
    c.clearRect(0, 0, w, hgt); const n = Math.max(levels.length, 1), bw = w / n;
    for (let i = 0; i < data.loudness.length; i++) { c.fillStyle = "#3a3a55"; const v = data.loudness[i]; c.fillRect(i * bw, hgt * (1 - v), Math.max(1, bw - 1), hgt * v); }
    for (let i = 0; i < n; i++) { c.fillStyle = "#8ab4ff"; const v = levels[i] || 0; c.fillRect(i * bw, hgt * (1 - v), Math.max(1, bw - 1), 3 + hgt * 0.0); c.globalAlpha = .55; c.fillRect(i * bw, hgt * (1 - v), Math.max(1, bw - 1), hgt * v); c.globalAlpha = 1; }
  };
  let down = false;
  const paint = (e) => { const r = canvas.getBoundingClientRect(); const i = Math.floor((e.clientX - r.left) / r.width * levels.length); const v = Math.max(0, Math.min(1, 1 - (e.clientY - r.top) / r.height)); if (i >= 0 && i < levels.length) { levels[i] = Math.round(v * 20) / 20; draw2(); } };
  canvas.addEventListener("pointerdown", (e) => { hist.push(levels.slice()); down = true; canvas.setPointerCapture(e.pointerId); paint(e); });
  canvas.addEventListener("pointermove", (e) => { if (down) paint(e); });
  canvas.addEventListener("pointerup", () => { down = false; });
  if (!levels.length) for (let i = 0; i < Math.ceil(data.seconds / data.step); i++) levels.push(0);
  $("#mouthpanel").replaceChildren(h("div", { class: "card" }, h("h3", {}, "Mouth: " + file), h("div", { class: "dim" }, "Drag across the bars to set how open the mouth is (the dim bars are the sound's loudness). Each bar is " + data.step + " s."), canvas,
    h("div", { class: "row", style: "margin-top:8px" },
      h("button", { on: { click: () => guard(() => api("POST", "sounds/play", { bank, file })) } }, "Play"),
      h("button", { on: { click: () => { if (hist.length) { levels.splice(0, levels.length, ...hist.pop()); draw2(); } } } }, "Undo"),
      h("button", { on: { click: () => { hist.push(levels.slice()); data.loudness.forEach((v, i) => { levels[i] = v; }); draw2(); } } }, "Use loudness"),
      h("button", { class: "primary", on: { click: () => guard(async () => { await api("PUT", "mouth?bank=" + encodeURIComponent(bank) + "&file=" + encodeURIComponent(file), { levels }); say("Mouth track saved.", "good"); }) } }, "Save"),
      h("button", { on: { click: () => $("#mouthpanel").replaceChildren() } }, "Close"))));
  draw2(); $("#mouthpanel").scrollIntoView();
}

// ---------- backups ----------
async function drawBackups() {
  const main = $("#main");
  const data = await api("GET", "backups");
  const sounds = h("input", { type: "checkbox", checked: true });
  const staged = h("div", {});
  const stage = async (promise) => {
    const r = await promise;
    const only = {};
    staged.replaceChildren(h("div", { class: "card" }, h("h3", {}, "Restore this backup?"),
      h("div", { class: "dim" }, "Made " + (r.created || "?") + " on " + (r.host || "?") + ", version " + (r.app_version || "?")),
      h("table", {}, r.parts.map((p) => h("tr", {}, h("td", {}, h("label", {}, h("input", { type: "checkbox", checked: p.part !== "plugins" || r.allow_plugins, disabled: p.part === "plugins" && !r.allow_plugins, on: { change: (e) => { only[p.part] = e.target.checked; } } }), " " + p.part)), h("td", {}, p.now + " file(s) now → " + p.in_backup + " from the backup")))),
      r.allow_plugins ? null : h("div", { class: "warn" }, "Plugins are code, so they are only restored from this page when a password is set. Use goblin-speaks restore for them."),
      h("div", { class: "dim" }, "The current config, plugins and play log are saved first. The components reload afterwards."),
      h("div", { class: "row", style: "margin-top:8px" }, h("button", { class: "danger", on: { click: () => guard(async () => {
        const parts = r.parts.map((p) => p.part).filter((p) => only[p] !== false && (p !== "plugins" || r.allow_plugins));
        say("Restoring…"); const res = await api("POST", "restore/apply", { token: r.token, only: parts }); say(res.message, "good"); staged.replaceChildren(); }) } }, "Restore"),
        h("button", { on: { click: () => staged.replaceChildren() } }, "Cancel"))));
  };
  const up = h("input", { type: "file", accept: ".zip" });
  main.append(h("div", { class: "card" }, h("h3", {}, "Make a backup"), h("div", { class: "row" }, h("label", {}, sounds, " include sounds"),
    h("button", { class: "primary", on: { click: () => guard(async () => { say("Making the backup…"); await api("POST", "backups", { sounds: sounds.checked }); say("Done.", "good"); draw(); }) } }, "Back up now")),
    h("div", { class: "dim" }, "Download it afterwards and keep a copy off the machine.")),
    h("div", { class: "card" }, h("h3", {}, "Backups on this machine"),
      data.backups.length ? h("table", {}, data.backups.map((b) => h("tr", {}, h("td", {}, b.name, h("div", { class: "dim" }, b.kind + " · " + (b.bytes / 1e6).toFixed(1) + " MB · " + new Date(b.modified * 1000).toLocaleString())),
        h("td", {}, h("div", { class: "row" }, h("a", { href: "/api/backups/download?kind=" + b.kind + "&name=" + encodeURIComponent(b.name) }, h("button", {}, "Download")),
          h("button", { on: { click: () => guard(() => stage(api("POST", "restore/stage", { kind: b.kind, name: b.name }))) } }, "Restore…")))))) : h("div", { class: "dim" }, "None yet.")),
    h("div", { class: "card" }, h("h3", {}, "Restore from a file"), h("div", { class: "row" }, up, h("button", { on: { click: () => guard(async () => { const f = up.files[0]; if (!f) throw new Error("Choose a backup file first."); say("Reading the backup…"); await stage(api("POST", "restore/upload", undefined, f)); say(""); }) } }, "Check it…"))),
    staged);
}

// ---------- updates ----------
async function drawUpdate() {
  const main = $("#main");
  const log = h("pre", { class: "dim", style: "white-space:pre-wrap;max-height:240px;overflow:auto" });
  const reloadLog = async () => { try { log.textContent = (await api("GET", "update/log")).text || "(no update has been started from this page)"; } catch (e) {} };
  const body = h("div", {});
  main.append(h("div", { class: "card" }, h("h3", {}, "Releases"), body), h("div", { class: "card" }, h("h3", {}, "Last update from this page"), log, h("button", { on: { click: reloadLog } }, "Refresh")));
  reloadLog();
  const start = (payload, text) => guard(async () => { if (!confirm(text + "\n\nThe config and play log are saved first. The machine restarts when it is installed.")) return; const r = await api("POST", "update", payload); say("Started: " + r.target + ". The page loses its connection while the machine restarts.", "good"); setTimeout(reloadLog, 3000); });
  try {
    const r = await api("GET", "update/releases");
    body.replaceChildren(h("div", { class: "dim" }, "Installed: " + (r.installed || "a development build")),
      h("div", { class: "row", style: "margin:8px 0" },
        h("button", { class: "primary", on: { click: () => start({}, "Install the newest release of your channel?") } }, "Update to newest"),
        r.previous ? h("button", { on: { click: () => start({ previous: true }, "Go back to " + r.previous + "?") } }, "Go back to " + r.previous) : null),
      h("table", {}, r.releases.map((x) => h("tr", {}, h("td", {}, x.tag, x.tag === r.installed ? h("span", { class: "good" }, "  installed") : null, x.prerelease ? h("span", { class: "dim" }, "  pre-release") : null), h("td", { class: "dim" }, x.date),
        h("td", {}, x.tag === r.installed ? null : h("button", { on: { click: () => start({ version: x.tag }, "Install " + x.tag + "?") } }, "Install"))))));
  } catch (e) { body.replaceChildren(h("div", { class: "bad" }, e.message)); }
}

// ---------- log ----------
function startLog() {
  const log = $("#log"); let last = 0;
  const add = (t) => { const stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 20; log.append(document.createTextNode(t + "\n")); while (log.childNodes.length > 1500) log.firstChild.remove(); if (stick) log.scrollTop = log.scrollHeight; };
  const es = new EventSource("/api/log/stream?since=0");
  es.onmessage = (e) => { last = Number(e.lastEventId); add(JSON.parse(e.data)); if (tab === "control" && /^[<>]|Sequence '/.test(JSON.parse(e.data))) refresh_and_render(); };
  $("#logtoggle").addEventListener("click", () => { const b = $("#logbox"); b.classList.toggle("small"); $("#logtoggle").textContent = b.classList.contains("small") ? "Show" : "Hide"; });
}

async function init() {
  session = await (await fetch("/api/session", { headers: { "X-Goblin": "1" } })).json();
  if (session.error) { document.body.textContent = session.error; return; }
  $("#who").textContent = (session.host ? session.host + " · " : "") + "v" + session.version;
  if (session.banner) { $("#banner").hidden = false; $("#banner").textContent = session.banner; }
  if (!session.logged_in) { showLogin(); return; }
  if (!window.__logStarted) { window.__logStarted = true; startLog(); }
  draw();
}
init();
</script></body></html>
"""

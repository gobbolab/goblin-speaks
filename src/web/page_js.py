from .page_js_setup import SETUP_JS
from .page_js_timeline import TIMELINE_JS

JS = r"""
"use strict";
const $ = (s) => document.querySelector(s);
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "on") for (const [ev, fn] of Object.entries(v)) e.addEventListener(ev, fn);
    else if (k === "class") e.className = v;
    else if (v === true) e.setAttribute(k, ""); else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const kid of kids.flat(2)) if (kid != null && kid !== false) e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return e;
}
const enc = encodeURIComponent;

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
function toast(text, kind, ms) {
  const t = h("div", { class: "toast " + (kind || "") }, text);
  $("#toasts").append(t);
  setTimeout(() => { try { t.remove(); } catch (e) {} }, ms || (kind === "bad" ? 9000 : 4000));
  t.addEventListener("click", () => t.remove());
}
async function guard(fn) { try { return await fn(); } catch (e) { toast(e.message, "bad"); } }
function ask(title, text, ok, danger) {
  return new Promise((resolve) => {
    const done = (v) => { $("#modal").className = ""; $("#modal").replaceChildren(); resolve(v); };
    $("#modal").replaceChildren(h("div", { class: "box" }, h("h2", {}, title), h("p", {}, text),
      h("div", { class: "row", style: "justify-content:flex-end" },
        h("button", { on: { click: () => done(false) } }, "Cancel"),
        h("button", { class: danger ? "danger" : "primary", on: { click: () => done(true) } }, ok || "OK"))));
    $("#modal").className = "on";
  });
}
function form(title, text, ok, fields, danger) {
  return new Promise((resolve) => {
    const done = (v) => { $("#modal").className = ""; $("#modal").replaceChildren(); resolve(v); };
    const inputs = fields.map((f) => f.type === "select" ? h("select", {}, f.options.map((o) => h("option", { value: o, selected: o === f.value }, o)))
      : f.type === "check" ? h("input", { type: "checkbox", checked: !!f.value }) : h("input", { type: "text", value: f.value || "", maxlength: 40 }));
    const submit = () => done(Object.fromEntries(fields.map((f, i) => [f.name, f.type === "check" ? inputs[i].checked : inputs[i].value])));
    inputs.forEach((i) => i.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); }));
    $("#modal").replaceChildren(h("div", { class: "box" }, h("h2", {}, title), text ? h("p", {}, text) : null,
      h("div", { class: "stack" }, fields.map((f, i) => f.type === "check" ? h("label", { class: "row" }, inputs[i], f.label) : h("label", { class: "stack" }, h("span", { class: "muted small" }, f.label), inputs[i]))),
      h("div", { class: "row", style: "justify-content:flex-end;margin-top:12px" },
        h("button", { on: { click: () => done(null) } }, "Cancel"),
        h("button", { class: danger ? "danger" : "primary", on: { click: submit } }, ok || "OK"))));
    $("#modal").className = "on";
    try { inputs[0].focus(); } catch (e) {}
  });
}
// The page is usually plain http on the home network, where navigator.clipboard does not exist: fall back to a
// hidden text box and the old copy command.
async function copyText(text) {
  try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return; } } catch (e) {}
  const box = h("textarea", { style: "position:fixed;top:0;left:0;opacity:0" }); box.value = text;
  document.body.append(box); box.select();
  let ok = false; try { ok = document.execCommand("copy"); } finally { box.remove(); }
  if (!ok) throw new Error("The browser would not copy. Select the text and press Ctrl+C or \u2318C.");
}
function when(iso) { try { return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); } catch (e) { return iso; } }

let session = {}, S = { entries: [] }, renderId = 0, onState = null, currentPage = "Dashboard";
const TOOLS = [["backups", "Backup"], ["config", "Config"], ["sounds", "Sound Manager"], ["updates", "Updates"]];

// ---------- routing and chrome ----------
function route() { const p = (location.hash || "#/").slice(2).split("/"); return { page: p[0] || "dashboard", arg: decodeURIComponent(p.slice(1).join("/")) }; }
function go(path) { if (location.hash === "#/" + path) render(); else location.hash = "#/" + path; }
function components() { return (S.entries || []).filter((e) => e.name !== "Sequences" && e.name !== "sounds"); }
function sequenceEntry() { return (S.entries || []).find((e) => e.name === "Sequences"); }
function sequenceNames() { const e = sequenceEntry(); return e ? e.actions.map((a) => a.label.replace(/^Play /, "")) : []; }

function drawNav() {
  const r = route(), nav = $("#nav"); nav.replaceChildren();
  const item = (label, path, on, running) => h("button", { class: "navitem" + (on ? " on" : ""), on: { click: () => { $("#side").className = ""; go(path); } } }, h("span", {}, label), running ? h("span", { class: "dot run" }) : null);
  nav.append(item("Dashboard", "", r.page === "dashboard"));
  nav.append(h("div", { class: "group" }, "Components"));
  for (const e of components()) nav.append(item(e.title || e.name, "c/" + enc(e.name), r.page === "c" && r.arg === e.name, S.busy && e.actions.some((a) => a.label === S.busy)));
  nav.append(h("div", { class: "group" }, "Sequences"));
  const names = sequenceNames();
  if (SEQ.isNew && SEQ.name) names.push(SEQ.name);          // one being made, not saved yet
  for (const n of names) {
    const on = r.page === "sequences" && r.arg === n;
    const button = item(n, "sequences/" + enc(n), on, S.playing === n);
    if (n === SEQ.name && seqDirty()) button.append(h("span", { class: "badge run" }, "unsaved"));
    nav.append(button);
  }
  nav.append(h("div", { class: "group" }, "Tools"));
  for (const [id, label] of TOOLS) nav.append(item(label, id, r.page === id));
  if (session.auth === "password") nav.append(h("div", { class: "group" }, "Session"), h("button", { class: "navitem", on: { click: async () => { await api("POST", "logout"); location.reload(); } } }, "Log out"));
}
function drawBrand() { $("#machine").textContent = S.title || ""; }
function tabTitle(page) { document.title = [page, S.title, "Goblin Speaks"].filter(Boolean).join(" · "); }
function drawTop() {
  const pill = $("#pill"), busy = S.busy || S.playing || S.reloading;
  pill.className = busy ? "busy" : "idle";
  pill.replaceChildren(h("span", { class: "dot" }), S.reloading ? "Reloading…" : S.busy ? "Running: " + shortLabel(S.busy) : S.playing ? "Playing: " + S.playing : "Idle");
}
async function poll() {
  try {
    const d = await api("GET", "state");
    const changed = JSON.stringify(d) !== JSON.stringify(S);
    S = d;
    if (changed) {
      tabTitle(currentPage);
      drawBrand(); drawTop(); drawNav(); if (onState) onState(); }
  } catch (e) {}
}

async function render() {
  const id = ++renderId, view = $("#view"), r = route();
  onState = null; drawNav();
  const cur = components().find((e) => e.name === r.arg);
  const titles = { dashboard: "Dashboard", c: cur ? (cur.title || cur.name) : r.arg, sounds: "Sound Manager", sequences: r.arg || "Sequences", config: "Config", backups: "Backup", updates: "Updates" };
  currentPage = titles[r.page] || "Dashboard"; tabTitle(currentPage);
  $("#title").textContent = "";
  $("#drawer").style.display = r.page === "sounds" ? "none" : "";
  $("#view").className = (r.page === "dashboard" || r.page === "c" || r.page === "sounds" || r.page === "config" || r.page === "sequences") ? "pane" : "";
  try {
    const content = await ({ dashboard: dashboardView, c: componentView, sounds: soundsView, sequences: sequencesView, config: configView, backups: backupsView, updates: updatesView }[r.page] || dashboardView)(r.arg);
    if (id === renderId) view.replaceChildren(content);
  } catch (e) { if (id === renderId) view.replaceChildren(h("div", { class: "card" }, h("b", { class: "bad" }, e.message))); }
}
function pagehead(title, sub) { return h("div", { class: "pagehead" }, h("h1", {}, title), sub ? h("p", {}, sub) : null); }

// ---------- login ----------
function showLogin() {
  const pw = h("input", { type: "password", placeholder: "Password", autofocus: true, style: "width:100%" });
  const go2 = async () => { try { await api("POST", "login", { password: pw.value }); location.reload(); } catch (e) { toast(e.message, "bad"); } };
  pw.addEventListener("keydown", (e) => { if (e.key === "Enter") go2(); });
  $("#side").style.display = "none"; $("#drawer").style.display = "none";
  $("#view").replaceChildren(h("div", { class: "card login stack" }, h("h1", {}, "Goblin Speaks"), h("p", { class: "muted" }, "Enter the password to continue."), pw, h("button", { class: "primary", on: { click: go2 } }, "Log in")));
}

// ---------- dashboard ----------
async function dashboardView() {
  const stats = h("div", { class: "card" }), seqBox = h("div", { class: "card" }), list = h("div", { class: "scroll" }), acts = h("div", { class: "scroll" });
  const add = (text, fn) => h("button", { class: "sm", on: { click: () => guard(fn) } }, text);
  const drawSeq = () => {
    const seq = sequenceEntry();
    seqBox.replaceChildren(h("div", { class: "head" }, h("h2", {}, "Sequences"), h("span", { class: "row" }, S.playing ? h("span", { class: "badge run" }, "playing " + S.playing) : null, add("+ New sequence", newSequence))),
      h("div", { class: "body row" }, seq && seq.actions.length ? seq.actions.map((a, i) => h("button", { class: "lg" + (S.playing && a.label === "Play " + S.playing ? " primary" : ""), on: { click: () => guard(async () => { await api("POST", "run", { entry: "Sequences", index: i }); setTimeout(poll, 300); }) } }, "▶ " + a.label.replace(/^Play /, ""))) : h("span", { class: "muted" }, "No sequences yet.")));
  };
  const drawComps = () => list.replaceChildren(...(components().length ? components().map((e) => h("div", { class: "item link", on: { click: () => go("c/" + enc(e.name)) } }, h("span", { class: "name" }, h("b", {}, e.title || e.name), h("span", { class: "muted" }, e.status || "")), h("span", { class: "muted" }, "›"))) : [h("div", { class: "body muted" }, "No components yet.")]));
  drawSeq(); drawComps(); onState = () => { drawSeq(); drawComps(); };
  loadStats(stats); loadActivators(acts);
  return h("div", { style: "display:contents" }, h("div", { class: "pagehead" }, h("h1", {}, "Dashboard"), h("p", {}, session.host ? session.host + (session.addresses && session.addresses.length ? " · " + session.addresses[0] : "") : "")), seqBox, stats,
    h("div", { class: "cols" },
      h("div", { class: "card fill", style: "flex:1;min-width:0" }, h("div", { class: "head" }, h("h2", {}, "Components"), add("+ Add component", () => openAdd("component"))), list),
      h("div", { class: "card fill", style: "flex:1;min-width:0" }, h("div", { class: "head" }, h("h2", {}, "Activators"), add("+ Add activator", () => openAdd("activator"))), acts)));
}
async function loadStats(box) {
  try {
    const s = await api("GET", "stats");
    if (!s.enabled) { box.replaceChildren(h("div", { class: "body muted" }, "The play log is not available.")); return; }
    const t = (n, l) => h("span", { class: "t" }, h("b", {}, n), h("span", {}, l));
    box.replaceChildren(h("div", { class: "head" }, h("h2", {}, "Plays"), h("div", { class: "row" },
      h("button", { class: "sm", on: { click: () => guard(async () => { if (await ask("Mark refill", "Record that the cards were refilled now? Plays are then counted from this moment.", "Mark refill")) { await api("POST", "mark", { label: "refill" }); loadStats(box); toast("Marked.", "good"); } }) } }, "Mark refill"),
      h("a", { href: "/api/plays.csv" }, h("button", { class: "sm ghost" }, "CSV")))),
      h("div", { class: "body strip" }, t(s.today, "today"), t(s.last_7_days, "7 days"), t(s.total, "total"), s.refill_at ? t(s.since_refill, "since refill") : null,
        h("span", { class: "muted small" }, s.last_play ? "last play " + when(s.last_play.at) + " · " + s.last_play.sequence : "", s.clock_unsynced ? " · some times logged with an unsynchronised clock" : "")));
  } catch (e) {}
}

// ---------- one component ----------
const shortLabel = (l) => l.replace(/\s*\(.*\)\s*$/, "");
async function componentView(name) {
  const entry = components().find((e) => e.name === name);
  if (!entry) return h("div", { class: "card body muted" }, "There is no component called " + name + ".");
  const status = h("span", { class: "muted" }, entry.status || ""), actions = h("div", { class: "card fill", style: "width:360px;flex:none" }), list = h("div", { class: "scroll" }), settings = h("div", { class: "card fill", style: "flex:1;min-width:0" });
  const cur = () => components().find((e) => e.name === name) || entry;
  const drawActions = () => {
    const e = cur(); status.textContent = e.status || "";
    const rows = e.actions.map((a, i) => ({ a, i })).filter((x) => x.a.kind !== "config");
    actions.replaceChildren(h("div", { class: "head" }, h("h2", {}, "Actions"), h("span", { class: "muted small" }, rows.length)), list);
    list.replaceChildren(...rows.map(({ a, i }) => {
      const running = S.busy === a.label, until = /until stopped/i.test(a.label) || a.stoppable;
      let btn;
      if (a.kind === "run") btn = running ? (a.stoppable ? h("button", { class: "sm danger", on: { click: () => guard(() => api("POST", "stop")) } }, "■ Stop") : h("span", { class: "badge run" }, "running")) : h("button", { class: "sm primary", disabled: !!S.busy, on: { click: () => guard(async () => { await api("POST", "run", { entry: name, index: i }); setTimeout(poll, 250); }) } }, "▶ Run");
      else if (a.kind === "servo") btn = h("button", { class: "sm", on: { click: () => guard(() => openServo(name, i)) } }, "Adjust…");
      else if (a.kind === "terminal") btn = h("button", { class: "sm", disabled: true, title: "Run it from goblin-speaks menu" }, "Terminal only");
      else btn = h("button", { class: "sm", on: { click: () => go("sounds") } }, "Sound Manager ›");
      return h("div", { class: "item", title: a.label }, h("span", { class: "name" }, h("span", {}, shortLabel(a.label)), until && a.kind === "run" ? h("span", { class: "muted small" }, "until stopped") : null, running ? h("span", { class: "badge run" }, "running") : null), btn);
    }));
  };
  drawActions(); onState = drawActions;
  loadSettings(settings, name, cur().title || name);
  return h("div", { style: "display:contents" }, h("div", { class: "pagehead" }, h("h1", {}, entry.title || name), h("span", { class: "muted mono small" }, "components." + name), status, componentButtons(name)), h("div", { class: "cols" }, actions, settings));
}
function settingRow(s) {
  const kind = typeof s.default === "boolean" ? "bool" : typeof s.default === "number" ? "num" : typeof s.default === "string" ? "str" : "json";
  const value = s.set ? s.value : s.default;
  const input = kind === "bool" ? h("input", { type: "checkbox", checked: !!value }) : kind === "num" ? h("input", { type: "number", step: "any", value: value ?? "" }) : kind === "str" ? h("input", { type: "text", value: value ?? "" }) : h("input", { type: "text", value: JSON.stringify(value ?? null) });
  const reset = h("input", { type: "checkbox", disabled: !s.set });
  const limit = s.limit ? " (allowed " + s.limit[0] + " to " + s.limit[1] + ")" : "";
  const read = () => { if (kind === "bool") return input.checked; if (kind === "num") return input.value === "" ? undefined : Number(input.value); if (kind === "str") return input.value; try { return JSON.parse(input.value); } catch (e) { throw new Error(s.key + ": write it as JSON, like [1, 2] or {\"a\": 1}"); } };
  const row = h("div", { class: "set", title: s.text + limit }, h("span", { class: "k" }, s.key), h("span", { class: "inp" }, input), h("span", { class: "d" }, s.text + limit),
    h("label", { class: "rs", title: "Take this setting out of the file, so the default applies" }, reset, "default"));
  const mark = () => { let ch = false; try { ch = JSON.stringify(read()) !== JSON.stringify(value); } catch (e) { ch = true; } row.className = "set" + (reset.checked ? " reset" : ch ? " changed" : ""); changed(); };
  input.addEventListener("input", mark); input.addEventListener("change", mark); reset.addEventListener("change", mark);
  let changed = () => {};
  return { s, row, read, reset, value, onChange: (f) => { changed = f; } };
}
async function loadSettings(box, name, title) {
  try {
    const data = await api("GET", "config/component/" + enc(name));
    const rows = data.settings.map(settingRow);
    const count = h("span", { class: "muted small" }), saveBtn = h("button", { class: "sm primary", disabled: true }, "Save and reload");
    const update = () => { const n = rows.filter((r) => /changed|reset/.test(r.row.className)).length; count.textContent = n ? n + " changed" : ""; saveBtn.disabled = !n; };
    rows.forEach((r) => r.onChange(update));
    const save = async () => {
      const values = {}, reset = [];
      for (const r of rows) {
        if (r.reset.checked) { reset.push(r.s.key); continue; }
        const v = r.read(); if (v === undefined) continue;
        if (JSON.stringify(v) !== JSON.stringify(r.value)) values[r.s.key] = v;
      }
      toast("Saving and reloading the components…");
      const res = await api("PUT", "config/component/" + enc(name), { values, reset });
      toast(res.message, "good"); await poll(); render();
    };
    saveBtn.addEventListener("click", () => guard(save));
    box.replaceChildren(h("div", { class: "head" }, h("h2", {}, "Settings"), h("span", { class: "row" }, count, h("button", { class: "sm ghost", on: { click: () => render() } }, "Revert"), saveBtn)), h("div", { class: "scroll" }, rows.map((r) => r.row)));
  } catch (e) { box.replaceChildren(h("div", { class: "head" }, h("h2", {}, "Settings")), h("div", { class: "body muted" }, "Settings are unavailable: " + e.message)); }
}

// ---------- servo ----------
async function openServo(entry, index) {
  const info = await api("GET", "servo?entry=" + enc(entry) + "&index=" + index);
  let angle = info.angle, moved = info.sent; const marked = {};
  const big = h("div", { class: "angle" }), mk = h("div", { class: "mk" }), slider = h("input", { type: "range", min: 0, max: info.top, value: angle });
  const marksBox = h("div", { class: "stack" });
  const close = () => { $("#modal").className = ""; $("#modal").replaceChildren(); };
  const show = () => { big.textContent = angle + "°"; slider.value = angle; mk.style.left = (angle / info.top * 100) + "%"; };
  const showMarks = () => marksBox.replaceChildren(...info.marks.map((m) => h("div", { class: "row" }, h("button", { on: { click: () => { if (!moved) { toast("Move the servo first, so the angle is one it has really been at.", "warn"); return; } marked[m.config_key] = angle; showMarks(); } } }, "Mark " + m.name + " (" + m.key + ")"),
    marked[m.config_key] != null ? h("b", { class: "good" }, marked[m.config_key] + "°") : h("span", { class: "muted" }, "not marked"), h("span", { class: "muted small" }, "config has " + m.current))));
  const move = (a) => guard(async () => { a = Math.max(0, Math.min(info.top, Math.round(a))); const r = await api("POST", "servo/go", { entry, index, angle: a }); angle = r.angle; moved = true; show(); });
  slider.addEventListener("change", () => move(Number(slider.value)));
  const step = (d) => h("button", { on: { click: () => move(angle + d) } }, (d > 0 ? "+" : "−") + Math.abs(d));
  show(); showMarks();
  $("#modal").replaceChildren(h("div", { class: "box wide" }, h("div", { class: "row", style: "justify-content:space-between" }, h("h1", {}, info.title), info.channel != null ? h("span", { class: "muted small" }, "servo channel " + info.channel) : null),
    info.sent ? null : h("p", { class: "warn small", style: "margin:6px 0 0" }, "The servo has not been moved yet. It jumps to the first angle you pick."),
    big, h("div", { class: "gauge" }, mk), slider, h("div", { class: "row", style: "justify-content:center;margin:10px 0" }, [-10, -5, -1, 1, 5, 10].map(step)), marksBox,
    h("div", { class: "row", style: "margin-top:14px" },
      h("button", { class: "primary", on: { click: () => guard(async () => { if (!Object.keys(marked).length) { toast("Mark an angle first.", "warn"); return; } toast("Saving and reloading…"); const r = await api("POST", "servo/save", { entry, index, marked }); toast(r.message, "good"); close(); await poll(); render(); }) } }, "Save marked angles"),
      h("button", { class: "ghost", on: { click: close } }, "Close"))));
  $("#modal").className = "on";
}

// ---------- sounds ----------
let soundBank = null;
async function soundsView() {
  const data = await api("GET", "sounds");
  const mouth = h("div", {});
  const newBank = () => guard(async () => {
    const r = await form("New sound bank", "A bank is a folder of sounds the machine plays from. Sequences refer to it by this name.", "Create",
      [{ name: "name", label: "Name", value: "" }, { name: "mode", label: "Play order", type: "select", options: ["sequential", "random"], value: "sequential" }]);
    if (!r) return;
    toast("Creating the bank and reloading…"); const res = await api("POST", "sounds/bank", r); soundBank = r.name.trim(); toast(res.message, "good"); await poll(); render(); });
  const addBtn = h("button", { class: "sm", on: { click: newBank } }, "+ New bank");
  if (!data.banks.length) return h("div", { style: "display:contents" }, h("div", { class: "pagehead" }, h("h1", {}, "Sound Manager")),
    h("div", { class: "card body" }, h("p", { class: "muted" }, "There are no sound banks yet."), addBtn));
  if (!data.banks.some((b) => b.name === soundBank)) soundBank = data.banks[0].name;
  const bank = data.banks.find((b) => b.name === soundBank), file = h("input", { type: "file", accept: ".mp3,.wav,.flac", multiple: true, style: "display:none" });
  const upload = () => guard(async () => {
    const files = Array.from(file.files || []); if (!files.length) return;
    let added = 0, skipped = 0;
    for (const f of files) {
      if (bank.sounds.some((x) => x.file === f.name) && !(await ask("Replace sound", f.name + " is already in this bank. Replace it?", "Replace", true))) { skipped++; continue; }
      toast("Uploading " + f.name + (files.length > 1 ? " (" + (added + skipped + 1) + " of " + files.length + ")" : "") + "…");
      await api("PUT", "sounds/upload?bank=" + enc(bank.name) + "&file=" + enc(f.name), undefined, f); added++;
    }
    file.value = "";
    toast(added + (added === 1 ? " sound" : " sounds") + " added" + (skipped ? ", " + skipped + " skipped" : "") + ".", "good"); render(); });
  file.addEventListener("change", upload);
  const pick = h("button", { class: "sm", on: { click: () => file.click() } }, "Upload sounds…");
  const settings = h("div", { class: "card", style: "display:none;flex:none" }); let settingsLoaded = false;
  const cfg = h("button", { class: "sm ghost", on: { click: () => { const open = settings.style.display === "none"; settings.style.display = open ? "" : "none"; if (open && !settingsLoaded) { settingsLoaded = true; loadSettings(settings, "sounds", "Sounds"); } } } }, "Settings");
  const rename = h("button", { class: "sm ghost", on: { click: () => guard(async () => {
    const r = await form("Rename bank", "Its folder is renamed too, and sequences that play it are updated.", "Rename", [{ name: "new_name", label: "New name", value: bank.name }]);
    if (!r || r.new_name.trim() === bank.name) return;
    toast("Renaming and reloading…"); const res = await api("POST", "sounds/bank/rename", { name: bank.name, new_name: r.new_name }); soundBank = r.new_name.trim(); toast(res.message, "good"); await poll(); render(); }) } }, "Rename");
  const remove = h("button", { class: "sm ghost", on: { click: () => guard(async () => {
    const n = bank.sounds.length;
    const r = await form("Remove bank '" + bank.name + "'?", "It is taken out of the config. Sequences that still play it must be changed first.", "Remove",
      n ? [{ name: "delete_files", type: "check", label: "Also delete its " + n + (n === 1 ? " sound" : " sounds") + " from the machine (cannot be undone)", value: false }] : [], true);
    if (!r) return;
    toast("Removing and reloading…"); const res = await api("POST", "sounds/bank/delete", { name: bank.name, delete_files: !!r.delete_files }); soundBank = null; toast(res.message, "good"); await poll(); render(); }) } }, "Remove");
const rows = bank.sounds.length ? bank.sounds.map((s) => h("div", { class: "item" }, h("span", { class: "name" }, h("span", {}, s.file), h("span", { class: "muted small" }, s.seconds + " s"), s.mouth ? h("span", { class: "badge ok" }, "mouth track") : null),
    h("span", { class: "row", style: "gap:6px;flex-wrap:nowrap" },
      h("button", { class: "sm primary", on: { click: () => guard(() => api("POST", "sounds/play", { bank: bank.name, file: s.file })) } }, "▶ Play"),
      data.lip_sync.map((l) => h("button", { class: "sm", on: { click: () => guard(() => api("POST", "sounds/lipsync", { entry: l.entry, index: l.index, bank: bank.name, file: s.file })) } }, "Lip-sync")),
      s.mouth ? h("button", { class: "sm", on: { click: () => guard(() => openMouth(mouth, bank.name, s.file)) } }, "Edit mouth") : null,
      h("a", { href: "/api/sounds/file?bank=" + enc(bank.name) + "&file=" + enc(s.file) }, h("button", { class: "sm ghost" }, "Download")),
      h("button", { class: "sm ghost", on: { click: () => guard(async () => {
        if (!(await ask("Delete " + s.file + "?", "It is removed from the machine, with its mouth track. This cannot be undone.", "Delete", true))) return;
        await api("POST", "sounds/delete", { bank: bank.name, file: s.file }); toast("Deleted " + s.file + ".", "good"); render(); }) } }, "Delete")))) : [h("div", { class: "body muted" }, "No sounds in this bank yet.")];
  return h("div", { style: "display:contents" }, h("div", { class: "pagehead" }, h("h1", {}, "Sound Manager")), mouth, settings,
    h("div", { class: "tabs" }, h("div", { class: "t" }, data.banks.map((b) => h("button", { class: "tab" + (b.name === soundBank ? " on" : ""), on: { click: () => { soundBank = b.name; render(); } } }, b.name, h("span", { class: "muted small" }, b.sounds.length))), addBtn),
      h("span", { class: "row", style: "padding-bottom:4px" }, h("span", { class: "muted small" }, bank.mode), rename, remove, cfg, file, pick)),
    h("div", { class: "card fill" }, h("div", { class: "scroll" }, rows)));
}
async function openMouth(box, bank, file) {
  const data = await api("GET", "mouth?bank=" + enc(bank) + "&file=" + enc(file));
  const levels = data.levels.slice(), hist = [], canvas = h("canvas", {});
  if (!levels.length) for (let i = 0; i < Math.ceil(data.seconds / data.step); i++) levels.push(0);
  const paint2 = () => {
    const w = canvas.width = canvas.clientWidth * devicePixelRatio, ht = canvas.height = canvas.clientHeight * devicePixelRatio, c = canvas.getContext("2d");
    c.clearRect(0, 0, w, ht); const n = Math.max(levels.length, 1), bw = w / n;
    for (let i = 0; i < data.loudness.length; i++) { c.fillStyle = "#2d3548"; const v = data.loudness[i]; c.fillRect(i * bw, ht * (1 - v), Math.max(1, bw - 1), ht * v); }
    for (let i = 0; i < n; i++) { const v = levels[i] || 0; c.fillStyle = "#6fcf97"; c.fillRect(i * bw, ht * (1 - v), Math.max(1, bw - 1), ht * v); }
  };
  let down = false;
  const at = (e) => { const r = canvas.getBoundingClientRect(); const i = Math.floor((e.clientX - r.left) / r.width * levels.length); const v = Math.max(0, Math.min(1, 1 - (e.clientY - r.top) / r.height)); if (i >= 0 && i < levels.length) { levels[i] = Math.round(v * 20) / 20; paint2(); } };
  canvas.addEventListener("pointerdown", (e) => { hist.push(levels.slice()); down = true; canvas.setPointerCapture(e.pointerId); at(e); });
  canvas.addEventListener("pointermove", (e) => { if (down) at(e); });
  canvas.addEventListener("pointerup", () => { down = false; });
  box.replaceChildren(h("div", { class: "card", style: "margin-bottom:0" }, h("div", { class: "head" }, h("h2", {}, "Mouth movements: " + file), h("button", { class: "sm ghost", on: { click: () => box.replaceChildren() } }, "Close")),
    h("p", { class: "muted small", style: "margin:0 0 8px" }, "Drag across the bars to set how open the mouth is. The dim bars are how loud the sound is. Each bar is " + data.step + " seconds."), canvas,
    h("div", { class: "row", style: "margin-top:8px" },
      h("button", { on: { click: () => guard(() => api("POST", "sounds/play", { bank, file })) } }, "▶ Play"),
      h("button", { on: { click: () => { if (hist.length) { levels.splice(0, levels.length, ...hist.pop()); paint2(); } } } }, "Undo"),
      h("button", { on: { click: () => { hist.push(levels.slice()); data.loudness.forEach((v, i) => { levels[i] = v; }); paint2(); } } }, "Use loudness"),
      h("button", { class: "primary", on: { click: () => guard(async () => { await api("PUT", "mouth?bank=" + enc(bank) + "&file=" + enc(file), { levels }); toast("Mouth track saved.", "good"); }) } }, "Save"))));
  paint2(); box.scrollIntoView();
}

// ---------- config file ----------
async function configView() {
  const data = await api("GET", "config/text");
  const area = h("textarea", { spellcheck: "false" }); area.value = data.text;
  const found = h("div", { class: "findings" });
  const check = async () => { const r = await api("POST", "config/check", { text: area.value }); found.replaceChildren(...(r.findings.length ? r.findings.map((f) => h("div", { class: f.level === "error" ? "bad" : "warn" }, f.text)) : [h("div", { class: "good" }, "No problems found.")])); return r; };
  return h("div", { style: "display:contents" }, pagehead("Config", data.path),
    h("div", { class: "card fill body", style: "padding:10px" }, h("p", { class: "muted small", style: "margin:0 0 8px" }, "Saving writes exactly this text, keeps the old file as .bak and reloads the machine. A file with errors is not saved, and neither is one that changed since you opened it."), area,
      h("div", { class: "row", style: "margin:14px 0" },
        h("button", { on: { click: () => guard(check) } }, "Check"),
        h("button", { title: "Copy the whole file as shown here", on: { click: () => guard(async () => { await copyText(area.value); toast("Config copied to the clipboard.", "good"); }) } }, "Copy to clipboard"),
        h("button", { class: "primary", on: { click: () => guard(async () => { toast("Saving and reloading…"); const r = await api("PUT", "config/text", { text: area.value, stamp: data.stamp }); toast(r.message, "good"); data.stamp = (await api("GET", "config/text")).stamp; await check(); await poll(); }) } }, "Save and reload")), found));
}

// ---------- backups ----------
async function backupsView() {
  const data = await api("GET", "backups");
  const sounds = h("input", { type: "checkbox", checked: true }), staged = h("div", {}), up = h("input", { type: "file", accept: ".zip", style: "display:none" });
  up.addEventListener("change", () => guard(async () => { const f = up.files[0]; up.value = ""; if (!f) return; toast("Reading the backup…"); await stage(api("POST", "restore/upload", undefined, f)); }));
  const stage = async (promise) => {
    const r = await promise, only = {};
    staged.replaceChildren(h("div", { class: "card" }, h("h2", {}, "Restore this backup?"), h("p", { class: "muted small" }, "Made " + (r.created ? when(r.created) : "?") + " on " + (r.host || "?") + ", version " + (r.app_version || "?")),
      h("div", { class: "list" }, r.parts.map((p) => h("div", { class: "item" }, h("label", { class: "row" }, h("input", { type: "checkbox", checked: p.part !== "plugins" || r.allow_plugins, disabled: p.part === "plugins" && !r.allow_plugins, on: { change: (e) => { only[p.part] = e.target.checked; } } }), h("span", { class: "name" }, p.part)), h("span", { class: "muted" }, p.now + " file(s) now → " + p.in_backup + " from the backup")))),
      r.allow_plugins ? null : h("p", { class: "warn small" }, "Plugins are code, so they are only restored from this page when a password is set. Use goblin-speaks restore for them."),
      h("p", { class: "muted small" }, "The current config, plugins and play log are saved first. The components reload afterwards."),
      h("div", { class: "row" }, h("button", { class: "danger", on: { click: () => guard(async () => {
        const parts = r.parts.map((p) => p.part).filter((p) => only[p] !== false && (p !== "plugins" || r.allow_plugins));
        toast("Restoring…"); const res = await api("POST", "restore/apply", { token: r.token, only: parts }); toast(res.message, "good"); staged.replaceChildren(); poll(); }) } }, "Restore"),
        h("button", { on: { click: () => staged.replaceChildren() } }, "Cancel"))));
    staged.scrollIntoView();
  };
  return h("div", {}, pagehead("Backup", "Config, sounds, plugins and the play log in one file."),
    h("div", { class: "card" }, h("h3", {}, "Make a backup"), h("div", { class: "row" }, h("label", { class: "row" }, sounds, " include sounds"),
      h("button", { class: "primary", on: { click: () => guard(async () => { toast("Making the backup…"); await api("POST", "backups", { sounds: sounds.checked }); toast("Done. Download it and keep a copy off the machine.", "good"); render(); }) } }, "Back up now"))),
    staged,
    h("div", { class: "card" }, h("h3", {}, "On this machine"), data.backups.length ? h("div", { class: "list" }, data.backups.map((b) => h("div", { class: "item" }, h("div", {}, h("div", { class: "name" }, b.name), h("div", { class: "meta" }, b.kind + " · " + (b.bytes / 1e6).toFixed(1) + " MB · " + when(b.modified * 1000))),
      h("div", { class: "row" }, h("a", { href: "/api/backups/download?kind=" + b.kind + "&name=" + enc(b.name) }, h("button", {}, "Download")), h("button", { on: { click: () => guard(() => stage(api("POST", "restore/stage", { kind: b.kind, name: b.name }))) } }, "Restore…"))))) : h("p", { class: "muted", style: "margin:0" }, "No backups yet.")),
    h("div", { class: "card" }, h("h3", {}, "Restore from a backup file"), h("div", { class: "row" }, up, h("button", { on: { click: () => up.click() } }, "Restore from a file…"))));
}

// ---------- updates ----------
async function updatesView() {
  const log = h("pre", { class: "muted small", style: "white-space:pre-wrap;max-height:260px;overflow:auto;margin:0" });
  const reloadLog = async () => { try { log.textContent = (await api("GET", "update/log")).text || "Nothing yet: no update has been started from this page."; } catch (e) {} };
  const body = h("div", {});
  const start = (payload, text) => guard(async () => { if (!(await ask("Update", text + "\n\nThe config, plugins and play log are saved first. The machine restarts when it is installed, and this page loses its connection for a minute.", "Install", false))) return; const r = await api("POST", "update", payload); toast("Started: " + r.target, "good"); setTimeout(reloadLog, 3000); });
  const fill = async () => {
    try {
      const r = await api("GET", "update/releases");
      body.replaceChildren(h("p", { class: "muted", style: "margin:0 0 12px" }, "Installed: " + (r.installed || "a development build")),
        h("div", { class: "row", style: "margin-bottom:8px" }, h("button", { class: "primary", on: { click: () => start({}, "Install the newest release of your channel?") } }, "Update to newest"),
          r.previous ? h("button", { on: { click: () => start({ previous: true }, "Go back to " + r.previous + "?") } }, "Go back to " + r.previous) : null),
        h("div", { class: "list" }, r.releases.map((x) => h("div", { class: "item" }, h("div", {}, h("span", { class: "name" }, x.tag), x.tag === r.installed ? h("span", { class: "badge ok" }, "installed") : null, x.prerelease ? h("span", { class: "badge" }, "pre-release") : null, h("div", { class: "meta" }, x.date)),
          x.tag === r.installed ? null : h("button", { on: { click: () => start({ version: x.tag }, "Install " + x.tag + "?") } }, "Install")))));
    } catch (e) { body.replaceChildren(h("p", { class: "bad" }, e.message)); }
  };
  fill(); reloadLog();
  return h("div", {}, pagehead("Updates", "Install a release, or go back to an earlier one."), h("div", { class: "card" }, h("h3", {}, "Releases"), body),
    h("div", { class: "card" }, h("div", { class: "head" }, h("h3", { style: "margin:0" }, "Last update started from this page"), h("button", { class: "ghost", on: { click: reloadLog } }, "Refresh")), log));
}

// ---------- log drawer ----------
function startLog() {
  const log = $("#log");
  const add = (t) => {
    const stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
    log.append(h("div", { class: /^>/.test(t) ? "cmd" : /error|failed|crashed/i.test(t) ? "err" : /^\[web\]/.test(t) ? "wb" : "" }, t || " "));
    while (log.childNodes.length > 1500) log.firstChild.remove();
    if (stick) log.scrollTop = log.scrollHeight;
  };
  const es = new EventSource("/api/log/stream?since=0");
  es.onmessage = (e) => { const t = JSON.parse(e.data); add(t); if (/^[<>]|Sequence '/.test(t)) setTimeout(poll, 200); };
  const size = (cls) => { $("#drawer").className = cls; $("#drawlabel").textContent = cls === "min" ? "Show log" : "Log"; };
  $("#logmin").addEventListener("click", () => size($("#drawer").className === "min" ? "" : "min"));
  $("#logtall").addEventListener("click", () => size($("#drawer").className === "tall" ? "" : "tall"));
}

async function init() {
  session = await (await fetch("/api/session", { headers: { "X-Goblin": "1" } })).json();
  if (session.error) { document.body.textContent = session.error; return; }
  $("#brandver").textContent = /^v/.test(session.version) ? session.version : "v" + session.version;
  $("#ver").textContent = session.host || "";
  if (session.banner) { $("#banner").style.display = "block"; $("#banner").textContent = session.banner; }
  if (!session.logged_in) { showLogin(); return; }
  await poll(); drawTop();
  startLog();
  window.addEventListener("hashchange", render);
  $("#burger").addEventListener("click", () => { $("#side").className = $("#side").className === "open" ? "" : "open"; });
  $("#stop").addEventListener("click", () => guard(async () => { await api("POST", "stop"); toast("Stopped.", "good"); setTimeout(poll, 300); }));
  setInterval(poll, 2000);
  render();
}
""" + SETUP_JS + TIMELINE_JS + """
init();
"""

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
function when(iso) { try { return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); } catch (e) { return iso; } }

let session = {}, S = { entries: [] }, renderId = 0, onState = null;
const TOOLS = [["sounds", "Sounds"], ["config", "Config file"], ["backups", "Backups"], ["updates", "Updates"]];

// ---------- routing and chrome ----------
function route() { const p = (location.hash || "#/").slice(2).split("/"); return { page: p[0] || "dashboard", arg: decodeURIComponent(p.slice(1).join("/")) }; }
function go(path) { if (location.hash === "#/" + path) render(); else location.hash = "#/" + path; }
function components() { return (S.entries || []).filter((e) => e.name !== "Sequences"); }

function drawNav() {
  const r = route(), nav = $("#nav"); nav.replaceChildren();
  const item = (label, path, on, running) => h("button", { class: "navitem" + (on ? " on" : ""), on: { click: () => { $("#side").className = ""; go(path); } } }, h("span", {}, label), running ? h("span", { class: "dot run" }) : null);
  nav.append(item("Dashboard", "", r.page === "dashboard"));
  nav.append(h("div", { class: "group" }, "Components"));
  for (const e of components()) nav.append(item(e.name, "c/" + enc(e.name), r.page === "c" && r.arg === e.name, S.busy && e.actions.some((a) => a.label === S.busy)));
  nav.append(h("div", { class: "group" }, "Tools"));
  for (const [id, label] of TOOLS) nav.append(item(label, id, r.page === id));
  if (session.auth === "password") nav.append(h("div", { class: "group" }, "Session"), h("button", { class: "navitem", on: { click: async () => { await api("POST", "logout"); location.reload(); } } }, "Log out"));
}
function drawTop() {
  const pill = $("#pill"), busy = S.busy || S.playing || S.reloading;
  pill.className = busy ? "busy" : "idle";
  pill.replaceChildren(h("span", { class: "dot" }), S.reloading ? "Reloading…" : S.busy ? "Running: " + S.busy : S.playing ? "Playing: " + S.playing : "Idle");
}
async function poll() {
  try {
    const d = await api("GET", "state");
    const changed = JSON.stringify(d) !== JSON.stringify(S);
    S = d;
    if (changed) { drawTop(); drawNav(); if (onState) onState(); }
  } catch (e) {}
}

async function render() {
  const id = ++renderId, view = $("#view"), r = route();
  onState = null; drawNav();
  const titles = { dashboard: "Dashboard", c: r.arg, sounds: "Sounds", config: "Config file", backups: "Backups", updates: "Updates" };
  document.title = (titles[r.page] || "Goblin Speaks") + " · Goblin Speaks";
  $("#title").textContent = titles[r.page] || "";
  try {
    const content = await ({ dashboard: dashboardView, c: componentView, sounds: soundsView, config: configView, backups: backupsView, updates: updatesView }[r.page] || dashboardView)(r.arg);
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
  const seq = (S.entries || []).find((e) => e.name === "Sequences");
  const stats = h("div", {});
  const seqBox = h("div", { class: "card" });
  const compBox = h("div", {});
  const drawSeq = () => {
    seqBox.replaceChildren(h("div", { class: "head" }, h("h3", { style: "margin:0" }, "Play a sequence"), S.playing ? h("span", { class: "badge run" }, "playing " + S.playing) : null),
      seq ? h("div", { class: "grid" }, seq.actions.map((a, i) => h("button", { class: "big" + (S.playing && a.label === "Play " + S.playing ? " primary" : ""), on: { click: () => guard(async () => { await api("POST", "run", { entry: "Sequences", index: i }); setTimeout(poll, 300); }) } }, "▶  " + a.label.replace(/^Play /, ""))))
          : h("div", { class: "muted" }, "No sequences are configured."));
  };
  const drawComps = () => compBox.replaceChildren(h("h3", {}, "Components"), h("div", { class: "grid" }, components().map((e) => h("button", { class: "linkcard", on: { click: () => go("c/" + enc(e.name)) } }, h("div", { class: "t" }, e.name), h("div", { class: "s" }, e.status || (e.actions.length + " actions"))))));
  drawSeq(); drawComps(); onState = () => { drawSeq(); drawComps(); };
  loadStats(stats);
  return h("div", {}, pagehead("Dashboard", session.host ? session.host + (session.addresses && session.addresses.length ? " · " + session.addresses[0] : "") : ""), seqBox, stats, compBox);
}
async function loadStats(box) {
  try {
    const s = await api("GET", "stats");
    if (!s.enabled) { box.replaceChildren(h("div", { class: "card muted" }, "The play log is not available.")); return; }
    const tile = (n, l) => h("div", { class: "tile" }, h("div", { class: "n" }, n), h("div", { class: "l" }, l));
    box.replaceChildren(h("div", { class: "card" }, h("div", { class: "head" }, h("h3", { style: "margin:0" }, "Plays"),
      h("div", { class: "row" },
        h("button", { on: { click: () => guard(async () => { if (await ask("Mark refill", "Record that the cards were refilled now? Plays are then counted from this moment.", "Mark refill")) { await api("POST", "mark", { label: "refill" }); loadStats(box); toast("Marked.", "good"); } }) } }, "Mark refill"),
        h("a", { href: "/api/plays.csv" }, h("button", {}, "Download CSV")))),
      h("div", { class: "grid" }, tile(s.today, "today"), tile(s.last_7_days, "last 7 days"), tile(s.total, "total"), tile(s.refill_at ? s.since_refill : "–", s.refill_at ? "since refill" : "no refill marked")),
      h("p", { class: "muted small", style: "margin:12px 0 0" }, s.last_play ? "Last play " + when(s.last_play.at) + " · " + s.last_play.sequence : "No plays yet.", s.clock_unsynced ? "  Some times were logged while the clock was not synchronised." : "")));
  } catch (e) {}
}

// ---------- one component ----------
async function componentView(name) {
  const entry = components().find((e) => e.name === name);
  if (!entry) return h("div", { class: "card muted" }, "There is no component called " + name + ".");
  const status = h("p", {}, entry.status || ""), servo = h("div", {}), actions = h("div", { class: "card" }), settings = h("div", {});
  const cur = () => components().find((e) => e.name === name) || entry;
  const run = (e, i) => guard(async () => { await api("POST", "run", { entry: name, index: i }); setTimeout(poll, 250); });
  const drawActions = () => {
    const e = cur(); status.textContent = e.status || "";
    const list = e.actions.map((a, i) => ({ a, i })).filter((x) => x.a.kind !== "config");
    actions.replaceChildren(h("div", { class: "head" }, h("h3", { style: "margin:0" }, "Actions")), h("div", { class: "list" }, list.map(({ a, i }) => {
      const running = S.busy === a.label;
      let btn;
      if (a.kind === "run") btn = running ? (a.stoppable ? h("button", { class: "danger", on: { click: () => guard(() => api("POST", "stop")) } }, "Stop") : h("span", { class: "badge run" }, "running")) : h("button", { class: "primary", disabled: !!S.busy, on: { click: () => run(e, i) } }, "Run");
      else if (a.kind === "servo") btn = h("button", { on: { click: () => guard(() => openServo(servo, name, i)) } }, "Adjust…");
      else if (a.kind === "terminal") btn = h("button", { disabled: true, title: "Run it from goblin-speaks menu" }, "Needs a terminal");
      else btn = h("button", { on: { click: () => go("sounds") } }, "Open in Sounds");
      return h("div", { class: "item" }, h("div", {}, h("div", { class: "name" }, a.label, running ? h("span", { class: "badge run" }, "running") : null)), btn);
    })));
  };
  drawActions(); onState = drawActions;
  loadSettings(settings, name);
  return h("div", {}, pagehead(name, null), status, servo, actions, settings);
}
function settingRow(s) {
  const kind = typeof s.default === "boolean" ? "bool" : typeof s.default === "number" ? "num" : typeof s.default === "string" ? "str" : "json";
  const value = s.set ? s.value : s.default;
  const input = kind === "bool" ? h("input", { type: "checkbox", checked: !!value }) : kind === "num" ? h("input", { type: "number", step: "any", value: value ?? "" }) : kind === "str" ? h("input", { type: "text", value: value ?? "" }) : h("input", { type: "text", value: JSON.stringify(value ?? null) });
  const reset = h("input", { type: "checkbox", disabled: !s.set });
  const limit = s.limit ? "  ·  allowed " + s.limit[0] + " to " + s.limit[1] : "";
  const read = () => { if (kind === "bool") return input.checked; if (kind === "num") return input.value === "" ? undefined : Number(input.value); if (kind === "str") return input.value; try { return JSON.parse(input.value); } catch (e) { throw new Error(s.key + ": write it as JSON, like [1, 2] or {\"a\": 1}"); } };
  const row = h("tr", {}, h("td", { class: "k" }, h("b", {}, s.key), h("div", { class: "muted small" }, s.text + limit)),
    h("td", {}, h("div", { class: "inp" }, input), s.set ? null : h("div", { class: "muted small" }, "default")),
    h("td", { class: "small muted", style: "white-space:nowrap" }, h("label", {}, reset, " use default")));
  const mark = () => { let ch = false; try { ch = JSON.stringify(read()) !== JSON.stringify(value); } catch (e) { ch = true; } row.className = reset.checked ? "reset" : ch ? "changed" : ""; };
  input.addEventListener("input", mark); input.addEventListener("change", mark); reset.addEventListener("change", mark);
  return { s, row, read, reset, value };
}
async function loadSettings(box, name) {
  try {
    const data = await api("GET", "config/component/" + enc(name));
    if (!data.settings.length) { box.replaceChildren(); return; }
    const rows = data.settings.map(settingRow);
    const save = async () => {
      const values = {}, reset = [];
      for (const r of rows) {
        if (r.reset.checked) { reset.push(r.s.key); continue; }
        const v = r.read(); if (v === undefined) continue;
        if (JSON.stringify(v) !== JSON.stringify(r.value)) values[r.s.key] = v;
      }
      if (!Object.keys(values).length && !reset.length) { toast("Nothing changed."); return; }
      toast("Saving and reloading the components…");
      const res = await api("PUT", "config/component/" + enc(name), { values, reset });
      toast(res.message, "good"); await poll(); render();
    };
    box.replaceChildren(h("div", { class: "card" }, h("div", { class: "head" }, h("h3", { style: "margin:0" }, "Settings"), h("button", { class: "primary", on: { click: () => guard(save) } }, "Save and reload")),
      h("p", { class: "muted small", style: "margin:0 0 6px" }, "Saving keeps your comments and a .bak copy of the old file, then reloads the components. Changed settings are highlighted."),
      h("table", { class: "settings" }, rows.map((r) => r.row))));
  } catch (e) { box.replaceChildren(h("div", { class: "card muted" }, "Settings are unavailable: " + e.message)); }
}

// ---------- servo ----------
async function openServo(box, entry, index) {
  const info = await api("GET", "servo?entry=" + enc(entry) + "&index=" + index);
  let angle = info.angle, moved = info.sent; const marked = {};
  const big = h("div", { class: "angle" }), mk = h("div", { class: "mk" }), slider = h("input", { type: "range", min: 0, max: info.top, value: angle });
  const marksBox = h("div", { class: "stack" });
  const show = () => { big.textContent = angle + "°"; slider.value = angle; mk.style.left = (angle / info.top * 100) + "%"; };
  const showMarks = () => marksBox.replaceChildren(info.marks.map((m) => h("div", { class: "row" }, h("button", { on: { click: () => { if (!moved) { toast("Move the servo first, so the angle is one it has really been at.", "warn"); return; } marked[m.config_key] = angle; showMarks(); } } }, "Mark " + m.name + " (" + m.key + ")"),
    h("span", {}, marked[m.config_key] != null ? h("b", { class: "good" }, marked[m.config_key] + "°") : h("span", { class: "muted" }, "not marked"), h("span", { class: "muted small" }, "   config has " + m.current)))));
  const move = (a) => guard(async () => { a = Math.max(0, Math.min(info.top, Math.round(a))); const r = await api("POST", "servo/go", { entry, index, angle: a }); angle = r.angle; moved = true; show(); });
  slider.addEventListener("change", () => move(Number(slider.value)));
  const step = (d) => h("button", { on: { click: () => move(angle + d) } }, (d > 0 ? "+" : "−") + Math.abs(d));
  show(); showMarks();
  box.replaceChildren(h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, info.title), info.channel != null ? h("span", { class: "muted small" }, "servo channel " + info.channel) : null),
    info.sent ? null : h("p", { class: "warn small" }, "The servo has not been moved yet. It jumps to the first angle you pick."),
    big, h("div", { class: "gauge" }, mk), slider, h("div", { class: "row", style: "justify-content:center;margin:12px 0" }, [-10, -5, -1, 1, 5, 10].map(step)),
    marksBox,
    h("div", { class: "row", style: "margin-top:16px" },
      h("button", { class: "primary", on: { click: () => guard(async () => { if (!Object.keys(marked).length) { toast("Mark an angle first.", "warn"); return; } toast("Saving and reloading…"); const r = await api("POST", "servo/save", { entry, index, marked }); toast(r.message, "good"); box.replaceChildren(); await poll(); }) } }, "Save marked angles"),
      h("button", { class: "ghost", on: { click: () => box.replaceChildren() } }, "Close"))));
  box.scrollIntoView();
}

// ---------- sounds ----------
async function soundsView() {
  const data = await api("GET", "sounds");
  const mouth = h("div", {});
  const cards = data.banks.map((bank) => {
    const file = h("input", { type: "file", accept: ".mp3,.wav,.flac" });
    return h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, bank.name, h("span", { class: "badge" }, bank.mode), bank.mouth_tracks ? h("span", { class: "badge ok" }, "mouth tracks") : null), h("span", { class: "muted small" }, bank.sounds.length + " sounds")),
      bank.sounds.length ? h("div", { class: "list" }, bank.sounds.map((s) => h("div", { class: "item" }, h("div", {}, h("div", { class: "name" }, s.file), h("div", { class: "meta" }, s.seconds + " s")),
        h("div", { class: "row" },
          h("button", { class: "primary", on: { click: () => guard(() => api("POST", "sounds/play", { bank: bank.name, file: s.file })) } }, "Play"),
          data.lip_sync.map((l) => h("button", { on: { click: () => guard(() => api("POST", "sounds/lipsync", { entry: l.entry, index: l.index, bank: bank.name, file: s.file })) } }, "Lip-sync")),
          s.mouth ? h("button", { on: { click: () => guard(() => openMouth(mouth, bank.name, s.file)) } }, "Mouth…") : null,
          h("a", { href: "/api/sounds/file?bank=" + enc(bank.name) + "&file=" + enc(s.file) }, h("button", { class: "ghost" }, "Download")))))) : h("p", { class: "muted" }, "No sounds in this bank yet."),
      h("div", { class: "row", style: "margin-top:14px" }, file, h("button", { on: { click: () => guard(async () => {
        const f = file.files[0]; if (!f) throw new Error("Choose a file first.");
        if (bank.sounds.some((s) => s.file === f.name) && !(await ask("Replace sound", f.name + " is already in this bank. Replace it?", "Replace", true))) return;
        toast("Uploading…"); await api("PUT", "sounds/upload?bank=" + enc(bank.name) + "&file=" + enc(f.name), undefined, f); toast("Added " + f.name, "good"); render(); }) } }, "Upload")));
  });
  return h("div", {}, pagehead("Sounds", "Play, lip-sync, upload and download sounds, and edit their mouth movements."), mouth, cards.length ? cards : h("div", { class: "card muted" }, "No sound banks are configured."));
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
  box.replaceChildren(h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, "Mouth movements: " + file), h("button", { class: "ghost", on: { click: () => box.replaceChildren() } }, "Close")),
    h("p", { class: "muted small", style: "margin:0 0 10px" }, "Drag across the bars to set how open the mouth is. The dim bars are how loud the sound is. Each bar is " + data.step + " seconds."), canvas,
    h("div", { class: "row", style: "margin-top:12px" },
      h("button", { on: { click: () => guard(() => api("POST", "sounds/play", { bank, file })) } }, "Play"),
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
  const check = async () => { const r = await api("POST", "config/check", { text: area.value }); found.replaceChildren(r.findings.length ? r.findings.map((f) => h("div", { class: f.level === "error" ? "bad" : "warn" }, f.text)) : h("div", { class: "good" }, "No problems found.")); return r; };
  return h("div", {}, pagehead("Config file", data.path),
    h("div", { class: "card" }, h("p", { class: "muted small", style: "margin:0 0 10px" }, "Saving writes exactly this text, keeps the old file as .bak and reloads the machine. A file with errors is not saved, and neither is one that changed since you opened it."), area,
      h("div", { class: "row", style: "margin:14px 0" },
        h("button", { on: { click: () => guard(check) } }, "Check"),
        h("button", { class: "primary", on: { click: () => guard(async () => { toast("Saving and reloading…"); const r = await api("PUT", "config/text", { text: area.value, stamp: data.stamp }); toast(r.message, "good"); data.stamp = (await api("GET", "config/text")).stamp; await check(); await poll(); }) } }, "Save and reload")), found));
}

// ---------- backups ----------
async function backupsView() {
  const data = await api("GET", "backups");
  const sounds = h("input", { type: "checkbox", checked: true }), staged = h("div", {}), up = h("input", { type: "file", accept: ".zip" });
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
  return h("div", {}, pagehead("Backups", "Config, sounds, plugins and the play log in one file."),
    h("div", { class: "card" }, h("h3", {}, "Make a backup"), h("div", { class: "row" }, h("label", { class: "row" }, sounds, " include sounds"),
      h("button", { class: "primary", on: { click: () => guard(async () => { toast("Making the backup…"); await api("POST", "backups", { sounds: sounds.checked }); toast("Done. Download it and keep a copy off the machine.", "good"); render(); }) } }, "Back up now"))),
    staged,
    h("div", { class: "card" }, h("h3", {}, "On this machine"), data.backups.length ? h("div", { class: "list" }, data.backups.map((b) => h("div", { class: "item" }, h("div", {}, h("div", { class: "name" }, b.name), h("div", { class: "meta" }, b.kind + " · " + (b.bytes / 1e6).toFixed(1) + " MB · " + when(b.modified * 1000))),
      h("div", { class: "row" }, h("a", { href: "/api/backups/download?kind=" + b.kind + "&name=" + enc(b.name) }, h("button", {}, "Download")), h("button", { on: { click: () => guard(() => stage(api("POST", "restore/stage", { kind: b.kind, name: b.name }))) } }, "Restore…"))))) : h("p", { class: "muted", style: "margin:0" }, "No backups yet.")),
    h("div", { class: "card" }, h("h3", {}, "Restore from a file"), h("div", { class: "row" }, up, h("button", { on: { click: () => guard(async () => { const f = up.files[0]; if (!f) throw new Error("Choose a backup file first."); toast("Reading the backup…"); await stage(api("POST", "restore/upload", undefined, f)); }) } }, "Check it…"))));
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
  $("#ver").textContent = (session.host ? session.host + " · " : "") + (/^v/.test(session.version) ? session.version : "v" + session.version);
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
init();
"""

"""The timeline editor for sequences: sounds on the top lane, one lane for each component below it.

One kind of timeline, saved as the ordinary list of steps:
  - the sounds that play one after another are ONE `sound:` step (a list of banks) drawn as one box per bank,
    laid end to end using each bank's longest sound (solid = the shortest, hatched = up to the longest);
  - every other block is a leaf of one `parallel` group. It starts at a number of seconds, or when a bank
    starts / ends / when all the sounds end (a $reference delay), and it lasts a number of seconds, or the
    same as a run of the banks (audio_data / during).
The ruler is the latest possible time. A sequence the timeline cannot draw is left to the step cards."""
TIMELINE_JS = r"""
// ---------- timeline editor ----------
const TL = { sel: null, pps: 50, zoom: 1 };
const ROW = 44, GUESS = 3, MINW = 10;
function actionOf(component, action) { const i = compInfo(component); return i ? i.actions.find((a) => a.name === action) || null : null; }
function hasArgOf(a, name) { return !!(a && a.args.some((x) => x.name === name)); }
function noRefs(args) { return !Object.values(args || {}).some((v) => typeof v === "string" && v[0] === "$"); }
function bankOf(ref) { return String(ref).split("/")[0]; }
function bankInfo(name) { return (SEQ.sounds.banks || []).find((b) => b.name === name); }
function soundLength(ref) {          // [shortest, longest] seconds this sound could last, or null if unknown
  const b = bankInfo(bankOf(ref)); if (!b || !b.sounds.length) return null;
  const file = String(ref).split("/").slice(1).join("/");
  const list = file ? b.sounds.filter((s) => s.file === file || s.file.replace(/\.[^.]+$/, "") === file) : b.sounds;
  if (!list.length) return null;
  const t = list.map((s) => s.seconds); return [Math.min(...t), Math.max(...t)];
}
const lenRange = (ref) => soundLength(ref) || [GUESS, GUESS];
const outRef = (m) => "$" + (m.out || "audio");

// ----- steps -> model -----
// model: { out, refs: [bank refs played in order], items: [ {kind:"sound", ref, start} | block ] }
// block: { kind:"block", component, action, args, start, len }
//   start: {sec} | {bank, edge:"start"|"end", plus} | {all:true, plus}      len: null | {sec} | {from, to}
function parseStart(d, ref, banks) {
  if (d === undefined) return { sec: 0 };
  if (typeof d === "number") return d >= 0 ? { sec: d } : null;
  let base = d, plus = 0;
  if (Array.isArray(d)) { if (d.length !== 2 || typeof d[0] !== "string" || typeof d[1] !== "number" || d[1] < 0) return null; base = d[0]; plus = d[1]; }
  if (typeof base !== "string" || !banks) return null;
  if (base === ref) return { all: true, plus };
  for (const edge of ["start", "end"]) {
    const pre = ref + "." + edge + "s."; if (base.startsWith(pre)) { const i = banks.indexOf(base.slice(pre.length)); return i < 0 ? null : { bank: i, edge, plus }; }
  }
  return null;
}
function parseModel(steps) {
  const m = { out: null, refs: [], items: [] };
  let rest = steps;
  const s0 = steps[0];
  if (s0 && typeof s0 === "object" && "sound" in s0 && s0.delay === undefined) {
    if (Object.keys(s0).some((k) => k !== "sound" && k !== "output")) return null;
    const refs = Array.isArray(s0.sound) ? s0.sound : [s0.sound];
    if (!refs.length || refs.some((r) => typeof r !== "string" || !r || r[0] === "$")) return null;
    if (new Set(refs.map(bankOf)).size !== refs.length) return null;
    if (s0.output !== undefined && typeof s0.output !== "string") return null;
    m.refs = refs; m.out = s0.output || null; rest = steps.slice(1);
  }
  if (rest.length > 1) return null;
  const banks = m.refs.map(bankOf), ref = outRef(m), n = banks.length;
  let leaves = [];
  if (rest.length) { const g = rest[0]; leaves = g && Array.isArray(g.parallel) && Object.keys(g).length === 1 ? g.parallel : [g]; }
  for (const l of leaves) {
    if (!l || typeof l !== "object") return null;
    if ("sound" in l) {
      if (Object.keys(l).some((k) => k !== "sound" && k !== "delay") || typeof l.sound !== "string" || !l.sound || l.sound[0] === "$") return null;
      const st = parseStart(l.delay, ref, null); if (!st) return null;
      m.items.push({ kind: "sound", ref: l.sound, start: st.sec }); continue;
    }
    if (typeof l.component !== "string" || typeof l.action !== "string" || Object.keys(l).some((k) => !["component", "action", "args", "delay"].includes(k))) return null;
    const info = actionOf(l.component, l.action); if (!info) return null;
    const args = Object.assign({}, l.args || {}), b = { kind: "block", component: l.component, action: l.action, args, start: { sec: 0 }, len: null };
    if (args.audio_data === ref) {
      if (!n || l.delay !== undefined) return null;
      delete args.audio_data; const d = args.during; delete args.during;
      if (d === undefined) b.len = { from: 0, to: n - 1 };
      else {
        const idx = (Array.isArray(d) ? d : [d]).map((x) => banks.indexOf(x)), lo = Math.min(...idx), hi = Math.max(...idx);
        if (!idx.length || idx.some((i) => i < 0) || new Set(idx).size !== idx.length || idx.length !== hi - lo + 1) return null;
        b.len = { from: lo, to: hi };
      }
      if (!hasArgOf(info, "during") && !(b.len.from === 0 && b.len.to === n - 1)) return null;
    } else {
      if ("during" in args || "audio_data" in args && typeof args.audio_data === "string" && args.audio_data[0] === "$") return null;
      if (hasArgOf(info, "duration") && "duration" in args) { if (typeof args.duration !== "number") return null; b.len = { sec: args.duration }; delete args.duration; }
      const st = parseStart(l.delay, ref, n ? banks : null); if (!st) return null; b.start = st;
    }
    if (!noRefs(args)) return null;
    m.items.push(b);
  }
  return m;
}

// ----- model -> steps -----
function compileModel(m) {
  const banks = m.refs.map(bankOf), ref = outRef(m), n = banks.length;
  const leaves = m.items.map((it) => {
    if (it.kind === "sound") { const o = { sound: it.ref }; if (it.start) o.delay = it.start; return o; }
    const info = actionOf(it.component, it.action), args = Object.assign({}, it.args), o = { component: it.component, action: it.action };
    let delay;
    if (it.len && it.len.from !== undefined) {
      args.audio_data = ref;
      if (hasArgOf(info, "during") && !(it.len.from === 0 && it.len.to === n - 1)) args.during = banks.slice(it.len.from, it.len.to + 1);
    } else {
      if (it.len && hasArgOf(info, "duration")) args.duration = it.len.sec;
      const s = it.start;
      if (s.sec !== undefined) { if (s.sec) delay = s.sec; }
      else { const base = s.all ? ref : ref + "." + s.edge + "s." + banks[s.bank]; delay = s.plus ? [base, s.plus] : base; }
    }
    if (Object.keys(args).length) o.args = args;
    if (delay !== undefined) o.delay = delay;
    return o;
  });
  const out = [];
  if (n) {
    const head = { sound: n === 1 ? m.refs[0] : m.refs.slice() };
    if (m.out || m.items.some((it) => it.kind === "block" && (it.len && it.len.from !== undefined || it.start.sec === undefined))) head.output = m.out || "audio";
    out.push(head);
  }
  if (leaves.length === 1) out.push(leaves[0]); else if (leaves.length) out.push({ parallel: leaves });
  return out;
}
function modelChanged(redrawToo) { SEQ.steps = compileModel(SEQ.model); changed(); if (redrawToo) redraw(); }

// ----- layout: the latest possible time of everything -----
function layout(m) {
  const pos = [];       // per bank: where it can start latest, its shortest and longest length
  let t = 0;
  m.refs.forEach((r) => { const [lo, hi] = lenRange(r); pos.push({ at: t, lo, hi }); t += hi; });
  return { pos, total: t };
}
function estimateOf(it) {        // [shortest, longest] seconds a component says an action takes, from its settings
  const c = (SEQ.setup.components || []).find((x) => x.name === it.component), e = c && c.estimates && c.estimates[it.action];
  if (!e) return null;
  let lo = e[0], hi = e[1]; const rep = e[2];
  if (rep) { const n = Math.max(1, Math.round(Number((it.args || {})[rep.repeat]) || 1)); lo = lo * n + rep.gap * (n - 1); hi = hi * n + rep.gap * (n - 1); }
  return [lo, hi];
}
function placeBlock(it, L, m) {      // { left, parts:[{solid, tail}] } in seconds
  if (it.kind === "sound") { const [lo, hi] = lenRange(it.ref); return { left: it.start, parts: [{ solid: lo, tail: hi - lo }] }; }
  if (it.len && it.len.from !== undefined) {
    const a = L.pos[it.len.from], parts = [];
    for (let i = it.len.from; i <= it.len.to; i++) parts.push({ solid: L.pos[i].lo, tail: L.pos[i].hi - L.pos[i].lo });
    return { left: a ? a.at : 0, parts };
  }
  const s = it.start; let left = 0;
  if (s.sec !== undefined) left = s.sec;
  else if (s.all) left = L.total + s.plus;
  else { const p = L.pos[s.bank]; left = (p ? (s.edge === "start" ? p.at : p.at + p.hi) : 0) + s.plus; }
  return { left, parts: [it.len ? { solid: it.len.sec, tail: 0 } : (() => { const e = estimateOf(it); return e ? { solid: e[0], tail: e[1] - e[0] } : { solid: 0, tail: 0 }; })()] };
}
const extent = (pl) => pl.left + Math.max(pl.parts.reduce((x, p) => x + p.solid + p.tail, 0), (MINW + 2) / (TL.pps || 50));

// ----- helpers -----
function lanes() {       // one lane per thing a component can do at once: its class's LANES, else one lane for it
  const out = [];
  for (const c of (SEQ.setup.components || [])) {
    const info = compInfo(c.name), declared = (info && info.lanes) || [];
    if (!declared.length) { out.push({ name: c.name, key: c.name, title: c.title, sub: c.name, actions: null, listed: [] }); continue; }
    const listed = declared.flatMap((l) => l.actions);
    declared.forEach((l, i) => out.push({ name: c.name, key: c.name + "/" + l.name, title: l.name, sub: c.title, actions: l.actions, listed, first: i === 0 }));
    out.push({ name: c.name, key: c.name + "/other", title: c.title, sub: c.name, actions: null, listed, other: true });
  }
  return out;
}
const inLane = (lane, it) => it.kind === "block" && it.component === lane.name && (lane.actions ? lane.actions.includes(it.action) : !lane.listed.includes(it.action));
function packRows(list, a, b) {      // greedy rows so overlapping blocks do not share a row
  const rows = [], placed = [];
  list.forEach((it) => {
    const lo = a(it), hi = b(it);
    let r = rows.findIndex((end) => end <= lo + 1e-9);
    if (r < 0) { r = rows.length; rows.push(0); }
    rows[r] = hi; placed.push({ it, row: r });
  });
  return { placed, count: Math.max(1, rows.length) };
}
function labelFor(b) { return b.action.replace(/_/g, " "); }
function pickAction(lane, title, ok) {
  const info = compInfo(lane.name);
  if (!info) { toast("That component has no actions to place.", "bad"); return Promise.resolve(null); }
  let names = info.actions.map((a) => a.name);
  if (lane.actions) names = lane.actions.concat(lane.first ? names.filter((n) => !lane.listed.includes(n)) : []);   // the first lane also offers what no lane lists
  return form(title, "", ok, [{ name: "action", label: "What should it do?", type: "select", options: names, value: names[0] }]);
}
function argFields(holder, info, hide) {
  holder.args = holder.args || {};
  return (info ? info.args : []).filter((a) => !hide.includes(a.name)).map((a) => argRow(holder, a, []));
}
function panelShell(kicker, title, doc, body) {
  return h("div", { class: "tlpanel" }, h("div", { class: "lbl" }, kicker), h("div", { class: "tltitle" }, title), doc ? h("div", { class: "muted small" }, doc) : null, ...body.filter(Boolean));
}
const field = (k, ...v) => h("div", { class: "tlfield" }, h("div", { class: "lbl" }, k), ...v);
const pick = (sel) => { TL.sel = sel; redraw(); };
function bankNames() { const names = (SEQ.sounds.banks || []).map((b) => b.name); if (!names.length) throw new Error("Make a sound bank first, on the Sounds page."); return names; }
function defaultsFor(info, skip) { const args = {}; for (const a of (info ? info.args : [])) if (a.required && !skip.includes(a.name) && a.default != null) args[a.name] = a.default; return args; }

// ----- drawing -----
function timelineView(m) {
  const L = layout(m);
  const placed = m.items.map((it) => ({ it, pl: placeBlock(it, L, m) }));
  const end = Math.max(12, L.total + (m.refs.length ? 5 : 2), ...placed.map((x) => extent(x.pl) + 2));
  const room = Math.max(420, (window.innerWidth || 1200) - 176 - 210 - 250 - 150 - 90);     // squeeze to fit the screen when it can
  const pps = TL.pps = Math.max(10, Math.min(160, Math.floor(Math.max(22, Math.min(50, room / Math.ceil(end))) * TL.zoom)));
  const width = Math.ceil(end) * pps;
  const root = h("div", { class: "tlt" }), labels = h("div", { class: "tllabels" }), area = h("div", { class: "tlarea", style: "width:" + width + "px" });
  const ruler = h("div", { class: "tlruler" }); for (let s = 0; s <= end; s += 2) ruler.append(h("span", { style: "left:" + s * pps + "px" }, s + " s"));
  labels.append(h("div", { class: "tlh", title: "The ruler shows the latest each thing could happen" }, "latest possible")); area.append(ruler);

  const piece = (cls, solid, tail, text) => h("div", { class: "tlpart" },
    h("div", { class: "tlsolid " + cls, style: "width:" + Math.max(MINW, solid * pps) + "px" }, solid * pps >= 44 ? text : ""),
    tail > 0.01 ? h("div", { class: "tltail " + cls, style: "width:" + tail * pps + "px" }) : null);
  const addLane = (title, sub, rowsOf, pinned, onAdd) => {
    const packed = packRows(rowsOf, (x) => x.pl.left, (x) => extent(x.pl)), height = packed.count * ROW + 6;
    labels.append(h("div", { class: "tlname", style: "height:" + height + "px" }, h("b", {}, title), pinned ? h("span", { class: "badge" }, "pinned") : h("span", { class: "muted mono small" }, sub)));
    const lane = h("div", { class: "tllane", style: "height:" + height + "px" });
    lane.addEventListener("click", (e) => { if (e.target === lane) onAdd(Math.max(0, Math.round((e.clientX - lane.getBoundingClientRect().left) / pps * 2) / 2)); });
    packed.placed.forEach(({ it: x, row }) => {
      const { it, pl } = x, sel = TL.sel && TL.sel.it === it;
      const snd = false;
      const parts = pl.parts.map((p, i) => piece(snd ? "snd" : "act", p.solid, p.tail, i === 0 ? (it.kind === "sound" ? it.ref : labelFor(it) + (it.len && it.len.sec != null ? " · " + it.len.sec + " s" : "")) : ""));
      const blk = h("div", { class: "tlitem" + (sel ? " sel" : "") + (it.kind === "sound" || it.kind === "block" && it.start && it.start.sec !== undefined && !(it.len && it.len.from !== undefined) ? " movable" : ""), title: it.kind === "sound" ? it.ref : labelFor(it), style: "left:" + pl.left * pps + "px;top:" + (3 + row * ROW) + "px" }, ...parts);
      const grip = h("span", { class: "tlgrip", title: "Drag to change how long" });
      if (it.kind === "block" && it.len && it.len.sec != null) blk.append(grip);
      dragItem(blk, grip, it); lane.append(blk);
    });
    area.append(lane);
  };
  // the Sounds lane: one box per bank of the sound step, then any sounds started at a time
  const sounds = [];
  m.refs.forEach((r, i) => sounds.push({ it: { kind: "bank", i, ref: r }, pl: { left: L.pos[i].at, parts: [{ solid: L.pos[i].lo, tail: L.pos[i].hi - L.pos[i].lo }] } }));
  m.items.filter((it) => it.kind === "sound").forEach((it) => sounds.push({ it, pl: placeBlock(it, L, m) }));
  const soundLane = () => {
    const packed = packRows(sounds, (x) => x.pl.left, (x) => extent(x.pl)), height = packed.count * ROW + 6;
    labels.append(h("div", { class: "tlname", style: "height:" + height + "px" }, h("b", {}, "Play Sounds"), h("span", { class: "badge" }, "pinned")));
    const lane = h("div", { class: "tllane", style: "height:" + height + "px" });
    lane.addEventListener("click", (e) => { if (e.target === lane) addSound(m, Math.max(0, Math.round((e.clientX - lane.getBoundingClientRect().left) / pps * 2) / 2)); });
    packed.placed.forEach(({ it: x, row }) => {
      const { it, pl } = x, sel = TL.sel && (it.kind === "bank" ? TL.sel.bank === it.i : TL.sel.it === it);
      const text = it.ref;
      const blk = h("div", { class: "tlitem" + (sel ? " sel" : "") + (it.kind === "sound" ? " movable" : ""), style: "left:" + pl.left * pps + "px;top:" + (3 + row * ROW) + "px" },
        piece("snd", pl.parts[0].solid, pl.parts[0].tail, text));
      if (it.kind === "bank") blk.addEventListener("click", () => pick({ bank: it.i })); else dragItem(blk, h("span"), it);
      lane.append(blk);
    });
    if (m.refs.length) lane.append(h("button", { class: "tlplus", style: "left:" + (L.total * pps + 6) + "px;top:" + (3 + 0 * ROW) + "px", title: "Add a sound after these", on: { click: () => addBank(m) } }, "+ sound"));
    area.append(lane);
  };
  soundLane();
  for (const lane of lanes()) {
    const mine = placed.filter((x) => inLane(lane, x.it));
    if (lane.other && !mine.length) continue;
    addLane(lane.title, lane.sub, mine, false, (t) => addBlock(m, lane, t));
  }
  root.append(labels, h("div", { class: "tlscroll" }, area));
  return root;
}
function dragItem(blk, grip, it) {            // sideways: change the start; the grip: change the length
  const pps = TL.pps;
  const begin = (e, resize) => {
    if (e.button) return;
    const sec = it.kind === "sound" || (it.start && it.start.sec !== undefined);
    if (!resize && !sec) return;
    e.preventDefault(); e.stopPropagation();
    const x0 = e.clientX, start0 = it.kind === "sound" ? it.start : it.start && it.start.sec, len0 = it.len && it.len.sec; let moved = false;
    const move = (ev) => {
      const d = Math.round((ev.clientX - x0) / pps * 2) / 2; if (d) moved = true;
      if (resize) { it.len.sec = Math.max(0.5, len0 + d); const s = blk.children[0] && blk.children[0].children[0]; if (s) s.style.width = Math.max(22, it.len.sec * pps) + "px"; }
      else { const v = Math.max(0, start0 + d); if (it.kind === "sound") it.start = v; else it.start.sec = v; blk.style.left = v * pps + "px"; }
    };
    const up = () => {
      window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up);
      TL.sel = { it }; if (moved) modelChanged(true); else redraw();
    };
    window.addEventListener("mousemove", move); window.addEventListener("mouseup", up);
  };
  blk.addEventListener("mousedown", (e) => begin(e, false));
  grip.addEventListener("mousedown", (e) => begin(e, true));
}

// ----- adding things -----
function addSound(m, t) {
  return guard(async () => {
    const names = bankNames();
    const fields = [{ name: "bank", label: "Bank", type: "select", options: names, value: names[0] }];
    if (!m.refs.length) fields.push({ name: "where", label: "Starts", type: "select", options: ["with the sequence", "at a number of seconds"], value: t > 0 ? "at a number of seconds" : "with the sequence" });
    const r = await form("Play a sound", t > 0 ? "Clicked at " + t + " s." : "", "Add", fields); if (!r) return;
    if (!m.refs.length && r.where === "with the sequence") { m.refs.push(r.bank); TL.sel = { bank: 0 }; }
    else { const it = { kind: "sound", ref: r.bank, start: t }; m.items.push(it); TL.sel = { it }; }
    modelChanged(true);
  });
}
function addBank(m) {
  return guard(async () => {
    const names = bankNames(), free = names.filter((x) => !m.refs.map(bankOf).includes(x));
    if (!free.length) throw new Error("Every bank is already here. A bank can play once in the sounds that run one after another.");
    const r = await form("Add a sound", "It plays after the sounds before it.", "Add", [{ name: "bank", label: "Bank", type: "select", options: free, value: free[0] }]); if (!r) return;
    m.refs.push(r.bank); TL.sel = { bank: m.refs.length - 1 }; modelChanged(true);
  });
}
function addBlock(m, lane, t) {
  return guard(async () => {
    const r = await pickAction(lane, "Add to " + lane.title, "Add"); if (!r) return;
    const info = actionOf(lane.name, r.action), it = { kind: "block", component: lane.name, action: r.action, args: {}, start: { sec: t }, len: null };
    const n = m.refs.length, windows = hasArgOf(info, "during"), audio = hasArgOf(info, "audio_data"), secs = hasArgOf(info, "duration");
    if (windows && !n) throw new Error(labelFor(it) + " follows the sounds, so add a sound first.");
    if (windows || (audio && n && !secs)) it.len = { from: 0, to: n - 1 };
    else if (secs) it.len = { sec: 2 };
    it.args = defaultsFor(info, ["audio_data", "during", "duration"]);
    m.items.push(it); TL.sel = { it }; modelChanged(true);
  });
}

// ----- the panel -----
function deleteBank(m, i) {
  m.refs.splice(i, 1);
  m.items = m.items.filter((it) => {
    if (it.kind !== "block") return true;
    if (it.len && it.len.from !== undefined) {
      if (!m.refs.length) return false;
      const from = it.len.from > i ? it.len.from - 1 : it.len.from, to = it.len.to >= i ? it.len.to - 1 : it.len.to;
      if (to < from) return false; it.len = { from, to }; return true;
    }
    if (it.start.bank !== undefined) { if (!m.refs.length) return false; it.start.bank = Math.min(it.start.bank > i ? it.start.bank - 1 : it.start.bank, m.refs.length - 1); }
    if (it.start.all && !m.refs.length) return false;
    return true;
  });
  TL.sel = null; modelChanged(true);
}
const numInput = (v, min, f) => { const i = h("input", { type: "number", min: String(min), step: "0.5", value: v == null ? "" : v }); i.addEventListener("input", () => { const x = Number(i.value); if (i.value !== "" && x >= min) f(x); }); i.addEventListener("change", () => redraw()); return i; };
function soundFields(get, set) {       // bank + file pickers for a sound ref
  const names = bankNames(), ref = get(), bank = bankInfo(bankOf(ref));
  const bsel = h("select", {}, names.map((x) => h("option", { value: x }, x))); bsel.value = bankOf(ref);
  const fsel = h("select", {}, h("option", { value: "" }, "any, picked each time"), (bank ? bank.sounds : []).map((x) => h("option", { value: x.file }, x.file)));
  fsel.value = ref.includes("/") ? ref.split("/").slice(1).join("/") : "";
  bsel.addEventListener("change", () => set(bsel.value)); fsel.addEventListener("change", () => set(bankOf(get()) + (fsel.value ? "/" + fsel.value : "")));
  const r = soundLength(ref);
  return [field("Bank", bsel), field("Sound", fsel), field("Length", h("div", { class: "muted small" }, r ? (r[0] === r[1] ? r[0] + " s" : r[0] + " s to " + r[1] + " s (which one plays is picked each time)") : "unknown"))];
}
function timelinePanel(m) {
  const s = TL.sel, n = m.refs.length;
  if (s && s.bank !== undefined && m.refs[s.bank] !== undefined) {
    const i = s.bank;
    return panelShell("Sound " + (i + 1) + " of " + n, bankOf(m.refs[i]), "Plays one sound from this bank, right after the one before it. Blocks can start or end with it.", [
      ...soundFields(() => m.refs[i], (v) => {
        if (m.refs.some((r, k) => k !== i && bankOf(r) === bankOf(v))) { toast("A bank can play once in the sounds that run one after another.", "bad"); return redraw(); }
        m.refs[i] = v; modelChanged(true); }),
      h("button", { class: "sm ghost bad", on: { click: () => deleteBank(m, i) } }, "Remove this sound")]);
  }
  if (s && s.it && m.items.includes(s.it)) {
    const it = s.it, remove = h("button", { class: "sm ghost bad", on: { click: () => { m.items.splice(m.items.indexOf(it), 1); TL.sel = null; modelChanged(true); } } }, "Delete");
    const dup = h("button", { class: "sm", on: { click: () => { const c = JSON.parse(JSON.stringify(it)); if (c.kind === "sound") c.start += 0.5; else if (c.start.sec !== undefined) c.start.sec += 0.5; m.items.push(c); TL.sel = { it: c }; modelChanged(true); } } }, "Duplicate");
    if (it.kind === "sound") return panelShell("Sound at a time", bankOf(it.ref), "Plays at a number of seconds, on its own.", [
      ...soundFields(() => it.ref, (v) => { it.ref = v; modelChanged(true); }),
      field("Starts at (seconds)", numInput(it.start, 0, (x) => { it.start = x; modelChanged(false); })), h("div", { class: "row" }, dup, remove)]);
    return blockPanel(m, it, dup, remove);
  }
  return panelShell("Nothing selected", "Select a block", "Click a block to change it, or an empty spot in a lane to add one. Drag a block sideways to start it earlier or later.", []);
}
function blockPanel(m, it, dup, remove) {
  const info = actionOf(it.component, it.action), n = m.refs.length, banks = m.refs.map(bankOf), follows = !!(it.len && it.len.from !== undefined);
  const windows = hasArgOf(info, "during"), canSec = hasArgOf(info, "duration") && !windows, canFollow = hasArgOf(info, "audio_data") && n > 0;
  const sel = (options, value, f) => { const e = h("select", {}, options.map(([v, t]) => h("option", { value: v }, t))); e.value = String(value); e.addEventListener("change", () => f(e.value)); return e; };
  const bankSel = (value, f, min) => sel(banks.map((b, i) => [i, (i + 1) + " · " + b]).filter((x) => x[0] >= (min || 0)), value, (v) => f(Number(v)));
  const body = [];
  if (canFollow && (canSec || !windows)) {
    const opts = [];
    if (canSec) opts.push(["sec", "For a number of seconds"]);
    opts.push(["follow", "Along with the sounds"], ["none", canSec ? "Its default length" : "Until it is done"]);
    const kind = follows ? "follow" : it.len ? "sec" : "none";
    body.push(field("Length", sel(opts, kind, (v) => { it.len = v === "follow" ? { from: 0, to: n - 1 } : v === "sec" ? { sec: 2 } : null; if (v === "follow") it.start = { sec: 0 }; modelChanged(true); })));
  }
  if (follows) {
    if (windows) {
      body.push(field("From the start of", bankSel(it.len.from, (v) => { it.len.from = v; if (it.len.to < v) it.len.to = v; modelChanged(true); })));
      body.push(field("Until the end of", bankSel(it.len.to, (v) => { it.len.to = v; modelChanged(true); }, it.len.from)));
    } else body.push(h("div", { class: "muted small" }, "Starts with the first sound and lasts as long as all of them."));
  } else {
    const st = it.start, kind = st.sec !== undefined ? "sec" : st.all ? "all" : st.edge;
    const kinds = [["sec", "At a number of seconds"]].concat(n ? [["start", "When a sound starts"], ["end", "When a sound ends"], ["all", "When all the sounds end"]] : []);
    body.push(field("Starts", sel(kinds, kind, (v) => { it.start = v === "sec" ? { sec: 0 } : v === "all" ? { all: true, plus: 0 } : { bank: 0, edge: v, plus: 0 }; modelChanged(true); })));
    if (st.bank !== undefined) body.push(field("Which sound", bankSel(st.bank, (v) => { st.bank = v; modelChanged(true); })));
    body.push(field(st.sec !== undefined ? "At (seconds)" : "Plus (seconds)", numInput(st.sec !== undefined ? st.sec : st.plus, 0, (x) => { if (st.sec !== undefined) st.sec = x; else st.plus = x; modelChanged(false); })));
    if (canSec && it.len && it.len.sec !== undefined) body.push(field("Runs for (seconds)", numInput(it.len.sec, 0.5, (x) => { it.len.sec = x; modelChanged(false); })));
  }
  const est = !it.len && estimateOf(it);
  if (est) body.push(h("div", { class: "muted small" }, "Takes " + (Math.abs(est[1] - est[0]) < 0.05 ? est[0].toFixed(1) : est[0].toFixed(1) + " to " + est[1].toFixed(1)) + " s, worked out from its settings."));
  return panelShell("Block · " + it.component, labelFor(it), info && info.doc, [...body,
    ...argFields(it, info, ["audio_data", "during", "duration"]),
    h("div", { class: "row" }, h("button", { class: "sm", on: { click: () => guard(async () => { const steps = compileModel({ out: m.out, refs: m.refs, items: [Object.assign({}, it, { start: { sec: 0 } })] }); await api("POST", "sequences/run", { steps }); toast("Running…"); setTimeout(poll, 300); }) } }, "▶ Run"), dup, remove)]);
}

// ----- the editor body -----
function timelineBox() {
  if (!SEQ.model) SEQ.model = parseModel(SEQ.steps);
  const m = SEQ.model;
  if (!m) return null;
  SEQ.sync = () => { SEQ.steps = compileModel(m); };
  return h("div", { class: "tlbox" }, h("div", { class: "tlmain" },
    h("div", { class: "row", style: "margin-bottom:8px" },
      h("button", { class: "sm", title: "Zoom out", on: { click: () => { TL.zoom = Math.max(0.4, TL.zoom / 1.5); redraw(); } } }, "−"),
      h("button", { class: "sm", title: "Fit to the screen", on: { click: () => { TL.zoom = 1; redraw(); } } }, "Fit"),
      h("button", { class: "sm", title: "Zoom in, to see short blocks", on: { click: () => { TL.zoom = Math.min(6, TL.zoom * 1.5); redraw(); } } }, "+"),
      h("span", { class: "muted small" }, "Read left to right. A block\u2019s left edge is when it starts; its width is how long it lasts when that is known; click a block to see its name. Sounds picked at random can be shorter (solid) or longer (hatched), so the ruler shows the latest each thing could happen.")),
    h("div", { class: "tlscrollx" }, timelineView(m))), timelinePanel(m));
}
"""

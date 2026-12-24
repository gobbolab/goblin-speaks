"""The timeline: the one way the web page shows and edits a sequence. Sounds on the top lane, one lane for each
component below it.

It draws the sequence as the config holds it (see sequence/timeline.py), with no model in between: the sounds that
play one after another are one box per bank, laid end to end by each bank's longest sound (solid = the shortest,
hatched = up to the longest), and every block sits where its `wait`, `with` or `after` puts it at the latest, as
long as its own length or up to the end of its `until` sound. So every sequence that is valid can be drawn, one
row to a lane: blocks that could overlap in a lane are not valid, and an edit that makes them do so is undone."""
TIMELINE_JS = r"""
// ---------- timeline editor ----------
const TL = { sel: null, pps: 50, zoom: 1 };
const ROW = 44, GUESS = 3, MINW = 14, TAG = 18;      // TAG: the height of a row of labels
function actionOf(component, action) { const i = compInfo(component); return i ? i.actions.find((a) => a.name === action) || null : null; }
function hasArgOf(a, name) { return !!(a && a.args.some((x) => x.name === name)); }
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

// ----- the sequence -----
const isSound = (b) => "sound" in b;
const asList = (v) => v == null ? [] : Array.isArray(v) ? v : [v];
const trackOf = (q) => q.sounds.map(bankOf);
const untilBank = (q, b) => b.until === "sounds" ? trackOf(q)[q.sounds.length - 1] : b.until;
const takesAudio = (b) => hasArgOf(actionOf(b.component, b.action), "audio_data");
const lengthKey = (info) => hasArgOf(info, "duration") ? "duration" : hasArgOf(info, "audio_data") ? "audio_data" : null;
function ownSeconds(b) {             // the length the block sets for itself, or null
  if (isSound(b)) return null;
  for (const k of ["duration", "audio_data"]) if (b.args && typeof b.args[k] === "number") return b.args[k];
  return null;
}
function banksUsed(q) { return [...trackOf(q), "sounds"]; }
function nameFor(q, b) {             // the name other blocks wait for it by, made when first needed
  if (b.name) return b.name;
  const base = isSound(b) ? bankOf(b.sound) : b.action, taken = new Set([...banksUsed(q), ...q.blocks.map((x) => x.name)]);
  let name = base, n = 2;
  while (taken.has(name)) name = base + "_" + n++;
  return (b.name = name);
}
function waitsFor(q, b, other, seen) {     // is b, in the end, after `other`?
  seen = seen || new Set();
  return asList(b.after).some((t) => { const x = q.blocks.find((k) => k.name === t); if (!x || seen.has(x)) return false; seen.add(x); return x === other || waitsFor(q, x, other, seen); });
}
function setAfter(b, targets) { delete b.after; const list = [...new Set(targets)]; if (list.length) b.after = list.length === 1 ? list[0] : list; }
const setSeconds = (b, x) => { const key = lengthKey(actionOf(b.component, b.action)); delete b.until; if (key) (b.args = b.args || {})[key] = x; };
function removeBlock(q, gone) {      // what waited for it now waits for what it waited for
  q.blocks = q.blocks.filter((b) => b !== gone);
  if (!gone.name) return;
  for (const b of q.blocks) {
    if (!asList(b.after).includes(gone.name)) continue;
    const others = asList(b.after).filter((t) => t !== gone.name);
    if (gone.until) { setAfter(b, others.concat(gone.until)); continue; }      // it ended with that sound
    setAfter(b, others.concat(asList(gone.after)));
    if (gone.with && !b.after) b.with = gone.with;
    if (gone.wait) b.wait = (b.wait || 0) + gone.wait;
  }
}
function removeSound(q, i) {
  const bank = bankOf(q.sounds[i]);
  q.sounds.splice(i, 1);
  const track = trackOf(q);
  if (track.includes(bank)) return;
  const before = track[i - 1];
  for (const b of q.blocks.slice()) {
    if (b.until === bank) { if (before && b.with !== bank && !asList(b.after).includes(bank)) b.until = before; else setSeconds(b, 2); }
    if (b.until === "sounds" && !track.length) setSeconds(b, 2);
    if (b.with === bank) { delete b.with; if (before) b.after = before; }
    if (b.after != null) setAfter(b, asList(b.after).map((t) => t === bank ? before : t === "sounds" && !track.length ? null : t).filter(Boolean));
  }
}
function renameSound(q, i, ref) {    // another bank in this place: whatever named the old one follows
  const old = bankOf(q.sounds[i]), now = bankOf(ref);
  q.sounds[i] = ref;
  if (old === now || trackOf(q).includes(old)) return;
  const swap = (v) => Array.isArray(v) ? v.map(swap) : v === old ? now : v;
  for (const b of q.blocks) for (const k of ["until", "with", "after"]) if (b[k] != null) b[k] = swap(b[k]);
}

// ----- layout: the latest possible time of everything -----
function layout(q) {
  const pos = [];       // per bank: where it can start latest, its shortest and longest length
  let total = 0;
  q.sounds.forEach((r) => { const [lo, hi] = lenRange(r); pos.push({ bank: bankOf(r), at: total, lo, hi }); total += hi; });
  return { pos, total, spans: new Map() };
}
function estimateOf(it) {        // [shortest, longest] seconds a component says an action takes, from its settings
  const c = (SEQ.setup.components || []).find((x) => x.name === it.component), e = c && c.estimates && c.estimates[it.action];
  if (!e) return null;
  let lo = e[0], hi = e[1]; const rep = e[2];
  if (rep) { const n = Math.max(1, Math.round(Number((it.args || {})[rep.repeat]) || 1)); lo = lo * n + rep.gap * (n - 1); hi = hi * n + rep.gap * (n - 1); }
  return [lo, hi];
}
function durationOf(q, b) {          // [shortest, longest] for a block that does not follow the sounds
  if (isSound(b)) return lenRange(b.sound);
  const own = ownSeconds(b);
  return own != null ? [own, own] : estimateOf(b) || [0, 0];
}
function placeBlock(b, L, q) {       // { left, base, parts:[{solid, tail}] } in seconds
  if (L.spans.has(b)) return L.spans.get(b);
  L.spans.set(b, { left: 0, base: 0, parts: [] });      // a loop of `after` stops here; the check reports it
  let pl;
  const first = (bank) => L.pos.find((p) => p.bank === bank);
  {
    let base = 0;
    if (b.with != null && first(b.with)) base = first(b.with).at;
    for (const t of asList(b.after)) {
      if (t === "sounds") base = Math.max(base, L.total);
      else if (first(t)) base = Math.max(base, first(t).at + first(t).hi);
      else { const other = q.blocks.find((x) => x.name === t); if (other) base = Math.max(base, endOf(placeBlock(other, L, q))); }
    }
    const left = base + (Number(b.wait) || 0), last = b.until != null && first(untilBank(q, b));
    let [lo, hi] = durationOf(q, b);
    if (last) {          // to the end of that sound: hatched by as much as the sounds it covers can vary
      hi = Math.max(0, last.at + last.hi - left);
      lo = Math.max(0, hi - L.pos.slice(0, L.pos.indexOf(last) + 1).filter((p) => p.at + p.hi > left + 1e-9).reduce((x, p) => x + p.hi - p.lo, 0));
    }
    pl = { left, base, parts: [{ solid: lo, tail: hi - lo }] };
  }
  L.spans.set(b, pl);
  return pl;
}
const endOf = (pl) => pl.left + pl.parts.reduce((x, p) => x + p.solid + p.tail, 0);
const extent = (pl) => pl.left + pl.parts.reduce((x, p) => x + Math.max(p.solid, MINW / (TL.pps || 50)) + p.tail, 0);   // as drawn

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
  for (const b of SEQ.seq.blocks) if (!isSound(b) && !out.some((l) => l.name === b.component))      // a component that is not there
    out.push({ name: b.component, key: String(b.component), title: String(b.component), sub: "missing", actions: null, listed: [] });
  return out;
}
const inLane = (lane, it) => !isSound(it) && it.component === lane.name && (lane.actions ? lane.actions.includes(it.action) : !lane.listed.includes(it.action));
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
function labelFor(b) { return isSound(b) ? String(b.sound) : String(b.action).replace(/_/g, " "); }
let tagPen;
function textWidth(text) {
  tagPen = tagPen || document.createElement("canvas").getContext("2d");
  tagPen.font = "11px " + getComputedStyle(document.body).fontFamily;
  return Math.ceil(tagPen.measureText(text).width);
}
// Where each label goes under a lane: each {x: where its line comes down, w: its width} gets a row and its left edge.
// A label is centred on its line, or else runs to one side of it. One that fits in the top row without reaching
// anybody else's line goes there. The crowded ones are then stepped down, from the last to the first: each takes the
// highest row where it covers no label, no line going further down, and no line not yet placed. So no label covers
// another and no line crosses a label, however many there are.
function placeTags(list) {
  const order = list.slice().sort((a, b) => a.x - b.x), placed = [];
  let prev = -5;
  for (const l of order) l.x = prev = Math.max(l.x, prev + 8);     // tiny blocks drawn over each other keep their own line
  const lefts = (l) => [l.x - l.w / 2, l.x - 3, l.x - l.w + 3].map((left) => Math.max(0, left));
  const fits = (l, row, left) => {
    const right = left + l.w, covers = (x) => x > left - 3 && x < right + 3;
    return !order.some((o) => o !== l && o.row === undefined && covers(o.x))
      && !placed.some((o) => (o.row === row && left < o.left + o.w + 6 && o.left < right + 6)
        || (o.row > row && covers(o.x)) || (o.row < row && l.x > o.left - 3 && l.x < o.left + o.w + 3));
  };
  const place = (l, row, left) => { l.row = row; l.left = left; placed.push(l); };
  for (const l of order) l.row = undefined;
  for (const l of order) { const left = lefts(l).find((x) => fits(l, 0, x)); if (left !== undefined) place(l, 0, left); }
  for (const l of order.slice().reverse()) {
    if (l.row !== undefined) continue;
    for (let row = 0; l.row === undefined; row++) { const left = lefts(l).find((x) => fits(l, row, x)); if (left !== undefined) place(l, row, left); }
  }
  return placed.reduce((n, l) => Math.max(n, l.row + 1), 0);
}
const titleOf = (q, b) => "Block " + (q.blocks.indexOf(b) + 1) + " · " + labelFor(b);
function pickAction(lane, title, ok) {
  const info = compInfo(lane.name);
  if (!info) { toast("That component has no actions to place.", "bad"); return Promise.resolve(null); }
  let names = info.actions.map((a) => a.name);
  if (lane.actions) names = lane.actions.concat(lane.first ? names.filter((n) => !lane.listed.includes(n)) : []);   // the first lane also offers what no lane lists
  return form(title, "", ok, [{ name: "action", label: "What should it do?", type: "select", options: names, value: names[0] }]);
}
function argFields(block, info, hide) {
  return (info ? info.args : []).filter((a) => !hide.includes(a.name)).map((a) => argRow(block, a));
}
function panelShell(kicker, title, doc, body) {
  return h("div", { class: "tlpanel" }, h("div", { class: "lbl" }, kicker), h("div", { class: "tltitle" }, title), doc ? h("div", { class: "muted small" }, doc) : null, ...body.filter(Boolean));
}
const field = (k, ...v) => h("div", { class: "tlfield" }, h("div", { class: "lbl" }, k), ...v);
const pick = (sel) => { TL.sel = sel; redraw(); };
function bankNames() { const names = (SEQ.sounds.banks || []).map((b) => b.name); if (!names.length) throw new Error("Make a sound bank first, in the Sound Manager."); return names; }
function defaultsFor(info, skip) { const args = {}; for (const a of (info ? info.args : [])) if (a.required && !skip.includes(a.name) && a.default != null) args[a.name] = a.default; return args; }

// ----- drawing -----
function timelineView(q) {
  const L = layout(q);
  const placed = q.blocks.map((it) => ({ it, pl: placeBlock(it, L, q) }));
  const end = Math.max(12, L.total + 4, ...placed.map((x) => extent(x.pl) + 4));      // room for “+ Block” after the last
  const room = Math.max(420, (window.innerWidth || 1200) - 240 - 250 - 150 - 90);     // squeeze to fit the screen when it can
  const pps = TL.pps = Math.max(10, Math.min(160, Math.floor(Math.max(22, Math.min(50, room / Math.ceil(end))) * TL.zoom)));
  const width = Math.ceil(end) * pps;
  const root = h("div", { class: "tlt" }), labels = h("div", { class: "tllabels" }), area = h("div", { class: "tlarea", style: "width:" + width + "px" });
  const ruler = h("div", { class: "tlruler" }); for (let s = 0; s <= end; s += 2) ruler.append(h("span", { style: "left:" + s * pps + "px" }, s + " s"));
  labels.append(h("div", { class: "tlh", title: "The ruler shows the latest each thing could happen" }, "latest possible")); area.append(ruler);
  const wrong = new Set(SEQ.findings.filter((f) => f.level === "error").map((f) => q.blocks[Number(f.block) - 1]));

  let widest = width;                // labels may run past the last block
  const piece = (cls, solid, tail) => h("div", { class: "tlpart" },
    h("div", { class: "tlsolid " + cls, style: "width:" + Math.max(MINW, solid * pps) + "px" }),
    tail > 0.01 ? h("div", { class: "tltail " + cls, style: "width:" + tail * pps + "px" }) : null);
  const blockBox = (cls, x, row) => {
    const { it, pl } = x, sel = TL.sel && TL.sel.block === it, seconds = ownSeconds(it);
    const parts = pl.parts.map((p) => piece(cls, p.solid, p.tail));
    const blk = h("div", { class: "tlitem movable" + (sel ? " sel" : "") + (wrong.has(it) ? " bad" : ""), title: titleOf(q, it), style: "left:" + pl.left * pps + "px;top:" + (3 + row * ROW) + "px" }, ...parts);
    const grip = h("span", { class: "tlgrip", title: "Drag to change how long" });
    if (it.until == null && seconds != null) blk.append(grip);
    dragItem(blk, grip, it, pl);
    return blk;
  };
  const addLane = (head, items, onAdd, box) => {
    const packed = packRows(items, (x) => x.pl.left, (x) => endOf(x.pl));      // more than one row only if invalid
    const blocks = packed.count * ROW + 2;
    const tags = packed.placed.map(({ it: x, row }) => {
      const text = x.it ? labelFor(x.it) + (ownSeconds(x.it) != null ? " · " + ownSeconds(x.it) + " s" : "") : String(x.ref);
      const wide = Math.max(MINW, x.pl.parts[0].solid * pps);
      return { item: x, row0: row, text, x: x.pl.left * pps + wide / 2, w: textWidth(text) + 14 };
    });
    const height = blocks + placeTags(tags) * TAG + 6;
    labels.append(h("div", { class: "tlname", style: "height:" + height + "px" }, ...head));
    const lane = h("div", { class: "tllane", style: "height:" + height + "px" });
    for (const t of tags) {          // the block, its label below, and a line up from the label to the block
      const blk = box(t.item, t.row0), under = 3 + t.row0 * ROW + 38, top = blocks + t.row * TAG + 2;
      const more = (blk.className.match(/ (sel|bad)\b/g) || []).join("");
      const line = h("i", { class: "tlline" + more, style: "left:" + t.x + "px;top:" + under + "px;height:" + (top - under) + "px" });
      const tag = h("div", { class: "tltag" + more, title: blk.title, style: "left:" + t.left + "px;top:" + top + "px;width:" + t.w + "px" }, t.text);
      tag.addEventListener("click", () => pick(t.item.it ? { block: t.item.it } : { bank: t.item.bank }));
      blk.moves = [line, tag];          // they go along while it is dragged
      lane.append(line, blk, tag);
      widest = Math.max(widest, t.left + t.w + 6);
    }
    const after = items.length ? Math.max(...items.map((x) => extent(x.pl))) * pps + 8 : 6;
    lane.append(h("button", { class: "tlplus", style: "left:" + after + "px;top:3px", on: { click: onAdd } }, "+ Block"));
    area.append(lane);
    return lane;
  };
  // the Sounds lane: one box per bank that plays one after another, then the sounds that have a time of their own
  const sounds = q.sounds.map((r, i) => ({ bank: i, ref: r, pl: { left: L.pos[i].at, parts: [{ solid: L.pos[i].lo, tail: L.pos[i].hi - L.pos[i].lo }] } }))
    .concat(placed.filter((x) => isSound(x.it)));
  addLane([h("b", {}, "Play Sounds"), h("span", { class: "badge" }, "pinned")], sounds, () => addSound(q), (x, row) => {
    if (x.it) return blockBox("snd", x, row);
    const blk = h("div", { class: "tlitem" + (TL.sel && TL.sel.bank === x.bank ? " sel" : ""), title: x.ref, style: "left:" + x.pl.left * pps + "px;top:" + (3 + row * ROW) + "px" },
      piece("snd", x.pl.parts[0].solid, x.pl.parts[0].tail));
    blk.addEventListener("click", () => pick({ bank: x.bank }));
    return blk;
  });
  for (const lane of lanes()) {
    const mine = placed.filter((x) => inLane(lane, x.it));
    if (lane.other && !mine.length) continue;
    addLane([h("b", {}, lane.title), h("span", { class: "muted mono small" }, lane.sub)], mine, () => addBlock(q, lane), (x, row) => blockBox("act", x, row));
  }
  area.style.width = widest + "px";
  root.append(labels, h("div", { class: "tlscroll" }, area));
  return root;
}
function dragItem(blk, grip, it, pl) {            // sideways: change the wait; the grip: change the length
  const pps = TL.pps;
  const begin = (e, resize) => {
    if (e.button) return;
    e.preventDefault(); e.stopPropagation();
    const key = resize && ["duration", "audio_data"].find((k) => it.args && typeof it.args[k] === "number");
    const x0 = e.clientX, wait0 = it.wait || 0, len0 = key ? it.args[key] : 0; let moved = false;
    const move = (ev) => {
      const d = Math.round((ev.clientX - x0) / pps * 2) / 2; if (d) moved = true;
      if (resize) { it.args[key] = Math.max(0.5, len0 + d); const s = blk.children[0] && blk.children[0].children[0]; if (s) s.style.width = Math.max(22, it.args[key] * pps) + "px"; }
      else { it.wait = Math.max(0, wait0 + d); blk.style.left = (pl.base + it.wait) * pps + "px"; for (const e of blk.moves || []) e.style.transform = "translateX(" + (it.wait - wait0) * pps + "px)"; }
    };
    const up = () => {
      window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up);
      TL.sel = { block: it }; if (moved) changed(); redraw();
    };
    window.addEventListener("mousemove", move); window.addEventListener("mouseup", up);
  };
  blk.addEventListener("mousedown", (e) => begin(e, false));
  grip.addEventListener("mousedown", (e) => begin(e, true));
}

// ----- adding things -----
function edited(sel) { if (sel !== undefined) TL.sel = sel; changed(); redraw(); }
function removed() { SEQ.ok = null; edited(null); }      // taking away is never undone: what is left is checked
const lastIn = (q, items) => { const L = layout(q); return items.reduce((a, b) => !a || endOf(placeBlock(b, L, q)) >= endOf(placeBlock(a, L, q)) ? b : a, null); };
function addSound(q) {       // after everything in the lane: the next of the sounds that play one after another, if it can be
  return guard(async () => {
    const names = bankNames(), last = lastIn(q, q.blocks.filter(isSound));
    const r = await form("Add a sound", "It plays after what is already there.", "Add", [{ name: "bank", label: "Bank", type: "select", options: names, value: names.find((x) => !trackOf(q).includes(x)) || names[0] }]); if (!r) return;
    if (!last && !trackOf(q).includes(r.bank)) { q.sounds.push(r.bank); edited({ bank: q.sounds.length - 1 }); return; }
    const it = { sound: r.bank };          // a bank already there, or after a sound with a time of its own
    if (last) it.after = nameFor(q, last); else it.after = "sounds";
    q.blocks.push(it); edited({ block: it });
  });
}
function placeAfter(q, it, last) {      // start it when `last` is over; an action that can, runs on to the last sound
  const info = actionOf(it.component, it.action), key = lengthKey(info), track = trackOf(q), n = track.length;
  delete it.with; delete it.after; delete it.wait; delete it.until;
  if (it.args) { delete it.args.duration; delete it.args.audio_data; }
  if (last) it.after = nameFor(q, last);
  const moreSound = !last || (last.until != null && last.until !== "sounds" && track.indexOf(last.until) < n - 1);
  if (key && n && moreSound) it.until = track[n - 1];
  else if (key) (it.args = it.args || {})[key] = 2;
}
function addBlock(q, lane) {
  return guard(async () => {
    const r = await pickAction(lane, "Add to " + lane.title, "Add"); if (!r) return;
    const info = actionOf(lane.name, r.action), it = { component: lane.name, action: r.action };
    const last = lastIn(q, q.blocks.filter((b) => inLane(lane, b)));
    it.args = defaultsFor(info, ["audio_data", "duration"]);
    placeAfter(q, it, last);
    q.blocks.push(it); edited({ block: it });
  });
}

// ----- the panel -----
const numInput = (v, min, f) => { const i = h("input", { type: "number", min: String(min), step: "0.5", value: v == null ? "" : v }); i.addEventListener("change", () => { const x = Number(i.value); if (i.value !== "" && x >= min) { f(x); changed(); } redraw(); }); return i; };
function soundFields(get, set) {       // bank + file pickers for a sound ref
  const names = bankNames(), ref = get(), bank = bankInfo(bankOf(ref));
  const bsel = h("select", {}, names.map((x) => h("option", { value: x }, x))); bsel.value = bankOf(ref);
  const fsel = h("select", {}, h("option", { value: "" }, "any, picked each time"), (bank ? bank.sounds : []).map((x) => h("option", { value: x.file }, x.file)));
  fsel.value = ref.includes("/") ? ref.split("/").slice(1).join("/") : "";
  bsel.addEventListener("change", () => set(bsel.value)); fsel.addEventListener("change", () => set(bankOf(get()) + (fsel.value ? "/" + fsel.value : "")));
  const r = soundLength(ref);
  return [field("Bank", bsel), field("Sound", fsel), field("Length", h("div", { class: "muted small" }, r ? (r[0] === r[1] ? r[0] + " s" : r[0] + " s to " + r[1] + " s (which one plays is picked each time)") : "unknown"))];
}
function timelinePanel(q) {
  const s = TL.sel, n = q.sounds.length;
  if (s && s.bank !== undefined && q.sounds[s.bank] !== undefined) {
    const i = s.bank;
    return panelShell("Sound " + (i + 1) + " of " + n, bankOf(q.sounds[i]), "Plays one sound from this bank, right after the one before it. Blocks can start with it, start after it, or run until it ends.", [
      ...soundFields(() => q.sounds[i], (v) => {
        if (q.sounds.some((r, k) => k !== i && bankOf(r) === bankOf(v))) { toast("That bank is already here.", "bad"); return redraw(); }
        renameSound(q, i, v); edited(); }),
      h("button", { class: "sm ghost bad", on: { click: () => { removeSound(q, i); removed(); } } }, "Remove this sound")]);
  }
  if (s && s.block && q.blocks.includes(s.block)) return blockPanel(q, s.block);
  return panelShell("Nothing selected", "Select a block", "Click a block to change it, or “+ Block” in a lane to add one.", []);
}
function startFields(q, it) {        // when a block starts
  const track = trackOf(q), others = q.blocks.filter((b) => b !== it && !waitsFor(q, b, it));
  const sel = (options, value, f) => { const e = h("select", {}, options.map(([v, t]) => h("option", { value: v }, t))); e.value = String(value); e.addEventListener("change", () => f(e.value)); return e; };
  const bankSel = (value, f, list) => sel((list || track).map((b) => [b, b]), value, f);
  const targets = asList(it.after), target = targets[0];
  const kind = it.with != null ? "with" : !targets.length ? "time" : targets.length > 1 ? "several" : target === "sounds" ? "all" : track.includes(target) ? "end" : "block";
  const kinds = [["time", "At a number of seconds"]];
  if (track.length) kinds.push(["with", "When a sound starts"], ["end", "When a sound ends"], ["all", "When all the sounds end"]);
  if (others.length) kinds.push(["block", "When another block ends"]);
  if (kind === "several") kinds.push(["several", "When several things end"]);
  const change = (v) => {
    const L = layout(q), now = placeBlock(it, L, q).left;          // where it is, at the latest
    // Offer the choice nearest to where it is: the first sound or block in the list would likely overlap, the change
    // would be undone, and the one wanted could never be picked
    const near = (end) => { const p = L.pos.find((x) => x.at + (end ? x.hi : 0) >= now - 0.05) || L.pos[L.pos.length - 1]; return p && p.bank; };
    const lane = lanes().find((l) => inLane(l, it));
    const before = lastIn(q, others.filter((b) => lane && inLane(lane, b))) || others[0];
    delete it.with; delete it.after; delete it.wait;
    if (v === "with") it.with = near(false);
    else if (v === "end") it.after = near(true);
    else if (v === "all") it.after = "sounds";
    else if (v === "block") it.after = nameFor(q, before);
    else if (v === "several") it.after = targets;
    else if (now > 0) it.wait = Math.ceil((now + 0.1) * 2) / 2;    // stays put: at 0 it would likely overlap
    edited();
  };
  const out = [field("Starts", sel(kinds, kind, change))];
  if (kind === "with") out.push(field("Which sound", bankSel(it.with, (v) => { it.with = v; edited(); })));
  if (kind === "end") out.push(field("Which sound", bankSel(target, (v) => { it.after = v; edited(); })));
  if (kind === "block") {
    const current = q.blocks.find((b) => b.name === target);
    out.push(field("Which block", sel(others.map((b) => [q.blocks.indexOf(b), titleOf(q, b)]), q.blocks.indexOf(current), (v) => { it.after = nameFor(q, q.blocks[Number(v)]); edited(); })));
  }
  if (kind === "several") out.push(h("div", { class: "muted small" }, "After all of: " + targets.map((t) => { const b = q.blocks.find((x) => x.name === t); return b ? titleOf(q, b) : t; }).join(", ")));
  out.push(field(kind === "time" ? "At (seconds)" : "Plus (seconds)", numInput(it.wait || 0, 0, (x) => { it.wait = x; })));
  return out;
}
function lengthFields(q, it, key) {      // how long it runs: a number of seconds, or until a sound ends
  const track = trackOf(q), bySound = it.until != null;
  const how = h("select", {}, h("option", { value: "seconds" }, "Seconds"), track.length || bySound ? h("option", { value: "sound" }, "Duration of Sound") : null);
  how.value = bySound ? "sound" : "seconds";
  how.addEventListener("change", () => {
    if (how.value === "seconds") setSeconds(it, 2);
    else { it.until = it.with || track[track.length - 1]; if (it.args) { delete it.args.duration; delete it.args.audio_data; } }
    edited();
  });
  if (!bySound) return [field("Runs for", how), field("Seconds", numInput(ownSeconds(it), 0.5, (x) => { (it.args = it.args || {})[key] = x; }))];
  const which = h("select", {}, track.map((b) => h("option", { value: b }, b)), h("option", { value: "sounds" }, "the last sound"));
  which.value = it.until;
  which.addEventListener("change", () => { it.until = which.value; edited(); });
  return [field("Runs for", how), field("Until the end of", which)];
}
function blockPanel(q, it) {
  const info = isSound(it) ? null : actionOf(it.component, it.action), key = info && lengthKey(info);
  const remove = h("button", { class: "sm ghost bad", on: { click: () => { removeBlock(q, it); removed(); } } }, "Delete");
  const dup = h("button", { class: "sm", title: "A copy, after the last one in this lane", on: { click: () => {
    const c = clone(it); delete c.name;
    const mine = isSound(it) ? q.blocks.filter(isSound) : q.blocks.filter((b) => { const lane = lanes().find((l) => inLane(l, it)); return lane && inLane(lane, b); });
    const last = lastIn(q, mine), seconds = ownSeconds(it);
    if (isSound(it)) { delete c.with; delete c.wait; c.after = nameFor(q, last); }
    else { placeAfter(q, c, last); if (seconds != null) setSeconds(c, seconds); }
    q.blocks.push(c); edited({ block: c }); } } }, "Duplicate");
  const run = h("button", { class: "sm", on: { click: () => guard(async () => {
    const one = clone(it); for (const k of ["name", "with", "after", "wait"]) delete one[k];
    let sounds = [];
    if (one.until) {          // the sounds it would play along with, from its start to its end
      const track = trackOf(q), from = Math.max(0, it.with ? track.indexOf(it.with) : track.includes(it.after) ? track.indexOf(it.after) + 1 : 0);
      sounds = q.sounds.slice(from, track.indexOf(untilBank(q, it)) + 1); one.until = "sounds";
    }
    const sequence = sounds.length ? { sounds, blocks: [one] } : { blocks: [one] };
    await api("POST", "sequences/run", { sequence }); toast("Running…"); setTimeout(poll, 300); }) } }, "▶ Run");
  const body = startFields(q, it);
  if (isSound(it)) body.push(...soundFields(() => it.sound, (v) => { it.sound = v; edited(); }));
  else {
    if (key) body.push(...lengthFields(q, it, key));
    const est = !key && estimateOf(it);
    if (est) body.push(h("div", { class: "muted small" }, "Takes " + (Math.abs(est[1] - est[0]) < 0.05 ? est[0].toFixed(1) : est[0].toFixed(1) + " to " + est[1].toFixed(1)) + " s, worked out from its settings."));
    body.push(...argFields(it, info, ["audio_data", "duration"]));
  }
  return panelShell("Block " + (q.blocks.indexOf(it) + 1) + " · " + (isSound(it) ? "sound" : it.component), labelFor(it), info && info.doc, [...body, h("div", { class: "row" }, run, dup, remove)]);
}

// ----- the editor body -----
const TIMELINE_HELP = [
  ["Reading the timeline", [
    "Time runs from left to right. A block\u2019s left edge is when it starts, and its width is how long it lasts, when that is known.",
    "Sounds picked at random differ in length: solid is the shortest, hatched is how much longer another could run. The ruler shows the latest each thing could happen.",
    "Each lane does one thing at a time. The names are below each lane, with a line up to the block."]],
  ["Adding and changing", [
    "\u201c+ Block\u201d adds a block after what is already in that lane.",
    "Click a block, or its name, to change it in the panel on the right, where you can also run it by itself, duplicate it or delete it.",
    "Drag a block sideways to change how long it waits. Drag the grip on a block that runs for a number of seconds to change that number."]],
  ["When a block starts and how long it runs", [
    "Starts: at a number of seconds, when a sound starts or ends, when all the sounds end, or when another block ends.",
    "Runs for: a number of seconds, or the duration of a sound, which means until the end of the sound you choose."]],
  ["Overlaps", [
    "Blocks in one lane cannot overlap. A change that would make them do so is undone, and a message names the block in the way.",
    "The longest file in each sound bank is used, so a fixed time past that is allowed.",
    "After something of unknown length, such as dealing a card or resetting the arm, start the next block when that block ends."]],
  ["Saving", [
    "Run tries the sequence without saving it, and Stop ends it. Save and reload writes it to the config.",
    "YAML shows the sequence as text, to copy or paste. Press Timeline to come back."]],
];
function timelineBox() {
  const q = SEQ.seq;
  return h("div", { class: "tlbox" }, h("div", { class: "tlmain" },
    h("div", { class: "row", style: "margin-bottom:8px" },
      h("button", { class: "sm", title: "Zoom out", on: { click: () => { TL.zoom = Math.max(0.4, TL.zoom / 1.5); redraw(); } } }, "−"),
      h("button", { class: "sm", title: "Fit to the screen", on: { click: () => { TL.zoom = 1; redraw(); } } }, "Fit"),
      h("button", { class: "sm", title: "Zoom in, to see short blocks", on: { click: () => { TL.zoom = Math.min(6, TL.zoom * 1.5); redraw(); } } }, "+"),
      helpButton("Using the timeline", TIMELINE_HELP)),
    h("div", { class: "tlscrollx" }, timelineView(q))), timelinePanel(q));
}
"""

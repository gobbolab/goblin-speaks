"""The timeline editor for sequences: sounds on the top lane, one lane for each component below it.

Two kinds of sequence, both saved as the ordinary list of steps:
  sound  columns are the sound banks in order; blocks sit in a column (or span several) and start with it
  timed  a seconds axis; blocks start at a number of seconds and sounds are blocks too
A sequence the timeline cannot draw (hand-written delays, several sound steps...) is left to the step cards."""
TIMELINE_JS = r"""
// ---------- timeline editor ----------
const TL = { sel: null, pps: 50, colw: 120 };
const TIMED_LEN = ["audio_data", "duration"];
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

// ----- steps -> model -----
function parseSound(steps) {
  const s0 = steps[0];
  if (!s0 || typeof s0 !== "object" || !("sound" in s0) || steps.length > 2) return null;
  if (Object.keys(s0).some((k) => k !== "sound" && k !== "output")) return null;
  const refs = Array.isArray(s0.sound) ? s0.sound : [s0.sound];
  if (!refs.length || refs.some((r) => typeof r !== "string" || !r || r[0] === "$")) return null;
  const banks = refs.map(bankOf);
  if (new Set(banks).size !== banks.length) return null;
  if (s0.output !== undefined && typeof s0.output !== "string") return null;
  const out = s0.output || null, ref = "$" + (out || "audio");
  let leaves = [];
  if (steps.length === 2) { const g = steps[1]; leaves = g && Array.isArray(g.parallel) && Object.keys(g).length === 1 ? g.parallel : [g]; }
  const blocks = [], n = banks.length;
  for (const l of leaves) {
    if (!l || typeof l !== "object" || typeof l.component !== "string" || typeof l.action !== "string") return null;
    if (Object.keys(l).some((k) => !["component", "action", "args", "delay"].includes(k))) return null;
    const info = actionOf(l.component, l.action); if (!info) return null;
    const args = Object.assign({}, l.args || {});
    const b = { component: l.component, action: l.action, args };
    if (args.audio_data === ref) {
      delete args.audio_data; if (l.delay !== undefined) return null;
      b.run = !hasArgOf(info, "during");
      const d = args.during; delete args.during;
      if (d === undefined) { b.from = 0; b.to = n - 1; }
      else {
        const idx = (Array.isArray(d) ? d : [d]).map((x) => banks.indexOf(x));
        if (!idx.length || idx.some((i) => i < 0)) return null;
        const lo = Math.min(...idx), hi = Math.max(...idx);
        if (new Set(idx).size !== idx.length || idx.length !== hi - lo + 1) return null;
        b.from = lo; b.to = hi;
      }
    } else {
      if ("during" in args || !noRefs(args)) return null;
      const d = l.delay;
      if (d === undefined) b.from = 0;
      else if (d === ref) b.from = n;
      else if (typeof d === "string" && d.startsWith(ref + ".starts.") && banks.includes(d.slice(ref.length + 8))) b.from = banks.indexOf(d.slice(ref.length + 8));
      else return null;
      b.to = b.from;
    }
    if (!noRefs(args)) return null;
    blocks.push(b);
  }
  return { mode: "sound", out, refs, blocks };
}
function parseTimed(steps) {
  if (steps.length !== 1) return null;
  const s = steps[0], leaves = s && Array.isArray(s.parallel) && Object.keys(s).length === 1 ? s.parallel : [s];
  const items = [];
  for (const l of leaves) {
    if (!l || typeof l !== "object") return null;
    const d = l.delay === undefined ? 0 : l.delay;
    if (typeof d !== "number" || d < 0) return null;
    if ("sound" in l) {
      if (Object.keys(l).some((k) => k !== "sound" && k !== "delay") || typeof l.sound !== "string" || !l.sound || l.sound[0] === "$") return null;
      items.push({ kind: "sound", ref: l.sound, start: d }); continue;
    }
    if (typeof l.component !== "string" || typeof l.action !== "string" || Object.keys(l).some((k) => !["component", "action", "args", "delay"].includes(k))) return null;
    const info = actionOf(l.component, l.action); if (!info) return null;
    const args = Object.assign({}, l.args || {}); if (!noRefs(args)) return null;
    const lenParam = TIMED_LEN.find((p) => hasArgOf(info, p)) || null;
    let len = null;
    if (lenParam) { if (typeof args[lenParam] !== "number") return null; len = args[lenParam]; delete args[lenParam]; }
    items.push({ kind: "action", component: l.component, action: l.action, args, start: d, len, lenParam });
  }
  return { mode: "time", items };
}
function parseModel(steps) {
  if (!steps.length) return null;
  const first = steps[0];
  if (first && typeof first === "object" && "sound" in first && first.delay === undefined) return parseSound(steps);
  return parseTimed(steps);
}

// ----- model -> steps -----
function compileSound(m) {
  const n = m.refs.length, banks = m.refs.map(bankOf), out = m.out || "audio";
  const head = { sound: n === 1 ? m.refs[0] : m.refs.slice() };
  if (m.blocks.length) head.output = out; else if (m.out) head.output = m.out;
  const leaves = m.blocks.map((b) => {
    const info = actionOf(b.component, b.action), args = Object.assign({}, b.args), o = { component: b.component, action: b.action };
    let delay;
    if (b.from >= n) delay = "$" + out;
    else if (hasArgOf(info, "audio_data") && (hasArgOf(info, "during") || b.run)) {
      args.audio_data = "$" + out;
      if (hasArgOf(info, "during") && !(b.from === 0 && b.to === n - 1)) args.during = banks.slice(b.from, b.to + 1);
    } else if (b.from > 0) delay = "$" + out + ".starts." + banks[b.from];
    if (Object.keys(args).length) o.args = args;
    if (delay) o.delay = delay;
    return o;
  });
  return leaves.length === 0 ? [head] : leaves.length === 1 ? [head, leaves[0]] : [head, { parallel: leaves }];
}
function compileTimed(m) {
  const leaves = m.items.map((it) => {
    if (it.kind === "sound") { const o = { sound: it.ref }; if (it.start) o.delay = it.start; return o; }
    const args = Object.assign({}, it.args), o = { component: it.component, action: it.action };
    if (it.lenParam && it.len != null) args[it.lenParam] = it.len;
    if (Object.keys(args).length) o.args = args;
    if (it.start) o.delay = it.start;
    return o;
  });
  return leaves.length === 0 ? [] : leaves.length === 1 ? [leaves[0]] : [{ parallel: leaves }];
}
const compileModel = (m) => m.mode === "sound" ? compileSound(m) : compileTimed(m);
function startModel(kind) {
  const first = (SEQ.sounds.banks[0] || {}).name || "";
  return kind === "sound" ? { mode: "sound", out: null, refs: [first], blocks: [] } : { mode: "time", items: [] };
}
function modelChanged(redrawToo) { SEQ.steps = compileModel(SEQ.model); changed(); if (redrawToo) redraw(); }

// ----- helpers shared by both views -----
function lanes() { return (SEQ.setup.components || []).map((c) => ({ name: c.name, title: c.title })); }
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
function pickAction(component, title, ok) {
  const info = compInfo(component);
  if (!info) { toast("That component has no actions to place.", "bad"); return Promise.resolve(null); }
  return form(title, "", ok, [{ name: "action", label: "What should it do?", type: "select", options: info.actions.map((a) => a.name), value: info.actions[0].name }]);
}
function argFields(holder, info, hide) {
  holder.args = holder.args || {};
  return (info ? info.args : []).filter((a) => !hide.includes(a.name)).map((a) => argRow(holder, a, []));
}
function panelShell(kicker, title, doc, body) {
  return h("div", { class: "tlpanel" }, h("div", { class: "lbl" }, kicker), h("div", { class: "tltitle" }, title), doc ? h("div", { class: "muted small" }, doc) : null, ...body.filter(Boolean));
}
const field = (k, ...v) => h("div", { class: "tlfield" }, h("div", { class: "lbl" }, k), ...v);

// ----- sound view -----
function soundView(m) {
  const n = m.refs.length, banks = m.refs.map(bankOf), cols = n + 1;
  const grid = h("div", { class: "tlg", style: "grid-template-columns:150px repeat(" + cols + ", " + TL.colw + "px)" });
  const put = (el, row, col, span, rows) => { el.style.gridRow = rows ? row + " / span " + rows : String(row); el.style.gridColumn = span ? col + " / span " + span : String(col); grid.append(el); return el; };
  put(h("div", { class: "tlh" }), 1, 1);
  for (let c = 0; c < n; c++) put(h("div", { class: "tlh" }, String(c + 1)), 1, c + 2);
  put(h("div", { class: "tlh" }, "After sounds"), 1, n + 2);
  put(h("div", { class: "tlname" }, h("b", {}, "Play Sounds"), h("span", { class: "badge" }, "pinned")), 2, 1);
  m.refs.forEach((ref, c) => {
    const bank = bankInfo(bankOf(ref)), sel = TL.sel && TL.sel.kind === "bank" && TL.sel.i === c;
    put(h("button", { class: "tlblk snd" + (sel ? " sel" : ""), on: { click: () => { TL.sel = { kind: "bank", i: c }; redraw(); } } },
      h("b", {}, bankOf(ref)), h("span", { class: "muted small" }, ref.includes("/") ? ref.split("/").slice(1).join("/") : (bank ? bank.mode : ""))), 2, c + 2);
  });
  put(h("button", { class: "tlcell", title: "Add a bank", on: { click: () => guard(async () => {
    const names = (SEQ.sounds.banks || []).map((b) => b.name); if (!names.length) throw new Error("Make a sound bank first, on the Sounds page.");
    const r = await form("Add a bank", "It plays after the banks before it.", "Add", [{ name: "bank", label: "Bank", type: "select", options: names, value: names[0] }]); if (!r) return;
    const n0 = m.refs.length; m.refs.push(r.bank);
    m.blocks.forEach((b) => { if (b.from >= n0) b.from = b.to = n0 + 1; else if (b.run) b.to = n0; });
    modelChanged(true); }) } }, "+ bank"), 2, n + 2);
  let row = 3;
  for (const lane of lanes()) {
    const mine = m.blocks.filter((b) => b.component === lane.name);
    const packed = packRows(mine, (b) => b.from, (b) => b.to + 1);
    put(h("div", { class: "tlname" }, h("b", {}, lane.title), h("span", { class: "muted mono small" }, lane.name)), row, 1, 0, packed.count);
    const used = {};
    packed.placed.forEach(({ it: b, row: r }) => {
      for (let c = b.from; c <= b.to; c++) used[r + ":" + c] = 1;
      const sel = TL.sel && TL.sel.kind === "block" && TL.sel.b === b;
      put(h("button", { class: "tlblk act" + (sel ? " sel" : ""), on: { click: () => { TL.sel = { kind: "block", b }; redraw(); } } }, labelFor(b)), row + r, b.from + 2, b.to - b.from + 1);
    });
    for (let r = 0; r < packed.count; r++) for (let c = 0; c < cols; c++) if (!used[r + ":" + c]) {
      put(h("button", { class: "tlcell", title: "Add to " + lane.title, on: { click: () => guard(async () => {
        const r2 = await pickAction(lane.name, "Add to " + lane.title, "Add"); if (!r2) return;
        const info = actionOf(lane.name, r2.action), spans = hasArgOf(info, "during"), whole = !spans && hasArgOf(info, "audio_data");
        if (whole && c >= n) throw new Error(labelFor({ action: r2.action }) + " runs along with the sounds, so it cannot go after them.");
        const b = { component: lane.name, action: r2.action, args: {}, from: whole ? 0 : c, to: whole ? n - 1 : c };
        if (whole) b.run = true;
        for (const a of (info ? info.args : [])) if (a.required && !["audio_data", "during"].includes(a.name) && a.default != null) b.args[a.name] = a.default;
        m.blocks.push(b); TL.sel = { kind: "block", b }; modelChanged(true); }) } }, "+"), row + r, c + 2);
    }
    row += packed.count;
  }
  return grid;
}
function soundPanel(m) {
  const n = m.refs.length, s = TL.sel;
  if (s && s.kind === "bank" && m.refs[s.i] !== undefined) {
    const i = s.i, bank = bankInfo(bankOf(m.refs[i])), names = (SEQ.sounds.banks || []).map((b) => b.name);
    const bsel = h("select", {}, names.map((x) => h("option", { value: x }, x))); bsel.value = bankOf(m.refs[i]);
    const files = bank ? bank.sounds.map((x) => x.file) : [];
    const fsel = h("select", {}, h("option", { value: "" }, "any, by the bank's order"), files.map((x) => h("option", { value: x }, x)));
    fsel.value = m.refs[i].includes("/") ? m.refs[i].split("/").slice(1).join("/") : "";
    const set = () => { m.refs[i] = bsel.value + (fsel.value && fsel.value !== "" && bankOf(m.refs[i]) === bsel.value ? "/" + fsel.value : ""); modelChanged(true); };
    bsel.addEventListener("change", () => { m.refs[i] = bsel.value; if (new Set(m.refs.map(bankOf)).size !== m.refs.length) { toast("Each bank can appear once in a sound sequence.", "bad"); m.refs[i] = bankOf(m.refs[i]); } modelChanged(true); });
    fsel.addEventListener("change", set);
    return panelShell("Sound " + (i + 1), bankOf(m.refs[i]), "Plays one sound from this bank. Blocks in this column start when it starts.", [
      field("Bank", bsel), field("Sound", fsel),
      h("button", { class: "sm ghost bad", disabled: n < 2, on: { click: () => {
        m.refs.splice(i, 1);
        m.blocks = m.blocks.filter((b) => {
          if (b.from >= n) { b.from = b.to = n - 1; return true; }
          const from = b.from > i ? b.from - 1 : b.from, to = b.to >= i ? b.to - 1 : b.to;
          if (to < from) return false;
          b.from = from; b.to = to; return true; });
        TL.sel = null; modelChanged(true); } } }, "Remove this bank")]);
  }
  if (s && s.kind === "block" && m.blocks.includes(s.b)) {
    const b = s.b, info = actionOf(b.component, b.action), spans = hasArgOf(info, "during");
    const names = m.refs.map((r, c) => (c + 1) + " · " + bankOf(r)), all = names.concat(["After sounds"]);
    const from = h("select", {}, all.map((x, c) => h("option", { value: c, disabled: c >= n && (spans || b.run) }, x))); from.value = b.from;
    const to = h("select", {}, names.map((x, c) => h("option", { value: c, disabled: c < b.from }, x))); to.value = b.to;
    from.addEventListener("change", () => { b.from = Number(from.value); if (b.to < b.from || !spans) b.to = b.from; modelChanged(true); });
    to.addEventListener("change", () => { b.to = Number(to.value); modelChanged(true); });
    return panelShell("Block · " + b.component, labelFor(b), info && info.doc, [
      b.run ? h("div", { class: "muted small" }, "Runs along with all the sounds.") : (spans ? field("From", from) : field("Starts", from)),
      spans ? field("Until the end of", to) : null,
      ...argFields(b, info, ["audio_data", "during", "duration"]),
      h("div", { class: "row" }, h("button", { class: "sm", on: { click: () => { const c = JSON.parse(JSON.stringify(b)); m.blocks.push(c); TL.sel = { kind: "block", b: c }; modelChanged(true); } } }, "Duplicate"),
        h("button", { class: "sm ghost bad", on: { click: () => { m.blocks.splice(m.blocks.indexOf(b), 1); TL.sel = null; modelChanged(true); } } }, "Delete block"))]);
  }
  return panelShell("Nothing selected", "Select a block", "Click a block to change it, or a + to add one. Blocks start when their column's sound starts.", []);
}

// ----- timed view -----
function itemLength(it) {
  if (it.kind === "sound") { const r = soundLength(it.ref); return r ? { solid: r[0], tail: r[1] - r[0] } : { solid: 1, tail: 1 }; }
  return it.len != null ? { solid: it.len, tail: 0 } : { solid: 1, tail: 1 };
}
function timedView(m) {
  const pps = TL.pps, end = Math.max(12, ...m.items.map((it) => it.start + itemLength(it).solid + itemLength(it).tail + 2));
  const width = Math.ceil(end) * pps;
  const root = h("div", { class: "tlt" }), labels = h("div", { class: "tllabels" }), area = h("div", { class: "tlarea", style: "width:" + width + "px" });
  const ruler = h("div", { class: "tlruler" }); for (let s = 0; s <= end; s += 2) ruler.append(h("span", { style: "left:" + s * pps + "px" }, s + " s"));
  labels.append(h("div", { class: "tlh" })); area.append(ruler);
  const addLane = (title, sub, items, pinned, onAdd) => {
    const packed = packRows(items, (it) => it.start, (it) => it.start + itemLength(it).solid + itemLength(it).tail), rowH = 46, height = packed.count * rowH + 6;
    labels.append(h("div", { class: "tlname", style: "height:" + height + "px" }, h("b", {}, title), pinned ? h("span", { class: "badge" }, "pinned") : h("span", { class: "muted mono small" }, sub)));
    const lane = h("div", { class: "tllane", style: "height:" + height + "px" });
    lane.addEventListener("click", (e) => { if (e.target !== lane) return; const rect = lane.getBoundingClientRect(); onAdd(Math.max(0, Math.round((e.clientX - rect.left) / pps * 2) / 2)); });
    packed.placed.forEach(({ it, row }) => {
      const len = itemLength(it), sel = TL.sel && TL.sel.kind === "item" && TL.sel.it === it;
      const label = it.kind === "sound" ? it.ref : labelFor(it) + (it.len != null ? " · " + it.len + " s" : "");
      const solid = h("div", { class: "tlsolid " + (it.kind === "sound" ? "snd" : "act"), style: "width:" + Math.max(24, len.solid * pps) + "px" }, label);
      const grip = h("span", { class: "tlgrip", title: "Drag to change how long" });
      const blk = h("div", { class: "tlitem" + (sel ? " sel" : ""), style: "left:" + it.start * pps + "px;top:" + (3 + row * rowH) + "px" }, solid,
        len.tail ? h("div", { class: "tltail " + (it.kind === "sound" ? "snd" : "act"), style: "width:" + len.tail * pps + "px" }, it.kind === "sound" ? "or longer" : "") : null,
        it.kind === "action" && it.lenParam ? grip : null);
      drag(blk, grip, it); lane.append(blk);
    });
    area.append(lane);
  };
  addLane("Play Sounds", "", m.items.filter((i) => i.kind === "sound"), true, (t) => guard(async () => {
    const names = (SEQ.sounds.banks || []).map((b) => b.name); if (!names.length) throw new Error("Make a sound bank first, on the Sounds page.");
    const r = await form("Play a sound", "One sound from the bank, starting " + t + " s in.", "Add", [{ name: "bank", label: "Bank", type: "select", options: names, value: names[0] }]); if (!r) return;
    const it = { kind: "sound", ref: r.bank, start: t }; m.items.push(it); TL.sel = { kind: "item", it }; modelChanged(true); }));
  for (const lane of lanes()) addLane(lane.title, lane.name, m.items.filter((i) => i.kind === "action" && i.component === lane.name), false, (t) => guard(async () => {
    const r = await pickAction(lane.name, "Add to " + lane.title, "Add"); if (!r) return;
    const info = actionOf(lane.name, r.action), lenParam = TIMED_LEN.find((p) => hasArgOf(info, p)) || null;
    const it = { kind: "action", component: lane.name, action: r.action, args: {}, start: t, len: lenParam ? 2 : null, lenParam };
    for (const a of (info ? info.args : [])) if (a.required && a.name !== lenParam && a.default != null) it.args[a.name] = a.default;
    m.items.push(it); TL.sel = { kind: "item", it }; modelChanged(true); }));
  root.append(labels, h("div", { class: "tlscroll" }, area));
  return root;
}
function drag(blk, grip, it) {            // move sideways to change the start; the grip changes the length
  const pps = TL.pps;
  const begin = (e, resize) => {
    if (e.button) return; e.preventDefault(); e.stopPropagation();
    const x0 = e.clientX, start0 = it.start, len0 = it.len; let moved = false;
    const move = (ev) => {
      const d = Math.round((ev.clientX - x0) / pps * 2) / 2; if (d) moved = true;
      if (resize) it.len = Math.max(0.5, (len0 == null ? 1 : len0) + d); else it.start = Math.max(0, start0 + d);
      blk.style.left = it.start * pps + "px";
      if (resize) { const s = blk.children[0]; if (s) s.style.width = Math.max(24, it.len * pps) + "px"; }
    };
    const up = () => {
      window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up);
      TL.sel = { kind: "item", it }; if (moved) modelChanged(true); else redraw();
    };
    window.addEventListener("mousemove", move); window.addEventListener("mouseup", up);
  };
  blk.addEventListener("mousedown", (e) => begin(e, false));
  grip.addEventListener("mousedown", (e) => begin(e, true));
}
function timedPanel(m) {
  const s = TL.sel;
  if (!(s && s.kind === "item" && m.items.includes(s.it))) return panelShell("Nothing selected", "Select a block", "Click a block to change it, or an empty spot in a lane to add one. Drag a block sideways to start it earlier or later.", []);
  const it = s.it, num = (v, f, min) => { const i = h("input", { type: "number", min: String(min), step: "0.5", value: v == null ? "" : v }); i.addEventListener("input", () => { const x = Number(i.value); if (i.value !== "" && x >= min) f(x); }); i.addEventListener("change", () => redraw()); return i; };
  const remove = h("button", { class: "sm ghost bad", on: { click: () => { m.items.splice(m.items.indexOf(it), 1); TL.sel = null; modelChanged(true); } } }, "Delete block");
  const dup = h("button", { class: "sm", on: { click: () => { const c = JSON.parse(JSON.stringify(it)); c.start += 0.5; m.items.push(c); TL.sel = { kind: "item", it: c }; modelChanged(true); } } }, "Duplicate");
  const startField = field("Starts at (seconds)", num(it.start, (x) => { it.start = x; modelChanged(false); }, 0));
  if (it.kind === "sound") {
    const names = (SEQ.sounds.banks || []).map((b) => b.name), bank = bankInfo(bankOf(it.ref)), r = soundLength(it.ref);
    const bsel = h("select", {}, names.map((x) => h("option", { value: x }, x))); bsel.value = bankOf(it.ref);
    const fsel = h("select", {}, h("option", { value: "" }, "any, by the bank's order"), (bank ? bank.sounds : []).map((x) => h("option", { value: x.file }, x.file)));
    fsel.value = it.ref.includes("/") ? it.ref.split("/").slice(1).join("/") : "";
    bsel.addEventListener("change", () => { it.ref = bsel.value; modelChanged(true); });
    fsel.addEventListener("change", () => { it.ref = bankOf(it.ref) + (fsel.value ? "/" + fsel.value : ""); modelChanged(true); });
    return panelShell("Block · Sounds", "Play sound", "Plays one sound from a bank.", [field("Bank", bsel), field("Sound", fsel), startField,
      field("Length", h("div", { class: "muted small" }, r ? (r[0] === r[1] ? r[0] + " s" : r[0] + " s to " + r[1] + " s") + (r[0] === r[1] ? "" : " (the shortest and longest sound; which one plays is picked each time)") : "unknown")),
      h("div", { class: "row" }, dup, remove)]);
  }
  const info = actionOf(it.component, it.action);
  return panelShell("Block · " + it.component, labelFor(it), info && info.doc, [startField,
    it.lenParam ? field("Runs for (seconds)", num(it.len, (x) => { it.len = x; modelChanged(false); }, 0.5)) : h("div", { class: "muted small" }, "Runs until it is done."),
    ...argFields(it, info, TIMED_LEN.concat(["during"])),
    h("div", { class: "row" }, h("button", { class: "sm", on: { click: () => guard(async () => { await api("POST", "sequences/run", { steps: [JSON.parse(JSON.stringify(compileTimed({ mode: "time", items: [Object.assign({}, it, { start: 0 })] })[0]))] }); toast("Running this block…"); setTimeout(poll, 300); }) } }, "▶ Run just this"), dup, remove)]);
}

// ----- the editor body -----
function timelineBox() {
  if (!SEQ.model) SEQ.model = parseModel(SEQ.steps);
  const m = SEQ.model;
  if (!m) return null;
  SEQ.sync = () => { SEQ.steps = compileModel(m); };
  const view = m.mode === "sound" ? soundView(m) : timedView(m), panel = m.mode === "sound" ? soundPanel(m) : timedPanel(m);
  return h("div", { class: "tlbox" }, h("div", { class: "tlmain" },
    h("div", { class: "row", style: "margin-bottom:8px" }, h("span", { class: "badge run" }, m.mode === "sound" ? "Sound sequence" : "Timed sequence"),
      h("span", { class: "muted small" }, m.mode === "sound" ? "Read it left to right: blocks start when their column's sound starts." : "Blocks start at a number of seconds. A sound that is picked at random can run longer than its solid part.")),
    h("div", { class: "tlscrollx" }, view)), panel);
}
function timelineChooser() {
  const pick = (kind) => () => { SEQ.model = startModel(kind); SEQ.steps = compileModel(SEQ.model); SEQ.view = "timeline"; changed(); redraw(); };
  return h("div", { class: "tlchoose" }, h("p", { class: "muted" }, "This sequence is empty. What should set its pace?"),
    h("div", { class: "row" }, h("button", { class: "lg primary", on: { click: pick("sound") } }, "Sounds"), h("button", { class: "lg", on: { click: pick("time") } }, "A timer")),
    h("p", { class: "muted small" }, "Sounds: blocks line up with the sounds, in order. A timer: blocks start at a number of seconds. Either way you can still edit the plain steps."));
}
"""

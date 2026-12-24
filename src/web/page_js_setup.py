"""The script of the setup pages: components, activators and the sequence editor. Added to the page's script."""
SETUP_JS = r"""
// ---------- setup: components and activators ----------
let CAT = null;
async function catalog() { if (!CAT) CAT = (await api("GET", "catalog")).kinds; return CAT; }
function classInfo(kind, cls) { return ((CAT || {})[kind] || []).find((c) => c.class === cls); }
function closeDialog() { $("#modal").className = ""; $("#modal").replaceChildren(); }
function labelled(text, el) { return h("label", { class: "stack" }, h("span", { class: "muted small" }, text), el); }
const KIND_NAMES = { dispenser: "Dispenser", animatronic: "Animatronic", activator: "Activator" };

// One dialog adds a component or an activator, from nothing or from a copy (prefill: {name, kind, class, settings, sequence}).
async function openAdd(kind, prefill) {
  const cat = await catalog(), setup = await api("GET", "setup"), isComp = kind === "component";
  const name = h("input", { type: "text", value: prefill && prefill.name || "", maxlength: 40, placeholder: isComp ? "for example card_dispenser" : "for example coin_button" });
  const kinds = isComp ? ["dispenser", "animatronic"] : ["activator"];
  const kindSel = h("select", {}, kinds.map((k) => h("option", { value: k }, KIND_NAMES[k])));
  const classSel = h("select", {});
  const seqSel = h("select", {}, Object.keys(setup.sequences).map((n) => h("option", { value: n }, n)));
  const fieldsBox = h("div", { class: "scroll", style: "max-height:40vh" }), desc = h("p", { class: "muted small", style: "margin:0" });
  let rows = [];
  const drawFields = () => {
    const info = classInfo(kindSel.value, classSel.value), old = (prefill && prefill.settings) || {};
    desc.textContent = info ? info.doc : "";
    rows = info ? info.fields.map((f) => { const copied = f.key in old && !f.pin && !f.channel;
      return settingRow({ key: f.key, default: f.default, text: (f.pin ? "GPIO pin. " : f.channel ? "Servo channel. " : "") + f.text, limit: f.limit, set: copied, value: copied ? old[f.key] : null }); }) : [];
    fieldsBox.replaceChildren(...rows.map((r) => r.row));
  };
  const drawClasses = () => {
    classSel.replaceChildren(...(cat[kindSel.value] || []).map((c) => h("option", { value: c.class }, c.class + (c.plugin ? " (plugin)" : ""))));
    if (prefill && prefill.class && (cat[kindSel.value] || []).some((c) => c.class === prefill.class)) classSel.value = prefill.class;
    drawFields();
  };
  if (prefill && prefill.kind) kindSel.value = prefill.kind;
  if (prefill && prefill.sequence) seqSel.value = prefill.sequence;
  kindSel.addEventListener("change", () => { prefill = null; drawClasses(); }); classSel.addEventListener("change", drawFields);
  drawClasses();
  const submit = () => guard(async () => {
    const settings = {};
    for (const r of rows) { const v = r.read(); if (v !== undefined && JSON.stringify(v) !== JSON.stringify(r.s.default)) settings[r.s.key] = v; }
    if (!isComp && !seqSel.value) throw new Error("Make a sequence first: an activator plays one.");
    toast("Adding and reloading the machine…");
    const res = await api("POST", isComp ? "components" : "activators",
      isComp ? { name: name.value, kind: kindSel.value, class: classSel.value, settings } : { name: name.value, class: classSel.value, sequence: seqSel.value, settings });
    closeDialog(); toast(res.message, "good"); await poll();
    if (isComp) go("c/" + enc(name.value.trim())); else render();
  });
  $("#modal").replaceChildren(h("div", { class: "box wide" }, h("h2", {}, isComp ? "Add a component" : "Add an activator"),
    h("div", { class: "stack", style: "margin-top:8px" }, labelled("Name", name), isComp ? labelled("Kind", kindSel) : null, labelled("Class", classSel),
      isComp ? null : labelled("Plays this sequence", seqSel), desc,
      h("div", { class: "muted small" }, "Settings you leave alone use their defaults. A pin that another part already uses is refused."), fieldsBox),
    h("div", { class: "row", style: "justify-content:flex-end;margin-top:12px" }, h("button", { on: { click: closeDialog } }, "Cancel"), h("button", { class: "primary", on: { click: submit } }, "Add"))));
  $("#modal").className = "on";
}

async function openActivator(a) {
  await catalog();
  const info = classInfo("activator", a.type), setup = await api("GET", "setup");
  const seqSel = h("select", {}, Object.keys(setup.sequences).map((n) => h("option", { value: n }, n)));
  seqSel.value = a.sequence;
  const current = a.settings || {};
  const rows = (info ? info.fields : []).map((f) => settingRow({ key: f.key, default: f.default, text: (f.pin ? "GPIO pin. " : "") + f.text, limit: f.limit, set: f.key in current, value: current[f.key] }));
  const save = () => guard(async () => {
    const values = {}, reset = [];
    for (const r of rows) { if (r.reset.checked) { reset.push(r.s.key); continue; } const v = r.read(); if (v !== undefined && JSON.stringify(v) !== JSON.stringify(r.value)) values[r.s.key] = v; }
    toast("Saving and reloading the machine…");
    const res = await api("PUT", "activators/" + enc(a.name), { sequence: seqSel.value, values, reset });
    closeDialog(); toast(res.message, "good"); await poll(); render();
  });
  $("#modal").replaceChildren(h("div", { class: "box wide" }, h("h2", {}, "Activator " + a.name), h("p", { class: "muted small" }, a.type + (info && info.doc ? " · " + info.doc : "")),
    h("div", { class: "stack" }, labelled("Plays this sequence", seqSel), h("div", { class: "scroll", style: "max-height:40vh" }, rows.map((r) => r.row))),
    h("div", { class: "row", style: "justify-content:flex-end;margin-top:12px" }, h("button", { on: { click: closeDialog } }, "Cancel"), h("button", { class: "primary", on: { click: save } }, "Save and reload"))));
  $("#modal").className = "on";
}

// ----- what the dashboard and a component's page offer on the setup -----
async function loadActivators(box) {
  try {
    const data = await api("GET", "setup");
    const btn = (text, fn, cls) => h("button", { class: "sm " + (cls || ""), on: { click: () => guard(fn) } }, text);
    const remove = (a) => async () => {
      if (!(await ask("Remove activator " + a.name + "?", "Nothing will trigger its sequence any more.", "Remove", true))) return;
      toast("Removing and reloading…"); const res = await api("POST", "activators/delete", { name: a.name }); toast(res.message, "good"); await poll(); render(); };
    box.replaceChildren(...(data.activators.length ? data.activators.map((a) => h("div", { class: "item" },
      h("span", { class: "name" }, h("b", {}, a.name), h("span", { class: "muted" }, "plays " + (a.sequence || "?"))),
      h("span", { class: "row", style: "gap:6px;flex-wrap:nowrap" }, btn("Edit", () => openActivator(a)), btn("Remove", remove(a), "ghost")))) : [h("div", { class: "body muted" }, "No activators yet: nothing starts a sequence by itself.")]));
  } catch (e) { box.replaceChildren(h("div", { class: "body muted" }, e.message)); }
}
function componentButtons(name) {
  const btn = (text, fn) => h("button", { class: "sm ghost", on: { click: () => guard(async () => {
    const c = (await api("GET", "setup")).components.find((x) => x.name === name); if (c) await fn(c); }) } }, text);
  return h("span", { class: "row", style: "margin-left:auto;gap:6px" },
    btn("Duplicate", (c) => openAdd("component", { name: c.name + "_2", kind: c.type, class: c.class, settings: c.settings })),
    btn("Rename", async (c) => {
      const r = await form("Rename component", "Sequences that use it are updated.", "Rename", [{ name: "new_name", label: "New name", value: c.name }]);
      if (!r || r.new_name.trim() === c.name) return;
      toast("Renaming and reloading…"); const res = await api("POST", "components/rename", { name: c.name, new_name: r.new_name }); toast(res.message, "good"); await poll(); go("c/" + enc(r.new_name.trim())); }),
    btn("Remove", async (c) => {
      if (!(await ask("Remove " + c.title + "?", "It is taken out of the config and unloaded. Its settings are lost (the config keeps a .bak copy)." + (c.used_by.length ? " Used by: " + c.used_by.join(", ") + "." : ""), "Remove", true))) return;
      toast("Removing and reloading…"); const res = await api("POST", "components/delete", { name: c.name }); toast(res.message, "good"); await poll(); go(""); }));
}

// ---------- the sequence editor ----------
// SEQ.seq is the sequence exactly as the config holds it: {sounds: [...], blocks: [...]}. The timeline edits it in place.
const SEQ = { name: null, isNew: false, seq: { sounds: [], blocks: [] }, saved: "", findings: [], raw: null, ok: null, timer: 0, checkId: 0, stamp: null, setup: null, sounds: { banks: [] }, ui: {} };
const clone = (v) => JSON.parse(JSON.stringify(v));
function editable(q) {          // both lists present, so the editor can add to them
  if (!q || typeof q !== "object" || Array.isArray(q)) return null;
  const s = q.sounds;
  return Object.assign({}, clone(q), { sounds: s == null ? [] : Array.isArray(s) ? s.slice() : [s], blocks: clone(q.blocks || []) });
}
function cleaned(q) {           // as it is saved: nothing empty
  if (Array.isArray(q)) return q;
  const out = clone(q);
  if (out.sounds && !out.sounds.length) delete out.sounds;
  if (out.blocks && !out.blocks.length) delete out.blocks;
  for (const b of out.blocks || []) { if (b.args && !Object.keys(b.args).length) delete b.args; if (!b.wait) delete b.wait; }
  return out;
}
const seqNow = () => cleaned(SEQ.seq);
const seqEmpty = () => { const q = seqNow(); return Array.isArray(q) ? !q.length : !(q.sounds || q.blocks); };
const seqDirty = () => SEQ.isNew || !!(SEQ.raw && SEQ.raw.edited) || JSON.stringify(seqNow()) !== SEQ.saved;
function compInfo(name) { const c = (SEQ.setup.components || []).find((x) => x.name === name); return c ? classInfo(c.type, c.class) : null; }
function redraw() { SEQ.ui.draw && SEQ.ui.draw(); }
function changed() { clearTimeout(SEQ.timer); SEQ.timer = setTimeout(runCheck, 350); SEQ.ui.buttons && SEQ.ui.buttons(); }
async function runCheck() {
  const id = ++SEQ.checkId, snapshot = JSON.stringify(seqNow());
  if (Array.isArray(SEQ.seq)) return;       // not a sequence: the page already says so
  try {
    const res = await api("POST", "sequences/check", { sequence: seqNow() });
    if (id !== SEQ.checkId || snapshot !== JSON.stringify(seqNow())) return;
    const clashes = overlaps(res.findings);
    if (SEQ.ok && clashes.length > SEQ.ok.clashes) { undoEdit(clashes[clashes.length - 1]); return; }
    SEQ.ok = { seq: JSON.stringify(SEQ.seq), clashes: clashes.length };
    const before = JSON.stringify(SEQ.findings); SEQ.findings = res.findings; if (before !== JSON.stringify(res.findings)) { if (SEQ.raw) { applyFindings(); SEQ.ui.buttons && SEQ.ui.buttons(); } else redraw(); }      // a redraw would take the cursor out of the YAML
  } catch (e) {}
}
const overlaps = (findings) => findings.filter((f) => /could overlap|is over before/.test(f.text));
function undoEdit(clash) {           // back to before the change that made two blocks in a lane overlap
  const at = TL.sel && TL.sel.block ? SEQ.seq.blocks.indexOf(TL.sel.block) : -1;
  SEQ.seq = JSON.parse(SEQ.ok.seq);
  if (at >= 0) TL.sel = SEQ.seq.blocks[at] ? { block: SEQ.seq.blocks[at] } : null;
  toast("Not changed. Block " + clash.block + ": " + clash.text, "bad");
  changed(); redraw();
}
async function applyYaml() {          // take up what was typed or pasted as YAML; does nothing if nothing was
  if (!(SEQ.raw && SEQ.raw.edited)) return;
  let read;
  try { read = editable((await api("POST", "sequences/from_yaml", { text: SEQ.raw.text })).sequence); }
  catch (e) { SEQ.raw.error = e.message; redraw(); throw e; }
  SEQ.seq = read; SEQ.raw.edited = false; SEQ.ok = null; TL.sel = null; changed();
}
async function backToTimeline() {
  try { await applyYaml(); }
  catch (e) { if (!(await ask("Discard the YAML changes?", "It cannot be read: " + e.message, "Discard", true))) return; }
  SEQ.raw = null; redraw();
}
function applyFindings() {
  const where = (f) => f.block === "sounds" ? "The sounds: " : f.block ? "Block " + f.block + ": " : "";
  if (SEQ.ui.loose) SEQ.ui.loose.replaceChildren(...SEQ.findings.map((f) => h("div", { class: (f.level === "error" ? "bad" : "warn") + (Number(f.block) ? " link" : ""),
    on: { click: () => { const b = SEQ.seq.blocks && SEQ.seq.blocks[Number(f.block) - 1]; if (b) pick({ block: b }); } } }, where(f) + f.text)));
}
const seqErrors = () => SEQ.findings.filter((f) => f.level === "error").length;

function numberOrText(text, type) {
  if (type === "int" || type === "float" || (type === "any" && /^-?\d+(\.\d+)?$/.test(text.trim()))) return Number(text);
  if (type === "list" || type === "dict") { try { return JSON.parse(text); } catch (e) { return text; } }
  return text;
}
function argRow(block, arg) {
  const A = () => (block.args = block.args || {});          // only made once something is set
  const val = (block.args || {})[arg.name];
  let input;
  if (arg.type === "bool") { input = h("input", { type: "checkbox", checked: val === undefined ? !!arg.default : !!val }); input.addEventListener("change", () => { A()[arg.name] = input.checked; changed(); }); }
  else {
    input = h("input", { type: arg.type === "int" || arg.type === "float" ? "number" : "text", step: arg.type === "int" ? "1" : "any", value: val === undefined ? "" : (typeof val === "object" ? JSON.stringify(val) : val), placeholder: arg.default == null ? (arg.required ? "required" : "") : "default " + arg.default });
    input.addEventListener("input", () => { if (input.value === "") delete A()[arg.name]; else A()[arg.name] = numberOrText(input.value, arg.type); changed(); });
    input.addEventListener("change", () => redraw());
  }
  return h("div", { class: "tlfield" }, h("span", { class: "lbl" }, arg.name, arg.required ? h("span", { class: "bad" }, " *") : null), input);
}

const leave = () => ask("Leave this sequence?", "You have changes that are not saved. They will be discarded.", "Discard", true);
function startSequence(name, seq) {          // one that is new and not saved yet; then show it
  Object.assign(SEQ, { name, isNew: true, seq, saved: "", findings: [], raw: null, ok: null, ui: {} }); TL.sel = null;
  changed(); go("sequences/" + enc(name)); drawNav();
}
async function newSequence() {
  if (SEQ.name && seqDirty() && !(await leave())) return;
  const r = await form("New sequence", "", "Create", [{ name: "name", label: "Name", value: "" }]); if (!r) return;
  const n = r.name.trim(); if (!n) return;
  if (sequenceNames().includes(n)) throw new Error("There is already a sequence called " + n + ".");
  SEQ.setup = SEQ.setup || await api("GET", "setup");
  startSequence(n, { sounds: [], blocks: [] });
}
async function sequencesView(arg) {
  await catalog();
  SEQ.setup = await api("GET", "setup");
  try { SEQ.sounds = await api("GET", "sounds"); } catch (e) { SEQ.sounds = { banks: [] }; }
  const names = Object.keys(SEQ.setup.sequences), here = SEQ.name && (SEQ.isNew || names.includes(SEQ.name));
  const want = arg || (here ? SEQ.name : names[0]);
  if (here && want !== SEQ.name && seqDirty()) {
    if (!(await leave())) { go("sequences/" + enc(SEQ.name)); return h("div", {}); }
    SEQ.isNew = false;
  }
  if (!(SEQ.isNew && want === SEQ.name)) {
    if (!names.includes(want)) { SEQ.name = null; SEQ.isNew = false; drawNav(); return h("div", { class: "card body muted" }, want ? "There is no sequence called " + want + "." : "There are no sequences yet. Make one on the dashboard."); }
    if (want !== SEQ.name || !seqDirty()) loadSeq(want);
  }
  if (!arg) location.replace("#/sequences/" + enc(SEQ.name));
  drawNav();
  const editor = h("div", { class: "card fill", style: "flex:1;min-width:0" });
  const buttons = h("div", { class: "row" }), loose = h("div", { class: "msgs", style: "padding:0 12px" });
  SEQ.ui.loose = loose;
  const draw = () => {
    const body = h("div", { class: "scroll", style: "padding:10px 12px" });
    if (SEQ.raw) {
      const area = h("textarea", { class: "yaml", spellcheck: "false" }); area.value = SEQ.raw.text;
      area.addEventListener("input", () => { SEQ.raw.text = area.value; SEQ.raw.edited = true; SEQ.raw.error = ""; drawButtons(); drawNav(); });
      body.append(...[h("p", { class: "muted small", style: "margin:0 0 8px" }, "The sequence as YAML. Copy it to share it, or paste one here to import it. Changes are taken up when you go back to the timeline, run or save."), area,
        SEQ.raw.error ? h("div", { class: "bad" }, SEQ.raw.error) : null].filter(Boolean));
    } else if (Array.isArray(SEQ.seq)) {
      body.append(h("p", { class: "bad" }, "This is a list of steps, which is not a valid sequence. Press YAML, rewrite it with “sounds” and “blocks”, and save."));
    } else body.append(timelineBox());
    const scrolled = () => [".tlscroll", ".scroll", ".tlpanel"].map((s) => editor.querySelector(s));
    const at = scrolled().map((e) => e && [e.scrollLeft, e.scrollTop]);          // each redraw rebuilds the timeline
    editor.replaceChildren(h("div", { class: "head" }, h("div", { class: "row" }, h("h2", {}, SEQ.name), SEQ.isNew ? h("span", { class: "badge run" }, "new") : null), buttons), loose, body);
    applyFindings(); drawButtons();
    scrolled().forEach((e, i) => { if (e && at[i]) { e.scrollLeft = at[i][0]; e.scrollTop = at[i][1]; } });
  };
  const drawButtons = () => {
    const typed = !!(SEQ.raw && SEQ.raw.edited), errors = typed ? 0 : seqErrors(), dirty = seqDirty(), busy = !!(S.busy || S.playing), old = Array.isArray(SEQ.seq);
    const b = (text, cls, fn, off, tip) => h("button", { class: "sm " + (cls || ""), disabled: !!off, title: tip || "", on: { click: () => guard(fn) } }, text);
    buttons.replaceChildren(...[
      errors ? h("span", { class: "bad small" }, errors + (errors === 1 ? " problem" : " problems")) : null,
      b("▶ Run", "", async () => { await applyYaml(); await api("POST", "sequences/run", { sequence: seqNow() }); toast("Running (not saved)…"); setTimeout(poll, 300); }, errors || busy || old || seqEmpty(), errors ? "Fix the problems first" : "Try this sequence, saved or not"),
      b("■ Stop", "", async () => { await api("POST", "stop"); setTimeout(poll, 300); }),
      SEQ.raw ? b("Timeline", "ghost", backToTimeline) : b("YAML", "ghost", async () => { SEQ.raw = { text: old ? JSON.stringify(SEQ.seq, null, 2) : (await api("POST", "sequences/to_yaml", { sequence: seqNow() })).text }; draw(); }),
      SEQ.isNew ? null : b("Duplicate", "ghost", async () => {
        await applyYaml();
        const r = await form("Duplicate sequence", "", "Create a copy", [{ name: "name", label: "Name of the copy", value: SEQ.name + " 2" }]); if (!r) return;
        const n = r.name.trim(); if (!n || names.includes(n)) throw new Error("Choose a name that is not used yet.");
        startSequence(n, clone(SEQ.seq)); }, old),
      SEQ.isNew ? null : b("Rename", "ghost", async () => {
        const r = await form("Rename sequence", "Activators that play it follow.", "Rename", [{ name: "new_name", label: "New name", value: SEQ.name }]);
        if (!r || r.new_name.trim() === SEQ.name) return;
        if (seqDirty()) throw new Error("Save or discard your changes first.");
        toast("Renaming and reloading…"); const res = await api("POST", "sequences/rename", { name: SEQ.name, new_name: r.new_name }); SEQ.name = r.new_name.trim(); toast(res.message, "good"); await poll(); go("sequences/" + enc(SEQ.name)); }),
      b("Delete", "ghost", async () => {
        if (!(await ask("Delete " + SEQ.name + "?", SEQ.isNew ? "It was never saved." : "It is removed from the config (the config keeps a .bak copy).", "Delete", true))) return;
        if (SEQ.isNew) { SEQ.name = null; SEQ.isNew = false; go(""); return; }
        toast("Deleting and reloading…"); const res = await api("POST", "sequences/delete", { name: SEQ.name }); SEQ.name = null; toast(res.message, "good"); await poll(); go(""); }),
      b("Revert", "ghost", async () => { if (SEQ.isNew) return; loadSeq(SEQ.name); draw(); }, !dirty || SEQ.isNew),
      b("Save and reload", "primary", async () => {
        await applyYaml();
        toast("Saving and reloading the machine…");
        const sequence = seqNow();
        const res = SEQ.isNew ? await api("POST", "sequences", { name: SEQ.name, sequence }) : await api("PUT", "sequences/" + enc(SEQ.name), { sequence, stamp: SEQ.stamp });
        SEQ.saved = JSON.stringify(sequence); SEQ.isNew = false; SEQ.stamp = null; toast(res.message, "good"); await poll(); render(); }, !dirty || errors || old, errors ? "Fix the problems first" : "")].filter(Boolean));
  };
  SEQ.ui.draw = draw; SEQ.ui.buttons = () => { drawButtons(); drawNav(); };
  draw();
  return h("div", { style: "display:contents" }, h("div", { class: "pagehead" }, h("h1", {}, "Sequence"), h("p", {}, "What the machine does when this is triggered: its sounds, and when everything else starts.")), editor);
}
function loadSeq(name) {
  const stored = SEQ.setup.sequences[name];
  SEQ.name = name; SEQ.isNew = false; TL.sel = null; SEQ.stamp = SEQ.setup.stamp;
  SEQ.seq = editable(stored) || clone(stored || []); SEQ.saved = JSON.stringify(seqNow()); SEQ.findings = []; SEQ.raw = null; SEQ.ok = null;
  clearTimeout(SEQ.timer); SEQ.timer = setTimeout(runCheck, 50);
}
window.addEventListener("beforeunload", (e) => { if (SEQ.name && seqDirty()) { e.preventDefault(); e.returnValue = ""; } });
"""

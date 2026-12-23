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

async function setupView() {
  await catalog();
  const data = await api("GET", "setup");
  const btn = (text, fn, cls) => h("button", { class: "sm " + (cls || ""), on: { click: () => guard(fn) } }, text);
  const rename = (c) => async () => {
    const r = await form("Rename component", "Sequences that use it are updated.", "Rename", [{ name: "new_name", label: "New name", value: c.name }]);
    if (!r || r.new_name.trim() === c.name) return;
    toast("Renaming and reloading…"); const res = await api("POST", "components/rename", { name: c.name, new_name: r.new_name }); toast(res.message, "good"); await poll(); render(); };
  const remove = (c) => async () => {
    if (!(await ask("Remove " + c.title + "?", "It is taken out of the config and unloaded. Its settings are lost (the config keeps a .bak copy).", "Remove", true))) return;
    toast("Removing and reloading…"); const res = await api("POST", "components/delete", { name: c.name }); toast(res.message, "good"); await poll(); render(); };
  const comps = data.components.length ? data.components.map((c) => h("div", { class: "item" },
    h("span", { class: "name" }, h("b", {}, c.title), h("span", { class: "muted mono small" }, c.name + " · " + c.class), c.used_by.length ? h("span", { class: "muted small" }, "used by " + c.used_by.join(", ")) : null),
    h("span", { class: "row", style: "gap:6px;flex-wrap:nowrap" }, btn("Settings", async () => go("c/" + enc(c.name))), btn("Duplicate", () => openAdd("component", { name: c.name + "_2", kind: c.type, class: c.class, settings: c.settings })),
      btn("Rename", rename(c), "ghost"), btn("Remove", remove(c), "ghost")))) : [h("div", { class: "body muted" }, "No components yet.")];
  const removeAct = (a) => async () => {
    if (!(await ask("Remove activator " + a.name + "?", "Nothing will trigger its sequence any more.", "Remove", true))) return;
    toast("Removing and reloading…"); const res = await api("POST", "activators/delete", { name: a.name }); toast(res.message, "good"); await poll(); render(); };
  const acts = data.activators.length ? data.activators.map((a) => h("div", { class: "item" },
    h("span", { class: "name" }, h("b", {}, a.name), h("span", { class: "muted mono small" }, a.type), h("span", { class: "muted small" }, "plays " + (a.sequence || "?"))),
    h("span", { class: "row", style: "gap:6px;flex-wrap:nowrap" }, btn("Edit", () => openActivator(a)), btn("Remove", removeAct(a), "ghost")))) : [h("div", { class: "body muted" }, "No activators yet: nothing starts a sequence by itself.")];
  return h("div", { style: "display:contents" }, h("div", { class: "pagehead" }, h("h1", {}, "Setup")),
    h("div", { class: "card fill" }, h("div", { class: "head" }, h("h2", {}, "Components"), btn("+ Add component", () => openAdd("component"), "primary")), h("div", { class: "scroll" }, comps)),
    h("div", { class: "card fill" }, h("div", { class: "head" }, h("h2", {}, "Activators"), btn("+ Add activator", () => openAdd("activator"))), h("div", { class: "scroll" }, acts)));
}

// ---------- the sequence editor ----------
const SEQ = { name: null, isNew: false, steps: [], saved: "[]", findings: [], raw: null, timer: 0, checkId: 0, stamp: null, setup: null, sounds: { banks: [] }, slots: {}, ui: {}, view: "timeline", model: null, sync: null };
const seqDirty = () => SEQ.isNew || JSON.stringify(SEQ.steps) !== SEQ.saved;
const stepKind = (s) => s && typeof s === "object" ? ("parallel" in s ? "parallel" : "sound" in s ? "sound" : "action") : "action";
const labelOf = (path) => path.map((i) => i + 1).join(".");
const clone = (v) => JSON.parse(JSON.stringify(v));
function compInfo(name) { const c = (SEQ.setup.components || []).find((x) => x.name === name); return c ? classInfo(c.type, c.class) : null; }
function soundBanksOf(s) { return (Array.isArray(s.sound) ? s.sound : [s.sound]).filter((x) => typeof x === "string" && x && x[0] !== "$").map((x) => x.split("/")[0]); }
function produced(step) {
  if (!step || typeof step !== "object") return [];
  if (Array.isArray(step.parallel)) return step.parallel.flatMap(produced);
  if (!step.output) return [];
  const out = [{ ref: "$" + step.output, text: step.output + (stepKind(step) === "sound" ? " (how long the sound lasts)" : " (result)") }];
  if (stepKind(step) === "sound") for (const b of [...new Set(soundBanksOf(step))]) out.push({ ref: "$" + step.output + ".starts." + b, text: step.output + ": when " + b + " starts" });
  return out;
}
// the results a step at this place may use: those of the steps before it in the lists around it (not its neighbours in a group)
function availableAt(steps, path) { let out = []; for (let i = 0; i < path[0]; i++) out = out.concat(produced(steps[i])); return out; }
function availAll(path) {  // earlier steps of the lists around this one; the neighbours inside a "run together" group are not visible
  let steps = SEQ.steps, out = [];
  for (let d = 0; d < path.length && steps; d++) {
    if (d === 0) for (let i = 0; i < path[d]; i++) out = out.concat(produced(steps[i]));
    steps = steps[path[d]] && steps[path[d]].parallel;
  }
  return out;
}
function newStep(kind) {
  if (kind === "parallel") return { parallel: [newStep("action")] };
  if (kind === "sound") return { sound: (SEQ.sounds.banks[0] || {}).name || "" };
  const c = (SEQ.setup.components || [])[0], info = c && compInfo(c.name), a = info && info.actions[0];
  return { component: c ? c.name : "", action: a ? a.name : "" };
}
function redraw() { SEQ.ui.draw && SEQ.ui.draw(); }
function changed() { if (SEQ.sync) SEQ.sync(); clearTimeout(SEQ.timer); SEQ.timer = setTimeout(runCheck, 350); SEQ.ui.buttons && SEQ.ui.buttons(); }
async function runCheck() {
  const id = ++SEQ.checkId, snapshot = JSON.stringify(SEQ.steps);
  try {
    const res = await api("POST", "sequences/check", { steps: SEQ.steps });
    if (id === SEQ.checkId && snapshot === JSON.stringify(SEQ.steps)) { SEQ.findings = res.findings; applyFindings(); SEQ.ui.buttons && SEQ.ui.buttons(); }
  } catch (e) {}
}
function applyFindings() {
  for (const k of Object.keys(SEQ.slots)) { SEQ.slots[k].msg.replaceChildren(); SEQ.slots[k].card.className = SEQ.slots[k].card.className.replace(" bad", ""); }
  const loose = [];
  for (const f of SEQ.findings) {
    const slot = SEQ.slots[f.step];
    if (!slot) { loose.push(f); continue; }
    slot.msg.append(h("div", { class: f.level === "error" ? "bad" : "warn" }, f.text));
    if (f.level === "error") slot.card.className += " bad";
  }
  if (SEQ.ui.loose) SEQ.ui.loose.replaceChildren(...loose.map((f) => h("div", { class: f.level === "error" ? "bad" : "warn" }, f.text)));
}
const seqErrors = () => SEQ.findings.filter((f) => f.level === "error").length;

function numberOrText(text, type) {
  if (type === "int" || type === "float" || (type === "any" && /^-?\d+(\.\d+)?$/.test(text.trim()))) return Number(text);
  if (type === "list" || type === "dict") { try { return JSON.parse(text); } catch (e) { return text; } }
  return text;
}
function argRow(step, arg, avail) {
  const A = () => (step.args = step.args || {});          // only made once something is set
  const val = (step.args || {})[arg.name], isRef = typeof val === "string" && val[0] === "$";
  const mode = h("select", { class: "mini" }, h("option", { value: "value" }, "a value"), h("option", { value: "ref", disabled: !avail.length && !isRef }, "a result"));
  mode.value = isRef ? "ref" : "value";
  let input;
  if (isRef) { input = h("select", {}, avail.map((a) => h("option", { value: a.ref }, a.text))); if (!avail.some((a) => a.ref === val)) input.prepend(h("option", { value: val }, val)); input.value = val; input.addEventListener("change", () => { A()[arg.name] = input.value; changed(); }); }
  else if (arg.type === "bool") { input = h("input", { type: "checkbox", checked: val === undefined ? !!arg.default : !!val }); input.addEventListener("change", () => { A()[arg.name] = input.checked; changed(); }); }
  else {
    input = h("input", { type: arg.type === "int" || arg.type === "float" ? "number" : "text", step: arg.type === "int" ? "1" : "any", value: val === undefined ? "" : (typeof val === "object" ? JSON.stringify(val) : val), placeholder: arg.default == null ? (arg.required ? "required" : "") : "default " + arg.default });
    input.addEventListener("input", () => { if (input.value === "") delete A()[arg.name]; else A()[arg.name] = numberOrText(input.value, arg.type); changed(); });
  }
  mode.addEventListener("change", () => { if (mode.value === "ref") A()[arg.name] = avail[0].ref; else delete A()[arg.name]; changed(); redraw(); });
  return h("div", { class: "field" }, h("span", { class: "k" }, arg.name, arg.required ? h("span", { class: "bad" }, " *") : null, h("span", { class: "muted small" }, " " + arg.type)), mode, input);
}
function delayControl(step, avail) {
  const d = step.delay, mode = d == null ? "none" : (typeof d === "string" && d[0] === "$") ? "ref" : "sec";
  const sel = h("select", { class: "mini" }, h("option", { value: "none" }, "no delay"), h("option", { value: "sec" }, "wait seconds"), h("option", { value: "ref", disabled: !avail.length && mode !== "ref" }, "wait for a result"));
  sel.value = mode;
  let input = null;
  if (mode === "sec") { input = h("input", { type: "number", min: "0", step: "any", value: d }); input.addEventListener("input", () => { step.delay = input.value === "" ? 0 : Number(input.value); changed(); }); }
  if (mode === "ref") { input = h("select", {}, avail.map((a) => h("option", { value: a.ref }, a.text))); if (!avail.some((a) => a.ref === d)) input.prepend(h("option", { value: d }, d)); input.value = d; input.addEventListener("change", () => { step.delay = input.value; changed(); }); }
  sel.addEventListener("change", () => { if (sel.value === "none") delete step.delay; else if (sel.value === "sec") step.delay = 1; else step.delay = avail[0].ref; changed(); redraw(); });
  return h("div", { class: "field" }, h("span", { class: "k" }, "Start"), sel, input || h("span", {}));
}
function outputControl(step) {
  const input = h("input", { type: "text", maxlength: 30, value: step.output || "", placeholder: "name it to use it in a later step" });
  input.addEventListener("input", () => { const v = input.value.replace(/[^A-Za-z0-9_]/g, ""); if (v !== input.value) input.value = v; if (v) step.output = v; else delete step.output; changed(); });
  input.addEventListener("change", redraw);
  return h("div", { class: "field" }, h("span", { class: "k" }, "Result name"), h("span", {}), input);
}

function actionBody(s, path, avail) {
  const comps = SEQ.setup.components || [], info = compInfo(s.component), action = info && info.actions.find((a) => a.name === s.action);
  const compSel = h("select", {}, h("option", { value: "" }, "Choose a component…"), comps.map((c) => h("option", { value: c.name }, c.title + " (" + c.name + ")")));
  if (s.component && !comps.some((c) => c.name === s.component)) compSel.append(h("option", { value: s.component }, s.component + " (missing)"));
  compSel.value = s.component || "";
  compSel.addEventListener("change", () => { s.component = compSel.value; const i = compInfo(s.component); s.action = i && i.actions[0] ? i.actions[0].name : ""; delete s.args; changed(); redraw(); });
  const actSel = h("select", {}, info ? info.actions.map((a) => h("option", { value: a.name, title: a.doc }, a.name)) : [], s.action && !action ? h("option", { value: s.action }, s.action) : null);
  actSel.value = s.action || "";
  actSel.addEventListener("change", () => { s.action = actSel.value; delete s.args; changed(); redraw(); });
  const body = [h("div", { class: "field" }, h("span", { class: "k" }, "Component"), compSel, actSel)];
  if (action && action.doc) body.push(h("div", { class: "muted small", style: "margin:-2px 0 4px" }, action.doc));
  if (action) for (const a of action.args) body.push(argRow(s, a, avail));
  else if (s.component) {
    const raw = h("input", { type: "text", value: JSON.stringify(s.args || {}), placeholder: "{}" });
    raw.addEventListener("input", () => { try { s.args = JSON.parse(raw.value || "{}"); raw.className = ""; changed(); } catch (e) { raw.className = "bad"; } });
    body.push(h("div", { class: "field" }, h("span", { class: "k" }, "Arguments"), h("span", { class: "muted small" }, "as JSON"), raw));
  }
  body.push(delayControl(s, avail), outputControl(s));
  return body;
}
function soundBody(s, path, avail) {
  const items = Array.isArray(s.sound) ? s.sound : [s.sound], banks = SEQ.sounds.banks;
  const setItems = (list) => { s.sound = list.length === 1 ? list[0] : list; changed(); redraw(); };
  const rows = items.map((item, i) => {
    const text = String(item || ""), [bank, ...rest] = text.split("/"), file = rest.join("/");
    if (text[0] === "$") { const t = h("input", { type: "text", value: text }); t.addEventListener("input", () => { items[i] = t.value; s.sound = items.length === 1 ? items[0] : items; changed(); }); return h("div", { class: "field" }, h("span", { class: "k" }, i ? "then" : "Sound"), t); }
    const bankSel = h("select", {}, h("option", { value: "" }, "Choose a bank…"), banks.map((b) => h("option", { value: b.name }, b.name)));
    if (bank && !banks.some((b) => b.name === bank)) bankSel.append(h("option", { value: bank }, bank + " (missing)"));
    bankSel.value = bank;
    const known = (banks.find((b) => b.name === bank) || { sounds: [] }).sounds;
    const fileSel = h("select", {}, h("option", { value: "" }, "next sound in the bank"), known.map((x) => h("option", { value: x.file }, x.file)));
    if (file && !known.some((x) => x.file === file)) fileSel.append(h("option", { value: file }, file + " (missing)"));
    fileSel.value = file;
    bankSel.addEventListener("change", () => { items[i] = bankSel.value; setItems(items); });
    fileSel.addEventListener("change", () => { items[i] = bank + (fileSel.value ? "/" + fileSel.value : ""); setItems(items); });
    return h("div", { class: "field" }, h("span", { class: "k" }, items.length > 1 ? (i ? "then" : "first") : "Sound"), bankSel, h("span", { class: "row", style: "flex-wrap:nowrap;gap:6px" }, fileSel,
      items.length > 1 ? h("button", { class: "sm ghost", title: "Remove this sound", on: { click: () => { items.splice(i, 1); setItems(items); } } }, "✕") : null));
  });
  const block = h("input", { type: "checkbox", checked: !!s.block }); block.addEventListener("change", () => { if (block.checked) s.block = true; else delete s.block; changed(); });
  return [...rows, h("div", { class: "field" }, h("span", { class: "k" }), h("button", { class: "sm ghost", on: { click: () => { items.push(banks[0] ? banks[0].name : ""); setItems(items); } } }, "+ Play another after it"), h("span", {})),
    h("div", { class: "field" }, h("span", { class: "k" }, "Wait"), h("label", { class: "row" }, block, "wait until the sound has finished before the next step"), h("span", {})),
    delayControl(s, avail), outputControl(s)];
}
function parallelBody(s, path, avail) {
  s.parallel = s.parallel || [];
  return [h("div", { class: "muted small" }, "These steps all start together. The next step waits until the last one finishes."), stepList(s.parallel, path), delayControl(s, avail)];
}
function stepCard(list, i, path) {
  const s = list[i], kind = stepKind(s), label = labelOf(path), avail = availAll(path);
  const move = (d) => () => { const j = i + d; if (j < 0 || j >= list.length) return; [list[i], list[j]] = [list[j], list[i]]; changed(); redraw(); };
  const msg = h("div", { class: "msgs" });
  const title = { action: "Component action", sound: "Play sound", parallel: "Run together" }[kind];
  const card = h("div", { class: "step" });
  SEQ.slots[label] = { card, msg };
  const ctl = (text, tip, fn, off) => h("button", { class: "sm ghost", title: tip, disabled: !!off, on: { click: fn } }, text);
  card.append(h("div", { class: "sh" }, h("span", { class: "num" }, label), h("b", {}, title), h("span", { class: "grow" }),
    kind === "parallel" ? null : ctl("▶", "Run just this step", () => guard(async () => { await api("POST", "sequences/run", { steps: [clone(s)] }); toast("Running this step…"); setTimeout(poll, 300); })),
    ctl("↑", "Move up", move(-1), i === 0), ctl("↓", "Move down", move(1), i === list.length - 1),
    ctl("⧉", "Duplicate", () => { const c = clone(s); delete c.output; list.splice(i + 1, 0, c); changed(); redraw(); }),
    ctl("✕", "Remove", () => { list.splice(i, 1); changed(); redraw(); })));
  card.append(h("div", { class: "sb" }, ...(kind === "sound" ? soundBody(s, path, avail) : kind === "parallel" ? parallelBody(s, path, avail) : actionBody(s, path, avail))), msg);
  return card;
}
function stepList(list, path) {
  const add = (kind) => () => { list.push(newStep(kind)); changed(); redraw(); };
  return h("div", { class: "steps" }, list.map((_, i) => stepCard(list, i, path.concat(i))),
    h("div", { class: "row addrow" }, h("button", { class: "sm", on: { click: add("action") } }, "+ Component action"), h("button", { class: "sm", on: { click: add("sound") } }, "+ Sound"),
      path.length < 2 ? h("button", { class: "sm", on: { click: add("parallel") } }, "+ Run together") : null));
}

async function sequencesView(arg) {
  await catalog();
  SEQ.setup = await api("GET", "setup");
  try { SEQ.sounds = await api("GET", "sounds"); } catch (e) { SEQ.sounds = { banks: [] }; }
  const names = Object.keys(SEQ.setup.sequences);
  if (arg && arg !== SEQ.name && !SEQ.isNew && !(SEQ.name && seqDirty())) { if (SEQ.setup.sequences[arg]) loadSeq(arg); }
  else if (!SEQ.name || (!SEQ.isNew && !SEQ.setup.sequences[SEQ.name])) { if (names.length) loadSeq(names[0]); else { SEQ.name = null; SEQ.steps = []; SEQ.saved = "[]"; } }
  else if (!seqDirty()) loadSeq(SEQ.name);
  const listBox = h("div", { class: "scroll" }), editor = h("div", { class: "card fill", style: "flex:1;min-width:0" });
  const drawList = () => listBox.replaceChildren(...[...names, ...(SEQ.isNew ? [SEQ.name] : [])].map((n) => h("div", { class: "item link" + (n === SEQ.name ? " on" : ""), on: { click: () => guard(async () => {
      if (n !== SEQ.name && seqDirty() && !(await ask("Leave this sequence?", "You have changes that are not saved. They will be discarded.", "Discard", true))) return;
      if (n !== SEQ.name) { SEQ.isNew = false; loadSeq(n); } go("sequences/" + enc(n)); }) } }, h("span", { class: "name" }, n, n === SEQ.name && seqDirty() ? h("span", { class: "badge run" }, "unsaved") : null))));
  const newSeq = () => guard(async () => {
    if (seqDirty() && !(await ask("Leave this sequence?", "You have changes that are not saved. They will be discarded.", "Discard", true))) return;
    const r = await form("New sequence", "", "Create", [{ name: "name", label: "Name", value: "" }]); if (!r) return;
    const n = r.name.trim(); if (!n) return;
    if (names.includes(n)) throw new Error("There is already a sequence called " + n + ".");
    SEQ.name = n; SEQ.isNew = true; SEQ.steps = []; SEQ.saved = "[]"; SEQ.findings = []; SEQ.raw = null; SEQ.model = null; SEQ.sync = null; SEQ.view = "timeline"; TL.sel = null; changed(); go("sequences/" + enc(n)); render(); });
  const buttons = h("div", { class: "row" }), loose = h("div", { class: "msgs" });
  SEQ.ui.loose = loose;
  const draw = () => {
    SEQ.slots = {};
    drawList();
    if (!SEQ.name) { editor.replaceChildren(h("div", { class: "head" }, h("h2", {}, "Sequences")), h("div", { class: "body muted" }, "There are no sequences yet. Make one with “+ New sequence”.")); return; }
    const body = h("div", { class: "scroll", style: "padding:10px 12px" });
    if (SEQ.raw) {
      const area = h("textarea", { class: "yaml", spellcheck: "false" }); area.value = SEQ.raw.text;
      area.addEventListener("input", () => { SEQ.raw.text = area.value; });
      body.append(...[h("p", { class: "muted small", style: "margin:0 0 8px" }, "The steps as YAML. Copy it to share a sequence, or paste one here to import it."), area, SEQ.raw.error ? h("div", { class: "bad" }, SEQ.raw.error) : null,
        h("div", { class: "row", style: "margin-top:8px" }, h("button", { class: "primary", on: { click: () => guard(async () => { try { SEQ.steps = (await api("POST", "sequences/from_yaml", { text: SEQ.raw.text })).steps; SEQ.raw = null; SEQ.model = null; SEQ.sync = null; TL.sel = null; changed(); draw(); } catch (e) { SEQ.raw.error = e.message; draw(); } }) } }, "Use this"),
          h("button", { on: { click: () => { SEQ.raw = null; draw(); } } }, "Back to the editor"))].filter(Boolean));
    } else {
      let tl = null;
      if (SEQ.view === "timeline") { if (SEQ.steps.length || SEQ.model) tl = timelineBox(); }
      if (tl) body.append(tl);
      else if (SEQ.view === "timeline" && !SEQ.steps.length) { SEQ.sync = null; body.append(timelineChooser()); }
      else {
        SEQ.sync = null;
        if (SEQ.view === "timeline") body.append(h("p", { class: "muted small", style: "margin:0 0 8px" }, "This sequence uses something the timeline cannot draw (a hand-written delay, several sound steps…), so its steps are shown here."));
        body.append(stepList(SEQ.steps, []));
      }
    }
    editor.replaceChildren(h("div", { class: "head" }, h("div", { class: "row" }, h("h2", {}, SEQ.name), SEQ.isNew ? h("span", { class: "badge run" }, "new") : null), buttons), loose, body);
    applyFindings(); drawButtons();
  };
  const drawButtons = () => {
    const errors = seqErrors(), dirty = seqDirty(), busy = !!(S.busy || S.playing);
    const b = (text, cls, fn, off, tip) => h("button", { class: "sm " + (cls || ""), disabled: !!off, title: tip || "", on: { click: () => guard(fn) } }, text);
    buttons.replaceChildren(...[
      errors ? h("span", { class: "bad small" }, errors + (errors === 1 ? " problem" : " problems")) : null,
      b("▶ Run", "", async () => { await api("POST", "sequences/run", { steps: SEQ.steps }); toast("Running (not saved)…"); setTimeout(poll, 300); }, errors || busy || !SEQ.steps.length, errors ? "Fix the problems first" : "Try these steps, saved or not"),
      b("■ Stop", "", async () => { await api("POST", "stop"); setTimeout(poll, 300); }),
      b(SEQ.view === "timeline" ? "Steps" : "Timeline", "ghost", async () => { SEQ.view = SEQ.view === "timeline" ? "steps" : "timeline"; SEQ.model = null; SEQ.sync = null; TL.sel = null; draw(); }),
      b("YAML", "ghost", async () => { SEQ.raw = { text: (await api("POST", "sequences/to_yaml", { steps: SEQ.steps })).text }; draw(); }),
      SEQ.isNew ? null : b("Duplicate", "ghost", async () => {
        const r = await form("Duplicate sequence", "", "Create a copy", [{ name: "name", label: "Name of the copy", value: SEQ.name + " 2" }]); if (!r) return;
        const n = r.name.trim(); if (!n || names.includes(n)) throw new Error("Choose a name that is not used yet.");
        const steps = clone(SEQ.steps); SEQ.name = n; SEQ.isNew = true; SEQ.steps = steps; SEQ.saved = "[]"; SEQ.model = null; SEQ.sync = null; TL.sel = null; changed(); go("sequences/" + enc(n)); render(); }),
      SEQ.isNew ? null : b("Rename", "ghost", async () => {
        const r = await form("Rename sequence", "Activators that play it follow.", "Rename", [{ name: "new_name", label: "New name", value: SEQ.name }]);
        if (!r || r.new_name.trim() === SEQ.name) return;
        if (seqDirty()) throw new Error("Save or discard your changes first.");
        toast("Renaming and reloading…"); const res = await api("POST", "sequences/rename", { name: SEQ.name, new_name: r.new_name }); SEQ.name = r.new_name.trim(); toast(res.message, "good"); await poll(); go("sequences/" + enc(SEQ.name)); render(); }),
      b("Delete", "ghost", async () => {
        if (!(await ask("Delete " + SEQ.name + "?", SEQ.isNew ? "It was never saved." : "It is removed from the config (the config keeps a .bak copy).", "Delete", true))) return;
        if (SEQ.isNew) { SEQ.name = null; SEQ.isNew = false; SEQ.steps = []; SEQ.saved = "[]"; go("sequences"); render(); return; }
        toast("Deleting and reloading…"); const res = await api("POST", "sequences/delete", { name: SEQ.name }); SEQ.name = null; toast(res.message, "good"); await poll(); go("sequences"); render(); }),
      b("Revert", "ghost", async () => { if (SEQ.isNew) return; loadSeq(SEQ.name); draw(); }, !dirty || SEQ.isNew),
      b("Save and reload", "primary", async () => {
        toast("Saving and reloading the machine…");
        const res = SEQ.isNew ? await api("POST", "sequences", { name: SEQ.name, steps: SEQ.steps }) : await api("PUT", "sequences/" + enc(SEQ.name), { steps: SEQ.steps, stamp: SEQ.stamp });
        SEQ.saved = JSON.stringify(SEQ.steps); SEQ.isNew = false; SEQ.stamp = null; toast(res.message, "good"); await poll(); render(); }, !dirty || errors, errors ? "Fix the problems first" : "")].filter(Boolean));
  };
  SEQ.ui.draw = draw; SEQ.ui.buttons = () => { drawButtons(); drawList(); };
  draw();
  return h("div", { style: "display:contents" }, h("div", { class: "pagehead" }, h("h1", {}, "Sequences"), h("p", {}, "A sequence is the list of steps a machine runs when it is triggered.")),
    h("div", { class: "cols" }, h("div", { class: "card fill", style: "width:220px;flex:none" }, h("div", { class: "head" }, h("h2", {}, "Sequences"), h("button", { class: "sm", on: { click: newSeq } }, "+ New")), listBox), editor));
}
function loadSeq(name) {
  SEQ.name = name; SEQ.isNew = false;
  SEQ.model = null; SEQ.sync = null; SEQ.view = "timeline"; TL.sel = null; SEQ.stamp = SEQ.setup.stamp; SEQ.steps = clone(SEQ.setup.sequences[name] || []); SEQ.saved = JSON.stringify(SEQ.steps); SEQ.findings = []; SEQ.raw = null;
  clearTimeout(SEQ.timer); SEQ.timer = setTimeout(runCheck, 50);
}
window.addEventListener("beforeunload", (e) => { if (SEQ.name && seqDirty()) { e.preventDefault(); e.returnValue = ""; } });
"""

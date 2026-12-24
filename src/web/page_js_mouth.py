"""The mouth editor in the Sound Manager: the bars of a sound's mouth track, and a face that moves with them.

The sound plays in the browser (Web Audio, so pausing and skipping are exact), not on the machine. The track is a
list of 0 (shut) to 1 (wide open), one every `step` seconds; it is edited by dragging across the bars, or by
dragging the face's jaw up or down at the moment shown."""
MOUTH_JS = r"""
// ---------- mouth editor ----------
const MOUTH_DROP = 46, MOUTH_DRAG = 130;      // how far the drawn jaw opens, and the pixels of drag from shut to wide
const MOUTH_FACE = `<svg viewBox="0 0 200 240" role="img" aria-label="Mouth preview">
<path d="M100 22c42 0 62 34 62 78 0 22-5 36-12 50H50c-7-14-12-28-12-50 0-44 20-78 62-78z" fill="#aab1c0"/>
<ellipse cx="74" cy="90" rx="10" ry="6" fill="#4a5163"/><ellipse cx="126" cy="90" rx="10" ry="6" fill="#4a5163"/>
<path d="M100 96l8 28h-16z" fill="#969eaf"/>
<rect class="cavity" x="62" y="146" width="76" height="3" fill="#2a1418"/>
<g class="jaw"><path d="M50 149h100c-6 30-27 50-50 50s-44-20-50-50z" fill="#9ca4b5"/></g>
</svg>`;

const MOUTH_HELP = (step) => [
  ["Playing and moving around", [
    "Play and Pause, or Space. The sound plays in your browser, not on the machine.",
    "Click or drag on the time bar to go to that point. It shows the time you are pointing at.",
    "Skip back or forward 1 s or 0.5 s. The arrow keys move 0.5 s, or 1 s with Shift.",
    "\u2039 and \u203a move one bar (" + step + " s)."]],
  ["Changing the mouth", [
    "Drag the face down to open the mouth, or up to close it, at the moment shown.",
    "\u201cDrag changes\u201d sets how much of the sound a drag on the face covers. The shaded strip on the bars shows it.",
    "Or drag across the bars to draw the movement. A taller bar is a wider mouth; the dim bars are how loud the sound is."]],
  ["Keeping it", [
    "Undo takes back one drag at a time. Use loudness replaces the whole track with one that follows how loud the sound is.",
    "Save keeps the track. Close asks first if there is something unsaved; leaving the page does not, so save before you do.",
    "To try it on the machine, save and press Lip-sync beside the sound."]],
];
async function openMouth(box, bank, file) {
  const query = "bank=" + enc(bank) + "&file=" + enc(file);
  const data = await api("GET", "mouth?" + query);
  const levels = data.levels.slice(), hist = [], step = data.step, canvas = h("canvas", {});
  if (!levels.length) for (let i = 0; i < Math.ceil(data.seconds / step); i++) levels.push(0);
  const length = Math.max(data.seconds, step);
  let ctx = null, buffer = null, source = null, startedAt = 0, pos = 0, saved = JSON.stringify(levels);

  const face = h("div", { class: "mouthface", title: "Drag down to open the mouth, up to close it" });
  face.innerHTML = MOUTH_FACE;
  const cavity = face.querySelector(".cavity"), jaw = face.querySelector(".jaw");
  const openText = h("div", { class: "muted small" }), clock = h("div", { class: "mouthclock" });
  const brush = h("select", { title: "How much of the sound a drag on the face changes, from the moment shown" },
    [["0.05", "0.05 s"], ["0.1", "0.1 s"], ["0.25", "0.25 s"], ["0.5", "0.5 s"]].map(([v, t]) => h("option", { value: v }, t)));
  brush.value = "0.1";
  const playButton = h("button", { class: "primary", on: { click: () => guard(async () => source ? pause() : play()) } });
  const span = () => Math.max(1, Math.round(Number(brush.value) / step));

  const now = () => {
    if (!source) return pos;
    const late = ctx.outputLatency || ctx.baseLatency || 0;         // what is heard is a little behind the clock
    return Math.min(length, Math.max(pos, pos + ctx.currentTime - startedAt - late));
  };
  const indexAt = (t) => Math.max(0, Math.min(levels.length - 1, Math.floor(t / step + 1e-6)));
  function draw() {
    const t = now(), i = indexAt(t), level = t >= length && source ? 0 : levels[i] || 0;
    cavity.setAttribute("height", 3 + level * MOUTH_DROP);
    jaw.setAttribute("transform", "translate(0 " + level * MOUTH_DROP + ")");
    openText.textContent = "Open " + Math.round(level * 100) + "%";
    clock.textContent = t.toFixed(2) + " / " + length.toFixed(2) + " s";
    playButton.textContent = source ? "❚❚ Pause" : "▶ Play";
    marker.style.left = t / length * 100 + "%";
    const w = canvas.clientWidth * devicePixelRatio, ht = canvas.clientHeight * devicePixelRatio;
    if (canvas.width !== w || canvas.height !== ht) { canvas.width = w; canvas.height = ht; }
    const c = canvas.getContext("2d"), n = levels.length, bw = w / n;
    c.clearRect(0, 0, w, ht);
    if (!source) { c.fillStyle = "rgba(255,255,255,.09)"; c.fillRect(i * bw, 0, Math.min(n - i, span()) * bw, ht); }    // what a drag on the face changes
    for (let k = 0; k < data.loudness.length; k++) { c.fillStyle = "#2d3548"; const v = data.loudness[k]; c.fillRect(k * bw, ht * (1 - v), Math.max(1, bw - 1), ht * v); }
    for (let k = 0; k < n; k++) { const v = levels[k] || 0; c.fillStyle = "#6fcf97"; c.fillRect(k * bw, ht * (1 - v), Math.max(1, bw - 1), ht * v); }
    c.fillStyle = "#fff"; c.fillRect(Math.min(w - 2, t / length * w), 0, 2, ht);
  }

  // -- playing --
  function halt() { if (!source) return; const s = source; source = null; s.onended = null; try { s.stop(); } catch (e) {} }
  function pause() { pos = now(); halt(); draw(); }
  async function play() {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    await ctx.resume();
    if (!buffer) {
      const r = await fetch("/api/sounds/file?" + query);
      if (!r.ok) throw new Error("Could not load the sound (" + r.status + ").");
      try { buffer = await ctx.decodeAudioData(await r.arrayBuffer()); } catch (e) { throw new Error("This browser cannot play " + file + "."); }
    }
    halt();
    if (pos >= Math.min(length, buffer.duration) - 0.01) pos = 0;
    source = ctx.createBufferSource(); source.buffer = buffer; source.connect(ctx.destination);
    source.onended = () => { source = null; pos = length; draw(); };
    startedAt = ctx.currentTime; source.start(0, pos);
    tick();
  }
  function tick() {
    if (!canvas.isConnected) { halt(); return; }
    draw(); if (source) requestAnimationFrame(tick);
  }
  async function seek(t) {
    const playing = !!source; halt();
    pos = Math.max(0, Math.min(length, Math.round(t / step) * step));
    if (playing && pos < length) await play(); else draw();
  }
  const skip = (by) => guard(() => seek(now() + by));
  const move = (label, by, title) => h("button", { title, on: { click: () => skip(by) } }, label);

  // -- editing --
  const remember = () => hist.push(levels.slice());
  const set = (from, count, v) => { for (let k = from; k < Math.min(levels.length, from + count); k++) levels[k] = v; };
  const snap = (v) => Math.round(Math.max(0, Math.min(1, v)) * 20) / 20;
  let drag = null;           // on the face
  face.addEventListener("pointerdown", (e) => {
    e.preventDefault(); editor.focus({ preventScroll: true }); pause(); remember();
    const i = indexAt(pos >= length ? length - step : pos);
    drag = { y: e.clientY, i, from: levels[i] || 0 }; face.setPointerCapture(e.pointerId);
  });
  face.addEventListener("pointermove", (e) => { if (drag) { set(drag.i, span(), snap(drag.from + (e.clientY - drag.y) / MOUTH_DRAG)); draw(); } });
  for (const k of ["pointerup", "pointercancel"]) face.addEventListener(k, () => { drag = null; });

  let painting = false;      // on the bars
  const paint = (e) => {
    const r = canvas.getBoundingClientRect(), i = Math.floor((e.clientX - r.left) / r.width * levels.length);
    if (i >= 0 && i < levels.length) { levels[i] = snap(1 - (e.clientY - r.top) / r.height); if (!source) pos = i * step; draw(); }
  };
  canvas.addEventListener("pointerdown", (e) => { remember(); painting = true; canvas.setPointerCapture(e.pointerId); paint(e); });
  canvas.addEventListener("pointermove", (e) => { if (painting) paint(e); });
  for (const k of ["pointerup", "pointercancel"]) canvas.addEventListener(k, () => { painting = false; });

  const marker = h("i", { class: "mouthat" }), hover = h("i", { class: "mouthhover" });
  const ruler = h("div", { class: "mouthruler" }, marker, hover);
  for (let s = 0, every = Math.max(1, Math.ceil(length / 15)); s < length; s += every) ruler.append(h("span", { style: "left:" + s / length * 100 + "%" }, s + " s"));
  let scrubbing = false;
  const scrub = (e) => { const r = ruler.getBoundingClientRect(); guard(() => seek((e.clientX - r.left) / r.width * length)); };
  ruler.addEventListener("pointerdown", (e) => { scrubbing = true; ruler.setPointerCapture(e.pointerId); scrub(e); });
  ruler.addEventListener("pointermove", (e) => { if (scrubbing) scrub(e); });
  for (const k of ["pointerup", "pointercancel"]) ruler.addEventListener(k, () => { scrubbing = false; });
  ruler.addEventListener("pointermove", (e) => {          // where a click would go
    const r = ruler.getBoundingClientRect(), share = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    hover.style.left = share * 100 + "%"; hover.textContent = (share * length).toFixed(2) + " s";
    hover.classList.toggle("end", share > 0.85);
  });

  brush.addEventListener("change", () => { draw(); editor.focus({ preventScroll: true }); });
  // Space and the arrows work the editor even with one of its buttons focused; a button would otherwise take Space
  const ours = (e) => !/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && $("#modal").className !== "on"
    && (e.target.tagName !== "BUTTON" || editor.contains(e.target));
  const keyUp = (e) => { if (canvas.isConnected && e.key === " " && ours(e)) e.preventDefault(); };     // Firefox clicks on release
  const key = (e) => {
    if (!canvas.isConnected) { unlisten(); halt(); return; }
    if (!ours(e)) return;
    if (e.key === " ") { e.preventDefault(); guard(async () => source ? pause() : play()); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); skip((e.key === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 1 : 0.5)); }
  };
  const unlisten = () => { document.removeEventListener("keydown", key); document.removeEventListener("keyup", keyUp); };
  document.addEventListener("keydown", key); document.addEventListener("keyup", keyUp);

  const close = () => guard(async () => {
    if (JSON.stringify(levels) !== saved && !(await ask("Close without saving?", "Your changes to this mouth track will be lost.", "Discard", true))) return;
    halt(); unlisten(); box.replaceChildren();
  });
  const editor = h("div", { class: "card mouthcard", tabindex: "-1", style: "margin-bottom:0" },
    h("div", { class: "head" }, h("h2", {}, "Mouth movements: " + file), h("span", { class: "row" },
      helpButton("Using the mouth editor", MOUTH_HELP(step), () => editor.focus({ preventScroll: true })), h("button", { class: "sm ghost", on: { click: close } }, "Close"))),
    h("div", { class: "mouthedit" },
      h("div", { class: "mouthside" }, face, openText, h("label", { class: "row small muted" }, "Drag changes", brush)),
      h("div", { class: "mouthmain" },
        h("div", { class: "small mouthhint" }, "▼ Click or drag on the time bar to move to that point"), ruler, canvas,
        h("div", { class: "row mouthmove" }, move("−1 s", -1, "Back 1 second"), move("−0.5 s", -0.5, "Back half a second"), move("‹", -step, "Back one bar"), playButton,
          move("›", step, "Forward one bar"), move("+0.5 s", 0.5, "Forward half a second"), move("+1 s", 1, "Forward 1 second"), clock),
        h("div", { class: "row", style: "margin-top:8px" },
          h("button", { on: { click: () => { if (hist.length) { levels.splice(0, levels.length, ...hist.pop()); draw(); } } } }, "Undo"),
          h("button", { on: { click: () => { remember(); data.loudness.forEach((v, i) => { levels[i] = v; }); draw(); } } }, "Use loudness"),
          h("button", { class: "primary", on: { click: () => guard(async () => { await api("PUT", "mouth?" + query, { levels }); saved = JSON.stringify(levels); toast("Mouth track saved.", "good"); }) } }, "Save")))));
  box.replaceChildren(editor);
  draw(); box.scrollIntoView();
  editor.focus({ preventScroll: true });       // so that Space plays at once, not the button that opened this
}
"""

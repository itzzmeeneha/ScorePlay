import { audio } from "./sound.js";
import { call, onStage, WEB } from "./backend.js";
import { Player } from "./player.js";
import { Score, toolkit } from "./score.js";
import { PageView, pageUrl } from "./page.js";
import { Cursor } from "./cursor.js";
import { Keys } from "./keys.js";
import { DYN, INSTRUMENTS } from "./words.js";

const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const store = {
  get(k, d) { try { return JSON.parse(localStorage["uc." + k]) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage["uc." + k] = JSON.stringify(v); } catch { /* private window */ } },
};
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const api = (url, opt = {}) => call("api/pieces" + url, opt);
let toastTimer;
const toast = msg => { const t = $("#toast"); t.textContent = msg; t.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidden = true, 5500); };
const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { console.error(e); toast(e.message); } };

const player = new Player(), clean = new Score($("#score")), original = new PageView($("#score"));
let score = clean;
const cursor = new Cursor();
let piece = null, panel = null, selected = null, waiting = null, loopBars = null, selectedBar = 0, bigScan = false, scanPage = 1;
const prefs = { names: "always", style: "letter", side: "both", paper: "white", focus: false, zoom: 54, keys: true, view: "page", line: true, ...store.get("prefs", {}) };
const keys = new Keys($("#keys"), p => pressed(p, 80), p => audio.synth?.noteOff(keyChannel(), p));

// ----------------------------------------------------------------- the shelf
const HERO = [["E", "", 5], ["D", "♯", 5], ["E", "", 5], ["D", "♯", 5], ["E", "", 5], ["B", "", 4], ["D", "", 5], ["C", "", 5], ["A", "", 4]];
let spin = 0;
function hero() {
  const gap = 17, top = 62, NSX = "http://www.w3.org/2000/svg", pos = s => "CDEFGAB".indexOf(s);
  const y = (s, o) => top + 4 * gap - (pos(s) + o * 7 - (pos("E") + 28)) * gap / 2;
  const midi = (s, a, o) => 12 * (o + 1) + [0, 2, 4, 5, 7, 9, 11][pos(s)] + (a ? 1 : 0);
  const svg = document.createElementNS(NSX, "svg");
  svg.setAttribute("viewBox", "0 22 1200 158");
  svg.style.overflow = "visible";
  let h = "";
  for (let i = 0; i < 5; i++) h += `<line x1="-3000" x2="4200" y1="${top + i * gap}" y2="${top + i * gap}" stroke="var(--ink)" stroke-width="1.3"/>`;
  h += `<text x="40" y="${top + gap * 3.95}" font-size="112" font-family="Apple Symbols,Noto Music" fill="var(--ink)">𝄞</text>`;
  svg.innerHTML = h;
  HERO.forEach(([s, a, o], i) => {
    const x = 190 + i * 110, cy = y(s, o), up = cy > top + 2 * gap, g = document.createElementNS(NSX, "g");
    g.setAttribute("class", "n"); g.setAttribute("tabindex", 0); g.setAttribute("role", "button"); g.setAttribute("aria-label", `Play ${s}${a}`);
    const sx = up ? x + 10.5 : x - 10.5;
    g.innerHTML = `<rect x="${x - 40}" y="20" width="104" height="165" fill="transparent"/>` +
      (a ? `<text x="${x - 36}" y="${cy + 9}" font-size="30" font-family="Apple Symbols,Noto Music" fill="var(--ink)">♯</text>` : "") +
      `<line x1="${sx}" x2="${sx}" y1="${cy}" y2="${cy + (up ? -56 : 56)}" stroke="var(--ink)" stroke-width="2"/>` +
      `<ellipse class="head" cx="${x}" cy="${cy}" rx="11.5" ry="8" transform="rotate(-20 ${x} ${cy})" fill="var(--ink)"/>` +
      `<rect class="bub" x="${x + 16}" y="${cy - 13}" width="${a ? 38 : 27}" height="26" rx="13" fill="var(--right)"/>` +
      `<text x="${x + 16 + (a ? 19 : 13.5)}" y="${cy + 6}" text-anchor="middle" font-size="17" font-weight="700" fill="#fff">${s}${a}</text>`;
    const hit = guard(async () => {
      $("#vinyl").style.rotate = (spin += 34) + "deg";
      g.classList.add("on"); keys.light(new Map([[midi(s, a, o), { label: s + a }]]));
      setTimeout(() => { g.classList.remove("on"); if ($("#reader").hidden) keys.light(new Map()); }, 450);
      await audio.quick(midi(s, a, o), 74, 0, .8);
    });
    g.addEventListener("pointerdown", hit);
    g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); hit(); } });
    svg.append(g);
  });
  $("#hero-staff").replaceChildren(svg);
}

function family(m) {                        // colour and picture for a cover
  const p = m.parts?.[0];
  if (!p) return ["#8b8472", null];
  if (m.parts.length === 1 && p.drums) return ["#a9a08a", "drum"];
  if (m.parts.length > 1) return m.parts.some(x => x.program >= 40 && x.program < 52) ? ["#8a4630", "violin"] : ["#6f6a4e", "vinyl"];
  if (p.program >= 24 && p.program < 40) return ["#b98a4e", "guitar"];
  if (p.program >= 40 && p.program < 52) return ["#8a4630", "violin"];
  if (p.program >= 56 && p.program < 80) return ["#5d6b68", "sax"];
  if (p.program >= 16 && p.program < 24) return ["#7a5a3c", "accordion"];
  return [["#b7b09b", "#8f9488", "#a88f6a"][[...(m.id || "")].reduce((a, c) => a + c.charCodeAt(0), 0) % 3], "keys"];
}

let poll;
async function shelf() {
  clearTimeout(poll);
  const list = await api("");
  const covers = list.map(m => {
    const [c, pic] = family(m), ok = m.status === "ready";
    const face = make("button", { className: "face" });
    face.append(make("div", { className: "plate" }, make("b", { textContent: m.title }), make("span", { textContent: m.composer || "" })));
    if (ok && m.upgrading) face.append(make("div", { className: "state", textContent: "Matching the notes to your original page. You can already play it." }));
    else if (ok && pic) face.append(make("img", { className: "pic", src: `static/art/${pic}.png`, alt: "" }));
    else {
      const text = m.status === "failed" ? m.error : m.status === "waiting" ? "Waiting to be read" : m.page ? `${m.stage === "checking" ? "Double-checking" : "Reading"} page ${m.page} of ${m.pages}. Each page is read three times, so allow two to three minutes.` : "Preparing pages";
      const s = make("div", { className: "state", textContent: text });
      if (m.status !== "failed") {
        const i = make("i"); i.style.width = (m.pages ? Math.max(6, (m.page - .5) / m.pages * 100) : 4) + "%";
        s.append(make("div", { className: "bar" }, i));
      }
      face.append(s);
    }
    face.onclick = guard(async () => { if (ok) await open(m.id); });
    const del = make("button", { textContent: "Remove" });
    del.onclick = guard(async () => {
      if (del.textContent === "Remove") { del.textContent = "Remove for good?"; setTimeout(() => del.textContent = "Remove", 4000); return; }
      await api("/" + m.id, { method: "DELETE" }); await shelf();
    });
    const mins = Math.round(m.minutes || 0);
    const cover = make("article", { className: "cover" }, face, make("div", { className: "foot" }, make("span", { textContent: (mins ? `${mins} min practised` : ok ? "Not practised yet" : "") + (m.published ? ", public" : "") }), ...(m.public ? [] : [del])));
    cover.style.setProperty("--c", m.status === "failed" ? "#7c3524" : c);
    return cover;
  });
  $("#covers").replaceChildren(...(covers.length ? covers : [make("p", { textContent: "Nothing here yet. Add a file above to begin." })]));
  if (list.some(m => m.status === "waiting" || m.status === "reading" || m.upgrading)) poll = setTimeout(() => !$("#home").hidden && shelf().catch(() => {}), 2500);
}

async function add(files) {
  for (const f of files) {
    try {
      const m = await api("", { method: "POST", file: f });
      if (m.status === "ready" && files.length === 1) return await open(m.id);
      await shelf();
      if (m.status !== "ready") toast(`Reading “${m.title}”. Open it from the shelf when it's done.`);
    } catch (e) { toast(`${f.name}: ${e.message}`); }
  }
}
$("#choose").onclick = () => $("#file").click();
$("#file").onchange = e => { const f = [...e.target.files]; e.target.value = ""; add(f); };
for (const t of ["dragenter", "dragover"]) document.addEventListener(t, e => { e.preventDefault(); $("#drop").classList.add("over"); });
for (const t of ["dragleave", "drop"]) document.addEventListener(t, e => { e.preventDefault(); if (t === "drop" || !e.relatedTarget) $("#drop").classList.remove("over"); });
document.addEventListener("drop", e => { if (!$("#home").hidden) add([...e.dataTransfer.files]); });

// ---------------------------------------------------------------- the reader
async function open(id, keep = false) {
  const data = await api("/" + id + (keep ? "" : "?open=1"));
  if (!data.show) return toast("This piece isn't ready yet.");
  player.pause();
  piece = data;
  if (!keep) {
    Object.assign(player, { pos: 0, rate: 1, loop: null, hand: 0, mix: {}, faster: false });
    loopBars = null; selected = null; selectedBar = 0; scanPage = 1; lastBar = -1; stepLit = false;
    stopWait();
    $("#speed").value = 100; $$("#hands button").forEach(b => b.classList.toggle("on", b.dataset.hand === "0"));
    $("#loop").classList.remove("on"); $("#felt em").style.display = "none";
    piece = null; talk = []; openMark = null; exRun++; showPanel(null); piece = data;
  }
  $("#home").hidden = true; $("#reader").hidden = $("#controls").hidden = false;
  $("#title").textContent = data.meta.title; $("#composer").textContent = data.meta.composer;
  document.title = data.meta.title + " · Scoreplay";
  const credit = data.meta.public && data.meta.credit ? data.meta.credit + ". " : "", note = credit + (data.meta.public ? data.meta.scanned ? "Read from the page by AI, so trust the page over the bubbles." : "" : data.meta.notice || "");
  $("#notice").hidden = !note; $("#notice").textContent = note;
  $("#warn").hidden = !data.show.warnings.length; $("#warn").textContent = data.show.warnings.length;
  player.load(data.show);
  $("#hands").hidden = !data.show.parts.some(p => p.staves === 2);
  const drumsOnly = data.show.parts.every(p => p.drums);
  $("#wait").hidden = drumsOnly;
  if (drumsOnly) keys.pads([...new Map(data.show.events.map(e => [e.p, e.label]))].sort((a, b) => a[0] - b[0]));
  else {
    const ps = data.show.events.filter(e => !isDrum(e.part)).map(e => e.p);
    keys.piano(Math.min(...ps, 60), Math.max(...ps, 72));
  }
  if (!keep) $("#scroll").scrollTop = 0;
  await redraw();
  if (keep && loopBars) setLoop(...loopBars);
  if (panel) showPanel(panel);
}
const isDrum = id => piece?.show.parts.find(p => p.id === id)?.drums;
const keyChannel = () => {
  if (!piece) return 0;
  const p = piece.show.parts.find(x => !x.drums) || piece.show.parts[0];
  return player.chan[p.id + "1"];
};

// Drawings never overlap: a new one waits for the one before it.
let drawing = Promise.resolve();
function redraw() { return drawing = drawing.catch(() => {}).then(() => piece && drawNow()); }
async function drawNow() {
  applyPrefs();
  score = piece.layout && prefs.view === "page" ? original : clean;
  $("#views").hidden = !piece.layout;
  $$("#views button").forEach(b => b.classList.toggle("on", b.dataset.view === (score === original ? "page" : "clean")));
  score.zoom = prefs.zoom; score.style = prefs.style;
  await score.draw(piece.xml, piece.show, prefs.names !== "off", piece);
  marks();
  if (selected) score.host.querySelector("#" + CSS.escape(selected))?.classList.add("sel");
  score.sys = null; score.lit = null;
  cursor.reset(score, piece.show, player.events);
  if (waiting) showNeed(); else frame(player.pos);
}
function marks() { if (score.bars?.[0]?.isConnected) score.overlay({ loop: loopBars, tricky: piece.meta.tricky, bad: panel === "fix" ? piece.show.warnings.map(w => w.m) : [] }); }
function applyPrefs() {
  document.documentElement.dataset.paper = prefs.paper;
  $("#score").className = `names-${prefs.names} ${prefs.side === "right" ? "hide-l" : prefs.side === "left" ? "hide-r" : ""} ${prefs.focus ? "focus" : ""} ${piece?.layout && prefs.view === "page" ? "paged" : ""} ${prefs.line ? "" : "noline"}`;
  document.body.classList.toggle("nokeys", !prefs.keys && !$("#reader").hidden);
  store.set("prefs", prefs);
}

let lastBar = -1, stepLit = false;
function frame(t) {
  if (!piece) return;
  const s = piece.show, bar = s.bars.findLast(b => b.t <= t + .012) || s.bars[0];
  const ids = new Set(), lit = new Map();
  if (player.playing || stepLit) for (const e of player.events) {
    if (e.t > t + .012) break;
    if (e.end + .15 < t) continue;
    if (!player.heard(e)) continue;
    for (const [id, a, b] of e.ids) if (a <= t + .012 && t < Math.max(b, a + .12)) ids.add(id);
    if (t < Math.max(e.end, e.t + .1)) lit.set(e.p, { left: e.staff === 2, label: e.label });
  }
  score.light(ids); keys.light(lit);
  $("#felt i").style.width = t / s.length * 100 + "%";
  $("#felt").setAttribute("aria-valuenow", Math.round(t / s.length * 100));
  score.here(bar.m);
  if (cursor.score === score && score.bars?.[0]?.isConnected) cursor.move(t);
  const bpm = (s.tempo.findLast(x => x.t <= t + .01) || s.tempo[0]).bpm;
  $("#bpm").textContent = Math.round(bpm * player.rate); $("#pct").textContent = Math.round(player.rate * 100) + "%";
  $("#weight").style.left = (player.rate * 100 - 20) / 1.3 + "%";
  if (!waiting) {
    const lv = s.levels.findLast(x => x.t <= t + .01);
    $("#now").textContent = `Bar ${s.measures[bar.m].number}` + (lv ? ` · ${lv.name}, ${DYN[lv.name] || ""}` : "");
  }
  if (bar.m !== lastBar) { lastBar = bar.m; if (panel !== "fix") selectedBar = bar.m; follow(bar.m); }
}
function follow(m) {
  const sys = score.bars?.[m]?.closest(".system"); if (!sys) return;
  const r = sys.getBoundingClientRect(), v = $("#scroll").getBoundingClientRect();
  if (r.top < v.top + 22 || r.bottom > v.bottom - 26) $("#scroll").scrollBy({ top: r.top - v.top - Math.max(34, Math.min(90, (v.height - r.height) / 2)), behavior: player.playing && !document.hidden ? "smooth" : "instant" });
}

player.onframe = t => frame(t);
player.onstate = () => {
  $("#play").classList.toggle("playing", player.playing);
  $("#play").classList.toggle("busy", !!player.starting);
  if (player.playing) stepLit = false;
  if (piece && !player.playing && score.bars) frame(player.pos);
};
player.onerror = () => toast("The instruments could not load. Reload the page and try again.");
player.onrate = r => { $("#speed").value = Math.round(r * 100); };
const step = guard(async dir => {
  player.pause();
  if (waiting) return;
  const i = player.stepIndex(dir);
  if (i < 0) return;
  const s = player.steps[i];
  player.pos = s.t + .001; stepLit = true; frame(player.pos);
  await player.sound(s.notes.filter(e => player.heard(e)));
});

$("#play").onclick = () => { if (waiting) stopWait(); player.toggle(); };
$("#prev").onclick = () => step(-1);
$("#next").onclick = () => step(1);
$("#speed").oninput = e => { player.setRate(e.target.value / 100); frame(player.pos); };
$("#metro").onclick = e => e.currentTarget.classList.toggle("on", player.metro = !player.metro);
$("#count").onclick = e => e.currentTarget.classList.toggle("on", player.countIn = !player.countIn);
$$("#hands button").forEach(b => b.onclick = () => {
  player.hand = +b.dataset.hand;
  $$("#hands button").forEach(x => x.classList.toggle("on", x === b));
  if (waiting) startWait(); else frame(player.pos);
});
const scrub = e => {
  const r = $("#felt").getBoundingClientRect();
  stepLit = false;
  player.seek(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * piece.show.length);
  if (waiting) startWait();
};
$("#felt").addEventListener("pointerdown", e => { if (piece) { $("#felt").setPointerCapture(e.pointerId); scrub(e); } });
$("#felt").addEventListener("pointermove", e => { if (piece && e.buttons) scrub(e); });
$("#felt").addEventListener("keydown", e => { if (!piece) return; if (e.key === "Home") player.seek(0); if (e.key === "End") player.seek(piece.show.length - .1); });
$("#back").onclick = guard(async () => {
  savePractice(); player.pause(); stopWait(); showPanel(null); piece = null;
  $("#reader").hidden = $("#controls").hidden = true; $("#home").hidden = false; $("#pop").hidden = true;
  document.title = "Scoreplay"; $("#felt i").style.width = 0; $("#felt em").style.display = "none";
  keys.piano(); document.body.classList.remove("nokeys");
  if (audio.synth) audio.synth.programChange(0, 0);
  await shelf();
});

// ---- clicking on the page
$("#score").addEventListener("click", guard(async e => {
  $("#pop").hidden = true;
  const note = e.target.closest(".note[id]"), rest = e.target.closest(".rest[id]");
  if (panel === "fix" && (note || rest)) return select((note || rest).id);
  if (note && score.show.info[note.id]) {
    const ev = player.events.find(x => x.ids.some(y => y[0] === note.id));
    if (!ev) return;
    const t = ev.ids.find(y => y[0] === note.id)[1];
    if (player.playing) return player.seek(t);
    player.pos = t + .001; stepLit = true; frame(player.pos);
    if (waiting) startWait();
    await player.sound([ev]);
    return;
  }
  const bar = barAt(e.clientX, e.clientY);
  if (bar < 0) return;
  selectedBar = bar;
  if (panel === "fix" || panel === "ai") showPanel(panel);
  if (panel === "ai") return;
  if (e.shiftKey && loopBars) return setLoop(Math.min(loopBars[0], bar), Math.max(loopBars[1], bar));
  barMenu(bar, e.clientX, e.clientY);
}));
function barAt(x, y) {
  return score.bars.findIndex((_, i) => {
    const b = score.barBox(i); if (!b) return false;
    const p = b.page.getBoundingClientRect();
    return x >= p.left + b.x && x <= p.left + b.x + b.w && y >= p.top + b.y - 20 && y <= p.top + b.y + b.h + 20;
  });
}
function barMenu(i, x, y) {
  const pop = $("#pop"), tricky = piece.meta.tricky.includes(i);
  const item = (t, f) => make("button", { textContent: t, onclick: guard(async () => { pop.hidden = true; await f(); }) });
  pop.replaceChildren(make("b", { textContent: "Bar " + piece.show.measures[i].number }),
    item("Play from here", () => {
      const b = piece.show.bars.find(v => v.m === i); if (!b) return;
      if (player.loop && (b.t < player.loop[0] || b.t >= player.loop[1])) clearLoop();
      if (waiting) stopWait();
      player.seek(b.t); return player.play();
    }),
    item("Loop this bar", () => setLoop(i, i)),
    ...(loopBars ? [item("Stretch loop to here", () => setLoop(Math.min(loopBars[0], i), Math.max(loopBars[1], i))), item("Stop looping", clearLoop)] : []),
    item(tricky ? "Rub out pencil ring" : "Ring as tricky", async () => {
      const t = new Set(piece.meta.tricky); tricky ? t.delete(i) : t.add(i);
      piece.meta = await api("/" + piece.meta.id, { method: "PATCH", json: { tricky: [...t] } });
      marks(); if (panel === "loop") showPanel("loop");
    }));
  pop.hidden = false;
  pop.style.left = Math.min(x, innerWidth - pop.offsetWidth - 10) + "px"; pop.style.top = Math.min(y + 8, innerHeight - pop.offsetHeight - 10) + "px";
}
document.addEventListener("pointerdown", e => { if (!e.target.closest("#pop,#score")) $("#pop").hidden = true; });

function setLoop(a, b) {
  const bars = piece.show.bars;
  const i = bars.findIndex(x => x.m === a); if (i < 0) return;
  let j = i; while (j + 1 < bars.length && bars[j].m !== b) j++;
  if (bars[j].m !== b) return toast("Those bars are never played one after the other.");
  loopBars = [a, b]; player.loop = [bars[i].t, bars[j].e];
  $("#loop").classList.add("on");
  const em = $("#felt em");
  em.style.display = "block"; em.style.left = player.loop[0] / piece.show.length * 100 + "%"; em.style.width = (player.loop[1] - player.loop[0]) / piece.show.length * 100 + "%";
  if (player.playing) player.seek(player.loop[0]); else { player.pos = player.loop[0]; stepLit = false; frame(player.pos); }
  if (waiting) startWait();
  marks();
  if (panel === "loop") showPanel("loop");
}
function clearLoop() { loopBars = null; player.loop = null; $("#loop").classList.remove("on"); $("#felt em").style.display = "none"; marks(); if (panel === "loop") showPanel("loop"); }

// ---- wait for me: the music moves on when you play the right notes
$("#wait").onclick = guard(async () => { if (waiting) return stopWait(); await player.prepare(); await midiIn(); startWait(); });
function startWait() {
  player.pause();
  const usable = player.steps.map(s => ({ t: s.t, all: s.notes, need: s.notes.filter(e => !isDrum(e.part) && player.heard(e)) }))
    .filter(s => s.need.length && (!player.loop || s.t >= player.loop[0] - .01 && s.t < player.loop[1] - .02));
  let steps = usable.filter(s => s.t >= player.pos - .02);
  if (!steps.length) steps = usable;
  if (!steps.length) { stopWait(); return toast("There is nothing for you to play with these settings."); }
  waiting = { steps, i: 0, hit: new Set(), missed: 0 };
  $("#wait").classList.add("on"); showNeed();
}
function stopWait() { waiting = null; $("#wait").classList.remove("on"); keys.need(new Set()); $$("#score .need").forEach(n => n.classList.remove("need")); }
const wanted = s => [...new Set(s.need.map(e => e.label))].join(" ");
function showNeed() {
  const s = waiting.steps[waiting.i];
  stepLit = false; player.pos = s.t; frame(s.t);
  keys.need(new Set(s.need.map(e => e.p)));
  $$("#score .need").forEach(n => n.classList.remove("need"));
  s.need.forEach(e => score.map[e.ids[0]?.[0]]?.classList.add("need"));
  $("#now").textContent = "Your turn: " + wanted(s);
}
const pressed = guard(async (p, v) => {
  const drums = piece && piece.show.parts.every(x => x.drums);
  await audio.start();
  if (piece && !player.playing) await player.prepare();
  audio.synth.noteOn(drums ? 9 : keyChannel(), p, v);
  if (drums) setTimeout(() => audio.synth.noteOff(9, p), 300);
  keys.keys[p]?.classList.add("on"); setTimeout(() => !keys.lit.has(p) && keys.keys[p]?.classList.remove("on"), 220);
  if (!waiting) return;
  const s = waiting.steps[waiting.i];
  if (!s.need.some(e => e.p === p)) { waiting.missed++; $("#now").textContent = "Not that one. Looking for " + wanted(s); return; }
  waiting.hit.add(p);
  if (!s.need.every(e => waiting.hit.has(e.p))) return;
  const others = s.all.filter(e => !s.need.includes(e));
  if (others.length) player.sound(others, .4);
  waiting.hit.clear(); waiting.i++;
  if (waiting.i < waiting.steps.length) return showNeed();
  const miss = waiting.missed;
  player.pos = player.loop ? player.loop[0] : 0;
  stopWait(); frame(player.pos);
  toast(miss ? `You got to the end with ${miss} wrong ${miss === 1 ? "note" : "notes"}.` : "You got to the end without a wrong note.");
});
let midi = null;
async function midiIn() {
  if (midi) return;
  try {
    midi = await navigator.requestMIDIAccess();
    const hook = () => {
      for (const i of midi.inputs.values()) i.onmidimessage = ({ data: [st, n, v] }) => {
        const k = st & 0xf0;
        if (k === 0x90 && v) pressed(n, v); else if (k === 0x80 || k === 0x90) audio.synth?.noteOff(keyChannel(), n);
      };
    };
    midi.onstatechange = hook; hook();
    toast(midi.inputs.size ? "Listening to your MIDI keyboard." : "Play the green keys on screen, or plug in a MIDI keyboard.");
  } catch { toast("Play the green keys on screen. (A MIDI keyboard needs Chrome and your permission.)"); }
}

// ------------------------------------------------------------------- panels
$$("[data-panel]").forEach(b => b.onclick = () => showPanel(panel === b.dataset.panel ? null : b.dataset.panel));
function seg(options, value, pick) {
  const box = make("div", { className: "seg" });
  for (const [v, t] of options) {
    const b = make("button", { textContent: t, className: v === value ? "on" : "" });
    b.onclick = guard(async () => { [...box.children].forEach(x => x.classList.toggle("on", x === b)); await pick(v); });
    box.append(b);
  }
  return box;
}
const check = (text, on, fn) => { const i = make("input", { type: "checkbox", checked: on }); i.onchange = () => fn(i.checked); return make("label", { className: "check" }, i, make("span", { textContent: text })); };
const h3 = t => make("h3", { textContent: t });
const para = t => make("p", { textContent: t });
const TITLES = { publish: "Publish", ai: "Ask and check", names: "Note names", view: "Reading", sound: "Instruments", marks: "What the marks mean", fix: "Fix notes", loop: "Loop" };

function showPanel(name) {
  const was = panel, box = $("#panel");
  panel = name;
  $$("[data-panel]").forEach(b => b.id !== "loop" && b.classList.toggle("on", b.dataset.panel === name));
  box.hidden = !name;
  if (name) {
    const x = make("button", { className: "x", textContent: "×", title: "Close", onclick: () => showPanel(null) });
    const top = was === name ? box.scrollTop : 0;
    box.replaceChildren(make("h2", {}, make("span", { textContent: TITLES[name] }), x), ...PANELS[name]());
    box.scrollTop = top;
  }
  if (name !== "fix" && selected) { selected = null; $$("#score .sel").forEach(n => n.classList.remove("sel")); }
  if (!piece || !score.bars) return;
  if (!was === !name) marks();       // opening or closing changes the width, which redraws
  else if (was === "fix" || name === "fix") setTimeout(() => piece && marks(), 400);
}
const PANELS = {
  names: () => [
    h3("Show the bubbles"), seg([["always", "Always"], ["play", "Only as they play"], ["off", "Hide"]], prefs.names, v => { const re = (prefs.names === "off") !== (v === "off"); prefs.names = v; applyPrefs(); if (re) return redraw(); }),
    h3("For"), seg([["both", "Both hands"], ["right", "Right"], ["left", "Left"]], prefs.side, v => { prefs.side = v; applyPrefs(); }),
    h3("Written as"), seg([["letter", "C, F#"], ["octave", "C4, F#4"], ["solfege", "Do, Fa#"]], prefs.style, v => { prefs.style = v; applyPrefs(); score.style = v; return redraw(); }),
    para("Blue is the right hand, orange the left, purple a singer or another instrument. A dashed bubble could not be matched to a printed note, so check it. Once you know a passage, switch to “Only as they play” and test yourself."),
  ],
  view: () => {
    const size = make("input", { type: "range", min: 30, max: 80, value: prefs.zoom, ariaLabel: "Size of the music" });
    size.onchange = guard(() => { prefs.zoom = +size.value; return redraw(); });
    return [check("Focus on one line. The rest fades until you reach it.", prefs.focus, v => { prefs.focus = v; applyPrefs(); frame(player.pos); }),
      check("Show the moving line", prefs.line, v => { prefs.line = v; applyPrefs(); frame(player.pos); }),
      check("Show the keyboard", prefs.keys, v => { prefs.keys = v; applyPrefs(); }),
      h3("Size of the music"), make("div", { className: "row" }, size),
      h3("Paper"), seg([["white", "White"], ["mint", "Mint"], ["peach", "Peach"], ["night", "Night"]], prefs.paper, v => { prefs.paper = v; applyPrefs(); })];
  },
  sound: () => {
    const boxes = piece.show.parts.map(p => {
      const mix = player.mix[p.id] ||= { vol: .85, mute: false, solo: false };
      const sel = make("select", { ariaLabel: "Instrument for " + p.name }), cur = p.drums ? -1 : p.program;
      if (!INSTRUMENTS.some(i => i[1] === cur)) sel.append(new Option("As written", cur));
      INSTRUMENTS.forEach(([n, v]) => sel.append(new Option(n, v)));
      sel.value = cur;
      sel.onchange = guard(async () => { await api("/" + piece.meta.id, { method: "PATCH", json: { instruments: { ...piece.meta.instruments, [p.id]: +sel.value } } }); await open(piece.meta.id, true); });
      const vol = make("input", { type: "range", min: 0, max: 1, step: .01, value: mix.vol, ariaLabel: "Volume of " + p.name });
      vol.oninput = () => { mix.vol = +vol.value; if (audio.synth) for (let s = 1; s <= p.staves; s++) audio.synth.controllerChange(player.chan[p.id + s], 7, Math.round(mix.vol * 120)); };
      const btn = (k, t) => { const b = make("button", { textContent: t, className: mix[k] ? "on" : "" }); b.onclick = () => { b.classList.toggle("on", mix[k] = !mix[k]); frame(player.pos); }; return b; };
      return make("div", { className: "partbox" }, make("b", { textContent: p.name }), make("div", { className: "row" }, sel), make("div", { className: "row" }, vol), make("div", { className: "seg" }, btn("mute", "Mute"), btn("solo", "Solo")));
    });
    return [para("If a scanned part sounds like the wrong instrument, choose the right one here. “Drum kit” reads the staff as drums."), ...boxes];
  },
  marks: marksPanel,
  loop: () => {
    const n = piece.show.measures.length, [a, b] = loopBars || [0, Math.min(3, n - 1)];
    const num = (v, l) => { const s = make("select", { ariaLabel: l }); piece.show.measures.forEach((m, i) => s.append(new Option(m.number, i))); s.value = v; return s; };
    const from = num(a, "First bar"), to = num(b, "Last bar");
    const lim = x => +x.value;
    const go = make("button", { className: "act", textContent: loopBars ? "Update loop" : "Loop these bars", onclick: () => setLoop(Math.min(lim(from), lim(to)), Math.max(lim(from), lim(to))) });
    const off = make("button", { className: "act", textContent: "Stop looping", onclick: clearLoop });
    const ringed = piece.meta.tricky.filter(i => piece.show.measures[i]);
    return [make("div", { className: "row" }, "Bars", from, "to", to), make("div", { className: "seg" }, go, ...(loopBars ? [off] : [])),
      check("Get 5% faster each time round, up to full speed", player.faster, v => { player.faster = v; if (v && player.rate >= 1) { player.setRate(.6); $("#speed").value = 60; frame(player.pos); } }),
      ...(ringed.length ? [h3("Tricky bars"), seg(ringed.map(i => [i, "Bar " + piece.show.measures[i].number]), null, i => setLoop(i, i))] : []),
      para("Numbers match the ones printed above the bars. You can also click a bar, then shift-click another.")];
  },
  fix: fixPanel,
  ai: aiPanel,
  publish: publishPanel,
};

// --------------------------------------------------------------- publishing
const SITE = "https://itzzmeeneha.github.io/ScorePlay/";
let pub = { allowed: false }, pubTimer;
async function pubState() { if (WEB) return; pub = await api2("api/publish"); $("#publish").hidden = !pub.allowed; $("#ownsite").hidden = !pub.allowed; }
function publishPanel() {
  const m = piece.meta, out = [], on = !!m.published;
  const go = guard(async body => { piece.meta = await api(`/${m.id}/publish`, { method: "POST", json: body }); await pubState(); showPanel("publish"); });
  if (pub.busy) { out.push(para("Updating the website. This can take a minute or two.")); }
  else if (pub.error) out.push(para(pub.error));
  else if (pub.done) out.push(para("Sent to the website. It appears there within a few minutes."));
  if (on) out.push(para("This piece is public: anyone can see its pages, hear it and download it. Changes you make here stay private until you update it."));
  else out.push(para("This piece is private. Publishing lets anyone in the world see its pages, hear it and download it. Copies people save can't be taken back."));
  const credit = make("input", { type: "text", value: m.credit || "", placeholder: "Composer, edition and licence", ariaLabel: "Credit", maxLength: 200 });
  credit.onkeydown = e => e.stopPropagation();
  const may = make("input", { type: "checkbox" }), send = make("button", { className: "act", textContent: on ? "Update the public copy" : "Publish to website", disabled: true });
  may.onchange = () => send.disabled = !may.checked || pub.busy;
  send.onclick = () => go({ on: true, may_share: may.checked, credit: credit.value });
  out.push(h3("Credit shown with it"), make("div", { className: "row" }, credit),
    make("label", { className: "check" }, may, make("span", { textContent: "I am allowed to share this: it is out of copyright in this edition, I wrote it, or its licence permits it." })),
    make("div", { className: "seg" }, send, ...(on ? [make("button", { className: "act", textContent: "Take it off the website", disabled: pub.busy, onclick: () => go({ on: false }) })] : [])));
  if (on) out.push(h3("Website"), make("a", { href: SITE, target: "_blank", rel: "noopener", textContent: "Open the public website" }));
  if (pub.busy) { clearTimeout(pubTimer); pubTimer = setTimeout(guard(async () => { await pubState(); if (panel === "publish" && piece) showPanel("publish"); }), 2500); }
  return out;
}

// ---------------------------------------------------------------- questions
let talk = [], aiState = null, asking = false;
function askBox() {
  const input = make("input", { type: "text", placeholder: "Ask about music or this piece", ariaLabel: "Your question", maxLength: 300 });
  const go = make("button", { className: "act", textContent: "Ask" });
  const send = guard(async q => {
    q = q.trim();
    if (!q || asking) return;
    asking = true;
    const entry = { q, a: null, piece: piece.meta.id };
    talk.push(entry); talk = talk.slice(-12);
    showPanel("ai");
    try {
      Object.assign(entry, await api2("api/ask", { q, piece: piece.meta.id, bar: selectedBar, history: talk.filter(t => t.answer && t.piece === piece.meta.id).slice(-3).map(t => ({ q: t.q, a: t.answer })) }));
    } catch (e) { entry.answer = e.message; entry.source = "none"; }
    asking = false;
    if (panel === "ai" && piece) showPanel("ai");
  });
  input.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") send(input.value); };
  go.onclick = () => send(input.value);
  const list = make("div", { className: "talk", ariaLive: "polite" });
  for (const t of talk) {
    const a = make("div", { className: "a " + (t.source || "") }, t.answer || "Thinking");
    if (t.source === "ai") a.append(make("small", { textContent: "Written by this Mac's AI. It can be wrong." }));
    const extra = make("div", { className: "seg" });
    if (t.piece === piece.meta.id) for (const i of (t.bars || []).slice(0, 8)) if (piece.show.measures[i]) extra.append(make("button", { textContent: "Bar " + piece.show.measures[i].number, onclick: () => goBar(i) }));
    if (t.example) extra.append(make("button", { textContent: "Hear an example", onclick: () => { openMark = t.example; showPanel("marks"); } }));
    if (extra.children.length) a.append(extra);
    list.append(make("div", { className: "q", textContent: t.q }), a);
  }
  const out = [list, make("div", { className: "row askrow" }, input, go)];
  if (!talk.length) {
    const s = make("div", { className: "seg" });
    for (const q of ["Explain this bar", "What key is this piece in?", "Which bars are hardest?", "How do I count this bar?", "What is a perfect cadence?", "Notes of Ebm7"]) s.append(make("button", { textContent: q, onclick: () => send(q) }));
    out.push(s);
  }
  if (aiState === null) { aiState = ""; api2("api/ask").then(d => { aiState = d.state; if (panel === "ai" && piece && !asking) showPanel("ai"); }).catch(() => {}); }
  if (aiState === "off") out.push(para("Facts and theory are worked out exactly. For open questions, turn on Apple Intelligence in System Settings: it is free and stays on this Mac."));
  setTimeout(() => { if (document.activeElement === document.body && talk.length) input.focus({ preventScroll: true }); list.scrollTop = list.scrollHeight; });
  return out;
}
const api2 = (url, body) => call(url, body ? { method: "POST", json: body } : {});

// -------------------------------------------------------- marks, by example
const ALIAS = { sf: "sfz", fz: "sfz", sffz: "sfz", rf: "sfz", rfz: "sfz", sfp: "fp", sfpp: "fp", ffff: "fff", pppp: "ppp", spiccato: "staccatissimo", "wavy-line": "trill-mark" };
let openMark = null, allMarks = null, markFilter = "", showAll = false, exKit = null, exTimer;
const EX = {};
function marksPanel() {
  const here = [...new Set(piece.show.terms.map(t => ALIAS[t] || t))], box = make("div", { className: "marklist" });
  let order = showAll && allMarks ? allMarks.map(m => m.name) : here;
  const info = n => allMarks?.find(m => m.name === n);
  if (!allMarks) api2("api/examples").then(d => { allMarks = d; if (panel === "marks" && piece) showPanel("marks"); }).catch(() => {});
  if (openMark && !order.includes(openMark)) order = [openMark, ...order];
  for (const n of order) if (info(n) && (!markFilter || (n + info(n).sign + info(n).text).toLowerCase().includes(markFilter))) box.append(markCard(n, info(n)));
  const out = [seg([["here", "In this piece"], ["all", "All marks"]], showAll ? "all" : "here", v => { showAll = v === "all"; markFilter = ""; showPanel("marks"); })];
  if (showAll) {
    const f = make("input", { type: "text", placeholder: "Find a mark", value: markFilter, ariaLabel: "Find a mark" });
    f.onkeydown = e => e.stopPropagation();
    f.oninput = () => { markFilter = f.value.toLowerCase(); box.querySelectorAll(".mark").forEach(c => c.hidden = !c.dataset.text.includes(markFilter)); };
    out.push(make("div", { className: "row" }, f));
  }
  out.push(para(here.length || showAll ? "Open a mark, then hear the same notes without it and with it." : "No marks were found in this piece. See All marks."), box);
  return out;
}
function markCard(name, m) {
  const d = make("details", { className: "mark", open: openMark === name });
  d.dataset.text = ((m?.sign || name) + " " + (m?.text || "") + " " + name).toLowerCase();
  const sign = DYN[name] ? make("i", { textContent: name }) : m?.sign || name;
  d.append(make("summary", {}, make("b", {}, sign), make("span", { textContent: m?.text || "" })));
  const body = make("div");
  d.append(body);
  const fill = guard(async () => {
    if (body.children.length) return;
    body.append(para("Loading the example"));
    const ex = EX[name] ||= await api2("api/examples/" + encodeURIComponent(name));
    exKit ||= toolkit().then(() => new verovio.toolkit());
    const kit = await exKit;
    body.replaceChildren(make("p", { className: "tip", textContent: ex.tip }));
    for (const [key, label] of [["plain", "Without"], ["marked", "With"]]) {
      kit.setOptions({ scale: 34, pageWidth: 820, adjustPageHeight: true, adjustPageWidth: true, breaks: "none", header: "none", footer: "none", pageMarginTop: 30, pageMarginBottom: 30, pageMarginLeft: 10, pageMarginRight: 10, font: "Leland", spacingLinear: .22, mnumInterval: 0 });
      kit.loadData(ex[key].xml);
      const fig = make("div", { className: "exfig" });
      fig.innerHTML = kit.renderToSVG(1);
      const svg = fig.querySelector("svg"), w = parseFloat(svg.getAttribute("width")), h = parseFloat(svg.getAttribute("height"));
      svg.setAttribute("viewBox", `0 0 ${w} ${h}`); svg.removeAttribute("height"); svg.setAttribute("width", "100%"); svg.style.maxWidth = w * 1.15 + "px";
      body.append(make("div", { className: "exhead" }, make("button", { className: "act", textContent: "▶ " + label, onclick: () => playExample(ex[key], fig) })), fig);
    }
    const bars = Object.entries(piece.show.places || {}).filter(([t]) => (ALIAS[t] || t) === name).flatMap(([, v]) => v).filter(i => piece.show.bars.some(b => b.m === i));
    if (bars.length) {
      const s = make("div", { className: "seg" });
      bars.slice(0, 6).forEach(i => s.append(make("button", { textContent: "▶ Bar " + piece.show.measures[i].number, onclick: () => playBar(i) })));
      body.append(make("p", { className: "tip", textContent: "In your piece:" }), s);
    }
  });
  d.ontoggle = () => { if (d.open) { openMark = name; fill(); } else if (openMark === name) openMark = null; };
  if (d.open) { fill(); setTimeout(() => d.scrollIntoView({ block: "nearest" }), 80); }
  return d;
}
let exRun = 0;
const playExample = guard(async (part, fig) => {
  player.pause();
  const run = ++exRun;
  await audio.start();
  const wait = Math.max(0, player.stopped + .32 - audio.ctx.currentTime);
  if (wait) await new Promise(r => setTimeout(r, wait * 1000));
  if (run !== exRun) return;
  const ch = 15, s = audio.synth, t0 = audio.ctx.currentTime + .08;
  s.controllerChange(ch, 123, 0); s.controllerChange(ch, 64, 0); s.programChange(ch, 0); s.controllerChange(ch, 7, 102);
  for (const p of part.pedals) s.controllerChange(ch, 64, p.on ? 127 : 0, { time: t0 + p.t });
  for (const e of part.events) { s.noteOn(ch, e.p, e.v, { time: t0 + e.t }); s.noteOff(ch, e.p, { time: t0 + e.t + e.d }); }
  s.controllerChange(ch, 64, 0, { time: t0 + part.length + .3 });
  clearInterval(exTimer);
  document.querySelectorAll(".exfig .on").forEach(n => n.classList.remove("on"));
  exTimer = setInterval(() => {
    const t = audio.ctx.currentTime - t0;
    for (const e of part.events) for (const [id, a, b] of e.ids) fig.querySelector("#" + CSS.escape(id))?.classList.toggle("on", t >= a && t < Math.max(b, a + .1));
    if (t > part.length + .2 || run !== exRun) { clearInterval(exTimer); fig.querySelectorAll(".on").forEach(n => n.classList.remove("on")); }
  }, 40);
});
let barStop;
function playBar(i) {
  const b = piece.show.bars.find(v => v.m === i);
  if (waiting) stopWait();
  clearLoop();
  player.seek(b.t); follow(i);
  player.play();
  clearInterval(barStop);
  barStop = setInterval(() => { if (!piece || !player.playing && !player.starting) return clearInterval(barStop); if (player.pos >= b.e - .02 || player.pos < b.t - .2) { clearInterval(barStop); if (player.pos >= b.e - .02) player.pause(); } }, 30);
}

// ------------------------------------------------------------ the checker
const goBar = i => { selectedBar = i; const b = piece.show.bars.find(v => v.m === i); if (b && !player.playing) { player.pos = b.t; stepLit = false; frame(player.pos); } follow(i); showPanel("ai"); };
function aiPanel() {
  const out = [], meta = piece.meta, bars = piece.show.measures;
  const chips = list => { const s = make("div", { className: "seg" }); list.forEach(i => s.append(make("button", { textContent: "Bar " + bars[i].number, className: i === selectedBar ? "on" : "", onclick: () => goBar(i) }))); return s; };
  const barOf = id => score.show.info[id]?.m;
  const split = [...new Set(Object.keys(piece.marks || {}).filter(id => piece.marks[id][1]).map(barOf).filter(i => i !== undefined))].sort((a, b) => a - b);
  const voted = [...new Set(Object.keys(piece.marks || {}).filter(id => piece.marks[id][0]).map(barOf).filter(i => i !== undefined))].sort((a, b) => a - b);
  out.push(...askBox());
  if (!meta.scanned) return out;
  out.push(h3("Checking the reading"));
  if (meta.checking) { out.push(para(`Reading your pages twice more and comparing. Page ${meta.page || 1} of ${meta.pages || piece.pages}, two to three minutes each. You can keep playing.`)); watchCheck(); }
  else {
    const r = meta.report;
    if (meta.checked) out.push(para(r ? `Checked. ${r.bars.length} ${r.bars.length === 1 ? "bar was" : "bars were"} corrected by three readings agreeing, and ${r.rules} notes by tie rules.` + (r.kept ? ` ${r.kept} bars you edited were left alone.` : "") : "Read three times when you added it."));
    else if (!meta.public) out.push(para("Not checked yet. The checker reads every page twice more and lets the readings vote. Bars you corrected are left alone, and you can undo."));
    if (!meta.checked && !meta.public) out.push(make("button", { className: "act", textContent: "Check this piece", onclick: guard(async () => { await api(`/${meta.id}/check`, { method: "POST" }); Object.assign(piece.meta, { checking: true, page: 1 }); showPanel("ai"); }) }));
    if (meta.checked && piece.can_undo && r) out.push(make("button", { className: "act", textContent: "Undo the last change", onclick: () => change({ kind: "undo" }) }));
  }
  if (voted.length) out.push(h3("Corrected for you"), chips(voted));
  if (split.length) out.push(h3("Please compare these"), para("The readings disagreed here, so trust your page."), chips(split));
  if (split.includes(selectedBar)) out.push(make("button", { className: "act", textContent: "This bar is right", onclick: guard(async () => { await api(`/${meta.id}/looksright`, { method: "POST", json: { m: selectedBar } }); await open(meta.id, true); }) }));
  const doubts = Object.keys(piece.layout?.notes || {}).filter(id => piece.layout.notes[id][4] && score.show.info[id]);
  if (doubts.length) out.push(h3(`${doubts.length} notes with dashed bubbles`), para("In tests about 1 in 4 of these was really wrong. Go through them in Fix notes."));
  return out;
}
let checkTimer;
function watchCheck() {
  clearTimeout(checkTimer);
  checkTimer = setTimeout(guard(async () => {
    if (!piece) return;
    const m = (await api("")).find(x => x.id === piece.meta.id);
    if (!m) return;
    const done = piece.meta.checking && !m.checking;
    piece.meta = m;
    if (done) { if (!player.playing) await open(m.id, true); toast("The check is finished. See Music checker."); }
    if (panel === "ai" && !done) showPanel("ai"); else if (m.checking) watchCheck();
  }), 4000);
}

// -------------------------------------------------------------- correcting
const hearNote = i => audio.quick(i.p, 80, isDrum(i.part) ? 9 : player.chan[i.part + i.staff] ?? 0, .6).catch(() => {});
function select(id) {
  selected = id;
  $$("#score .sel").forEach(n => n.classList.remove("sel"));
  const n = score.host.querySelector("#" + CSS.escape(id)); n?.classList.add("sel");
  const bar = score.bars.indexOf(n?.closest(".measure")); if (bar >= 0) selectedBar = bar;
  const i = score.show.info[id];
  if (i) hearNote(i);
  showPanel("fix");
}
let editing = Promise.resolve();
const change = op => editing = editing.then(guard(async () => {
  const id = piece.meta.id;
  if (op.id) op.id = selected;
  const r = op.kind === "undo" ? await api(`/${id}/undo`, { method: "POST" }) : await api(`/${id}/edit`, { method: "POST", json: op });
  if (op.kind === "undo" && !r.ok) return toast("Nothing to undo.");
  if (op.id) selected = r.id || null;
  if (op.kind === "undo") selected = null;
  const top = $("#scroll").scrollTop;
  await open(id, true);
  $("#scroll").scrollTop = top;
  const i = score.show.info[selected];
  if (i && op.kind !== "length") hearNote(i);
}));
function fixPanel() {
  const out = [], i = selected && score.show.info[selected], rest = selected && !i;
  const grid = (...items) => {
    const g = make("div", { className: "fixgrid" });
    for (const [t, op, tip] of items) g.append(make("button", { textContent: t, title: tip || "", onclick: () => change(selected && !("m" in op) ? { ...op, id: selected } : { ...op }) }));
    return g;
  };
  const length = (t, v) => [t, { kind: "length", value: v }];
  if (!selected) out.push(para("Click any note or rest on the page to change it."));
  else {
    out.push(h3(rest ? "Rest selected" : `${i.label}${i.step ? i.oct : ""} selected`));
    if (!rest) out.push(grid(["↑ Higher", { kind: "step", by: 1 }], ["↓ Lower", { kind: "step", by: -1 }], ["+ Stack", { kind: "stack" }, "Add a note above, making a chord"], ["Delete", { kind: "delete" }]));
    if (rest || i.step) out.push(h3("Letter"), grid(...[..."CDEFGAB"].map(l => [l, { kind: "letter", value: l }])));
    if (i?.step) out.push(h3("Sharp or flat"), grid(["♭", { kind: "alter", value: -1 }], ["♮", { kind: "alter", value: 0 }], ["♯", { kind: "alter", value: 1 }]));
    out.push(h3("Length"), grid(length("Whole", 4), length("Half", 2), length("Quarter", 1), length("Eighth", .5), length("16th", .25), length("Half •", 3), length("Qtr •", 1.5), length("8th •", .75)));
  }
  const part = i?.part || piece.show.parts[0].id;
  out.push(h3(`Loudness from bar ${piece.show.measures[selectedBar]?.number ?? 1}`), grid(...["pp", "p", "mp", "mf", "f", "ff", "none"].map(v => [v === "none" ? "Clear" : v, { kind: "dynamic", m: selectedBar, part, value: v }])));
  out.push(h3("Other marks for this bar"), grid(...["cresc.", "dim.", "rit.", "pedal", "none"].map(v => [v === "none" ? "Clear" : v, { kind: "mark", m: selectedBar, part, value: v }])));
  const jump = (t, v, tip) => [t, { kind: "jump", m: selectedBar, value: v }, tip];
  out.push(h3("Jumps for this bar"), grid(jump("Segno", "segno", "The fancy S sign: where D.S. goes back to"), jump("D.S.", "dalsegno"), jump("To Coda", "tocoda"), jump("Coda", "coda"), jump("D.C.", "dacapo"), jump("Fine", "fine"), jump("Clear", "none")));
  const bpm = make("input", { type: "number", min: 20, max: 300, value: Math.round(piece.show.tempo[0]?.bpm || 100), ariaLabel: "Quarter notes per minute" });
  out.push(h3("Written tempo"), make("div", { className: "row" }, bpm, make("button", { className: "act", textContent: "Set tempo", onclick: () => change({ kind: "tempo", value: +bpm.value }) })));
  const save = make("a", { className: "act", textContent: "Save a copy", href: `api/pieces/${piece.meta.id}/download` });
  if (WEB) save.onclick = guard(async e => {
    e.preventDefault();
    const d = await api(`/${piece.meta.id}/download`), url = URL.createObjectURL(new Blob([d.xml], { type: "application/vnd.recordare.musicxml+xml" }));
    make("a", { href: url, download: d.name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  });
  save.style.cssText = "text-decoration:none;color:inherit;border-radius:6px;padding:.4em .75em";
  out.push(make("div", { className: "row" }, make("button", { className: "act", textContent: "Undo", disabled: !piece.can_undo, onclick: () => change({ kind: "undo" }) }), save));
  const doubts = Object.keys(piece.layout?.notes || {}).filter(id => piece.layout.notes[id][4] && score.show.info[id]);
  if (doubts.length) {
    const go = make("button", { className: "act", textContent: "Show the next one", onclick: () => { const id = doubts[(doubts.indexOf(selected) + 1) % doubts.length]; select(id); follow(score.show.info[id].m); } });
    out.push(h3(`${doubts.length} doubtful ${doubts.length === 1 ? "note" : "notes"}`), para("These could not be matched to a printed note. Some are fine: compare, then fix or delete."), go);
  }
  if (piece.show.warnings.length) {
    const l = make("div", { className: "badlist" });
    piece.show.warnings.slice(0, 40).forEach(w => l.append(make("button", { textContent: w.text, onclick: () => { selectedBar = w.m; follow(w.m); } })));
    out.push(h3("Bars that don't add up"), l);
  }
  if (piece.pages && piece.show.parts.length === 1 && piece.show.parts[0].staves === 1) {
    const many = make("select", { ariaLabel: "Staves that play together" });
    [2, 3, 4].forEach(n => many.append(new Option(n + " staves", n)));
    out.push(h3("Staves that should play together"), para("If several staves on your page sound at once but were read one after another, join them."),
      make("div", { className: "row" }, many, make("button", { className: "act", textContent: "Join", onclick: () => change({ kind: "regroup", value: +many.value }) })));
  }
  if (piece.pages && score === clean) {
    const src = k => pageUrl(piece.meta, k);
    const img = make("img", { className: "scan", src: src(scanPage), alt: "Your original page" }), v = make("div", { className: "scanview" + (bigScan ? " big" : "") }, img);
    img.onclick = () => v.classList.toggle("big", bigScan = !bigScan);
    out.push(h3("Your original, to compare"));
    if (piece.pages > 1) out.push(seg([...Array(piece.pages).keys()].map(k => [k + 1, String(k + 1)]), scanPage, k => { scanPage = k; img.src = src(k); }));
    out.push(v);
  }
  return out;
}

// --------------------------------------------------------- keyboard shortcuts
document.addEventListener("keydown", e => {
  if ($("#reader").hidden || !piece) return;
  const t = e.target, typing = t.isContentEditable || t.tagName === "SELECT" || t.tagName === "INPUT" && (t.type === "number" || t.type === "text");
  if (typing || t.type === "range" && e.key.startsWith("Arrow") || t.id === "felt" && e.key === "Home") return;
  if ((e.metaKey || e.ctrlKey) && e.key === "z" && panel === "fix") { e.preventDefault(); return change({ kind: "undo" }); }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === " ") {
    if ((t.tagName === "BUTTON" || t.type === "checkbox") && t.matches(":focus-visible")) return;
    e.preventDefault(); $("#play").click();
  } else if (panel === "fix" && selected) {
    const op = { ArrowUp: { kind: "step", by: 1 }, ArrowDown: { kind: "step", by: -1 }, Backspace: { kind: "delete" }, Delete: { kind: "delete" } }[e.key] || (/^[a-g]$/i.test(e.key) && { kind: "letter", value: e.key.toUpperCase() });
    if (op) { e.preventDefault(); change({ ...op, id: selected }); } else if (e.key === "Escape") showPanel(null);
  } else if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
  else if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
  else if (e.key === "Escape") { $("#pop").hidden = true; showPanel(null); }
});
const titleBox = $("#title");
titleBox.contentEditable = "plaintext-only"; titleBox.spellcheck = false; titleBox.title = "Click to rename";
titleBox.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === "Escape") { e.preventDefault(); titleBox.blur(); } });
titleBox.addEventListener("blur", guard(async () => {
  if (!piece) return;
  const name = titleBox.textContent.trim();
  if (name && name !== piece.meta.title) { piece.meta = await api("/" + piece.meta.id, { method: "PATCH", json: { title: name } }); document.title = name + " · Scoreplay"; }
  titleBox.textContent = piece.meta.title;
}));
let resizeTimer;
$$("#views button").forEach(b => b.onclick = guard(async () => { const a = anchor(); prefs.view = b.dataset.view; await redraw(); restore(a); if (panel) showPanel(panel); }));
function anchor() {            // the bar near the top of the view, and how far down it sits
  const top = $("#scroll").getBoundingClientRect().top;
  const i = (score.bars || []).findIndex(b => b.isConnected && b.getBoundingClientRect().bottom > top + 70);
  return i < 0 ? null : [i, score.bars[i].getBoundingClientRect().top - top];
}
function restore(a) {
  const b = a && score.bars?.[a[0]];
  if (!b) return;
  const box = $("#scroll");
  box.style.scrollBehavior = "auto";
  box.scrollTop += b.getBoundingClientRect().top - box.getBoundingClientRect().top - Math.max(-40, a[1]);
  box.style.scrollBehavior = "";
}
const refit = guard(async () => { if (!piece || !score.bars) return; const a = anchor(); await redraw(); restore(a); });
let drawnWidth = 0;
new ResizeObserver(([box]) => {
  const w = Math.round(box.contentRect.width);
  if (!w || Math.abs(w - drawnWidth) < 3) return;
  drawnWidth = w; clearTimeout(resizeTimer); resizeTimer = setTimeout(refit, 200);
}).observe($("#score"));

// ------------------------------------------------------------ practice time
let seconds = 0;
setInterval(() => { if (piece && (player.playing || waiting)) seconds += 5; if (seconds >= 60) savePractice(); }, 5000);
function savePractice() {
  if (!piece || seconds < 5) return;
  const s = seconds; seconds = 0;
  api("/" + piece.meta.id, { method: "PATCH", keepalive: true, json: { add_minutes: s / 60 } }).catch(() => seconds += s);
}
addEventListener("pagehide", savePractice);

applyPrefs();
hero(); keys.piano();
const here = new URLSearchParams(location.search);
if (!WEB) {
  pubState().catch(() => {});
  if (here.has("upload")) { $("#drop").classList.add("over"); setTimeout(() => $("#drop").classList.remove("over"), 1600); $("#drop").scrollIntoView({ block: "center" }); $("#choose").focus(); }
}
if (WEB) {
  if (here.has("owner")) { store.set("owner", here.get("owner") !== "0"); history.replaceState(null, "", location.pathname); }
  const mine = store.get("owner", false);
  $("#mine").hidden = !mine; $("#getapp").hidden = mine;
  $("#file").accept = ".mxl,.musicxml,.xml,.mid,.midi,.mscz";
  onStage(t => { $("#stage").hidden = !t; $("#stage").textContent = t + ". The first visit takes a little while."; });
}
shelf().catch(e => toast(e.message));
toolkit().catch(e => toast(e.message));

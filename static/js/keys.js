// The keyboard (or drum pads) along the bottom.
const BLACK = new Set([1, 3, 6, 8, 10]);
const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

export class Keys {
  constructor(host, press, release) {
    this.host = host; this.keys = {}; this.lit = new Set();
    let held = null;
    const at = e => { const k = document.elementFromPoint(e.clientX, e.clientY)?.closest?.("[data-p]"); return k && host.contains(k) ? +k.dataset.p : null; };
    const go = p => { if (p === held) return; if (held !== null) release(held); held = p; if (p !== null) press(p); };
    host.addEventListener("pointerdown", e => { host.setPointerCapture(e.pointerId); go(at(e)); });
    host.addEventListener("pointermove", e => { if (held !== null) go(at(e)); });
    for (const t of ["pointerup", "pointercancel"]) host.addEventListener(t, () => go(null));
  }

  piano(lo = 36, hi = 96) {
    lo -= ((lo % 12) + 12) % 12; hi += 11 - hi % 12;
    while (hi - lo < 47) { if (hi < 107) hi += 12; if (hi - lo < 47) lo -= 12; }
    lo = Math.max(21, lo); hi = Math.min(108, hi);
    this.keys = {}; this.host.replaceChildren();
    let whites = 0;
    for (let p = lo; p <= hi; p++) if (!BLACK.has(p % 12)) whites++;
    const w = 100 / whites; let x = 0;
    for (let p = lo; p <= hi; p++) {
      const k = document.createElement("div"), b = BLACK.has(p % 12);
      k.className = "k" + (b ? " b" : ""); k.dataset.p = p;
      k.style.left = (b ? x - w * .31 : x) + "%"; k.style.width = (b ? w * .62 : w) + "%";
      k.textContent = p % 12 === 0 ? "C" + (p / 12 - 1) : "";
      if (!b) x += w;
      this.host.append(k); this.keys[p] = k;
    }
  }

  pads(list) {
    this.keys = {};
    const box = document.createElement("div"); box.className = "pads";
    for (const [p, name] of list) { const b = document.createElement("button"); b.dataset.p = p; b.textContent = name; box.append(b); this.keys[p] = b; }
    this.host.replaceChildren(box);
  }

  light(notes) {               // Map of pitch -> {left, label}
    for (const p of this.lit) if (!notes.has(p)) { const k = this.keys[p]; if (k) { k.classList.remove("on", "l"); if (k.classList.contains("k")) k.textContent = p % 12 === 0 ? "C" + (p / 12 - 1) : ""; } }
    for (const [p, n] of notes) { const k = this.keys[p]; if (!k) continue; k.classList.add("on"); k.classList.toggle("l", !!n.left); if (k.classList.contains("k")) k.textContent = n.label || NAMES[p % 12]; }
    this.lit = new Set(notes.keys());
  }

  need(set) { for (const p in this.keys) this.keys[p].classList.toggle("need", set.has(+p)); }
}

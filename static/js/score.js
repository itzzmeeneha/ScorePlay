// Draws the score and puts the small name bubbles beside the notes.
let kit = null;
const NS = "http://www.w3.org/2000/svg";
const SOL = { C: "Do", D: "Re", E: "Mi", F: "Fa", G: "Sol", A: "La", B: "Si" };

export function toolkit() {
  // The listener must be attached in the script's own load event: attached any
  // later, the "ready" signal may already have passed and never comes again.
  return kit ||= new Promise((done, fail) => {
    const s = document.createElement("script");
    s.src = new URL("../vendor/verovio-toolkit-wasm.js", import.meta.url).href;
    s.onload = () => { verovio.module.onRuntimeInitialized = () => done(new verovio.toolkit()); };
    s.onerror = () => { kit = null; fail(new Error("The score drawing part could not load. Reload the page.")); };
    document.head.append(s);
  });
}
export const el = (tag, attrs = {}, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  parent?.append(e);
  return e;
};

export class Score {
  constructor(host) { this.host = host; this.zoom = 46; this.style = "letter"; this.map = {}; }

  async draw(xml, show, names = true) {
    this.xml = xml; this.show = show; this.host.style.width = this.host.style.maxWidth = "";
    const tk = await toolkit();
    const style = getComputedStyle(this.host);
    const width = Math.max(280, this.host.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight));
    tk.setOptions({
      scale: this.zoom, pageWidth: Math.round(width * 100 / this.zoom), pageHeight: 2600, adjustPageHeight: true,
      breaks: "auto", header: "none", footer: "none", pageMarginLeft: 40, pageMarginRight: 20, pageMarginTop: 50, pageMarginBottom: 60,
      spacingLinear: names ? .52 : .27, spacingNonLinear: .58, spacingSystem: 10, spacingStaff: names ? 10 : 8, font: "Leland",
      mnumInterval: 1, svgHtml5: false,
    });
    if (!tk.loadData(xml)) throw new Error("The score could not be drawn.");
    const pages = [];
    for (let i = 1; i <= tk.getPageCount(); i++) {
      const page = document.createElement("div");
      page.className = "page";
      page.innerHTML = tk.renderToSVG(i);
      pages.push(page);
      if (i % 3 === 0) await new Promise(r => setTimeout(r));
    }
    this.host.replaceChildren(...pages);
    this.bars = [...this.host.querySelectorAll("g.measure")];
    this.map = {};
    this.host.querySelectorAll("g.note[id]").forEach(n => this.map[n.id] = n);
    this.bubbles();
  }

  text(i) {
    if (!i.step) return i.label;
    let t = i.label;
    if (this.style === "solfege") t = SOL[i.step] + i.label.slice(1);
    return this.style === "octave" ? t + i.oct : t;
  }

  bubbles() {
    this.bub = {};
    const two = this.show.parts.filter(p => p.staves === 2);
    this.solo = two.length === 1 && this.show.parts.length > 1 ? two[0].id : null;   // the piano, next to a singer
    for (const page of this.host.children) {
      page.querySelector(".bubbles")?.remove();
      const svg = el("svg", { class: "bubbles", width: "100%", height: "100%" }, page);
      const base = page.getBoundingClientRect();
      const box = n => { const r = n.getBoundingClientRect(); return { x: r.left - base.left, y: r.top - base.top, w: r.width, h: r.height }; };
      const cells = new Map(), S = 48;
      const put = o => { for (let x = Math.floor(o.x / S); x <= Math.floor((o.x + o.w) / S); x++) for (let y = Math.floor(o.y / S); y <= Math.floor((o.y + o.h) / S); y++) { const k = x + "," + y; cells.has(k) ? cells.get(k).push(o) : cells.set(k, [o]); } };
      const cost = b => {
        let c = 0; const seen = new Set();
        for (let x = Math.floor(b.x / S); x <= Math.floor((b.x + b.w) / S); x++) for (let y = Math.floor(b.y / S); y <= Math.floor((b.y + b.h) / S); y++)
          for (const o of cells.get(x + "," + y) || []) {
            if (seen.has(o)) continue; seen.add(o);
            const w = Math.min(b.x + b.w, o.x + o.w) - Math.max(b.x, o.x), h = Math.min(b.y + b.h, o.y + o.h) - Math.max(b.y, o.y);
            if (w > 0 && h > 0) c += (w + 1) * (h + 1) * o.k;
          }
        return c / (b.w * b.h);
      };
      const heads = [];
      page.querySelectorAll("g.note[id]").forEach(n => {
        const info = this.show.info[n.id], h = n.querySelector(".notehead");
        if (!h) return;
        const b = box(h); if (!b.w) return;
        put({ ...b, k: 6 });
        if (info) heads.push([n, info, b]);
      });
      for (const [sel, k] of [[".accid", 4], [".stem > path, .stem > rect", 2], [".rest", 4], [".dots", 2], [".dynam", 2], [".artic", 2], [".beam > polygon", 2], [".flag", 1.5], [".clef", 4], [".barLine path", 1.5]])
        page.querySelectorAll(sel).forEach(n => { const b = box(n); if (b.w || b.h) put({ ...b, k }); });
      heads.sort((a, b) => a[2].x - b[2].x || a[2].y - b[2].y);
      for (const [n, info, b] of heads) {
        const label = this.text(info), drum = !info.step;
        const h = Math.max(10.5, Math.min(17, b.h * (info.grace ? 1.2 : 1.18))), fs = h * .78;
        const w = Math.max(h, label.length * fs * .56 + h * .42);
        const cy = b.y + b.h / 2 - h / 2, R = b.x + b.w + 1.5, L = b.x - w - 1.5, mid = b.x + b.w / 2 - w / 2;
        const spots = [[R, cy, 0], [L, cy, .12], [R, cy - h * .75, .22], [R, cy + h * .75, .22], [L, cy - h * .75, .3], [L, cy + h * .75, .3],
          [mid, b.y - h - 1.5, .38], [mid, b.y + b.h + 1.5, .38], [R + w * .7, cy, .5], [mid, b.y - 2 * h - 2, .8], [mid, b.y + b.h + h + 2, .8]];
        let best = null;
        for (const [x, y, pen] of spots) { const c = cost({ x, y, w, h }) + pen; if (!best || c < best.c) best = { x, y, c }; if (c < .01) break; }
        put({ x: best.x, y: best.y, w, h, k: 7 });
        const g = el("g", { class: drum ? "d" : this.solo && info.part !== this.solo ? "v" : info.staff === 2 ? "l" : "r" }, svg);
        el("rect", { x: best.x, y: best.y, width: w, height: h, rx: h / 2 }, g);
        el("text", { x: best.x + w / 2, y: best.y + h / 2 + .4, "font-size": fs }, g).textContent = label;
        g._sys = n.closest(".system");
        this.bub[n.id] = g;
      }
    }
  }

  barBox(i) {
    const g = this.bars?.[i]; if (!g) return null;
    const page = g.closest(".page"), base = page.getBoundingClientRect();
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    g.querySelectorAll(":scope > .staff").forEach(s => s.querySelectorAll(":scope > path").forEach(p => {
      const r = p.getBoundingClientRect();
      x0 = Math.min(x0, r.left); x1 = Math.max(x1, r.right); y0 = Math.min(y0, r.top); y1 = Math.max(y1, r.bottom);
    }));
    return x1 < 0 ? null : { page, x: x0 - base.left, y: y0 - base.top, w: x1 - x0, h: y1 - y0 };
  }

  overlay({ loop, tricky = [], bad = [] }) {
    this.host.querySelectorAll(".marks").forEach(m => m.remove());
    const layer = page => page.querySelector(".marks") || (() => { const s = el("svg", { class: "marks", width: "100%", height: "100%" }); page.prepend(s); return s; })();
    const rect = (i, cls, pad) => { const b = this.barBox(i); if (b) el("rect", { class: cls, x: b.x, y: b.y - pad, width: b.w, height: b.h + 2 * pad, rx: 3 }, layer(b.page)); };
    bad.forEach(i => rect(i, "bad", 14));
    if (loop) for (let i = loop[0]; i <= loop[1]; i++) rect(i, "loop", 18);
    for (const i of tricky) {                     // a loose pencil ring
      const b = this.barBox(i); if (!b) continue;
      const x = b.x - 4, y = b.y - 16, w = b.w + 8, h = b.h + 32, r = 22;
      el("path", { class: "tricky", d: `M${x + r} ${y + 3} Q${x + w / 2} ${y - 4} ${x + w - r} ${y + 1} Q${x + w + 5} ${y + 4} ${x + w} ${y + h / 2} Q${x + w + 3} ${y + h + 2} ${x + w - r} ${y + h} Q${x + w / 2} ${y + h + 5} ${x + r - 4} ${y + h - 2} Q${x - 5} ${y + h - 3} ${x + 1} ${y + h / 2} Q${x - 4} ${y + 4} ${x + r + 14} ${y - 2}` }, layer(b.page));
    }
  }

  here(bar) {
    const sys = this.bars[bar]?.closest(".system");
    if (!sys || sys === this.sys && sys.isConnected) return;
    this.sys = sys;
    this.host.querySelectorAll(".system.here").forEach(s => s.classList.remove("here"));
    sys.classList.add("here");
    for (const g of Object.values(this.bub)) g.classList.toggle("here", g._sys === sys);
  }

  light(ids) {
    for (const id of this.lit || []) if (!ids.has(id)) { this.map[id]?.classList.remove("on"); this.bub[id]?.classList.remove("on"); }
    for (const id of ids) { this.map[id]?.classList.add("on"); this.bub[id]?.classList.add("on"); }
    this.lit = new Set(ids);
  }
}

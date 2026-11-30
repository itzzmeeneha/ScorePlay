// The original page: your own sheet as a picture, with bubbles and highlights laid on top.
import { Score, el } from "./score.js";

export const pageUrl = (meta, n) => meta.public ? `shelf/${meta.id}/page-${n}.webp?v=${meta.version}` : `api/pieces/${meta.id}/page/${n}`;

export class PageView extends Score {
  async draw(_, show, names, piece) {
    this.show = show; this.layout = piece.layout;
    const L = piece.layout, style = getComputedStyle(this.host), outer = this.host.parentElement, pad = getComputedStyle(outer);
    const own = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    const fit = Math.max(260, outer.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight) - own);
    const width = Math.round(Math.min(fit, 1180) * this.zoom / 54);
    this.host.style.width = this.zoom > 54 ? width + own + "px" : "";
    this.host.style.maxWidth = this.zoom > 54 ? "none" : "";
    const pages = L.pages.map(([w, h], i) => {
      const p = document.createElement("div"), img = new Image();
      p.className = "page original"; p.style.width = width + "px"; p.style.height = Math.round(width * h / w) + "px";
      img.src = pageUrl(piece.meta, i + 1); img.alt = `Page ${i + 1} of your sheet`; img.draggable = false;
      p.append(img);
      p._svg = el("svg", { class: "over", width: "100%", height: "100%", viewBox: `0 0 ${w} ${h}` }, p);
      p._k = width / w;
      return p;
    });
    // Bars that sit side by side make one line of music.
    let line = null;
    this.lines = [];
    this.bars = L.bars.map(b => {
      const page = b && pages[b[0] - 1];
      if (!page) return el("g", { class: "measure" }, pages[0]._svg);
      if (!line || line.page !== page || Math.abs(line.y0 - b[2]) > (b[4] - b[2]) * .4) {
        line = { page, y0: b[2], y1: b[4], g: el("g", { class: "system" }, page._svg) };
        this.lines.push(line);
      }
      line.y0 = Math.min(line.y0, b[2]); line.y1 = Math.max(line.y1, b[4]);
      const g = el("g", { class: "measure" }, line.g);
      el("rect", { x: b[1], y: b[2], width: b[3] - b[1], height: b[4] - b[2], fill: "none" }, g);
      return g;
    });
    for (const ln of this.lines) {                     // paper laid over the lines you are not reading
      const same = this.lines.filter(o => o.page === ln.page), i = same.indexOf(ln), size = ln.page._svg.viewBox.baseVal;
      const a = i ? (same[i - 1].y1 + ln.y0) / 2 : 0, b = i + 1 < same.length ? (ln.y1 + same[i + 1].y0) / 2 : size.height;
      ln.veil = el("rect", { class: "veil", x: 0, y: a, width: size.width, height: b - a }, ln.page._svg);
    }
    this.map = {};
    for (const id in L.notes) {
      const [p, x, y, u] = L.notes[id], info = show.info[id], page = pages[p - 1];
      if (!page) continue;
      const bar = info ? this.bars[info.m] : this.nearest(p, x, y);
      const g = el("g", { class: info ? "note" : "rest", id }, bar || page._svg);
      const head = el("g", { class: "notehead" }, g);
      el("ellipse", { cx: x, cy: y, rx: u * .66, ry: u * .52, transform: `rotate(-18 ${x} ${y})` }, head);
      this.map[id] = g;
    }
    this.host.replaceChildren(...pages);
    this.bubbles();
  }

  bubbles() {
    super.bubbles();
    for (const id in this.bub) if (this.layout.notes[id]?.[4]) this.bub[id].classList.add("doubt");
  }

  nearest(p, x, y) {
    const i = this.layout.bars.findIndex(b => b && b[0] === p && x >= b[1] - 5 && x <= b[3] + 5 && y >= b[2] - 60 && y <= b[4] + 60);
    return this.bars[i];
  }

  barBox(i) {
    const b = this.layout.bars[i], page = b && this.host.children[b[0] - 1];
    return page ? { page, x: b[1] * page._k, y: b[2] * page._k, w: (b[3] - b[1]) * page._k, h: (b[4] - b[2]) * page._k } : null;
  }

  here(bar) {
    super.here(bar);
    for (const ln of this.lines) ln.veil.classList.toggle("here", ln.g === this.sys);
  }
}

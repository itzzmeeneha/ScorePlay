// The long line that travels across the music, showing exactly where you are.
export class Cursor {
  constructor() {
    this.line = document.createElement("div");
    this.line.className = "cursor";
    this.line.setAttribute("aria-hidden", "true");
    this.paths = new Map();
  }

  // Call after every drawing: all positions have changed.
  reset(score, show, events) {
    this.score = score; this.show = show;
    this.paths.clear();
    this.byBar = new Map();
    let k = 0;
    for (const e of events) {                       // which notes start inside each played bar
      while (k + 1 < show.bars.length && show.bars[k + 1].t <= e.ids[0]?.[1] + .004) k++;
      for (const [id, t] of e.ids) {
        let i = k;
        while (i + 1 < show.bars.length && show.bars[i + 1].t <= t + .004) i++;
        while (i > 0 && show.bars[i].t > t + .004) i--;
        if (!this.byBar.has(i)) this.byBar.set(i, []);
        this.byBar.get(i).push([t, id]);
      }
    }
  }

  noteX(id, page) {
    const head = this.score.map[id]?.querySelector(".notehead");
    if (!head || this.score.layout?.notes[id]?.[4]) return null;      // don't trust unmatched notes
    const r = head.getBoundingClientRect();
    return r.width ? r.left + r.width / 2 - page.getBoundingClientRect().left : null;
  }

  // Points (time, x) the line passes through during one played bar.
  path(i) {
    if (this.paths.has(i)) return this.paths.get(i);
    const bar = this.show.bars[i], box = this.score.barBox(bar.m);
    let out = null;
    if (box) {
      const starts = new Map();
      for (const [t, id] of this.byBar.get(i) || []) {
        const x = this.noteX(id, box.page);
        if (x === null || x < box.x - 4 || x > box.x + box.w + 4) continue;
        const key = Math.round(t * 50);             // notes struck together, even if rolled
        if (!starts.has(key)) starts.set(key, [t, []]);
        starts.get(key)[1].push(x);
      }
      const points = [];
      for (const [t, xs] of [...starts.values()].sort((a, b) => a[0] - b[0])) {
        const x = xs.sort((a, b) => a - b)[xs.length >> 1];
        const last = points[points.length - 1];
        if (!last || x > last[1] + 1 && t > last[0] + .001) points.push([t, x]);   // only ever forwards
      }
      if (!points.length || points[0][0] > bar.t + .02) points.unshift([bar.t, Math.min(box.x + box.w * .08, points[0]?.[1] ?? 1e9)]);
      out = { ...box, points, end: [bar.e, box.x + box.w] };
    }
    this.paths.set(i, out);
    return out;
  }

  move(t) {
    const bars = this.show.bars;
    let i = bars.findLastIndex(b => b.t <= t + .004);
    if (i < 0) i = 0;
    const p = this.path(i);
    if (!p) { this.line.remove(); return; }
    // Flow into the next bar when it is printed right beside this one.
    let end = p.end;
    if (bars[i + 1]?.m === bars[i].m + 1) {
      const n = this.path(i + 1);
      if (n && n.page === p.page && Math.abs(n.y - p.y) < p.h * .4) end = n.points[0];
    }
    const pts = [...p.points, end];
    let k = pts.findLastIndex(q => q[0] <= t);
    if (k < 0) k = 0;
    const a = pts[k], b = pts[Math.min(k + 1, pts.length - 1)];
    const x = b[0] > a[0] ? a[1] + (b[1] - a[1]) * Math.min(1, Math.max(0, (t - a[0]) / (b[0] - a[0]))) : a[1];
    if (this.line.parentNode !== p.page) p.page.append(this.line);
    const pad = Math.max(16, p.h * .16);
    this.line.style.height = p.h + 2 * pad + "px";
    this.line.style.transform = `translate(${x.toFixed(1)}px, ${(p.y - pad).toFixed(1)}px)`;
    this.x = x;
  }
}

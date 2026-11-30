// Plays the performance that Python worked out, at any speed, with loops and hand muting.
import { audio } from "./sound.js";

const AHEAD = .16, KICK = 9;

export class Player {
  constructor() {
    this.rate = 1; this.pos = 0; this.playing = false; this.loop = null; this.faster = false;
    this.metro = false; this.countIn = false; this.hand = 0; this.mix = {}; this.anchors = []; this.stopped = 0;
    this.onframe = () => {}; this.onstate = () => {}; this.onrate = () => {}; this.onerror = () => {};
  }

  load(show) {
    this.show = show;
    this.chan = {};
    let c = 0;
    for (const p of show.parts) for (let s = 1; s <= p.staves; s++) {
      if (p.drums) { this.chan[p.id + s] = KICK; continue; }
      if (c === KICK) c++;
      this.chan[p.id + s] = c++;
    }
    this.chanCount = Math.max(16, c);
    // Never let the end of one note cut off the next note on the same key.
    const last = {};
    this.events = show.events.map(e => ({ ...e, ch: this.chan[e.part + e.staff] ?? 0, end: e.t + e.d }));
    for (const e of this.events) {
      const k = e.ch + ":" + e.p, prev = last[k];
      if (prev && Math.abs(prev.t - e.t) < .004) { prev.end = Math.max(prev.end, e.end); prev.v = Math.max(prev.v, e.v); e.skip = true; continue; }
      if (prev && prev.end > e.t - .012) prev.end = Math.max(prev.t + .03, e.t - .015);
      last[k] = e;
    }
    this.steps = [];                         // every moment where something starts
    for (const e of this.events) {
      const g = this.steps[this.steps.length - 1];
      if (g && e.t - g.t < .035) g.notes.push(e); else this.steps.push({ t: e.t, notes: [e] });
    }
    this.pos = Math.min(this.pos, show.length);
  }

  async prepare() {
    await audio.start();
    audio.channels(this.chanCount);
    for (const p of this.show.parts) for (let s = 1; s <= p.staves; s++) {
      const ch = this.chan[p.id + s];
      if (ch !== KICK) audio.synth.programChange(ch, p.program);
      audio.synth.controllerChange(ch, 7, Math.round((this.mix[p.id]?.vol ?? .85) * 120));
    }
  }

  heard(e) {
    const m = this.mix[e.part] || {};
    const solo = Object.values(this.mix).some(x => x.solo);
    if (m.mute || (solo && !m.solo)) return false;
    const two = this.show.parts.find(p => p.id === e.part)?.staves === 2;
    return !(two && this.hand && e.staff !== this.hand);
  }

  async play() {
    if (this.playing || this.starting) return;
    this.starting = true;
    this.onstate();
    try { await this.prepare(); } catch (e) { this.starting = false; this.onstate(); this.onerror(e); return; }
    this.starting = false;
    this.playing = true;
    if (this.pos >= this.show.length - .05) this.pos = 0;
    if (this.loop && (this.pos < this.loop[0] - .01 || this.pos >= this.loop[1] - .05)) this.pos = this.loop[0];
    const now = audio.ctx.currentTime;
    let t0 = Math.max(now + .06, this.stopped + .3);
    audio.master.gain.cancelScheduledValues(now);
    audio.master.gain.setValueAtTime(now < this.stopped + .25 ? 0 : 1, now);
    audio.master.gain.setValueAtTime(1, t0 - .03);
    if (this.countIn) t0 = this.clickBar(t0);
    this.restart(t0);
    this.timer = setInterval(() => this.schedule(), 25);
    this.onstate();
    const tick = () => { if (!this.playing) return; this.pos = this.at(audio.ctx.currentTime - (audio.ctx.outputLatency || 0)); this.onframe(this.pos); requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  }

  restart(t0) {
    this.anchors = [{ ctx: t0, pos: this.pos, rate: this.rate }];
    this.cursor(this.pos);
    this.until = this.pos;
    for (const p of this.show.parts) for (let s = 1; s <= p.staves; s++) {
      let down = 0;
      for (const x of this.show.pedals) if (x.part === p.id && x.t <= this.pos - .001) down = x.on;
      audio.synth.controllerChange(this.chan[p.id + s], 64, down ? 127 : 0, { time: t0 });
    }
  }

  cursor(pos) {
    const find = (list) => { let i = list.findIndex(x => x.t >= pos - .004); return i < 0 ? list.length : i; };
    this.ie = find(this.events); this.ib = find(this.show.beats); this.ip = find(this.show.pedals);
  }

  clickBar(t0) {
    const bar = this.show.bars.find(b => b.e > this.pos + .01) || this.show.bars[0];
    const m = this.show.measures[bar.m];
    const beats = this.show.beats.filter(b => b.t >= bar.t - .001 && b.t < bar.e - .001);
    const gap = (beats.length > 1 ? beats[1].t - beats[0].t : bar.e - bar.t) / this.rate;
    const unit = m.type === 8 && m.beats % 3 === 0 && m.beats > 3 ? m.beats / 3 : m.beats;
    for (let i = 0; i < unit; i++) this.click(t0 + i * gap, i === 0);
    return t0 + unit * gap;
  }

  click(t, strong) {
    const o = audio.ctx.createOscillator(), g = audio.ctx.createGain();
    o.type = "triangle"; o.frequency.value = strong ? 1650 : 1100;
    g.gain.setValueAtTime(strong ? .5 : .3, t); g.gain.exponentialRampToValueAtTime(.001, t + .05);
    o.connect(g).connect(audio.master); o.start(t); o.stop(t + .06);
  }

  at(time) {
    let a = this.anchors[0];
    for (const x of this.anchors) if (x.ctx <= time) a = x;
    return Math.max(a.pos, Math.min(this.show.length, a.pos + (time - a.ctx) * a.rate));
  }

  schedule() {
    if (!this.playing) return;
    const horizon = audio.ctx.currentTime + AHEAD, s = audio.synth;
    for (let guard = 0; guard < 40; guard++) {
      const a = this.anchors[this.anchors.length - 1];
      const stop = this.loop ? this.loop[1] : this.show.length;
      const to = Math.min(a.pos + (horizon - a.ctx) * a.rate, stop);
      const when = t => Math.max(audio.ctx.currentTime, a.ctx + (t - a.pos) / a.rate);
      for (; this.ie < this.events.length && this.events[this.ie].t < to; this.ie++) {
        const e = this.events[this.ie];
        if (e.skip || !this.heard(e)) continue;
        s.noteOn(e.ch, e.p, e.v, { time: when(e.t) });
        s.noteOff(e.ch, e.p, { time: when(Math.min(e.end, stop)) });
      }
      for (; this.ip < this.show.pedals.length && this.show.pedals[this.ip].t < to; this.ip++) {
        const p = this.show.pedals[this.ip], part = this.show.parts.find(x => x.id === p.part);
        for (let st = 1; st <= part.staves; st++) s.controllerChange(this.chan[p.part + st], 64, p.on ? 127 : 0, { time: when(p.t) });
      }
      for (; this.ib < this.show.beats.length && this.show.beats[this.ib].t < to; this.ib++)
        if (this.metro) this.click(when(this.show.beats[this.ib].t), this.show.beats[this.ib].n);
      if (to < stop) break;
      const end = a.ctx + (stop - a.pos) / a.rate;
      if (!this.loop) { if (audio.ctx.currentTime > end + .4) { this.pause(); this.pos = 0; this.onframe(0); } break; }
      if (this.faster && this.rate < 1) { this.rate = Math.min(1, this.rate + .05); this.onrate(this.rate); }
      for (const ch of new Set(Object.values(this.chan))) s.controllerChange(ch, 64, 0, { time: end });
      this.anchors.push({ ctx: end, pos: this.loop[0], rate: this.rate });
      if (this.anchors.length > 4) this.anchors.shift();
      this.cursor(this.loop[0]);
    }
  }

  pause() {
    if (!this.playing) return;
    this.pos = this.at(audio.ctx.currentTime);
    this.playing = false;
    clearInterval(this.timer);
    const now = audio.ctx.currentTime;
    this.stopped = now;
    audio.master.gain.cancelScheduledValues(now);
    audio.master.gain.setTargetAtTime(0, now, .015);
    const hush = () => { if (!this.playing) { audio.synth.stopAll(true); for (const ch of Object.values(this.chan)) audio.synth.controllerChange(ch, 64, 0); } };
    setTimeout(() => { hush(); if (!this.playing) { audio.master.gain.cancelScheduledValues(0); audio.master.gain.setValueAtTime(1, audio.ctx.currentTime + .02); } }, 260);
    this.onstate();
  }

  toggle() { this.playing ? this.pause() : this.play(); }

  seek(t) {
    const was = this.playing, count = this.countIn;
    if (was) this.pause();
    this.pos = Math.max(0, Math.min(this.show.length, t));
    this.onframe(this.pos);
    if (was) { this.countIn = false; this.play().finally(() => this.countIn = count); }
  }

  setRate(r) {
    this.rate = r;
    if (this.playing) {          // carry on from here at the new speed
      const now = audio.ctx.currentTime, a = this.anchors[this.anchors.length - 1];
      if (now < a.ctx) { a.rate = r; return; }
      const edge = now + AHEAD;
      this.anchors.push({ ctx: edge, pos: a.pos + (edge - a.ctx) * a.rate, rate: r });
      if (this.anchors.length > 6) this.anchors.shift();
    }
  }

  // ---- one moment at a time
  stepIndex(dir) {
    if (dir > 0) { const i = this.steps.findIndex(s => s.t > this.pos + .02); return i; }
    for (let i = this.steps.length - 1; i >= 0; i--) if (this.steps[i].t < this.pos - .02) return i;
    return -1;
  }

  async sound(notes, secs = .9) {
    await this.prepare();
    const t = audio.ctx.currentTime + .02;
    for (const e of notes) {
      if (e.skip) continue;
      audio.synth.noteOn(e.ch, e.p, e.v, { time: t });
      audio.synth.noteOff(e.ch, e.p, { time: t + Math.min(2.5, Math.max(secs, e.d)) });
    }
  }
}

// The instruments: a synthesizer that plays real recorded samples.
let ready = null, ctx, synth, master, made = 16;

export const audio = {
  get ctx() { return ctx; },
  get synth() { return synth; },
  get master() { return master; },
  start() {
    ready ||= (async () => {
      ctx = new AudioContext({ latencyHint: "interactive" });
      ctx.resume();
      const { WorkletSynthesizer } = await import("/static/vendor/spessasynth.js");
      await ctx.audioWorklet.addModule("/static/vendor/spessasynth_processor.min.js");
      synth = new WorkletSynthesizer(ctx);
      master = ctx.createGain();
      synth.connect(master);
      const lift = ctx.createGain(), limit = ctx.createDynamicsCompressor();
      lift.gain.value = 2;                       // comfortable level; the limiter only catches peaks
      Object.assign(limit.threshold, { value: -4 }); Object.assign(limit.ratio, { value: 16 });
      Object.assign(limit.knee, { value: 2 }); Object.assign(limit.attack, { value: .002 });
      master.connect(lift).connect(limit).connect(ctx.destination);
      const bank = await (await fetch("/static/sounds/GeneralUser-GS.sf2")).arrayBuffer();
      await synth.soundBankManager.addSoundBank(bank, "main");
      await synth.isReady;
    })().catch(e => { ready = null; throw e; });
    return ready.then(() => ctx.state === "suspended" ? ctx.resume() : null);
  },
  channels(n) { while (made < n) { synth.addNewChannel(); made++; } },
  quick(midi, vel = 80, channel = 0, secs = .7) {
    return this.start().then(() => {
      const t = ctx.currentTime + .01;
      synth.noteOn(channel, midi, vel, { time: t });
      synth.noteOff(channel, midi, { time: t + secs });
    });
  },
};

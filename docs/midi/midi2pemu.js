// MIDI -> PEMU, in the browser: a port of sw/board/midi2pemu.py (reading
// MIDI) and sw/pemu/arrange.py (sharing the notes out between voices), with
// the same rules and the same numbers. sw/tests/test_midi_js.py checks that
// this file and the Python give identical words and host writes.
(function (root) {
  "use strict";

  const TONE_DIV = 49, CONDUCTOR_DIV = 499, CLK_HZ = 50000000, X_MAX = 4095;
  const VOICE_PINS = [7, 6, 5], VOICE_GAPS = [312, 62, 62], TONE_GAP = 312;

  // Python's round(): halves go to the even neighbour.
  function pyRound(x) {
    const f = Math.floor(x), d = x - f;
    if (d > 0.5) return f + 1;
    if (d < 0.5) return f;
    return f % 2 === 0 ? f : f + 1;
  }

  // ----- reading a Standard MIDI File -----

  function readMidi(bytes, bars, grid) {
    grid = grid || 4;
    let p = 0;
    const u8 = () => bytes[p++];
    const u16 = () => (bytes[p++] << 8) | bytes[p++];
    const u32 = () => ((bytes[p++] << 24) | (bytes[p++] << 16) | (bytes[p++] << 8) | bytes[p++]) >>> 0;
    const vlq = () => { let v = 0, b; do { b = bytes[p++]; v = v * 128 + (b & 127); } while (b & 128); return v; };
    const tag = () => String.fromCharCode(bytes[p], bytes[p + 1], bytes[p + 2], bytes[p + 3]);
    if (tag() !== "MThd") throw new Error("not a MIDI file");
    p += 4;
    const hlen = u32(); u16(); const ntracks = u16(); const tpb = u16();
    if (tpb & 0x8000) throw new Error("SMPTE-timed MIDI files are not supported");
    p = 8 + hlen;
    const evs = [];   // [tick, order, kind, a, b]
    const vel = new Map();   // "tick:note" -> velocity
    let order = 0;
    for (let t = 0; t < ntracks && p < bytes.length; t++) {
      while (p < bytes.length && tag() !== "MTrk") { p += 4; p += u32(); }
      if (p >= bytes.length) break;
      p += 4;
      const end = u32() + p;
      let tick = 0, status = 0;
      while (p < end) {
        tick += vlq();
        let b = bytes[p];
        if (b & 0x80) { status = b; p++; } else if (status === 0) { p++; continue; }
        if (status === 0xFF) {
          const type = u8(), len = vlq();
          if (type === 0x51) evs.push([tick, order++, "tempo", (bytes[p] << 16) | (bytes[p + 1] << 8) | bytes[p + 2]]);
          if (type === 0x58) evs.push([tick, order++, "timesig", bytes[p], 1 << bytes[p + 1]]);
          p += len;
          status = 0;
        } else if (status === 0xF0 || status === 0xF7) {
          p += vlq();
          status = 0;
        } else {
          const kind = status & 0xF0, ch = status & 15;
          const a = u8(), c = (kind === 0xC0 || kind === 0xD0) ? 0 : u8();
          if (kind === 0x90 && c) { evs.push([tick, order++, "on", ch * 128 + a]); vel.set(tick + ":" + a, c); }
          else if (kind === 0x80 || kind === 0x90) evs.push([tick, order++, "off", ch * 128 + a]);
        }
      }
      p = end;
    }
    evs.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
    let tempo = 500000, num = 4, den = 4;
    const on = new Map(), events = [];
    for (const e of evs) {
      if (e[2] === "tempo") tempo = e[3];
      else if (e[2] === "timesig") { num = e[3]; den = e[4]; }
      else if (e[2] === "on") { if (!on.has(e[3])) on.set(e[3], []); on.get(e[3]).push(e[0]); }
      else { const s = on.get(e[3]); if (s && s.length) events.push([s.shift(), e[0], e[3] % 128]); }
    }
    if (!events.length) throw new Error("no notes in the file");
    const bar = Math.floor(tpb * num * 4 / den);
    const origin = Math.floor(Math.min(...events.map(e => e[0])) / bar) * bar;
    const lo = bars ? bars[0] : 1, hi = bars ? bars[1] : 1e6;
    const first = origin + (lo - 1) * bar, last = origin + hi * bar;
    const step = Math.floor(tpb / grid);
    events.sort((x, y) => x[0] - y[0] || x[1] - y[1] || x[2] - y[2]);
    const notes = [], raw = [];
    const sec = tempo / 1e6 / tpb;
    for (const [s, e0, n] of events) {
      if (!(first <= s && s < last)) continue;
      const e = Math.min(e0, last);
      const a = pyRound((s - first) / step);
      const b = Math.max(pyRound((e - first) / step), a + 1);
      notes.push([a, b - a, n]);
      raw.push([(s - first) * sec, (e - first) * sec, n, vel.get(s + ":" + n) || 90]);
    }
    const bpm = pyRound(60e6 / tempo * 1000) / 1000;
    return { bpm, steps_per_beat: grid, notes, raw, num, den, bars: Math.ceil(Math.max(0, ...events.map(e => e[1] - origin)) / bar) };
  }

  // ----- note maths (sw/pemu/music.py) -----

  const frequency = n => 440.0 * Math.pow(2, (n - 69) / 12);
  const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
  const noteName = n => NAMES[n % 12] + (Math.floor(n / 12) - 1);

  function halfPeriodX(note, tickS) {
    const x = pyRound(1 / (2 * frequency(note) * tickS)) - 4;
    if (!(x >= 1 && x <= X_MAX)) throw new Error("note " + noteName(note) + " is out of range at this tick");
    return x;
  }
  function word(note, steps, tickS) {
    const x = note === null ? 0 : halfPeriodX(note, tickS);
    return ((steps - 1) << 12) | x;
  }
  const stepCrc = stepS => pyRound(stepS / ((CONDUCTOR_DIV + 1) / CLK_HZ)) - 3;

  // ----- arranging (sw/pemu/arrange.py) -----

  function segments(notes) {
    const cutSet = new Set([0]);
    for (const [s, n] of notes) { cutSet.add(s); cutSet.add(s + n); }
    const cuts = [...cutSet].sort((a, b) => a - b);
    const out = [];
    for (let i = 0; i + 1 < cuts.length; i++) {
      const a = cuts[i], b = cuts[i + 1];
      const sounding = [...new Set(notes.filter(([s, n]) => s <= a && a < s + n).map(x => x[2]))].sort((x, y) => x - y);
      const onsets = new Set(notes.filter(([s]) => s === a).map(x => x[2]));
      const prev = out[out.length - 1];
      if (prev && !sounding.length && !prev[2].length) out[out.length - 1] = [prev[0], b - prev[0], [], new Set()];
      else out.push([a, b - a, sounding, onsets]);
    }
    return out;
  }

  const octaveDup = (note, others) => others.some(o => o !== note && (((o - note) % 12) + 12) % 12 === 0);

  function allocate(sounding, voices) {
    const notes = [...sounding].sort((a, b) => b - a);
    const out = Array.from({ length: voices }, () => []);
    if (!notes.length) return out;
    out[0] = [notes[0]];
    const rest = notes.slice(1);
    if (voices === 1 || !rest.length) return out;
    if (voices === 2) { out[1] = [...rest].sort((a, b) => a - b); return out; }
    while (rest.length > voices - 1) {
      const dups = rest.filter(n => octaveDup(n, notes));
      if (!dups.length) break;
      const drop = Math.max(...dups);
      rest.splice(rest.indexOf(drop), 1);
      notes.splice(notes.indexOf(drop), 1);
    }
    for (let v = 1; v < voices - 1; v++) if (rest.length) out[v] = [rest.shift()];
    out[voices - 1] = [...rest].sort((a, b) => a - b);
    return out;
  }

  // ----- voicing with no arpeggio (arrange.voice) -----

  const IMPORTANCE = { 3: 3, 4: 3, 10: 3, 11: 3, 1: 2, 2: 2, 5: 2, 6: 2, 8: 2, 9: 2, 0: 1.5, 7: 1 };
  const mod12 = n => ((n % 12) + 12) % 12;

  function chordRoot(notes) {
    const pcs = new Set(notes.map(mod12));
    const bass = mod12(Math.min(...notes));
    const score = r => 3 * ((pcs.has((r + 3) % 12) || pcs.has((r + 4) % 12)) ? 1 : 0) +
      2 * (pcs.has((r + 7) % 12) ? 1 : 0) + ((pcs.has((r + 10) % 12) || pcs.has((r + 11) % 12)) ? 1 : 0) +
      0.5 * (r === bass ? 1 : 0);
    let best = null;
    for (const r of [...pcs].sort((a, b) => a - b)) if (best === null || score(r) > score(best)) best = r;
    return best;
  }

  function voice(sounding, voices, prev) {
    const notes = [...new Set(sounding)].sort((a, b) => a - b);
    const out = Array.from({ length: voices }, () => []);
    if (!notes.length) return out;
    out[0] = [notes[notes.length - 1]];
    if (voices === 1 || notes.length === 1) return out;
    out[1] = [notes[0]];
    const inner = notes.slice(1, -1), k = voices - 2;
    if (k <= 0 || !inner.length) return out;
    const root = chordRoot(notes.length > 3 ? notes.slice(0, -1) : notes);
    const taken = new Set([mod12(notes[0]), mod12(notes[notes.length - 1])]);
    const before = (prev || []).slice(2).filter(p => p !== null && p !== undefined);
    const pick = [];
    while (pick.length < k && inner.length) {
      const key = n => [-(taken.has(mod12(n)) ? 0 : IMPORTANCE[mod12(n - root)]),
        before.length ? Math.min(...before.map(p => Math.abs(n - p))) : 0, -n];
      let best = inner[0], bk = key(best);
      for (const n of inner.slice(1)) {
        const nk = key(n);
        if (nk[0] < bk[0] || (nk[0] === bk[0] && (nk[1] < bk[1] || (nk[1] === bk[1] && nk[2] < bk[2])))) { best = n; bk = nk; }
      }
      pick.push(best);
      inner.splice(inner.indexOf(best), 1);
      taken.add(mod12(best));
    }
    pick.sort((a, b) => b - a).forEach((n, i) => { out[2 + i] = [n]; });
    return out;
  }

  function dropped(sounding, voices, prev) {
    const kept = new Set(voice(sounding, voices, prev).filter(p => p.length).map(p => p[0]));
    return [...new Set(sounding)].filter(n => !kept.has(n)).sort((a, b) => a - b);
  }

  const isRest = a => a === null || (a.length === 1 && a[0] === null);
  const same = (a, b) => a !== null && b !== null && a.length === b.length && a.every((x, i) => x === b[i]);

  function actions(segs, voices, arp) {
    const out = [], now = Array(voices).fill(null);
    for (const [, length, sounding, onsets] of segs) {
      const acts = [];
      const parts = arp ? allocate(sounding, voices)
        : voice(sounding, voices, now.map(n => (n && n.length === 1) ? n[0] : null));
      parts.forEach((part, v) => {
        if (part.length > 1) { acts.push(part); now[v] = part; }
        else if (!part.length) { acts.push(isRest(now[v]) ? null : [null]); now[v] = [null]; }
        else if (same(part, now[v]) && !onsets.has(part[0])) acts.push(null);
        else { acts.push(part); now[v] = part; }
      });
      out.push([length, acts]);
    }
    out.push([0, now.map(n => isRest(n) ? null : [null])]);
    return out;
  }

  function timed(acts, stepUs) {
    const out = [];
    let t = 0;
    for (const [length, perVoice] of acts) {
      out.push([pyRound(t * stepUs), pyRound((t + length) * stepUs), perVoice]);
      t += length;
    }
    return out;
  }

  function schedule(parts, arpUs) {
    arpUs = arpUs || 20000;
    const out = [];
    for (const [t0, t1, perVoice] of parts) {
      perVoice.forEach((act, v) => {
        if (act === null) return;
        if (act.length === 1) { out.push([t0, v, act[0]]); return; }
        let k = 0, t = t0;
        while (t < t1 && (k === 0 || t1 - t >= Math.floor(arpUs / 2))) {
          out.push([t, v, act[k % act.length]]);
          k++; t += arpUs;
        }
      });
    }
    // a stable sort by (time, voice), as Python's
    return out.map((e, i) => [e, i]).sort((a, b) => a[0][0] - b[0][0] || a[0][1] - b[0][1] || a[1] - b[1]).map(x => x[0]);
  }

  function split(steps, most) {
    const r = [];
    while (steps > most) { r.push(most); steps -= most; }
    r.push(steps);
    return r;
  }

  function melody(acts) {
    const out = [];
    for (const [len0, perVoice] of acts) {
      let length = len0;
      if (!length) continue;
      const act = perVoice[0];
      let note;
      if (act === null && out.length) { const last = out.pop(); note = last[0]; length += last[1]; }
      else note = act === null ? null : act[0];
      for (const s of split(length, 16)) out.push([note, s]);
    }
    return out;
  }

  function interleaved(segs, sub) {
    sub = sub || 2;
    const out = [];
    for (const [, length, sounding] of segs) {
      if (!sounding.length) {
        const last = out[out.length - 1];
        if (last && last[0] === null) last[1] += length * sub;
        else out.push([null, length * sub]);
        continue;
      }
      const top = sounding[sounding.length - 1], others = sounding.slice(0, -1);
      for (let i = 0; i < length * sub; i++)
        out.push([i % 2 === 0 || !others.length ? top : others[Math.floor(i / 2) % others.length], 1]);
    }
    const r = [];
    for (const [n, s0] of out) for (const s of split(s0, 16)) r.push([n, s]);
    return r;
  }

  function wordsOf(tune, tickS) {
    const w = tune.map(([n, s]) => word(n, s, tickS)).concat([0]);
    if (w.length > 128) throw new Error("a song is at most 127 notes");
    return w;
  }

  function musicBox(notes, tickS, sub) {
    sub = sub === undefined ? 2 : sub;
    const segs = segments(notes);
    if (sub > 1) {
      const tune = interleaved(segs, sub);
      if (tune.length + 1 <= 128) return [wordsOf(tune, tickS), sub];
    }
    const tune = melody(actions(segs, 1));
    if (tune.length + 1 > 128) return [null, 1];
    return [wordsOf(tune, tickS), 1];
  }

  const stepUs = (bpm, spb) => 60e6 / (bpm * spb);

  function tickFor(notes) {
    const low = Math.min(...notes.map(n => n[2]));
    return frequency(low) * 2 * 1e-6 * (X_MAX + 4) >= 1 ? 1e-6 : 2e-6;
  }

  // A whole conversion, as the page shows it and the test compares it.
  function convert(song, voices, arpUs, arp) {
    arpUs = arpUs || 20000;
    const tk = pyRound(tickFor(song.notes) * 1e6), tickS = tk * 1e-6;
    const out = { tick_us: tk, clkdiv: 50 * tk - 1, voices };
    if (voices === 1) {
      const [words, sub] = musicBox(song.notes, tickS);
      out.words = words;
      out.sub = sub;
      out.conductor_crc = stepCrc(stepUs(song.bpm, song.steps_per_beat * sub) / 1e6);
      out.gap = Math.floor(TONE_GAP / tk);
    } else {
      const parts = timed(actions(segments(song.notes), voices, arp), stepUs(song.bpm, song.steps_per_beat));
      out.events = schedule(parts, arpUs).map(([t, v, n]) => [t, v, word(n, 1, tickS)]);
      out.notes = schedule(parts, arpUs).map(e => e[2]);
      out.gaps = VOICE_GAPS.slice(0, voices).map(g => Math.floor(g / tk));
    }
    return out;
  }

  // ----- what the pins do (for listening) -----
  // `tone`'s timing, tick by tick: a new word is taken at the end of a whole
  // wave (or at once when silent), then (gap + 1) * 16 ticks of silence, then
  // waves of (X + 4) ticks low and (X + 4) high. Returns one Float32Array of
  // 0/1 levels per voice, one sample per tick (a few ticks of instruction
  // overhead around each word are left out).
  function pins(conv, song, endTicks) {
    const tk = conv.tick_us;
    let voices;
    if (conv.voices === 1) {
      // the conductor: word i starts after the lengths of words 0..i-1
      const stepT = (conv.conductor_crc + 3) * 10 / tk;
      let t = 0;
      const ev = [];
      for (const w of conv.words) { ev.push([Math.round(t), 0, w]); t += ((w >> 12) + 1) * stepT; }
      voices = [{ ev, gap: conv.gap }];
    } else {
      voices = conv.gaps.map(g => ({ ev: [], gap: g }));
      for (const [t, v, w] of conv.events) voices[v].ev.push([Math.round(t / tk), v, w]);
    }
    return voices.map(({ ev, gap }) => {
      const sig = new Float32Array(endTicks);
      let t = 0, x = 0, i = 0;
      while (t < endTicks) {
        // take the next word if it is due
        if (i < ev.length && ev[i][0] <= t) {
          x = ev[i][2] & X_MAX; i++;
          t += (gap + 1) * 16;          // silence
          continue;
        }
        if (!x) { t = i < ev.length ? Math.max(t + 1, ev[i][0]) : endTicks; continue; }
        const h = x + 4;
        for (let k = 0; k < h && t + h + k < endTicks; k++) sig[t + h + k] = 1;
        t += 2 * h;
      }
      return sig;
    });
  }


  // ----- which voice plays which note (for the piano roll) -----
  // The same loop as actions(): per segment [start step, length, parts
  // (one array per voice: [] or [note] or an arpeggio), dropped notes].
  function voicing(notes, voices, arp) {
    const out = [], now = Array(voices).fill(null);
    for (const [start, length, sounding] of segments(notes)) {
      const parts = arp ? allocate(sounding, voices)
        : voice(sounding, voices, now.map(n => (n && n.length === 1) ? n[0] : null));
      parts.forEach((p, v) => { now[v] = p.length ? p : [null]; });
      const kept = new Set([].concat(...parts));
      out.push([start, length, parts, sounding.filter(n => !kept.has(n))]);
    }
    return out;
  }

  // ----- the sound card (sw/pemu/dac.py) -----
  // Every note mixed (soft square or triangle tables with envelopes), then
  // a 4th-order sigma-delta modulator makes one bit per tick of dac.pasm
  // (CLKDIV 63: 781.25 kbit/s), as the host does before streaming.
  const DAC = { CLKDIV: 63, RATE: CLK_HZ / 64, LEVEL: 0.5, ATTACK: 0.006, DECAY: 0.30, SUSTAIN: 0.55,
    RELEASE: 0.12, BRIGHT: 9000, TABLE: 2048, R: 1000, C: 10e-9, FADE: 0.02, LEAD: 0.03 };
  const NTF_D = [1.0, -3.194364315776008, 3.892021387732837, -2.13583636537729, 0.44444459778053336];
  const NTF_N = [1.0, -4.0, 6.0, -4.0, 1.0];
  const tableCache = new Map();
  function dacTable(note) {
    if (tableCache.has(note)) return tableCache.get(note);
    const f = frequency(note), T = DAC.TABLE, w = new Float64Array(T + 1);
    const top = Math.max(1, Math.floor(DAC.BRIGHT / f));
    for (let k = 1; k <= top; k += 2) {
      const a = Math.PI * k / (top + 2), sigma = Math.sin(a) / a;
      const amp = note < 48 ? sigma * ((Math.floor(k / 2) % 2) ? -1 : 1) / (k * k) : sigma / k;
      for (let i = 0; i < T; i++) w[i] += amp * Math.sin(k * 2 * Math.PI * i / T);
    }
    let peak = 0;
    for (let i = 0; i < T; i++) peak = Math.max(peak, Math.abs(w[i]));
    for (let i = 0; i < T; i++) w[i] /= peak;
    w[T] = w[0];
    tableCache.set(note, w);
    return w;
  }
  function envelope(t, held) {
    const a = Math.min(t / DAC.ATTACK, 1);
    const d = DAC.SUSTAIN + (1 - DAC.SUSTAIN) * Math.exp(-Math.max(t - DAC.ATTACK, 0) / DAC.DECAY);
    if (t < held) return a * d;
    const ah = Math.min(held / DAC.ATTACK, 1);
    const dh = DAC.SUSTAIN + (1 - DAC.SUSTAIN) * Math.exp(-Math.max(held - DAC.ATTACK, 0) / DAC.DECAY);
    return ah * dh * Math.exp(-(t - held) / (DAC.RELEASE / 4));
  }
  // perf: [[start s, end s, note, velocity]]. Adds the notes sounding in
  // samples [i0, i0 + out.length) at `rate` into out (unscaled).
  function mixInto(out, perf, rate, i0) {
    const n = out.length, t0 = i0 / rate, t1 = (i0 + n) / rate;
    for (const [s, e, note, vel] of perf) {
      if (s >= t1 || e + DAC.RELEASE <= t0) continue;
      const tab = dacTable(note), step = frequency(note) * DAC.TABLE / rate, g = Math.pow(vel / 127, 1.5);
      const a = Math.max(Math.floor(s * rate), i0), b = Math.min(Math.floor((e + DAC.RELEASE) * rate), i0 + n);
      const k0 = Math.floor(s * rate);
      for (let i = a; i < b; i++) {
        const k = i - k0, pos = (k * step) % DAC.TABLE, j = Math.floor(pos), fr = pos - j;
        out[i - i0] += (tab[j] * (1 - fr) + tab[j + 1] * fr) * envelope(k / rate, e - s) * g;
      }
    }
    return out;
  }
  function mixPeak(perf) {               // the mix's peak, from a 48 kHz pass
    const rate = 48000, end = Math.max(...perf.map(p => p[1])) + DAC.RELEASE;
    const x = mixInto(new Float64Array(Math.ceil(end * rate)), perf, rate, 0);
    let m = 1e-9;
    for (let i = 0; i < x.length; i++) m = Math.max(m, Math.abs(x[i]));
    return m;
  }
  // The modulators (state carried in `st` across blocks).
  function sdm4(x, bits, st) {
    const c = [0, NTF_N[1] - NTF_D[1], NTF_N[2] - NTF_D[2], NTF_N[3] - NTF_D[3], NTF_N[4] - NTF_D[4]];
    let [e1, e2, e3, e4, u1, u2, u3, u4] = st;
    for (let i = 0; i < x.length; i++) {
      let u = c[1] * e1 + c[2] * e2 + c[3] * e3 + c[4] * e4 - NTF_D[1] * u1 - NTF_D[2] * u2 - NTF_D[3] * u3 - NTF_D[4] * u4;
      let w = x[i] + u;
      if (w > 4 || w < -4) { e1 = e2 = e3 = e4 = u1 = u2 = u3 = u4 = 0; w = x[i]; u = 0; }
      let e;
      if (w >= 0) { bits[i] = 1; e = 1 - w; } else { bits[i] = 0; e = -1 - w; }
      e4 = e3; e3 = e2; e2 = e1; e1 = e; u4 = u3; u3 = u2; u2 = u1; u1 = u;
    }
    st.splice(0, 8, e1, e2, e3, e4, u1, u2, u3, u4);
  }
  function sdm2(x, bits) {
    let e1 = 0, e2 = 0;
    for (let i = 0; i < x.length; i++) {
      const w = x[i] - 2 * e1 + e2;
      if (w >= 0) { bits[i] = 1; e2 = e1; e1 = 1 - w; } else { bits[i] = 0; e2 = e1; e1 = -1 - w; }
    }
  }
  // The whole song as the pin plays it, through the RC filter, at
  // RATE / 16 = 48,828 samples a second: bits -> a 4-stage CIC decimator
  // (exact integer sums) -> the RC low-pass. -> { audio, rate, bits, offset }
  // (offset: where the song's time 0 is, in seconds: after the fade-in).
  function renderDac(perf) {
    const rate = DAC.RATE, scale = DAC.LEVEL / mixPeak(perf);
    const nf = Math.floor(DAC.FADE * rate), nl = Math.floor(DAC.LEAD * rate);
    const end = Math.max(...perf.map(p => p[1])) + DAC.RELEASE + 0.05;
    const nm = Math.floor(end * rate), total = nf + nl + nm + nl + nf;
    const bits = new Uint8Array(total);
    const fade = new Float64Array(nf);
    for (let i = 0; i < nf; i++) fade[i] = -0.5 - 0.5 * Math.cos(Math.PI * i / Math.max(nf - 1, 1));
    sdm2(fade, bits.subarray(0, nf));
    const st = [0, 0, 0, 0, 0, 0, 0, 0], B = 1 << 16;
    const music = nl + nm + nl;
    for (let i = 0; i < music; i += B) {
      const n = Math.min(B, music - i), x = new Float64Array(n);
      mixInto(x, perf, rate, i - nl);
      for (let k = 0; k < n; k++) x[k] *= scale;
      sdm4(x, bits.subarray(nf + i, nf + i + n), st);
    }
    const back = fade.slice().reverse();
    sdm2(back, bits.subarray(nf + music));
    const R = 16, out = new Float32Array(Math.floor(total / R));
    let i1 = 0, i2 = 0, i3 = 0, i4 = 0, c1 = 0, c2 = 0, c3 = 0, c4 = 0;
    const a = Math.exp(-1 / (rate / R * DAC.R * DAC.C));
    let y = 0;
    for (let j = 0; j < out.length; j++) {
      for (let k = j * R; k < j * R + R; k++) { i1 = (i1 + bits[k]) | 0; i2 = (i2 + i1) | 0; i3 = (i3 + i2) | 0; i4 = (i4 + i3) | 0; }
      const d1 = (i4 - c1) | 0; c1 = i4; const d2 = (d1 - c2) | 0; c2 = d1;
      const d3 = (d2 - c3) | 0; c3 = d2; const d4 = (d3 - c4) | 0; c4 = d3;
      y = a * y + (1 - a) * d4 / 65536;
      out[j] = y;
    }
    return { audio: out, rate: rate / R, bits, offset: (nf + nl) / rate };
  }
  // A short window of the stream for the scope: the bits around song time
  // t (from a modulator started a little earlier), and the RC output.
  function dacWindow(perf, peak, t, nBits) {
    const rate = DAC.RATE, warm = 800, i0 = Math.floor(t * rate) - warm;
    const x = mixInto(new Float64Array(warm + nBits), perf, rate, i0);
    const scale = DAC.LEVEL / peak;
    for (let k = 0; k < x.length; k++) x[k] *= scale;
    const bits = new Uint8Array(x.length);
    sdm4(x, bits, [0, 0, 0, 0, 0, 0, 0, 0]);
    const a = Math.exp(-1 / (rate * DAC.R * DAC.C)), rc = new Float32Array(x.length);
    let y = 0.5;
    for (let k = 0; k < x.length; k++) { y = a * y + (1 - a) * bits[k]; rc[k] = y; }
    return { bits: bits.subarray(warm), rc: rc.subarray(warm), mix: x.subarray(warm) };
  }

  const api = { voicing, DAC, renderDac, dacWindow, mixPeak, mixInto, sdm4, readMidi, convert, pins, segments, allocate, voice, dropped, chordRoot, actions, timed, schedule, melody,
    interleaved, musicBox, tickFor, word, halfPeriodX, frequency, noteName, stepCrc, stepUs,
    pyRound, VOICE_PINS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Midi2Pemu = api;
})(typeof window !== "undefined" ? window : globalThis);

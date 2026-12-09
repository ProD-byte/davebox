/* ================================================================ Musik im Menue
   Eigene Stuecke im Stil von Synthwave, Dubstep und C64-SID-Musik – komplett selbst
   erzeugt (WebAudio-Synthesizer), keine Tondateien, eigene Melodien.

   Klangbausteine:
   - SID-Lead: zwei gegeneinander verstimmte Saegezahnwellen ergeben eine Pulswelle, deren
     Breite langsam wandert (Pulsbreiten-Modulation wie im C64), dazu Portamento, Vibrato, Echo
   - Supersaw-Flaechen: je Akkordton zwei verstimmte Saegezaehne, weich gefiltert
   - Sidechain: Flaeche und Bass "pumpen" mit der Bassdrum (typisch Synthwave)
   - Wobble-Bass im Dubstep-Teil: Filter oeffnet und schliesst im Rhythmus
   - SID-Arpeggios: Akkordtoene im 1/50-s-Takt (der "C64-Akkord")
   - Schlagzeug: Kick, 80er-Snare mit abgeschnittenem Hall (Gated Reverb), Hi-Hats mit Akzenten
   - weitere Stile: 8-Bit-Konsole (Pulswellen, Dreieck-Bass, Rausch-Trommeln), Outrun (Galopp-Bass, Toms),
     Funk (Shuffle, Akkord-Stoesse), Lo-Fi (FM-E-Piano, weicher Lead), Drum & Bass (Breakbeat, Reese-Bass)

   Schweigt, sobald ein Spiel laeuft, ein Video spielt oder die Musik abgeschaltet ist. */

const musik = (() => {
  // Notation: je Takt 16 Sechzehntel. "E5" = Ton, "-" = weiterklingen, "." = Pause.
  // form: Abschnitte mit dem Teil (A/B) und was mitspielt.
  const STUECKE = [
    {
      name: "Neon-Diskette", stil: "synthwave", bpm: 112,
      teile: {
        A: { akk: ["Am", "F", "C", "G", "Am", "F", "C", "G"], mel: [
          "A4 . C5 . E5 . A5 - - - G5 - E5 - D5 -", "C5 - - - - - . . A4 . C5 . F5 - E5 -",
          "E5 . G5 . C6 - - - B5 - G5 - E5 - G5 -", "D5 - - - - - - - . . B4 . D5 . G5 .",
          "A4 . C5 . E5 . A5 - - - G5 - E5 - D5 -", "C5 - - - - - . . A4 . C5 . F5 - A5 -",
          "G5 - - - E5 - G5 - C6 - - - B5 - C6 -", "D6 - - - - - - - B5 - - - G5 - - -"] },
        B: { akk: ["F", "G", "Am", "Am", "F", "G", "E", "E"], mel: [
          "F5 A5 C6 A5 F5 A5 C6 A5 F5 A5 C6 A5 G5 A5 C6 D6", "G5 B5 D6 B5 G5 B5 D6 B5 G5 B5 D6 B5 A5 B5 D6 E6",
          "E6 - - - C6 - - - A5 - - - E5 - - -", "A5 - G5 - E5 - D5 - C5 - D5 - E5 - G5 -",
          "F5 A5 C6 A5 F5 A5 C6 A5 F5 A5 C6 A5 G5 A5 C6 D6", "G5 B5 D6 B5 G5 B5 D6 B5 G5 B5 D6 B5 A5 B5 D6 E6",
          "G#5 - - - B5 - - - E6 - - - D6 - B5 -", "G#5 - - - - - - - . . . . . . . ."] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }],
    },
    {
      name: "Bass-Gewitter", stil: "dubstep", bpm: 140,
      teile: {
        A: { akk: ["Dm", "Bb", "F", "C", "Dm", "Bb", "F", "C"], mel: [
          "D5 - - - F5 - - - A5 - G5 - F5 - E5 -", "F5 - - - - - - - D5 - - - . . . .",
          "C5 - - - F5 - - - A5 - C6 - A5 - G5 -", "G5 - - - - - - - E5 - - - . . C5 D5",
          "D5 - - - F5 - - - A5 - G5 - F5 - E5 -", "F5 - - - D6 - - - C6 - Bb5 - A5 - - -",
          "C6 - - - A5 - - - F5 - G5 - A5 - - -", "G5 - - - - - - - . . . . . . . ."] },
        B: { akk: ["Dm", "Dm", "Bb", "Bb", "F", "F", "C", "C"], wobble: true, mel: [
          "D5 . . . . . . . D5 . . . . . F5 .", ". . . . . . . . A4 . . . C5 . D5 .",
          "F5 . . . . . . . F5 . . . . . D5 .", ". . . . . . . . Bb4 . . . D5 . F5 .",
          "A5 . . . . . . . A5 . . . . . C6 .", ". . . . . . . . F5 . . . A5 . C6 .",
          "G5 . . . . . . . E5 . . . . . C5 .", "D5 - - - E5 - - - G5 - - - C6 - - -"] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }],
    },
    {
      name: "Turbo-Joystick", stil: "sid", bpm: 128,
      teile: {
        A: { akk: ["Em", "C", "G", "D", "Em", "C", "G", "D"], mel: [
          "E5 . G5 . B5 . E6 . D6 - B5 - G5 - A5 -", "G5 - - - E5 - - - C5 - E5 - G5 - - -",
          "D5 . G5 . B5 . D6 . C6 - B5 - A5 - G5 -", "F#5 - - - - - - - A5 - - - D6 - - -",
          "E5 . G5 . B5 . E6 . D6 - B5 - G5 - A5 -", "G5 - - - E5 - G5 - C6 - B5 - G5 - E5 -",
          "D6 - B5 - G5 - B5 - D6 - E6 - F#6 - G6 -", "F#6 - - - - - - - . . . . . . . ."] },
        B: { akk: ["C", "D", "Bm", "Em", "C", "D", "B", "B"], mel: [
          "E6 D6 C6 B5 C6 D6 E6 G6 E6 D6 C6 B5 G5 A5 B5 C6", "F#6 E6 D6 C#6 D6 E6 F#6 A6 F#6 E6 D6 A5 F#5 G5 A5 D6",
          "D6 - - - B5 - - - F#5 - - - B5 - D6 -", "E6 - - - - - - - B5 - - - G5 - - -",
          "E6 D6 C6 B5 C6 D6 E6 G6 E6 D6 C6 B5 G5 A5 B5 C6", "F#6 E6 D6 C#6 D6 E6 F#6 A6 F#6 E6 D6 A5 F#5 G5 A5 D6",
          "D#6 - - - F#6 - - - B6 - - - A6 - F#6 -", "D#6 - - - - - - - . . . . . . . ."] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }],
    },
    {
      // 8-Bit-Konsole: Pulswellen mit schmaler Pulsbreite, Dreieck-Bass, Rausch-Schlagzeug
      name: "Kristallhöhle", stil: "nes", bpm: 150,
      teile: {
        A: { akk: ["C", "G", "Am", "F", "C", "G", "F", "G"], mel: [
          "E5 . G5 . C6 . G5 . E5 . G5 . C6 - D6 -", "D6 - B5 - G5 - - - D5 . G5 . B5 - A5 -",
          "C6 . A5 . E5 . A5 . C6 . E6 . D6 - C6 -", "A5 - - - - - . . F5 . A5 . C6 - A5 -",
          "E5 . G5 . C6 . G5 . E5 . G5 . C6 - D6 -", "D6 - B5 - G5 - B5 - D6 - G6 - F6 - D6 -",
          "C6 - A5 - F5 - A5 - C6 - F6 - E6 - D6 -", "D6 - - - B5 - - - G5 - - - . . . ."] },
        B: { akk: ["Am", "Em", "F", "C", "Am", "Em", "F", "G"], mel: [
          "A5 - - - B5 - C6 - - - B5 - A5 - E5 -", "G5 - - - - - - - E5 . G5 . B5 . G5 .",
          "A5 - - - C6 - F6 - - - E6 - C6 - A5 -", "G5 - - - - - - - C6 . E6 . G6 . E6 .",
          "A5 - - - B5 - C6 - - - B5 - A5 - E5 -", "B5 - - - - - - - G5 . B5 . E6 . D6 .",
          "C6 - - - A5 - - - F6 - - - E6 - D6 -", "D6 - - - - - - - . . G5 A5 B5 . D6 ."] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }, { teil: "B", zweite: true }],
    },
    {
      // Outrun: galoppierender Bass, breite Flaechen, Tom-Wirbel
      name: "Mitternachtsfahrt", stil: "outrun", bpm: 118,
      teile: {
        A: { akk: ["F#m", "D", "A", "E", "F#m", "D", "A", "E"], mel: [
          "F#5 - - - - - C#6 - - - B5 - A5 - G#5 -", "A5 - - - - - - - F#5 - - - D5 - - -",
          "E5 - - - A5 - - - C#6 - - - E6 - D6 -", "C#6 - - - - - - - B5 - - - G#5 - - -",
          "F#5 - - - - - C#6 - - - B5 - A5 - G#5 -", "A5 - - - - - - - D6 - - - F#6 - E6 -",
          "E6 - - - C#6 - - - A5 - - - C#6 - E6 -", "G#6 - - - - - - - E6 - - - B5 - - -"] },
        B: { akk: ["D", "E", "C#m", "F#m", "D", "E", "F#m", "F#m"], mel: [
          "F#6 - E6 - D6 - E6 - - - F#6 - A6 - F#6 -", "E6 - - - - - - - B5 - - - G#5 - B5 -",
          "C#6 - B5 - G#5 - E5 - - - G#5 - C#6 - E6 -", "F#6 - - - - - - - . . . . C#6 - E6 -",
          "F#6 - E6 - D6 - E6 - - - F#6 - A6 - F#6 -", "G#6 - - - - - - - E6 - - - B5 - E6 -",
          "F#6 - - - - - - - C#6 - - - A5 - C#6 -", "F#6 - - - - - - - - - - - . . . ."] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A" }, { teil: "B", zweite: true }],
    },
    {
      // Funk: synkopierter Bass, kurze Akkord-Stoesse, Shuffle
      name: "Pixel-Funk", stil: "funk", bpm: 114, swing: 0.14,
      teile: {
        A: { akk: ["Dm7", "G7", "Dm7", "G7", "Dm7", "G7", "Bbmaj7", "A7"], mel: [
          "D5 . F5 . A5 . . C6 . A5 . G5 . F5 D5 .", ". . B4 . D5 . F5 . . G5 - - F5 . D5 .",
          "D5 . F5 . A5 . . C6 . D6 . C6 . A5 G5 .", "A5 - - - G5 . . F5 . . D5 . . . . .",
          "D5 . F5 . A5 . . C6 . A5 . G5 . F5 D5 .", ". . B4 . D5 . F5 . . A5 - - B5 . A5 .",
          "D6 . . C6 . . A5 . F5 - - - E5 . D5 .", "C#5 - - - E5 - - - G5 - - - A5 . . ."] },
        B: { akk: ["Gm7", "C7", "Fmaj7", "Bbmaj7", "Gm7", "C7", "A7", "A7"], mel: [
          "G5 - - - Bb5 - - - D6 - C6 - Bb5 - A5 -", "G5 - - - - - E5 - - - C5 - E5 - G5 -",
          "A5 - - - C6 - - - E6 - D6 - C6 - A5 -", "F5 - - - - - - - . . D5 . F5 . A5 .",
          "G5 - - - Bb5 - - - D6 - C6 - Bb5 - A5 -", "C6 - - - Bb5 - - - G5 - - - E5 - G5 -",
          "A5 . C#6 . E6 . G6 - - - F6 - E6 - C#6 -", "E6 - - - - - - - . . A5 . C#6 . E6 ."] },
      },
      form: [{ teil: "A", lead: false }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }, { teil: "B" }],
    },
    {
      // noch ein C64-Stueck: froehlich, mit schnellen Laeufen
      name: "Hüpfburg", stil: "sid", bpm: 132,
      teile: {
        A: { akk: ["D", "A", "Bm", "G", "D", "A", "G", "A"], mel: [
          "F#5 . A5 . D6 . A5 . F#6 - E6 - D6 - A5 -", "C#6 - - - E6 - - - A5 - - - . . A5 B5",
          "D6 - - - F#6 - D6 - B5 - - - F#5 - B5 -", "G5 - - - B5 - D6 - G6 - - - F#6 - E6 -",
          "F#5 . A5 . D6 . A5 . F#6 - E6 - D6 - A5 -", "C#6 - - - E6 - A6 - - - G6 - F#6 - E6 -",
          "D6 E6 F#6 G6 B6 - - - G6 F#6 E6 D6 B5 - - -", "A5 - - - C#6 - - - E6 - - - A6 - - -"] },
        B: { akk: ["Bm", "G", "D", "A", "Bm", "G", "Em", "A"], mel: [
          "B5 C#6 D6 F#6 B6 F#6 D6 C#6 B5 C#6 D6 F#6 B6 - A6 -", "G6 - - - D6 - - - B5 - - - G5 - - -",
          "A5 B5 D6 F#6 A6 F#6 D6 B5 A5 B5 D6 F#6 A6 - G6 -", "F#6 - - - E6 - - - C#6 - - - A5 - - -",
          "B5 C#6 D6 F#6 B6 F#6 D6 C#6 B5 C#6 D6 F#6 B6 - A6 -", "G6 - - - B6 - - - D7 - - - B6 - G6 -",
          "E6 - - - G6 - - - B6 - - - A6 - G6 -", "E6 - - - - - - - C#6 - - - A5 - - -"] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }],
    },
    {
      // ruhiger Lo-Fi-Synth: E-Piano, weicher Lead, Shuffle (zum Durchatmen zwischen den flotten Stuecken)
      name: "Sternenstaub", stil: "chill", bpm: 96, swing: 0.2,
      teile: {
        A: { akk: ["Fmaj7", "Am7", "Bbmaj7", "C7", "Fmaj7", "Am7", "Gm7", "C7"], mel: [
          "A5 - - - C6 - - - A5 - G5 - F5 - - -", "E5 - - - - - - - . . C5 . E5 . G5 .",
          "F5 - - - A5 - - - D6 - - - C6 - A5 -", "G5 - - - - - - - - - - - . . . .",
          "A5 - - - C6 - - - A5 - G5 - F5 - - -", "E5 - - - - - G5 - - - C6 - - - E6 -",
          "D6 - - - - - - - Bb5 - - - G5 - A5 -", "G5 - - - - - - - E5 - - - C5 - - -"] },
        B: { akk: ["Dm7", "Am7", "Bbmaj7", "Fmaj7", "Dm7", "Am7", "Gm7", "C7"], mel: [
          "F6 - - - E6 - D6 - - - A5 - - - . .", "C6 - - - - - - - E5 - G5 - C6 - E6 -",
          "D6 - - - - - - - F5 - A5 - D6 - F6 -", "E6 - - - - - C6 - - - - - . . . .",
          "F6 - - - E6 - D6 - - - A5 - - - . .", "C6 - - - - - - - A5 - C6 - E6 - G6 -",
          "F6 - - - - - D6 - - - Bb5 - - - G5 -", "E6 - - - - - - - - - - - . . . ."] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }],
    },
    {
      // Drum & Bass: Breakbeat, Reese-Bass, lange Lead-Toene darueber
      name: "Diskettenfieber", stil: "dnb", bpm: 172,
      teile: {
        A: { akk: ["Gm", "Eb", "Bb", "F", "Gm", "Eb", "Bb", "D"], mel: [
          "G5 - - - - - - - D6 - - - - - - -", "Eb6 - - - - - - - D6 - - - Bb5 - - -",
          "D6 - - - - - - - F6 - - - - - - -", "C6 - - - - - - - A5 - - - - - - -",
          "G5 - - - - - - - D6 - - - - - - -", "Eb6 - - - - - - - G6 - - - F6 - Eb6 -",
          "D6 - - - - - - - Bb5 - - - D6 - F6 -", "F#6 - - - - - - - - - - - . . . ."] },
        B: { akk: ["Eb", "F", "Gm", "Gm", "Eb", "F", "D", "D"], mel: [
          "G6 . G6 . F6 . Eb6 - - - D6 . Bb5 . . .", "C6 - - - - - - - A5 - - - C6 - F6 -",
          "G6 . G6 . F6 . D6 - - - Bb5 . G5 . . .", "D6 - - - - - - - - - - - . . . .",
          "G6 . G6 . F6 . Eb6 - - - D6 . Bb5 . . .", "C6 - - - - - - - F6 - - - A6 - - -",
          "F#6 - - - - - - - A6 - - - D6 - - -", "F#6 - - - - - - - - - - - . . . ."] },
      },
      form: [{ teil: "A", lead: false, trommel: "hats" }, { teil: "A" }, { teil: "B" }, { teil: "A", zweite: true }, { teil: "B", zweite: true }],
    },
  ];

  const NOTEN = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
  const vorz = v => (v === "#" ? 1 : v === "b" ? -1 : 0);
  function midi(n) {
    const m = n.match(/^([A-G])(#|b)?(\d)$/);
    if (!m) throw new Error("Note " + n);
    return 12 * (+m[3] + 1) + NOTEN[m[1]] + vorz(m[2]);
  }
  const hz = m => 440 * Math.pow(2, (m - 69) / 12);
  function akkord(name) {
    const m = name.match(/^([A-G])(#|b)?(maj7|m7|m|7)?$/);
    if (!m) throw new Error("Akkord " + name);
    let grund = 36 + NOTEN[m[1]] + vorz(m[2]);           // Bass-Lage C2..B2
    if (grund > 43) grund -= 12;
    const art = m[3] || "";
    return { grund, terz: art.startsWith("m") && art !== "maj7" ? 3 : 4,
             sept: art === "maj7" ? 11 : art.endsWith("7") ? 10 : null };
  }

  // Pulswelle mit waehlbarer Breite (wie die Tonerzeuger alter Konsolen)
  const pulsCache = {};
  function puls(ctx, breite) {
    if (pulsCache[breite]) return pulsCache[breite];
    const n = 48, re = new Float32Array(n), im = new Float32Array(n);
    for (let k = 1; k < n; k++) {
      re[k] = Math.sin(2 * Math.PI * k * breite) / (k * Math.PI);
      im[k] = (1 - Math.cos(2 * Math.PI * k * breite)) / (k * Math.PI);
    }
    return (pulsCache[breite] = ctx.createPeriodicWave(re, im));
  }

  let ausgang = null, echo = null, pumpe = null, hallSnare = null, laeuft = false, naechste = 0, timer = null;
  let stueck = Math.floor(Math.random() * STUECKE.length), formPos = 0, takt = 0, letzteNote = null, pauseSeit = 0;

  function bauen(ctx) {
    ausgang = ctx.createGain(); ausgang.connect(klang.ziel());
    // Sidechain-Bus: Flaeche und Bass werden bei jeder Bassdrum kurz leiser ("Pumpen")
    pumpe = ctx.createGain(); pumpe.connect(ausgang);
    // Echo fuer die Melodie
    const verz = ctx.createDelay(1), rueck = ctx.createGain(), daempf = ctx.createBiquadFilter();
    echo = ctx.createGain(); echo.gain.value = 0.3;
    rueck.gain.value = 0.35; daempf.type = "lowpass"; daempf.frequency.value = 2600;
    echo.connect(verz); verz.connect(daempf).connect(rueck).connect(verz); daempf.connect(ausgang);
    echo._verz = verz;
    // kurzer, heller Hall fuer die 80er-Snare
    const laenge = Math.floor(ctx.sampleRate * 0.5), ir = ctx.createBuffer(2, laenge, ctx.sampleRate);
    for (let k = 0; k < 2; k++) { const d = ir.getChannelData(k); for (let i = 0; i < laenge; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / laenge, 1.5); }
    hallSnare = ctx.createConvolver(); hallSnare.buffer = ir;
  }

  function huelle(g, t, laut, dauer, angriff = 0.006, halten = 0.8) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(laut, t + angriff);
    g.gain.setValueAtTime(laut * halten, t + Math.max(angriff + 0.001, Math.min(0.08, dauer * 0.5)));
    g.gain.exponentialRampToValueAtTime(0.0001, t + dauer);
  }

  /* ---------- SID-Lead: PWM aus zwei Saegezaehnen, Portamento, Vibrato ---------- */
  function lead(ctx, m, t, dauer, laut, { von = null, zweite = false } = {}) {
    const f = hz(m);
    const a = ctx.createOscillator(), b = ctx.createOscillator(), minus = ctx.createGain();
    a.type = b.type = "sawtooth"; minus.gain.value = -1;
    [a, b].forEach((o, i) => {
      const d = i ? 1.0035 : 1;                           // Verstimmung -> wandernde Pulsbreite
      if (von !== null && von !== m) { o.frequency.setValueAtTime(hz(von) * d, t); o.frequency.exponentialRampToValueAtTime(f * d, t + 0.045); }
      else o.frequency.setValueAtTime(f * d, t);
    });
    if (dauer > 0.22) {                                   // Vibrato setzt verzoegert ein, wie beim C64
      const lfo = ctx.createOscillator(), tiefe = ctx.createGain();
      lfo.frequency.value = 6; tiefe.gain.setValueAtTime(0, t); tiefe.gain.setValueAtTime(0, t + 0.15);
      tiefe.gain.linearRampToValueAtTime(f * 0.012, t + dauer);
      lfo.connect(tiefe); tiefe.connect(a.frequency); tiefe.connect(b.frequency);
      lfo.start(t); lfo.stop(t + dauer + 0.05);
    }
    const filt = ctx.createBiquadFilter(), g = ctx.createGain();
    filt.type = "lowpass"; filt.frequency.value = zweite ? 1800 : 3400; filt.Q.value = 2;
    a.connect(filt); b.connect(minus).connect(filt);
    filt.connect(g); huelle(g, t, laut, dauer, 0.004, 0.75);
    g.connect(ausgang); if (!zweite) g.connect(echo);
    a.start(t); b.start(t); a.stop(t + dauer + 0.05); b.stop(t + dauer + 0.05);
  }

  /* ---------- Supersaw-Flaeche ---------- */
  function flaeche(ctx, toene, t, dauer, laut) {
    const filt = ctx.createBiquadFilter(), g = ctx.createGain();
    filt.type = "lowpass"; filt.frequency.setValueAtTime(900, t); filt.frequency.linearRampToValueAtTime(1700, t + dauer * 0.6);
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(laut, t + 0.25);
    g.gain.setValueAtTime(laut, t + dauer - 0.15); g.gain.linearRampToValueAtTime(0.0001, t + dauer + 0.1);
    filt.connect(g).connect(pumpe);
    toene.forEach((m, i) => [-0.12, 0.12].forEach(cent => {
      const o = ctx.createOscillator(); o.type = "sawtooth";
      o.frequency.value = hz(m + cent);
      if (ctx.createStereoPanner) { const p = ctx.createStereoPanner(); p.pan.value = cent > 0 ? 0.5 : -0.5; o.connect(p).connect(filt); }
      else o.connect(filt);
      o.start(t); o.stop(t + dauer + 0.15);
    }));
  }

  /* ---------- Bass ---------- */
  function bass(ctx, m, t, dauer, laut, { offen = 600, wobble = null } = {}) {
    const o = ctx.createOscillator(), sub = ctx.createOscillator(), filt = ctx.createBiquadFilter(), g = ctx.createGain();
    o.type = "sawtooth"; sub.type = "sine";
    o.frequency.value = hz(m); sub.frequency.value = hz(m - 12);
    filt.type = "lowpass"; filt.Q.value = wobble ? 9 : 4;
    if (wobble) {   // Filter oeffnet/schliesst je Schritt (Laengen in Sechzehnteln)
      let s = t;
      wobble.forEach(([laenge, sechzehntel]) => {
        const e = s + laenge * sechzehntel;
        filt.frequency.setValueAtTime(180, s);
        filt.frequency.linearRampToValueAtTime(1900, s + (e - s) * 0.45);
        filt.frequency.linearRampToValueAtTime(180, e);
        s = e;
      });
    } else {        // kurzer Filter-"Zupfer"
      filt.frequency.setValueAtTime(offen * 2.2, t); filt.frequency.exponentialRampToValueAtTime(offen * 0.4, t + Math.min(0.25, dauer));
    }
    const sg = ctx.createGain(); sg.gain.value = 0.9;
    o.connect(filt); sub.connect(sg).connect(g); filt.connect(g);
    huelle(g, t, laut, dauer, 0.005, 0.9);
    g.connect(pumpe);
    o.start(t); sub.start(t); o.stop(t + dauer + 0.05); sub.stop(t + dauer + 0.05);
  }

  /* ---------- SID-Akkord-Arpeggio (1/50 s je Ton) ---------- */
  function sidArp(ctx, toene, t, dauer, laut, pan) {
    const o = ctx.createOscillator(), filt = ctx.createBiquadFilter(), g = ctx.createGain();
    o.type = "square";
    for (let s = 0, k = 0; s < dauer; s += 1 / 50, k++) o.frequency.setValueAtTime(hz(toene[k % toene.length]), t + s);
    filt.type = "lowpass"; filt.frequency.value = 3000;
    o.connect(filt).connect(g); huelle(g, t, laut, dauer, 0.003, 0.7);
    if (pan && ctx.createStereoPanner) { const p = ctx.createStereoPanner(); p.pan.value = pan; g.connect(p).connect(ausgang); }
    else g.connect(ausgang);
    o.start(t); o.stop(t + dauer + 0.05);
  }

  /* ---------- Konsolen-Lead: Pulswelle, kurzes Vibrato ---------- */
  function pulsLead(ctx, m, t, dauer, laut, breite = 0.25, mitEcho = true) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.setPeriodicWave(puls(ctx, breite)); o.frequency.setValueAtTime(hz(m), t);
    if (dauer > 0.25) {
      const lfo = ctx.createOscillator(), tiefe = ctx.createGain();
      lfo.frequency.value = 5.5; tiefe.gain.setValueAtTime(0, t); tiefe.gain.setValueAtTime(0, t + 0.18);
      tiefe.gain.linearRampToValueAtTime(hz(m) * 0.01, t + dauer);
      lfo.connect(tiefe).connect(o.frequency); lfo.start(t); lfo.stop(t + dauer + 0.05);
    }
    o.connect(g); huelle(g, t, laut, dauer, 0.002, 0.7);
    g.connect(ausgang); if (mitEcho) g.connect(echo);
    o.start(t); o.stop(t + dauer + 0.05);
  }

  /* ---------- weicher Lead (Dreieck + Sinus eine Oktave hoeher) ---------- */
  function weichLead(ctx, m, t, dauer, laut, von = null, mitEcho = true) {
    const g = ctx.createGain(), filt = ctx.createBiquadFilter();
    filt.type = "lowpass"; filt.frequency.value = 2400;
    [["triangle", 0, 1], ["sine", 12, 0.25]].forEach(([typ, oktave, anteil]) => {
      const o = ctx.createOscillator(), og = ctx.createGain(); o.type = typ;
      if (von !== null && von !== m) { o.frequency.setValueAtTime(hz(von + oktave), t); o.frequency.exponentialRampToValueAtTime(hz(m + oktave), t + 0.07); }
      else o.frequency.setValueAtTime(hz(m + oktave), t);
      og.gain.value = anteil; o.connect(og).connect(filt); o.start(t); o.stop(t + dauer + 0.1);
    });
    filt.connect(g); huelle(g, t, laut, dauer + 0.05, 0.02, 0.85);
    g.connect(ausgang); if (mitEcho) g.connect(echo);
  }

  /* ---------- Dreieck-Bass (Konsole) ---------- */
  function dreieckBass(ctx, m, t, dauer, laut) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = "triangle"; o.frequency.value = hz(m);
    o.connect(g); huelle(g, t, laut, dauer, 0.003, 0.9); g.connect(ausgang);
    o.start(t); o.stop(t + dauer + 0.05);
  }

  /* ---------- kurzer Akkord-Stoss (Funk) ---------- */
  function stoss(ctx, toene, t, dauer, laut) {
    const filt = ctx.createBiquadFilter(), g = ctx.createGain();
    filt.type = "lowpass"; filt.Q.value = 3;
    filt.frequency.setValueAtTime(3200, t); filt.frequency.exponentialRampToValueAtTime(700, t + dauer);
    filt.connect(g).connect(pumpe); huelle(g, t, laut, dauer, 0.003, 0.6);
    toene.forEach((m, i) => {
      const o = ctx.createOscillator(); o.type = "sawtooth"; o.frequency.value = hz(m) * (i % 2 ? 1.002 : 0.998);
      o.connect(filt); o.start(t); o.stop(t + dauer + 0.05);
    });
  }

  /* ---------- E-Piano (FM: Sinus moduliert Sinus, Glockenanschlag klingt ab) ---------- */
  function epiano(ctx, toene, t, dauer, laut) {
    toene.forEach((m, i) => {
      const traeger = ctx.createOscillator(), mod = ctx.createOscillator(), index = ctx.createGain(), g = ctx.createGain();
      const f = hz(m), tt = t + i * 0.012;                 // leicht "gerollt" angeschlagen
      traeger.frequency.value = f; mod.frequency.value = f;
      index.gain.setValueAtTime(f * 1.6, tt); index.gain.exponentialRampToValueAtTime(f * 0.05, tt + 0.9);
      mod.connect(index).connect(traeger.frequency);
      g.gain.setValueAtTime(0.0001, tt); g.gain.linearRampToValueAtTime(laut, tt + 0.008);
      g.gain.exponentialRampToValueAtTime(laut * 0.35, tt + 0.6); g.gain.exponentialRampToValueAtTime(0.0001, tt + dauer);
      traeger.connect(g);
      if (ctx.createStereoPanner) { const p = ctx.createStereoPanner(); p.pan.value = (i - 1.5) * 0.25; g.connect(p).connect(ausgang); }
      else g.connect(ausgang);
      [traeger, mod].forEach(o => { o.start(tt); o.stop(tt + dauer + 0.05); });
    });
  }

  /* ---------- Reese-Bass (Drum & Bass): zwei verstimmte Saegezaehne, wanderndes Filter ---------- */
  function reese(ctx, m, t, dauer, laut) {
    const filt = ctx.createBiquadFilter(), g = ctx.createGain(), lfo = ctx.createOscillator(), tiefe = ctx.createGain();
    filt.type = "lowpass"; filt.Q.value = 5; filt.frequency.value = 450;
    lfo.frequency.value = 0.9; tiefe.gain.value = 300; lfo.connect(tiefe).connect(filt.frequency);
    [0.994, 1.006].forEach(d => {
      const o = ctx.createOscillator(); o.type = "sawtooth"; o.frequency.value = hz(m) * d;
      o.connect(filt); o.start(t); o.stop(t + dauer + 0.05);
    });
    const sub = ctx.createOscillator(), sg = ctx.createGain(); sub.type = "sine"; sub.frequency.value = hz(m - 12); sg.gain.value = 0.8;
    sub.connect(sg).connect(g); sub.start(t); sub.stop(t + dauer + 0.05);
    filt.connect(g); huelle(g, t, laut, dauer, 0.01, 0.95); g.connect(pumpe);
    lfo.start(t); lfo.stop(t + dauer + 0.05);
  }

  /* ---------- Schlagzeug ---------- */
  let rausch = null;
  function rauschen(ctx) {
    if (!rausch) {
      rausch = ctx.createBuffer(1, ctx.sampleRate * 0.5, ctx.sampleRate);
      const d = rausch.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    const q = ctx.createBufferSource(); q.buffer = rausch; return q;
  }
  function kick(ctx, t, laut = 0.3) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.setValueAtTime(160, t); o.frequency.exponentialRampToValueAtTime(45, t + 0.11);
    g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.32);
    o.connect(g).connect(ausgang); o.start(t); o.stop(t + 0.35);
    // Sidechain: Flaeche/Bass kurz wegdruecken
    pumpe.gain.cancelScheduledValues(t);
    pumpe.gain.setValueAtTime(0.35, t); pumpe.gain.linearRampToValueAtTime(1, t + 0.22);
  }
  function snare(ctx, t, laut = 0.13) {
    const q = rauschen(ctx), f = ctx.createBiquadFilter(), g = ctx.createGain(), h = ctx.createGain();
    f.type = "bandpass"; f.frequency.value = 2000; f.Q.value = 0.7;
    g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.18);
    q.connect(f).connect(g).connect(ausgang);
    // Gated Reverb: voller Hall, nach 0,22 s hart abgeschnitten
    h.gain.setValueAtTime(laut * 0.9, t); h.gain.setValueAtTime(laut * 0.9, t + 0.2); h.gain.linearRampToValueAtTime(0.0001, t + 0.24);
    f.connect(h).connect(hallSnare); hallSnare.connect(ausgang);
    const o = ctx.createOscillator(), og = ctx.createGain();   // Koerper
    o.type = "triangle"; o.frequency.setValueAtTime(240, t); o.frequency.exponentialRampToValueAtTime(130, t + 0.08);
    og.gain.setValueAtTime(laut * 0.7, t); og.gain.exponentialRampToValueAtTime(0.0001, t + 0.1);
    o.connect(og).connect(ausgang); o.start(t); o.stop(t + 0.12);
    q.start(t); q.stop(t + 0.3);
  }
  function hat(ctx, t, laut = 0.025, offen = false) {
    const q = rauschen(ctx), f = ctx.createBiquadFilter(), g = ctx.createGain();
    f.type = "highpass"; f.frequency.value = 7500;
    const d = offen ? 0.16 : 0.03;
    g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(0.0001, t + d);
    q.connect(f).connect(g).connect(ausgang); q.start(t); q.stop(t + d + 0.02);
  }
  function tom(ctx, t, f, laut = 0.11) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.setValueAtTime(f, t); o.frequency.exponentialRampToValueAtTime(f * 0.55, t + 0.25);
    g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.3);
    o.connect(g).connect(ausgang); g.connect(hallSnare); o.start(t); o.stop(t + 0.32);
  }
  function rim(ctx, t, laut = 0.06) {         // Rimshot/Klick fuer ruhige Stuecke
    const q = rauschen(ctx), f = ctx.createBiquadFilter(), g = ctx.createGain();
    f.type = "bandpass"; f.frequency.value = 3200; f.Q.value = 2.5;
    g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
    q.connect(f).connect(g).connect(ausgang); q.start(t); q.stop(t + 0.08);
    const o = ctx.createOscillator(), og = ctx.createGain(); o.type = "triangle"; o.frequency.value = 820;
    og.gain.setValueAtTime(laut * 0.6, t); og.gain.exponentialRampToValueAtTime(0.0001, t + 0.03);
    o.connect(og).connect(ausgang); o.start(t); o.stop(t + 0.05);
  }
  function chipTrommel(ctx, t, art, laut) {   // Konsolen-Schlagzeug: kurzes Rauschen / Dreieck-Fall
    if (art === "kick") {
      const o = ctx.createOscillator(), g = ctx.createGain(); o.type = "triangle";
      o.frequency.setValueAtTime(220, t); o.frequency.exponentialRampToValueAtTime(40, t + 0.09);
      g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.14);
      o.connect(g).connect(ausgang); o.start(t); o.stop(t + 0.16);
      return;
    }
    const q = rauschen(ctx), f = ctx.createBiquadFilter(), g = ctx.createGain();
    const d = art === "snare" ? 0.12 : 0.025;
    f.type = art === "snare" ? "bandpass" : "highpass"; f.frequency.value = art === "snare" ? 1800 : 6000;
    g.gain.setValueAtTime(laut, t); g.gain.exponentialRampToValueAtTime(0.0001, t + d);
    q.connect(f).connect(g).connect(ausgang); q.start(t); q.stop(t + d + 0.02);
  }

  /* ---------- ein Takt ---------- */
  function taktPlanen(ctx, t0) {
    const s = STUECKE[stueck], abschnitt = s.form[formPos], teil = s.teile[abschnitt.teil];
    const sz = 60 / s.bpm / 4, i = takt % 8;                    // Sechzehntel-Laenge
    const { grund, terz, sept } = akkord(teil.akk[i]);
    const toene = [grund + 24, grund + 24 + terz, grund + 31];
    const vier = sept !== null ? [...toene, grund + 24 + sept] : toene;   // mit Septime (Funk, Chill)
    const nurHats = abschnitt.trommel === "hats";
    const sw = (s.swing || 0) * sz;
    const zeit = k => t0 + k * sz + (k % 2 ? sw : 0);        // Shuffle: jede zweite Sechzehntel spaeter
    const st = s.stil;

    // Flaeche (nicht in den trockenen Chip-Stuecken und nicht im Funk)
    if (st !== "sid" && st !== "nes" && st !== "funk")
      flaeche(ctx, vier, t0, 16 * sz, st === "dubstep" ? 0.018 : st === "chill" ? 0.012 : st === "dnb" ? 0.016 : 0.022);

    // Bass
    if (st === "synthwave") {                              // treibende Achtel-Oktaven
      for (let k = 0; k < 16; k += 2) bass(ctx, grund + (k % 4 === 2 ? 12 : 0), t0 + k * sz, sz * 1.7, 0.09, { offen: 500 });
    } else if (st === "dubstep") {
      if (teil.wobble && !nurHats) {
        const muster = i % 2 ? [[2, sz], [2, sz], [1, sz], [1, sz], [1, sz], [1, sz], [8, sz]] : [[4, sz], [4, sz], [2, sz], [2, sz], [4 / 3, sz], [4 / 3, sz], [4 / 3, sz]];
        bass(ctx, grund, t0, 16 * sz, 0.12, { wobble: muster });
      } else bass(ctx, grund, t0, 16 * sz, 0.1, { offen: 300 });        // tiefer Sub-Bass
    } else if (st === "sid") {                             // SID: huepfender Sechzehntel-Bass
      const muster = [0, 0, 12, 0, 7, 0, 12, 0, 0, 0, 12, 0, 7, 12, 10, 12];
      muster.forEach((st2, k) => bass(ctx, grund + st2, t0 + k * sz, sz * 0.8, 0.07, { offen: 900 }));
    } else if (st === "nes") {                             // Dreieck huepft zwischen zwei Oktaven
      for (let k = 0; k < 16; k += 2) dreieckBass(ctx, grund + 12 + (k % 4 === 2 ? 12 : 0) + (k === 14 ? 7 : 0), t0 + k * sz, sz * 1.6, 0.16);
    } else if (st === "outrun") {                          // Galopp: da – dada
      for (let k = 0; k < 16; k += 4) [[0, 1.6], [2, 0.9], [3, 0.9]].forEach(([d, l]) =>
        bass(ctx, grund + (k === 8 && d === 0 ? 12 : 0), t0 + (k + d) * sz, sz * l, 0.075, { offen: 650 }));
    } else if (st === "funk") {                            // synkopiert, mit Oktav-"Plopp"
      [[0, 0, 2], [3, 12, 1], [6, 0, 1], [7, 10, 1], [8, 0, 2], [11, 12, 1], [13, 7, 1], [14, 10, 2]].forEach(([k, iv, l]) =>
        bass(ctx, grund + iv, zeit(k), sz * l * 0.9, 0.1, { offen: 1100 }));
    } else if (st === "chill") {                           // runde, lange Toene
      [[0, 0, 6], [7, 0, 1], [8, 7, 5], [14, 12, 2]].forEach(([k, iv, l]) => bass(ctx, grund + iv, zeit(k), sz * l * 0.95, 0.09, { offen: 260 }));
    } else if (st === "dnb") {                             // Reese ueber den ganzen Takt
      if (!nurHats) reese(ctx, grund + 12, t0, 16 * sz, 0.08);
      else bass(ctx, grund, t0, 16 * sz, 0.07, { offen: 250 });
    }

    // Akkord-Begleitung
    if (st === "sid") {
      for (let k = 0; k < 16; k += 4) sidArp(ctx, [toene[0], toene[1], toene[2], toene[0] + 12], t0 + k * sz + 2 * sz, sz * 1.8, 0.022, k % 8 ? 0.3 : -0.3);
    } else if (st === "nes") {                             // schnelles Arpeggio auf jeder zweiten Achtel
      for (let k = 2; k < 16; k += 4) sidArp(ctx, [toene[0] + 12, toene[1] + 12, toene[2] + 12], t0 + k * sz, sz * 1.5, 0.014, k % 8 === 2 ? -0.35 : 0.35);
    } else if (st === "funk") {                            // kurze Stoesse auf "und"
      [6, 14].forEach(k => stoss(ctx, vier.map(x => x + 12), zeit(k), sz * 1.4, 0.03));
      if (i % 2) stoss(ctx, vier.map(x => x + 12), zeit(3), sz * 0.8, 0.02);
    } else if (st === "chill") {                           // E-Piano: Anschlag auf 1, leiser Nachschlag
      epiano(ctx, vier.map(x => x + 12), t0, 14 * sz, 0.038);
      epiano(ctx, vier.slice(1).map(x => x + 12), zeit(11), 5 * sz, 0.015);
    } else if (st !== "dnb") {
      const arp = [0, 1, 2, 1, 0, 2, 1, 2];               // Synthwave-Sequenzer-Arp (Sechzehntel, mit Echo-Gefuehl)
      for (let k = 0; k < 16; k++) {
        const t = t0 + k * sz, m = toene[arp[k % 8]] + 12;
        const o = ctx.createOscillator(), f = ctx.createBiquadFilter(), g = ctx.createGain();
        o.type = "sawtooth"; o.frequency.value = hz(m);
        f.type = "lowpass"; f.frequency.setValueAtTime(2600, t); f.frequency.exponentialRampToValueAtTime(500, t + sz * 0.9);
        huelle(g, t, k % 4 === 0 ? 0.02 : 0.013, sz * 0.9, 0.002, 0.6);
        o.connect(f).connect(g);
        if (ctx.createStereoPanner) { const p = ctx.createStereoPanner(); p.pan.value = k % 2 ? 0.45 : -0.45; g.connect(p).connect(ausgang); } else g.connect(ausgang);
        o.start(t); o.stop(t + sz);
      }
    }

    // Schlagzeug
    for (let k = 0; k < 16; k++) {
      const t = zeit(k);
      if (st === "dubstep") {                              // Halftime: Kick auf 1, Snare auf 3
        if (k % 2 === 0) hat(ctx, t, k % 4 === 0 ? 0.03 : 0.018);
        if (nurHats) continue;
        if (k === 0 || (k === 10 && i % 2) || (k === 14 && i % 4 === 3)) kick(ctx, t, 0.32);
        if (k === 8) snare(ctx, t, 0.15);
      } else if (st === "nes") {
        chipTrommel(ctx, t, "hat", k % 2 ? 0.02 : 0.035);
        if (nurHats) continue;
        if (k === 0 || k === 8 || (k === 10 && i % 2)) chipTrommel(ctx, t, "kick", 0.3);
        if (k === 4 || k === 12) chipTrommel(ctx, t, "snare", 0.09);
      } else if (st === "funk") {
        hat(ctx, t, k % 4 === 2 ? 0.03 : k % 2 ? 0.012 : 0.02, k === 6 && i % 2 === 0);
        if (nurHats) continue;
        if (k === 0 || k === 6 || k === 10) kick(ctx, t, 0.27);
        if (k === 4 || k === 12) snare(ctx, t, 0.12);
        if (k === 7 || k === 15) snare(ctx, t, 0.025);    // Geister-Schlaege
      } else if (st === "chill") {
        if (k % 2 === 0) hat(ctx, t, k % 4 === 2 ? 0.022 : 0.013, k === 14 && i % 4 === 3);
        if (nurHats) continue;
        if (k === 0 || k === 10 || (k === 7 && i % 2)) kick(ctx, t, 0.2);
        if (k === 4 || k === 12) rim(ctx, t, 0.05);
      } else if (st === "dnb") {                           // Breakbeat
        if (k % 2 === 0) hat(ctx, t, k % 4 === 2 ? 0.03 : 0.018, k === 14 && i % 2 === 1);
        if (nurHats) continue;
        if (k === 0 || k === 10 || (k === 7 && i % 4 === 1)) kick(ctx, t, 0.3);
        if (k === 4 || k === 12) snare(ctx, t, 0.14);
        if (k === 9 || (k === 15 && i % 2 === 0)) snare(ctx, t, 0.035);
      } else {                                             // synthwave, outrun, sid
        hat(ctx, t, k % 4 === 2 ? 0.032 : 0.016, k === 14 && i % 2 === 1);
        if (nurHats) continue;
        if (k % 4 === 0) kick(ctx, t, st === "sid" ? 0.24 : 0.28);
        if (k === 4 || k === 12) snare(ctx, t, st === "sid" ? 0.1 : 0.13);
        if (st === "sid" && k === 15 && i % 4 === 3) snare(ctx, t, 0.07);
      }
    }
    // Wirbel am Ende des Abschnitts
    if (i === 7 && !nurHats) {
      if (st === "outrun") [12, 13, 14, 15].forEach((k, n) => tom(ctx, t0 + k * sz, 260 - n * 45));
      else if (st === "nes") for (let k = 12; k < 16; k++) chipTrommel(ctx, t0 + k * sz, "snare", 0.05 + (k - 12) * 0.015);
      else if (st === "chill") rim(ctx, zeit(15), 0.04);
      else if (st !== "funk") for (let k = 12; k < 16; k++) snare(ctx, t0 + k * sz, 0.05 + (k - 12) * 0.02);
    }

    // Melodie
    if (abschnitt.lead === false) { letzteNote = null; return; }
    const zeichen = teil.mel[i].split(/\s+/);
    for (let k = 0; k < 16; k++) {
      const z = zeichen[k];
      if (!z || z === "-") continue;
      if (z === ".") { letzteNote = null; continue; }
      let lang = 1;
      while (zeichen[k + lang] === "-") lang++;
      const m = midi(z), t = zeit(k), d = sz * lang * 0.95;
      const zweit = m - (terz === 3 ? 3 : 4);             // zweite Stimme eine Terz tiefer
      if (st === "nes") {
        pulsLead(ctx, m, t, d, 0.036, 0.25);
        if (abschnitt.zweite) pulsLead(ctx, zweit, t, d, 0.018, 0.125, false);
      } else if (st === "chill") {
        weichLead(ctx, m, t, d, 0.06, lang >= 2 ? letzteNote : null);
        if (abschnitt.zweite) weichLead(ctx, zweit, t, d, 0.025, null, false);
      } else {
        lead(ctx, m, t, d, 0.05, { von: lang >= 2 ? letzteNote : null });
        if (abschnitt.zweite) lead(ctx, zweit, t, d, 0.022, { zweite: true });
      }
      letzteNote = m;
    }
  }

  // Lautstaerke des Musik-Busses / Tiefpunkt beim Ueberblenden – mal dem eigenen Musik-Regler (Lautstaerke-Fenster)
  const voll = () => 0.6 * musikFaktor(), leise = () => 0.06 * musikFaktor();

  function planer() {
    const ctx = klang.kontext();
    if (!ctx || !laeuft) return;
    while (naechste < ctx.currentTime + 0.5) {
      const s = STUECKE[stueck], taktLaenge = 16 * 60 / s.bpm / 4;
      // Die letzten zwei Takte eines Stuecks sanft ausblenden …
      if (formPos === s.form.length - 1 && takt % 8 === 6) {
        ausgang.gain.setValueAtTime(voll(), naechste);
        ausgang.gain.exponentialRampToValueAtTime(leise(), naechste + 2 * taktLaenge);
      }
      taktPlanen(ctx, naechste);
      naechste += taktLaenge;
      takt++;
      if (takt % 8 === 0) {
        formPos++;
        if (formPos >= s.form.length) {        // … und das naechste Stueck direkt anschliessen und einblenden
          formPos = 0; takt = 0; letzteNote = null;
          stueck = (stueck + 1) % STUECKE.length;
          echo._verz.delayTime.setValueAtTime(0.75 * 60 / STUECKE[stueck].bpm, naechste);
          naechste += 0.25;                    // Echo und Flaechen des alten Stuecks klingen hinein
          ausgang.gain.setValueAtTime(leise(), naechste);
          ausgang.gain.exponentialRampToValueAtTime(voll(), naechste + 6);
        }
      }
    }
  }

  function an() {
    const ctx = klang.kontext();
    if (laeuft || !ctx || ctx.state !== "running") return;
    if (!ausgang) bauen(ctx);
    ausgang.gain.cancelScheduledValues(ctx.currentTime);
    ausgang.gain.setValueAtTime(0.0001, ctx.currentTime);
    ausgang.gain.exponentialRampToValueAtTime(voll(), ctx.currentTime + 2);      // sanft einblenden
    echo._verz.delayTime.value = 0.75 * 60 / STUECKE[stueck].bpm;             // punktierte Achtel
    // Nur kurz unterbrochen (anderes Fenster, Video, Lautstaerke kurz auf 0)? Dann am Anfang
    // des Abschnitts weitermachen, statt das Stueck abzubrechen. Nach laengerer Pause: naechstes Stueck.
    if (pauseSeit && Date.now() - pauseSeit < 90000) takt -= takt % 8;
    else { if (pauseSeit) stueck = (stueck + 1) % STUECKE.length; takt = 0; formPos = 0; }
    pauseSeit = 0;
    laeuft = true; letzteNote = null; naechste = ctx.currentTime + 0.1;
    timer = setInterval(planer, 120);
    planer();
  }

  function aus() {
    const ctx = klang.kontext();
    if (!laeuft) return;
    laeuft = false; clearInterval(timer);
    pauseSeit = Date.now();                    // an() entscheidet: weiterspielen oder naechstes Stueck
    if (ctx && ausgang) {
      ausgang.gain.cancelScheduledValues(ctx.currentTime);
      ausgang.gain.setValueAtTime(Math.max(0.0001, ausgang.gain.value), ctx.currentTime);
      ausgang.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.8);
      const alt = ausgang; ausgang = null; echo = null; pumpe = null; setTimeout(() => alt.disconnect(), 3000);
    }
  }

  /** Selbsttest: liest alle Noten und Akkorde -> Liste der Fehler (leer = alles gut) */
  function pruefen() {
    const fehler = [];
    STUECKE.forEach(s => Object.entries(s.teile).forEach(([n, t]) => {
      if (t.akk.length !== 8 || t.mel.length !== 8) fehler.push(`${s.name} ${n}: nicht 8 Takte`);
      t.akk.forEach(a => { try { akkord(a); } catch (e) { fehler.push(`${s.name} ${n}: ${e.message}`); } });
      t.mel.forEach((z, i) => {
        const teile = z.split(/\s+/);
        if (teile.length !== 16) fehler.push(`${s.name} ${n} Takt ${i + 1}: ${teile.length} Sechzehntel`);
        teile.forEach(x => { if (x !== "-" && x !== ".") try { midi(x); } catch (e) { fehler.push(`${s.name}: ${e.message}`); } });
      });
    }));
    return fehler;
  }

  /** Zum Ausprobieren: ein bestimmtes Stueck starten (Nummer in STUECKE) */
  function spiele(nr) { aus(); pauseSeit = 0; takt = 0; formPos = 0; stueck =((nr % STUECKE.length) + STUECKE.length) % STUECKE.length; setTimeout(an, 900); }

  /** Musik-Regler geaendert: sofort uebernehmen */
  function regeln() {
    const ctx = klang.kontext();
    if (!laeuft || !ctx || !ausgang) return;
    ausgang.gain.cancelScheduledValues(ctx.currentTime);
    ausgang.gain.setValueAtTime(voll(), ctx.currentTime);
  }

  return { an, aus, regeln, laeuft: () => laeuft, stueck: () => STUECKE[stueck].name, namen: () => STUECKE.map(x => x.name), pruefen, spiele };
})();

/** Eigener Regler fuer die Hintergrundmusik (0–100, Standard 50 = wie bisher) -> Faktor 0…2 */
function musikFaktor() {
  const w = (zustand.einstellungen || {}).musik_lautstaerke;
  return Math.max(0.0001, (typeof w === "number" ? w : 50) / 50);
}

/** Soll gerade Musik laufen? Wird regelmaessig und bei Aenderungen aufgerufen. */
function musikAnpassen() {
  const gewollt = (zustand.einstellungen || {}).musik !== false && (zustand.einstellungen || {}).musik_lautstaerke !== 0;
  const still = zustand.laeuft || document.hidden || zustand.musikHier === false || !!document.querySelector(".video-gross") ||
    (typeof soundtrackSpielt === "function" && soundtrackSpielt()) || !!document.querySelector("#fern-ansicht") ||
    (zustand.lautstaerke !== undefined && zustand.lautstaerke <= 0);
  // Retro-Internetradio gewaehlt und erreichbar? Dann das Radio, sonst die eingebaute Musik
  const wahl = (zustand.einstellungen || {}).radio;
  const sender = typeof radio !== "undefined" ? radio.aufloesen(wahl === undefined ? "zufall" : wahl) : "";
  const mitRadio = !!sender && !radio.gestoert();
  if (gewollt && !still && mitRadio) { musik.aus(); radio.an(sender); return; }
  if (typeof radio !== "undefined") radio.aus();
  if (gewollt && !still) musik.an(); else musik.aus();
}

setInterval(musikAnpassen, 1000);
document.addEventListener("visibilitychange", musikAnpassen);
// Browser erlauben Ton erst nach der ersten Eingabe – dann sofort loslegen
["pointerdown", "keydown"].forEach(e => document.addEventListener(e, () => setTimeout(musikAnpassen, 50)));

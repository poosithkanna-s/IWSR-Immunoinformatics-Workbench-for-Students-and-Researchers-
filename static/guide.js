/* IWSR on-screen guide.
 * Explains, step by step, what the antigen analysis did to the user's own
 * sequence. Everything is scripted and reads real numbers from the result.
 * No network calls and no AI service. Optional read-aloud uses the browser's
 * own speech feature (off by default; the spoken text never contains the
 * sequence itself). */
(function () {
  "use strict";

  var dataEl = document.getElementById("guide-data");
  var root = document.getElementById("guide-root");
  if (!dataEl || !root) { return; }

  var d;
  try { d = JSON.parse(dataEl.textContent); } catch (err) { return; }
  if (!d || !d.profile || !d.profile.length) { return; }

  var NS = "http://www.w3.org/2000/svg";
  var reduceMotion = !!(window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  var first = d.kt_first_position;
  var n = d.profile.length;
  var last = first + n - 1;
  var regions = d.regions || [];

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text !== undefined) { e.textContent = text; }
    return e;
  }
  function svgEl(tag, attrs) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) { if (attrs.hasOwnProperty(k)) { e.setAttribute(k, attrs[k]); } }
    return e;
  }
  function fmt(x, p) { return Number(x).toFixed(p); }

  /* ---------- the script the guide follows ---------- */
  var longest = null;
  regions.forEach(function (r) { if (!longest || r.length > longest.length) { longest = r; } });

  var steps = [
    {
      title: "Hello",
      chart: "none",
      text: "I am the IWSR guide. Your sequence has " + d.length +
        " residues. I will show, step by step, what the analysis did with it."
    },
    {
      title: "1. Cleaning and checking",
      chart: "none",
      text: "The text was cleaned first: any FASTA header line was dropped, spaces and " +
        "line breaks were removed, and the letters were made upper case. Every letter " +
        "then had to be one of the 20 standard amino acids, and the length had to be " +
        "between 20 and 5000 residues."
    },
    {
      title: "2. Sliding a 7-residue window",
      chart: "window",
      text: "Each amino acid has a published antigenic propensity (Kolaskar and Tongaonkar, " +
        "1990). I averaged those values inside a window of 7 residues and moved the " +
        "window along one residue at a time. That gave " + n + " scores, one for the " +
        "middle residue of each window. The first 3 and last 3 residues get no score, " +
        "because a full window does not fit around them."
    },
    {
      title: "3. Choosing the threshold",
      chart: "threshold",
      text: "The average of all scores is " + fmt(d.kt_average, 3) + ". " +
        (d.kt_average > 1.0
          ? "That is above 1.0, so the threshold is the fixed value 1.0. "
          : "That is not above 1.0, so this protein's own average becomes the threshold. ") +
        "Residues scoring above the dashed line (" + fmt(d.kt_threshold, 3) +
        ") are candidates for being antigenic."
    },
    {
      title: "4. Finding regions",
      chart: "regions",
      text: "A region needs at least 6 consecutive residues above the threshold. " +
        (regions.length === 0
          ? "No stretch was long enough. That is a valid result, not an error."
          : "I found " + regions.length + (regions.length === 1 ? " region" : " regions") +
            ". The longest covers residues " + longest.start + " to " + longest.end +
            " (" + longest.length + " residues). All of them are shaded and listed in the table below.")
    },
    {
      title: "5. Overall properties",
      chart: "regions",
      text: "Molecular weight is about " + fmt(d.molecular_weight / 1000, 1) +
        " kDa and the isoelectric point is " + fmt(d.isoelectric_point, 2) +
        ". GRAVY is " + fmt(d.gravy, 3) + ": " +
        (d.gravy > 0
          ? "positive values mean more water-repelling (hydrophobic) overall. "
          : "negative values mean more water-loving (hydrophilic) overall. ") +
        "The instability index is " + fmt(d.instability_index, 1) + ", so the protein is predicted " +
        (d.predicted_unstable ? "unstable" : "stable") + " in a test tube (cut-off 40)."
    },
    {
      title: "6. What this does not tell you",
      chart: "regions",
      text: "Independent evaluations since 2020 report modest accuracy for B-cell epitope " +
        "predictors (Galanis and colleagues, 2021; Cia and colleagues, 2023), and this page " +
        "uses a classical baseline method. Treat these regions as ideas for a laboratory to " +
        "test, not as results. This is a teaching tool and not medical advice."
    }
  ];

  /* ---------- read aloud (optional) ---------- */
  var synth = window.speechSynthesis;
  var canSpeak = !!(synth && window.SpeechSynthesisUtterance);
  var speakOn = false, speakRate = 1, speakVoice = "", speakToken = 0;

  // Spoken forms of terms that speech engines read badly.
  var PRONOUNCE = [
    [/\bkDa\b/g, "kilodaltons"],
    [/\bIWSR\b/g, "I W S R"],
    [/\bGRAVY\b/g, "gravy"]
  ];

  function speechText(st) {
    var t = st.title.replace(/^\d+\.\s*/, "") + ". " + st.text;
    PRONOUNCE.forEach(function (p) { t = t.replace(p[0], p[1]); });
    return t;
  }

  // Split into sentences without breaking decimals such as 1.027.
  function sentences(t) {
    return t.replace(/([.!?])\s+/g, "$1\u0001").split("\u0001")
      .map(function (x) { return x.trim(); })
      .filter(function (x) { return x.length > 0; });
  }

  function englishVoices() {
    var all = (canSpeak && synth.getVoices && synth.getVoices()) || [];
    return Array.prototype.filter.call(all, function (v) { return /^en([-_]|$)/i.test(v.lang); });
  }

  function findVoice(name) {
    var vs = englishVoices(), i;
    if (name) {
      for (i = 0; i < vs.length; i++) { if (vs[i].name === name) { return vs[i]; } }
    }
    // automatic: prefer on-device voices, and Indian English first
    var tiers = [
      function (v) { return v.localService && /^en[-_]IN$/i.test(v.lang); },
      function (v) { return v.localService; },
      function (v) { return /^en[-_]IN$/i.test(v.lang); }
    ];
    for (var t = 0; t < tiers.length; t++) {
      for (i = 0; i < vs.length; i++) { if (tiers[t](vs[i])) { return vs[i]; } }
    }
    return vs.length ? vs[0] : null;
  }

  function cancelSpeech() {
    speakToken++;
    if (canSpeak) { synth.cancel(); }
  }

  /* ---------- chart ---------- */
  var W = 600, H = 210, ML = 46, MR = 12, MT = 14, MB = 32;

  function buildChart(mode) {
    var lo = Math.min.apply(null, d.profile), hi = Math.max.apply(null, d.profile);
    lo = Math.min(lo, d.kt_threshold) - 0.02;
    hi = Math.max(hi, d.kt_threshold) + 0.02;
    var span = Math.max(1, last - first);

    function X(pos) { return ML + (pos - first) / span * (W - ML - MR); }
    function Y(v) { return MT + (hi - v) / (hi - lo) * (H - MT - MB); }

    var s = svgEl("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "class": "guide-svg" });
    s.setAttribute("aria-label",
      "Line chart of antigenic propensity along the sequence, residues " + first + " to " + last +
      ". Threshold " + fmt(d.kt_threshold, 3) + ". " + regions.length + " predicted regions.");

    var i;
    if (mode === "regions") {
      for (i = 0; i < regions.length; i++) {
        s.appendChild(svgEl("rect", {
          "class": "guide-region",
          x: X(regions[i].start), y: MT,
          width: Math.max(2, X(regions[i].end) - X(regions[i].start)), height: H - MT - MB
        }));
      }
    }

    var winRect = null, winDot = null;
    if (mode === "window") {
      winRect = svgEl("rect", { "class": "guide-window", y: MT, height: H - MT - MB, x: ML, width: 4 });
      s.appendChild(winRect);
    }

    // axes and labels
    s.appendChild(svgEl("line", { "class": "guide-axis", x1: ML, y1: H - MB, x2: W - MR, y2: H - MB }));
    s.appendChild(svgEl("line", { "class": "guide-axis", x1: ML, y1: MT, x2: ML, y2: H - MB }));
    var t;
    t = svgEl("text", { x: ML, y: H - 12, "text-anchor": "start", "class": "guide-label" });
    t.textContent = String(first); s.appendChild(t);
    t = svgEl("text", { x: W - MR, y: H - 12, "text-anchor": "end", "class": "guide-label" });
    t.textContent = String(last); s.appendChild(t);
    t = svgEl("text", { x: (ML + W - MR) / 2, y: H - 2, "text-anchor": "middle", "class": "guide-label" });
    t.textContent = "residue position"; s.appendChild(t);
    t = svgEl("text", { x: ML - 6, y: MT + 8, "text-anchor": "end", "class": "guide-label" });
    t.textContent = fmt(hi, 2); s.appendChild(t);
    t = svgEl("text", { x: ML - 6, y: H - MB, "text-anchor": "end", "class": "guide-label" });
    t.textContent = fmt(lo, 2); s.appendChild(t);

    // profile line (thinned for very long sequences, keeping the peaks)
    var bucket = Math.max(1, Math.ceil(n / 700)), pts = [], j, k, best, bi;
    for (j = 0; j < n; j += bucket) {
      best = d.profile[j]; bi = j;
      for (k = j; k < Math.min(n, j + bucket); k++) {
        if (d.profile[k] > best) { best = d.profile[k]; bi = k; }
      }
      pts.push(fmt(X(first + bi), 1) + "," + fmt(Y(best), 1));
    }
    s.appendChild(svgEl("polyline", { "class": "guide-line", points: pts.join(" ") }));

    if (mode === "threshold" || mode === "regions" || mode === "window") {
      if (mode !== "window") {
        s.appendChild(svgEl("line", {
          "class": "guide-threshold",
          x1: ML, y1: Y(d.kt_threshold), x2: W - MR, y2: Y(d.kt_threshold)
        }));
        t = svgEl("text", { x: W - MR - 2, y: Y(d.kt_threshold) - 4, "text-anchor": "end", "class": "guide-label guide-label-thr" });
        t.textContent = "threshold " + fmt(d.kt_threshold, 3);
        s.appendChild(t);
      }
    }

    if (mode === "window") {
      winDot = svgEl("circle", { "class": "guide-dot", r: 4, cx: ML, cy: Y(d.profile[0]) });
      s.appendChild(winDot);
    }

    return {
      svg: s,
      setWindow: function (idx) {
        var centre = first + idx;
        var x0 = X(Math.max(first, centre - 3)), x1 = X(Math.min(last, centre + 3));
        winRect.setAttribute("x", x0);
        winRect.setAttribute("width", Math.max(3, x1 - x0));
        winDot.setAttribute("cx", X(centre));
        winDot.setAttribute("cy", Y(d.profile[idx]));
      }
    };
  }

  /* ---------- interface ---------- */
  var logo = root.getAttribute("data-logo");

  var toggle = el("button", "guide-toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", "false");
  toggle.setAttribute("aria-controls", "guide-panel");
  if (logo) {
    var img = el("img"); img.src = logo; img.alt = ""; img.width = 34; img.height = 34;
    toggle.appendChild(img);
  }
  toggle.appendChild(el("span", null, "Explain this analysis"));

  var panel = el("section", "guide-panel");
  panel.id = "guide-panel";
  panel.hidden = true;
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", "IWSR guide");

  var head = el("div", "guide-head");
  head.appendChild(el("strong", null, "IWSR Guide"));
  var closeBtn = el("button", "guide-btn guide-close", "Close");
  closeBtn.type = "button";
  closeBtn.setAttribute("aria-label", "Close the guide");
  head.appendChild(closeBtn);

  var bubble = el("div", "guide-bubble");
  bubble.setAttribute("aria-live", "polite");
  var stepTitle = el("h3", "guide-step-title");
  var stepText = el("p", "guide-step-text");
  bubble.appendChild(stepTitle);
  bubble.appendChild(stepText);

  var chartBox = el("div", "guide-chart");

  var progress = el("div", "guide-progress");
  var dots = steps.map(function () { var s = el("span", "guide-dot-nav"); progress.appendChild(s); return s; });
  var counter = el("span", "guide-counter");
  progress.appendChild(counter);

  var controls = el("div", "guide-controls");
  var backBtn = el("button", "guide-btn", "Back");
  var playBtn = el("button", "guide-btn", "Play");
  var nextBtn = el("button", "guide-btn guide-btn-main", "Next");
  [backBtn, playBtn, nextBtn].forEach(function (b) { b.type = "button"; controls.appendChild(b); });

  var listenBtn = null, rateSel = null, voiceSel = null;
  var voiceRow = null;
  if (canSpeak) {
    voiceRow = el("div", "guide-voice");
    listenBtn = el("button", "guide-btn", "Read aloud: off");
    listenBtn.type = "button";
    listenBtn.setAttribute("aria-pressed", "false");

    rateSel = el("select", "guide-select");
    rateSel.setAttribute("aria-label", "Speech speed");
    [["0.8", "Slower"], ["1", "Normal speed"], ["1.2", "Faster"]].forEach(function (o) {
      var opt = el("option", null, o[1]); opt.value = o[0];
      if (o[0] === "1") { opt.selected = true; }
      rateSel.appendChild(opt);
    });

    voiceSel = el("select", "guide-select guide-voice-select");
    voiceSel.setAttribute("aria-label", "Voice");

    voiceRow.appendChild(listenBtn);
    voiceRow.appendChild(rateSel);
    voiceRow.appendChild(voiceSel);
  }

  panel.appendChild(head);
  panel.appendChild(bubble);
  panel.appendChild(chartBox);
  panel.appendChild(progress);
  panel.appendChild(controls);
  if (voiceRow) { panel.appendChild(voiceRow); }

  document.body.appendChild(toggle);
  document.body.appendChild(panel);

  /* ---------- behaviour ---------- */
  var current = 0, animId = null, playTimer = null, playing = false;

  function stopAnim() { if (animId !== null) { cancelAnimationFrame(animId); animId = null; } }
  function stopPlay() {
    playing = false;
    if (playTimer !== null) { clearTimeout(playTimer); playTimer = null; }
    playBtn.textContent = "Play";
  }

  // Play mode: advance after a delay (or after the narration has finished).
  function scheduleAdvance(delay) {
    if (!playing) { return; }
    if (playTimer !== null) { clearTimeout(playTimer); }
    playTimer = setTimeout(function () {
      playTimer = null;
      if (!playing) { return; }
      if (current >= steps.length - 1) { stopPlay(); return; }
      render(current + 1);
    }, delay);
  }

  function updateListenUi() {
    if (!listenBtn) { return; }
    listenBtn.textContent = "Read aloud: " + (speakOn ? "on" : "off");
    listenBtn.setAttribute("aria-pressed", speakOn ? "true" : "false");
    // While the voice is on, stop screen readers announcing the same text twice.
    bubble.setAttribute("aria-live", speakOn ? "off" : "polite");
  }

  function fillVoices() {
    if (!voiceSel) { return; }
    var keep = voiceSel.value;
    voiceSel.textContent = "";
    var auto = el("option", null, "Automatic (on-device English)");
    auto.value = "";
    voiceSel.appendChild(auto);
    englishVoices().forEach(function (v) {
      var opt = el("option", null, v.name + " (" + v.lang + ")" + (v.localService ? "" : " - online"));
      opt.value = v.name;
      voiceSel.appendChild(opt);
    });
    voiceSel.value = keep;
    if (voiceSel.value !== keep) { voiceSel.value = ""; speakVoice = ""; }
  }

  function speakStep(i) {
    cancelSpeech();
    if (playTimer !== null) { clearTimeout(playTimer); playTimer = null; }
    var my = speakToken;
    var parts = sentences(speechText(steps[i]));
    var voice = findVoice(speakVoice);
    setTimeout(function () {
      if (my !== speakToken || !speakOn) { return; }
      parts.forEach(function (text, idx) {
        var u = new window.SpeechSynthesisUtterance(text);
        u.rate = speakRate;
        if (voice) { u.voice = voice; u.lang = voice.lang; } else { u.lang = "en"; }
        if (idx === parts.length - 1) {
          u.onend = function () { if (my === speakToken) { scheduleAdvance(1200); } };
        }
        u.onerror = function (ev) {
          if (my !== speakToken) { return; }
          if (ev && (ev.error === "canceled" || ev.error === "interrupted")) { return; }
          speakOn = false; updateListenUi();      // engine refused: fall back to silent mode
          scheduleAdvance(7000);
        };
        synth.speak(u);
      });
    }, 60);
  }

  function afterRender(i) {
    if (speakOn) { speakStep(i); } else { scheduleAdvance(7000); }
  }

  function render(i) {
    draw(i);
    afterRender(i);
  }

  function draw(i) {
    current = i;
    stopAnim();
    var st = steps[i];
    stepTitle.textContent = st.title;
    stepText.textContent = st.text;
    counter.textContent = "Step " + (i + 1) + " of " + steps.length;
    dots.forEach(function (dot, k) { dot.className = "guide-dot-nav" + (k === i ? " is-active" : ""); });
    backBtn.disabled = (i === 0);
    nextBtn.textContent = (i === steps.length - 1) ? "Start over" : "Next";

    chartBox.textContent = "";
    if (st.chart === "none") {
      chartBox.hidden = true;
      return;
    }
    chartBox.hidden = false;
    var chart = buildChart(st.chart);
    chartBox.appendChild(chart.svg);

    if (st.chart === "window") {
      if (reduceMotion || n < 2) {
        chart.setWindow(Math.floor(n / 2));
      } else {
        var t0 = null, dur = 3600;
        var frame = function (ts) {
          if (t0 === null) { t0 = ts; }
          var p = Math.min(1, (ts - t0) / dur);
          chart.setWindow(Math.round(p * (n - 1)));
          if (p < 1) { animId = requestAnimationFrame(frame); } else { animId = null; }
        };
        chart.setWindow(0);
        animId = requestAnimationFrame(frame);
      }
    }
  }

  function next() { render(current === steps.length - 1 ? 0 : current + 1); }
  function back() { if (current > 0) { render(current - 1); } }

  function openPanel() {
    panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    render(0);
    nextBtn.focus();
  }
  function closePanel() {
    stopAnim(); stopPlay();
    cancelSpeech();
    speakOn = false; updateListenUi();
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus();
  }

  toggle.addEventListener("click", function () { if (panel.hidden) { openPanel(); } else { closePanel(); } });
  closeBtn.addEventListener("click", closePanel);
  nextBtn.addEventListener("click", function () { stopPlay(); next(); });
  backBtn.addEventListener("click", function () { stopPlay(); back(); });
  playBtn.addEventListener("click", function () {
    if (playing) { stopPlay(); cancelSpeech(); return; }
    playing = true;
    playBtn.textContent = "Pause";
    if (speakOn) { speakStep(current); } else { scheduleAdvance(7000); }
  });

  if (listenBtn) {
    listenBtn.addEventListener("click", function () {
      speakOn = !speakOn;
      updateListenUi();
      if (speakOn) { speakStep(current); }
      else { cancelSpeech(); if (playing) { scheduleAdvance(7000); } }
    });
    rateSel.addEventListener("change", function () {
      speakRate = parseFloat(rateSel.value) || 1;
      if (speakOn) { speakStep(current); }
    });
    voiceSel.addEventListener("change", function () {
      speakVoice = voiceSel.value;
      if (speakOn) { speakStep(current); }
    });
    fillVoices();
    if (synth.addEventListener) { synth.addEventListener("voiceschanged", fillVoices); }
    window.addEventListener("pagehide", cancelSpeech);
  }
  panel.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") { closePanel(); }
    else if (ev.key === "ArrowRight") { stopPlay(); if (current < steps.length - 1) { render(current + 1); } }
    else if (ev.key === "ArrowLeft") { stopPlay(); back(); }
  });
})();

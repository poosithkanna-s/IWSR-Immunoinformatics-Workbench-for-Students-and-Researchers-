/* IWSR on-screen guide.
 * Explains, step by step, what the antigen analysis did to the user's own
 * sequence. Everything is scripted and reads real numbers from the result.
 * No network calls, no AI service, nothing leaves the browser. */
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
      text: "Propensity methods find real epitopes only a little better than guessing " +
        "(Blythe and Flower, 2005). Treat these regions as ideas for a laboratory to test, " +
        "not as results. This is a teaching tool and not medical advice."
    }
  ];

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

  panel.appendChild(head);
  panel.appendChild(bubble);
  panel.appendChild(chartBox);
  panel.appendChild(progress);
  panel.appendChild(controls);

  document.body.appendChild(toggle);
  document.body.appendChild(panel);

  /* ---------- behaviour ---------- */
  var current = 0, animId = null, playTimer = null;

  function stopAnim() { if (animId !== null) { cancelAnimationFrame(animId); animId = null; } }
  function stopPlay() {
    if (playTimer !== null) { clearInterval(playTimer); playTimer = null; }
    playBtn.textContent = "Play";
  }

  function render(i) {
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
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus();
  }

  toggle.addEventListener("click", function () { if (panel.hidden) { openPanel(); } else { closePanel(); } });
  closeBtn.addEventListener("click", closePanel);
  nextBtn.addEventListener("click", function () { stopPlay(); next(); });
  backBtn.addEventListener("click", function () { stopPlay(); back(); });
  playBtn.addEventListener("click", function () {
    if (playTimer !== null) { stopPlay(); return; }
    playBtn.textContent = "Pause";
    playTimer = setInterval(function () {
      if (current >= steps.length - 1) { stopPlay(); return; }
      render(current + 1);
    }, 7000);
  });
  panel.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") { closePanel(); }
    else if (ev.key === "ArrowRight") { stopPlay(); if (current < steps.length - 1) { render(current + 1); } }
    else if (ev.key === "ArrowLeft") { stopPlay(); back(); }
  });
})();

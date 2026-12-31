/* "Ask about these results" box. Sends the question to the server, which
 * rebuilds the numbers itself from the saved analysis. The answer is shown
 * with textContent only, so nothing the model returns is ever run as HTML. */
(function () {
  "use strict";

  var box = document.getElementById("explain");
  if (!box) { return; }

  var url = box.getAttribute("data-url");
  var analysisId = parseInt(box.getAttribute("data-analysis"), 10);
  var remaining = parseInt(box.getAttribute("data-remaining"), 10);
  var csrf = document.getElementById("explain-csrf").value;
  var input = document.getElementById("explain-q");
  var go = document.getElementById("explain-go");
  var left = document.getElementById("explain-left");
  var out = document.getElementById("explain-out");

  function showLeft() {
    left.textContent = remaining + (remaining === 1 ? " question" : " questions") + " left today";
    go.disabled = remaining <= 0;
  }

  function show(text, kind) {
    out.textContent = "";
    out.className = "explain-out is-" + kind;
    if (kind === "answer" || kind === "refused") {
      var label = document.createElement("span");
      label.className = "explain-label";
      label.textContent = kind === "answer" ? "AI-generated answer, may be wrong" : "Not answered";
      out.appendChild(label);
    }
    var p = document.createElement("span");
    p.textContent = text;
    out.appendChild(p);
  }

  Array.prototype.forEach.call(box.querySelectorAll(".explain-chip"), function (chip) {
    chip.addEventListener("click", function () {
      input.value = chip.getAttribute("data-q");
      input.focus();
    });
  });

  go.addEventListener("click", function () {
    var q = input.value.trim();
    if (!q) { show("Type a question first.", "error"); return; }
    go.disabled = true;
    show("Thinking...", "pending");

    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, 40000);

    fetch(url, {
      method: "POST",
      credentials: "same-origin",
      signal: ctl.signal,
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify({ analysis_id: analysisId, question: q })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        return { ok: r.ok, data: data };
      });
    }).then(function (res) {
      if (res.ok) {
        show(res.data.answer, res.data.refused ? "refused" : "answer");
        if (typeof res.data.remaining === "number") { remaining = res.data.remaining; }
      } else {
        show(res.data.error || "Something went wrong. Please try again.", "error");
        if (typeof res.data.remaining === "number") { remaining = res.data.remaining; }
      }
    }).catch(function () {
      show("The assistant did not respond. Please try again later.", "error");
    }).then(function () {
      clearTimeout(timer);
      showLeft();
    });
  });

  showLeft();
})();

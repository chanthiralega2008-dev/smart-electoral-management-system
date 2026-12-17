/* Aadhaar check in the browser (nothing is uploaded for this check):
   1) reads the PIN code and address from the Aadhaar card (OCR) and compares them with what the voter typed
   2) compares the face on the Aadhaar card with the live photo taken in the photo box
   Only a few yes/no values and numbers go to the server (hidden field aadhaar_check). The administrator decides. */
(function () {
  var FACE = "https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.12/";
  var PDFJS = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js";
  var PDFW = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
  var TESS = "https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js";
  var LANG = "https://cdn.jsdelivr.net/npm/@tesseract.js-data/eng/4.0.0_best_int";
  var FACE_OK = 0.6;       // distance below this = same person (ID card photos are small, so looser than the booth check)
  var STOP = ["street", "road", "near", "opposite", "post", "district", "tamil", "nadu", "india", "door", "main", "cross"];

  var TXT = {
    en: {
      work: "Reading your Aadhaar card on this device...",
      pinOk: "PIN code matches your Aadhaar card.",
      pinBad: "The PIN code on your Aadhaar card is different from the one you typed. The administrator will check.",
      pinNone: "We could not read a PIN code from the card. The administrator will check.",
      addrOk: "Address matches your Aadhaar card.",
      addrBad: "Address looks different from the Aadhaar card. The administrator will check.",
      faceOk: "Your photo matches the photo on the Aadhaar card.",
      faceBad: "Your photo does not look like the photo on the Aadhaar card. The administrator will check.",
      faceNone: "We could not find a face on the Aadhaar card.",
      waitPhoto: "Take your live photo below to compare it with the Aadhaar photo.",
      fail: "Automatic check is not available now. The administrator will check your Aadhaar by eye.",
      note: "This check runs on your device. It only helps the administrator."
    },
    ta: {
      work: "உங்கள் ஆதார் அட்டையை இந்த சாதனத்தில் படிக்கிறது...",
      pinOk: "PIN குறியீடு ஆதார் அட்டையுடன் பொருந்துகிறது.",
      pinBad: "ஆதார் அட்டையில் உள்ள PIN குறியீடு நீங்கள் உள்ளிட்டதிலிருந்து வேறுபடுகிறது. நிர்வாகி சரிபார்ப்பார்.",
      pinNone: "அட்டையிலிருந்து PIN குறியீட்டைப் படிக்க முடியவில்லை. நிர்வாகி சரிபார்ப்பார்.",
      addrOk: "முகவரி ஆதார் அட்டையுடன் பொருந்துகிறது.",
      addrBad: "முகவரி ஆதார் அட்டையிலிருந்து வேறுபடுகிறது. நிர்வாகி சரிபார்ப்பார்.",
      faceOk: "உங்கள் புகைப்படம் ஆதார் அட்டையின் புகைப்படத்துடன் பொருந்துகிறது.",
      faceBad: "உங்கள் புகைப்படம் ஆதார் புகைப்படத்தைப் போல இல்லை. நிர்வாகி சரிபார்ப்பார்.",
      faceNone: "ஆதார் அட்டையில் முகம் கண்டறியப்படவில்லை.",
      waitPhoto: "ஆதார் புகைப்படத்துடன் ஒப்பிட கீழே உங்கள் நேரடி புகைப்படத்தை எடுக்கவும்.",
      fail: "தானியங்கி சரிபார்ப்பு இப்போது இல்லை. நிர்வாகி ஆதாரை நேரில் சரிபார்ப்பார்.",
      note: "இந்த சரிபார்ப்பு உங்கள் சாதனத்தில் நடக்கிறது. இது நிர்வாகிக்கு உதவ மட்டுமே."
    }
  };

  function norm(t) { return (t || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }

  /* text read from the card + what the voter typed -> yes/no values */
  function analyse(text, pin, address) {
    var pins = (String(text || "").match(/(?:^|[^0-9])(\d{6})(?![0-9])/g) || []).map(function (m) { return m.replace(/\D/g, ""); });
    var out = { pin_found: pins.length > 0, pin_match: null, addr_score: null };
    if (pin) out.pin_match = pins.indexOf(String(pin)) >= 0;
    var hay = " " + norm(text) + " ", seen = {}, toks = [];
    norm(address).split(" ").forEach(function (w) {
      if (w.length >= 4 && STOP.indexOf(w) < 0 && !/^\d+$/.test(w) && !seen[w]) { seen[w] = 1; toks.push(w); }
    });
    if (toks.length >= 2) {
      var hit = toks.filter(function (w) { return hay.indexOf(" " + w + " ") >= 0 || hay.indexOf(w) >= 0; }).length;
      out.addr_score = Math.round(hit * 100 / toks.length);
    }
    return out;
  }

  function dist(a, b) { var s = 0; for (var i = 0; i < a.length; i++) { var d = a[i] - b[i]; s += d * d; } return Math.sqrt(s); }
  function bestDistance(descs, patterns) {
    var best = null;
    descs.forEach(function (a) { patterns.forEach(function (b) { var d = dist(a, b); if (best === null || d < best) best = d; }); });
    return best;
  }
  window.AadhaarCheck = { analyse: analyse, bestDistance: bestDistance, norm: norm };

  if (typeof document === "undefined") return;

  var loaded = {};
  function loadScript(src) {
    if (!loaded[src]) loaded[src] = new Promise(function (ok, bad) {
      var s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = bad; document.head.appendChild(s);
    });
    return loaded[src];
  }
  function loadFace() {
    return loadScript(FACE + "dist/face-api.js").then(function () {
      var M = FACE + "model/";
      return Promise.all([faceapi.nets.ssdMobilenetv1.loadFromUri(M), faceapi.nets.faceLandmark68Net.loadFromUri(M), faceapi.nets.faceRecognitionNet.loadFromUri(M)]);
    });
  }
  function fileToCanvases(file) {
    function fromImage(src) {
      return new Promise(function (ok, bad) {
        var img = new Image();
        img.onload = function () {
          var k = Math.min(1, 2200 / Math.max(img.width, img.height)), c = document.createElement("canvas");
          c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
          c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); ok([c]);
        };
        img.onerror = bad; img.src = src;
      });
    }
    if (/pdf$/i.test(file.type) || /\.pdf$/i.test(file.name)) {
      return loadScript(PDFJS).then(function () {
        pdfjsLib.GlobalWorkerOptions.workerSrc = PDFW;
        return file.arrayBuffer();
      }).then(function (buf) { return pdfjsLib.getDocument({ data: buf }).promise; }).then(async function (pdf) {
        var list = [];
        for (var p = 1; p <= Math.min(pdf.numPages, 2); p++) {
          var page = await pdf.getPage(p), vp = page.getViewport({ scale: 2.5 }), c = document.createElement("canvas");
          c.width = vp.width; c.height = vp.height;
          await page.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise; list.push(c);
        }
        return list;
      });
    }
    return fromImage(URL.createObjectURL(file));
  }

  function init() {
    var input = document.querySelector("input[type=file][name=aadhaar_card]");
    if (!input) return;
    var form = input.form, pinEl = form.querySelector("[name=pincode]"), addrEl = form.querySelector("[name=address]");
    var T = TXT[document.documentElement.lang === "ta" ? "ta" : "en"];
    var hidden = document.createElement("input"); hidden.type = "hidden"; hidden.name = "aadhaar_check"; form.appendChild(hidden);
    var panel = document.createElement("div"); panel.className = "ac-panel"; panel.style.cssText = "display:none;margin-top:8px;padding:10px 12px;border:1px solid #ead9c6;border-radius:10px;background:#fbf3ea;font-size:.9rem";
    var host = input.closest(".fp-field") || input.parentNode; host.appendChild(panel);
    var st = { text: null, descs: null, failed: false, selfie: [], busy: false, ran: false };

    function show(lines, good) {
      panel.style.display = "block"; panel.innerHTML = "";
      lines.forEach(function (l) {
        var d = document.createElement("div"); d.textContent = (l[1] === true ? "✓ " : l[1] === false ? "⚠ " : "") + l[0];
        d.style.color = l[1] === true ? "#1f7a3d" : l[1] === false ? "#a0592b" : "#5b4636"; panel.appendChild(d);
      });
      var n = document.createElement("small"); n.textContent = T.note; n.style.opacity = ".7"; panel.appendChild(n);
    }
    function evaluate() {
      if (st.failed) { hidden.value = ""; show([[T.fail, null]]); return; }
      if (st.text === null) return;
      var a = analyse(st.text, pinEl ? pinEl.value.trim() : "", addrEl ? addrEl.value : "");
      var lines = [], res = { read: true, pin_found: a.pin_found, pin_match: a.pin_match, addr_score: a.addr_score, face_distance: null };
      if (a.pin_match === true) lines.push([T.pinOk, true]);
      else if (a.pin_match === false) lines.push([a.pin_found ? T.pinBad : T.pinNone, false]);
      if (a.addr_score !== null) lines.push(a.addr_score >= 50 ? [T.addrOk, true] : [T.addrBad, false]);
      if (st.descs && st.descs.length === 0) lines.push([T.faceNone, false]);
      else if (st.descs && st.selfie.length) {
        var d = bestDistance(st.descs, st.selfie); res.face_distance = Math.round(d * 1000) / 1000;
        lines.push(d < FACE_OK ? [T.faceOk, true] : [T.faceBad, false]);
      } else if (st.descs) lines.push([T.waitPhoto, null]);
      if (!lines.length) lines.push([T.pinNone, false]);
      hidden.value = JSON.stringify(res); show(lines);
    }
    async function run(file) {
      st.text = null; st.descs = null; st.failed = false; hidden.value = ""; show([[T.work, null]]);
      try {
        var canv = await fileToCanvases(file);
        await loadScript(TESS);
        var txt = "";
        for (var i = 0; i < canv.length; i++) { var r = await Tesseract.recognize(canv[i], "eng", { langPath: LANG }); txt += "\n" + r.data.text; }
        st.text = txt;
        try {
          await loadFace();
          var opt = new faceapi.SsdMobilenetv1Options({ minConfidence: 0.3 }), descs = [];
          for (var j = 0; j < canv.length; j++) {
            var found = await faceapi.detectAllFaces(canv[j], opt).withFaceLandmarks().withFaceDescriptors();
            found.forEach(function (f) { descs.push(Array.prototype.slice.call(f.descriptor)); });
          }
          st.descs = descs;
        } catch (e) { st.descs = null; }
      } catch (e) { st.failed = true; }
      evaluate();
    }
    input.addEventListener("change", function () { if (input.files && input.files[0]) run(input.files[0]); });
    [pinEl, addrEl].forEach(function (el) { if (el) el.addEventListener("input", function () { if (st.text !== null) evaluate(); }); });
    var lastPat = "";
    setInterval(function () {      // the photo box writes the live photo's face pattern into a hidden field
      var p = form.querySelector(".pw-pat"); if (!p || p.value === lastPat) return;
      lastPat = p.value;
      try { var v = JSON.parse(p.value || "[]"); st.selfie = Array.isArray(v) ? v : []; } catch (e) { st.selfie = []; }
      if (st.text !== null) evaluate();
    }, 1000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();

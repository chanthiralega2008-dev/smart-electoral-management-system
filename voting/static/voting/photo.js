/* Voter photo widget: camera + face-api, voice instructions, left/right head turn check, auto capture.
   Fills two hidden inputs: photo_data (JPEG data URL) and face_patterns (JSON list of 128-number arrays). */
(function () {
  var CDN = "https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.12/";
  var loading = null;

  function loadLib() {
    if (loading) return loading;
    loading = new Promise(function (ok, bad) {
      var s = document.createElement("script");
      s.src = CDN + "dist/face-api.js";
      s.onload = function () {
        var M = CDN + "model/";
        Promise.all([
          faceapi.nets.ssdMobilenetv1.loadFromUri(M),
          faceapi.nets.faceLandmark68Net.loadFromUri(M),
          faceapi.nets.faceRecognitionNet.loadFromUri(M)
        ]).then(ok, bad);
      };
      s.onerror = bad;
      document.head.appendChild(s);
    });
    return loading;
  }

  function init(root) {
    var $ = function (q) { return root.querySelector(q); };
    var video = $(".pw-video"), canvas = $(".pw-canvas"), msg = $(".pw-msg"), startBtn = $(".pw-start"),
        retakeBtn = $(".pw-retake"), preview = $(".pw-preview"), stage = $(".pw-stage"), voiceBtn = $(".pw-voice"),
        inData = $(".pw-data"), inPat = $(".pw-pat"), steps = $(".pw-steps");
    var TA = document.documentElement.lang === "ta";
    var EN = {
      start: "Start camera",
      straight: "Look straight at the camera",
      left: "Turn your head to your LEFT",
      right: "Turn your head to your RIGHT",
      up: "Look UP (raise your chin)",
      down: "Look DOWN (lower your chin)",
      chip0: "Look straight", chip1: "Move 1", chip2: "Move 2", chip3: "Move 3", chip4: "Move 4", chip5: "Hold still",
      hold: "Good. Hold still",
      done: "Photo taken",
      far: "Come a little closer", near: "Move a little back", center: "Keep your face in the middle",
      light: "Need more light on your face", glare: "Too bright, move away from the light",
      noface: "Show your face to the camera", many: "Only one face please",
      loading: "Loading face check...", ok: "OK",
      retry: "Not completed. Press Start camera to try again.", unread: "Could not read the face. Try again.",
      fail: "Camera check is not available now. You can upload your photo later from your dashboard.",
      cam: "Camera could not be opened. Please allow the camera.",
      novoice: ""
    };
    var TAM = {
      start: "கேமராவைத் தொடங்கு",
      straight: "கேமராவை நேராகப் பாருங்கள்",
      left: "உங்கள் தலையை இடது பக்கம் திருப்புங்கள்",
      right: "உங்கள் தலையை வலது பக்கம் திருப்புங்கள்",
      up: "மேலே பாருங்கள் (தாடையை உயர்த்துங்கள்)",
      down: "கீழே பாருங்கள் (தாடையைத் தாழ்த்துங்கள்)",
      chip0: "நேராகப் பாருங்கள்", chip1: "அசைவு 1", chip2: "அசைவு 2", chip3: "அசைவு 3", chip4: "அசைவு 4", chip5: "அசையாமல்",
      hold: "நல்லது. அசையாமல் இருங்கள்",
      done: "புகைப்படம் எடுக்கப்பட்டது",
      far: "கொஞ்சம் அருகில் வாருங்கள்", near: "கொஞ்சம் பின்னால் செல்லுங்கள்", center: "முகத்தை நடுவில் வைத்திருங்கள்",
      light: "முகத்தில் வெளிச்சம் வேண்டும்", glare: "அதிக வெளிச்சம், விளக்கிலிருந்து விலகுங்கள்",
      noface: "கேமராவில் முகத்தைக் காட்டுங்கள்", many: "ஒருவர் முகம் மட்டும் இருக்கட்டும்",
      loading: "முகச் சோதனை ஏற்றப்படுகிறது...", ok: "சரி",
      retry: "முடியவில்லை. மீண்டும் முயற்சிக்க கேமராவைத் தொடங்கு என்பதை அழுத்துங்கள்.", unread: "முகத்தைப் படிக்க முடியவில்லை. மீண்டும் முயற்சிக்கவும்.",
      fail: "முகச் சோதனை இப்போது கிடைக்கவில்லை. பிறகு டாஷ்போர்டிலிருந்து புகைப்படத்தைப் பதிவேற்றலாம்.",
      cam: "கேமராவைத் திறக்க முடியவில்லை. கேமராவை அனுமதியுங்கள்.",
      novoice: "இந்தக் கணினியில் தமிழ் குரல் இல்லை. திரையில் உள்ள வழிமுறைகளைப் பின்பற்றுங்கள்."
    };
    var T = TA ? TAM : EN;
    var vlang = TA ? "ta-IN" : "en-IN";
    var voice = null, warned = false;
    function pickVoice() {
      if (!window.speechSynthesis) return;
      var list = speechSynthesis.getVoices(), pre = TA ? "ta" : "en";
      var m = list.filter(function (v) { return v.lang.toLowerCase().indexOf(pre) === 0; });
      if (!m.length) { voice = null; return; }
      var exact = m.filter(function (v) { return v.lang.replace("_", "-").toLowerCase() === vlang.toLowerCase(); });
      voice = (exact[0] || m[0]);
    }
    if (window.speechSynthesis) { pickVoice(); speechSynthesis.onvoiceschanged = pickVoice; }
    startBtn.textContent = T.start;
    if (steps) { steps.innerHTML = ""; ["chip0","chip1","chip2","chip3","chip4","chip5"].forEach(function (k) { var li = document.createElement("li"); li.textContent = T[k]; steps.appendChild(li); }); }
    var opt = null, running = false, stream = null, voiceOn = true, timer = null;
    var work = document.createElement("canvas");

    function say(text, good, speak) {
      msg.textContent = text;
      msg.className = "pw-msg " + (good ? "ok" : "");
      if (speak && voiceOn && window.speechSynthesis) {
        try {
          speechSynthesis.cancel();
          if (TA && !voice) { if (!warned) { warned = true; msg.textContent = text + " (" + T.novoice + ")"; } return; }
          var u = new SpeechSynthesisUtterance(text); u.lang = vlang; if (voice) u.voice = voice; u.rate = 0.95; speechSynthesis.speak(u);
        } catch (e) {}
      }
    }
    function mark(i) {
      if (!steps) return;
      [].forEach.call(steps.children, function (li, k) { li.className = k < i ? "done" : (k === i ? "now" : ""); });
    }

    function pose(pts) {
      var L = pts[36], R = pts[45], N = pts[30], ed = Math.abs(R.x - L.x) || 1;
      return (N.x - (L.x + R.x) / 2) / ed;   /* raw video: >0 = user turned LEFT, <0 = user turned RIGHT */
    }
    function pitch(pts) {
      var ey = 0, my = 0, i;
      for (i = 36; i <= 47; i++) ey += pts[i].y; ey /= 12;
      for (i = 48; i <= 67; i++) my += pts[i].y; my /= 20;
      return (pts[30].y - ey) / ((my - ey) || 1);   /* up: smaller, down: bigger than the straight value */
    }
    var relaxY = false;
    function brightness() {
      var w = 40, h = 30; work.width = w; work.height = h;
      var c = work.getContext("2d"); c.drawImage(video, 0, 0, w, h);
      var d = c.getImageData(0, 0, w, h).data, t = 0;
      for (var i = 0; i < d.length; i += 4) t += 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
      return t / (w * h);
    }
    function draw(det, good) {
      var vw = video.videoWidth, vh = video.videoHeight;
      if (canvas.width !== vw) { canvas.width = vw; canvas.height = vh; }
      var g = canvas.getContext("2d"); g.clearRect(0, 0, vw, vh);
      var col = good ? "#2f9e5a" : "#e9c9a8";
      if (!det) return;
      var b = det.detection.box, k = Math.max(vw, vh) * 0.05;
      g.strokeStyle = col; g.lineWidth = 4; g.lineCap = "round";
      [[b.x, b.y, 1, 1], [b.x + b.width, b.y, -1, 1], [b.x, b.y + b.height, 1, -1], [b.x + b.width, b.y + b.height, -1, -1]]
        .forEach(function (c) { g.beginPath(); g.moveTo(c[0] + c[2] * k, c[1]); g.lineTo(c[0], c[1]); g.lineTo(c[0], c[1] + c[3] * k); g.stroke(); });
      var P = det.landmarks.positions;
      g.fillStyle = col;
      P.forEach(function (p) { g.beginPath(); g.arc(p.x, p.y, 2.2, 0, 6.3); g.fill(); });
      g.strokeStyle = col; g.lineWidth = 1; g.globalAlpha = 0.55;
      [[0, 16], [17, 21], [22, 26], [27, 30], [31, 35], [36, 41, 1], [42, 47, 1], [48, 59, 1], [60, 67, 1]].forEach(function (r) {
        g.beginPath(); g.moveTo(P[r[0]].x, P[r[0]].y);
        for (var i = r[0] + 1; i <= r[1]; i++) g.lineTo(P[i].x, P[i].y);
        if (r[2]) g.closePath(); g.stroke();
      });
      g.globalAlpha = 1;
    }
    function detect() {
      return faceapi.detectAllFaces(video, opt).withFaceLandmarks();
    }
    function quality(dets) {
      if (!dets.length) return { t: T.noface };
      if (dets.length > 1) return { t: T.many };
      var d = dets[0], vw = video.videoWidth, vh = video.videoHeight, w = d.detection.box.width / vw;
      var cx = (d.detection.box.x + d.detection.box.width / 2) / vw, cy = (d.detection.box.y + d.detection.box.height / 2) / vh;
      var br = brightness();
      if (br < 55) return { t: T.light, d: d };
      if (br > 215) return { t: T.glare, d: d };
      if (w < 0.20) return { t: T.far, d: d };
      if (w > 0.65) return { t: T.near, d: d };
      if (Math.abs(cx - 0.5) > 0.16 || Math.abs(cy - 0.5) > (relaxY ? 0.3 : 0.2)) return { t: T.center, d: d };
      return { ok: true, d: d };
    }

    function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

    /* one step: keep checking until `test(det)` is true for `need` ms in a row, or timeout */
    function until(label, test, need, timeout) {
      return new Promise(function (resolve) {
        var t0 = Date.now(), okSince = 0;
        (function loop() {
          if (!running) return resolve(false);
          detect().then(function (dets) {
            var q = quality(dets), good = false;
            if (q.d) {
              good = q.ok && test(q.d);
              if (!q.ok) say(q.t, false); else if (!test(q.d)) say(label, false);
            } else say(q.t, false);
            draw(q.d || null, good);
            if (good) {
              if (!okSince) okSince = Date.now();
              if (Date.now() - okSince >= need) return resolve(true);
            } else okSince = 0;
            if (timeout && Date.now() - t0 > timeout) return resolve(false);
            timer = setTimeout(loop, 120);
          }).catch(function () { resolve(false); });
        })();
      });
    }

    async function run() {
      running = true; startBtn.disabled = true; startBtn.textContent = "...";
      say(T.loading, false);
      try { await loadLib(); opt = new faceapi.SsdMobilenetv1Options({ minConfidence: 0.5 }); }
      catch (e) { say(T.fail, false); startBtn.disabled = false; startBtn.textContent = T.start; running = false; return; }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } }, audio: false });
        video.srcObject = stream; await video.play();
      } catch (e) { say(T.cam, false); startBtn.disabled = false; startBtn.textContent = T.start; running = false; return; }
      stage.classList.add("live"); startBtn.style.display = "none";

      var moves = ["left", "right", "up", "down"].sort(function () { return Math.random() - 0.5; });
      mark(0); say(T.straight, false, true);
      var samples = [];
      var ok = await until(T.straight, function (d) {
        var good = Math.abs(pose(d.landmarks.positions)) < 0.12;
        if (good) samples.push(pitch(d.landmarks.positions));
        return good;
      }, 700, 20000);
      var base = 0.6;
      if (samples.length) { var tail = samples.slice(-5).sort(function (a, b) { return a - b; }); base = tail[Math.floor(tail.length / 2)]; }
      relaxY = true;
      for (var i = 0; i < 4 && ok; i++) {
        var mv = moves[i];
        mark(i + 1); say(T[mv], false, true);
        ok = await until(T[mv], function (d) {
          var pts = d.landmarks.positions, yaw = pose(pts), dp = pitch(pts) - base;
          if (mv === "left") return yaw > 0.17 && Math.abs(dp) < 0.10;
          if (mv === "right") return yaw < -0.17 && Math.abs(dp) < 0.10;
          if (mv === "up") return dp < -0.07 && Math.abs(yaw) < 0.2;
          return dp > 0.07 && Math.abs(yaw) < 0.2;
        }, 350, 8000);
        if (ok) { say(T.ok, true); await wait(350); }
      }
      relaxY = false;
      if (ok) {
        mark(5); say(T.straight, false, true);
        ok = await until(T.straight, function (d) {
          var pts = d.landmarks.positions;
          return Math.abs(pose(pts)) < 0.10 && Math.abs(pitch(pts) - base) < 0.05;
        }, 600, 15000);
      }
      if (!ok || !running) { running = false; clearTimeout(timer); say(T.retry, false, true); stopCam(); startBtn.style.display = ""; startBtn.disabled = false; startBtn.textContent = T.start; stage.classList.remove("live"); return; }
      say(T.hold, true, true);
      var pats = [], best = null;
      for (var n = 0; n < 3; n++) {
        var r = await faceapi.detectSingleFace(video, opt).withFaceLandmarks().withFaceDescriptor();
        if (r) { pats.push(Array.prototype.map.call(r.descriptor, function (x) { return Math.round(x * 1e5) / 1e5; })); best = best || snap(); }
        await wait(250);
      }
      if (!pats.length) { say(T.unread, false); stopCam(); startBtn.style.display = ""; startBtn.disabled = false; startBtn.textContent = T.start; stage.classList.remove("live"); running = false; return; }
      inData.value = best; inPat.value = JSON.stringify(pats);
      preview.src = best; preview.style.display = "block"; stage.style.display = "none"; retakeBtn.style.display = "";
      stopCam(); running = false;
      say(T.done, true, true); mark(6);
      root.classList.add("pw-done");
    }
    function snap() {
      var w = 360, h = Math.round(w * video.videoHeight / video.videoWidth);
      work.width = w; work.height = h; work.getContext("2d").drawImage(video, 0, 0, w, h);
      return work.toDataURL("image/jpeg", 0.88);
    }
    function stopCam() {
      if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); stream = null;
      var g = canvas.getContext("2d"); g.clearRect(0, 0, canvas.width, canvas.height);
    }

    startBtn.addEventListener("click", function () { if (!running) run(); });
    retakeBtn.addEventListener("click", function () {
      inData.value = ""; inPat.value = ""; preview.style.display = "none"; stage.style.display = ""; retakeBtn.style.display = "none";
      startBtn.style.display = ""; startBtn.disabled = false; startBtn.textContent = T.start; root.classList.remove("pw-done"); mark(-1); say("", false);
    });
    if (voiceBtn) voiceBtn.addEventListener("click", function () { voiceOn = !voiceOn; voiceBtn.classList.toggle("off", !voiceOn); if (!voiceOn && window.speechSynthesis) speechSynthesis.cancel(); });
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) say(T.cam, false);
  }

  document.addEventListener("DOMContentLoaded", function () { [].forEach.call(document.querySelectorAll(".pw"), init); });
})();

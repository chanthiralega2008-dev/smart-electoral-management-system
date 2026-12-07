/* Home page behaviour: animation and a practice booth. No data is sent anywhere. */
(function () {
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var TA = function () { return document.documentElement.lang === 'ta'; };

  /* rotating word */
  var words = $$('#hpRotor > span'), wi = 0;
  if (words.length > 1) setInterval(function () {
    words[wi].classList.remove('on'); wi = (wi + 1) % words.length; words[wi].classList.add('on');
  }, 2600);

  /* countdown */
  var cd = $('#hpCount');
  if (cd) {
    var raw = cd.getAttribute('data-date'), parts = (raw || '').split('-');
    if (parts.length === 3) {
      var target = new Date(+parts[0], +parts[1] - 1, +parts[2], 0, 0, 0).getTime();
      var cells = {}; $$('b[data-k]', cd).forEach(function (b) { cells[b.getAttribute('data-k')] = b; });
      var original = cd.innerHTML, live = true;
      var pad = function (n) { return n < 10 ? '0' + n : '' + n; };
      var tick = function () {
        var now = Date.now(), diff = target - now, endOfDay = target + 86400000;
        if (diff <= 0) {
          if (live) { live = false; cd.classList.add('live'); }
          cd.textContent = now < endOfDay ? (TA() ? 'இன்று வாக்குப்பதிவு' : 'Voting is open today') : (TA() ? 'தேர்தல் முடிந்தது' : 'Election ended');
          return;
        }
        var s = Math.floor(diff / 1000);
        cells.d.textContent = Math.floor(s / 86400); cells.h.textContent = pad(Math.floor(s % 86400 / 3600));
        cells.m.textContent = pad(Math.floor(s % 3600 / 60)); cells.s.textContent = pad(s % 60);
      };
      tick(); setInterval(tick, 1000);
    }
  }

  /* hero parallax */
  var stage = $('#hpStage'), dev = stage && $('.hp-device', stage);
  if (stage && dev && window.matchMedia('(hover:hover)').matches) {
    stage.addEventListener('mousemove', function (e) {
      var r = stage.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
      dev.style.setProperty('--ry', (-6 + x * 10) + 'deg'); dev.style.setProperty('--rx', (3 - y * 8) + 'deg');
    });
    stage.addEventListener('mouseleave', function () { dev.style.removeProperty('--ry'); dev.style.removeProperty('--rx'); });
  }

  /* journey timeline */
  var line = $('#hpLine');
  if (line) {
    var steps = $$('.hp-step', line);
    var upd = function () {
      var r = line.getBoundingClientRect(), vh = window.innerHeight, mark = vh * .55;
      var wide = window.getComputedStyle(line).display === 'grid';
      var p = wide ? Math.max(0, Math.min(1, (vh * .85 - r.top) / (vh * .4))) : Math.max(0, Math.min(1, (mark - r.top) / r.height));
      line.style.setProperty('--p', p.toFixed(3));
      steps.forEach(function (s, i) { s.classList.toggle('lit', wide ? p >= (i + .2) / steps.length : s.getBoundingClientRect().top < mark); });
    };
    window.addEventListener('scroll', upd, { passive: true }); window.addEventListener('resize', upd); upd();
  }

  /* bento spotlight */
  $$('.hp-tile').forEach(function (t) {
    t.addEventListener('mousemove', function (e) {
      var r = t.getBoundingClientRect();
      t.style.setProperty('--sx', (e.clientX - r.left) + 'px'); t.style.setProperty('--sy', (e.clientY - r.top) + 'px');
    });
  });

  /* practice booth */
  var demo = $('#demo'); if (!demo) return;
  var lcd = $$('div', $('#demoLcd')), ledG = $('#ledG'), ledR = $('#ledR'), reader = $('#demoReader'), hint = $('#demoHint');
  var slip = $('#demoSlip'), txn = $('#demoTxn'), card = $('#demoCard');
  var CAND = [['Asha Devi'], ['Karthik R'], ['Meena S'], ['Suresh K']];
  var T = {
    en: { idle: ['PLACE YOUR CARD', 'ON THE READER', '', ''], chk: ['CHECKING...', '', '', ''], pick: ['CHOOSE CANDIDATE', '', '', ''],
      conf: ['CONFIRM VOTE?', '', '# YES    * BACK', ''], done: ['VOTE RECORDED', 'THANK YOU', '', ''], bad: ['INVALID KEY', 'PRESS 1 TO 4', '', ''],
      h: { idle: 'Step 1: drag the card with your mouse and place it on the reader.', pick: 'Step 2: press a candidate number, 1 to 4.', conf: 'Step 3: press # to confirm, or * to go back.', done: 'Done. Your slip is printing. This was only a practice.' } },
    ta: { idle: ['கார்டை வைக்கவும்', 'ரீடரில்', '', ''], chk: ['சரிபார்க்கிறது...', '', '', ''], pick: ['வேட்பாளர் தேர்வு', '', '', ''],
      conf: ['வாக்கை உறுதிசெய்?', '', '# ஆம்   * பின்', ''], done: ['வாக்கு பதிவானது', 'நன்றி', '', ''], bad: ['தவறான எண்', '1 முதல் 4', '', ''],
      h: { idle: 'படி 1: கார்டை இழுத்து ரீடரின் மேல் வைக்கவும்.', pick: 'படி 2: வேட்பாளர் எண்ணை (1 முதல் 4) அழுத்தவும்.', conf: 'படி 3: உறுதிசெய்ய # அல்லது பின்செல்ல * அழுத்தவும்.', done: 'முடிந்தது. சீட்டு அச்சாகிறது. இது பயிற்சி மட்டுமே.' } }
  };
  var state = 'idle', choice = 0, timer = null;
  var L = function () { return TA() ? T.ta : T.en; };
  var show = function (rows, cls) { for (var i = 0; i < 4; i++) { lcd[i].textContent = rows[i] || ''; lcd[i].classList.remove('cur'); } if (cls !== false) lcd[Math.min(3, rows.filter(Boolean).length)].classList.add('cur'); };
  var leds = function (g, r) { ledG.classList.toggle('on', !!g); ledR.classList.toggle('on', !!r); };
  var setHint = function (k) { hint.textContent = L().h[k] || ''; };
  var render = function () {
    var t = L();
    if (card) card.classList.toggle('off', state !== 'idle');
    if (state === 'idle') { show(t.idle); leds(0, 0); setHint('idle'); reader.classList.add('pulse'); reader.classList.remove('done'); }
    else if (state === 'pick') { var r = t.pick.slice(); CAND.forEach(function (c, i) { r[i + 1] = (i + 1) + ' ' + c[0]; }); r = [r[0], r[1] + '   ' + r[2], r[3] + '   ' + r[4], '']; r = [t.pick[0], '1 ' + CAND[0][0], '2 ' + CAND[1][0], '3 ' + CAND[2][0]]; show(r, false); lcd[3].textContent = '3 ' + CAND[2][0]; lcd[3].textContent = '4 ' + CAND[3][0]; lcd[2].textContent = '3 ' + CAND[2][0]; lcd[1].textContent = '1 ' + CAND[0][0] + '  2 ' + CAND[1][0]; lcd[2].textContent = '3 ' + CAND[2][0] + '  4 ' + CAND[3][0]; lcd[3].textContent = ''; leds(1, 0); setHint('pick'); reader.classList.remove('pulse'); reader.classList.add('done'); }
    else if (state === 'conf') { var c = t.conf.slice(); c[1] = choice + ' ' + CAND[choice - 1][0]; show(c, false); leds(1, 0); setHint('conf'); }
    else if (state === 'done') { show(t.done, false); leds(1, 0); setHint('done'); }
  };
  var reset = function () { clearTimeout(timer); state = 'idle'; choice = 0; slip.classList.remove('out'); render(); };
  var tap = function () {
    if (state !== 'idle') return;
    state = 'chk'; show(L().chk, false); leds(0, 0); reader.classList.remove('pulse');
    timer = setTimeout(function () { state = 'pick'; render(); }, 900);
  };
  var key = function (k) {
    var b = $('[data-k="' + (k === '*' ? '\\*' : k) + '"]', demo) || null;
    $$('#demoKeys button').forEach(function (x) { if (x.getAttribute('data-k') === k) { x.classList.add('press'); setTimeout(function () { x.classList.remove('press'); }, 140); } });
    if (state === 'idle') { slideTap(); return; }
    if (state === 'pick') {
      if (/^[1-4]$/.test(k)) { choice = +k; state = 'conf'; render(); }
      else if (k !== '*' && k !== '#') { show(L().bad, false); leds(0, 1); setTimeout(function () { if (state === 'pick') render(); }, 900); }
    } else if (state === 'conf') {
      if (k === '*') { state = 'pick'; choice = 0; render(); }
      else if (k === '#') {
        state = 'done'; txn.textContent = 'DEMO-' + Math.floor(100000 + Math.random() * 900000); render(); slip.classList.add('out');
        timer = setTimeout(reset, 6000);
      }
    }
  };
  /* draggable card */
  var cdx = 0, cdy = 0, busy = false;
  var setPos = function (x, y) { cdx = x; cdy = y; card.style.setProperty('--dx', x + 'px'); card.style.setProperty('--dy', y + 'px'); };
  var homeRect = function () { var r = card.getBoundingClientRect(); return { cx: r.left - cdx + r.width / 2, cy: r.top - cdy + r.height / 2, w: r.width, h: r.height }; };
  var overReader = function (cx, cy) { var r = reader.getBoundingClientRect(); return cx > r.left - 24 && cx < r.right + 24 && cy > r.top - 30 && cy < r.bottom + 30; };
  var toReader = function () { var h = homeRect(), r = reader.getBoundingClientRect(); setPos(r.left + r.width / 2 - h.cx, r.top + r.height / 2 - h.cy); };
  var finish = function () {
    tap();
    setTimeout(function () { card.classList.remove('snap'); setPos(0, 0); busy = false; }, 1250);
  };
  var slideTap = function () {
    if (state !== 'idle' || busy || !card) { tap(); return; }
    busy = true; card.classList.add('snap'); toReader(); setTimeout(finish, 420);
  };
  if (card) {
    var sx = 0, sy = 0, bx = 0, by = 0, dragging = false, home = null;
    card.addEventListener('pointerdown', function (e) {
      if (state !== 'idle' || busy) return;
      dragging = true; home = homeRect(); sx = e.clientX; sy = e.clientY; bx = cdx; by = cdy;
      card.classList.remove('snap'); card.classList.add('drag');
      try { card.setPointerCapture(e.pointerId); } catch (x) {}
      e.preventDefault();
    });
    card.addEventListener('pointermove', function (e) {
      if (!dragging) return;
      setPos(bx + e.clientX - sx, by + e.clientY - sy);
      reader.classList.toggle('hot', overReader(home.cx + cdx, home.cy + cdy));
    });
    var drop = function (e) {
      if (!dragging) return; dragging = false;
      card.classList.remove('drag'); reader.classList.remove('hot');
      if (overReader(home.cx + cdx, home.cy + cdy) && state === 'idle') { busy = true; card.classList.add('snap'); toReader(); setTimeout(finish, 300); }
      else { setPos(0, 0); }
    };
    card.addEventListener('pointerup', drop); card.addEventListener('pointercancel', drop);
    card.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); slideTap(); } });
    window.addEventListener('resize', function () { if (!busy && !dragging) setPos(0, 0); });
  }
  reader.addEventListener('click', slideTap);
  $$('#demoKeys button').forEach(function (b) { b.addEventListener('click', function () { key(b.getAttribute('data-k')); }); });
  document.addEventListener('keydown', function (e) {
    var r = demo.getBoundingClientRect(); if (r.bottom < 0 || r.top > window.innerHeight) return;
    var t = e.target && e.target.tagName; if (t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT') return;
    if (/^[0-9*#]$/.test(e.key)) key(e.key);
  });
  render();
})();

/* ===== hero: parallax, scroll progress ===== */
(function () {
  var hero = document.getElementById('hpStory'); if (!hero) return;
  var stage = document.getElementById('hxStage'), prog = document.getElementById('hxProg');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var mx = 0, my = 0, tx = 0, ty = 0, sy = 0, queued = false;
  function frame() {
    queued = false;
    mx += (tx - mx) * .12; my += (ty - my) * .12;
    if (stage) {
      stage.style.setProperty('--mx', mx.toFixed(3)); stage.style.setProperty('--my', my.toFixed(3));
      var r = hero.getBoundingClientRect();
      sy = Math.max(-1, Math.min(1, -r.top / Math.max(1, r.height)));
      stage.style.setProperty('--sy', sy.toFixed(3));
    }
    if (prog) {
      var h = document.documentElement.scrollHeight - window.innerHeight;
      prog.style.transform = 'scaleX(' + (h > 0 ? Math.min(1, window.scrollY / h) : 0).toFixed(4) + ')';
    }
    if (Math.abs(tx - mx) > .002 || Math.abs(ty - my) > .002) ask();
  }
  function ask() { if (!queued) { queued = true; requestAnimationFrame(frame); } }
  window.addEventListener('scroll', ask, { passive: true }); window.addEventListener('resize', ask);
  if (stage && !reduce && window.matchMedia('(hover:hover)').matches) {
    hero.addEventListener('mousemove', function (e) {
      var r = stage.getBoundingClientRect();
      tx = Math.max(-1, Math.min(1, (e.clientX - r.left) / r.width * 2 - 1));
      ty = Math.max(-1, Math.min(1, (e.clientY - r.top) / r.height * 2 - 1)); ask();
    });
    hero.addEventListener('mouseleave', function () { tx = 0; ty = 0; ask(); });
  }
  ask();

  /* idle sway so the machine feels alive even without a mouse */
  var hovering = false, t0 = Date.now(), vis = true;
  hero.addEventListener('mouseenter', function () { hovering = true; });
  hero.addEventListener('mouseleave', function () { hovering = false; });
  if (!reduce && 'IntersectionObserver' in window) new IntersectionObserver(function (e) { vis = e[0].isIntersecting; }, { threshold: 0 }).observe(hero);
  if (!reduce) setInterval(function () {
    if (hovering || !vis) return;
    var t = (Date.now() - t0) / 1000; tx = Math.sin(t * .7) * .55; ty = Math.cos(t * .5) * .3; ask();
  }, 40);

  /* 3D tilt on cards */
  if (!reduce && window.matchMedia('(hover:hover)').matches) {
    Array.prototype.slice.call(document.querySelectorAll('.hx-f, .hp-card')).forEach(function (el) {
      el.addEventListener('mousemove', function (e) {
        var r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
        el.style.setProperty('--ry', (x * 12).toFixed(2) + 'deg'); el.style.setProperty('--rx', (-y * 10).toFixed(2) + 'deg');
      });
      el.addEventListener('mouseleave', function () { el.style.removeProperty('--ry'); el.style.removeProperty('--rx'); });
    });
  }
})();

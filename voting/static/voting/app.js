/* Voter Portal - small UI helpers: scroll reveal + count-up. No dependencies. */
(function () {
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function countUp(el) {
    var target = parseInt(el.getAttribute("data-count"), 10);
    var suffix = el.getAttribute("data-suffix") || "";
    if (isNaN(target) || reduce) { el.textContent = target + suffix; return; }
    var start = null, dur = 1200;
    function step(ts) {
      if (start === null) start = ts;
      var p = Math.min((ts - start) / dur, 1);
      var eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(target * eased) + suffix;
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function reveal(el) {
    el.classList.add("in");
    var counters = el.querySelectorAll("[data-count]");
    for (var i = 0; i < counters.length; i++) countUp(counters[i]);
    if (el.hasAttribute("data-count")) countUp(el);
  }

  var items = [].slice.call(document.querySelectorAll(".reveal"));
  if (!("IntersectionObserver" in window) || reduce) {
    items.forEach(reveal);
  } else {
    var io = new IntersectionObserver(function (list) {
      list.forEach(function (x) { if (x.isIntersecting) { reveal(x.target); io.unobserve(x.target); } });
    }, { threshold: 0.15 });
    items.forEach(function (e) { io.observe(e); });
  }
})();

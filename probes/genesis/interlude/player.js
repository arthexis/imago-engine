/* Dedicated lab, no system services, network calls or repeat/keep-awake loop. */
(function () {
  "use strict";
  var reel = document.getElementById("reel");
  var watch = document.getElementById("watch");
  var receipt = document.getElementById("receipt");
  var started = 0, since = window.performance.now(), timer = null;
  var phase = "Manual lab preview", played = false, timed = false;
  function seconds() {
    return Math.round((window.performance.now() - since) / 1000);
  }
  function paint() {
    receipt.textContent = phase + " | " + seconds() + "s since lab launch";
  }
  function size() {
    // LG fullscreen rules: actual viewport at (0,0), no transforms or borders.
    reel.width = window.innerWidth;
    reel.height = window.innerHeight;
  }
  function finish(reason) {
    if (!document.body.classList.contains("playing")) return;
    document.body.classList.remove("playing");
    reel.pause();
    phase = reason + " | media " + reel.currentTime.toFixed(1) + "s" +
      (played ? " | began at +" + started + "s" : "");
    paint();
  }
  function play() {
    if (document.hidden || document.body.classList.contains("playing")) return;
    if (timer !== null) { window.clearTimeout(timer); timer = null; }
    document.body.classList.add("playing");
    played = false;
    size();
    if (reel.currentTime !== 0) reel.currentTime = 0;
    var result = reel.play();
    if (result && result.catch) {
      result.catch(function () { finish("Playback refused"); });
    }
  }
  watch.addEventListener("click", play);
  document.addEventListener("pointerdown", function (event) {
    if (document.body.classList.contains("playing")) {
      event.preventDefault();
      finish("Skipped");
    }
  });
  document.addEventListener("keydown", function (event) {
    if (document.body.classList.contains("playing")) {
      // Leave the system Back action untouched.
      if (event.keyCode === 461) return;
      if (!event.repeat) {
        event.preventDefault();
        finish("Skipped");
      }
    } else if (event.key === "Enter" && !event.repeat) {
      event.preventDefault();
      play();
    }
  });
  reel.addEventListener("playing", function () {
    if (!played) { started = seconds(); played = true; }
  });
  reel.addEventListener("ended", function () { finish("Reel completed"); });
  reel.addEventListener("error", function () { finish("Media error"); });
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) return;
    if (timer !== null) {
      window.clearTimeout(timer);
      timer = null;
      phase = "Timed trial interrupted";
      paint();
    }
    finish("Backgrounded");
  });
  function labLaunch(event) {
    var mode = event.detail && event.detail.mode;
    if (timed || ["smoke", "baseline", "trial"].indexOf(mode) < 0) return;
    timed = true;
    since = window.performance.now();
    phase = mode === "baseline" ? "No-video reference" : "One reel scheduled";
    paint();
    if (mode !== "baseline") {
      reel.muted = true;  // Keep automated playback eligible without a user gesture.
      // One clip only: 24s to observe decode in smoke mode; 10m to make
      // the old and hypothetical new saver deadlines distinguishable.
      timer = window.setTimeout(play, mode === "smoke" ? 24000 : 600000);
    }
  }
  document.addEventListener("webOSLaunch", labLaunch, true);
  window.addEventListener("resize", size);
  size();
  paint();
}());

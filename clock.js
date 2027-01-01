"use strict";
// The counter at the top, the film's parts, the play of the search, and the copy buttons.
(() => {
  const $ = id => document.getElementById(id);
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const OVER = 2 ** 31, DAY = 86400000;

  // The counter goes at its real pace from when the page was opened. Holding the button skips it ahead: faster and
  // faster, and slower again before the end, so that its last second passes at its real pace.
  const FAST = 7 * DAY / 1000, WARM = 900, NEAR = 230, LAST = 700;
  const now = $("now"), hold = $("hold"), bits = $("bits");
  let opened = Date.now();
  let skipped = 0, held = 0, holding = false, ended = 0, since = 0, before = 0, drawn = 0, last = 0, seen = true, asked = 0;
  const cells = Array.from({ length: 32 }, () => bits.appendChild(document.createElement("i")));

  const value = () => Date.now() - opened + skipped;
  function skip(ms) {
    for (; ms > 0; ms -= 4) {
      const left = OVER - LAST - value();
      if (left <= 0) return;
      held += 4;
      skipped += Math.min(left, 4 * Math.min(FAST * Math.min(1, held / WARM) ** 2, left / NEAR));
    }
  }
  const put = (one, text) => { if (one.textContent !== text) one.textContent = text; };
  const state = name => { if (now.dataset.at !== name) now.dataset.at = name; };
  const spoken = ms => {
    const d = Math.floor(ms / DAY), h = Math.floor(ms % DAY / 3600000), m = Math.floor(ms % 3600000 / 60000);
    return `${d} day${d === 1 ? "" : "s"} ${h} h ${String(m).padStart(2, "0")} min`;
  };
  function draw(at) {
    const count = Math.floor(value()), turned = count >= OVER;
    if (turned && !ended) overflow();
    const shown = ended ? count - 2 ** 32 : count;
    const figures = String(Math.abs(shown)).padStart(10, "0").replace(/\B(?=(\d{3})+$)/g, ",");
    const from = Math.max(0, figures.search(/[1-9]/));
    put($("sign"), shown < 0 ? "\u2212" : "+");
    put($("zeros"), figures.slice(0, from));
    $("digits").textContent = figures.slice(from);
    // A bit that changes too fast to be seen is drawn as one that does.
    const pace = at > drawn ? Math.abs(count - last) / (at - drawn) * 1000 : 1000;
    for (let bit = 31; bit >= 0; bit--) {
      const fast = bit < 31 && pace / 2 ** bit > 6;
      const look = fast ? "fast" : shown >>> bit & 1 ? "on" : "";
      if (cells[31 - bit].className !== look) cells[31 - bit].className = look;
    }
    last = count; drawn = at;
    if (!ended) $("fill").style.transform = `scaleX(${Math.min(1, count / OVER)})`;
    if (!ended && skipped) { state("ahead"); put($("line"), `${spoken(skipped)} skipped`); }
  }
  function overflow() {
    ended = performance.now();
    release();
    // The button for the last second goes away: who pressed it by key stays at the counter.
    if (document.activeElement === $("last")) hold.focus({ preventScroll: true });
    now.classList.add("over");
    $("line").textContent = "The sign flips";
    // First the flip by itself, then what it means.
    setTimeout(() => {
      if (!ended) return;
      state("over");
      $("line").textContent = "The sign flips, and HAProxy stops answering";
      $("word").textContent = "Start again";
      $("status").textContent = `${$("line").textContent}. ${$("over").textContent}`;
    }, still.matches ? 0 : 500);
  }
  function again() {
    skipped = held = ended = last = 0;
    drawn = -1e9;
    if (Date.now() - opened >= OVER) opened = Date.now();
    now.classList.remove("over");
    $("word").textContent = "Hold to skip ahead";
    $("line").textContent = when();
    $("status").textContent = "The counter is back at now.";
    state("rest");
    wake();
  }
  function press() {
    if (ended || holding) return;
    holding = true;
    held = 0;
    since = performance.now();
    $("word").textContent = "Keep holding";
    wake();
  }
  function release() {
    if (!holding) return;
    holding = false;
    if (ended) return;
    // Who only clicked has to be told that it wants to be held.
    $("word").textContent = performance.now() - since < 300 ? "Press and keep holding" : "Hold to go on";
    $("status").textContent = `${spoken(skipped)} skipped.`;
  }
  function step(at) {
    asked = 0;
    if (holding) skip(Math.min(100, at - before));
    before = at;
    // Every frame counts only while it is held, and in the last second. At its real pace thirty a second will do.
    const close = !ended && OVER - value() < 1500;
    const wait = still.matches ? (holding ? 200 : close ? 33 : 1000) : holding || close ? 0 : 32;
    if (at - drawn >= wait) draw(at);
    if (seen && !document.hidden) asked = requestAnimationFrame(step);
  }
  function wake() { if (!asked) { before = performance.now(); asked = requestAnimationFrame(step); } }

  let by = "";
  hold.addEventListener("pointerdown", event => {
    if (event.button) return;
    // Edge turns the press of a screen reader into a mouse without pressure. Its click is taken below.
    if (event.pointerType === "mouse" && !event.pressure) { by = ""; return; }
    // Not before it has been said what the overflow means.
    by = !ended ? "hold" : performance.now() - ended > 1200 ? "again" : "early";
    if (!ended) { hold.setPointerCapture(event.pointerId); press(); }
  });
  hold.addEventListener("pointermove", event => {
    if (!holding) return;
    const box = hold.getBoundingClientRect(), off = 24;
    if (event.clientX < box.left - off || event.clientX > box.right + off || event.clientY < box.top - off || event.clientY > box.bottom + off) release();
  });
  for (const name of ["pointerup", "pointercancel", "lostpointercapture", "blur"]) hold.addEventListener(name, release);
  addEventListener("blur", release);
  hold.addEventListener("contextmenu", event => event.preventDefault());
  hold.addEventListener("keydown", event => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (event.repeat) return;
    if (ended) { if (performance.now() - ended > 1200) again(); } else press();
  });
  hold.addEventListener("keyup", event => { if (event.key === " " || event.key === "Enter") { event.preventDefault(); release(); } });
  hold.addEventListener("click", event => {
    // A screen reader clicks without a pointer: it cannot hold, so it is taken to the end.
    if (!by) { if (ended) again(); else toLast(); }
    else if (by === "again" && ended) again();
    by = "";
  });
  function toLast() { if (!ended) { skipped = Math.max(skipped, OVER - 1500 - (Date.now() - opened)); wake(); } }
  $("last").addEventListener("click", toLast);

  const when = () => "Overflows on " + new Date(opened + OVER).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  $("line").textContent = when();
  state("rest");
  new IntersectionObserver(all => { seen = all[all.length - 1].isIntersecting; if (seen) wake(); }).observe(now);
  document.addEventListener("visibilitychange", () => { if (document.hidden) release(); else if (seen) wake(); });
  wake();

  // The film.
  const video = $("video"), parts = [...$("parts").querySelectorAll("button")];
  const play = () => video.play().catch(() => {});
  $("watch").addEventListener("click", event => { event.preventDefault(); video.scrollIntoView({ block: "center" }); video.focus({ preventScroll: true }); play(); });
  for (const part of parts) part.addEventListener("click", () => {
    video.currentTime = Number(part.dataset.from);
    video.scrollIntoView({ block: "center" });
    play();
  });
  video.addEventListener("timeupdate", () => {
    const on = parts.filter(part => Number(part.dataset.from) <= video.currentTime + 0.05).pop();
    for (const part of parts) if (part === on && video.currentTime > 0) part.setAttribute("aria-current", "true"); else part.removeAttribute("aria-current");
  });

  // The search, as it was printed. Each check stays as long as it took, thirty times as fast.
  const steps = $("steps"), marks = [...steps.querySelectorAll("i")], hint = matchMedia("(hover: none)").matches ? "Touch a mark to see when it was asked." : "Point at a mark to see when it was asked.";
  $("asked").textContent = hint;
  const told = mark => `${mark.dataset.at.replace(/^\+(\d+)d$/, "Day $1")}: ${mark.className.includes("ok") ? "answered" : "no answer"}. The copy got there in ${mark.dataset.took} s.`;
  let going = 0;
  function stop() {
    going++;
    steps.classList.remove("playing");
    $("replay").textContent = "Play the search";
    $("asked").textContent = hint;
  }
  function search() {
    const mine = ++going;
    for (const one of steps.querySelectorAll(".shown")) one.classList.remove("shown");
    steps.classList.add("playing");
    $("replay").textContent = "Stop";
    let next = 0;
    const show = () => {
      if (mine !== going) return;
      if (next === marks.length) {
        for (const one of steps.querySelectorAll("u, .limit, .zoom")) one.classList.add("shown");
        setTimeout(() => { if (mine === going) stop(); }, 1200);
        return;
      }
      const mark = marks[next], row = mark.closest(".step"), above = row.previousElementSibling;
      if (above) { above.classList.add("shown"); above.previousElementSibling.querySelector("u").classList.add("shown"); }
      mark.classList.add("shown");
      $("asked").textContent = told(mark);
      setTimeout(show, Number(mark.dataset.took) * 1000 / 30);
      next++;
    };
    show();
  }
  $("replay").addEventListener("click", () => steps.classList.contains("playing") ? stop() : search());
  steps.addEventListener("pointerover", event => {
    if (steps.classList.contains("playing")) return;
    const track = event.target.closest(".track");
    if (!track) $("asked").textContent = hint;
  });
  const nearest = event => {
    const track = event.target.closest(".track");
    if (!track || steps.classList.contains("playing")) return;
    const far = mark => Math.abs(mark.getBoundingClientRect().left + mark.offsetWidth / 2 - event.clientX);
    const mark = [...track.querySelectorAll("i")].reduce((a, b) => far(b) < far(a) ? b : a);
    $("asked").textContent = far(mark) < 24 ? told(mark) : hint;
  };
  steps.addEventListener("pointermove", nearest);
  steps.addEventListener("pointerdown", nearest);

  // The commands.
  for (const dd of document.querySelectorAll(".orders dd")) {
    const code = dd.querySelector("code"), button = document.createElement("button");
    button.type = "button"; button.className = "copy"; button.textContent = "Copy";
    button.setAttribute("aria-label", `Copy ${code.textContent}`);
    button.addEventListener("click", async () => {
      let said = "Copied";
      try { await navigator.clipboard.writeText(code.textContent); }
      catch { getSelection().selectAllChildren(code); said = "Selected"; }
      button.textContent = said;
      button.classList.add("done");
      $("copied").textContent = `${said}: ${code.textContent}`;
      setTimeout(() => { button.textContent = "Copy"; button.classList.remove("done"); }, 1600);
    });
    dd.append(button);
  }
})();

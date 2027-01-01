"use strict";
// Draws what the rows in results/ come to. The figures are made by tools/summary of the
// repository. First those that were saved with this page, then the newest from its main.
(() => {
  const HOME = "https://github.com/duongnq2798/later/";
  const NEWEST = "https://raw.githubusercontent.com/duongnq2798/later/main/results/summary.json";
  const DAY = 86400, FASTER = 250;
  // What was checked in the rounds of each group, for its dots.
  const CHECKED = {
    "clocks": ["Clocks, timers, disk reads", "1 and 2 processors"],
    "clocks-four": ["Clocks, timers, disk reads", "4 processors"],
    "days": ["The date", "paused, captured, copied, hibernated"],
    "disks": ["Postgres and its disk", "rows, logs, file system"],
    "serving": ["Serving meanwhile", "a stall, a lost answer, the date"],
    "stock": ["Stock services", "with an old Node that must fail"],
    "odd": ["Odd machines", "date set back, stopped, half moved"],
  };
  const $ = id => document.getElementById(id);
  const capital = text => text.replace(/^./, a => a.toUpperCase());
  const count = value => value.toLocaleString("en-US");
  const sum = values => values.reduce((a, b) => a + b, 0);
  const time = s => s < 60 ? `${s}\u00a0s` : `${Math.floor(s / 60)}\u00a0min\u00a0${String(s % 60).padStart(2, "0")}\u00a0s`;
  const short = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  const when = at => new Date(at).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
  const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen"];
  const word = value => WORDS[value] || count(value);
  const span = names => names.length > 1 ? `${names[0]} to ${names[names.length - 1]}` : names[0];
  const number = url => (url.match(/runs\/(\d+)/) || [])[1] || "run";

  function make(tag, about = {}, ...inside) {
    const svg = tag === "svg" || tag === "circle";
    const one = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
    for (const [name, value] of Object.entries(about)) one.setAttribute(name, value);
    one.append(...inside);
    return one;
  }
  const link = (url, words) => url.startsWith(HOME) ? make("a", { href: url }, words) : words;
  function table(into, heads, rows) {
    const cell = (tag, one) => Array.isArray(one) ? make(tag, { class: one[1] }, one[0]) : make(tag, {}, one);
    into.replaceChildren(
      make("thead", {}, make("tr", {}, ...heads.map(one => { const th = cell("th", one); th.scope = "col"; return th; }))),
      make("tbody", {}, ...rows.map(row => make("tr", {}, ...row.map(one => cell("td", one))))));
  }

  // The fifty days.
  let going = 0;
  function days(said) {
    const { ends, services, ahead_days: ahead } = said;
    const share = s => `${s / DAY / ahead * 100}%`;
    const first = services.find(one => one.name.startsWith("nginx")) || services[0];
    $("days-head").textContent = `${ahead === 50 ? "Fifty" : ahead} days ahead, in minutes`;
    $("days-says").textContent = `${services.length} stock services got there and still did their work, on day 25 and on day ${ahead}. ` +
      `${first.name.replace(/ \d+$/, "")} took ${time(first.median_s)}. ${capital(word(ends.length))} others, set up as their rows say, fail on the way.`;
    const limit = ends.find(one => one.name.startsWith("HAProxy"));
    $("often").textContent = `In ${limit.took_s.length} rounds the stretch that it named was never wider than ${limit.wide_s} s, and the median search took ${time(limit.median_s)}.`;
    $("median").textContent = time(limit.median_s);
    const axis = make("div", { class: "axis" });
    for (const day of [0, 25, ahead]) axis.append(make("span", { style: `left:${day / ahead * 100}%` }, day ? `day ${day}` : "today"));
    const rows = [make("div", { class: "day heads" }, make("span"), axis, make("span", { class: "took" }, "median"), make("span", { class: "range" }, "shortest to longest"))];
    const add = (one, at, way, about, more) => {
      const row = make("div", { class: more ? "day ends-early there" : "day there" },
        make("span", { class: "name" }, one.name, ...(more ? [make("small", {}, one.needs)] : [])), way,
        make("span", { class: "took" }, time(one.median_s)),
        make("span", { class: "range" }, `${short(one.took_s[0])} to ${short(one.took_s[one.took_s.length - 1])}`));
      row.title = about;
      Object.assign(row, { took: one.median_s, share: at });
      rows.push(row);
    };
    for (const one of ends) {
      const fails = one.begins_s, whole = Math.floor(fails);
      const at = one.stops_s ? `from day ${(fails / DAY).toFixed(1)} to ${(one.stops_s / DAY).toFixed(1)}` : `after ${Math.floor(whole / DAY)} d ${Math.floor(whole % DAY / 3600)} h ${Math.floor(whole % 3600 / 60)} min`;
      const way = make("div", { class: "way" }, make("i", { class: "gone" }), make("em", {}, `fails ${at}, found to within\u00a0${one.wide_s}\u00a0s`));
      if (one.stops_s) way.append(make("u", { style: `left:${share(fails)};width:${share(one.stops_s - fails)}` }));
      way.append(make("b", { class: "no", style: `left:${share(fails)}` }));
      add(one, fails / DAY / ahead, way, `Median of ${one.took_s.length} rounds of "later find", in which the stretch that it named was never wider than ${one.wide_s} s.`, true);
    }
    for (const one of services) add(one, 1, make("div", { class: "way" }, make("i", { class: "gone" }), make("b", { class: "ok", style: `left:${25 / ahead * 100}%` }), make("b", { class: "ok", style: "left:100%" })), `Median of ${one.took_s.length} rounds. It was asked on day 25 and on day ${ahead}.`);
    going++;
    $("days").classList.remove("going");
    $("days").replaceChildren(...rows);
    still(said);
  }
  const lines = () => [...$("days").querySelectorAll(".day:not(.heads)")];
  function still(said) {
    for (const row of lines()) {
      row.classList.add("there");
      row.querySelector(".gone").style.transform = `scaleX(${row.share})`;
    }
    const rounds = [...said.ends, ...said.services].map(one => one.took_s.length);
    $("gone").textContent = `Times are medians of ${Math.min(...rounds)} to ${Math.max(...rounds)} rounds. Played back ${FASTER} times faster.`;
    $("again").textContent = "Play the days";
    $("again").hidden = false;
  }
  function play(said) {
    const mine = ++going, rows = lines(), last = Math.max(...rows.map(row => row.took));
    let begun;
    $("days").classList.add("going");
    rows.forEach(row => row.classList.remove("there"));
    $("again").textContent = "Stop";
    const step = now => {
      if (mine !== going) return;
      begun ??= now;
      const s = (now - begun) / 1000 * FASTER;
      for (const row of rows) {
        const part = Math.min(1, s / row.took);
        row.querySelector(".gone").style.transform = `scaleX(${part * row.share})`;
        if (part === 1) row.classList.add("there");
      }
      if (s < last) {
        $("gone").textContent = `${time(Math.floor(s))} gone`;
        requestAnimationFrame(step);
      } else end(said);
    };
    requestAnimationFrame(step);
  }
  function end(said) {
    going++;
    $("days").classList.remove("going");
    still(said);
  }

  // A dot for each planted fault.
  function field(said) {
    const { faults, runs, planted, noticed } = said;
    $("field-head").textContent = noticed === planted ? `${count(planted)} planted faults, all noticed` : `${count(noticed)} of ${count(planted)} planted faults noticed`;
    const hint = `${faults.length} kinds of fault. ${matchMedia("(hover: none)").matches ? "Touch" : "Point at"} a dot to see what was spoilt.`;
    $("field-says").textContent = hint;
    const parts = [];
    const PITCH = 11;
    // One dot is told of at a time, in all groups.
    let clear = () => {};
    for (const group of new Set(faults.map(one => one.group))) {
      const mine = faults.filter(one => one.group === group);
      const [name, about] = CHECKED[group] || [group, ""];
      const seen = sum(mine.map(one => one.noticed.length)), all = seen + sum(mine.map(one => one.missed.length));
      const svg = make("svg", { role: "img", "aria-label": `${name}, ${about}: ${seen} of ${all} noticed` });
      for (const fault of mine) for (const kind of ["noticed", "missed"]) for (const run of fault[kind]) {
        const dot = make("circle", { r: 3.6 });
        if (kind === "missed") dot.classList.add("missed");
        Object.assign(dot, { fault, run: runs[run], kind });
        svg.append(dot);
      }
      const dots = [...svg.children];
      let across = 1, on = null, by = "mouse";
      svg.arrange = () => {
        across = Math.max(1, Math.floor(svg.clientWidth / PITCH));
        const high = Math.ceil(dots.length / across) * PITCH;
        svg.style.height = `${high}px`;
        svg.setAttribute("viewBox", `0 0 ${svg.clientWidth} ${high}`);
        svg.setAttribute("preserveAspectRatio", "xMinYMin meet");
        dots.forEach((dot, at) => { dot.setAttribute("cx", (at % across + 0.5) * PITCH); dot.setAttribute("cy", (Math.floor(at / across) + 0.5) * PITCH); });
      };
      const under = event => {
        const box = svg.getBoundingClientRect(), x = Math.floor((event.clientX - box.left) / PITCH), y = Math.floor((event.clientY - box.top) / PITCH);
        return x >= 0 && x < across && y >= 0 ? dots[y * across + x] || null : null;
      };
      const show = dot => {
        if (dot === on) return;
        if (dot && !on) { clear(); clear = () => show(null); }
        on?.classList.remove("on");
        on = dot;
        svg.classList.toggle("dimmed", Boolean(dot));
        for (const one of dots) one.classList.toggle("same", Boolean(dot) && one.fault === dot.fault);
        dot?.classList.add("on");
        $("field-says").textContent = dot ? `${dot.fault.spoilt} ${dot.kind === "noticed" ? "Noticed" : "Not noticed"} in run ${number(dot.run.url)}, ${when(dot.run.at)} UTC, virtax ${span(dot.run.virtax)}.${by === "mouse" ? "" : " Touch it again for its log."}` : hint;
      };
      svg.addEventListener("pointermove", event => { if (event.pointerType === "mouse") show(under(event)); });
      svg.addEventListener("pointerleave", event => { if (event.pointerType === "mouse") show(null); });
      // A click does not say in every browser what made it.
      svg.addEventListener("pointerdown", event => { by = event.pointerType; });
      svg.addEventListener("click", event => {
        const dot = under(event);
        if (!dot) return show(null);
        // A finger cannot point: its first touch says what the dot is, the second opens it.
        if (by !== "mouse" && dot !== on) return show(dot);
        if (dot.run.url.startsWith(HOME)) open(dot.run.url, "_blank", "noopener");
      });
      parts.push(make("h3", {}, name, make("small", {}, about), make("small", {}, `${count(seen)} of ${count(all)}`)), svg);
    }
    $("field").replaceChildren(...parts);
    arrange();
    $("kinds-head").textContent = `The ${faults.length} kinds as a table`;
    table($("kinds"), ["What was spoilt", ["Noticed", "n"], "Newest run"], faults.map(one => {
      const run = runs[Math.min(...one.noticed, ...one.missed)];
      return [[one.spoilt, "long"], [`${one.noticed.length} of ${one.noticed.length + one.missed.length}`, "n"], link(run.url, number(run.url))];
    }));
  }
  const arrange = () => { for (const svg of $("field").querySelectorAll("svg")) svg.arrange(); };

  function draw(said, fresh) {
    const { releases, runs } = said;
    asof(said, fresh);
    days(said);
    field(said);
    const names = releases.map(one => one.virtax);
    $("releases-head").textContent = `The ${word(releases.length)} releases of virtax it was tested on, ${span(names)}`;
    table($("releases"), ["virtax", "virtax-vmm", ["./try passed", "n"], ["Faults noticed", "n"]], [...releases].reverse().map(one => [
      one.virtax, link(`${HOME}blob/main/vmm/${one.virtax}.lock`, one.vmm.slice(0, 8)), [`${one.try_right} of ${one.try}`, "n"], [`${one.noticed} of ${one.planted}`, "n"]]));
    table($("runs"), ["When (UTC)", "virtax", ["Rounds right", "n"], "Log"], runs.slice(0, releases.length).map(one => [
      when(one.at), span(one.virtax), [`${one.right} of ${one.rounds}`, "n"], link(one.url, number(one.url))]));
  }
  function asof(said, fresh) {
    $("asof").replaceChildren(`These figures come from ${count(said.rounds)} rounds on GitHub's machines, the newest of ${when(said.newest)} UTC. ` +
      (fresh ? "Read from the repository just now. " : "As saved with this page. "), make("a", { href: `${HOME}tree/main/results` }, "Every round, with its figures and its log"));
  }

  const usable = said => said && said.format === 1 && said.newest && said.runs.length && said.services.length && said.releases.length
    && said.faults?.length && said.faults.every(one => Array.isArray(one.noticed) && Array.isArray(one.missed))
    && [...said.ends, ...said.services].every(one => one.took_s?.length)
    && said.ends.some(one => one.name.startsWith("HAProxy")) && said.runs.every(one => one.url.startsWith(HOME));
  async function read(url) {
    const answer = await fetch(url, { signal: AbortSignal.timeout(8000), cache: "no-cache" });
    if (!answer.ok) throw new Error(`${answer.status}`);
    const said = await answer.json();
    if (!usable(said)) throw new Error("another form");
    return said;
  }

  let shown = null, played = false;
  function begin() {
    $("again").addEventListener("click", () => {
      played = true;
      if ($("days").classList.contains("going")) end(shown); else play(shown);
    });
    let wide = 0;
    new ResizeObserver(() => { if ($("field").clientWidth !== wide) { wide = $("field").clientWidth; arrange(); } }).observe($("field"));
    // Once by itself, when it comes into sight, and not for who wants things to stand still.
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    new IntersectionObserver((seen, watch) => {
      if (played || !seen.some(one => one.isIntersecting)) return;
      played = true;
      watch.disconnect();
      play(shown);
    }, { threshold: 0.35 }).observe($("days"));
  }
  (async () => {
    const newest = read(NEWEST).catch(() => null);
    const saved = JSON.parse($("saved")?.textContent || "null") || await read("summary.json").catch(() => null);
    if (saved) { draw(shown = saved, false); begin(); }
    const now = await newest;
    if (!saved && !now) document.documentElement.classList.remove("js-figures");
    if (now && (!saved || now.newest >= saved.newest)) {
      const same = saved && JSON.stringify(now) === JSON.stringify(saved);
      const running = $("days").classList.contains("going");
      shown = now;
      if (same) asof(now, true); else { draw(now, true); if (running) play(now); }
      if (!saved) begin();
    }
  })();
})();

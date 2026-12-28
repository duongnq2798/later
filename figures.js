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
    "stock": ["Stock services", "beside them an old Node that has to fail"],
    "odd": ["Odd machines", "date set back, stopped, half moved"],
  };
  const $ = id => document.getElementById(id);
  const count = value => value.toLocaleString("en-US");
  const sum = values => values.reduce((a, b) => a + b, 0);
  const time = s => s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
  const short = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  const when = at => new Date(at).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";
  const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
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
    $("days-head").textContent = `${ahead} days ahead, in minutes`;
    $("days-says").replaceChildren(`${services.length} stock services got there and did their work, asked on day 25 and on day ${ahead}. ` +
      `${word(ends.length).replace(/^./, a => a.toUpperCase())} published images fail on the way, and `, make("code", {}, "later"), " names the seconds in which that begins.");
    const axis = make("div", { class: "axis" });
    for (let day = 0; day <= ahead; day += 10) axis.append(make("span", { style: `left:${day / ahead * 100}%` }, day ? `day ${day}` : "today"));
    const rows = [make("div", { class: "day heads" }, make("span"), axis, make("span", { class: "took" }, "it took"), make("span", { class: "range" }, "fastest to slowest round"))];
    const add = (one, at, way, about, more) => {
      const row = make("div", { class: more ? "day ends there" : "day there" },
        make("span", { class: "name" }, one.name, ...(more ? [make("small", {}, one.needs)] : [])), way,
        make("span", { class: "took" }, time(one.median_s), ...(more ? [make("small", {}, more)] : [])),
        make("span", { class: "range" }, `${short(one.took_s[0])} to ${short(one.took_s[one.took_s.length - 1])}`));
      row.title = about;
      Object.assign(row, { took: one.median_s, share: at });
      rows.push(row);
    };
    for (const one of ends) {
      const fails = one.begins_s, whole = Math.floor(fails);
      const at = one.stops_s ? `from day ${(fails / DAY).toFixed(1)} to ${(one.stops_s / DAY).toFixed(1)}` : `after ${Math.floor(whole / DAY)} d ${Math.floor(whole % DAY / 3600)} h ${Math.floor(whole % 3600 / 60)} min`;
      const way = make("div", { class: "way" }, make("i"), make("em", { style: `left:${share(fails)}` }, `fails ${at}`));
      if (one.stops_s) way.append(make("u", { style: `left:${share(fails)};width:${share(one.stops_s - fails)}` }));
      way.append(make("b", { style: `left:${share(fails)}` }, "\u00d7"));
      add(one, fails / DAY / ahead, way, `Median of ${one.took_s.length} rounds of "later find", in which the stretch that it named was never wider than ${one.wide_s} s.`, `to within ${one.wide_s} s`);
    }
    for (const one of services) add(one, 1, make("div", { class: "way" }, make("i"), make("b", { style: "left:100%" })), `Median of ${one.took_s.length} rounds. It was asked on day 25 and on day ${ahead}.`);
    going++;
    $("days").classList.remove("going");
    $("days").replaceChildren(...rows);
    still(said);
  }
  const lines = () => [...$("days").querySelectorAll(".day:not(.heads)")];
  function still(said) {
    for (const row of lines()) {
      row.classList.add("there");
      row.querySelector("i").style.transform = `scaleX(${row.share})`;
    }
    const rounds = [...said.ends, ...said.services].map(one => one.took_s.length);
    $("gone").textContent = `Times are medians of ${Math.min(...rounds)} to ${Math.max(...rounds)} rounds. Played ${FASTER} times as fast as it went, each line at an even pace.`;
    $("again").textContent = "Play it";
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
        row.querySelector("i").style.transform = `scaleX(${part * row.share})`;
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
    const hint = `${faults.length} kinds of fault. Point at a dot, or touch it, to see what was spoilt.`;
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
        $("field-says").textContent = dot ? `${dot.fault.spoilt} ${dot.kind === "noticed" ? "Noticed" : "Not noticed"} in run ${number(dot.run.url)}, ${when(dot.run.at)}, virtax ${span(dot.run.virtax)}.` : hint;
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
    $("figures").hidden = false;
    const { ends, services, releases, runs } = said;
    asof(said, fresh);
    const limit = ends.find(one => one.name.startsWith("HAProxy")), first = services.find(one => one.name.startsWith("nginx")) || services[0];
    const names = releases.map(one => one.virtax);
    $("big").replaceChildren(...[
      [`${limit.wide_s} s`, `or less: how closely each of ${limit.took_s.length} rounds named when HAProxy begins to fail, ${(limit.begins_s / DAY).toFixed(1)} days after its last visitors`],
      [time(first.median_s), `for ${first.name.replace(/ \d+$/, "")} to live ${said.ahead_days} days, in the median of ${first.took_s.length} rounds`],
      [count(said.noticed), said.noticed === said.planted ? `faults planted in these rounds to try the checks, and every one was noticed` : `planted faults noticed, of ${count(said.planted)}`],
      [`${names.length} releases`, `of virtax have a patched virtax-vmm that was built and tested for them, ${span(names)}`],
    ].map(([figure, about]) => make("div", {}, make("dt", {}, about), make("dd", {}, figure))));
    days(said);
    field(said);
    $("releases-head").textContent = `On ${word(releases.length)} releases of virtax`;
    table($("releases"), ["virtax", "virtax-vmm", ["./try passed", "n"], ["Faults noticed", "n"]], [...releases].reverse().map(one => [
      one.virtax, link(`${HOME}blob/main/vmm/${one.virtax}.lock`, one.vmm.slice(0, 8)), [`${one.try_right} of ${one.try}`, "n"], [`${one.noticed} of ${one.planted}`, "n"]]));
    table($("runs"), ["When", "virtax", ["Rounds right", "n"], "Log"], runs.slice(0, releases.length).map(one => [
      when(one.at), span(one.virtax), [`${one.right} of ${one.rounds}`, "n"], link(one.url, number(one.url))]));
  }
  function asof(said, fresh) {
    $("asof").replaceChildren(`${count(said.rounds)} rounds on GitHub's machines with the present virtax-vmm, judged by the present limits, the newest of ${when(said.newest)}. ` +
      (fresh ? "Read from the repository just now. " : "As saved with this page. "), make("a", { href: `${HOME}tree/main/results` }, "Every round, with its figures and its log"));
  }

  const usable = said => said && said.format === 1 && said.newest && said.runs.length && said.services.length && said.releases.length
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
    // It was not there yet when the browser looked for it.
    if (location.hash === "#figures") $("figures").scrollIntoView();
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
    if (now && (!saved || now.newest >= saved.newest)) {
      const same = saved && JSON.stringify(now) === JSON.stringify(saved);
      const running = $("days").classList.contains("going");
      shown = now;
      if (same) asof(now, true); else { draw(now, true); if (running) play(now); }
      if (!saved) begin();
    }
  })();
})();

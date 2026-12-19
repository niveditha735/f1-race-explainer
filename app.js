"use strict";

// ------------------------------------------------------------
// 1. Fixed vocabulary
// ------------------------------------------------------------

// Plain-English definitions shown as tooltips. Keys are lower case.
const GLOSSARY = {
  "pole position": "First place on the starting grid, earned by the fastest qualifying lap.",
  "pit lane": "The road beside the track where cars stop for tyres. A speed limit applies, so a stop costs roughly 20 seconds or more.",
  "yellow flag": "Danger ahead on that part of the track. Drivers must slow down and may not overtake.",
  "blue flag": "Shown to a slower car that is about to be lapped. It must let the faster car through.",
  "chequered flag": "Waved at the end of the race.",
  "red flag": "Racing is stopped. Cars return to the pit lane until the track is safe to restart.",
  "virtual safety car": "Every driver must slow to a set speed and keep their gap. There is no car leading the field.",
  "safety car": "A car that leads the field at reduced speed while a hazard is cleared. Nobody may overtake it.",
  "track limits": "Drivers must stay within the white lines. A lap time can be deleted if a car goes wide.",
  "stint": "The run of laps a driver does on one set of tyres.",
  "soft": "The softest tyre: fastest at first, but it wears out sooner.",
  "medium": "A balance between speed and how long the tyre lasts.",
  "hard": "The hardest tyre: slower per lap, but it lasts the longest.",
  "intermediate": "A tyre with shallow grooves for damp tracks.",
};

const COMPOUNDS = {
  SOFT: { letter: "S", word: "softs" },
  MEDIUM: { letter: "M", word: "mediums" },
  HARD: { letter: "H", word: "hards" },
  INTERMEDIATE: { letter: "I", word: "intermediates" },
  WET: { letter: "W", word: "wet-weather tyres" },
};

const EVENT_LABELS = {
  yellow: "Yellow flag",
  blue: "Blue flag",
  car_event: "Car event",
  incident: "Incident",
  chequered: "Chequered flag",
  warning_flag: "Warning flag",
  track_limits: "Track limits",
  retirement: "Retirement",
  info: "Race control",
};
const MINOR_KINDS = new Set(["blue", "track_limits"]);
// Covered by the plain-English safety car / red flag sentences, so not repeated as raw messages.
const COVERED_KINDS = new Set(["safety_car", "red_flag"]);

function compoundInfo(c) {
  return COMPOUNDS[c] || { letter: "?", word: String(c || "unknown tyres").toLowerCase() };
}

// ------------------------------------------------------------
// 2. Tooltips: wrap glossary words found in a sentence
// ------------------------------------------------------------

const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const TERM_RE = new RegExp(
  "\\b(" +
    Object.keys(GLOSSARY)
      .sort((a, b) => b.length - a.length) // longest first
      .map(escapeRe)
      .join("|") +
    ")s?\\b",
  "gi"
);

function tipFor(word) {
  const k = word.toLowerCase();
  return GLOSSARY[k] || GLOSSARY[k.replace(/s$/, "")];
}

// Returns a DocumentFragment: plain text with glossary words as <span class="term">.
function withGlossary(text) {
  const frag = document.createDocumentFragment();
  let last = 0;
  for (const m of text.matchAll(TERM_RE)) {
    if (m.index > last) frag.append(text.slice(last, m.index));
    const span = document.createElement("span");
    span.className = "term";
    span.tabIndex = 0;
    span.dataset.tip = tipFor(m[0]);
    span.textContent = m[0];
    frag.append(span);
    last = m.index + m[0].length;
  }
  if (last < text.length) frag.append(text.slice(last));
  return frag;
}

// ------------------------------------------------------------
// 3. State and small helpers
// ------------------------------------------------------------

let data = null; // the race being shown
let season = null; // data/index.json
let timer = null;
let loadToken = 0;
const cache = {}; // file -> parsed race

const $ = (id) => document.getElementById(id);

function driver(n) {
  return data.drivers[String(n)] || {};
}
const code = (n) => driver(n).code || "#" + n;
const fullName = (n) => driver(n).name || code(n);

function el(tag, className, text) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text !== undefined) e.textContent = text;
  return e;
}

function chip(tyre) {
  const info = compoundInfo(tyre.compound);
  const c = el("span", "chip chip-" + (COMPOUNDS[tyre.compound] ? tyre.compound : "UNKNOWN"),
    info.letter + " " + tyre.age);
  c.title = `${info.word}, ${tyre.age} laps old`;
  return c;
}

const outSet = (lap) => new Set(data.laps[lap].out || []);

// How many places each running driver gained since the previous lap (negative = lost).
// Cars that have retired are left out, so a retirement is not counted as everyone behind gaining a place.
function placeChanges(lap) {
  const cur = data.laps[lap].order;
  const prev = lap > 0 ? data.laps[lap - 1].order : cur;
  const gone = outSet(lap);
  const curRun = cur.filter((d) => !gone.has(d));
  const prevRun = prev.filter((d) => !gone.has(d));
  const out = {};
  curRun.forEach((drv, i) => { out[drv] = prevRun.indexOf(drv) - i; });
  return out;
}

// ------------------------------------------------------------
// 4. The explanation rules (no AI: every sentence comes from a field)
// ------------------------------------------------------------

// One plain sentence for each safety car / virtual safety car / red flag period that touches this lap.
function periodItems(lap) {
  const items = [];
  for (const p of data.periods || []) {
    if (lap < p.start_lap || lap > p.end_lap) continue;
    const first = lap === p.start_lap;
    const last = lap === p.end_lap;
    let text;
    if (p.kind === "SC") {
      text = first && last ? "The safety car came out and went back in during this lap."
        : first ? "Safety car: there is a hazard on the track, so the field slows down and bunches up behind it. Nobody may overtake."
        : last ? "The safety car comes in at the end of this lap, so racing restarts."
        : "The safety car is still out.";
    } else if (p.kind === "VSC") {
      text = first && last ? "A virtual safety car period started and ended during this lap."
        : first ? "Virtual safety car: every driver must slow to a set speed and keep their gap. There is no car leading the field."
        : last ? "The virtual safety car period ends this lap."
        : "The virtual safety car is still in force.";
    } else {
      text = first && last ? "Red flag: the race was stopped and the cars went back to the pit lane. It restarted afterwards, so this lap includes the stoppage."
        : first ? "Red flag: the race was stopped and the cars went back to the pit lane."
        : last ? "The race restarted after the red flag."
        : "The race is still stopped under the red flag.";
    }
    items.push({ cls: "status status-" + p.kind, text });
  }
  return items;
}

function explain(lap, showMinor) {
  const cur = data.laps[lap];
  const prev = lap > 0 ? data.laps[lap - 1] : null;
  const total = data.race.total_laps;
  const items = []; // { cls, text } or { cls, label, msg }

  if (!prev) {
    items.push({ cls: "lead", text: `The grid, before the start. ${fullName(cur.order[0])} is on pole position.` });
    const counts = {};
    Object.values(cur.tyres).forEach((t) => { counts[t.compound] = (counts[t.compound] || 0) + 1; });
    const parts = Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .map(([c, n]) => `${n} on ${compoundInfo(c).word}`);
    items.push({ cls: "plain", text: `Starting tyres: ${parts.join(", ")}.` });
    const dns = data.did_not_start || [];
    if (dns.length) {
      items.push({ cls: "plain", text: `Did not start: ${dns.map(fullName).join(", ")}.` });
    }
    (data.notes || []).forEach((n) => items.push({ cls: "muted", text: n }));
    items.push({ cls: "muted", text: "Drag the slider, press Play, or use the arrow keys to move through the race." });
    return items;
  }

  // Leader
  const running = cur.order.filter((d) => !outSet(lap).has(d));
  const leader = running[0];
  const prevRunning = prev.order.filter((d) => !outSet(lap - 1).has(d));
  const leaderBefore = prevRunning[0];
  items.push({
    cls: "lead",
    text: leader !== leaderBefore
      ? `End of lap ${lap} of ${total}. ${fullName(leader)} took the lead from ${code(leaderBefore)}.`
      : `End of lap ${lap} of ${total}. ${fullName(leader)} leads.`,
  });

  items.push(...periodItems(lap));

  // Pit stops
  for (const p of cur.pits) {
    const from = compoundInfo(p.from.compound).word;
    const to = compoundInfo(p.to.compound).word;
    const toAge = p.to.age_at_fit > 0 ? `${p.to.age_at_fit}-lap-old ` : "";
    let text = p.red_flag
      ? `${fullName(p.driver)} changed tyres under the red flag (a free change, not a normal pit stop): ${p.from.age}-lap-old ${from} for ${toAge}${to}.`
      : `${fullName(p.driver)} pitted on lap ${lap}: swapped ${p.from.age}-lap-old ${from} for ${toAge}${to}.`;
    if (p.pit_seconds != null && !p.red_flag) text += ` Time in the pit lane: ${p.pit_seconds} s.`;
    items.push({ cls: "pit", text });
  }

  // Biggest climbers (a fact about positions, not a guess about why)
  const changes = placeChanges(lap);
  const climbers = Object.entries(changes)
    .filter(([, d]) => d >= 2)
    .sort((a, b) => b[1] - a[1]);
  if (climbers.length) {
    const shown = climbers.slice(0, 4).map(([drv, d]) => `${code(drv)} (+${d})`).join(", ");
    const more = climbers.length > 4 ? ` and ${climbers.length - 4} more` : "";
    items.push({ cls: "plain", text: `Gained the most places this lap: ${shown}${more}.` });
  }

  // Race control messages and retirements
  const hidden = [];
  let shownEvents = 0;
  for (const e of cur.events) {
    if (COVERED_KINDS.has(e.kind)) continue;
    if (MINOR_KINDS.has(e.kind) && !showMinor) { hidden.push(e); continue; }
    if (e.kind === "retirement") {
      items.push({ cls: "event retire", label: "Retirement", msg: `${fullName(e.drivers[0])} stopped on lap ${lap} and is out of the race.` });
    } else {
      items.push({ cls: "event", label: EVENT_LABELS[e.kind] || "Race control", msg: e.text });
    }
    shownEvents++;
  }
  if (hidden.length) {
    items.push({ cls: "muted", text: `${hidden.length} minor message${hidden.length > 1 ? "s" : ""} hidden (blue flags, track limits).` });
  }
  if (!cur.pits.length && !shownEvents && !hidden.length && cur.status === "GREEN") {
    items.push({ cls: "muted", text: "No pit stops or race control messages this lap." });
  }
  return items;
}

// ------------------------------------------------------------
// 5. Drawing
// ------------------------------------------------------------

const rowEls = {};

// Rows are created once per race; each lap just moves them, so they can slide.
function buildRows() {
  Object.keys(rowEls).forEach((k) => delete rowEls[k]);
  const rows = data.laps[0].order.map((drv) => {
    const li = el("li");
    const pos = el("span", "pos");
    const team = el("span", "team");
    team.style.background = "#" + (driver(drv).colour || "888888");
    const delta = el("span", "delta");
    const tyre = el("span", "tyre");
    const pit = el("span", "pitbadge");
    li.append(pos, team, el("span", "code", code(drv)), el("span", "name", driver(drv).name || ""), delta, tyre, pit);
    rowEls[drv] = { li, pos, delta, tyre, pit };
    return li;
  });
  $("order").style.height = `calc(${rows.length} * var(--row-h, 38px))`;
  $("order").replaceChildren(...rows);
}

function renderOrder(lap) {
  const cur = data.laps[lap];
  const changes = placeChanges(lap);
  const gone = outSet(lap);
  const pitters = {};
  cur.pits.forEach((p) => { pitters[p.driver] = p; });

  cur.order.forEach((drv, i) => {
    const r = rowEls[drv];
    if (!r) return;
    const isOut = gone.has(drv);
    r.li.style.transform = `translateY(calc(${i} * var(--row-h, 38px)))`;
    r.li.classList.toggle("pitted", !!pitters[drv]);
    r.li.classList.toggle("out", isOut);
    r.pos.textContent = i + 1;
    const d = isOut ? 0 : changes[drv];
    r.delta.className = "delta " + (d > 0 ? "up" : d < 0 ? "down" : "");
    r.delta.textContent = d > 0 ? "▲" + d : d < 0 ? "▼" + -d : "";
    const t = cur.tyres[String(drv)];
    r.tyre.replaceChildren(t ? chip(t) : el("span", "chip chip-UNKNOWN", "?"));
    const pit = pitters[drv];
    r.pit.textContent = isOut ? "OUT" : pit ? "PIT → " + compoundInfo(pit.to.compound).letter : "";
  });
}

// The whole race as a strip: pit stops make bars taller, race control messages add a dot,
// and safety car / virtual safety car / red flag laps get a coloured underline.
function buildStrip() {
  const ticks = data.laps.map((l) => {
    const b = el("button", "tick");
    b.type = "button";
    b.tabIndex = -1;
    const n = l.pits.length;
    b.style.setProperty("--h", n ? Math.min(100, 30 + n * 14) + "%" : "12%");
    if (n) b.classList.add("has-pit");
    if (l.events.some((e) => !MINOR_KINDS.has(e.kind) && !COVERED_KINDS.has(e.kind))) b.classList.add("has-event");
    if (l.status && l.status !== "GREEN") b.classList.add("st-" + l.status);
    b.addEventListener("click", () => { stop(); render(l.lap); });
    return b;
  });
  $("strip").replaceChildren(...ticks);
}

// ------------------------------------------------------------
// Finish banner: every number is counted from the race file
// ------------------------------------------------------------

function raceSummary() {
  const total = data.race.total_laps;
  const grid = data.laps[0].order;
  const finish = data.laps[total].order; // official classification order
  let stops = 0;
  let leadChanges = 0;
  data.laps.forEach((l, i) => {
    stops += l.pits.filter((p) => !p.red_flag).length;
    if (i > 0) {
      const a = l.order.find((d) => !outSet(i).has(d));
      const b = data.laps[i - 1].order.find((d) => !outSet(i - 1).has(d));
      if (a !== b) leadChanges++;
    }
  });
  let climber = null;
  const gone = new Set((data.retirements || []).map((r) => r.driver));
  (data.disqualified || []).forEach((d) => gone.add(d));
  finish.forEach((drv, i) => {
    if (gone.has(drv)) return;
    const gain = grid.indexOf(drv) - i;
    if (!climber || gain > climber.gain) climber = { drv, gain, from: grid.indexOf(drv) + 1, to: i + 1 };
  });
  const count = (k) => (data.periods || []).filter((p) => p.kind === k).length;
  return { grid, finish, stops, leadChanges, climber, sc: count("SC"), vsc: count("VSC"), red: count("RED") };
}

const teamColour = (n) => "#" + (driver(n).colour || "888888");
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function renderFinish() {
  const sum = raceSummary();
  const win = sum.finish[0];
  const box = $("finish");
  box.style.setProperty("--team", teamColour(win));

  const startPos = sum.grid.indexOf(win) + 1;
  const sub = el("p", "sub");
  sub.append(withGlossary(`${driver(win).team || ""}. Started P${startPos}${startPos === 1 ? " on pole position" : ""}.`));

  const podium = el("div", "podium");
  sum.finish.slice(0, 3).forEach((drv, i) => {
    const card = el("div");
    card.style.setProperty("--team", teamColour(drv));
    card.append(el("div", "p-pos", String(i + 1)), el("div", "p-code", code(drv)), el("div", "p-name", fullName(drv)));
    podium.append(card);
  });

  const facts = el("ul", "facts");
  const add = (t, cls) => facts.append(el("li", cls || "", t));
  add(`${plural(sum.stops, "pit stop", "pit stops")} in total.`);
  add(sum.leadChanges === 0
    ? "The lead never changed hands."
    : `The lead changed hands ${plural(sum.leadChanges, "time", "times")}, counted at the end of each lap.`);
  if (sum.climber && sum.climber.gain > 0) {
    add(`Biggest climber: ${fullName(sum.climber.drv)}, from P${sum.climber.from} on the grid to P${sum.climber.to} at the flag (+${sum.climber.gain}).`);
  }
  const trouble = [];
  if (sum.sc) trouble.push(plural(sum.sc, "safety car period", "safety car periods"));
  if (sum.vsc) trouble.push(plural(sum.vsc, "virtual safety car period", "virtual safety car periods"));
  if (sum.red) trouble.push(plural(sum.red, "red flag", "red flags"));
  add(trouble.length ? `Interruptions: ${trouble.join(", ")}.` : "No safety cars or red flags.");
  const ret = data.retirements || [];
  if (ret.length) add(`Retired: ${ret.map((r) => code(r.driver)).join(", ")}.`);
  const dns = data.did_not_start || [];
  if (dns.length) add(`Did not start: ${dns.map(code).join(", ")}.`);
  const dsq = data.disqualified || [];
  if (dsq.length) add(`Disqualified: ${dsq.map(code).join(", ")}.`);
  (data.notes || []).forEach((n) => add(n, "muted"));

  const again = el("button", "", "Celebrate again");
  again.type = "button";
  again.addEventListener("click", confetti);

  box.replaceChildren(el("h2", "", `${fullName(win)} wins the ${data.race.name}.`), sub, podium, facts, again);
}

let confettiFrame = 0;

function stopConfetti() {
  cancelAnimationFrame(confettiFrame);
  const cv = $("confetti");
  const ctx = cv.getContext && cv.getContext("2d");
  if (ctx) ctx.clearRect(0, 0, cv.width, cv.height);
}

function confetti() {
  const cv = $("confetti");
  const ctx = cv.getContext && cv.getContext("2d");
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!ctx || reduce) return;
  cancelAnimationFrame(confettiFrame);
  cv.width = window.innerWidth;
  cv.height = window.innerHeight;
  const colours = [teamColour(data.laps[data.race.total_laps].order[0]), "#ff3b36", "#ffd23f", "#e9ecf2", "#3fcf6e", "#4b8bff"];
  const bits = Array.from({ length: 160 }, () => ({
    x: Math.random() * cv.width, y: -Math.random() * cv.height * 0.6,
    w: 6 + Math.random() * 6, h: 8 + Math.random() * 8,
    vx: -1 + Math.random() * 2, vy: 2 + Math.random() * 3.5,
    rot: Math.random() * 6.28, vr: -0.2 + Math.random() * 0.4,
    c: colours[Math.floor(Math.random() * colours.length)],
  }));
  const t0 = performance.now();
  function frame(now) {
    ctx.clearRect(0, 0, cv.width, cv.height);
    let alive = false;
    for (const b of bits) {
      b.x += b.vx; b.y += b.vy; b.rot += b.vr;
      if (b.y < cv.height + 20) alive = true;
      ctx.save();
      ctx.translate(b.x, b.y);
      ctx.rotate(b.rot);
      ctx.fillStyle = b.c;
      ctx.fillRect(-b.w / 2, -b.h / 2, b.w, b.h);
      ctx.restore();
    }
    if (alive && now - t0 < 7000) confettiFrame = requestAnimationFrame(frame);
    else ctx.clearRect(0, 0, cv.width, cv.height);
  }
  confettiFrame = requestAnimationFrame(frame);
}

function renderPanel(lap) {
  const items = explain(lap, $("minor").checked);
  const nodes = items.map((it) => {
    const p = el("p", "item " + it.cls);
    if (it.label) {
      p.append(el("span", "label", ""), el("span", "msg", ""));
      p.firstChild.append(withGlossary(it.label + ": "));
      p.lastChild.append(withGlossary(it.msg));
    } else {
      p.append(withGlossary(it.text));
    }
    return p;
  });
  $("panel").replaceChildren(...nodes);
}

function render(lap) {
  const total = data.race.total_laps;
  lap = Math.max(0, Math.min(total, lap));
  $("slider").value = lap;
  $("slider").setAttribute("aria-valuetext", lap === 0 ? "Grid" : "Lap " + lap);
  $("lap-big").textContent = lap === 0 ? "Grid" : lap;
  $("lap-of").textContent = lap === 0 ? "" : "/ " + total;
  [...$("strip").children].forEach((b, i) => {
    b.classList.toggle("done", i <= lap);
    b.classList.toggle("on", i === lap);
  });
  renderOrder(lap);
  renderPanel(lap);
  document.body.dataset.status = lap === 0 ? "GREEN" : data.laps[lap].status || "GREEN"; // tints the background

  const atEnd = lap === total;
  const wasShowing = !$("finish").hidden;
  $("finish").hidden = !atEnd;
  if (atEnd && !wasShowing) {
    renderFinish();
    window.scrollTo({ top: 0, behavior: "smooth" });
    confetti();
  }
}

const currentLap = () => Number($("slider").value);

// ------------------------------------------------------------
// 6. Controls
// ------------------------------------------------------------

function stop() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = "Play";
}

function togglePlay() {
  if (!data) return;
  if (timer) { stop(); return; }
  if (currentLap() >= data.race.total_laps) render(0);
  $("play").textContent = "Pause";
  timer = setInterval(() => {
    if (currentLap() >= data.race.total_laps) { stop(); return; }
    render(currentLap() + 1);
  }, 800);
}

// Wired once; they always act on whichever race is loaded.
function bindControls() {
  $("slider").addEventListener("input", () => { if (data) { stop(); render(currentLap()); } });
  $("prev").addEventListener("click", () => { if (data) { stop(); render(currentLap() - 1); } });
  $("next").addEventListener("click", () => { if (data) { stop(); render(currentLap() + 1); } });
  $("play").addEventListener("click", togglePlay);
  $("minor").addEventListener("change", () => { if (data) renderPanel(currentLap()); });
  document.addEventListener("keydown", (e) => {
    if (!data) return;
    const t = e.target;
    if (t.tagName === "SELECT") return;
    if (t.tagName === "INPUT" && t.type === "range") return; // slider handles its own arrows
    if (e.key === "ArrowLeft") { stop(); render(currentLap() - 1); }
    if (e.key === "ArrowRight") { stop(); render(currentLap() + 1); }
  });
}

// ------------------------------------------------------------
// 7. Season menu and loading a race
// ------------------------------------------------------------

function showError(what, err) {
  $("race-name").textContent = "";
  $("panel").replaceChildren(el("p", "error",
    `Could not load ${what} (${err.message}). If you opened index.html by double-clicking it, ` +
    "browsers block that. Run  python -m http.server  in this folder and open http://localhost:8000"));
}

function showRace() {
  stopConfetti();
  $("finish").hidden = true;
  document.title = "F1 Race Explainer: " + data.race.name;
  // Page glow takes the winner's team colour (see picker.css)
  const winner = data.laps[data.race.total_laps].order[0];
  document.documentElement.style.setProperty("--accent", teamColour(winner));
  $("race-name").textContent = data.race.name;
  $("slider").max = data.race.total_laps;
  buildRows();
  buildStrip();
  render(0);
  window.scrollTo({ top: 0 });
}

async function loadRace(entry) {
  const token = ++loadToken;
  stop();
  $("race-name").textContent = "Loading " + entry.name + "…";
  try {
    if (!cache[entry.file]) {
      const r = await fetch(entry.file);
      if (!r.ok) throw new Error("HTTP " + r.status);
      cache[entry.file] = await r.json();
    }
    if (token !== loadToken) return; // a newer choice replaced this one
    data = cache[entry.file];
    showRace();
  } catch (err) {
    if (token === loadToken) showError(entry.file, err);
  }
}

// Only a plain #round-N goes in the address, so a race can be bookmarked or shared.
function showFromHash() {
  const m = /^#round-(\d+)$/.exec(location.hash);
  const round = m ? Number(m[1]) : null;
  const entry = season.races.find((r) => r.round === round) || season.races[0];
  $("race-pick").value = String(entry.round);
  loadRace(entry);
}

function buildPicker() {
  $("pick-label").textContent = season.year + " season";
  const pick = $("race-pick");
  pick.replaceChildren(...season.races.map((r) => {
    const o = el("option", "", `${r.round}. ${r.name.replace(/ \d{4}$/, "")}`);
    o.value = String(r.round);
    return o;
  }));
  pick.addEventListener("change", () => { location.hash = "round-" + pick.value; });
  window.addEventListener("hashchange", showFromHash);
}

bindControls();
fetch("data/index.json")
  .then((r) => {
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  })
  .then((json) => {
    season = json;
    if (!season.races || !season.races.length) throw new Error("no races in index.json");
    buildPicker();
    showFromHash();
  })
  .catch((err) => showError("data/index.json", err));

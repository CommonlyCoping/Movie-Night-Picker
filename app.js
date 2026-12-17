{
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const GENRES = ["Action & adventure", "Comedy", "Drama", "Sci-fi & fantasy", "Thriller & mystery", "Romance",
  "Family", "Animation", "Horror", "Musical", "Classic", "Western"];
const DECADES = [1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020];
const RATINGS = ["G", "PG", "PG-13", "R"]; // limit options; "any" = no limit
const RANK = { G: 0, PG: 1, "PG-13": 2, R: 3, NR: 3, "NC-17": 4 };
const BECH = ["Don't mind", "2 women", "They talk", "Full pass"];
const LEANS = [["crowd", "Crowd-pleaser"], ["any", "Either"], ["gem", "Hidden gem"]];
const RUN_ANY = 200, STORE = "movie-night-picker.v1";

const blank = (name) => ({ id: Math.random().toString(36).slice(2, 8), name, genres: {}, decades: [], minCritics: 0,
  minAudience: 0, bechdel: 0, maxRuntime: RUN_ANY, maxRating: "any", lean: "any" });

const sample = () => [
  Object.assign(blank("Alex"), { genres: { "Comedy": 1, "Sci-fi & fantasy": 1, "Horror": -1 }, decades: [1980, 1990],
    minCritics: 60, maxRuntime: 150 }),
  Object.assign(blank("Sam"), { genres: { "Drama": 1, "Romance": 1, "Comedy": 1, "Western": -1 }, decades: [1990, 2000],
    minCritics: 70, bechdel: 3, maxRuntime: 140, lean: "crowd" }),
];

let movies = [], state, pick = null, shownThisRound = [], info = {}, showAllServices = false;
// Shown first, in this order: the big subscriptions, then the main free services. The rest sit under "More services".
const SVC_MAIN = ["Netflix", "Prime Video", "Max", "Disney+", "Hulu", "Peacock", "Paramount+", "Apple TV",
  "Tubi", "Pluto TV", "The Roku Channel", "YouTube (free)", "Kanopy", "Hoopla", "Plex"];

function loadState(data) {
  const s = readState(data);
  // Drop decades the catalog no longer covers (the 1930s were removed).
  for (const p of s.people) p.decades = (p.decades || []).filter((d) => DECADES.includes(d));
  // Streaming services are one shared list for the household (added after launch).
  s.services = Array.isArray(s.services) ? s.services : [];
  return s;
}
function readState(data) {
  if (data && data.people) return data;
  try { const s = JSON.parse(localStorage.getItem(STORE)); if (s && s.people && s.people.length) return s; } catch (e) {}
  return { people: sample(), seen: [], isSample: true };
}
function save() { try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) {} }

/* ---------------- the matching model ---------------- */

// Hard limits: the strictest setting anyone chose.
function limits() {
  const P = state.people;
  const who = (key, better) => {
    let best = null;
    for (const p of P) if (best === null || better(p[key], best[key])) best = p;
    return best;
  };
  const c = who("minCritics", (a, b) => a > b), a = who("minAudience", (x, y) => x > y), b = who("bechdel", (x, y) => x > y);
  const r = who("maxRuntime", (x, y) => x < y);
  const rated = P.filter((p) => p.maxRating !== "any");
  const rt = rated.length ? rated.reduce((m, p) => (RANK[p.maxRating] < RANK[m.maxRating] ? p : m)) : null;
  const vetoes = {};
  for (const p of P) for (const [g, s] of Object.entries(p.genres)) if (s === -1) (vetoes[g] = vetoes[g] || []).push(p.name || "Someone");
  return {
    critics: { v: c.minCritics, by: c.name }, audience: { v: a.minAudience, by: a.name }, bechdel: { v: b.bechdel, by: b.name },
    runtime: { v: r.maxRuntime, by: r.name }, rating: rt ? { v: rt.maxRating, by: rt.name } : null, vetoes,
    services: state.services,
  };
}

// Each check returns true if the film passes; used for filtering and for "what's blocking" hints.
function checks(L) {
  return {
    critics: (m) => (m.critics ?? 0) >= L.critics.v,
    audience: (m) => m.audience == null || m.audience >= L.audience.v, // films since late 2020 have no audience score: let them through
    runtime: (m) => L.runtime.v >= RUN_ANY || m.runtime <= L.runtime.v,
    rating: (m) => !L.rating || RANK[m.rating] <= RANK[L.rating.v],
    genres: (m) => !m.genres.some((g) => L.vetoes[g]),
    // A film must be on at least one ticked service (none ticked = no limit).
    stream: (m) => !L.services.length || (m.stream || []).some((s) => L.services.includes(s)),
  };
}

function personScore(p, m) {
  const loves = Object.keys(p.genres).filter((g) => p.genres[g] === 1);
  const hit = loves.filter((g) => m.genres.includes(g));
  const why = [];
  let g = 0.6, d = 0.6, pop = 0.6;
  if (loves.length) { g = hit.length ? Math.min(1, 0.75 + 0.25 * (hit.length - 1)) : 0.15; if (hit.length) why.push(hit.join(", ")); }
  const dec = Math.floor(m.year / 10) * 10;
  if (p.decades.length) {
    if (p.decades.includes(dec)) { d = 1; why.push(`their ${dec}s`); }
    else d = p.decades.some((x) => Math.abs(x - dec) === 10) ? 0.45 : 0.15;
  }
  if (p.lean === "crowd") { pop = m.popularity; if (pop > 0.75) why.push("a crowd favourite"); }
  if (p.lean === "gem") { pop = 1 - m.popularity; if (pop > 0.6) why.push("a lesser-known pick"); }
  const q = Math.max(0, ((m.critics ?? 0) - p.minCritics) / Math.max(1, 100 - p.minCritics));
  let s = 0.45 * g + 0.3 * d + 0.1 * pop + 0.15 * q, note = "";
  // Bechdel is a strong preference, not a filter: each step short of this
  // person's bar cuts their score by a quarter. A film not rated yet (most films
  // after early 2021) counts as halfway, step 1.5: a mild penalty, still pickable.
  if (p.bechdel) {
    if (m.bechdel == null) {
      s *= 1 - 0.25 * Math.max(0, p.bechdel - 1.5);
      note = "Bechdel not rated yet";
    } else {
      const short = Math.max(0, p.bechdel - m.bechdel);
      if (short) { s *= 1 - 0.25 * short; note = `Below their Bechdel bar (step ${m.bechdel} of ${p.bechdel})`; }
      else why.push("their Bechdel bar");
    }
  }
  return { s, why, note, miss: loves.length && !hit.length };
}

function rank() {
  const L = limits(), C = checks(L), seen = new Set(state.seen);
  const pool = movies.filter((m) => !seen.has(m.id) && Object.values(C).every((f) => f(m)));
  const scored = pool.map((m) => {
    const per = state.people.map((p) => personScore(p, m));
    const ss = per.map((x) => x.s), mean = ss.reduce((a, b) => a + b, 0) / ss.length;
    return { m, per, score: 0.5 * mean + 0.5 * Math.min(...ss) };
  }).sort((a, b) => b.score - a.score);
  return { L, C, pool, scored, seen };
}

// Close matches: every film within 20 points of the best match, plus the top 20
// whatever their score, capped at the best 100. The pick is drawn from these with equal odds.
const TOP_N = 20, GAP = 0.2, MAX_CLOSE = 100;
function closeMatches(scored) {
  if (!scored.length) return [];
  const best = scored[0].score;
  return scored.filter((x, i) => i < TOP_N || x.score >= best - GAP).slice(0, MAX_CLOSE);
}

function draw(scored, avoid) {
  const close = closeMatches(scored);
  let opts = close.filter((x) => !avoid.includes(x.m.id));
  if (!opts.length) opts = close;
  return opts[Math.floor(Math.random() * opts.length)];
}

/* ---------------- rendering ---------------- */

function choose(id) {
  const { scored } = rank();
  const found = id && scored.find((x) => x.m.id === id);
  const next = found || (scored.length ? draw(scored, shownThisRound) : null);
  pick = next ? next.m.id : null;
  if (pick && !shownThisRound.includes(pick)) shownThisRound.push(pick);
  // Once every shortlisted film has been shown, start the cycle again.
  if (shownThisRound.length >= closeMatches(scored).length) shownThisRound = pick ? [pick] : [];
  renderShow(true);
}

// ---------- the TV and the card beside it ----------
// Images are TMDB paths ("/abc.jpg"); TMDB's CDN serves them at fixed widths.
const IMG = "https://image.tmdb.org/t/p/";
const LOADED = `onload="this.classList.add('in')" onerror="this.remove()"`;
const plural = (n, w) => `${n.toLocaleString("en-US")} ${w}${n === 1 ? "" : "s"}`;

function screenImage(m) {
  if (m.backdrop) return `<img class="bd" alt="" ${LOADED} src="${IMG}w780${esc(m.backdrop)}"
    srcset="${IMG}w780${esc(m.backdrop)} 780w, ${IMG}w1280${esc(m.backdrop)} 1280w" sizes="(max-width:900px) 92vw, 700px">`;
  if (m.poster) return `<img class="bd tall" alt="" ${LOADED} src="${IMG}w780${esc(m.poster)}">`;
  return "";   // the screen's own gradient stands in
}
// The soft glow a TV throws on the wall behind it, tinted by what's on screen.
const ambient = (path) => `<div class="amb" aria-hidden="true"${path ? ` style="background-image:url('${IMG}w300${esc(path)}')"` : ""}></div>`;
const tv = (screen, glow) => `<div class="tvwrap">${ambient(glow)}<div class="tv">${screen}</div><div class="console" aria-hidden="true"></div></div>`;

function whoSummary(p) {
  const love = Object.keys(p.genres).filter((g) => p.genres[g] === 1), no = Object.keys(p.genres).filter((g) => p.genres[g] === -1);
  const bits = [];
  if (love.length) bits.push("Loves " + love.join(", "));
  if (no.length) bits.push("no " + no.join(", "));
  if (p.decades.length) bits.push(p.decades.slice().sort().map((d) => String(d).slice(2) + "s").join(", "));
  return bits.join(" · ") || "No preferences yet";
}

// Before anyone presses "Find a movie" (or after settings rule out the last pick):
// the TV sits on its home screen, a wall of posters from the films still in the running.
function readyHTML(scored) {
  const n = scored.length;
  const wall = scored.filter((x) => x.m.poster).slice(0, 18)
    .map((x) => `<img alt="" ${LOADED} src="${IMG}w154${esc(x.m.poster)}">`).join("");
  return tv(`<div class="screen standby"><div class="mosaic" aria-hidden="true">${wall}</div>
        <div class="osd"><span class="kicker">Tonight's pick</span><h2 class="title">Ready when you are</h2>
        <p class="sub">${plural(n, "film")} fit everyone's dealbreakers</p></div></div>`, scored[0]?.m.poster) + `
    <div class="actions"><button class="btn" id="find">Find a movie</button></div>
    <section class="card"><h3>Who's in</h3>
      <div class="list">${state.people.map((p) => `<div class="who"><div class="row"><span>${esc(p.name || "Someone")}</span></div><span class="r">${esc(whoSummary(p))}</span></div>`).join("")}</div>
      <p class="small">Set each person's tastes below, then find a movie.</p></section>`;
}

function streamLine(m) {
  if (!m.stream) return "";
  if (!m.stream.length) return `<p class="kicker">Not included with any subscription or free service right now: rent or buy</p>`;
  const mine = state.services;
  return `<p class="stream"><span class="kicker">Streaming on</span> ${m.stream.map((s) => mine.includes(s) ? `<b>${esc(s)}</b>` : esc(s)).join(" · ")}</p>`;
}

function renderShow(anim) {
  const { scored, L, C } = rank();
  const cur = scored.find((x) => x.m.id === pick);
  const host = $("show");
  if (!cur) pick = null;
  if (!cur && scored.length) { host.innerHTML = readyHTML(scored); return; }
  if (!cur) {
    host.innerHTML = tv(`<div class="screen standby"><div class="osd"><span class="kicker">No signal</span>
        <h2 class="title">Nothing clears every dealbreaker</h2></div></div>`) + `
      <section class="card"><h3>What's blocking it</h3><p>${esc(blocker(L, C) || "Loosen a limit below and try again.")}</p>
        <p class="small">Dealbreakers combine strictly, so one tough setting can empty the list. The box under "Who's watching" shows which one.</p></section>`;
    return;
  }
  const m = cur.m, b = m.bechdel ?? -1;
  const pct = Math.round(cur.score * 100);
  const nClose = closeMatches(scored).length;
  host.innerHTML = tv(`
      <div class="screen${anim ? " on" : ""}">
        ${screenImage(m)}
        <span class="badge"><b>${pct}%</b> group match</span>
        <div class="osd">
          <span class="kicker">Tonight's pick${m.certified ? " · Certified Fresh" : ""}</span>
          <h2 class="title" aria-live="polite">${esc(m.title)}</h2>
          <p class="sub"><span>${m.year}</span><span>${m.runtime} min</span><span>${esc(m.rating === "NR" ? "Unrated" : m.rating)}</span></p>
        </div>
      </div>`, m.backdrop || m.poster) + `
    <div class="actions">
      <button class="btn" id="again" ${nClose < 2 ? "disabled" : ""}>Pick again</button>
      <button class="btn ghost" id="seenit">Seen it, pick another</button>
    </div>
    <article class="card${anim ? " on" : ""}">
      <div class="head">
        <div class="poster">${m.poster ? `<img alt="Poster for ${esc(m.title)}" src="${IMG}w185${esc(m.poster)}" srcset="${IMG}w185${esc(m.poster)} 1x, ${IMG}w342${esc(m.poster)} 2x" onerror="this.remove()">` : ""}</div>
        <div>
          <div class="meta"><span>Dir. <b>${esc(m.director)}</b></span></div>
          <div class="tags">${m.genres.map((g) => `<span class="tag">${esc(g)}</span>`).join("")}</div>
          ${streamLine(m)}
        </div>
      </div>
      ${m.desc ? `<p class="desc">${esc(m.desc)}</p>` : ""}
      ${m.cast.length ? `<p class="kicker">With ${esc(m.cast.join(", "))}</p>` : ""}
      <div class="scores">
        ${[["Critics", m.critics], ["Audience", m.audience]].map(([k, v]) => `<div class="score"><span class="kicker">${k}</span>
          <span class="n">${v == null ? "n/a" : v + "%"}</span><span class="bar"><i style="width:${v ?? 0}%"></i></span></div>`).join("")}
      </div>
      <div><span class="kicker">Bechdel test${b < 0 ? ": not rated yet" : ""}</span>
        <div class="bech">${["Two named women", "Who talk to each other", "About something besides a man"].map((t, i) => `<div class="${b > i ? "ok" : ""}">${t}</div>`).join("")}</div></div>
      <div class="links">
        <a href="https://www.justwatch.com/us/search?q=${encodeURIComponent(m.title)}" target="_blank" rel="noopener">Where to stream</a>
        <a href="${m.id.startsWith("tt") ? "https://www.rottentomatoes.com/search?search=" + encodeURIComponent(m.title) : "https://www.rottentomatoes.com/m/" + encodeURIComponent(m.id)}" target="_blank" rel="noopener">Rotten Tomatoes</a>
        ${m.bechdelId ? `<a href="https://bechdeltest.com/view/${m.bechdelId}/" target="_blank" rel="noopener">Bechdel details</a>` : `<a href="https://bechdeltest.com/" target="_blank" rel="noopener">Look it up on bechdeltest.com</a>`}
      </div>
      <p class="small">Drawn at random from a shortlist of ${nClose} film${nClose === 1 ? "" : "s"}</p>
    </article>
    <aside class="why">
      <h3>Why this one</h3>
      ${state.people.map((p, i) => { const r = cur.per[i]; const s = Math.round(r.s * 100);
        return `<div class="who"><div class="row"><span>${esc(p.name || "Someone")}</span><span>${s}%</span></div>
          <div class="mbar"><i style="width:${s}%"></i></div>
          <span class="r">${r.why.length ? "Matches " + esc(r.why.join(" · ")) : r.miss ? "None of their favourite genres, but clears every limit" : "No strong preferences set; clears every limit"}${r.note ? ". " + esc(r.note) : ""}</span></div>`; }).join("")}
    </aside>`;
}

function blocker(L, C) {
  // Which single limit, if dropped, would bring back the most films?
  const seen = new Set(state.seen), names = {
    critics: `critics ≥ ${L.critics.v}% (${L.critics.by})`, audience: `audience ≥ ${L.audience.v}% (${L.audience.by})`,
    runtime: `runtime ≤ ${L.runtime.v} min (${L.runtime.by})`,
    rating: L.rating ? `rated ${L.rating.v} or tamer (${L.rating.by})` : "", genres: "ruled-out genres", stream: "your streaming services" };
  let best = null;
  for (const k of Object.keys(C)) {
    const n = movies.filter((m) => !seen.has(m.id) && Object.entries(C).every(([j, f]) => j === k || f(m))).length;
    if (!best || n > best.n) best = { k, n };
  }
  const now = movies.filter((m) => !seen.has(m.id) && Object.values(C).every((f) => f(m))).length;
  return best && best.n > now ? `Biggest squeeze: ${names[best.k]}. Relaxing it would bring back ${best.n - now} film${best.n - now === 1 ? "" : "s"}.` : "";
}

function renderPool() {
  const { L, C, pool } = rank();
  const rules = [];
  if (L.critics.v) rules.push(`Critics ≥ ${L.critics.v}% · ${L.critics.by}`);
  if (L.audience.v) rules.push(`Audience ≥ ${L.audience.v}% · ${L.audience.by}`);
  if (L.runtime.v < RUN_ANY) rules.push(`≤ ${L.runtime.v} min · ${L.runtime.by}`);
  if (L.rating) rules.push(`${L.rating.v} or tamer · ${L.rating.by}`);
  for (const [g, who] of Object.entries(L.vetoes)) rules.push(`No ${g} · ${who.join(", ")}`);
  if (L.services.length) rules.push(`On ${L.services.join(" or ")}`);
  const prefs = state.people.filter((p) => p.bechdel).map((p) => `${p.name || "Someone"} prefers Bechdel: ${BECH[p.bechdel].toLowerCase()}`);
  const hint = pool.length < 15 ? blocker(L, C) : "";
  $("pool").innerHTML = `<span class="n">${pool.length}</span><span>of ${movies.filter((m) => !state.seen.includes(m.id)).length} films clear everyone's dealbreakers</span>
    <div class="rules">${rules.map((r) => `<span class="tag">${esc(r)}</span>`).join("") || `<span class="small">No dealbreakers set yet</span>`}</div>
    ${prefs.length ? `<p class="hint">Strong preferences, not limits: ${esc(prefs.join("; "))}.</p>` : ""}
    ${hint ? `<p class="hint">${esc(hint)}</p>` : ""}`;
  $("sample").textContent = state.isSample ? "Alex and Sam are examples. Rename them or add your own crew." : "";
}

function personHTML(p, i) {
  const id = (k) => `p${p.id}-${k}`;
  return `<div class="person" data-i="${i}">
    <div class="ph"><label class="small" for="${id("name")}" style="position:absolute;left:-9999px">Name</label>
      <input id="${id("name")}" data-f="name" value="${esc(p.name)}" placeholder="Name" autocomplete="off">
      ${state.people.length > 1 ? `<button class="x" data-act="remove" aria-label="Remove ${esc(p.name || "person")}">✕</button>` : ""}</div>
    <fieldset><legend>Genres <span class="small">· tap once to love, twice to rule out</span></legend>
      <div class="chips">${GENRES.map((g) => { const s = p.genres[g] || 0;
        return `<button class="chip" data-genre="${esc(g)}" data-s="${s}" aria-label="${esc(g)}: ${s === 1 ? "loved" : s === -1 ? "ruled out" : "neutral"}">${esc(g)}</button>`; }).join("")}</div></fieldset>
    <fieldset><legend>Decades they're in the mood for</legend>
      <div class="chips">${DECADES.map((d) => `<button class="chip" data-decade="${d}" aria-pressed="${p.decades.includes(d)}">${String(d).slice(2)}s</button>`).join("")}</div></fieldset>
    <div class="two">
      <div><label class="lab" for="${id("c")}">Critics ≥ <output>${p.minCritics}%</output></label>
        <input type="range" id="${id("c")}" data-f="minCritics" min="0" max="95" step="5" value="${p.minCritics}"></div>
      <div><label class="lab" for="${id("a")}">Audience ≥ <output>${p.minAudience}%</output></label>
        <input type="range" id="${id("a")}" data-f="minAudience" min="0" max="95" step="5" value="${p.minAudience}"></div>
    </div>
    <fieldset><legend>Bechdel test, prefer at least</legend>
      <div class="seg">${BECH.map((t, k) => `<button data-bech="${k}" aria-pressed="${p.bechdel === k}">${t}</button>`).join("")}</div></fieldset>
    <div class="two">
      <div><label class="lab" for="${id("r")}">Runtime <output>${p.maxRuntime >= RUN_ANY ? "any" : "≤ " + p.maxRuntime + " min"}</output></label>
        <input type="range" id="${id("r")}" data-f="maxRuntime" min="80" max="${RUN_ANY}" step="10" value="${p.maxRuntime}"></div>
      <div><label class="lab" for="${id("m")}">Rated, at most</label>
        <select id="${id("m")}" data-f="maxRating"><option value="any">Anything</option>${RATINGS.slice().reverse().map((r) => `<option ${p.maxRating === r ? "selected" : ""}>${r}</option>`).join("")}</select></div>
    </div>
    <fieldset><legend>Lean</legend>
      <div class="seg">${LEANS.map(([k, t]) => `<button data-lean="${k}" aria-pressed="${p.lean === k}">${t}</button>`).join("")}</div></fieldset>
  </div>`;
}

// Household streaming services: chips for every service in the catalog, biggest first.
function renderServices() {
  const host = $("svc");
  if (!movies.some((m) => m.stream)) { host.hidden = true; return; }
  const count = {};
  for (const m of movies) for (const s of m.stream || []) count[s] = (count[s] || 0) + 1;
  const main = SVC_MAIN.filter((s) => count[s]);
  const rest = Object.keys(count).filter((s) => !main.includes(s)).sort((a, b) => count[b] - count[a]);
  // Always show ticked services, even ones that would sit under "More services".
  const shown = [...main, ...rest.filter((s) => showAllServices || state.services.includes(s))];
  const asOf = info.streamingAsOf ? new Date(info.streamingAsOf + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "";
  host.hidden = false;
  host.innerHTML = `<div class="sechead2"><h3>Our streaming services</h3>
      ${state.services.length ? `<button class="linkbtn" id="svcclear">Clear</button>` : ""}</div>
    <p class="small">Tick what your household has: every pick will be on at least one. Leave all unticked to include every film. Counts films included with the subscription or free with ads${asOf ? `, US, as of ${esc(asOf)}` : ""}.</p>
    <div class="chips">${shown.map((s) => `<button class="chip" data-svc="${esc(s)}" aria-pressed="${state.services.includes(s)}">${esc(s)} <span class="c">${count[s]}</span></button>`).join("")}
      ${rest.length ? `<button class="chip more" id="svcmore">${showAllServices ? "Fewer services" : `More services (${rest.length})`}</button>` : ""}</div>`;
}

function renderPeople() {
  $("people").innerHTML = state.people.map(personHTML).join("") +
    (state.people.length < 6 ? `<button class="addp" id="addp">+ Add a person</button>` : "");
  renderSeen();
}

function renderSeen() {
  const list = state.seen.map((id) => movies.find((m) => m.id === id)).filter(Boolean);
  $("seen").innerHTML = list.length ? `<span>Seen, so skipped:</span>${list.map((m) => `<button data-unseen="${esc(m.id)}" aria-label="Put ${esc(m.title)} back">${esc(m.title)} ✕</button>`).join("")}` : "";
}

function changed(full) {
  if (state.isSample) { state.isSample = false; }
  save();
  if (full) renderPeople();
  renderPool();
  const { scored } = rank();
  // Never pick on our own: if the current pick no longer fits, go back to the ready state.
  if (!scored.find((x) => x.m.id === pick)) { pick = null; shownThisRound = []; }
  renderShow(false);
}

/* ---------------- events ---------------- */

$("show").addEventListener("click", (e) => {
  const t = e.target.closest("button");
  if (!t) return;
  if (t.id === "find" || t.id === "again") choose();
  else if (t.id === "seenit" && pick) { state.seen.push(pick); save(); renderSeen(); renderPool(); choose(); }
});

$("watching").addEventListener("click", (e) => {
  const t = e.target.closest("button");
  if (!t) return;
  if (t.id === "addp") { state.people.push(blank("Person " + (state.people.length + 1))); return changed(true); }
  if (t.dataset.unseen) { state.seen = state.seen.filter((x) => x !== t.dataset.unseen); return changed(true); }
  if (t.dataset.svc) {
    const s = t.dataset.svc;
    state.services = state.services.includes(s) ? state.services.filter((x) => x !== s) : [...state.services, s];
    renderServices();
    return changed(false);
  }
  if (t.id === "svcclear") { state.services = []; renderServices(); return changed(false); }
  if (t.id === "svcmore") { showAllServices = !showAllServices; return renderServices(); }
  const card = t.closest(".person");
  if (!card) return;
  const p = state.people[+card.dataset.i];
  if (t.dataset.act === "remove") { state.people.splice(+card.dataset.i, 1); return changed(true); }
  if (t.dataset.genre) {
    const g = t.dataset.genre, s = p.genres[g] || 0, n = s === 0 ? 1 : s === 1 ? -1 : 0;
    if (n) p.genres[g] = n; else delete p.genres[g];
    t.dataset.s = n;
    t.setAttribute("aria-label", `${g}: ${n === 1 ? "loved" : n === -1 ? "ruled out" : "neutral"}`);
  } else if (t.dataset.decade) {
    const d = +t.dataset.decade;
    p.decades = p.decades.includes(d) ? p.decades.filter((x) => x !== d) : [...p.decades, d];
    t.setAttribute("aria-pressed", p.decades.includes(d));
  } else if (t.dataset.bech) {
    p.bechdel = +t.dataset.bech;
    t.parentNode.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === t));
  } else if (t.dataset.lean) {
    p.lean = t.dataset.lean;
    t.parentNode.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === t));
  } else return;
  changed(false);
});

$("watching").addEventListener("input", (e) => {
  const t = e.target, card = t.closest(".person");
  if (!card || !t.dataset.f) return;
  const p = state.people[+card.dataset.i], f = t.dataset.f;
  if (f === "name") { p.name = t.value; save(); renderPool(); renderShow(false); return; }
  p[f] = t.type === "range" ? +t.value : t.value;
  const out = t.parentNode.querySelector("output");
  if (out) out.textContent = f === "maxRuntime" ? (p.maxRuntime >= RUN_ANY ? "any" : "≤ " + p.maxRuntime + " min") : p[f] + "%";
  changed(false);
});

/* ---------------- boot ---------------- */

async function start(data) {
  state = loadState(data);
  window.claude?.hot?.snapshot?.(() => state);
  try {
    movies = await window.ACTIVE_SOURCE.load((n) => { $("load").textContent = `Loading the catalog… ${Math.round(n / 1024)} KB`; });
    try { info = await (await fetch("catalog-info.json")).json(); } catch (e) { info = {}; }
    // Counts and dates in the data notes follow the monthly refresh.
    document.querySelectorAll("[data-info]").forEach((el) => {
      const v = info[el.dataset.info];
      if (typeof v === "number") el.textContent = el.dataset.info === "newestYear" ? v : v.toLocaleString("en-US");
      else if (typeof v === "string") el.textContent = new Date(v + "T12:00:00").toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" });
    });
  } catch (err) {
    $("load").textContent = "Couldn't load the movie list: " + err.message;
    return;
  }
  renderServices();
  renderPeople();
  renderPool();
  renderShow(false);
}

window.claude?.hot?.ready ? window.claude.hot.ready(start) : start(window.claude?.hot?.data ?? {});
}

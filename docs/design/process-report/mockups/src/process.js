/* Static mockup renderer for the process twin report (TF-007 T-289).
   Reads DATA (process-results.json) and, in the live mock, LIVE = {meta, run}.
   Plain JS on purpose: the build is React (see BUILD-PLAN.md). Function names
   match the component names in DESIGN.md section 5. */
const $ = (s, r = document) => r.querySelector(s);
const U = DATA.about.process.unit, US = DATA.about.process.units;
const MINUS = "−";
const usd = (n) => "$" + Math.round(Math.abs(n)).toLocaleString("en-US");
const sgnUsd = (n) => (Math.round(n) === 0 ? "$0" : (n < 0 ? MINUS : "+") + usd(n));
const n1 = (n) => (Math.round(n * 10) / 10).toLocaleString("en-US", { maximumFractionDigits: 1 });
const pct = (x) => Math.round(x * 100) + "%";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const plural = (n, w) => (Math.abs(n) === 1 ? w : w + "s");
const KIND = { staff: "Your staff", part_time: "Part-time", outsourced: "Outside firm", overseas: "Overseas team",
  agent: "AI agent", system: "Software", machine: "Machine", outside: "Not yours" };

const state = { custom: [], sel: null, show: "sel", order: "cost", sort: { key: "share_of_lead", dir: -1 },
  be: null, guessOnly: true, drawer: false, pending: {}, running: false, tables: {} };
if (typeof LIVE !== "undefined" && LIVE) {
  state.custom.push(LIVE.run.response.scenario); state.drawer = true;
  state.sel = LIVE.run.response.scenario.id; state.pending = { label: "order_agent" };
}
const all = () => DATA.scenarios.concat(state.custom);
const byId = (id) => all().find((s) => s.id === id);
const today = () => DATA.scenarios.find((s) => s.kind === "today");
const pick = () => (DATA.verdict.scenario ? byId(DATA.verdict.scenario) : null);
if (!state.sel) state.sel = (pick() || DATA.scenarios[1] || today()).id;
const sel = () => byId(state.sel);
const stepMeta = (id) => DATA.steps.find((s) => s.id === id);
const resLabel = (id) => (DATA.resources.find((r) => r.id === id) || { label: id }).label;
const beRows = () => DATA.break_even.concat(typeof LIVE !== "undefined" && LIVE ? LIVE.run.response.break_even : []);

/* ---- words ---- */
const costWords = (d) => (Math.round(d) === 0 ? "same cost" : usd(d) + (d < 0 ? " less" : " more"));
const dayWords = (d) => (Math.abs(d) < 0.5 ? "same speed" : n1(Math.abs(d)) + " " + plural(Math.round(Math.abs(d) * 10) / 10, "day") + (d < 0 ? " faster" : " slower"));
const escWords = (d) => (Math.abs(d) < 0.5 ? "same mistakes" : Math.round(Math.abs(d)) + (d > 0 ? " more" : " fewer") + " wrong in 100");
const take = (k) => (k ? `<div class="takeaway ${k.tone === "warn" ? "warn" : ""}"><b>${esc(k.lead)}</b> ${esc(k.body)}</div>` : "");
const pill = (text, tone) => `<span class="pill ${tone}">${text}</span>`;
const tone = (d, eps) => (Math.abs(d) < (eps || 0.5) ? "n" : d < 0 ? "g" : "l");
function tags(s) {
  return s.tags.filter((t) => t !== "fastest" && t !== "cheapest" || !s.tags.includes("pick"))
    .map((t) => `<span class="tag ${t}">${{ pick: "Pick", today: "Today", cheapest: "Cheapest", fastest: "Fastest", yours: "Yours" }[t]}</span>`).join("");
}
const mk = (s) => `<span class="mk ${s.kind === "today" ? "today" : s.tags.includes("pick") ? "pick" : s.kind === "custom" ? "yours" : !s.qualifies.ok ? "no" : ""}"></span>`;
const who = (w) => `<span class="who k-${w.kind}"><i></i>${esc(resLabel(w.resource))}${w.kind !== "staff" && w.kind !== "outside" && KIND[w.kind] !== resLabel(w.resource) ? "" : ""}</span>`;

/* ---- Page ---- */
function page() {
  const p = pick(), live = typeof LIVE !== "undefined" && LIVE;
  const tabs = [["decision", "Decision"], ["money", "Money"], ["options", "Time and cost"], ["steps", "Steps"], ["who", "Who does it"],
    ["errors", "Mistakes"], ["volume", "Getting busier"], ["details", "Guesses and method"]];
  return `<div class="shift">
  <div class="top"><div class="wrap">
    <div class="top-row"><span class="brand">twinflow<i>.</i></span>
      <span class="crumb"><b>Process twin</b> &middot; ${esc(DATA.about.client)} &middot; ${esc(DATA.about.title)} &middot; ${DATA.economics.jobs_per_month} ${US} a month</span>
      <span class="spacer"></span>${live ? '<span class="live-dot">Live</span>' : ""}
      <button class="btn" data-act="theme">Light / dark</button><button class="btn" onclick="print()">Print</button>
      ${live ? `<button class="btn primary" data-act="drawer">${state.drawer ? "Close builder" : "Try your own mix"}</button>` : ""}
    </div>
    <div class="bar-row"><nav class="tabs" aria-label="Sections">${tabs.map((t, i) => `<a href="#${t[0]}"${i === 0 ? ' aria-current="true"' : ""}>${t[1]}</a>`).join("")}</nav>
      <label class="picker"><span class="lbl">Compare today with</span>
        <select data-act="sel" aria-label="Compare today with">${all().filter((s) => s.kind !== "today").map((s) => `<option value="${s.id}"${s.id === state.sel ? " selected" : ""}>${esc(s.label)}${s.tags.includes("pick") ? " (pick)" : s.kind === "custom" ? " (yours)" : ""}</option>`).join("")}</select></label>
    </div>
  </div></div>
  ${hero(p)}
  <main><div class="wrap">
    ${cautions()}${money()}${options()}${steps()}${whoSection()}${errors()}${volume()}${details()}
    <footer>twinflow process twin &middot; ${esc(DATA.about.title)} &middot; static design mockup with example numbers (not engine output) &middot; made ${DATA.about.made_at}</footer>
  </div></main></div>${live && state.drawer ? builder() : ""}`;
}

/* ---- DecisionHero ---- */
function hero(p) {
  const t = today(), v = p.vs_today, s = p.summary, ts = t.summary;
  const dc = v.cost_per_job.mean, dd = v.lead_days_p50.mean, de = v.escaped_per_100.mean;
  const live = typeof LIVE !== "undefined" && LIVE, mine = state.custom[0];
  const fig = (val, small, k, ft, warn) => `<div class="fig"><div class="v${warn ? " warn" : ""}">${val}<small>${small}</small></div><div class="k">${k}</div><div class="ft">${ft}</div></div>`;
  return `<header class="hero" id="decision"><div class="wrap"><div class="hero-grid"><div>
    <div class="eyebrow">Recommendation &middot; ${esc(DATA.about.title)}</div>
    <h1>${esc(DATA.verdict.headline)}</h1>
    <p class="lede">Each ${U} costs <b>${costWords(dc)}</b> and is done <b>${dayWords(dd).replace("faster", "sooner")}</b> than today. It was cheaper in <b>${v.sure.wins} of ${v.sure.runs}</b> test runs on the same ${US}.</p>
    <div class="fig-row">
      ${fig(usd(dc), dc < 0 ? "less" : "more", "per " + U, `${usd(ts.cost_per_job.mean)} &rarr; ${usd(s.cost_per_job.mean)}`)}
      ${fig(n1(Math.abs(dd)), plural(Math.round(Math.abs(dd)), "day") + (dd < 0 ? " faster" : " slower"), "start to finish", `${n1(ts.lead_days.p50)} &rarr; ${n1(s.lead_days.p50)} working days`)}
      ${fig(Math.round(p.payback.months + 0.001), "months", "to pay back", `${usd(p.build_cost)} to set up`)}
      ${fig(Math.abs(de) < 0.5 ? "Same" : Math.round(Math.abs(de)), Math.abs(de) < 0.5 ? "" : de > 0 ? "more" : "fewer", `wrong ${US} reach the customer`, `${Math.round(ts.escaped_per_100.mean)} in 100, as today`, de > 0.5)}
    </div>
    <div class="sure"><div class="sure-head"><span class="badge">&#9679; ${v.sure.words}</span>
      <span class="t">The saving is likely between ${usd(v.cost_per_job.high)} and ${usd(v.cost_per_job.low)} per ${U}.</span></div>
      <div class="chart" data-chart="dots" style="margin-top:8px"></div>
      <div class="dots-cap">Each dot is one test run. All ${v.sure.runs} dots are left of zero, so the change was cheaper every time.</div></div>
    <p class="year">That is about <b style="color:#fff">${usd(v.margin_per_year)} a year</b> at ${DATA.economics.jobs_per_month} ${US} a month, and about ${usd(v.margin_per_year * DATA.economics.target_jobs_per_month / DATA.economics.jobs_per_month)} a year at the ${DATA.economics.target_jobs_per_month} you want.</p>
    ${live && mine ? `<div class="hero-note"><b>Your mix "${esc(mine.label)}" beats this pick.</b> It saves ${usd(-mine.vs_today.cost_per_job.mean + dc)} more per ${U} and still passes both checks. It is a quick run of ${mine.vs_today.sure.runs}. <a href="#options">See it next to the others</a></div>` : ""}
    <div class="hero-actions"><a class="btn primary" href="#money">See where the money goes</a><a class="btn" href="#options">Compare every option</a><a class="btn" href="#details">Check the guesses</a></div>
  </div>
  <aside class="side" aria-label="What you change"><h3>What you change</h3>
    <ol>${p.does.map((d) => `<li>${esc(d)}</li>`).join("")}</ol>
    <div class="side-row"><span class="k">Cost to set up</span><span class="v">${usd(p.build_cost)} <s>once</s></span></div>
    <div class="side-row"><span class="k">Cost to keep running</span><span class="v">${usd(p.run_cost_month)} <s>a month</s></span></div>
    <div class="side-row"><span class="k">Hands-on time per ${U}</span><span class="v"><s>${n1(ts.touch_hours_per_job)} &rarr;</s> ${n1(s.touch_hours_per_job)} h</span></div>
    <div class="side-row"><span class="k">Who does the work</span><span class="v" style="font:500 14px var(--ba-font-body)">Same people</span><span class="why">No step moves to a new person, firm or tool.</span></div>
    ${p.owner ? `<div class="side-row"><span class="k">Who owns it</span><span class="v" style="font:500 14px var(--ba-font-body)">${esc(p.owner)}, from week ${p.start_week}</span></div>` : ""}
  </aside></div></div></header>`;
}
function dots(el, w) {
  const v = pick().vs_today, g = v.sure.gaps, H = 54, padR = 60;
  const lo = Math.min(...g, v.cost_per_job.low) - 10, hi = Math.max(20, ...g);
  const x = (d) => 4 + ((d - lo) / (hi - lo)) * (w - padR - 4);
  const col = getComputedStyle(document.documentElement);
  let s = `<svg width="${w}" height="${H}" role="img" aria-label="${v.sure.wins} of ${v.sure.runs} test runs were cheaper than today.">`;
  s += `<rect x="${x(v.cost_per_job.low)}" y="8" width="${x(v.cost_per_job.high) - x(v.cost_per_job.low)}" height="22" fill="rgba(156,194,255,.18)" rx="2"/>`;
  s += `<line x1="${x(0)}" x2="${x(0)}" y1="2" y2="36" stroke="#8fa6c4"/><text x="${x(0)}" y="50" text-anchor="middle">$0, same as today</text>`;
  g.forEach((d, i) => { s += `<circle cx="${x(d)}" cy="${12 + ((i * 7) % 15)}" r="3.2" fill="#9cc2ff" fill-opacity=".85"><title>Run ${i + 1}: ${sgnUsd(d)} per ${U}</title></circle>`; });
  s += `<line x1="${x(v.cost_per_job.mean)}" x2="${x(v.cost_per_job.mean)}" y1="4" y2="34" stroke="#fff" stroke-width="2"/><text class="m" x="${x(v.cost_per_job.mean)}" y="50" text-anchor="middle" style="fill:#fff">average ${sgnUsd(v.cost_per_job.mean)}</text>`;
  s += `<text x="${x(lo) }" y="50">&larr; cheaper</text></svg>`;
  el.innerHTML = s; void col;
}

/* ---- CautionCards ---- */
function cautions() {
  return `<div class="watch">${DATA.cautions.map((c, i) => `<div class="card ${c.tone === "info" ? "info" : ""}"><div class="eyebrow">Before you decide &middot; ${i + 1}</div><h3>${esc(c.title)}</h3><p>${esc(c.body)}</p><a href="#${c.section}">See the detail</a></div>`).join("")}</div>`;
}

/* ---- Money: CostBars + BucketSplit ---- */
function secHead(id, eyebrow, q, hint, actions) {
  return `<div class="s-head"><div><div class="eyebrow">${eyebrow}</div><h2 id="${id}-q">${q}</h2>${hint ? `<p>${hint}</p>` : ""}</div>${actions || ""}</div>`;
}
const seg = (act, opts, val) => `<div class="seg" role="group">${opts.map((o) => `<button data-act="${act}" data-v="${o[0]}" aria-pressed="${o[0] === val}">${esc(o[1])}</button>`).join("")}</div>`;
function stack(cost, scale) {
  return DATA.buckets.filter((b) => cost[b.id] > 0.5).map((b) => `<span class="b-${b.id}" style="width:${(cost[b.id] / scale) * 100}%" title="${b.label}: ${usd(cost[b.id])}"></span>`).join("");
}
function money() {
  const t = today(), s = sel(), a = state.show === "sel" ? s : t, b = state.show === "sel" ? t : s;
  const rows = a.steps.map((r) => ({ r, o: b.steps.find((x) => x.step === r.step) })).filter((x) => x.r.cost_total > 0.5 || x.o.cost_total > 0.5);
  if (state.order === "cost") rows.sort((x, y) => Math.max(y.r.cost_total, y.o.cost_total) - Math.max(x.r.cost_total, x.o.cost_total));
  const max = Math.max(...rows.map((x) => Math.max(x.r.cost_total, x.o.cost_total))) * 1.04;
  const free = a.steps.length - rows.length;
  const top = today().steps.slice().sort((x, y) => y.cost_total - x.cost_total)[0];
  const ta = a.summary.cost_per_job.mean, tb = b.summary.cost_per_job.mean;
  const maxTot = Math.max(t.summary.cost_per_job.mean, s.summary.cost_per_job.mean);
  const splitBar = (x) => `<div class="split-bar" style="width:${(x.summary.cost_per_job.mean / maxTot) * 100}%">${DATA.buckets.filter((k) => x.cost_by_bucket[k.id] > 0.5).map((k) => `<span class="b-${k.id}" style="flex:${x.cost_by_bucket[k.id]}" title="${k.label}: ${usd(x.cost_by_bucket[k.id])}"></span>`).join("")}</div>`;
  return `<section id="money" aria-labelledby="money-q">${secHead("money", "Where the money goes", `What does one ${U} cost, step by step?`,
    `People time, fees and mistakes for one ${U} you win. It includes the work on quotes you lose.`,
    seg("show", [["today", "Today"], ["sel", s.label]], state.show))}
  <div class="grid-a"><div class="card">
    <div class="card-head"><div><h3>Which steps cost the most?</h3><p class="sub">Dollars per ${U}. The grey mark is ${state.show === "sel" ? "today" : esc(s.label)}.</p></div>
      ${seg("order", [["cost", "Biggest first"], ["flow", "In step order"]], state.order)}</div>
    <div class="legend">${DATA.buckets.map((k) => `<span title="${esc(k.words)}"><i class="b-${k.id}"></i>${k.label}</span>`).join("")}</div>
    ${rows.map(({ r, o }) => { const d = state.show === "sel" ? r.cost_total - o.cost_total : 0; return `<div class="cb-row"><div class="nm" title="${esc(stepMeta(r.step).name)}">${esc(stepMeta(r.step).label)}<small>${esc(resLabel(r.who.resource))}</small></div>
      <div class="track"><div class="stackbar" style="width:100%">${stack(r.cost, max)}</div><i class="tick" style="left:${(o.cost_total / max) * 100}%" title="${usd(o.cost_total)}"></i></div>
      <div class="val">${usd(r.cost_total)}</div><div class="dl">${Math.abs(d) >= 1 ? pill(sgnUsd(d), tone(d)) : ""}</div></div>`; }).join("")}
    <div class="cb-fold">${free} steps cost you nothing. The customer, the maker or the carrier does them. They still take time: see <a href="#steps">Steps</a>.</div>
    ${take(a.takeaways.money)}
  </div>
  <div><div class="card"><h3>What kind of cost is it?</h3><p class="sub">One ${U}, split by kind of cost.</p>
    <div class="split-lab"><span>Today</span><b class="num">${usd(t.summary.cost_per_job.mean)}</b></div>${splitBar(t)}
    <div class="split-lab"><span>${esc(s.label)}</span><b class="num">${usd(s.summary.cost_per_job.mean)}</b></div>${splitBar(s)}
    <div style="margin-top:16px"><div class="bk-row head"><span>Kind of cost</span><span class="val" style="font:inherit;color:inherit">Today</span><span class="val" style="font:inherit;color:inherit">New</span><span></span></div>
    ${DATA.buckets.filter((k) => t.cost_by_bucket[k.id] > 0.5 || s.cost_by_bucket[k.id] > 0.5).map((k) => { const d = s.cost_by_bucket[k.id] - t.cost_by_bucket[k.id]; return `<div class="bk-row"><span title="${esc(k.words)}"><i class="sw b-${k.id}"></i>${k.label}</span><span class="val t">${usd(t.cost_by_bucket[k.id])}</span><span class="val">${usd(s.cost_by_bucket[k.id])}</span><span class="dl">${Math.abs(d) >= 1 ? pill(sgnUsd(d), tone(d)) : pill("same", "n")}</span></div>`; }).join("")}
    <div class="bk-row" style="font-weight:600"><span style="color:var(--ba-headline)">One ${U}</span><span class="val t">${usd(t.summary.cost_per_job.mean)}</span><span class="val">${usd(s.summary.cost_per_job.mean)}</span><span class="dl">${pill(sgnUsd(s.summary.cost_per_job.mean - t.summary.cost_per_job.mean), tone(s.summary.cost_per_job.mean - t.summary.cost_per_job.mean))}</span></div></div>
    <p class="note">You keep ${usd(DATA.economics.contribution_per_job)} from each ${usd(DATA.economics.job_value)} ${U} after materials. After these costs: ${usd(t.summary.margin_per_job)} today, ${usd(s.summary.margin_per_job)} with this change.</p>
  </div></div></div></section>`; void ta; void tb;
}

/* ---- Options: TradeoffChart + OptionList ---- */
function options() {
  const t = today();
  const list = all().filter((s) => s.kind !== "today").sort((a, b) => b.summary.margin_per_month - a.summary.margin_per_month);
  const np = (id) => (DATA.verdict.not_picked.find((x) => x.scenario === id) || {}).reason;
  return `<section id="options" aria-labelledby="options-q">${secHead("options", "Time and cost", "Which option is cheaper, and which is faster?",
    `Every option faced the same ${US}. Down is cheaper. Left is faster. Click one to compare it with today everywhere on this page.`)}
  <div class="grid-b"><div class="card"><h3>Where does each option land?</h3><p class="sub">Cost per ${U} and working days from start to finish. The thin line reaches a slow ${U}: 9 in 10 finish sooner.</p>
    <div class="chart" data-chart="scatter"></div>
    <div class="legend" style="margin-top:10px"><span><span class="mk today" style="margin-right:6px;vertical-align:-2px"></span>Today</span><span><span class="mk pick" style="margin-right:6px;vertical-align:-2px"></span>Pick</span><span><span class="mk" style="margin-right:6px;vertical-align:-2px"></span>Passes both checks</span><span><span class="mk no" style="margin-right:6px;vertical-align:-2px"></span>Fails a check</span>${state.custom.length ? '<span><span class="mk yours" style="margin-right:6px;vertical-align:-2px"></span>Yours</span>' : ""}</div>
    ${take(DATA.takeaways.options)}
  </div>
  <div class="card"><h3>How does each option compare to today?</h3><p class="sub">Best money first. ${t.label}: ${usd(t.summary.cost_per_job.mean)} per ${U}, ${n1(t.summary.lead_days.p50)} days, ${Math.round(t.summary.escaped_per_100.mean)} wrong in 100.</p>
    <div role="list">${list.map((s) => { const v = s.vs_today, ok = s.qualifies.ok; return `<div class="opt" role="listitem" tabindex="0" data-act="pickrow" data-v="${s.id}" aria-pressed="${s.id === state.sel}">
      ${mk(s)}<div class="nm">${esc(s.label)}${tags(s)}</div>
      <div class="pills">${pill(costWords(v.cost_per_job.mean), tone(v.cost_per_job.mean))}${pill(dayWords(v.lead_days_p50.mean), tone(v.lead_days_p50.mean))}${pill(escWords(v.escaped_per_100.mean), tone(v.escaped_per_100.mean))}${s.payback.months ? pill("pays back in " + n1(s.payback.months) + " mo", "n") : ""}</div>
      <div class="why ${ok ? "" : "no"}">${s.tags.includes("pick") ? esc(DATA.verdict.why) : s.kind === "custom" ? `Your quick run of ${v.sure.runs}. ${ok ? "Passes both checks." : esc(s.qualifies.reasons[0])}` : "Not picked. " + esc(np(s.id) || "")}</div></div>`; }).join("")}</div>
    <p class="note"><b>How we pick.</b> ${esc(DATA.verdict.rule)}</p>
  </div></div></section>`;
}
function scatter(el, w) {
  const S = all(), H = 340, m = { l: 54, r: 178, t: 26, b: 40 };
  const xs = S.flatMap((s) => [s.summary.lead_days.p50, s.summary.lead_days.p90]), ys = S.map((s) => s.summary.cost_per_job.mean);
  const x0 = Math.floor(Math.min(...xs) / 5) * 5 - 2, x1 = Math.ceil(Math.max(...xs) / 5) * 5, y0 = Math.floor(Math.min(...ys) / 100) * 100, y1 = Math.ceil(Math.max(...ys) / 100) * 100 + 40;
  const X = (v) => m.l + ((v - x0) / (x1 - x0)) * (w - m.l - m.r), Y = (v) => H - m.b - ((v - y0) / (y1 - y0)) * (H - m.t - m.b);
  const t = today(), tx = X(t.summary.lead_days.p50), ty = Y(t.summary.cost_per_job.mean);
  const css = (v) => `var(${v})`;
  let s = `<svg width="${w}" height="${H}" role="img" aria-label="Cost per ${U} against days from start to finish for ${S.length} options. The pick is cheaper and faster than today.">`;
  s += `<rect x="${m.l}" y="${ty}" width="${tx - m.l}" height="${H - m.b - ty}" fill="${css("--ba-tint")}"/>`;
  for (let v = y0; v <= y1; v += 100) s += `<line x1="${m.l}" x2="${w - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="${css("--tf-grid")}"/><text class="m" x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">$${v}</text>`;
  for (let v = Math.ceil(x0 / 5) * 5; v <= x1; v += 5) s += `<text class="m" x="${X(v)}" y="${H - m.b + 16}" text-anchor="middle">${v}</text>`;
  s += `<line x1="${tx}" x2="${tx}" y1="${m.t}" y2="${H - m.b}" stroke="${css("--tf-axis")}" stroke-dasharray="3 3"/><line x1="${m.l}" x2="${w - m.r}" y1="${ty}" y2="${ty}" stroke="${css("--tf-axis")}" stroke-dasharray="3 3"/>`;
  s += `<text x="${m.l + 6}" y="${ty + 16}" class="strong" style="fill:${css("--tf-gain")}">Cheaper and faster</text><text x="${w - m.r - 6}" y="${m.t + 10}" text-anchor="end">Costs more and slower</text>`;
  s += `<text x="${(m.l + w - m.r) / 2}" y="${H - 4}" text-anchor="middle">Working days, start to finish &rarr; slower</text><text x="12" y="${m.t - 8}">Cost per ${U}</text>`;
  const lab = S.map((o) => ({ o, y: Y(o.summary.cost_per_job.mean) })).sort((a, b) => a.y - b.y);
  for (let i = 1; i < lab.length; i++) lab[i].y = Math.max(lab[i].y, lab[i - 1].y + 32);
  for (let i = lab.length - 1, lim = H - m.b - 8; i >= 0; i--) { lab[i].y = Math.min(lab[i].y, lim); lim = lab[i].y - 32; }
  S.forEach((o) => {
    const cx = X(o.summary.lead_days.p50), cy = Y(o.summary.cost_per_job.mean), isSel = o.id === state.sel, isPick = o.tags.includes("pick");
    const c = o.kind === "today" ? css("--tf-today") : isPick ? css("--tf-pick") : o.kind === "custom" ? css("--tf-yours") : !o.qualifies.ok ? css("--tf-loss") : css("--ba-headline");
    const px = X(o.summary.lead_days.p90), lx = w - m.r + 14, ly = lab.find((l) => l.o === o).y;
    s += `<g data-act="pickrow" data-v="${o.id}" style="cursor:pointer" tabindex="0" role="button" aria-label="${esc(o.label)}: ${usd(o.summary.cost_per_job.mean)} per ${U}, ${n1(o.summary.lead_days.p50)} days">`;
    s += `<line x1="${cx}" x2="${px}" y1="${cy}" y2="${cy}" stroke="${c}" stroke-opacity=".5" stroke-width="1.5"/><line x1="${px}" x2="${px}" y1="${cy - 4}" y2="${cy + 4}" stroke="${c}" stroke-opacity=".5" stroke-width="1.5"/>`;
    s += `<path d="M${px + 3} ${cy} L${lx - 12} ${cy} L${lx - 4} ${ly - 2}" fill="none" stroke="${css("--tf-axis")}" stroke-width="1" stroke-dasharray="1 3"/>`;
    if (isSel) s += `<circle cx="${cx}" cy="${cy}" r="12" fill="none" stroke="${css("--ba-accent")}" stroke-opacity=".5"/>`;
    if (o.kind === "today") s += `<circle cx="${cx}" cy="${cy}" r="6" fill="${css("--ba-surface")}" stroke="${c}" stroke-width="3"/>`;
    else if (o.kind === "custom") s += `<rect x="${cx - 6}" y="${cy - 6}" width="12" height="12" rx="2" fill="${css("--ba-surface")}" stroke="${c}" stroke-width="3"/>`;
    else if (!o.qualifies.ok) s += `<circle cx="${cx}" cy="${cy}" r="6.5" fill="${css("--ba-surface")}" stroke="${c}" stroke-width="2" stroke-dasharray="3 2"/>`;
    else s += `<circle cx="${cx}" cy="${cy}" r="7" fill="${c}" stroke="${css("--ba-surface")}" stroke-width="2"/>`;
    s += `<text x="${lx}" y="${ly - 3}" class="${isPick || isSel ? "strong" : ""}">${esc(o.label.length > 25 ? o.label.slice(0, 24) + "\u2026" : o.label)}</text><text class="m" x="${lx}" y="${ly + 10}">${usd(o.summary.cost_per_job.mean)} &middot; ${n1(o.summary.lead_days.p50)} d</text></g>`;
  });
  el.innerHTML = s + "</svg>";
}

/* ---- StepTable ---- */
const COLS = [["cost_total", `Cost per ${U}`], ["touch_hours", "Hands-on hours"], ["queue_days", "Days in line"], ["wait_days", "Days waiting on others"],
  ["share_of_lead", "Share of all the time"], ["on_longest_chain", "On the longest chain"], ["escaped_per_100", `Mistakes per 100 ${US}`]];
function steps() {
  const t = today(), s = sel(), a = state.show === "sel" ? s : t;
  let rows = a.steps.map((r) => ({ r, o: t.steps.find((x) => x.step === r.step), m: stepMeta(r.step) }));
  const k = state.sort.key;
  if (k !== "flow") rows.sort((x, y) => (x.r[k] - y.r[k]) * state.sort.dir);
  const d = (v, o, f, eps) => (state.show === "sel" && Math.abs(v - o) >= eps ? `<span class="d ${v - o > 0 ? "l" : ""}">${v - o > 0 ? "+" : MINUS}${f(Math.abs(v - o))}</span>` : "");
  const big = rows.slice().sort((x, y) => y.r.share_of_lead - x.r.share_of_lead).slice(0, 3);
  const row = ({ r, o, m }) => `<tr class="${m.external ? "ext" : ""}"><td title="${esc(m.name)}">${esc(m.label)}</td><td class="l">${who(r.who)}</td>
    <td class="${r.cost_total < 0.5 ? "zero" : ""}"><span class="num">${usd(r.cost_total)}</span>${d(r.cost_total, o.cost_total, usd, 1)}</td>
    <td class="${r.touch_hours < 0.05 ? "zero" : ""}"><span class="num">${n1(r.touch_hours)}</span>${d(r.touch_hours, o.touch_hours, n1, 0.1)}</td>
    <td class="${r.queue_days < 0.05 ? "zero" : ""}"><span class="num">${n1(r.queue_days)}</span>${d(r.queue_days, o.queue_days, n1, 0.1)}</td>
    <td class="${r.wait_days < 0.05 ? "zero" : ""}"><span class="num">${n1(r.wait_days)}</span>${d(r.wait_days, o.wait_days, n1, 0.1)}</td>
    <td><span class="sharebar"><i class="${r.share_of_lead >= 0.1 ? "big" : ""}" style="width:${Math.min(100, r.share_of_lead * 400)}%"></i></span><span class="num">${pct(r.share_of_lead)}</span></td>
    <td class="l">${r.on_longest_chain >= 0.99 ? "Always" : r.on_longest_chain <= 0.01 ? "Never" : "About " + Math.round(r.on_longest_chain * 10) + " in 10"}</td>
    <td class="${r.mistakes_per_100 < 0.05 ? "zero" : ""}"><span class="num">${r.mistakes_per_100 < 0.05 ? "none" : n1(r.mistakes_per_100) + " made, " + n1(r.escaped_per_100) + " through"}</span>${d(r.escaped_per_100, o.escaped_per_100, n1, 0.1)}</td></tr>`;
  const sum = (key) => a.steps.reduce((x, r) => x + r[key], 0);
  return `<section id="steps" aria-labelledby="steps-q">${secHead("steps", "Step by step", "Which steps take the most time and money?",
    "Click a column to sort. Small numbers under a value show the change from today.", seg("show", [["today", "Today"], ["sel", s.label]], state.show))}
  <div class="card"><div class="tbl-wrap"><table><thead><tr>
    <th scope="col" ${k === "flow" ? 'aria-sort="ascending"' : ""}><button data-act="sort" data-v="flow">Step${k === "flow" ? " &darr;" : ""}</button></th><th scope="col" class="l">Who</th>
    ${COLS.map((c) => `<th scope="col" ${k === c[0] ? `aria-sort="${state.sort.dir < 0 ? "descending" : "ascending"}"` : ""}><button data-act="sort" data-v="${c[0]}">${c[1]}${k === c[0] ? (state.sort.dir < 0 ? " &darr;" : " &uarr;") : ""}</button></th>`).join("")}
    </tr></thead><tbody>${k === "flow" ? DATA.phases.map((p) => `<tr class="phase"><td colspan="9">${esc(p.name)}</td></tr>` + rows.filter((x) => x.m.phase === p.id).map(row).join("")).join("") : rows.map(row).join("")}</tbody>
    <tfoot><tr><td>One ${U}</td><td></td><td class="num">${usd(a.summary.cost_per_job.mean)}</td><td class="num">${n1(sum("touch_hours"))}</td><td class="num">${n1(sum("queue_days"))}</td><td class="num">${n1(a.summary.lead_days.mean - sum("queue_days"))}</td><td class="num">${n1(a.summary.lead_days.mean)} days</td><td></td><td class="num">${n1(sum("mistakes_per_100"))} made, ${n1(a.summary.escaped_per_100.mean)} through</td></tr></tfoot></table></div>
    ${take(a.takeaways.steps)}
    <p class="note">Days in line: the work is ready, but the person is busy. Days waiting on others: a customer, a vendor or shipping. The longest chain is the string of steps that sets the finish date.</p>
  </div></section>`;
}

/* ---- Who: WhoMatrix + LoadBars ---- */
function whoSection() {
  const t = today(), s = sel(), S = all();
  const rows = DATA.steps.filter((m) => !m.external);
  const cell = (sc, m) => { const r = sc.steps.find((x) => x.step === m.id), o = t.steps.find((x) => x.step === m.id); const same = sc !== t && r.who.resource === o.who.resource;
    return `<td class="${sc.id === state.sel ? "sel " : ""}${same ? "same" : sc !== t ? "chg" : ""}">${same ? "same" : who(r.who)}</td>`; };
  const moved = s.steps.filter((r) => r.who.resource !== t.steps.find((x) => x.step === r.step).who.resource).length;
  const loads = s.resources.map((r) => { const o = t.resources.find((x) => x.id === r.id); const full = r.busy != null && r.busy >= 0.9;
    return `<div class="load"><div class="nm">${esc(r.label)}<small>${KIND[r.kind]}${r.people ? " &middot; " + r.people + (r.people === 1 ? " person" : " people") : ""}</small></div>
      ${r.busy != null ? `<div class="bars"><div class="bar" title="Today ${pct(o.busy)}"><i style="width:${Math.min(100, o.busy * 100)}%"></i></div><div class="bar sel ${full ? "full" : ""}" title="${esc(s.label)} ${pct(r.busy)}"><i style="width:${Math.min(100, r.busy * 100)}%"></i></div></div>
      <div class="v"><s>${pct(o.busy)} &rarr;</s> ${pct(r.busy)}</div><div class="w">${n1(r.hours_per_month)} of their ${n1(r.hours_free_per_month)} hours a month for this work${o && Math.abs(o.hours_per_month - r.hours_per_month) >= 0.1 ? `, ${o.hours_per_month > r.hours_per_month ? "down" : "up"} from ${n1(o.hours_per_month)}` : ""}. ${usd(r.cost_per_month)} a month.${full ? " <b>Full.</b> Work will wait in line." : ""}</div>`
      : `<div class="w" style="grid-column:2">${n1(r.hours_per_month)} hours of work a month. No limit set.</div><div class="v">${usd(r.cost_per_month)}/mo</div>`}</div>`; }).join("");
  return `<section id="who" aria-labelledby="who-q">${secHead("who", "Who does the work", "Who does each step in each option?",
    `One row per step your business does. "same" means the same as today. The ${DATA.steps.length - rows.length} steps done by the customer, the maker and the carrier are left out.`)}
  <div><div class="card"><div class="tbl-wrap"><table class="matrix"><thead><tr><th scope="col">Step</th>${S.map((sc) => `<th scope="col" class="col ${sc.id === state.sel ? "sel" : ""}">${esc(sc.label)}${tags(sc)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((m) => `<tr><td title="${esc(m.name)}">${esc(m.label)}</td>${S.map((sc) => cell(sc, m)).join("")}</tr>`).join("")}</tbody></table></div>
    <div class="legend" style="margin-top:14px">${["staff", "part_time", "outsourced", "overseas", "agent", "system", "machine"].map((k) => `<span class="who k-${k}"><i></i>${KIND[k]}</span>`).join("")}</div></div>
  <div class="card stack"><h3>How busy is each role?</h3><p class="sub">Share of the time they have for this work. Grey is today. Blue is ${esc(s.label)}. The line marks 90%, where work starts to pile up.</p>
    <div class="loads">${loads}</div>
    ${take(s.takeaways.who)}
  </div></div></section>`;
}

/* ---- Mistakes: BreakEvenBars + EscapeList ---- */
function errors() {
  const t = today(), ids = [...new Set(beRows().map((b) => b.scenario))];
  if (!state.be || !ids.includes(state.be)) state.be = ids.includes(state.sel) ? state.sel : ids[0];
  const s = byId(state.be), rows = beRows().filter((b) => b.scenario === state.be).slice().sort((a, b) => (a.break_even == null ? -1 : a.break_even) - (b.break_even == null ? -1 : b.break_even));
  const selHas = ids.includes(state.sel), top = 0.6;
  const escRows = s.steps.filter((r) => r.escaped_per_100 > 0.05).sort((a, b) => b.escaped_per_100 - a.escaped_per_100);
  const maxE = Math.max(...escRows.map((r) => r.escaped_per_100));
  const de = s.vs_today.escaped_per_100.mean, tight = rows.find((r) => r.break_even != null);
  return `<section id="errors" aria-labelledby="errors-q">${secHead("errors", "Mistakes", "How many mistakes can a new helper make before it stops paying?",
    "A helper is an AI agent, an outside firm or an overseas team. We raised its mistake rate until the step cost the same as today.",
    seg("be", ids.map((id) => [id, byId(id).label]), state.be))}
  ${selHas ? "" : `<p class="note" style="margin:-6px 0 12px">${esc(sel().label)} keeps your own people on every step, so there is nothing to test for it. Showing ${esc(s.label)}.</p>`}
  <div class="grid-a"><div class="card"><h3>How much room does each step have?</h3><p class="sub">Blue: the step still costs less than today. Orange: it costs more. The dark mark is the mistake rate now.</p>
    <div class="be-axis"><span></span><div><span>0%</span><span>20%</span><span>40%</span><span>60% wrong</span></div></div>
    ${rows.map((b) => { const be = b.status === "always_pays" ? top : b.status === "never_pays" ? 0 : b.break_even; return `<div class="be-row"><div class="nm">${esc(stepMeta(b.step).label)}<br>${who({ resource: b.resource, kind: b.kind })}</div>
      <div class="be-track" role="img" aria-label="${esc(b.words)}">${be > 0 ? `<i class="ok" style="width:${(be / top) * 100}%"></i>` : ""}<i class="now" style="left:${(b.error_rate_now / top) * 100}%"></i>
        <span class="lab" style="left:${(b.error_rate_now / top) * 100}%">now ${n1(b.error_rate_now * 100)}%</span>${b.break_even != null ? `<span class="lab" style="left:${(be / top) * 100}%">${Math.round(be * 100)}%</span>` : ""}</div>
      <div class="words"><b>${esc(b.words.split(". ")[0])}.</b> ${b.saves_per_job_now >= 0 ? `Saves ${usd(b.saves_per_job_now)} per ${U} now.` : `Costs ${usd(b.saves_per_job_now)} more per ${U} now.`}</div></div>`; }).join("")}
    ${take(s.takeaways.errors_room)}
  </div>
  <div class="card"><h3>How many wrong ${US} reach the customer?</h3><p class="sub">Out of 100 ${US}, with ${esc(s.label)}.</p>
    <div class="big-pair"><s>${Math.round(t.summary.escaped_per_100.mean)} &rarr;</s><span class="a">${Math.round(s.summary.escaped_per_100.mean)}</span><span>in 100 ${US}</span>${pill(escWords(de), tone(de))}</div>
    ${escRows.map((r) => `<div class="esc-row"><span>${esc(stepMeta(r.step).label)}</span><div class="track"><i style="width:${(r.escaped_per_100 / maxE) * 100}%"></i></div><span class="val">${n1(r.escaped_per_100)}</span></div>`).join("")}
    ${take(s.takeaways.errors_through)}
    <p class="note">Most wrong ${US} today come from blankets that ship straight to the customer with no check.</p>
  </div></div></section>`;
}

/* ---- Volume: VolumeChart + BusyStrip ---- */
const sweep = (id) => DATA.volume_sweep.scenarios.find((x) => x.scenario === id);
function volume() {
  const s = sel(), sw = sweep(s.id) || sweep(pick().id), shown = byId(sw.scenario), tw = sweep("today");
  const head = DATA.volume_sweep.xs.map((x, i) => { const j = sw.points[i].jobs_per_month; return `<div class="c"><b class="num">${n1(j)}</b>${x === 1 ? "today" : j === DATA.economics.target_jobs_per_month ? "your goal" : "&nbsp;"}</div>`; }).join("");
  const staff = shown.resources.filter((r) => r.busy != null);
  const brk = (w) => w.breaks.filter((b) => b.at_x).sort((a, b) => a.at_x - b.at_x)[0];
  const b1 = brk(tw), b2 = brk(sw);
  return `<section id="volume" aria-labelledby="volume-q">${secHead("volume", "Getting busier", "What happens when you get busier?",
    `We ran each option from half of today's ${US} to three times as many. You do ${DATA.economics.jobs_per_month} a month now and want ${DATA.economics.target_jobs_per_month}.`)}
  ${sweep(s.id) ? "" : `<p class="note" style="margin:-6px 0 12px">Your mix was a quick run. It has not been tested at other volumes yet. Showing ${esc(shown.label)}. <a href="#volume">Test my mix at every volume</a></p>`}
  <div class="grid2"><div class="card"><h3>Does one ${U} cost more or less?</h3><p class="sub">Cost per ${U}, by ${US} a month.</p><div class="chart" data-chart="vol" data-k="cost_per_job"></div></div>
    <div class="card"><h3>Does it get slower?</h3><p class="sub">Working days from start to finish, for a normal ${U}.</p><div class="chart" data-chart="vol" data-k="lead_days_p50"></div></div></div>
  <div class="card stack"><h3>Who runs out of time first?</h3><p class="sub">How full each role is at each volume, with ${esc(shown.label)}. At 90% and up, work piles up.</p>
    <div class="busy head"><span class="nm" style="font-weight:400;color:var(--ba-meta);font-size:12.5px">${US[0].toUpperCase() + US.slice(1)} a month</span>${head}</div>
    ${staff.map((r) => `<div class="busy"><span class="nm">${esc(r.label)}</span>${sw.points.map((p) => { const b = p.busy[r.id]; return `<div class="c ${b >= 0.9 ? "full" : b >= 0.6 ? "b3" : b >= 0.3 ? "b2" : ""}">${b >= 0.9 ? "Full" : pct(b)}</div>`; }).join("")}</div>`).join("")}
    ${take(shown.takeaways.volume)}
  </div></section>`;
}
function vol(el, w) {
  const k = el.dataset.k, s = sel(), sw = sweep(s.id) || sweep(pick().id), tw = sweep("today"), H = 230, m = { l: 48, r: 118, t: 14, b: 34 };
  const vals = tw.points.concat(sw.points).map((p) => p[k]);
  const money = k === "cost_per_job", step = money ? 100 : 20;
  const y0 = Math.floor(Math.min(...vals) / step) * step - (money ? 100 : 0), y1 = Math.ceil(Math.max(...vals) / step) * step;
  const xs = tw.points.map((p) => p.jobs_per_month), X = (v) => m.l + ((v - xs[0]) / (xs[5] - xs[0])) * (w - m.l - m.r), Y = (v) => H - m.b - ((v - y0) / (y1 - y0)) * (H - m.t - m.b);
  const css = (v) => `var(${v})`, f = money ? (v) => "$" + v : (v) => v + " d";
  let o = `<svg width="${w}" height="${H}" role="img" aria-label="${money ? "Cost per " + U : "Days from start to finish"} from ${xs[0]} to ${xs[5]} ${US} a month, today and ${esc(byId(sw.scenario).label)}.">`;
  for (let v = y0; v <= y1; v += step) o += `<line x1="${m.l}" x2="${w - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="${css("--tf-grid")}"/><text class="m" x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${f(v)}</text>`;
  [[DATA.economics.jobs_per_month, "today"], [DATA.economics.target_jobs_per_month, "your goal"]].forEach(([v, l]) => { o += `<line x1="${X(v)}" x2="${X(v)}" y1="${m.t}" y2="${H - m.b}" stroke="${css("--tf-axis")}" stroke-dasharray="3 3"/><text x="${X(v) + 4}" y="${m.t + 8}">${l}</text>`; });
  xs.forEach((v) => { o += `<text class="m" x="${X(v)}" y="${H - m.b + 16}" text-anchor="middle">${n1(v)}</text>`; });
  o += `<text x="${(m.l + w - m.r) / 2}" y="${H - 2}" text-anchor="middle">${US} a month</text>`;
  const line = (pts, c, label, strong, dy) => { const d = pts.map((p, i) => (i ? "L" : "M") + X(p.jobs_per_month) + " " + Y(p[k])).join(" "); const last = pts[5];
    return `<path d="${d}" fill="none" stroke="${c}" stroke-width="${strong ? 2.5 : 2}"/>` + pts.map((p) => `<circle cx="${X(p.jobs_per_month)}" cy="${Y(p[k])}" r="3" fill="${css("--ba-surface")}" stroke="${c}" stroke-width="2"><title>${n1(p.jobs_per_month)} a month: ${money ? usd(p[k]) : n1(p[k]) + " days"}</title></circle>`).join("")
      + `<text x="${X(last.jobs_per_month) + 8}" y="${Y(last[k]) + dy}" class="${strong ? "strong" : ""}">${esc(label.length > 17 ? label.slice(0, 16) + "…" : label)}</text><text class="m" x="${X(last.jobs_per_month) + 8}" y="${Y(last[k]) + dy + 13}">${money ? usd(last[k]) : n1(last[k]) + " d"}</text>`; };
  const close = Math.abs(Y(tw.points[5][k]) - Y(sw.points[5][k])) < 28, up = tw.points[5][k] >= sw.points[5][k];
  o += line(tw.points, css("--tf-today"), "Today", false, close ? (up ? -14 : 16) : 0) + line(sw.points, css("--tf-pick"), byId(sw.scenario).label, true, close ? (up ? 16 : -14) : 0);
  el.innerHTML = o + "</svg>";
}

/* ---- Details: AssumptionTable + RunFacts + MethodNote ---- */
function details() {
  const A = DATA.assumptions, rows = A.rows.filter((r) => !state.guessOnly || r.assumed), groups = [...new Set(rows.map((r) => r.group))];
  const src = { canvas: "From the process map", default: "twinflow default", "twin.yaml": "Set in your twin file" };
  const ab = DATA.about;
  return `<section id="details" aria-labelledby="details-q">${secHead("details", "Guesses and method", "Which numbers are guesses?",
    "A guess is a number nobody has measured yet. Replace the ones that matter and run again.", seg("guess", [["1", "Guesses only"], ["0", "Every number"]], state.guessOnly ? "1" : "0"))}
  <div class="card"><div class="guess-meter"><b class="num" style="color:var(--ba-headline);font-size:20px">${A.assumed} of ${A.total}</b><span>numbers are guesses</span><div class="m"><i style="width:${(A.assumed / A.total) * 100}%"></i></div></div>
    ${groups.map((g) => `<details class="as-d"${g === "Step times" ? "" : " open"}><summary class="as-group">${g} <span>${rows.filter((r) => r.group === g).length}</span></summary>` + rows.filter((r) => r.group === g).map((r) => `<div class="as-row"><span class="nm">${esc(r.name)}</span><span>${esc(r.value)}${r.note ? `<br><span class="src">${esc(r.note)}</span>` : ""}</span><span class="src">${src[r.source]}</span><span>${r.assumed ? '<span class="tag guess" style="margin:0">Guess</span>' : '<span class="tag" style="margin:0">Known</span>'}</span></div>`).join("")).join("")}
    ${take(DATA.takeaways.assumptions)}</div>
  <div class="s-head" style="margin-top:28px"><div><div class="eyebrow">Method</div><h2 style="font-size:20px">How did we get these numbers?</h2></div><a class="btn" href="#details">Download the numbers (JSON)</a></div>
  <div class="grid-b"><div class="card"><ul class="method">${ab.method.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
    <div class="facts"><div class="fact"><div class="k">Test runs</div><div class="v">${ab.runs}</div></div><div class="fact"><div class="k">Days in each run</div><div class="v">${ab.horizon_days}</div></div>
      <div class="fact"><div class="k">${US[0].toUpperCase() + US.slice(1)} counted</div><div class="v">${ab.jobs_counted}</div></div><div class="fact"><div class="k">Process map dated</div><div class="v" style="font-size:14px">${ab.canvas_date}</div></div></div></div>
  </section>`;
}

/* ---- ScenarioBuilder (live mode) ---- */
function builder() {
  const M = LIVE.meta, base = byId("L1"), mine = state.custom[0], v = mine.vs_today;
  const npend = Object.keys(state.pending).length;
  const assign = (id) => state.pending[id] || mine.steps.find((r) => r.step === id).who.resource;
  const row = (st) => { const m = stepMeta(st.id), t = today().steps.find((r) => r.step === st.id).who.resource, cur = assign(st.id);
    if (st.locked) return `<div class="sb-row locked"><div class="nm">${esc(m.label)}</div><div class="lock" title="${esc(st.locked)}">&#128274; ${esc(resLabel(t))}</div></div>`;
    return `<div class="sb-row ${state.pending[st.id] ? "pending" : cur !== t ? "changed" : ""}"><div class="nm">${esc(m.label)}<small>${state.pending[st.id] ? "Changed, not run yet" : cur !== t ? "Was: " + esc(resLabel(t)) : m.work === "hands" ? "Hands-on work. No AI agent." : "&nbsp;"}</small></div>
      <select aria-label="Who does: ${esc(m.label)}" data-act="assign" data-v="${st.id}">${st.can_use.map((r) => `<option value="${r}"${r === cur ? " selected" : ""}>${esc(resLabel(r))}${r === t ? " (today)" : ""}</option>`).join("")}</select></div>`; };
  return `<aside class="drawer" aria-label="Try your own mix"><header><div class="r"><h2>Try your own mix</h2><button class="btn" data-act="drawer" aria-label="Close builder">Close</button></div>
    <p>Pick who does each step. Press Run. Your mix joins every chart.</p></header>
  <div class="body">
    <div class="result" aria-live="polite"><div class="eyebrow">Last run &middot; ${v.sure.runs} test runs &middot; ${LIVE.run.response.seconds} seconds</div><h3 style="margin-top:6px">${esc(mine.label)}<span class="tag yours">Yours</span></h3>
      <div class="pills">${pill(costWords(v.cost_per_job.mean), tone(v.cost_per_job.mean))}${pill(dayWords(v.lead_days_p50.mean), tone(v.lead_days_p50.mean))}${pill(escWords(v.escaped_per_100.mean), tone(v.escaped_per_100.mean))}</div>
      <p><b style="color:var(--ba-headline)">It beats the pick by ${usd(pick().summary.cost_per_job.mean - mine.summary.cost_per_job.mean)} per ${U}</b> and passes both checks. ${esc(mine.payback.words)}</p>
      <div class="acts"><button class="btn">Copy for twin.yaml</button><button class="btn">Remove</button></div></div>
    <div class="fld2"><div class="fld"><label for="sb-name">Name</label><input id="sb-name" type="text" value="My mix 2"></div>
      <div class="fld"><label for="sb-base">Start from</label><select id="sb-base">${M.start_from.map((s) => `<option${s.id === base.id ? " selected" : ""}>${esc(s.label)}</option>`).join("")}</select></div></div>
    <div class="fld"><label for="sb-vol">${US[0].toUpperCase() + US.slice(1)} a month <b>3 (today)</b></label><input id="sb-vol" type="range" min="${M.volume.min_x}" max="${M.volume.max_x}" step="${M.volume.step_x}" value="1" aria-valuetext="3 ${US} a month, same as today">
      <div class="scale"><span>1.5</span><span>3 today</span><span>6 goal</span><span>9</span></div></div>
    ${DATA.phases.map((p) => `<div class="sb-phase">${esc(p.name)}</div>` + M.steps.filter((s) => stepMeta(s.id).phase === p.id).map(row).join("")).join("")}
  </div>
  <footer><span style="flex:1">${npend ? `<b style="color:var(--tf-loss-text)">${npend} ${plural(npend, "change")} not run yet.</b>` : "No changes since the last run."} About ${M.typical_seconds} seconds.</span><button class="btn" data-act="reset">Reset</button><button class="btn primary" data-act="run">Run</button></footer></aside>`;
}

/* ---- wiring ---- */
const CHARTS = { dots, scatter, vol };
function draw() { document.querySelectorAll(".chart").forEach((el) => CHARTS[el.dataset.chart](el, el.clientWidth)); }
function render() {
  const y = scrollY; document.body.classList.toggle("live-open", state.drawer);
  $("#app").innerHTML = page(); draw(); scrollTo(0, y);
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]"); if (!b || b.tagName === "SELECT") return;
  const a = b.dataset.act, v = b.dataset.v;
  if (a === "theme") { const r = document.documentElement; r.dataset.theme = r.dataset.theme === "dark" ? "light" : "dark"; return; }
  if (a === "show") state.show = v; else if (a === "order") state.order = v; else if (a === "be") state.be = v;
  else if (a === "guess") state.guessOnly = v === "1"; else if (a === "pickrow") { if (byId(v).kind !== "today") state.sel = v; }
  else if (a === "sort") state.sort = { key: v, dir: state.sort.key === v ? -state.sort.dir : -1 };
  else if (a === "drawer") state.drawer = !state.drawer; else if (a === "reset") state.pending = {}; else return;
  render();
});
document.addEventListener("change", (e) => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "sel") { state.sel = b.value; state.be = null; render(); }
  if (b.dataset.act === "assign") { state.pending[b.dataset.v] = b.value; render(); }
});
document.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches(".opt, g[data-act]")) { e.preventDefault(); e.target.dispatchEvent(new MouseEvent("click", { bubbles: true })); } });
const q = new URLSearchParams(location.search).get("theme");
document.documentElement.dataset.theme = q || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
let rt; addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(draw, 80); });
render();

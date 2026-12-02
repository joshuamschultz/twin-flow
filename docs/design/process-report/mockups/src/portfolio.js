/* Static mockup renderer for the process portfolio page (TF-007 T-289). Reads DATA (portfolio.json). */
const MINUS = "−";
const usd = (n) => "$" + Math.round(Math.abs(n)).toLocaleString("en-US");
const sgnUsd = (n) => (n < 0 ? MINUS : "+") + usd(n);
const n1 = (n) => (Math.round(n * 10) / 10).toLocaleString("en-US", { maximumFractionDigits: 1 });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const pill = (t, tone) => `<span class="pill ${tone}">${t}</span>`;
const good = DATA.processes.filter((p) => p.status === "ok");
const T = DATA.totals, top3 = DATA.changes.slice(0, T.top_n);
const head = (id, eyebrow, q, hint) => `<div class="s-head"><div><div class="eyebrow">${eyebrow}</div><h2 id="${id}-q">${q}</h2>${hint ? `<p>${hint}</p>` : ""}</div></div>`;
const dayWords = (d) => (Math.abs(d) < 0.05 ? "same speed" : n1(Math.abs(d)) + (Math.abs(d) === 1 ? " day" : " days") + (d < 0 ? " faster" : " slower"));
const pc = {}; good.forEach((p, i) => { pc[p.id] = "p" + ((i % 6) + 1); });

function hero() {
  const fig = (v, s, k, ft) => `<div class="fig"><div class="v">${v}<small>${s}</small></div><div class="k">${k}</div><div class="ft">${ft}</div></div>`;
  const pay = T.build_cost_top / T.gain_per_month_top;
  return `<header class="hero" id="decision"><div class="wrap"><div class="hero-grid"><div>
    <div class="eyebrow">Recommendation &middot; all processes &middot; ${esc(DATA.about.client)}</div>
    <h1>${esc(DATA.headline)}</h1>
    <p class="lede">Together they save about <b>${usd(T.gain_per_month_top)} a month</b>. Your ${good.length} processes cost <b>${usd(T.cost_per_month)} a month</b> to run today, in people time, fees and mistakes.</p>
    <div class="fig-row tight">
      ${fig(usd(T.gain_per_month_top), "less", "a month, from three changes", `${usd(T.cost_per_month)} &rarr; ${usd(T.cost_per_month - T.gain_per_month_top)}`)}
      ${fig(usd(Math.round(T.gain_per_month_top * 12 / 1000) * 1000), "", "a year, if months stay like this", "rounded to $1,000")}
      ${fig(n1(pay), "months", "to pay back", `${usd(T.build_cost_top)} to set up all three`)}
      ${fig(T.hours_per_month.toLocaleString("en-US"), "hours", "of people time a month today", "across " + DATA.roles.length + " roles")}
    </div>
    <p class="year">Every change on every page adds up to ${usd(T.gain_per_month_all)} a month. The first three are ${Math.round(T.gain_per_month_top / T.gain_per_month_all * 100)}% of it.</p>
    <div class="hero-actions"><a class="btn primary" href="#changes">See the changes</a><a class="btn" href="#processes">See each process</a><a class="btn" href="#roles">See people's hours</a></div>
  </div>
  <aside class="side" aria-label="The three changes"><h3>The three changes</h3>
    ${top3.map((c) => `<div class="side-row"><span class="k"><b style="color:#fff;font-weight:500">${c.rank}. ${esc(c.label)}</b><br>${esc(c.process_label)}</span><span class="v">${usd(c.gain_per_month)} <s>a month</s></span><span class="why">Pays back in ${n1(c.payback_months)} months. ${dayWords(c.lead_days_delta)[0].toUpperCase() + dayWords(c.lead_days_delta).slice(1)}.</span></div>`).join("")}
  </aside></div></div></header>`;
}
function changes() {
  const max = DATA.changes[0].gain_per_month;
  return `<section id="changes" aria-labelledby="changes-q">${head("changes", "Top changes", "Which changes are worth the most money?", "The best change from each process, biggest saving first. Open a process to see why it won and what else was tried.")}
  <div class="card">${DATA.changes.map((c) => { const e = c.escaped_per_100_delta; return `<div class="pf-row"><span class="rk">${c.rank}</span>
    <div class="nm"><b>${esc(c.label)}</b><span>${esc(c.process_label)}</span></div><div class="track"><i style="width:${(c.gain_per_month / max) * 100}%"></i></div>
    <div class="val" style="font-size:14px">${usd(c.gain_per_month)}<span style="color:var(--ba-meta);font-size:11.5px"> /mo</span></div>
    <div class="pills">${pill(usd(c.cost_per_job_delta) + " less per " + c.unit, "g")}${pill(dayWords(c.lead_days_delta), Math.abs(c.lead_days_delta) < 0.05 ? "n" : c.lead_days_delta < 0 ? "g" : "l")}${pill(e > 0.05 ? n1(e) + " more wrong in 100" : "same mistakes", e > 0.05 ? "l" : "n")}${pill("pays back in " + n1(c.payback_months) + " mo", "n")}<span>${usd(c.build_cost)} to set up &middot; <a href="${c.report_href}">Open the process page</a></span></div></div>`; }).join("")}
    <div class="takeaway"><b>One change is about half the money.</b> An AI agent keying orders saves ${usd(DATA.changes[0].gain_per_month)} a month because order entry runs ${good[0].jobs_per_month} times a month. Small savings on busy processes beat big savings on rare ones.</div>
  </div></section>`;
}
function processes() {
  const rows = good.slice().sort((a, b) => b.cost_per_month - a.cost_per_month), max = rows[0].cost_per_month * 1.02;
  const failed = DATA.processes.filter((p) => p.status !== "ok");
  return `<section id="processes" aria-labelledby="processes-q">${head("processes", "Each process", "What does each process cost a month?", "People time, fees and mistakes. Click a process to open its own page.")}
  <div class="card"><div class="legend">${DATA.buckets.filter((b) => good.some((p) => p.cost_by_bucket[b.id] > 0)).map((b) => `<span title="${esc(b.words)}"><i class="b-${b.id}"></i>${b.label}</span>`).join("")}</div>
    ${rows.map((p) => `<div class="pr-row"><div class="nm"><a href="${p.report_href}">${esc(p.label)}</a><small>${p.jobs_per_month.toLocaleString("en-US")} a month &middot; ${usd(p.cost_per_job)} per ${p.unit} &middot; ${n1(p.lead_days_p50)} days</small></div>
      <div class="track"><div class="stackbar" style="width:${(p.cost_per_month / max) * 100}%">${DATA.buckets.filter((b) => p.cost_by_bucket[b.id] > 0).map((b) => `<span class="b-${b.id}" style="flex:${p.cost_by_bucket[b.id]}" title="${b.label}: ${usd(p.cost_by_bucket[b.id])}"></span>`).join("")}</div></div>
      <div class="val">${usd(p.cost_per_month)}</div></div>`).join("")}
    ${failed.map((p) => `<div class="pr-row failed"><div class="nm"><a>${esc(p.label)}</a><small>Could not run</small></div><div class="fail">${esc(p.problem)}</div><div class="val" style="color:var(--ba-meta)">not counted</div></div>`).join("")}
    <div class="takeaway"><b>Two processes are two thirds of the cost.</b> ${esc(rows[0].label)} and ${esc(rows[1].label.toLowerCase())} cost ${usd(rows[0].cost_per_month + rows[1].cost_per_month)} of the ${usd(T.cost_per_month)} a month. Nearly all of it is your own people's time.</div>
  </div></section>`;
}
function roles() {
  const rows = DATA.roles.slice().sort((a, b) => b.busy - a.busy);
  return `<section id="roles" aria-labelledby="roles-q">${head("roles", "People's hours", "Where do each role's hours go?", "Hours a month on these processes, out of the hours each role has for them. The line marks 90%, where work starts to pile up.")}
  <div class="card"><div class="legend">${good.map((p) => `<span><i class="${pc[p.id]}"></i>${esc(p.label)}</span>`).join("")}</div>
    ${rows.map((r) => `<div class="pr-row"><div class="nm"><a>${esc(r.label)}</a><small>${r.people} ${r.people === 1 ? "person" : "people"} &middot; ${usd(r.cost_per_month)} a month</small></div>
      <div class="rolebar-wrap"><div class="rolebar" style="width:${Math.min(100, r.busy * 100)}%">${r.by_process.map((b) => `<span class="${pc[b.process]}" style="flex:${b.hours}" title="${esc(good.find((p) => p.id === b.process).label)}: ${n1(b.hours)} hours"></span>`).join("")}</div><i class="lim"></i></div>
      <div class="val">${Math.round(r.hours_per_month)}<span style="color:var(--ba-meta)"> / ${r.hours_free_per_month} h</span><br>${pill(r.busy >= 0.9 ? "Full" : Math.round(r.busy * 100) + "% busy", r.busy >= 0.85 ? "l" : "n")}</div></div>`).join("")}
    <div class="takeaway warn"><b>${esc(rows[0].label)} is the tightest role, at ${Math.round(rows[0].busy * 100)}%.</b> Most of it is order entry. The first change on the list gives back about ${Math.round(212 * 17 / 38)} of those hours a month.</div>
  </div></section>`;
}
function details() {
  const a = DATA.about;
  return `<section id="details" aria-labelledby="details-q">${head("details", "Details", "What is in these numbers, and what is not?")}
  <div class="grid-b"><div class="card"><h3>How we added it up</h3><ul class="method" style="margin-top:10px">${a.method.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    <p class="note">Made ${a.made_at}. ${a.processes_run} of ${a.processes_found} processes ran. <a href="#details">Download the numbers (JSON)</a></p></div>
    <div class="card" style="border-left:3px solid var(--tf-loss)"><h3>What could not run</h3>${DATA.problems.map((p) => `<p style="margin-top:10px;font-size:14px"><b style="color:var(--ba-headline)">${esc(DATA.processes.find((x) => x.id === p.process).label)}.</b> ${esc(p.words)}</p>`).join("")}</div></div></section>`;
}
document.getElementById("app").innerHTML = `<div class="top"><div class="wrap"><div class="top-row"><span class="brand">twinflow<i>.</i></span>
  <span class="crumb"><b>Process portfolio</b> &middot; ${esc(DATA.about.client)} &middot; ${DATA.about.processes_found} processes</span><span class="spacer"></span>
  <button class="btn" id="theme">Light / dark</button><button class="btn" onclick="print()">Print</button></div>
  <nav class="tabs" aria-label="Sections"><a href="#decision" aria-current="true">Decision</a><a href="#changes">Top changes</a><a href="#processes">Each process</a><a href="#roles">People's hours</a><a href="#details">Details</a></nav></div></div>
  ${hero()}<div class="problems-bar"><div class="wrap">${DATA.about.processes_found - DATA.about.processes_run} of ${DATA.about.processes_found} processes could not run and is not in the totals. <a href="#details">See Details</a></div></div>
  <main><div class="wrap"><div class="watch">${DATA.cautions.map((c, i) => `<div class="card ${c.tone === "info" ? "info" : ""}"><div class="eyebrow">Before you decide &middot; ${i + 1}</div><h3>${esc(c.title)}</h3><p>${esc(c.body)}</p></div>`).join("")}</div>
  ${changes()}${processes()}${roles()}${details()}
  <footer>twinflow process portfolio &middot; ${esc(DATA.about.client)} &middot; static design mockup with example numbers (not engine output)</footer></div></main>`;
const q = new URLSearchParams(location.search).get("theme");
document.documentElement.dataset.theme = q || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
document.getElementById("theme").onclick = () => { const r = document.documentElement; r.dataset.theme = r.dataset.theme === "dark" ? "light" : "dark"; };

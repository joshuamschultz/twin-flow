// Workspace process screens: static mockup (TF-007 T-309, T-303). Renders one screen from
// FORECAST (example.forecast.json) and WS (example.workspace.json). SCREEN picks the page.
const theme = new URLSearchParams(location.search).get("theme");
if (theme) document.documentElement.dataset.theme = theme;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (iso) => { const d = new Date(iso.slice(0, 10) + "T12:00:00"); return `${MON[d.getMonth()]} ${d.getDate()}`; };
const dayY = (iso) => `${day(iso)}, ${iso.slice(0, 4)}`;
const clock = (iso) => { const [h, m] = iso.slice(11, 16).split(":").map(Number); return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`; };
const pct = (x) => Math.round(x * 100) + "%";
const ico = (d) => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const I = { folder: "M3 7h6l2 2h10v10H3z", play: "M7 5l12 7-12 7z", clock: "M12 7v5l3 2M12 3a9 9 0 100 18 9 9 0 000-18z", cols: "M5 4v16M12 4v16M19 4v16",
  layers: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5", spark: "M12 3l2 7 7 2-7 2-2 7-2-7-7-2 7-2z", box: "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8", check: "M5 12l5 5 9-10", code: "M8 7l-5 5 5 5M16 7l5 5-5 5" };
const REQ = { forecast: { tag: "Forecast", q: "When will it be done?", gets: "A finish date for every open order, who is likely late, and when the backlog is gone." },
  analysis: { tag: "Analysis", q: "Where do time and money go?", gets: "What one order costs, step by step, where it waits, and who is busy." },
  improve: { tag: "Improve", q: "What should we change?", gets: "Every option against today, the best one, what it saves, and when it pays back." } };
const KIND = { config: "Setup", canvas: "Process map", state: "Where things stand", table: "Table", whatif: "What-if" };
const STAT = { late: ["late", "Late"], at_risk: ["risk", "At risk"], on_time: ["ok", "On time"] };

function shell(active, crumb, body) {
  const nav = (id, label, icon, ct) => `<a href="#" ${id === active ? 'aria-current="page"' : ""} title="${label}">${ico(I[icon])}${label}${ct ? `<span class="ct">${ct}</span>` : ""}</a>`;
  return `<div class="shell"><aside class="sb"><a class="brand" href="#">twinflow<i>.</i></a>
  <div class="sb-label">TWIN</div><nav aria-label="Twin">${nav("projects", "Projects", "folder")}${nav("new-run", "New run", "play")}${nav("history", "Run history", "clock", 9)}${nav("compare", "Compare", "cols")}</nav>
  <div class="sb-label">WORKSPACE</div><nav aria-label="Workspace">${nav("library", "Scenario library", "layers")}${nav("build", "Build a twin", "spark")}${nav("data", "Operational data", "box")}${nav("review", "Action review", "check")}${nav("agents", "Agent access", "code")}</nav>
  </aside><div class="content"><header class="wtop"><span class="dot"></span>Operational intelligence<span class="sep">/</span><span>${crumb}</span><span class="spacer"></span><button class="btn sm" onclick="document.documentElement.dataset.theme=document.documentElement.dataset.theme==='dark'?'light':'dark'">Light / dark</button></header>
  <main class="main">${body}</main></div></div>`;
}

/* ---------- 1. Projects ---------- */
function projects() {
  const p = WS.project;
  const list = WS.projects.map((x) => `<div class="pj-item" role="button" tabindex="0" aria-current="${x.id === p.id}"><b>${esc(x.label)}</b>
    <div class="rowx"><span class="st ${x.status === "ready" ? "ok" : "risk"}">${x.status === "ready" ? "Ready" : `${x.problems} to fix`}</span><span class="tag" style="margin:0">${x.process_type}</span></div>
    <small>${x.state_as_of ? "Numbers as of " + day(x.state_as_of) : "No open work loaded"} · ${x.runs} runs</small></div>`).join("");
  let lastDir = "";
  const files = p.files.map((f) => {
    const parts = f.path.split("/"); const dir = parts.length > 1 ? parts[0] : "";
    const head = dir && dir !== lastDir ? `<div class="frow dir">${dir}/</div>` : ""; lastDir = dir;
    const st = f.status === "ok" ? `<span class="st ok">OK</span>` : f.status === "warn" ? `<span class="st none">1 to know</span>` : `<span class="st late">1 to fix</span>`;
    return `${head}<div class="frow"><span class="path ${dir ? "in2" : ""}">${esc(parts[parts.length - 1])}${f.changed ? '<span class="newtag">NEW</span>' : ""}<span class="facts">${esc(f.facts)}</span></span><span><span class="kind ${f.kind}">${KIND[f.kind]}</span></span><span>${st}</span><span><button class="btn sm">Replace</button></span></div>`;
  }).join("");
  const issues = p.issues.map((i, n) => `<div class="issue ${i.level}"><span class="ic">${i.level === "problem" ? "!" : "i"}</span>
    <div><div class="where"><b>${esc(i.file)}</b>${i.row ? ` · row ${i.row} · column "${i.column}"` : ` · ${esc(i.path)}`}</div>
    <div class="words">${esc(i.words)}</div><div class="fix">${esc(i.fix)}</div></div>
    ${n === 0 ? `<div class="rowpeek"><table><tr><th>row</th><th>job_id</th><th>step</th><th>left_hours</th><th>due_date</th><th>won</th></tr><tr><td>6</td><td>BO-1048</td><td>Maker sends a price</td><td>6.2</td><td>2027-01-22</td><td></td></tr><tr><td>7</td><td>BO-1044</td><td class="bad">Post payment</td><td>2.6</td><td>2026-12-22</td><td>yes</td></tr></table></div>` : ""}</div>`).join("");
  return shell("projects", "Projects", `<div class="wrap">
  <div class="ph"><div><span class="eyebrow">Projects</span><h1>Your data, in one folder.</h1><p>A project is one process and its numbers. Drop the folder in, fix what the check finds, and import. Then ask your questions.</p></div><button class="btn primary">New project</button></div>
  <div class="pj"><div class="pj-list" aria-label="Projects"><div class="client-head" style="grid-column:1/-1"><span>Acme · 7 processes</span><span>3 shown</span></div>${list}<a class="client-link" style="grid-column:1/-1" href="#">See all of Acme together →</a></div>
  <div>
    <div class="card"><div class="card-head"><div><h3 style="font-size:22px">${esc(p.label)}</h3><p class="sub" style="margin-bottom:0">In use now: Setup 3, imported ${day(p.imported.at)} at ${clock(p.imported.at)}. 5 files changed since then.</p></div><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="st risk">2 things to fix</span><button class="btn sm">Edit the setup</button></div></div></div>
    <div class="three" style="margin-top:16px">
      <div><span class="kind config">Setup</span><b>How the work runs</b><p>Steps, people, pay rates, times. It stays the same from run to run.</p></div>
      <div><span class="kind state">Where things stand</span><b>Today's open work</b><p>Open orders, who is out, what is down. New each time you load.</p></div>
      <div><span class="kind whatif">What-if</span><b>A change to try</b><p>A named change for one question. It never edits your setup.</p></div>
    </div>
    <label class="drop"><svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="var(--ba-link)" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><path d="M12 16V5M7 9l5-5 5 5M4 19h16"/></svg><div style="flex:1;min-width:220px"><b>Drop a folder or a zip here</b><span>Or drop one file to replace it. Setup files are YAML. Tables can be CSV, JSON or Excel.</span></div><span class="btn">Choose files</span></label>
    <div class="card stack"><div class="card-head"><div><h3>What is in the folder?</h3><p class="sub">10 files. Each one has a kind. The check reads every file each time one changes.</p></div></div>
      <div class="frow head"><span>File, and what is in it</span><span>Kind</span><span>Check</span><span></span></div>${files}</div>
    <div class="card stack" id="check"><div class="card-head"><div><h3>What do I need to fix?</h3><p class="sub" style="margin-bottom:0"><b style="color:var(--tf-loss-text)">2 things to fix</b> before you can import. 1 thing to know.</p></div><button class="btn sm">Check again</button></div>${issues}</div>
    <div class="actionbar"><div><b style="color:var(--ba-headline)">Fix 2 things, then import.</b><div class="hint">Import makes Setup 4. Runs you already made keep Setup 3.</div></div><div class="btns"><button class="btn">Download the folder</button><button class="btn primary" disabled>Import</button></div></div>
  </div></div></div>`);
}

/* ---------- 2. Run panel ---------- */
function runPanel() {
  const p = WS.project;
  const fmt = (r, v) => Array.isArray(v) ? v.join(" / ") : r.unit === "share" ? pct(v) : r.unit === "dollars" ? "$" + v : v;
  const asks = Object.entries(REQ).map(([id, r]) => `<div class="ask" role="radio" tabindex="0" aria-checked="${id === "forecast"}"><span class="radio"></span><span class="kind ${id}" style="justify-self:start">${r.tag}</span><span class="q">${r.q}</span><p>${r.gets}</p></div>`).join("");
  const states = p.states.map((s, i) => `<div class="pickrow" role="radio" tabindex="0" aria-checked="${i === 0}"><span class="radio"></span><b>${dayY(s.as_of)}</b>${s.newest ? '<span class="tag pick">Newest</span>' : "<span></span>"}<small>${esc(s.words)}</small></div>`).join("")
    + `<div class="pickrow" role="radio" aria-checked="false" aria-disabled="true"><span class="radio"></span><b>A normal month</b><span></span><small>No open work loaded. A forecast needs open orders, so this is off. Analysis and Improve can use it.</small></div>`;
  const on = { "cfo-covered": true };
  const whatifs = `<div class="pickrow" role="checkbox" aria-checked="true" aria-disabled="true"><span class="check"></span><b>No change</b><span class="hint">Always runs</span><small>Your setup as it is. Every change is measured against this.</small></div>`
    + p.whatifs.map((w) => `<div class="pickrow" role="checkbox" tabindex="0" aria-checked="${!!on[w.id]}"><span class="check"></span><b>${esc(w.label)}</b><span class="kind whatif">${w.kind}</span><small>${esc(w.does)}</small></div>`).join("")
    + `<div class="pickrow" role="checkbox" tabindex="0" aria-checked="true"><span class="check"></span><b>Two engineers, quotes right 92%</b><span class="tag yours" style="margin:0">New, not saved</span><small>2 numbers changed below.</small></div>`
    + `<div class="switchrow"><span class="switch" role="switch" tabindex="0" aria-checked="false" aria-label="Run the ticked changes together as one run"></span><b>Run the ticked changes together as one run</b><small>Off: each change is its own run. On: the 2 ticked changes are applied one after the other, in the order shown, and run once next to "No change".</small></div>`;
  const kn = p.key_numbers.map((g) => `<div class="kn-group">${g.group}</div>` + g.rows.map((r) => `<div class="kn"><div class="nm"><b>${esc(r.label)}</b>${r.guess ? '<span class="tag guess">Guess</span>' : ""}<small>${esc(r.what)}</small></div><div class="was">${fmt(r, r.value)}</div><div class="arrow">→</div><input class="in num ${r.new != null ? "changed" : ""}" aria-label="New value for ${esc(r.label)}, ${esc(r.what)}" value="${r.new != null ? fmt(r, r.new) : ""}" placeholder="same"></div>`).join("")).join("");
  return shell("new-run", "New run", `<div class="wrap">
  <div class="ph"><div><span class="eyebrow">New run · ${esc(p.label)}</span><h1>What do you want to know?</h1><p>Pick a question, pick the numbers to start from, and pick the changes to try. Your setup is never edited.</p></div></div>
  <div class="rp"><div>
    <div class="card"><span class="stepno">1 · The question</span><div class="asks" role="radiogroup" aria-label="The question">${asks}</div></div>
    <div class="card stack"><span class="stepno">2 · Start from</span><h3 style="margin-top:6px">Which numbers do we start from?</h3><p class="sub">Each load of open work is kept by its date.</p><div role="radiogroup" aria-label="Start from">${states}</div></div>
    <div class="card stack"><span class="stepno">3 · Changes to try</span><h3 style="margin-top:6px">What do you want to test?</h3><p class="sub">Each change you tick is its own run. They all start from the same numbers, so you can compare them fairly.</p>${whatifs}
      <details class="more" open><summary>Change a number <span>people, pay rates, mistakes, times</span></summary>
        <p class="hint" style="margin-top:8px">Type a new value next to any number. It is saved as a what-if. Your setup files do not change.</p>
        <div class="kn" style="border-top:0;padding-bottom:0"><div class="kn-group" style="padding:0">Number</div><div class="kn-group" style="padding:0;text-align:right">In your setup</div><div></div><div class="kn-group" style="padding:0;text-align:right">Try</div></div>
        ${kn}<button class="btn sm" style="margin-top:10px">Show all 41 numbers</button>
        <div class="namebar"><label class="field">Name this change<input class="in" value="Two engineers, quotes right 92%"></label><button class="btn">Save as a what-if</button><span class="hint">Saved to whatifs/ in the project, so you can use it again.</span></div>
      </details></div>
    <div class="card stack"><details class="more" open style="margin-top:0"><summary>More settings <span>30 test runs · 60 working days · seed 7</span></summary>
      <div class="setgrid"><label class="field">Test runs<input class="in" value="30"><span class="hint">More test runs give a steadier answer and take longer.</span></label>
      <label class="field">How far to look ahead<select><option>60 working days</option></select><span class="hint">Long enough for the slowest open order to finish.</span></label>
      <label class="field">Seed<input class="in" value="7"><span class="hint">Keep the same number to get the same run again.</span></label></div></details></div>
  </div>
  <aside class="rp-side" aria-label="Your run">
    <div class="card"><h3>Your run</h3>
      <div class="sum-row"><span class="k">Question</span><span class="v">When will it be done?<small>Forecast</small></span></div>
      <div class="sum-row"><span class="k">Setup</span><span class="v">Setup 3<small>Imported Dec 1. Stays the same.</small></span></div>
      <div class="sum-row"><span class="k">Start from</span><span class="v">Dec 1, 2026<small>9 open orders. The CFO is out Dec 8 to 12.</small></span></div>
      <div class="sum-row"><span class="k">3 runs will start</span><ul><li>No change</li><li>The bookkeeper covers the CFO</li><li>Two engineers, quotes right 92%</li></ul></div>
      <button class="btn primary big" style="margin-top:8px">Run 3 runs</button><p class="hint" style="margin-top:8px;text-align:center">About 40 seconds. You can leave this page.</p></div>
    <div class="card" aria-live="polite"><span class="mock-note">State shown: after you press Run</span><h3>Running 2 of 3</h3><div class="prog" role="progressbar" aria-valuenow="62" aria-valuemin="0" aria-valuemax="100" aria-label="The bookkeeper covers the CFO"><i style="width:62%"></i></div><p class="hint">18 of 30 test runs · about 15 seconds left</p>
      <div class="q-row" style="margin-top:8px"><span>No change</span><a href="#" class="back">Open</a></div><div class="q-row"><span>The bookkeeper covers the CFO</span><span class="st run">Running</span></div><div class="q-row"><span>Two engineers, quotes right 92%</span><span class="st none">Waiting</span></div>
      <button class="btn" style="margin-top:10px;width:100%;justify-content:center">Stop the rest</button></div>
  </aside></div></div>`);
}

/* ---------- 3. Run history ---------- */
function history() {
  const picked = { "r-0112": 1, "r-0113": 1, "r-0114": 1 };
  const lv = { very_likely_better: ["ok", "Very likely better"], most_on_time: ["risk", "Most on time"], many_late: ["late", "Many late"] };
  const rows = WS.runs.map((r) => {
    const c = r.created_at; const sel = !!picked[r.id]; const can = r.status === "done";
    const st = r.status === "running" ? `<div class="prog" style="max-width:260px" role="progressbar" aria-valuenow="62" aria-valuemin="0" aria-valuemax="100" aria-label="Progress"><i style="width:62%"></i></div><span class="st run">Running</span>` : r.status === "failed" ? `<span class="st late">Did not finish</span>` : r.level ? `<span class="st ${lv[r.level][0]}">${lv[r.level][1]}</span>` : "";
    return `<div class="hrow" role="row" aria-selected="${sel}"><span class="check" role="checkbox" tabindex="${can ? 0 : -1}" aria-checked="${sel}" aria-disabled="${!can}" aria-label="Pick this run to compare" style="${can ? "" : "opacity:.35"}"></span>
    <span class="when">${day(c)}<small>${clock(c)}</small></span><span class="q"><span class="kind ${r.request}">${REQ[r.request].tag}</span></span>
    <span class="from"><b>${esc(r.project_label)}</b><small>${r.state_as_of ? "From " + day(r.state_as_of) : "A normal month"} · ${r.whatif ? esc(r.whatif.label) : "No change"}</small></span>
    <span class="ans ${r.status === "failed" ? "fail" : ""}">${esc(r.sentence)}<div>${st}</div></span><span class="open">${r.status === "running" ? '<button class="btn sm">Stop</button>' : r.status === "failed" ? '<button class="btn sm">Why</button>' : '<button class="btn sm">Open</button>'}</span></div>`;
  }).join("");
  return shell("history", "Run history", `<div class="wrap">
  <div class="ph"><div><span class="eyebrow">Run history</span><h1>Every run, and what it said.</h1><p>The sentence is the answer. Tick two or more runs to see them side by side.</p></div><button class="btn primary">New run</button></div>
  <div class="filters" role="search" aria-label="Filter runs"><label class="field">Project<select><option>All projects</option></select></label>
    <div class="field">Question<div class="seg" role="group" aria-label="Question"><button aria-pressed="true">All</button><button aria-pressed="false">Forecast</button><button aria-pressed="false">Analysis</button><button aria-pressed="false">Improve</button></div></div>
    <label class="field">Numbers from<select><option>Any date</option></select></label><label class="field">What-if<select><option>Any, or none</option></select></label>
    <label class="field">Status<select><option>Any</option></select></label><span class="count">9 runs</span></div>
  <div class="pickbar" role="region" aria-label="Picked runs"><div class="chips"><b>3 runs picked</b><span class="chip">No change</span><span class="chip">The bookkeeper covers the CFO</span><span class="chip">The maker is 5 days slow</span></div><div style="display:flex;gap:8px"><button class="btn" style="background:transparent;color:#fff;border-color:var(--tf-hero-line)">Clear</button><button class="btn primary">Compare 3 runs</button></div></div>
  <div class="card" style="padding:0;margin-top:12px" role="table" aria-label="Runs"><div class="hrow head" role="row"><span></span><span>When</span><span>Question</span><span>Project, start, change</span><span>Answer</span><span></span></div>${rows}</div>
  </div>`);
}

/* ---------- 4. Compare ---------- */
function compare() {
  const c = WS.compare; const base = c.baseline; const runs = c.runs;
  const flag = {}; c.mismatches.forEach((m) => m.runs.forEach((r) => (flag[r] = true)));
  const delta = (m, id) => {
    const v = m.values[id], b = m.values[base]; if (id === base || v == null || b == null) return "";
    const d = Math.round((v - b) * 10) / 10; if (d === 0) return `<div><span class="pill n">same</span></div>`;
    const good = (d < 0) === (m.better === "lower"); const n = Math.abs(d);
    const w = m.unit === "date" ? `${n} ${n === 1 ? "day" : "days"} ${d < 0 ? "sooner" : "later"}` : m.unit === "weeks" ? `${n} weeks ${d < 0 ? "less" : "more"}` : `${n} ${d < 0 ? "fewer" : "more"}`;
    return `<div><span class="pill ${good ? "g" : "l"}">${w}</span></div>`;
  };
  const cell = (m, id) => {
    const v = m.values[id]; if (v == null) return `<td class="na ${id === base ? "base" : ""}">Not in this run</td>`;
    const big = m.unit === "date" ? day(m.dates[id]) : m.unit === "weeks" ? `${v} <small>weeks · ${m.who[id]}</small>` : m.of ? `${v} <small>of ${m.of[id]}</small>` : v;
    return `<td class="${id === base ? "base" : ""}"><span class="big">${big}</span>${delta(m, id)}</td>`;
  };
  const head = runs.map((r) => `<th scope="col" class="${r.id === base ? "base" : ""}">${esc(r.label)}${r.id === base ? '<span class="tag pick">Compare with this</span>' : ""}<small>From ${day(r.state_as_of)} · ${r.runs} test runs</small>${flag[r.id] ? '<span class="flag">▲ Not a like-for-like run</span>' : ""}</th>`).join("");
  const body = c.metrics.map((m) => `<tr><th scope="row">${esc(m.label)}${m.missing ? `<small style="display:block;font-weight:400;color:var(--ba-meta);font-size:12px;margin-top:3px">${esc(m.missing)}</small>` : ""}</th>${runs.map((r) => cell(m, r.id)).join("")}</tr>`).join("");
  const charts = c.metrics.filter((m) => m.chart).map((m) => {
    const max = Math.max(...runs.map((r) => m.of ? m.of[r.id] : m.values[r.id])) * (m.unit === "date" ? 1.08 : 1);
    const b = m.values[base];
    const bars = runs.map((r) => { const v = m.values[r.id]; const cls = r.id === base ? "today" : v === b ? "" : (v < b) === (m.better === "lower") ? "good" : "bad";
      return `<div class="mbar"><span class="nm ${r.id === base ? "b" : ""}">${esc(r.label)}</span><span class="trk"><i class="${cls}" style="width:${(v / max) * 100}%"></i><u style="left:${(b / max) * 100}%"></u></span><span class="val">${m.unit === "date" ? day(m.dates[r.id]) : v}</span></div>`; }).join("");
    const q = { on_time_count: "Which run gets the most orders out on time?", likely_late: "Which run has the fewest late orders?", clears_days: "Which run clears the backlog first?" }[m.id];
    const t = { on_time_count: "Covering the CFO adds 1 order. A slow maker loses 2.", likely_late: "A slow maker doubles the late orders, from 2 to 4.", clears_days: "Covering the CFO does not move the end date. A slow maker adds 6 working days." }[m.id];
    return `<div class="card"><h3>${q}</h3><p class="sub">${esc(m.label)}. The dashed line is "${esc(runs[0].label)}".</p>${bars}<div class="takeaway">${t}</div></div>`;
  }).join("");
  const og = c.jobs.map((j) => `<tr><td>${j.id}</td>${runs.map((r) => { const s = j.status[r.id]; const ch = s && s !== j.status[base]; return `<td class="${ch ? "chg" : ""}">${s ? `<span class="st ${STAT[s][0]}">${STAT[s][1]}</span>` : '<span class="hint">Not open yet</span>'}</td>`; }).join("")}</tr>`).join("");
  return shell("compare", "Compare", `<div class="wrap">
  <div class="ph"><div><a class="back" href="#">← Run history</a><div style="margin-top:14px"><span class="eyebrow">Compare · 4 runs · Acme · Blanket orders</span></div><h1>${esc(c.headline)}</h1><p>${esc(c.sentence)}</p></div></div>
  <div class="cmp-ctl"><label class="field">Compare with<select><option>No change (Dec 1)</option></select></label><button class="btn">Add a run</button><button class="btn">Export HTML</button><span class="hint" style="padding-bottom:8px">Every difference below is against the run you pick here.</span></div>
  <section style="padding-top:20px"><div class="s-head"><div><span class="eyebrow">Before you compare · 3</span></div></div><div class="watch" style="margin-top:0">${c.mismatches.map((m) => `<div class="card ${m.tone === "info" ? "info" : ""}"><h3 style="margin-top:0">${esc(m.title)}</h3><p>${esc(m.words)}</p><a href="#">${esc(m.fix)}</a></div>`).join("")}</div></section>
  <section><div class="s-head"><div><span class="eyebrow">Side by side</span><h2>How do the runs differ?</h2><p>One row per number. Blue is better than "No change". Orange is worse.</p></div></div>
    <div class="card"><div class="cmp-scroll" tabindex="0" role="region" aria-label="Runs side by side"><table class="cmp"><thead><tr><th scope="col"><span class="sr">Number</span></th>${head}</tr></thead><tbody>${body}</tbody></table></div></div></section>
  <section><div class="s-head"><div><span class="eyebrow">In pictures</span><h2>Where are the gaps biggest?</h2></div></div><div class="mm">${charts}</div></section>
  <section><div class="s-head"><div><span class="eyebrow">Order by order</span><h2>Which orders change?</h2><p>Only orders that differ between runs. A tinted cell differs from "No change".</p></div></div>
    <div class="card"><div style="overflow-x:auto"><table class="og"><thead><tr><th>Order</th>${runs.map((r) => `<th>${esc(r.label)}</th>`).join("")}</tr></thead><tbody>${og}</tbody></table></div><p class="note">${c.jobs_same} more orders are on time in every run.</p>
    <div class="takeaway"><b>Covering the CFO fixes BO-1044.</b> BO-1046 moves from late to at risk. A slow maker makes BO-1043 and BO-1047 late too.</div></div></section>
  </div>`);
}

/* ---------- 5. Forecast view (T-303) ---------- */
function forecast() {
  const f = FORECAST.forecast, inp = FORECAST.inputs, a = FORECAST.about;
  const t0 = Date.parse(f.as_of), t1 = Date.parse("2027-02-23"); const x = (iso) => ((Date.parse(iso) - t0) / (t1 - t0)) * 100;
  const ticks = ["2026-12-01", "2026-12-15", "2027-01-01", "2027-01-15", "2027-02-01", "2027-02-15"];
  const axis = `<div class="tl-head"><span></span><div class="tl-axis">${ticks.map((d, i) => `<span class="${i === 0 ? "first" : ""}" style="left:${x(d)}%">${i === 0 ? "Today" : day(d)}</span>`).join("")}</div><span></span></div>`;
  const rows = f.jobs.map((j) => { const [k, w] = STAT[j.status]; const bad = j.status !== "on_time";
    return `<div class="tl-row ${bad ? "bad" : ""}"><div class="nm"><b>${esc(j.label)}</b><small>Now: ${esc(j.step_label)}</small></div>
    <div class="trk" role="img" aria-label="${esc(j.id)} is likely done ${day(j.finish.p50)}, safe date ${day(j.finish.p90)}, due ${day(j.due)}"><span class="bar" style="width:${x(j.finish.p50)}%"></span><span class="wh" style="left:${x(j.finish.p50)}%;width:${x(j.finish.p90) - x(j.finish.p50)}%"></span><span class="due" style="left:${x(j.due)}%"></span></div>
    <div class="pillc"><span class="st ${k}">${w} · ${pct(j.late_chance)}</span></div>${bad ? `<div class="why">${esc(j.reason)}</div>` : ""}</div>`; }).join("");
  const table = f.jobs.map((j) => `<tr><td class="d">${esc(j.id)}<small>${esc(j.label.split(" · ")[1])}</small></td><td>${esc(j.step_label)}<small>${j.waiting_outside ? "Waiting on " : "With "}${esc(j.lane_label)}</small></td><td class="d">${day(j.due)}</td><td class="d ${j.days_late.p50 > 0 ? "lateish" : ""}">${day(j.finish.p50)}${j.days_late.p50 > 0 ? `<small>${j.days_late.p50} days late</small>` : ""}</td><td class="d ${j.days_late.p90 > 0 ? "lateish" : ""}">${day(j.finish.p90)}</td><td><span class="st ${STAT[j.status][0]}">${pct(j.late_chance)}</span></td></tr>`).join("");
  const lanes = f.lanes.slice().sort((p, q) => q.weeks_of_work - p.weeks_of_work).map((l) => `<div class="ln ${l.status === "over" ? "over" : ""}"><div class="nm"><b>${esc(l.label)}</b><small>${l.jobs_waiting} orders waiting</small></div><div class="trk" role="img" aria-label="${l.weeks_of_work} weeks of work waiting"><i style="width:${(l.weeks_of_work / 4) * 100}%"></i></div><div class="val"><b>${l.weeks_of_work}</b> weeks<small>${l.backlog_hours} hours</small></div><div class="words">${esc(l.words)}</div></div>`).join("");
  const wi = f.what_ifs.map((w) => `<div class="card ${w.tone}"><span class="kind whatif" style="justify-self:start">What-if</span><h3>${esc(w.label)}</h3><p>${esc(w.does)}</p>${w.on_time_count != null ? `<div class="big">${w.on_time_count} <small>of 9 on time</small></div><div><span class="pill ${w.tone === "good" ? "g" : "l"}">${Math.abs(w.vs_this.on_time_count)} ${w.vs_this.on_time_count > 0 ? "more" : "fewer"} on time</span> <span class="pill ${w.vs_this.clears_days > 0 ? "l" : "n"}">${w.vs_this.clears_days > 0 ? `clears ${w.vs_this.clears_days} days later` : "clears the same day"}</span></div><p>${esc(w.sentence)}</p><div style="display:flex;gap:8px"><button class="btn sm">Open</button><button class="btn sm">Compare</button></div>` : `<p class="hint">${esc(w.sentence)}</p><div><button class="btn sm">Run it</button></div>`}</div>`).join("");
  const tabs = ["Forecast", "Orders", "Backlog", "Who is loaded", "What-ifs", "Details"];
  return shell("history", "Run history<span class='sep'> / </span>Forecast", `
  <div class="wrap"><div class="runhead"><div><a class="back" href="#">← Run history</a><div class="facts"><span class="kind forecast">Forecast</span><span class="fact"><b>${esc(inp.project.label)}</b></span><span class="fact">Setup <b>3</b></span><span class="fact">From <b>${dayY(inp.state.as_of)}</b></span><span class="fact">What-if <b>none</b></span><span class="fact"><b>${a.runs}</b> test runs</span></div></div>
    <div class="acts"><button class="btn primary">Run again with a change</button><button class="btn">Compare</button><button class="btn">Export HTML</button></div></div></div>
  <div class="secbar"><div class="wrap"><nav class="tabs" aria-label="Sections">${tabs.map((t, i) => `<a href="#s${i}" ${i === 0 ? 'aria-current="true"' : ""}>${t}</a>`).join("")}</nav></div></div>
  <div class="hero" id="s0"><div class="wrap hero-grid"><div>
    <span class="eyebrow">Forecast · ${esc(a.title)} · as of ${dayY(f.as_of)}</span><h1>${esc(f.headline)}</h1><p class="lede">${esc(f.sentence)}</p>
    <div class="fig-row">
      <div class="fig"><div class="v">7<small>of 9</small></div><div class="k">done on time</div><div class="ft">likely 6 to 7</div></div>
      <div class="fig"><div class="v warn">2<small>likely late</small></div><div class="k">and 2 more at risk</div><div class="ft">worst: 4 days late</div></div>
      <div class="fig"><div class="v date">Feb 9</div><div class="k">today's backlog is gone</div><div class="ft">to be safe, Feb 17</div></div>
      <div class="fig"><div class="v warn">2.4<small>weeks</small></div><div class="k">of work waiting on the CFO</div><div class="ft">11 hours · out Dec 8 to 12</div></div>
    </div>
    <p class="prev">${esc(f.previous.words)}</p>
    <div class="hero-actions"><a class="btn primary" href="#s1">See the late orders</a><a class="btn" href="#s3">See who is loaded</a><a class="btn" href="#s4">Try a what-if</a></div>
  </div><aside class="side band" aria-label="Do this first"><h3>Do this first</h3><div class="do"><b>${esc(f.first_action.title)}</b>${esc(f.first_action.body)}</div>
    <div class="side-row"><span class="k">If you do</span><span class="v"><s>7 → </s>8 of 9 on time</span><span class="why">From the what-if "The bookkeeper covers the CFO".</span></div>
    <div class="side-row"><span class="k">Orders it helps</span><span class="v">BO-1044, BO-1046</span></div>
    <div class="side-btn"><a class="btn" href="#s4">Open that run</a></div></aside></div></div>
  <div class="wrap"><div class="watch">${FORECAST.cautions.map((c, i) => `<div class="card ${c.tone === "info" ? "info" : ""}"><span class="eyebrow">Before you plan · ${i + 1}</span><h3>${esc(c.title)}</h3><p>${esc(c.body)}</p><a href="#">See the detail</a></div>`).join("")}</div>
  <section id="s1"><div class="s-head"><div><span class="eyebrow">Order by order</span><h2>Which orders will be late, and why?</h2><p>One row per open order, most likely late first. The bar ends on the likely finish date. The thin line runs on to the safe date.</p></div><div class="seg" role="group" aria-label="Show"><button aria-pressed="true">All 9</button><button aria-pressed="false">Late and at risk</button></div></div>
    <div class="card"><div class="legend"><span><i style="background:var(--tf-gain-fill)"></i>Done with room</span><span><i style="background:var(--tf-loss)"></i>May pass the due date</span><span><i style="background:var(--ba-headline);width:3px"></i>Due date</span><span>Thin line: to the safe date (9 in 10 runs)</span></div>
      ${axis}${rows}<div class="takeaway warn"><b>${esc(f.takeaways.jobs.lead)}</b> ${esc(f.takeaways.jobs.body)}</div><button class="table-toggle">Hide the table</button></div>
    <div class="card stack"><h3>When will each order be done?</h3><p class="sub">Give the customer the safe date when the order must not be late.</p><div style="overflow-x:auto"><table class="fin"><thead><tr><th>Order</th><th>Where it is now</th><th>Due</th><th>Likely done</th><th>Safe date</th><th>Chance late</th></tr></thead><tbody>${table}</tbody></table></div><p class="note">Working days. "Likely" is the middle of ${a.runs} test runs. "Safe" is the date 9 in 10 runs beat.</p></div></section>
  <section id="s2"><div class="s-head"><div><span class="eyebrow">The backlog</span><h2>When is today's backlog gone?</h2><p>How many of today's 9 orders are still open, week by week.</p></div></div>
    <div class="grid-a"><div class="card"><h3>How fast do the open orders clear?</h3><p class="sub">The line is the likely count. The band is the range across test runs.</p><div id="burn"></div><div class="takeaway"><b>${esc(f.takeaways.clears.lead)}</b> ${esc(f.takeaways.clears.body)}</div></div>
    <div class="card"><h3>The dates to plan on</h3><div class="kv" style="margin-top:14px"><div><div class="k">Last open order done, likely</div><div class="v">${day(f.clears.p50)} <small>in ${f.clears.working_days_p50} working days</small></div></div><div><div class="k">To be safe</div><div class="v">${day(f.clears.p90)} <small>in ${f.clears.working_days_p90} working days</small></div></div><div><div class="k">Half of them done by</div><div class="v">Jan 9</div></div><div><div class="k">Waiting on other people today</div><div class="v">3 <small>orders, at the maker or the customer</small></div></div></div></div></div></section>
  <section id="s3"><div class="s-head"><div><span class="eyebrow">Your people</span><h2>Who has the most work waiting?</h2><p>Hours of hands-on work in line for each role today, and how many weeks that is at the time they have.</p></div></div>
    <div class="card"><div class="ln-axis"><span></span><div><span>0</span><span>1 week</span><span>2 weeks</span><span>3 weeks</span><span>4</span></div><span></span></div>${lanes}<p class="note">${esc(f.waiting_outside.words)}</p><div class="takeaway warn"><b>${esc(f.takeaways.lanes.lead)}</b> ${esc(f.takeaways.lanes.body)}</div></div></section>
  <section id="s4"><div class="s-head"><div><span class="eyebrow">What-ifs</span><h2>What if something changes?</h2><p>Each card is the same forecast with one change. The numbers are against this run.</p></div><button class="btn">Try another change</button></div><div class="wi">${wi}</div></section>
  <section id="s5"><div class="s-head"><div><span class="eyebrow">Details</span><h2>How did we get these dates?</h2></div><button class="btn">Download the numbers (JSON)</button></div>
    <div class="grid-b"><div class="card"><h3>What went into this run</h3><div class="facts-grid" style="margin-top:10px"><div><div class="k">Setup</div><div class="v">Setup 3</div></div><div><div class="k">Numbers from</div><div class="v">${day(f.as_of)}</div></div><div><div class="k">What-if</div><div class="v">None</div></div><div><div class="k">Test runs</div><div class="v">${a.runs}</div></div><div><div class="k">Looks ahead</div><div class="v">${a.horizon_days} days</div></div><div><div class="k">Seed</div><div class="v">${a.seed}</div></div><div><div class="k">Open orders</div><div class="v">9</div></div><div><div class="k">People out</div><div class="v">1</div></div></div><p class="note">${esc(FORECAST.warnings[0])}</p></div>
    <div class="card"><h3>How the forecast works</h3><ul class="method" style="margin-top:10px">${a.method.map((m) => `<li>${esc(m)}</li>`).join("")}</ul></div></div></section></div>`);
}

/* ---------- 6. Setup editor ---------- */
function setupShell(view, main) {
  const S = WS.setup; const probs = S.issues.filter((i) => i.level === "problem");
  const diff = S.diff.map((d) => `<div class="chg ${d.problem ? "bad" : ""}"><span class="g">${esc(d.group)}</span><span class="w">${esc(d.words)}</span><button class="undo">Undo</button></div>`).join("");
  const issues = S.issues.map((i) => `<div class="issue ${i.level}" style="padding:10px 0"><span class="ic">${i.level === "problem" ? "!" : "i"}</span><div><div class="where"><b>${esc(i.group)}</b> · ${i.file} line ${i.line}</div><div class="words" style="font-size:14px">${esc(i.words)}</div><div class="fix" style="font-size:13px">${esc(i.fix)}</div></div></div>`).join("");
  const vers = S.versions.map((v) => `<div class="ver"><b>${v.label}${v.current ? ' <span class="tag pick">In use</span>' : ""}</b><a class="back" href="#">${v.current ? "" : "See what changed"}</a><small>${day(v.saved_at)} · ${esc(v.note)} · ${v.runs} runs</small></div>`).join("");
  const tabs = ["Your people", "Machines", "Helpers", "Steps", "Tables"];
  return shell("projects", "Projects<span class='sep'> / </span>Edit the setup", `
  <div class="wrap"><div class="ph" style="padding-bottom:16px"><div><a class="back" href="#">← ${esc(S.project.label)}</a><div style="margin-top:14px"><span class="eyebrow">Setup · ${esc(S.project.label)}</span></div><h1>Change how the work runs.</h1><p>You are editing a copy of ${S.based_on.label}. Saving makes <b style="color:var(--ba-headline)">${S.next_label}</b>. Runs you already made keep the setup they used.</p></div></div></div>
  <div class="secbar"><div class="wrap se-bar"><nav class="tabs" aria-label="Sections">${view === "form" ? tabs.map((t, i) => `<a href="#g${i}" ${i === 0 ? 'aria-current="true"' : ""}>${t}</a>`).join("") : `<a aria-current="true">twin.yaml</a><a>process-defaults.yaml</a>`}</nav>
    <div class="seg" role="group" aria-label="View"><button aria-pressed="${view === "form"}">Form</button><button aria-pressed="${view === "file"}">Edit the file</button></div></div></div>
  <div class="wrap"><div class="se"><div>${main}</div>
  <aside class="se-side" aria-label="Your changes">
    <div class="card"><h3>What changes in ${S.next_label}</h3><p class="sub" style="margin-bottom:6px">${S.diff.length} changes from ${S.based_on.label}. Kept as a draft until you save.</p>${diff}</div>
    <div class="card"><h3>Check</h3><p class="sub" style="margin-bottom:0"><b style="color:var(--tf-loss-text)">${probs.length} thing to fix</b> before you can save. 1 thing to know.</p>${issues}</div>
    <div class="card"><label class="field">What changed, and why (optional)<input class="in" value="Third setter. Agent on order entry."></label>
      <button class="btn primary big" style="margin-top:12px" disabled>Save as ${S.next_label}</button><p class="hint" style="margin-top:8px;text-align:center">Fix 1 thing to save. ${S.based_on.label} and its 5 runs stay as they are.</p>
      <button class="btn" style="margin-top:8px;width:100%;justify-content:center">Throw away the draft</button></div>
    <div class="card"><h3>Earlier setups</h3><div style="margin-top:8px">${vers}</div></div>
  </aside></div></div>`);
}
function fieldHtml(f) {
  const tri = Array.isArray(f.value); const cls = `${f.was !== undefined ? "changed" : ""} ${f.problem ? "bad" : ""}`; const dis = f.locked ? "disabled" : "";
  const lab = `<span class="lab">${esc(f.label)}${f.guess ? '<span class="tag guess">Guess</span>' : ""}</span>`;
  const unit = { dollars: "", share: "", people: "", count: "", choice: "" }[f.unit] ?? f.unit;
  const box = f.unit === "choice" ? `<div class="box"><select class="in" ${dis} aria-label="${esc(f.label)}"><option>${esc(f.value)}</option></select></div>`
    : tri ? `<div class="tri-lab"><span>low</span><span>likely</span><span>high</span></div><div class="box">${f.value.map((v, i) => `<input class="in s" aria-label="${esc(f.label)}, ${["low", "likely", "high"][i]}" value="${v}">`).join("")}<span class="u">${unit}</span></div>`
    : `<div class="box"><input class="in ${cls}" ${dis} aria-label="${esc(f.label)}" value="${esc(f.value)}"><span class="u">${unit}</span></div>`;
  return `<div class="fld">${lab}${box}${f.problem ? `<span class="err">${esc(f.problem)}</span>` : f.was !== undefined ? `<span class="was">was ${esc(f.was)}</span>` : ""}</div>`;
}
const KIND_WORD = { staff: "Your people", machine: "Machine", agent: "AI agent", outsourced: "Outside firm", overseas: "Overseas team", system: "Software" };
function setupEditor() {
  const S = WS.setup;
  const add = { roles: "Add a role", machines: "Add a machine", helpers: "Add a helper" };
  const groups = S.groups.map((g, gi) => `<div class="grp" id="g${gi}"><span>${g.label} · ${g.items.length}</span><button class="btn sm">${add[g.id]}</button></div>` + g.items.map((r) => {
    const touched = r.fields.some((f) => f.was !== undefined), broken = r.fields.some((f) => f.problem);
    return `<div class="res ${broken ? "broken" : touched ? "touched" : ""}"><div class="res-head"><h3>${esc(r.label)}</h3><span class="kind ${r.kind}">${KIND_WORD[r.kind]}</span><span class="used">Does ${r.used_by}</span></div>
      ${r.source ? `<div class="res-src">These numbers come from <b>${r.source}</b>. Replace the table to change them.</div>` : ""}<div class="flds">${r.fields.map(fieldHtml).join("")}</div></div>`; }).join("")).join("");
  const steps = S.steps.map((s) => `<div class="stp ${s.who_was ? "touched" : ""}"><div class="nm"><b>${esc(s.label)}</b><small>${s.with ? "With " + esc(s.with) : ""}${s.batch ? " · batch of " + s.batch : ""}</small></div>
    <div class="who"><select class="in ${s.who_was ? "changed" : ""}" aria-label="Who does ${esc(s.label)}"><option>${esc(s.who)} (${KIND_WORD[s.who_kind]})</option></select>${s.who_was ? `<span class="was" style="font:12px var(--ba-font-mono);color:var(--ba-link)">was ${esc(s.who_was)}</span>` : ""}</div>
    <div class="tri">${s.touch.map((v, i) => `<input class="in" aria-label="Hands-on minutes, ${["low", "likely", "high"][i]}" value="${v}">`).join("")}</div><input class="in" aria-label="Days waiting" value="${s.wait_days}"><input class="in" aria-label="Right the first time" value="${s.fpy}"></div>`).join("");
  const tables = S.tables.map((t) => `<div class="frow" style="grid-template-columns:minmax(0,1fr) 190px 78px;padding:10px 18px"><span class="path">${t.path.split("/")[1]}<span class="facts">${esc(t.facts)}</span></span><span><span class="kind ${t.feeds === "setup" ? "config" : "state"}">${t.feeds === "setup" ? "Part of the setup" : "Where things stand"}</span></span><span><button class="btn sm">Replace</button></span></div>`).join("");
  return setupShell("form", `${groups}
    <div class="grp" id="g3"><span>Steps · ${S.steps_total}</span><span class="hint" style="text-transform:none;letter-spacing:0;font-family:var(--ba-font-body)">To add, remove or reorder steps, edit the process map.</span></div>
    <div class="res"><div class="stp head"><span>Step</span><span class="who">Who does it</span><span>Hands-on minutes<br>low · likely · high</span><span>Days waiting</span><span>Right first time</span></div>${steps}<div style="padding:12px 18px;border-top:1px solid var(--ba-border)"><button class="btn sm">Show all ${S.steps_total} steps</button></div></div>
    <div class="grp" id="g4"><span>Tables · ${S.tables.length}</span><button class="btn sm">Add a table</button></div>
    <div class="res" style="padding:4px 0">${tables}<p class="hint" style="padding:10px 18px 12px;border-top:1px solid var(--ba-border)">A table that is part of the setup makes ${S.next_label} when you replace it. Open work and days off are new numbers, not a new setup.</p></div>`);
}
function setupFile() {
  const S = WS.setup; let n = 0;
  const lines = S.yaml.lines.map(([sg, text]) => { const del = sg === "-"; if (!del) n += 1; const cls = { "+": "add", "-": "del", "!": "err" }[sg] || "";
    return `<div class="cl ${cls}"><span class="no">${del ? "" : n}</span><span class="sg">${sg === " " ? "" : sg === "-" ? "−" : sg}</span><span>${esc(text)}</span></div>`; }).join("");
  return setupShell("file", `<div class="card"><div class="card-head"><div><h3>twin.yaml</h3><p class="sub">The same draft as the form. A change here shows in the form, and the other way round.</p></div><div class="seg" role="group" aria-label="Show"><button aria-pressed="true">With changes marked</button><button aria-pressed="false">Plain</button></div></div>
      <div class="legend"><span><i style="background:var(--ba-tint-strong);outline:1px solid var(--tf-gain-fill)"></i>+ New line</span><span><i style="background:none;outline:1px solid var(--tf-axis)"></i>− Line in ${S.based_on.label}, now gone</span><span><i style="background:var(--tf-loss)"></i>! Needs a fix</span></div>
      <div class="code" role="textbox" aria-multiline="true" aria-label="twin.yaml" tabindex="0">${lines}</div>
      <div class="takeaway warn"><b>Line 7: the share of the week must be between 0% and 100%.</b> <code>available: 1.2</code> means 120%. Did you mean <code>1.0</code>?</div>
      <p class="note">If the file cannot be read at all, the form is locked until the file is fixed. The message names the line.</p></div>`);
}

/* ---------- 7. Client portfolio in the workspace ---------- */
function portfolio() {
  const usd = (n) => "$" + Math.round(Math.abs(n)).toLocaleString("en-US"); const n1 = (n) => (Math.round(n * 10) / 10).toLocaleString("en-US");
  const C = WS.client, T = PF.totals, good = PF.processes.filter((p) => p.status === "ok"), top = PF.changes.slice(0, T.top_n);
  const dayWords = (d) => (Math.abs(d) < 0.05 ? "same speed" : n1(Math.abs(d)) + (Math.abs(d) === 1 ? " day" : " days") + (d < 0 ? " faster" : " slower"));
  const pc = {}; good.forEach((p, i) => { pc[p.id] = "p" + ((i % 6) + 1); });
  const fig = (v, sm, k, ft) => `<div class="fig"><div class="v">${v}<small>${sm}</small></div><div class="k">${k}</div><div class="ft">${ft}</div></div>`;
  const head = (e, q, hint) => `<div class="s-head"><div><span class="eyebrow">${e}</span><h2>${q}</h2>${hint ? `<p>${hint}</p>` : ""}</div></div>`;
  const max = PF.changes[0].gain_per_month;
  const changes = PF.changes.map((c) => { const e = c.escaped_per_100_delta; return `<div class="pf-row"><span class="rk">${c.rank}</span><div class="nm"><b>${esc(c.label)}</b><span>${esc(c.process_label)}</span></div><div class="track"><i style="width:${(c.gain_per_month / max) * 100}%"></i></div><div class="val" style="font-size:14px">${usd(c.gain_per_month)}<span style="color:var(--ba-meta);font-size:11.5px"> /mo</span></div>
    <div class="pills"><span class="pill g">${usd(c.cost_per_job_delta)} less per ${c.unit}</span><span class="pill ${c.lead_days_delta < -0.05 ? "g" : "n"}">${dayWords(c.lead_days_delta)}</span><span class="pill ${e > 0.05 ? "l" : "n"}">${e > 0.05 ? n1(e) + " more wrong in 100" : "same mistakes"}</span><span class="pill n">pays back in ${n1(c.payback_months)} mo</span><span>${usd(c.build_cost)} to set up · <a href="#">Open the run</a>${C.processes[c.process].stale ? ' · <b style="color:var(--tf-loss-text);font-weight:500">Out of date</b>' : ""}</span></div></div>`; }).join("");
  const rows = good.slice().sort((a, b) => b.cost_per_month - a.cost_per_month), pmax = rows[0].cost_per_month * 1.02;
  const procs = rows.map((p) => { const f = C.processes[p.id]; return `<div class="pr-row"><div class="nm"><a href="#">${esc(p.label)}</a><small>${p.jobs_per_month.toLocaleString("en-US")} a month · ${usd(p.cost_per_job)} per ${p.unit} · ${n1(p.lead_days_p50)} days</small><span class="fresh ${f.stale ? "stale" : ""}">${f.stale ? "Out of date. " + esc(f.stale) : `${f.setup} · run ${day(f.run_at)}`}</span></div>
    <div class="track"><div class="stackbar" style="width:${(p.cost_per_month / pmax) * 100}%">${PF.buckets.filter((b) => p.cost_by_bucket[b.id] > 0).map((b) => `<span class="b-${b.id}" style="flex:${p.cost_by_bucket[b.id]}"></span>`).join("")}</div></div><div class="val">${usd(p.cost_per_month)}${f.stale ? '<br><button class="btn sm" style="margin-top:4px">Run again</button>' : ""}</div></div>`; }).join("")
    + PF.processes.filter((p) => p.status !== "ok").map((p) => `<div class="pr-row failed"><div class="nm"><a href="#">${esc(p.label)}</a><small>Could not run</small></div><div class="fail">${esc(p.problem || PF.problems[0].words)}</div><div class="val"><button class="btn sm">Fix it</button></div></div>`).join("");
  const roles = PF.roles.slice().sort((a, b) => b.busy - a.busy).map((r) => `<div class="pr-row"><div class="nm"><a>${esc(r.label)}</a><small>${r.people} ${r.people === 1 ? "person" : "people"} · ${usd(r.cost_per_month)} a month</small></div>
    <div class="rolebar-wrap"><div class="rolebar" style="width:${Math.min(100, r.busy * 100)}%">${r.by_process.map((b) => `<span class="${pc[b.process]}" style="flex:${b.hours}"></span>`).join("")}</div><i class="lim"></i></div>
    <div class="val">${Math.round(r.hours_per_month)}<span style="color:var(--ba-meta)"> / ${r.hours_free_per_month} h</span><br><span class="pill ${r.busy >= 0.85 ? "l" : "n"}">${r.busy >= 0.9 ? "Full" : Math.round(r.busy * 100) + "% busy"}</span></div></div>`).join("");
  const tabs = ["Decision", "Top changes", "Each process", "People's hours", "Details"];
  return shell("projects", "Projects<span class='sep'> / </span>Acme, all processes", `
  <div class="wrap"><div class="runhead"><div><a class="back" href="#">← Projects</a><div class="facts"><span class="kind config">Client</span><span class="fact"><b>${C.label}</b></span><span class="fact"><b>${C.projects}</b> processes</span><span class="fact"><b>${C.ran}</b> counted</span><span class="fact"><b>${C.failed}</b> could not run</span><span class="fact" style="border-color:var(--tf-loss);color:var(--tf-loss-text)"><b style="color:inherit">${C.stale}</b> out of date</span></div></div>
    <div class="acts"><button class="btn primary">Run the ${C.stale} out of date again</button><button class="btn">Export HTML</button></div></div></div>
  <div class="secbar"><div class="wrap"><nav class="tabs" aria-label="Sections">${tabs.map((t, i) => `<a href="#p${i}" ${i === 0 ? 'aria-current="true"' : ""}>${t}</a>`).join("")}</nav></div></div>
  <div class="hero" id="p0"><div class="wrap hero-grid"><div><span class="eyebrow">Recommendation · all processes · ${esc(C.label)}</span><h1>${esc(PF.headline)}</h1>
    <p class="lede">Together they save about <b>${usd(T.gain_per_month_top)} a month</b>. Your ${good.length} processes cost <b>${usd(T.cost_per_month)} a month</b> to run today, in people time, fees and mistakes.</p>
    <div class="fig-row">${fig(usd(T.gain_per_month_top), "less", "a month, from three changes", `${usd(T.cost_per_month)} → ${usd(T.cost_per_month - T.gain_per_month_top)}`)}${fig(usd(Math.round((T.gain_per_month_top * 12) / 1000) * 1000), "", "a year, if months stay like this", "rounded to $1,000")}${fig(n1(T.build_cost_top / T.gain_per_month_top), "months", "to pay back", `${usd(T.build_cost_top)} to set up all three`)}${fig(T.hours_per_month.toLocaleString("en-US"), "hours", "of people time a month", "across " + PF.roles.length + " roles")}</div>
    <div class="hero-actions"><a class="btn primary" href="#p1">See the changes</a><a class="btn" href="#p2">See each process</a><a class="btn" href="#p3">See people's hours</a></div></div>
    <aside class="side cols3" aria-label="The three changes"><h3>The three changes</h3>${top.map((c) => `<div class="side-row"><span class="k"><b style="color:#fff;font-weight:500">${c.rank}. ${esc(c.label)}</b><br>${esc(c.process_label)}</span><span class="v">${usd(c.gain_per_month)} <s>a month</s></span><span class="why">Pays back in ${n1(c.payback_months)} months.</span></div>`).join("")}</aside></div></div>
  <div class="wrap"><div class="watch"><div class="card"><span class="eyebrow">Before you decide · 1</span><h3>Two processes are out of date.</h3><p>Their setup changed after the last run. The totals still use the old runs. Run them again to be sure.</p><a href="#p2">See which</a></div>${PF.cautions.slice(0, 2).map((c, i) => `<div class="card ${c.tone === "info" ? "info" : ""}"><span class="eyebrow">Before you decide · ${i + 2}</span><h3>${esc(c.title)}</h3><p>${esc(c.body)}</p></div>`).join("")}</div>
  <section id="p1">${head("Top changes", "Which changes are worth the most money?", "The best change from each process, biggest saving first. Open a run to see why it won.")}<div class="card">${changes}<div class="takeaway"><b>${esc(PF.takeaways.changes.lead)}</b> ${esc(PF.takeaways.changes.body)}</div></div></section>
  <section id="p2">${head("Each process", "What does each process cost a month?", "People time, fees and mistakes. Click a process to open its project.")}<div class="card"><div class="legend">${PF.buckets.filter((b) => good.some((p) => p.cost_by_bucket[b.id] > 0)).map((b) => `<span><i class="b-${b.id}"></i>${b.label}</span>`).join("")}</div>${procs}<div class="takeaway"><b>${esc(PF.takeaways.processes.lead)}</b> ${esc(PF.takeaways.processes.body)}</div></div></section>
  <section id="p3">${head("People's hours", "Where do each role's hours go?", "Hours a month on these processes, out of the hours each role has for them. The line marks 90%, where work starts to pile up.")}<div class="card"><div class="legend">${good.map((p) => `<span><i class="${pc[p.id]}"></i>${esc(p.label)}</span>`).join("")}</div>${roles}<div class="takeaway warn"><b>${esc(PF.takeaways.roles.lead)}</b> ${esc(PF.takeaways.roles.body)}</div></div></section>
  <section id="p4">${head("Details", "What is in these numbers, and what is not?")}<div class="grid-b"><div class="card"><h3>How we added it up</h3><ul class="method" style="margin-top:10px"><li>${esc(C.made_from)}</li>${PF.about.method.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div><div class="card" style="border-left:3px solid var(--tf-loss)"><h3>What could not run</h3>${PF.problems.map((p) => `<p style="margin-top:10px;font-size:14px"><b style="color:var(--ba-headline)">${esc(PF.processes.find((x) => x.id === p.process).label)}.</b> ${esc(p.words)}</p>`).join("")}<button class="btn sm" style="margin-top:12px">Open the project</button></div></div></section></div>`);
}

function burnChart() {
  const el = document.getElementById("burn"); if (!el) return;
  const f = FORECAST.forecast; const W = el.clientWidth, H = 244, L = 30, R = 14, T = 28, B = 28;
  const t0 = Date.parse(f.as_of), t1 = Date.parse("2027-02-23");
  const X = (iso) => L + ((Date.parse(iso) - t0) / (t1 - t0)) * (W - L - R), Y = (n) => T + (1 - n / 9) * (H - T - B);
  const step = (key) => { let d = "", prev = null; f.burn.forEach((p) => { const y = Y(p.open[key]); d += prev == null ? `M${X(p.date)},${y}` : `H${X(p.date)}V${y}`; prev = y; }); return d + `H${W - R}`; };
  const hi = step("high"); let lo = ""; const pts = f.burn.slice().reverse(); let py = Y(0); lo += `L${W - R},${py}`; pts.forEach((p, i) => { lo += `H${X(p.date)}V${Y(i + 1 < pts.length ? pts[i + 1].open.low : p.open.low)}`; });
  const grid = [0, 3, 6, 9].map((n) => `<line x1="${L}" x2="${W - R}" y1="${Y(n)}" y2="${Y(n)}" stroke="var(--tf-grid)"/><text class="m" x="${L - 8}" y="${Y(n) + 4}" text-anchor="end">${n}</text>`).join("");
  const xt = ["2026-12-01", "2026-12-15", "2027-01-01", "2027-01-15", "2027-02-01", "2027-02-15"].map((d, i) => `<text class="m" x="${X(d)}" y="${H - 8}" text-anchor="${i ? "middle" : "start"}">${i ? day(d) : "Today"}</text>`).join("");
  const c50 = X(f.clears.p50), c90 = X(f.clears.p90);
  el.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="Open orders fall from 9 today to 0 by ${day(f.clears.p50)}, or by ${day(f.clears.p90)} to be safe.">${grid}
    <path d="${hi}${lo}Z" fill="var(--ba-tint-strong)"/><path d="${step("mean")}" fill="none" stroke="var(--tf-pick)" stroke-width="2.25"/>
    <line x1="${c50}" x2="${c50}" y1="${Y(4.6)}" y2="${Y(0)}" stroke="var(--ba-headline)" stroke-dasharray="3 3"/><text class="strong" x="${c50 - 6}" y="${Y(4.6) - 16}" text-anchor="end">Likely gone</text><text class="m" x="${c50 - 6}" y="${Y(4.6) - 2}" text-anchor="end">${day(f.clears.p50)}</text>
    <line x1="${c90}" x2="${c90}" y1="${Y(2.4)}" y2="${Y(0)}" stroke="var(--tf-today)" stroke-dasharray="3 3"/><text x="${c90 + 5}" y="${Y(2.4) - 16}" text-anchor="start">Safe</text><text class="m" x="${c90 + 5}" y="${Y(2.4) - 2}">${day(f.clears.p90)}</text>
    <circle cx="${X(f.as_of)}" cy="${Y(9)}" r="4" fill="var(--tf-pick)"/><text class="strong" x="${X(f.as_of) - 4}" y="${Y(9) - 10}">9 open today</text>${xt}</svg>`;
}

document.getElementById("app").innerHTML = { projects, "run-panel": runPanel, history, compare, forecast, "setup-editor": setupEditor, "setup-file": setupFile, portfolio }[SCREEN]();
burnChart();

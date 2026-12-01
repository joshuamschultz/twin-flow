import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import {
  axisPos,
  axisTicks,
  dayRange,
  fmtDay,
  fmtDayYear,
  halfDoneBy,
  workingDaysLate,
} from "../../src/process/forecast/dates";
import { weekTicks } from "../../src/process/forecast/BacklogBars";
import { countAxis } from "../../src/process/forecast/BurnDown";
import { ForecastDetails } from "../../src/process/forecast/ForecastDetails";
import { ForecastHero } from "../../src/process/forecast/ForecastHero";
import { heroFigures, heroState } from "../../src/process/forecast/hero";
import type { ForecastResults } from "../../src/process/forecast/types";
import {
  whatIfPills,
  WhatIfSection,
} from "../../src/process/forecast/WhatIfCards";

const load = (): ForecastResults =>
  JSON.parse(
    readFileSync(
      new URL(
        "../../../docs/design/workspace-process/example.forecast.json",
        import.meta.url,
      ),
      "utf8",
    ),
  );
const text = (html: string) =>
  html
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();

describe("forecast dates", () => {
  it("formats a day as 'Dec 9' and with the year", () => {
    expect(fmtDay("2026-12-09")).toBe("Dec 9");
    expect(fmtDay("2027-02-17")).toBe("Feb 17");
    expect(fmtDayYear("2026-12-01")).toBe("Dec 1, 2026");
  });

  it("says a range in one month once and across months twice", () => {
    expect(dayRange("2026-12-08", "2026-12-12")).toBe("Dec 8 to 12");
    expect(dayRange("2026-12-29", "2027-01-02")).toBe("Dec 29 to Jan 2");
    expect(dayRange("2026-12-08", "2026-12-08")).toBe("Dec 8");
  });

  it("places a date on the axis from start to end, kept inside", () => {
    expect(axisPos("2026-12-01", "2026-12-01", "2026-12-31")).toBe(0);
    expect(axisPos("2026-12-31", "2026-12-01", "2026-12-31")).toBe(1);
    expect(axisPos("2026-12-16", "2026-12-01", "2026-12-31")).toBeCloseTo(0.5);
    expect(axisPos("2027-03-01", "2026-12-01", "2026-12-31")).toBe(1);
    expect(axisPos("2026-11-01", "2026-12-01", "2026-12-31")).toBe(0);
  });

  it("ticks: Today, then the 1st and 15th of each month inside the axis", () => {
    expect(axisTicks("2026-12-01", "2027-02-23").map((t) => t.label)).toEqual([
      "Today",
      "Dec 15",
      "Jan 1",
      "Jan 15",
      "Feb 1",
      "Feb 15",
    ]);
  });

  it("ticks: a long axis keeps only the 1st of each month", () => {
    const labels = axisTicks("2026-12-01", "2027-06-30").map((t) => t.label);
    expect(labels).toEqual([
      "Today",
      "Jan 1",
      "Feb 1",
      "Mar 1",
      "Apr 1",
      "May 1",
      "Jun 1",
    ]);
  });

  it("ticks: a tick too close to Today is left out", () => {
    const labels = axisTicks("2026-12-13", "2027-02-23").map((t) => t.label);
    expect(labels[0]).toBe("Today");
    expect(labels).not.toContain("Dec 15");
  });

  it("half done by: the first day half of today's units are done", () => {
    const f = load().forecast!;
    expect(halfDoneBy(f.burn)).toBe("2027-01-09");
  });

  it("days late reads in whole days with the right word", () => {
    expect(workingDaysLate(4)).toBe("4 days late");
    expect(workingDaysLate(1)).toBe("1 day late");
    expect(workingDaysLate(0)).toBeNull();
  });
});

describe("forecast hero", () => {
  it("the example: 7 of 9, 2 likely late, Feb 9, 2.4 weeks on the CFO", () => {
    const m = load();
    const f = m.forecast!;
    expect(heroState(f)).toBe("normal");
    const figs = heroFigures(f, m.about.process.units);
    expect(figs.map((x) => [x.value, x.small ?? "", x.label, x.foot])).toEqual([
      ["7", "of 9", "done on time", "likely 6 to 7"],
      ["2", "likely late", "and 2 more at risk", "worst: 4 days late"],
      ["Feb 9", "", "today's backlog is gone", "to be safe, Feb 17"],
      [
        "2.4",
        "weeks",
        "of work waiting on the CFO",
        "11 hours · out Dec 8 to 12",
      ],
    ]);
    expect(figs[1].warn).toBe(true);
    expect(figs[3].warn).toBe(true);
  });

  it("the headline and lede come from the data", () => {
    const m = load();
    const html = renderToStaticMarkup(<ForecastHero model={m} />);
    const t = text(html);
    expect(t).toContain("7 of 9 open orders should finish on time.");
    expect(t).toContain(m.forecast!.sentence);
    expect(t).toContain("Forecast · Blanket orders · as of Dec 1, 2026");
    expect(t).toContain(m.forecast!.previous!.words);
    expect(t).toContain("Cover the CFO's work on Dec 8 to 12.");
    expect(t).toContain("BO-1044, BO-1046");
  });

  it("every order on time: the headline from the data, no warn on late", () => {
    const m = load();
    const f = m.forecast!;
    f.headline = "All 9 open orders should finish on time.";
    f.late = { likely: 0, at_risk: 0, worst_job: null, worst_days: 0 };
    f.on_time.count = { mean: 9, low: 9, high: 9 };
    f.first_action = null;
    expect(heroState(f)).toBe("all_on_time");
    const figs = heroFigures(f, "orders");
    expect(figs[0].value).toBe("9");
    expect(figs[0].foot).toBe("likely 9");
    expect(figs[1].warn).toBe(false);
    expect(figs[1].foot).toBe("none late");
    const t = text(renderToStaticMarkup(<ForecastHero model={m} />));
    expect(t).toContain("All 9 open orders should finish on time.");
    expect(t).toContain("Nothing to do. Every open order has room.");
  });

  it("no due dates: figure 1 is the count of open units and no late figure", () => {
    const m = load();
    const f = m.forecast!;
    f.headline =
      "Your open orders have no due dates. Here is when each one will be done.";
    f.on_time = {
      count: { mean: 0, low: 0, high: 0 },
      of: 9,
      with_due_date: 0,
      pct: { mean: 0, low: 0, high: 0 },
    };
    f.late = { likely: 0, at_risk: 0, worst_job: null, worst_days: 0 };
    expect(heroState(f)).toBe("no_due_dates");
    const figs = heroFigures(f, "orders");
    expect(figs[0]).toMatchObject({ value: "9", label: "open orders" });
    expect(figs.map((x) => x.label)).not.toContain("and 0 more at risk");
    expect(figs).toHaveLength(3);
    const t = text(renderToStaticMarkup(<ForecastHero model={m} />));
    expect(t).toContain(f.headline);
  });

  it("backlog not gone in the window: 'After Feb 23' and look further ahead", () => {
    const m = load();
    const f = m.forecast!;
    f.clears = {
      p50: null,
      p90: null,
      working_days_p50: null,
      working_days_p90: null,
      inside_horizon: false,
      words: "Not all of today's orders are done by Feb 23.",
    };
    const fig = heroFigures(f, "orders")[2];
    expect(fig.value).toBe("After Feb 23");
    expect(fig.foot).toBe("look further ahead to see the date");
  });

  it("a run with a what-if shows the gap to the no-change run", () => {
    const m = load();
    const f = m.forecast!;
    f.vs_no_change = {
      run_id: "r-0112",
      on_time_count: 6,
      likely_late: 3,
      clears_days: 48,
      words: "1 more order on time than with no change.",
    };
    const figs = heroFigures(f, "orders");
    expect(figs[0].foot).toBe("1 more than with no change");
    expect(figs[1].foot).toBe("1 fewer than with no change");
    expect(figs[2].foot).toBe("same day as with no change");
    const t = text(renderToStaticMarkup(<ForecastHero model={m} />));
    expect(t).toContain("1 more order on time than with no change.");
    expect(t).not.toContain(f.previous!.words);
  });
});

describe("forecast lower sections", () => {
  it("what-if pills say the gap to this run in words, with a tone", () => {
    const f = load().forecast!;
    expect(whatIfPills(f.what_ifs[0])).toEqual([
      { tone: "g", words: "1 more on time" },
      { tone: "n", words: "clears the same day" },
    ]);
    expect(whatIfPills(f.what_ifs[1])).toEqual([
      { tone: "l", words: "2 fewer on time" },
      { tone: "l", words: "clears 6 days later" },
    ]);
    expect(whatIfPills(f.what_ifs[2])).toEqual([]);
  });

  it("burn-down count axis ends on today's count when it is small", () => {
    expect(countAxis(9).ticks).toEqual([0, 3, 6, 9]);
    expect(countAxis(2).ticks).toEqual([0, 1, 2, 3]);
    expect(countAxis(40).ticks.at(-1)).toBeGreaterThanOrEqual(40);
  });

  it("backlog axis: whole weeks to at least 4", () => {
    expect(weekTicks(2.4)).toEqual([0, 1, 2, 3, 4]);
    expect(weekTicks(5.2)).toEqual([0, 1, 2, 3, 4, 5, 6]);
  });

  it("details list the run's inputs", () => {
    const m = load();
    const t = text(renderToStaticMarkup(<ForecastDetails model={m} />));
    for (const want of [
      "Setup Setup 3",
      "Numbers from Dec 1",
      "What-if None",
      "Test runs 30",
      "Looks ahead 60 days",
      "Seed 7",
      "Open orders 9",
      "People out 1",
      "4 open orders had no hours left. We used the share done.",
      "Download the numbers (JSON)",
    ])
      expect(t).toContain(want);
  });

  it("what-if cards: open and compare only with links, run it for one not run", () => {
    const m = load();
    const none = text(renderToStaticMarkup(<WhatIfSection model={m} />));
    expect(none).toContain("8 of 9 on time");
    expect(none).toContain("Not run on these numbers yet.");
    expect(none).not.toContain("Compare");
    const html = renderToStaticMarkup(
      <WhatIfSection
        model={m}
        links={{
          run: (id) => `?page=run-result&id=${id}`,
          compare: (id) => `?page=compare&ids=r-0116,${id}`,
          newRun: (o) => `?page=new-run&whatif=${o.whatif ?? ""}`,
        }}
      />,
    );
    expect(html).toContain('href="?page=run-result&amp;id=r-0113"');
    expect(html).toContain('href="?page=compare&amp;ids=r-0116,r-0114"');
    expect(html).toContain('href="?page=new-run&amp;whatif=two-engineers"');
    expect(text(html)).toContain("Try another change");
  });
});

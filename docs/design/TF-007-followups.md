# TF-007 follow-ups

Open items found during the TF-007 build, merged 2026-12-02. Each needs a failing test first.

## Bugs
- Forecast due dates show one working day late.
- The "Run looked at N days" note can print up to 3 times.
- The volume sweep names the lathe, not the busier mill, as the first role to fill up (valve-cell example).
- The verdict gives no money value to a faster lead time, so a faster option with the same cost does not win.
- `process check` warns on unknown keys now; confirm the same for state.yaml and what-if files.
- Only planning routes check user scopes; other workspace routes only check sign-in.

## Docs and examples
- Not written: `examples/process-twin/order-to-cash/README.md`, `docs/how-to/test-an-agent.md`, `docs/how-to/test-outsourced-or-overseas.md`; `process try` has no guide (listed in PROCESS_NO_GUIDE).
- Unfinished examples kept outside the repo (spec folder `unfinished/`): purchasing-and-receiving (what-if never beats today), field-service and inventory-count (a role is overloaded; notes not written), and `examples/process-twin/README.md`.
- The integration test for examples does not cover order-to-cash or valve-cell.
- README "Three domains in the integrated alpha" is out of date (now process and make-to-stock too).
- `docs/enterprise/AGENT-GUIDE.md` says 44 MCP tools; there are 45.
- `examples/scheduling/README.md` shows an old request format.
- `docs/cli.md` calls the backup a `.tar`; it is a zip.
- `docs/enterprise-build-playbook.md:134` has a wrong `scenario import` call; design docs mention `twinflow process serve`, which does not exist.
- Quick start `improve` is slow: use fewer runs in the README example.

## Client data
- Western Spring floor canvases have one placeholder operator; real headcounts are needed.
- The old top-level Distinctive Foods canvas runs as a 24th process and may duplicate another.

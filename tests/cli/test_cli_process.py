"""`twinflow process ...` on the one project folder (TF-007 T-286, REQ-253)."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import pytest

from twinflow.cli.main import main

FIXTURES = Path(__file__).parents[1] / "process" / "fixtures"
PROJECT = FIXTURES / "project"
FAST = ["--runs", "2", "--seed", "7"]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    target = tmp_path / "blanket-orders"
    shutil.copytree(PROJECT, target)
    return target


def _runs(folder: Path) -> list[Path]:
    return sorted((folder / "runs").iterdir())


def test_every_command_has_help(capsys: pytest.CaptureFixture[str]) -> None:
    for name in ("new", "init", "check", "run", "compare", "try", "sweep", "portfolio"):
        assert main(["process", name, "--help"]) == 0
        assert "usage: twinflow process " + name in capsys.readouterr().out


def test_unknown_question_is_a_usage_error(project: Path) -> None:
    assert main(["process", "run", str(project), "--question", "guess"]) == 2


def test_check_says_ready_first(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["process", "check", str(project)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Ready to run. Office process, counted in orders.")
    assert "What-ifs: cfo-out, second-engineer" in out


def test_check_names_the_problem_and_exits_1(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "process.json").unlink()
    assert main(["process", "check", str(project)]) == 1
    out = capsys.readouterr().out
    assert out.startswith("1 problem to fix first.") and "process.json" in out


def test_run_writes_results_and_report(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["process", "run", str(project), "--question", "analysis", "--days", "30", *FAST])
    assert code == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("One ") and "Cost per order: $" in out
    (run,) = _runs(project)
    assert run.name.endswith("-analysis")
    doc = json.loads((run / "process-results.json").read_text())
    assert doc["request"] == "analysis" and doc["metrics"]["cost_per_job"] > 0
    page = (run / "report.html").read_text()
    assert "/*__TWINFLOW_DATA__*/" not in page and '"request":"analysis"' in page
    assert "<title>Blanket orders" in page


def test_forecast_runs_each_whatif_or_stacks_them(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["process", "run", str(project), "--question", "forecast", *FAST]
    whatifs = ["--whatif", "whatifs/cfo-out.yaml", "--whatif", "whatifs/second-engineer.yaml"]
    assert main([*args, *whatifs]) == 0
    assert [r.name.split("-forecast-")[1] for r in _runs(project)] == [
        "cfo-out",
        "second-engineer",
    ]
    assert main([*args, *whatifs, "--together"]) == 0
    stacked = [r for r in _runs(project) if r.name.endswith("cfo-out+second-engineer")]
    assert len(stacked) == 1
    doc = json.loads((stacked[0] / "process-results.json").read_text())
    assert doc["inputs"]["state"]["as_of"] and doc["metrics"]["on_time_of"] == 4
    assert "[cfo-out]" in capsys.readouterr().out


def test_bad_whatif_path_says_where(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (project / "whatifs" / "bad.yaml").write_text("changes:\n  steps[nope].fpy: 0.5\n")
    code = main(
        ["process", "run", str(project), "--question", "analysis", "--whatif", "whatifs/bad.yaml"]
    )
    assert code == 1
    err = capsys.readouterr().err
    assert "problem" in err and "nope" in err


def test_compare_puts_runs_side_by_side(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for question in ("analysis", "improve"):
        main(["process", "run", str(project), "--question", question, "--days", "30", *FAST])
    capsys.readouterr()
    runs = [str(r) for r in _runs(project)]
    assert main(["process", "compare", *runs]) == 0
    out = capsys.readouterr().out
    assert "costs the least" in out.splitlines()[0]
    assert "Gain a month" in out and "Cost each" in out
    assert main(["process", "compare", runs[0]]) == 1


def test_try_gives_a_step_to_a_resource(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        ["process", "try", str(project), "--set", "quote=agent:order_agent", "--days", "30", *FAST]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "The change: $" in out
    (run,) = _runs(project)
    doc = json.loads((run / "process-results.json").read_text())
    assert [s["id"] for s in doc["scenarios"]] == ["today", "try"]
    assert doc["inputs"]["project"]["id"] == "blanket-orders"
    assert not (project / "twin.yaml").read_text().count("Try quote")


def test_try_with_a_wrong_step_exits_1(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["process", "try", str(project), "--set", "quotee=order_agent", *FAST]) == 1
    assert '"quotee" is not a step' in capsys.readouterr().err
    assert main(["process", "try", str(project), "--set", "quote", *FAST]) == 1


def test_sweep_volume_and_errors(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["process", "sweep", str(project), "--volume", *FAST]) == 0
    out = capsys.readouterr().out
    assert "times today" in out.splitlines()[0]
    assert main(["process", "sweep", str(project), "--errors", *FAST]) == 0
    out = capsys.readouterr().out
    assert "helper step" in out.splitlines()[0] and "order_agent" in out
    kinds = [json.loads((r / "sweep.json").read_text())["kind"] for r in _runs(project)]
    assert sorted(kinds) == ["errors", "volume"]


def test_new_from_a_steps_table(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "fill-orders"
    table = FIXTURES / "steps-table.csv"
    assert main(["process", "new", str(target), "--steps", str(table)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Made Fill orders: 6 steps.") and "guesses" in out
    assert (target / "process.json").is_file() and (target / "twin.yaml").is_file()
    assert main(["process", "new", str(target), "--steps", str(table)]) == 1


def test_new_asks_plain_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    replies = "Fix a pump\nA call\nPump runs\n30\nTake the call | Office | 10 | 0\n"
    replies += "Fix it | Tech | 120 | 1\n\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(replies))
    target = tmp_path / "pumps"
    assert main(["process", "new", str(target), "--ask"]) == 0
    canvas = json.loads((target / "process.json").read_text())
    assert canvas["process"]["name"] == "Fix a pump"
    assert canvas["economics"]["jobs_per_month"] == 30
    assert "Made Fix a pump: 2 steps." in capsys.readouterr().out


def test_init_writes_twin_yaml_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "canvas"
    folder.mkdir()
    shutil.copy(PROJECT / "process.json", folder)
    assert main(["process", "init", str(folder)]) == 0
    assert (folder / "twin.yaml").read_text().startswith("# twin.yaml")
    assert main(["process", "init", str(folder)]) == 1
    assert "--force" in capsys.readouterr().err
    assert main(["process", "init", str(folder), "--force"]) == 0
    assert main(["process", "init", str(tmp_path / "missing")]) == 1


def test_portfolio_rolls_up_a_client(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from tests.process.test_process_portfolio_run import two_process_client

    client = two_process_client(tmp_path)
    assert main(["process", "portfolio", str(client), "--days", "30", *FAST]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith(("Start with", "Keep every process"))
    assert (client / "twin" / "portfolio.html").is_file()
    assert main(["process", "portfolio", str(tmp_path / "empty-client")]) == 1


def test_optimize_writes_the_pick_and_says_it_first(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "process-defaults.yaml").write_text(
        "optimize:\n  screen_replications: 2\n  race_top: 2\n  race_replications: 2\n"
    )
    assert main(["process", "optimize", str(project), "--budget", "3", "--seed", "7"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(("Use ", "Keep today")) and "Tried 3 mixes (greedy)" in out
    (run,) = _runs(project)
    assert run.name.endswith("-optimize")
    doc = json.loads((run / "optimize.json").read_text())
    assert doc["runs_used"] == 3 and doc["headline"] == out.splitlines()[0]
    if doc["twin_yaml"]:
        assert "- {id: optimized" in (run / "scenario.yaml").read_text()
    assert main(["process", "optimize", str(project), "--budget", "0"]) == 1

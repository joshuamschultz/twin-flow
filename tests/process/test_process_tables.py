"""One table reader for CSV, JSON, and Excel (TF-007 T-304)."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

from twinflow.process.start import canvas_from_steps_table
from twinflow.process.tables import TABLE_KINDS, TableError, read_table

TABLES = Path(__file__).parent / "fixtures" / "tables"
STEPS = Path(__file__).parent / "fixtures" / "steps-table.csv"


def _excel_cell(text: str) -> Any:
    """What a person would type into Excel: dates and numbers are real cells."""
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return dt.datetime.fromisoformat(text)
    if re.fullmatch(r"-?\d+(\.\d+)?", text):
        return float(text)
    return text


def _xlsx_from_csv(csv_path: Path, target: Path) -> Path:
    lines = [line.split(",") for line in csv_path.read_text().splitlines()]
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = "Data"
    first.append(lines[0])
    for row in lines[1:]:
        first.append([_excel_cell(c) for c in row])
    book.save(target)
    return target


@pytest.mark.parametrize("kind", ["open_jobs", "labor"])
def test_same_content_in_csv_json_and_xlsx_gives_equal_rows(kind: str, tmp_path: Path) -> None:
    csv_rows = read_table(TABLES / f"{kind}.csv", kind)
    json_rows = read_table(TABLES / f"{kind}.json", kind)
    xlsx_rows = read_table(_xlsx_from_csv(TABLES / f"{kind}.csv", tmp_path / f"{kind}.xlsx"), kind)
    assert len(csv_rows) >= 3
    assert csv_rows == json_rows == xlsx_rows


def test_open_jobs_are_typed() -> None:
    rows = read_table(TABLES / "open_jobs.csv", "open_jobs")
    first, second, _, fourth = rows
    assert first["job_id"] == "J-1"
    assert first["left_hours"] == 2.5
    assert first["due_date"] == dt.date(2026, 12, 5)
    assert first["priority"] == 1 and first["won"] is True and first["qty"] == 10
    assert second["done_share"] == pytest.approx(0.6) and second["won"] is False
    assert fourth["done_share"] == pytest.approx(0.9)
    assert first["done_share"] is None


def test_percent_accepts_90_and_90_percent_and_point_nine() -> None:
    rows = read_table(TABLES / "labor.csv", "labor")
    assert [r["available"] for r in rows] == [pytest.approx(0.9), 0.5, 1.0]


def test_json_can_be_a_plain_list_or_rows_object() -> None:
    plain = read_table(TABLES / "labor.json", "labor")
    assert plain[0]["person"] == "Ana"
    wrapped = read_table(TABLES / "open_jobs.json", "open_jobs")
    assert wrapped[0]["job_id"] == "J-1"


def test_headers_ignore_case_spaces_and_underscores(tmp_path: Path) -> None:
    path = tmp_path / "jobs.csv"
    path.write_text("Job ID,STEP,Left Hours\nJ-9,Ship it,3\n")
    assert read_table(path, "open_jobs")[0]["left_hours"] == 3.0
    assert read_table(path, "open_jobs")[0]["job_id"] == "J-9"


def test_plant_column_name_work_order_id_is_read_as_job_id(tmp_path: Path) -> None:
    path = tmp_path / "orders.csv"
    path.write_text("work_order_id,step,left_hours,due_date\nWO-1,Ship it,2,2026-12-01\n")
    assert read_table(path, "open_jobs")[0]["job_id"] == "WO-1"


def test_xlsx_sheet_pick_with_hash(tmp_path: Path) -> None:
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = "Notes"
    first.append(["nothing", "here"])
    second = book.create_sheet("Jobs")
    second.append(["job_id", "step", "left_hours"])
    second.append(["J-5", "Ship it", 4])
    path = tmp_path / "plan.xlsx"
    book.save(path)
    rows = read_table(f"{path}#Jobs", "open_jobs")
    assert rows[0]["job_id"] == "J-5" and rows[0]["left_hours"] == 4.0
    with pytest.raises(TableError, match='no sheet named "Nope"'):
        read_table(f"{path}#Nope", "open_jobs")


def test_every_problem_is_listed_with_file_row_and_column(tmp_path: Path) -> None:
    path = tmp_path / "jobs.csv"
    path.write_text(
        "job_id,step,left_hours,due_date,priority,won\n"
        "J-1,Ship it,lots,2026-12-01,1,yes\n"
        "J-2,Ship it,2,31/12/2026,x,maybe\n"
        ",Ship it,2,2026-12-02,1,no\n"
    )
    with pytest.raises(TableError) as caught:
        read_table(path, "open_jobs")
    lines = caught.value.problems
    assert len(lines) == 5
    assert lines[0].startswith('jobs.csv, row 2, column "left_hours": ')
    assert 'jobs.csv, row 3, column "due_date": ' in "\n".join(lines)
    assert 'row 3, column "priority"' in str(caught.value)
    assert 'row 3, column "won"' in str(caught.value)
    assert 'row 4, column "job_id"' in str(caught.value)


def test_missing_required_column_is_a_row_1_problem(tmp_path: Path) -> None:
    path = tmp_path / "jobs.csv"
    path.write_text("job_id,left_hours\nJ-1,2\n")
    with pytest.raises(TableError, match=r'jobs.csv, row 1, column "step"'):
        read_table(path, "open_jobs")


def test_open_job_needs_work_left_or_share_done(tmp_path: Path) -> None:
    path = tmp_path / "jobs.csv"
    path.write_text("job_id,step,left_hours,done_share\nJ-1,Ship it,,\n")
    with pytest.raises(TableError, match=r'row 2, column "left_hours".*done_share'):
        read_table(path, "open_jobs")


def test_share_above_100_percent_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "labor.csv"
    path.write_text("person,lane,available\nAna,Sales,150\n")
    with pytest.raises(TableError, match=r'row 2, column "available"'):
        read_table(path, "labor")


def test_missing_file_and_unknown_extension_are_plain(tmp_path: Path) -> None:
    with pytest.raises(TableError, match="cannot find"):
        read_table(tmp_path / "nope.csv", "labor")
    bad = tmp_path / "labor.txt"
    bad.write_text("x")
    with pytest.raises(TableError, match="CSV, JSON, or XLSX"):
        read_table(bad, "labor")


def test_unknown_kind_is_refused() -> None:
    with pytest.raises(TableError, match="not a table kind"):
        read_table(TABLES / "labor.csv", "nonsense")


def test_resources_read_per_kind_fields(tmp_path: Path) -> None:
    path = tmp_path / "resources.csv"
    path.write_text(
        "resource_id,kind,rate,people,error_rate,turnaround,cost_per_run,review\n"
        "sales,staff,60,2,,,,\n"
        "legal,outsourced,,,3%,1-2-5,,\n"
        "bot,agent,,,,,0.3,sample\n"
    )
    staff, outside, bot = read_table(path, "resources")
    assert staff["people"] == 2.0 and staff["rate"] == 60.0
    assert outside["error_rate"] == pytest.approx(0.03)
    assert outside["turnaround"] == (1.0, 2.0, 5.0)
    assert bot["review"] == "sample" and bot["cost_per_run"] == 0.3


def test_resource_field_must_fit_its_kind(tmp_path: Path) -> None:
    path = tmp_path / "resources.csv"
    path.write_text("resource_id,kind,cost_per_run\nsales,staff,0.3\n")
    with pytest.raises(TableError, match=r'row 2, column "cost_per_run".*staff'):
        read_table(path, "resources")


def test_calendar_exceptions_read_dates_and_who(tmp_path: Path) -> None:
    path = tmp_path / "cal.csv"
    path.write_text("who,who_kind,from,to,reason\nAna,person,2026-12-24,2026-12-26,holiday\n")
    row = read_table(path, "calendar_exceptions")[0]
    assert row["from"] == dt.date(2026, 12, 24) and row["to"] == dt.date(2026, 12, 26)
    assert row["who_kind"] == "person"
    path.write_text("who,who_kind,from,to\nAna,boss,2026-12-26,2026-12-24\n")
    with pytest.raises(TableError) as caught:
        read_table(path, "calendar_exceptions")
    assert 'column "who_kind"' in str(caught.value) and 'column "to"' in str(caught.value)


def test_steps_table_reads_the_same_in_every_format(tmp_path: Path) -> None:
    csv_rows = read_table(STEPS, "steps")
    xlsx_rows = read_table(_xlsx_from_csv(STEPS, tmp_path / "steps.xlsx"), "steps")
    assert [r["step"] for r in csv_rows] == [r["step"] for r in xlsx_rows]
    assert csv_rows[1]["minutes"] == "5-10-30" == xlsx_rows[1]["minutes"]
    assert csv_rows[2]["minutes"] == xlsx_rows[2]["minutes"] == "15"


def test_start_reads_its_steps_table_through_the_reader(tmp_path: Path) -> None:
    from_csv = canvas_from_steps_table(STEPS, "Orders", jobs_per_month=40)
    from_xlsx = canvas_from_steps_table(
        _xlsx_from_csv(STEPS, tmp_path / "steps.xlsx"), "Orders", jobs_per_month=40
    )
    assert from_csv == from_xlsx
    json_path = tmp_path / "steps.json"
    json_path.write_text(json.dumps([{"step": "A", "who": "Sales", "minutes": "5"}]))
    assert canvas_from_steps_table(json_path, "P", jobs_per_month=1)["steps"][1]["name"] == "A"


def test_declared_columns_have_a_type_and_unit() -> None:
    assert set(TABLE_KINDS) == {"open_jobs", "labor", "resources", "calendar_exceptions", "steps"}
    for kind in TABLE_KINDS.values():
        for column in kind.columns:
            assert column.type and column.name

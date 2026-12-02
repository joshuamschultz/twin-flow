"""The setup editor over HTTP: draft, marks, save as Setup N+1, versions (TF-007 T-310 B.6)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from process_api_helpers import API, imported, run, upload, wait

PEOPLE = "lanes[setter].people"


def test_get_setup_without_a_draft_is_the_setup_in_use(client: TestClient) -> None:
    project = upload(client)
    setup = client.get(f"{API}/projects/{project['id']}/setup").json()
    assert setup["project"] == {"id": project["id"], "label": "acme", "unit": "order"}
    assert setup["based_on"]["version"] == "c1" and setup["based_on"]["current"] is True
    assert setup["next_label"] == "Setup 2"
    assert setup["has_draft"] is False and setup["parse_ok"] is True
    assert setup["groups"][0]["id"] == "roles"
    assert setup["diff"] == [] and setup["issues"] == []
    assert {f["path"] for f in setup["files"]} == {"twin.yaml", "process.json"}
    assert all(f["marks"] == [] for f in setup["files"])


def test_a_form_change_shows_was_marks_and_words_then_undo(client: TestClient) -> None:
    project = upload(client)
    url = f"{API}/projects/{project['id']}/setup/draft"
    draft = client.put(url, json={"changes": [{"path": PEOPLE, "value": 3}]}).json()
    assert draft["has_draft"] is True
    field = draft["groups"][0]["items"][0]["fields"][0]
    assert (field["value"], field["was"]) == (3, 2)
    change = next(c for c in draft["diff"] if c["path"] == PEOPLE)
    assert change["words"] == "People: 2 → 3"
    assert change["group"] == "Coiler setters" and change["file"] == "twin.yaml"
    twin = next(f for f in draft["files"] if f["path"] == "twin.yaml")
    assert any(m["sign"] == "+" for m in twin["marks"])
    assert twin["text"].rstrip().endswith('"lanes[setter].people": 3')

    undone = client.put(url, json={"undo": [PEOPLE]}).json()
    assert undone["diff"] == []
    assert "was" not in undone["groups"][0]["items"][0]["fields"][0]


def test_a_bad_value_is_an_issue_and_save_refuses_it(client: TestClient) -> None:
    project = upload(client)
    base = f"{API}/projects/{project['id']}/setup"
    path = "lanes[furnace_operator].available"
    draft = client.put(f"{base}/draft", json={"changes": [{"path": path, "value": 1.2}]}).json()
    assert draft["issues"][0]["path"] == path and draft["issues"][0]["level"] == "problem"
    field = draft["groups"][0]["items"][1]["fields"][2]
    assert field["problem"] == "The share of the week must be between 0% and 100%."
    refused = client.post(f"{base}/save", json={"based_on": "c1"})
    assert refused.status_code == 409
    assert refused.json()["issues"][0]["path"] == path


def test_a_broken_file_text_is_a_parse_problem(client: TestClient) -> None:
    project = upload(client)
    url = f"{API}/projects/{project['id']}/setup/draft"
    draft = client.put(url, json={"files": {"twin.yaml": "resources: [unclosed\n"}}).json()
    assert draft["parse_ok"] is False
    assert draft["issues"][0]["file"] == "twin.yaml"
    reset = client.delete(url).json()
    assert reset["has_draft"] is False and reset["parse_ok"] is True


def test_save_makes_setup_2_and_old_runs_keep_setup_1(client: TestClient) -> None:
    project = imported(client)
    first = run(client, project["id"], "s1")["jobs"][0]
    wait(client, first["id"])
    base = f"{API}/projects/{project['id']}/setup"
    client.put(f"{base}/draft", json={"changes": [{"path": PEOPLE, "value": 3}]})
    stale = client.post(f"{base}/save", json={"based_on": "c0"})
    assert stale.status_code == 409
    saved = client.post(f"{base}/save", json={"based_on": "c1", "note": "One more setter"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["imported"]["config_version"] == "c2"
    assert saved.json()["changed_since_import"] == 0
    twin = client.get(f"{API}/projects/{project['id']}/files/twin.yaml?preview=1").json()
    assert '"lanes[setter].people": 3' in twin["text"]

    versions = client.get(f"{base}/versions").json()
    assert [(v["version"], v["label"], v["runs"]) for v in versions] == [
        ("c1", "Setup 1", 1),
        ("c2", "Setup 2", 0),
    ]
    assert versions[1]["note"] == "One more setter" and versions[1]["current"] is True
    diff = client.get(f"{base}/versions/c2/diff", params={"against": "c1"}).json()
    assert [c["words"] for c in diff] == ["People: 2 → 3"]

    second = run(client, project["id"], "s2")["jobs"][0]
    assert wait(client, second["id"])["result"]["config_version"] == "c2"
    old = client.get(f"{API}/jobs/{first['id']}").json()
    assert old["config_version"] == "c1" and old["result"]["config_version"] == "c1"
    assert old["result"]["metrics"] != wait(client, second["id"])["result"]["metrics"]


def test_start_a_draft_from_an_older_setup(client: TestClient) -> None:
    project = imported(client)
    base = f"{API}/projects/{project['id']}/setup"
    client.put(f"{base}/draft", json={"changes": [{"path": PEOPLE, "value": 3}]})
    client.post(f"{base}/save", json={"based_on": "c1"})
    draft = client.post(f"{base}/draft/from/c1").json()
    assert draft["has_draft"] is True and draft["based_on"]["version"] == "c2"
    assert [c["words"] for c in draft["diff"]] == ["People: 3 → 2"]
    assert client.post(f"{base}/draft/from/c9").status_code == 404


def test_file_marks_use_plus_and_minus_for_changes() -> None:
    """A changed line is the old text as `-` and the new as `+`; `!` is kept for issues."""
    from twinflow.application.process_setup import file_marks

    marks = file_marks("a: 1\nb: 2\nc: 3\n", "a: 1\nb: 5\nc: 3\nd: 4\n")
    assert marks == [
        {"line": 1, "sign": "-", "text": "b: 2"},
        {"line": 2, "sign": "+"},
        {"line": 4, "sign": "+"},
    ]
    assert not any(m["sign"] == "!" for m in marks)


def test_a_line_with_a_problem_is_marked_bang(client: TestClient) -> None:
    project = upload(client)
    url = f"{API}/projects/{project['id']}/setup/draft"
    draft = client.put(url, json={"files": {"twin.yaml": "resources: [unclosed\n"}}).json()
    twin = next(f for f in draft["files"] if f["path"] == "twin.yaml")
    line = draft["issues"][0]["line"]
    assert {"line": line, "sign": "!"} in twin["marks"]


def test_replacing_the_people_list_is_a_draft_change_then_saves(client: TestClient) -> None:
    """A table that feeds the setup (D-191) shows in the editor as a draft change."""
    project = imported(client)
    base = f"{API}/projects/{project['id']}"
    before = client.get(f"{base}/setup").json()
    desk = "lanes[order_desk].people"
    old = next(
        f["value"]
        for g in before["groups"]
        for i in g["items"]
        for f in i["fields"]
        if f["path"] == desk
    )
    people = b"person,lane,rate\nAna,order_desk,27\nBo,order_desk,27\nCy,order_desk,27\n"
    client.put(f"{base}/files/data/labor.csv", content=people)

    draft = client.get(f"{base}/setup").json()
    assert draft["has_draft"] is True
    change = next(c for c in draft["diff"] if c["path"] == desk)
    assert change["words"] == f"People: {old} → 3"

    saved = client.post(f"{base}/setup/save", json={"based_on": "c1"})
    assert saved.status_code == 200, saved.text
    after = client.get(f"{base}/setup").json()
    assert after["has_draft"] is False and after["based_on"]["version"] == "c2"
    assert after["diff"] == []


def test_replacing_a_state_table_makes_no_draft(client: TestClient) -> None:
    project = imported(client)
    base = f"{API}/projects/{project['id']}"
    client.put(f"{base}/files/data/open-jobs.csv", content=b"job_id,step\nBO-1,Post the payment\n")
    assert client.get(f"{base}/setup").json()["has_draft"] is False

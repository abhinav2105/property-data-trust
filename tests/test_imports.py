"""The import flow against a real database."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import imports
from app.main import app

MESSY = (Path(__file__).parent / "data" / "messy-properties.csv").read_bytes()
HEADER = "address,city,state,zip,beds,baths,sqft,list_price,source\n"
client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def use_db(db):
    return db


def csv(*rows):
    return (HEADER + "\n".join(rows)).encode()


def row(price="150000", beds="3", source="Partner Feed", address="1 Oak St", zip_code="75236"):
    return f"{address},Dallas,TX,{zip_code},{beds},2,1500,{price},{source}"


def upload(content):
    response = client.post("/api/imports", files={"file": ("test.csv", content)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def commit(content):
    response = client.post(f"/api/imports/{upload(content)}/commit")
    assert response.status_code == 200, response.text
    return response.json()


def one(db, sql, *values):
    return db.execute(sql, values).fetchone()[0]


def snapshot(db):
    return db.execute("SELECT * FROM properties ORDER BY id").fetchall()


def decide(db, field, value):
    """Stand in for the review screen."""
    db.execute(f"UPDATE properties SET {field} = %s, human_fields = %s", (value, [field]))
    db.execute(
        "UPDATE review_items SET status = 'approved', decided_value = %s, decided_by = 'Abhi',"
        " decided_at = now() WHERE field = %s", (value, field),
    )


def test_staging_does_not_touch_trusted_data(db):
    report = client.get(f"/api/imports/{upload(MESSY)}").json()
    assert report["report"]["rows"] == 187
    assert report["report"]["houses"] == 120
    assert report["report"]["status"] == {"ready": 68, "warning": 44, "blocked": 8}
    assert report["report"]["before_after"]["city_spellings"] == [27, 7]
    assert report["report"]["before_after"]["gaps"] == [94, 56]
    assert report["preview"]["new_houses"] == 120
    assert one(db, "SELECT count(*) FROM properties") == 0


def test_commit_saves_houses_questions_and_history(db):
    result = commit(MESSY)
    assert result["status"] == "committed"
    assert one(db, "SELECT count(*) FROM properties") == 120
    assert one(db, "SELECT count(*) FROM review_items WHERE status = 'open'") == 59
    status = dict(db.execute("SELECT export_status, count(*) FROM property_status GROUP BY 1"))
    assert status == {"ready": 68, "warning": 44, "blocked": 8}
    assert one(db, "SELECT count(*) FROM raw_rows WHERE property_id IS NULL") == 0
    assert one(db, "SELECT count(DISTINCT property_id) FROM change_history") == 120


def test_importing_the_same_file_again_changes_nothing(db):
    commit(MESSY)
    before = snapshot(db)
    second = upload(MESSY)
    assert client.get(f"/api/imports/{second}").json()["same_file_as"] is not None
    result = client.post(f"/api/imports/{second}/commit").json()["result"]
    assert (result["new_houses"], result["changed_values"]) == (0, 0)
    assert snapshot(db) == before
    assert one(db, "SELECT count(*) FROM review_items") == 59


def test_a_human_decision_survives_the_same_file(db):
    conflict = csv(row("150000"), row("140000", source="LEGACY"))
    commit(conflict)
    decide(db, "list_price", 140000)
    commit(conflict)
    assert one(db, "SELECT list_price FROM properties") == 140000
    assert one(db, "SELECT count(*) FROM review_items WHERE status = 'open'") == 0


def test_new_evidence_reopens_a_decision_but_does_not_overwrite_it(db):
    commit(csv(row("150000"), row("140000", source="LEGACY")))
    decide(db, "list_price", 140000)
    commit(csv(row("199000")))
    assert one(db, "SELECT list_price FROM properties") == 140000
    assert one(db, "SELECT problem FROM review_items WHERE status = 'open'") == (
        "new_evidence_list_price"
    )


def test_a_blank_or_impossible_value_never_erases_a_good_one(db):
    commit(csv(row()))
    result = commit(csv(row("12", beds="")))["result"]
    assert result["changed_values"] == 0
    assert db.execute("SELECT list_price, beds FROM properties").fetchone() == (150000, 3)


def test_a_newer_file_from_the_same_source_updates_the_value_with_history(db):
    commit(csv(row("150000")))
    staged = upload(csv(row("155000")))
    change = client.get(f"/api/imports/{staged}").json()["preview"]["value_changes"][0]
    assert (change["field"], change["old"], change["new"]) == ("list_price", "150000", "155000")
    client.post(f"/api/imports/{staged}/commit")
    assert one(db, "SELECT list_price FROM properties") == 155000
    assert db.execute(
        "SELECT old_value, new_value FROM change_history WHERE actor = 'newer_import'"
    ).fetchall() == [("150000", "155000")]


def test_sources_that_disagree_across_files_ask_a_person(db):
    commit(csv(row("150000")))
    commit(csv(row("140000", source="LEGACY")))
    assert one(db, "SELECT list_price FROM properties") == 150000
    assert one(db, "SELECT export_status FROM property_status") == "blocked"


def test_a_later_file_can_answer_an_open_question(db):
    commit(csv(row(beds="")))
    assert one(db, "SELECT export_status FROM property_status") == "warning"
    commit(csv(row(source="LEGACY")))
    assert one(db, "SELECT beds FROM properties") == 3
    assert one(db, "SELECT status FROM review_items") == "resolved"
    assert one(db, "SELECT export_status FROM property_status") == "ready"


def test_a_failed_commit_leaves_nothing_behind(db, monkeypatch):
    staged = upload(MESSY)

    def fail(*_):
        raise RuntimeError("stopped half way")

    monkeypatch.setattr(imports, "_save_history", fail)
    assert client.post(f"/api/imports/{staged}/commit").status_code == 500
    assert one(db, "SELECT count(*) FROM properties") == 0
    assert one(db, "SELECT status FROM imports") == "staged"


def test_an_import_is_handled_only_once():
    staged = upload(csv(row()))
    assert client.post(f"/api/imports/{staged}/discard").json()["status"] == "discarded"
    again = client.post(f"/api/imports/{staged}/commit")
    assert (again.status_code, again.json()["detail"]) == (409, "This import was already discarded.")
    assert client.get("/api/imports/999").status_code == 404


def test_source_score_is_compared_with_the_last_import():
    commit(csv(row()))
    source = client.get(f"/api/imports/{upload(csv(row(beds='')))}").json()["report"]["sources"][0]
    assert (source["previous_score"], source["score"]) == (1.0, 0.8)


def test_unusable_files_explain_why(db):
    bad = client.post("/api/imports", files={"file": ("x.csv", b"a,b\n1,2")})
    assert bad.status_code == 422
    assert bad.json()["detail"].startswith("Missing required columns")
    big = client.post("/api/imports", files={"file": ("x.csv", b"x" * (4 * 1024 * 1024 + 1))})
    assert "larger than 4 MB" in big.json()["detail"]
    assert one(db, "SELECT count(*) FROM imports") == 0


def test_a_file_where_every_row_is_rejected_still_gives_a_report():
    result = commit(csv(",Dallas,TX,75236,3,2,1500,150000,LEGACY"))
    assert result["report"]["rejected"] == 1
    assert result["result"]["new_houses"] == 0

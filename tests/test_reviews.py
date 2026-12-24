"""Deciding questions, against a real database."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import reviews
from app.main import app

MESSY = (Path(__file__).parent / "data" / "messy-properties.csv").read_bytes()
HEADER = "address,city,state,zip,beds,baths,sqft,list_price,source\n"
client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def use_db(db):
    return db


def row(price="150000", beds="3", source="Partner Feed", city="Dallas", zip_code="75236"):
    return f"1 Oak St,{city},TX,{zip_code},{beds},2,1500,{price},{source}"


def commit(*rows):
    content = rows[0] if isinstance(rows[0], bytes) else (HEADER + "\n".join(rows)).encode()
    item = client.post("/api/imports", files={"file": ("t.csv", content)}).json()["id"]
    assert client.post(f"/api/imports/{item}/commit").status_code == 200


def queue():
    return client.get("/api/reviews").json()


def decide(item, value, reviewer="Abhi", note=""):
    return client.post(
        f"/api/reviews/{item['id']}/decision",
        json={"value": value, "reviewer": reviewer, "note": note},
    )


def house(property_id):
    return client.get(f"/api/properties/{property_id}").json()


CONFLICT = (row("150000"), row("150000", source="LEGACY"), row("140000", source="county_records"))


def test_queue_puts_houses_blocked_by_price_first():
    commit(MESSY)
    items = queue()
    assert len(items) == 59
    assert [item["blocks_export"] for item in items[:9]] == [True] * 8 + [False]
    assert items[0]["suggestion_strength"] == "strong"


def test_approving_saves_the_value_the_decision_and_the_history():
    commit(*CONFLICT)
    item = queue()[0]
    assert item["suggested_value"] == "150000"
    assert decide(item, "150000", note="Called the agent").json()["status"] == "approved"
    result = house(item["property_id"])
    assert (result["values"]["list_price"], result["export_status"]) == ("150000", "ready")
    latest = result["history"][0]
    assert (latest["old_value"], latest["new_value"]) == (None, "150000")
    assert (latest["actor_type"], latest["actor"], latest["reason"]) == (
        "person", "Abhi", "Called the agent",
    )
    assert queue() == []


def test_a_typed_value_is_an_edit_and_follows_the_import_rules():
    commit(*CONFLICT)
    item = queue()[0]
    assert decide(item, "12").json()["detail"] == "The price value isn't believable."
    assert decide(item, "").status_code == 422
    assert len(queue()) == 1
    assert decide(item, "$145,000").json() == {
        "property_id": item["property_id"], "status": "edited", "value": "145000",
    }


def test_a_typed_zip_must_fit_the_state():
    commit(row(zip_code="7523"))
    item = queue()[0]
    assert decide(item, "30303").json()["detail"] == "This ZIP code isn't in TX."
    assert decide(item, "75236").status_code == 200


def test_rejecting_leaves_the_value_blank_and_is_remembered():
    commit(row(beds=""))
    item = queue()[0]
    assert decide(item, None).json()["status"] == "rejected"
    assert house(item["property_id"])["export_status"] == "warning"
    commit(row(beds=""))
    assert queue() == []


def test_rejecting_a_price_keeps_the_house_out_of_the_export():
    commit(*CONFLICT)
    item = queue()[0]
    decide(item, None)
    assert house(item["property_id"])["export_status"] == "blocked"


def test_a_decision_survives_importing_the_same_file_again():
    commit(*CONFLICT)
    item = queue()[0]
    decide(item, "140000")
    commit(*CONFLICT)
    assert queue() == []
    assert house(item["property_id"])["values"]["list_price"] == "140000"


def test_a_question_is_answered_only_once():
    commit(*CONFLICT)
    item = queue()[0]
    decide(item, "150000")
    second = decide(item, "140000", reviewer="Sam")
    assert second.status_code == 409
    assert second.json()["detail"] == "This question was already answered by Abhi."


def test_a_reviewer_must_give_a_name():
    commit(*CONFLICT)
    assert "Add your name" in decide(queue()[0], "150000", reviewer="  ").json()["detail"]


def test_a_decision_can_be_reopened_and_changed():
    commit(*CONFLICT)
    item = queue()[0]
    decide(item, "150000")
    assert client.post(f"/api/reviews/{item['id']}/reopen").status_code == 201
    assert client.post(f"/api/reviews/{item['id']}/reopen").status_code == 409
    decide(queue()[0], "140000")
    result = house(item["property_id"])
    assert result["values"]["list_price"] == "140000"
    changes = [(h["old_value"], h["new_value"]) for h in result["history"][:2]]
    assert changes == [("150000", "140000"), (None, "150000")]


def test_correcting_a_city_is_remembered_by_later_imports(db):
    commit(row(city="Dalas"))
    item = queue()[0]
    assert (item["field"], item["suggested_value"]) == ("city", "Dallas")
    decide(item, "Dallas")
    commit(row(city="Dalas"))
    assert queue() == []
    assert db.execute("SELECT city FROM properties").fetchall() == [("Dallas",)]


def test_correcting_a_city_can_join_two_records_of_one_house(db):
    commit(row(beds=""), row(city="Dalas", source="LEGACY"))
    item = next(i for i in queue() if i["field"] == "city")
    merged = decide(item, "Dallas").json()["property_id"]
    result = house(merged)
    assert merged != item["property_id"]
    assert result["values"]["beds"] == "3"  # the gap was filled by the joined record
    assert len(result["records"]) == 2
    assert result["export_status"] == "ready"
    assert house(item["property_id"])["id"] == merged
    assert db.execute("SELECT count(*) FROM property_status").fetchone()[0] == 1
    commit(row(city="Dalas", source="LEGACY"))
    assert queue() == []


def test_a_decision_that_fails_part_way_changes_nothing(db, monkeypatch):
    commit(*CONFLICT)

    def fail(*_):
        raise RuntimeError("stopped half way")

    monkeypatch.setattr(reviews, "_set_value", fail)
    assert decide(queue()[0], "150000").status_code == 500
    assert len(queue()) == 1
    assert db.execute(
        "SELECT count(*) FROM change_history WHERE actor_type = 'person'"
    ).fetchone()[0] == 0


@pytest.mark.parametrize(
    "name, text, saved",
    [("sqft", "1,600 sqft", "1600"), ("baths", "2.5", "2.5"), ("status", "pending", "Pending"),
     ("listed_date", "2026-11-05", "2026-11-05"), ("property_type", "townhouse", "Townhouse")],
)
def test_every_kind_of_value_can_be_saved(db, name, text, saved):
    commit(row())
    db.execute(
        "INSERT INTO review_items (property_id, import_id, field, problem, blocks_export)"
        " SELECT p.id, i.id, %s, 'conflict', false FROM properties p, imports i", (name,),
    )
    item = queue()[0]
    decide(item, text)
    assert house(item["property_id"])["values"][name] == saved


def test_unknown_house_or_question():
    assert client.get("/api/properties/99").status_code == 404
    assert client.post("/api/reviews/99/reopen").status_code == 404

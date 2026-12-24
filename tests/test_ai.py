"""The AI only suggests. These tests use a stand-in for Gemini, including a bad one."""

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import ai
from app.duplicates import find_pairs, one_slip_apart, split_address
from app.main import app
from scripts import check_ai

DATA = Path(__file__).parent / "data"
SIMILAR = (DATA / "similar-addresses.csv").read_bytes()
HEADER = "address,city,state,zip,beds,baths,sqft,list_price,source\n"
client = TestClient(app, raise_server_exceptions=False)


class FakeGemini:
    """Answers with whatever the test asks for, and remembers what it was sent."""

    def __init__(self, monkeypatch):
        self.answer, self.statuses, self.requests, self.error = {}, {}, [], "stopped"
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        monkeypatch.setattr(ai.httpx, "post", self.post)

    def post(self, url, json, headers, timeout):
        self.requests.append((url, json))
        status = next((s for name, s in self.statuses.items() if name in url), 200)
        if status is None:
            raise httpx.ConnectTimeout("too slow")
        if status != 200:
            return httpx.Response(status, json={"error": {"message": self.error}})
        answer = self.answer(self.facts()) if callable(self.answer) else self.answer
        text = answer if isinstance(answer, str) else _json(answer)
        body = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        return httpx.Response(status, json=body)

    def facts(self):
        return json.loads(self.requests[-1][1]["contents"][0]["parts"][0]["text"])


def _json(value):
    return json.dumps(value)


@pytest.fixture
def gemini(monkeypatch):
    return FakeGemini(monkeypatch)


def commit(content):
    item = client.post("/api/imports", files={"file": ("t.csv", content)}).json()["id"]
    assert client.post(f"/api/imports/{item}/commit").status_code == 200


def conflict():
    row = "1 Oak St,Dallas,TX,75236,3,2,1500,{},{}"
    commit((HEADER + row.format(150000, "Partner Feed") + "\n"
            + row.format(140000, "LEGACY")).encode())
    return client.get("/api/reviews").json()[0]["id"]


def opinion(**changes):
    return {"choice": "150000", "confidence": "low", "reasons": ["Two sources differ."],
            "next_step": "Call the agent."} | changes


def ask(item):
    return client.post(f"/api/reviews/{item}/opinion")


# --- Second opinions ---


def test_an_opinion_is_shown_but_changes_nothing(db, gemini):
    item = conflict()
    gemini.answer = opinion()
    result = ask(item).json()
    assert (result["choice"], result["model"]) == ("150000", ai.MODELS[0])
    assert db.execute("SELECT list_price FROM properties").fetchone()[0] is None
    assert len(client.get("/api/reviews").json()) == 1


def test_the_same_question_is_only_paid_for_once(db, gemini):
    item = conflict()
    gemini.answer = opinion()
    assert ask(item).json() == ask(item).json()
    assert len(gemini.requests) == 1


def test_the_ai_is_not_told_what_our_rule_suggests(db, gemini):
    item = conflict()
    gemini.answer = opinion()
    ask(item)
    assert "suggest" not in json.dumps(gemini.facts())


@pytest.mark.parametrize(
    "bad, reason",
    [
        (opinion(choice="145000"), "isn't in the records"),
        (opinion(reasons=["It sold for $155,000 last year."]), "number that isn't in the records"),
        (opinion(reasons=[]), "form we asked for"),
        ({"choice": "150000"}, "form we asked for"),
    ],
)
def test_an_answer_that_fails_a_check_is_never_shown(db, gemini, bad, reason):
    item = conflict()
    gemini.answer = bad
    response = ask(item)
    assert response.status_code == 503
    assert reason in response.json()["detail"]
    assert "155" not in response.text
    assert db.execute("SELECT refused_reason FROM ai_answers").fetchone()[0]


def test_numbers_from_the_records_may_be_quoted_in_any_format(db, gemini):
    item = conflict()
    gemini.answer = opinion(reasons=["Partner Feed says $150,000, and 1 of 2 sources agree."])
    assert ask(item).status_code == 200


def test_the_backup_model_answers_when_the_first_is_busy(db, gemini):
    item = conflict()
    gemini.answer, gemini.statuses = opinion(), {ai.MODELS[0]: 429}
    assert ask(item).json()["model"] == ai.MODELS[1]


@pytest.mark.parametrize("status", [429, 500, None])
def test_when_the_ai_is_down_a_person_can_still_decide(db, gemini, status):
    item = conflict()
    gemini.statuses = {"generativelanguage": status}
    response = ask(item)
    assert (response.status_code, "busy" in response.json()["detail"]) == (503, True)
    decision = {"value": "150000", "reviewer": "Abhi"}
    assert client.post(f"/api/reviews/{item}/decision", json=decision).status_code == 200


def test_json_is_requested_with_the_name_google_expects(db, gemini):
    """The first version sent "application/json", and Google refused every request."""
    item = conflict()
    gemini.answer = opinion()
    ask(item)
    config = gemini.requests[0][1]["generationConfig"]
    assert config["responseFormat"]["text"]["mimeType"] == "APPLICATION_JSON"


def test_a_refused_request_is_not_called_busy(db, gemini, caplog):
    item = conflict()
    gemini.statuses = {"generativelanguage": 400}
    gemini.error = "API key not valid."
    detail = ask(item).json()["detail"]
    assert "isn't set up correctly" in detail and "busy" not in detail
    assert "API key not valid." in caplog.text and "API key" not in detail


def test_unreadable_answers_are_handled(db, gemini):
    item = conflict()
    gemini.answer = "Sure! Here is my answer"
    assert ask(item).status_code == 503


def test_without_a_key_the_app_says_so(db, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert "isn't set up" in ask(conflict()).json()["detail"]


def test_the_daily_limit_stops_new_requests(db, gemini, monkeypatch):
    monkeypatch.setattr(ai, "DAILY_LIMIT", 0)
    assert "daily AI limit" in ask(conflict()).json()["detail"]
    assert gemini.requests == []


def test_when_the_address_is_the_question_the_ai_gets_no_hint(db, gemini):
    commit(SIMILAR)
    decide(pair_for("4518 Mesquite Ave"), None, address_unsure=True)
    item = next(q for q in client.get("/api/reviews").json() if q["field"] == "address")
    gemini.answer = opinion(choice="not_enough_evidence")
    assert ask(item["id"]).status_code == 200
    assert gemini.facts()["address"] == "Atlanta, GA"


# --- Finding possible duplicates (no AI) ---


@pytest.mark.parametrize(
    "address, expected",
    [("1525 Hickory Ln", ("1525", "hickory")), ("2217 N Elm St", ("2217", "north elm")),
     ("1840 Magnolia", ("1840", "magnolia")), ("12 Court", ("12", "court"))],
)
def test_split_address(address, expected):
    assert split_address(address) == expected


@pytest.mark.parametrize(
    "a, b, expected",
    [("4518", "4581", True), ("1201", "1203", True), ("4518", "5148", False),
     ("100", "1000", False), ("12", "12", False), ("1234", "2143", False)],
)
def test_one_slip_apart(a, b, expected):
    assert one_slip_apart(a, b) is expected


def test_neighbors_without_matching_details_are_not_suspected():
    house = {"city": "Dallas", "state": "TX", "year_built": 1990, "lot_sqft": 5000,
             "arv_estimate": 1, "repair_estimate": 2, "rent_estimate_monthly": 3}
    other = {"year_built": 1950, "lot_sqft": 9000, "arv_estimate": 9}
    first = house | {"id": 1, "address": "10 Oak St"}
    assert find_pairs([first, house | {"id": 2, "address": "11 Oak St"}])
    assert not find_pairs([first, house | other | {"id": 2, "address": "11 Oak St"}])


def test_every_planted_pair_is_found_and_the_messy_file_has_none(db):
    commit((DATA / "messy-properties.csv").read_bytes())
    assert client.get("/api/duplicates").json() == []
    commit(SIMILAR)
    # No address is shared with the messy file, so the two samples never mix.
    assert client.get("/api/properties").json()["total"] == 120 + 18
    expected = json.loads((DATA / "similar-addresses-answers.json").read_text())
    assert len(client.get("/api/duplicates").json()) == len(expected) == 9


# --- Judging and merging them ---


def judge_all(facts, **changes):
    return {"pairs": [
        {"id": p["id"], "verdict": "same_house", "confidence": "high", "reason": "A typo."}
        | changes for p in facts["pairs"]
    ]}


def pair_for(address):
    return next(
        p for p in client.get("/api/duplicates").json()
        if address in (p["first"]["address"], p["second"]["address"])
    )


def decide(pair, keep_id, reviewer="Abhi", address_unsure=False):
    return client.post(
        f"/api/duplicates/{pair['id']}/decision",
        json={"keep_id": keep_id, "reviewer": reviewer, "address_unsure": address_unsure},
    )


def test_all_pairs_are_judged_in_one_request_and_none_is_merged(db, gemini):
    commit(SIMILAR)
    gemini.answer = judge_all
    pairs = client.post("/api/duplicates/ask").json()
    assert {p["ai_verdict"] for p in pairs} == {"same_house"}
    client.post("/api/duplicates/ask")
    assert len(gemini.requests) == 1
    assert db.execute(
        "SELECT count(*) FROM properties WHERE merged_into IS NOT NULL"
    ).fetchone()[0] == 0


@pytest.mark.parametrize(
    "answer",
    [
        lambda facts: {"pairs": judge_all(facts)["pairs"][1:]},
        lambda facts: {"pairs": judge_all(facts)["pairs"] + [judge_all(facts)["pairs"][0]]},
        lambda facts: judge_all(facts, id=9999),
        lambda facts: judge_all(facts, verdict="merge them"),
        lambda facts: judge_all(facts, reason="Both sold for $987,654."),
        {"pairs": "all the same"},
    ],
)
def test_bad_verdicts_are_refused_as_a_whole(db, gemini, answer):
    commit(SIMILAR)
    gemini.answer = answer
    assert client.post("/api/duplicates/ask").status_code == 503
    assert all(p["ai_verdict"] is None for p in client.get("/api/duplicates").json())


def test_merging_keeps_the_chosen_address_and_fills_gaps(db):
    commit(SIMILAR)
    pair = pair_for("2208 Poplar Dr")
    keep = pair["first"] if pair["first"]["address"] == "2208 Poplar Dr" else pair["second"]
    assert decide(pair, keep["id"]).json() == {"property_id": keep["id"]}
    house = client.get(f"/api/properties/{keep['id']}").json()
    assert (house["values"]["address"], house["values"]["zip"]) == ("2208 Poplar Dr", "38118")
    assert len(house["records"]) == 2
    assert house["history"][0]["actor"] == "Abhi" or house["history"][1]["actor"] == "Abhi"


def test_merging_records_that_disagree_on_price_asks_a_person(db):
    commit(SIMILAR)
    pair = pair_for("1618 Hickory Ln")
    decide(pair, pair["first_id"])
    question = next(q for q in client.get("/api/reviews").json() if q["field"] == "list_price")
    assert {c["value"] for c in question["candidates"]} == {"142000", "145000"}


def test_a_merge_is_remembered_by_later_imports(db):
    commit(SIMILAR)
    pair = pair_for("4518 Mesquite Ave")
    decide(pair, pair["first_id"])
    before = client.get("/api/properties").json()["counts"]
    commit(SIMILAR)
    assert client.get("/api/properties").json()["counts"] == before


def test_a_pair_kept_separate_is_never_raised_again(db):
    commit(SIMILAR)
    pair = pair_for("310 Oak St")
    assert decide(pair, None).json() == {"property_id": None}
    commit(SIMILAR)
    assert len(client.get("/api/duplicates").json()) == 8


def test_a_pair_is_decided_once_by_a_named_person(db):
    commit(SIMILAR)
    pair = pair_for("310 Oak St")
    assert decide(pair, None, reviewer=" ").status_code == 422
    assert decide(pair, 99999).status_code == 422
    decide(pair, None)
    assert decide(pair, pair["first_id"]).status_code == 409


def test_the_accuracy_check_marks_right_and_wrong_answers(gemini, capsys):
    """The stand-in calls every pair the same house, so exactly the 6 real ones are right."""
    gemini.answer = judge_all
    check_ai.check_pairs()
    assert "6 of 9 right" in capsys.readouterr().out


def test_the_price_check_runs_from_start_to_finish(gemini, capsys):
    gemini.answer = opinion(choice="322000")
    check_ai.check_conflict()
    assert "The AI chose 322000" in capsys.readouterr().out


# --- Same house, but which address? ---


def merge_unsure():
    commit(SIMILAR)
    merged = decide(pair_for("4518 Mesquite Ave"), None, address_unsure=True).json()["property_id"]
    item = next(q for q in client.get("/api/reviews").json() if q["field"] == "address")
    assert item["property_id"] == merged
    return merged, item


def answer(item, value):
    return client.post(
        f"/api/reviews/{item['id']}/decision", json={"value": value, "reviewer": "Abhi"}
    )


def test_an_unsure_address_merges_the_houses_and_asks_a_person(db):
    merged, item = merge_unsure()
    assert client.get("/api/properties").json()["total"] == 17
    assert {(c["value"], c["source"]) for c in item["candidates"]} == {
        ("4518 Mesquite Ave", "Manual Entry"), ("4581 Mesquite Ave", "Legacy System"),
    }
    assert (item["suggestion_strength"], item["blocks_export"]) == ("none", False)
    export = client.get("/api/export.csv").content.decode("utf-8-sig")
    line = next(row for row in export.splitlines() if "Mesquite" in row)
    assert "address waiting for review" in line


@pytest.mark.parametrize("address", ["4518 Mesquite Ave", "4581 Mesquite Ave", "4519 Mesquite Ave"])
def test_any_address_can_turn_out_to_be_right(db, address):
    merged, item = merge_unsure()
    assert answer(item, address).status_code == 200
    house = client.get(f"/api/properties/{merged}").json()
    assert (house["values"]["address"], house["export_status"]) == (address, "ready")
    assert house["history"][0]["actor"] == "Abhi"
    # Both old spellings still lead to this house.
    commit(SIMILAR)
    assert client.get("/api/properties").json()["total"] == 17
    assert not [q for q in client.get("/api/reviews").json() if q["field"] == "address"]


def test_an_unusable_address_is_refused(db):
    _, item = merge_unsure()
    response = answer(item, "somewhere")
    assert response.status_code == 422
    assert "usable street address" in response.json()["detail"]


def test_the_address_from_more_sources_is_used_for_now(db):
    header = HEADER.strip() + ",year_built\n"
    row = "{},Atlanta,GA,30315,5,3,2510,187000,{},1962"
    commit((header + "\n".join([
        row.format("10 Hickry St", "LEGACY"), row.format("10 Hickory St", "Partner Feed"),
        row.format("10 Hickory St", "Manual Entry"),
    ])).encode())
    merged = decide(pair_for("10 Hickry St"), None, address_unsure=True).json()["property_id"]
    house = client.get(f"/api/properties/{merged}").json()
    assert house["values"]["address"] == "10 Hickory St"

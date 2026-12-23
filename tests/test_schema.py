"""Rules the database enforces itself, whatever the app code does."""

import psycopg
import pytest


@pytest.fixture
def house(db):
    import_id = db.execute(
        "INSERT INTO imports (filename, file_hash) VALUES ('a.csv', 'x') RETURNING id"
    ).fetchone()[0]
    property_id = db.execute(
        "INSERT INTO properties (match_key, address, city, state)"
        " VALUES ('1 oak st|dallas|tx', '1 Oak St', 'Dallas', 'TX') RETURNING id"
    ).fetchone()[0]
    return import_id, property_id


def test_the_same_house_cannot_exist_twice(db, house):
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute(
            "INSERT INTO properties (match_key, address, city, state)"
            " VALUES ('1 oak st|dallas|tx', '1 Oak Street', 'DALLAS', 'TX')"
        )


def test_a_cut_off_zip_cannot_be_saved(db, house):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("UPDATE properties SET zip = '6414'")


@pytest.mark.parametrize("sql", ["UPDATE change_history SET reason = 'x'", "DELETE FROM change_history"])
def test_history_cannot_be_rewritten(db, house, sql):
    db.execute(
        "INSERT INTO change_history (property_id, field, new_value, actor_type, actor, reason)"
        " VALUES (%s, 'zip', '75236', 'rule', 'zip', 'test')",
        (house[1],),
    )
    with pytest.raises(psycopg.errors.RaiseException, match="only be added to"):
        db.execute(sql)


def test_the_same_question_is_not_asked_twice(db, house):
    import_id, property_id = house
    sql = (
        "INSERT INTO review_items (property_id, import_id, field, problem, blocks_export)"
        " VALUES (%s, %s, 'beds', 'missing', false)"
    )
    db.execute(sql, (property_id, import_id))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute(sql, (property_id, import_id))
    db.execute(
        "UPDATE review_items SET status = 'rejected', decided_by = 'Abhi', decided_at = now()"
    )
    db.execute(sql, (property_id, import_id))


def test_a_decision_needs_a_name(db, house):
    db.execute(
        "INSERT INTO review_items (property_id, import_id, field, problem, blocks_export)"
        " VALUES (%s, %s, 'beds', 'missing', false)",
        (house[1], house[0]),
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("UPDATE review_items SET status = 'approved', decided_at = now()")

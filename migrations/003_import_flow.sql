-- The Step 1 deployment check is no longer needed.
DROP TABLE deploy_checks;

-- 'resolved' means a later import answered the question, so nobody had to.
ALTER TABLE review_items DROP CONSTRAINT review_items_status_check;
ALTER TABLE review_items ADD CONSTRAINT review_items_status_check
    CHECK (status IN ('open', 'approved', 'edited', 'rejected', 'resolved'));
ALTER TABLE review_items ADD COLUMN message text NOT NULL DEFAULT '';

-- Other spellings of this house's key, saved when a person corrects a city.
ALTER TABLE properties ADD COLUMN other_keys text[] NOT NULL DEFAULT '{}';
CREATE INDEX properties_other_keys_idx ON properties USING gin (other_keys);

-- One definition of what can be exported, shared by every screen.
CREATE VIEW property_status AS
SELECT
    p.id AS property_id,
    CASE
        WHEN p.list_price IS NULL OR bool_or(r.blocks_export) THEN 'blocked'
        WHEN count(r.id) > 0
            OR p.zip IS NULL OR p.beds IS NULL OR p.baths IS NULL OR p.sqft IS NULL
            THEN 'warning'
        ELSE 'ready'
    END AS export_status
FROM properties p
LEFT JOIN review_items r ON r.property_id = p.id AND r.status = 'open'
GROUP BY p.id;

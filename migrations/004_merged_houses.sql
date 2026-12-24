-- Correcting a city can show that two houses were one. The extra one is kept,
-- so its history survives, but it points to the house it became part of.
ALTER TABLE properties ADD COLUMN merged_into bigint REFERENCES properties (id);

CREATE OR REPLACE VIEW property_status AS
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
WHERE p.merged_into IS NULL
GROUP BY p.id;

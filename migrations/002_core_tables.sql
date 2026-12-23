-- One uploaded file. It stays 'staged' until someone commits it, so a bad file
-- can be looked at and thrown away without touching trusted data.
CREATE TABLE imports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    filename text NOT NULL,
    file_hash text NOT NULL,
    status text NOT NULL DEFAULT 'staged'
        CHECK (status IN ('staged', 'committed', 'discarded')),
    summary jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    committed_at timestamptz,
    CHECK ((status = 'committed') = (committed_at IS NOT NULL))
);

-- The trusted record: one row per real house.
CREATE TABLE properties (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- Normalized address + city + state. Two records with the same key are the
    -- same house. The id column in the source files is unreliable.
    match_key text NOT NULL UNIQUE,
    address text NOT NULL,
    city text NOT NULL,
    state text NOT NULL,
    zip text CHECK (zip ~ '^[0-9]{5}$'),
    property_type text,
    beds integer CHECK (beds >= 0),
    baths numeric(4, 2) CHECK (baths >= 0),
    sqft integer CHECK (sqft > 0),
    year_built integer,
    lot_sqft integer CHECK (lot_sqft > 0),
    list_price numeric(12, 2) CHECK (list_price > 0),
    arv_estimate numeric(12, 2),
    repair_estimate numeric(12, 2),
    rent_estimate_monthly numeric(12, 2),
    days_listed integer CHECK (days_listed >= 0),
    status text,
    listed_date date,
    -- Fields a person has decided. Later imports must not overwrite these.
    human_fields text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Every row exactly as it arrived, including rejected ones.
CREATE TABLE raw_rows (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    import_id bigint NOT NULL REFERENCES imports (id),
    row_number integer NOT NULL,
    source text,
    data jsonb NOT NULL,
    reject_reason text,
    property_id bigint REFERENCES properties (id),
    UNIQUE (import_id, row_number)
);
CREATE INDEX raw_rows_property_idx ON raw_rows (property_id);

-- Every problem the rules found, and what they did about it. The import report
-- and the quality score by source are counted from here.
CREATE TABLE findings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    import_id bigint NOT NULL REFERENCES imports (id),
    raw_row_id bigint REFERENCES raw_rows (id),  -- empty for whole-file notes
    problem text NOT NULL,
    field text,
    action text NOT NULL CHECK (action IN ('fixed', 'flagged', 'noted', 'rejected')),
    old_value text,
    new_value text,
    message text NOT NULL
);
CREATE INDEX findings_import_idx ON findings (import_id);
CREATE INDEX findings_raw_row_idx ON findings (raw_row_id);

-- Questions only a person can answer.
CREATE TABLE review_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties (id),
    import_id bigint NOT NULL REFERENCES imports (id),
    field text NOT NULL,
    problem text NOT NULL,
    blocks_export boolean NOT NULL,
    candidates jsonb NOT NULL DEFAULT '[]',
    suggested_value text,
    suggestion_strength text NOT NULL DEFAULT 'none'
        CHECK (suggestion_strength IN ('strong', 'weak', 'none')),
    suggestion_reason text,
    status text NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'approved', 'edited', 'rejected')),
    decided_value text,
    decided_by text,
    decided_at timestamptz,
    note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((suggested_value IS NULL) = (suggestion_strength = 'none')),
    CHECK ((status = 'open') = (decided_at IS NULL)),
    CHECK (status = 'open' OR decided_by IS NOT NULL)
);
-- Importing the same problem twice must not ask the same question twice.
CREATE UNIQUE INDEX review_items_one_open_idx
    ON review_items (property_id, field) WHERE status = 'open';

-- Who or what changed a property, from what, to what, and why.
CREATE TABLE change_history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties (id),
    import_id bigint REFERENCES imports (id),
    raw_row_id bigint REFERENCES raw_rows (id),
    review_item_id bigint REFERENCES review_items (id),
    field text NOT NULL,
    old_value text,
    new_value text,
    actor_type text NOT NULL CHECK (actor_type IN ('rule', 'person')),
    actor text NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX change_history_property_idx ON change_history (property_id, id);

-- History can be added to, never edited or deleted.
CREATE FUNCTION refuse_history_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'change_history can only be added to';
END $$;
CREATE TRIGGER change_history_append_only
    BEFORE UPDATE OR DELETE ON change_history
    FOR EACH ROW EXECUTE FUNCTION refuse_history_change();

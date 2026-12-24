-- Every answer from the AI, including ones our checks refused. An accepted
-- answer is reused, so the same question is never paid for twice.
CREATE TABLE ai_answers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('opinion', 'duplicates')),
    input_hash text NOT NULL,
    model text NOT NULL,
    answer jsonb NOT NULL,
    refused_reason text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ai_answers_input_idx ON ai_answers (input_hash);
CREATE INDEX ai_answers_created_idx ON ai_answers (created_at);

-- Two houses that may be one. Code finds them, the AI comments, a person decides.
CREATE TABLE duplicate_pairs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_id bigint NOT NULL REFERENCES properties (id),
    second_id bigint NOT NULL REFERENCES properties (id),
    why text NOT NULL,
    ai_verdict text CHECK (ai_verdict IN ('same_house', 'different_houses', 'unsure')),
    ai_confidence text,
    ai_reason text,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'merged', 'separate')),
    decided_by text,
    decided_at timestamptz,
    CHECK (first_id < second_id),
    CHECK ((status = 'open') = (decided_by IS NULL)),
    -- One row per pair, so a pair marked separate is never raised again.
    UNIQUE (first_id, second_id)
);

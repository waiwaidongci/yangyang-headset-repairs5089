-- 设备身份更正、重训治理与库房签收。
-- 同一物理讲解器即使换过编号，其全部班次也必须落在同一折（训练或留出），
-- 更正按严格递增的顺序号入账；签收不可变，后续更正只能产生新版本。

CREATE TABLE identity_corrections (
    id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets(id),
    seq integer NOT NULL,
    alias jsonb NOT NULL CHECK (jsonb_typeof(alias) = 'array'),
    note text NOT NULL CHECK (char_length(note) BETWEEN 8 AND 600),
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (dataset_id, seq)
);

ALTER TABLE runs
    ADD COLUMN identity_seq integer NOT NULL DEFAULT 0,
    ADD COLUMN supersedes_run_id uuid REFERENCES runs(id),
    ADD COLUMN governance_state text NOT NULL DEFAULT 'current'
        CHECK (governance_state IN ('current','held','superseded'));

CREATE TABLE run_signoffs (
    run_id uuid PRIMARY KEY REFERENCES runs(id),
    keeper_id uuid NOT NULL REFERENCES users(id),
    note text NOT NULL CHECK (char_length(note) BETWEEN 8 AND 600),
    identity_seq integer NOT NULL,
    rate_error double precision NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX corrections_dataset ON identity_corrections (dataset_id, seq);
CREATE INDEX runs_governance ON runs (dataset_id, governance_state, created_at DESC);

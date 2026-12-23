CREATE TABLE IF NOT EXISTS buckets (
    source text NOT NULL CHECK (source IN ('demo','api')),
    service varchar(32) NOT NULL,
    ts bigint NOT NULL,
    n bigint NOT NULL CHECK (n > 0),
    errors bigint NOT NULL CHECK (errors BETWEEN 0 AND n),
    total double precision NOT NULL,
    peak double precision NOT NULL,
    PRIMARY KEY (source, service, ts)
);
CREATE INDEX IF NOT EXISTS buckets_time ON buckets(ts);

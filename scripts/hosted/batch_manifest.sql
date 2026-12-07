CREATE SCHEMA IF NOT EXISTS jobradar_private;
CREATE TABLE IF NOT EXISTS jobradar_private.batch_manifests (
    batch_id uuid PRIMARY KEY, source text NOT NULL, normalizer text NOT NULL,
    payload_sha256 text NOT NULL, payload jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON jobradar_private.batch_manifests FROM PUBLIC,anon,authenticated;

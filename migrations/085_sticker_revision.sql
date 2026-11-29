BEGIN;
-- Immutable lineage for each reviewed sticker revision. Shared Workshop caps.
CREATE TABLE sticker_revision (
 task_id uuid PRIMARY KEY REFERENCES workshop_task(task_id),
 parent_task_id uuid NOT NULL REFERENCES workshop_sticker_artifact(task_id),
 preview_id uuid NOT NULL UNIQUE REFERENCES workshop_preview(id),
 parent_sha256 text NOT NULL CHECK(parent_sha256 ~ '^[a-f0-9]{64}$'),
 basis_sha256 text NOT NULL CHECK(basis_sha256 ~ '^[a-f0-9]{64}$'),
 brief_sha256 text NOT NULL CHECK(brief_sha256 ~ '^[a-f0-9]{64}$'),
 reviewer_id uuid NOT NULL,
 evidence_ref text NOT NULL,
 evidence_sha256 text NOT NULL CHECK(evidence_sha256 ~ '^[a-f0-9]{64}$'),
 evidence_size integer NOT NULL CHECK(evidence_size BETWEEN 1 AND 16384),
 requested_at bigint NOT NULL,
 policy_version text NOT NULL,
 CHECK(task_id<>parent_task_id)
);
CREATE TRIGGER sticker_revision_immutable BEFORE UPDATE OR DELETE ON sticker_revision
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON sticker_revision FROM PUBLIC;
COMMIT;

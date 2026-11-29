BEGIN;
-- One evidence-bound learning request per terminal experiment event.
CREATE TABLE experiment_learning (
 event_id uuid PRIMARY KEY REFERENCES business_experiment_event(id),
 task_id uuid NOT NULL UNIQUE REFERENCES work_task(id),
 reviewer_id uuid NOT NULL,
 requested_at bigint NOT NULL,
 policy_version text NOT NULL
);
CREATE TRIGGER experiment_learning_immutable BEFORE UPDATE OR DELETE ON experiment_learning
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON experiment_learning FROM PUBLIC;
COMMIT;

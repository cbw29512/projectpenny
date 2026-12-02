BEGIN;
-- One CEO decision per UTC hour. The reviewed operator supplies no raw
-- instructions; candidates are fixed by the active collection permits.
CREATE TABLE ceo_plan_task (
 work_id uuid PRIMARY KEY REFERENCES work_task(id),
 hour_slot bigint NOT NULL UNIQUE CHECK(hour_slot>=0),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 options jsonb NOT NULL CHECK(jsonb_typeof(options)='array' AND jsonb_array_length(options) BETWEEN 1 AND 3),
 payload_sha256 text NOT NULL CHECK(payload_sha256 ~ '^[a-f0-9]{64}$'),
 requested_at bigint NOT NULL CHECK(requested_at>=0),
 expires_at bigint NOT NULL CHECK(expires_at>requested_at AND expires_at-requested_at<=3600),
 CHECK(hour_slot=requested_at/3600)
);
CREATE TABLE ceo_plan_dispatch (
 plan_id uuid PRIMARY KEY REFERENCES ceo_plan_task(work_id),
 shop_work_id uuid UNIQUE REFERENCES shop_edit_task(work_id),
 result_sha256 text NOT NULL CHECK(result_sha256 ~ '^[a-f0-9]{64}$'),
 dispatched_at bigint NOT NULL CHECK(dispatched_at>=0)
);
CREATE TRIGGER ceo_plan_task_immutable BEFORE UPDATE OR DELETE ON ceo_plan_task
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
CREATE TRIGGER ceo_plan_dispatch_immutable BEFORE UPDATE OR DELETE ON ceo_plan_dispatch
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON ceo_plan_task,ceo_plan_dispatch FROM PUBLIC;
COMMIT;

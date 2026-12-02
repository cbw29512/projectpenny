BEGIN;
-- An exact Maker-approved local prompt, not standing remote authority.
CREATE TABLE mailbox_work_permit (
 message_id uuid PRIMARY KEY CHECK(message_id<>'00000000-0000-0000-0000-000000000000'),
 inbox_sha256 text NOT NULL CHECK(inbox_sha256 ~ '^[0-9a-f]{64}$'),
 prompt text NOT NULL CHECK(length(prompt) BETWEEN 1 AND 2000 AND length(btrim(prompt))>0),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 issued_at bigint NOT NULL CHECK(issued_at>=0),
 expires_at bigint NOT NULL CHECK(expires_at>issued_at AND expires_at-issued_at<=86400),
 revoked boolean NOT NULL DEFAULT false,
 task_id uuid UNIQUE REFERENCES work_task(id),
 admitted_at bigint,
 CHECK((task_id IS NULL)=(admitted_at IS NULL))
);
REVOKE ALL ON mailbox_work_permit FROM PUBLIC;

-- No caller-supplied prompt, task ID, reviewer, expiry or destination.
-- This intentionally uses the existing learning-planner subset of admission:
-- idle queue only, normal scheduler lock, rest gate, bounded private draft.
CREATE FUNCTION penny_mailbox_plan()
RETURNS TABLE(status text,task_id uuid)
LANGUAGE plpgsql SECURITY DEFINER AS $plan$
DECLARE ctl scheduler_control%ROWTYPE;
 gate inference_runtime%ROWTYPE;
 permit mailbox_work_permit%ROWTYPE;
 t bigint;
 new_id uuid;
BEGIN
 SELECT * INTO ctl FROM scheduler_control WHERE singleton FOR UPDATE;
 IF NOT FOUND OR ctl.paused THEN
  RETURN QUERY SELECT 'blocked'::text,NULL::uuid; RETURN;
 END IF;
 SELECT * INTO gate FROM inference_runtime WHERE singleton FOR UPDATE;
 IF NOT FOUND OR NOT gate.enabled OR gate.uncertain OR gate.cycle_token IS NOT NULL THEN
  RETURN QUERY SELECT 'blocked'::text,NULL::uuid; RETURN;
 END IF;
 t:=floor(extract(epoch FROM clock_timestamp()))::bigint;
 IF penny_bridge_rest_closed(ctl.rest_enabled,t) THEN
  RETURN QUERY SELECT 'resting'::text,NULL::uuid; RETURN;
 END IF;
 IF EXISTS(SELECT 1 FROM work_task WHERE state IN ('queued','running')) THEN
  RETURN QUERY SELECT 'busy'::text,NULL::uuid; RETURN;
 END IF;
 -- Count all mailbox admissions, including the earlier supervised adapter.
 IF EXISTS(SELECT 1 FROM work_task WHERE member_id IS NULL
    AND idempotency_key LIKE 'mailbox:%' AND submitted_at>t-3600) THEN
  RETURN QUERY SELECT 'hourly_quota'::text,NULL::uuid; RETURN;
 END IF;
 IF (SELECT count(*) FROM work_task WHERE member_id IS NULL
    AND idempotency_key LIKE 'mailbox:%' AND submitted_at>t-86400)>=3 THEN
  RETURN QUERY SELECT 'daily_quota'::text,NULL::uuid; RETURN;
 END IF;
 SELECT p.* INTO permit FROM mailbox_work_permit p
 WHERE NOT p.revoked AND p.task_id IS NULL AND p.issued_at<=t AND p.expires_at>t
 ORDER BY p.issued_at,p.message_id LIMIT 1 FOR UPDATE;
 IF NOT FOUND THEN
  RETURN QUERY SELECT 'permit_required'::text,NULL::uuid; RETURN;
 END IF;
 -- Never silently replay a task already admitted through the earlier operator CLI.
 IF EXISTS(SELECT 1 FROM work_task w WHERE w.member_id IS NULL
           AND w.idempotency_key='mailbox:'||permit.message_id) THEN
  RETURN QUERY SELECT 'existing_task_review'::text,NULL::uuid; RETURN;
 END IF;
 new_id:=gen_random_uuid();
 INSERT INTO work_task(id,member_id,tier_snapshot,idempotency_key,payload,submitted_at,deadline,state)
 VALUES(new_id,NULL,NULL,'mailbox:'||permit.message_id,permit.prompt,t,
        least(permit.expires_at,t+3600),'queued');
 UPDATE mailbox_work_permit p SET task_id=new_id,admitted_at=t
 WHERE p.message_id=permit.message_id;
 RETURN QUERY SELECT 'accept'::text,new_id;
END;
$plan$;
-- Revocation is tied to the existing scheduler pause transaction, including
-- older operator binaries. Resume cannot resurrect a pending authorization.
CREATE FUNCTION penny_mailbox_revoke_on_stop()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $stop$
BEGIN
 IF NEW.paused THEN
  UPDATE mailbox_work_permit SET revoked=true
   WHERE NOT revoked AND task_id IS NULL;
 END IF;
 RETURN NEW;
END;
$stop$;
CREATE TRIGGER mailbox_revoke_on_stop
AFTER UPDATE OF paused ON scheduler_control
FOR EACH ROW WHEN (NEW.paused)
EXECUTE FUNCTION penny_mailbox_revoke_on_stop();

DO $secure$
DECLARE ns name:=current_schema();
BEGIN
 IF ns IS NULL OR ns IN ('pg_catalog','information_schema') OR ns LIKE 'pg_temp_%'
 THEN RAISE EXCEPTION 'trusted Penny schema required'; END IF;
 EXECUTE format('ALTER FUNCTION %I.penny_mailbox_plan() SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_mailbox_plan() FROM PUBLIC',ns);
 EXECUTE format('ALTER FUNCTION %I.penny_mailbox_revoke_on_stop() SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_mailbox_revoke_on_stop() FROM PUBLIC',ns);
END;
$secure$;
COMMIT;

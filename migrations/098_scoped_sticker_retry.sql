BEGIN;
-- A trusted operator prepares the exact correction using the existing Python validator.
-- Runtime cannot read, edit or create tickets. Revocation removes unused authority.
CREATE TABLE sticker_cycle_retry_ticket (
 permit_id uuid PRIMARY KEY REFERENCES sticker_cycle_permit(permit_id) ON DELETE CASCADE,
 rejected_task_id uuid NOT NULL REFERENCES workshop_sticker_candidate(task_id),
 rejected_sha256 text NOT NULL CHECK(rejected_sha256 ~ '^[a-f0-9]{64}$'),
 payload text NOT NULL CHECK(length(payload) BETWEEN 1 AND 2000),
 payload_sha256 text NOT NULL CHECK(payload_sha256=encode(sha256(convert_to(payload,'UTF8')),'hex'))
);
REVOKE ALL ON sticker_cycle_retry_ticket FROM PUBLIC;

-- No arguments: a restricted caller cannot choose target, prompt or authority.
CREATE FUNCTION penny_sticker_cycle_request_retry()
RETURNS TABLE(status text,task_id uuid)
LANGUAGE plpgsql SECURITY DEFINER AS $retry$
DECLARE
 ctl scheduler_control%ROWTYPE;
 gate inference_runtime%ROWTYPE;
 p sticker_cycle_permit%ROWTYPE;
 ticket sticker_cycle_retry_ticket%ROWTYPE;
 t bigint;
 base text;
 old_id uuid;
 new_id uuid;
 deadline_at bigint;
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
  RETURN QUERY SELECT 'blocked'::text,NULL::uuid; RETURN;
 END IF;
 SELECT * INTO p FROM sticker_cycle_permit WHERE singleton;
 IF NOT FOUND OR t<p.issued_at OR t>=p.expires_at THEN
  RETURN QUERY SELECT 'permit_required'::text,NULL::uuid; RETURN;
 END IF;
 SELECT * INTO ticket FROM sticker_cycle_retry_ticket x WHERE x.permit_id=p.permit_id;
 IF NOT FOUND THEN
  RETURN QUERY SELECT 'ticket_required'::text,NULL::uuid; RETURN;
 END IF;
 SELECT e.deadline INTO deadline_at FROM business_experiment_event e
 WHERE e.opportunity_id=p.opportunity_id AND e.sequence=(
    SELECT max(z.sequence) FROM business_experiment_event z WHERE z.opportunity_id=p.opportunity_id)
 AND e.action='started';
 IF NOT FOUND OR deadline_at<=t+5 OR p.expires_at<=t+5 THEN
  RETURN QUERY SELECT 'experiment_unavailable'::text,NULL::uuid; RETURN;
 END IF;
 IF NOT EXISTS(SELECT 1 FROM workshop_sticker_artifact a
      WHERE a.task_id=p.parent_task_id AND a.content_sha256=p.content_sha256
      AND encode(sha256(convert_to(a.content,'UTF8')),'hex')=p.content_sha256)
 OR coalesce((SELECT q.revoked FROM sticker_quality_review q
      WHERE q.task_id=p.parent_task_id ORDER BY q.sequence DESC LIMIT 1),false) THEN
  RETURN QUERY SELECT 'source_unavailable'::text,NULL::uuid; RETURN;
 END IF;
 base:='workshop:'||p.opportunity_id::text||':sticker:quality:'||p.parent_task_id::text;
 IF NOT EXISTS(SELECT 1 FROM work_task w JOIN workshop_task wt ON wt.task_id=w.id
      JOIN task_outcome o ON o.task_id=w.id
      JOIN workshop_sticker_candidate c ON c.task_id=w.id
      WHERE w.id=ticket.rejected_task_id AND w.member_id IS NULL
      AND w.idempotency_key=base AND w.state='succeeded' AND o.status='succeeded'
      AND wt.opportunity_id=p.opportunity_id AND wt.requested_by=p.reviewer_id
      AND c.result_sha256=ticket.rejected_sha256
      AND encode(sha256(convert_to(o.result,'UTF8')),'hex')=ticket.rejected_sha256
      AND NOT EXISTS(SELECT 1 FROM workshop_sticker_artifact a WHERE a.task_id=w.id)) THEN
  RETURN QUERY SELECT 'source_unavailable'::text,NULL::uuid; RETURN;
 END IF;
 SELECT w.id INTO old_id FROM work_task w JOIN workshop_task wt ON wt.task_id=w.id
 WHERE w.member_id IS NULL AND w.idempotency_key=base||':retry'
 AND w.payload=ticket.payload AND wt.opportunity_id=p.opportunity_id
 AND wt.requested_by=p.reviewer_id;
 IF FOUND THEN
  RETURN QUERY SELECT 'already_requested'::text,old_id; RETURN;
 END IF;
 IF EXISTS(SELECT 1 FROM work_task w WHERE w.member_id IS NULL AND w.idempotency_key=base||':retry') THEN
  RETURN QUERY SELECT 'idempotency_conflict'::text,NULL::uuid; RETURN;
 END IF;
 IF EXISTS(SELECT 1 FROM work_task WHERE state IN ('queued','running')) THEN
  RETURN QUERY SELECT 'busy'::text,NULL::uuid; RETURN;
 END IF;
 IF (SELECT count(*) FROM workshop_task wt JOIN work_task w ON w.id=wt.task_id
       WHERE w.submitted_at>t-86400)>=3
 OR (SELECT count(*) FROM workshop_task wt WHERE wt.opportunity_id=p.opportunity_id)>=3 THEN
  RETURN QUERY SELECT 'workshop_quota'::text,NULL::uuid; RETURN;
 END IF;
 new_id:=gen_random_uuid();
 INSERT INTO work_task(id,member_id,tier_snapshot,idempotency_key,payload,submitted_at,deadline,state)
 VALUES(new_id,NULL,NULL,base||':retry',ticket.payload,t,least(deadline_at,p.expires_at,t+86400),'queued');
 INSERT INTO workshop_task(task_id,opportunity_id,requested_by,policy_version)
 VALUES(new_id,p.opportunity_id,p.reviewer_id,'guardian-v0.22');
 RETURN QUERY SELECT 'accept'::text,new_id;
END;
$retry$;
DO $secure$
DECLARE ns name:=current_schema();
BEGIN
 IF ns IS NULL OR ns IN ('pg_catalog','information_schema') OR ns LIKE 'pg_temp_%'
 THEN RAISE EXCEPTION 'trusted Penny schema required'; END IF;
 EXECUTE format('ALTER FUNCTION %I.penny_sticker_cycle_request_retry() SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_sticker_cycle_request_retry() FROM PUBLIC',ns);
END;
$secure$;
COMMIT;

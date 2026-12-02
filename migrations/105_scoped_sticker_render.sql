BEGIN;
-- Trusted canonical renderer prepares exact inert bytes; executor has no input.
CREATE TABLE sticker_cycle_render_ticket (
 permit_id uuid PRIMARY KEY REFERENCES sticker_cycle_permit(permit_id) ON DELETE CASCADE,
 task_id uuid NOT NULL REFERENCES workshop_sticker_candidate(task_id),
 result_sha256 text NOT NULL CHECK(result_sha256 ~ '^[a-f0-9]{64}$'),
 content text NOT NULL CHECK(length(content) BETWEEN 1 AND 12000),
 content_sha256 text NOT NULL CHECK(content_sha256=encode(sha256(convert_to(content,'UTF8')),'hex'))
);
REVOKE ALL ON sticker_cycle_render_ticket FROM PUBLIC;

CREATE FUNCTION penny_sticker_cycle_stage_artwork()
RETURNS TABLE(status text,task_id uuid)
LANGUAGE plpgsql SECURITY DEFINER AS $stage$
DECLARE
 ctl scheduler_control%ROWTYPE;
 gate inference_runtime%ROWTYPE;
 p sticker_cycle_permit%ROWTYPE;
 ticket sticker_cycle_render_ticket%ROWTYPE;
 t bigint;
 base text;
 latest_id uuid;
 existing record;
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
 SELECT * INTO ticket FROM sticker_cycle_render_ticket r WHERE r.permit_id=p.permit_id;
 IF NOT FOUND THEN
  RETURN QUERY SELECT 'ticket_required'::text,NULL::uuid; RETURN;
 END IF;
 IF NOT EXISTS(SELECT 1 FROM business_experiment_event e
 WHERE e.opportunity_id=p.opportunity_id AND e.sequence=(
   SELECT max(z.sequence) FROM business_experiment_event z WHERE z.opportunity_id=p.opportunity_id)
 AND e.action='started' AND e.deadline>t) THEN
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
 SELECT w.id INTO latest_id FROM work_task w JOIN workshop_task wt ON wt.task_id=w.id
 WHERE w.member_id IS NULL AND wt.opportunity_id=p.opportunity_id
 AND w.idempotency_key IN (base,base||':retry')
 ORDER BY (w.idempotency_key=base||':retry') DESC LIMIT 1;
 IF latest_id IS DISTINCT FROM ticket.task_id OR NOT EXISTS(
      SELECT 1 FROM work_task w JOIN workshop_task wt ON wt.task_id=w.id
      JOIN task_outcome o ON o.task_id=w.id
      JOIN workshop_sticker_candidate c ON c.task_id=w.id
      WHERE w.id=ticket.task_id AND w.member_id IS NULL AND w.state='succeeded'
      AND o.status='succeeded' AND wt.opportunity_id=p.opportunity_id
      AND wt.requested_by=p.reviewer_id AND c.result_sha256=ticket.result_sha256
      AND encode(sha256(convert_to(o.result,'UTF8')),'hex')=ticket.result_sha256) THEN
  RETURN QUERY SELECT 'source_unavailable'::text,NULL::uuid; RETURN;
 END IF;
 IF coalesce((SELECT q.revoked FROM sticker_quality_review q
      WHERE q.task_id=ticket.task_id ORDER BY q.sequence DESC LIMIT 1),false) THEN
  RETURN QUERY SELECT 'source_unavailable'::text,NULL::uuid; RETURN;
 END IF;
 SELECT a.content,a.content_sha256 INTO existing FROM workshop_sticker_artifact a
 WHERE a.task_id=ticket.task_id;
 IF FOUND THEN
  IF existing.content=ticket.content AND existing.content_sha256=ticket.content_sha256 THEN
   RETURN QUERY SELECT 'already_staged'::text,ticket.task_id;
  ELSE
   RETURN QUERY SELECT 'integrity_conflict'::text,NULL::uuid;
  END IF;
  RETURN;
 END IF;
 IF EXISTS(SELECT 1 FROM work_task WHERE state IN ('queued','running')) THEN
  RETURN QUERY SELECT 'busy'::text,NULL::uuid; RETURN;
 END IF;
 INSERT INTO workshop_sticker_artifact(task_id,content,content_sha256,created_at)
 VALUES(ticket.task_id,ticket.content,ticket.content_sha256,t);
 RETURN QUERY SELECT 'staged_private_artwork'::text,ticket.task_id;
END;
$stage$;
DO $secure$
DECLARE ns name:=current_schema();
BEGIN
 IF ns IS NULL OR ns IN ('pg_catalog','information_schema') OR ns LIKE 'pg_temp_%'
 THEN RAISE EXCEPTION 'trusted Penny schema required'; END IF;
 EXECUTE format('ALTER FUNCTION %I.penny_sticker_cycle_stage_artwork() SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_sticker_cycle_stage_artwork() FROM PUBLIC',ns);
END;
$secure$;
COMMIT;

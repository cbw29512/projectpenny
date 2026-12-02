BEGIN;
-- Fixed read-only status interface. Never return model output, artwork or credentials.
CREATE FUNCTION penny_sticker_cycle_status()
RETURNS TABLE(status text,task_id uuid)
LANGUAGE plpgsql STABLE SECURITY DEFINER AS $status$
DECLARE
 p sticker_cycle_permit%ROWTYPE;
 ctl record;
 gate record;
 current_task record;
 experiment record;
 t bigint:=floor(extract(epoch FROM statement_timestamp()))::bigint;
 base text;
BEGIN
 SELECT * INTO p FROM sticker_cycle_permit WHERE singleton;
 IF NOT FOUND OR t<p.issued_at OR t>=p.expires_at THEN
  RETURN QUERY SELECT 'permit_required'::text,NULL::uuid; RETURN;
 END IF;
 SELECT paused,rest_enabled INTO ctl FROM scheduler_control WHERE singleton;
 IF NOT FOUND OR ctl.paused OR penny_bridge_rest_closed(ctl.rest_enabled,t) THEN
  RETURN QUERY SELECT 'blocked'::text,NULL::uuid; RETURN;
 END IF;
 SELECT enabled,uncertain,cycle_token INTO gate FROM inference_runtime WHERE singleton;
 IF NOT FOUND OR NOT gate.enabled OR gate.uncertain THEN
  RETURN QUERY SELECT 'blocked'::text,NULL::uuid; RETURN;
 END IF;
 SELECT e.action,e.deadline INTO experiment FROM business_experiment_event e
 WHERE e.opportunity_id=p.opportunity_id ORDER BY e.sequence DESC LIMIT 1;
 IF NOT FOUND OR experiment.action<>'started' OR experiment.deadline<=t+5 THEN
  RETURN QUERY SELECT 'experiment_unavailable'::text,NULL::uuid; RETURN;
 END IF;
 IF NOT EXISTS(SELECT 1 FROM workshop_sticker_artifact a
      WHERE a.task_id=p.parent_task_id AND a.content_sha256=p.content_sha256)
 OR coalesce((SELECT q.revoked FROM sticker_quality_review q
      WHERE q.task_id=p.parent_task_id ORDER BY q.sequence DESC LIMIT 1),false) THEN
  RETURN QUERY SELECT 'source_unavailable'::text,NULL::uuid; RETURN;
 END IF;
 base:='workshop:'||p.opportunity_id::text||':sticker:quality:'||p.parent_task_id::text;
 SELECT w.id,w.state,w.idempotency_key,wt.requested_by,
        a.task_id IS NOT NULL AS staged INTO current_task
 FROM work_task w JOIN workshop_task wt ON wt.task_id=w.id
 LEFT JOIN workshop_sticker_artifact a ON a.task_id=w.id
 WHERE w.member_id IS NULL AND wt.opportunity_id=p.opportunity_id
 AND w.idempotency_key IN (base,base||':retry')
 ORDER BY (w.idempotency_key=base||':retry') DESC LIMIT 1;
 IF FOUND THEN
  IF current_task.requested_by<>p.reviewer_id THEN
   RETURN QUERY SELECT 'blocked'::text,NULL::uuid;
  ELSIF current_task.state IN ('queued','running') THEN
   RETURN QUERY SELECT 'waiting'::text,current_task.id;
  ELSIF current_task.state<>'succeeded' THEN
   RETURN QUERY SELECT ('task_'||current_task.state)::text,current_task.id;
  ELSIF current_task.staged THEN
   RETURN QUERY SELECT 'artifact_staged'::text,current_task.id;
  ELSIF gate.cycle_token IS NOT NULL OR EXISTS(SELECT 1 FROM work_task WHERE state IN ('queued','running')) THEN
   RETURN QUERY SELECT 'blocked'::text,NULL::uuid;
  ELSE
   -- Completed inference is not evidence that artwork passed validation.
   RETURN QUERY SELECT (CASE WHEN current_task.idempotency_key=base||':retry'
      THEN 'correction_result_ready' ELSE 'redesign_result_ready' END)::text,current_task.id;
  END IF;
 ELSIF gate.cycle_token IS NOT NULL OR EXISTS(SELECT 1 FROM work_task WHERE state IN ('queued','running')) THEN
  RETURN QUERY SELECT 'blocked'::text,NULL::uuid;
 ELSE
  RETURN QUERY SELECT 'redesign_not_requested'::text,NULL::uuid;
 END IF;
END;
$status$;
DO $secure$
DECLARE ns name:=current_schema();
BEGIN
 IF ns IS NULL OR ns IN ('pg_catalog','information_schema') OR ns LIKE 'pg_temp_%'
 THEN RAISE EXCEPTION 'trusted Penny schema required'; END IF;
 EXECUTE format('ALTER FUNCTION %I.penny_sticker_cycle_status() SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_sticker_cycle_status() FROM PUBLIC',ns);
END;
$secure$;
COMMIT;

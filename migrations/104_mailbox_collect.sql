BEGIN;
-- Return only the outcome of an exact, locally permitted mailbox task.
-- No arbitrary task ID or raw task history can be queried.
CREATE FUNCTION penny_mailbox_collect(p_message uuid,p_digest text)
RETURNS TABLE(task_id uuid,state text,status text,result text,compute_seconds bigint)
LANGUAGE sql SECURITY DEFINER AS $collect$
 SELECT w.id,w.state::text,o.status::text,
        CASE WHEN w.state='succeeded' AND o.status='succeeded' THEN o.result ELSE NULL END,
        o.compute_seconds::bigint
 FROM mailbox_work_permit p
 JOIN work_task w ON w.id=p.task_id
 LEFT JOIN task_outcome o ON o.task_id=w.id
 WHERE p.message_id=p_message AND p.inbox_sha256=p_digest
   AND NOT p.revoked AND w.member_id IS NULL
   AND w.idempotency_key='mailbox:'||p.message_id AND w.payload=p.prompt
$collect$;
DO $secure$
DECLARE ns name:=current_schema();
BEGIN
 IF ns IS NULL OR ns IN ('pg_catalog','information_schema') OR ns LIKE 'pg_temp_%'
 THEN RAISE EXCEPTION 'trusted Penny schema required'; END IF;
 EXECUTE format('ALTER FUNCTION %I.penny_mailbox_collect(uuid,text) SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
 EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_mailbox_collect(uuid,text) FROM PUBLIC',ns);
END;
$secure$;
COMMIT;

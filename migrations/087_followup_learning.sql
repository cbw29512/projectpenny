BEGIN;
-- Explicit admission binds a follow-up to its business family.
CREATE TABLE business_followup_source (
 task_id uuid PRIMARY KEY REFERENCES business_draft_task(task_id),
 root_id uuid NOT NULL REFERENCES business_opportunity(id)
);
CREATE TRIGGER business_followup_source_immutable BEFORE UPDATE OR DELETE ON business_followup_source
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON business_followup_source FROM PUBLIC;
CREATE OR REPLACE FUNCTION penny_inference_claim(p_cycle uuid)
RETURNS TABLE(task_id uuid,fence uuid,payload text,lease_until bigint,
              memory_enabled boolean,personal_memory_enabled boolean)
LANGUAGE plpgsql SECURITY DEFINER AS $claim$
DECLARE
    ctl scheduler_control%ROWTYPE;
    gate inference_runtime%ROWTYPE;
    chosen work_task%ROWTYPE;
    t bigint;
    new_fence uuid;
    new_lease bigint;
BEGIN
    SELECT * INTO ctl FROM scheduler_control WHERE singleton FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'scheduler unavailable'; END IF;
    SELECT * INTO gate FROM inference_runtime WHERE singleton FOR UPDATE;
    IF NOT FOUND OR NOT gate.uncertain OR p_cycle IS NULL OR
       gate.cycle_token IS DISTINCT FROM p_cycle OR
       gate.claim_cycle_token IS NOT DISTINCT FROM p_cycle
    THEN RAISE EXCEPTION 'invalid or consumed inference cycle'; END IF;
    -- Consume even an empty claim attempt, preventing arbitrary queue browsing.
    UPDATE inference_runtime SET claim_cycle_token=p_cycle WHERE singleton;
    t:=floor(extract(epoch FROM clock_timestamp()))::bigint;
    IF ctl.paused OR NOT gate.enabled OR
       penny_bridge_rest_closed(ctl.rest_enabled,t) THEN RETURN; END IF;
    IF EXISTS(SELECT 1 FROM work_task w WHERE w.state='running')
    THEN RAISE EXCEPTION 'active inference task'; END IF;
    WITH expired AS (
        UPDATE work_task SET state='expired' WHERE state='queued' AND deadline<=t
          RETURNING id
    ) INSERT INTO task_outcome SELECT id,'expired','deadline elapsed',t,0 FROM expired;
    -- Entitlement changes cancel queued tasks rather than moving them into
    -- a class with different capacity or permissions.
    WITH changed AS (
        UPDATE work_task w SET state='canceled'
          WHERE w.state='queued' AND w.member_id IS NOT NULL
          AND w.tier_snapshot IS DISTINCT FROM coalesce(
            (SELECT e.tier FROM scheduler_entitlement e
             WHERE e.member_id=w.member_id AND e.valid_until>t),0)
          RETURNING w.id
    ) INSERT INTO task_outcome SELECT id,'canceled','entitlement changed',t,0 FROM changed;
    IF EXISTS(SELECT 1 FROM work_task w WHERE w.state='queued'
              AND (w.submitted_at<0 OR w.submitted_at>t))
    THEN RAISE EXCEPTION 'invalid queue clock'; END IF;
    -- Exact scheduler policy: oldest aged task first; otherwise avoid the
    -- last member when possible, then minimize measured usage / target share.
    -- Integer multipliers 1/2/6 preserve the 60/30/10 ratios exactly.
    WITH usage AS (
        SELECT coalesce(sum(o.compute_seconds) FILTER (WHERE w.member_id IS NULL),0)::numeric AS business,
               coalesce(sum(o.compute_seconds) FILTER (WHERE w.tier_snapshot>0),0)::numeric AS supporter,
               coalesce(sum(o.compute_seconds) FILTER (WHERE w.tier_snapshot=0),0)::numeric AS free
        FROM task_outcome o JOIN work_task w ON w.id=o.task_id
        WHERE o.finished_at>t-86400
    ), candidates AS (
        SELECT w.*,w.submitted_at<=t-900 AS aged,
               CASE WHEN w.member_id IS NULL THEN 60
                    WHEN w.tier_snapshot>0 THEN 30 ELSE 10 END AS share,
               CASE WHEN w.member_id IS NULL THEN u.business
                    WHEN w.tier_snapshot>0 THEN u.supporter*2 ELSE u.free*6 END AS score
        FROM work_task w CROSS JOIN usage u WHERE w.state='queued' AND w.deadline>t
    ), eligible AS (
        SELECT c.* FROM candidates c WHERE
            CASE WHEN EXISTS(SELECT 1 FROM candidates a WHERE a.aged)
                 THEN c.aged
                 WHEN ctl.last_member_id IS NOT NULL AND EXISTS(
                      SELECT 1 FROM candidates a WHERE a.member_id IS DISTINCT FROM ctl.last_member_id)
                 THEN c.member_id IS DISTINCT FROM ctl.last_member_id
                 ELSE true END
    )
    SELECT w.* INTO chosen FROM eligible e JOIN work_task w ON w.id=e.id
      ORDER BY CASE WHEN e.aged THEN 0 ELSE e.score END,
               CASE WHEN e.aged THEN 0 ELSE -e.share END,
               CASE WHEN e.aged THEN 0 ELSE -coalesce(e.tier_snapshot,0) END,
               e.submitted_at,e.id LIMIT 1;
    IF NOT FOUND THEN RETURN; END IF;
    new_fence:=gen_random_uuid();
    new_lease:=least(chosen.deadline,t+CASE WHEN chosen.member_id IS NULL THEN 900 ELSE 120 END);
    UPDATE work_task w SET state='running',fence=new_fence,started_at=t,lease_until=new_lease
      WHERE w.id=chosen.id AND w.state='queued';
    IF NOT FOUND THEN RAISE EXCEPTION 'claim disappeared'; END IF;
    task_id:=chosen.id; fence:=new_fence; payload:=chosen.payload; lease_until:=new_lease;
    memory_enabled:=chosen.member_id IS NULL AND (
        starts_with(chosen.idempotency_key,'memory-informed:') OR EXISTS(
            SELECT 1 FROM business_followup_source f WHERE f.task_id=chosen.id));
    personal_memory_enabled:=chosen.member_id IS NOT NULL AND EXISTS(
        SELECT 1 FROM member_recall_scope s WHERE s.task_id=chosen.id AND s.member_id=chosen.member_id);
    RETURN NEXT;
END;
$claim$;

DO $secure$
DECLARE ns name:=current_schema();
BEGIN
    IF ns IS NULL OR ns IN ('pg_catalog','information_schema') OR ns LIKE 'pg_temp_%'
    THEN RAISE EXCEPTION 'trusted Penny schema required'; END IF;
    EXECUTE format('ALTER FUNCTION %I.penny_inference_claim(uuid) SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
    EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_inference_claim(uuid) FROM PUBLIC',ns);
END;
$secure$;
CREATE OR REPLACE FUNCTION penny_inference_business_recall(p_cycle uuid,p_task uuid,p_fence uuid)
RETURNS TABLE(source_task_id uuid,kind text,content text)
LANGUAGE plpgsql SECURITY DEFINER AS $recall$
DECLARE
    ctl scheduler_control%ROWTYPE;
    gate inference_runtime%ROWTYPE;
    task work_task%ROWTYPE;
    t bigint;
    topic text;
    business_root uuid;
    expression text;
    prefix constant text:=$prompt$Review supplied historical memories for the topic below. Return one JSON object with action (correct, consolidate, outdated, contradiction), sources (list of recalled source UUIDs), rationale (max 500 chars), replacement (max 1000 chars for correct/consolidate, null otherwise). Correct/outdated use one source; consolidate/contradiction use two or three distinct sources. Return {} if insufficient evidence. Do not claim verification. Topic: $prompt$;
    event_id uuid;
    record_row record;
    normalized text;
    seen text[]:=ARRAY[]::text[];
    selected uuid[]:=ARRAY[]::uuid[];
    remaining integer:=1500;
BEGIN
    SELECT * INTO ctl FROM scheduler_control WHERE singleton FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'scheduler unavailable'; END IF;
    SELECT * INTO gate FROM inference_runtime WHERE singleton FOR UPDATE;
    IF NOT FOUND OR NOT gate.uncertain OR p_cycle IS NULL OR
       gate.cycle_token IS DISTINCT FROM p_cycle OR
       gate.claim_cycle_token IS DISTINCT FROM p_cycle
    THEN RAISE EXCEPTION 'invalid inference cycle'; END IF;
    IF ctl.paused OR NOT gate.enabled THEN RETURN; END IF;
    t:=floor(extract(epoch FROM clock_timestamp()))::bigint;
    SELECT w.* INTO task FROM work_task w
      WHERE w.id=p_task AND w.fence=p_fence AND w.state='running'
        AND w.lease_until>t AND w.member_id IS NULL
        AND (starts_with(w.idempotency_key,'memory-informed:') OR EXISTS(
            SELECT 1 FROM business_followup_source f WHERE f.task_id=w.id));
    IF NOT FOUND THEN RETURN; END IF;
    IF EXISTS(SELECT 1 FROM memory_recall_event e WHERE e.task_id=p_task AND e.fence=p_fence)
    THEN RAISE EXCEPTION 'business recall already performed'; END IF;
    SELECT f.root_id INTO business_root FROM business_followup_source f WHERE f.task_id=task.id;
    IF business_root IS NOT NULL THEN
        -- Exact lineage, not lexical similarity or a caller-selected source.
        FOR record_row IN
            SELECT b.source_task_id,b.kind,b.content
            FROM business_memory b JOIN experiment_learning l ON l.task_id=b.source_task_id
            JOIN business_experiment_event e ON e.id=l.event_id
            JOIN business_opportunity o ON o.id=e.opportunity_id
            LEFT JOIN business_rank_lineage x ON x.opportunity_id=o.id
            WHERE coalesce(x.root_id,o.id)=business_root
              AND b.revoked_at IS NULL AND b.expires_at>t
            ORDER BY b.approved_at DESC,b.source_task_id LIMIT 24
        LOOP
            normalized:=btrim(regexp_replace(lower(record_row.content),'[[:space:]]+',' ','g'));
            IF normalized=ANY(seen) OR length(record_row.content)>remaining THEN CONTINUE; END IF;
            seen:=array_append(seen,normalized);
            selected:=array_append(selected,record_row.source_task_id);
            remaining:=remaining-length(record_row.content);
            EXIT WHEN cardinality(selected)=3;
        END LOOP;
    ELSE
    topic:=task.payload;
    IF starts_with(task.idempotency_key,'memory-informed:maintenance-') THEN
        IF starts_with(topic,prefix) THEN
            topic:=substring(topic FROM length(prefix)+1);
            IF length(topic)>1000 OR topic !~ '[^[:space:]]' THEN topic:=''; END IF;
        ELSE topic:=''; END IF;
    END IF;
    -- ASCII lexical terms only, stable first occurrence and bounded length.
    -- PostgreSQL lower/whitespace semantics require Unicode parity review.
    SELECT string_agg(s.word,' OR ' ORDER BY s.first_position) INTO expression
      FROM (SELECT m.parts[1] AS word,min(m.position) AS first_position
            FROM regexp_matches(lower(topic) COLLATE "C",'[a-z0-9]{2,32}','g')
              WITH ORDINALITY AS m(parts,position)
            WHERE m.parts[1]<>'or'
            GROUP BY m.parts[1] ORDER BY min(m.position) LIMIT 32) s;
    IF expression IS NOT NULL THEN
        FOR record_row IN
            WITH q AS (SELECT websearch_to_tsquery('pg_catalog.english'::regconfig,expression) AS terms)
            SELECT b.source_task_id,b.kind,b.content
            FROM business_memory b CROSS JOIN q
            WHERE b.revoked_at IS NULL AND b.expires_at>t
              AND to_tsvector('pg_catalog.english'::regconfig,b.content) @@ q.terms
            ORDER BY ts_rank(to_tsvector('pg_catalog.english'::regconfig,b.content),q.terms) DESC,
                     b.approved_at DESC,b.source_task_id LIMIT 24
        LOOP
            normalized:=btrim(regexp_replace(lower(record_row.content),'[[:space:]]+',' ','g'));
            IF normalized=ANY(seen) OR length(record_row.content)>remaining THEN CONTINUE; END IF;
            seen:=array_append(seen,normalized);
            selected:=array_append(selected,record_row.source_task_id);
            remaining:=remaining-length(record_row.content);
            EXIT WHEN cardinality(selected)=3;
        END LOOP;
    END IF;
    END IF;
    event_id:=gen_random_uuid();
    INSERT INTO memory_recall_event(id,task_id,fence,recorded_at,policy_version,rank_version,selected_count)
      VALUES(event_id,p_task,p_fence,t,'guardian-v0.22',CASE WHEN business_root IS NULL THEN 'english-lexical-v2-sql' ELSE 'business-lineage-v1' END,cardinality(selected));
    INSERT INTO memory_recall_source(event_id,source_task_id,position)
      SELECT event_id,s.id,s.position::integer FROM unnest(selected) WITH ORDINALITY AS s(id,position);
    -- The source audit and response are transactional; rollback on any error.
    RETURN QUERY SELECT b.source_task_id,b.kind,b.content FROM unnest(selected)
        WITH ORDINALITY AS s(id,position)
      JOIN business_memory b ON b.source_task_id=s.id ORDER BY s.position;
END;
$recall$;

DO $secure$
DECLARE ns name:=current_schema();
BEGIN
    IF ns IS NULL OR ns IN ('pg_catalog','information_schema') OR ns LIKE 'pg_temp_%'
    THEN RAISE EXCEPTION 'trusted Penny schema required'; END IF;
    EXECUTE format('ALTER FUNCTION %I.penny_inference_business_recall(uuid,uuid,uuid) SET search_path TO pg_catalog, %I, pg_temp',ns,ns);
    EXECUTE format('REVOKE ALL ON FUNCTION %I.penny_inference_business_recall(uuid,uuid,uuid) FROM PUBLIC',ns);
END;
$secure$;
COMMIT;

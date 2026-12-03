BEGIN;
-- Preserve the 083 projection and its ownership; append aggregate learning evidence.
-- Owner-controlled projection. A dedicated reader receives SELECT on this view
-- only, never base tables. Exclude visitor messages, raw prompts and outcomes.
CREATE OR REPLACE VIEW kiosk_snapshot WITH (security_barrier=true) AS
SELECT jsonb_build_object(
 'sampled_at',floor(extract(epoch FROM clock_timestamp()))::bigint,
 'paused',s.paused,'enabled',i.enabled,'uncertain',i.uncertain,
 'last_started',i.last_started,'last_result',i.last_result,
 'counts',(SELECT coalesce(jsonb_object_agg(state,n),'{}'::jsonb)
           FROM (SELECT state,count(*) AS n FROM work_task
                 WHERE member_id IS NULL GROUP BY state) q),
 'active',(SELECT jsonb_build_object(
     'kind',CASE WHEN w.task_id IS NOT NULL THEN 'workshop'
                 WHEN d.task_id IS NOT NULL THEN 'business draft'
                 WHEN t.idempotency_key LIKE 'memory-review:%' THEN 'memory review'
                 WHEN t.idempotency_key LIKE 'memory-informed:%' THEN 'memory-informed task'
                 ELSE 'internal task' END,
     'title',b.title,'started_at',t.started_at,'lease_until',t.lease_until)
   FROM work_task t LEFT JOIN workshop_task w ON w.task_id=t.id
   LEFT JOIN business_opportunity b ON b.id=w.opportunity_id
   LEFT JOIN business_draft_task d ON d.task_id=t.id
   WHERE t.state='running' AND t.member_id IS NULL),
 'visitor_busy',EXISTS(SELECT 1 FROM work_task WHERE state='running' AND member_id IS NOT NULL),
 'latest_plan',(SELECT jsonb_build_object('outcome',outcome,'recorded_at',recorded_at)
                FROM hourly_plan ORDER BY hour_slot DESC LIMIT 1),
 'latest_measurement',(SELECT jsonb_build_object(
     'title',b.title,'metric',b.metric,'target',b.target,
     'measured_count',e.measured_count,'recorded_at',e.recorded_at)
   FROM business_experiment_event e JOIN business_opportunity b ON b.id=e.opportunity_id
   WHERE e.action='measured' ORDER BY e.sequence DESC LIMIT 1),
 'finance',(SELECT CASE WHEN count(*)=0 THEN NULL ELSE jsonb_build_object(
     'net_receipts',coalesce(sum(amount) FILTER (WHERE kind='commercial_receipt'),0)-coalesce(sum(amount) FILTER (WHERE kind='commercial_refund'),0),
     'expenses',coalesce(sum(amount) FILTER (WHERE kind IN ('operating_expense','founder_paid_expense','payment_fee')),0),
     'recorded_cash',coalesce(sum(amount) FILTER (WHERE kind IN ('commercial_receipt','community_support','founder_funding')),0)-coalesce(sum(amount) FILTER (WHERE kind IN ('commercial_refund','operating_expense','payment_fee')),0),
     'community_support',coalesce(sum(amount) FILTER (WHERE kind='community_support'),0),
     'status','recorded_unreconciled') END
   FROM (SELECT kind,CASE WHEN reversal_of IS NULL THEN cents ELSE -cents END AS amount
         FROM vault_entry WHERE kind NOT IN ('founder_income','founder_expense')) v),
 'business_board',(SELECT coalesce(jsonb_agg(to_jsonb(card) ORDER BY card.updated_at DESC,card.opportunity_id),'[]'::jsonb)
   FROM (SELECT b.id AS opportunity_id,b.title,b.metric,b.target,e.measured_count,
     coalesce(e.recorded_at,b.created_at) AS updated_at,
     CASE WHEN coalesce(e.action,'proposed') IN ('proposed','approved')
            AND b.review_until<=floor(extract(epoch FROM now())) THEN 'expired'
          WHEN e.action='started' AND e.deadline<=floor(extract(epoch FROM now())) THEN 'overdue'
          ELSE coalesce(e.action,'proposed') END AS state,
     CASE WHEN e.action='measured' THEN
             CASE WHEN e.measured_count>=b.target THEN 'target_met' ELSE 'target_missed' END
          WHEN e.action IN ('stopped','rejected') THEN 'closed_unmeasured'
          WHEN coalesce(e.action,'proposed') IN ('proposed','approved')
            AND b.review_until<=floor(extract(epoch FROM now())) THEN 'closed_unmeasured'
          WHEN e.action='started' THEN 'working'
          ELSE 'new' END AS lane,
     f.direct_result_cents,
     CASE WHEN f.direct_result_cents IS NULL THEN 'unavailable' ELSE 'attributed_unreconciled' END AS finance_status
   FROM business_opportunity b
   LEFT JOIN LATERAL (SELECT action,recorded_at,deadline,measured_count
      FROM business_experiment_event WHERE opportunity_id=b.id ORDER BY sequence DESC LIMIT 1) e ON true
   LEFT JOIN LATERAL (SELECT sum(CASE WHEN j.reversal_of IS NULL THEN 1 ELSE -1 END *
       CASE WHEN j.kind='commercial_receipt' THEN j.cents ELSE -j.cents END) AS direct_result_cents
      FROM workshop_task w JOIN business_product p ON p.task_id=w.task_id
      JOIN business_product_finance a ON a.product_id=p.id
      JOIN vault_entry j ON a.entry_id=coalesce(j.reversal_of,j.id)
      WHERE w.opportunity_id=b.id AND j.kind IN ('commercial_receipt','commercial_refund',
          'operating_expense','founder_paid_expense','payment_fee')) f ON true
   ORDER BY coalesce(e.recorded_at,b.created_at) DESC,b.id LIMIT 32) card),
 'candidate_queue',(SELECT jsonb_build_object(
   'pending_count',count(*),
   'latest_title',(array_agg(c.title ORDER BY o.finished_at DESC,c.task_id))[1])
   FROM business_draft_candidate c
   JOIN task_outcome o ON o.task_id=c.task_id
   LEFT JOIN business_draft_promotion p ON p.task_id=c.task_id
   LEFT JOIN business_draft_disposition d ON d.task_id=c.task_id
   WHERE p.task_id IS NULL AND d.task_id IS NULL
     AND o.finished_at>floor(extract(epoch FROM now()))-604800),
 'think_events',(SELECT coalesce(jsonb_agg(to_jsonb(ev) ORDER BY ev.at DESC,ev.event_id),'[]'::jsonb)
   FROM (
     SELECT * FROM (
       SELECT 'plan:'||p.hour_slot AS event_id,p.recorded_at AS at,
         'planner' AS kind,p.outcome AS status,b.title
       FROM hourly_plan p LEFT JOIN business_opportunity b ON b.id=p.opportunity_id
       UNION ALL
       SELECT 'review:'||d.task_id,d.reviewed_at,'candidate_review',d.disposition,c.title
       FROM business_draft_disposition d JOIN business_draft_candidate c ON c.task_id=d.task_id
       UNION ALL
       SELECT 'experiment:'||e.id,e.recorded_at,'experiment',e.action,b.title
       FROM business_experiment_event e JOIN business_opportunity b ON b.id=e.opportunity_id
       UNION ALL
       SELECT 'task:'||t.id,o.finished_at,'business_task',o.status,coalesce(b.title,c.title)
       FROM work_task t JOIN task_outcome o ON o.task_id=t.id
       LEFT JOIN business_draft_task d ON d.task_id=t.id
       LEFT JOIN business_draft_candidate c ON c.task_id=t.id
       LEFT JOIN workshop_task w ON w.task_id=t.id
       LEFT JOIN business_opportunity b ON b.id=w.opportunity_id
       WHERE t.member_id IS NULL AND (d.task_id IS NOT NULL OR w.task_id IS NOT NULL)
       UNION ALL
       SELECT 'sticker-draft:'||c.task_id,c.created_at,'business_task',
         'sticker_specification_recorded',b.title
       FROM workshop_sticker_candidate c
       JOIN workshop_task w ON w.task_id=c.task_id
       JOIN business_opportunity b ON b.id=w.opportunity_id
       JOIN work_task t ON t.id=c.task_id WHERE t.member_id IS NULL
       UNION ALL
       SELECT 'sticker-render:'||a.task_id,a.created_at,'business_task',
         'sticker_prototype_rendered',b.title
       FROM workshop_sticker_artifact a
       JOIN workshop_task w ON w.task_id=a.task_id
       JOIN business_opportunity b ON b.id=w.opportunity_id
       JOIN work_task t ON t.id=a.task_id WHERE t.member_id IS NULL
       UNION ALL
       SELECT 'sticker-review:'||q.id,q.reviewed_at,'business_task',
         CASE WHEN q.revoked THEN 'sticker_review_revoked'
              WHEN q.legibility AND q.branding AND q.originality
                AND q.privacy AND q.completeness THEN 'sticker_review_passed'
              ELSE 'sticker_review_failed' END,b.title
       FROM sticker_quality_review q
       JOIN workshop_task w ON w.task_id=q.task_id
       JOIN business_opportunity b ON b.id=w.opportunity_id
       JOIN work_task t ON t.id=q.task_id WHERE t.member_id IS NULL
     ) events ORDER BY at DESC,event_id LIMIT 24
   ) ev),
 'business_rank',(SELECT coalesce(jsonb_agg(to_jsonb(r) ORDER BY r.score DESC,r.last_success DESC NULLS LAST,r.created_at DESC,r.root_id),'[]'::jsonb)
   FROM (SELECT root_id,title,score,missed,trials,last_success,created_at
     FROM business_performance_rank
     ORDER BY score DESC,last_success DESC NULLS LAST,created_at DESC,root_id LIMIT 32) r),
 'queued_work',(SELECT coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.submitted_at,q.task_id),'[]'::jsonb)
   FROM (SELECT t.id AS task_id,t.submitted_at,t.deadline,b.title,
     CASE WHEN w.task_id IS NOT NULL THEN 'workshop'
          WHEN d.task_id IS NOT NULL THEN 'business draft'
          WHEN t.idempotency_key LIKE 'memory-review:%' THEN 'memory review'
          WHEN t.idempotency_key LIKE 'memory-informed:%' THEN 'memory-informed task'
          ELSE 'internal task' END AS kind
     FROM work_task t LEFT JOIN workshop_task w ON w.task_id=t.id
     LEFT JOIN business_opportunity b ON b.id=w.opportunity_id
     LEFT JOIN business_draft_task d ON d.task_id=t.id
     WHERE t.state='queued' AND t.member_id IS NULL
     ORDER BY t.submitted_at,t.id LIMIT 8) q),
 'learning',jsonb_build_object(
   'active',(SELECT count(*) FROM business_memory
     WHERE revoked_at IS NULL AND expires_at>floor(extract(epoch FROM now()))),
   'pending',(SELECT count(*) FROM memory_candidate c
     WHERE c.scope='private_business' AND c.validation_state='quarantined'
       AND c.purged_at IS NULL AND c.review_until>now()
       AND NOT EXISTS(SELECT 1 FROM business_memory b WHERE b.source_task_id=c.source_task_id)),
   'recall_events',(SELECT count(*) FROM memory_recall_event),
   'recalled_records',(SELECT coalesce(sum(selected_count),0) FROM memory_recall_event),
   'last_recall_at',(SELECT max(recorded_at) FROM memory_recall_event)),
 'recent',(SELECT coalesce(jsonb_agg(to_jsonb(r) ORDER BY r.finished_at DESC,r.task_id),'[]'::jsonb)
   FROM (SELECT t.id AS task_id,o.finished_at,
       CASE WHEN w.task_id IS NOT NULL THEN 'workshop' ELSE 'business draft' END AS kind,
       coalesce(b.title,c.title) AS title,o.status,
       c.hypothesis,c.metric,c.target,a.content AS prototype
     FROM work_task t JOIN task_outcome o ON o.task_id=t.id
     LEFT JOIN business_draft_task d ON d.task_id=t.id
     LEFT JOIN business_draft_candidate c ON c.task_id=d.task_id
     LEFT JOIN workshop_task w ON w.task_id=t.id
     LEFT JOIN business_opportunity b ON b.id=w.opportunity_id
     LEFT JOIN workshop_artifact a ON a.task_id=w.task_id
     WHERE t.member_id IS NULL AND (d.task_id IS NOT NULL OR w.task_id IS NOT NULL)
     ORDER BY o.finished_at DESC,t.id LIMIT 5) r)
) AS snapshot
FROM scheduler_control s CROSS JOIN inference_runtime i
WHERE s.singleton AND i.singleton;
REVOKE ALL ON kiosk_snapshot FROM PUBLIC;
-- Existing live snapshot owner can differ from the migration principal.
-- Grant only the newly referenced dependencies to that existing owner.
DO $grant$
DECLARE owner_name name; dep regclass;
BEGIN
    SELECT pg_get_userbyid(relowner) INTO STRICT owner_name
    FROM pg_class WHERE oid='kiosk_snapshot'::regclass;
    FOREACH dep IN ARRAY ARRAY['business_memory'::regclass,'memory_candidate'::regclass,
        'memory_recall_event'::regclass]
    LOOP
        IF NOT has_table_privilege(owner_name,dep,'SELECT') THEN
            EXECUTE format('GRANT SELECT ON %s TO %I',dep,owner_name);
        END IF;
    END LOOP;
END
$grant$;
SELECT snapshot ? 'learning' AS learning_available FROM kiosk_snapshot;
COMMIT;

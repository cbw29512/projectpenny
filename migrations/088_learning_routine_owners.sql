BEGIN;
-- Existing installations may have routines owned by a different trusted
-- principal than the migration executor. Grant dependencies only to the
-- existing SECURITY DEFINER owners, never to the worker login or PUBLIC.
DO $repair$
DECLARE dependency record; owner_name name; rel_oid regclass;
BEGIN
    FOR dependency IN SELECT * FROM (VALUES
        ('penny_inference_complete_draft(uuid,uuid,uuid,text)','workshop_sticker_candidate','INSERT'),
        ('penny_inference_claim(uuid)','business_followup_source','SELECT'),
        ('penny_inference_business_recall(uuid,uuid,uuid)','business_followup_source','SELECT'),
        ('penny_inference_business_recall(uuid,uuid,uuid)','experiment_learning','SELECT'),
        ('penny_inference_business_recall(uuid,uuid,uuid)','business_rank_lineage','SELECT'),
        ('penny_inference_business_recall(uuid,uuid,uuid)','business_experiment_event','SELECT'),
        ('penny_inference_business_recall(uuid,uuid,uuid)','business_opportunity','SELECT')
    ) AS d(signature,relation_name,privilege_name)
    LOOP
        SELECT pg_get_userbyid(p.proowner) INTO STRICT owner_name
        FROM pg_proc p WHERE p.oid=to_regprocedure(dependency.signature)
          AND p.prosecdef;
        rel_oid:=to_regclass(dependency.relation_name);
        IF rel_oid IS NULL THEN RAISE EXCEPTION 'missing routine dependency'; END IF;
        IF NOT has_table_privilege(owner_name,rel_oid,dependency.privilege_name) THEN
            EXECUTE format('GRANT %s ON %s TO %I',
                dependency.privilege_name,rel_oid,owner_name);
        END IF;
    END LOOP;
END
$repair$;
COMMIT;

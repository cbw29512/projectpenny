BEGIN;
-- Existing installations may have different owners for the nested views.
-- Grant only the view dependency to the existing snapshot owner, never
-- to the kiosk login or PUBLIC. Preserve the existing projection ACL.
DO $$
DECLARE
    snapshot_owner name;
    rank_schema name;
    rank_name name;
BEGIN
    SELECT pg_get_userbyid(relowner) INTO STRICT snapshot_owner
    FROM pg_class WHERE oid='kiosk_snapshot'::regclass;
    SELECT n.nspname,c.relname INTO STRICT rank_schema,rank_name
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE c.oid='business_performance_rank'::regclass;
    IF NOT has_table_privilege(snapshot_owner,
           'business_performance_rank'::regclass,'SELECT') THEN
        EXECUTE format('GRANT SELECT ON %I.%I TO %I',
                       rank_schema,rank_name,snapshot_owner);
    END IF;
END
$$;
-- Fail the migration if the projection cannot be evaluated.
SELECT snapshot ? 'business_rank' AS ranking_available FROM kiosk_snapshot;
COMMIT;

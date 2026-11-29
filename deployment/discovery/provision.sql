-- Deliberate Maker-only deployment step, NOT an automatic migration.
-- Apply 090 after the existing learning provisioning. Rehearse on a protected clone.
BEGIN;
SET LOCAL search_path TO pg_catalog,public,pg_temp;
DO $prepare$
DECLARE r text;
BEGIN
 IF current_database()<>'penny' AND current_database() !~ '^penny_upgrade_[0-9]{8}_[0-9]{6}$'
 THEN RAISE EXCEPTION 'expected Penny or named upgrade rehearsal database'; END IF;
 IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)
 THEN RAISE EXCEPTION 'trusted database administrator required'; END IF;
 IF EXISTS(SELECT 1 FROM public.discovery_planner_permit)
 THEN RAISE EXCEPTION 'revoke existing permit before provisioning'; END IF;
 FOREACH r IN ARRAY ARRAY['penny_discovery_owner','penny_discovery_planner'] LOOP
  IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r) THEN
   EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',r);
  END IF;
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r AND
       (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
   OR EXISTS(SELECT 1 FROM pg_auth_members m JOIN pg_roles x ON x.oid IN (m.member,m.roleid)
       WHERE x.rolname=r)
  THEN RAISE EXCEPTION 'unsafe pre-existing planner role: %',r; END IF;
 END LOOP;
 -- Do not alter existing learning or other clients' privileges. The learning
 -- provisioning must already have removed PUBLIC TEMP and hardened routines.
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='penny_learning_planner')
    OR NOT has_function_privilege('penny_learning_planner','public.penny_learning_plan()','EXECUTE')
 THEN RAISE EXCEPTION 'existing learning provisioning required'; END IF;
 EXECUTE format('GRANT CONNECT ON DATABASE %I TO penny_discovery_planner',current_database());
 EXECUTE format('ALTER ROLE penny_discovery_planner IN DATABASE %I SET search_path TO public',current_database());
END;
$prepare$;

GRANT USAGE ON SCHEMA public TO penny_discovery_owner,penny_discovery_planner;
GRANT CREATE ON SCHEMA public TO penny_discovery_owner;
GRANT SELECT ON public.scheduler_control,public.inference_runtime,
 public.discovery_planner_permit,public.work_task,
 public.business_experiment_event,public.business_opportunity TO penny_discovery_owner;
-- Outcome and review contents are not needed: grant only the lineage columns.
GRANT SELECT (task_id,finished_at) ON public.task_outcome TO penny_discovery_owner;
GRANT SELECT (task_id) ON public.business_draft_task,public.business_draft_candidate,
 public.business_draft_promotion,public.business_draft_disposition TO penny_discovery_owner;
-- Row locking needs UPDATE on at least one column, not whole-table UPDATE.
GRANT UPDATE (singleton) ON public.scheduler_control,public.inference_runtime,
 public.discovery_planner_permit TO penny_discovery_owner;
GRANT INSERT ON public.work_task,public.business_draft_task TO penny_discovery_owner;
GRANT EXECUTE ON FUNCTION public.penny_bridge_rest_closed(boolean,bigint) TO penny_discovery_owner;
ALTER FUNCTION public.penny_discovery_plan() OWNER TO penny_discovery_owner;
REVOKE CREATE ON SCHEMA public FROM penny_discovery_owner;
GRANT EXECUTE ON FUNCTION public.penny_discovery_plan() TO penny_discovery_planner;

-- Existing trusted operator, not the planner, can arm and revoke.
GRANT SELECT,INSERT,UPDATE,DELETE ON public.discovery_planner_permit TO penny_rehearsal;

DO $audit$
DECLARE target oid:='penny_discovery_planner'::regrole;
BEGIN
 IF has_schema_privilege(target,'public','CREATE')
  OR has_database_privilege(target,current_database(),'CREATE,TEMP')
  OR EXISTS(SELECT 1 FROM pg_namespace n WHERE n.nspname NOT IN ('public','information_schema')
    AND NOT starts_with(n.nspname,'pg_') AND has_schema_privilege(target,n.oid,'USAGE,CREATE'))
  OR EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND CASE WHEN c.relkind='S' THEN
      c.relowner=target OR has_sequence_privilege(target,c.oid,'USAGE,SELECT,UPDATE')
    WHEN c.relkind IN ('r','p','v','m','f') THEN
      c.relowner=target OR has_table_privilege(target,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
      OR has_any_column_privilege(target,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
    ELSE false END)
  OR EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public' AND (p.proowner=target OR
      (p.oid<>to_regprocedure('public.penny_discovery_plan()') AND has_function_privilege(target,p.oid,'EXECUTE'))
      OR has_function_privilege(target,p.oid,'EXECUTE WITH GRANT OPTION')))
  OR NOT has_function_privilege(target,'public.penny_discovery_plan()','EXECUTE')
 THEN RAISE EXCEPTION 'effective planner privilege audit refused'; END IF;
END;
$audit$;

-- No permit exists and the restricted role cannot log in yet.
SET LOCAL ROLE penny_discovery_planner;
SELECT status FROM public.penny_discovery_plan();
RESET ROLE;
COMMIT;

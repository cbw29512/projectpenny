-- Maker-only after migrations 090–092. No scheduler, inference or public
-- role changes. Rehearse on a protected restore before applying to Penny.
BEGIN;
SET LOCAL search_path TO pg_catalog,public,pg_temp;
DO $check$
BEGIN
 IF current_database()<>'penny' AND current_database() !~ '^penny_upgrade_[0-9]{8}_[0-9]{6}$'
 THEN RAISE EXCEPTION 'expected Penny or protected upgrade database'; END IF;
 IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)
 THEN RAISE EXCEPTION 'trusted database administrator required'; END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='penny_rehearsal')
 THEN RAISE EXCEPTION 'existing operator required'; END IF;
 IF EXISTS(SELECT 1 FROM public.shop_edit_permit)
 THEN RAISE EXCEPTION 'revoke shop permits before provisioning'; END IF;
END;
$check$;
GRANT SELECT,INSERT ON public.sticker_listing_version,public.shop_edit_task,
 public.shop_edit_applied TO penny_rehearsal;
GRANT SELECT,INSERT,UPDATE,DELETE ON public.shop_edit_permit TO penny_rehearsal;
-- Existing preview dependencies are required even when no preview exists.
-- Do not grant feedback member IDs or raw suggestion content.
GRANT SELECT ON public.workshop_preview TO penny_rehearsal;
GRANT SELECT (preview_id) ON public.workshop_preview_withdrawal TO penny_rehearsal;
GRANT SELECT (id,preview_id,preview_sha256,usefulness,purchase_interest,withdrawn_at)
 ON public.workshop_feedback TO penny_rehearsal;
GRANT SELECT (feedback_id,preview_sha256,verdict)
 ON public.workshop_feedback_review TO penny_rehearsal;
GRANT SELECT (task_id,format_version,content,content_sha256,result_sha256)
 ON public.workshop_artifact TO penny_rehearsal;
DO $audit$
DECLARE r record; t text;
BEGIN
 -- Refuse accidental inherited or default grants on the new relations.
 FOR r IN SELECT oid,rolname FROM pg_roles
  WHERE rolname IN ('penny_inference','penny_kiosk','penny_learning_planner',
    'penny_discovery_planner')
 LOOP
  FOREACH t IN ARRAY ARRAY['sticker_listing_version','shop_edit_task',
      'shop_edit_applied','shop_edit_permit'] LOOP
   IF has_table_privilege(r.oid,'public.'||t,
     'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
    OR has_any_column_privilege(r.oid,'public.'||t,'SELECT,INSERT,UPDATE,REFERENCES')
   THEN RAISE EXCEPTION 'unexpected shop privilege for % on %',r.rolname,t; END IF;
  END LOOP;
 END LOOP;
END;
$audit$;
COMMIT;

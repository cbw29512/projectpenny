BEGIN;
ALTER TABLE hourly_plan DROP CONSTRAINT hourly_plan_outcome_check;
ALTER TABLE hourly_plan ADD CONSTRAINT hourly_plan_outcome_check
 CHECK(outcome IN ('scheduled','paused','blocked','busy','no_eligible_work','admission_refused','overdue_review_required'));
COMMIT;

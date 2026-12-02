BEGIN;
-- Both prototype formats share the same preview/feedback identities.
-- Keep database-enforced artifact existence for each format.
ALTER TABLE workshop_preview
    ADD COLUMN source_format text NOT NULL DEFAULT 'checklist-text-v1'
        CHECK(source_format IN ('checklist-text-v1','sticker-svg-v1')),
    ADD COLUMN checklist_source uuid GENERATED ALWAYS AS
        (CASE WHEN source_format='checklist-text-v1' THEN task_id END) STORED,
    ADD COLUMN sticker_source uuid GENERATED ALWAYS AS
        (CASE WHEN source_format='sticker-svg-v1' THEN task_id END) STORED;
ALTER TABLE workshop_preview
    ADD FOREIGN KEY(checklist_source) REFERENCES workshop_artifact(task_id),
    ADD FOREIGN KEY(sticker_source) REFERENCES workshop_sticker_artifact(task_id),
    ADD FOREIGN KEY(task_id) REFERENCES workshop_task(task_id);
ALTER TABLE workshop_preview DROP CONSTRAINT workshop_preview_task_id_fkey;
COMMIT;

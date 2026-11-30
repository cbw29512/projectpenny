"""Exercise actual scoped-role provisioning and fixed correction entrypoint."""
import time
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from database_fixture import DSN, migration_paths
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.scheduler.storage import TaskStore
from penny.business.sticker_cycle_authority import arm, revoke
from penny.business.sticker_cycle import permitted_tick
from penny.business.sticker_retry_ticket import prepare_retry
from penny.business.sticker_render_ticket import prepare_render
from penny.business.sticker_quality import inspect_private
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class StickerProvisionTests(unittest.TestCase):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def test_provisioned_roles_are_separate_and_executor_can_admit(self):
        roles = ("penny_rehearsal","penny_inference","penny_kiosk",
                 "penny_learning_owner","penny_learning_planner",
                 "penny_sticker_cycle_owner","penny_sticker_cycle_reader",
                 "penny_sticker_retry_owner","penny_sticker_retry_executor",
                 "penny_sticker_render_owner","penny_sticker_render_executor")
        db = "penny_upgrade_"+time.strftime("%Y%m%d_%H%M%S",time.gmtime())
        with psycopg.connect(DSN,autocommit=True) as admin:
            self.assertEqual(admin.info.dbname,"penny_test")
            self.assertIsNone(admin.execute("SELECT 1 FROM pg_roles WHERE rolname=ANY(%s)",
                                            (list(roles),)).fetchone())
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(db)))
            try:
                for role in roles[:3]:
                    admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
                self.dsn = make_conninfo(DSN,dbname=db,options="-c search_path=public")
                self.store = TaskStore(self.dsn)
                with psycopg.connect(self.dsn,autocommit=True) as conn:
                    for path in migration_paths():
                        conn.execute(path.read_text())
                    for path in ("deployment/learning/provision.sql",
                                 "deployment/sticker-cycle/provision.sql",
                                 "deployment/sticker-cycle/provision-retry.sql",
                                 "deployment/sticker-cycle/provision-render.sql"):
                        conn.execute(Path(path).read_text())
                    for role,other in (("penny_sticker_cycle_reader","penny_sticker_cycle_request_retry()"),
                                       ("penny_sticker_retry_executor","penny_sticker_cycle_status()"),
                                       ("penny_sticker_render_executor","penny_sticker_cycle_request_retry()")):
                        self.assertFalse(conn.execute("SELECT has_function_privilege(%s,%s,'EXECUTE')",
                                                      (role,other)).fetchone()[0])
                        self.assertFalse(conn.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname=%s",
                                                      (role,)).fetchone()[0])
                parent,brain,artifact = self.prepare()
                with psycopg.connect(self.dsn) as conn:
                    target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                          (parent,)).fetchone()[0]
                permit = arm(self.dsn,parent,target,digest=artifact["content_sha256"],
                             reviewer=uuid4(),seconds=300,confirmed=True)
                self.assertIsNotNone(permit)
                self.assertEqual(permitted_tick(self.dsn,permit)["status"],"redesign_queued")
                brain.generate.return_value = fixture.BAD
                self.assertEqual(inference_tick(self.dsn,brain),"completed")
                self.assertTrue(prepare_retry(self.dsn,permit,confirmed=True))
                with psycopg.connect(self.dsn,autocommit=True) as conn:
                    conn.execute("SET ROLE penny_sticker_cycle_reader")
                    self.assertEqual(conn.execute("SELECT status FROM penny_sticker_cycle_status()").fetchone(),
                                     ("redesign_result_ready",))
                    conn.execute("RESET ROLE")
                    conn.execute("SET ROLE penny_sticker_retry_executor")
                    status,task = conn.execute("SELECT * FROM penny_sticker_cycle_request_retry()").fetchone()
                    self.assertEqual(status,"accept")
                    for query in ("SELECT * FROM work_task","SELECT * FROM sticker_cycle_retry_ticket",
                                  "SELECT * FROM penny_sticker_cycle_status()"):
                        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                            conn.execute(query)
                    conn.execute("RESET ROLE")
                brain.generate.return_value = fixture.NEW
                self.assertEqual(inference_tick(self.dsn,brain),"completed")
                self.assertTrue(prepare_render(self.dsn,permit,confirmed=True))
                with psycopg.connect(self.dsn,autocommit=True) as conn:
                    conn.execute("SET ROLE penny_sticker_render_executor")
                    self.assertEqual(conn.execute("SELECT * FROM penny_sticker_cycle_stage_artwork()").fetchone(),
                                     ("staged_private_artwork",task))
                    for query in ("SELECT * FROM workshop_sticker_artifact",
                                  "SELECT * FROM sticker_cycle_render_ticket",
                                  "SELECT * FROM penny_sticker_cycle_request_retry()"):
                        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                            conn.execute(query)
                    conn.execute("RESET ROLE")
                self.assertEqual(inspect_private(self.dsn,task)["quality_status"],"unreviewed")
                self.assertTrue(revoke(self.dsn,permit.permit_id,confirmed=True))
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
                for role in reversed(roles):
                    admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))

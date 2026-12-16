"""Test v5 against a synthetic replica of the observed v4 contract."""
import ast
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from dashboard_truth_v5_reader import upgrade_v5_reader

HELPER = (ROOT/"scripts/dashboard_run_evidence.py").read_text()
REMOTE = '''
import json, sqlite3
BACKLOG = frozenset(("fixture",))
mac_memory=observe_mac_memory()
with sqlite3.connect("fixture") as conn:
    conn.execute('PRAGMA query_only=ON')
    conn.execute('BEGIN')
    cards = conn.execute("SELECT idempotency_key FROM tasks").fetchall()
    for card in cards:
        card.update(card_evidence(conn,card,sampled))
    print(json.dumps(dict(schema='penny-native-cards/v4',sampled_at=sampled,cards=cards,mac_memory=mac_memory)))
'''
SOURCE = "REMOTE = " + repr(REMOTE) + "\n" + '''
def validate_memory(m,now):
    return m
def validate(row, now):
    if row["schema"] != "penny-native-cards/v4":
        return None
    seen=set()
    for card in row["cards"]:
            if set(card) != {"id","title","status","assignee","admission","receipt","input_requested"}:
                raise ValueError("Unexpected card fields")
            if card["id"] in seen:
                raise ValueError("Duplicate card")
            seen.add(card["id"])
    return {**row,"mac_memory":validate_memory(row["mac_memory"],now) if row["mac_memory"] is not None else None}
def fetch():
    return "unchanged"
'''


class V5ReaderTests(unittest.TestCase):
    def test_existing_memory_and_backlog_preserved(self):
        new=upgrade_v5_reader(SOURCE,HELPER)
        ns={}
        exec(new,ns)
        expected=HELPER+"\n"+REMOTE.replace(
            "        card.update(card_evidence(",
            "        card.update(project_run(conn,card,sampled))\n        card.update(card_evidence(",
        ).replace("penny-native-cards/v4","penny-native-cards/v5")
        self.assertEqual(ns["REMOTE"],expected)
        self.assertEqual(ns["fetch"](),"unchanged")
        memory={"schema":"penny-mac-memory/v1","sampled_at":90}
        card=dict(id="g",title="Garden",status="blocked",assignee="penny",
                  admission="not_applicable",receipt="not_applicable",input_requested=False,
                  claim="none",last_run={"id":1,"ended_at":85,"outcome":"timed_out","source":"outcome"})
        row={"schema":"penny-native-cards/v5","sampled_at":90,"cards":[card],"mac_memory":memory}
        self.assertEqual(ns["validate"](row,90)["mac_memory"],memory)
        card["last_run"]["outcome"]="raw error text"
        with self.assertRaises(ValueError):
            ns["validate"](row,90)

    def test_unknown_installed_revision_refuses(self):
        for bad in (SOURCE.replace("penny-native-cards/v4","penny-native-cards/v3"),
                    SOURCE.replace("mac_memory=mac_memory","memory=mac_memory"),
                    SOURCE.replace(repr(REMOTE), repr(REMOTE.replace("conn.execute('BEGIN')","pass"))),
                    SOURCE.replace("idempotency_key","foreign_column")):
            with self.assertRaises(ValueError):
                upgrade_v5_reader(bad,HELPER)
        with self.assertRaises(ValueError):
            upgrade_v5_reader(upgrade_v5_reader(SOURCE,HELPER),HELPER)

if __name__ == "__main__":
    unittest.main()

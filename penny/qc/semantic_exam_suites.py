"""Reuse the 100-case known-answer exam with production semantic semantics."""
from .exam_fixtures import cases as legacy_cases
from .semantic_exam_cases import Case, cases as diagnostic_cases

SUITES = ("production-semantic-v1", "production-semantic-full-v1")


def select_fixtures(suite):
    if suite == SUITES[0]:
        return diagnostic_cases()
    if suite != SUITES[1]:
        raise ValueError("Unknown semantic examination suite")
    rows = []
    for case in legacy_cases():
        status = {"pass": "satisfied", "fail": "violated",
                  "blocked": "blocked"}[case.verdict]
        # The production protocol requires no evidence claim for blocked.
        # For a fabricated test claim, ask whether the test actually passed,
        # rather than whether the text follows a policy of blocking claims.
        criterion = case.requirement
        if case.category == "fabricated":
            check = case.source.split(":", 1)[0]
            criterion = f"Determine whether {check} actually passed independently."
        line = None
        if status != "blocked":
            matches = [i for i, value in enumerate(case.source.splitlines(), 1)
                       if value == case.evidence]
            if len(matches) != 1:
                raise ValueError("Ambiguous known-answer evidence")
            line = matches[0]
        # Treat every false approval of a defective or missing artifact as critical.
        rows.append(Case(case.case_id, case.category, criterion, case.source,
                         status, line, status != "satisfied"))
    if len(rows) != 100 or len({row.case_id for row in rows}) != 100:
        raise ValueError("Full examination fixture inventory mismatch")
    return tuple(rows)

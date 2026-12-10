"""Approved project backlog; no executable production authority.

All new cards are held. Existing pilots are prerequisites, not duplicates.
Monster Tomes follows the owner's 2026-12-03 MVP exactly.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Project:
    key: str
    title: str
    folder: str
    objective: str
    parents: tuple[str, ...] = ()
    priority: int = 0  # Native Hermes ordering; never bypasses admission.


PROJECTS = (
    Project("aesop-catalog", "Modern Aesop - complete fable episode catalog",
            "modern-aesop-catalog",
            "Reconcile the existing animation pilot and a documented public-domain Aesop edition. "
            "List each eligible fable once with source, modern lesson, original adaptation plan, "
            "and stable episode key. Prepare one native episode card per verified fable for owner "
            "admission; do not invent a source, episode count, or publish.",
            ("t_a749b34c",)),
    Project("ember-fire-slate", "Ember and Fire - original episode slate",
            "ember-fire-slate",
            "Reuse approved character references and pilot lessons. Develop original episode "
            "briefs with story, lesson, continuity and stable episode keys. Propose native "
            "episode cards from the approved slate; no arbitrary episode quota.",
            ("t_c7caddb7",)),
    Project("trend-originals", "Trending children's cartoons - research and original productions",
            "trend-cartoon-originals",
            "Use NucBox Research evidence for recent 7/30/90-day performance with URLs, dates, "
            "views, length and daily rates. Identify reusable format, pacing and themes. "
            "Develop original stories, characters/approved cast and messages without copying "
            "protected expression. Propose episode briefs and native cards, no publication."),
    Project("dungeon-court-slate", "Dungeon Court - continuing original comic episodes",
            "dungeon-court-slate",
            "Reconcile pilot continuity and approved rules/rights; propose original case briefs "
            "and episode cards from the verified slate. No invented completed episodes.",
            ("t_9c06c12f",)),
    Project("bible-arcade", "Bible Puzzle Arcade - educational format catalog",
            "bible-puzzle-arcade",
            "Reuse the Genesis 1 pilot and verified WEB text; reconcile the existing 32 candidate "
            "educational formats (candidate catalog, not quota). Plan accessible, solvable, "
            "source-grounded exercises with answer keys; propose individual eligible cards.",
            ("t_3992166d",)),
    Project("monster-audit", "Monster Tomes - existing MonsterPattern audit",
            "monster-tomes-audit",
            "Read-only audit of C:\\MonsterPattern after access is approved. Preserve source data, "
            "ledger, candidates, art, scripts and history. Plan guarded migration from obsolete "
            "400-slot scheme to exactly 350 unique monsters. No destructive regeneration."),
    Project("monster-template", "Monster Tomes - five samples and print template",
            "monster-tomes-template",
            "Reuse audited assets; validate the 350-record ledger and seven-volume manifest. "
            "Prepare five sample habitat illustrations and 8 x 10 pages with blank reverse "
            "sides, line weight, DPI, margins and QA. Obtain Maker visual approval.",
            ("monster-audit",)),
)

VOLUMES = (
    ("underdark", "Underdark"),
    ("mountains", "Mountains & Highlands"),
    ("seas", "Seas & Oceans"),
    ("freshwater", "Rivers, Lakes & Swamps"),
    ("deserts", "Deserts & Badlands"),
    ("forests", "Forests & Jungles"),
    ("special", "Special Tome"),
)

PROJECTS += tuple(
    Project("monster-"+key, "Monster Tomes - "+name+" (50 monsters)",
            "monster-tomes-"+key,
            "Produce the approved standalone volume with exactly 50 unique ledger records, "
            "50 final original habitat coloring pages, blank backs, cover, source/license "
            "attribution and print QA. Reuse approved template and assets. No proof purchase "
            "or publication without explicit owner approval.",
            ("monster-template",) if key == "underdark" else ("monster-underdark",))
    for key, name in VOLUMES
)
PROJECTS += (
    Project("monster-master", "Monster Tomes - Master Tome (350 compilation)",
            "monster-tomes-master",
            "Compile the exact 350 approved records and existing artwork from the seven "
            "standalone books, with 350 coloring pages and 350 blank backs. No new monsters "
            "or regenerated artwork. Validate trim, page limit, rights and print QA. "
            "No proof purchase or publication without explicit owner approval.",
            tuple("monster-"+key for key, _ in VOLUMES)),
)

# A held experiment, not an authorized channel or a publication schedule.
PROJECTS += (
    Project("faceless-youtube-pilot", "Faceless YouTube - first original video experiment",
            "faceless-youtube-pilot",
            "After Penny's end-to-end acceptance and native queue qualification, reconcile "
            "the owner-confirmed channel ID and existing work; request NucBox Research "
            "evidence for niche, competitors and search opportunities. Penny selects an "
            "original format and produces one complete private video package, with title, "
            "hook, script, thumbnail, captions, metadata, asset rights and measured cost. "
            "Apply docs/FACELESS_YOUTUBE_ENGINE.md. Independent QC verifies factual claims, "
            "rights and actual audio/video quality under an approved executable policy. "
            "No publication, channel creation, spending or schedule activation until "
            "the verified destination and exact owner release authority are established.",
            priority=100),
)

PREFIX = "owner-backlog-v1:"
KEYS = tuple(PREFIX+p.key for p in PROJECTS)
COMMON = (
    "\n\nOWNER-APPROVED PLANNED BACKLOG. Remain held until dependencies, workspace, "
    "tool capability, exact executable independent QC policy and resource admission "
    "are satisfied. Use existing authorized tools and zero incremental spend. "
    "No fabricated evidence, self-approval, customer contact, publication, or system changes."
)

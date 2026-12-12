"""Owner-side pilot card definitions; no scheduler or production authority."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Pilot:
    key: str
    title: str
    folder: str
    pattern: str
    objective: str
    parents: tuple[str, ...] = ()


PILOTS = (
    Pilot("bible", "Pilot 01 - Genesis 1 educational puzzle pack",
          "web-bible-learning", r"bible|genesis|scripture|crossword",
          "Research educational puzzle formats. Create an original Genesis 1 learning pack "
          "with answer keys and learning objectives. Preserve the approved WEB text exactly. "
          "Verify quotations, references, source-grounded answers, solvability and actual rendered pages.",
          ("t_15b3dc44",)),
    Pilot("coloring", "Pilot 03 - D&D monster coloring pages",
          "pilot-monster-coloring", r"coloring|colouring",
          "Create five original printable D&D monster coloring pages. Verify approved SRD edition, "
          "rights, creature details, actual line art, margins and page count."),
    Pilot("adventure", "Pilot 04 - D&D one-shot adventure",
          "pilot-dnd-adventure", r"one.shot|adventure",
          "Create one complete playable original D&D adventure. Verify approved edition, rights, "
          "mechanics, encounter math, required maps and handouts."),
    Pilot("dungeon-court", "Pilot 05 - Dungeon Court comic",
          "pilot-dungeon-court", r"dungeon.court",
          "Create one original complete comic episode. Verify continuity, humor, narrative, rights, "
          "applicable rules and actual rendered page readability."),
    Pilot("aesop", "Pilot 06 - Modern Aesop animation",
          "pilot-modern-aesop", r"aesop|fable",
          "Produce one playable modernized fable with original expression, verified source rights, "
          "age-appropriate lesson, visuals, dialogue, timing and audio sync."),
    Pilot("ember-fire", "Pilot 07 - Ember and Fire animation",
          "pilot-ember-fire", r"ember|original children's",
          "Produce one original playable episode using approved character references. Verify "
          "continuity, age suitability, story, rights, visuals and audio sync."),
)

COMMON = (
    "\n\nSUPERVISED PRODUCTION PILOT\n"
    "Research comparable products and teaching or production methods without copying protected content.\n"
    "Use existing authorized tools; zero incremental spending.\n"
    "Establish an approved complete deliverable and acceptance contract before production.\n"
    "Record actual research references, tools, tests, time, failures and limitations.\n"
    "Submit actual deliverables to independent QC, correct evidenced defects and retain verified lessons.\n"
    "No fabrication, self-approval, publication, customer contact, installation or system changes.\n"
    "Remain held pending approved executable policy and qualified capability admission."
)

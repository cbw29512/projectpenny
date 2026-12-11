# Unified visual storytelling engine

Owner-selected extension of Project Penny, not a new service or scheduler.

## Definition of done

One validated project, reusable character/environment/prop references and
story beats feed selected coloring book, comic book and comic video outputs.
Each selected product is fully rendered, independently inspected, repaired
within its native budget, exact-byte delivered, and held for owner release.
Quality outranks speed. Existing Hermes authority, budget, rights and
independent acceptance rules remain unchanged.

## Data and state

penny.visual-story/v1 is creative project data, not an approved release
contract. Characters carry appearance and continuity; environments and props
carry explicit descriptions; beats identify story events. Assets link these
inventories to a beat and explicit line-art or color-comic style. Book layout
defines trim and margin in thousandths of an inch and non-overlapping panel
rectangles in thousandths of the printable area. Captions are external layout
text, not generated text inside images. Video specifies asset, narration,
camera and subject motion. The same beat can use format-specific artwork;
reuse a color asset only when its framing and rights fit both products.

Lifecycle: validated project -> compiled jobs -> generated candidates ->
independent findings -> scoped rework or hold -> accepted exact assets ->
format export -> independent final package review -> owner-authorized release.
A compiler result is not an accepted asset or commissioned task.

## Current implementation

Run from repository root:
python -m scripts.visual_story_compile examples/visual_story/lighthouse.json NEW_OUTPUT

The compiler emits hash-bound print jobs, a video shot plan consumed by the
existing SDXL graph and a video asset mapping. The example is a fictional
two-beat qualification fixture, not a market-validated product. No paid
service or new dependency. The existing video engine supports one visible
character and up to 24 shots; the adapter refuses unsupported multi-cast
work rather than dropping characters. Multi-cast reference generation,
per-format image dimensions, print image generation, page rendering/PDF,
lettering, full-episode video assembly, actual audio/vision qualification,
rights evidence and authenticated Hermes orchestration remain outstanding.

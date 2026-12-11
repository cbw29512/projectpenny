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

## Draft print production

Use python -m scripts.generate_print_artwork JOBS KIND CHECKPOINT NEW_OUTPUT.
The shared SDXL graph renders two candidates per asset, with project-specific
cast and aspect ratio. Coloring direction requests clean closed black outlines
on white, not grayscale conversion of color panels. Reference conditioning
and actual visual review remain required before final acceptance.

After independent candidate selection, use a penny.story-print-selection/v1
JSON record with job_sha256, report_sha256 and ordered assets [{asset,sha256}].
Run python -m scripts.export_story_interior JOBS KIND ARTWORK SELECTION NEW_OUTPUT.
Requires Pillow and ReportLab in an approved isolated environment; no automatic
installation. See https://docs.reportlab.com/reportlab/userguide/ch2_graphics/ .
The exporter embeds selected PNGs without stretching or cropping, reserves
caption space, validates fit and records effective pixel density per panel.
300 DPI is a provisional interior resolution target, not a universal publisher
requirement. Native SDXL may fall below it; no fake DPI or silent upscaling.
This is a draft interior, not a cover, final print package or accepted product.
Actual PDF rendering, page inspection, font embedding, Unicode lettering,
rights/print specifications, qualified higher-resolution path and native QC
remain outstanding. Existing CI now explicitly discovers media unit tests;
previous green runs did not establish coverage of these newer suites.

## Independent exported-interior inspection

Run python -m scripts.inspect_story_interior JOBS KIND ARTWORK SELECTION
EXPORTED NEW_EVIDENCE ABSOLUTE_POPPLER_BIN_DIR in the isolated inspection
runtime with Pillow and existing pdfinfo, pdfimages, pdftotext, pdftoppm.
The inspector independently checks exact PDF and source hashes, page count,
trim/crop/media boxes, rotation, embedded image count, source dimensions,
actual embedded resolution, caption text and every rendered page's nonblank
content and safe margins. Preserve 150-DPI rendered evidence and exact hashes
for later visual review. No PDF metadata-only DPI pass. No automatic install,
new scheduler, perceptual acceptance, font embedding certification, cover,
physical print proof or release permission. Image resolution below 300 DPI
is reported rather than hidden. Poppler invocation is a private qualification
path, not a new protected native execution route.

## Learned print enhancement candidate

Use python -m scripts.enhance_print_artwork JOBS KIND ARTWORK SELECTION
COMFY_WORKSPACE INSTALLED_MODEL NEW_OUTPUT. Reuse the native LoadImage,
UpscaleModelLoader, ImageUpscaleWithModel and SaveImage graph documented at
https://github.com/Comfy-Org/ComfyUI/blob/master/comfy_extras/nodes_upscale_model.py .
Only an explicit installed model is accepted; no model download, service
mutation or fallback. Preserve original selected bytes and exact provenance.
Skip resampling if the source already meets the density target. Reject
aspect changes, insufficient effective density and oversized output. Output
uses the existing print candidate schema and requires a fresh selection and
perceptual comparison to the original, especially closed coloring contours,
clean whites, character details and absence of artificial textures. A larger
pixel count is not native detail or independent acceptance. Actual model
choice, model checksum/licensing, memory admission, visual comparison,
transport size and physical PDF qualification remain open.

## Real print pipeline smoke qualification

Before generating production art, run the explicit synthetic-only exam:
python -m scripts.qualify_print_pipeline NEW_OUTPUT ABSOLUTE_POPPLER_BIN_DIR
This uses actual Pillow PNG generation, ReportLab export and Poppler
inspection on both product formats, including exact source/selection hashes,
positive 300-DPI geometry gates, captions and all rendered pages. Synthetic
art is deliberately not a product. No model call, service changes, auto-install,
perceptual quality claim or production acceptance. The earlier unit tests
alone do not establish this target runtime gate. Record exact tool versions
and retain qualification.json and rendered evidence for the host exam.

## Observed MacBook inventory and trial admission

Owner console confirms Pillow 12.3.0 and ReportLab 4.4.9 in the isolated
book environment. Ollama HTTP is active despite the unavailable CLI;
installed penny:latest and qwen4:35b-a3b advertise vision. This establishes
capability metadata, not inspection accuracy. Reuse an explicitly selected
installed candidate before downloading another model. The private shot
inspection CLI accepts --model penny:latest or --model qwen4:35b-a3b
with the exact installed digest. It now refuses any resident model before
inference because its 8192-context/keep_alive=0 trial would otherwise risk
reconfiguring or unloading a live worker model. Postflight validates identity
without requiring instantaneous unload. An idle check is not a resource lock:
operator-controlled native admission remains necessary. The live resident
penny:latest at 131072 context must not be stopped or reconfigured for this
trial. No vision exam has been executed on the host. Poppler installation
preview lists 49 dependencies; prefer a separately qualified inspection
runtime or controlled owner maintenance instead of an automatic shared
Homebrew change. No new spending or role reassignment.

## Observed NucBox print qualification (2026-12-11)

Owner terminal output reports successful actual execution of
scripts.qualify_print_pipeline at revision d6f5194d0c9949b5c2d543c2c230321677d60a81
with Pillow 12.3.0, ReportLab 4.4.9 and /usr/bin Poppler tools. Evidence
retained on the NucBox in the owner-reported qualification directory.
Coloring book: two pages, PDF SHA-256
97800d1c1c023dc16c8287795c25933dcfded83716e4582a6b99b54046cf433d.
Comic book: one page, PDF SHA-256
a64dbc4bc481aed446ff98e570f044b9b47fd23cf49fe02eda607fbdd6646eab.
Both passed effective resolution and geometry/render gates. Synthetic
artwork only; actual artistic review not_run, native_accepted false,
publication_authorized false. Do not repeat this unchanged synthetic exam
unless its inputs or runtime change. Next physical gate is real SDXL print
artwork under owner-controlled resource admission. The MacBook remains
producer, and NucBox PDF tooling is an operator qualification path, not a
change to the approved departmental role placement.

Run python -m scripts.verify_print_candidates JOBS KIND ARTWORK to verify
all original candidates after rendering or transfer. It checks exact job and
report, expected candidate order and seeds, PNG dimensions, decoded pixels
and distinct image hashes, and computes actual native print density. It does
not select, judge quality, approve or automatically enhance artwork.

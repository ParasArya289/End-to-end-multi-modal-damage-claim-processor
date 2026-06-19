---
phase: 01-data-pipeline-prompt-engine
plan: B
type: execute
wave: 1
depends_on: []
files_modified:
  - code/pipeline/image_encoder.py
autonomous: true
requirements: [PIPE-02, PIPE-06]
user_setup: []

must_haves:
  truths:
    - "encode_image() returns an anthropic image content block with type 'base64', correct media_type, and base64 data"
    - "build_image_blocks() returns, per image, a labeled text block [img_N] immediately before the image block"
    - "Image IDs are filename stems (img_1, img_2, img_3) with extension stripped"
    - "1-3 semicolon-separated image paths are all encoded and ordered"
  artifacts:
    - path: "code/pipeline/image_encoder.py"
      provides: "Base64 image encoding + labeled multi-image content blocks"
      contains: "def build_image_blocks"
  key_links:
    - from: "code/pipeline/image_encoder.py"
      to: "dataset/images/test/case_001/img_1.jpg"
      via: "pathlib read_bytes + base64.standard_b64encode, dataset-root resolution"
      pattern: "standard_b64encode"
---

<objective>
Implement `image_encoder.py`: resolve semicolon-separated relative image paths, base64-encode each image into an anthropic vision content block, and emit ID-labeled text blocks so the model can reference images by stem in `supporting_image_ids`.

Purpose: Satisfies PIPE-02 (load 1-3 local images, base64 for API) and PIPE-06 (label images so the model references them by ID). Image ID convention is the filename stem (D-03); label format is `[img_N]` text block before each image (D-04). No API calls — assert on block shape only (D-07).
Output: `code/pipeline/image_encoder.py`.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md
@.planning/research/STACK.md

<interfaces>
<!-- anthropic image content block shape (from STACK.md section 3). -->
Image block:
  {"type": "image",
   "source": {"type": "base64", "media_type": "image/jpeg", "data": "<b64>"}}
Label text block (placed immediately BEFORE its image block, per D-04):
  {"type": "text", "text": "[img_1]"}

media_type map: .jpg/.jpeg -> image/jpeg ; .png -> image/png ;
  .gif -> image/gif ; .webp -> image/webp ; default -> image/jpeg

Image path format in claims.csv: "images/test/case_001/img_1.jpg" (relative to dataset/).
Multi-image paths are joined with ";" (e.g. ".../img_1.jpg;.../img_2.jpg").
Image ID = filename stem = Path(p).stem  ("img_1.jpg" -> "img_1"), per D-03.
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Implement encode_image + image ID helper</name>
  <files>code/pipeline/image_encoder.py</files>
  <read_first>
    - .planning/research/STACK.md (section 3 "Image Encoding" — encode_image reference pattern and media_type map)
    - .planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md (D-03 image-stem convention, D-07 no API calls)
    - dataset/claims.csv (row 1 image_paths value to confirm the relative path shape and .jpg extension)
  </read_first>
  <behavior>
    - encode_image on a .jpg returns dict with type=="image", source.type=="base64", source.media_type=="image/jpeg", and a non-empty source.data string.
    - encode_image on a .png yields media_type=="image/png".
    - image_id("images/test/case_001/img_1.jpg") == "img_1" (extension stripped, stem only).
    - Path resolution works regardless of caller cwd: a relative dataset path resolves against the dataset root, not os.getcwd().
  </behavior>
  <action>
    Implement using ONLY stdlib base64 and pathlib (no Pillow — per STACK.md, do not resize; dataset photos are under limits).
    Resolve the dataset root the same way as data_loader.py: derive from this file's location (code/pipeline/, repo root = parents[2], dataset dir = root/"dataset"). A path that is already absolute or already exists as given is used directly; a relative "images/..." path resolves under dataset root. Accept an optional dataset_dir override for tests.
    Define:
      - image_id(path: str) -> str: returns Path(path).stem (D-03).
      - encode_image(path: str, dataset_dir=DEFAULT) -> dict: returns the base64 image content block per the <interfaces> shape, choosing media_type from the suffix map (default image/jpeg). Use base64.standard_b64encode(bytes).decode("utf-8").
  </action>
  <verify>
    <automated>python3 -c "import sys; sys.path.insert(0,'.'); from code.pipeline import image_encoder as e; b=e.encode_image('images/test/case_001/img_1.jpg'); assert b['type']=='image' and b['source']['type']=='base64' and b['source']['media_type']=='image/jpeg' and len(b['source']['data'])>0; assert e.image_id('images/test/case_001/img_1.jpg')=='img_1'; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - image_encoder.py contains `def encode_image` and `def image_id`
    - encode_image('images/test/case_001/img_1.jpg')['source']['media_type'] == 'image/jpeg'
    - encode_image(...)['source']['data'] is a non-empty str
    - image_id('images/test/case_001/img_1.jpg') == 'img_1'
    - No `import PIL`/`from PIL` and no network calls in the file
  </acceptance_criteria>
  <done>Single-image encoding produces a valid base64 block; image_id strips extension to stem.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Implement build_image_blocks for 1-3 labeled images</name>
  <files>code/pipeline/image_encoder.py</files>
  <read_first>
    - code/pipeline/image_encoder.py (the encode_image/image_id from Task 1)
    - .planning/phases/01-data-pipeline-prompt-engine/01-CONTEXT.md (D-04 label-before-image ordering)
    - dataset/claims.csv (row 1 has 3 images; row 2 has 1 image — confirm split-on-semicolon shape)
  </read_first>
  <behavior>
    - build_image_blocks given a 3-image semicolon string returns 6 blocks ordered: text "[img_1]", image, text "[img_2]", image, text "[img_3]", image.
    - The label text block for image N appears immediately BEFORE that image's block (D-04).
    - Each label text equals "[" + image_id + "]" using the filename stem (e.g. "[img_1]").
    - A single-image path returns exactly 2 blocks (label text, image).
  </behavior>
  <action>
    Add build_image_blocks(image_paths: str, dataset_dir=DEFAULT) -> list[dict]. Accept either a raw semicolon-joined string (claims.csv `image_paths` value) or a pre-split list; split on ";" and strip whitespace, dropping empty segments. For each path in order: append a text block {"type":"text","text": f"[{image_id(path)}]"} THEN the encode_image(path) block (label-before-image per D-04). Return the flat ordered list (PIPE-06).
  </action>
  <verify>
    <automated>python3 -c "import sys; sys.path.insert(0,'.'); from code.pipeline import image_encoder as e; blks=e.build_image_blocks('images/test/case_001/img_1.jpg;images/test/case_001/img_2.jpg;images/test/case_001/img_3.jpg'); assert len(blks)==6; assert blks[0]=={'type':'text','text':'[img_1]'}; assert blks[1]['type']=='image'; assert blks[2]=={'type':'text','text':'[img_2]'}; assert blks[4]=={'type':'text','text':'[img_3]'}; one=e.build_image_blocks('images/test/case_003/img_1.jpg'); assert len(one)==2 and one[0]=={'type':'text','text':'[img_1]'} and one[1]['type']=='image'; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - image_encoder.py contains `def build_image_blocks`
    - 3-image input returns 6 blocks; blocks[0] == {'type':'text','text':'[img_1]'}; blocks[1]['type'] == 'image'
    - blocks[2] == {'type':'text','text':'[img_2]'} and blocks[4] == {'type':'text','text':'[img_3]'}
    - 1-image input returns exactly 2 blocks (text label then image)
  </acceptance_criteria>
  <done>Multi-image content list is ordered label-then-image with stem-based IDs for 1-3 images.</done>
</task>

</tasks>

<verification>
- encode_image returns a base64 anthropic image block with correct media_type.
- build_image_blocks emits [img_N] text immediately before each image, for 1-3 images.
- No API calls; assertions are on block shape only (D-07).
</verification>

<success_criteria>
PIPE-02 (base64 encode 1-3 local images) and PIPE-06 (ID-labeled images) satisfied. Image IDs are filename stems (D-03); labels precede images (D-04).
</success_criteria>

<output>
Create `.planning/phases/01-data-pipeline-prompt-engine/01-B-SUMMARY.md` when done
</output>

"""
image_encoder.py — Base64 image encoding for anthropic vision API.

Satisfies PIPE-02 (base64 encode 1-3 local images) and PIPE-06 (ID-labeled
image content blocks).

Image ID convention (D-03): filename stem, e.g. "img_1.jpg" -> "img_1".
Label format (D-04): text block {"type":"text","text":"[img_1]"} placed
immediately BEFORE each image content block.

No API calls — this module is pure local encoding.
"""

import base64
from pathlib import Path

# Media type map: suffix -> MIME type.  Default falls back to image/jpeg.
_MEDIA_TYPE_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}

# Default dataset root: derive from this file's location.
# This file lives at  code/pipeline/image_encoder.py
# repo root = parents[2] of this file's resolved path
# dataset dir = repo_root / "dataset"
_DEFAULT_DATASET_DIR: Path = Path(__file__).resolve().parents[2] / "dataset"


def image_id(path: str) -> str:
    """Return the filename stem (D-03): strip directory and extension.

    Examples:
        image_id("images/test/case_001/img_1.jpg") -> "img_1"
        image_id("img_3.png")                       -> "img_3"
    """
    return Path(path).stem


def encode_image(path: str, dataset_dir: Path | None = None) -> dict:
    """Base64-encode a local image and return an anthropic image content block.

    Args:
        path: Relative path from dataset root (e.g. "images/test/case_001/img_1.jpg")
              or an absolute path.  If the path already exists as given it is
              used directly; otherwise it is resolved under ``dataset_dir``.
        dataset_dir: Override the dataset root (useful for tests).  Defaults to
                     the ``dataset/`` directory next to the repo root.

    Returns:
        Dict matching the anthropic base64 image content block shape::

            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",  # or image/png etc.
                    "data": "<base64-encoded bytes>",
                }
            }
    """
    resolved = _resolve_path(path, dataset_dir)
    if not resolved.exists():
        raise FileNotFoundError(
            f"Image not found: {path!r} resolved to {resolved}. "
            "Verify the image_paths column in claims.csv and that images are present."
        )
    suffix = resolved.suffix.lower()
    media_type = _MEDIA_TYPE_MAP.get(suffix, "image/jpeg")
    data = base64.standard_b64encode(resolved.read_bytes()).decode("utf-8")
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": data,
        },
    }


def build_image_blocks(
    image_paths: "str | list[str]",
    dataset_dir: Path | None = None,
) -> list[dict]:
    """Build a flat list of labeled text + image content blocks (PIPE-06).

    For each image in ``image_paths``, emits two blocks in order (D-04):
      1. ``{"type": "text", "text": "[<stem>]"}``  — label identifying the image
      2. ``{"type": "image", "source": {...}}``     — base64 image block

    Args:
        image_paths: Either a semicolon-separated string (as stored in
                     claims.csv ``image_paths`` column) or a pre-split list.
                     Empty segments after splitting are discarded.
        dataset_dir: Optional dataset root override (for tests).

    Returns:
        Flat ordered list of content block dicts, length == 2 * N images.
    """
    if isinstance(image_paths, str):
        paths = [p.strip() for p in image_paths.split(";") if p.strip()]
    else:
        paths = [p.strip() for p in image_paths if p.strip()]

    blocks: list[dict] = []
    for path in paths:
        label = f"[{image_id(path)}]"
        blocks.append({"type": "text", "text": label})
        blocks.append(encode_image(path, dataset_dir=dataset_dir))
    return blocks


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _resolve_path(path: str, dataset_dir: Path | None) -> Path:
    """Resolve an image path to an absolute Path, enforcing dataset containment.

    Relative paths are always resolved under ``dataset_dir``. Absolute paths
    must already be inside ``dataset_dir``. CWD-relative resolution is not
    allowed — it is a path-traversal vector when ``path`` comes from user data.
    """
    p = Path(path)
    root = dataset_dir if dataset_dir is not None else _DEFAULT_DATASET_DIR

    if p.is_absolute():
        resolved = p.resolve()
    else:
        resolved = (root / path).resolve()

    # Enforce containment — resolved path must be inside dataset root.
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        raise ValueError(
            f"Image path {path!r} resolves outside the dataset directory "
            f"({root}). Path traversal is not allowed."
        )
    return resolved

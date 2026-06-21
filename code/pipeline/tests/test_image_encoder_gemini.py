"""Tests for build_gemini_image_parts() — Gemini Part construction (D-07/D-08/D-09/D-11).
No API calls — pure local image encoding."""

import pytest
from pathlib import Path
from code.pipeline.image_encoder import build_gemini_image_parts

# Minimal valid JPEG bytes (SOI + EOI markers only)
_JPEG_BYTES = b'\xff\xd8\xff\xd9'

# Minimal valid PNG bytes (1x1 pixel)
_PNG_BYTES = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00'
    b'\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82'
)


class TestBuildGeminiImageParts:
    def test_empty_string(self):
        """Empty string input returns empty list."""
        result = build_gemini_image_parts("")
        assert result == []

    def test_single_image_length(self, tmp_path):
        """Single image produces 2 Parts: label + image."""
        img = tmp_path / "img_1.jpg"
        img.write_bytes(_JPEG_BYTES)
        result = build_gemini_image_parts("img_1.jpg", dataset_dir=tmp_path)
        assert len(result) == 2

    def test_two_images_semicolon(self, tmp_path):
        """Two semicolon-separated images produce 4 Parts."""
        (tmp_path / "img_1.jpg").write_bytes(_JPEG_BYTES)
        (tmp_path / "img_2.jpg").write_bytes(_JPEG_BYTES)
        result = build_gemini_image_parts("img_1.jpg;img_2.jpg", dataset_dir=tmp_path)
        assert len(result) == 4

    def test_label_part_text(self, tmp_path):
        """First Part is a text label matching [stem]."""
        img = tmp_path / "img_1.jpg"
        img.write_bytes(_JPEG_BYTES)
        result = build_gemini_image_parts("img_1.jpg", dataset_dir=tmp_path)
        assert result[0].text == "[img_1]"

    def test_image_part_has_bytes(self, tmp_path):
        """Second Part carries the raw image bytes."""
        img = tmp_path / "img_1.jpg"
        img.write_bytes(_JPEG_BYTES)
        result = build_gemini_image_parts("img_1.jpg", dataset_dir=tmp_path)
        assert result[1].inline_data.data == _JPEG_BYTES

    def test_image_part_mime_jpeg(self, tmp_path):
        """JPEG file produces image/jpeg MIME type."""
        img = tmp_path / "img_1.jpg"
        img.write_bytes(_JPEG_BYTES)
        result = build_gemini_image_parts("img_1.jpg", dataset_dir=tmp_path)
        assert result[1].inline_data.mime_type == "image/jpeg"

    def test_image_part_mime_png(self, tmp_path):
        """PNG file produces image/png MIME type."""
        img = tmp_path / "img_1.png"
        img.write_bytes(_PNG_BYTES)
        result = build_gemini_image_parts("img_1.png", dataset_dir=tmp_path)
        assert result[1].inline_data.mime_type == "image/png"

    def test_missing_file_raises(self, tmp_path):
        """Non-existent file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            build_gemini_image_parts("nonexistent.jpg", dataset_dir=tmp_path)

    def test_list_input(self, tmp_path):
        """List input (not string) works the same as semicolon string."""
        img = tmp_path / "img_1.jpg"
        img.write_bytes(_JPEG_BYTES)
        result = build_gemini_image_parts(["img_1.jpg"], dataset_dir=tmp_path)
        assert len(result) == 2

    def test_path_traversal_rejected(self, tmp_path):
        """Path traversal outside dataset dir raises ValueError."""
        with pytest.raises(ValueError):
            build_gemini_image_parts("../outside.jpg", dataset_dir=tmp_path)

"""
TDD RED tests for Task 1: encode_image + image_id helper.
These tests must FAIL before implementation exists.
"""

import pytest
from code.pipeline import image_encoder as e


class TestImageId:
    def test_image_id_returns_stem_jpg(self):
        """image_id strips extension and returns filename stem."""
        assert e.image_id("images/test/case_001/img_1.jpg") == "img_1"

    def test_image_id_returns_stem_png(self):
        assert e.image_id("images/test/case_001/img_2.png") == "img_2"

    def test_image_id_returns_stem_no_path(self):
        assert e.image_id("img_3.jpg") == "img_3"


class TestEncodeImage:
    def test_encode_image_jpg_type(self):
        """encode_image returns dict with type=='image'."""
        block = e.encode_image("images/test/case_001/img_1.jpg")
        assert block["type"] == "image"

    def test_encode_image_jpg_source_type(self):
        block = e.encode_image("images/test/case_001/img_1.jpg")
        assert block["source"]["type"] == "base64"

    def test_encode_image_jpg_media_type(self):
        """encode_image for .jpg yields image/jpeg media_type."""
        block = e.encode_image("images/test/case_001/img_1.jpg")
        assert block["source"]["media_type"] == "image/jpeg"

    def test_encode_image_jpg_data_nonempty(self):
        """encode_image data field is a non-empty string."""
        block = e.encode_image("images/test/case_001/img_1.jpg")
        assert isinstance(block["source"]["data"], str)
        assert len(block["source"]["data"]) > 0

    def test_encode_image_jpg_data_is_base64(self):
        """data field is valid base64."""
        import base64
        block = e.encode_image("images/test/case_001/img_1.jpg")
        # Should not raise
        decoded = base64.standard_b64decode(block["source"]["data"])
        assert len(decoded) > 0

    def test_encode_image_block_shape(self):
        """Full anthropic image content block shape."""
        block = e.encode_image("images/test/case_001/img_1.jpg")
        assert set(block.keys()) == {"type", "source"}
        assert set(block["source"].keys()) == {"type", "media_type", "data"}

    def test_encode_image_no_pil(self):
        """image_encoder must not import PIL."""
        import code.pipeline.image_encoder as mod
        import sys
        source = open(mod.__file__).read()
        assert "import PIL" not in source
        assert "from PIL" not in source

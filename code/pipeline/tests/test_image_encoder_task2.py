"""
TDD tests for Task 2: build_image_blocks for 1-3 labeled images.
These tests should FAIL before build_image_blocks is implemented.
"""

import pytest
from code.pipeline import image_encoder as e


class TestBuildImageBlocks:
    def test_three_images_returns_six_blocks(self):
        """3-image input returns 6 blocks (label+image per image)."""
        paths = (
            "images/test/case_001/img_1.jpg"
            ";images/test/case_001/img_2.jpg"
            ";images/test/case_001/img_3.jpg"
        )
        blks = e.build_image_blocks(paths)
        assert len(blks) == 6

    def test_three_images_first_label(self):
        """First block is text label [img_1]."""
        paths = (
            "images/test/case_001/img_1.jpg"
            ";images/test/case_001/img_2.jpg"
            ";images/test/case_001/img_3.jpg"
        )
        blks = e.build_image_blocks(paths)
        assert blks[0] == {"type": "text", "text": "[img_1]"}

    def test_three_images_first_image_block(self):
        """Second block is image content block."""
        paths = (
            "images/test/case_001/img_1.jpg"
            ";images/test/case_001/img_2.jpg"
            ";images/test/case_001/img_3.jpg"
        )
        blks = e.build_image_blocks(paths)
        assert blks[1]["type"] == "image"

    def test_three_images_second_label(self):
        """Third block is text label [img_2]."""
        paths = (
            "images/test/case_001/img_1.jpg"
            ";images/test/case_001/img_2.jpg"
            ";images/test/case_001/img_3.jpg"
        )
        blks = e.build_image_blocks(paths)
        assert blks[2] == {"type": "text", "text": "[img_2]"}

    def test_three_images_third_label(self):
        """Fifth block is text label [img_3]."""
        paths = (
            "images/test/case_001/img_1.jpg"
            ";images/test/case_001/img_2.jpg"
            ";images/test/case_001/img_3.jpg"
        )
        blks = e.build_image_blocks(paths)
        assert blks[4] == {"type": "text", "text": "[img_3]"}

    def test_single_image_returns_two_blocks(self):
        """1-image input returns exactly 2 blocks."""
        blks = e.build_image_blocks("images/test/case_003/img_1.jpg")
        assert len(blks) == 2

    def test_single_image_label_first(self):
        """Single image: first block is label."""
        blks = e.build_image_blocks("images/test/case_003/img_1.jpg")
        assert blks[0] == {"type": "text", "text": "[img_1]"}

    def test_single_image_image_second(self):
        """Single image: second block is image."""
        blks = e.build_image_blocks("images/test/case_003/img_1.jpg")
        assert blks[1]["type"] == "image"

    def test_label_before_image_ordering(self):
        """Every even-indexed block is a text label; every odd is an image."""
        paths = (
            "images/test/case_001/img_1.jpg"
            ";images/test/case_001/img_2.jpg"
            ";images/test/case_001/img_3.jpg"
        )
        blks = e.build_image_blocks(paths)
        for i, blk in enumerate(blks):
            if i % 2 == 0:
                assert blk["type"] == "text", f"Block {i} should be text (label)"
            else:
                assert blk["type"] == "image", f"Block {i} should be image"

    def test_accepts_list_input(self):
        """build_image_blocks also accepts a pre-split list."""
        paths_list = [
            "images/test/case_001/img_1.jpg",
            "images/test/case_001/img_2.jpg",
        ]
        blks = e.build_image_blocks(paths_list)
        assert len(blks) == 4
        assert blks[0] == {"type": "text", "text": "[img_1]"}
        assert blks[2] == {"type": "text", "text": "[img_2]"}

    def test_whitespace_stripped_from_paths(self):
        """Paths with surrounding whitespace are handled correctly."""
        paths = " images/test/case_001/img_1.jpg ; images/test/case_001/img_2.jpg "
        blks = e.build_image_blocks(paths)
        assert len(blks) == 4

    def test_empty_segments_dropped(self):
        """Empty segments after split (trailing ';') are ignored."""
        paths = "images/test/case_001/img_1.jpg;"
        blks = e.build_image_blocks(paths)
        assert len(blks) == 2

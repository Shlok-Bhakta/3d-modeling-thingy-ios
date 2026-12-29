#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit coverage for the pure parts of the Quick Setup harness."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import simulator_quick_setup as MODULE  # noqa: E402


def bitmap(rows: list[list[tuple[int, int, int]]], top_down: bool) -> bytes:
    height, width = len(rows), len(rows[0])
    header = bytearray(54)
    header[10:14] = (54).to_bytes(4, "little")
    header[18:22] = width.to_bytes(4, "little")
    header[22:26] = (-height if top_down else height).to_bytes(4, "little", signed=True)
    header[28:30] = (24).to_bytes(2, "little")
    body = b""
    for row in rows if top_down else reversed(rows):
        line = b"".join(bytes((blue, green, red)) for red, green, blue in row)
        body += line + bytes(-len(line) % 4)
    return bytes(header) + body


class QuickSetupTests(unittest.TestCase):
    def test_pixels_are_read_from_the_top_left_in_either_row_order(self):
        rows = [[(1, 2, 3), (4, 5, 6)], [(7, 8, 9), (10, 11, 12)]]
        for top_down in (True, False):
            data = bitmap(rows, top_down)
            self.assertEqual(MODULE.bmp_pixel(data, 0.0, 0.0), (1, 2, 3))
            self.assertEqual(MODULE.bmp_pixel(data, 0.9, 0.1), (4, 5, 6))
            self.assertEqual(MODULE.bmp_pixel(data, 1.0, 1.0), (10, 11, 12))

    def test_only_the_blue_banner_counts_as_the_splash(self):
        self.assertTrue(MODULE.is_banner((20, 60, 150)))
        self.assertFalse(MODULE.is_banner((48, 48, 48)))
        self.assertFalse(MODULE.is_banner((0, 0, 0)))

    def test_landscape_points_turn_to_the_portrait_screen(self):
        self.assertEqual(MODULE.to_device((0.0, 0.0)), (1.0, 0.0))
        self.assertEqual(MODULE.to_device((1.0, 0.25)), (0.75, 1.0))

    def test_each_flow_requires_its_own_outcome(self):
        self.assertEqual(MODULE.evaluate("touch", True, True, False), [])
        self.assertEqual(MODULE.evaluate("cursor", False, True, False), [])
        self.assertEqual(MODULE.evaluate("guide", False, False, True), [])
        self.assertEqual(len(MODULE.evaluate("touch", False, False, False)), 2)
        self.assertEqual(len(MODULE.evaluate("cursor", True, True, False)), 1)
        self.assertEqual(len(MODULE.evaluate("guide", False, True, False)), 1)


if __name__ == "__main__":
    unittest.main()

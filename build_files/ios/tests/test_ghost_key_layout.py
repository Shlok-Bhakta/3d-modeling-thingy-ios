#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""Shortcuts must follow the label on the key, not its position on a US keyboard (#89).

The characters below are what iOS 27.3 reported in `UIKey.charactersIgnoringModifiers` for each
key. simulator_hardware_input.py's `layout-*` cases type on the same layouts in the running app.
"""

from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
GHOST = REPOSITORY / "intern" / "ghost"
WINDOW_SOURCE = GHOST / "intern" / "GHOST_WindowIOS.mm"
GHOST_CMAKE = REPOSITORY / "build_files" / "ios" / "cmake" / "ghost_ios.cmake"


def run_layout_harness(test: unittest.TestCase, body: str) -> None:
    harness = textwrap.dedent(
        """
        #include "GHOST_IOSKeyLayout.hh"

        #include <cstdio>
        #include <cstdlib>

        #define CHECK_KEY(position, character, expected) \\
          do { \\
            const int key = IOS_key_from_layout(position, character); \\
            if (key != expected) { \\
              std::fprintf(stderr, "line %d: got key %d, not %s\\n", __LINE__, key, #expected); \\
              std::exit(1); \\
            } \\
          } while (0)

        int main()
        {
        """
    ) + textwrap.indent(textwrap.dedent(body), "  ") + "\n  return 0;\n}\n"

    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "key_layout_test.cc"
        executable = Path(directory) / "key_layout_test"
        source.write_text(harness)
        compile_result = subprocess.run(
            ["xcrun", "clang++", "-std=c++20", "-Wall", "-Werror",
             "-I", str(GHOST), "-I", str(GHOST / "intern"),
             "-I", str(REPOSITORY / "intern" / "guardedalloc"),
             str(source), "-o", str(executable)],
            capture_output=True,
            text=True,
        )
        test.assertEqual(compile_result.returncode, 0, compile_result.stderr)
        result = subprocess.run([str(executable)], capture_output=True, text=True)
        test.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class KeyLayoutTests(unittest.TestCase):
    def test_german_keys_follow_their_labels(self) -> None:
        run_layout_harness(
            self,
            """
            CHECK_KEY(GHOST_kKeyZ, u'y', GHOST_kKeyY);
            CHECK_KEY(GHOST_kKeyY, u'z', GHOST_kKeyZ);
            CHECK_KEY(GHOST_kKeySlash, u'-', GHOST_kKeyMinus);
            CHECK_KEY(GHOST_kKeyRightBracket, u'+', GHOST_kKeyPlus);
            CHECK_KEY(GHOST_kKeyAccentGrave, u'<', GHOST_kKeyAccentGrave);
            /* Blender has no key for these labels, so they keep their position. */
            CHECK_KEY(GHOST_kKeyLeftBracket, u'\\u00fc', GHOST_kKeyLeftBracket);
            CHECK_KEY(GHOST_kKeyBackslash, u'#', GHOST_kKeyBackslash);
            """,
        )

    def test_french_letters_move_and_the_number_row_stays(self) -> None:
        run_layout_harness(
            self,
            """
            CHECK_KEY(GHOST_kKeyQ, u'a', GHOST_kKeyA);
            CHECK_KEY(GHOST_kKeyA, u'q', GHOST_kKeyQ);
            CHECK_KEY(GHOST_kKeyW, u'z', GHOST_kKeyZ);
            CHECK_KEY(GHOST_kKeyZ, u'w', GHOST_kKeyW);
            CHECK_KEY(GHOST_kKeySemicolon, u'm', GHOST_kKeyM);
            CHECK_KEY(GHOST_kKeyM, u',', GHOST_kKeyComma);
            CHECK_KEY(GHOST_kKey1, u'&', GHOST_kKey1);
            CHECK_KEY(GHOST_kKey4, u'\\'', GHOST_kKey4);
            """,
        )

    def test_layouts_without_latin_letters_keep_us_positions(self) -> None:
        run_layout_harness(
            self,
            """
            CHECK_KEY(GHOST_kKeyG, u'\\u043f', GHOST_kKeyG);
            CHECK_KEY(GHOST_kKeyZ, u'\\u044f', GHOST_kKeyZ);
            CHECK_KEY(GHOST_kKeyPeriod, u'\\u044e', GHOST_kKeyPeriod);
            """,
        )

    def test_us_layout_is_unchanged(self) -> None:
        run_layout_harness(
            self,
            """
            for (int i = 0; i < 26; i++) {
              CHECK_KEY(GHOST_TKey(GHOST_kKeyA + i), char16_t(u'a' + i), GHOST_kKeyA + i);
              CHECK_KEY(GHOST_TKey(GHOST_kKeyA + i), char16_t(u'A' + i), GHOST_kKeyA + i);
            }
            for (const char16_t c : {u'-', u'=', u'[', u']', u'\\\\', u';', u'\\'', u'`', u',', u'.', u'/'})
            {
              CHECK_KEY(GHOST_TKey(c), c, int(c));
            }
            """,
        )

    def test_keys_that_type_no_label_ignore_the_character(self) -> None:
        run_layout_harness(
            self,
            """
            CHECK_KEY(GHOST_kKeyNumpadMinus, u'-', GHOST_kKeyNumpadMinus);
            CHECK_KEY(GHOST_kKeyNumpadPeriod, u',', GHOST_kKeyNumpadPeriod);
            CHECK_KEY(GHOST_kKeyLeftShift, u'a', GHOST_kKeyLeftShift);
            CHECK_KEY(GHOST_kKeySpace, u' ', GHOST_kKeySpace);
            /* No single character, such as a key that only changes the input mode. */
            CHECK_KEY(GHOST_kKeyA, 0, GHOST_kKeyA);
            /* A Brazilian ABNT2 keyboard has `/` on a key that US keyboards lack. */
            CHECK_KEY(GHOST_kKeyUnknown, u'/', GHOST_kKeySlash);
            CHECK_KEY(GHOST_kKeyUnknown, 0, GHOST_kKeyUnknown);
            """,
        )


class KeyLayoutWiringTests(unittest.TestCase):
    def test_hardware_keys_use_the_layout(self) -> None:
        source = WINDOW_SOURCE.read_text()
        handler = source.split("- (void)generateHardwareKeyEvents:(NSSet<UIPress *> *)presses\n", 1)[1]
        handler = handler[: handler.index("\n}\n")]
        self.assertIn("IOS_key_from_layout(", handler)
        self.assertIn("ui_key.charactersIgnoringModifiers", handler)

    def test_header_is_listed_with_the_ios_ghost_sources(self) -> None:
        self.assertIn("intern/GHOST_IOSKeyLayout.hh", GHOST_CMAKE.read_text())


if __name__ == "__main__":
    unittest.main()

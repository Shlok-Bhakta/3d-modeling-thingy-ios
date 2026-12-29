#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A finger's press waits until Blender has handled the jump to where it landed."""

from pathlib import Path
import subprocess
import tempfile
import unittest


GHOST = Path(__file__).resolve().parents[3] / "intern" / "ghost" / "intern"


class EventHoldTests(unittest.TestCase):
    def test_events_after_a_jump_wait_one_pass_and_keep_their_order(self):
        harness = r'''
            #include "GHOST_IOSEventHold.hh"
            #undef NDEBUG
            #include <cassert>
            #include <memory>
            #include <string>

            using Event = std::unique_ptr<const char>;
            static GHOST_IOSEventHold<Event> hold;
            static std::string sent;

            static void push(char c)
            {
              if (hold.holding()) {
                hold.add(std::make_unique<const char>(c));
              }
              else {
                sent += c;
              }
            }
            static void jump(char c)
            {
              push(c);
              hold.jumped();
            }
            static bool pass()
            {
              return hold.nextPass([](Event event) { sent += *event; });
            }

            int main()
            {
              push('a');
              assert(sent == "a" && !pass() && "nothing waits without a jump");

              /* A tap: the jump goes out at once, press and release one pass later. */
              jump('M');
              push('d');
              push('u');
              assert(sent == "aM");
              assert(!pass() && sent == "aM");
              push('x');
              assert(pass() && sent == "aMdux");
              assert(!hold.holding() && !pass());

              /* A second tap before the first went out waits for its own jump. */
              sent.clear();
              jump('M');
              push('d');
              jump('N');
              push('e');
              pass();
              assert(pass() && sent == "MdN" && hold.holding());
              push('f');
              assert(pass() && sent == "MdNef" && !hold.holding());

              /* A jump alone ends by itself, and a closed window's events are dropped. */
              sent.clear();
              jump('M');
              push('d');
              push('k');
              hold.removeIf([](const Event &event) { return *event == 'd'; });
              pass();
              assert(pass() && sent == "Mk");
              jump('M');
              pass();
              assert(!pass() && !hold.holding());
            }
        '''
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "event_hold.cc"
            source.write_text(harness)
            binary = Path(folder) / "event_hold"
            built = subprocess.run(["xcrun", "clang++", "-std=c++17", "-Wall", "-Werror", "-I",
                                    str(GHOST), str(source), "-o", str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            subprocess.run([str(binary)], check=True)

    def test_window_disposal_drops_held_events(self):
        system = (GHOST / "GHOST_SystemIOS.mm").read_text()
        dispose = system[system.index("GHOST_SystemIOS::disposeWindow"):]
        self.assertLess(dispose.index("event_hold_.removeIf"),
                        dispose.index("GHOST_System::disposeWindow"))


if __name__ == "__main__":
    unittest.main()

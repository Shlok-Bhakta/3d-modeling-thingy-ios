#!/usr/bin/env python3

from pathlib import Path
import unittest


REPOSITORY = Path(__file__).resolve().parents[3]
AGENTS = REPOSITORY / "AGENTS.md"


class AgentWorkflowTests(unittest.TestCase):
    def test_agents_require_observed_red_green_regression_coverage(self) -> None:
        guidance = AGENTS.read_text()
        guidance_lower = guidance.lower()

        self.assertIn("Observe the regression fail before changing production code", guidance)
        self.assertIn("highest honest test layer", guidance)
        self.assertIn("Source-text assertions are supporting checks", guidance)
        self.assertIn("run the same reproduction again", guidance_lower)

    def test_agents_require_a_true_stacked_pr(self) -> None:
        guidance = AGENTS.read_text()

        self.assertIn("one change per stacked PR", guidance)
        self.assertIn("base the new PR on the previous PR branch", guidance)
        self.assertIn("Do not create a GitHub issue unless the user asks", guidance)
        self.assertIn("Use a `story/`, `feat/`, or `refactor/` branch", guidance)

    def test_agents_gate_merges_on_the_local_mac_run(self) -> None:
        guidance = AGENTS.read_text()

        self.assertIn("GitHub Actions does not run on this repository", guidance)
        self.assertIn("local_build.sh --target simulator test app smoke ui", guidance)
        self.assertIn("Do not hand off until the gate passes", guidance)
        self.assertNotIn("gh run watch", guidance)


if __name__ == "__main__":
    unittest.main()

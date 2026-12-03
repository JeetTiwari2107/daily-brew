"""Offline checks for single-flight chat requests and page asset versions."""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class ChatResponsivenessTests(unittest.TestCase):
    def test_chat_handles_responses_timeout_and_disables_duplicate_submissions(self):
        source = (ROOT / "support.js").read_text(encoding="utf-8")
        self.assertIn("input.disabled = active;", source)
        self.assertIn("sendButton.disabled = active;", source)
        self.assertIn("button.disabled = active;", source)
        self.assertIn("if (requestActive) return;", source)
        self.assertIn("async function readJsonSafely(response)", source)
        self.assertIn("new AbortController()", source)
        self.assertIn("REQUEST_TIMEOUT_MS = 25000", source)
        self.assertIn('response.status === 429 || response.status === 503', source)
        self.assertIn("bubble.textContent = text;", source)
        self.assertNotIn("setTimeout(ask", source)
        app_source = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn('.get("today")', app_source)
        self.assertIn("Demo date: ${requested}", app_source)

    def test_all_pages_use_the_same_cache_bust_version_and_css_respects_reduced_motion(self):
        versions = set()
        for filename in ("index.html", "support.html"):
            source = (ROOT / filename).read_text(encoding="utf-8")
            versions.update(re.findall(r"\?v=([^\"']+)", source))
        self.assertEqual(versions, {"3"})
        css = (ROOT / "styles.css").read_text(encoding="utf-8")
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)


if __name__ == "__main__":
    unittest.main()
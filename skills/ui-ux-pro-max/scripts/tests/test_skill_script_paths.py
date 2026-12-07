"""Check that commands in the installed skill resolve to shipped scripts."""

import re
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
INVOCATION = re.compile(r'(?<![\w/.-])(?:python3?|node|bash)\s+"?([^\s"`\']+\.(?:py|cjs|js|mjs|sh))')


class SkillScriptPathsTest(unittest.TestCase):
    def test_documented_scripts_ship_with_skill(self):
        scripts = []
        for document in SKILL_DIR.rglob("*.md"):
            for match in INVOCATION.finditer(document.read_text(encoding="utf-8")):
                path = match.group(1)
                self.assertTrue(path.startswith("${SKILL_DIR}/scripts/"), (document, path))
                script = SKILL_DIR / path.removeprefix("${SKILL_DIR}/")
                self.assertTrue(script.is_file(), script)
                scripts.append(script)
        self.assertIn(SKILL_DIR / "scripts/search.py", scripts)

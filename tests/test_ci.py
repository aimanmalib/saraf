"""The README "Run it" block and the CI workflow name the same commands, so CI runs what judges are told to run."""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
CI = ROOT / ".github" / "workflows" / "ci.yml"


def readme_commands(text):
    """Commands in the first bash block under '## Run it', after the clone and cd lines, comments stripped."""
    section = text.split("## Run it", 1)[1]
    block = re.search(r"```bash\n(.*?)```", section, re.S).group(1)
    commands = [line.split("#", 1)[0].strip() for line in block.splitlines()]
    commands = [c for c in commands if c]
    return [c for c in commands if not c.startswith(("git clone", "cd "))]


def ci_commands(text):
    return [m.strip() for m in re.findall(r"^\s*- run: (.+)$", text, re.M)]


class ReadmeCiTest(unittest.TestCase):
    def test_extracts_commands_from_a_run_block(self):
        text = "x\n## Run it\n\n```bash\ngit clone u\ncd saraf\nbash a.sh   # note\n\npython3 b.py --check\n```\n"
        self.assertEqual(readme_commands(text), ["bash a.sh", "python3 b.py --check"])

    def test_every_readme_command_runs_in_ci(self):
        readme = readme_commands(README.read_text(encoding="utf-8"))
        ci = ci_commands(CI.read_text(encoding="utf-8"))
        self.assertTrue(readme)
        self.assertEqual(sorted(readme), sorted(ci))

    def test_ci_covers_the_oldest_python_the_readme_promises(self):
        floor = re.search(r"Python (\d+\.\d+) or newer", README.read_text(encoding="utf-8")).group(1)
        self.assertIn(f'"{floor}"', CI.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

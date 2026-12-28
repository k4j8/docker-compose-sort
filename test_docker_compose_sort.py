import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ServiceSpacingTest(unittest.TestCase):
    def test_separators_stay_between_services(self):
        for field in (
            "    image: web",
            "    image: web  # pinned",
            "    ports:\n      - '80'",
            "    environment:\n      TEST: yes",
            "    command: |\n      echo yes",
        ):
            for gap in ("", "\n", "\n\n", "\n  # api\n"):
                with self.subTest(field=field, gap=gap):
                    self.check_spacing(field, gap)

    def check_spacing(self, field, gap):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "compose.yaml"
            start = "services:\n  web:\n"
            end = gap + "  api:\n    image: server\n"
            restart = "    restart: always\n"
            path.write_text(start + restart + field + "\n" + end)
            expected = start + field + "\n" + restart + end
            cli = [sys.executable, "docker_compose_sort.py", str(path)]
            for _ in range(2):
                subprocess.run([*cli, "--write"], check=True)
                self.assertEqual(path.read_text(), expected)

"""Integration checks against the running tinyMediaManager instance.

Run: uv run python -m unittest discover -s tests -v
Skipped automatically when TMM is unreachable.

The write test only runs with TMM_TEST_LIBRARY set, e.g.:
    TMM_TEST_LIBRARY="$PWD/tests/movies" uv run python -m unittest tests.test_integration -v
It needs that folder to be declared as a data source in TMM's settings, and it
deletes the NFO files it created.
"""

import os
import re
import time
import unittest
from pathlib import Path

import requests

from tinymediamanager.api import TMM
from tinymediamanager.scopes import Scope
from examples.settings import ConnectionSettings

MODULES = {"movie": "movies", "tvshow": "tvshows", "movieset": "movieset", "system": "system"}
LIBRARY = os.getenv("TMM_TEST_LIBRARY")
NFO_TIMEOUT = 60


class IntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        conn = ConnectionSettings().local
        cls.tmm = TMM(host=conn.host, port=conn.port, api_key=conn.api_key)
        cls.base = cls.tmm.base
        cls.headers = {"api-key": conn.api_key}
        try:
            cls.doc = requests.get(f"{cls.base}/docs", headers=cls.headers, timeout=5).json()
        except requests.RequestException as e:
            raise unittest.SkipTest(f"TMM unreachable on {cls.base}: {e}")

    def app_actions(self) -> dict[str, list[str]]:
        """Actions the *running* TMM advertises, which may lag the online doc."""
        out = {}
        for path, ops in self.doc["paths"].items():
            for op in ops.values():
                if "| action |" in op.get("description", ""):
                    out[path.removeprefix("/api/")] = re.findall(
                        r"^\| `(\w+)` \|", op["description"], re.M
                    )
        return out

    def test_system_status(self):
        data = self.tmm.system.status()["data"]
        self.assertEqual(data["version"], self.doc["info"]["version"])
        self.assertIn(data["state"], {"RUNNING", "SHUTTING_DOWN"})

    def test_sdk_covers_running_instance(self):
        version = self.doc["info"]["version"]
        for module, actions in self.app_actions().items():
            endpoint = getattr(self.tmm, MODULES[module])
            for action in actions:
                with self.subTest(version=version, module=module, action=action):
                    self.assertTrue(callable(getattr(endpoint, action, None)))

    def test_running_instance_scopes_are_known(self):
        described = self.doc["components"]["schemas"]["CommandScope"]["properties"]["name"]["description"]
        known = {s.value for s in Scope}
        for name in set(re.findall(r"\* `(\w+)`", described)):
            with self.subTest(scope=name):
                self.assertIn(name, known)

    @unittest.skipUnless(LIBRARY, "set TMM_TEST_LIBRARY to run the write test")
    def test_write_nfo_on_test_library(self):
        library = Path(LIBRARY)
        self.assertTrue(library.is_dir(), library)
        folders = sorted(p for p in library.iterdir() if p.is_dir())
        self.assertEqual(len(folders), 4, f"expected 4 movie folders in {library}")
        existing = set(library.rglob("*.nfo"))
        self.assertEqual(existing, set(), "test library must be clean before the run")

        # `writeNfo` targets the folders explicitly: scope `new` matches nothing once the
        # movies are already in the library (a re-run of `update` finds 0 new).
        with self.tmm.movies.batch() as batch:
            self.tmm.movies.update(Scope.PATH, [str(library)])
            self.tmm.movies.writeNfo(Scope.PATH, [str(f) for f in folders])
            batch.send()

        deadline = time.monotonic() + NFO_TIMEOUT
        while time.monotonic() < deadline and len(set(library.rglob("*.nfo"))) < 4:
            time.sleep(1)
        created = set(library.rglob("*.nfo"))
        self.assertEqual(
            len(created),
            4,
            f"expected 4 NFO files after {NFO_TIMEOUT}s, got {len(created)}. "
            f"Is {library} declared as a data source in TMM's settings?",
        )
        for nfo in created:
            nfo.unlink()


if __name__ == "__main__":
    unittest.main()

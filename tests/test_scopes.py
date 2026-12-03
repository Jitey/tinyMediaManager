"""Guard: the SDK's per-action scopes must match docs/scopes_per_action.json.

Run: uv run python -m unittest discover -s tests
The table is regenerated from the doc page by docs/extract_scopes.py.
"""

import json
import unittest
from pathlib import Path

from tinymediamanager.api import TMM
from tinymediamanager.scopes import Scope

TABLE = json.loads((Path(__file__).parent.parent / "docs" / "scopes_per_action.json").read_text())
SYSTEM_ACTIONS = {"status", "shutdown"}


class ScopeTableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmm = TMM(api_key="test")

    def assert_matches(self, module: str, endpoint) -> None:
        documented = TABLE[module]
        for action, spec in documented.items():
            with self.subTest(module=module, action=action):
                self.assertTrue(callable(getattr(endpoint, action, None)), f"{module}.{action} missing")
                expected = {Scope(name) for name in spec["scopes"]}
                self.assertEqual(endpoint.scopes_for(action), expected)

    def test_movies(self):
        self.assert_matches("movie", self.tmm.movies)

    def test_tvshows(self):
        self.assert_matches("tvshow", self.tmm.tvshows)

    def test_moviesets(self):
        self.assert_matches("movieset", self.tmm.movieset)

    def test_no_undocumented_method(self):
        for module, endpoint in (
            ("movie", self.tmm.movies),
            ("tvshow", self.tmm.tvshows),
            ("movieset", self.tmm.movieset),
            ("system", self.tmm.system),
        ):
            documented = set(TABLE.get(module, {})) | SYSTEM_ACTIONS
            public = {n for n in dir(endpoint) if n[0].isalpha() and not n.startswith("_")}
            extra = public - documented - {
                "run",
                "scopes_for",
                "batch",
                "parent",
                "url",
                "SCOPES",
                "default_scopes",
            }
            self.assertFalse(extra, f"undocumented methods on {module}: {sorted(extra)}")


if __name__ == "__main__":
    unittest.main()

"""Batch = several commands in one POST, which is the only way `new` scope survives.

Run: uv run python -m unittest discover -s tests -v
"""

import unittest

import tinymediamanager.api as api
from tinymediamanager.scopes import Scope


class FakeResponse:
    status_code = 200
    reason = "OK"
    text = ""

    def json(self):
        return {"message": "OK", "data": {}}


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self._post = api.requests.post
        api.requests.post = lambda url, headers=None, json=None, timeout=None: (
            self.calls.append((url, json)),
            FakeResponse(),
        )[1]
        self.tmm = api.TMM(api_key="k")

    def tearDown(self):
        api.requests.post = self._post

    def test_commands_are_collected_then_sent_at_once(self):
        with self.tmm.movies.batch() as batch:
            self.tmm.movies.update(Scope.ALL)
            self.tmm.movies.scrape()
            self.tmm.movies.downloadMissingArtwork()
            self.assertEqual(self.calls, [], "nothing must be posted before send()")
            self.assertEqual(len(batch), 3)
            batch.send()

        self.assertEqual(len(self.calls), 1)
        url, payload = self.calls[0]
        self.assertTrue(url.endswith("/api/movie"))
        self.assertEqual(
            payload,
            [
                {"action": "update", "scope": {"name": "all"}},
                {"action": "scrape"},
                {"action": "downloadMissingArtwork"},
            ],
        )

    def test_scope_is_validated_inside_a_batch(self):
        with self.tmm.movies.batch():
            with self.assertRaises(ValueError):
                self.tmm.movies.rename(Scope.UNSCRAPED)
            self.assertEqual(self.tmm._batch.commands, [])

    def test_mixing_endpoints_is_refused(self):
        with self.tmm.movies.batch():
            with self.assertRaises(RuntimeError):
                self.tmm.tvshows.scrape()
            self.tmm.movies.update(Scope.ALL)

    def test_nested_batch_is_refused(self):
        with self.tmm.movies.batch():
            with self.assertRaises(RuntimeError):
                with self.tmm.movies.batch():
                    pass

    def test_empty_batch_cannot_be_sent(self):
        with self.tmm.movies.batch() as batch:
            pass
        with self.assertRaises(ValueError):
            batch.send()
        self.assertEqual(self.calls, [])

    def test_batch_is_closed_after_an_error(self):
        with self.assertRaises(ZeroDivisionError):
            with self.tmm.movies.batch():
                self.tmm.movies.update(Scope.ALL)
                1 / 0
        self.assertIsNone(self.tmm._batch)
        self.assertEqual(self.calls, [], "an aborted batch must not be sent")

    def test_single_command_still_posts_directly(self):
        self.tmm.movies.update(Scope.ALL)
        self.assertEqual(self.calls[0][1], {"action": "update", "scope": {"name": "all"}})

    def test_command_helper(self):
        self.assertEqual(
            api.TMM.command("setWatched", Scope.PATH, ["/a"], {"watched": False, "playcount": 2}),
            {
                "action": "setWatched",
                "scope": {"name": "path", "args": ["/a"]},
                "args": {"watched": "false", "playcount": "2"},
            },
        )


if __name__ == "__main__":
    unittest.main()

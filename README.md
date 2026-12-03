# tinyMediaManager API — Python SDK (unofficial)

[![tests](https://github.com/Jitey/tinymediamanager/actions/workflows/tests.yml/badge.svg)](https://github.com/Jitey/tinymediamanager/actions/workflows/tests.yml)

Unofficial Python client for the [tinyMediaManager](https://www.tinymediamanager.org/docs/http-api)
remote control HTTP API: one method per documented action, scope validation, and batching.

> Not affiliated with tinyMediaManager. The scope/argument tables in `docs/` are derived from
> the official documentation, which remains their authors' work.

🇫🇷 [Version française](README.fr.md)

## Install

```bash
uv add git+https://github.com/Jitey/tinymediamanager
# or
pip install git+https://github.com/Jitey/tinymediamanager
```

Enable the API in tinyMediaManager and note the port and API key. The full API requires
**TMM 5.3.5**; earlier versions have no `/api/system` and no `setWatched` action.

`examples/settings.py` reads those values from a `.env` file: copy `examples/.env.example`
to `.env` to run it.

## Quickstart

```python
from tinymediamanager import Scope, TMM

tmm = TMM(host="localhost", port=7878, api_key="your-api-key")

tmm.system.status()                 # {"message": "OK", "data": {"version": "5.3.5", "state": "RUNNING", ...}}
tmm.movies.scrape(Scope.ALL)        # queued, returns TMM's answer
tmm.movies.rename(Scope.PATH, ["/media/movies/Heat (1995)"], profile="default")
```

### Batching (the part that matters)

TMM runs commands in its own logical order (update → scrape → download → rename → export →
cleanup → post-process → sync), so a full pipeline is one request:

```python
with tmm.movies.batch() as batch:
    tmm.movies.update(Scope.ALL)
    tmm.movies.scrape()
    tmm.movies.downloadMissingArtwork()
    tmm.movies.rename()
    tmm.movies.writeNfo()
    batch.send()                    # single POST with all five commands
```

This is not cosmetic. The `new` scope (the default for movies and TV shows) means *"entities
found by the `update` of the same call"*. With two separate calls, `update` then `scrape`,
`new` is **empty** and TMM silently does nothing — no error, no log line.

### Scopes

```python
tmm.movies.scrape(Scope.NEW)                                  # found by the update in this call
tmm.movies.scrape(Scope.PATH, ["/media/movies/Heat (1995)"])
tmm.movies.scrape(Scope.TMDB_ID, ["949"])                     # already scraped movies
tmm.tvshows.update(Scope.SINGLE, ["1"])                       # data source by 1-based index
tmm.movieset.syncTrakt(Scope.NAME, ["Alien Collection"])
```

Each action validates its own scopes and raises `ValueError` before sending anything.
`update` only works on data sources: `all`, `single`, `path`, and `show` (TV shows).
Indices are **1-based** for `single`, **0-based** for `dataSource`.

### Arguments

Everything TMM expects as a string is converted for you: booleans become `"true"`/`"false"`,
numbers become strings, `None` arguments are not sent (so TMM keeps its defaults), and artwork
scrapers accept a list:

```python
tmm.movies.setWatched(Scope.ALL, watched=False, playcount=3)
tmm.movies.cleanup(Scope.ALL, dry_run=True)
tmm.movies.downloadMissingArtwork(Scope.ALL, scraper=["tmdb", "fanart"])
tmm.movies.export(Scope.ALL, template="kodi", export_path="/tmp/export")
```

## Errors

Every non-200 answer raises `TMMError` (same as `requests`' `raise_for_status`, but with the
body attached). `403` means a bad API key, `503` means TMM is shutting down.

```python
from tinymediamanager import TMMError

try:
    tmm.movies.update(Scope.ALL)
except TMMError as e:
    print(e.status_code, e)
```

## Tests

```bash
uv sync
uv run python -m unittest discover -s tests -v
```

- `test_scopes.py` checks the SDK against `docs/scopes_per_action.json`, the action/scope table
  extracted from the official docs (`docs/extract_scopes.py` re-generates it).
- `test_batch.py` covers the batching logic without any network.
- `test_integration.py` talks to a running TMM and skips itself when none is reachable.
  The write test needs a data source declared in TMM:

```bash
TMM_TEST_LIBRARY="$PWD/tests/movies" uv run python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).

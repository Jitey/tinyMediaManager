# tinyMediaManager API — SDK Python (non officiel)

[![tests](https://github.com/Jitey/tinymediamanager/actions/workflows/tests.yml/badge.svg)](https://github.com/Jitey/tinymediamanager/actions/workflows/tests.yml)

Client Python non officiel de l'[API de contrôle à distance de tinyMediaManager](https://www.tinymediamanager.org/docs/http-api) :
une méthode par action documentée, validation des scopes, et batch.

> Non affilié à tinyMediaManager. Les tableaux de scopes et d'arguments dans `docs/` sont dérivés
> de la documentation officielle, qui reste le travail de ses auteurs.

🇬🇧 [English version](README.md)

## Installation

```bash
uv add git+https://github.com/Jitey/tinymediamanager
# ou
pip install git+https://github.com/Jitey/tinymediamanager
```

Active l'API dans tinyMediaManager et relève le port et la clé. L'API complète demande
**TMM 5.3.5** ; les versions antérieures n'ont ni `/api/system` ni l'action `setWatched`.

`examples/settings.py` lit ces valeurs dans un fichier `.env` : copie `examples/.env.example`
en `.env` pour l'utiliser.

## Démarrage

```python
from tinymediamanager import Scope, TMM

tmm = TMM(host="localhost", port=7878, api_key="ta-cle-api")

tmm.system.status()                 # {"message": "OK", "data": {"version": "5.3.5", "state": "RUNNING", ...}}
tmm.movies.scrape(Scope.ALL)        # mis en file, renvoie la réponse de TMM
tmm.movies.rename(Scope.PATH, ["/media/movies/Heat (1995)"], profile="default")
```

### Batch (le point important)

TMM réordonne les commandes selon sa propre logique (update → scrape → download → rename →
export → cleanup → post-process → sync), donc un pipeline complet tient en une requête :

```python
with tmm.movies.batch() as batch:
    tmm.movies.update(Scope.ALL)
    tmm.movies.scrape()
    tmm.movies.downloadMissingArtwork()
    tmm.movies.rename()
    tmm.movies.writeNfo()
    batch.send()                    # un seul POST avec les cinq commandes
```

Ce n'est pas cosmétique. Le scope `new` (défaut pour les films et les séries) signifie
« les entités trouvées par l'`update` **du même appel** ». Avec deux appels séparés, `update`
puis `scrape`, `new` est **vide** et TMM ne fait rien, silencieusement — aucune erreur, aucune
ligne de log.

### Scopes

```python
tmm.movies.scrape(Scope.NEW)                                  # trouvés par l'update de cet appel
tmm.movies.scrape(Scope.PATH, ["/media/movies/Heat (1995)"])
tmm.movies.scrape(Scope.TMDB_ID, ["949"])                     # films déjà scrapés
tmm.tvshows.update(Scope.SINGLE, ["1"])                       # source de données par index 1-based
tmm.movieset.syncTrakt(Scope.NAME, ["Alien Collection"])
```

Chaque action valide ses propres scopes et lève `ValueError` avant tout envoi.
`update` ne travaille que sur les sources de données : `all`, `single`, `path`, et `show`
(séries uniquement). Les index sont **1-based** pour `single`, **0-based** pour `dataSource`.

### Arguments

Tout ce que TMM attend en chaîne est converti : les booléens deviennent `"true"`/`"false"`, les
nombres des chaînes, les arguments `None` ne sont pas envoyés (TMM garde ses défauts), et les
scrapers d'artwork acceptent une liste :

```python
tmm.movies.setWatched(Scope.ALL, watched=False, playcount=3)
tmm.movies.cleanup(Scope.ALL, dry_run=True)
tmm.movies.downloadMissingArtwork(Scope.ALL, scraper=["tmdb", "fanart"])
tmm.movies.export(Scope.ALL, template="kodi", export_path="/tmp/export")
```

## Erreurs

Toute réponse non-200 lève `TMMError` (même esprit que `raise_for_status`, avec le corps de la
réponse). `403` = clé d'API invalide, `503` = TMM est en cours d'arrêt.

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

- `test_scopes.py` compare le SDK à `docs/scopes_per_action.json`, la table action/scope extraite
  de la doc officielle (`docs/extract_scopes.py` la régénère).
- `test_batch.py` couvre la logique de batch sans réseau.
- `test_integration.py` parle à un TMM lancé et se saute tout seul s'il n'y en a pas.
  Le test d'écriture demande une source de données déclarée dans TMM :

```bash
TMM_TEST_LIBRARY="$PWD/tests/movies" uv run python -m unittest discover -s tests -v
```

## Licence

MIT — voir [LICENSE](LICENSE).

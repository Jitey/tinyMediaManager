from contextlib import contextmanager
from typing import TYPE_CHECKING

import requests

from .errors import TMMError
from .scopes import Scope

if TYPE_CHECKING:
    from .api import TMM


# Scope sets, copied from docs/scopes_per_action.json (extracted from the doc page).
# Every other action takes the full entity scope set.
MOVIE_FULL = {Scope.NEW, Scope.PATH, Scope.DATA_SOURCE, Scope.TMDB_ID, Scope.IMDB_ID, Scope.UNSCRAPED, Scope.ALL}
MOVIE_NO_UNSCRAPED = MOVIE_FULL - {Scope.UNSCRAPED}
MOVIE_UPDATE = {Scope.ALL, Scope.SINGLE, Scope.PATH}
MOVIE_SCOPES = {
    "update": MOVIE_UPDATE,
    "downloadTrailer": MOVIE_NO_UNSCRAPED,
    "downloadSubtitle": MOVIE_NO_UNSCRAPED,
    "rename": MOVIE_NO_UNSCRAPED,
    "export": MOVIE_NO_UNSCRAPED,
}

TVSHOW_FULL = MOVIE_FULL | {Scope.TVDB_ID}
TVSHOW_NO_UNSCRAPED = TVSHOW_FULL - {Scope.UNSCRAPED}
TVSHOW_UPDATE = {Scope.ALL, Scope.SINGLE, Scope.SHOW, Scope.PATH}
TVSHOW_SCOPES = {
    "update": TVSHOW_UPDATE,
    "downloadTrailer": TVSHOW_NO_UNSCRAPED,
    "downloadSubtitle": TVSHOW_NO_UNSCRAPED,
    "rename": TVSHOW_NO_UNSCRAPED,
    "export": TVSHOW_NO_UNSCRAPED,
}

# movie sets declare their scopes once for the whole module: all / name / path
MOVIESET_SCOPES = {Scope.ALL, Scope.NAME, Scope.PATH}


class Batch:
    """Commands collected for one endpoint, posted together as a JSON array."""

    def __init__(self, parent: "TMM", endpoint_url: str) -> None:
        self.parent = parent
        self.endpoint_url = endpoint_url
        self.commands: list[dict] = []

    def __len__(self) -> int:
        return len(self.commands)

    def send(self) -> dict:
        """Post the whole batch in one call — required for `new` scope to still see the update."""
        if not self.commands:
            raise ValueError("nothing to send: the batch is empty")
        return self.parent.trigger_action(self.endpoint_url, self.commands)


class TMMEndpoint:
    SCOPES: dict[str, set[Scope]] = {}
    default_scopes: set[Scope] = set()

    def __init__(self, parent: "TMM") -> None:
        self.parent = parent

    @contextmanager
    def batch(self):
        """Collect commands instead of sending them: `with tmm.movies.batch() as b: ... b.send()`.

        One batch at a time per TMM instance (not thread safe).
        """
        if self.parent._batch is not None:
            raise RuntimeError("a batch is already open")
        current = Batch(self.parent, self.url)
        self.parent._batch = current
        try:
            yield current
        finally:
            self.parent._batch = None

    def scopes_for(self, action: str) -> set[Scope]:
        return self.SCOPES.get(action, self.default_scopes)

    def run(
        self,
        action: str,
        scope: Scope = None,
        scope_args: list = None,
        args: dict = None,
    ) -> dict:
        """Validate the scope, then queue the action. `None` args are dropped so TMM keeps its defaults."""
        allowed = self.scopes_for(action)
        if scope and scope not in allowed:
            names = ", ".join(sorted(s.value for s in allowed)) or "none"
            raise ValueError(f"Invalid scope for {action}: {scope.value}. Must be one of {names}")
        return self.parent.trigger_action(
            self.url,
            action,
            scope=scope,
            scope_args=scope_args,
            args={k: v for k, v in (args or {}).items() if v is not None},
        )


class MoviesEndpoint(TMMEndpoint):
    """Films - *[🔗 Endpoint documentation](https://www.tinymediamanager.org/docs/http-api#movies)*"""

    SCOPES = MOVIE_SCOPES
    default_scopes = MOVIE_FULL

    def __init__(self, parent: "TMM") -> None:
        super().__init__(parent)
        self.url = f"{self.parent.base}/movie"

    def update(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Scanner les sources pour les films nouveaux/modifiés (single : index 1-based)."""
        return self.run("update", scope, scope_args)

    def readNfo(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Relire les NFO dans la base — écrase les données existantes."""
        return self.run("readNfo", scope, scope_args)

    def reloadMediaInfo(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Relire les infos média de tous les fichiers."""
        return self.run("reloadMediaInfo", scope, scope_args)

    def calculateChecksum(
        self, scope: Scope = None, scope_args: list = None, checksum_type: str = None
    ) -> dict:
        """Calculer CRC32 et/ou hash perceptuel. checksum_type : crc32 (défaut), phash, all."""
        if checksum_type and checksum_type not in {"crc32", "phash", "all"}:
            raise ValueError(f"Invalid checksum_type: {checksum_type}. Must be one of crc32, phash, all")
        return self.run("calculateChecksum", scope, scope_args, {"type": checksum_type})

    def detectAspectRatio(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Détecter le ratio d'image des fichiers vidéo principaux."""
        return self.run("detectAspectRatio", scope, scope_args)

    def scrape(self, scope: Scope = None, scope_args: list = None, scraper: str = None) -> dict:
        """Scraper les métadonnées. scraper : id du scraper (défaut : réglages)."""
        return self.run("scrape", scope, scope_args, {"scraper": scraper})

    def fetchRatings(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Récupérer les notes depuis les sources configurées."""
        return self.run("fetchRatings", scope, scope_args)

    def assignMovieSet(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Assigner les films à leurs sagas (nécessite les données saga scrapées)."""
        return self.run("assignMovieSet", scope, scope_args)

    def setWatched(
        self, scope: Scope = None, scope_args: list = None, watched: bool = None, playcount: int = None
    ) -> dict:
        """Définir l'état « vu ». watched défaut true, playcount défaut 1 (vu) / 0 (non vu)."""
        return self.run("setWatched", scope, scope_args, {"watched": watched, "playcount": playcount})

    def downloadTrailer(
        self, scope: Scope = None, scope_args: list = None, only_missing: bool = None
    ) -> dict:
        """Télécharger les bandes-annonces (only_missing défaut true)."""
        return self.run("downloadTrailer", scope, scope_args, {"onlyMissing": only_missing})

    def downloadSubtitle(
        self,
        scope: Scope = None,
        scope_args: list = None,
        language: str = None,
        only_missing: bool = None,
    ) -> dict:
        """Chercher et télécharger les sous-titres. language : code ISO (défaut : réglages)."""
        return self.run(
            "downloadSubtitle", scope, scope_args, {"language": language, "onlyMissing": only_missing}
        )

    def downloadMissingArtwork(
        self, scope: Scope = None, scope_args: list = None, scraper: str | list = None
    ) -> dict:
        """Télécharger l'artwork manquant. scraper : ids séparés par des virgules."""
        return self.run("downloadMissingArtwork", scope, scope_args, {"scraper": _join(scraper)})

    def rename(self, scope: Scope = None, scope_args: list = None, profile: str = None) -> dict:
        """Renommer et déplacer les fichiers. profile : nom du profil (défaut : profil par défaut)."""
        return self.run("rename", scope, scope_args, {"profile": profile})

    def export(
        self,
        scope: Scope = None,
        scope_args: list = None,
        template: str = None,
        export_path: str = None,
    ) -> dict:
        """Exporter les films. template et export_path sont requis par TMM."""
        return self.run("export", scope, scope_args, {"template": template, "exportPath": export_path})

    def writeNfo(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Réécrire les données du film dans les NFO à côté des fichiers média."""
        return self.run("writeNfo", scope, scope_args)

    def cleanup(
        self, scope: Scope = None, scope_args: list = None, dry_run: bool = None
    ) -> dict:
        """Supprimer les fichiers indésirables. dry_run (défaut false) se contente de journaliser."""
        return self.run("cleanup", scope, scope_args, {"dryRun": dry_run})

    def postProcess(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Exécuter les scripts de post-traitement configurés."""
        return self.run("postProcess", scope, scope_args)

    def updateKodi(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Demander à Kodi de recharger les films depuis les NFO."""
        return self.run("updateKodi", scope, scope_args)

    def syncTrakt(
        self,
        scope: Scope = None,
        scope_args: list = None,
        collection: bool = None,
        watched: bool = None,
        rating: bool = None,
    ) -> dict:
        """Synchroniser vers Trakt.tv (collection/watched/rating défaut true)."""
        return self.run(
            "syncTrakt",
            scope,
            scope_args,
            {"collection": collection, "watched": watched, "rating": rating},
        )

    def syncSimkl(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Synchroniser l'état « vu » vers Simkl.com."""
        return self.run("syncSimkl", scope, scope_args)


class TVShowsEndpoint(TMMEndpoint):
    """Séries - *[🔗 Endpoint documentation](https://www.tinymediamanager.org/docs/http-api#tv-shows)*"""

    SCOPES = TVSHOW_SCOPES
    default_scopes = TVSHOW_FULL

    def __init__(self, parent: "TMM") -> None:
        super().__init__(parent)
        self.url = f"{self.parent.base}/tvshow"

    def update(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Scanner les sources pour les séries nouvelles/modifiées (single : index 1-based, show : dossiers)."""
        return self.run("update", scope, scope_args)

    def readNfo(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Relire les NFO des séries/saisons/épisodes — écrase les données existantes."""
        return self.run("readNfo", scope, scope_args)

    def reloadMediaInfo(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Relire les infos média de tous les fichiers."""
        return self.run("reloadMediaInfo", scope, scope_args)

    def calculateChecksum(
        self, scope: Scope = None, scope_args: list = None, checksum_type: str = None
    ) -> dict:
        """Calculer CRC32 et/ou hash perceptuel des épisodes. checksum_type : crc32 (défaut), phash, all."""
        if checksum_type and checksum_type not in {"crc32", "phash", "all"}:
            raise ValueError(f"Invalid checksum_type: {checksum_type}. Must be one of crc32, phash, all")
        return self.run("calculateChecksum", scope, scope_args, {"type": checksum_type})

    def detectAspectRatio(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Détecter le ratio d'image des fichiers vidéo principaux."""
        return self.run("detectAspectRatio", scope, scope_args)

    def scrape(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Scraper les métadonnées des séries et épisodes (sync Trakt si activée)."""
        return self.run("scrape", scope, scope_args)

    def fetchRatings(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Récupérer les notes depuis les sources configurées."""
        return self.run("fetchRatings", scope, scope_args)

    def setWatched(
        self, scope: Scope = None, scope_args: list = None, watched: bool = None, playcount: int = None
    ) -> dict:
        """Définir l'état « vu » des épisodes. watched défaut true, playcount défaut 1 (vu) / 0."""
        return self.run("setWatched", scope, scope_args, {"watched": watched, "playcount": playcount})

    def downloadTrailer(
        self, scope: Scope = None, scope_args: list = None, only_missing: bool = None
    ) -> dict:
        """Télécharger les bandes-annonces (only_missing défaut true)."""
        return self.run("downloadTrailer", scope, scope_args, {"onlyMissing": only_missing})

    def downloadSubtitle(
        self,
        scope: Scope = None,
        scope_args: list = None,
        language: str = None,
        only_missing: bool = None,
    ) -> dict:
        """Chercher et télécharger les sous-titres. language : code ISO (défaut : réglages)."""
        return self.run(
            "downloadSubtitle", scope, scope_args, {"language": language, "onlyMissing": only_missing}
        )

    def downloadMissingArtwork(
        self, scope: Scope = None, scope_args: list = None, scraper: str | list = None
    ) -> dict:
        """Télécharger l'artwork manquant. scraper : ids séparés par des virgules."""
        return self.run("downloadMissingArtwork", scope, scope_args, {"scraper": _join(scraper)})

    def downloadTheme(
        self, scope: Scope = None, scope_args: list = None, only_missing: bool = None
    ) -> dict:
        """Télécharger les fichiers de thème (only_missing défaut true)."""
        return self.run("downloadTheme", scope, scope_args, {"onlyMissing": only_missing})

    def rename(self, scope: Scope = None, scope_args: list = None, profile: str = None) -> dict:
        """Renommer et déplacer les fichiers. profile : nom du profil (défaut : profil par défaut)."""
        return self.run("rename", scope, scope_args, {"profile": profile})

    def export(
        self,
        scope: Scope = None,
        scope_args: list = None,
        template: str = None,
        export_path: str = None,
    ) -> dict:
        """Exporter les séries. template et export_path sont requis par TMM."""
        return self.run("export", scope, scope_args, {"template": template, "exportPath": export_path})

    def writeNfo(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Réécrire les données série/saison/épisode dans les NFO."""
        return self.run("writeNfo", scope, scope_args)

    def cleanup(self, scope: Scope = None, scope_args: list = None, dry_run: bool = None) -> dict:
        """Supprimer les fichiers indésirables. dry_run (défaut false) se contente de journaliser."""
        return self.run("cleanup", scope, scope_args, {"dryRun": dry_run})

    def postProcess(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Exécuter les scripts de post-traitement des séries et épisodes."""
        return self.run("postProcess", scope, scope_args)

    def updateKodi(self, scope: Scope = None, scope_args: list = None, full: bool = None) -> dict:
        """Demander à Kodi de recharger séries/épisodes. full (défaut true) rafraîchit tous les épisodes."""
        return self.run("updateKodi", scope, scope_args, {"full": full})

    def syncTrakt(
        self,
        scope: Scope = None,
        scope_args: list = None,
        collection: bool = None,
        watched: bool = None,
        rating: bool = None,
    ) -> dict:
        """Synchroniser vers Trakt.tv (collection/watched/rating défaut true)."""
        return self.run(
            "syncTrakt",
            scope,
            scope_args,
            {"collection": collection, "watched": watched, "rating": rating},
        )

    def syncSimkl(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Synchroniser l'état « vu » vers Simkl.com."""
        return self.run("syncSimkl", scope, scope_args)


class MovieSetsEndpoint(TMMEndpoint):
    """Sagas - *[🔗 Endpoint documentation](https://www.tinymediamanager.org/docs/http-api#movie-sets)*"""

    default_scopes = MOVIESET_SCOPES

    def __init__(self, parent: "TMM") -> None:
        super().__init__(parent)
        self.url = f"{self.parent.base}/movieset"

    def scrape(self, scope: Scope = None, scope_args: list = None, scraper: str = None) -> dict:
        """Scraper les métadonnées des sagas (scope par défaut : all)."""
        return self.run("scrape", scope, scope_args, {"scraper": scraper})

    def downloadMissingArtwork(
        self, scope: Scope = None, scope_args: list = None, scraper: str | list = None
    ) -> dict:
        """Télécharger l'artwork manquant des sagas. scraper : ids séparés par des virgules."""
        return self.run("downloadMissingArtwork", scope, scope_args, {"scraper": _join(scraper)})

    def cleanupArtwork(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Déplacer l'artwork existant dans les bons dossiers (selon les réglages)."""
        return self.run("cleanupArtwork", scope, scope_args)

    def rename(self, scope: Scope = None, scope_args: list = None, profile: str = None) -> dict:
        """Renommer et déplacer les fichiers de tous les films des sagas."""
        return self.run("rename", scope, scope_args, {"profile": profile})

    def export(
        self,
        scope: Scope = None,
        scope_args: list = None,
        template: str = None,
        export_path: str = None,
    ) -> dict:
        """Exporter les sagas. template et export_path sont requis par TMM."""
        return self.run("export", scope, scope_args, {"template": template, "exportPath": export_path})

    def writeNfo(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Réécrire les données de saga dans les NFO (nécessite des noms de fichiers configurés)."""
        return self.run("writeNfo", scope, scope_args)

    def postProcess(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Exécuter les scripts de post-traitement des sagas et de leurs films."""
        return self.run("postProcess", scope, scope_args)

    def updateKodi(self, scope: Scope = None, scope_args: list = None) -> dict:
        """Demander à Kodi de recharger les films des sagas depuis les NFO."""
        return self.run("updateKodi", scope, scope_args)

    def syncTrakt(
        self,
        scope: Scope = None,
        scope_args: list = None,
        collection: bool = None,
        watched: bool = None,
        rating: bool = None,
    ) -> dict:
        """Synchroniser les films des sagas vers Trakt.tv (défaut true)."""
        return self.run(
            "syncTrakt",
            scope,
            scope_args,
            {"collection": collection, "watched": watched, "rating": rating},
        )


class SystemEndpoint(TMMEndpoint):
    """Système - *[🔗 Endpoint documentation](https://www.tinymediamanager.org/docs/http-api#system)*"""

    def __init__(self, parent: "TMM") -> None:
        super().__init__(parent)
        self.url = f"{self.parent.base}/system"

    def status(self) -> dict:
        """État courant : version, RUNNING/SHUTTING_DOWN, busy, tâches, pool de workers (dans `data`)."""
        resp = requests.get(self.url, headers={"api-key": self.parent.api_key}, timeout=30)
        if resp.status_code != 200:
            raise TMMError(resp)
        return resp.json()

    def shutdown(self, force: bool = None) -> dict:
        """Arrêter TMM après la dernière tâche. force (défaut false) quitte immédiatement."""
        return self.run("shutdown", args={"force": force})


class DocsEndpoint(TMMEndpoint):
    """Documentation - *[🔗 Endpoint documentation](https://www.tinymediamanager.org/docs/http-api#api-documentation-endpoint)*"""

    def get(self) -> dict:
        """Le document OpenAPI de cette API en JSON."""
        resp = requests.get(
            f"{self.parent.base}/docs",
            headers={"api-key": self.parent.api_key},
            timeout=30,
        )
        if resp.status_code != 200:
            raise TMMError(resp)
        return resp.json()


def _join(scraper: str | list | None) -> str | None:
    """TMM wants artwork scrapers as one comma separated string."""
    if isinstance(scraper, (list, tuple, set)):
        return ",".join(scraper)
    return scraper

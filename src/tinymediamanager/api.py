import requests

from .errors import TMMError
from .scopes import Scope

from .endpoints import (
    MoviesEndpoint,
    TVShowsEndpoint,
    MovieSetsEndpoint,
    SystemEndpoint,
    DocsEndpoint,
)


class TMM:
    """*[🔗 Endpoint documentation](https://www.tinymediamanager.org/docs/http-api)*"""
                                
    def __init__(self, host: str = "localhost", port: int = 7878, api_key: str = None):
        self.host = host
        self.port = port
        self.api_key = api_key
        self.base = f"http://{host}:{port}/api"
        self._batch = None  # open Batch while inside an endpoint's batch() block

        self.movies = MoviesEndpoint(self)
        self.tvshows = TVShowsEndpoint(self)
        self.movieset = MovieSetsEndpoint(self)
        self.system = SystemEndpoint(self)
        self.docs = DocsEndpoint(self)

    @staticmethod
    def command(action: str, scope: Scope = None, scope_args: list = None, args: dict = None) -> dict:
        """Build one command payload without sending it."""
        payload = {"action": action}
        if scope:
            payload["scope"] = {"name": scope.value}
            if scope_args:
                payload["scope"]["args"] = scope_args
        if args:
            # TMM only accepts string values in args ("true", "1", ...)
            payload["args"] = {
                k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in args.items() if v is not None
            }
        return payload

    def trigger_action(
        self,
        endpoint_url: str,
        action: str | list,
        scope: Scope = None,
        scope_args: list = None,
        args: dict = None,
    ) -> dict:
        """Send an action (or a list of commands, which TMM runs in its own logical order).

        Inside `with tmm.movies.batch()`, commands are only collected: see `Batch.send`.
        """
        if isinstance(action, list):
            payload = action
        else:
            payload = self.command(action, scope, scope_args, args)
            if self._batch is not None:
                if self._batch.endpoint_url != endpoint_url:
                    raise RuntimeError(
                        f"batch is open for {self._batch.endpoint_url}, cannot add a command for {endpoint_url}"
                    )
                self._batch.commands.append(payload)
                return payload

        resp = requests.post(
            endpoint_url,
            headers={"api-key": self.api_key},
            json=payload,
            timeout=30,
        )

        if resp.status_code != 200:
            raise TMMError(resp)

        return resp.json()
 
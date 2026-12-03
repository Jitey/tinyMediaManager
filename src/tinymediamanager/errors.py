class TMMError(Exception):
    """A non-200 answer from tinyMediaManager (403 = invalid API key, 503 = shutting down)."""

    def __init__(self, response) -> None:
        super().__init__(f"{response.status_code} - {response.reason}: {response.text}")
        self.status_code = response.status_code

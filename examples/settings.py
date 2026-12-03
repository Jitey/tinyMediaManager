from dataclasses import dataclass, field

from os import getenv
from dotenv import load_dotenv
load_dotenv(dotenv_path=".env")



class BaseConnection:
    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(host={self.host}, port={self.port}, api_key={'*' * len(self.api_key)})"



@dataclass(slots=True, frozen=True)
class LocalConnection(BaseConnection):
    host: str = "localhost"
    port: int = field(default_factory=lambda: int(getenv("TMM_LOCAL_PORT", 7878)))
    api_key: str = field(default_factory=lambda: getenv("TMM_LOCAL_API_KEY"))


@dataclass(slots=True, frozen=True)
class RemoteConnection(BaseConnection):
    host: str = field(default_factory=lambda: getenv("TMM_HOST"))
    port: int = field(default_factory=lambda: int(getenv("TMM_PORT", 7878)))
    api_key: str = field(default_factory=lambda: getenv("TMM_API_KEY"))


@dataclass(slots=True, frozen=True)
class ConnectionSettings:
    local: LocalConnection = field(default_factory=LocalConnection)
    remote: RemoteConnection = field(default_factory=RemoteConnection)
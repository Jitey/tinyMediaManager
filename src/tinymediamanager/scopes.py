from enum import Enum



class Scope(Enum):
    NEW = "new"
    ALL = "all"
    UNSCRAPED = "unscraped"
    PATH = "path"
    DATA_SOURCE = "dataSource"
    SINGLE = "single"
    SHOW = "show"
    TMDB_ID = "tmdbId"
    IMDB_ID = "imdbId"
    TVDB_ID = "tvdbId"
    NAME = "name"
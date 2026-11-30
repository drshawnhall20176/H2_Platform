"""Nov 30: nflreadpy's cache dir must be a Path (a string broke every NFL stats download)."""
from pathlib import Path


def test_cache_dir_is_a_path_and_usable():
    import nfl_engine  # noqa: F401 -- sets the config
    from nflreadpy.config import get_config
    d = get_config().cache_dir
    assert isinstance(d, Path)
    d.mkdir(parents=True, exist_ok=True)

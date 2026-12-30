"""Alembic path configuration tests."""

from configparser import ConfigParser
from pathlib import Path


def test_alembic_paths_resolve_from_backend_directory() -> None:
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    parser = ConfigParser(interpolation=None)
    parser.read(alembic_ini, encoding="utf-8")
    here = alembic_ini.parent

    script_location = parser["alembic"]["script_location"].replace(
        "%(here)s", str(here)
    )
    prepend_sys_path = parser["alembic"]["prepend_sys_path"].replace(
        "%(here)s", str(here)
    )

    assert (Path(script_location) / "env.py").exists()
    assert Path(prepend_sys_path) == here

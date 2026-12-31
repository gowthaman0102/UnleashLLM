"""Cross-platform TerraTrace AI Docker Compose operational & backup CLI."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
_SAFE_DB_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")


def _load_env_file(env_file: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_file.is_file():
        return values
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip()
    return values


def _compose_cmd(
    env_file: Path, compose_files: list[str], project_name: str | None = None
) -> list[str]:
    cmd = ["docker", "compose"]
    if project_name:
        cmd.extend(["-p", project_name])
    cmd.extend(["--env-file", str(env_file)])
    for cf in compose_files:
        cmd.extend(["-f", cf])
    return cmd


def _run(cmd: list[str], *, stdin_bytes: bytes | None = None) -> bytes:
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        input=stdin_bytes,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{err}")
    return proc.stdout


def backup_database(
    *,
    env_file: Path,
    compose_files: list[str],
    backup_dir: Path,
    retention_days: int,
    project_name: str | None = None,
) -> Path:
    env = _load_env_file(env_file)
    db_name = env.get("POSTGRES_DB", "terratrace_db")
    db_user = env.get("POSTGRES_USER", "terratrace")
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dump_path = backup_dir / f"terratrace_{db_name}_{stamp}.dump"
    sha_path = dump_path.with_suffix(".dump.sha256")

    base = _compose_cmd(env_file, compose_files, project_name)
    dump_bytes = _run(
        [
            *base,
            "exec",
            "-T",
            "postgres",
            "pg_dump",
            "-U",
            db_user,
            "-d",
            db_name,
            "-Fc",
            "--no-owner",
            "--no-privileges",
        ]
    )
    if not dump_bytes.startswith(b"PGDMP"):
        raise RuntimeError("Backup output is not a valid PostgreSQL custom dump archive.")

    _run(
        [*base, "exec", "-T", "postgres", "pg_restore", "--list"],
        stdin_bytes=dump_bytes,
    )

    dump_path.write_bytes(dump_bytes)
    digest = sha256(dump_bytes).hexdigest()
    sha_path.write_text(f"{digest}  {dump_path.name}\n", encoding="utf-8")

    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    for item in backup_dir.iterdir():
        if item.is_file() and (item.name.endswith(".dump") or item.name.endswith(".dump.sha256")):
            mtime = datetime.fromtimestamp(item.stat().st_mtime, tz=UTC)
            if mtime < cutoff:
                item.unlink()

    print(f"BACKUP_OK path={dump_path} size={len(dump_bytes)} sha256={digest}")
    return dump_path


def restore_database(
    *,
    env_file: Path,
    compose_files: list[str],
    dump_path: Path,
    target_db: str,
    force_live: bool,
    project_name: str | None = None,
) -> None:
    if not _SAFE_DB_RE.match(target_db):
        raise ValueError(f"Unsafe database name: {target_db}")
    if not dump_path.is_file():
        raise FileNotFoundError(f"Backup file not found: {dump_path}")

    env = _load_env_file(env_file)
    live_db = env.get("POSTGRES_DB", "terratrace_db")
    db_user = env.get("POSTGRES_USER", "terratrace")
    if target_db == live_db and not force_live:
        raise RuntimeError(
            f"Refusing to overwrite live database '{live_db}' without --force-overwrite-live."
        )

    dump_bytes = dump_path.read_bytes()
    sha_path = dump_path.with_suffix(".dump.sha256")
    if sha_path.is_file():
        expected = sha_path.read_text(encoding="utf-8").split()[0].strip()
        actual = sha256(dump_bytes).hexdigest()
        if expected != actual:
            raise RuntimeError(f"Backup SHA-256 mismatch: expected={expected}, actual={actual}")

    base = _compose_cmd(env_file, compose_files, project_name)
    _run([*base, "exec", "-T", "postgres", "pg_restore", "--list"], stdin_bytes=dump_bytes)

    if target_db != live_db:
        _run(
            [
                *base,
                "exec",
                "-T",
                "postgres",
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                db_user,
                "-d",
                "postgres",
                "-c",
                f'DROP DATABASE IF EXISTS "{target_db}";',
                "-c",
                f'CREATE DATABASE "{target_db}" OWNER "{db_user}";',
            ]
        )

    _run(
        [
            *base,
            "exec",
            "-T",
            "postgres",
            "pg_restore",
            "--no-owner",
            "--no-privileges",
            "--clean",
            "--if-exists",
            "-U",
            db_user,
            "-d",
            target_db,
        ],
        stdin_bytes=dump_bytes,
    )

    out = _run(
        [
            *base,
            "exec",
            "-T",
            "postgres",
            "psql",
            "-t",
            "-A",
            "-U",
            db_user,
            "-d",
            target_db,
            "-c",
            "SELECT version_num FROM alembic_version;",
        ]
    ).decode("utf-8").strip()
    print(f"RESTORE_OK target_db={target_db} alembic_version={out}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TerraTrace AI operational tooling")
    parser.add_argument("-p", "--project-name", default=None)
    parser.add_argument("--env-file", default=".env.docker")
    parser.add_argument(
        "-f", "--file", action="append", dest="compose_files", default=None
    )
    sub = parser.add_subparsers(dest="command", required=True)

    b_cmd = sub.add_parser("backup", help="Create and verify PostgreSQL dump backup")
    b_cmd.add_argument("--backup-dir", default="backups/postgres")
    b_cmd.add_argument("--retention-days", type=int, default=14)

    r_cmd = sub.add_parser("restore", help="Verify and restore PostgreSQL dump backup")
    r_cmd.add_argument("--dump-file", required=True)
    r_cmd.add_argument("--target-db", required=True)
    r_cmd.add_argument("--force-overwrite-live", action="store_true")

    args = parser.parse_args(argv)
    env_file = (ROOT / args.env_file).resolve() if not Path(args.env_file).is_absolute() else Path(args.env_file)
    compose_files = args.compose_files or ["docker-compose.yml"]

    if args.command == "backup":
        backup_dir = (
            (ROOT / args.backup_dir).resolve()
            if not Path(args.backup_dir).is_absolute()
            else Path(args.backup_dir)
        )
        backup_database(
            env_file=env_file,
            compose_files=compose_files,
            backup_dir=backup_dir,
            retention_days=args.retention_days,
            project_name=args.project_name,
        )
        return 0
    if args.command == "restore":
        dump_file = (
            (ROOT / args.dump_file).resolve()
            if not Path(args.dump_file).is_absolute()
            else Path(args.dump_file)
        )
        restore_database(
            env_file=env_file,
            compose_files=compose_files,
            dump_path=dump_file,
            target_db=args.target_db,
            force_live=args.force_overwrite_live,
            project_name=args.project_name,
        )
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

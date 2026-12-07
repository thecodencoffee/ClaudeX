"""Verified, copy-only migration of desktop data from an older app-data path."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from dotenv import dotenv_values
from dotenv.parser import parse_stream

logger = logging.getLogger("cloud.data_migration")
_MARKER = ".cloud-data-migration.json"
_TABLES = ("conversations", "messages", "memories", "attachments")


@dataclass
class MigrationResult:
    status: str
    warning: str | None = None


def _has_payload(data_dir: Path, env_file: Path) -> bool:
    if data_dir.is_dir() and any(data_dir.iterdir()):
        return True
    return env_file.is_file() and env_file.stat().st_size > 0


def _legacy_has_payload(data_dir: Path, env_file: Path) -> bool:
    data_dir, env_file = Path(data_dir), Path(env_file)
    return (data_dir / "claudex.sqlite3").is_file() or (
        env_file.is_file() and env_file.stat().st_size > 0
    )


def _counts(database: Path) -> dict[str, int]:
    with sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True) as con:
        integrity = con.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise ValueError("SQLite integrity check failed")
        tables = {
            row[0]
            for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        return {
            table: int(con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
            if table in tables
            else 0
            for table in _TABLES
        }


def _copy_sqlite(source: Path, destination: Path) -> None:
    with (
        sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True) as src,
        sqlite3.connect(destination) as dst,
    ):
        src.backup(dst)


def _verify(database: Path, env_file: Path, expected: dict[str, int]) -> None:
    if _counts(database) != expected:
        raise ValueError("Copied database row counts do not match")
    if env_file.exists():
        with env_file.open(encoding="utf-8") as stream:
            if any(binding.error for binding in parse_stream(stream)):
                raise ValueError("Copied settings file could not be parsed")
        dotenv_values(env_file)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_marker(marker: Path, values: dict[str, str]) -> None:
    temporary = marker.with_suffix(".tmp")
    temporary.write_text(json.dumps(values), encoding="utf-8")
    os.replace(temporary, marker)


def _recover_install(
    data_dir: Path,
    env_file: Path,
    staging: Path,
    marker: Path,
    manifest: dict[str, str],
) -> None:
    staged_db = staging / "data" / "claudex.sqlite3"
    staged_env = staging / ".env"
    final_db = data_dir / "claudex.sqlite3"
    data_dir.parent.mkdir(parents=True, exist_ok=True)

    if not staged_db.is_file() or _sha256(staged_db) != manifest["database_sha256"]:
        raise ValueError("Verified staging database is missing or changed")
    if staged_env.exists() and _sha256(staged_env) != manifest["env_sha256"]:
        raise ValueError("Verified staging settings are missing or changed")

    if final_db.exists():
        if _sha256(final_db) != manifest["database_sha256"]:
            raise ValueError(
                "Destination database changed during interrupted migration"
            )
    else:
        if data_dir.exists() and any(data_dir.iterdir()):
            raise ValueError("Destination contains unrelated data")
        if data_dir.exists():
            data_dir.rmdir()
        data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(data_dir, 0o700)
        temporary_db = data_dir / ".claudex.sqlite3.migrating"
        shutil.copy2(staged_db, temporary_db)
        os.replace(temporary_db, final_db)

    if staged_env.exists():
        if env_file.exists():
            if env_file.stat().st_size and _sha256(env_file) != manifest["env_sha256"]:
                raise ValueError(
                    "Destination settings changed during interrupted migration"
                )
        else:
            env_file.parent.mkdir(parents=True, exist_ok=True)
            temporary_env = env_file.with_name(env_file.name + ".migrating")
            shutil.copy2(staged_env, temporary_env)
            os.replace(temporary_env, env_file)
    shutil.rmtree(staging, ignore_errors=True)
    marker.unlink(missing_ok=True)


def migrate_data_directory(
    *,
    data_dir: Path,
    env_file: Path,
    legacy_data_dirs: list[Path],
    legacy_env_files: list[Path],
) -> MigrationResult:
    """Migrate only into an empty destination; the source is never modified."""
    data_dir = Path(data_dir)
    env_file = Path(env_file)
    marker = data_dir.parent / _MARKER
    staging = data_dir.parent / ".cloud-data-migration-staging"
    data_dir.parent.mkdir(parents=True, exist_ok=True)

    if marker.is_file():
        try:
            manifest = json.loads(marker.read_text(encoding="utf-8"))
            _recover_install(data_dir, env_file, staging, marker, manifest)
            logger.info("Recovered a previously verified desktop data migration")
            return MigrationResult("recovered")
        except Exception:
            logger.exception(
                "Legacy data migration recovery failed; existing data was preserved"
            )
            return MigrationResult(
                "failed",
                "Legacy data migration could not be verified or recovered. Startup stopped and the previous data remains intact. Restart to retry an interrupted copy or see application logs.",
            )

    if _has_payload(data_dir, env_file):
        old_exists = any(
            _legacy_has_payload(directory, env)
            for directory, env in zip(legacy_data_dirs, legacy_env_files, strict=False)
        )
        warning = (
            "Both the current and previous data locations contain data. Cloud is using the current location and left the previous copy untouched."
            if old_exists
            else None
        )
        if warning:
            logger.warning(
                "Both current and legacy data locations contain data; using current location"
            )
        return MigrationResult("current", warning)

    source_pair = next(
        (
            (Path(directory), Path(env))
            for directory, env in zip(legacy_data_dirs, legacy_env_files, strict=False)
            if _legacy_has_payload(Path(directory), Path(env))
        ),
        None,
    )
    if source_pair is None:
        return MigrationResult("none")
    source_data, source_env = source_pair
    source_db = source_data / "claudex.sqlite3"

    try:
        if not source_db.is_file():
            raise ValueError("Previous data location has settings but no database")
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        backup_root = data_dir.parent / "legacy-backups"
        backup_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(backup_root, 0o700)
        backup = backup_root / timestamp
        backup.mkdir(mode=0o700)
        backup_db = backup / "claudex.sqlite3"
        # The old app is not running during launcher startup. Preserve its exact
        # database/WAL bytes first; all SQLite reads happen against this copy.
        shutil.copy2(source_db, backup_db)
        os.chmod(backup_db, 0o600)
        if _sha256(source_db) != _sha256(backup_db):
            raise ValueError("Timestamped database backup did not match its source")
        for suffix in ("-wal",):
            sidecar = Path(str(source_db) + suffix)
            if sidecar.is_file():
                backup_sidecar = Path(str(backup_db) + suffix)
                shutil.copy2(sidecar, backup_sidecar)
                if _sha256(sidecar) != _sha256(backup_sidecar):
                    raise ValueError(
                        "Timestamped database journal backup did not match"
                    )
        backup_env = backup / ".env"
        if source_env.is_file():
            shutil.copy2(source_env, backup_env)
            os.chmod(backup_env, 0o600)
            if _sha256(source_env) != _sha256(backup_env):
                raise ValueError("Timestamped settings backup did not match its source")
        expected_counts = _counts(backup_db)
        _verify(backup_db, backup_env, expected_counts)

        if staging.exists():
            shutil.rmtree(staging)
        (staging / "data").mkdir(mode=0o700, parents=True)
        os.chmod(staging, 0o700)
        staged_db = staging / "data" / "claudex.sqlite3"
        _copy_sqlite(backup_db, staged_db)
        staged_env = staging / ".env"
        if backup_env.exists():
            shutil.copy2(backup_env, staged_env)
            os.chmod(staged_env, 0o600)
        _verify(staged_db, staged_env, expected_counts)
        manifest = {
            "database_sha256": _sha256(staged_db),
            "env_sha256": _sha256(staged_env) if staged_env.exists() else "",
        }
        _write_marker(marker, manifest)
        _recover_install(data_dir, env_file, staging, marker, manifest)
        logger.info(
            "Copied and verified legacy desktop data; the previous location remains unchanged"
        )
        return MigrationResult("migrated")
    except Exception:
        logger.exception(
            "Legacy data migration failed verification; the previous location was preserved"
        )
        return MigrationResult(
            "failed",
            "Legacy data migration could not be verified. Startup stopped and the previous data remains intact. See application logs for details.",
        )

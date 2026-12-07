from __future__ import annotations

import asyncio
import hashlib
import sqlite3
import stat

import pytest
from fastapi.testclient import TestClient

import app as cloud_app
from tools import data_migration


def _legacy_layout(root):
    old = root / "legacy"
    old_data = old / "data"
    old_data.mkdir(parents=True)
    database = old_data / "claudex.sqlite3"
    original_data, original_db = cloud_app.DATA, cloud_app.DB_FILE
    try:
        cloud_app.DATA, cloud_app.DB_FILE = old_data, database
        cloud_app.init_db()
    finally:
        cloud_app.DATA, cloud_app.DB_FILE = original_data, original_db
    with sqlite3.connect(database) as con:
        con.execute(
            "INSERT INTO conversations(id,title,created_at,updated_at) VALUES ('c1','Old conversation','now','now')"
        )
        con.execute(
            "INSERT INTO messages(conversation_id,role,content,created_at) VALUES ('c1','user','Old message','now')"
        )
        con.execute(
            "INSERT INTO memories(content,category,created_at) VALUES ('Old memory','preference','now')"
        )
        con.execute(
            "INSERT INTO attachments(id,conversation_id,filename,media_type,size_bytes,created_at) VALUES ('a1','c1','old.txt','text/plain',4,'now')"
        )
        con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO settings VALUES ('theme','dark')")
    (old / ".env").write_text("NVIDIA_API_KEY=nvapi-TEST\n", encoding="utf-8")
    return old


def test_backend_finds_old_desktop_database_and_env(tmp_path, monkeypatch):
    old = _legacy_layout(tmp_path)
    new = tmp_path / "new-cloud"
    data = new / "data"
    env_file = new / ".env"
    data.mkdir(parents=True)
    monkeypatch.setattr(cloud_app, "DATA", data)
    monkeypatch.setattr(cloud_app, "DB_FILE", data / "claudex.sqlite3")
    monkeypatch.setattr(cloud_app, "ENV_FILE", env_file)
    monkeypatch.setattr(cloud_app, "LEGACY_DATA_DIRS", [old / "data"])
    monkeypatch.setattr(cloud_app, "LEGACY_ENV_FILES", [old / ".env"])

    result = cloud_app.migrate_legacy_data(
        data_dir=data,
        env_file=env_file,
        legacy_data_dirs=cloud_app.LEGACY_DATA_DIRS,
        legacy_env_files=cloud_app.LEGACY_ENV_FILES,
    )
    assert result.status == "migrated"

    with sqlite3.connect(data / "claudex.sqlite3") as con:
        assert con.execute("SELECT title FROM conversations").fetchone() == (
            "Old conversation",
        )
        assert tuple(
            con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in (
                "conversations",
                "messages",
                "memories",
                "attachments",
                "settings",
            )
        ) == (1, 1, 1, 1, 1)
    from dotenv import dotenv_values

    parsed = dotenv_values(env_file)
    assert _is_test_key(parsed.get("NVIDIA_API_KEY"))
    assert "nvapi-TEST" not in repr(result)


def test_desktop_startup_runs_migration_before_database_initialization(
    tmp_path, monkeypatch
):
    old = _legacy_layout(tmp_path)
    new = tmp_path / "new-cloud"
    data = new / "data"
    env_file = new / ".env"
    monkeypatch.setattr(cloud_app, "DATA", data)
    monkeypatch.setattr(cloud_app, "DB_FILE", data / "claudex.sqlite3")
    monkeypatch.setattr(cloud_app, "ENV_FILE", env_file)
    monkeypatch.setattr(cloud_app, "LEGACY_DATA_DIRS", [old / "data"])
    monkeypatch.setattr(cloud_app, "LEGACY_ENV_FILES", [old / ".env"])
    monkeypatch.setenv("CLAUDEX_ACCESS_TOKEN", "t" * 40)

    with TestClient(
        cloud_app.app,
        base_url="http://localhost",
        client=("127.0.0.1", 50000),
    ) as client:
        client.headers.update({"Authorization": "Bearer " + "t" * 40})
        response = client.get("/api/config")
        assert response.status_code == 200
        with sqlite3.connect(data / "claudex.sqlite3") as con:
            assert con.execute("SELECT title FROM conversations").fetchone() == (
                "Old conversation",
            )
        assert "nvapi-TEST" not in response.text


def _is_test_key(value):
    return (
        value is not None
        and hashlib.sha256(value.encode()).hexdigest()
        == hashlib.sha256(b"nvapi-TEST").hexdigest()
    )


def _run(old, new, *, monkeypatch=None):
    data = new / "data"
    env_file = new / ".env"
    data.mkdir(parents=True, exist_ok=True)
    if monkeypatch:
        monkeypatch.setattr(cloud_app, "DATA", data)
        monkeypatch.setattr(cloud_app, "DB_FILE", data / "claudex.sqlite3")
        monkeypatch.setattr(cloud_app, "ENV_FILE", env_file)
        monkeypatch.setattr(cloud_app, "LEGACY_DATA_DIRS", [old / "data"])
        monkeypatch.setattr(cloud_app, "LEGACY_ENV_FILES", [old / ".env"])
    return data_migration.migrate_data_directory(
        data_dir=data,
        env_file=env_file,
        legacy_data_dirs=[old / "data"],
        legacy_env_files=[old / ".env"],
    )


def test_both_locations_present_keeps_current_without_overwrite(tmp_path):
    old = _legacy_layout(tmp_path)
    new = tmp_path / "new"
    new_data = new / "data"
    new_data.mkdir(parents=True)
    with sqlite3.connect(new_data / "claudex.sqlite3") as con:
        con.execute("CREATE TABLE conversations (id TEXT, title TEXT)")
        con.execute("INSERT INTO conversations VALUES ('new', 'Current')")
    result = _run(old, new)
    assert result.status == "current"
    assert "Both the current and previous" in result.warning
    with sqlite3.connect(new_data / "claudex.sqlite3") as con:
        assert con.execute("SELECT title FROM conversations").fetchone() == ("Current",)


def test_corrupt_old_database_is_not_copied_or_changed(tmp_path):
    old = tmp_path / "legacy"
    old_data = old / "data"
    old_data.mkdir(parents=True)
    corrupt = old_data / "claudex.sqlite3"
    corrupt.write_bytes(b"not a sqlite database")
    before = hashlib.sha256(corrupt.read_bytes()).hexdigest()
    result = _run(old, tmp_path / "new")
    assert result.status == "failed"
    assert hashlib.sha256(corrupt.read_bytes()).hexdigest() == before
    assert not (tmp_path / "new/data/claudex.sqlite3").exists()
    assert "remains intact" in result.warning


def test_unparseable_legacy_settings_stop_migration_without_logging_key(
    tmp_path, caplog
):
    old = _legacy_layout(tmp_path)
    (old / ".env").write_text('NVIDIA_API_KEY="nvapi-TEST\n', encoding="utf-8")
    result = _run(old, tmp_path / "new")
    assert result.status == "failed"
    assert "nvapi-TEST" not in result.warning
    assert "nvapi-TEST" not in caplog.text
    assert not (tmp_path / "new/data/claudex.sqlite3").exists()


def test_startup_failure_surfaces_secret_free_status_and_log(tmp_path, monkeypatch):
    old = _legacy_layout(tmp_path)
    source_db = old / "data/claudex.sqlite3"
    source_db.write_bytes(b"corrupt database")
    original = hashlib.sha256(source_db.read_bytes()).hexdigest()
    new = tmp_path / "new"
    data = new / "data"
    env_file = new / ".env"
    monkeypatch.setattr(cloud_app, "DATA", data)
    monkeypatch.setattr(cloud_app, "DB_FILE", data / "claudex.sqlite3")
    monkeypatch.setattr(cloud_app, "ENV_FILE", env_file)
    monkeypatch.setattr(cloud_app, "LEGACY_DATA_DIRS", [old / "data"])
    monkeypatch.setattr(cloud_app, "LEGACY_ENV_FILES", [old / ".env"])
    status_file = new / "data-migration-status.txt"
    monkeypatch.setenv("CLAUDEX_MIGRATION_STATUS_FILE", str(status_file))

    async def start_application():
        async with cloud_app.lifespan(cloud_app.app):
            pass

    with pytest.raises(RuntimeError, match="previous data remains intact"):
        asyncio.run(start_application())
    migration_log = new / "data-migration.log"
    assert status_file.is_file() and migration_log.is_file()
    assert "nvapi-TEST" not in status_file.read_text(encoding="utf-8")
    assert "nvapi-TEST" not in migration_log.read_text(encoding="utf-8")
    assert hashlib.sha256(source_db.read_bytes()).hexdigest() == original
    assert not (data / "claudex.sqlite3").exists()


def test_read_only_old_location_is_copied_without_writes(tmp_path):
    old = _legacy_layout(tmp_path)
    before = {
        path.relative_to(old): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in old.rglob("*")
        if path.is_file()
    }
    for path in old.rglob("*"):
        path.chmod(
            stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH
            if path.is_file()
            else stat.S_IRUSR | stat.S_IXUSR
        )
    old.chmod(stat.S_IRUSR | stat.S_IXUSR)
    result = _run(old, tmp_path / "new")
    assert result.status == "migrated"
    after = {
        path.relative_to(old): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in old.rglob("*")
        if path.is_file()
    }
    assert before == after


def test_empty_old_location_is_ignored(tmp_path):
    old = tmp_path / "legacy"
    (old / "data").mkdir(parents=True)
    result = _run(old, tmp_path / "new")
    assert result.status == "none"
    assert not (tmp_path / "new/data/claudex.sqlite3").exists()


def test_running_migration_twice_never_duplicates_or_overwrites(tmp_path):
    old = _legacy_layout(tmp_path)
    new = tmp_path / "new"
    first = _run(old, new)
    database = new / "data/claudex.sqlite3"
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    second = _run(old, new)
    assert first.status == "migrated"
    assert second.status == "current"
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
    assert len(list((new / "legacy-backups").iterdir())) == 1


def test_restart_recovers_interrupted_install_after_database_copy(
    tmp_path, monkeypatch
):
    old = _legacy_layout(tmp_path)
    new = tmp_path / "new"
    original_replace = data_migration.os.replace
    interrupted = False

    def fail_on_env_install(source, destination):
        nonlocal interrupted
        if str(destination).endswith("/.env") and not interrupted:
            interrupted = True
            raise OSError("simulated interrupted settings copy")
        return original_replace(source, destination)

    monkeypatch.setattr(data_migration.os, "replace", fail_on_env_install)
    first = _run(old, new)
    assert first.status == "failed"
    assert (new / "data/claudex.sqlite3").is_file()
    assert not (new / ".env").exists()
    monkeypatch.setattr(data_migration.os, "replace", original_replace)
    second = _run(old, new)
    assert second.status == "recovered"
    with sqlite3.connect(new / "data/claudex.sqlite3") as con:
        assert con.execute("SELECT title FROM conversations").fetchone() == (
            "Old conversation",
        )

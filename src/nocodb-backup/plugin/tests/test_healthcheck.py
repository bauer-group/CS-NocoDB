"""`backuphelper nocodb healthcheck`, the image's HEALTHCHECK: a container with
nothing to back up is unhealthy at once, everything else is the engine's verdict."""

import json

import pytest
from backuphelper.cli import app
from backuphelper.state import record_daemon_start
from typer.testing import CliRunner

DATABASE = {"type": "postgres", "name": "database", "host": "db", "database": "nocodb"}
FILES = {"type": "filesystem", "name": "nocodb-data", "path": "/nocodb-data"}
REST = {"type": "nocodb-rest", "name": "nocodb", "api_url": "http://nc", "token": "t"}


@pytest.fixture
def check(monkeypatch, tmp_path):
    """Runs the check like Docker does, on the data dir of a daemon that just started."""
    monkeypatch.setenv("BACKUP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("BACKUP_CONFIG_JSON", raising=False)
    record_daemon_start(tmp_path)

    def run(config=None):
        if config is not None:
            monkeypatch.setenv("BACKUP_CONFIG_JSON", config)
        return CliRunner().invoke(app, ["nocodb", "healthcheck"])

    return run


def _job(*sources):
    return json.dumps({"jobs": [{"name": "main", "sources": list(sources)}]})


@pytest.mark.parametrize("config", [None, "{}", '{"jobs": []}'])
def test_no_job_is_unhealthy(check, config):
    result = check(config)
    assert result.exit_code == 1
    assert "unhealthy: no backup job is configured" in result.output


@pytest.mark.parametrize("sources", [
    [],
    [DATABASE | {"enabled": False}, FILES | {"enabled": False}, REST | {"enabled": False}],
    [DATABASE | {"enabled": False}, FILES | {"enabled": False}, REST | {"token": ""}],
    [FILES | {"enabled": None}],                   # skipped by the engine as well
    [{"type": "s3", "name": "s3", "bucket": ""}],  # likewise
])
def test_no_active_source_is_unhealthy(check, sources):
    result = check(_job(*sources))
    assert result.exit_code == 1
    assert "unhealthy: no backup source is active" in result.output


@pytest.mark.parametrize("sources", [
    [DATABASE, FILES, REST | {"token": ""}],  # the stack's default without an API token
    [DATABASE | {"enabled": False}, FILES],
    [FILES | {"enabled": "False"}],  # text: the engine runs this source
    [DATABASE | {"enabled": False}, FILES | {"enabled": False}, REST],
])
def test_one_active_source_leaves_the_verdict_to_the_engine(check, sources):
    result = check(_job(*sources))
    assert result.exit_code == 0
    assert "healthy: no backup has run yet - within the 26 h grace" in result.output


def test_engine_failure_is_passed_on(check, monkeypatch):
    monkeypatch.setenv("BACKUP_HEALTHCHECK_MAX_AGE_HOURS", "0")
    result = check(_job(DATABASE))
    assert result.exit_code == 1
    assert "unhealthy: no backup has run" in result.output


def test_a_config_that_does_not_load_is_left_to_the_engine(check):
    result = check("{not json")
    assert "config not loaded" in result.output
    assert "is configured" not in result.output

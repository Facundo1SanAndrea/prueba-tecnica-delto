from pathlib import Path

import pytest

from nimbo.config import DATA_DIR_ENV_VAR, DB_PATH_ENV_VAR, PROJECT_ROOT, data_dir, db_path


@pytest.fixture(autouse=True)
def run_outside_repo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Run every test from a folder outside the repo: if data_dir() resolved
    # relative paths against the current directory, the tests would catch it.
    monkeypatch.chdir(tmp_path)


def test_default_is_data_folder_at_repo_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)

    assert data_dir() == PROJECT_ROOT / "data"
    assert (data_dir() / "clientes.json").is_file()


def test_absolute_env_var_overrides_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom = tmp_path / "custom-data"
    monkeypatch.setenv(DATA_DIR_ENV_VAR, str(custom))

    assert data_dir() == custom


def test_relative_env_var_is_resolved_against_repo_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(DATA_DIR_ENV_VAR, "tests/fixtures")

    assert data_dir() == PROJECT_ROOT / "tests" / "fixtures"


def test_db_default_is_nimbo_db_at_repo_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DB_PATH_ENV_VAR, raising=False)

    assert db_path() == PROJECT_ROOT / "nimbo.db"


def test_db_absolute_env_var_overrides_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom = tmp_path / "tickets.db"
    monkeypatch.setenv(DB_PATH_ENV_VAR, str(custom))

    assert db_path() == custom


def test_db_relative_env_var_is_resolved_against_repo_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(DB_PATH_ENV_VAR, "tmp/test.db")

    assert db_path() == PROJECT_ROOT / "tmp" / "test.db"

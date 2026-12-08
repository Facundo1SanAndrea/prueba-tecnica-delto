"""Project configuration, read from environment variables and the .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

# This file lives in src/nimbo/config.py, so parents[2] is the repo root.
# It assumes the package runs from the source tree (uv installs it in
# editable mode), which is how this project is run.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR_ENV_VAR = "NIMBO_DATA_DIR"
DEFAULT_DATA_DIR = "data"


def load_env() -> None:
    """Load the .env file at the repo root, if it exists.

    Variables already set in the environment win over the ones in the file.
    """
    load_dotenv(PROJECT_ROOT / ".env")


def data_dir() -> Path:
    """Return the directory that holds clientes.json and faq/.

    It is read on every call (not once at import time) so tests can point it
    to their own data with NIMBO_DATA_DIR. A relative path is resolved against
    the repo root, not the current working directory, so the app finds its
    data no matter which folder it is run from.
    """
    path = Path(os.environ.get(DATA_DIR_ENV_VAR) or DEFAULT_DATA_DIR)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path

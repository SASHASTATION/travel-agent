from __future__ import annotations

import sys
import os
from pathlib import Path

from travel_agent.db import DEFAULT_DB_PATH


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DOCUMENTS_DIR = DATA_DIR / "documents"
TRAVELERS_DIR = DATA_DIR / "travelers"
QA_DIR = DATA_DIR / "qa"
REFERENCE_DIR = DATA_DIR / "reference"
EVAL_RESULTS_DIR = PROJECT_ROOT / "eval_results"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_OPENROUTER_MODEL = "openai/gpt-4o-mini"


def ensure_database(db_path: Path | str | None = None) -> Path:
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    if path.exists():
        return path

    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))

    from scripts.csv_to_sql import build_database

    return build_database(path)


__all__ = [
    "DATA_DIR",
    "DOCUMENTS_DIR",
    "EVAL_RESULTS_DIR",
    "DEFAULT_OPENAI_MODEL",
    "DEFAULT_OPENROUTER_MODEL",
    "PROJECT_ROOT",
    "QA_DIR",
    "REFERENCE_DIR",
    "TRAVELERS_DIR",
    "ensure_database",
]

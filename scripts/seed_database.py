"""Seed the database from the original dataset.

Reproducible entrypoint. Run from the project root:

    ..\\.venv\\Scripts\\python.exe scripts\\seed_database.py

or from ``backend/``:

    ..\\.venv\\Scripts\\python.exe -m app.db.seed
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.db.seed import main  # noqa: E402

if __name__ == "__main__":
    main()

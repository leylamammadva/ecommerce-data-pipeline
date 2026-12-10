import json
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.config import Paths  # noqa: E402
from pipeline.generate import generate  # noqa: E402
from pipeline.runner import execute  # noqa: E402


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Generate a small dataset and run the full pipeline once for the whole test session."""
    root = tmp_path_factory.mktemp("pipeline")
    manifest = generate(root / "raw", orders=2000, seed=42)
    paths = Paths(raw=root / "raw", warehouse=root / "warehouse", reports=root / "reports")
    report = execute(paths)
    return {"paths": paths, "manifest": manifest, "report": report}


@pytest.fixture()
def con():
    connection = duckdb.connect()
    yield connection
    connection.close()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

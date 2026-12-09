from pathlib import Path

from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine
from sqlalchemy.pool import QueuePool

DEFAULT_DATABASE = Path(__file__).resolve().parents[2] / "data" / "disclosures.sqlite"


def create_database_engine(path: Path) -> Engine:
    from statecraft_api.disclosures.adapters.repository import initialize_schema

    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite+pysqlite", database=str(path)),
        connect_args={"check_same_thread": False, "timeout": 30},
        poolclass=QueuePool,
        pool_size=5,
        max_overflow=0,
    )
    try:
        initialize_schema(engine)
    except BaseException:
        engine.dispose()
        raise
    return engine


def get_database_engine(request: Request) -> Engine:
    engine = request.app.state.database_engine
    if not isinstance(engine, Engine):
        raise RuntimeError("Database engine is not initialized")
    return engine

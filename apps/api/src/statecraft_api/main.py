from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from statecraft_api.database import DEFAULT_DATABASE, create_database_engine
from statecraft_api.disclosures import router as disclosures_router
from statecraft_api.disclosures.router import trades_router
from statecraft_api.members import router as members_router
from statecraft_api.system import router as system_router


def create_app(database_path: Path = DEFAULT_DATABASE) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
        engine = create_database_engine(database_path)
        application.state.database_engine = engine
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="Statecraft API", version="0.1.0", lifespan=lifespan)
    application.include_router(system_router)
    application.include_router(disclosures_router)
    application.include_router(trades_router)
    application.include_router(members_router)
    return application


app = create_app()

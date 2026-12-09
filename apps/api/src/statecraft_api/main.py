from fastapi import FastAPI

from statecraft_api.disclosures import router as disclosures_router
from statecraft_api.system import router as system_router

app = FastAPI(title="Statecraft API", version="0.1.0")
app.include_router(system_router)
app.include_router(disclosures_router)

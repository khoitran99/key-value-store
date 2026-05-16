from contextlib import asynccontextmanager
from fastapi import FastAPI
from config import Config
from api import admin, client, internal


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.config = Config.from_env()
    yield


def create_app() -> FastAPI:
    _app = FastAPI(title="KV Store Node", lifespan=lifespan)
    _app.include_router(client.router, prefix="/key", tags=["client"])
    _app.include_router(admin.router, prefix="/admin", tags=["admin"])
    _app.include_router(internal.router, prefix="/internal", tags=["internal"])
    return _app


app = create_app()

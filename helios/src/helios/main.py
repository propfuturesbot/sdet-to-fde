"""The Helios app: one FastAPI process serving the API, the console and the help centre."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from helios import __version__
from helios.db import Base, make_engine, session_factory
from helios.faults import Faults
from helios.settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(title="Helios Support", version=__version__, lifespan=lifespan)
    settings.data_dir.mkdir(parents=True, exist_ok=True)  # a fresh checkout has no data folder yet
    engine = make_engine(settings.helpdesk_db_url)
    Base.metadata.create_all(engine)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessions = session_factory(engine)
    app.state.faults = Faults()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/_admin/faults")
    def list_faults() -> dict[str, object]:
        return {"faults": app.state.faults.as_dict(), "active": app.state.faults.active()}

    @app.post("/_admin/faults")
    def set_faults(values: dict[str, object]) -> JSONResponse:
        try:
            app.state.faults.update(values)
        except KeyError as exc:
            return JSONResponse(
                {"error": {"code": "unknown_fault", "message": f"Unknown fault: {exc.args[0]}"}},
                status_code=422,
            )
        return JSONResponse({"active": app.state.faults.active()})

    @app.delete("/_admin/faults")
    def reset_faults() -> dict[str, object]:
        app.state.faults.reset()
        return {"active": {}}

    _include_optional_routers(app)
    return app


def _include_optional_routers(app: FastAPI) -> None:
    """Each area registers itself here once it exists (api, web console, help centre)."""
    import importlib

    for module_name in ("helios.api.routes", "helios.web.routes", "helios.help_centre.routes"):
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            if exc.name == module_name:
                continue
            raise
        module.register(app)


app = create_app()

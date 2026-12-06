"""HTTP API and static file server for the presentation page."""

from __future__ import annotations

import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from .actions import (TERMINAL_COMMANDS, ActionBusy, ActionError, ActionRunner, open_terminal,
                      terminal_command)
from .genie import genie_results
from .grants import access_model
from .timeline import TimelineError, timeline

SYSTEMS = ("legacy", "platform")


class RevalidatedFiles(StaticFiles):
    """Static files the browser must revalidate, so an edited page shows on reload.

    Without Cache-Control, browsers guess a freshness period from Last-Modified
    and keep running an old module script next to a new index.html.
    """

    def file_response(self, *args: Any, **kwargs: Any):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(*, evidence_dir: Path, static_dir: Path, runner: ActionRunner, read_only: bool,
               target: str,
               terminal: Callable[[list[str]], None] = open_terminal) -> FastAPI:
    app = FastAPI(title="Kestrel presentation", docs_url=None, redoc_url=None)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"read_only": read_only, "target": target}

    @app.get("/api/timeline/{system}")
    def get_timeline(system: str) -> dict[str, Any]:
        if system not in SYSTEMS:
            raise HTTPException(404, f"No timeline for {system!r}")
        try:
            return timeline(evidence_dir, system)
        except TimelineError as error:
            raise HTTPException(500, str(error)) from error

    @app.get("/api/genie")
    def get_genie() -> dict[str, Any]:
        return genie_results(evidence_dir)

    @app.get("/api/grants")
    def get_grants() -> dict[str, Any]:
        return access_model()

    @app.post("/api/actions/{name}", status_code=202)
    def start_action(name: str, params: dict[str, Any] = Body(default={})) -> dict[str, str]:
        if read_only:
            raise HTTPException(403, "This copy of the page is read-only")
        try:
            return {"id": runner.start(name, params)}
        except ActionError as error:
            raise HTTPException(422, str(error)) from error
        except ActionBusy as error:
            raise HTTPException(409, str(error)) from error

    @app.get("/api/actions/{run_id}")
    def action_status(run_id: str) -> dict[str, Any]:
        try:
            return runner.status(run_id)
        except KeyError as error:
            raise HTTPException(404, f"No run {run_id!r}") from error

    @app.post("/api/terminal/{name}", status_code=202)
    def open_in_terminal(name: str) -> dict[str, str]:
        if read_only:
            raise HTTPException(403, "This copy of the page is read-only")
        try:
            command = terminal_command(name)
        except ActionError as error:
            raise HTTPException(422, str(error)) from error
        try:
            terminal(command)
        except (OSError, subprocess.SubprocessError) as error:
            raise HTTPException(500, f"Could not open Ghostty: {error}") from error
        return {"command": shlex.join(TERMINAL_COMMANDS[name])}

    app.mount("/", RevalidatedFiles(directory=static_dir, html=True), name="static")
    return app

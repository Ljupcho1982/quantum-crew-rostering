"""FastAPI entry point for the quantum rostering microservice."""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from .models import RosterRequest, RosterResponse
from .solver import solve_roster

load_dotenv()
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

app = FastAPI(title="Quantum Crew Rostering Service", version="0.1.0")


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "ibm_token_present": bool(os.environ.get("IBM_QUANTUM_TOKEN", "").strip()),
        "default_mode": os.environ.get("QUANTUM_MODE", "simulator"),
    }


@app.post("/roster/solve", response_model=RosterResponse)
def solve(req: RosterRequest) -> RosterResponse:
    if not req.flights:
        raise HTTPException(status_code=400, detail="No flights provided")
    if not req.crew:
        raise HTTPException(status_code=400, detail="No crew provided")

    try:
        return solve_roster(req)
    except Exception as exc:  # noqa: BLE001
        logging.exception("solve failed")
        return RosterResponse(status="failed", error=str(exc))

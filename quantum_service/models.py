"""Pydantic schemas exchanged with the Blazor service."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class FlightIn(BaseModel):
    flight_id: int
    flight_number: str
    origin: str
    destination: str
    departure_utc: datetime
    arrival_utc: datetime
    aircraft_type: str = ""
    required_crew: int = 1
    base_cost: float = 0.0


class CrewIn(BaseModel):
    crew_member_id: int
    employee_code: str
    full_name: str
    role: str
    home_base: str = ""
    hourly_rate: float = 50.0
    overtime_multiplier: float = 1.5
    max_duty_hours_per_week: int = 40


class RosterRequest(BaseModel):
    flights: list[FlightIn]
    crew: list[CrewIn]
    period_start_utc: datetime
    period_end_utc: datetime
    mode: Literal["simulator", "ibm"] = "simulator"
    backend: Optional[str] = None
    qaoa_reps: int = Field(default=2, ge=1, le=6)
    cluster_size: int = Field(default=12, ge=4, le=20)
    deadhead_penalty: float = 200.0
    overtime_threshold_hours: float = 40.0


class AssignmentOut(BaseModel):
    flight_id: int
    crew_member_id: int
    assignment_cost: float
    is_overtime: bool
    is_deadhead: bool
    source: Literal["classical", "quantum"]


class QuantumClusterReport(BaseModel):
    cluster_index: int
    flights: list[int]
    candidate_crew: list[int]
    qubits_used: int
    qaoa_reps: int
    classical_cost: float
    quantum_cost: float
    improvement: float
    backend: str


class RosterResponse(BaseModel):
    status: Literal["completed", "failed"]
    error: Optional[str] = None
    total_cost: float = 0.0
    classical_baseline_cost: float = 0.0
    assignments: list[AssignmentOut] = []
    quantum_clusters: list[QuantumClusterReport] = []
    backend: str = "simulator"

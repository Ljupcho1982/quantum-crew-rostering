"""Cost model for crew-flight assignments.

We model three components per assignment:
  base_pay     = hourly_rate * flight_hours
  overtime     = (hourly_rate * overtime_mult - hourly_rate) * overtime_hours
  deadheading  = penalty if flight origin != crew home_base for first flight of duty

The deadhead component is what makes this hard: it depends on the *sequence*
of flights assigned to a crew member, not just the individual pairing. That's
the part QAOA actually helps with on conflict clusters.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import CrewIn, FlightIn


@dataclass
class CostContext:
    deadhead_penalty: float
    overtime_threshold_hours: float


def flight_hours(flight: FlightIn) -> float:
    return max(0.0, (flight.arrival_utc - flight.departure_utc).total_seconds() / 3600.0)


def pair_cost(flight: FlightIn, crew: CrewIn, prior_hours: float, ctx: CostContext) -> tuple[float, bool, bool]:
    """Cost of assigning this crew member to this flight, given hours they've
    already accumulated this week. Returns (cost, is_overtime, is_deadhead)."""
    hours = flight_hours(flight)
    new_total = prior_hours + hours

    overtime_hours = max(0.0, new_total - ctx.overtime_threshold_hours)
    overtime_hours = min(overtime_hours, hours)
    regular_hours = hours - overtime_hours

    base = crew.hourly_rate * regular_hours
    overtime = crew.hourly_rate * crew.overtime_multiplier * overtime_hours

    is_deadhead = bool(crew.home_base) and flight.origin != crew.home_base and prior_hours == 0.0
    deadhead = ctx.deadhead_penalty if is_deadhead else 0.0

    return base + overtime + deadhead, overtime_hours > 0, is_deadhead


def can_assign(flight: FlightIn, crew: CrewIn, prior_hours: float, max_hours: float) -> bool:
    return prior_hours + flight_hours(flight) <= max_hours + 1e-6


def flights_overlap(a: FlightIn, b: FlightIn) -> bool:
    """Two flights conflict if they overlap in time (same crew can't fly both)."""
    return a.departure_utc < b.arrival_utc and b.departure_utc < a.arrival_utc

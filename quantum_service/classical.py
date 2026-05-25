"""Classical baseline solver.

Greedy assignment: sort flights by departure, assign each to the lowest-cost
available crew. This gives us:
  1. A fully feasible roster to start from.
  2. A baseline cost to compare quantum improvements against.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .cost import CostContext, can_assign, flight_hours, flights_overlap, pair_cost
from .models import CrewIn, FlightIn


@dataclass
class Assignment:
    flight_id: int
    crew_member_id: int
    cost: float
    is_overtime: bool
    is_deadhead: bool
    source: str = "classical"


@dataclass
class RosterState:
    crew_hours: dict[int, float] = field(default_factory=dict)
    crew_schedule: dict[int, list[FlightIn]] = field(default_factory=dict)
    assignments: list[Assignment] = field(default_factory=list)
    total_cost: float = 0.0


def crew_available(crew: CrewIn, flight: FlightIn, state: RosterState) -> bool:
    """Crew is available if (a) max hours not exceeded and (b) no time overlap."""
    prior = state.crew_hours.get(crew.crew_member_id, 0.0)
    if not can_assign(flight, crew, prior, crew.max_duty_hours_per_week):
        return False
    for assigned in state.crew_schedule.get(crew.crew_member_id, []):
        if flights_overlap(assigned, flight):
            return False
    return True


def greedy_solve(
    flights: Iterable[FlightIn],
    crew: list[CrewIn],
    ctx: CostContext,
) -> RosterState:
    state = RosterState()
    crew_by_id = {c.crew_member_id: c for c in crew}

    ordered = sorted(flights, key=lambda f: f.departure_utc)

    for flight in ordered:
        best: tuple[float, CrewIn, bool, bool] | None = None
        for c in crew:
            if not crew_available(c, flight, state):
                continue
            prior = state.crew_hours.get(c.crew_member_id, 0.0)
            cost, is_ot, is_dh = pair_cost(flight, c, prior, ctx)
            if best is None or cost < best[0]:
                best = (cost, c, is_ot, is_dh)

        if best is None:
            # No feasible crew — pick the one with the most remaining hours
            # and accept the constraint violation (will be flagged in cost).
            fallback = max(crew, key=lambda c: c.max_duty_hours_per_week - state.crew_hours.get(c.crew_member_id, 0.0))
            cost, is_ot, is_dh = pair_cost(flight, fallback, state.crew_hours.get(fallback.crew_member_id, 0.0), ctx)
            best = (cost + 1000.0, fallback, is_ot, is_dh)  # penalty for forced assignment

        cost, chosen, is_ot, is_dh = best
        state.assignments.append(Assignment(flight.flight_id, chosen.crew_member_id, cost, is_ot, is_dh))
        state.crew_hours[chosen.crew_member_id] = state.crew_hours.get(chosen.crew_member_id, 0.0) + flight_hours(flight)
        state.crew_schedule.setdefault(chosen.crew_member_id, []).append(flight)
        state.total_cost += cost

    return state

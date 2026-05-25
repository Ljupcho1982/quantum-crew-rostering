"""Top-level hybrid solver: classical greedy + quantum refinement of clusters."""
from __future__ import annotations

import logging

from .classical import Assignment, RosterState, greedy_solve
from .clustering import build_conflict_graph, candidate_crew_for_cluster, find_clusters
from .cost import CostContext
from .models import (
    AssignmentOut,
    CrewIn,
    FlightIn,
    QuantumClusterReport,
    RosterRequest,
    RosterResponse,
)
from .quantum import solve_cluster_qaoa

log = logging.getLogger(__name__)


def _apply_cluster_result(state: RosterState, cluster_result, flights_by_id: dict[int, FlightIn], crew_by_id: dict[int, CrewIn], ctx: CostContext) -> None:
    """Replace state.assignments for flights in this cluster with the QAOA solution."""
    from .cost import flight_hours, pair_cost

    affected_flights = set(cluster_result.flight_ids)
    # Remove old assignments + their hours/schedule contributions
    kept: list[Assignment] = []
    for a in state.assignments:
        if a.flight_id in affected_flights:
            f = flights_by_id[a.flight_id]
            state.crew_hours[a.crew_member_id] = state.crew_hours.get(a.crew_member_id, 0.0) - flight_hours(f)
            state.crew_schedule[a.crew_member_id] = [x for x in state.crew_schedule.get(a.crew_member_id, []) if x.flight_id != a.flight_id]
            state.total_cost -= a.cost
        else:
            kept.append(a)
    state.assignments = kept

    # Apply new quantum assignments. Some flights may have no assignment in the
    # bitstring (QAOA can fail to satisfy the partition constraint); fall back
    # to greedy for those.
    for fid in cluster_result.flight_ids:
        cid = cluster_result.new_assignments.get(fid)
        flight = flights_by_id[fid]
        if cid is None or cid not in crew_by_id:
            # fallback: pick cheapest available
            best_cost = float("inf")
            best_crew = None
            best_ot = False
            best_dh = False
            for c in crew_by_id.values():
                prior = state.crew_hours.get(c.crew_member_id, 0.0)
                cost, ot, dh = pair_cost(flight, c, prior, ctx)
                if cost < best_cost:
                    best_cost, best_crew, best_ot, best_dh = cost, c, ot, dh
            if best_crew is None:
                continue
            cost, crew, is_ot, is_dh = best_cost, best_crew, best_ot, best_dh
            source = "classical"
        else:
            crew = crew_by_id[cid]
            prior = state.crew_hours.get(cid, 0.0)
            cost, is_ot, is_dh = pair_cost(flight, crew, prior, ctx)
            source = "quantum"

        state.assignments.append(Assignment(fid, crew.crew_member_id, cost, is_ot, is_dh, source=source))
        state.crew_hours[crew.crew_member_id] = state.crew_hours.get(crew.crew_member_id, 0.0) + flight_hours(flight)
        state.crew_schedule.setdefault(crew.crew_member_id, []).append(flight)
        state.total_cost += cost


def solve_roster(req: RosterRequest) -> RosterResponse:
    ctx = CostContext(
        deadhead_penalty=req.deadhead_penalty,
        overtime_threshold_hours=req.overtime_threshold_hours,
    )

    flights_by_id = {f.flight_id: f for f in req.flights}
    crew_by_id = {c.crew_member_id: c for c in req.crew}

    # 1. Classical baseline
    state = greedy_solve(req.flights, req.crew, ctx)
    baseline_cost = state.total_cost
    log.info("Classical baseline cost: %.2f (%d assignments)", baseline_cost, len(state.assignments))

    # 2. Conflict clusters
    graph = build_conflict_graph(req.flights, state.assignments)
    clusters = find_clusters(graph, req.cluster_size)
    log.info("Found %d conflict clusters", len(clusters))

    reports: list[QuantumClusterReport] = []
    last_backend = "simulator" if req.mode == "simulator" else (req.backend or "ibm")

    # 3. Quantum refinement per cluster
    for idx, cluster in enumerate(clusters):
        cluster_flights = [flights_by_id[fid] for fid in cluster]
        cand_ids = candidate_crew_for_cluster(cluster, flights_by_id, req.crew, state.assignments, max_candidates=6)
        cand_crew = [crew_by_id[c] for c in cand_ids]

        n_qubits = len(cluster_flights) * len(cand_crew)
        if n_qubits == 0:
            continue
        # Per-mode qubit caps:
        #  - simulator: MPS bond dimension can blow up RAM past ~24 qubits
        #    for QAOA depth 2+, so we keep it conservative.
        #  - ibm: Heron devices are 156 qubits; circuit-depth post-transpilation
        #    grows fast, so 100 is a reasonable safety ceiling.
        cap = 24 if req.mode == "simulator" else 100
        if n_qubits > cap:
            log.warning(
                "Skipping cluster %d: %d qubits exceeds %s cap of %d",
                idx, n_qubits, req.mode, cap,
            )
            continue

        try:
            qr = solve_cluster_qaoa(
                cluster_index=idx,
                cluster_flights=cluster_flights,
                candidate_crew=cand_crew,
                state=state,
                ctx=ctx,
                reps=req.qaoa_reps,
                mode=req.mode,
                backend_name=req.backend,
            )
        except Exception as exc:  # noqa: BLE001
            log.exception("Quantum solve failed for cluster %d: %s", idx, exc)
            continue

        last_backend = qr.backend
        # Only apply if quantum actually improves
        improvement = qr.classical_cost - qr.quantum_cost
        if improvement > 0:
            _apply_cluster_result(state, qr, flights_by_id, crew_by_id, ctx)

        reports.append(
            QuantumClusterReport(
                cluster_index=qr.cluster_index,
                flights=qr.flight_ids,
                candidate_crew=qr.candidate_crew_ids,
                qubits_used=qr.qubits_used,
                qaoa_reps=qr.qaoa_reps,
                classical_cost=qr.classical_cost,
                quantum_cost=qr.quantum_cost,
                improvement=improvement,
                backend=qr.backend,
            )
        )

    assignments_out = [
        AssignmentOut(
            flight_id=a.flight_id,
            crew_member_id=a.crew_member_id,
            assignment_cost=round(a.cost, 2),
            is_overtime=a.is_overtime,
            is_deadhead=a.is_deadhead,
            source=a.source,
        )
        for a in state.assignments
    ]

    return RosterResponse(
        status="completed",
        total_cost=round(state.total_cost, 2),
        classical_baseline_cost=round(baseline_cost, 2),
        assignments=assignments_out,
        quantum_clusters=reports,
        backend=last_backend,
    )

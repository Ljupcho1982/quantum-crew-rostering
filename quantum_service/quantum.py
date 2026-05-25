"""QAOA solver for flight-crew assignment subproblems.

We encode the cluster as a QUBO:
  variables x_{f,c} in {0,1}  -- 1 iff flight f is flown by crew c
  objective:    sum_{f,c} cost(f,c) * x_{f,c}
  constraint 1: each flight covered exactly once  -- penalty * (sum_c x_{f,c} - 1)^2
  constraint 2: no overlap conflicts              -- penalty * x_{f1,c} * x_{f2,c}   for overlapping f1,f2

Number of qubits = |flights_in_cluster| * |candidate_crew|.
With cluster_size=12 and 6 candidates that's 72 qubits — at the edge of what
today's Heron-family devices handle. Tune cluster_size down for real hardware.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .classical import Assignment, RosterState
from .cost import CostContext, flight_hours, flights_overlap, pair_cost
from .models import CrewIn, FlightIn

log = logging.getLogger(__name__)


@dataclass
class QuantumResult:
    cluster_index: int
    flight_ids: list[int]
    candidate_crew_ids: list[int]
    qubits_used: int
    qaoa_reps: int
    classical_cost: float
    quantum_cost: float
    backend: str
    new_assignments: dict[int, int]  # flight_id -> crew_member_id


def _build_qubo(
    cluster_flights: list[FlightIn],
    candidate_crew: list[CrewIn],
    state: RosterState,
    ctx: CostContext,
    penalty: float,
) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """Build symmetric QUBO matrix Q (n x n) and the (flight_idx, crew_idx) index map."""
    pairs = [(fi, ci) for fi in range(len(cluster_flights)) for ci in range(len(candidate_crew))]
    n = len(pairs)
    Q = np.zeros((n, n))

    # Cost coefficients on diagonal
    for k, (fi, ci) in enumerate(pairs):
        flight = cluster_flights[fi]
        crew = candidate_crew[ci]
        prior = state.crew_hours.get(crew.crew_member_id, 0.0)
        c, _, _ = pair_cost(flight, crew, prior, ctx)
        Q[k, k] += c

    # Each flight assigned exactly once: penalty * (sum_c x_{f,c} - 1)^2
    # Expanded: penalty * (sum x^2 + 2*sum_{c<c'} x*x' - 2*sum x + 1)
    # The +1 is a constant — drop it.
    for fi in range(len(cluster_flights)):
        idxs = [k for k, (f, _) in enumerate(pairs) if f == fi]
        for k in idxs:
            Q[k, k] += penalty * (1 - 2)  # -penalty (the -2*x term plus x^2=x)
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                Q[idxs[a], idxs[b]] += penalty
                Q[idxs[b], idxs[a]] += penalty

    # No overlap: penalty * x_{f1,c} * x_{f2,c} for overlapping f1,f2
    for ci in range(len(candidate_crew)):
        for f1 in range(len(cluster_flights)):
            for f2 in range(f1 + 1, len(cluster_flights)):
                if flights_overlap(cluster_flights[f1], cluster_flights[f2]):
                    k1 = f1 * len(candidate_crew) + ci
                    k2 = f2 * len(candidate_crew) + ci
                    Q[k1, k2] += penalty
                    Q[k2, k1] += penalty

    return Q, pairs


def _qubo_to_ising(Q: np.ndarray):
    """Convert QUBO (x in {0,1}) to Ising (z in {-1,+1}) via x = (1-z)/2.

    Returns (h, J, offset) where energy = sum h_i z_i + sum J_{ij} z_i z_j + offset.
    """
    n = Q.shape[0]
    h = np.zeros(n)
    J = np.zeros((n, n))
    offset = 0.0

    for i in range(n):
        offset += Q[i, i] / 2
        h[i] -= Q[i, i] / 2
        for j in range(i + 1, n):
            q = (Q[i, j] + Q[j, i]) / 2
            offset += q / 2
            h[i] -= q / 2
            h[j] -= q / 2
            J[i, j] += q / 2
    return h, J, offset


def _evaluate_bitstring(bits: list[int], Q: np.ndarray) -> float:
    x = np.array(bits, dtype=float)
    return float(x @ Q @ x)


def _decode(bits: list[int], pairs: list[tuple[int, int]], cluster_flights: list[FlightIn], candidate_crew: list[CrewIn]) -> dict[int, int]:
    """Map a bitstring to flight_id -> crew_member_id. If multiple bits set per
    flight, take the lowest-index; if none, return empty for that flight."""
    chosen: dict[int, int] = {}
    for k, (fi, ci) in enumerate(pairs):
        if bits[k] == 1 and cluster_flights[fi].flight_id not in chosen:
            chosen[cluster_flights[fi].flight_id] = candidate_crew[ci].crew_member_id
    return chosen


def _build_qaoa_circuit(h: np.ndarray, J: np.ndarray, gammas: list[float], betas: list[float]):
    from qiskit import QuantumCircuit

    n = len(h)
    qc = QuantumCircuit(n)
    # Initial state: |+>^n
    for q in range(n):
        qc.h(q)

    for layer in range(len(gammas)):
        # Cost unitary: e^{-i gamma H_C}
        for i in range(n):
            if h[i] != 0:
                qc.rz(2 * gammas[layer] * h[i], i)
        for i in range(n):
            for j in range(i + 1, n):
                if J[i, j] != 0:
                    qc.cx(i, j)
                    qc.rz(2 * gammas[layer] * J[i, j], j)
                    qc.cx(i, j)

        # Mixer unitary: e^{-i beta sum X}
        for q in range(n):
            qc.rx(2 * betas[layer], q)

    qc.measure_all()
    return qc


def _run_simulator(circuit, shots: int = 2048) -> dict[str, int]:
    """MPS method scales to ~100 qubits for shallow QAOA — statevector OOMs past ~28."""
    from qiskit_aer import AerSimulator

    n = circuit.num_qubits
    method = "matrix_product_state" if n > 24 else "statevector"
    sim = AerSimulator(method=method)
    job = sim.run(circuit, shots=shots)
    return job.result().get_counts()


def _run_ibm(circuit, backend_name: Optional[str], token: str, shots: int = 2048) -> dict[str, int]:
    from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2 as Sampler
    from qiskit.transpiler.preset_passmanagers import generate_preset_pass_manager

    service = QiskitRuntimeService(channel="ibm_quantum_platform", token=token)
    if backend_name:
        backend = service.backend(backend_name)
    else:
        backend = service.least_busy(operational=True, simulator=False, min_num_qubits=circuit.num_qubits)
    log.info("Using IBM backend: %s (%d qubits)", backend.name, backend.num_qubits)

    pm = generate_preset_pass_manager(optimization_level=2, backend=backend)
    isa_circuit = pm.run(circuit)

    sampler = Sampler(mode=backend)
    job = sampler.run([isa_circuit], shots=shots)
    result = job.result()[0]
    counts = result.data.meas.get_counts()
    return counts, backend.name


def solve_cluster_qaoa(
    cluster_index: int,
    cluster_flights: list[FlightIn],
    candidate_crew: list[CrewIn],
    state: RosterState,
    ctx: CostContext,
    reps: int,
    mode: str,
    backend_name: Optional[str],
) -> QuantumResult:
    """Run QAOA on this cluster. Returns the best bitstring decoded to assignments."""
    n_qubits = len(cluster_flights) * len(candidate_crew)
    if n_qubits == 0:
        raise ValueError("Empty cluster")

    # Penalty must dominate cost terms
    max_cost = 1.0
    for f in cluster_flights:
        for c in candidate_crew:
            prior = state.crew_hours.get(c.crew_member_id, 0.0)
            cost, _, _ = pair_cost(f, c, prior, ctx)
            max_cost = max(max_cost, cost)
    penalty = 2.0 * max_cost

    Q, pairs = _build_qubo(cluster_flights, candidate_crew, state, ctx, penalty)
    h, J, _ = _qubo_to_ising(Q)

    # Fixed-angle QAOA — for production you'd run a classical optimizer over
    # (gammas, betas). Fixed angles let us submit a single circuit per cluster,
    # which is what makes IBM Runtime credits go further.
    gammas = [0.4] * reps
    betas = [0.3] * reps
    circuit = _build_qaoa_circuit(h, J, gammas, betas)

    used_backend = "simulator"
    if mode == "ibm":
        token = os.environ.get("IBM_QUANTUM_TOKEN", "").strip()
        if not token:
            raise RuntimeError("IBM_QUANTUM_TOKEN env var not set but mode=ibm")
        counts, used_backend = _run_ibm(circuit, backend_name, token)
    else:
        counts = _run_simulator(circuit)
        used_backend = "aer_simulator"

    # Score every sampled bitstring against the QUBO and pick the lowest.
    best_bits: list[int] | None = None
    best_energy = float("inf")
    for bitstring, _count in counts.items():
        # Qiskit returns little-endian; reverse and trim spaces
        clean = bitstring.replace(" ", "")[::-1]
        bits = [int(b) for b in clean[: Q.shape[0]]]
        e = _evaluate_bitstring(bits, Q)
        if e < best_energy:
            best_energy = e
            best_bits = bits

    if best_bits is None:
        raise RuntimeError("No samples returned from backend")

    new_assignments = _decode(best_bits, pairs, cluster_flights, candidate_crew)

    # True cost of this assignment (no penalty terms)
    quantum_cost = 0.0
    for fid, cid in new_assignments.items():
        flight = next(f for f in cluster_flights if f.flight_id == fid)
        crew = next(c for c in candidate_crew if c.crew_member_id == cid)
        prior = state.crew_hours.get(cid, 0.0)
        c, _, _ = pair_cost(flight, crew, prior, ctx)
        quantum_cost += c

    # Classical cost was the sum of greedy assignments for these flights
    classical_cost = sum(a.cost for a in state.assignments if a.flight_id in {f.flight_id for f in cluster_flights})

    return QuantumResult(
        cluster_index=cluster_index,
        flight_ids=[f.flight_id for f in cluster_flights],
        candidate_crew_ids=[c.crew_member_id for c in candidate_crew],
        qubits_used=n_qubits,
        qaoa_reps=reps,
        classical_cost=classical_cost,
        quantum_cost=quantum_cost,
        backend=used_backend,
        new_assignments=new_assignments,
    )

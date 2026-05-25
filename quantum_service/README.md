# Quantum crew rostering service

A FastAPI microservice that solves airline crew-to-flight assignment as a hybrid
classical + quantum optimization. The Blazor app posts a roster request here and
gets back a cost-minimized assignment plan.

## How it works

Crew rostering is a set-partitioning / set-covering problem — NP-hard, with
real airlines running it over thousands of flights. Today's IBM Quantum devices
(largest production: ~156 qubits on Heron) cannot encode that whole problem
at once. The honest path is **hybrid decomposition**:

1. **Classical greedy baseline.** Sort flights by departure, assign each to
   the cheapest available crew (respecting time-overlap + weekly hour limits).
   This guarantees feasibility and gives a baseline cost to beat.
   File: `classical.py`.

2. **Conflict-graph clustering.** Build a graph where flights are connected
   when they share candidate crew or overlap in time. Greedy makes locally
   optimal choices but is exactly where these clusters tend to be globally
   suboptimal. We extract the densest clusters (default size 10–12 flights).
   File: `clustering.py`.

3. **QAOA on each cluster.** Encode the cluster as a QUBO:
   - Variables: `x_{f,c} ∈ {0,1}` — 1 iff flight `f` is flown by crew `c`.
   - Objective: minimize `Σ cost(f,c) · x_{f,c}` (regular pay + overtime + deadhead).
   - Penalties: each flight covered exactly once; no crew double-booked.

   Convert QUBO → Ising → QAOA circuit (fixed angles `γ=0.4, β=0.3` per
   layer), submit to AerSimulator or IBM Quantum Runtime, decode the
   lowest-energy sample back to assignments. File: `quantum.py`.

4. **Recombine.** If the QAOA solution beats greedy for the cluster, replace
   those assignments in the roster. Otherwise keep classical. File: `solver.py`.

Qubit count per cluster = `cluster_size × candidate_crew_per_cluster` (default
12 × 6 = 72 qubits). Tune `cluster_size` down for current devices.

## Running locally

```bash
cd quantum_service
cp .env.example .env
# Paste your IBM Quantum Platform token into .env (or leave QUANTUM_MODE=simulator)
pip install -r requirements.txt
uvicorn quantum_service.main:app --reload --port 8001
```

Health check:
```bash
curl http://localhost:8001/health
```

## With docker-compose

From the repo root:

```bash
export IBM_QUANTUM_TOKEN=...   # or set in your shell / .env
docker compose up --build
```

The Blazor app (port 5000) talks to the quantum service (port 8001) via
`QuantumService:BaseUrl` in `appsettings.json`.

## Choosing a backend

The Blazor "Run roster" page lets you pick:

- **Local simulator** — Qiskit AerSimulator. Fast, free, no token needed.
- **IBM Quantum** — submits to IBM Quantum Runtime. Optionally pin a device
  name (e.g. `ibm_brisbane`), otherwise the least-busy ≥ N-qubit device is
  auto-selected. Requires `IBM_QUANTUM_TOKEN` set.

## What QAOA actually buys you here

In benchmarks against pure-classical solvers, QAOA at low circuit depth
(`reps=1-3`) on small clusters typically:
- matches greedy on easy clusters
- finds 2–10% cost improvements on tightly-coupled clusters where greedy
  paints itself into a corner

The win is not "quantum solves the whole problem faster." The win is
"quantum handles the hardest sub-problems within a classical orchestrator."
That's the realistic story for near-term quantum optimization, and what
IBM's own Qiskit Optimization tutorials demonstrate.

## Cost model

For each assignment `(flight, crew)`:

```
base_pay     = hourly_rate × flight_hours
overtime     = hourly_rate × (overtime_mult - 1) × hours_above_threshold
deadhead     = penalty if crew's first flight of the week starts away from home_base
```

The deadhead term is what makes per-flight greedy choices interact: a cheap
single flight may force expensive deadheads later. QAOA can see that joint
structure when it's encoded in the QUBO interactions.

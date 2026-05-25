# Quantum Crew Rostering

Hybrid classical + quantum optimization for airline crew-to-flight assignment.
A .NET 10 Blazor Server app talks to a Python (Qiskit) microservice that runs
QAOA on either a local simulator or real **IBM Quantum** hardware.

## Why hybrid?

Crew rostering is set-partitioning — NP-hard, with airlines running it across
thousands of flights. Today's IBM QPUs (~156 qubits on Heron-class devices)
cannot encode that whole problem at once. The realistic pattern:

1. **Classical greedy** builds a feasible baseline roster.
2. **Conflict-graph clustering** finds small subsets of flights where greedy
   tends to be globally suboptimal (typically 4–12 flights × a few candidate crew).
3. **QAOA** encodes each cluster as a QUBO and looks for a lower-cost assignment.
4. Improvements are merged back into the roster.

Result: classical does the bulk, quantum tackles only the hardest sub-problems —
the only place near-term quantum can actually help.

## Architecture

```
Blazor Server (.NET 10)  ──HTTP──>  FastAPI quantum_service (Python)
        │                                   │
        │── EF Core / SQLite (dev)          │── Qiskit
        │── ASP.NET Identity                │── Aer simulator
        └── Bootstrap UI                    └── IBM Quantum Runtime
```

## Project layout

| Path | What |
| --- | --- |
| `Components/Pages/Rostering/` | Blazor pages: Flights, Crew, Run Roster, Roster Detail |
| `Models/Domain/` | `Flight`, `CrewMember`, `RosterRun`, `RosterAssignment` |
| `Services/Rostering/` | C# service layer + typed HttpClient to the Python solver |
| `quantum_service/` | Python FastAPI + Qiskit hybrid solver |
| `quantum_service/classical.py` | Greedy baseline solver |
| `quantum_service/clustering.py` | Conflict-graph clustering |
| `quantum_service/quantum.py` | QUBO → Ising → QAOA → AerSimulator / IBM Runtime |
| `quantum_service/solver.py` | Orchestrator |

## Running locally

### 1. Python quantum service

```bash
cd quantum_service
cp .env.example .env
# Optional: paste your IBM Quantum token into .env (only needed for real hardware)
pip install -r requirements.txt
uvicorn quantum_service.main:app --port 8001
```

### 2. Blazor app

```bash
dotnet run
```

The dev config uses SQLite (`app.db`, auto-created), so no database install is
required. Browse to <http://localhost:5278>, sign up (email confirmation is
auto-skipped in `Development`), then click **Run roster** in the top nav.

Try the workflow:

1. **Flights** → **Seed demo data** (210 flights across 7 days)
2. **Crew** → **Seed demo data** (80 crew members)
3. **Run roster** → **Run roster** button (defaults to local simulator)
4. Inspect the roster detail page — total cost, per-cluster quantum vs
   classical comparison, full assignment list.

### Running on real IBM Quantum hardware

1. Get a token at <https://quantum.ibm.com> (Account page).
2. Set `IBM_QUANTUM_TOKEN=...` in `quantum_service/.env`.
3. In the "Run roster" page, change **Backend mode** from "Local simulator"
   to "IBM Quantum". Optionally pin a backend like `ibm_brisbane`.

On the free Open plan you get ~10 minutes of QPU execution per month. The
service defaults to `simulator` mode, so accidental QPU usage requires an
explicit dropdown switch in the UI.

## Cost model

For each `(flight, crew)` assignment:

```
base_pay  = hourly_rate × flight_hours
overtime  = hourly_rate × (overtime_mult − 1) × hours_above_threshold
deadhead  = penalty if the crew's first flight of the week starts away from home_base
```

The deadhead term is what makes per-flight greedy choices interact — a cheap
single flight may force expensive deadheads later. QAOA can see that joint
structure when it's encoded in the QUBO interactions.

## Honest caveats

- The default QAOA uses **fixed angles** (`γ=0.4, β=0.3`) at depth 2 — that's
  a placeholder, not a tuned QAOA. Real production runs would wrap it in a
  classical COBYLA/SPSA optimizer over `(γ, β)`. With fixed angles, QAOA often
  *loses* to a well-tuned greedy on small clusters; the orchestrator correctly
  keeps the classical solution when that happens.
- Simulator is capped at 24 qubits per cluster (statevector OOM beyond that).
  IBM mode allows up to 100 qubits per cluster.
- Identity uses **SendGrid** for confirmation emails; in `Development` this is
  bypassed so you can sign up without a key.

## License

MIT (or whatever you prefer — add a LICENSE file before sharing widely).

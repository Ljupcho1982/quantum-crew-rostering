"""Generate a realistic roster request and POST it to the running service."""
import json
import random
from datetime import datetime, timedelta

import requests

random.seed(42)

bases = ["JFK", "LAX", "ORD", "DFW", "ATL", "SEA"]
aircraft = ["B737", "A320", "B777", "A350"]
roles = ["Captain", "FirstOfficer", "FlightAttendant", "FlightAttendant", "FlightAttendant"]
firsts = ["Alex", "Sam", "Jordan", "Casey", "Riley", "Morgan", "Taylor", "Jamie", "Drew", "Avery"]
lasts = ["Smith", "Johnson", "Lee", "Garcia", "Patel", "Kim", "Brown", "Davis", "Lopez", "Chen"]

# 50 flights over 7 days
base_time = datetime(2026, 6, 1, 6, 0)
flights = []
for i in range(50):
    o = random.choice(bases)
    d = random.choice([b for b in bases if b != o])
    dep = base_time + timedelta(days=i // 8, hours=random.randint(0, 16), minutes=random.randint(0, 59))
    duration = timedelta(minutes=90 + random.randint(0, 360))
    flights.append({
        "flight_id": i + 1,
        "flight_number": f"QA{100+i}",
        "origin": o, "destination": d,
        "departure_utc": dep.isoformat(),
        "arrival_utc": (dep + duration).isoformat(),
        "aircraft_type": random.choice(aircraft),
        "required_crew": 1,
        "base_cost": 500 + random.randint(0, 1500),
    })

# 25 crew
crew = []
for i in range(25):
    r = random.choice(roles)
    crew.append({
        "crew_member_id": i + 1,
        "employee_code": f"E{1000+i}",
        "full_name": f"{random.choice(firsts)} {random.choice(lasts)}",
        "role": r,
        "home_base": random.choice(bases),
        "hourly_rate": 180 if r == "Captain" else 120 if r == "FirstOfficer" else 55,
        "overtime_multiplier": 1.5,
        "max_duty_hours_per_week": 40,
    })

req = {
    "flights": flights,
    "crew": crew,
    "period_start_utc": base_time.isoformat(),
    "period_end_utc": (base_time + timedelta(days=7)).isoformat(),
    "mode": "simulator",
    "backend": None,
    "qaoa_reps": 2,
    "cluster_size": 4,   # 4 flights x 6 candidates = 24 qubits, fits under cap
    "deadhead_penalty": 200.0,
    "overtime_threshold_hours": 40.0,
}

print(f"POSTing roster: {len(flights)} flights, {len(crew)} crew...")
r = requests.post("http://127.0.0.1:8001/roster/solve", json=req, timeout=600)
r.raise_for_status()
resp = r.json()

print(f"\n=== Result ===")
print(f"Status:               {resp['status']}")
print(f"Backend:              {resp['backend']}")
print(f"Classical baseline:   ${resp['classical_baseline_cost']:,.2f}")
print(f"Hybrid total cost:    ${resp['total_cost']:,.2f}")
delta = resp['classical_baseline_cost'] - resp['total_cost']
pct = (delta / resp['classical_baseline_cost'] * 100) if resp['classical_baseline_cost'] else 0
print(f"Improvement:          ${delta:+,.2f} ({pct:+.2f}%)")
print(f"Assignments:          {len(resp['assignments'])}")
qcount = sum(1 for a in resp['assignments'] if a['source'] == 'quantum')
print(f"  from quantum:       {qcount}")
print(f"  from classical:     {len(resp['assignments']) - qcount}")
print(f"\nQuantum clusters processed: {len(resp['quantum_clusters'])}")
for c in resp['quantum_clusters']:
    print(f"  cluster {c['cluster_index']}: {c['qubits_used']} qubits | classical=${c['classical_cost']:,.2f} | quantum=${c['quantum_cost']:,.2f} | improvement=${c['improvement']:+,.2f}")

print(f"\nFirst 10 assignments:")
for a in resp['assignments'][:10]:
    flags = []
    if a['is_overtime']: flags.append("OT")
    if a['is_deadhead']: flags.append("DH")
    flag_str = f" [{','.join(flags)}]" if flags else ""
    print(f"  flight {a['flight_id']:3d} -> crew {a['crew_member_id']:3d}  ${a['assignment_cost']:7.2f}  ({a['source']}){flag_str}")

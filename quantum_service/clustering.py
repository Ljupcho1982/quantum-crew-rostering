"""Identify high-conflict flight clusters worth handing to the quantum solver.

Build a conflict graph: nodes = flights, edges = flights that share candidate
crew and overlap in time / route. Greedy gives a good per-flight choice but
struggles when several flights compete for the same scarce crew — that's
exactly where QAOA earns its keep.

We pick the densest connected subgraph (up to cluster_size flights) and
re-optimize that subset on the quantum backend.
"""
from __future__ import annotations

import networkx as nx

from .classical import Assignment
from .cost import flights_overlap
from .models import CrewIn, FlightIn


def build_conflict_graph(flights: list[FlightIn], assignments: list[Assignment]) -> nx.Graph:
    by_id = {f.flight_id: f for f in flights}
    crew_by_flight = {a.flight_id: a.crew_member_id for a in assignments}

    g = nx.Graph()
    for f in flights:
        g.add_node(f.flight_id, flight=f)

    for i, fa in enumerate(flights):
        for fb in flights[i + 1 :]:
            if crew_by_flight.get(fa.flight_id) == crew_by_flight.get(fb.flight_id) and crew_by_flight.get(fa.flight_id) is not None:
                # same crew assigned -> high contention
                g.add_edge(fa.flight_id, fb.flight_id, weight=2.0)
            elif flights_overlap(fa, fb):
                g.add_edge(fa.flight_id, fb.flight_id, weight=1.0)
    return g


def find_clusters(graph: nx.Graph, cluster_size: int, max_clusters: int = 5) -> list[list[int]]:
    """Return up to `max_clusters` flight-id lists, each at most `cluster_size`.

    Strategy: take the highest-weighted-degree node and BFS out until we hit
    cluster_size. Remove those nodes and repeat.
    """
    g = graph.copy()
    clusters: list[list[int]] = []

    while g.number_of_edges() > 0 and len(clusters) < max_clusters:
        # weighted degree
        deg = {n: sum(d["weight"] for _, _, d in g.edges(n, data=True)) for n in g.nodes}
        if not deg or max(deg.values()) == 0:
            break
        seed = max(deg, key=deg.get)

        # BFS to gather neighbors
        bag = [seed]
        seen = {seed}
        frontier = [seed]
        while frontier and len(bag) < cluster_size:
            next_frontier = []
            for node in frontier:
                for nb in g.neighbors(node):
                    if nb not in seen:
                        seen.add(nb)
                        bag.append(nb)
                        next_frontier.append(nb)
                        if len(bag) >= cluster_size:
                            break
                if len(bag) >= cluster_size:
                    break
            frontier = next_frontier

        if len(bag) >= 2:
            clusters.append(bag)
        g.remove_nodes_from(bag)

    return clusters


def candidate_crew_for_cluster(
    cluster: list[int],
    flights_by_id: dict[int, FlightIn],
    crew: list[CrewIn],
    assignments: list[Assignment],
    max_candidates: int = 6,
) -> list[int]:
    """Crew currently assigned to these flights + a few nearby alternatives."""
    current = {a.crew_member_id for a in assignments if a.flight_id in cluster}
    pool = list(current)

    # Add crew whose home base matches any flight in the cluster
    bases_needed = {flights_by_id[fid].origin for fid in cluster}
    for c in crew:
        if c.crew_member_id in current:
            continue
        if c.home_base in bases_needed:
            pool.append(c.crew_member_id)
        if len(pool) >= max_candidates:
            break

    if len(pool) < max_candidates:
        for c in crew:
            if c.crew_member_id not in pool:
                pool.append(c.crew_member_id)
            if len(pool) >= max_candidates:
                break

    return pool[:max_candidates]

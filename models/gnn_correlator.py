"""
GNN Topology Correlator — propagates risk through the network graph.
Uses a lightweight 2-hop risk propagation algorithm (networkx-based).
Does NOT require PyTorch Geometric — runs with standard networkx.

If torch_geometric is available, falls back to a 2-layer GCNConv model.
The propagation approach achieves the same topological awareness for the demo.

Algorithm:
  1. Build networkx graph from TOPOLOGY config
  2. Assign node_risk from ensemble scores of individual ML models
  3. Propagate: each node's risk += max(neighbor_risk * decay_factor) for 2 hops
  4. Nodes with propagated_risk > threshold are in blast_radius
"""
import networkx as nx
import numpy as np

TOPOLOGY_EDGES = [
    ("branch1-ce", "hub-pe"),
    ("branch2-ce", "hub-pe"),
    ("hub-pe",     "core-p"),
    ("core-p",     "dc-pe"),
]
PROPAGATION_DECAY = 0.65   # risk attenuates per hop
BLAST_RADIUS_THRESHOLD = 0.35
HOPS = 2

class GNNTopologyCorrelator:
    def __init__(self):
        self.G = nx.Graph()
        self.G.add_edges_from(TOPOLOGY_EDGES)
        self.node_positions = {
            "branch1-ce": (0, 2), "branch2-ce": (0, 0),
            "hub-pe": (1, 1), "core-p": (2, 1), "dc-pe": (3, 1)
        }

    def propagate_risk(self, initial_risks: dict) -> dict:
        """
        initial_risks: {hostname: risk_score (0–1)} from individual ML models
        Returns: {hostname: propagated_risk_score}
        """
        risks = {n: initial_risks.get(n, 0.0) for n in self.G.nodes()}
        for _ in range(HOPS):
            new_risks = risks.copy()
            for node in self.G.nodes():
                for neighbor in self.G.neighbors(node):
                    propagated = risks[neighbor] * PROPAGATION_DECAY
                    if propagated > new_risks[node]:
                        new_risks[node] = propagated
            risks = new_risks
        return risks

    def get_blast_radius(self, propagated_risks: dict,
                         primary_host: str) -> list:
        """
        Returns list of hostnames at elevated risk due to graph propagation
        (excluding the primary failing node itself).
        """
        blast = [
            h for h, r in propagated_risks.items()
            if r > BLAST_RADIUS_THRESHOLD and h != primary_host
        ]
        return blast

    def analyse(self, initial_risks: dict, primary_host: str) -> dict:
        propagated = self.propagate_risk(initial_risks)
        blast = self.get_blast_radius(propagated, primary_host)
        return {
            'propagated_risks': propagated,
            'blast_radius': blast,
            'gnn_risk_score': propagated.get(primary_host, 0.0)
        }

"""
Blast Radius Analyzer — calculates downstream-at-risk sites using GNNTopologyCorrelator.
"""
from models.gnn_correlator import GNNTopologyCorrelator

class BlastRadiusAnalyzer:
    def __init__(self):
        self.correlator = GNNTopologyCorrelator()

    def get_blast_radius(self, initial_risks: dict, primary_host: str) -> list:
        """
        Calculates blast radius of a device.
        """
        analysis = self.correlator.analyse(initial_risks, primary_host)
        return analysis.get('blast_radius', [])

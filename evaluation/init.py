"""
evaluation package - Scoring and comparison modules
"""
from .scoring import calculate_total_score
from .comparison import run_comparison_experiments

__all__ = ['calculate_total_score', 'run_comparison_experiments']

# hyperheuristics/__init__.py
"""
Hyperheuristics package - 超启发式算法
"""
from .optimized_hyper import dispatch_hyper_heuristic, train_ga_hyper, print_heuristic_stats

__all__ = ['dispatch_hyper_heuristic', 'train_ga_hyper', 'print_heuristic_stats']
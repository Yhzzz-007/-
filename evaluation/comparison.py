"""
comparison.py - Multi-strategy comparison experiments
"""
from typing import List, Dict
import numpy as np
from simulation.engine import SimulationEngine
from evaluation.scoring import compare_results
import config

def run_comparison_experiments(
    scales: List[str] = None,
    strategies: List[str] = None,
    num_runs: int = 3,
    verbose: bool = True
) -> Dict:
    """
    Run comparison experiments across different scales and strategies.
    
    Args:
        scales: List of scale names ('small', 'medium', 'large')
        strategies: List of strategy names
        num_runs: Number of runs per configuration for averaging
        verbose: Print progress
        
    Returns:
        Dictionary with all experiment results
    """
    if scales is None:
        scales = list(config.SCALES.keys())
    if strategies is None:
        strategies = config.STRATEGIES
    
    all_results = {
        'by_scale': {},
        'by_strategy': {},
        'summary_table': []
    }
    
    for scale_name in scales:
        scale_config = config.SCALES[scale_name]
        all_results['by_scale'][scale_name] = {}
        
        if verbose:
            print(f"\n{'#'*60}")
            print(f"Running experiments for scale: {scale_name.upper()}")
            print(f"Vehicles: {scale_config['num_vehicles']}, "
                  f"Stations: {scale_config['num_stations']}, "
                  f"Duration: {scale_config['duration']} min")
            print(f"{'#'*60}")
        
        for strategy in strategies:
            run_results = []
            
            for run_idx in range(num_runs):
                # Create new simulation engine for each run
                engine = SimulationEngine(
                    num_vehicles=scale_config['num_vehicles'],
                    num_stations=scale_config['num_stations'],
                    duration=scale_config['duration'],
                    random_seed=config.RANDOM_SEED + run_idx
                )
                
                # Run simulation
                result = engine.run(strategy=strategy, verbose=False)
                run_results.append(result)
            
            # Average results across runs
            avg_result = _average_results(run_results)
            avg_result['strategy'] = strategy
            avg_result['scale'] = scale_name
            
            all_results['by_scale'][scale_name][strategy] = avg_result
            
            # Add to summary table
            all_results['summary_table'].append({
                'Scale': scale_name,
                'Strategy': strategy,
                'Total Cost': f"{avg_result['total_cost']:.2f}",
                'Completed': avg_result['completed_tasks'],
                'Failed': avg_result['failed_tasks'],
                'Completion Rate': f"{avg_result['completion_rate']:.1f}%",
                'Avg Delay': f"{avg_result['avg_delay']:.1f} min"
            })
            
            if verbose:
                print(f"  {strategy}: Cost={avg_result['total_cost']:.2f}, "
                      f"Completed={avg_result['completed_tasks']}, "
                      f"Failed={avg_result['failed_tasks']}")
    
    # Organize by strategy
    for strategy in strategies:
        all_results['by_strategy'][strategy] = {}
        for scale_name in scales:
            all_results['by_strategy'][strategy][scale_name] = \
                all_results['by_scale'][scale_name][strategy]
    
    if verbose:
        _print_summary_table(all_results['summary_table'])
    
    return all_results

def _average_results(results_list: List[Dict]) -> Dict:
    """Average numerical results across multiple runs."""
    if not results_list:
        return {}
    
    avg_result = {}
    numeric_keys = [
        'total_cost', 'distance_cost', 'charging_cost', 'delay_penalty',
        'failure_penalty', 'early_bonus', 'total_distance', 'total_energy_charged',
        'completed_tasks', 'failed_tasks', 'completion_rate', 'avg_delay',
        'avg_battery_usage'
    ]
    
    for key in numeric_keys:
        values = [r.get(key, 0) for r in results_list]
        avg_result[key] = np.mean(values)
    
    # Round integer counts
    for key in ['completed_tasks', 'failed_tasks', 'pending_tasks']:
        if key in avg_result:
            avg_result[key] = int(round(avg_result[key]))
    
    return avg_result

def _print_summary_table(summary_table: List[Dict]):
    """Print formatted summary table."""
    if not summary_table:
        return
    
    print(f"\n{'='*80}")
    print("EXPERIMENT SUMMARY")
    print(f"{'='*80}")
    
    # Header
    headers = list(summary_table[0].keys())
    header_str = " | ".join(f"{h:^15}" for h in headers)
    print(header_str)
    print("-" * len(header_str))
    
    # Rows
    for row in summary_table:
        row_str = " | ".join(f"{str(v):^15}" for v in row.values())
        print(row_str)
    
    print(f"{'='*80}\n")

def run_single_scale_comparison(
    scale_name: str = 'medium',
    strategies: List[str] = None,
    verbose: bool = True
) -> Dict:
    """
    Run comparison for a single scale.
    
    Args:
        scale_name: Scale configuration name
        strategies: List of strategies to compare
        verbose: Print results
        
    Returns:
        Comparison results
    """
    if strategies is None:
        strategies = config.STRATEGIES
    
    scale_config = config.SCALES[scale_name]
    results = []
    
    for strategy in strategies:
        engine = SimulationEngine(
            num_vehicles=scale_config['num_vehicles'],
            num_stations=scale_config['num_stations'],
            duration=scale_config['duration'],
            random_seed=config.RANDOM_SEED
        )
        
        result = engine.run(strategy=strategy, verbose=verbose)
        results.append(result)
    
    comparison = compare_results(results)
    
    if verbose:
        print("\n" + "="*50)
        print("STRATEGY RANKING (by Total Cost):")
        for i, strategy in enumerate(comparison['rankings']['by_cost']):
            print(f"  {i+1}. {strategy}")
        print("="*50)
    
    return {
        'results': results,
        'comparison': comparison
    }
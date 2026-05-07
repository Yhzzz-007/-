"""
scoring.py - Cost calculation and scoring functions
"""
from typing import List, Dict
from models.task import Task, TaskStatus
from models.vehicle import Vehicle
import config
# evaluation/scoring.py

def calculate_total_score(all_tasks: List[Task], vehicles: List[Vehicle]) -> Dict:
    """
    计算纯成本总分 (Cost Minimization).
    总成本 = 距离成本 + 充电成本 + 延迟惩罚 + 失败惩罚
    (不减去 Early Bonus，这是为了让成本统计直观，total_cost 不会被"负形成本"抵消)
    """
    # 1. 获取配置参数 (使用 getattr 设置默认值，防止 config 文件缺项报错)
    COST_PER_KM = getattr(config, 'COST_PER_KM', 1.0)
    CHARGING_COST_PER_KWH = getattr(config, 'CHARGING_COST_PER_KWH', 1.5)
    DELAY_PENALTY_PER_MINUTE = getattr(config, 'DELAY_PENALTY_PER_MINUTE', 2.0)
    FAILURE_PENALTY = getattr(config, 'FAILURE_PENALTY', 500.0)
    EARLY_BONUS_PER_MINUTE = getattr(config, 'EARLY_BONUS_PER_MINUTE', 0.5)

    # 2. 计算各项成本
    # 距离
    total_distance = sum(v.total_distance_traveled for v in vehicles)
    distance_cost = total_distance * COST_PER_KM
    
    # 充电 (现在 vehicle.py 里有 total_energy_charged 了，这里可以读到了)
    total_energy_charged = sum(v.total_energy_charged for v in vehicles)
    charging_cost = total_energy_charged * CHARGING_COST_PER_KWH
    
    # 任务状态统计
    completed_tasks = [t for t in all_tasks if t.status == TaskStatus.COMPLETED]
    failed_tasks = [t for t in all_tasks if t.status == TaskStatus.FAILED]
    pending_tasks = [t for t in all_tasks if t.status == TaskStatus.PENDING] # PENDING 其实也算没完成
    
    # 延迟惩罚
    delay_penalty = 0.0
    for task in completed_tasks:
        if task.delay > 0:
            delay_penalty += task.delay * DELAY_PENALTY_PER_MINUTE
    
    # 失败惩罚 (包括 Failed 和 Pending/未处理的任务)
    # 注意：在 simulation 结束时，Pending 的任务实际上也是失败的
    failure_count = len(failed_tasks) + len(pending_tasks)
    failure_penalty = failure_count * FAILURE_PENALTY
    
    # 提前完成奖励 (只用于统计展示，不参与 Total Cost 减法，避免数学混淆)
    early_bonus = 0.0
    for task in completed_tasks:
        if task.early_completion > 0:
            early_bonus += task.early_completion * EARLY_BONUS_PER_MINUTE
    
    # 3. 计算总成本 (纯加法)
    # 🟢 修改点：移除了 "- early_bonus"
    total_cost = distance_cost + charging_cost + delay_penalty + failure_penalty
    
    # 4. 其他统计指标
    completion_rate = len(completed_tasks) / len(all_tasks) * 100 if all_tasks else 0.0
    
    avg_delay = 0.0
    delays = [t.delay for t in completed_tasks if t.delay > 0]
    if delays:
        avg_delay = sum(delays) / len(delays)
        
    avg_battery_usage = 0.0
    if vehicles:
        avg_battery_usage = sum(v.total_energy_consumed for v in vehicles) / len(vehicles)
    
    return {
        'total_cost': total_cost,
        'distance_cost': distance_cost,
        'charging_cost': charging_cost,
        'delay_penalty': delay_penalty,
        'failure_penalty': failure_penalty,
        'early_bonus': early_bonus,  # 依然返回这个值供参考
        'total_distance': total_distance,
        'total_energy_charged': total_energy_charged,
        'completed_tasks': len(completed_tasks),
        'failed_tasks': len(failed_tasks),
        'pending_tasks': len(pending_tasks),
        'completion_rate': completion_rate,
        'avg_delay': avg_delay,
        'avg_battery_usage': avg_battery_usage
    }
'''
def calculate_total_score(all_tasks: List[Task], vehicles: List[Vehicle]) -> Dict:
    """
    Calculate total cost/score based on the objective function.
    
    Objective Function (based on EVRPTW paper):
    Total Cost = Distance Cost + Charging Cost + Delay Penalty + Failure Penalty - Early Bonus
    
    Args:
        all_tasks: List of all tasks in simulation
        vehicles: List of all vehicles
        
    Returns:
        Dictionary with cost breakdown
    """
    # Distance cost
    total_distance = sum(v.total_distance_traveled for v in vehicles)
    distance_cost = total_distance * config.COST_PER_KM
    
    # Charging cost
    total_energy_charged = sum(v.total_energy_charged for v in vehicles)
    charging_cost = total_energy_charged * config.CHARGING_COST_PER_KWH
    
    # Task-related costs
    completed_tasks = [t for t in all_tasks if t.status == TaskStatus.COMPLETED]
    failed_tasks = [t for t in all_tasks if t.status == TaskStatus.FAILED]
    
    # Delay penalty (for late completions)
    delay_penalty = 0.0
    for task in completed_tasks:
        if task.delay > 0:
            delay_penalty += task.delay * config.DELAY_PENALTY_PER_MINUTE
    
    # Failure penalty
    failure_penalty = len(failed_tasks) * config.FAILURE_PENALTY
    
    # Early completion bonus (negative cost)
    early_bonus = 0.0
    for task in completed_tasks:
        if task.early_completion > 0:
            early_bonus += task.early_completion * config.EARLY_BONUS_PER_MINUTE
    
    # Total cost
    total_cost = distance_cost + charging_cost + delay_penalty + failure_penalty - early_bonus
    
    # Calculate additional metrics
    avg_delay = 0.0
    if completed_tasks:
        delays = [t.delay for t in completed_tasks if t.delay > 0]
        avg_delay = sum(delays) / len(delays) if delays else 0.0
    
    completion_rate = len(completed_tasks) / len(all_tasks) * 100 if all_tasks else 0.0
    
    avg_battery_usage = 0.0
    if vehicles:
        avg_battery_usage = sum(v.total_energy_consumed for v in vehicles) / len(vehicles)
    
    return {
        'total_cost': total_cost,
        'distance_cost': distance_cost,
        'charging_cost': charging_cost,
        'delay_penalty': delay_penalty,
        'failure_penalty': failure_penalty,
        'early_bonus': early_bonus,
        'total_distance': total_distance,
        'total_energy_charged': total_energy_charged,
        'completed_tasks': len(completed_tasks),
        'failed_tasks': len(failed_tasks),
        'pending_tasks': len([t for t in all_tasks if t.status == TaskStatus.PENDING]),
        'completion_rate': completion_rate,
        'avg_delay': avg_delay,
        'avg_battery_usage': avg_battery_usage
    }
'''
def calculate_task_score(task: Task) -> float:
    """
    Calculate individual task score.
    
    Higher score for:
    - Early completion
    - Shorter delivery time
    
    Lower score for:
    - Late completion
    - Failed tasks
    """
    if task.status == TaskStatus.FAILED:
        return -config.FAILURE_PENALTY
    
    if task.status != TaskStatus.COMPLETED:
        return 0.0
    
    base_score = 100.0  # Base score for completion
    
    # Bonus for early completion
    if task.early_completion > 0:
        base_score += task.early_completion * config.EARLY_BONUS_PER_MINUTE
    
    # Penalty for delay
    if task.delay > 0:
        base_score -= task.delay * config.DELAY_PENALTY_PER_MINUTE
    
    return max(0, base_score)

def compare_results(results_list: List[Dict]) -> Dict:
    """
    Compare results from multiple simulation runs.
    
    Args:
        results_list: List of result dictionaries from different strategies
        
    Returns:
        Comparison summary
    """
    comparison = {
        'strategies': [],
        'total_costs': [],
        'completion_rates': [],
        'avg_delays': [],
        'rankings': {}
    }
    
    for result in results_list:
        comparison['strategies'].append(result.get('strategy', 'Unknown'))
        comparison['total_costs'].append(result['total_cost'])
        comparison['completion_rates'].append(result['completion_rate'])
        comparison['avg_delays'].append(result['avg_delay'])
    
    # Rank by total cost (lower is better)
    cost_ranking = sorted(range(len(comparison['total_costs'])), 
                         key=lambda i: comparison['total_costs'][i])
    comparison['rankings']['by_cost'] = [comparison['strategies'][i] for i in cost_ranking]
    
    # Rank by completion rate (higher is better)
    rate_ranking = sorted(range(len(comparison['completion_rates'])),
                         key=lambda i: comparison['completion_rates'][i], reverse=True)
    comparison['rankings']['by_completion'] = [comparison['strategies'][i] for i in rate_ranking]
    
    return comparison
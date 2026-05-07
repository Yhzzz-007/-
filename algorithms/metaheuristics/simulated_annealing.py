# metaheuristics/simulated_annealing.py
"""
simulated_annealing.py - 优化的模拟退火算法（修复停不下来问题）
"""
import random
import math
import time
import numpy as np
from typing import List, Tuple, Dict
from models.vehicle import Vehicle
from models.task import Task
from models.graph import CityGraph
from models.station import ChargingStation
import config

# 优化后的参数
INITIAL_TEMPERATURE = 2000.0  # 降低初始温度
COOLING_RATE = 0.90  # 加快降温速度（原来是0.98）
MIN_TEMPERATURE = 10.0  # 提高终止温度（原来是0.1）
MAX_ITERATIONS = 5000  # 最大迭代次数限制
ITERATIONS_PER_TEMP = 30  # 减少每温度迭代次数（原来是100）

# 奖励/惩罚系数
TASK_COMPLETION_BONUS = 5000.0
DISTANCE_PENALTY = config.COST_PER_KM
DELAY_PENALTY = config.DELAY_PENALTY_PER_MINUTE
CHARGING_PENALTY = 100.0


def dispatch_simulated_annealing(
        idle_vehicles: List[Vehicle],
        pending_tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """优化的模拟退火算法（修复停不下来问题）"""

    if not idle_vehicles or not pending_tasks:
        return [], []

    print(f"\n[SA] Starting Optimized SA: {len(pending_tasks)} tasks, {len(idle_vehicles)} vehicles")

    # 记录开始时间
    start_time = time.time()
    max_runtime = 10.0  # 最大运行时间（秒）

    # 数据预处理
    vehicle_ids = [v.id for v in idle_vehicles]
    vehicle_dict = {v.id: v for v in idle_vehicles}

    # 按紧急程度排序
    sorted_tasks = sorted(pending_tasks, key=lambda t: t.deadline)
    n_tasks = len(sorted_tasks)

    # 生成初始解（使用贪心算法）
    initial_solution = _generate_greedy_solution(
        vehicle_ids, sorted_tasks, vehicle_dict, graph, current_time
    )

    current_solution = initial_solution
    current_fitness, current_completed, current_metrics = _evaluate_solution_detailed(
        current_solution, vehicle_dict, sorted_tasks, graph, current_time
    )

    best_solution = current_solution.copy()
    best_fitness = current_fitness
    best_completed = current_completed
    best_metrics = current_metrics

    temperature = INITIAL_TEMPERATURE
    iteration = 0
    no_improvement = 0
    max_no_improvement = 500  # 最大无改进迭代次数

    print(f"[SA] Initial: fitness={current_fitness:.2f}, completed={current_completed}")
    print(f"[SA]   Distance={current_metrics['distance']:.1f}, "
          f"Charging={current_metrics['charging']:.1f}, Delay={current_metrics['delay']:.1f}")

    # 模拟退火主循环 - 添加多个终止条件
    while (temperature > MIN_TEMPERATURE and
           iteration < MAX_ITERATIONS and
           no_improvement < max_no_improvement and
           time.time() - start_time < max_runtime):

        for _ in range(ITERATIONS_PER_TEMP):
            iteration += 1

            # 生成邻域解
            neighbor = _generate_neighbor(
                current_solution, vehicle_ids
            )

            # 评估
            neighbor_fitness, neighbor_completed, neighbor_metrics = _evaluate_solution_detailed(
                neighbor, vehicle_dict, sorted_tasks, graph, current_time
            )

            # 计算接受概率
            delta = neighbor_fitness - current_fitness

            if delta > 0:  # 更好的解
                accept = True
            else:
                accept_prob = math.exp(delta / temperature)
                accept = random.random() < accept_prob

            if accept:
                current_solution = neighbor
                current_fitness = neighbor_fitness
                current_completed = neighbor_completed
                current_metrics = neighbor_metrics

                if current_fitness > best_fitness:
                    best_solution = current_solution.copy()
                    best_fitness = current_fitness
                    best_completed = current_completed
                    best_metrics = current_metrics
                    no_improvement = 0
                else:
                    no_improvement += 1

        # 降温
        temperature *= COOLING_RATE

        # 每100次迭代打印进度
        if iteration % 500 == 0:
            elapsed = time.time() - start_time
            print(f"[SA] Iter {iteration:4d}: T={temperature:.1f}, "
                  f"best={best_fitness:.2f} (comp={best_completed}), "
                  f"time={elapsed:.1f}s")

    # 打印终止原因
    elapsed = time.time() - start_time
    print(f"\n[SA] Optimization stopped after {iteration} iterations, {elapsed:.1f}s")
    if temperature <= MIN_TEMPERATURE:
        print("[SA] Reason: Temperature reached minimum")
    elif iteration >= MAX_ITERATIONS:
        print("[SA] Reason: Max iterations reached")
    elif no_improvement >= max_no_improvement:
        print("[SA] Reason: No improvement for too long")
    else:
        print("[SA] Reason: Time limit reached")

    print(f"  Best fitness: {best_fitness:.2f}")
    print(f"  Completed: {best_completed}/{n_tasks}")
    print(f"  Distance: {best_metrics['distance']:.1f}")
    print(f"  Charging: {best_metrics['charging']:.1f}")
    print(f"  Delay: {best_metrics['delay']:.1f}")

    # 解码最优解
    task_assignments, charging_assignments = _decode_solution(
        best_solution, vehicle_dict, sorted_tasks, graph, stations, current_time
    )

    return task_assignments, charging_assignments


def _generate_greedy_solution(
        vehicle_ids: List[int],
        tasks: List[Task],
        vehicle_dict: Dict[int, Vehicle],
        graph: CityGraph,
        current_time: float
) -> List[int]:
    """生成贪心初始解"""
    solution = []

    # 为每个任务选择最合适的车辆
    for task in tasks:
        best_vehicle = None
        best_score = float('inf')

        for v_id in vehicle_ids:
            vehicle = vehicle_dict[v_id]

            # 简单评分：距离
            dist = graph.get_distance(vehicle.current_position, task.location_node)
            if dist < float('inf'):
                score = dist
                if score < best_score:
                    best_score = score
                    best_vehicle = v_id

        if best_vehicle is None:
            best_vehicle = random.choice(vehicle_ids)

        solution.append(best_vehicle)

    return solution


def _generate_neighbor(
        solution: List[int],
        vehicle_ids: List[int]
) -> List[int]:
    """简化的邻域搜索"""
    neighbor = solution.copy()
    n_tasks = len(solution)

    if n_tasks < 2:
        return neighbor

    # 简化为两种操作
    if random.random() < 0.5:
        # 交换两个任务
        i, j = random.sample(range(n_tasks), 2)
        neighbor[i], neighbor[j] = neighbor[j], neighbor[i]
    else:
        # 改变一个任务
        idx = random.randint(0, n_tasks - 1)
        neighbor[idx] = random.choice(vehicle_ids)

    return neighbor


def _evaluate_solution_detailed(
        solution: List[int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        current_time: float
) -> Tuple[float, int, Dict]:
    """评估函数"""

    # 跟踪车辆状态
    v_pos = {}
    v_battery = {}
    v_load = {}
    v_time = {}
    v_used = set()

    for v_id, v in vehicle_dict.items():
        v_pos[v_id] = v.current_position
        v_battery[v_id] = v.current_battery
        v_load[v_id] = v.current_load
        v_time[v_id] = current_time

    completed = 0
    total_distance = 0.0
    total_delay = 0.0
    total_charging = 0.0
    charging_events = 0

    for task_idx, task in enumerate(tasks):
        if task_idx >= len(solution):
            continue

        v_id = solution[task_idx]

        if v_id not in vehicle_dict:
            continue

        vehicle = vehicle_dict[v_id]
        v_used.add(v_id)

        # 检查载重
        if v_load[v_id] < task.weight:
            continue

        # 计算距离
        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf') or dist <= 0:
            continue

        # 检查电量
        energy_needed = dist * vehicle.consumption_rate
        if v_battery[v_id] < energy_needed:
            # 需要充电
            charging_events += 1
            total_charging += 100

            # 找充电站
            station_id, station_dist = graph.find_nearest_station(v_pos[v_id])
            if station_id and v_battery[v_id] >= station_dist * vehicle.consumption_rate:
                # 假设充电
                v_pos[v_id] = station_id
                v_battery[v_id] = vehicle.max_battery
                v_time[v_id] += station_dist / vehicle.speed * 60 + 30
            else:
                continue

        # 计算到达时间
        travel_time = dist / vehicle.speed * 60
        arrival_time = v_time[v_id] + travel_time

        # 更新状态
        v_pos[v_id] = task.location_node
        v_battery[v_id] -= energy_needed
        v_load[v_id] -= task.weight
        v_time[v_id] = arrival_time
        total_distance += dist

        # 记录延迟
        if arrival_time > task.deadline:
            delay = arrival_time - task.deadline
            total_delay += delay

        completed += 1

    # 计算适应度
    if completed == 0:
        fitness = 1.0
    else:
        base_reward = completed * TASK_COMPLETION_BONUS
        distance_penalty = total_distance * DISTANCE_PENALTY
        delay_penalty = total_delay * DELAY_PENALTY
        charging_penalty = total_charging

        fitness = (base_reward - distance_penalty - delay_penalty - charging_penalty)

        if fitness <= 0:
            fitness = completed * 100

    metrics = {
        'distance': total_distance,
        'delay': total_delay,
        'charging': total_charging,
        'charging_events': charging_events,
        'vehicles_used': len(v_used)
    }

    return fitness, completed, metrics


def _decode_solution(
        solution: List[int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """解码解为实际分配"""
    task_assignments = []
    charging_assignments = []
    assigned_vehicles = set()

    # 复制状态
    v_pos = {}
    v_battery = {}
    v_load = {}
    v_time = {}

    for v_id, v in vehicle_dict.items():
        v_pos[v_id] = v.current_position
        v_battery[v_id] = v.current_battery
        v_load[v_id] = v.current_load
        v_time[v_id] = current_time

    # 按顺序尝试分配
    for task_idx, task in enumerate(tasks):
        if task_idx >= len(solution):
            continue

        v_id = solution[task_idx]

        if v_id not in vehicle_dict or v_id in assigned_vehicles:
            continue

        vehicle = vehicle_dict[v_id]

        # 检查可行性
        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf'):
            continue

        if v_load[v_id] < task.weight:
            continue

        energy_needed = dist * vehicle.consumption_rate

        # 如果电量不足，尝试充电
        if v_battery[v_id] < energy_needed:
            station_id, station_dist = graph.find_nearest_station(v_pos[v_id])
            if station_id and v_battery[v_id] >= station_dist * vehicle.consumption_rate:
                charging_assignments.append((vehicle, station_id))
                assigned_vehicles.add(v_id)
            continue

        # 分配任务
        task_assignments.append((vehicle, task))
        assigned_vehicles.add(v_id)

    return task_assignments, charging_assignments
# metaheuristics/ant_colony.py
"""
ant_colony.py - 蚁群算法
"""
import random
import math
import numpy as np
from typing import List, Tuple, Dict
from models.vehicle import Vehicle
from models.task import Task
from models.graph import CityGraph
from models.station import ChargingStation
import config

# 蚁群算法参数
NUM_ANTS = 30
MAX_ITERATIONS = 150
ALPHA = 1.5  # 信息素重要程度
BETA = 2.5  # 启发式信息重要程度
RHO = 0.15  # 信息素挥发率
Q = 100.0  # 信息素增强系数
INITIAL_PHEROMONE = 1.0

# 奖励/惩罚系数
TASK_COMPLETION_BONUS = 5000.0
DISTANCE_PENALTY = config.COST_PER_KM
DELAY_PENALTY = config.DELAY_PENALTY_PER_MINUTE


def dispatch_ant_colony(
        idle_vehicles: List[Vehicle],
        pending_tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """
    蚁群算法调度器

    算法思想：
    1. 每只蚂蚁构建一个解（任务-车辆分配）
    2. 蚂蚁根据信息素和启发式信息选择车辆
    3. 所有蚂蚁完成后，更新信息素
    4. 信息素越高的路径被选择的概率越大
    """
    if not idle_vehicles or not pending_tasks:
        return [], []

    print(f"\n[ACO] Starting Ant Colony Optimization: {len(pending_tasks)} tasks, {len(idle_vehicles)} vehicles")

    # 数据预处理
    vehicle_ids = [v.id for v in idle_vehicles]
    vehicle_dict = {v.id: v for v in idle_vehicles}
    sorted_tasks = sorted(pending_tasks, key=lambda t: t.deadline)
    n_tasks = len(sorted_tasks)
    n_vehicles = len(vehicle_ids)

    # 初始化信息素矩阵 [task][vehicle]
    pheromone = [[INITIAL_PHEROMONE] * n_vehicles for _ in range(n_tasks)]

    # 计算启发式信息（基于距离和载重）
    heuristic = _calculate_heuristic(
        sorted_tasks, vehicle_dict, graph, current_time
    )

    best_solution = None
    best_fitness = float('-inf')
    best_completed = 0

    # ACO主循环
    for iteration in range(MAX_ITERATIONS):
        all_ants_solutions = []
        all_ants_fitness = []

        # 每只蚂蚁构建解
        for ant in range(NUM_ANTS):
            solution = _build_ant_solution(
                n_tasks, n_vehicles, pheromone, heuristic, vehicle_ids
            )

            fitness, completed = _evaluate_ant(
                solution, vehicle_dict, sorted_tasks, graph, current_time
            )

            all_ants_solutions.append(solution)
            all_ants_fitness.append(fitness)

            # 更新全局最优
            if fitness > best_fitness:
                best_solution = solution.copy()
                best_fitness = fitness
                best_completed = completed

        # 更新信息素
        _update_pheromone(pheromone, all_ants_solutions, all_ants_fitness)

        # 每20代打印一次进度
        if iteration % 20 == 0:
            print(f"[ACO] Iteration {iteration}: best={best_fitness:.2f}, completed={best_completed} tasks")

    print(f"[ACO] Optimization complete: best fitness={best_fitness:.2f}, completed={best_completed} tasks")

    # 解码最优解
    task_assignments, charging_assignments = _decode_ant(
        best_solution, vehicle_dict, sorted_tasks, graph, stations, current_time
    )

    return task_assignments, charging_assignments


def _calculate_heuristic(
        tasks: List[Task],
        vehicle_dict: Dict[int, Vehicle],
        graph: CityGraph,
        current_time: float
) -> List[List[float]]:
    """计算启发式信息（车辆对任务的 suitability）"""
    n_tasks = len(tasks)
    n_vehicles = len(vehicle_dict)
    heuristic = [[1.0] * n_vehicles for _ in range(n_tasks)]

    for t_idx, task in enumerate(tasks):
        for v_idx, (v_id, vehicle) in enumerate(vehicle_dict.items()):
            # 计算距离
            dist = graph.get_distance(vehicle.current_position, task.location_node)

            # 如果不可达，启发式信息设为很小的值
            if dist == float('inf') or dist == 0:
                heuristic[t_idx][v_idx] = 0.01
                continue

            # 基于距离的启发式（距离越短越好）
            dist_score = 1.0 / (dist + 1)

            # 基于载重的启发式（载重足够且剩余越多越好）
            if vehicle.current_load >= task.weight:
                load_score = vehicle.current_load / vehicle.max_capacity
            else:
                load_score = 0.1

            # 基于电量的启发式（电量越足越好）
            energy_needed = dist * vehicle.consumption_rate
            if vehicle.current_battery >= energy_needed:
                battery_score = vehicle.current_battery / vehicle.max_battery
            else:
                battery_score = 0.1

            # 综合启发式
            heuristic[t_idx][v_idx] = dist_score * load_score * battery_score

    return heuristic


def _build_ant_solution(
        n_tasks: int,
        n_vehicles: int,
        pheromone: List[List[float]],
        heuristic: List[List[float]],
        vehicle_ids: List[int]
) -> List[int]:
    """蚂蚁构建解（基于概率选择）"""
    solution = []
    used_vehicles = set()

    for t_idx in range(n_tasks):
        # 计算选择概率
        probs = []
        total = 0

        for v_idx in range(n_vehicles):
            # 信息素 * 启发式信息
            value = (pheromone[t_idx][v_idx] ** ALPHA) * (heuristic[t_idx][v_idx] ** BETA)
            probs.append(value)
            total += value

        if total == 0:
            # 如果总和为0，均匀随机选择
            selected_v_idx = random.randint(0, n_vehicles - 1)
        else:
            # 归一化概率
            probs = [p / total for p in probs]

            # 轮盘赌选择
            selected_v_idx = np.random.choice(n_vehicles, p=probs)

        solution.append(selected_v_idx)
        used_vehicles.add(selected_v_idx)

    return solution


def _evaluate_ant(
        solution: List[int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        current_time: float
) -> Tuple[float, int]:
    """评估蚂蚁的解"""
    # 将索引转换为车辆ID
    vehicle_ids_list = list(vehicle_dict.keys())
    solution_ids = [vehicle_ids_list[idx] for idx in solution]

    # 跟踪车辆状态
    v_pos = {}
    v_battery = {}
    v_load = {}
    v_time = {}

    for v_id, v in vehicle_dict.items():
        v_pos[v_id] = v.current_position
        v_battery[v_id] = v.current_battery
        v_load[v_id] = v.current_load
        v_time[v_id] = current_time

    completed = 0
    total_distance = 0.0
    total_delay = 0.0

    for task_idx, task in enumerate(tasks):
        v_id = solution_ids[task_idx]
        if v_id not in vehicle_dict:
            continue

        vehicle = vehicle_dict[v_id]

        if v_load[v_id] < task.weight:
            continue

        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf'):
            continue

        energy_needed = dist * vehicle.consumption_rate
        if v_battery[v_id] < energy_needed:
            continue

        travel_time = dist / vehicle.speed * 60
        arrival_time = v_time[v_id] + travel_time

        v_pos[v_id] = task.location_node
        v_battery[v_id] -= energy_needed
        v_load[v_id] -= task.weight
        v_time[v_id] = arrival_time
        total_distance += dist

        if arrival_time > task.deadline:
            delay = arrival_time - task.deadline
            total_delay += delay

        completed += 1

    if completed == 0:
        fitness = 1.0
    else:
        fitness = (completed * TASK_COMPLETION_BONUS) - (total_distance * DISTANCE_PENALTY) - (
                total_delay * DELAY_PENALTY)
        if fitness <= 0:
            fitness = completed * 100

    return fitness, completed


def _update_pheromone(
        pheromone: List[List[float]],
        solutions: List[List[int]],
        fitnesses: List[float]
):
    """更新信息素"""
    n_tasks = len(pheromone)
    n_vehicles = len(pheromone[0])

    # 挥发
    for t in range(n_tasks):
        for v in range(n_vehicles):
            pheromone[t][v] *= (1 - RHO)

    # 增强
    for sol_idx, solution in enumerate(solutions):
        fitness = fitnesses[sol_idx]
        if fitness <= 0:
            continue

        # 信息素增量与解的质量成正比
        delta = Q * fitness

        for t_idx, v_idx in enumerate(solution):
            pheromone[t_idx][v_idx] += delta


def _decode_ant(
        solution: List[int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """解码蚂蚁的解为实际分配"""
    vehicle_ids_list = list(vehicle_dict.keys())
    solution_ids = [vehicle_ids_list[idx] for idx in solution]

    task_assignments = []
    charging_assignments = []
    assigned = set()

    v_pos = {}
    v_battery = {}
    v_load = {}

    for v_id, v in vehicle_dict.items():
        v_pos[v_id] = v.current_position
        v_battery[v_id] = v.current_battery
        v_load[v_id] = v.current_load

    for task_idx, task in enumerate(tasks):
        v_id = solution_ids[task_idx]
        if v_id not in vehicle_dict or v_id in assigned:
            continue

        vehicle = vehicle_dict[v_id]

        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf'):
            continue

        if v_load[v_id] < task.weight:
            continue

        energy_needed = dist * vehicle.consumption_rate
        if v_battery[v_id] < energy_needed:
            station_id, _ = graph.find_nearest_station(v_pos[v_id])
            if station_id and v_id not in assigned:
                charging_assignments.append((vehicle, station_id))
                assigned.add(v_id)
            continue

        task_assignments.append((vehicle, task))
        assigned.add(v_id)

        v_pos[v_id] = task.location_node
        v_battery[v_id] -= energy_needed
        v_load[v_id] -= task.weight

    return task_assignments, charging_assignments
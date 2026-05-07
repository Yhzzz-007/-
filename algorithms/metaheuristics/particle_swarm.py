# metaheuristics/particle_swarm.py
"""
particle_swarm.py - 粒子群算法 (修复版)
"""
import random
import math
import numpy as np
from typing import List, Tuple, Dict, Set
from models.vehicle import Vehicle
from models.task import Task
from models.graph import CityGraph
from models.station import ChargingStation
import config

# 粒子群参数
NUM_PARTICLES = 40
MAX_ITERATIONS = 150
INERTIA_WEIGHT = 0.9  # 初始惯性权重
INERTIA_MIN = 0.4  # 最小惯性权重
COGNITIVE_WEIGHT = 2.5
SOCIAL_WEIGHT = 1.5

# 速度限制
MAX_VELOCITY = 4.0
MIN_VELOCITY = -4.0

# 奖励/惩罚系数
TASK_COMPLETION_BONUS = 5000.0
DISTANCE_PENALTY = config.COST_PER_KM
DELAY_PENALTY = config.DELAY_PENALTY_PER_MINUTE
UNASSIGNED_PENALTY = 1000.0


def dispatch_particle_swarm(
        idle_vehicles: List[Vehicle],
        pending_tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """
    粒子群算法调度器（修复版）

    改进点：
    1. 动态惯性权重
    2. 更好的速度-位置映射
    3. 多样性保持机制
    4. 详细的评估函数
    """
    if not idle_vehicles or not pending_tasks:
        return [], []

    print(f"\n[PSO] Starting Particle Swarm Optimization: {len(pending_tasks)} tasks, {len(idle_vehicles)} vehicles")
    print(f"[PSO] Parameters: particles={NUM_PARTICLES}, iterations={MAX_ITERATIONS}")

    # 数据预处理
    vehicle_ids = [v.id for v in idle_vehicles]
    vehicle_dict = {v.id: v for v in idle_vehicles}

    # 按截止时间排序任务（紧急的先处理）
    sorted_tasks = sorted(pending_tasks, key=lambda t: t.deadline)
    n_tasks = len(sorted_tasks)
    n_vehicles = len(vehicle_ids)

    # 车辆ID到索引的映射
    vid_to_idx = {vid: idx for idx, vid in enumerate(vehicle_ids)}
    idx_to_vid = {idx: vid for idx, vid in enumerate(vehicle_ids)}

    print(f"[PSO] Task count: {n_tasks}, Vehicle count: {n_vehicles}")

    # ========== 初始化粒子群 ==========
    particles = []  # 位置（车辆索引）
    velocities = []  # 速度
    pbest_positions = []  # 个体最优位置
    pbest_fitness = []  # 个体最优适应度
    pbest_completed = []  # 个体最优完成任务数

    # 初始化粒子
    for i in range(NUM_PARTICLES):
        # 位置初始化：随机分配车辆
        position = [random.randint(0, n_vehicles - 1) for _ in range(n_tasks)]
        particles.append(position)

        # 速度初始化：小随机值
        velocity = [random.uniform(-1, 1) for _ in range(n_tasks)]
        velocities.append(velocity)

        # 评估初始适应度
        fitness, completed = _evaluate_particle(
            position, idx_to_vid, vehicle_dict, sorted_tasks, graph, current_time
        )

        pbest_positions.append(position.copy())
        pbest_fitness.append(fitness)
        pbest_completed.append(completed)

    # 初始化全局最优
    gbest_idx = np.argmax(pbest_fitness)
    gbest_position = pbest_positions[gbest_idx].copy()
    gbest_fitness = pbest_fitness[gbest_idx]
    gbest_completed = pbest_completed[gbest_idx]

    print(f"[PSO] Initial best fitness: {gbest_fitness:.2f}, completed: {gbest_completed} tasks")

    # 记录收敛历史
    convergence_history = [gbest_fitness]

    # ========== PSO主循环 ==========
    for iteration in range(MAX_ITERATIONS):
        # 动态调整惯性权重（线性递减）
        inertia = INERTIA_WEIGHT - (INERTIA_WEIGHT - INERTIA_MIN) * (iteration / MAX_ITERATIONS)

        iteration_best_fitness = -float('inf')
        iteration_avg_fitness = 0

        # 更新每个粒子
        for i in range(NUM_PARTICLES):
            # 1. 更新速度
            for d in range(n_tasks):
                # 随机因子
                r1 = random.random()
                r2 = random.random()

                # 认知部分（向个体最优学习）
                cognitive = COGNITIVE_WEIGHT * r1 * (pbest_positions[i][d] - particles[i][d])

                # 社会部分（向全局最优学习）
                social = SOCIAL_WEIGHT * r2 * (gbest_position[d] - particles[i][d])

                # 更新速度
                velocities[i][d] = inertia * velocities[i][d] + cognitive + social

                # 速度钳位
                if velocities[i][d] > MAX_VELOCITY:
                    velocities[i][d] = MAX_VELOCITY
                elif velocities[i][d] < MIN_VELOCITY:
                    velocities[i][d] = MIN_VELOCITY

            # 2. 更新位置（使用Sigmoid函数将速度转换为概率）
            for d in range(n_tasks):
                # 使用sigmoid函数将速度转换为选择概率
                # 速度越大，改变当前选择的概率越大
                prob_change = 1.0 / (1.0 + math.exp(-velocities[i][d]))

                if random.random() < prob_change:
                    # 以概率prob_change改变当前选择
                    # 新的选择倾向于接近最优解
                    if random.random() < 0.7:  # 70%概率向最优解靠近
                        # 向全局最优或个体最优学习
                        if random.random() < 0.5:
                            target = gbest_position[d]
                        else:
                            target = pbest_positions[i][d]

                        # 在目标值附近扰动
                        if target == 0:
                            particles[i][d] = 0
                        else:
                            offset = random.randint(-1, 1)
                            new_val = target + offset
                            particles[i][d] = max(0, min(n_vehicles - 1, new_val))
                    else:
                        # 30%概率随机探索
                        particles[i][d] = random.randint(0, n_vehicles - 1)

            # 3. 评估新位置
            fitness, completed = _evaluate_particle(
                particles[i], idx_to_vid, vehicle_dict, sorted_tasks, graph, current_time
            )

            iteration_avg_fitness += fitness

            # 4. 更新个体最优
            if fitness > pbest_fitness[i]:
                pbest_positions[i] = particles[i].copy()
                pbest_fitness[i] = fitness
                pbest_completed[i] = completed

            # 5. 更新全局最优
            if fitness > gbest_fitness:
                gbest_position = particles[i].copy()
                gbest_fitness = fitness
                gbest_completed = completed

            iteration_best_fitness = max(iteration_best_fitness, fitness)

        # 记录收敛
        convergence_history.append(gbest_fitness)
        iteration_avg_fitness /= NUM_PARTICLES

        # 每10代打印一次进度
        if iteration % 10 == 0:
            print(f"[PSO] Iter {iteration:3d}: inertia={inertia:.3f}, "
                  f"best={gbest_fitness:.2f} (comp={gbest_completed}), "
                  f"avg={iteration_avg_fitness:.2f}")

        # 早停机制：如果连续20代没有改进，提前结束
        if iteration > 20 and len(convergence_history) > 20:
            if abs(convergence_history[-1] - convergence_history[-20]) < 1.0:
                print(f"[PSO] Early stopping at iteration {iteration}")
                break

    print(f"\n[PSO] Optimization complete!")
    print(f"  Best fitness: {gbest_fitness:.2f}")
    print(f"  Tasks completed: {gbest_completed}/{n_tasks}")
    print(f"  Completion rate: {gbest_completed / n_tasks * 100:.1f}%")

    # 将最优解转换为车辆ID
    best_solution_ids = [idx_to_vid[idx] for idx in gbest_position]

    # 解码最优解
    task_assignments, charging_assignments = _decode_particle(
        best_solution_ids, vehicle_dict, sorted_tasks, graph, stations, current_time
    )

    return task_assignments, charging_assignments


def _evaluate_particle(
        particle: List[int],
        idx_to_vid: Dict[int, int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        current_time: float
) -> Tuple[float, int]:
    """
    评估粒子的适应度（修复版）

    Returns:
        (fitness, completed_count)
    """
    # 转换为车辆ID
    solution = [idx_to_vid[idx] for idx in particle]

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
    total_penalty = 0.0

    # 记录每个任务的状态
    task_status = []

    # 按顺序处理每个任务
    for task_idx, task in enumerate(tasks):
        if task_idx >= len(solution):
            task_status.append("no_assignment")
            total_penalty += UNASSIGNED_PENALTY
            continue

        v_id = solution[task_idx]

        # 检查车辆是否存在
        if v_id not in vehicle_dict:
            task_status.append("invalid_vehicle")
            total_penalty += UNASSIGNED_PENALTY
            continue

        vehicle = vehicle_dict[v_id]
        v_used.add(v_id)

        # 1. 检查载重
        if v_load[v_id] < task.weight:
            task_status.append("insufficient_load")
            total_penalty += UNASSIGNED_PENALTY * 0.5
            continue

        # 2. 计算距离
        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf') or dist <= 0:
            task_status.append("unreachable")
            total_penalty += UNASSIGNED_PENALTY
            continue

        # 3. 检查电量
        energy_needed = dist * vehicle.consumption_rate
        if v_battery[v_id] < energy_needed:
            task_status.append("insufficient_battery")
            total_penalty += UNASSIGNED_PENALTY * 0.8
            continue

        # 4. 计算到达时间
        travel_time = dist / vehicle.speed * 60  # 转换为分钟
        arrival_time = v_time[v_id] + travel_time

        # 5. 更新状态
        v_pos[v_id] = task.location_node
        v_battery[v_id] -= energy_needed
        v_load[v_id] -= task.weight
        v_time[v_id] = arrival_time
        total_distance += dist

        # 6. 记录延迟
        if arrival_time > task.deadline:
            delay = arrival_time - task.deadline
            total_delay += delay
            task_status.append(f"delayed:{delay:.1f}")
        else:
            task_status.append("completed")

        completed += 1

    # 计算适应度
    if completed == 0:
        # 如果没有完成任务，基于惩罚项给出负值，确保有区分度
        fitness = -total_penalty - len(tasks) * 100
    else:
        # 基础奖励：完成任务数 * 基础奖励
        base_reward = completed * TASK_COMPLETION_BONUS

        # 惩罚项
        distance_penalty = total_distance * DISTANCE_PENALTY
        delay_penalty = total_delay * DELAY_PENALTY

        # 未完成任务惩罚
        uncompleted = len(tasks) - completed
        uncompleted_penalty = uncompleted * UNASSIGNED_PENALTY

        # 车辆使用效率奖励（使用更少的车辆完成任务更好）
        vehicle_used_ratio = len(v_used) / len(vehicle_dict)
        vehicle_efficiency_bonus = (1 - vehicle_used_ratio) * 1000 if completed > 0 else 0

        # 最终适应度
        fitness = (base_reward
                   - distance_penalty
                   - delay_penalty
                   - uncompleted_penalty
                   + vehicle_efficiency_bonus)

        # 确保适应度是正数且有区分度
        if fitness <= 0:
            fitness = completed * 100 + random.uniform(0, 10)

    return fitness, completed


def _decode_particle(
        solution: List[int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """
    解码粒子为实际分配（修复版）
    """
    task_assignments = []
    charging_assignments = []
    assigned_vehicles = set()
    assigned_tasks = set()

    # 复制车辆状态
    v_pos = {}
    v_battery = {}
    v_load = {}
    v_time = {}

    for v_id, v in vehicle_dict.items():
        v_pos[v_id] = v.current_position
        v_battery[v_id] = v.current_battery
        v_load[v_id] = v.current_load
        v_time[v_id] = current_time

    # 按顺序尝试分配任务
    for task_idx, task in enumerate(tasks):
        if task_idx >= len(solution):
            continue

        v_id = solution[task_idx]

        # 检查车辆是否可用
        if v_id not in vehicle_dict or v_id in assigned_vehicles:
            continue

        vehicle = vehicle_dict[v_id]

        # 检查可行性
        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf') or dist <= 0:
            continue

        if v_load[v_id] < task.weight:
            continue

        energy_needed = dist * vehicle.consumption_rate

        # 如果电量不足，尝试充电
        if v_battery[v_id] < energy_needed:
            # 找最近的充电站
            station_id, dist_to_station = graph.find_nearest_station(v_pos[v_id])

            if station_id and dist_to_station != float('inf'):
                # 检查能否到达充电站
                if v_battery[v_id] >= dist_to_station * vehicle.consumption_rate:
                    charging_assignments.append((vehicle, station_id))
                    assigned_vehicles.add(v_id)

                    # 更新状态（假设在充电站充满）
                    v_pos[v_id] = station_id
                    v_battery[v_id] = vehicle.max_battery
                    v_time[v_id] += dist_to_station / vehicle.speed * 60 + 30  # 30分钟充电时间
            continue

        # 可以分配任务
        task_assignments.append((vehicle, task))
        assigned_vehicles.add(v_id)
        assigned_tasks.add(task.id)

        # 更新状态
        v_pos[v_id] = task.location_node
        v_battery[v_id] -= energy_needed
        v_load[v_id] -= task.weight
        travel_time = dist / vehicle.speed * 60
        v_time[v_id] += travel_time

    return task_assignments, charging_assignments


def _calculate_diversity(particles: List[List[int]]) -> float:
    """
    计算种群多样性
    """
    if not particles:
        return 0.0

    n_particles = len(particles)
    n_tasks = len(particles[0])

    # 计算每个位置上的分布熵
    diversity = 0.0

    for task_idx in range(n_tasks):
        # 统计这个任务上不同车辆的选择次数
        counts = {}
        for particle in particles:
            val = particle[task_idx]
            counts[val] = counts.get(val, 0) + 1

        # 计算熵
        entropy = 0.0
        for count in counts.values():
            p = count / n_particles
            entropy -= p * math.log(p + 1e-10)

        diversity += entropy

    return diversity / n_tasks


def _mutate(particle: List[int], mutation_rate: float, n_vehicles: int) -> List[int]:
    """
    变异操作（增加多样性）
    """
    mutated = particle.copy()

    for i in range(len(mutated)):
        if random.random() < mutation_rate:
            mutated[i] = random.randint(0, n_vehicles - 1)

    return mutated
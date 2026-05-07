import random
import numpy as np
from typing import List, Tuple, Dict
from models.vehicle import Vehicle
from models.task import Task
from models.graph import CityGraph
from models.station import ChargingStation
import config

# Genetic Algorithm Parameters
POPULATION_SIZE = 30
GENERATIONS = 40
MUTATION_RATE = 0.2
CROSSOVER_RATE = 0.9
ELITE_SIZE = 3

# Reward/Penalty Coefficients
TASK_COMPLETION_BONUS = 5000.0
DISTANCE_PENALTY = config.COST_PER_KM  # 2.0
DELAY_PENALTY = config.DELAY_PENALTY_PER_MINUTE  # 5.0


def dispatch_genetic_algorithm(
        idle_vehicles: List[Vehicle],
        pending_tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """Stable version of genetic algorithm dispatcher"""
    if not idle_vehicles or not pending_tasks:
        return [], []

    print(f"\n[GA] Starting optimization: {len(pending_tasks)} tasks, {len(idle_vehicles)} vehicles")

    # Data preprocessing
    vehicle_ids = [v.id for v in idle_vehicles]
    vehicle_dict = {v.id: v for v in idle_vehicles}

    # Sort tasks by deadline (most urgent first)
    sorted_tasks = sorted(pending_tasks, key=lambda t: t.deadline)

    # Initialize population
    population = _init_population_safe(vehicle_ids, len(sorted_tasks))

    best_fitness = float('-inf')
    best_individual = None

    # Evolution loop
    for gen in range(GENERATIONS):
        fitnesses = []
        completed_counts = []

        for ind in population:
            fitness, completed = _evaluate_safe(
                ind, vehicle_dict, sorted_tasks, graph, current_time
            )
            fitnesses.append(fitness)
            completed_counts.append(completed)

        # Update best solution
        current_best = max(fitnesses)
        current_best_idx = np.argmax(fitnesses)

        if current_best > best_fitness:
            best_fitness = current_best
            best_individual = population[current_best_idx].copy()
            print(f"[GA] Generation {gen}: New best fitness={best_fitness:.2f}, completed {completed_counts[current_best_idx]} tasks")

        if gen % 10 == 0:
            avg_fitness = sum(fitnesses) / len(fitnesses) if fitnesses else 0
            avg_completed = sum(completed_counts) / len(completed_counts) if completed_counts else 0
            print(
                f"[GA] Generation {gen}: best={best_fitness:.2f}, avg_fit={avg_fitness:.2f}, avg_completed={avg_completed:.1f}")

        # Create next generation
        population = _next_generation_safe(
            population, fitnesses, vehicle_ids, len(sorted_tasks)
        )

    # Decode best individual
    if best_individual is None:
        best_individual = population[0]

    task_assignments, charging_assignments = _decode_safe(
        best_individual, vehicle_dict, sorted_tasks, graph, stations, current_time
    )

    print(f"[GA] Optimization complete: assigned {len(task_assignments)} tasks, {len(charging_assignments)} charging commands")

    return task_assignments, charging_assignments


def _init_population_safe(vehicle_ids: List[int], n_tasks: int) -> List[List[int]]:
    """Safe population initialization"""
    population = []

    if n_tasks == 0:
        return [[]]

    # Strategy 1: Round-robin assignment
    round_robin = []
    for i in range(n_tasks):
        round_robin.append(vehicle_ids[i % len(vehicle_ids)])
    population.append(round_robin)

    # Strategy 2-5: Random assignments
    for _ in range(POPULATION_SIZE - 1):
        individual = [random.choice(vehicle_ids) for _ in range(n_tasks)]
        population.append(individual)

    return population


def _evaluate_safe(
        individual: List[int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        current_time: float
) -> Tuple[float, int]:
    """
    Safe evaluation function
    Returns: (fitness, completed_count)
    """
    # Track vehicle states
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

    # Process each task in order
    for task_idx, task in enumerate(tasks):
        v_id = individual[task_idx]
        if v_id not in vehicle_dict:
            continue

        vehicle = vehicle_dict[v_id]

        # 1. Check load capacity
        if v_load[v_id] < task.weight:
            continue

        # 2. Calculate distance
        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf'):
            continue

        # 3. Check battery
        energy_needed = dist * vehicle.consumption_rate
        if v_battery[v_id] < energy_needed:
            continue

        # 4. Calculate arrival time
        travel_time = dist / vehicle.speed * 60
        arrival_time = v_time[v_id] + travel_time

        # 5. Update state
        v_pos[v_id] = task.location_node
        v_battery[v_id] -= energy_needed
        v_load[v_id] -= task.weight
        v_time[v_id] = arrival_time
        total_distance += dist

        # 6. Record delay
        if arrival_time > task.deadline:
            delay = arrival_time - task.deadline
            total_delay += delay

        completed += 1

    # Calculate fitness
    if completed == 0:
        # Small positive value when no tasks completed (avoid all zeros)
        fitness = 1.0
    else:
        fitness = (completed * TASK_COMPLETION_BONUS) - (total_distance * DISTANCE_PENALTY) - (
                    total_delay * DELAY_PENALTY)
        # Ensure positive fitness
        if fitness <= 0:
            fitness = completed * 100  # Minimum guarantee

    return fitness, completed


def _next_generation_safe(
        population: List[List[int]],
        fitnesses: List[float],
        vehicle_ids: List[int],
        n_tasks: int
) -> List[List[int]]:
    """Safe next generation creation"""
    new_population = []

    # Elitism
    if fitnesses:
        elite_indices = np.argsort(fitnesses)[-ELITE_SIZE:]
        for idx in elite_indices:
            new_population.append(population[idx].copy())

    # If all fitness values are the same (including all zeros), use uniform random selection
    if len(set(fitnesses)) <= 1:
        # Random parent selection
        while len(new_population) < POPULATION_SIZE:
            parent1 = random.choice(population)
            parent2 = random.choice(population)

            # Crossover
            if random.random() < CROSSOVER_RATE and n_tasks > 1:
                point = random.randint(1, n_tasks - 1)
                child = parent1[:point] + parent2[point:]
            else:
                child = parent1.copy()

            # Mutation
            if random.random() < MUTATION_RATE:
                idx = random.randint(0, n_tasks - 1)
                child[idx] = random.choice(vehicle_ids)

            new_population.append(child)
    else:
        # Normal selection based on fitness
        min_fit = min(fitnesses)
        if min_fit < 0:
            fitnesses = [f - min_fit + 1 for f in fitnesses]

        total_fit = sum(fitnesses)
        probs = [f / total_fit for f in fitnesses]

        while len(new_population) < POPULATION_SIZE:
            # Select parents
            parent1 = population[np.random.choice(len(population), p=probs)]
            parent2 = population[np.random.choice(len(population), p=probs)]

            # Crossover
            if random.random() < CROSSOVER_RATE and n_tasks > 1:
                point = random.randint(1, n_tasks - 1)
                child = parent1[:point] + parent2[point:]
            else:
                child = parent1.copy()

            # Mutation
            if random.random() < MUTATION_RATE:
                idx = random.randint(0, n_tasks - 1)
                child[idx] = random.choice(vehicle_ids)

            new_population.append(child)

    return new_population[:POPULATION_SIZE]


def _decode_safe(
        individual: List[int],
        vehicle_dict: Dict[int, Vehicle],
        tasks: List[Task],
        graph: CityGraph,
        stations: Dict[int, ChargingStation],
        current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    """Safe decoding of best individual"""
    task_assignments = []
    charging_assignments = []
    assigned = set()

    # Copy state
    v_pos = {}
    v_battery = {}
    v_load = {}

    for v_id, v in vehicle_dict.items():
        v_pos[v_id] = v.current_position
        v_battery[v_id] = v.current_battery
        v_load[v_id] = v.current_load

    # Try to assign tasks in order
    for task_idx, task in enumerate(tasks):
        v_id = individual[task_idx]
        if v_id not in vehicle_dict or v_id in assigned:
            continue

        vehicle = vehicle_dict[v_id]

        # Check feasibility
        dist = graph.get_distance(v_pos[v_id], task.location_node)
        if dist == float('inf'):
            continue

        if v_load[v_id] < task.weight:
            continue

        energy_needed = dist * vehicle.consumption_rate
        if v_battery[v_id] < energy_needed:
            # Needs charging
            station_id, _ = graph.find_nearest_station(v_pos[v_id])
            if station_id and v_id not in assigned:
                charging_assignments.append((vehicle, station_id))
                assigned.add(v_id)
            continue

        # Can assign task
        task_assignments.append((vehicle, task))
        assigned.add(v_id)

        # Update state
        v_pos[v_id] = task.location_node
        v_battery[v_id] -= energy_needed
        v_load[v_id] -= task.weight

    return task_assignments, charging_assignments
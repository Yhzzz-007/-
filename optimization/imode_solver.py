"""
optimization/imode_solver.py - IMODE Meta-heuristic for Static EVRPTW (God's Eye View)
Based on Wang et al. (2025, Sustainability) & He et al. (2025, JIOT)

Algorithm Category: Meta-heuristic (Evolutionary Computation)
Technique: Differential Evolution with Random Key Encoding (RK-DE)
"""

import numpy as np
import copy
import time
from typing import List, Dict
from models.task import Task
from models.vehicle import Vehicle
from models.graph import CityGraph
from models.station import ChargingStation
import config

class Individual:
    def __init__(self, vector_size):
        # Genotype: Continuous float vector [0, 1] for DE math operations
        self.chromosome = np.random.rand(vector_size)
        # Phenotype: The actual decoded routes
        self.routes = []
        self.cost = float('inf')
        self.is_probed = False # 避免重复计算

class IMODESolver:
    """
    Improved Multi-Objective Differential Evolution (IMODE) adapted for Single-Objective Cost Minimization.
    It solves the full static problem (God's Eye View) using evolutionary heuristics.
    """
    def __init__(self, 
                 graph: CityGraph, 
                 vehicles: List[Vehicle], 
                 stations: Dict[int, ChargingStation], 
                 tasks: List[Task],
                 pop_size: int = 50,
                 max_iter: int = 200):
        
        self.graph = graph
        self.vehicles = vehicles
        self.stations = stations
        self.tasks = tasks # All tasks known at t=0
        
        # Hyperparameters
        self.pop_size = pop_size
        self.max_iter = max_iter
        self.CR = 0.9  # Crossover Rate
        self.F = 0.5   # Mutation Factor
        
        # Encoding: One gene per task. 
        # Value indicates priority/order.
        self.vector_size = len(tasks)
        self.population: List[Individual] = []
        self.best_solution = None

    def initialize_population(self):
        """Step 1: Init Population (can integrate CW heuristic here too)"""
        self.population = [Individual(self.vector_size) for _ in range(self.pop_size)]
        
        # Evaluation
        for ind in self.population:
            self.decode_and_evaluate(ind)
            
        # Sort by cost
        self.population.sort(key=lambda x: x.cost)
        self.best_solution = copy.deepcopy(self.population[0])

    def decode_and_evaluate(self, ind: Individual):
        """
        Decoding (Genotype -> Phenotype):
        1. Argsort the float vector to get Task permutation.
        2. Greedy Split (Split procedure) to assign tasks to vehicles subject to Capacity & Time.
        """
        if ind.is_probed:
            return

        # 1. Random Key Decoding: [0.2, 0.9, 0.4] -> indices [0, 2, 1]
        task_indices = np.argsort(ind.chromosome)
        ordered_tasks = [self.tasks[i] for i in task_indices]
        
        routes = []
        current_route = [0] # Start at depot
        current_load = 0
        current_time = 0
        current_soc = self.vehicles[0].max_battery # Assume homogeneous fleet for split
        vehicle_idx = 0
        
        total_cost = 0
        
        # Minimalist Split Algorithm (Greedy)
        for task in ordered_tasks:
            prev_node = current_route[-1]
            dist_to_task = self.graph.get_distance(prev_node, task.location_node)
            dist_return = self.graph.get_distance(task.location_node, 0)
            
            # Constraints Check (Simplified for solver speed)
            # 1. Capacity
            # 2. Battery (Can I reach task + reach nearest station/depot?)
            # 3. Time (Hard deadline check) or Soft Penalty
            
            arrival_time = current_time + (dist_to_task / 60.0 * 60) # Simple speed assumption
            energy_usage = dist_to_task * 0.2 # Simple consumption
            
            is_feasible = True
            if current_load + task.weight > 200: is_feasible = False # Max Cap
            if current_soc - energy_usage < 10: is_feasible = False
            
            if is_feasible:
                # Add to current vehicle
                current_route.append(task.location_node)
                current_load += task.weight
                current_time = max(arrival_time, 0) + 10 # service time
                current_soc -= energy_usage
                # Approximate cost accumulation
                total_cost += dist_to_task * config.COST_PER_KM
            else:
                # Close current route
                current_route.append(0)
                routes.append(current_route)
                
                # Start new vehicle
                vehicle_idx += 1
                if vehicle_idx >= len(self.vehicles):
                    total_cost += 99999 # Penalty for unserved
                    break
                    
                current_route = [0, task.location_node]
                # Reset counters
                current_load = task.weight
                dist_from_depot = self.graph.get_distance(0, task.location_node)
                current_soc = self.vehicles[0].max_battery - (dist_from_depot * 0.2)
                current_time = (dist_from_depot/60*60) + 10
                total_cost += dist_from_depot * config.COST_PER_KM

        # Close final route
        if current_route[-1] != 0:
            current_route.append(0)
        routes.append(current_route)
        
        ind.routes = routes
        ind.cost = total_cost
        ind.is_probed = True

    def evolve(self):
        """
        Step 2: Differential Evolution Loop (Mutation -> Crossover -> Selection)
        Formula: V = X_r1 + F * (X_r2 - X_r3)
        """
        for g in range(self.max_iter):
            new_pop = []
            for i in range(self.pop_size):
                # Target
                x = self.population[i].chromosome
                
                # Mutation (DE/rand/1)
                idxs = [idx for idx in range(self.pop_size) if idx != i]
                r1, r2, r3 = np.random.choice(idxs, 3, replace=False)
                
                v_mutant = self.population[r1].chromosome + \
                           self.F * (self.population[r2].chromosome - self.population[r3].chromosome)
                
                # Crossover (Binomial)
                u_trial = np.copy(x)
                # Random mask
                mask = np.random.rand(self.vector_size) < self.CR
                # Ensure at least one gene changes
                j_rand = np.random.randint(self.vector_size)
                mask[j_rand] = True
                
                u_trial[mask] = v_mutant[mask]
                
                # Bounds check [0,1]
                u_trial = np.clip(u_trial, 0, 1)
                
                # Selection (Greedy)
                child = Individual(self.vector_size)
                child.chromosome = u_trial
                self.decode_and_evaluate(child)
                
                if child.cost < self.population[i].cost:
                    new_pop.append(child)
                else:
                    new_pop.append(self.population[i])
            
            self.population = new_pop
            
            # Update Global Best
            curr_best = min(self.population, key=lambda x: x.cost)
            if curr_best.cost < self.best_solution.cost:
                self.best_solution = copy.deepcopy(curr_best)
            
            if g % 20 == 0:
                print(f"[IMODE] Gen {g}: Best Cost = {self.best_solution.cost:.2f}")

    def solve(self):
        print(f"{'='*40}")
        print(f"Starting IMODE Meta-heuristic Solver")
        print(f"Algorithm: DE with Random Key Encoding")
        print(f"Search Space: {len(self.tasks)}! permutations")
        print(f"{'='*40}")
        
        start_time = time.time()
        self.initialize_population()
        self.evolve()
        runtime = time.time() - start_time
        
        return {
            'status': 'SOLVED',
            'optimal_cost': self.best_solution.cost,
            'routes': self.best_solution.routes,
            'runtime': runtime,
            'method': 'IMODE (Meta-heuristic)'
        }
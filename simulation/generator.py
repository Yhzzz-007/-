"""
generator.py - Random task generation
"""
import numpy as np
from typing import List
from models.task import Task
from models.graph import CityGraph
import config

class TaskGenerator:
    """Generates random delivery tasks following Poisson arrival process.
    """
    
    def __init__(self, 
                 graph: CityGraph,
                 generation_rate: float = None,
                 random_seed: int = None):
        """
        Initialize task generator.
        
        Args:
            graph: City graph for adding task locations
            generation_rate: Average tasks per time step (Poisson lambda)
            random_seed: Random seed for reproducibility
        """
        self.graph = graph
        self.generation_rate = generation_rate or config.TASK_GENERATION_RATE
        self.next_task_id = 1
        if random_seed is not None:
            np.random.seed(random_seed)
    
    def generate_tasks(self, current_time: float, time_step: float) -> List[Task]:
        """
        Generate random tasks for current time step.
        
        Uses Poisson distribution for number of tasks.
        
        Args:
            current_time: Current simulation time
            time_step: Duration of current time step
            
        Returns:
            List of newly generated tasks
        """
        # Number of tasks follows Poisson distribution
        expected_tasks = self.generation_rate * (time_step / config.TIME_STEP)
        num_tasks = np.random.poisson(expected_tasks)
        
        tasks = []
        for _ in range(num_tasks):
            task = self._create_random_task(current_time)
            tasks.append(task)
        
        return tasks
    
    def _create_random_task(self, current_time: float) -> Task:
        """Create a single random task."""
        # Random location
        x = np.random.uniform(0, self.graph.city_size)
        y = np.random.uniform(0, self.graph.city_size)
        
        # Add to graph
        location_node = self.graph.add_task_location(x, y)
        
        # Random weight
        weight = np.random.uniform(config.MIN_TASK_WEIGHT, config.MAX_TASK_WEIGHT)
        
        # Deadline
        deadline = current_time + config.TASK_DEADLINE_BUFFER + np.random.exponential(30)#原来是\np.random.exponential(30)  # Additional random buffer
        
        task = Task(
            task_id=self.next_task_id,
            generation_time=current_time,
            location_node=location_node,
            weight=weight,
            deadline=deadline,
            x=x,
            y=y
        )
        
        self.next_task_id += 1
        return task
    def generate_batch(self, num_tasks: int, start_time: float = 0,end_time: float = None) -> List[Task]:
        """
        Generate a batch of tasks with random generation times.
        
        Useful for Gurobi static optimization.
        
        Args:
            num_tasks: Number of tasks to generate
            start_time: Start of time window
            end_time: End of time window
            
        Returns:
            List of tasks
        """
        if end_time is None:
            end_time = config.SIMULATION_DURATION
        
        tasks = []
        for _ in range(num_tasks):
            gen_time = np.random.uniform(start_time, end_time)
            task = self._create_random_task(gen_time)
            tasks.append(task)
        
        # Sort by generation time
        tasks.sort(key=lambda t: t.generation_time)
        
        return tasks
    
    def reset(self):
        """Reset generator state."""
        self.next_task_id = 1
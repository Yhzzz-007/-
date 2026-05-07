"""
max_weight_first.py - Maximum Weight Task First dispatching strategy
"""
from typing import List, Dict, Tuple, Optional
from models.vehicle import Vehicle, VehicleStatus
from models.task import Task, TaskStatus
from models.graph import CityGraph
from models.station import ChargingStation
import config

def dispatch_max_weight_first(
    idle_vehicles: List[Vehicle],
    pending_tasks: List[Task],
    graph: CityGraph,
    stations: Dict[int, ChargingStation],
    current_time: float
) -> List[Tuple[Vehicle, Task]]:
    """
    Maximum Weight Task First dispatching strategy.
    
    Prioritize tasks by weight (descending), then find nearest available vehicle.
    
    Args:
        idle_vehicles: List of idle vehicles
        pending_tasks: List of pending tasks
        graph: City graph
        stations: Dictionary of charging stations
        current_time: Current simulation time
        
    Returns:
        List of (vehicle, task) assignment pairs
    """
    assignments = []
    assigned_vehicle_ids = set()
    assigned_task_ids = set()
    
    # Sort tasks by weight (descending)
    sorted_tasks = sorted(pending_tasks, key=lambda t: t.weight, reverse=True)
    
    for task in sorted_tasks:
        if task.id in assigned_task_ids:
            continue
            
        # Find nearest available vehicle that can carry this task
        best_vehicle = None
        min_distance = float('inf')
        
        for vehicle in idle_vehicles:
            if vehicle.id in assigned_vehicle_ids:
                continue
            if not vehicle.can_carry(task.weight):
                continue
            
            distance = graph.get_distance(vehicle.current_position, task.location_node)
            
            # Check battery constraint
            nearest_station, dist_to_station = graph.find_nearest_station(task.location_node)
            total_needed = distance + dist_to_station
            
            if not vehicle.has_enough_battery(total_needed):
                # Skip this vehicle for this task (needs charging)
                continue
            
            if distance < min_distance:
                min_distance = distance
                best_vehicle = vehicle
        
        if best_vehicle is None:
            # No suitable vehicle found, try to send one to charge
            for vehicle in idle_vehicles:
                if vehicle.id in assigned_vehicle_ids:
                    continue
                if vehicle.can_carry(task.weight):
                    # Send to charge
                    best_station = _find_best_charging_station(
                        vehicle, graph, stations, current_time
                    )
                    if best_station:
                        _assign_charging(vehicle, best_station, stations, graph, current_time)
                        assigned_vehicle_ids.add(vehicle.id)
                    break
            continue
        
        # Assign task
        _assign_task(best_vehicle, task, graph, current_time)
        assignments.append((best_vehicle, task))
        assigned_vehicle_ids.add(best_vehicle.id)
        assigned_task_ids.add(task.id)
    
    return assignments

def _find_best_charging_station(
    vehicle: Vehicle,
    graph: CityGraph,
    stations: Dict[int, ChargingStation],
    current_time: float
) -> Optional[int]:
    """Find the best charging station considering distance and queue."""
    best_station_node = None
    min_total_cost = float('inf')
    
    for station_node, station in stations.items():
        distance = graph.get_distance(vehicle.current_position, station_node)
        
        if not vehicle.has_enough_battery(distance):
            continue
        
        travel_time = graph.get_travel_time(vehicle.current_position, station_node)
        wait_time = station.get_waiting_time(current_time + travel_time)
        
        total_cost = travel_time + config.QUEUE_TIME_PENALTY_WEIGHT * wait_time
        
        if total_cost < min_total_cost:
            min_total_cost = total_cost
            best_station_node = station_node
    
    return best_station_node

def _assign_charging(
    vehicle: Vehicle,
    station_node: int,
    stations: Dict[int, ChargingStation],
    graph: CityGraph,
    current_time: float
):
    """Assign vehicle to charging station."""
    distance = graph.get_distance(vehicle.current_position, station_node)
    travel_time = graph.get_travel_time(vehicle.current_position, station_node)
    
    vehicle.status = VehicleStatus.EN_ROUTE_TO_STATION
    vehicle.target_node = station_node
    vehicle.remaining_distance = distance
    vehicle.remaining_time = travel_time
    vehicle.current_station_id = station_node
    vehicle.charging_target = vehicle.max_battery

def _assign_task(
    vehicle: Vehicle,
    task: Task,
    graph: CityGraph,
    current_time: float
):
    """Assign task to vehicle."""
    distance = graph.get_distance(vehicle.current_position, task.location_node)
    travel_time = graph.get_travel_time(vehicle.current_position, task.location_node)
    
    vehicle.status = VehicleStatus.EN_ROUTE_TO_TASK
    vehicle.target_node = task.location_node
    vehicle.remaining_distance = distance
    vehicle.remaining_time = travel_time
    vehicle.current_task = task
    vehicle.load_cargo(task.weight)
    
    task.assign(vehicle.id, current_time)

    """
    #如果出现问题，按照下面替换逻辑（就是引入论文逻辑
    
    """
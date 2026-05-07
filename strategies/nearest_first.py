
from typing import List, Dict, Tuple, Optional
from models.vehicle import Vehicle
from models.task import Task
from models.graph import CityGraph
from models.station import ChargingStation

def dispatch_nearest_first(
    idle_vehicles: List[Vehicle],
    pending_tasks: List[Task],
    graph: CityGraph,
    stations: Dict[int, ChargingStation],
    current_time: float
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, ChargingStation]]]:
    """
    NEAREST 策略 (已修复参数匹配问题 & 包含论文的前瞻性检查)
    """
    task_assignments = []
    charging_assignments = []
    assigned_task_ids = set()
    
    # 按照电量排序，优先处理低电量车
    sorted_vehicles = sorted(idle_vehicles, key=lambda v: v.current_battery)

    for vehicle in sorted_vehicles:
        # =========================================
        # 1. 紧急充电检查 (Emergency)
        # =========================================
        if vehicle.current_battery < vehicle.max_battery * 0.25:
            # 【修复点】这里即便忘了传 current_time，下面的函数也不会报错了
            _assign_charging(vehicle, graph, stations, charging_assignments, current_time)
            continue

        # =========================================
        # 2. 任务选择逻辑 (Feasibility Check)
        # =========================================
        best_task = None
        min_task_dist = float('inf')
        
        for task in pending_tasks:
            t_id = getattr(task, 'task_id', getattr(task, 'id', None))
            if t_id in assigned_task_ids:
                continue

            # 使用 vehicle.py 里的核心检查 (包含论文模型逻辑)
            if not vehicle.can_fulfill_mission(task, graph, stations):
                continue
            
            task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
            dist_to_task = graph.get_distance(vehicle.current_position, task_loc)
            
            # 过滤不可达
            if dist_to_task is None or dist_to_task == float('inf'):
                continue

            if dist_to_task < min_task_dist:
                min_task_dist = dist_to_task
                best_task = task
        
        # =========================================
        # 3. 决策执行
        # =========================================
        if best_task:
            task_assignments.append((vehicle, best_task))
            t_id = getattr(best_task, 'task_id', getattr(best_task, 'id', None))
            assigned_task_ids.add(t_id)
        else:
            # 如果没任务做，且电量不满，就去充电
            if vehicle.current_battery < vehicle.max_battery * 0.9:
                _assign_charging(vehicle, graph, stations, charging_assignments, current_time)

    return task_assignments, charging_assignments




def _assign_charging(
    vehicle: Vehicle, 
    graph: CityGraph, 
    stations: Dict[int, ChargingStation], 
    charging_assignments: List, 
    current_time: float = 0.0  # 默认值给 0.0 以防万一
):
    """
    【升级版】寻找最优充电站
    不再仅仅寻找“距离最近”，而是调用 vehicle.get_charging_cost 
    综合考虑【距离 + 排队等待时间 + 充电时长】
    """
    best_station = None
    min_cost = float('inf')
    
    # 1. 计算需要充多少电 (策略：目标充到 90%)
    # 假设 battery 单位是 Wh，这里转换为 kWh 传给 get_charging_cost
    target_battery = vehicle.max_battery * 0.9
    need_charge_wh = target_battery - vehicle.current_battery
    
    # 如果电量已经够多，就不需要充电了
    if need_charge_wh <= 0:
        return

    need_charge_kwh = need_charge_wh / 1000.0

    # 2. 遍历所有站点，寻找“综合成本”最低的
    for s in stations.values():
        try:
            # --- 核心改动：调用 Vehicle 新增的方法 ---
            # 这会返回考虑了排队时间的 cost
            cost, _ = vehicle.get_charging_cost(s, current_time, need_charge_kwh)
            
            # 检查是否可达
            dist = graph.get_distance(vehicle.current_position, s.node_id)
            if not vehicle.can_reach(dist):
               continue

            if cost < min_cost:
                min_cost = cost
                best_station = s
        except Exception:
            continue
            
    # 3. 执行分配
    if best_station:
        # --- 核心改动：预定时间槽 (Station 新增的方法) ---
        # 这告诉站点：“我大约 current_time + travel_time 到达，要充这么久”
        # 这样下一个被调度的车就能看到排队情况了
        dist = graph.get_distance(vehicle.current_position, best_station.node_id)
        travel_time = dist / vehicle.speed
        arrival_time = current_time + travel_time
        charge_time = need_charge_kwh / best_station.charging_rate
        
        # 锁定排队名额 (用于后续车辆判断)
        best_station.book_charging_slot(arrival_time, charge_time)
        
        charging_assignments.append((vehicle, best_station))



"""

"""
#nearest_first.py - Nearest Task First dispatching strategy
"""
#from typing import List, Dict, Optional, Tuple
#from models.vehicle import Vehicle, VehicleStatus
#from models.task import Task, TaskStatus
#from models.graph import CityGraph
#from models.station import ChargingStation
import config


"""
#strategies/nearest_first.py
"""
from typing import List, Dict, Tuple, Optional 

from models.vehicle import Vehicle
from models.task import Task
from models.graph import CityGraph
from models.station import ChargingStation
import config

# strategies/nearest_first.py
from typing import List, Dict, Tuple
from models.vehicle import Vehicle
from models.task import Task

def dispatch_nearest_first(idle_vehicles, pending_tasks, graph, stations, current_time):
    task_assignments = []
    charging_assignments = []
    assigned_task_ids = set()
    
    # 按电量排序，优先处理低电量车
    for vehicle in sorted(idle_vehicles, key=lambda v: v.current_battery):
        # --- 1. 紧急充电检查 ---
        if vehicle.current_battery < vehicle.max_battery * 0.25:
            _assign_charging(vehicle, graph, stations, charging_assignments)
            continue
            
        # --- 2. 找最近的可行任务 ---
        best_task = None
        min_dist = float('inf')
        
        for task in pending_tasks:
            t_id = getattr(task, 'task_id', getattr(task, 'id', None))
            if t_id in assigned_task_ids: continue
            
            # 计算距离 (用来做策略排序)
            task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
            d = graph.get_distance(vehicle.current_position, task_loc)
            
            if d == float('inf'): continue 
            
            # 【核心】调用统一的可行性检查 (包含论文约束)
            if d < min_dist and vehicle.can_fulfill_mission(task, graph, stations):
                min_dist = d
                best_task = task
        
        if best_task:
            task_assignments.append((vehicle, best_task))
            assigned_task_ids.add(getattr(best_task, 'task_id', getattr(best_task, 'id', None)))
        else:
            # 没任务且电量不满 -> 充电
            if vehicle.current_battery < vehicle.max_battery * 0.9:
                _assign_charging(vehicle, graph, stations, charging_assignments)
                
    return task_assignments, charging_assignments

def _assign_charging(vehicle, graph, stations, charging_assignments):
    best_s = None
    min_d = float('inf')
    for s in stations.values():
        d = graph.get_distance(vehicle.current_position, s.node_id)
        if d != float('inf') and d < min_d:
            min_d = d
            best_s = s
    if best_s: charging_assignments.append((vehicle, best_s))




        # --- 原逻辑 2: 检查电量 ---
        task_node = getattr(best_task, 'location_node', getattr(best_task, 'source_node', None))
        
        try:
            _, dist_to_station = graph.find_nearest_station(task_node)
        except AttributeError:
            dist_to_station = 10.0 
            
        total_distance_needed = min_distance + dist_to_station
        
        current_battery = getattr(vehicle, 'current_battery', getattr(vehicle, 'battery', 0))
        
        if current_battery < total_distance_needed:
            # --- 原逻辑 3: 电量不足 -> 找充电站 ---
            best_station = None
            min_station_dist = float('inf')
            
            for s in stations.values():
                # 【修复点2】这里原来是 vehicle.location_node，必须改成 veh_pos (即 current_position)
                d = graph.get_distance(veh_pos, s.node_id)
                if d < min_station_dist:
                    min_station_dist = d
                    best_station = s
            
            if best_station is not None:
                charging_assignments.append((vehicle, best_station))
            
            continue 
        
        # --- 原逻辑 4: 分配任务 ---
        task_assignments.append((vehicle, best_task))
        t_id = getattr(best_task, 'task_id', getattr(best_task, 'id', None))
        assigned_task_ids.add(t_id)
    
    # 【修复点3】修正变量名拼写错误 (去掉最后的 s)
    return task_assignments, charging_assignments

'''






















def dispatch_nearest_first1(
    idle_vehicles: List[Vehicle],
    pending_tasks: List[Task],
    graph: CityGraph,
    stations: Dict[int, ChargingStation],
    current_time: float
) -> List[Tuple[Vehicle, Task]]:
    """
'''
    Nearest Task First dispatching strategy.
    
    For each idle vehicle, find and assign the closest pending task.
    Check battery constraints before assignment.
    
    Args:
        idle_vehicles: List of idle vehicles
        pending_tasks: List of pending tasks
        graph: City graph
        stations: Dictionary of charging stations (node_id -> station)
        current_time: Current simulation time
        
    Returns:
        List of (vehicle, task) assignment pairs
        '''
"""
    assignments = []
    assigned_task_ids = set()
    
    for vehicle in idle_vehicles:
        if not pending_tasks:
            break
            
        # Find nearest unassigned pending task
        best_task = None
        min_distance = float('inf')
        
        for task in pending_tasks:
            if task.id in assigned_task_ids:
                continue
            if not vehicle.can_carry(task.weight):
                continue
                
            distance = graph.get_distance(vehicle.current_position, task.location_node)
            
            if distance < min_distance:
                min_distance = distance
                best_task = task
        
        if best_task is None:
            continue
        
        # Check battery - need enough to reach task and then nearest station
        nearest_station_from_task, dist_to_station = graph.find_nearest_station(best_task.location_node)
        total_distance_needed = min_distance + dist_to_station
        
        if not vehicle.has_enough_battery(total_distance_needed):
            # Need to charge first - find best station
            best_station = _find_best_charging_station(
                vehicle, graph, stations, current_time
            )
            
            if best_station is not None:
                # Route to charging station first
                _assign_charging(vehicle, best_station, stations, graph, current_time)
            continue
        
        # Assign task to vehicle
        _assign_task(vehicle, best_task, graph, current_time)
        assignments.append((vehicle, best_task))
        assigned_task_ids.add(best_task.id)
    
    return assignments

def _find_best_charging_station(
    vehicle: Vehicle,
    graph: CityGraph,
    stations: Dict[int, ChargingStation],
    current_time: float
) -> Optional[int]:
    """
'''
    Find the best charging station considering distance and queue.
    
    Returns:
        Node ID of best station, or None if none reachable
    """
    best_station_node = None
    min_total_cost = float('inf')
    
    for station_node, station in stations.items():
        distance = graph.get_distance(vehicle.current_position, station_node)
        
        # Check if reachable with current battery
        if not vehicle.has_enough_battery(distance):
            continue
        
        travel_time = graph.get_travel_time(vehicle.current_position, station_node)
        wait_time = station.get_waiting_time(current_time + travel_time)
        
        # Total cost = travel time + weighted queue time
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
    """Assign vehicle to go charging at a station."""
    distance = graph.get_distance(vehicle.current_position, station_node)
    travel_time = graph.get_travel_time(vehicle.current_position, station_node)
    
    vehicle.status = VehicleStatus.EN_ROUTE_TO_STATION
    vehicle.target_node = station_node
    vehicle.remaining_distance = distance
    vehicle.remaining_time = travel_time
    vehicle.current_station_id = station_node
    vehicle.charging_target = vehicle.max_battery  # Charge to full

def _assign_task(
    vehicle: Vehicle,
    task: Task,
    graph: CityGraph,
    current_time: float
):
    """Assign a task to a vehicle."""
    distance = graph.get_distance(vehicle.current_position, task.location_node)
    travel_time = graph.get_travel_time(vehicle.current_position, task.location_node)
    
    vehicle.status = VehicleStatus.EN_ROUTE_TO_TASK
    vehicle.target_node = task.location_node
    vehicle.remaining_distance = distance
    vehicle.remaining_time = travel_time
    vehicle.current_task = task
    vehicle.load_cargo(task.weight)
    task.assign(vehicle.id, current_time)
    '''
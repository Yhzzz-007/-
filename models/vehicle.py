"""
vehicle.py - Electric Vehicle class
"""
from typing import List, Optional, TYPE_CHECKING,Tuple
from enum import Enum
import config
if TYPE_CHECKING:
    from .task import Task

class VehicleStatus(Enum):
    IDLE = "IDLE"
    EN_ROUTE_TO_TASK = "EN_ROUTE_TO_TASK"
    EN_ROUTE_TO_STATION = "EN_ROUTE_TO_STATION"
    CHARGING = "CHARGING"
    DELIVERING = "DELIVERING"
    RETURNING = "RETURNING"
 
class Vehicle:
    """
    Electric Vehicle with battery and capacity constraints.
    """
    
    def __init__(self, 
                 vehicle_id: int,
                 max_battery: float = 60.0,
                 max_capacity: float = 500.0,
                 consumption_rate: float = 0.2,
                 speed: float = 40.0):
        """
        Initialize vehicle.
        
        Args:
            vehicle_id: Unique identifier
            max_battery: Maximum battery capacity (kWh)
            max_capacity: Maximum cargo capacity (kg)
            consumption_rate: Energy consumption per km (kWh/km)
            speed: Average speed (km/h)
        """
        self.id = vehicle_id
        self.max_battery = max_battery
        self.current_battery = max_battery
        self.max_capacity = max_capacity
        self.current_load = self.max_capacity 
        self.consumption_rate = consumption_rate
        self.speed = speed
        self.has_activated = False
                # @@@ 新增：Engine 引用占位符，用于访问全局状态 (需由 engine 在初始化时注入) @@@
        self.engine = None
        # @@@ 新增结束 @@@

        # State
        self.current_position = 0  # Node ID (0 = Depot)
        self.status = VehicleStatus.IDLE
        self.assigned_tasks: List['Task'] = []  # Queue of assigned tasks
        self.current_task: Optional['Task'] = None
        # Movement tracking
        self.target_node: Optional[int] = None
        self.remaining_distance: float = 0.0
        self.remaining_time: float = 0.0
        
        # Statistics
        self.total_distance_traveled: float = 0.0
        self.total_energy_consumed: float = 0.0
        self.total_energy_charged: float = 0.0
        self.completed_tasks: int = 0
        # Charging state
        self.charging_target: float = 0.0  # Target battery level when charging
        self.current_station_id: Optional[int] = None
    
    def can_carry(self, weight: float) -> bool:
        """Check if vehicle can carry additional weight."""
        return (self.current_load + weight) <= self.max_capacity
    
    def get_available_capacity(self) -> float:
        """Get remaining cargo capacity."""
        return self.max_capacity - self.current_load
    
    def has_enough_battery(self, distance: float) -> bool:
        """Check if vehicle has enough battery for given distance."""
        required_energy = distance * self.consumption_rate
        return self.current_battery >= required_energy
    
    def get_range(self) -> float:
        """Get maximum distance vehicle can travel with current battery."""
        return self.current_battery / self.consumption_rate
    
    def consume_battery(self, distance: float) -> float:
        """
        Consume battery for traveling a distance.
        
        Returns:
            Actual energy consumed
        """
        energy = distance * self.consumption_rate
        actual_consumed = min(energy, self.current_battery)
        self.current_battery -= actual_consumed
        self.total_energy_consumed += actual_consumed
        return actual_consumed
    
    def charge(self, amount: float) -> float:
        """
        Charge the battery.
        
        Args:
            amount: Energy to add (kWh)
            
        Returns:
            Actual amount charged
        """
        space_available = self.max_battery - self.current_battery
        actual_charged = min(amount, space_available)
        self.current_battery += actual_charged
        self.total_energy_charged += actual_charged
        return actual_charged
    
    def load_cargo(self, weight: float) -> bool:
        """
        Load cargo onto vehicle.
        
        Returns:
            True if successful, False if exceeds capacity
        """
        if self.can_carry(weight):
            self.current_load += weight
            return True
        return False
    
    def unload_cargo(self, weight: float) -> float:
        """
        Unload cargo from vehicle.
        
        Returns:
            Actual weight unloaded
        """
        actual_unloaded = min(weight, self.current_load)
        self.current_load -= actual_unloaded
        return actual_unloaded
    
    def assign_task(self, task: 'Task'):
        """Add task to vehicle's queue."""
        self.assigned_tasks.append(task)
        task.assigned_vehicle = self.id
        task.status = "ASSIGNED"
    
    def start_moving_to(self, target_node: int, distance: float, travel_time: float):
        """Start moving towards a target node."""
        self.target_node = target_node
        self.remaining_distance = distance
        self.remaining_time = travel_time
    
    def is_idle(self) -> bool:
        """Check if vehicle is idle and available for new tasks."""
        return self.status == VehicleStatus.IDLE
    
    def is_busy(self) -> bool:
        """Check if vehicle is currently busy."""
        return self.status != VehicleStatus.IDLE
    
    def get_battery_percentage(self) -> float:
        """Get battery level as percentage."""
        return (self.current_battery / self.max_battery) * 100
    
    def reset_for_new_simulation(self):
        """Reset vehicle state for new simulation run."""
        self.current_battery = self.max_battery
        self.current_load = self.max_capacity 
        self.current_position = 0
        self.status = VehicleStatus.IDLE
        self.assigned_tasks = []
        self.current_task = None
        self.target_node = None
        self.remaining_distance = 0.0
        self.remaining_time = 0.0
        self.total_distance_traveled = 0.0
        self.total_energy_consumed = 0.0
        self.total_energy_charged = 0.0
        self.completed_tasks = 0
        self.charging_target = 0.0
        self.current_station_id = None
    
    def __repr__(self):
        return (f"Vehicle(id={self.id}, pos={self.current_position}, "
                f"battery={self.current_battery:.1f}/{self.max_battery}, "
                f"load={self.current_load:.1f}/{self.max_capacity}, "
                f"status={self.status.value})")
    # models/vehicle.py

    def can_fulfill_mission(self, task, graph, stations):
         # 1. 载重硬约束 (Hard Constraint)
        # 如果是“即时配送”，车上货不够是绝对不行的，除非策略层插入了“回库”动作
        if task.weight > self.current_load:
            # 这里的 False 意味着“不能直接从当前位置去送”
            # 策略层看到 False 后，应尝试规划：当前 -> 仓库 -> 任务 是否可行
            return False 
        """
         更新后的可行性检查：
        1. 载重检查：当前货够不够？(不够的话策略层会安排回库，但直接送是不行的)
        2. 电量检查：(原有逻辑)
        核心可行性检查 (基于 Verma 2018 论文逻辑)
        判定逻辑：
        1. 当前位置 -> 任务点 (距离 d1)
        2. 任务点 -> 最近充电站 (距离 d2)
        3. 总需求 = (d1 + d2) * 安全系数
        4. 当前电量 >= 总需求 才能接单
        """
        # 1. 计算去任务点的距离
        task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
        dist_to_task = graph.get_distance(self.current_position, task_loc)
        
        # 防止 nan 的第一道防线：不可达直接 False
        if dist_to_task is None or dist_to_task == float('inf'):
            return False

        # 2. 计算任务点到最近充电站的距离 (Look-Ahead)
        min_dist_to_station = float('inf')
        for s in stations.values():
            d = graph.get_distance(task_loc, s.node_id)
            if d < min_dist_to_station:
                min_dist_to_station = d
        
        # 防止 nan 的第二道防线：任务点是死地
        if min_dist_to_station == float('inf'):
            return False

        # 3. 计算总能量需求 (带 10% 安全冗余)
        total_needed = (dist_to_task + min_dist_to_station) * 1.1

        # 4. 载重检查 (如果有的话)
        if hasattr(self, 'max_weight'):
             if task.weight > self.max_weight:
                 return False

        # 5. 最终判定
        return self.current_battery >= total_needed
    




    def get_charging_cost(self, 
                          graph,  # 🔴 新增参数：必须传入 CityGraph 实例
                          station: 'ChargingStation', 
                        current_time: float,
                        required_charge_kwh: float) -> Tuple[float, float]:
        """
        计算在指定充电站补能的综合成本与总耗时，供调度策略使用。
        
        Args:
            station: 目标充电站
            current_time: 当前仿真时间（分钟）
            required_charge_kwh: 需补充的电量（kWh）
            
        Returns:
            (total_cost, total_time): 
                - total_cost: 距离 + α * 等待时间（单位等价于距离）
                - total_time: 总耗时（分钟）
        """
        # 1. 行驶距离与时间
        dist = graph.get_distance(self.current_position, station.node_id)
        travel_time = dist / self.speed  # 分钟

        arrival_time = current_time + travel_time
        
        # 2. 等待时间（由 station 提供）
        wait_time = station.get_waiting_time(arrival_time)
        
        # 3. 充电时间
        #charge_time = required_charge_kwh / station.charging_rate  # 分钟
                # 🔴 新增：根据站点类型决定服务时间与成本
        # 注意：此处完全复用 station 的 get_service_time() 和 get_service_cost() 接口
        # 原有 charge_time 计算被替换为 service_time
        if hasattr(station, 'get_service_time'):
            service_time = station.get_service_time(required_charge_kwh)
        else:
            # 兼容旧版（无 BSS 支持时）
            service_time = required_charge_kwh / station.charging_rate  # 分钟





        # 4. 总耗时
        total_time = travel_time + wait_time + service_time#charge_time
        
        # 5. 综合成本：距离 + α * 等待时间（α=5 为可调参数，建议后续移至 config.py）
        alpha = 5.0
        total_cost = dist + alpha * wait_time * self.speed  # 单位统一为 distance-equivalent
        

        # 🔴 新增：额外加入“补能金钱成本”的等价距离转换（核心论文思想）
        # 将金钱成本按 COST_PER_KM 折算为“等效距离”，使优化目标统一为最小化 total_distance_equivalent
        if hasattr(station, 'get_service_cost'):
            money_cost = station.get_service_cost(required_charge_kwh)
            # 将金钱折算为距离：money_cost / COST_PER_KM
            #cost_per_km = getattr(config, 'COST_PER_KM', 2.0)
            equivalent_dist_from_money = money_cost / config.COST_PER_KM
            total_cost += equivalent_dist_from_money
        # 否则维持原逻辑（向后兼容）


        return total_cost, total_time
    
    #回仓填充货物

    def refill_cargo(self):
        """
        [新功能] 在仓库补货：瞬间填满
        仅当 vehicle.current_position == 0 时由 Engine 调用
        """
        self.current_load = self.max_capacity
        print(f"Vehicle {self.id} refilled to max capacity: {self.max_capacity}kg")

    # @@@ 新增辅助方法：估算到达时间，供 calculate_insertion_cost 用来做同步计算 @@@
    def _estimate_arrival_time(self, vehicle: 'Vehicle', task: 'Task', graph) -> float:
        """
        [协同调度辅助] 估算某辆车到达某任务的相对耗时
        """
        task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
        dist = graph.get_distance(vehicle.current_position, task_loc)
        speed = getattr(vehicle, 'speed', 1.0)
        return dist / speed if speed > 0 else float('inf')
    # @@@ 新增结束 @@@

    # 请添加到 Vehicle 类中
    def calculate_insertion_cost(self, task, graph) -> float:
        """
        [核心算法支撑] 动态需求插入成本计算
        返回: Cost (float). 如果不可行返回 infinity.
        
        逻辑包括：
        1. 车辆启用固定成本 (Fixed Cost) -> 对应双目标优化中的“减少车辆数”
        2. 行驶距离成本 (Variable Cost)
        3. 回库惩罚 (Detour Penalty) -> 如果货不够需要回库
        """
        cost = 0.0
        
        # --- 目标 2: 减少车辆使用 ---
        # 如果我是新车（还在仓库且没动过），启用我的代价极高
        if not self.has_activated and self.current_position == 0:
            cost += 5000.0  # 巨大的固定成本，迫使算法优先用旧车
            
        task_loc = getattr(task, 'location_node', getattr(task, 'source_node', None))
        
        # --- 情况 A: 货够，直接去 ---
        if self.current_load >= task.weight:
            dist = graph.get_distance(self.current_position, task_loc)
            cost += dist
            
            # 电量预检
            if not self.has_enough_battery(dist):
                return float('inf')
                
        # --- 情况 B: 货不够，需要 [当前->仓库->任务] ---
        else:
            dist_to_depot = graph.get_distance(self.current_position, 0)
            dist_depot_to_task = graph.get_distance(0, task_loc)
            
            total_dist = dist_to_depot + dist_depot_to_task
            
            # 此路径的成本 (距离 + 额外的折腾惩罚)
            cost += total_dist * 1.2 
            
            # 电量预检 (这就要求电量非常充足)
            if not self.has_enough_battery(total_dist):
                return float('inf')
             # @@@ 新增：协同任务时间窗同步惩罚 (Soft Constraint) @@@
        # 如果这是影子任务，并且当前 Vehicle 已绑定 engine (能访问全局分配)
        if hasattr(task, 'parent_id') and task.parent_id and getattr(self, 'engine', None):
            # 获取当前上下文中的所有分配 (列表中的元素为 (Vehicle, Task))
            # 由 engine.get_current_assignments() 提供
            current_assignments = self.engine.get_current_assignments()
            
            sibling_arrival_times = []
            for v_assigned, t_assigned in current_assignments:
                # 寻找同一父任务的其他影子任务 (排除自身)
                if t_assigned.parent_id == task.parent_id and t_assigned.id != task.id:
                    # 估算兄弟任务的到达耗时
                    t_arrival = self._estimate_arrival_time(v_assigned, t_assigned, graph)
                    sibling_arrival_times.append(t_arrival)
            
            # 如果存在已分配的兄弟任务，则计算时间差惩罚
            if sibling_arrival_times:
                # 1. 计算我的预计到达耗时
                my_arrival = self._estimate_arrival_time(self, task, graph)
                # 2. 计算兄弟们的平均到达耗时
                avg_arrival = sum(sibling_arrival_times) / len(sibling_arrival_times)
                # 3. 计算同步惩罚 (绝对差值 * 系数)
                # 系数可从 config 获取，建议值为 20.0
                penalty_rate = getattr(config, 'SYNCHRONIZATION_PENALTY_RATE', 20.0)
                cost += abs(my_arrival - avg_arrival) * penalty_rate
        # @@@ 新增结束 @@@

        return cost


"""
station.py - Charging Station class with queue management
"""
from typing import List, Tuple, Optional, TYPE_CHECKING
import heapq
import config
from enum import Enum
from .vehicle import VehicleStatus
# 引入 Vehicle 以便类型检查
if TYPE_CHECKING:
    from .vehicle import Vehicle


class StationType(Enum):
    RS = "RECHARGING"  # 充电模式 (按电量限时)
    BSS = "SWAPPING"   # 换电模式 (固定限时)


class ChargingStation:
    """
    Charging station with multiple slots and queue management.
    """
    
    def __init__(self,
                 station_id: int,
                 node_id: int,
                 station_type: StationType = StationType.RS,
                 charging_rate: float = config.DEFAULT_CHARGING_RATE,
                 num_slots: int = config.DEFAULT_NUM_SLOTS):


  
        """
        Initialize charging station.
        
        Args:
            station_id: Unique identifier for the station
            node_id: Node ID in the city graph
            charging_rate: Charging speed in kWh per minute
            num_slots: Number of charging slots
        """
        self.id = station_id
        self.node_id = node_id
        self.type = station_type  # 🔴 新增：站点类型
        self.charging_rate = charging_rate
        self.num_slots = num_slots

        # 正在补能的车辆列表：(finish_time, vehicle对象, 补电量)
        # Queue: list of (finish_time, vehicle_id) -> 这里其实用不到显式的 queue 列表，因为全都在 charging_vehicles 里排时间
        self.queue: List[Tuple[float, int]] = []
        
        # Currently charging vehicles
        # 修改：存储元组结构改为 (finish_time, vehicle_obj, charge_amount)
        # 这样我们才能在完成时给车充电
        self.charging_vehicles: List[Tuple[float, 'Vehicle', float]] = []  
        
        # Statistics
        self.total_vehicles_served: int = 0
        self.total_energy_dispensed: float = 0.0


    def get_service_time(self, charge_amount: float) -> float:
        """根据站点类型计算服务耗时"""
        if self.type == StationType.BSS:
            return config.SWAP_TIME_FIXED  # 换电：固定时间
        else:
            return charge_amount / self.charging_rate  # 充电：时间 = 电量 / 速率
    def get_service_cost(self, charge_amount: float) -> float:
        """根据站点类型计算服务费用"""
        if self.type == StationType.BSS:
            return config.SWAP_COST_FIXED  # 换电：固定高价
        else:
            return charge_amount * config.CHARGING_COST_PER_KWH  # 充电：按量计费







    def get_waiting_time(self, current_time: float) -> float:
        """
        Get estimated waiting time for a new vehicle.
        
        Args:
            current_time: Current simulation time
            
        Returns:
            Estimated wait time in minutes
        """
        # Clean up finished charging sessions
        self._update_status(current_time)
        
        # If slots available, no waiting
        if len(self.charging_vehicles) < self.num_slots:
            return 0.0
        # 如果插槽已满，需等待最早的一辆车离开
        # Otherwise, wait for the earliest slot to free up
        if self.charging_vehicles:
            # 修改：item[0] 是 finish_time
            earliest_finish = min(item[0] for item in self.charging_vehicles)
            return max(0, earliest_finish - current_time)
        
        return 0.0
    
    def get_total_time(self, current_time: float, charge_amount: float) -> float:
        """
        Get total time including waiting and charging.
        
        Args:
            current_time: Current simulation time
            charge_amount: Amount to charge in kWh
            
        Returns:
            Total time in minutes
        """
        wait_time = self.get_waiting_time(current_time)
        charge_time = charge_amount / self.charging_rate
        return wait_time + charge_time
    
    # 🔴 关键修改：参数改为接收 vehicle 对象
    def add_vehicle(self, vehicle: 'Vehicle', charge_amount: float, current_time: float) -> Tuple[float, float]:
        """
        Add vehicle to charging queue.
        
        Args:
            vehicle: Vehicle object to charge (CHANGED from id to object)
            charge_amount: Amount to charge in kWh
            current_time: Current simulation time
            
        Returns:
            Tuple of (start_time, finish_time)
        """
        self._update_status(current_time)
        
        charge_duration = self.get_service_time(charge_amount)#charge_amount / self.charging_rate
        
        # Determine start time
        # 2. 计算排队开始时间
        wait_time = self.get_waiting_time(current_time)
        start_time = current_time + wait_time
    
        '''
        if len(self.charging_vehicles) < self.num_slots:
            start_time = current_time
        else:
            # Wait for earliest slot
            # 修改：获取第0个元素作为时间
            earliest_finish = min(item[0] for item in self.charging_vehicles)
            start_time = earliest_finish
        '''
        finish_time = start_time + charge_duration
        
        # Add to charging list，记录
        # 🔴 修改：存入 (finish_time, vehicle, charge_amount)
        self.charging_vehicles.append((finish_time, vehicle, charge_amount))
        
        # Update statistics
        self.total_vehicles_served += 1
        self.total_energy_dispensed += charge_amount
        
        return start_time, finish_time
    
    def remove_vehicle(self, vehicle_id: int, current_time: float):
        """Remove vehicle from charging (when done or cancelled)."""
        self._update_status(current_time)
        # 修改：item[1] 是 vehicle 对象，比较它的 id
        self.charging_vehicles = [item for item in self.charging_vehicles if item[1].id != vehicle_id]

    def _update_status(self, current_time: float):
        """Remove finished charging sessions and CHARGE the vehicles."""
        
        # 1. 找出已完成的车辆
        finished_items = [item for item in self.charging_vehicles if item[0] <= current_time]
        
        # 2. 结算电量 (这是修复 Cost 为 0 的关键！)
        for item in finished_items:
            # 解包：finish_time, vehicle, amount
            if len(item) == 3:
                finish_time, vehicle, amount = item
                # 调用车辆的 charge 方法，触发 total_charged_energy 计数
                # 无论 RS 还是 BSS，逻辑上都是把预定的 amount 加回到 vehicle
                    # 对于 BSS，这个 amount 在 add_vehicle 时就是 vehicle.max_battery - vehicle.current_battery
                if hasattr(vehicle, 'charge'):
                    vehicle.charge(amount)
        
        # --- 核心逻辑：状态重置 ---
                # 当车充完电后，状态必须变回 IDLE，否则 Engine 会一直认为它在站里
                if vehicle.status == VehicleStatus.CHARGING:
                    vehicle.status = VehicleStatus.IDLE
                    vehicle.current_station_id = None
                
                # 统计站点总发出的电量（用于后期评价站点负荷）
                self.total_energy_dispensed += amount


        # 3. 列表中只保留还在充的
        self.charging_vehicles = [item for item in self.charging_vehicles 
                                   if item[0] > current_time]
    
    def get_queue_length(self, current_time: float) -> int:
        """Get number of vehicles currently in queue or charging."""
        self._update_status(current_time)
        return len(self.charging_vehicles)
    
    def is_available(self, current_time: float) -> bool:
        """Check if station has available slots."""
        self._update_status(current_time)
        return len(self.charging_vehicles) < self.num_slots
    
    def get_load_factor(self, current_time: float) -> float:
        """Get station load as percentage of capacity."""
        self._update_status(current_time)
        return len(self.charging_vehicles) / self.num_slots
    
    def reset(self):
        """Reset station for new simulation."""
        self.queue = []
        self.charging_vehicles = []
        self.total_vehicles_served = 0
        self.total_energy_dispensed = 0.0
    
    def __repr__(self):
        return (f"ChargingStation(id={self.id}, node={self.node_id}, "
                f"rate={self.charging_rate}kWh/min, slots={self.num_slots}, "
                f"queue={len(self.charging_vehicles)})")
    
    def book_charging_slot(self, arrival_time: float, charge_duration: float) -> Tuple[float, float]:
        """
        预定充电桩，返回 (start_time, finish_time)，**不实际添加车辆**，仅用于调度阶段的可行性预估。
        与 add_vehicle 的区别：此方法仅用于决策（不修改状态），add_vehicle 用于执行（修改状态）。
        
        Args:
            arrival_time: 车辆预计到达时间
            charge_duration: 所需充电时长（分钟）
            
        Returns:
            (start_time, finish_time) — 开始充电时间和完成时间
        """
        # Step 1: 清理已结束的充电任务（保持与 add_vehicle 逻辑一致）
        self._update_status(arrival_time)
        
        # Step 2: 计算最早可用时间
        if len(self.charging_vehicles) < self.num_slots:
            start_time = arrival_time
        else:
            # 修改：无论元组长度是多少，第0个元素总是 finish_time
            earliest_finish = min(item[0] for item in self.charging_vehicles)
            start_time = max(arrival_time, earliest_finish)
        
        finish_time = start_time + charge_duration
        return start_time, finish_time

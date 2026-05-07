#fleet_model.py
import random
import numpy as np
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field

# ====================  车辆参数配置 ====================

# 车队规模 (留空，由主程序定义)
# CAR_NUM = 10 

# 电池容量范围 (kWh)
BATTERY_CAPACITY_MIN = 60.0
BATTERY_CAPACITY_MAX = 100.0

# 百公里耗电量范围 (kWh/100km)
ENERGY_CONSUMPTION_MIN = 10.0
ENERGY_CONSUMPTION_MAX = 20.0

# 载重上限 (kg) - 假设统一或可随机，这里设为统一或范围
CARGO_CAPACITY_MIN = 500.0
CARGO_CAPACITY_MAX = 1000.0

@dataclass
class ElectricVehicle:
    """
    电动车辆类
    包含固定属性 (初始化后不变) 和 动态状态 (随任务变化)
    """
    vehicle_id: int
    
    # ---  固定属性 (初始化后不变) ---
    battery_capacity: float       # 电池总容量 (kWh), e.g., 80.0
    energy_consumption: float     # 百公里耗电 (kWh/100km), e.g., 15.0
    max_cargo_weight: float       # 最大载重 (kg), e.g., 800.0
    
    # ---  动态状态 (随运行变化) ---
    current_soc: float = 0.0      # 当前电量 (kWh), 初始化为满电
    current_cargo: float = 0.0    # 当前载重 (kg), 初始化为 0
    current_location_id: int = 0  # 当前所在节点 ID (默认在 Depot=0)
    is_available: bool = True     # 是否空闲 (可接受新任务)
    
    # 统计信息
    total_distance: float = 0.0   # 累计行驶距离 (km)
    total_cost: float = 0.0       # 累计花费 (元)
    completed_tasks: int = 0      # 完成任务数

    def __post_init__(self):
        """初始化完成后，自动将电量设为满电"""
        self.current_soc = self.battery_capacity
        self.current_cargo = 0.0
        self.current_location_id = 0 # 默认在仓库
        self.is_available = True

    def get_soc_percentage(self) -> float:
        """获取电量百分比 (0.0 - 1.0)"""
        return self.current_soc / self.battery_capacity

    def can_carry(self, weight: float) -> bool:
        """判断是否能装载指定重量的货物"""
        return (self.current_cargo + weight) <= self.max_cargo_weight

    def can_reach(self, distance_km: float, safety_buffer: float = 0.1) -> bool:
        """
        判断当前电量是否能行驶指定距离
        safety_buffer: 安全缓冲系数 (默认保留 10% 电量)
        """
        required_energy = (distance_km / 100.0) * self.energy_consumption
        available_energy = self.current_soc * (1 - safety_buffer)
        return available_energy >= required_energy

    def consume_energy(self, distance_km: float):
        """行驶指定距离，消耗电量"""
        required_energy = (distance_km / 100.0) * self.energy_consumption
        if required_energy > self.current_soc:
            # 理论上不应发生，除非算法允许抛锚
            self.current_soc = 0.0
            raise ValueError(f"Vehicle {self.vehicle_id} ran out of battery! Needed: {required_energy}, Had: {self.current_soc}")
        
        self.current_soc -= required_energy
        self.total_distance += distance_km

    def load_cargo(self, weight: float):
        """装货"""
        if not self.can_carry(weight):
            raise ValueError(f"Vehicle {self.vehicle_id} overload! Current: {self.current_cargo}, Add: {weight}, Max: {self.max_cargo_weight}")
        self.current_cargo += weight

    def unload_cargo(self, weight: float):
        """卸货"""
        if weight > self.current_cargo:
            # 允许全部卸完，但不能卸负数
            weight = self.current_cargo
        self.current_cargo -= weight

    def charge(self, amount: float):
        """充电"""
        self.current_soc = min(self.current_soc + amount, self.battery_capacity)

    def reset_to_depot(self):
        """重置车辆状态回仓库 (用于新一轮仿真或维护后)"""
        self.current_location_id = 0
        self.current_cargo = 0.0
        self.is_available = True
        # 注意：电量通常不重置，除非设定为回库即充满，这里保持当前电量或可选择充满
        # self.current_soc = self.battery_capacity 

class Fleet:
    """
    车队管理类
    管理所有车辆的集合，提供批量操作接口
    """
    def __init__(self, num_cars: int, random_seed: int = 42):
        self.num_cars = num_cars
        self.vehicles: List[ElectricVehicle] = []
        self.random_seed = random_seed
        
        random.seed(random_seed)
        np.random.seed(random_seed)
        
        self._initialize_fleet()

    def _initialize_fleet(self):
        """
        初始化车队：
        1. 为每辆车随机生成固定的电池容量和能耗
        2. 所有车初始电量为满，载重为 0，位置在 Depot
        """
        for i in range(self.num_cars):
            # 随机生成固定属性
            cap = random.uniform(BATTERY_CAPACITY_MIN, BATTERY_CAPACITY_MAX)
            cons = random.uniform(ENERGY_CONSUMPTION_MIN, ENERGY_CONSUMPTION_MAX)
            cargo_cap = random.uniform(CARGO_CAPACITY_MIN, CARGO_CAPACITY_MAX)
            
            v = ElectricVehicle(
                vehicle_id=i,
                battery_capacity=cap,
                energy_consumption=cons,
                max_cargo_weight=cargo_cap
            )
            self.vehicles.append(v)
        
        print(f" 车队初始化完成: {len(self.vehicles)} 辆车")
        self.print_fleet_summary()

    def get_available_vehicles(self) -> List[ElectricVehicle]:
        """获取所有空闲车辆"""
        return [v for v in self.vehicles if v.is_available]

    def get_vehicle_by_id(self, vid: int) -> Optional[ElectricVehicle]:
        for v in self.vehicles:
            if v.vehicle_id == vid:
                return v
        return None

    def print_fleet_summary(self):
        print("\n" + "="*50)
        print("  车队配置概览")
        print("="*50)
        if not self.vehicles:
            print("车队为空")
            return
            
        avg_cap = sum(v.battery_capacity for v in self.vehicles) / len(self.vehicles)
        avg_cons = sum(v.energy_consumption for v in self.vehicles) / len(self.vehicles)
        avg_cargo = sum(v.max_cargo_weight for v in self.vehicles) / len(self.vehicles)
        
        print(f"车辆总数: {len(self.vehicles)}")
        print(f"平均电池容量: {avg_cap:.2f} kWh (范围: {BATTERY_CAPACITY_MIN}-{BATTERY_CAPACITY_MAX})")
        print(f"平均百公里耗电: {avg_cons:.2f} kWh/100km (范围: {ENERGY_CONSUMPTION_MIN}-{ENERGY_CONSUMPTION_MAX})")
        print(f"平均载重上限: {avg_cargo:.2f} kg")
        print(f"初始状态: 所有车辆电量已满，位于仓库 (Node 0)")
        print("="*50 + "\n")

# # ==================== 测试演示 ====================
# if __name__ == "__main__":
#      # 在此处定义 CAR_NUM 进行测试
#      CAR_NUM = 5
    
#      fleet = Fleet(num_cars=CAR_NUM, random_seed=42)
    
#      # 测试第一辆车
#      v0 = fleet.vehicles[0]
#      print(f" 车辆 {v0.vehicle_id} 详情:")
#      print(f"   电池: {v0.battery_capacity:.2f} kWh")
#      print(f"   能耗: {v0.energy_consumption:.2f} kWh/100km")
#      print(f"   当前电量: {v0.current_soc:.2f} ({v0.get_soc_percentage()*100:.1f}%)")
#      print(f"   能否装载 200kg? {v0.can_carry(200)}")
    
#      # 模拟行驶 50km
#      dist = 50.0
#      v0.consume_energy(dist)
#      print(f"   行驶 {dist}km 后电量: {v0.current_soc:.2f} ({v0.get_soc_percentage()*100:.1f}%)")
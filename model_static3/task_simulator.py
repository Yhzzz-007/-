# task_simulator.py
import random
import math
from dataclasses import dataclass
from typing import List, Tuple, Optional

# ==========================================
# 1. 定义任务数据类 (解决导入错误的关键)
# ==========================================
@dataclass
class DeliveryTask:
    """
    配送任务数据结构
    """
    task_id: int
    location_coords: Tuple[float, float]
    cargo_weight: float
    generate_time: float      # 任务生成时间（模拟用）
    ready_time: float         # ⭐️ 最早可卸货时间 (硬约束开始)
    time_window_end: float    # ⭐️ 最晚可卸货时间 (硬约束结束)
    
    @property
    def time_window_start(self):
        return self.ready_time

# ==========================================
# 2. 任务模拟器类
# ==========================================
class TaskSimulator:
    def __init__(self, city_size=50.0, city_graph=None, random_seed=42):
        self.city_size = city_size
        self.city_graph = city_graph  # 如果传入了图对象，优先使用图中的节点
        self.random_seed = random_seed
        random.seed(random_seed)
        
        # 如果没有传入图，创建一个虚拟的节点列表用于随机生成坐标
        if self.city_graph is None:
            self.virtual_nodes = [(random.uniform(0, city_size), random.uniform(0, city_size)) for _ in range(50)]
        else:
            # 提取图中非仓库节点
            depot = getattr(city_graph, 'depot_id', None)
            self.virtual_nodes = [
                pos for nid, pos in city_graph.node_positions.items() 
                if nid != depot
            ]

    def generate_batch_tasks(self, 
                             total_tasks: int = 50, 
                             planning_horizon: float = 12.0, 
                             min_window_span: float = 8.0,
                             start_hour_offset: float = 0.0) -> List[DeliveryTask]:
        """
        生成一批静态任务用于全局优化。
        
        参数:
        - total_tasks: 任务总数
        - planning_horizon: 规划总时长 (小时)
        - min_window_span: 每个任务的时间窗最小跨度 (小时)
        - start_hour_offset: 起始时间偏移 (例如 8.0 表示从 8:00 开始)
        """
        tasks = []
        print(f"📦 正在生成 {total_tasks} 个批量任务 (时间窗跨度≥{min_window_span}h)...")
        
        if not self.virtual_nodes:
            raise ValueError("没有可用的节点位置来生成任务")

        for i in range(total_tasks):
            # 1. 随机位置
            pos = random.choice(self.virtual_nodes)
            # 添加一点微小扰动，避免完全重合
            coords = (pos[0] + random.uniform(-0.2, 0.2), pos[1] + random.uniform(-0.2, 0.2))
            
            # 2. 随机载重 (10kg - 500kg)
            weight = random.uniform(10.0, 500.0)
            
            # 3. 生成时间窗逻辑
            # 确保时间窗跨度 >= min_window_span
            span = random.uniform(min_window_span, planning_horizon)
            
            # 随机确定时间窗的结束时间 (必须在规划周期内)
            # 范围: [span, planning_horizon]
            tw_end_relative = random.uniform(span, planning_horizon)
            tw_start_relative = tw_end_relative - span
            
            # 加上起始时间偏移
            ready_time = tw_start_relative + start_hour_offset
            time_window_end = tw_end_relative + start_hour_offset
            
            # 4. 创建任务对象
            task = DeliveryTask(
                task_id=i + 1,
                location_coords=coords,
                cargo_weight=weight,
                generate_time=start_hour_offset, # 批量生成，视为初始时刻已知
                ready_time=ready_time,           # ⭐️ 最早可卸货时间
                time_window_end=time_window_end  # ⭐️ 最晚可卸货时间
            )
            tasks.append(task)
            
        print(f"✅ 任务生成完毕。时间窗范围: [{start_hour_offset}, {start_hour_offset + planning_horizon}]h")
        return tasks

    # # 兼容旧代码的动态生成方法（如果需要）
    # def generate_dynamic_task(self, current_time: float) -> Optional[DeliveryTask]:
    #     # 这里可以保留旧逻辑，或者抛出异常提示使用批量模式
    #     raise NotImplementedError("当前模式已切换为静态批量生成，请使用 generate_batch_tasks")
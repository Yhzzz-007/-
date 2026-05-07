# cooperative_scheduler.py
import math
from typing import List, Tuple, Dict, Set
from models.task import Task
from models.vehicle import Vehicle
from models.graph import CityGraph
from models.station import ChargingStation

def get_estimated_arrival_time(vehicle: Vehicle, task: Task, graph: CityGraph, current_time: float) -> float:
    """
    估算车辆到达任务节点的时刻 (简单基于距离/速度).
    """
    dist = graph.get_distance(vehicle.current_position, task.location_node)
    # 若 speed 为 0 或无效，避免除零
    speed = getattr(vehicle, 'speed', 1.0) 
    travel_time = dist / speed if speed > 0 else float('inf')
    return current_time + travel_time

def generate_cooperative_assignments(
    pending_tasks: List[Task], 
    idle_vehicles: List[Vehicle], 
    graph: CityGraph, 
    stations: Dict[int, ChargingStation], 
    config,
    current_time: float 
 ) -> List[Tuple[Vehicle, Task]]:
    """
    核心协同调度生成器：识别超重任务，拆分为影子任务，并分配给多辆车。
    
    输入: 
        pending_tasks: 待处理任务列表
        idle_vehicles: 空闲车辆列表
        graph: 路网图
        stations: 充电站字典
        config: 配置对象 (需包含 VEHICLE_MAX_CAPACITY)
    
    输出: 
        [(vehicle1, shadow_task1), (vehicle2, shadow_task2), ...] 的分配列表
    """
    assignments = []
    processed_parent_ids = set()

    # 获取最大载重配置，默认兜底 100
    max_capacity = getattr(config, 'VEHICLE_MAX_CAPACITY', 100.0)

    # 1. 找出所有需要协同的任务 (重量超载 且 尚未被标记为协同父任务)
    heavy_tasks = [
        task for task in pending_tasks 
        if task.weight > max_capacity and not task.is_cooperative and task.parent_id is None
    ]

    # 按优先级排序 (例如，按 deadline 升序，紧迫的先拆分)
    heavy_tasks.sort(key=lambda t: t.deadline if t.deadline is not None else float('inf'))

    # 用于本轮临时追踪已被选用的车辆ID，防止一个车被分给同一个父任务的多个影子任务
    # (虽然 idle_vehicles copy 操作在外部循环，但在内部匹配时需要更新)
    assigned_vehicle_ids_in_batch = set()

    for parent_task in heavy_tasks:
        # 如果已经处理过，跳过
        if parent_task.id in processed_parent_ids:
            continue
            
        required_vehicles = math.ceil(parent_task.weight / max_capacity)
        
        # 筛选出本轮尚未被预定的空闲车辆
        available_vehicles = [
            v for v in idle_vehicles 
            if v.id not in assigned_vehicle_ids_in_batch
        ]

        if len(available_vehicles) < required_vehicles:
            # 车辆不够，跳过此任务，等待后续资源
            continue

        # --- 关键步骤：生成影子任务 (虚拟拆分) ---
        # 计算每辆车要运多少货 (简单平均分配)
        base_load = parent_task.weight / required_vehicles
        sub_weights = []
        remaining_weight = parent_task.weight
        for i in range(required_vehicles - 1):
            w = round(base_load, 2)
            sub_weights.append(w)
            remaining_weight -= w
        sub_weights.append(round(remaining_weight, 2))  # 最后一辆车运剩余部分

        # 创建 Task 对象作为影子任务
        shadow_tasks = []
        for i, w in enumerate(sub_weights):
            shadow_id = f"{parent_task.id}_sub{i+1}"
            # 注意：这里 Task 的初始化参数需与 task.py 中的 __init__ 对应
            shadow_task = Task(
                task_id=shadow_id,
                generation_time=parent_task.generation_time,
                location_node=parent_task.location_node,  # 共享目的地
                weight=w,
                deadline=parent_task.deadline,
                x=parent_task.x,
                y=parent_task.y
            )
            # 设置影子任务特有属性
            shadow_task.is_cooperative = True
            shadow_task.parent_id = parent_task.id 
            # 继承时间窗配置 (如果有)
            shadow_task.time_window_start = getattr(parent_task, 'time_window_start', None)
            shadow_task.time_window_end = getattr(parent_task, 'time_window_end', None)
            
            shadow_tasks.append(shadow_task)

        # --- 第二关键步骤：为这一组影子任务寻找并评估车辆 ---
        # 目标：必须凑齐 required_vehicles 辆车才能接单
        candidate_vehicles = available_vehicles.copy()
        current_pair_assignments = []
        is_fully_assigned = True
        
        # 贪心匹配：为每个影子任务找当前 Cost 最低的车
        for shadow_task in shadow_tasks:
            best_cost = float('inf')
            best_vehicle = None

            for vehicle in candidate_vehicles:
                # 1. 物理/逻辑可行性检查 (电量、载重等)
                if not vehicle.can_fulfill_mission(shadow_task, graph, stations):
                    continue
                
                # 2. 计算插入成本
                cost = vehicle.calculate_insertion_cost(shadow_task, graph)
                
                if cost < best_cost:
                    best_cost = cost
                    best_vehicle = vehicle

            if best_vehicle:
                # 找到最匹配的车，暂存分配
                candidate_vehicles.remove(best_vehicle)
                current_pair_assignments.append((best_vehicle, shadow_task))
                
                # 【可选扩展】: 这里可以计算 get_estimated_arrival_time，
                # 并将其存入 shadow_task 的临时属性中，用于后续计算“同步惩罚”
            else:
                # 如果任意一个影子任务找不到车，则整个父任务的协同分配失败
                is_fully_assigned = False
                break
        
        # 只有当所有影子任务都找到了对应的车辆，才正式提交分配
        if is_fully_assigned and len(current_pair_assignments) == required_vehicles:
            assignments.extend(current_pair_assignments)
            
            # 更新全局占用集合
            for v, _ in current_pair_assignments:
                assigned_vehicle_ids_in_batch.add(v.id)
            
            # 更新父任务状态
            parent_task.is_cooperative = True
            parent_task.shadow_tasks = [t.id for t in shadow_tasks]
            processed_parent_ids.add(parent_task.id)
            
            # 注意: shadow_tasks 列表本身不需要在这里返回，
            # 它们包含在 assignments 的元组里，engine 会将其加入系统任务列表
    
    return assignments
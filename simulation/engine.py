# =============================================================================
# 🌟 新增：高阶算法接口导入
# =============================================================================
# 强化学习 (J同学) - 返回 Dict 格式
try:
    from algorithms.rl_agent import your_custom_strategy as dispatch_rl
    print("[Engine] ✓ RL Agent loaded")
except ImportError as e:
    print(f"[Engine] ⚠ RL Agent not available: {e}")
    dispatch_rl = None

# 元启发式 - 遗传算法 (A同学) - 返回 Tuple 格式
try:
    from algorithms.metaheuristics.genetic_algorithm import dispatch_genetic_algorithm as dispatch_meta
    print("[Engine] ✓ Meta-heuristic (GA) loaded")
except ImportError as e:
    print(f"[Engine] ⚠ Meta-heuristic not available: {e}")
    dispatch_meta = None

# 超启发式 (A同学) - 返回 Tuple 格式
try:
    from algorithms.hyperheuristics.optimized_hyper import dispatch_hyper_heuristic as dispatch_hyper
    print("[Engine] ✓ Hyper-heuristic loaded")
except ImportError as e:
    print(f"[Engine] ⚠ Hyper-heuristic not available: {e}")
    dispatch_hyper = None
# =============================================================================
"""
engine.py - Main simulation engine
"""

import math # <--- 修改点 1: 导入 math 模块 (如果 config 中没有 math 引用，这里需要)
from typing import List, Dict, Tuple, Optional
import numpy as np

# 1. 基础模型引用
from models.graph import CityGraph
from models.vehicle import Vehicle, VehicleStatus
from models.task import Task, TaskStatus
from models.station import ChargingStation,StationType # 🔴 确保引入了 StationType
# 请确保 engine.py 最上面有这一行
from evaluation.scoring import calculate_total_score
# 2. 策略引用 (一定要精确到文件名，因为 init 为空)
# 如果你的文件名不同，请在这里修改
try:
    from strategies.nearest_first import dispatch_nearest_first
    from strategies.max_weight_first import dispatch_max_weight_first
    from strategies.regret_insertion import dispatch_regret_insertion
except ImportError as e:
    print(f"策略文件引用错误: {e}")
    print("请检查 strategies 文件夹下是否有 nearest_first.py, max_weight_first.py 等文件")
    raise e
# <--- 修改点 3: 导入协同调度器模块 ---
# 假设 cooperative_scheduler.py 和 engine.py 在同一个父目录
# 或者在 simulation 目录下, 您可能需要调整导入路径

from simulation.cooperative_scheduler import generate_cooperative_assignments
# --- 修改点 3 结束 ---
# 3. 配置文件
import config

# 注意：TaskGenerator 咱们在 __init__ 里延迟引用，这里不要写

class SimulationEngine:
    """
    Main simulation engine for EV fleet scheduling.
    """
    
    def __init__(self,
                 num_vehicles: int = 5,
                 num_stations: int = 10,
                 duration: float = None,
                 random_seed: int = None):
        """
        Initialize simulation environment.
        """
        # 【关键修复】在这里延迟导入 TaskGenerator，防止循环引用
        from simulation.generator import TaskGenerator
        from evaluation.scoring import calculate_total_score # 评分也可以放这里延迟导入
                
        # -------------------------------------------------------
        # 【修改这里】 把 Config 里的定义赋值给 self.time_step
        # -------------------------------------------------------
        # 如果 config 里有定义，就用 config 的，否则默认用 1.0
        self.time_step = getattr(config, 'TIME_STEP', 1.0) 
        
        # 将导入的函数存为属性，方便后续调用
        self.calculate_total_score = calculate_total_score
        
        self.random_seed = random_seed or config.RANDOM_SEED
        np.random.seed(self.random_seed)
        
        self.duration = duration or config.SIMULATION_DURATION
        # ... (后续代码不用动)





        # Initialize city graph
        self.graph = CityGraph(
            city_size=config.CITY_SIZE,
            random_seed=self.random_seed
        )
        
        # Add charging stations
        # Add charging stations😊😊😊
        station_nodes = self.graph.add_charging_stations(num_stations)

        # 【核心激活】：激活队友的单行线路网功能！随机生成 5 条单行线！
        self.graph.add_random_one_way_streets(num_one_ways=5)

        self.stations: Dict[int, ChargingStation] = {}
        
        
        for i, node_id in enumerate(station_nodes):
            s_type = StationType.BSS if np.random.rand() < getattr(config, 'STATION_TYPE_RATIO', 0.3) else StationType.RS
           # 🔴 新增：基于配置概率决定站点类型 (RS vs BSS)
           
            station = ChargingStation(
                station_id=i,
                node_id=node_id,
                station_type=s_type, # 🔴 传入类型
                charging_rate=config.DEFAULT_CHARGING_RATE,
                num_slots=config.DEFAULT_NUM_SLOTS
            )
            self.stations[node_id] = station
        
        # Initialize vehicles
        self.vehicles: List[Vehicle] = []
        for i in range(num_vehicles):
            vehicle = Vehicle(
                vehicle_id=i,
                max_battery=config.DEFAULT_MAX_BATTERY,
                max_capacity=config.DEFAULT_MAX_CAPACITY,
                consumption_rate=config.DEFAULT_CONSUMPTION_RATE,
                speed=config.DEFAULT_SPEED
            )
            self.vehicles.append(vehicle)
        
        # Task generator
        self.task_generator = TaskGenerator(
            graph=self.graph,
            generation_rate=config.TASK_GENERATION_RATE,
            random_seed=self.random_seed
        )
        
        # Task tracking
        self.all_tasks: List[Task] = []
        self.completed_tasks: List[Task] = []
        self.failed_tasks: List[Task] = []
        
        # <--- 修改点 4: 新增 tasks_by_id 字典用于快速查找任务 ---
        self.tasks_by_id: Dict[str, Task] = {} # Key: task.id (string), Value: Task object
        


        # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
        # 🔴【核心修复】添加这一行！
        # 将导入的 config 模块保存为 self.config，供 run() 方法使用
        self.config = config  
        # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
        # --- 修改点 4 结束 ---
        
        # Statistics
        self.history = {
            'time': [],
            'pending_tasks': [],
            'completed_tasks': [],
            'failed_tasks': [],
            'avg_battery': [],
            'vehicles_charging': []
        }

        # ... (前面的代码保持不变) ...
        

    def run(self, strategy: str = 'NEAREST',
            verbose: bool = True) -> Dict:
        """
        Run the simulation.
        
        Args:
            strategy: Dispatching strategy ('NEAREST', 'MAX_WEIGHT', 'REGRET')
            verbose: Print progress updates
            
        Returns:
            Dictionary with simulation results
        """
        self._reset()
        
        if verbose:
            print(f"\n{'='*60}")
            print(f"Starting simulation with {strategy} strategy")
            print(f"Duration: {self.duration} minutes, Vehicles: {len(self.vehicles)}")
            print(f"{'='*60}\n")
        while self.current_time < self.duration:
            # 1. Generate new tasks
            new_tasks = self.task_generator.generate_tasks(
                self.current_time, self.time_step
            )
            self.all_tasks.extend(new_tasks)
            # <--- 修改点 5: 将所有新任务添加到 tasks_by_id 中，包括父任务 ---
            for task in new_tasks:
                self.tasks_by_id[task.id] = task
            # --- 修改点 5 结束 ---


            # ==========================================
            # 【新增】 Step 1.5: Update station status
            # 必须在处理车辆移动前，先刷新充电站的排队/完成状态
            # ==========================================
            self._update_charging_stations()
            
            # 2. Update vehicle states
            self._update_vehicles()

            
            # 3. Check for task timeouts
            self._check_timeouts()
            
            # 4. Dispatch decisions
            pending_tasks = [t for t in self.all_tasks if t.is_pending()]
            idle_vehicles = [v for v in self.vehicles if v.is_idle()]
            
                        
            # @@@【新增】 Step 4.0: 车辆自动维护逻辑 (在调度前执行) @@@
            for v in self.vehicles:
                if v.status == VehicleStatus.IDLE:
                    # 1. 在仓库且没满载 -> 瞬间补货
                    if v.current_position == 0 and v.current_load < v.max_capacity:
                        v.refill_cargo()
                    
                    # 2. 在外面且货很少 -> 自动回库
                    # (防止车辆在客户点发呆，因为货不够接不了新单)
                    elif v.current_position != 0 and v.current_load < 10.0: # 假设小于10kg就回库
                        dist_to_depot = self.graph.get_distance(v.current_position, 0)
                        if v.has_enough_battery(dist_to_depot * 1.1):
                            # 手动分配回库指令
                            v.start_moving_to(0, dist_to_depot, self.graph.get_travel_time(v.current_position, 0))
                            v.status = VehicleStatus.RETURNING
                            
            # 重新刷新一下 idle_vehicles，因为上面可能有些车变成 RETURNING 了
            idle_vehicles = [v for v in self.vehicles if v.is_idle()]
            # @@@【新增结束】@@@
####修改点6
            
            
            if pending_tasks and idle_vehicles:
                # @@@【新增】 Step 4.1: 协同任务预处理 (超载任务拆分)
                # @@@   这一步会动态生成影子任务, 并将它们立即分配给最合适的车辆。
                # @@@   这样做的目的是将复杂的多车协同问题，在主调度循环开始前就“解决掉”。
                coop_assignments = generate_cooperative_assignments(
                    pending_tasks, idle_vehicles, self.graph, self.stations, self.config, self.current_time
                )
                
                # @@@   直接执行协同任务的分配
                for vehicle, shadow_task in coop_assignments:
                    # @@@   如果影子任务是新创建的, 添加到全局任务池
                    if shadow_task.id not in self.tasks_by_id:
                        self.all_tasks.append(shadow_task)
                        self.tasks_by_id[shadow_task.id] = shadow_task
                    
                    # @@@   确保父任务记录了所有影子任务的ID
                    if shadow_task.parent_id:
                        parent_task = self.tasks_by_id.get(shadow_task.parent_id)
                        if parent_task:
                            parent_task.assign_shadow_task(shadow_task.id)
                    
                    # @@@   立即执行分配，将车辆和任务绑定
                    self._assign_task(vehicle, shadow_task, self.graph, self.current_time)

                # @@@【新增】 Step 4.2: 更新状态，准备单车调度
                # @@@   在协同任务分配后, 必须更新 pending_tasks 和 idle_vehicles 列表，
                # @@@   以确保后续的单车调度逻辑不会重复处理已被分配的任务和车辆。
                pending_tasks = [t for t in self.all_tasks if t.is_pending()]
                idle_vehicles = [v for v in self.vehicles if v.is_idle()]

                # @@@【下面是您原有的、保留不变的核心逻辑】
                # @@@   现在，`pending_tasks` 中只剩下常规任务或未分配的影子任务（如果协同分配失败），
                # @@@   `idle_vehicles` 也只剩下真正空闲的车辆。
                
                # 🌟 算法路由中心
                self._dispatch(strategy, idle_vehicles, pending_tasks)
            # --- 修改点 6 结束 ---


            
            # 5. Record statistics
            self._record_stats()

            
                        # ================= [插入点开始] =================
            # 动态可视化修改1开始
            # 动态可视化修改1开始
            # 每一时刻记录所有车辆的物理坐标、载重和电量，用于看板渲染
            # 每一时刻记录所有车辆的物理坐标、载重和电量，用于看板渲染
            snapshot = {}
            for v in self.vehicles:
                # 【核心修复】：基于底层真实 Graph 的精确路网轨迹插值算法
                if v.status == VehicleStatus.IDLE or v.target_node is None or v.remaining_distance <= 0:
                    pos = self.graph.get_node_position(v.current_position)
                else:
                    # 车辆正在移动中！获取真实的底层 Dijkstra 路径
                    start_node = v.current_position
                    end_node = v.target_node
                    path_info = self.graph.find_shortest_path(start_node, end_node)

                    if path_info and len(path_info['path']) > 1:
                        path = path_info['path']
                        total_dist = path_info['distance']
                        dist_covered = total_dist - v.remaining_distance

                        current_d = 0.0
                        pos = self.graph.get_node_position(end_node)  # 兜底终点

                        # 沿着真实的道路节点一步步往前走，找出车现在开到了哪条街
                        for i in range(len(path) - 1):
                            u, v_node = path[i], path[i + 1]
                            seg_dist = self.graph.get_distance(u, v_node)
                            if current_d + seg_dist >= dist_covered:
                                # 车现在就处于 u 节点到 v_node 节点这条具体的边上！
                                ratio = (dist_covered - current_d) / seg_dist if seg_dist > 0 else 1.0
                                pos_u = self.graph.get_node_position(u)
                                pos_v = self.graph.get_node_position(v_node)
                                pos = (
                                    pos_u[0] + (pos_v[0] - pos_u[0]) * ratio,
                                    pos_u[1] + (pos_v[1] - pos_u[1]) * ratio
                                )
                                break
                            current_d += seg_dist
                    else:
                        # 异常兜底：如果没有路网直接相连，则使用直线插值
                        total_dist = self.graph.get_distance(start_node, end_node)
                        dist_covered = total_dist - v.remaining_distance
                        ratio = dist_covered / total_dist if total_dist > 0 else 1.0
                        pos_u = self.graph.get_node_position(start_node)
                        pos_v = self.graph.get_node_position(end_node)
                        pos = (pos_u[0] + (pos_v[0] - pos_u[0]) * ratio, pos_u[1] + (pos_v[1] - pos_u[1]) * ratio)

                # 安全获取当前任务ID
                current_task_id = v.current_task.id if v.current_task else "无"

                snapshot[v.id] = {
                    'x': pos[0],
                    'y': pos[1],
                    'battery': v.get_battery_percentage(),
                    'load': v.current_load,
                    # 【核心新增】：把状态和任务存进快照，供前端淘宝级 UI 读取！
                    'status': v.status.value,
                    'task': current_task_id
                }
            self.history.setdefault('vehicles_snapshot', []).append(snapshot)

            # 【核心修复】：同时记录待抢单和已被接单的任务，暴露给 UI 防止隐身！😊
            current_active_tasks = [(t.id, t.status.value) for t in self.all_tasks if
                                    t.status.value in ["PENDING", "ASSIGNED", "IN_PROGRESS"]]
            self.history.setdefault('active_tasks_list', []).append(current_active_tasks)
            # 动态可视化修改1结束
            # 动态可视化修改1结束
            # ================= [插入点结束] =================




            # 6. Advance time
            self.current_time += self.time_step
            
            if verbose and int(self.current_time) % 60 == 0:
                self._print_status()
        
        # Final results
        #results = calculate_total_score(self.all_tasks, self.vehicles)
                # <--- 修改点 7: 对 all_tasks 进行过滤，只用于计算最终得分的父任务或非协同任务 ---
        final_tasks_for_scoring = [t for t in self.all_tasks if not t.is_cooperative or t.parent_id is None]
        results = calculate_total_score(final_tasks_for_scoring, self.vehicles)
        # --- 修改点 7 结束 ---
        results['strategy'] = strategy
        results['total_tasks'] = len(self.all_tasks)
        results['optimal_cost'] = results['total_cost']  # 兼容雷达图
        results['history'] = self.history
        
        if verbose:
            self._print_final_results(results)
        
        return results
    
    def _reset(self):
        """Reset simulation state."""
        self.current_time = 0.0
        self.all_tasks = []
                # <--- 修改点 8: 重置 tasks_by_id ---
        self.tasks_by_id = {}
        # --- 修改点 8 结束 ---
        self.completed_tasks = []
        self.failed_tasks = []
        for vehicle in self.vehicles:
            vehicle.reset_for_new_simulation()
        
        for station in self.stations.values():
            station.reset()
        
        self.task_generator.reset()
        
        self.history = {
            'time': [],
            'pending_tasks': [],
            'completed_tasks': [],
            'failed_tasks': [],
            'avg_battery': [],
            'vehicles_charging': []
        }
    
    def _update_vehicles(self):
        """Update all vehicle states for current time step."""
        for vehicle in self.vehicles:
            if vehicle.status == VehicleStatus.IDLE:
                continue
            elif vehicle.status == VehicleStatus.EN_ROUTE_TO_TASK:
                self._update_moving_vehicle(vehicle)
                # Check if arrived at task
                if vehicle.remaining_time <= 0:
                    self._complete_task_delivery(vehicle)
            
            elif vehicle.status == VehicleStatus.EN_ROUTE_TO_STATION:
                self._update_moving_vehicle(vehicle)
                
                # Check if arrived at station
                if vehicle.remaining_time <= 0:
                    self._start_charging(vehicle)
            
            elif vehicle.status == VehicleStatus.CHARGING:
                self._update_charging(vehicle)
            
            elif vehicle.status == VehicleStatus.RETURNING:
                self._update_moving_vehicle(vehicle)
                
                if vehicle.remaining_time <= 0:
                    vehicle.current_position = 0  # Depot
                    vehicle.status = VehicleStatus.IDLE
    
    def _update_moving_vehicle(self, vehicle: Vehicle):
        """Update a vehicle that is moving."""
        # Calculate distance covered this time step
        time_available = min(self.time_step, vehicle.remaining_time)
        distance_ratio = time_available / vehicle.remaining_time if vehicle.remaining_time > 0 else 1
        distance_covered = vehicle.remaining_distance * distance_ratio
        
        # Consume battery
        vehicle.consume_battery(distance_covered)
        vehicle.total_distance_traveled += distance_covered
        
        # Update remaining
        vehicle.remaining_distance -= distance_covered
        vehicle.remaining_time -= time_available
        
        if vehicle.remaining_time <= 0:
            vehicle.current_position = vehicle.target_node
    
    def _complete_task_delivery(self, vehicle: Vehicle):
        """Complete task delivery at current location."""
        task = vehicle.current_task
        if task:
                        # <--- 修改点 9: 协同任务完成逻辑 ---
            if task.is_cooperative and task.parent_id: # 这是一个影子任务
                parent_task = self.tasks_by_id.get(task.parent_id)
                if parent_task:
                    parent_task.mark_shadow_completed(task.id, self.current_time)
                    if parent_task.is_fully_completed():
                        # 父任务已完成，可以将其添加到 completed_tasks
                        # （注：completed_tasks 列表只记录完成了最终交付的父任务或非协同任务）
                        self.completed_tasks.append(parent_task)
                        print(f"[INFO] Parent Task {parent_task.id} (cooperative) fully completed at {self.current_time:.1f} by its shadow tasks.")
                
                # 影子任务的完成也应该影响其状态和车辆
                task.complete(self.current_time)
                task.status = TaskStatus.COMPLETED # Ensure shadow task is marked complete
                # Vehicle unloading, etc., is done for the shadow task
                vehicle.unload_cargo(task.weight)
                vehicle.completed_tasks += 1
                # 影子任务本身不直接加入 self.completed_tasks，只通过父任务追踪
                print(f"[INFO] Shadow Task {task.id} completed by Vehicle {vehicle.id} at {self.current_time:.1f}.")
# --- 修改点 9 结束 ---
            else: # 这是普通任务或父任务本身
                task.complete(self.current_time)
                vehicle.unload_cargo(task.weight)
                vehicle.completed_tasks += 1
                self.completed_tasks.append(task)
                print(f"[INFO] Task {task.id} completed by Vehicle {vehicle.id} at {self.current_time:.1f}.")
        
        # Check if need to return to depot or has more tasks
        vehicle.current_task = None
        vehicle.status = VehicleStatus.IDLE
        # Check battery for return
        dist_to_depot = self.graph.get_distance(vehicle.current_position, 0)
        if not vehicle.has_enough_battery(dist_to_depot * 1.2):
            # Need to charge before returning
           # best_station = self._find_nearest_reachable_station(vehicle)
           # 🔴 修改：使用更智能的广义成本选站，而不是简单的最近站
            best_station = self._find_best_generalized_station(vehicle)
            if best_station:
                self._send_to_station(vehicle, best_station)
    
#_start_charging




    def _start_charging(self, vehicle: Vehicle):
        """Start charging at station."""
        station = self.stations.get(vehicle.current_station_id)
        if station:
            charge_needed = vehicle.max_battery - vehicle.current_battery
            
            # 🔴 错误原代码: 传的是 vehicle.id (int)
            # start_time, finish_time = station.add_vehicle(
            #    vehicle.id, charge_needed, self.current_time
            # )
            
            # 🟢 正确修改: 传 vehicle 对象本身！
            start_time, finish_time = station.add_vehicle(
                vehicle, charge_needed, self.current_time
            )
            
            vehicle.status = VehicleStatus.CHARGING
            vehicle.remaining_time = finish_time - self.current_time
                        # 🔴 新增：(可选) 打印日志，方便观察是进行了换电还是充电
            s_type = getattr(station, 'type', 'Unknown')
            print(f"Vehicle {vehicle.id} starts {s_type} at Node {station.node_id}. Duration: {vehicle.remaining_time:.1f}min")
    






    def _update_charging(self, vehicle: Vehicle):
        """Update charging vehicle."""
        station = self.stations.get(vehicle.current_station_id)
        if station:
           # charge_amount = station.charging_rate * self.time_step
            #vehicle.charge(charge_amount)
            vehicle.remaining_time -= self.time_step
            
          #  if vehicle.remaining_time <= 0 or \
           #    vehicle.current_battery >= vehicle.charging_target:
                # Charging complete
# 🔴 修改：不再判断 current_battery 是否满了，只判断时间是否到了
            # 原代码: if vehicle.remaining_time <= 0 or vehicle.current_battery >= vehicle.charging_target:
            
            # 新逻辑：只看时间。因为 BSS 是固定时间，RS 是计算好的时间。
            # 另外需检查 station 是否已经把它踢出来的（通过 _update_charging_stations 里的逻辑）
            
            # 简单做法：只看剩余时间
            if vehicle.remaining_time <= 0:
                # Charging complete
                
                # 🔴 新增：确保从 station 移除 (防止 station 没更新到的双重保险)
                # 注意：正常的逻辑是 engine.run 里的 _update_charging_stations 会处理这个
                # 但为了防止时间步对齐误差，这里显式调用移除是安全的
                station.remove_vehicle(vehicle.id, self.current_time)
                vehicle.status = VehicleStatus.IDLE
                vehicle.current_station_id = None
    
    def _check_timeouts(self):
        """Check for task timeouts."""
        for task in self.all_tasks:
            # 只检查待处理的非协同任务，或未完成的父任务
            if task.is_pending() and self.current_time > task.deadline:
                                # 如果是协同父任务，只有当所有影子任务都没有在 deadline 前完成，才标记为失败
                if task.is_cooperative and task.parent_id is None:
                    if not task.is_fully_completed(): # 如果父任务尚未完成
                        # 我们可以选择在这里失败父任务，并级联失败其影子任务，或者等待
                        # 简便起见，这里直接标记父任务失败，如果其影子任务还未完成
                        task.fail(self.current_time)
                        self.failed_tasks.append(task)
                        print(f"[ERROR] Cooperative Parent Task {task.id} timed out at {self.current_time:.1f}.")
                    else:
                        continue # 父任务虽然过了 Deadline 但已经完成了，不需要失败
                elif not task.is_cooperative: # 普通任务
                    task.fail(self.current_time)
                    self.failed_tasks.append(task)
                    print(f"[ERROR] Task {task.id} timed out at {self.current_time:.1f}.")
                # 影子任务的超时应该由其父任务来管理，或者父任务超时时统一处理
                # 此处不处理单个影子任务的超时
        # --- 修改点 10 结束 ---


    def _dispatch(self, strategy: str, idle_vehicles: List[Vehicle], pending_tasks: List[Task]):
        """调度入口函数"""
                # <--- 修改点 11: 将原有的 _dispatch 内部逻辑整合到 `run` 或此处更精简 ---
                        # <--- 修改点 11: 将原有的 _dispatch 内部逻辑整合到 `run` 或此处更精简 ---
        # 考虑到上面的 `run` 方法已经包含了生成协同任务和调用单车策略，
        # 这里的 `_dispatch` 方法将只负责调用具体的策略函数。
        # 并且，所有的任务分配和充电指令执行，都需要经过 `_assign_task` 和 `_assign_charging`
        
        # 原有的这部分逻辑在 run() 的修改点6 中已经处理
        # task_cmds = []
        # charge_cmds = []
        # ...
        # for vehicle in idle_vehicles: ...
        # candidate_assignments = [] ...
        # if candidate_assignments: ...

        # -------------------------------------------------------------
        # 【重要】 这里假设 `generate_cooperative_assignments` 以及 
        # `dispatch_nearest_first` 等策略函数会返回 `(task_cmds, charge_cmds)`
        # 且 `task_cmds` 和 `charge_cmds` 是列表形式的待执行指令。
        # 这些指令包含 `(vehicle, task)` 或 `(vehicle, station_node)`
        # -------------------------------------------------------------
        
        # 为了与 `run` 方法中的新调度流程保持一致，
        # 这里的 `_dispatch` 应该更纯粹地作为选择和执行策略的协调者。
        # 考虑到 `run` 方法中已经包含了对 `_assign_task` 和 `_assign_charging` 的调用，
        # `_dispatch` 方法自身的内容需要调整，以避免重复逻辑。

        # 实际上，在 `run` 方法的【修改点 6】中，我已经把 `_dispatch` 的核心逻辑（包括协同任务和单车策略的调用）
        # 完全重构了。所以，这里的 `_dispatch` 方法可以保持精简，甚至可以作为兼容性的空壳，
        # 或者把具体的策略调度函数抽离出来，让 `_dispatch` 负责调用。

        # 如果您希望 _dispatch 仍然作为核心调度决策的“容器”，
        # 那么 `run` 方法的【修改点 6】中的具体策略调用逻辑应该被移到这里。
        # 这里我将 `_dispatch` 调整为调用具体策略的接口，并执行其返回的指令。
        # 注意：`pending_tasks` 和 `idle_vehicles` 需要是排除了已分配协同任务和车辆后的“新鲜”列表

        # 从 `run` 方法传递下来的 `pending_tasks` 应该已经包含了影子任务，
        # 并且 `idle_vehicles` 是当前真正空闲的车辆。
       # task_cmds = []   # 待执行的任务指令
       # charge_cmds = [] # 待执行的充电指令


        # 🔴 新增：对所有 idle 车辆，检查是否需要先回库补货（因为 current_load < max_capacity）
        for vehicle in idle_vehicles:
            if vehicle.current_position == 0 and vehicle.current_load < vehicle.max_capacity:
            # 车在仓库但没满载 → 自动补货（模拟“装货”动作），并标记为已激活
                vehicle.refill_cargo()
                vehicle.has_activated = True  # 👈 标记车辆已启动

        """
        # --- 步骤 2: 智能决策阶段 (基于 Vehicle 的广义成本) ---
        
        # 2.1 对每个待分配任务和空闲车辆进行成本评估
        candidate_assignments = [] 
        for task in pending_tasks:
            for vehicle in idle_vehicles:
                # 这一步已经包含了 RS(充电) vs BSS(换电) 的权衡，以及时间窗惩罚
                cost = vehicle.calculate_insertion_cost(task, self.graph)
                if cost < float('inf'):
                    candidate_assignments.append((cost, vehicle, task))

        # 2.2 贪心匹配
        if candidate_assignments:
            # 优先匹配货够的车
            valid_assignments = [c for c in candidate_assignments if c[1].current_load >= c[2].weight]
            if not valid_assignments:
                # 货不够也没事，后面 _assign_task 会处理回库逻辑
                valid_assignments = candidate_assignments 

            if valid_assignments:
                best_cost, best_vehicle, best_task = min(valid_assignments, key=lambda x: x[0])
                task_cmds.append((best_vehicle, best_task))

        # --- 步骤 3: 自动充电兜底逻辑 ---
        for vehicle in idle_vehicles:
            # 只有当这辆车没有接到任务时，才考虑充电
            if not any(v == vehicle for v, t in task_cmds):
                if vehicle.get_battery_percentage() < 20: 
                    # 🔴 修改：原代码只找最近的，这里改为找“广义成本最低”的站 (核心！)
                    # (这会对比：去近的慢充站 vs 去稍远的换电站，哪个更划算)
                    station_node = self._find_best_generalized_station(vehicle)
                    
                    if station_node is not None:
                        charge_cmds.append((vehicle, station_node))

        if not task_cmds and not charge_cmds:
        """
        # 再次更新 idle_vehicles，因为有些车辆可能刚刚被 refill_cargo 状态并未改变，但仍需考虑
        idle_vehicles = [v for v in self.vehicles if v.is_idle()]
        # 同时，pending_tasks 也要更新，排除那些已经有了影子任务或父任务已处理的
        pending_tasks = [t for t in self.all_tasks if t.is_pending() and (not t.is_cooperative or t.parent_id is not None)]
        
        assigned_task_ids = {cmd[1].id for cmd in self._get_current_assignments_from_vehicles()} # 从车辆获取当前已分配任务的ID集
        pending_tasks_for_strategy = [t for t in pending_tasks if t.id not in assigned_task_ids]

        task_cmds = []   # 待执行的任务指令
        charge_cmds = [] # 待执行的充电指令
      

        # 1. 获取策略决定
        if strategy == 'NEAREST':
            # 这里的函数调用完全对应上面的两个返回值
            result = dispatch_nearest_first(
                idle_vehicles, pending_tasks, self.graph, 
                self.stations, self.current_time
            )
                # 安全解包（防止万一只返回了一个列表）
            if isinstance(result, tuple):
                    task_cmds, charge_cmds = result
            else:
                task_cmds = result
                charge_cmds = []

               # ... (其他策略如果没改，这里可以先不动) ...
        elif strategy == 'MAX_WEIGHT':
            result = dispatch_max_weight_first(
                idle_vehicles, pending_tasks, self.graph,
                self.stations, self.current_time
            )
            if isinstance(result, tuple) and len(result) == 2:
                task_cmds, charge_cmds = result
            else:
                task_cmds = result
                charge_cmds = []
        elif strategy == 'REGRET':
            result =  dispatch_regret_insertion(
                self.vehicles, pending_tasks, self.graph,
                self.stations, self.current_time
        )
            if isinstance(result, tuple) and len(result) == 2:
                task_cmds, charge_cmds = result
            else:
                task_cmds = result
                charge_cmds = []

        # 🌟 4. 元启发式算法 (遗传算法)
        elif strategy == "GENETIC" or strategy == "Meta_Heuristic":
            if dispatch_meta:
                result = dispatch_meta(
                    idle_vehicles, pending_tasks_for_strategy, self.graph,
                    self.stations, self.current_time
                )
                if isinstance(result, tuple):
                    task_cmds, charge_cmds = result
                else:
                    task_cmds = result
                    charge_cmds = []
            else:
                print(f"[Engine] ⚠ Meta-heuristic not available, skipping...")

        # 🌟 5. 超启发式算法
        elif strategy == "Hyper_Heuristic":
            if dispatch_hyper:
                result = dispatch_hyper(
                    idle_vehicles, pending_tasks_for_strategy, self.graph,
                    self.stations, self.current_time
                )
                if isinstance(result, tuple):
                    task_cmds, charge_cmds = result
                else:
                    task_cmds = result
                    charge_cmds = []
            else:
                print(f"[Engine] ⚠ Hyper-heuristic not available, skipping...")

        # 🌟 6. 强化学习
        elif strategy == "RL_Agent":
            if dispatch_rl:
                cmds_dict = dispatch_rl(
                    self.current_time, idle_vehicles, pending_tasks,
                    self.stations, self.graph
                )
                for vid, action_info in cmds_dict.items():
                    v = next((x for x in idle_vehicles if x.id == vid), None)
                    t = next((x for x in pending_tasks if x.id == action_info.get('target')), None)
                    if v and t:
                        task_cmds.append((v, t))
            else:
                print(f"[Engine] ⚠ RL Agent not available, skipping...")
        
        # 2. 执行充电指令 (对应你原逻辑里的 _assign_charging)
        for vehicle, station in charge_cmds:
            # 调用 Engine 内部已有的充电逻辑
            self._assign_charging(vehicle, station, self.stations, self.graph, self.current_time)

        # 3. 执行任务指令 (对应你原逻辑里的 _assign_task)
        for vehicle, task in task_cmds:
            # 调用 Engine 内部已有的任务分配逻辑
            self._assign_task(vehicle, task, self.graph, self.current_time)



  # --- 修改点 11 结束 --

    def _assign_charging(
       self,  # 【修改点】添加 self
       vehicle: Vehicle,
       station_node: int,
       stations: Dict[int, ChargingStation],
       graph: CityGraph,
       current_time: float
    ):
        """Assign vehicle to go charging at a station."""
        # 逻辑：计算从当前位置到充电站节点的距离
        distance = graph.get_distance(vehicle.current_position, station_node)
        # 逻辑：计算行驶时间
        travel_time = graph.get_travel_time(vehicle.current_position, station_node)
    
        # 逻辑：改变车辆状态为“前往充电站”
        vehicle.status = VehicleStatus.EN_ROUTE_TO_STATION
        # 逻辑：设定导航目标
        vehicle.target_node = station_node
        vehicle.remaining_distance = distance
        vehicle.remaining_time = travel_time
        # 逻辑：记录车辆要去哪个站，并设定充电目标为充满
        vehicle.current_station_id = station_node
        vehicle.charging_target = vehicle.max_battery  # Charge to full

    def _assign_task(
        self,  
        vehicle: Vehicle,
        task: Task,
        graph: CityGraph,
        current_time: float
    ):
        
            # 🔴 新增：如果货不够，不直接装货，而是先安排回库
        if vehicle.current_load < task.weight:
            # Step 1: Send to depot first
            self._send_to_depot(vehicle, current_time)
            # 记录该任务待处理（稍后重试）
            # 我们可以将 task 加入 vehicle.waiting_tasks 队列（需扩展 Vehicle 类）
            # 或者：更简单地，本帧不分配，下一轮自动重试（因 vehicle 会变 IDLE 后被再次调度）
            print(f"[INFO] Vehicle {vehicle.id} cannot serve task {task.id} now (load={vehicle.current_load}/{task.weight}), will return to depot.")
            return  # 不分配，等待回库后下次调度


        """Assign a task to a vehicle."""
        # 逻辑：计算从当前位置到任务点的距离
        distance = graph.get_distance(vehicle.current_position, task.location_node)
        # 逻辑：计算行驶时间
        travel_time = graph.get_travel_time(vehicle.current_position, task.location_node)
    
        # 逻辑：改变车辆状态为“前往做任务”
        vehicle.status = VehicleStatus.EN_ROUTE_TO_TASK
        # 逻辑：设定导航目标
        vehicle.target_node = task.location_node
        vehicle.remaining_distance = distance
        vehicle.remaining_time = travel_time
        # 逻辑：将车辆与任务绑定
        vehicle.current_task = task
        # 逻辑：更新车辆载重（装货）
        vehicle.load_cargo(task.weight)
        # 逻辑：更新任务状态为“已分配”
        task.assign(vehicle.id, current_time)

#_start_charging
    def _find_nearest_reachable_station(self, vehicle: Vehicle) -> Optional[int]:
        """Find nearest station that vehicle can reach."""
        best_station = None
        min_distance = float('inf')
        
        for station_node in self.stations.keys():
            distance = self.graph.get_distance(vehicle.current_position, station_node)
            if vehicle.has_enough_battery(distance) and distance < min_distance:
                min_distance = distance
                best_station = station_node
        
        return best_station
    
    def _send_to_station(self, vehicle: Vehicle, station_node: int):
        """Send vehicle to charging station."""
        distance = self.graph.get_distance(vehicle.current_position, station_node)
        travel_time = self.graph.get_travel_time(vehicle.current_position, station_node)
        
        vehicle.status = VehicleStatus.EN_ROUTE_TO_STATION
        vehicle.target_node = station_node
        vehicle.remaining_distance = distance
        vehicle.remaining_time = travel_time
        vehicle.current_station_id = station_node
        vehicle.charging_target = vehicle.max_battery
    
    def _record_stats(self):
        """Record current statistics."""
         # <--- 修改点 12: 统计时，`pending_tasks` 不应该包括影子任务 ---
        # `completed_tasks` 列表应仅包含父任务或非协同任务
        # `failed_tasks` 列表应仅包含父任务或非协同任务
        # 这要求 `_check_timeouts` 和 `_complete_task_delivery` 逻辑正确地将父任务/非协同任务添加到这些列表
        pending = len([t for t in self.all_tasks if t.is_pending() and (not t.is_cooperative or t.parent_id is None)])
        # --- 修改点 12 结束 ---
        completed = len(self.completed_tasks)
        failed = len(self.failed_tasks)
        avg_battery = np.mean([v.current_battery for v in self.vehicles])
        charging = len([v for v in self.vehicles if v.status == VehicleStatus.CHARGING])
        
        self.history['time'].append(self.current_time)
        self.history['pending_tasks'].append(pending)
        self.history['completed_tasks'].append(completed)
        self.history['failed_tasks'].append(failed)
        self.history['avg_battery'].append(avg_battery)
        self.history['vehicles_charging'].append(charging)
    
    def _print_status(self):
        """Print current status."""
          # <--- 修改点 13: 打印状态时也应该排除影子任务的计数 ---
        pending = len([t for t in self.all_tasks if t.is_pending() and (not t.is_cooperative or t.parent_id is None)])
        # --- 修改点 13 结束 ---
        completed = len(self.completed_tasks)
        failed = len(self.failed_tasks)
        
        print(f"Time: {self.current_time:.0f} min | "
              f"Pending: {pending} | Completed: {completed} | Failed: {failed}")
    
    def _print_final_results(self, results: Dict):
        """Print final simulation results."""
        print(f"\n{'='*60}")
        print("SIMULATION COMPLETE")
        print(f"{'='*60}")
        print(f"Strategy: {results['strategy']}")
        print(f"Total Tasks: {results['total_tasks']}")# 这个可能会包含影子任务，需要注意
        print(f"Completed: {results['completed_tasks']}")
        print(f"Failed: {results['failed_tasks']}")
        print(f"Total Cost: {results['total_cost']:.2f}")
        print(f"  - Distance Cost: {results['distance_cost']:.2f}")
        print(f"  - Charging Cost: {results['charging_cost']:.2f}")
        print(f"  - Delay Penalty: {results['delay_penalty']:.2f}")
        print(f"  - Failure Penalty: {results['failure_penalty']:.2f}")
        print(f"{'='*60}\n")

    def _update_charging_stations(self):
        """
        更新所有充电站的状态（清理已完成充电的车辆，释放卡槽）。
        对应 station.py 中的 _update_status 方法。
        """
        for station in self.stations.values():
            # 这里调用的是我们在 station.py 中也就是你上一步修改确认过的方法
            # 传入当前时间，让站点清理掉 finish_time <= current_time 的车辆
            station._update_status(self.current_time)

    


    def _send_to_depot(self, vehicle: Vehicle, current_time: float):
        """Send vehicle back to depot for refilling."""
        dist = self.graph.get_distance(vehicle.current_position, 0)
        travel_time = self.graph.get_travel_time(vehicle.current_position, 0)
        
        vehicle.status = VehicleStatus.RETURNING
        vehicle.target_node = 0
        vehicle.remaining_distance = dist
        vehicle.remaining_time = travel_time
        # 不设置 current_task，避免冲突
        vehicle.current_task = None
        # 注意：到达 depot 后，在 _update_vehicles 中会自动变为 IDLE 并 refill_cargo
    
    # <--- 修改点 14: 新增 _find_task_by_id 辅助方法 ---
    def _find_task_by_id(self, task_id: str) -> Optional[Task]:
        """通过任务ID查找任务对象。"""
        return self.tasks_by_id.get(task_id)
    # --- 修改点 14 结束 ---

    # <--- 修改点 15: 新增 _get_current_assignments_from_vehicles 辅助方法 ---
    def _get_current_assignments_from_vehicles(self) -> List[tuple[Vehicle, Task]]:
        """获取当前所有车辆被分配的任务列表，用于避免重复分配冲突。"""
        assignments = []
        for vehicle in self.vehicles:
            if vehicle.current_task and vehicle.status == VehicleStatus.EN_ROUTE_TO_TASK:
                assignments.append((vehicle, vehicle.current_task))
        return assignments
    # --- 修改点 15 结束 ---


    # 🔴 新增辅助函数：放在 _dispatch 下面即可
    def _find_best_generalized_station(self, vehicle: Vehicle) -> Optional[int]:
        """
        寻找广义成本最低的补能站（同时考虑距离、排队时间、换电/充电费用）。
        替代原本只看距离的 _find_nearest_reachable_station。
        """
        best_node = None
        min_gen_cost = float('inf')
        
        # 计算需要补多少电（充满）
        required_kwh = vehicle.max_battery - vehicle.current_battery
        if required_kwh <= 0:
            return None
        
        for node_id, station in self.stations.items():
            # 这里调用 vehicle.py 里新改的 get_charging_cost
            # 它返回 (综合成本, 总耗时)
            #gen_cost, total_time = vehicle.get_charging_cost(station, self.current_time, required_kwh)
            gen_cost, total_time = vehicle.get_charging_cost(
                self.graph, station, self.current_time, required_kwh
            )
            # 必须通过物理电量约束检查：能不能开到那个站？
            dist = self.graph.get_distance(vehicle.current_position, node_id)
            if vehicle.has_enough_battery(dist):
                if gen_cost < min_gen_cost:
                    min_gen_cost = gen_cost
                    best_node = node_id
                    
        return best_node
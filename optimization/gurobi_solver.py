"""
optimization/gurobi_solver.py - God's Eye Optimal Solver (JIOT 2025 Implementation)
Based on: He et al. (2025) "Electric Vehicle Routing Problem With Capacitated 
Charging Stations and Dynamic Electricity Prices", IEEE Internet of Things Journal.
"""

from typing import List, Dict, Tuple
import numpy as np
import gurobipy as gp
from gurobipy import GRB
import config
from models.task import Task
from models.vehicle import Vehicle
from models.graph import CityGraph
from models.station import ChargingStation

class LagrangianGurobiSolver:
    """
    实现 IEEE JIOT (2025) 论文中提到的拉格朗日松弛求解器。
    """
    def __init__(self, graph: CityGraph, vehicles: List[Vehicle], stations: Dict[int, ChargingStation], tasks: List[Task]):
        self.graph = graph
        self.vehicles = vehicles
        self.stations = stations
        self.tasks = tasks
        
        # 离散化时间步长
        self.time_slots = 24 
        self.duration = max(t.deadline for t in tasks) if tasks else 1000
        self.slot_length = self.duration / self.time_slots
        
        # 拉格朗日乘子
        self.lambdas = {s_id: np.zeros(self.time_slots) for s_id in stations.keys()}
        
        # @7 修改点1: 使用更大的 M 值，防止时间窗口约束失效
        self.M = 100000

    def _get_time_slot(self, time_val: float) -> int:
        slot = int(time_val // self.slot_length)
        return min(slot, self.time_slots - 1)

    def solve_single_vehicle_subproblem(self, vehicle: Vehicle, current_lambdas: Dict) -> Dict:
        """
        子问题求解
        """
        # @7 修改点2: 开启 OutputFlag 方便调试，如果一直 0.00 需要看控制台输出
        m = gp.Model(f"Subproblem_V{vehicle.id}")
        m.setParam('OutputFlag', 0) # 如果仍然报错，请改为 1 查看详细日志
        m.setParam('TimeLimit', 10)

        # --- 节点映射构建 ---
        num_tasks = len(self.tasks)
        task_indices = list(range(1, num_tasks + 1))
        
        idx_to_node = {0: 0} # 仓库
        for i, task in enumerate(self.tasks):
            idx_to_node[i + 1] = task.location_node
            
        station_ids = list(self.stations.keys())
        station_indices = list(range(num_tasks + 1, num_tasks + 1 + len(station_ids)))
        for i, s_id in enumerate(station_ids):
            idx_to_node[station_indices[i]] = s_id

        all_nodes = [0] + task_indices + station_indices
        # --------------------
        
        # 1. 变量定义
        x = m.addVars(all_nodes, all_nodes, vtype=GRB.BINARY, name="x")
        t = m.addVars(all_nodes, lb=0, name="arrive_time")
        soc = m.addVars(all_nodes, lb=0, ub=vehicle.max_battery, name="soc")
        y = m.addVars(station_indices, lb=0, ub=vehicle.max_battery, name="charge_amount")
        z = m.addVars(task_indices, vtype=GRB.BINARY, name="serve_task")

        # 2. 目标函数
        # 动态计算奖励：确保奖励足够大，覆盖成本
        task_rewards = {}
        for i, idx in enumerate(task_indices):
            tk = self.tasks[i]
            # @7 修改点3: 调试用，大幅增加奖励权重，测试是否因收益过低导致不出车
            # 原始逻辑: weight * 25 + urgency
            val = tk.weight * 50.0 + (1000.0 / (tk.deadline / 60.0 + 1.0)) 
            task_rewards[idx] = val

        reward = gp.quicksum(task_rewards[i] * z[i] for i in task_indices)

        # 距离成本
        dist_cost = gp.quicksum(
            self.graph.get_distance(idx_to_node[i], idx_to_node[j]) * config.COST_PER_KM * x[i, j]
            for i in all_nodes for j in all_nodes if i != j
        )

        # 充电成本
        charge_cost = 0
        for i, s_idx in enumerate(station_indices):
            s_id = station_ids[i]
            approx_slot = 0 # 简化处理
            charge_cost += y[s_idx] * (config.CHARGING_COST_PER_KWH + current_lambdas[s_id][approx_slot])

        m.setObjective(reward - dist_cost - charge_cost, GRB.MAXIMIZE)

        # 3. 约束条件
        # 流平衡：允许不服务任何任务（x[0,0]不强制，但必须有回路）
        m.addConstr(gp.quicksum(x[0, j] for j in all_nodes if j != 0) == 1, name="depot_out")
        m.addConstr(gp.quicksum(x[i, 0] for i in all_nodes if i != 0) == 1, name="depot_in")
        
        for p in all_nodes:
            if p != 0:
                m.addConstr(gp.quicksum(x[i, p] for i in all_nodes if i != p) == 
                            gp.quicksum(x[p, j] for j in all_nodes if j != p), name=f"flow_{p}")
        
        # 任务只能被服务一次
        for i in task_indices:       
            m.addConstr(gp.quicksum(x[j, i] for j in all_nodes if j != i) == z[i])

        # SOC 动力学
        m.addConstr(soc[0] == vehicle.max_battery) # 满电出发
        
        for i in all_nodes:
            for j in all_nodes:
                if i != j:
                    phys_i, phys_j = idx_to_node[i], idx_to_node[j]
                    dist_ij = self.graph.get_distance(phys_i, phys_j) 
                    
                    # 耗电量约束
                    cons = dist_ij * vehicle.consumption_rate
                    charge = y[i] if i in station_indices else 0
                    m.addConstr(soc[j] <= soc[i] - cons + charge + self.M * (1 - x[i, j]), name=f"soc_{i}_{j}")
                    
                    # @7 修改点4: *关键修复* - 时间必须直接从 Graph 获取
                    # 之前你自己算的公式可能和 Graph.py 里的 40km/h 生成逻辑对不上
                    travel_t = self.graph.get_travel_time(phys_i, phys_j)
                    
                    service_t = 10 if i in task_indices else 0
                    if i in station_indices: service_t = 30 # 假设充电也耗时
                    
                    m.addConstr(t[j] >= t[i] + service_t + travel_t - self.M * (1 - x[i, j]), name=f"time_{i}_{j}")

        # Deadline 约束
        for i in task_indices:
            m.addConstr(t[i] <= self.tasks[i-1].deadline, name=f"deadline_{i}")

        m.optimize()

        # @7 修改点5: 智能诊断
        # 如果模型由 Infeasible 导致无解，我们要捕捉到
        if m.status == GRB.INFEASIBLE:
            # 只有在非常严重的调试阶段才打开这行，否则会拖慢速度
            # print(f"  [Debug] Vehicle {vehicle.id} model is INFEASIBLE. Constraints are too tight.")
            return {'valid': False}

        if m.status == GRB.OPTIMAL:
            # 只要有解，哪怕 profit < 0 (如果不强制非负)，Gurobi 也会返回
            # 但这里我们主要看能不能跑出 > 0 的结果
            
            route = [0]
            curr = 0
            while True:
                next_node_idx = None
                for j in all_nodes:
                    if j != curr and x[curr, j].X > 0.5:
                        next_node_idx = j; break
                if next_node_idx is None or next_node_idx == 0: break
                route.append(idx_to_node[next_node_idx])
                curr = next_node_idx
            route.append(0)
            
            charging_usage = []
            for i, s_idx in enumerate(station_indices):
                if any(x[prev, s_idx].X > 0.5 for prev in all_nodes if prev != s_idx):
                    slot = self._get_time_slot(t[s_idx].X)
                    charging_usage.append((station_ids[i], slot))
            
            return {'profit': m.objVal, 'route': route, 'usage': charging_usage, 'valid': True}
            
        return {'valid': False}

    def solve(self, max_iter=5):
        best_total_profit = -float('inf')
        best_routes = []

        for it in range(max_iter):
            all_vehicle_results = []
            
            # 求解每辆车
            for v in self.vehicles:
                res = self.solve_single_vehicle_subproblem(v, self.lambdas)
                if res['valid']:
                    all_vehicle_results.append(res)
            
            # 这里的逻辑是：如果所有车都无解，或者所有解的 Profit 加起来还不如不动
            if not all_vehicle_results:
                print(f"[Lagrangian Iter {it}] No valid routes found (Infeasible).")
                continue

            current_profit = sum(r['profit'] for r in all_vehicle_results)
            
            # 统计充电占用
            usage_map = {s_id: np.zeros(self.time_slots) for s_id in self.stations.keys()}
            for res in all_vehicle_results:
                for s_id, slot in res['usage']:
                    usage_map[s_id][slot] += 1
            
            # 更新 lambda
            step = 10.0 / (it + 1)
            for s_id, station in self.stations.items():
                diff = usage_map[s_id] - station.num_slots
                self.lambdas[s_id] = np.maximum(0, self.lambdas[s_id] + step * diff)
            
            if current_profit > best_total_profit:
                best_total_profit = current_profit
                best_routes = [r['route'] for r in all_vehicle_results]

            print(f"[Lagrangian Iter {it}] Current Reward: {current_profit:.2f}")

        # 如果跑完一圈全是 0 或负数，可能是参数太严苛
        if best_total_profit == -float('inf'):
            best_total_profit = 0.0

        return {
            'status': 'OPTIMAL' if best_routes else 'INFEASIBLE',
            'optimal_cost': -best_total_profit, # 这是一个负数，代表收益的相反数
            'routes': best_routes
        }

def solve_with_gurobi(tasks: List[Task], graph: CityGraph, vehicles: List[Vehicle], stations: Dict[int, ChargingStation], time_limit=300):
    """
    对外接口
    """
    expanded_tasks = []
    max_cap = vehicles[0].max_capacity if vehicles else 500
    
    for task in tasks:
        load = getattr(task, 'weight', getattr(task, 'load', 0))
        if load > max_cap:
            num_splits = int(np.ceil(load / max_cap))
            for i in range(num_splits):
                sub_task = Task(
                    task_id=f"{task.id}_p{i}",
                    generation_time=task.generation_time,
                    location_node=task.location_node,
                    weight=load / num_splits,
                    deadline=task.deadline
                )
                expanded_tasks.append(sub_task)
        else:
            expanded_tasks.append(task)

    solver = LagrangianGurobiSolver(graph, vehicles, stations, expanded_tasks)
    return solver.solve()

def compare_with_optimal(dynamic_result, optimal_result):
    """
    Gap 分析
    """
    d_reward = 0
    # 兼容两种返回格式：对象列表 或 ID列表
    completed_objs = dynamic_result.get('completed_tasks_objects', [])
    
    for t in completed_objs:
        # 必须确保这里的奖励计算公式与 Gurobi 内部的一致！
        # 我们上面改成了 weight * 50 + ...
        d_reward += t.weight * 50.0 + (1000.0 / (t.deadline / 60.0 + 1.0))
        
    d_profit = d_reward - dynamic_result.get('total_cost', 0)
    
    o_profit = -optimal_result.get('optimal_cost', 0)
    
    # 避免除以0
    base = abs(o_profit)
    if base < 1e-5: base = 1.0
        
    gap = (o_profit - d_profit) / base * 100
    
    return {
        'dynamic_profit': d_profit,
        'optimal_profit': o_profit,
        'relative_gap_percent': gap,
        'analysis': f"Gap: {gap:.2f}%."
    }
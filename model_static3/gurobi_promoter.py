# gurobi_promoter.py
import gurobipy as gp
from gurobipy import GRB
import math
from typing import List, Dict
from dataclasses import dataclass

# ======== 评分权重 ========
REWARD_PER_KG = 100.0  
PENALTY_LATE = 50.0    
COST_DISTANCE = 1.0    

STRATEGY_NEARBY_FIRST = "NEARBY_FIRST"

@dataclass
class SolutionResult:
    status: str
    total_score: float      
    total_distance: float
    completed_tasks_ratio: float 
    vehicle_routes: Dict[int, List[int]] 
    charging_events: Dict[int, List[Dict]]
    task_assignments: Dict[int, List[Dict]] 

class GurobiPromoter:
    def __init__(self, city_graph, fleet, tasks, strategy: str = STRATEGY_NEARBY_FIRST):
        self.graph = city_graph
        self.fleet = fleet
        self.tasks = tasks
        
        self.node_ids = list(self.graph.graph.nodes())
        self.depot_id = self.graph.depot_id
        self.station_ids = self.graph.station_ids
        
        self.task_map = {} 
        self._map_tasks()

    def _map_tasks(self):
        """将任务就近映射到路网节点上"""
        for task in self.tasks:
            tx, ty = task.location_coords
            nearest_node = min(
                [n for n in self.node_ids if n != self.depot_id],
                key=lambda n: math.hypot(tx - self.graph.node_positions[n][0], ty - self.graph.node_positions[n][1])
            )
            self.task_map[task.task_id] = {
                'node_id': nearest_node, 
                'weight': task.cargo_weight,
                'ready_time': task.ready_time, 
                'deadline': task.time_window_end
            }

    def _get_travel_data(self, u, v):
        if u == v: return 0.0, 0.0
        edge_data = self.graph.graph.get_edge_data(u, v)
        if edge_data:
            return edge_data['distance'], edge_data['travel_time'] / 60.0
        return float('inf'), float('inf')

    def solve(self, time_limit: int = 120) -> SolutionResult:
        print("🔍 开始构建 Gurobi 纯净版静态优化模型 (消除对称性, 采用经典 VRP 公式)...")
        
        V = [v.vehicle_id for v in self.fleet.vehicles]
        v_cap = {v.vehicle_id: v.max_cargo_weight for v in self.fleet.vehicles}
        v_bat = {v.vehicle_id: v.battery_capacity for v in self.fleet.vehicles}
        v_cons = {v.vehicle_id: v.energy_consumption / 100.0 for v in self.fleet.vehicles}
        
        T = list(self.task_map.keys())
        N = self.node_ids
        S = self.station_ids
        
        # 提取连通边
        valid_edges = []
        for i in N:
            for j in N:
                if i != j and self._get_travel_data(i, j)[0] < 1000:
                    valid_edges.append((i, j))

        try:
            model = gp.Model("Global_EVRP_Clean")
            model.setParam('TimeLimit', time_limit)
            model.setParam('MIPGap', 0.05)
            # 强化启发式搜索，先找保底方案
            model.setParam('NoRelHeurTime', 10) 
            model.setParam('MIPFocus', 1) 
            model.setParam('OutputFlag', 1)

            # 放宽大 M，防止误切合法解
            M_time = 100.0 
            M_bat = 1000.0 
            
            # --- 1. 决策变量 ---
            x = model.addVars(V, valid_edges, vtype=GRB.BINARY, name="x")
            y = model.addVars(V, T, vtype=GRB.BINARY, name="y")
            
            arr = model.addVars(V, N, vtype=GRB.CONTINUOUS, lb=0, name="arr")
            bat_dep = model.addVars(V, N, vtype=GRB.CONTINUOUS, lb=0, name="bat_dep")
            late = model.addVars(T, vtype=GRB.CONTINUOUS, lb=0, name="late")

            # --- 2. 目标函数 (最大化综合收益) ---
            obj = gp.LinExpr()
            for t in T:
                tw = self.task_map[t]['weight']
                for v in V:
                    obj += REWARD_PER_KG * tw * y[v, t]
            for t in T:
                obj -= PENALTY_LATE * late[t]
            for v in V:
                for (i, j) in valid_edges:
                    dist, _ = self._get_travel_data(i, j)
                    obj -= COST_DISTANCE * dist * x[v, i, j]
            model.setObjective(obj, GRB.MAXIMIZE)

            # --- 3. 约束条件 ---
            for v in V:
                # [流量守恒]
                leave_depot = gp.quicksum(x[v, self.depot_id, j] for j in N if (self.depot_id, j) in valid_edges)
                model.addConstr(leave_depot <= 1)
                
                for i in N:
                    if i == self.depot_id: continue
                    in_flow = gp.quicksum(x[v, j, i] for j in N if (j, i) in valid_edges)
                    out_flow = gp.quicksum(x[v, i, j] for j in N if (i, j) in valid_edges)
                    model.addConstr(in_flow == out_flow)
                    model.addConstr(in_flow <= 1)
                    
                return_depot = gp.quicksum(x[v, i, self.depot_id] for i in N if (i, self.depot_id) in valid_edges)
                model.addConstr(leave_depot == return_depot)

                # [逻辑约束] 出门必有单，没单不出门
                tasks_assigned = gp.quicksum(y[v, t] for t in T)
                model.addConstr(tasks_assigned >= leave_depot)
                model.addConstr(tasks_assigned <= 100 * leave_depot)

                # [载重限制]
                model.addConstr(gp.quicksum(self.task_map[t]['weight'] * y[v, t] for t in T) <= v_cap[v])

                # [电池续航 (经典 MTZ 不等式)]
                model.addConstr(bat_dep[v, self.depot_id] == v_bat[v])
                for i in N:
                    model.addConstr(bat_dep[v, i] <= v_bat[v]) # 绝不能超过电池上限
                    for j in N:
                        if (i, j) not in valid_edges: continue
                        cost = self._get_travel_data(i, j)[0] * v_cons[v]
                        
                        # 确保到 j 的时候电量没扣成负的
                        model.addConstr(bat_dep[v, i] - cost >= -M_bat * (1 - x[v, i, j]))
                        
                        # 如果 j 不是充电站且不是仓库，那就不能充任何电 (离开电量 <= 到达电量)
                        if j not in S and j != self.depot_id:
                            model.addConstr(bat_dep[v, j] <= bat_dep[v, i] - cost + M_bat * (1 - x[v, i, j]))

                # [时间窗 (防止循环)]
                model.addConstr(arr[v, self.depot_id] == 0)
                SERVICE_TIME = 0.25
                for (i, j) in valid_edges:
                    if j == self.depot_id: continue
                    t_time = self._get_travel_data(i, j)[1]
                    model.addConstr(arr[v, j] >= arr[v, i] + t_time + SERVICE_TIME - M_time * (1 - x[v, i, j]))

            # [任务点关联约束]
            for t in T:
                # 一个任务最多只能1辆车去送
                model.addConstr(gp.quicksum(y[v, t] for v in V) <= 1)
                
                nid = self.task_map[t]['node_id']
                for v in V:
                    # 如果认领了任务，车必须经过对应的节点
                    visit_node = gp.quicksum(x[v, i, nid] for i in N if (i, nid) in valid_edges)
                    model.addConstr(y[v, t] <= visit_node)
                    
                    # 计算迟到扣分
                    r_time = self.task_map[t]['ready_time']
                    d_line = self.task_map[t]['deadline']
                    model.addConstr(arr[v, nid] >= r_time - M_time * (1 - y[v, t]))
                    model.addConstr(late[t] >= arr[v, nid] - d_line - M_time * (1 - y[v, t]))

            model.optimize()
            
            if model.status == GRB.INFEASIBLE:
                return SolutionResult("INFEASIBLE", 0, 0, 0, {}, {}, {})
                
            return self._parse_solution(model, x, y, arr, bat_dep)

        except Exception as e:
            import traceback; traceback.print_exc()
            return SolutionResult("ERROR", 0, 0, 0, {}, {}, {})

    def _parse_solution(self, model, x, y, arr, bat_dep):
        V = [v.vehicle_id for v in self.fleet.vehicles]
        T = list(self.task_map.keys())
        
        routes = {v: [] for v in V}
        charges = {v: [] for v in V}
        assigns = {t: [] for t in T}
        
        tot_dist = 0
        tot_weight = sum(self.task_map[t]['weight'] for t in T)
        served_weight = 0
        
        # 还原路径
        for v in V:
            curr = self.depot_id
            path = [curr]
            while True:
                next_node = None
                for j in self.node_ids:
                    # ⭐️ 核心修复：字典的 Key 是 (v, curr, j) 三元组，不是 (curr, j)
                    if (v, curr, j) in x.keys() and x[v, curr, j].X > 0.5:
                        next_node = j
                        break
                
                if not next_node or next_node == self.depot_id:
                    if next_node == self.depot_id and len(path) > 1: 
                        path.append(next_node)
                    break
                
                path.append(next_node)
                dist, _ = self._get_travel_data(curr, next_node)
                tot_dist += dist
                
                # 记录充电情况
                if next_node in self.station_ids:
                    # 获取这辆车的百公里耗电
                    vehicle_obj = self.fleet.get_vehicle_by_id(v)
                    v_cons = vehicle_obj.energy_consumption / 100.0
                    
                    # 离开电量减去 (上一站离开电量 - 路途消耗) = 充的电
                    arr_bat = bat_dep[v, curr].X - dist * v_cons
                    dep_bat = bat_dep[v, next_node].X
                    if dep_bat - arr_bat > 0.1:
                        charges[v].append({
                            'station': next_node, 
                            'energy': dep_bat - arr_bat, 
                            'time': arr[v, next_node].X
                        })
                curr = next_node
            routes[v] = path

        # 还原货物分配
        for t in T:
            for v in V:
                if y[v, t].X > 0.5:
                    assigns[t].append({'vehicle': v, 'weight': self.task_map[t]['weight']})
                    served_weight += self.task_map[t]['weight']
                    
        return SolutionResult(
            status="SUCCESS", 
            total_score=model.ObjVal, 
            total_distance=tot_dist,
            completed_tasks_ratio=served_weight / tot_weight if tot_weight > 0 else 0,
            vehicle_routes=routes, 
            charging_events=charges, 
            task_assignments=assigns
        )

# # graph_addchargemodel.py
# import networkx as nx
# import numpy as np
# from typing import Tuple, List, Dict, Optional, Any
# import random
# from networkx.readwrite import json_graph
# import json
# import os

# CHARGE_PILE_RATE = 0.45
# STATION_TYPE_RATIO = 0.3
# DEFAULT_CHARGING_RATE = 1.0
# DEFAULT_NUM_CHARGE_PILE = 6

# class CityGraphOptimized:
#     def __init__(self, city_size: float = 50.0, random_seed: int = 42):
#         self.city_size = city_size
#         self.graph = nx.DiGraph() 
#         self.node_positions = {}
#         self.depot_id = 0
#         self.station_ids = []
#         self.task_node_ids = []
#         self.all_node_ids = []
#         self.station_details = {}
#         self.next_node_id = 1
        
#         np.random.seed(random_seed)
#         random.seed(random_seed)
#         self._add_depot()
    
#     def _add_depot(self):
#         center = self.city_size / 2
#         self.graph.add_node(self.depot_id, node_type='depot')
#         self.node_positions[self.depot_id] = (center, center)
    
#     def generate_mixed_nodes(self, total_non_depot_nodes: int):
#         num_stations = max(1, int(total_non_depot_nodes * CHARGE_PILE_RATE))
#         num_tasks = total_non_depot_nodes - num_stations
        
#         temp_nodes = []
#         for _ in range(total_non_depot_nodes):
#             node_id = self.next_node_id
#             self.next_node_id += 1
#             x = np.random.uniform(0, self.city_size)
#             y = np.random.uniform(0, self.city_size)
#             temp_nodes.append({'id': node_id, 'pos': (x, y)})
        
#         for item in temp_nodes[:num_stations]:
#             nid, pos = item['id'], item['pos']
#             stype = 'BSS' if random.random() < STATION_TYPE_RATIO else 'RS'
#             self.graph.add_node(nid, node_type='station', station_type=stype)
#             self.node_positions[nid] = pos
#             self.station_ids.append(nid)
#             self.all_node_ids.append(nid)
#             self.station_details[nid] = {'type': stype, 'rate': DEFAULT_CHARGING_RATE}
            
#         for item in temp_nodes[num_stations:]:
#             nid, pos = item['id'], item['pos']
#             self.graph.add_node(nid, node_type='task')
#             self.node_positions[nid] = pos
#             self.task_node_ids.append(nid)
#             self.all_node_ids.append(nid)
            
#         self._build_edges()

#     def _build_edges(self):
#         nodes = list(self.graph.nodes())
#         for i, u in enumerate(nodes):
#             for v in nodes[i+1:]:
#                 # 为保证有解，建立完全图，但在实际寻路时距离过远的给予极高惩罚
#                 dist = np.sqrt((self.node_positions[u][0] - self.node_positions[v][0])**2 + 
#                                (self.node_positions[u][1] - self.node_positions[v][1])**2)
#                 time_cost = dist / 40.0 * 60
#                 self.graph.add_edge(u, v, distance=dist, travel_time=time_cost)
#                 self.graph.add_edge(v, u, distance=dist, travel_time=time_cost)

#     def print_network_status(self):
#         print(f"✅ 地图生成完毕: 节点总数 {len(self.graph.nodes())}, 充电站 {len(self.station_ids)} 个")

#     def save_to_file(self, filename: str):
#         data = json_graph.node_link_data(self.graph, edges="links")
#         metadata = {
#             "city_size": self.city_size, "depot_id": self.depot_id,
#             "station_ids": self.station_ids, "task_node_ids": self.task_node_ids,
#             "all_node_ids": self.all_node_ids, "station_details": self.station_details,
#             "node_positions": self.node_positions
#         }
#         with open(filename, 'w', encoding='utf-8') as f:
#             json.dump({"graph_data": data, "metadata": metadata}, f)

#     @classmethod
#     def load_from_file(cls, filename: str) -> 'CityGraphOptimized':
#         with open(filename, 'r', encoding='utf-8') as f:
#             data = json.load(f)
#         meta = data["metadata"]
#         instance = cls.__new__(cls)
#         instance.city_size = meta["city_size"]
#         instance.depot_id = meta["depot_id"]
#         instance.station_ids = [int(x) for x in meta["station_ids"]]
#         instance.task_node_ids = [int(x) for x in meta["task_node_ids"]]
#         instance.all_node_ids = [int(x) for x in meta["all_node_ids"]]
#         instance.station_details = {int(k): v for k, v in meta["station_details"].items()}
#         instance.node_positions = {int(k): tuple(v) for k, v in meta["node_positions"].items()}
#         instance.graph = json_graph.node_link_graph(data["graph_data"], edges="links")
#         return instance

#graph_addchargemodel.py
import networkx as nx
import numpy as np
from typing import Tuple, List, Dict, Optional, Any
import random
from networkx.readwrite import json_graph
import json

# ====================  全局参数配置区 ====================

# 【节点分布】
CHARGE_PILE_RATE = 0.45       # 35% 的节点是补给站
STATION_TYPE_RATIO = 0.3      # 补给站中 30% 是换电站 (BSS)

# 【充电 (RS) 基础参数】
DEFAULT_CHARGING_RATE = 1.0   # kWh/min
DEFAULT_NUM_CHARGE_PILE = 6   # 桩数

# 【电价参数 - 核心修改】
# 平段电价 (Base Price)
FLAT_PRICE_PER_KWH = 0.6702   
# 将此值赋给全局常量，代表基准
CHARGING_COST_PER_KWH = FLAT_PRICE_PER_KWH 

# 服务费 (固定每次)
CHARGING_TIPS = 1.2           # 元/次

# 【电价时段定义 (Time-of-Use)】
# 格式：(start_hour, end_hour, multiplier)
# 注意：时间段左闭右开 [start, end)
PEAK_HOURS_ROADS = [(7, 9), (16, 18)]       # 路况高峰
PEAK_COEFFICIENT_ROADS = 1.5

# 电价时段
ELECTRICITY_PEAK_HOURS = [(10, 12), (14, 19)]       # 高峰: 1.7x
ELECTRICITY_FLAT_HOURS = [(8, 10), (12, 14), (19, 24)] # 平段: 1.0x
ELECTRICITY_VALLEY_HOURS = [(0, 8)]                 # 低谷: 0.38x

PRICE_MULTIPLIER_PEAK = 1.7
PRICE_MULTIPLIER_FLAT = 1.0
PRICE_MULTIPLIER_VALLEY = 0.38

# 【换电 (BSS) 参数】
SWAP_TIME_FIXED = 5.0
SWAP_COST_FIXED = 55.0

# 【路况等级】
ROAD_LEVELS = {
    'busy': {'coefficient': 1.4, 'description': '繁忙'},
    'normal': {'coefficient': 1.0, 'description': '普通'},
    'smooth': {'coefficient': 0.8, 'description': '畅通'}
}

class CityGraphOptimized:
    """
    终极版城市路网 (v4 - 分时电价模型):
    1. 节点类型：Depot, RS, BSS, Task
    2. 补给站密度：5%``
    3. 动态路况：基于度数 + 早晚高峰
    4. 【新增】动态电价：峰/平/谷三段式 + 固定服务费
    """
    
    def __init__(self, city_size: float = 50.0, random_seed: int = 42):
        self.city_size = city_size
        self.graph = nx.DiGraph() 
        self.node_positions = {}
        
        self.depot_id = 0
        self.station_ids = []
        self.task_node_ids = []
        self.all_node_ids = []
        
        self.station_details = {}
        self.next_node_id = 1
        self.one_way_edges = [] 
        
        np.random.seed(random_seed)
        random.seed(random_seed)
        
        self._add_depot()
        self.current_time = 0.0 # 当前时间 (小时)
        self.busy_threshold = 0.7
        self.smooth_threshold = 0.4
    
    def _add_depot(self):
        center = self.city_size / 2
        self.graph.add_node(self.depot_id, node_type='depot')
        self.node_positions[self.depot_id] = (center, center)
    
    def generate_mixed_nodes(self, total_non_depot_nodes: int):
        if total_non_depot_nodes <= 0: return

        num_stations = max(1, int(total_non_depot_nodes * CHARGE_PILE_RATE))
        num_tasks = total_non_depot_nodes - num_stations
        
        temp_nodes = []
        for _ in range(total_non_depot_nodes):
            node_id = self.next_node_id
            self.next_node_id += 1
            x = np.random.uniform(0, self.city_size)
            y = np.random.uniform(0, self.city_size)
            temp_nodes.append({'id': node_id, 'pos': (x, y)})
        
        random.shuffle(temp_nodes)
        station_candidates = temp_nodes[:num_stations]
        task_candidates = temp_nodes[num_stations:]
        
        for item in station_candidates:
            nid = item['id']
            pos = item['pos']
            is_swap = random.random() < STATION_TYPE_RATIO
            stype = 'BSS' if is_swap else 'RS'
            
            self.graph.add_node(nid, node_type='station', station_type=stype)
            self.node_positions[nid] = pos
            self.station_ids.append(nid)
            self.all_node_ids.append(nid)
            
            if stype == 'RS':
                self.station_details[nid] = {
                    'type': 'RS',
                    'num_charge_pile': DEFAULT_NUM_CHARGE_PILE,
                    'charging_rate': DEFAULT_CHARGING_RATE,
                    'base_cost_per_kwh': CHARGING_COST_PER_KWH, # 存储平段基准价
                    'service_fee': CHARGING_TIPS
                }
            else:
                self.station_details[nid] = {
                    'type': 'BSS',
                    'swap_time': SWAP_TIME_FIXED,
                    'swap_cost': SWAP_COST_FIXED
                }
        
        for item in task_candidates:
            nid = item['id']
            pos = item['pos']
            self.graph.add_node(nid, node_type='task')
            self.node_positions[nid] = pos
            self.task_node_ids.append(nid)
            self.all_node_ids.append(nid)
        
        self._build_edges()

    def _build_edges(self):
        nodes = list(self.graph.nodes())
        for i, node1 in enumerate(nodes):
            for node2 in nodes[i+1:]:
                self._add_bidirectional_edge(node1, node2)
        self._classify_all_roads()
        self._update_all_travel_times()

    def _add_bidirectional_edge(self, u, v):
        distance = self._calculate_distance(u, v)
        base_time = distance / 40.0 * 60
        self.graph.add_edge(u, v, distance=distance, base_travel_time=base_time, 
                            travel_time=base_time, is_congested=False)
        self.graph.add_edge(v, u, distance=distance, base_travel_time=base_time, 
                            travel_time=base_time, is_congested=False)

    def _connect_new_node(self, new_node_id: int, max_connection_dist: float = None):
        if max_connection_dist is None: max_connection_dist = self.city_size * 0.3
        for node_id in self.graph.nodes():
            if node_id == new_node_id: continue
            dist = self._calculate_distance(new_node_id, node_id)
            if dist <= max_connection_dist:
                self._add_bidirectional_edge(new_node_id, node_id)
        self._classify_all_roads()
        self._update_all_travel_times()
    
    def _calculate_distance(self, node1: int, node2: int) -> float:
        pos1 = self.node_positions[node1]
        pos2 = self.node_positions[node2]
        return np.sqrt((pos1[0] - pos2[0])**2 + (pos1[1] - pos2[1])**2)
    
    def _classify_all_roads(self):
        if self.graph.number_of_edges() == 0: return
        undirected_graph = self.graph.to_undirected()
        node_degrees = dict(undirected_graph.degree())
        seen_edges = set()
        road_complexity = []
        
        for u, v in self.graph.edges():
            edge_key = tuple(sorted((u, v)))
            if edge_key in seen_edges: continue
            seen_edges.add(edge_key)
            complexity = node_degrees[u] + node_degrees[v]
            road_complexity.append((edge_key, complexity))
        
        road_complexity.sort(key=lambda x: x[1], reverse=True)
        total_unique_roads = len(road_complexity)
        if total_unique_roads == 0: return

        busy_count = int(total_unique_roads * (1 - self.busy_threshold))
        smooth_count = int(total_unique_roads * self.smooth_threshold)
        
        for idx, ((u, v), complexity) in enumerate(road_complexity):
            if idx < busy_count: level = 'busy'
            elif idx >= total_unique_roads - smooth_count: level = 'smooth'
            else: level = 'normal'
            
            coefficient = ROAD_LEVELS[level]['coefficient']
            if self.graph.has_edge(u, v):
                self.graph[u][v]['road_level'] = level
                self.graph[u][v]['normal_congestion_coefficient'] = coefficient
            if self.graph.has_edge(v, u):
                self.graph[v][u]['road_level'] = level
                self.graph[v][u]['normal_congestion_coefficient'] = coefficient

    def add_random_one_way_streets(self, num_one_ways: int = 3) -> List[Tuple[int, int]]:
        successful_one_ways = []
        attempts = 0
        candidates = [(u, v) for u, v in self.graph.edges() if u < v and self.graph.has_edge(v, u)]
        if len(candidates) < num_one_ways: return successful_one_ways

        random.shuffle(candidates)
        for u, v in candidates:
            if len(successful_one_ways) >= num_one_ways or attempts >= 100: break
            attempts += 1
            
            self.graph.remove_edge(v, u)
            is_safe = True
            for node in self.all_node_ids:
                if not nx.has_path(self.graph, self.depot_id, node) or \
                   not nx.has_path(self.graph, node, self.depot_id):
                    is_safe = False
                    break
            
            if is_safe:
                successful_one_ways.append((u, v))
                self.one_way_edges.append((u, v))
            else:
                attrs = self.graph[u][v]
                self.graph.add_edge(v, u, **attrs)
        
        self._update_all_travel_times()
        return successful_one_ways

    # ==================== 时间与电价逻辑 ====================

    def set_current_time(self, time_hours: float):
        """设置当前时间，并自动更新路况权重"""
        self.current_time = time_hours % 24
        self._update_all_travel_times()

    def _is_road_peak(self) -> bool:
        t = self.current_time % 24
        return any(start <= t < end for start, end in PEAK_HOURS_ROADS)

    def _get_electricity_price_multiplier(self, time_hours: float = None) -> float:
        """
        根据时间获取电价倍数
        返回: 1.7 (高峰), 1.0 (平段), 0.38 (低谷)
        """
        if time_hours is None:
            t = self.current_time % 24
        else:
            t = time_hours % 24
        
        # 检查高峰
        for start, end in ELECTRICITY_PEAK_HOURS:
            if start <= t < end:
                return PRICE_MULTIPLIER_PEAK
        
        # 检查平段
        for start, end in ELECTRICITY_FLAT_HOURS:
            # 处理跨天情况 (虽然这里没有，但为了健壮性)
            if start <= t < end:
                return PRICE_MULTIPLIER_FLAT
                
        # 检查低谷
        for start, end in ELECTRICITY_VALLEY_HOURS:
            if start <= t < end:
                return PRICE_MULTIPLIER_VALLEY
        
        # 默认 fallback 到平段 (防止未覆盖的时间点)
        return PRICE_MULTIPLIER_FLAT

    def _update_all_travel_times(self):
        """仅更新路况通行时间"""
        commute_coef = PEAK_COEFFICIENT_ROADS if self._is_road_peak() else 1.0
        for u, v in self.graph.edges():
            edge = self.graph[u][v]
            base = edge.get('base_travel_time', 0)
            normal = edge.get('normal_congestion_coefficient', 1.0)
            edge['travel_time'] = base * normal * commute_coef
            edge['current_road_coefficient'] = commute_coef
    


    def get_shortest_path(self, start_node, end_node):
        """
        计算两点间的最短路径距离和路径列表。
        返回: (distance, path_list)
        如果不可达，返回 (float('inf'), [])
        """
        import networkx as nx
        try:
            # 【关键修改】将 weight='weight' 改为 weight='distance'
            path = nx.shortest_path(self.graph, source=start_node, target=end_node, weight='distance')
            distance = nx.path_weight(self.graph, path, weight='distance')
            return distance, path
        except nx.NetworkXNoPath:
            return float('inf'), []
        except KeyError:
            # 防止万一某些边真的没有 distance 属性
            return float('inf'), []

    # ====================  增强版查询接口 ====================

    def get_station_info(self, node_id: int, time_hours: float = None) -> Optional[Dict[str, Any]]:
        """
        获取站点信息。如果是充电站，会根据当前时间（或指定时间）计算实时电价和预估费用。
        
        返回示例 (RS):
        {
            'type': 'RS',
            'num_charge_pile': 3,
            'charging_rate': 1.0,
            'base_cost_per_kwh': 0.6702,
            'current_price_multiplier': 1.7,  # 动态倍数
            'current_price_per_kwh': 1.1393,  # 动态单价
            'service_fee': 1.2,
            'calc_cost_func': lambda kwh: ... # 方便调用的计算函数
        }
        """
        if node_id not in self.station_ids:
            return None
        
        info = self.station_details.get(node_id).copy() # 复制一份避免修改原数据
        
        if info['type'] == 'RS':
            multiplier = self._get_electricity_price_multiplier(time_hours)
            current_unit_price = info['base_cost_per_kwh'] * multiplier
            
            info['current_price_multiplier'] = multiplier
            info['current_price_per_kwh'] = current_unit_price
            
            # 添加一个便捷计算函数
            def calculate_total_cost(kwh: float) -> float:
                return (kwh * current_unit_price) + info['service_fee']
            
            info['calculate_total_cost'] = calculate_total_cost
            info['price_period'] = self._get_period_name(multiplier)
            
        return info

    def _get_period_name(self, multiplier: float) -> str:
        if abs(multiplier - PRICE_MULTIPLIER_PEAK) < 0.01: return "Peak (高峰)"
        if abs(multiplier - PRICE_MULTIPLIER_VALLEY) < 0.01: return "Valley (低谷)"
        return "Flat (平段)"

    def get_network_statistics(self) -> Dict[str, Any]:
        rs_count = sum(1 for nid in self.station_ids if self.station_details[nid]['type'] == 'RS')
        bss_count = sum(1 for nid in self.station_ids if self.station_details[nid]['type'] == 'BSS')
        total_non_depot = len(self.all_node_ids)
        actual_rate = (len(self.station_ids) / total_non_depot) if total_non_depot > 0 else 0
        
        return {
            'total_nodes': len(self.graph.nodes()),
            'total_stations': len(self.station_ids),
            'rs_count': rs_count,
            'bss_count': bss_count,
            'task_nodes': len(self.task_node_ids),
            'target_rate': CHARGE_PILE_RATE,
            'actual_rate': actual_rate,
            'one_way_edges': len(self.one_way_edges),
            'current_time': self.current_time
        }

    def print_network_status(self):
        stats = self.get_network_statistics()
        mult = self._get_electricity_price_multiplier()
        period = self._get_period_name(mult)
        
        print("\n" + "="*60)
        print(f" 城市路网状态报告 (v4 - 分时电价版) @ {stats['current_time']:.1f}:00")
        print("="*60)
        print(f" 当前电价时段: {period} (倍数: {mult}x)")
        print(f"   实时电价: {CHARGING_COST_PER_KWH * mult:.4f} 元/kWh (+{CHARGING_TIPS}元服务费)")
        print("-" * 40)
        print(f" 补给站总数: {stats['total_stations']} (占比: {stats['actual_rate']*100:.1f}%)")
        print(f"   ├─ 充电站 (RS): {stats['rs_count']}")
        print(f"   └─ 换电站 (BSS): {stats['bss_count']}")
        print(f" 普通任务点: {stats['task_nodes']}")
        print(f" 单行线: {stats['one_way_edges']} |  连通性: yes")
        print("="*60 + "\n")

########kejia
    def _get_travel_data(self, u, v):
        edge_data = self.graph.graph[u][v]
        dist = edge_data['distance']
        # 直接使用已经计算好包含拥堵和时段的 travel_time
        final_time = edge_data.get('travel_time', edge_data['base_travel_time'])
        return dist, final_time * 1.1  # 仅保留 1.1 的安全缓冲
    
    def validate_connectivity(self):
        """
        增强版验证：
        1. 仓库 <-> 所有节点 (双向可达)
        2. 【新增】所有节点 -> 至少一个充电站 (确保能补电)
        3. 【新增】所有充电站 -> 仓库 (确保补完电能回家)
        """
        unreachable_from_depot = []
        unreachable_to_depot = []
        unreachable_to_any_station = [] # 新增：去了就找不到充电站的点
        station_unreachable_to_depot = [] # 新增：充电站回不了家的点
        
        # station_ids = [n for n, data in self.nodes.items() if data.get('type') in ['RS', 'BSS']]
        station_ids = [
            n for n, data in self.graph.nodes(data=True) 
            if data.get('node_type') == 'station' and data.get('station_type') in ['RS', 'BSS']
        ]
        
        if not station_ids:
            print("⚠️  警告：地图中没有检测到充电站 (RS/BSS)，安全阈值计算将失效！")
            # 如果没有充电站，所有依赖充电的逻辑都会挂，这里可以选择直接报错或跳过
            
        # 1. 检查仓库 <-> 所有节点
        for node_id, data in self.graph.nodes(data=True):
            if node_id == self.depot_id: continue
            
            # 去程
            dist, _ = self.get_shortest_path(self.depot_id, node_id)
            if dist == float('inf'):
                unreachable_from_depot.append(node_id)
            
            # 回程
            dist, _ = self.get_shortest_path(node_id, self.depot_id)
            if dist == float('inf'):
                unreachable_to_depot.append(node_id)
                
        # 2. 【核心修复】检查所有普通节点/任务点 是否能到达【至少一个】充电站
        # 注意：仓库本身如果有充电桩则忽略，这里主要检查任务点
        for node_id, data in self.graph.nodes(data=True):
            if node_id == self.depot_id: continue
            if data.get('type') in ['RS', 'BSS']: continue # 充电站自己不用查自己
            
            can_reach_station = False
            for s_id in station_ids:
                dist, _ = self.get_shortest_path(node_id, s_id)
                if dist != float('inf'):
                    can_reach_station = True
                    break
            
            if not can_reach_station:
                unreachable_to_any_station.append(node_id)
        
        # 3. 检查充电站是否能回仓库 (防止进了充电站出不来)
        for s_id in station_ids:
            dist, _ = self.get_shortest_path(s_id, self.depot_id)
            if dist == float('inf'):
                station_unreachable_to_depot.append(s_id)

        # 报告结果
        has_error = False
        if unreachable_from_depot:
            print(f"❌ 错误：{len(unreachable_from_depot)} 个节点无法从仓库到达: {unreachable_from_depot[:5]}...")
            has_error = True
        if unreachable_to_depot:
            print(f"❌ 错误：{len(unreachable_to_depot)} 个节点无法返回仓库: {unreachable_to_depot[:5]}...")
            has_error = True
            
        # ⭐️ 新增的错误报告
        if unreachable_to_any_station:
            print(f"❌ 致命错误：{len(unreachable_to_any_station)} 个节点是'电力死胡同' (无法到达任何充电站)!")
            print(f"   受影响节点: {unreachable_to_any_station}")
            print(f"   这将导致 gurobi_promoter 中 margin=9999，求解器拒绝访问这些点。")
            has_error = True
            
        if station_unreachable_to_depot:
            print(f"❌ 错误：{len(station_unreachable_to_depot)} 个充电站无法返回仓库: {station_unreachable_to_depot}")
            has_error = True

        if has_error:
            print("\n💡 建议：检查单行线设置，或移除这些孤立节点/充电站。")
            return False
        
        print("✅ 地图连通性验证完全通过 (含电力补给路径检查)")
        return True
    
    def cleanup_unreachable_nodes(self, max_removal_ratio=0.15):
        """
        【带熔断保护的补救措施】
        自动删除无法到达充电站的节点，但如果坏点太多，则拒绝执行并报错。
        
        参数:
        max_removal_ratio: 允许删除的最大节点比例 (默认 15%)。超过此值说明地图生成逻辑有严重缺陷。
        """
       # 从 self.graph 中读取节点属性
        station_ids = [
            n for n, data in self.graph.nodes(data=True) 
             if data.get('node_type') == 'station' and data.get('station_type') in ['RS', 'BSS']
            ]
        if not station_ids:
            print("❌ 致命错误：地图中没有充电站，无法进行连通性检查！")
            return False

        nodes_to_remove = []
        total_checkable_nodes = 0 # 只统计非仓库、非充电站的普通节点

        # 1. 扫描坏点
        for node_id, data in self.graph.nodes(data=True):
            if node_id == self.depot_id: continue
    
    # 判断是否为充电站 (根据你生成代码的逻辑)
            if data.get('node_type') == 'station' and data.get('station_type') in ['RS', 'BSS']:
                continue
        
            total_checkable_nodes += 1
            
            can_reach_station = False
            for s_id in station_ids:
                dist, _ = self.get_shortest_path(node_id, s_id)
                if dist != float('inf'):
                    can_reach_station = True
                    break
            
            if not can_reach_station:
                nodes_to_remove.append(node_id)

        # 2. 【熔断检查】计算比例
        if total_checkable_nodes == 0:
            print("⚠️  警告：没有可检查的普通节点。")
            return True

        removal_ratio = len(nodes_to_remove) / total_checkable_nodes

        print(f"🔍 连通性扫描完成：发现 {len(nodes_to_remove)} 个电力死胡同节点 (共 {total_checkable_nodes} 个普通节点)。")
        print(f"   坏点比例：{removal_ratio:.2%}")

        if removal_ratio > max_removal_ratio:
            print(f"\n🛑 【触发熔断保护】")
            print(f"   坏点比例 ({removal_ratio:.2%}) 超过了允许阈值 ({max_removal_ratio:.2%})。")
            print(f"   拒绝自动删除，因为这将严重破坏地图完整性。")
            print(f"\n💡 建议调整地图生成参数：")
            print(f"   1. 降低单行线比例 (当前可能太高)。")
            print(f"   2. 增加充电站数量或随机分布密度。")
            print(f"   3. 增加路网连接度 (平均每个节点的出度)。")
            return False

        # 3. 执行删除 (如果比例安全)
                # ... (前面的扫描逻辑保持不变) ...

        if not nodes_to_remove:
            print("✅ 无需清理，所有节点均连通充电站。")
            return True

        print(f"\n🗑️ 坏点比例在安全范围内，正在执行自动切除手术...")
        
        for nid in nodes_to_remove:
            # 1. 从图中移除节点 (NetworkX 会自动移除关联的边)
            self.graph.remove_node(nid)
            
            # 2. 从位置字典移除
            if nid in self.node_positions:
                del self.node_positions[nid]
            
            # 3. 从列表标记中移除
            if nid in self.task_node_ids:
                self.task_node_ids.remove(nid)
            if nid in self.all_node_ids:
                self.all_node_ids.remove(nid)
            if nid in self.station_ids: # 以防万一
                self.station_ids.remove(nid)

        print(f"   ✅ 成功移除 {len(nodes_to_remove)} 个节点。")
        # 注意：不要操作 self.edges，也不要打印 len(self.nodes)
        print(f"   剩余有效节点数：{len(self.graph.nodes())}")
        return True

    #     # ====================  地图持久化 (保存/读取) ====================

    # def save_to_file(self, filename: str):
    #     """
    #     将当前城市路网保存为 JSON 文件。
    #     注意：会自动剔除无法序列化的对象（如 lambda 函数）。
    #     """
    #     # 1. 深度复制图，避免修改原图
    #     # 我们需要清理掉 get_station_info 中动态添加的 lambda 函数，因为 JSON 无法保存函数
    #     temp_graph = self.graph.copy()
        
    #     for u, v in temp_graph.edges():
    #         if 'calculate_total_cost' in temp_graph[u][v]:
    #             del temp_graph[u][v]['calculate_total_cost']
        
    #     for node in temp_graph.nodes():
    #         if 'calculate_total_cost' in temp_graph.nodes[node]:
    #             del temp_graph.nodes[node]['calculate_total_cost']

    #     # 2. 转换为 JSON 兼容格式
    #     data = json_graph.node_link_data(temp_graph)
        
    #     # 3. 额外保存一些类的状态信息（非图结构数据）
    #     metadata = {
    #         "city_size": self.city_size,
    #         "depot_id": self.depot_id,
    #         "station_ids": self.station_ids,
    #         "task_node_ids": self.task_node_ids,
    #         "all_node_ids": self.all_node_ids,
    #         "station_details": self.station_details,
    #         "one_way_edges": self.one_way_edges,
    #         "current_time": self.current_time,
    #         "node_positions": self.node_positions,  # 必须保存节点位置
    #         "version": "1.0"  # 添加版本号以便未来兼容性检查
    #     }
        
    #     final_data = {
    #         "graph_data": data,
    #         "metadata": metadata
    #     }

    #     # 4. 写入文件
    #     with open(filename, 'w', encoding='utf-8') as f:
    #         json.dump(final_data, f, indent=2, ensure_ascii=False)
        
    #     print(f"✅ 地图已成功保存至: {filename}")

    # @classmethod
    # def load_from_file(cls, filename: str, auto_rebuild: bool = True) -> 'CityGraphOptimized':
    #     """
    #     从 JSON 文件加载城市路网。
        
    #     参数:
    #         filename: JSON文件路径
    #         auto_rebuild: 如果文件损坏或版本不兼容，是否自动重新生成（默认True）
    #                      设为False时，出错会抛出异常
        
    #     返回:
    #         CityGraphOptimized 实例
            
    #     异常:
    #         FileNotFoundError: 文件不存在
    #         ValueError: 文件损坏且 auto_rebuild=False
    #         json.JSONDecodeError: JSON格式错误
    #     """
    #     try:
    #         with open(filename, 'r', encoding='utf-8') as f:
    #             final_data = json.load(f)
    #     except FileNotFoundError:
    #         raise FileNotFoundError(f"地图文件 '{filename}' 不存在")
    #     except json.JSONDecodeError as e:
    #         if auto_rebuild:
    #             print(f"⚠️  地图文件 '{filename}' 格式损坏（JSON错误），需要重新生成")
    #             return None  # 返回None让调用者知道需要重新生成
    #         else:
    #             raise json.JSONDecodeError(f"地图文件JSON格式错误: {e}", e.doc, e.pos)
        
    #     # 验证数据结构完整性
    #     if "graph_data" not in final_data or "metadata" not in final_data:
    #         if auto_rebuild:
    #             print(f"⚠️  地图文件 '{filename}' 结构不完整，缺少必要字段")
    #             return None
    #         else:
    #             raise ValueError(f"地图文件结构错误：缺少 'graph_data' 或 'metadata'")
        
    #     graph_data = final_data["graph_data"]
    #     metadata = final_data["metadata"]
        
    #     # 验证版本兼容性（未来扩展用）
    #     file_version = metadata.get("version", "0.0")
    #     if file_version != "1.0":
    #         print(f"⚠️  地图文件版本 '{file_version}' 与当前代码版本 '1.0' 不一致，可能存在兼容性问题")
        
    #     # 1. 创建空实例（绕过__init__，手动恢复所有属性）
    #     instance = cls.__new__(cls) 
        
    #     # 2. 恢复基础属性（带默认值和验证）
    #     required_fields = {
    #         "city_size": 50.0,
    #         "depot_id": 0,
    #         "station_ids": [],
    #         "task_node_ids": [],
    #         "all_node_ids": [],
    #         "station_details": {},
    #         "one_way_edges": [],
    #         "current_time": 0.0,
    #         "node_positions": {}  # 关键字段！
    #     }
        
    #     missing_critical = []
    #     for field, default_val in required_fields.items():
    #         if field in metadata:
    #             setattr(instance, field, metadata[field])
    #         else:
    #             missing_critical.append(field)
    #             setattr(instance, field, default_val)
        
    #     # 警告缺失的字段
    #     if missing_critical:
    #         warning_msg = f"地图文件缺少以下字段，使用默认值: {', '.join(missing_critical)}"
    #         print(f"⚠️  {warning_msg}")
    #         if "node_positions" in missing_critical and not auto_rebuild:
    #             raise ValueError(f"地图文件缺少关键字段 'node_positions'，无法继续。请删除文件重新生成。")
        
    #     # 3. 恢复图结构
    #     try:
    #         instance.graph = json_graph.node_link_graph(graph_data)
    #     except Exception as e:
    #         if auto_rebuild:
    #             print(f"⚠️  地图文件图结构损坏: {e}")
    #             return None
    #         else:
    #             raise ValueError(f"无法从JSON恢复图结构: {e}")
        
    #     # 4. 【关键验证】检查 node_positions 与图节点的一致性
    #     graph_nodes = set(instance.graph.nodes())
    #     position_nodes = set(instance.node_positions.keys())
        
    #     # 检查是否有节点缺少位置信息
    #     missing_positions = graph_nodes - position_nodes
    #     if missing_positions:
    #         error_msg = f"以下节点缺少位置信息: {sorted(list(missing_positions))[:10]}"
    #         if len(missing_positions) > 10:
    #             error_msg += f" 等共{len(missing_positions)}个节点"
            
    #         if auto_rebuild:
    #             print(f"⚠️  {error_msg}")
    #             print(f"    地图数据不完整，建议重新生成")
    #             return None
    #         else:
    #             raise ValueError(f"{error_msg}。请删除地图文件重新生成。")
        
    #     # 检查是否有额外的未使用位置（警告级别，不阻断）
    #     extra_positions = position_nodes - graph_nodes
    #     if extra_positions:
    #         print(f"⚠️  地图文件包含 {len(extra_positions)} 个未使用的节点位置，将被忽略")
    #         # 清理无用的位置数据
    #         for node in list(extra_positions):
    #             del instance.node_positions[node]
        
    #     # 5. 验证关键边属性是否存在
    #     sample_edges = list(instance.graph.edges())[:5]
    #     missing_edge_attrs = []
    #     for u, v in sample_edges:
    #         edge_data = instance.graph[u][v]
    #         if 'distance' not in edge_data:
    #             missing_edge_attrs.append('distance')
    #         if 'travel_time' not in edge_data and 'base_travel_time' not in edge_data:
    #             missing_edge_attrs.append('travel_time/base_travel_time')
        
    #     if missing_edge_attrs:
    #         unique_missing = list(set(missing_edge_attrs))
    #         print(f"⚠️  部分边缺少属性: {', '.join(unique_missing)}，可能导致路径计算错误")
        
    #     # 6. 重新绑定动态方法（可选）
    #     # 比如重新给 RS 节点绑定 calculate_total_cost lambda（实际使用时再计算）
        
    #     # 7. 验证通过后的最终状态设置
    #     instance.next_node_id = max(instance.all_node_ids) + 1 if instance.all_node_ids else 1
        
    #     print(f"📂 地图已成功从 '{filename}' 加载")
    #     print(f"    节点数: {len(instance.graph.nodes())}, 边数: {len(instance.graph.edges())}")
    #     print(f"    充电站: {len(instance.station_ids)}个, 任务点: {len(instance.task_node_ids)}个")
        
    #     return instance

        # ====================  替换整个 save_to_file 方法  ====================
    def save_to_file(self, filename: str):
        """
        将当前城市路网保存为 JSON 文件。
        【修改点】：强制存入 node_positions，使用 'w' 模式自动覆盖，修复 NetworkX 警告。
        """
        import networkx as nx
        from networkx.readwrite import json_graph
        import json

        # 1. 清理无法序列化的对象 (保留你原有的清理逻辑，如果没有则忽略)
        temp_graph = self.graph.copy()
        
        # 清理边上的函数 (防止序列化报错)
        for u, v in temp_graph.edges():
            keys_to_remove = [k for k in temp_graph[u][v] if callable(temp_graph[u][v][k])]
            for k in keys_to_remove:
                del temp_graph[u][v][k]
        
        # 清理节点上的函数
        for node in temp_graph.nodes():
            keys_to_remove = [k for k in temp_graph.nodes[node] if callable(temp_graph.nodes[node][k])]
            for k in keys_to_remove:
                del temp_graph.nodes[node][k]

        # 2. 转换为 JSON (关键：显式指定 edges="links" 消除警告)
        data = json_graph.node_link_data(temp_graph, edges="links")
        
        # 3. 构建元数据 (关键：必须包含 node_positions)
        metadata = {
            "city_size": self.city_size,
            "depot_id": self.depot_id,
            "station_ids": self.station_ids,
            "task_node_ids": self.task_node_ids,
            "all_node_ids": self.all_node_ids,
            "station_details": self.station_details,
            "one_way_edges": self.one_way_edges,
            "current_time": self.current_time,
            "node_positions": self.node_positions  # <--- 核心：确保坐标被保存
        }
        
        final_data = {
            "graph_data": data,
            "metadata": metadata
        }

        # 4. 写入文件 ('w' 模式会自动覆盖旧文件)
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(final_data, f, indent=2, ensure_ascii=False)
        
        print(f"✅ 地图已成功保存至：{filename} (包含 {len(self.node_positions)} 个节点坐标，已自动覆盖旧文件)")

    # # ====================  替换整个 load_from_file 方法  ====================
    # @classmethod
    # def load_from_file(cls, filename: str) -> 'CityGraphOptimized':
    #     """
    #     从 JSON 文件加载城市路网。
    #     【修改点】：严格验证 node_positions，修复 NetworkX 警告。
    #     """
    #     import networkx as nx
    #     from networkx.readwrite import json_graph
    #     import json
    #     import os

    #     if not os.path.exists(filename):
    #         raise FileNotFoundError(f"地图文件 {filename} 不存在。")

    #     with open(filename, 'r', encoding='utf-8') as f:
    #         final_data = json.load(f)
        
    #     graph_data = final_data.get("graph_data")
    #     metadata = final_data.get("metadata")
        
    #     if not graph_data or not metadata:
    #         raise ValueError(f"地图文件 {filename} 格式错误。")
        
    #     # 1. 创建空实例
    #     instance = cls.__new__(cls) 
        
    #     # 2. 恢复基础属性 (保留你原有的所有属性恢复逻辑)
    #     instance.city_size = metadata.get("city_size", 50.0)
    #     instance.depot_id = metadata.get("depot_id", 0)
    #     instance.station_ids = metadata.get("station_ids", [])
    #     instance.task_node_ids = metadata.get("task_node_ids", [])
    #     instance.all_node_ids = metadata.get("all_node_ids", [])
    #     instance.station_details = metadata.get("station_details", {})
    #     instance.one_way_edges = metadata.get("one_way_edges", [])
    #     instance.current_time = metadata.get("current_time", 0.0)
        
    #     # 3. 恢复图结构 (关键：显式指定 edges="links")
    #     instance.graph = json_graph.node_link_graph(graph_data, edges="links")
        
    #     # 4. 【核心修复】恢复 node_positions
    #     if "node_positions" not in metadata:
    #         raise ValueError(f"地图文件 {filename} 损坏：缺少 'node_positions'！请删除该文件重新生成。")
        
    #     instance.node_positions = metadata["node_positions"]
        
    #     # 5. 验证完整性
    #     missing_nodes = []
    #     for node in instance.graph.nodes():
    #         if node not in instance.node_positions:
    #             missing_nodes.append(node)
        
    #     if missing_nodes:
    #         sample = missing_nodes[:5]
    #         raise ValueError(
    #             f"地图文件 {filename} 数据不完整：节点 {sample} 等共{len(missing_nodes)}个缺少位置信息。\n"
    #             f"请删除 '{filename}' 并重新运行以生成新地图。"
    #         )

    #     print(f"📂 地图已成功从 {filename} 加载 (验证通过：{len(instance.node_positions)} 个坐标)")
    #     return instance

    @classmethod
    def load_from_file(cls, filename: str) -> 'CityGraphOptimized':
        """
        从 JSON 文件加载城市路网。
        【核心修复】：处理 JSON 键自动转为字符串的问题，修复 node_positions 和 station_details。
        """
        import networkx as nx
        from networkx.readwrite import json_graph
        import json
        import os

        if not os.path.exists(filename):
            raise FileNotFoundError(f"地图文件 {filename} 不存在。")

        print(f"    📥 正在读取文件：{filename}...")
        with open(filename, 'r', encoding='utf-8') as f:
            final_data = json.load(f)
        
        graph_data = final_data.get("graph_data")
        metadata = final_data.get("metadata")
        
        if not graph_data or not metadata:
            raise ValueError(f"地图文件 {filename} 格式错误：缺少 graph_data 或 metadata。")
        
        # 1. 创建空实例
        instance = cls.__new__(cls) 
        
        # 2. 恢复基础属性
        instance.city_size = metadata.get("city_size", 50.0)
        instance.depot_id = metadata.get("depot_id", 0)
        instance.station_ids = metadata.get("station_ids", []) # 这里通常是 list[int]，JSON 会保持为 list[int] (如果是数字) 或 list[str]? 
        # 注意：JSON 列表中的数字会被自动解析为 int，所以 station_ids 通常没问题。
        # 但为了保险，如果 station_ids 也被转成了 string，这里也需要转换：
        if instance.station_ids and isinstance(instance.station_ids[0], str):
            instance.station_ids = [int(x) for x in instance.station_ids]
            
        instance.task_node_ids = metadata.get("task_node_ids", [])
        if instance.task_node_ids and isinstance(instance.task_node_ids[0], str):
            instance.task_node_ids = [int(x) for x in instance.task_node_ids]

        instance.all_node_ids = metadata.get("all_node_ids", [])
        if instance.all_node_ids and isinstance(instance.all_node_ids[0], str):
            instance.all_node_ids = [int(x) for x in instance.all_node_ids]

        instance.one_way_edges = metadata.get("one_way_edges", [])
        # 修复边列表中的节点ID (如果是 tuple of strings)
        if instance.one_way_edges and len(instance.one_way_edges) > 0:
            u, v = instance.one_way_edges[0]
            if isinstance(u, str):
                instance.one_way_edges = [(int(x), int(y)) for x, y in instance.one_way_edges]

        instance.current_time = metadata.get("current_time", 0.0)
        
        # 3. 恢复图结构
        instance.graph = json_graph.node_link_graph(graph_data, edges="links")
        
        # 4. 【核心修复】恢复 node_positions (Key: str -> int)
        if "node_positions" not in metadata:
            raise ValueError(f"地图文件 {filename} 损坏：缺少 'node_positions' 数据！")
        
        raw_positions = metadata["node_positions"]
        instance.node_positions = {}
        for k, v in raw_positions.items():
            try:
                node_id = int(k)
                instance.node_positions[node_id] = tuple(v)
            except (ValueError, TypeError):
                instance.node_positions[k] = tuple(v)

        # 5. 【核心修复】恢复 station_details (Key: str -> int)
        # 这是解决 KeyError: 43 的关键
        raw_station_details = metadata.get("station_details", {})
        instance.station_details = {}
        
        for k, v in raw_station_details.items():
            try:
                station_id = int(k) # 将 "43" 转为 43
                instance.station_details[station_id] = v
            except (ValueError, TypeError):
                # 如果转换失败，保留原键（虽然不应该发生）
                instance.station_details[k] = v

        # 6. 验证完整性
        missing_nodes = []
        graph_nodes = list(instance.graph.nodes())
        
        for node in graph_nodes:
            if node not in instance.node_positions:
                missing_nodes.append(node)
        
        if missing_nodes:
            sample = missing_nodes[:5]
            raise ValueError(
                f"地图文件 {filename} 数据不完整：节点 {sample} 等共{len(missing_nodes)}个缺少位置信息。\n"
                f"当前坐标字典大小：{len(instance.node_positions)}"
            )

        # 额外验证：检查 station_ids 是否都能在 station_details 中找到
        missing_stations = []
        for sid in instance.station_ids:
            if sid not in instance.station_details:
                missing_stations.append(sid)
        
        if missing_stations:
            raise ValueError(
                f"地图文件 {filename} 数据不一致：充电站 ID {missing_stations[:5]} 等在 station_details 中找不到详细信息。\n"
                f"可能是 Key 类型转换失败导致。"
            )

        print(f"✅ 地图已成功从 {filename} 加载 (验证通过：{len(instance.node_positions)} 个坐标, {len(instance.station_details)} 个充电站详情)")
        return instance

    @classmethod
    def load_or_generate(cls, filename: str, city_size: float = 50.0, num_nodes: int = 60, 
                         num_one_ways: int = 10, random_seed: int = 42) -> 'CityGraphOptimized':
        """
        便捷方法：尝试加载地图，如果不存在或损坏则自动生成并保存。
        
        参数:
            filename: JSON文件路径
            city_size, num_nodes, num_one_ways, random_seed: 生成新地图时的参数
        
        返回:
            CityGraphOptimized 实例
        """
        import os
        
        # 尝试加载
        if os.path.exists(filename):
            try:
                instance = cls.load_from_file(filename, auto_rebuild=False)
                if instance is not None:
                    return instance
            except Exception as e:
                print(f"⚠️  加载地图失败: {e}，将重新生成")
        
        # 生成新地图
        print(f"🗺️  正在生成新地图...")
        instance = cls(city_size=city_size, random_seed=random_seed)
        instance.generate_mixed_nodes(num_nodes)
        instance.add_random_one_way_streets(num_one_ways)
        
        # 保存
        instance.save_to_file(filename)
        
        return instance

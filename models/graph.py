# graph_twiceroadmodel.py
#
import networkx as nx
import numpy as np
from typing import Tuple, List, Dict, Optional
import random

class CityGraph:
    """
    优化版城市路网：
    1. 基于有向图 (DiGraph) 支持单行线
    2. 保留动态时空拥堵模型 (路段等级 + 高峰系数)
    3. 智能插入单行线，确保全网连通性
    """

    ROAD_LEVELS = {
        'busy': {'coefficient': 1.4, 'description': '繁忙'},
        'normal': {'coefficient': 1.0, 'description': '普通'},
        'smooth': {'coefficient': 0.8, 'description': '畅通'}
    }

    PEAK_HOURS = [(7, 9), (16, 18)]
    PEAK_COEFFICIENT = 1.5
    NORMAL_COEFFICIENT = 1.0

    def __init__(self, city_size: float = 50.0, random_seed: int = 42):
        self.city_size = city_size
        # 【核心变化 1】使用有向图
        self.graph = nx.DiGraph()
        self.node_positions = {}
        self.depot_id = 0
        self.station_ids = []
        self.task_node_ids = []
        self.next_node_id = 1
        self.one_way_edges = [] # 记录被设为单行的边 (u, v)

        np.random.seed(random_seed)
        random.seed(random_seed)

        self._add_depot()
        self.current_time = 0.0

        # 阈值
        self.busy_threshold = 0.7
        self.smooth_threshold = 0.4

    def _add_depot(self):
        center = self.city_size / 2
        self.graph.add_node(self.depot_id, node_type='depot')
        self.node_positions[self.depot_id] = (center, center)

    def add_charging_stations(self, num_stations: int) -> List[int]:
        station_ids = []
        for _ in range(num_stations):
            node_id = self.next_node_id
            self.next_node_id += 1
            x = np.random.uniform(0, self.city_size)
            y = np.random.uniform(0, self.city_size)

            self.graph.add_node(node_id, node_type='station')
            self.node_positions[node_id] = (x, y)
            station_ids.append(node_id)

        self.station_ids = station_ids
        self._build_edges()
        return station_ids

    def add_task_location(self, x: float = None, y: float = None) -> int:
        node_id = self.next_node_id
        self.next_node_id += 1

        if x is None: x = np.random.uniform(0, self.city_size)
        if y is None: y = np.random.uniform(0, self.city_size)

        self.graph.add_node(node_id, node_type='task')
        self.node_positions[node_id] = (x, y)
        self.task_node_ids.append(node_id)

        self._connect_new_node(node_id)
        return node_id

    def _build_edges(self):
        """构建双向边作为基础 (使用 K-NN 算法生成真实的稀疏蛛网)😊😊😊"""
        nodes = list(self.graph.nodes())
        K = 3  # 每个路口最多只连接离它最近的 3 条路

        for node1 in nodes:
            distances = []
            for node2 in nodes:
                if node1 != node2:
                    dist = self._calculate_distance(node1, node2)
                    distances.append((dist, node2))

            # 按距离从小到大排序，只取最近的 K 个节点
            distances.sort(key=lambda x: x[0])
            for dist, node2 in distances[:K]:
                # 因为是双向边，检查一下是否已经加过了，防止重复添加
                if not self.graph.has_edge(node1, node2):
                    self._add_bidirectional_edge(node1, node2)

        self._classify_all_roads()
        self._update_all_travel_times()

    def _add_bidirectional_edge(self, u, v):
        """辅助函数：添加双向边，共享属性"""
        distance = self._calculate_distance(u, v)
        base_time = distance / 40.0 * 60

        # 有向图中分别添加 u->v 和 v->u
        self.graph.add_edge(u, v, distance=distance, base_travel_time=base_time,
                            travel_time=base_time, is_congested=False)
        self.graph.add_edge(v, u, distance=distance, base_travel_time=base_time,
                            travel_time=base_time, is_congested=False)

    def _connect_new_node(self, new_node_id: int, max_connection_dist: float = None):
        """新任务节点产生时，也只就近接入最近的 3 条路段😊😊😊"""
        K = 3
        distances = []
        for node_id in self.graph.nodes():
            if node_id == new_node_id: continue
            dist = self._calculate_distance(new_node_id, node_id)
            distances.append((dist, node_id))

        distances.sort(key=lambda x: x[0])
        for dist, node_id in distances[:K]:
            if not self.graph.has_edge(new_node_id, node_id):
                self._add_bidirectional_edge(new_node_id, node_id)

        self._classify_all_roads()
        self._update_all_travel_times()

    def _calculate_distance(self, node1: int, node2: int) -> float:
        pos1 = self.node_positions[node1]
        pos2 = self.node_positions[node2]
        return np.sqrt((pos1[0] - pos2[0])**2 + (pos1[1] - pos2[1])**2)

    # ==================== 路段分类 (保持逻辑，适配有向图) ====================

    def _classify_all_roads(self):
        if self.graph.number_of_edges() == 0: return

        # 对于有向图，我们基于无向视角计算节点度数，以决定路段等级
        # 因为拥堵通常取决于路口繁忙程度，与方向无关
        undirected_graph = self.graph.to_undirected()
        node_degrees = dict(undirected_graph.degree())

        # 收集所有唯一的无向边对
        seen_edges = set()
        road_complexity = []

        for u, v in self.graph.edges():
            edge_key = tuple(sorted((u, v)))
            if edge_key in seen_edges: continue
            seen_edges.add(edge_key)

            # 复杂度计算不变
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

            coefficient = self.ROAD_LEVELS[level]['coefficient']

            # 同时更新两个方向的属性
            if self.graph.has_edge(u, v):
                self.graph[u][v]['road_level'] = level
                self.graph[u][v]['normal_congestion_coefficient'] = coefficient
            if self.graph.has_edge(v, u):
                self.graph[v][u]['road_level'] = level
                self.graph[v][u]['normal_congestion_coefficient'] = coefficient

    # ==================== 安全设置单行线 ====================

    def add_random_one_way_streets(self, num_one_ways: int = 3) -> List[Tuple[int, int]]:
        """
        随机设置 num_one_ways 条单行线。
        【安全机制】：确保删除反向边后，图依然强连通（或至少所有关键节点可达）。
        """
        successful_one_ways = []
        attempts = 0
        max_attempts = 100

        # 获取所有双向边候选 (u, v) 其中 u < v 以避免重复
        candidates = []
        for u, v in self.graph.edges():
            if u < v and self.graph.has_edge(v, u):
                candidates.append((u, v))

        if len(candidates) < num_one_ways:
            print(f"警告：候选双向边数量 ({len(candidates)}) 少于需要设置的单行线数量 ({num_one_ways})")
            return successful_one_ways

        random.shuffle(candidates)

        print(f" 开始尝试设置 {num_one_ways} 条单行线...")

        for u, v in candidates:
            if len(successful_one_ways) >= num_one_ways:
                break
            if attempts >= max_attempts:
                print(" 达到最大尝试次数，停止设置。")
                break

            attempts += 1

            # 临时假设删除 v->u，保留 u->v
            # 检查连通性：
            # 1. 暂时移除边 v->u
            self.graph.remove_edge(v, u)

            # 2. 检查是否所有节点依然互相可达 (强连通)
            # 或者至少从 Depot 能到达所有点，且所有点能回到 Depot (弱连通性在实际物流中更关键)
            # 这里为了严格，我们检查：Depot 能否到达所有节点，且所有节点能否到达 Depot
            is_safe = True
            all_nodes = list(self.graph.nodes())

            # 优化：只检查关键节点 (Depot, Stations, Tasks)
            critical_nodes = [self.depot_id] + self.station_ids + self.task_node_ids

            for node in critical_nodes:
                if node == self.depot_id: continue
                # 检查 Depot -> Node
                if not nx.has_path(self.graph, self.depot_id, node):
                    is_safe = False
                    break
                # 检查 Node -> Depot (电动车必须能回充)
                if not nx.has_path(self.graph, node, self.depot_id):
                    is_safe = False
                    break

            if is_safe:
                # 安全！永久删除
                successful_one_ways.append((u, v)) # 表示 u->v 通行，v->u 禁行
                self.one_way_edges.append((u, v))
                print(f"  设置单行线：{u} -> {v} (方向锁定)，反向已封闭。")
            else:
                # 不安全！恢复边
                self.graph.add_edge(v, u,
                                    distance=self.graph[u][v]['distance'],
                                    base_travel_time=self.graph[u][v]['base_travel_time'],
                                    travel_time=self.graph[u][v]['travel_time'],
                                    road_level=self.graph[u][v]['road_level'],
                                    normal_congestion_coefficient=self.graph[u][v]['normal_congestion_coefficient'])
                # print(f"  尝试 {u}->{v} 失败：会导致部分节点不可达，已恢复双向。")

        # 更新受影响的旅行时间（虽然系数没变，但刷新一下状态）
        self._update_all_travel_times()

        if len(successful_one_ways) < num_one_ways:
            print(f" 最终只成功设置了 {len(successful_one_ways)} 条单行线。")

        return successful_one_ways

    # ==================== 时间与权重更新 ====================

    def set_current_time(self, time_hours: float):
        self.current_time = time_hours % 24
        self._update_all_travel_times()

    def get_current_time(self) -> float:
        return self.current_time

    def is_peak_hours(self, time_hours: float = None) -> bool:
        if time_hours is None: time_hours = self.current_time
        time_hours = time_hours % 24
        for start, end in self.PEAK_HOURS:
            if start <= time_hours < end: return True
        return False

    def get_commute_coefficient(self, time_hours: float = None) -> float:
        return self.PEAK_COEFFICIENT if self.is_peak_hours(time_hours) else self.NORMAL_COEFFICIENT

    def _update_all_travel_times(self):
        commute_coef = self.get_commute_coefficient(self.current_time)
        for u, v in self.graph.edges():
            edge = self.graph[u][v]
            base = edge.get('base_travel_time', 0)
            normal = edge.get('normal_congestion_coefficient', 1.0)
            edge['travel_time'] = base * normal * commute_coef
            edge['commute_coefficient'] = commute_coef

    # ==================== 查询接口 ====================

    def get_distance(self, from_node: int, to_node: int) -> float:
        if from_node == to_node: return 0.0
        if self.graph.has_edge(from_node, to_node):
            return self.graph[from_node][to_node]['distance']
        # 有向图最短路径
        try:
            path = nx.dijkstra_path(self.graph, from_node, to_node, weight='distance')
            return nx.path_weight(self.graph, path, weight='distance')
        except nx.NetworkXNoPath:
            return float('inf')

    def get_travel_time(self, from_node: int, to_node: int) -> float:
        if from_node == to_node: return 0.0
        if self.graph.has_edge(from_node, to_node):
            return self.graph[from_node][to_node]['travel_time']
        try:
            path = nx.dijkstra_path(self.graph, from_node, to_node, weight='travel_time')
            return nx.path_weight(self.graph, path, weight='travel_time')
        except nx.NetworkXNoPath:
            return float('inf')

    def find_shortest_path(self, from_node: int, to_node: int) -> Optional[Dict]:
        if from_node == to_node:
            return {'path': [from_node], 'distance': 0.0, 'travel_time': 0.0}
        try:
            path = nx.dijkstra_path(self.graph, from_node, to_node, weight='travel_time')
            distance = nx.path_weight(self.graph, path, weight='distance')
            travel_time = nx.path_weight(self.graph, path, weight='travel_time')

            # 检查路径中是否包含单行线
            one_way_in_path = []
            for i in range(len(path)-1):
                u, v = path[i], path[i+1]
                if (u, v) in self.one_way_edges:
                    one_way_in_path.append((u, v))

            return {
                'path': path,
                'distance': distance,
                'travel_time': travel_time,
                'uses_one_way': len(one_way_in_path) > 0,
                'one_way_segments': one_way_in_path
            }
        except nx.NetworkXNoPath:
            return None

    def print_network_status(self):
        print("\n" + "="*60)
        print(" 优化版路网状态报告")
        print("="*60)
        print(f"图类型：{'有向图 (DiGraph)' if isinstance(self.graph, nx.DiGraph) else '无向图'}")
        print(f"节点数：{self.graph.number_of_nodes()}")
        print(f"边数 (有向): {self.graph.number_of_edges()}")
        print(f"单行线数量：{len(self.one_way_edges)}")
        if self.one_way_edges:
            print(f"单行线列表：{self.one_way_edges}")

        # 连通性检查
        is_strongly_connected = nx.is_strongly_connected(self.graph)
        is_weakly_connected = nx.is_weakly_connected(self.graph)
        print(f"强连通性 (任意两点互达): {is_strongly_connected}")
        print(f"弱连通性 (忽略方向后可达): {is_weakly_connected}")

        if not is_strongly_connected:
            print("注意：由于单行线存在，图不是强连通的，但保证了关键节点可达性。")

        # 样本路径测试
        if self.task_node_ids:
            target = self.task_node_ids[0]
            info = self.find_shortest_path(self.depot_id, target)
            if info:
                print(f"\n示例路径 (Depot->{target}):")
                print(f"  距离：{info['distance']:.2f} km")
                print(f"  时间：{info['travel_time']:.2f} min")
                if info['uses_one_way']:
                    print(f" 此路径经过单行线：{info['one_way_segments']}")
            else:
                print(f"\n 错误：无法从 Depot 到达任务点 {target}!")
        print("="*60 + "\n")

    def get_node_position(self, node_id: int) -> Tuple[float, float]:
        """【兼容补丁】获取节点的 (x, y) 坐标，专供前端和快照系统使用😊😊😊"""
        return self.node_positions.get(node_id, (0.0, 0.0))

    def get_all_stations(self) -> List[int]:
        """【兼容补丁】获取所有充电站的节点 ID 列表😊😊😊"""
        return self.station_ids.copy()

# ==================== 测试演示 ====================
if __name__ == "__main__":
    # 初始化
    graph = CityGraphOptimized(city_size=50.0, random_seed=42)
    graph.add_charging_stations(5)
    for _ in range(15):
        graph.add_task_location()

    # 1. 初始状态 (双向)
    graph.print_network_status()

    # 2. 设置单行线
    graph.add_random_one_way_streets(num_one_ways=3)

    # 3. 再次检查状态
    graph.print_network_status()

    # 4. 模拟时间变化
    graph.set_current_time(8.0) # 早高峰
    print(f"当前时间设置为 08:00 (高峰)")
    if graph.task_node_ids:
        info = graph.find_shortest_path(graph.depot_id, graph.task_node_ids[0])
        if info:
            print(f"  高峰时段路径时间：{info['travel_time']:.2f} min")
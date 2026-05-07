"""
visualization/dynamic_visualizer.py - 极致视觉拖尾动态感知系统 (物理蛛网点亮全城版)
"""
import os
import base64
from pyecharts import options as opts
from pyecharts.charts import Scatter, Timeline, Graph
from pyecharts.globals import ThemeType
from pyecharts.commons.utils import JsCode

class DynamicCityVisualizer:
    def __init__(self, engine, results):
        self.engine = engine
        self.results = results
        self.history = results['history']

        self.pos = engine.graph.node_positions
        all_x = [coord[0] for coord in self.pos.values()]
        all_y = [coord[1] for coord in self.pos.values()]
        self.min_x, self.max_x = min(all_x) - 5, max(all_x) + 5
        self.min_y, self.max_y = min(all_y) - 5, max(all_y) + 5

        self.C01_BG = "#092B42"
        self.C02_GRID = "#105186"
        self.C03_TEXT = "#F0F2F3"
        self.C04_HILITE = "#FFE600"

        self.colors = [
            '#FF3366', '#00E676', '#00D2FF', '#FFD700', '#B388FF', '#FF6D00',
            '#18FFFF', '#69F0AE', '#FF5252', '#E040FB', '#40C4FF', '#EEFF41',
            '#FFAB40', '#FF4081', '#7C4DFF', '#536DFE', '#64FFDA', '#B2FF59',
            '#FFFF00', '#FF6E40', '#F50057', '#00B0FF', '#1DE9B6', '#C6FF00'
        ]

        self.icon_van = self._get_base64_icon("visualization/van.png")
        self.icon_depot = self._get_base64_icon("visualization/warehouse.png")
        self.icon_station = self._get_base64_icon("visualization/charging.png")

        self.status_map = {
            "IDLE": "空闲待命", "EN_ROUTE_TO_TASK": "前往揽收货件",
            "EN_ROUTE_TO_STATION": "前往补能点", "CHARGING": "排队/补能中",
            "DELIVERING": "配送履约中", "RETURNING": "空车返仓补货"
        }

        # 预先生成路网白线数据
        self.nodes_data, self.links_data = self._generate_graph_data()

    def _generate_graph_data(self):
        """兼容各种图结构的高可用白线提取器"""
        nodes_data = []
        links_data = []
        try:
            G = None
            if hasattr(self.engine.graph, 'edges'): G = self.engine.graph
            elif hasattr(self.engine.graph, 'graph') and hasattr(self.engine.graph.graph, 'edges'): G = self.engine.graph.graph
            elif hasattr(self.engine.graph, 'G') and hasattr(self.engine.graph.G, 'edges'): G = self.engine.graph.G

            if G is not None:
                for n in G.nodes():
                    if n in self.pos:
                        # 必须给节点大小为1，否则ECharts可能会吞掉连线
                        nodes_data.append({"name": str(n), "value": [self.pos[n][0], self.pos[n][1]], "symbolSize": 1})
                seen_edges = set()
                for u, v in G.edges():
                    edge_key = tuple(sorted((u, v)))
                    if edge_key not in seen_edges:
                        if u in self.pos and v in self.pos:
                            seen_edges.add(edge_key)
                            links_data.append({"source": str(u), "target": str(v)})
        except Exception as e:
            print(f"[UI] 底层蛛网数据解析失败: {e}")

        return nodes_data, links_data

    def _get_base64_icon(self, filepath):
        abs_path = os.path.abspath(filepath)
        if not os.path.exists(abs_path): return "circle"
        with open(abs_path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode('utf-8')
            return f"image://data:image/png;base64,{encoded}"

    def render_dynamic_report(self, save_path="output/dynamic_dashboard.html"):
        tl = Timeline(init_opts=opts.InitOpts(theme=ThemeType.DARK, width="100%", height="96vh", bg_color=self.C01_BG))

        valid_frames = []
        snapshots = self.history.get('vehicles_snapshot', [])
        for i, t in enumerate(self.history['time']):
            current_snap = snapshots[i] if i < len(snapshots) else {}
            valid_frames.append((i, t, current_snap))

        TAIL_LENGTH = 6
        vehicle_tails = {}
        active_lists = self.history.get('active_tasks_list', [])

        for frame_idx, (orig_i, t, current_snap) in enumerate(valid_frames):
            scatter = Scatter(init_opts=opts.InitOpts(
                bg_color=self.C01_BG,
                animation_opts=opts.AnimationOpts(animation_duration_update=250, animation_easing_update="linear")
            ))
            scatter.add_xaxis([""])

            # 静态基建
            station_data = []
            for s_id, station_obj in self.engine.stations.items():
                coord = self.pos[s_id]
                charging_vs = [f"V-{v_id}" for v_id, v_info in current_snap.items()
                               if abs(v_info['x'] - coord[0]) < 0.1 and abs(v_info['y'] - coord[1]) < 0.1
                               and v_info.get('status') in ['CHARGING', 'EN_ROUTE_TO_STATION']]
                status_str = f"服务中: {', '.join(charging_vs)}" if charging_vs else "空闲中"
                station_data.append({"name": f"充电站 {s_id}", "value": [coord[0], coord[1], station_obj.num_slots, status_str]})
            if not station_data: station_data.append({"value": [self.min_x, self.min_y, 0, ""], "symbolSize": 0})

            depot_data = []
            if 0 in self.pos: depot_data.append({"value": [self.pos[0][0], self.pos[0][1], "调度中心枢纽"], "name": "中央仓库"})
            if not depot_data: depot_data.append({"value": [self.min_x, self.min_y, ""], "symbolSize": 0})

            # 全生命周期任务
            current_active = active_lists[orig_i] if orig_i < len(active_lists) else []
            active_dict = {t_id: status for t_id, status in current_active}

            task_normal_data, task_dying_data, task_assigned_data, task_dead_data = [], [], [], []

            for task_id, task_obj in self.engine.tasks_by_id.items():
                if t < task_obj.generation_time: continue
                coord = self.pos.get(task_obj.location_node, [self.min_x, self.min_y])
                data_point = {"name": f"订单 {task_id}", "value": [coord[0], coord[1], task_obj.weight, task_obj.generation_time, task_id, task_obj.deadline]}

                if task_id in active_dict:
                    if active_dict[task_id] == "PENDING":
                        if task_obj.deadline - t <= 45: task_dying_data.append(data_point)
                        else: task_normal_data.append(data_point)
                    else:
                        task_assigned_data.append(data_point)
                elif task_obj in self.engine.failed_tasks and t >= task_obj.deadline:
                    task_dead_data.append(data_point)

            if not task_normal_data: task_normal_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})
            if not task_dying_data: task_dying_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})
            if not task_assigned_data: task_assigned_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})
            if not task_dead_data: task_dead_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})

            # 车辆与流星拖尾
            v_data_list, tail_data_list = [], []

            for v_idx, (v_id, v_info) in enumerate(current_snap.items()):
                x, y = v_info['x'], v_info['y']
                bat, load = v_info.get('battery', 0), v_info.get('load', 0)
                status_zh = self.status_map.get(v_info.get('status', 'IDLE'), v_info.get('status', 'IDLE'))
                task_str = f"前往单号 {v_info.get('task')}" if str(v_info.get('task', '无')) != "无" else "无任务"
                v_color = self.colors[v_idx % len(self.colors)]

                if v_id not in vehicle_tails: vehicle_tails[v_id] = []
                vehicle_tails[v_id].append((x, y))
                if len(vehicle_tails[v_id]) > TAIL_LENGTH: vehicle_tails[v_id].pop(0)

                history_points = vehicle_tails[v_id]
                if len(history_points) > 1:
                    dense_points = []
                    steps = 6
                    for age_idx in range(len(history_points) - 1):
                        x1, y1 = history_points[age_idx]
                        x2, y2 = history_points[age_idx + 1]
                        for step in range(steps):
                            dense_points.append((x1 + (x2 - x1) * (step / steps), y1 + (y2 - y1) * (step / steps)))
                    dense_points.append(history_points[-1])

                    total_dense = len(dense_points)
                    for idx, (tx, ty) in enumerate(dense_points[:-1]):
                        fade_factor = (idx + 1) / total_dense
                        tail_data_list.append({
                            "name": f"tail_{v_id}", "value": [tx, ty],
                            "symbolSize": 2 + fade_factor * 12,
                            "itemStyle": {"color": v_color, "opacity": 0.05 + fade_factor * 0.7}
                        })

                v_data_list.append({"name": f"Fleet V-{v_id}", "value": [x, y, bat, load, status_zh, task_str, v_color]})

            if not tail_data_list: tail_data_list.append({"value": [self.min_x, self.min_y], "symbolSize": 0, "itemStyle": {"opacity": 0}})
            if not v_data_list: v_data_list.append({"value": [self.min_x, self.min_y, 0, 0, 'IDLE', '无', 'transparent'], "symbolSize": 0, "itemStyle": {"opacity": 0}})

            # 图层组装
            scatter.add_yaxis("仓库", depot_data, symbol=self.icon_depot, symbol_size=[60, 45], label_opts=opts.LabelOpts(is_show=False),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if(params.data.symbolSize===0) return ''; return '<b>🏭 ' + params.name + '</b><br/><hr style=\"margin:5px 0;border:0;border-top:1px solid #444;\"/>' + params.value[2]; }")))

            scatter.add_yaxis("充电站", station_data, symbol=self.icon_station, symbol_size=[40, 70], label_opts=opts.LabelOpts(is_show=False),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #2ecc71; border-radius:6px; color:#F0F2F3; font-family:Microsoft YaHei;\"><b style=\"font-size:16px;\">🔋 ' + params.name + '</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>总充电槽位:</b> ' + v[2] + ' 个<br/><b>站内实况:</b> <span style=\"color:#00D2FF\">' + v[3] + '</span></div>'; }")))

            scatter.add_yaxis("常规待抢单", task_normal_data, symbol="diamond", symbol_size=20,
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '待接单 ' + params.value[4]; }"), color="#FF9900", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#FF9900"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #FF9900; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px;\">📦 ' + params.name + '</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>下单时间:</b> T+' + v[3] + ' min<br/><b>最晚期限:</b> T+' + v[5] + ' min<br/><b>货物重量:</b> <span style=\"color:#FF9900\">' + parseFloat(v[2]).toFixed(1) + ' kg</span></div>'; }")))

            scatter.add_yaxis("超时预警", task_dying_data, symbol="triangle", symbol_size=25,
                label_opts=opts.LabelOpts(is_show=True, position="bottom", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '🚨 危单 ' + params.value[4]; }"), color="#FF3333", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#FF3333"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode(f"function(params) {{ if (params.data.symbolSize === 0) return ''; var v = params.value; var timeLeft = Math.max(0, v[5] - {t}); return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #FF3333; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px; color:#FF3333\">🚨 ' + params.name + ' [濒临超时]</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>剩余存活期:</b> <span style=\"color:#FF3333; font-weight:bold; font-size:14px\">' + parseFloat(timeLeft).toFixed(1) + ' min</span><br/><b>所在坐标:</b> (' + parseFloat(v[0]).toFixed(1) + ', ' + parseFloat(v[1]).toFixed(1) + ')<br/><b>货物重量:</b> ' + parseFloat(v[2]).toFixed(1) + ' kg</div>'; }}")))

            scatter.add_yaxis("已被锁定", task_assigned_data, symbol="pin", symbol_size=25,
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '已被接单 ' + params.value[4]; }"), color="#00E676", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#00E676"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #00E676; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px;\">📦 ' + params.name + ' [运力已锁定]</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>下单时间:</b> T+' + v[3] + ' min<br/><b>所在坐标:</b> (' + parseFloat(v[0]).toFixed(1) + ', ' + parseFloat(v[1]).toFixed(1) + ')<br/><b>货物重量:</b> <span style=\"color:#00E676\">' + parseFloat(v[2]).toFixed(1) + ' kg</span></div>'; }")))

            scatter.add_yaxis("超时死单", task_dead_data, symbol="rect", symbol_size=15,
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '死单 ' + params.value[4]; }"), color="#555555", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#555555"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #555555; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px; color:#999999\">💀 ' + params.name + ' [调度失败]</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>死亡时间:</b> T+' + v[5] + ' min<br/><b>所在坐标:</b> (' + parseFloat(v[0]).toFixed(1) + ', ' + parseFloat(v[1]).toFixed(1) + ')<br/><b>损失重量:</b> ' + parseFloat(v[2]).toFixed(1) + ' kg</div>'; }")))

            scatter.add_yaxis("流星轨迹", tail_data_list, symbol="circle", label_opts=opts.LabelOpts(is_show=False), tooltip_opts=opts.TooltipOpts(is_show=False))

            scatter.add_yaxis("运力单元", v_data_list, symbol=self.icon_van, symbol_size=40, label_opts=opts.LabelOpts(is_show=False),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.seriesName !== '运力单元') return params.name; var v = params.value; if (!v || v.length < 7) return ''; var c = v[6]; if (c === 'transparent' || params.data.symbolSize === 0) return ''; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid ' + c + '; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px;\">🚚 ' + params.name + '</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>当前状态:</b> <span style=\"color:#FDB338\">' + v[4] + '</span><br/><b>当前任务:</b> <span style=\"color:#00E676\">' + v[5] + '</span><br/><b>剩余电量:</b> ' + parseFloat(v[2]).toFixed(1) + '%<br/><b>当前载重:</b> ' + parseFloat(v[3]).toFixed(1) + ' kg</div>'; }")))

            # 【修复点：强化 Graph 设置，强制渲染底层微光白线】
            if self.nodes_data and self.links_data:
                road_graph = Graph()
                road_graph.add(
                    "底层路网拓扑",
                    nodes=self.nodes_data,
                    links=self.links_data,
                    coordinate_system="cartesian2d",
                    layout="none", # <--- 之前就是漏了这句致命参数！
                    is_layout_animation=False,
                    label_opts=opts.LabelOpts(is_show=False),
                    itemstyle_opts=opts.ItemStyleOpts(color="rgba(255, 255, 255, 0)"), # 节点隐藏
                    # 调高了白线的透明度和宽度，保证肉眼绝对可见！
                    linestyle_opts=opts.LineStyleOpts(color="rgba(255, 255, 255, 0.4)", width=1.5, type_="solid"),
                    tooltip_opts=opts.TooltipOpts(is_show=False)
                )
                scatter.overlap(road_graph)

            scatter.set_global_opts(
                xaxis_opts=opts.AxisOpts(type_="value", min_=self.min_x, max_=self.max_x, splitline_opts=opts.SplitLineOpts(is_show=True, linestyle_opts=opts.LineStyleOpts(color=self.C02_GRID, opacity=0.3)), axislabel_opts=opts.LabelOpts(is_show=False), axisline_opts=opts.AxisLineOpts(is_show=False), axistick_opts=opts.AxisTickOpts(is_show=False)),
                yaxis_opts=opts.AxisOpts(type_="value", min_=self.min_y, max_=self.max_y, splitline_opts=opts.SplitLineOpts(is_show=True, linestyle_opts=opts.LineStyleOpts(color=self.C02_GRID, opacity=0.3)), axislabel_opts=opts.LabelOpts(is_show=False), axisline_opts=opts.AxisLineOpts(is_show=False), axistick_opts=opts.AxisTickOpts(is_show=False)),
                title_opts=opts.TitleOpts(title="全息态势感知中心 - 雷达推演网", subtitle=f"算法引擎: {self.results.get('method', 'Dynamic')} | 仿真轴: T+{t}min", pos_left="20px", pos_top="2%", title_textstyle_opts=opts.TextStyleOpts(color=self.C03_TEXT, font_size=28, font_family="Microsoft YaHei", font_weight="bold"), subtitle_textstyle_opts=opts.TextStyleOpts(color=self.C04_HILITE, font_size=16)),
                legend_opts=opts.LegendOpts(is_show=True, pos_top="5%", pos_right="20px", textstyle_opts=opts.TextStyleOpts(color=self.C03_TEXT, font_size=14)),
                tooltip_opts=opts.TooltipOpts(is_show=True, trigger="item", padding=0, border_width=0)
            )

            tl.add(scatter, f"{t}min")

        tl.add_schema(is_auto_play=True, play_interval=250, is_loop_play=True, label_opts=opts.LabelOpts(color=self.C03_TEXT), itemstyle_opts=opts.ItemStyleOpts(color=self.C02_GRID), control_position="left", pos_bottom="15px", width="95%", pos_left="center")
        tl.render(save_path)
"""
plotter.py - Advanced Visualization tools for simulation results with UI integration
"""
import os
from typing import List, Dict, Optional
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.offsetbox import OffsetImage, AnnotationBbox
import matplotlib.image as mpimg

from models.graph import CityGraph
from models.vehicle import Vehicle
from models.task import Task, TaskStatus
from models.station import ChargingStation
import config

class SimulationPlotter:
    """Advanced Visualization tools for EV fleet scheduling simulation."""

    def __init__(self, figsize: tuple = (12, 8)):
        """Initialize plotter with default figure size."""
        self.figsize = figsize
        self.figs = []
        # 采用高对比度的现代风格，更适合作为UI软件嵌入
        try:
            plt.style.use('seaborn-v0_8-darkgrid')
        except:
            plt.style.use('ggplot')

    def _add_custom_icon(self, ax, image_path, x, y, zoom=0.1, fallback_marker='o', fallback_color='red', fallback_size=100, zorder=5):
        """
        核心渲染贴图引擎：支持加载 jpg/png 图标。
        如果图片路径不存在或加载失败，自动降级为原生散点图形，防止程序崩溃。
        """
        if image_path and os.path.exists(image_path):
            try:
                img = mpimg.imread(image_path)
                imagebox = OffsetImage(img, zoom=zoom)
                ab = AnnotationBbox(imagebox, (x, y), frameon=False, zorder=zorder)
                ax.add_artist(ab)
                return True
            except Exception as e:
                print(f"Warning: 无法加载图片 {image_path}, 将使用默认形状代替。错误: {e}")

        # 降级方案：使用基础形状
        ax.scatter(x, y, marker=fallback_marker, c=fallback_color, s=fallback_size, edgecolors='white', zorder=zorder)
        return False

    def plot_city_map(self,
                      graph: CityGraph,
                      stations: Dict[int, ChargingStation],
                      tasks: List[Task] = None,
                      vehicles: List[Vehicle] = None,
                      title: str = "EV Fleet Dispatch Status",
                      save_path: str = None,
                      icons: Dict[str, str] = None):
        """
        绘制带有高级自定义图标的静态路网地图
        :param icons: 传入图片路径字典，例如: {'depot': 'warehouse.jpg', 'station': 'station.jpg', 'vehicle': 'truck.jpg'}
        """
        fig, ax = plt.subplots(figsize=self.figsize)
        icons = icons or {}

        # 优化坐标轴视觉
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        # 1. 渲染仓库 (Depot)
        depot_pos = graph.get_node_position(0)
        self._add_custom_icon(ax, icons.get('depot'), depot_pos[0], depot_pos[1],
                              zoom=0.15, fallback_marker='s', fallback_color='#e74c3c', fallback_size=250, zorder=6)

        # 2. 渲染充电站 (Charging Stations)
        for station_node in stations.keys():
            pos = graph.get_node_position(station_node)
            self._add_custom_icon(ax, icons.get('station'), pos[0], pos[1],
                                  zoom=0.02, fallback_marker='^', fallback_color='#2ecc71', fallback_size=150, zorder=4)

        # 3. 渲染动态任务点 (根据任务重量映射气泡大小)
        if tasks:
            pending = [t for t in tasks if t.status == TaskStatus.PENDING]
            completed = [t for t in tasks if t.status == TaskStatus.COMPLETED]
            failed = [t for t in tasks if t.status == TaskStatus.FAILED]

            if pending:
                sizes = [t.weight * 3 for t in pending]  # 根据载重动态调整气泡大小
                ax.scatter([t.x for t in pending], [t.y for t in pending],
                          c='#3498db', s=sizes, marker='o', alpha=0.6, edgecolors='white', zorder=3, label='Pending Tasks')
            if completed:
                ax.scatter([t.x for t in completed], [t.y for t in completed],
                          c='#95a5a6', s=50, marker='o', alpha=0.4, zorder=2, label='Completed')
            if failed:
                ax.scatter([t.x for t in failed], [t.y for t in failed],
                          c='#e74c3c', s=80, marker='x', linewidths=2, zorder=3, label='Failed/Timeout')

        # 4. 渲染车辆实体
        if vehicles:
            for i, vehicle in enumerate(vehicles):
                pos = graph.get_node_position(vehicle.current_position)
                # 使用自定义货车图标，如果找不到就用彩色菱形代替
                has_icon = self._add_custom_icon(ax, icons.get('vehicle'), pos[0], pos[1],
                                                 zoom=0.08, fallback_marker='D', fallback_color='#f1c40f', fallback_size=120, zorder=7)

                # 兼容性获取电量：自动尝试不同的属性名，找不到就不显示电量
                batt = getattr(vehicle, 'current_battery', getattr(vehicle, 'battery', None))
                label_text = f'V{vehicle.id}\n⚡{batt:.0f}' if batt is not None else f'V{vehicle.id}'

                # 在车辆旁边悬浮显示 HUD 面板
                ax.annotate(label_text, pos,
                            textcoords="offset points", xytext=(10, -10), fontsize=9,
                            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="gray", alpha=0.8), zorder=8)

        ax.set_xlim(-2, graph.city_size + 2)
        ax.set_ylim(-2, graph.city_size + 2)
        ax.set_xlabel('Longitude (km)', fontweight='bold')
        ax.set_ylabel('Latitude (km)', fontweight='bold')
        ax.set_title(title, fontsize=14, fontweight='bold', pad=15)

        # 修复自定义图标无法自动生成图例的问题
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax.legend(loc='upper right', framealpha=0.9, shadow=True)
        ax.set_aspect('equal')
        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')

        return fig, ax

    def plot_vehicle_routes(self,
                            graph: CityGraph,
                            vehicles: List[Vehicle],
                            tasks: List[Task],
                            stations: Dict[int, ChargingStation],
                            title: str = "Vehicle Optimal Routing Paths",
                            save_path: str = None,
                            icons: Dict[str, str] = None):
        """绘制车辆的行驶轨迹线"""
        fig, ax = self.plot_city_map(graph, stations, tasks, vehicles, title, icons=icons)

        # 使用高级色卡区分不同车辆路线
        colors = plt.cm.Set2(np.linspace(0, 1, len(vehicles)))

        for i, vehicle in enumerate(vehicles):
            if hasattr(vehicle, 'route_history') and vehicle.route_history:
                route_positions = [graph.get_node_position(node) for node in vehicle.route_history]
                if len(route_positions) > 1:
                    xs, ys = zip(*route_positions)
                    # 添加平滑且带有透明度的轨迹连线
                    ax.plot(xs, ys, '-', color=colors[i], linewidth=3, alpha=0.7, zorder=1)
                    # 在路径节点上打上小圆点增强路径感
                    ax.scatter(xs, ys, color=colors[i], s=20, alpha=0.5, zorder=1)

                    # 为了图例显示手动添加 patch
                    ax.plot([], [], '-', color=colors[i], linewidth=3, label=f'Fleet {vehicle.id} Path')

        ax.legend(loc='lower left', framealpha=0.9, shadow=True, fontsize=8)

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')

        return fig, ax

    def plot_performance_dashboard(self, main_result: Dict, baseline_results: List[Dict] = None, title: str = ""):
        """
        深海高定版 UI：1x2 双联数据大屏
        (优化了色彩饱和度、环形镂空比例、以及重合雷达线的视觉层级)
        """
        import matplotlib.pyplot as plt
        import numpy as np

        # 修复中文乱码
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        # 稍微拉宽一点比例，让界面更舒展
        fig = plt.figure(figsize=(14, 6))
        fig.patch.set_facecolor('#092B42')

        ax_radar = fig.add_subplot(121, polar=True)
        ax_radar.set_facecolor('#092B42')
        ax_pie = fig.add_subplot(122)
        ax_pie.set_facecolor('#092B42')

        # ==========================================
        # 模块 1：左侧多维雷达图 (高级赛博透视风)
        # ==========================================
        metrics = ['total_cost', 'delay_penalty', 'charging_cost', 'distance_cost']
        labels = ['综合总成本', '超时延误惩罚', '补能总花销', '行驶距离磨损']
        num_vars = len(labels)
        angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
        angles += angles[:1]

        all_results = [main_result]
        if baseline_results:
            all_results.extend(baseline_results)

        # 调优色彩：主线用高亮青色，基准线用暗金/紫色
        for i, res in enumerate(all_results):
            strategy_name = res.get('strategy', f'Baseline {i}')
            values = [res.get(m, 0) for m in metrics]
            values += values[:1]

            if i == 0:
                # 当前策略：细致、锐利的高亮青色
                ax_radar.plot(angles, values, color='#00D2FF', linewidth=2.5, linestyle='-',
                              label=f"当前运行: {strategy_name}", zorder=4)
                ax_radar.fill(angles, values, color='#00D2FF', alpha=0.15, zorder=3)
            else:
                # 对手策略：作为背景基准，使用较宽但透明度高的暗金色虚线
                ax_radar.plot(angles, values, color='#FDB338', linewidth=4, linestyle='--',
                              label=f"后台基准: {strategy_name}", alpha=0.6, zorder=2)
                ax_radar.fill(angles, values, color='#FDB338', alpha=0.05, zorder=1)

        ax_radar.set_theta_offset(np.pi / 2)
        ax_radar.set_theta_direction(-1)
        # 标签颜色调为低调的高级灰白
        ax_radar.set_thetagrids(np.degrees(angles[:-1]), labels, color='#8A9BA8', fontweight='bold', fontsize=12)
        ax_radar.set_yticklabels([])

        # 网格线调得极暗，不抢戏
        ax_radar.grid(color='#105186', linestyle='-', linewidth=0.5, alpha=0.5)
        ax_radar.spines['polar'].set_color('#105186')

        # 图例框样式优化
        leg = ax_radar.legend(loc='upper right', bbox_to_anchor=(1.15, 1.15), facecolor='#171C1D', edgecolor='#105186',
                              labelcolor='#F0F2F3', fontsize=10)
        leg.get_frame().set_alpha(0.8)

        ax_radar.set_title("算法策略空间雷达矩阵", color='#F0F2F3', fontsize=15, fontweight='bold', pad=25)

        # ==========================================
        # 模块 2：右侧科技感空心环形图 (镂空断点设计)
        # ==========================================
        cost_components = {
            '行驶磨损': main_result.get('distance_cost', 0),
            '电费/换电费': main_result.get('charging_cost', 0),
            '死单/延误罚款': main_result.get('delay_penalty', 0) + main_result.get('failure_penalty', 0)
        }
        cost_components = {k: v for k, v in cost_components.items() if v > 0}

        if cost_components:
            pie_labels = list(cost_components.keys())
            pie_sizes = list(cost_components.values())

            # 高级莫兰迪/赛博配色：霓虹蓝、荧光薄荷、珊瑚红
            pie_colors = ['#00B0FF', '#00E676', '#FF5252']
            # 【核心视觉：炸开的间隙】
            explode = [0.03] * len(pie_sizes)

            wedges, texts, autotexts = ax_pie.pie(
                pie_sizes, labels=pie_labels, colors=pie_colors, explode=explode,
                autopct='%1.1f%%', startangle=140, pctdistance=0.75,
                textprops=dict(color="#8A9BA8", fontweight='bold', fontsize=11),
                wedgeprops=dict(width=0.25, edgecolor='#092B42', linewidth=1.5)  # width=0.25 让环变更细致！
            )

            # 内部百分比字体变白
            for autotext in autotexts:
                autotext.set_color('white')
                autotext.set_fontsize(10)
                autotext.set_fontweight('bold')

            # 中间的巨大数字面板
            total_cost_val = main_result.get('total_cost', 0)
            ax_pie.text(0, 0.1, "TOTAL COST", ha='center', va='center', color='#8A9BA8', fontsize=12, fontweight='bold')
            ax_pie.text(0, -0.15, f"{total_cost_val:.1f}", ha='center', va='center', color='#FDB338', fontsize=22,
                        fontweight='bold')

            ax_pie.set_title("主策略全域成本沙盘剖析", color='#F0F2F3', fontsize=15, fontweight='bold', pad=25)
        else:
            ax_pie.text(0.5, 0.5, '暂无成本数据', ha='center', va='center', color='#F0F2F3')

        plt.tight_layout()

        return fig, [ax_radar, ax_pie]

    # -------------------------------------------------------------------------
    # 以下方法保留了你原有的逻辑，但可以在主 UI 程序中直接通过 FigureCanvasQTAgg 嵌入
    # -------------------------------------------------------------------------

    def plot_simulation_history(self, history: Dict, title: str = "Simulation Progress", save_path: str = None):
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        time = history['time']

        ax1 = axes[0, 0]
        ax1.plot(time, history['pending_tasks'], 'b-', label='Pending', linewidth=2)
        ax1.plot(time, history['completed_tasks'], 'g-', label='Completed', linewidth=2)
        ax1.plot(time, history['failed_tasks'], 'r-', label='Failed', linewidth=2)
        ax1.set_xlabel('Time (minutes)')
        ax1.set_ylabel('Number of Tasks')
        ax1.set_title('Task Status Over Time')
        ax1.legend()
        ax1.grid(True, alpha=0.3)

        ax2 = axes[0, 1]
        ax2.plot(time, history['avg_battery'], 'orange', linewidth=2)
        ax2.fill_between(time, 0, history['avg_battery'], alpha=0.3, color='orange')
        ax2.set_xlabel('Time (minutes)')
        ax2.set_ylabel('Average Battery (kWh)')
        ax2.set_title('Fleet Average Battery Level')
        ax2.grid(True, alpha=0.3)

        ax3 = axes[1, 0]
        ax3.bar(time, history['vehicles_charging'], width=config.TIME_STEP*0.8, color='purple', alpha=0.7)
        ax3.set_xlabel('Time (minutes)')
        ax3.set_ylabel('Vehicles Charging')
        ax3.set_title('Number of Vehicles Charging')
        ax3.grid(True, alpha=0.3)

        ax4 = axes[1, 1]
        completed = history['completed_tasks']
        failed = history['failed_tasks']
        ax4.fill_between(time, 0, completed, alpha=0.5, color='green', label='Completed')
        ax4.fill_between(time, completed, [c+f for c, f in zip(completed, failed)], alpha=0.5, color='red', label='Failed')
        ax4.set_xlabel('Time (minutes)')
        ax4.set_ylabel('Cumulative Tasks')
        ax4.set_title('Cumulative Task Completion')
        ax4.legend()
        ax4.grid(True, alpha=0.3)

        plt.suptitle(title, fontsize=14, fontweight='bold')
        plt.tight_layout()
        if save_path: plt.savefig(save_path, dpi=150, bbox_inches='tight')
        return fig, axes



    def plot_cost_breakdown(self, results: Dict, title: str = "Cost Breakdown", save_path: str = None):
        """绘制各项惩罚与成本的占比饼图"""
        fig, ax = plt.subplots(figsize=(8, 6))

        cost_components = {
            'Distance Cost': results.get('distance_cost', 0),
            'Charging Cost': results.get('charging_cost', 0),
            'Delay Penalty': results.get('delay_penalty', 0),
            'Failure/Timeout Penalty': results.get('failure_penalty', 0)
        }

        # 过滤掉为0的项
        cost_components = {k: v for k, v in cost_components.items() if v > 0}

        if cost_components:
            labels = list(cost_components.keys())
            sizes = list(cost_components.values())
            # 使用高级色卡：蓝、绿、橙、红
            colors = ['#3498db', '#2ecc71', '#f39c12', '#e74c3c']
            explode = [0.05] * len(labels)  # 让饼图分裂一点点，更有立体感

            ax.pie(sizes, explode=explode, labels=labels, colors=colors[:len(labels)],
                   autopct='%1.1f%%', shadow=True, startangle=90, textprops={'fontsize': 10, 'weight': 'bold'})
            ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        else:
            ax.text(0.5, 0.5, 'No cost data available', ha='center', va='center', fontsize=12)

        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        return fig, ax

    def plot_industrial_routes(self, engine, results, title="全域轨迹拓扑图 (流光溢彩霓虹版)", icons=None):
        """工业级深蓝风：Neon Glow 霓虹发光轨迹法 (自然叠加高频路段) + 修复充电站图标"""
        import matplotlib.pyplot as plt
        from matplotlib.offsetbox import OffsetImage, AnnotationBbox
        from PIL import Image

        # 【修复中文乱码的终极咒语】
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        fig, ax = plt.subplots(figsize=(10, 8))
        fig.patch.set_facecolor('#092B42')
        ax.set_facecolor('#092B42')

        pos = engine.graph.node_positions

        # 1. 绘制底层微光蛛网 (体现图结构基建)
        try:
            for u, v in engine.graph.graph.edges():
                if u in pos and v in pos:
                    x_vals = [pos[u][0], pos[v][0]]
                    y_vals = [pos[u][1], pos[v][1]]
                    ax.plot(x_vals, y_vals, color='#F0F2F3', linewidth=0.8, alpha=0.15, zorder=1)
        except Exception:
            pass

        # 2. 提取连续轨迹并使用“叠加发光(Neon Glow)”技术渲染
        # 高级赛博色卡：亮青、亮橙、荧光绿、紫、亮粉、荧光黄
        colors = ['#00D2FF', '#FDB338', '#00E676', '#B388FF', '#FF3366', '#EEFF41']
        has_lines = False

        if 'history' in results and 'vehicles_snapshot' in results['history']:
            snapshots = results['history']['vehicles_snapshot']
            trajectories = {}
            for snap in snapshots:
                for v_id, v_info in snap.items():
                    if v_id not in trajectories:
                        trajectories[v_id] = {'x': [], 'y': []}
                    if not trajectories[v_id]['x'] or (
                            trajectories[v_id]['x'][-1] != v_info['x'] or trajectories[v_id]['y'][-1] != v_info['y']):
                        trajectories[v_id]['x'].append(v_info['x'])
                        trajectories[v_id]['y'].append(v_info['y'])

            for i, (v_id, traj) in enumerate(trajectories.items()):
                if len(traj['x']) > 1:
                    line_color = colors[i % len(colors)]

                    # 🚀 黑科技：画三次，形成流光溢彩的霓虹灯效果 (Neon Glow)
                    # 第一层：泛光层 (宽度从12微调到10，透明度0.08，减少拐角断层)
                    ax.plot(traj['x'], traj['y'], color=line_color, linewidth=10, alpha=0.08, zorder=2,
                            solid_capstyle='round', solid_joinstyle='round')
                    # 第二层：中间过渡层 (宽度从5调到4)
                    ax.plot(traj['x'], traj['y'], color=line_color, linewidth=4, alpha=0.25, zorder=3,
                            solid_capstyle='round', solid_joinstyle='round')
                    # 第三层：核心发光层
                    ax.plot(traj['x'], traj['y'], color=line_color, linewidth=1.5, alpha=0.9, zorder=4,
                            label=f'Fleet V-{v_id}', solid_capstyle='round', solid_joinstyle='round')

        # 3. 绘制贴图与基建
        def add_icon(filepath, x, y, zoom_scale=0.08):
            try:
                img = Image.open(filepath)
                imagebox = OffsetImage(img, zoom=zoom_scale)
                ab = AnnotationBbox(imagebox, (x, y), frameon=False, zorder=6)
                ax.add_artist(ab)
            except Exception as e:
                pass

        if icons:
            # 仓库
            if 0 in pos and 'depot' in icons:
                add_icon(icons['depot'], pos[0][0], pos[0][1], zoom_scale=0.12)
            # 🔴【修复充电站太小】：维持 0.09 的完美比例！
            for s_id in getattr(engine, 'stations', {}).keys():
                if s_id in pos and 'station' in icons:
                    add_icon(icons['station'], pos[s_id][0], pos[s_id][1], zoom_scale=0.09)
            # 车辆最后位置
            if 'history' in results and 'vehicles_snapshot' in results['history']:
                last_snap = results['history']['vehicles_snapshot'][-1]
                for v_id, v_info in last_snap.items():
                    if 'vehicle' in icons:
                        add_icon(icons['vehicle'], v_info['x'], v_info['y'], zoom_scale=0.07)

        # 4. 美化与图例
        ax.set_title(title, color='#F0F2F3', fontsize=18, fontweight='bold', pad=15)
        ax.tick_params(colors='#105186')
        for spine in ax.spines.values(): spine.set_color('#105186')

        # 🔴 【终极优化】：把抢戏的实线网格变成暗蓝色虚线，并压到最底层！
        ax.grid(color='#105186', linestyle='--', linewidth=0.5, alpha=0.5)
        ax.set_axisbelow(True)

        if has_lines:
            # 高级半透明图例
            leg = ax.legend(facecolor='#171C1D', edgecolor='#105186', labelcolor='#F0F2F3', loc='upper right',
                                framealpha=0.8)
            for line in leg.get_lines():
                    line.set_linewidth(3)

        return fig, ax

    def plot_radar_chart(self, results_list: List[Dict], title: str = "Strategy Performance Radar",
                         save_path: str = None):
        """
        绘制多维性能雷达图，用于对比不同策略的性能。

        Args:
            results_list: 结果字典列表，每个字典代表一个策略的结果
            title: 图表标题
            save_path: 保存路径
        """
        import matplotlib.pyplot as plt
        import numpy as np

        categories = ['完成率', '距离成本', '充电成本', '延迟惩罚', '失败率', '能效']
        labels = [r.get('method', r.get('strategy', f'Strategy {i}')) for i, r in enumerate(results_list)]

        fig, ax = plt.subplots(figsize=(10, 8), subplot_kw=dict(polar=True))
        fig.patch.set_facecolor('#171C1D')
        ax.set_facecolor('#1a1f24')

        angles = np.linspace(0, 2 * np.pi, len(categories), endpoint=False).tolist()
        angles += angles[:1]

        colors = ['#00bcd4', '#ff5722', '#8bc34a', '#e91e63', '#9c27b0', '#ff9800']

        for idx, results in enumerate(results_list):
            # 计算各项指标（归一化，越高越好）
            total = max(results.get('total_tasks', 1), 1)
            completed = results.get('completed_tasks', 0)
            failed = results.get('failed_tasks', 0)

            completion_rate = completed / total  * 100
            distance_cost_norm = max(0, 100 - results.get('distance_cost', 0) / 10)
            charging_cost_norm = max(0, 100 - results.get('charging_cost', 0) / 5)
            delay_norm = max(0, 100 - results.get('delay_penalty', 0) / 10)
            failure_rate = failed / total * 100
            failure_norm = max(0, 100 - failure_rate)

            total_dist = max(results.get('total_distance', 1), 1)
            energy = results.get('total_energy_consumed', 0)
            energy_eff = max(0, min(100, (total_dist / max(energy, 0.1)) * 10))

            values = [completion_rate, distance_cost_norm, charging_cost_norm,
                      delay_norm, failure_norm, energy_eff]
            values += values[:1]

            color = colors[idx % len(colors)]
            ax.plot(angles, values, 'o-', linewidth=2, label=labels[idx], color=color)
            ax.fill(angles, values, alpha=0.15, color=color)

        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(categories, color='#e0e0e0', fontsize=11)
        ax.set_ylim(0, 100)
        ax.set_yticks([20, 40, 60, 80, 100])
        ax.set_yticklabels(['20', '40', '60', '80', '100'], color='#888', fontsize=8)
        ax.tick_params(colors='#e0e0e0')

        for spine in ax.spines.values():
            spine.set_edgecolor('#105186')

        ax.legend(loc='upper right', bbox_to_anchor=(1.3, 1.1),
                  facecolor='#171C1D', edgecolor='#105186', labelcolor='#F0F2F3')

        plt.title(title, color='#F0F2F3', fontsize=16, fontweight='bold', pad=20)

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight', facecolor='#171C1D')

        self.figs.append(fig)
        return fig, ax

    def show_all(self):
        plt.show()

    def close_all(self):
        plt.close('all')
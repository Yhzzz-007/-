import sys
import os
import matplotlib.pyplot as plt
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtCore import QUrl
from visualization.dynamic_visualizer import DynamicCityVisualizer
from PyQt5.QtWidgets import QApplication, QMainWindow, QVBoxLayout
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas

# 导入你刚刚生成的 UI 类
from ui_main import Ui_MainWindow
# 导入你的仿真引擎和画图工具
from simulation.engine import SimulationEngine
from visualization.plotter import SimulationPlotter


class FleetDashboard(QMainWindow, Ui_MainWindow):
    def __init__(self):
        super().__init__()
        self.setupUi(self)  # 初始化界面

        # ========================================================
        # 🌟 强行接管下拉框：在这里统一定义我们大作业所有的动态算法！
        # ========================================================
        self.combo_strategy.clear() # 先清空原来在 Designer 里随便写的
        self.combo_strategy.addItems([
            "NEAREST",           # 你的基础规则 1
            "MAX_WEIGHT",        # 你的基础规则 2
            "REGRET",            # 你的基础规则 3 (遗憾值插入)
            "RL_Agent",          # 队友1：强化学习
            "Meta_Heuristic",    # 队友2：元启发式
            "Hyper_Heuristic"    # 队友2：超启发式动态统帅
        ])
        # 注意：Gurobi 绝对不要加进来！它是后台的上帝标尺！

        # 绑定按钮点击事件到我们的运行函数
        self.btn_run.clicked.connect(self.run_simulation)
        # ... 后面的代码保持不变 ...

        # 初始化画图引擎和高级图标
        self.plotter = SimulationPlotter()
        self.my_icons = {
            'depot': 'visualization/warehouse.png',
            'station': 'visualization/charging.png',
            'vehicle': 'visualization/van.png'
        }
        # 在 self.log_msg("✅ 系统初始化完成...") 上面加上：
        self.progress_bar.setVisible(False)
        # 设置范围为0-0，就会变成左右来回滚动的加载动画
        self.progress_bar.setRange(0, 0)

        self.log_msg("✅ 系统初始化完成，随时可以开始仿真！")

    def log_msg(self, msg):
        """在左下角的日志框打印信息"""
        self.text_log.append(msg)
        # 强制刷新界面，防止程序卡死
        QApplication.processEvents()

    def embed_figure(self, fig, target_widget):
        """核心魔法：把 matplotlib 的图表完美塞进界面的坑位里"""
        # 1. 确保坑位里有布局管理器 (如果你在 Designer 里设置了水平布局，这里就不会报错)
        if not target_widget.layout():
            target_widget.setLayout(QVBoxLayout())

        # 2. 清空坑位里旧的图表（如果有的话）
        while target_widget.layout().count():
            item = target_widget.layout().takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        # 3. 把新生成的图表转成 PyQt 控件，并塞进坑位
        canvas = FigureCanvas(fig)
        target_widget.layout().addWidget(canvas)
        canvas.draw()

    def run_simulation(self):
        self.btn_run.setEnabled(False)  # 运行期间禁用按钮防误触
        self.progress_bar.setVisible(True)  # <--- 开始运行时：显示进度条
        self.log_msg("\n" + "=" * 30)
        self.log_msg("🚀 正在读取参数...")

        # 1. 获取界面上的参数
        scale = self.combo_scale.currentText()
        strategy = self.combo_strategy.currentText()

        # [核心修复] 读取你自己在界面上输入的真实数字！
        custom_vehicles = self.spin_vehicles.value()  # 获取车辆数
        custom_battery = self.spin_battery.value()  # 获取电量上限
        custom_weight = self.spin_weight.value()

        self.log_msg(f"▶ 策略: {strategy} | 规模: {scale} | 车辆数: {custom_vehicles}")

        # 2. 运行底层仿真算法
        try:
            import config
            scale_config = config.SCALES.get(scale, config.SCALES['medium'])

            engine = SimulationEngine(
                num_vehicles=custom_vehicles,  # <--- 使用你输入的真实车辆数！
                num_stations=scale_config['num_stations'],
                duration=scale_config['duration'],
                random_seed=config.RANDOM_SEED
            )
            # 如果你们底层支持修改电量上限，可以在 vehicle 初始化时传入 custom_battery
            results = engine.run(strategy=strategy, verbose=False)

            # 3. 渲染深蓝工业风轨迹图 (带贴图版)，并嵌进坑位
            fig_map, ax_map = self.plotter.plot_industrial_routes(
                engine=engine,
                results=results,
                title=f"全域轨迹拓扑图 - {strategy}",
                icons=self.my_icons  # <--- 必须加上这一行，把你的贴图字典传进去！
            )
            self.embed_figure(fig_map, self.canvas_map)

            # 4. 【高阶操作】后台静默运行一个 Baseline 策略用于对比
            self.log_msg("🤖 正在后台静默演算竞争策略以生成对比沙盘...")
            baseline_results = []
            try:
                import config
                # 另起一个 Engine，强制使用相同的种子和参数，跑一个不同的策略
                engine_bg = SimulationEngine(
                    num_vehicles=custom_vehicles,
                    num_stations=scale_config['num_stations'],
                    duration=scale_config['duration'],
                    random_seed=config.RANDOM_SEED  # 相同种子保证订单完全一致！
                )
                # 智能切换对手：如果主策略是 NEAREST，后台就跑 MAX_WEIGHT；如果是别的，后台就跑 NEAREST
                bg_strategy = 'MAX_WEIGHT' if strategy == 'NEAREST' else 'NEAREST'
                res_bg = engine_bg.run(strategy=bg_strategy, verbose=False)
                res_bg['strategy'] = bg_strategy
                baseline_results.append(res_bg)
            except Exception as e:
                self.log_msg(f"⚠️ 后台对比运算跳过: {e}")

            # 5. 渲染 1x2 双联数据中台大屏，并嵌进 canvas_radar 坑位
            results['strategy'] = strategy
            fig_dashboard, axes_dashboard = self.plotter.plot_performance_dashboard(
                main_result=results,
                baseline_results=baseline_results,
                title="全息态势感知中心 - 决策剖析大屏"
            )
            self.embed_figure(fig_dashboard, self.canvas_radar)



            # --- 【第1步新增代码：生成动态HTML并嵌入】 ---
            self.log_msg("🎞️ 正在生成动态推演动画...")
            viz = DynamicCityVisualizer(engine, results)
            html_path = os.path.abspath("output/dynamic_dashboard.html")
            viz.render_dynamic_report(html_path)

            # 动态创建一个内置浏览器窗口并加载网页
            if not hasattr(self, 'web_view'):
                self.web_view = QWebEngineView()
                # 假设你的 Tab Widget 默认叫 tabWidget (如果报错找不到，去 Designer 里看一下它的名字)
                self.tabWidget.addTab(self.web_view, "▶ 动态推演动画")

                # 让内置浏览器加载刚刚生成的 HTML 文件
            self.web_view.load(QUrl.fromLocalFile(html_path))
            # ---------------------------------------------

            self.log_msg(f"🏆 仿真大功告成！总收益分: {results.get('total_cost', 0):.2f}")

            self.log_msg(f"🏆 仿真大功告成！总收益分: {results.get('total_cost', 0):.2f}")

        except Exception as e:
            self.log_msg(f"❌ 运行报错了: {str(e)}")

        finally:
            self.btn_run.setEnabled(True)  # 恢复按钮
            self.progress_bar.setVisible(False)  # <--- 运行结束：隐藏进度条


if __name__ == "__main__":
    from PyQt5 import QtCore  # 确保引入了 QtCore

    # 【核心修复：开启高分屏自动缩放，消灭蚂蚁字！】
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling)
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps)

    app = QApplication(sys.argv)

    # 你的专属工业级深蓝配色 QSS 样式表
    custom_style = """
    /* 1. 主窗口：使用 Color 01 (深蓝) 铺底，奠定科技感基调 */
    QMainWindow {
        background-color: #092B42; 
    }

    /* 2. 所有文本标签：使用 Color 03 (冷白)，在深色背景上保证绝对清晰 */
    QLabel {
        color: #F0F2F3; 
        font-weight: bold;
        font-family: 'Segoe UI', 'Microsoft YaHei';
        font-size: 13px;
    }

    /* 3. 核心大按钮：使用 Color 04 (亮橙黄) 作为全场视觉焦点，文字用 Color 05 (深黑灰) 压住阵脚 */
    QPushButton {
        background-color: #FDB338; 
        color: #171C1D; 
        font-weight: bold;
        border-radius: 6px; 
        padding: 10px;
        font-size: 15px;
        border: none;
    }
    QPushButton:hover {
        background-color: #ffc45c; /* 鼠标悬浮时稍微提亮，增加交互感 */
    }
    QPushButton:disabled {
        background-color: #105186; /* 运行中按钮变灰/变暗蓝，防止误触 */
        color: #F0F2F3;
    }

    /* 4. 输入框与下拉菜单：背景用 Color 02 (中蓝) 区分层级，边框用 Color 04 (亮橙黄) 微微勾勒 */
    QComboBox, QSpinBox {
        background-color: #105186; 
        color: #F0F2F3; 
        border-radius: 4px;
        padding: 5px;
        font-weight: bold;
    }

    /* 5. 日志控制台：使用 Color 05 (深黑灰)，打造真正的极客黑客感 */
    QTextBrowser {
        background-color: #171C1D; 
        color: #F0F2F3; 
        border: 2px solid #105186; 
        border-radius: 6px;
        font-family: Consolas, monospace;
        padding: 8px;
    }

    /* 6. 右侧 Tab 标签页精美化定制 */
    QTabWidget::pane {
        border: 2px solid #105186; /* 边框用中蓝 */
        background-color: #092B42; /* 内容区融入主背景 */
        border-radius: 4px;
    }
    QTabBar::tab {
        background-color: #171C1D; /* 未选中的标签用深灰，降低存在感 */
        color: #F0F2F3; 
        padding: 8px 15px;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
        font-weight: bold;
    }
    QTabBar::tab:selected {
        background-color: #105186; /* 选中的标签亮起中蓝 */
        color: #FDB338; /* 选中的文字用亮橙黄，绝对醒目 */
        border-bottom: 2px solid #FDB338; /* 底部加一条橙色高亮线 */
    }

    /* 7. 进度条 (如果你按上一步加上了的话) */
    QProgressBar {
        border: 1px solid #105186;
        border-radius: 4px;
        background-color: #171C1D;
        text-align: center;
        color: #F0F2F3;
    }
    QProgressBar::chunk {
        background-color: #FDB338; /* 加载条本身用亮橙黄 */
        width: 20px;
    }
    """
    app.setStyleSheet(custom_style)

    window = FleetDashboard()
    window.show()
    sys.exit(app.exec_())


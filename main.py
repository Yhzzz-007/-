"""
main.py - Entry point for EV Fleet Scheduling Simulation

Usage:
    python main.py --strategy NEAREST --scale medium --visualize True
    python main.py --compare --scales small medium large
    python main.py --gurobi --scale small
"""
import argparse
import sys
import os
import json  # [NEW] 引入 json 用于保存任务和结果
import matplotlib.pyplot as plt # [NEW] 引入 matplotlib 用于三方对比绘图

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from simulation.engine import SimulationEngine
from evaluation.comparison import run_comparison_experiments, run_single_scale_comparison
from visualization.plotter import SimulationPlotter
import config

# Try to import Gurobi solver
try:
    from optimization.gurobi_solver import solve_with_gurobi, compare_with_optimal
    GUROBI_AVAILABLE = True
except ImportError:
    GUROBI_AVAILABLE = False
    print("Notice: Gurobi not available. (Will skip if requested)")


# [NEW] 尝试导入 IMODE 求解器
try:
    from optimization.imode_solver import IMODESolver
    IMODE_AVAILABLE = True
except ImportError:
    IMODE_AVAILABLE = False
    print("Notice: IMODESolver not found in optimization/imode_solver.py")
# ==========================================
# [NEW] 新增工具函数：用于科研数据持久化与绘图
# ==========================================

def save_tasks_to_file(tasks, filename="output/generated_tasks.json"):
    """
    [NEW] 将生成的任务保存为 JSON 文件，供静态求解器读取
    """
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    tasks_data = []
    for t in tasks:
        # 将 Task 对象转化为字典
        tasks_data.append({
            'id': t.id,
            'source_node': t.location_node, # 假设属性名为 location_node
            'generation_time': t.generation_time,
            'deadline': t.deadline,
            'weight': t.weight,
            'service_time': getattr(t, 'service_time', 10)
        })
    
    with open(filename, 'w') as f:
        json.dump(tasks_data, f, indent=4)
    print(f"[System] Tasks saved to {filename}")

def save_result_to_file(result, filename):
    """
    [NEW] 将求解结果保存到文件
    """
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    # 简单处理，只保存可序列化的部分
    clean_result = {
        'total_cost': result.get('total_cost', result.get('optimal_cost', 0)),
        'method': result.get('method', 'Unknown'),
        'status': result.get('status', 'Unknown')
    }
    with open(filename, 'w') as f:
        json.dump(clean_result, f, indent=4)
    print(f"[System] Result saved to {filename}")

def visualize_three_way_comparison(dynamic, gurobi, imode, scale_name):
    """
    [NEW] 核心可视化：Dynamic vs Gurobi vs IMODE 三者对比
    """
    methods = ['Dynamic Strategy']
    costs = [dynamic['total_cost']]
    colors = ['#1f77b4'] # Blue

    if gurobi:
        methods.append('Gurobi (Exact)')
        costs.append(gurobi['optimal_cost'])
        colors.append('#2ca02c') # Green (Reference)

    if imode:
        methods.append('IMODE (Meta)')
        costs.append(imode['optimal_cost'])
        colors.append('#ff7f0e') # Orange
    
    plt.figure(figsize=(10, 6))
    bars = plt.bar(methods, costs, color=colors, alpha=0.8)
    
    # 在柱子上标数值
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2., height,
                 f'{height:.1f}',
                 ha='center', va='bottom')

    plt.title(f"Method Benchmarking Analysis (Scale: {scale_name})")
    plt.ylabel("Total Cost")
    plt.grid(axis='y', linestyle='--', alpha=0.5)
    
    output_path = "output/benchmark_comparison.png"
    plt.savefig(output_path)
    print(f"\n[Visualization] Comparison plot saved to {output_path}")
    plt.show()





def run_single_simulation(strategy: str, scale: str, visualize: bool = True):
    """
    Run a single simulation with specified strategy and scale.
    """
    print(f"\n{'='*60}")
    print(f"Running Single Simulation")
    print(f"Strategy: {strategy}, Scale: {scale}")
    print(f"{'='*60}")
    
    scale_config = config.SCALES.get(scale, config.SCALES['medium'])
    
    # Create simulation engine
    engine = SimulationEngine(
        num_vehicles=scale_config['num_vehicles'],
        num_stations=scale_config['num_stations'],
        duration=scale_config['duration'],
        random_seed=config.RANDOM_SEED
    )

    
    # Run simulation
    results = engine.run(strategy=strategy, verbose=True)


    
   # [新增调用点] -----------------------------------------------------------
    if visualize:
        try:
            from visualization.dynamic_visualizer import DynamicCityVisualizer
            print("\n>>> 正在渲染工业级动态交互看板...")
            viz = DynamicCityVisualizer(engine, results)
            # 这会生成一个 output/dynamic_dashboard.html
            viz.render_dynamic_report()
        except Exception as e:
            print(f"动态看板渲染失败: {e}")
    # -----------------------------------------------------------------------
    
    # [NEW START] -----------------------------------------------------------
    # 步骤 1: 保存数据
    print(f"\n{'='*20} Research Data Persistence {'='*20}")
    save_tasks_to_file(engine.all_tasks, "output/current_tasks.json")
    results['method'] = f'Dynamic ({strategy})' # 标记方法名
    save_result_to_file(results, "output/result_dynamic.json")
    
    gurobi_result = None
    imode_result = None



    # 步骤 2: 交互式询问 Gurobi
    print(f"\n{'='*20} Static Benchmark: Exact Solver {'='*20}")
    ask_gurobi = input(">>> Do you want to run Gurobi (Exact Solver) for this scenario? (y/n): ")
    if ask_gurobi.lower() == 'y':
        if GUROBI_AVAILABLE:
            print(">>> Solving with Gurobi (Attributes: God's Eye View, MILP)...")
            gurobi_result = solve_with_gurobi(
                tasks=engine.all_tasks,
                graph=engine.graph,
                vehicles=engine.vehicles,
                stations=engine.stations,
                time_limit=300 # 5分钟限制
            )
            gurobi_result['method'] = 'Gurobi (MILP)'
            save_result_to_file(gurobi_result, "output/result_gurobi.json")
            print(f"Gurobi Cost: {gurobi_result['optimal_cost']:.2f}")
        else:
            print("Error: Gurobi not available.")
    
    # 步骤 3: 交互式询问 IMODE
    print(f"\n{'='*20} Static Benchmark: Meta-heuristic {'='*20}")
    ask_imode = input(">>> Do you want to run IMODE (Meta-heuristic) for this scenario? (y/n): ")
    if ask_imode.lower() == 'y':
        if IMODE_AVAILABLE:
            print(">>> Solving with IMODE (Attributes: RK-DE, Evolutionary)...")
            # 实例化求解器
            imode_solver = IMODESolver(
                graph=engine.graph,
                vehicles=engine.vehicles,
                stations=engine.stations,
                tasks=engine.all_tasks,
                pop_size=50,   # 种群大小
                max_iter=200   # 迭代次数
            )
            imode_result = imode_solver.solve()
            imode_result['method'] = 'IMODE'
            save_result_to_file(imode_result, "output/result_imode.json")
            print(f"IMODE Cost: {imode_result['optimal_cost']:.2f}")
        else:
            print("Error: IMODE solver class not found.")
    # 步骤 4: 三者可视化对比
    if visualize and (gurobi_result or imode_result):
        print(f"\n{'=' * 20} Generating Comparison Report {'=' * 20}")
        visualize_three_way_comparison(results, gurobi_result, imode_result, scale)

    # [NEW END] -------------------------------------------------------------

    # Visualization
    if visualize:
        print("\n>>> 正在全力渲染高级静态图表，请稍候...")
        plotter = SimulationPlotter()

        # [NEW] 定义你的高级图标路径字典
        my_icons = {
            'depot': 'visualization/warehouse.png',
            'station': 'visualization/charging.png',
            'vehicle': 'visualization/van.png'
        }

        # Plot city map (新增传入 icons 参数)
        plotter.plot_city_map(
                engine.graph,
                engine.stations,
                engine.all_tasks,
                engine.vehicles,
                title=f"City Map - {strategy} Strategy",
                save_path=f"output/city_map_{strategy.lower()}.png",
                icons=my_icons
            )
        print(">>> ✅ 成功：带图标的高级地图已生成至 output 文件夹！")

        # Plot simulation history
        plotter.plot_simulation_history(
                results['history'],
                title=f"Simulation Progress - {strategy}",
                save_path=f"output/history_{strategy.lower()}.png"
            )
        print(">>> ✅ 成功：车辆电量与任务历史曲线已生成！")

        # Plot cost breakdown (画出成本饼图)
        plotter.plot_cost_breakdown(
            results,
            title=f"Cost Breakdown - {strategy}",
            save_path=f"output/cost_breakdown_{strategy.lower()}.png"
        )
        print(">>> ✅ 成功：各项惩罚成本高级饼图已生成！")

        # Plot Radar Chart (画出拿高分用的多维雷达图)
        # 注意：这里我们把当前策略的结果放进列表传进去，等后续加入 Gurobi 对比时，可以传两个结果一起画！
        plotter.plot_radar_chart(
            [results],
            title=f"Strategy Performance Radar - {strategy}",
            save_path=f"output/radar_chart_{strategy.lower()}.png"
        )
        print(">>> ✅ 成功：策略多维雷达图已生成！")

        # 【重点】强制让图片在电脑上弹出来！
        print(">>> 🚀 正在弹出所有高级图表预览窗口... (看完后请关闭所有弹窗，程序即可结束)")
        plotter.show_all()

    return results


def run_comparison(scales: list = None, visualize: bool = True):
    """
    Run comparison experiments across strategies and scales.
    """
    print(f"\n{'='*60}")
    print("Running Comparison Experiments")
    print(f"{'='*60}")
    
    if scales is None:
        scales = list(config.SCALES.keys())
    
    # Run experiments
    results = run_comparison_experiments(
        scales=scales,
        strategies=config.STRATEGIES,
        num_runs=1,
        verbose=True
    )
    
    # Visualization
    if visualize:
        plotter = SimulationPlotter()
        
        # Strategy comparison for each scale
        for scale in scales:
            scale_results = [results['by_scale'][scale][s] for s in config.STRATEGIES]
            for r, s in zip(scale_results, config.STRATEGIES):
                r['strategy'] = s
            
            plotter.plot_strategy_comparison(
                scale_results,
                metrics=['total_cost', 'completion_rate', 'avg_delay'],
                title=f"Strategy Comparison - {scale.upper()} Scale",
                save_path=f"output/comparison_{scale}.png"
            )
        
        # Scale comparison
        plotter.plot_scale_comparison(
            results,
            metric='total_cost',
            title="Total Cost Across Scales",
            save_path="output/scale_comparison.png"
        )
        
        plotter.show_all()
    
    return results

def run_gurobi_comparison(scale: str = 'small'):
    """
    Run Gurobi optimal benchmark and compare with dynamic strategies.
    """
    if not GUROBI_AVAILABLE:
        print("Gurobi is not available. Please install gurobipy.")
        return None
    
    print(f"\n{'='*60}")
    print("Running Gurobi Optimal Benchmark")
    print(f"Scale: {scale}")
    print(f"{'='*60}")
    
    scale_config = config.SCALES.get(scale, config.SCALES['small'])
    
    # First, run dynamic simulations to get tasks
    engine = SimulationEngine(
        num_vehicles=scale_config['num_vehicles'],
        num_stations=scale_config['num_stations'],
        duration=scale_config['duration'],
        random_seed=config.RANDOM_SEED
    )
    
    # Run with one strategy to generate tasks
    dynamic_result = engine.run(strategy='REGRET', verbose=True)
    
    # Now solve with Gurobi (static, all tasks known)
    print("\nSolving with Gurobi (God's Eye View)...")
    optimal_result = solve_with_gurobi(
        tasks=engine.all_tasks,
        graph=engine.graph,
        vehicles=engine.vehicles,
        stations=engine.stations,
        time_limit=300
    )
    
    print(f"\nGurobi Result:")
    print(f"  Status: {optimal_result['status']}")
    print(f"  Optimal Cost: {optimal_result['optimal_cost']:.2f}")
    
    # Compare
    comparison = compare_with_optimal(dynamic_result, optimal_result)
    
    print(f"\nGap Analysis:")
    print(f"  Dynamic Cost: {comparison['dynamic_cost']:.2f}")
    print(f"  Optimal Cost: {comparison['optimal_cost']:.2f}")
    print(f"  Gap: {comparison['relative_gap_percent']:.2f}%")
    print(f"  {comparison['analysis']}")
    
    return {
        'dynamic_result': dynamic_result,
        'optimal_result': optimal_result,
        'comparison': comparison
    }


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='EV Fleet Scheduling Simulation',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --strategy NEAREST --scale medium
  python main.py --compare --scales small medium large
  python main.py --gurobi --scale small
        """
    )
    
    parser.add_argument('--strategy', type=str, default='REGRET',
                        choices=['NEAREST', 'MAX_WEIGHT', 'REGRET'],
                        help='Dispatching strategy')
    parser.add_argument('--scale', type=str, default='large',
                        choices=['small', 'medium', 'large'],
                        help='Problem scale')
    parser.add_argument('--compare', action='store_true',
                        help='Run comparison experiments')
    parser.add_argument('--scales', nargs='+', default=None,
                        help='Scales for comparison')
    parser.add_argument('--gurobi', action='store_true',
                        help='Run Gurobi optimal benchmark')
    parser.add_argument('--visualize', type=bool, default=True,
                        help='Enable visualization')
    parser.add_argument('--output-dir', type=str, default='output',
                        help='Output directory for figures')
    
    args = parser.parse_args()
    
    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)
    
    if args.compare:
        # Run comparison experiments
        run_comparison(scales=args.scales, visualize=args.visualize)
    elif args.gurobi:
        # Run Gurobi benchmark
        run_gurobi_comparison(scale=args.scale)
    else:
        # Run single simulation
        run_single_simulation(
            strategy=args.strategy,
            scale=args.scale,
            visualize=args.visualize
        )

if __name__ == '__main__':
    main()
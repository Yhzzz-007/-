# main_simulation.py
import time
import os
from fleet_model import Fleet
from task_simulator import TaskSimulator
from graph_addchargemodel import CityGraphOptimized
from gurobi_promoter import GurobiPromoter, STRATEGY_NEARBY_FIRST

CITY_SIZE = 50.0          
NUM_NODES = 40            
CAR_NUM = 12              
TOTAL_TASKS = 50        

def main():
    print("="*70)
    print(" 新能源车队协同调度仿真系统 (Gurobi 全局精准求解)")
    print("="*70)

    # 1. 建立地图
    map_file = "city_map.json"
    if not os.path.exists(map_file):
        city = CityGraphOptimized(CITY_SIZE, random_seed=42)
        city.generate_mixed_nodes(NUM_NODES)
        city.save_to_file(map_file)
    else:
        city = CityGraphOptimized.load_from_file(map_file)
    city.print_network_status()

    # 2. 建立车队
    fleet = Fleet(num_cars=CAR_NUM, random_seed=42)

    # 3. 产生批量任务 (全局静态已知)
    sim = TaskSimulator(CITY_SIZE, city, random_seed=99)
    tasks = sim.generate_batch_tasks(TOTAL_TASKS, planning_horizon=10, min_window_span=5)

    # 4. Gurobi 精确求解
    promoter = GurobiPromoter(city, fleet, tasks, STRATEGY_NEARBY_FIRST)
    
    start_t = time.time()
    res = promoter.solve(time_limit=600) # 给求解器3分钟
    end_t = time.time()

    # 5. 打印结果
    print("\n" + "="*70)
    print(" 🏆 Gurobi 全局最优解报告")
    print("="*70)
    print(f"求解状态: {res.status} | 耗时: {end_t - start_t:.2f} 秒")
    if res.status == "SUCCESS":
        print(f"总行驶里程: {res.total_distance:.2f} km")
        print(f"任务完成率: {res.completed_tasks_ratio*100:.1f}%")
        
        print("\n📍 活跃车辆路径:")
        for vid, path in res.vehicle_routes.items():
            if len(path) > 1:
                print(f"  🚗 车辆 {vid}: {' -> '.join(map(str, path))}")
                
        print("\n🔋 充电事件:")
        for vid, events in res.charging_events.items():
            for e in events:
                print(f"  车辆 {vid} 在节点 {e['station']} 充电 {e['energy']:.1f} kWh (到达时间: {e['time']:.1f}h)")
                
        print("\n📦 协同分发示例 (拆分交付):")
        for tid, assigns in res.task_assignments.items():
            if len(assigns) > 1:
                print(f"  任务 {tid}: " + ", ".join([f"车{a['vehicle']}运送 {a['weight']:.1f}kg" for a in assigns]))

if __name__ == "__main__":
    main()
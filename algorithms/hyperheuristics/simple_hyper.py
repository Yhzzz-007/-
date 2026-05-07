# hyperheuristics/simple_hyper.py
"""
simple_hyper.py - 简单超启发式
"""
import random
from typing import List, Tuple, Dict, Optional


class HeuristicWrapper:
    """启发式包装器"""

    def __init__(self, name: str, func):
        self.name = name
        self.func = func
        self.uses = 0
        self.successes = 0

    def execute(self, idle_vehicles, pending_tasks, graph, stations, current_time):
        """执行启发式"""
        self.uses += 1
        try:
            result = self.func(idle_vehicles, pending_tasks, graph, stations, current_time)
            return result
        except Exception as e:
            print(f"[Hyper] Error in {self.name}: {e}")
            return [], []

    @property
    def success_rate(self):
        return self.successes / self.uses if self.uses > 0 else 0


def create_heuristics():
    """创建所有低层启发式"""
    heuristics = []

    try:
        from strategies.nearest_first import dispatch_nearest_first
        heuristics.append(HeuristicWrapper("NEAREST", dispatch_nearest_first))
        print("[Hyper] Loaded NEAREST")
    except ImportError as e:
        print(f"[Hyper] Warning: Could not load NEAREST: {e}")

    try:
        from strategies.max_weight_first import dispatch_max_weight_first
        heuristics.append(HeuristicWrapper("MAX_WEIGHT", dispatch_max_weight_first))
        print("[Hyper] Loaded MAX_WEIGHT")
    except ImportError as e:
        print(f"[Hyper] Warning: Could not load MAX_WEIGHT: {e}")

    try:
        from strategies.regret_insertion import dispatch_regret_insertion
        heuristics.append(HeuristicWrapper("REGRET", dispatch_regret_insertion))
        print("[Hyper] Loaded REGRET")
    except ImportError as e:
        print(f"[Hyper] Warning: Could not load REGRET: {e}")

    try:
        from metaheuristics.genetic_algorithm import dispatch_genetic_algorithm
        heuristics.append(HeuristicWrapper("GENETIC", dispatch_genetic_algorithm))
        print("[Hyper] Loaded GENETIC")
    except ImportError as e:
        print(f"[Hyper] Warning: Could not load GENETIC: {e}")

    try:
        from metaheuristics.simulated_annealing import dispatch_simulated_annealing
        heuristics.append(HeuristicWrapper("SA", dispatch_simulated_annealing))
        print("[Hyper] Loaded SA")
    except ImportError as e:
        print(f"[Hyper] Warning: Could not load SA: {e}")

    try:
        from metaheuristics.particle_swarm import dispatch_particle_swarm
        heuristics.append(HeuristicWrapper("PSO", dispatch_particle_swarm))
        print("[Hyper] Loaded PSO")
    except ImportError as e:
        print(f"[Hyper] Warning: Could not load PSO: {e}")

    try:
        from metaheuristics.ant_colony import dispatch_ant_colony
        heuristics.append(HeuristicWrapper("ACO", dispatch_ant_colony))
        print("[Hyper] Loaded ACO")
    except ImportError as e:
        print(f"[Hyper] Warning: Could not load ACO: {e}")

    print(f"[Hyper] Loaded {len(heuristics)} heuristics")
    return heuristics


def dispatch_hyper_heuristic(
        idle_vehicles,
        pending_tasks,
        graph,
        stations,
        current_time,
        mode='adaptive',
        hyper_instance=None
):
    """
    超启发式调度器
    """
    print(f"\n[Hyper] ===== HYPER HEURISTIC CALLED =====")
    print(f"[Hyper] Mode: {mode}")
    print(f"[Hyper] Time: {current_time:.1f}, Vehicles: {len(idle_vehicles)}, Tasks: {len(pending_tasks)}")

    if not idle_vehicles or not pending_tasks:
        print("[Hyper] No tasks or vehicles")
        return [], []

    # 创建启发式列表
    heuristics = create_heuristics()

    if not heuristics:
        print("[Hyper] No heuristics available, using fallback")
        # 如果没有启发式可用，返回空（让引擎使用默认策略）
        return [], []

    if mode == 'adaptive':
        # 自适应模式：根据历史表现选择
        # 简单实现：轮盘赌选择
        total_uses = sum(h.uses for h in heuristics)
        if total_uses == 0:
            # 第一次运行，随机选择
            idx = random.randint(0, len(heuristics) - 1)
        else:
            # 根据使用次数加权选择
            weights = [h.uses for h in heuristics]
            idx = random.choices(range(len(heuristics)), weights=weights)[0]
    else:
        # GA模式或默认：随机选择
        idx = random.randint(0, len(heuristics) - 1)

    heuristic = heuristics[idx]

    print(f"[Hyper] Selected: {heuristic.name} (uses: {heuristic.uses})")

    try:
        # 执行选中的启发式
        result = heuristic.execute(
            idle_vehicles, pending_tasks, graph, stations, current_time
        )

        # 处理返回值
        if isinstance(result, tuple) and len(result) == 2:
            task_cmds, charge_cmds = result
        else:
            task_cmds = result
            charge_cmds = []

        print(f"[Hyper] Result: {len(task_cmds)} tasks, {len(charge_cmds)} charging")
        print(f"[Hyper] =================================\n")

        return task_cmds, charge_cmds

    except Exception as e:
        print(f"[Hyper] Error executing heuristic: {e}")
        import traceback
        traceback.print_exc()
        return [], []


def train_ga_hyper(eval_func, initial_state, sequence_length=10, generations=30):
    """训练GA-based超启发式（简化版）"""
    print(f"\n[Hyper] Training GA-based (simplified)")
    print(f"[Hyper] Sequence length: {sequence_length}, Generations: {generations}")
    return None
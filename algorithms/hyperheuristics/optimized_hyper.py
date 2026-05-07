# hyperheuristics/optimized_hyper.py
"""
optimized_hyper.py - 优化版超启发式
包含：成功率加权选择、学习机制、详细统计
"""
import random
import numpy as np
from typing import List, Tuple, Dict, Optional
from collections import defaultdict
import time


class HeuristicWrapper:
    """启发式包装器（增强版）"""

    def __init__(self, name: str, func):
        self.name = name
        self.func = func
        self.uses = 0
        self.successes = 0
        self.total_improvement = 0.0
        self.total_time = 0.0
        self.last_result = None

    def execute(self, idle_vehicles, pending_tasks, graph, stations, current_time):
        """执行启发式并记录"""
        start_time = time.time()
        self.uses += 1

        try:
            result = self.func(idle_vehicles, pending_tasks, graph, stations, current_time)
            elapsed = time.time() - start_time
            self.total_time += elapsed
            return result
        except Exception as e:
            print(f"[Hyper] Error in {self.name}: {e}")
            return [], []

    def update_success(self, improvement: float):
        """更新成功记录"""
        if improvement > 0:
            self.successes += 1
            self.total_improvement += improvement

    @property
    def success_rate(self):
        """成功率"""
        return self.successes / self.uses if self.uses > 0 else 0

    @property
    def avg_improvement(self):
        """平均改进量"""
        return self.total_improvement / self.successes if self.successes > 0 else 0

    @property
    def avg_time(self):
        """平均运行时间（毫秒）"""
        return (self.total_time / self.uses) * 1000 if self.uses > 0 else 0

    def __repr__(self):
        return f"Heuristic({self.name}, uses={self.uses}, success={self.success_rate:.2f})"


def create_heuristics():
    """创建所有低层启发式（带错误处理）"""
    heuristics = []

    # 基础策略
    try:
        from strategies.nearest_first import dispatch_nearest_first
        heuristics.append(HeuristicWrapper("NEAREST", dispatch_nearest_first))
        print("  ✓ Loaded NEAREST")
    except ImportError as e:
        print(f"  ✗ Failed to load NEAREST: {e}")

    try:
        from strategies.max_weight_first import dispatch_max_weight_first
        heuristics.append(HeuristicWrapper("MAX_WEIGHT", dispatch_max_weight_first))
        print("  ✓ Loaded MAX_WEIGHT")
    except ImportError as e:
        print(f"  ✗ Failed to load MAX_WEIGHT: {e}")

    try:
        from strategies.regret_insertion import dispatch_regret_insertion
        heuristics.append(HeuristicWrapper("REGRET", dispatch_regret_insertion))
        print("  ✓ Loaded REGRET")
    except ImportError as e:
        print(f"  ✗ Failed to load REGRET: {e}")

    # 元启发式
    try:
        from metaheuristics.genetic_algorithm import dispatch_genetic_algorithm
        heuristics.append(HeuristicWrapper("GENETIC", dispatch_genetic_algorithm))
        print("  ✓ Loaded GENETIC")
    except ImportError as e:
        print(f"  ✗ Failed to load GENETIC: {e}")

    try:
        from metaheuristics.simulated_annealing import dispatch_simulated_annealing
        heuristics.append(HeuristicWrapper("SA", dispatch_simulated_annealing))
        print("  ✓ Loaded SA")
    except ImportError as e:
        print(f"  ✗ Failed to load SA: {e}")

    try:
        from metaheuristics.particle_swarm import dispatch_particle_swarm
        heuristics.append(HeuristicWrapper("PSO", dispatch_particle_swarm))
        print("  ✓ Loaded PSO")
    except ImportError as e:
        print(f"  ✗ Failed to load PSO: {e}")

    try:
        from metaheuristics.ant_colony import dispatch_ant_colony
        heuristics.append(HeuristicWrapper("ACO", dispatch_ant_colony))
        print("  ✓ Loaded ACO")
    except ImportError as e:
        print(f"  ✗ Failed to load ACO: {e}")

    return heuristics


class AdaptiveSelector:
    """自适应选择器"""

    def __init__(self, heuristics, exploration_rate=0.2):
        self.heuristics = heuristics
        self.exploration_rate = exploration_rate
        self.q_values = defaultdict(float)  # Q学习值
        self.last_heuristic = None
        self.last_state = None

    def select(self, context):
        """选择启发式（ε-greedy + 成功率加权）"""
        # 探索：随机选择
        if random.random() < self.exploration_rate:
            return random.randint(0, len(self.heuristics) - 1)

        # 利用：根据成功率加权选择
        weights = []
        for h in self.heuristics:
            if h.uses == 0:
                # 未使用过的给予基础权重
                weights.append(1.0)
            else:
                # 成功率越高，权重越大
                success_weight = h.success_rate + 0.1
                # 加上Q值的影响
                q_weight = self.q_values[h.name] * 0.5
                weights.append(success_weight + q_weight)

        return random.choices(range(len(self.heuristics)), weights=weights)[0]

    def update(self, heuristic_idx, reward, context):
        """更新Q值"""
        heuristic = self.heuristics[heuristic_idx]
        old_q = self.q_values[heuristic.name]
        # Q学习更新
        self.q_values[heuristic.name] = old_q + 0.1 * (reward - old_q)


class GASelector:
    """GA-based选择器（使用预训练序列）"""

    def __init__(self, sequence):
        self.sequence = sequence
        self.position = 0

    def select(self, context):
        """按顺序选择"""
        idx = self.sequence[self.position % len(self.sequence)]
        self.position += 1
        return idx


def estimate_cost(idle_vehicles, pending_tasks):
    """估算当前成本（用于计算改进）"""
    # 简单估算：每个任务基础成本100
    return len(pending_tasks) * 100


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
    优化版超启发式调度器

    Args:
        mode: 'adaptive' - 自适应模式（在线学习）
              'ga_based' - GA模式（使用预训练序列）
    """
    print(f"\n[Hyper] ===== OPTIMIZED HYPER HEURISTIC =====")
    print(f"[Hyper] Mode: {mode}")
    print(f"[Hyper] Time: {current_time:.1f}, Vehicles: {len(idle_vehicles)}, Tasks: {len(pending_tasks)}")

    if not idle_vehicles or not pending_tasks:
        print("[Hyper] No tasks or vehicles")
        return [], []

    # 创建或获取启发式列表
    if hyper_instance and hasattr(hyper_instance, 'heuristics'):
        heuristics = hyper_instance.heuristics
        selector = getattr(hyper_instance, 'selector', None)
    else:
        print("[Hyper] Initializing heuristics...")
        heuristics = create_heuristics()
        selector = AdaptiveSelector(heuristics)
        hyper_instance = type('HyperInstance', (), {
            'heuristics': heuristics,
            'selector': selector,
            'iteration': 0,
            'last_cost': None
        })()

    if not heuristics:
        print("[Hyper] No heuristics available!")
        return [], []

    # 估算当前成本
    current_cost = estimate_cost(idle_vehicles, pending_tasks)

    # 选择启发式
    if mode == 'adaptive':
        # 自适应模式
        context = {
            'time': current_time,
            'num_vehicles': len(idle_vehicles),
            'num_tasks': len(pending_tasks),
            'iteration': hyper_instance.iteration
        }
        idx = selector.select(context)
    else:
        # GA模式：随机选择（简化版）
        idx = random.randint(0, len(heuristics) - 1)

    heuristic = heuristics[idx]

    print(f"[Hyper] Selected: {heuristic.name} (uses: {heuristic.uses})")

    # 执行选中的启发式
    result = heuristic.execute(idle_vehicles, pending_tasks, graph, stations, current_time)

    # 处理返回值
    if isinstance(result, tuple) and len(result) == 2:
        task_cmds, charge_cmds = result
    else:
        task_cmds = result
        charge_cmds = []

    # 计算改进（如果有任务完成）
    if task_cmds:
        new_cost = current_cost - len(task_cmds) * 100
        improvement = current_cost - new_cost
        heuristic.update_success(improvement)

        # 更新选择器
        if mode == 'adaptive' and hasattr(selector, 'update'):
            reward = improvement / (current_cost + 1)  # 归一化奖励
            selector.update(idx, reward, context)

    hyper_instance.iteration += 1
    hyper_instance.last_cost = current_cost

    print(f"[Hyper] Result: {len(task_cmds)} tasks, {len(charge_cmds)} charging")
    print(f"[Hyper] {heuristic.name} success rate: {heuristic.success_rate * 100:.1f}%")

    # 每10次迭代打印统计
    if hyper_instance.iteration % 10 == 0:
        print_heuristic_stats(heuristics)

    return task_cmds, charge_cmds


def train_ga_hyper(eval_func, initial_state, sequence_length=20, population_size=30, generations=50):
    """
    训练GA-based超启发式

    使用遗传算法进化出最优的启发式调用序列
    """
    print(f"\n[Hyper-GA] Training GA-based hyper-heuristic")
    print(f"[Hyper-GA] Sequence length: {sequence_length}")
    print(f"[Hyper-GA] Population size: {population_size}")
    print(f"[Hyper-GA] Generations: {generations}")

    # 创建启发式列表
    heuristics = create_heuristics()
    num_heuristics = len(heuristics)

    if num_heuristics == 0:
        print("[Hyper-GA] No heuristics available!")
        return None

    print(f"[Hyper-GA] Using {num_heuristics} heuristics")

    # 初始化种群
    population = []
    for _ in range(population_size):
        # 随机生成序列
        sequence = [random.randint(0, num_heuristics - 1) for _ in range(sequence_length)]
        population.append(sequence)

    best_sequence = None
    best_fitness = -float('inf')

    # 进化主循环
    for gen in range(generations):
        # 评估种群
        fitness_scores = []
        for seq in population:
            # 简化评估：统计每种启发式的使用次数
            # 实际应用中应该运行仿真来评估
            counts = {}
            for idx in seq:
                counts[idx] = counts.get(idx, 0) + 1

            # 适应度：多样性 + 均匀性
            diversity = len(counts) / num_heuristics
            uniformity = 1.0 - (max(counts.values()) / sequence_length) if counts else 0
            fitness = diversity * 0.7 + uniformity * 0.3
            fitness_scores.append(fitness)

        # 更新最优解
        gen_best_idx = np.argmax(fitness_scores)
        gen_best = population[gen_best_idx]
        gen_best_fitness = fitness_scores[gen_best_idx]

        if gen_best_fitness > best_fitness:
            best_fitness = gen_best_fitness
            best_sequence = gen_best.copy()

        # 选择（锦标赛）
        new_population = []
        while len(new_population) < population_size:
            # 随机选3个
            candidates = random.sample(list(zip(population, fitness_scores)), 3)
            winner = max(candidates, key=lambda x: x[1])[0]
            new_population.append(winner.copy())

        # 交叉
        for i in range(0, len(new_population), 2):
            if i + 1 < len(new_population) and random.random() < 0.8:
                parent1 = new_population[i]
                parent2 = new_population[i + 1]
                point = random.randint(1, sequence_length - 1)
                child1 = parent1[:point] + parent2[point:]
                child2 = parent2[:point] + parent1[point:]
                new_population[i] = child1
                new_population[i + 1] = child2

        # 变异
        for i in range(len(new_population)):
            if random.random() < 0.1:
                pos = random.randint(0, sequence_length - 1)
                new_population[i][pos] = random.randint(0, num_heuristics - 1)

        population = new_population

        if gen % 10 == 0:
            print(f"  Gen {gen}: best fitness = {best_fitness:.3f}")

    # 统计最佳序列
    print(f"\n[Hyper-GA] Training complete!")
    print(f"Best fitness: {best_fitness:.3f}")

    counts = {}
    for idx in best_sequence:
        name = heuristics[idx].name
        counts[name] = counts.get(name, 0) + 1

    print("Best sequence composition:")
    for name, count in sorted(counts.items(), key=lambda x: x[1], reverse=True):
        print(f"  {name}: {count} times ({count / sequence_length * 100:.1f}%)")

    return best_sequence


def print_heuristic_stats(heuristics):
    """打印启发式使用统计"""
    print("\n" + "=" * 70)
    print("HEURISTIC PERFORMANCE STATISTICS")
    print("=" * 70)
    print(f"{'Heuristic':<12} {'Uses':<8} {'Success':<8} {'Rate':<8} {'Avg Impr':<10} {'Avg Time':<10}")
    print("-" * 70)

    # 按使用次数排序
    sorted_h = sorted(heuristics, key=lambda h: h.uses, reverse=True)

    for h in sorted_h:
        if h.uses > 0:
            success_rate = h.success_rate * 100
            print(f"{h.name:<12} {h.uses:<8} {h.successes:<8} "
                  f"{success_rate:>6.1f}%   {h.avg_improvement:>+6.2f}   {h.avg_time:>6.1f}ms")

    # 计算总体统计
    total_uses = sum(h.uses for h in heuristics)
    total_successes = sum(h.successes for h in heuristics)
    overall_rate = (total_successes / total_uses * 100) if total_uses > 0 else 0

    print("-" * 70)
    print(f"{'TOTAL':<12} {total_uses:<8} {total_successes:<8} {overall_rate:>6.1f}%")
    print("=" * 70)
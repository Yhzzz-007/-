"""
algorithm_template.py - RL 模型推理接入
"""
import os
import json
import numpy as np
from stable_baselines3 import PPO

# 自动定位到 models/ 目录（与本文件同级）
_BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
_MODELS_DIR = os.path.join(_BASE_DIR, "models")
MODEL_PATH  = os.path.join(_MODELS_DIR, "rl_best_continuous_scheduler.zip")
MAP_PATH    = os.path.join(_MODELS_DIR, "map_config.json")

# 单例，进程内只加载一次
_model    = None
_map_data = None

def _get_model():
    global _model
    if _model is None:
        _model = PPO.load(MODEL_PATH)
        print(f"[RL] ✅ 模型加载: {MODEL_PATH}")
    return _model

def _get_map_data():
    global _map_data
    if _map_data is None:
        if not os.path.exists(MAP_PATH):
            raise FileNotFoundError(f"找不到地图文件: {MAP_PATH}\n请先运行 python generate_map.py")
        with open(MAP_PATH, 'r', encoding='utf-8') as f:
            _map_data = json.load(f)
        print(f"[RL] ✅ 地图加载: depot={_map_data['depot_id']}, 充电站={len(_map_data['station_ids'])}个")
    return _map_data

def _build_obs(current_time, idle_vehicles, pending_tasks, max_vehicles=10):
    """对齐 rl_env.py 的 _get_obs()，shape=(max_vehicles*2+2,)"""
    obs = np.zeros(max_vehicles * 2 + 2, dtype=np.float32)
    for i, v in enumerate(idle_vehicles):
        if i >= max_vehicles:
            break
        battery  = getattr(v, 'current_battery', getattr(v, 'battery', 0.0))
        max_batt = getattr(v, 'max_battery', 100.0)
        load     = getattr(v, 'current_load', 0.0)
        capacity = getattr(v, 'max_capacity', getattr(v, 'capacity', 1.0))
        obs[i * 2]     = battery / max(1.0, max_batt)
        obs[i * 2 + 1] = load    / max(1.0, capacity)
    obs[-2] = current_time / 480.0   # 与训练时 duration 一致
    obs[-1] = len(pending_tasks) / 50.0
    return obs

def your_custom_strategy(current_time, idle_vehicles, pending_tasks, stations, graph):
    dispatch_commands = {}
    if not pending_tasks or not idle_vehicles:
        return dispatch_commands

    try:
        model = _get_model()
        _get_map_data()  # 确保地图已加载（充电站信息备用）

        # 1. 构造 obs，喂给模型
        obs = _build_obs(current_time, idle_vehicles, pending_tasks)

        # 2. 推理得到四个派单权重（对齐 test_ai.py 的 action）
        action, _ = model.predict(obs, deterministic=True)
        w_dist, w_time, w_load, w_batt = [float(x) for x in action]

        # 3. 用权重打分，逐一派单
        MAX_DIST, MAX_TIME_LEFT = 200.0, 500.0
        assigned_vids = set()
        assigned_tids = set()

        for _ in range(len(idle_vehicles)):
            best_score, best_v, best_t = -float('inf'), None, None

            for v in idle_vehicles:
                if v.id in assigned_vids:
                    continue
                for t in pending_tasks:
                    if t.id in assigned_tids:
                        continue
                    task_loc = getattr(t, 'location_node', None)
                    if task_loc is None:
                        continue
                    dist = graph.get_distance(v.current_position, task_loc)
                    if dist == float('inf'):
                        continue

                    battery  = getattr(v, 'current_battery', getattr(v, 'battery', 0.0))
                    max_batt = getattr(v, 'max_battery', 100.0)
                    load     = getattr(v, 'current_load', 0.0)
                    capacity = getattr(v, 'max_capacity', getattr(v, 'capacity', 1.0))

                    n_dist = 1.0 - min(dist / MAX_DIST, 1.0)
                    n_time = 1.0 - min(max(0.0, t.deadline - current_time) / MAX_TIME_LEFT, 1.0)
                    n_load = load    / max(1.0, capacity)
                    n_batt = battery / max(1.0, max_batt)

                    score = w_dist*n_dist + w_time*n_time + w_load*n_load + w_batt*n_batt
                    if score > best_score:
                        best_score, best_v, best_t = score, v, t

            if best_v is None:
                break
            dispatch_commands[best_v.id] = {'action': 'pickup', 'target': best_t.id}
            assigned_vids.add(best_v.id)
            assigned_tids.add(best_t.id)

    except Exception as e:
        import traceback
        print(f"[RL] ⚠️ 推理异常，返回空派单: {e}")
        traceback.print_exc()

    return dispatch_commands
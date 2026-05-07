"""
config.py - Global configuration parameters for EV Fleet Scheduling System
"""

# =============================================================================
# SIMULATION PARAMETERS
# =============================================================================
SIMULATION_DURATION = 1440  # 😊Total simulation time in minutes (1600 hours)
TIME_STEP = 5  # Decision interval in minutes
RANDOM_SEED = 42  # For reproducibility

# =============================================================================
# CITY/GRAPH PARAMETERS
# =============================================================================
CITY_SIZE = 50  # City grid size (50km x 50km)
NUM_ROAD_NODES = 30  # Number of intermediate road nodes
EDGE_PROBABILITY = 0.3  # Probability of edge between nodes

# =============================================================================
# VEHICLE PARAMETERS
# =============================================================================
DEFAULT_MAX_BATTERY = 20.0  # kWh
DEFAULT_MAX_CAPACITY = 500.0  # kg
DEFAULT_CONSUMPTION_RATE = 0.2  # kWh per km
DEFAULT_SPEED = 40.0  # km per hour

# =============================================================================
# CHARGING STATION PARAMETERS
# =============================================================================
#DEFAULT_CHARGING_RATE = 1.0  # kWh per minute (fast charging)
DEFAULT_NUM_SLOTS = 2  # Charging slots per station
QUEUE_TIME_PENALTY_WEIGHT = 2.0  # Weight for queue time in station selection




# =============================================================================
# CHARGING & SWAPPING PARAMETERS
# =============================================================================
STATION_TYPE_RATIO = 0.3      # 30% 的站点是换电站 (BSS)，70% 是充电站 (RS)

# 充电 (RS) 参数
DEFAULT_CHARGING_RATE = 1.0  # kWh per minute (fast charging)
CHARGING_COST_PER_KWH = 2.0   # 随充电量计费

# 换电 (BSS) 参数
SWAP_TIME_FIXED = 10.0        # 固定换电耗时 (分钟)
SWAP_COST_FIXED = 50.0        # 固定换电费用 (远高于平均电费)

# 调度权重 (用于 calculate_insertion_cost)
TIME_WASTE_PENALTY = 5.0      # 每分钟等待的时间成本权重





# =============================================================================
# TASK PARAMETERS
# =============================================================================
MIN_TASK_WEIGHT = 20.0  # kg
MAX_TASK_WEIGHT = 200.0  # kg
TASK_DEADLINE_BUFFER = 60# Minutes after generation for deadline
TASK_GENERATION_RATE = 0.5  # Average tasks per time step (Poisson lambda)

# =============================================================================
# COST PARAMETERS (for scoring/objective function)
# =============================================================================
COST_PER_KM = 2.0  # Cost per kilometer traveled
CHARGING_COST_PER_KWH = 1.5  # Cost per kWh charged
DELAY_PENALTY_PER_MINUTE = 5.0  # Penalty per minute of delay
FAILURE_PENALTY = 500.0  # Penalty for failed (timed out) tasks
EARLY_BONUS_PER_MINUTE = 0.5  # Bonus for early completion

# =============================================================================
# EXPERIMENT SCALES
# =============================================================================
SCALES = {
    'small': {
        'num_vehicles': 3,
        'num_stations': 5,
        'num_tasks': 20,
        'duration': 240  # 4 hours
    },
    'medium': {
        'num_vehicles': 5,
        'num_stations': 10,
        'num_tasks': 50,
        'duration': 480  # 8 hours
    },
    'large': {
        'num_vehicles': 10,
        'num_stations': 15,
        'num_tasks': 100,
        'duration': 1440  # 24 hours
    }
}

# =============================================================================
# STRATEGY NAMES
# =============================================================================
STRATEGIES = ['NEAREST', 'MAX_WEIGHT', 'REGRET']
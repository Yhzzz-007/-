
"""
task.py - Delivery Task class
"""
from typing import Optional, List, Set # <--- 修改点 1: 导入 List 和 Set
from enum import Enum

class TaskStatus(Enum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class Task:
    """
    Delivery task with location, weight, and time constraints.
    """
    
    def __init__(self,
                 task_id: int,
                 generation_time: float,
                 location_node: int,
                 weight: float,
                 deadline: float,
                 x: float = 0.0,
                 y: float = 0.0):
        """
        Initialize task.
        
        Args:
            task_id: Unique identifier
            generation_time: Time when task was generated (simulation time)
            location_node: Node ID in the city graph
            weight: Cargo weight in kg
            deadline: Latest completion time (simulation time)
            x, y: Coordinates for visualization
        """
        self.id = task_id
        self.generation_time = generation_time
        self.location_node = location_node
        self.weight = weight
        self.deadline = deadline
        self.x = x
        self.y = y
        
        # State
        self.status = TaskStatus.PENDING
        self.assigned_vehicle: Optional[int] = None
        self.completion_time: Optional[float] = None
        self.assignment_time: Optional[float] = None
        
        # For scoring
        self.delay: float = 0.0  # Minutes past deadline
        self.early_completion: float = 0.0  # Minutes before deadline

            # <--- 修改点 2: 以下是为协同任务新增的属性 ---
        self.parent_id: Optional[str] = None      # 新增：如果是影子任务，指向父任务ID
        self.shadow_tasks: List[str] = []     # 新增：如果是父任务，存储其所有影子任务的ID列表
        self.completed_shadows: Set[str] = set()  # 新增：记录已完成的影子任务ID
        self.is_cooperative: bool = False     # 新增：标志此任务是否为父任务 (需要协同)
                                                # 如果是影子任务，也设置为True，表示它是协同任务的一部分
        # --- 新增属性结束 ---

    def is_pending(self) -> bool:
        """Check if task is waiting to be assigned."""
        return self.status == TaskStatus.PENDING
    
    def is_assigned(self) -> bool:
        """Check if task has been assigned."""
        return self.status == TaskStatus.ASSIGNED
    
    def is_completed(self) -> bool:
        """Check if task has been completed."""
        # <--- 修改点 3: 调整 is_completed 方法以兼容协同任务 ---
        if self.is_cooperative and self.parent_id is None: # 如果是父任务
            return self.is_fully_completed()
        return self.status == TaskStatus.COMPLETED
        # --- 修改点 3 结束 ---

    
    def is_failed(self) -> bool:
        """Check if task has failed (timed out)."""
        return self.status == TaskStatus.FAILED
    
    def complete(self, completion_time: float):
        """
        Mark task as completed.
        
        Args:
            completion_time: Time when task was completed
        """
        self.status = TaskStatus.COMPLETED
        self.completion_time = completion_time
        
        if completion_time > self.deadline:
            self.delay = completion_time - self.deadline
        else:
            self.early_completion = self.deadline - completion_time
    
    def fail(self, current_time: float):
        """Mark task as failed due to timeout."""
        self.status = TaskStatus.FAILED
        self.delay = current_time - self.deadline
    def assign(self, vehicle_id: int, current_time: float):
        """Assign task to a vehicle."""
        self.status = TaskStatus.ASSIGNED
        self.assigned_vehicle = vehicle_id
        self.assignment_time = current_time
    
    def get_time_remaining(self, current_time: float) -> float:
        """Get time remaining until deadline."""
        return max(0, self.deadline - current_time)
    
    def is_urgent(self, current_time: float, threshold: float = 30.0) -> bool:
        """Check if task is urgent (close to deadline)."""
        return self.get_time_remaining(current_time) < threshold
    
    def __repr__(self):
        return (f"Task(id={self.id}, node={self.location_node}, "
                f"weight={self.weight:.1f}kg, deadline={self.deadline:.0f}, "
                f"status={self.status.value})")


    # <--- 修改点 4: 以下是为协同任务新增的方法 ---
    def is_fully_completed(self) -> bool:
        """判断父任务是否真正完成，即所有影子任务都已完成"""
        if not self.is_cooperative or self.parent_id is not None: # 如果不是父任务, 则不适用此方法
            return self.status == TaskStatus.COMPLETED
        else:
            # 父任务完成的条件：影子任务列表不为空且所有影子任务都已完成
            return len(self.shadow_tasks) > 0 and len(self.completed_shadows) == len(self.shadow_tasks)

    def assign_shadow_task(self, shadow_task_id: str):
        """
        当分配一个影子任务时，父任务将其加入跟踪列表。
        此方法仅用于父任务。
        """
        if self.is_cooperative and self.parent_id is None:
            if shadow_task_id not in self.shadow_tasks:
                self.shadow_tasks.append(shadow_task_id)

    def mark_shadow_completed(self, shadow_task_id: str, completion_time: float):
        """
        当一个影子任务完成时，父任务更新其状态。
        此方法仅用于父任务。
        """
        if self.is_cooperative and self.parent_id is None:
            self.completed_shadows.add(shadow_task_id)
            # 如果所有影子都完成了，则标记父任务为完成
            if self.is_fully_completed():
                self.complete(completion_time) # 调用父任务的完成方法
    # --- 新增方法结束 ---
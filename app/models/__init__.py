from app.core.database import Base  # Импортируем базу
from .company import Department, Employee
from .project_tasks import Project, Task
from .leaveRequest_timeSheet import LeaveRequest, Timesheet
from .warehouse import Warehouse, Stock, Material, MaterialTransaction, WarehouseDeleteRequest
__all__ = ["Base", "Employee", "Department", "Material", "Stock", "Warehouse", "MaterialTransaction", "WarehouseDeleteRequest"]
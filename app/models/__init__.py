# app/models/__init__.py

# Базовые абстракции
from app.models.base import TimestampMixin

# Импорты из доменных папок
from app.models.auth_hr.users import Employee, Department, UserRole
from app.models.auth_hr.leave_timesheet import LeaveRequest, Timesheet

from app.models.chat.messages import MessageStatus, ChatMessage

from app.models.storage.warehouse import Warehouse, Material, Stock, MaterialTransaction, WarehouseDeleteRequest
from app.models.storage.inventory import InventorySession, InventoryItem, InventoryOrder, inventory_commission

from app.models.document_flow.document import Document
from app.models.document_flow.workflow import RouteTemplate, RouteStepTemplate, DocumentWorkflowStep

from app.models.system.attachment import Attachment
from app.models.system.audit import AuditLog
from app.models.system.settings import SystemSetting
from app.models.system.dashboard import DashboardWidget, UserWidgetPlacement
from app.models.system.project_tasks import TaskStatus, TaskPriority, ProjectType, Project, FileCategory, ProjectFile, Task

# Explicitly экспортируем всё для линтеров и прозрачности пакета
__all__ = [
    "TimestampMixin",
    "Employee",
    "Department",
    "UserRole",
    "SystemSetting",
    "Attachment",
    "AuditLog",
    "DashboardWidget",
    "UserWidgetPlacement",
    "Document",
    "InventorySession",
    "InventoryItem",
    "InventoryOrder",
    "inventory_commission",
    "Warehouse",
    "Material",
    "Stock",
    "MaterialTransaction",
    "WarehouseDeleteRequest",
    "RouteTemplate",
    "RouteStepTemplate",
    "DocumentWorkflowStep",
    "LeaveRequest",
    "Timesheet",
    "Project",
    "ProjectFile",
    "Task",
    "TaskStatus",
    "TaskPriority", 
    "ProjectType",
    "FileCategory",
    "ChatMessage",
    "MessageStatus"
]
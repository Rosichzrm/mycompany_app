# app/repositories/__init__.py

# Базовый абстрактный класс
from app.repositories.base import BaseRepository

# Импорты из доменных подпапок
from app.repositories.auth_hr.user import UserRepository
from app.repositories.auth_hr.department import DepartmentRepository

from app.repositories.chat.messages import ChatRepository

from app.repositories.storage.material import MaterialRepository
from app.repositories.storage.inventory import InventoryRepository
from app.repositories.storage.warehouse import WarehouseRepository
from app.repositories.storage.warehouse_delete_request import WarehouseDeleteRequestRepository

from app.repositories.document_flow.document import DocumentRepository
from app.repositories.document_flow.workflow import WorkflowRepository
from app.repositories.document_flow.inventory_order import InventoryOrderRepository

from app.repositories.system.dashboard import DashboardRepository
from app.repositories.system.project import ProjectRepository
from app.repositories.system.task import TaskRepository
from app.repositories.system.settings import SystemSettingRepository

# Явно экспортируем всё наружу
__all__ = [
    "BaseRepository",
    "UserRepository",
    "DepartmentRepository",
    "MaterialRepository",
    "InventoryRepository",
    "WarehouseRepository",
    "WarehouseDeleteRequestRepository",
    "DocumentRepository",
    "WorkflowRepository",
    "DashboardRepository",
    "ProjectRepository",
    "TaskRepository",
    "SystemSettingRepository",
    "InventoryOrderRepository"
]
# app/schemas/__init__.py

# Импорты из доменных подпапок
from app.schemas.auth_hr.user import UserCreate, UserOut
from app.schemas.auth_hr.employee import EmployeeProfileResponse, InventorySessionShort

from app.schemas.storage.material import MaterialBase, MaterialCreate, MaterialOut
from app.schemas.storage.inventory import (
    InventoryItemResponse, 
    InventoryCommissionMember, 
    InventorySessionResponse
)

from app.schemas.system.dashboard import (
    WidgetResponse, 
    DashboardConfigResponse, 
    WidgetUpdateSchema, 
    WidgetPlacementUpdateSchema
)

# Явно экспортируем всё наружу для прозрачности пакета
__all__ = [
    "UserCreate",
    "UserOut",
    "EmployeeProfileResponse",
    "InventorySessionShort",
    "MaterialBase",
    "MaterialCreate",
    "MaterialOut",
    "InventoryItemResponse",
    "InventoryCommissionMember",
    "InventorySessionResponse",
    "WidgetResponse",
    "DashboardConfigResponse",
    "WidgetUpdateSchema",
    "WidgetPlacementUpdateSchema",
]

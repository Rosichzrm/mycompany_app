from pydantic import BaseModel, ConfigDict
from typing import List

class WidgetResponse(BaseModel):
    id: int
    widget_key: str
    title: str
    sort_order: int
    
    model_config = ConfigDict(from_attributes=True)

class DashboardConfigResponse(BaseModel):
    role: str
    widgets: List[WidgetResponse]

class WidgetUpdateSchema(BaseModel):
    widget_key: str
    is_active: bool
    sort_order: int
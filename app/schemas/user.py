from pydantic import BaseModel, ConfigDict
from app.models.company import UserRole

class UserCreate(BaseModel):
    username: str
    password: str
    first_name: str
    last_name: str
    role: UserRole = UserRole.CLERK
    department_id: int | None = None

    model_config = ConfigDict(from_attributes=True)
from typing import Type, TypeVar, Generic, List, Optional
from sqlalchemy.orm import Session

T = TypeVar("T")

class BaseRepository(Generic[T]):
    def __init__(self, model: Type[T], db: Session):
        self.db = db
        self.model = model

    def get_by_id(self, id: int):
        return self.db.query(self.model).filter(self.model.id == id).first()

    def get_all(self) -> List[T]:
        return self.db.query(self.model).all()
        
    def create(self, obj_in_data: dict) -> T:
        obj = self.model(**obj_in_data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj
        
    def delete(self, id: int) -> bool:
        obj = self.db.query(self.model).filter(self.model.id == id).first()
        if obj:
            self.db.delete(obj)
            self.db.commit()
            return True
        return False

# Пример конкретного репозитория для пользователей
class UserRepository(BaseRepository):
    def get_by_email(self, email: str):
        return self.db.query(self.model).filter(self.model.email == email).first()
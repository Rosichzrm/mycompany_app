from __future__ import annotations
from app.repositories.base import BaseRepository
from app.models.warehouse import Material # Убедитесь, что модель импортирована правильно
from sqlalchemy.orm import Session

class MaterialRepository(BaseRepository[Material]):
    def __init__(self, db: Session):
        super().__init__(model=Material, db=db)
    
    # Можно добавить специфичный метод, например, поиск материалов, которые заканчиваются
    def get_low_stock(self):
        return self.db.query(self.model).filter(self.model.quantity <= self.model.min_stock).all()
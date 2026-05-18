from typing import Type, TypeVar, Generic, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

T = TypeVar("T")

class BaseRepository(Generic[T]):
    # Конкретные репозитории будут переопределять этот атрибут
    model: Type[T] = None  

    def __init__(self, db: AsyncSession):
        self.db = db
        if self.model is None:
            raise AttributeError(
                f"В классе {self.__class__.__name__} необходимо явно указать атрибут 'model'."
            )

    async def get_by_id(self, id: int) -> Optional[T]:
        stmt = select(self.model).where(self.model.id == id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all(self) -> List[T]:
        stmt = select(self.model)
        result = await self.db.execute(stmt)
        return result.scalars().all()
        
    async def create(self, obj_in_data: dict) -> T:
        obj = self.model(**obj_in_data)
        self.db.add(obj)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj
        
    async def delete(self, id: int) -> bool:
        stmt = delete(self.model).where(self.model.id == id)
        result = await self.db.execute(stmt)
        await self.db.commit()
        return result.rowcount > 0
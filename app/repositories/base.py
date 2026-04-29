from sqlalchemy.orm import Session

class BaseRepository:
    def __init__(self, db: Session, model):
        self.db = db
        self.model = model

    def get_by_id(self, id: int):
        return self.db.query(self.model).filter(self.model.id == id).first()

    def get_all(self):
        return self.db.query(self.model).all()

# Пример конкретного репозитория для пользователей
class UserRepository(BaseRepository):
    def get_by_email(self, email: str):
        return self.db.query(self.model).filter(self.model.email == email).first()
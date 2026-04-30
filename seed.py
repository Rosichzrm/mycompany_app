from app.core.database import SessionLocal
from app.models.warehouse import Material  # Проверьте путь к модели
from app.repositories.material import MaterialRepository

def seed_data():
    db = SessionLocal()
    repo = MaterialRepository(db)
    
    # Добавляем пробные данные, если база пуста
    if not repo.get_all():
        print("Наполняем базу...")
        repo.create({"name": "Цемент М500", "unit": "кг", "quantity": 500, "min_stock": 100})
        repo.create({"name": "Песок", "unit": "т", "quantity": 10, "min_stock": 2})
        print("База наполнена!")
    else:
        print("В базе уже есть данные.")
    db.close()

if __name__ == "__main__":
    seed_data()
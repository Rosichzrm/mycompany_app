import asyncio
from app.core.database import AsyncSessionLocal
from app.models.company import Employee, UserRole, Department
from app.services.auth import hash_password
from sqlalchemy import select

async def create_first_admin():
    async with AsyncSessionLocal() as session:
        username = "admin"
        raw_password = "admin_password" # Обычная строка
        
        try:
            # 1. Проверяем отдел
            res = await session.execute(select(Department).where(Department.name == "Администрация"))
            admin_dept = res.scalar_one_or_none()
            
            if not admin_dept:
                admin_dept = Department(name="Администрация", description="Системное управление")
                session.add(admin_dept)
                await session.flush()

            # 2. Генерируем хеш ОДИН раз
            hashed_pwd = hash_password(raw_password)
            # hashed_pwd = "123"

            # 3. Создаем объект
            new_admin = Employee(
                username=username,
                hashed_password=hashed_pwd,
                first_name="Admin",
                last_name="System",
                email="admin@erp.com",
                role=UserRole.ADMIN,
                is_active=True,
                department_id=admin_dept.id
            )
            
            session.add(new_admin)
            await session.commit()
            print("Администратор создан успешно!")
            
        except Exception as e:
            await session.rollback()
            print(f"Критическая ошибка: {e}")

if __name__ == "__main__":
    asyncio.run(create_first_admin())
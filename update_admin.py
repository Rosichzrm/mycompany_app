import asyncio
from app.core.database import AsyncSessionLocal
from app.models.company import Employee
from app.services.auth import hash_password
from sqlalchemy import select

async def update_admin_password():
    async with AsyncSessionLocal() as session:
        username = "admin"
        new_password = "admin_password"
        
        result = await session.execute(select(Employee).where(Employee.username == username))
        admin = result.scalar_one_or_none()
        
        if admin:
            admin.hashed_password = hash_password(new_password)
            await session.commit()
            print(f"Пароль для '{username}' успешно обновлен на '{new_password}'")
        else:
            print("Админ не найден. Странно.")

if __name__ == "__main__":
    asyncio.run(update_admin_password())
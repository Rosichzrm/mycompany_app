import pg8000.native

try:
    # Пробуем прямое подключение через pg8000
    conn = pg8000.native.Connection(
        user="postgres",
        password="123",
        host="192.168.0.127",
        database="DbTTN"
    )
    print("✅ Успех! Подключение к базе данных установлено.")
    conn.close()
except Exception as e:
    print("❌ Ошибка подключения:")
    print(e)
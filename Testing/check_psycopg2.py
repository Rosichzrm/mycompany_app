import psycopg2

try:
    conn = psycopg2.connect(
        user="postgres",
        password="123",
        host="192.168.0.127",
        database="mycompany_app",
        port=5432
    )
    print("✅ psycopg2: Успешное подключение!")
    conn.close()
except Exception as e:
    print("❌ Ошибка через psycopg2:")
    print(e)
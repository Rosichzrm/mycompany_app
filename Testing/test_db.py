import sys
import os

print("--- Проверка изоляции ---")
print(f"Исполняемый файл: {sys.executable}")
print("\nПути поиска (sys.path):")
for path in sys.path:
    print(f" - {path}")

# Проверка на кириллицу в путях, которая вызывала ошибку
has_cyrillic = any(not p.isascii() for p in sys.path)
print(f"\nЕсть кириллица в путях: {'ДА' if has_cyrillic else 'НЕТ'}")
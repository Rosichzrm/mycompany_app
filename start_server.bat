@echo off
E:
cd "E:\my_app"
call .\venv\Scripts\activate
uvicorn main:app --reload
pause
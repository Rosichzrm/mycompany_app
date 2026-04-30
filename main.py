from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from app.routes import materials

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="app/templates")
templates.env.auto_reload = False # Отключить постоянное сканирование файлов ТОЛЬКО ДЛЯ ПРОВЕРКИ
app.include_router(materials.router)

@app.get("/")
async def root():
   
    return RedirectResponse(url="/materials")
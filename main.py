from fastapi import FastAPI, Request, Depends
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="app/templates")

@app.get("/")
async def home(request: Request):
    # Данные для шаблона
    context = {"title": "Главная страница", "user_name": "Сотрудник"}
    return templates.TemplateResponse("index.html", {"request": request, **context})
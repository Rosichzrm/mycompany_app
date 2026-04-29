from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from app.routes import materials

app = FastAPI()
templates = Jinja2Templates(directory="app/templates")
app.include_router(materials.router)

@app.get("/")
def read_root(request: Request):
    # Просто проверяем, работает ли рендеринг шаблона
    return templates.TemplateResponse(
        request=request, 
        name="materials.html", 
        context={"materials": []}
    )
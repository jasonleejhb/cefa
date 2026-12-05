from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from pathlib import Path
import re

router = APIRouter(tags=["Mobile"])

MOBILE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = MOBILE_DIR / "templates"

MOBILE_UA_REGEX = re.compile(
    r"(android|bb\d+|meego).+mobile|avantgo|bada\/|blackberry|blazer|compal|elaine|fennec|hiptop|iemobile|ip(hone|od|ad)|iris|kindle|lge |maemo|midp|mmp|mobile.+firefox|netfront|opera m(ob|in)i|palm( os)?|phone|p(ixi|re)\/|plucker|pocket|psp|series(4|6)0|symbian|treo|up\.(browser|link)|vodafone|wap|windows ce|xda|xiino",
    re.IGNORECASE
)

def is_mobile_user_agent(user_agent: str) -> bool:
    if not user_agent:
        return False
    return bool(MOBILE_UA_REGEX.search(user_agent))

@router.get("/m", response_class=HTMLResponse)
@router.get("/m/", response_class=HTMLResponse)
async def serve_mobile_index(request: Request):
    index_file = TEMPLATES_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return HTMLResponse("<h1>CEFA Serenity 2.0 Mobile Loading...</h1>")

@router.get("/m/set-preference")
async def set_mobile_preference(mode: str = "mobile"):
    redirect_url = "/m" if mode == "mobile" else "/"
    response = RedirectResponse(url=redirect_url, status_code=303)
    response.set_cookie(key="cefa_view_mode", value=mode, max_age=86400 * 30)
    return response

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import HOST, PORT, APP_NAME, APP_SUBTITLE
from app.routers.auth import router as auth_router
from app.routers.dashboard import router as dashboard_router
from app.routers.intakes import router as intakes_router
from app.routers.assessments import router as assessments_router
from app.routers.invoicing import router as invoicing_router
from app.routers.learners import router as learners_router
from Mobile.mobile_router import router as mobile_router, is_mobile_user_agent

# Check if port override is passed via CLI
run_port = PORT
if len(sys.argv) > 1:
    try:
        run_port = int(sys.argv[1])
    except ValueError:
        pass

app = FastAPI(
    title=f"{APP_NAME} - {APP_SUBTITLE} (Live)",
    description="CEFA Enterprise Web Portal (MS Access to Web Migration)",
    version="2.0.0"
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(intakes_router)
app.include_router(assessments_router)
app.include_router(invoicing_router)
app.include_router(learners_router)
app.include_router(mobile_router)

# Mount Static Files
static_dir = BASE_DIR / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

templates_dir = BASE_DIR / "templates"
templates_dir.mkdir(parents=True, exist_ok=True)

@app.get("/", response_class=HTMLResponse)
async def serve_index(request: Request):
    user_agent = request.headers.get("user-agent", "")
    nomobile = request.query_params.get("nomobile")
    cookie_pref = request.cookies.get("cefa_view_mode")

    # Mobile User-Agent auto-redirection
    if is_mobile_user_agent(user_agent) and nomobile != "1" and cookie_pref != "desktop":
        return RedirectResponse(url="/m", status_code=303)

    index_file = templates_dir / "index.html"
    if index_file.exists():
        response = FileResponse(index_file)
        if nomobile == "1":
            response.set_cookie(key="cefa_view_mode", value="desktop", max_age=86400 * 30)
        return response
    return HTMLResponse("<h1>CEFA Serenity 2.0 Web Portal Loading...</h1>")

@app.get("/favicon.ico", include_in_schema=False)
async def serve_favicon():
    ico_file = static_dir / "favicon.ico"
    if ico_file.exists():
        return FileResponse(ico_file, media_type="image/x-icon")
    icon_file = static_dir / "CEFAAppIcon.jpg"
    if icon_file.exists():
        return FileResponse(icon_file, media_type="image/jpeg")
    return HTMLResponse(status_code=404)

@app.get("/apple-touch-icon.png", include_in_schema=False)
@app.get("/apple-touch-icon-precomposed.png", include_in_schema=False)
@app.get("/apple-touch-icon", include_in_schema=False)
async def serve_apple_touch_icon():
    png_file = static_dir / "apple-touch-icon.png"
    if png_file.exists():
        return FileResponse(png_file, media_type="image/png")
    icon_file = static_dir / "CEFAAppIcon.jpg"
    if icon_file.exists():
        return FileResponse(icon_file, media_type="image/jpeg")
    return HTMLResponse(status_code=404)

@app.get("/manifest.json", include_in_schema=False)
async def serve_manifest():
    manifest_file = static_dir / "manifest.json"
    if manifest_file.exists():
        return FileResponse(manifest_file, media_type="application/manifest+json")
    return HTMLResponse(status_code=404)

@app.get("/health")
async def health_check():
    return {"status": "ok", "app": APP_NAME, "version": "2.0.0", "port": run_port, "mode": "Live"}

if __name__ == "__main__":
    print(f"============================================================")
    print(f" Starting {APP_NAME} Live Backend on http://localhost:{run_port}")
    print(f"============================================================")
    uvicorn.run("main:app", host=HOST, port=run_port, reload=False)

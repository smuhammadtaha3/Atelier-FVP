import secrets
import os
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, engine
from . import models  # noqa: F401  (register models)
from .routes import analysis, auth, context, brands, tryon, sessions


def create_app() -> FastAPI:
    Base.metadata.create_all(bind=engine)

    app = FastAPI(title="Virtual Fashion Assistant API", version="1.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(analysis.router)
    app.include_router(context.router)
    app.include_router(brands.router)
    app.include_router(tryon.router)
    app.include_router(sessions.router)

    if settings.BOOT_TOKEN_INVALIDATION:
        app.state.api_boot_id = secrets.token_hex(16)
    else:
        app.state.api_boot_id = None

    @app.get("/api/health")
    def health():
        out: dict = {"status": "ok"}
        bid = getattr(app.state, "api_boot_id", None)
        if bid:
            out["boot_id"] = bid
        return out
    
    # =========================================================================
    # HEROKU MONOREPO CONFIG: SERVE FRONTEND STATIC ASSETS NATIVELY
    # =========================================================================
    
    # 1. Define path to Vite's compiled production directory
    FRONTEND_DIST_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../frontend/dist"))

    # 2. Serve static compiler assets (/assets/index-xyz.js, etc.)
    assets_dir = os.path.join(FRONTEND_DIST_DIR, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")
        
    # 3. Add this for your images
    media_dir = os.path.join(FRONTEND_DIST_DIR, "media")
    if os.path.exists(media_dir):
        app.mount("/media", StaticFiles(directory=media_dir), name="frontend-media")

    # 4. Add this for your favicons and root index.html files
    if os.path.exists(FRONTEND_DIST_DIR):
        app.mount("/", StaticFiles(directory=FRONTEND_DIST_DIR, html=True), name="frontend-root")

    # 3. Fallback Catch-all Route for Single Page App Client-side Routing (React Router)
    @app.get("/{catchall:path}")
    def read_index(catchall: str):
        # Prevent intercepting unmapped backend API endpoints
        if catchall.startswith("api/"):
            return {"detail": "Not Found"}, 404
            
        index_path = os.path.join(FRONTEND_DIST_DIR, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        return {"message": "Frontend production assets not found. Run deployment build scripts."}
    
    return app

app = create_app()
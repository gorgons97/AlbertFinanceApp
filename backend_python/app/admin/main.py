import os
import logging
from fastapi import FastAPI, Depends
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from .auth import require_admin
from .routes import utenti, notifiche, backup, sistema, impostazioni

logger = logging.getLogger("albert_admin")

app = FastAPI(
    title="Albert Admin Portal",
    description="Portale di amministrazione interna Albert",
    docs_url=None,
    redoc_url=None,
)

# CORS per l'accesso locale
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Registrazione router amministrativi
app.include_router(utenti.router)
app.include_router(notifiche.router)
app.include_router(backup.router)
app.include_router(sistema.router)
app.include_router(impostazioni.router)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
INDEX_PATH = os.path.join(STATIC_DIR, "index.html")


@app.get("/", response_class=HTMLResponse)
def index_admin(admin: str = Depends(require_admin)):
    """Restituisce l'interfaccia grafica della dashboard amministrativa."""
    if os.path.exists(INDEX_PATH):
        return FileResponse(INDEX_PATH)
    return "<h1>Albert Admin Portal</h1><p>Interfaccia grafica non trovata.</p>"

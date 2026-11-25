import os
import logging
import asyncio
from fastapi import FastAPI, Depends
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from ..database import SessionLocal
from .auth import require_admin
from .routes import utenti, notifiche, backup, sistema, impostazioni
from .routes.backup import verifica_ed_esegui_backup_automatico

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


async def scheduler_backup_automatici():
    """Loop asincrono in background: verifica periodicamente i backup scadenzati e applica la rotazione."""
    logger.info("[BACKUP SCHEDULER] Loop di controllo backup avviato (check ogni 60s).")
    # Breve pausa iniziale per attendere l'avvio completo dell'applicazione
    await asyncio.sleep(10)
    while True:
        try:
            with SessionLocal() as db:
                verifica_ed_esegui_backup_automatico(db)
        except asyncio.CancelledError:
            logger.info("[BACKUP SCHEDULER] Loop arrestato.")
            break
        except Exception as e:
            logger.error(f"[BACKUP SCHEDULER] Errore nel ciclo di controllo: {e}", exc_info=True)

        await asyncio.sleep(60)


@app.on_event("startup")
async def on_startup():
    asyncio.create_task(scheduler_backup_automatici())


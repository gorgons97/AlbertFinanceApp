import os
import logging
import asyncio
from datetime import datetime, time, timedelta
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes import (
    auth, categorie, portafogli, transazioni, transazioni_periodiche,
    backup, notifiche, eliminazione,
)
from .database import SessionLocal
from .services.transazioni_periodiche_service import processa_transazioni_periodiche_del_giorno

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

# CORS configurabile via variabile d'ambiente (produzione):
#   CORS_ORIGINS="https://albert.tuodominio.it,https://www.albert.tuodominio.it"
# Se non impostata, in sviluppo accetta tutte le origini.
cors_env = os.environ.get("CORS_ORIGINS", "").strip()
if cors_env:
    allow_origins = [o.strip() for o in cors_env.split(",") if o.strip()]
else:
    allow_origins = ["*"]
    logger.warning(
        "ATTENZIONE: CORS_ORIGINS non impostata — tutte le origini cross-origin sono permesse! "
        "Imposta CORS_ORIGINS in produzione."
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["Autenticazione"])
app.include_router(categorie.router, prefix="/api/categorie", tags=["Categorie"])
app.include_router(portafogli.router, prefix="/api/portafogli", tags=["Portafogli"])
app.include_router(transazioni.router, prefix="/api/transazioni", tags=["Transazioni"])
app.include_router(transazioni_periodiche.router, prefix="/api/transazioni-periodiche", tags=["Transazioni Periodiche"])
app.include_router(backup.router, prefix="/api/backup", tags=["Backup"])
app.include_router(notifiche.router, prefix="/api/notifiche", tags=["Notifiche"])
app.include_router(eliminazione.router, prefix="/api/eliminazione", tags=["Eliminazione"])


async def scheduler_transazioni_periodiche():
    """Loop asincrono in background: esegue un controllo all'avvio e poi ogni giorno a mezzanotte."""
    # Controllo all'avvio dell'applicazione
    try:
        with SessionLocal() as db:
            processa_transazioni_periodiche_del_giorno(db)
    except Exception as e:
        logger.error(f"[SCHEDULER] Errore esecuzione iniziale: {e}", exc_info=True)

    while True:
        try:
            ora_corrente = datetime.now()
            prossima_mezzanotte = datetime.combine(
                ora_corrente.date() + timedelta(days=1),
                time(0, 0, 5)
            )
            secondi_attesa = max(5, (prossima_mezzanotte - ora_corrente).total_seconds())
            logger.info(f"[SCHEDULER] Prossima esecuzione transazioni periodiche tra {int(secondi_attesa)}s (alle {prossima_mezzanotte})")
            await asyncio.sleep(secondi_attesa)

            with SessionLocal() as db:
                res = processa_transazioni_periodiche_del_giorno(db)
                logger.info(f"[SCHEDULER] Elaborazione completata: {res}")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"[SCHEDULER] Errore nel ciclo periodico: {e}", exc_info=True)
            await asyncio.sleep(60)


@app.on_event("startup")
async def startup_event():
    asyncio.create_task(scheduler_transazioni_periodiche())


@app.get("/")
def read_root():
    return {"message": "Benvenuto nel tuo backend!"}

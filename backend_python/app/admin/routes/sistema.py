import os
import shutil
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text

from ...database import get_db
from ..auth import require_admin
from .backup import BACKUPS_DIR, _formatta_bytes

router = APIRouter(prefix="/api/sistema", tags=["Admin - Sistema"])


@router.get("/storage")
def info_storage(
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """
    Restituisce metriche dettagliate sulle risorse e sullo storage:
    - Spazio disco host / container (totale, usato, libero, %)
    - Dimensione del database PostgreSQL
    - Spazio occupato dai file di backup
    """
    # 1. Spazio Disco (Filesystem)
    disco_totale, disco_usato, disco_libero = shutil.disk_usage("/")
    perc_disco = round((disco_usato / disco_totale) * 100, 1) if disco_totale else 0.0

    # 2. Dimensione Database PostgreSQL
    db_size_bytes = 0
    db_size_pretty = "0 MB"
    try:
        res = db.execute(text("SELECT pg_database_size(current_database()), pg_size_pretty(pg_database_size(current_database()));")).first()
        if res:
            db_size_bytes = int(res[0])
            db_size_pretty = str(res[1])
    except Exception:
        pass

    # 3. Spazio Cartella Backup
    backup_size_bytes = 0
    backup_count = 0
    if os.path.exists(BACKUPS_DIR):
        for f in os.listdir(BACKUPS_DIR):
            fp = os.path.join(BACKUPS_DIR, f)
            if os.path.isfile(fp):
                backup_size_bytes += os.path.getsize(fp)
                backup_count += 1

    return {
        "disco": {
            "totale_bytes": disco_totale,
            "totale_formattato": _formatta_bytes(disco_totale),
            "usato_bytes": disco_usato,
            "usato_formattato": _formatta_bytes(disco_usato),
            "libero_bytes": disco_libero,
            "libero_formattato": _formatta_bytes(disco_libero),
            "percentuale_uso": perc_disco,
        },
        "database": {
            "dimensione_bytes": db_size_bytes,
            "dimensione_formattata": db_size_pretty,
        },
        "backup": {
            "conteggio_file": backup_count,
            "dimensione_bytes": backup_size_bytes,
            "dimensione_formattata": _formatta_bytes(backup_size_bytes),
        },
    }

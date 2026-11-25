from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, validator
from typing import Optional, List
from decimal import Decimal

from ...database import get_db
from ...models import ImpostazioneSistema, BuonoSconto
from ..auth import require_admin

router = APIRouter(prefix="/api/impostazioni", tags=["Admin - Impostazioni"])


class PianiRequest(BaseModel):
    costo_mensile: float
    costo_annuale: float


class BuonoScontoCreate(BaseModel):
    codice: str
    tipo: str = "percentuale"  # 'percentuale' o 'fisso'
    valore: float
    attivo: Optional[bool] = True

    @validator('tipo')
    def valida_tipo(cls, v):
        if v not in ('percentuale', 'fisso'):
            raise ValueError("Tipo buono sconto deve essere 'percentuale' o 'fisso'")
        return v

    @validator('valore')
    def valida_valore(cls, v):
        if v <= 0:
            raise ValueError("Il valore dello sconto deve essere positivo")
        return v


@router.get("/piani")
def leggi_piani(
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Restituisce i costi di abbonamento configurati."""
    mensile = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == "costo_abbonamento_mensile").first()
    annuale = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == "costo_abbonamento_annuale").first()

    return {
        "costo_mensile": float(mensile.valore) if mensile and mensile.valore else 4.99,
        "costo_annuale": float(annuale.valore) if annuale and annuale.valore else 49.99,
    }


@router.post("/piani")
def salva_piani(
    data: PianiRequest,
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Aggiorna i costi di abbonamento."""
    for key, val in [("costo_abbonamento_mensile", str(data.costo_mensile)), ("costo_abbonamento_annuale", str(data.costo_annuale))]:
        item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == key).first()
        if not item:
            item = ImpostazioneSistema(chiave=key, valore=val)
            db.add(item)
        else:
            item.valore = val
    db.commit()
    return {"message": "Piani di abbonamento salvati con successo"}


@router.get("/buoni-sconto")
def lista_buoni_sconto(
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Elenca tutti i codici sconto creati."""
    buoni = db.query(BuonoSconto).order_by(BuonoSconto.id_buono.desc()).all()
    return [
        {
            "id_buono": b.id_buono,
            "codice": b.codice,
            "tipo": b.tipo,
            "valore": float(b.valore),
            "attivo": b.attivo,
            "data_creazione": str(b.data_creazione) if b.data_creazione else "",
        }
        for b in buoni
    ]


@router.post("/buoni-sconto")
def crea_buono_sconto(
    data: BuonoScontoCreate,
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Crea un nuovo buono sconto."""
    cod = data.codice.strip().upper()
    esistente = db.query(BuonoSconto).filter(BuonoSconto.codice == cod).first()
    if esistente:
        raise HTTPException(400, "Codice sconto già esistente")

    b = BuonoSconto(
        codice=cod,
        tipo=data.tipo,
        valore=Decimal(str(data.valore)),
        attivo=True if data.attivo is None else data.attivo,
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    return {
        "message": f"Buono sconto {b.codice} creato con successo",
        "id_buono": b.id_buono,
        "codice": b.codice,
    }


@router.patch("/buoni-sconto/{id_buono}/toggle")
def toggle_buono(
    id_buono: int,
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Attiva o disattiva un buono sconto."""
    b = db.query(BuonoSconto).filter(BuonoSconto.id_buono == id_buono).first()
    if not b:
        raise HTTPException(404, "Buono sconto non trovato")
    b.attivo = not b.attivo
    db.commit()
    return {"message": f"Buono {b.codice} {'attivato' if b.attivo else 'disattivato'}", "attivo": b.attivo}


@router.delete("/buoni-sconto/{id_buono}")
def elimina_buono(
    id_buono: int,
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Elimina definitivamente un buono sconto."""
    b = db.query(BuonoSconto).filter(BuonoSconto.id_buono == id_buono).first()
    if not b:
        raise HTTPException(404, "Buono sconto non trovato")
    db.delete(b)
    db.commit()
    return {"message": "Buono sconto eliminato con successo"}

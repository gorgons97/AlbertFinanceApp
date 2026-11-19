from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from ...database import get_db
from ...models import Utente
from ..auth import require_admin

router = APIRouter(prefix="/api/utenti", tags=["Admin - Utenti"])


class SetVipRequest(BaseModel):
    is_vip: bool


@router.get("/")
def lista_utenti_admin(
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """
    Restituisce ESCLUSIVAMENTE nome, cognome, email, id e status VIP degli utenti.
    Tutte le altre informazioni (transazioni, saldi, categorie, password) rimangono inaccessibili.
    """
    utenti = db.query(Utente.id_utente, Utente.nome, Utente.cognome, Utente.email, Utente.is_vip, Utente.data_creazione).order_by(Utente.id_utente.asc()).all()

    return [
        {
            "id_utente": u.id_utente,
            "nome": u.nome,
            "cognome": u.cognome,
            "email": u.email,
            "is_vip": bool(u.is_vip),
            "data_creazione": str(u.data_creazione) if u.data_creazione else "",
        }
        for u in utenti
    ]


@router.patch("/{id_utente}/vip")
def imposta_status_vip(
    id_utente: int,
    data: SetVipRequest,
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Assegna o revoca lo status VIP a un utente."""
    utente = db.query(Utente).filter(Utente.id_utente == id_utente).first()
    if not utente:
        raise HTTPException(404, "Utente non trovato")

    utente.is_vip = data.is_vip
    db.commit()
    db.refresh(utente)

    return {
        "message": f"Status VIP {'attivato' if utente.is_vip else 'revocato'} per {utente.nome} {utente.cognome}",
        "id_utente": utente.id_utente,
        "is_vip": utente.is_vip,
    }

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, validator
from typing import Optional, List
from decimal import Decimal, ROUND_HALF_UP

from ..database import get_db
from ..models import (
    TransazionePeriodica, Portafoglio, Categoria, Utente,
    TIPO_TRANSAZIONE, TIPO_TRANSAZIONE_REV,
    TIPO_PERIODICA, TIPO_PERIODICA_REV,
)
from .auth import get_current_user
from ..services.transazioni_periodiche_service import (
    esegui_transazione_periodica,
    processa_transazioni_periodiche_del_giorno,
    _to_decimal,
)

router = APIRouter()


def _periodica_to_out(tp: TransazionePeriodica) -> dict:
    nome_pf = tp.portafoglio.nome if tp.portafoglio else ""
    nome_pf_dest = tp.portafoglio_destinazione.nome if tp.portafoglio_destinazione else None
    if tp.categoria:
        if tp.categoria.padre:
            nome_cat = f"{tp.categoria.padre.nome} › {tp.categoria.nome}"
        else:
            nome_cat = tp.categoria.nome
    else:
        nome_cat = "Trasferimento" if tp.tipo == 3 else ""

    tipo_str = TIPO_TRANSAZIONE.get(tp.tipo, 'spesa')
    tipo_per_str = TIPO_PERIODICA.get(tp.tipo_periodica, 'ogni_giorno')

    return {
        "id_transazione_periodica": tp.id_transazione_periodica,
        "id_utente": tp.id_utente,
        "id_portafoglio": tp.id_portafoglio,
        "nome_portafoglio": nome_pf,
        "id_categoria": tp.id_categoria,
        "nome_categoria": nome_cat,
        "id_portafoglio_destinazione": tp.id_portafoglio_destinazione,
        "nome_portafoglio_destinazione": nome_pf_dest,
        "tipo": tipo_str,
        "direzione": tp.direzione,
        "importo": float(tp.importo) if tp.importo else 0.0,
        "descrizione": tp.descrizione or "",
        "tipo_periodica": tipo_per_str,
        "tipo_periodica_id": tp.tipo_periodica,
        "val_1": tp.val_1,
        "val_2": tp.val_2,
        "attivo": tp.attivo,
        "data_ultima_esecuzione": str(tp.data_ultima_esecuzione) if tp.data_ultima_esecuzione else None,
        "data_creazione": str(tp.data_creazione) if tp.data_creazione else "",
    }


class TransazionePeriodicaCreate(BaseModel):
    id_portafoglio: int
    id_categoria: Optional[int] = None
    id_portafoglio_destinazione: Optional[int] = None
    tipo: str = 'spesa'  # spesa | guadagno | trasferimento
    importo: float
    descrizione: Optional[str] = ""
    tipo_periodica: str = 'ogni_giorno'  # ogni_giorno | ogni_tot_giorni | settimanale | mensile | annuale
    val_1: Optional[int] = None
    val_2: Optional[int] = None
    attivo: Optional[bool] = True

    @validator('tipo')
    def valida_tipo(cls, v):
        if v not in TIPO_TRANSAZIONE_REV:
            raise ValueError(f"Tipo non valido. Valori ammessi: {list(TIPO_TRANSAZIONE_REV.keys())}")
        return v

    @validator('tipo_periodica')
    def valida_tipo_periodica(cls, v):
        if isinstance(v, int):
            if v not in TIPO_PERIODICA:
                raise ValueError(f"Tipo periodica non valido: {v}")
            return TIPO_PERIODICA[v]
        if v not in TIPO_PERIODICA_REV:
            raise ValueError(f"Tipo periodica non valido. Valori ammessi: {list(TIPO_PERIODICA_REV.keys())}")
        return v


class TransazionePeriodicaUpdate(BaseModel):
    id_portafoglio: int
    id_categoria: Optional[int] = None
    id_portafoglio_destinazione: Optional[int] = None
    tipo: str = 'spesa'
    importo: float
    descrizione: Optional[str] = ""
    tipo_periodica: str = 'ogni_giorno'
    val_1: Optional[int] = None
    val_2: Optional[int] = None
    attivo: Optional[bool] = True

    @validator('tipo')
    def valida_tipo(cls, v):
        if v not in TIPO_TRANSAZIONE_REV:
            raise ValueError(f"Tipo non valido. Valori ammessi: {list(TIPO_TRANSAZIONE_REV.keys())}")
        return v

    @validator('tipo_periodica')
    def valida_tipo_periodica(cls, v):
        if isinstance(v, int):
            if v not in TIPO_PERIODICA:
                raise ValueError(f"Tipo periodica non valido: {v}")
            return TIPO_PERIODICA[v]
        if v not in TIPO_PERIODICA_REV:
            raise ValueError(f"Tipo periodica non valido. Valori ammessi: {list(TIPO_PERIODICA_REV.keys())}")
        return v


@router.get("/")
def lista_transazioni_periodiche(
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Restituisce l'elenco delle transazioni periodiche configurate dall'utente."""
    items = (
        db.query(TransazionePeriodica)
        .filter(TransazionePeriodica.id_utente == user.id_utente)
        .order_by(TransazionePeriodica.id_transazione_periodica.desc())
        .all()
    )
    return [_periodica_to_out(tp) for tp in items]


@router.post("/", status_code=status.HTTP_201_CREATED)
def crea_transazione_periodica(
    data: TransazionePeriodicaCreate,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Crea una nuova transazione periodica."""
    if data.importo <= 0:
        raise HTTPException(400, "L'importo deve essere positivo")

    pf = db.query(Portafoglio).filter(Portafoglio.id_portafoglio == data.id_portafoglio).first()
    if not pf:
        raise HTTPException(404, "Portafoglio non trovato")
    if pf not in user.portafogli:
        raise HTTPException(403, "Portafoglio non associato al tuo account")
    if pf.tipo == 1:
        raise HTTPException(400, "Non puoi creare transazioni sul portafoglio generale")

    tipo_int = TIPO_TRANSAZIONE_REV[data.tipo]
    tipo_per_int = TIPO_PERIODICA_REV[data.tipo_periodica]
    direzione = 1 if tipo_int in (1, 3) else 2

    id_dest = None
    id_cat = data.id_categoria

    if tipo_int == 3:  # Trasferimento
        if not data.id_portafoglio_destinazione:
            raise HTTPException(400, "Portafoglio di destinazione obbligatorio per i trasferimenti")
        if data.id_portafoglio == data.id_portafoglio_destinazione:
            raise HTTPException(400, "Origine e destinazione devono essere diversi")
        pf_dest = db.query(Portafoglio).filter(Portafoglio.id_portafoglio == data.id_portafoglio_destinazione).first()
        if not pf_dest:
            raise HTTPException(404, "Portafoglio destinazione non trovato")
        if pf_dest not in user.portafogli:
            raise HTTPException(403, "Portafoglio destinazione non associato al tuo account")
        if pf_dest.tipo == 1:
            raise HTTPException(400, "Non puoi trasferire sul portafoglio generale")
        id_dest = data.id_portafoglio_destinazione

        # Trova o crea categoria "Trasferimento in uscita"
        cat_out = db.query(Categoria).filter(Categoria.nome == "Trasferimento in uscita", Categoria.tipo == 3).first()
        if not cat_out:
            cat_out = Categoria(nome="Trasferimento in uscita", tipo=3)
            db.add(cat_out)
            db.flush()
        id_cat = cat_out.id_categoria
    else:
        if not id_cat:
            raise HTTPException(400, "Categoria obbligatoria per spese e guadagni")
        cat = db.query(Categoria).filter(Categoria.id_categoria == id_cat).first()
        if not cat:
            raise HTTPException(404, "Categoria non trovata")
        if cat.id_utente not in (user.id_utente, None):
            raise HTTPException(403, "Categoria non associata al tuo account")

    # Validazione parametri periodicità
    val_1 = data.val_1
    val_2 = data.val_2

    if tipo_per_int == 1:  # ogni giorno
        val_1 = None
        val_2 = None
    elif tipo_per_int == 2:  # ogni tot giorni
        if not val_1 or val_1 <= 0:
            raise HTTPException(400, "Per 'ogni tot giorni' specifica un delta giorni positivo in val_1")
        if val_2 is None:
            val_2 = 0  # Inizia pronto a scattare o impostato a 0
    elif tipo_per_int == 3:  # settimanale
        if not val_1 or not (1 <= val_1 <= 7):
            raise HTTPException(400, "Per la periodicità settimanale specifica il giorno da 1 (Lunedì) a 7 (Domenica)")
        val_2 = None
    elif tipo_per_int == 4:  # mensile
        if not val_1 or not (1 <= val_1 <= 31):
            raise HTTPException(400, "Per la periodicità mensile specifica il giorno del mese da 1 a 31")
        val_2 = None
    elif tipo_per_int == 5:  # annuale
        if not val_1 or not (1 <= val_1 <= 31):
            raise HTTPException(400, "Per la periodicità annuale specifica il giorno del mese da 1 a 31")
        if not val_2 or not (1 <= val_2 <= 12):
            raise HTTPException(400, "Per la periodicità annuale specifica il mese da 1 a 12")

    tp = TransazionePeriodica(
        id_utente=user.id_utente,
        id_portafoglio=data.id_portafoglio,
        id_categoria=id_cat,
        id_portafoglio_destinazione=id_dest,
        tipo=tipo_int,
        direzione=direzione,
        importo=_to_decimal(data.importo),
        descrizione=data.descrizione or "",
        tipo_periodica=tipo_per_int,
        val_1=val_1,
        val_2=val_2,
        attivo=True if data.attivo is None else data.attivo,
    )
    db.add(tp)
    db.commit()
    db.refresh(tp)
    return _periodica_to_out(tp)


@router.put("/{tp_id}")
def modifica_transazione_periodica(
    tp_id: int,
    data: TransazionePeriodicaUpdate,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Modifica una transazione periodica esistente."""
    tp = db.query(TransazionePeriodica).filter(TransazionePeriodica.id_transazione_periodica == tp_id).first()
    if not tp:
        raise HTTPException(404, "Transazione periodica non trovata")
    if tp.id_utente != user.id_utente:
        raise HTTPException(403, "Non autorizzato")

    if data.importo <= 0:
        raise HTTPException(400, "L'importo deve essere positivo")

    pf = db.query(Portafoglio).filter(Portafoglio.id_portafoglio == data.id_portafoglio).first()
    if not pf or pf not in user.portafogli:
        raise HTTPException(400, "Portafoglio non valido o non associato")
    if pf.tipo == 1:
        raise HTTPException(400, "Non puoi usare il portafoglio generale")

    tipo_int = TIPO_TRANSAZIONE_REV[data.tipo]
    tipo_per_int = TIPO_PERIODICA_REV[data.tipo_periodica]
    direzione = 1 if tipo_int in (1, 3) else 2

    id_dest = None
    id_cat = data.id_categoria

    if tipo_int == 3:
        if not data.id_portafoglio_destinazione:
            raise HTTPException(400, "Portafoglio destinazione obbligatorio per i trasferimenti")
        if data.id_portafoglio == data.id_portafoglio_destinazione:
            raise HTTPException(400, "Origine e destinazione devono essere diversi")
        pf_dest = db.query(Portafoglio).filter(Portafoglio.id_portafoglio == data.id_portafoglio_destinazione).first()
        if not pf_dest or pf_dest not in user.portafogli:
            raise HTTPException(400, "Portafoglio destinazione non associato")
        id_dest = data.id_portafoglio_destinazione

        cat_out = db.query(Categoria).filter(Categoria.nome == "Trasferimento in uscita", Categoria.tipo == 3).first()
        if not cat_out:
            cat_out = Categoria(nome="Trasferimento in uscita", tipo=3)
            db.add(cat_out)
            db.flush()
        id_cat = cat_out.id_categoria
    else:
        if not id_cat:
            raise HTTPException(400, "Categoria obbligatoria per spese e guadagni")
        cat = db.query(Categoria).filter(Categoria.id_categoria == id_cat).first()
        if not cat or (cat.id_utente not in (user.id_utente, None)):
            raise HTTPException(400, "Categoria non valida")

    val_1 = data.val_1
    val_2 = data.val_2

    if tipo_per_int == 1:
        val_1, val_2 = None, None
    elif tipo_per_int == 2:
        if not val_1 or val_1 <= 0:
            raise HTTPException(400, "Delta giorni positivo richiesto in val_1")
        if val_2 is None:
            val_2 = 0
    elif tipo_per_int == 3:
        if not val_1 or not (1 <= val_1 <= 7):
            raise HTTPException(400, "Giorno settimana 1..7 richiesto")
        val_2 = None
    elif tipo_per_int == 4:
        if not val_1 or not (1 <= val_1 <= 31):
            raise HTTPException(400, "Giorno mese 1..31 richiesto")
        val_2 = None
    elif tipo_per_int == 5:
        if not val_1 or not (1 <= val_1 <= 31) or not val_2 or not (1 <= val_2 <= 12):
            raise HTTPException(400, "Giorno mese 1..31 e mese 1..12 richiesti")

    tp.id_portafoglio = data.id_portafoglio
    tp.id_portafoglio_destinazione = id_dest
    tp.id_categoria = id_cat
    tp.tipo = tipo_int
    tp.direzione = direzione
    tp.importo = _to_decimal(data.importo)
    tp.descrizione = data.descrizione or ""
    tp.tipo_periodica = tipo_per_int
    tp.val_1 = val_1
    tp.val_2 = val_2
    if data.attivo is not None:
        tp.attivo = data.attivo

    db.commit()
    db.refresh(tp)
    return _periodica_to_out(tp)


@router.delete("/{tp_id}")
def elimina_transazione_periodica(
    tp_id: int,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Elimina una transazione periodica."""
    tp = db.query(TransazionePeriodica).filter(TransazionePeriodica.id_transazione_periodica == tp_id).first()
    if not tp:
        raise HTTPException(404, "Transazione periodica non trovata")
    if tp.id_utente != user.id_utente:
        raise HTTPException(403, "Non autorizzato")

    db.delete(tp)
    db.commit()
    return {"message": "Transazione periodica eliminata"}


@router.patch("/{tp_id}/toggle")
def toggle_attivo_transazione_periodica(
    tp_id: int,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Attiva o sospende una transazione periodica."""
    tp = db.query(TransazionePeriodica).filter(TransazionePeriodica.id_transazione_periodica == tp_id).first()
    if not tp:
        raise HTTPException(404, "Transazione periodica non trovata")
    if tp.id_utente != user.id_utente:
        raise HTTPException(403, "Non autorizzato")

    tp.attivo = not tp.attivo
    db.commit()
    db.refresh(tp)
    return _periodica_to_out(tp)


@router.post("/{tp_id}/esegui-ora")
def esegui_ora(
    tp_id: int,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Forza l'esecuzione immediata di una specifica transazione periodica."""
    tp = db.query(TransazionePeriodica).filter(TransazionePeriodica.id_transazione_periodica == tp_id).first()
    if not tp:
        raise HTTPException(404, "Transazione periodica non trovata")
    if tp.id_utente != user.id_utente:
        raise HTTPException(403, "Non autorizzato")

    transazioni = esegui_transazione_periodica(db, tp)
    db.commit()
    db.refresh(tp)

    return {
        "message": f"Transazione periodica eseguita con successo ({len(transazioni)} movimento/i creato/i)",
        "transazione_periodica": _periodica_to_out(tp),
        "transazioni_create_ids": [t.id_transazione for t in transazioni],
    }


@router.post("/esegui-scadute")
def trigger_processa_scadute(
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Attiva il controllo ed esecuzione di tutte le transazioni periodiche scadute ad oggi."""
    risultato = processa_transazioni_periodiche_del_giorno(db)
    return risultato

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, validator
from ..database import get_db
from ..models import Categoria, Transazione, Utente, TIPO_CATEGORIA, TIPO_CATEGORIA_REV
from .auth import get_current_user

router = APIRouter()

TIPI_VALIDI = list(TIPO_CATEGORIA_REV.keys())  # ['spesa', 'guadagno', 'trasferimento']

# Categorie e sottocategorie di base predefinite per ogni utente (liberamente modificabili/eliminabili)
# Formato: (nome_madre, tipo_int, [sottocategorie...])
CATEGORIE_BASE_IT = [
    # Spese (tipo = 1)
    ("🏠 Casa", 1, ["Affitto / Mutuo", "Bollette", "Manutenzione"]),
    ("🍜 Cibo", 1, ["Supermercato", "Ristoranti e Bar"]),
    ("🚖 Trasporti", 1, ["Carburante", "Mezzi pubblici", "Manutenzione auto"]),
    ("🧘🏼 Salute", 1, ["Farmacia", "Visite mediche"]),
    ("👬🏻 Divertimento", 1, ["Svago", "Abbonamenti", "Viaggi"]),
    ("🧥 Abbigliamento", 1, []),
    ("💄 Bellezza", 1, []),
    ("📙 Istruzione", 1, []),
    ("🖼 Cultura", 1, []),
    ("🎁 Regali", 1, []),
    ("🪑 Famiglia", 1, []),
    ("💰 Risparmi", 1, []),
    ("Altro", 1, []),
    # Guadagni (tipo = 2)
    ("💰 Stipendio", 2, []),
    ("💵 Entrate extra", 2, []),
    ("📈 Investimenti", 2, []),
    ("🎁 Regali", 2, []),
    ("💳 Accredito Cointestato", 2, []),
    ("Altro", 2, []),
]

CATEGORIE_BASE_EN = [
    # Expenses (tipo = 1)
    ("🏠 Housing", 1, ["Rent / Mortgage", "Bills & Utilities", "Maintenance"]),
    ("🍜 Food & Dining", 1, ["Groceries", "Restaurants & Bars"]),
    ("🚖 Transportation", 1, ["Fuel", "Public Transit", "Car Maintenance"]),
    ("🧘🏼 Health & Wellness", 1, ["Pharmacy", "Medical Visits"]),
    ("👬🏻 Entertainment", 1, ["Leisure", "Subscriptions", "Travel"]),
    ("🧥 Clothing", 1, []),
    ("💄 Beauty & Personal Care", 1, []),
    ("📙 Education", 1, []),
    ("🖼 Culture & Events", 1, []),
    ("🎁 Gifts", 1, []),
    ("🪑 Family", 1, []),
    ("💰 Savings", 1, []),
    ("Other", 1, []),
    # Incomes (tipo = 2)
    ("💰 Salary", 2, []),
    ("💵 Extra Income", 2, []),
    ("📈 Investments", 2, []),
    ("🎁 Gifts", 2, []),
    ("💳 Shared Account Credit", 2, []),
    ("Other", 2, []),
]

CATEGORIE_BASE_DEFAULT = CATEGORIE_BASE_IT


def formatta_nome_categoria(s: str) -> str:
    """
    Pulisce gli spazi bianchi e rende maiuscola la prima lettera alfabetica,
    preservando intatte le eventuali emoji o simboli iniziali ed evitando
    di forzare in minuscolo le parole successive (es. '🏠 Casa' rimane '🏠 Casa').
    """
    if not s:
        return ""
    s = s.strip()
    for i, ch in enumerate(s):
        if ch.isalpha():
            return s[:i] + ch.upper() + s[i + 1:]
    return s


def _tipo_str(tipo_int: int) -> str:
    return TIPO_CATEGORIA.get(tipo_int, 'spesa')


def _tipo_int(tipo_str: str) -> int:
    return TIPO_CATEGORIA_REV.get(tipo_str, 1)


def crea_categorie_base_per_utente(db: Session, id_utente: int, lingua: str = "it") -> list[Categoria]:
    """
    Popola le categorie e sottocategorie di base per l'utente indicato,
    se l'utente non possiede ancora alcuna categoria.
    Supporta lingua='it' o lingua='en'.
    Ogni riga appartiene esclusivamente a `id_utente` e può essere modificata o eliminata.
    """
    esistenti = db.query(Categoria).filter(Categoria.id_utente == id_utente).count()
    if esistenti > 0:
        return db.query(Categoria).filter(Categoria.id_utente == id_utente).all()

    preset = CATEGORIE_BASE_EN if str(lingua or "").strip().lower().startswith("en") else CATEGORIE_BASE_IT

    create = []
    for nome_madre, tipo_int, sottocategorie in preset:
        madre = Categoria(
            id_utente=id_utente,
            nome=nome_madre,
            tipo=tipo_int,
            id_categoria_padre=None,
        )
        db.add(madre)
        db.flush()
        create.append(madre)

        for nome_sub in sottocategorie:
            sub = Categoria(
                id_utente=id_utente,
                nome=nome_sub,
                tipo=tipo_int,  # eredita il tipo dalla categoria madre
                id_categoria_padre=madre.id_categoria,
            )
            db.add(sub)
            create.append(sub)

    db.flush()
    return create


class CategoriaCreate(BaseModel):
    nome: str
    tipo: str = 'spesa'
    id_categoria_padre: Optional[int] = None

    @validator('tipo')
    def valida_tipo(cls, v):
        if v not in TIPI_VALIDI:
            raise ValueError(f"Tipo non valido. Scegli tra: {', '.join(TIPI_VALIDI)}")
        return v


class CategoriaUpdate(BaseModel):
    nome: str
    tipo: str = 'spesa'
    id_categoria_padre: Optional[int] = None

    @validator('tipo')
    def valida_tipo(cls, v):
        if v not in TIPI_VALIDI:
            raise ValueError(f"Tipo non valido. Scegli tra: {', '.join(TIPI_VALIDI)}")
        return v


class CategoriaOut(BaseModel):
    id_categoria: int
    nome: str
    tipo: str
    id_categoria_padre: Optional[int] = None
    nome_categoria_padre: Optional[str] = None

    class Config:
        orm_mode = True


def _categoria_to_out(cat: Categoria) -> dict:
    return {
        "id_categoria": cat.id_categoria,
        "nome": cat.nome,
        "tipo": _tipo_str(cat.tipo),
        "id_categoria_padre": cat.id_categoria_padre,
        "nome_categoria_padre": cat.padre.nome if cat.padre else None,
    }


def _ordina_categorie_gerarchicamente(categorie: list[Categoria]) -> list[Categoria]:
    """Ordina le categorie raggruppando ciascuna categoria madre seguita dalle sue sottocategorie."""
    madri = [c for c in categorie if c.id_categoria_padre is None]
    madri.sort(key=lambda c: (c.tipo, c.nome.lower()))
    figli_per_madre: dict[int, list[Categoria]] = {}
    orfani: list[Categoria] = []
    madri_ids = {m.id_categoria for m in madri}

    for c in categorie:
        if c.id_categoria_padre is not None:
            if c.id_categoria_padre in madri_ids:
                figli_per_madre.setdefault(c.id_categoria_padre, []).append(c)
            else:
                orfani.append(c)

    risultato: list[Categoria] = []
    for m in madri:
        risultato.append(m)
        sub_list = figli_per_madre.get(m.id_categoria, [])
        sub_list.sort(key=lambda s: s.nome.lower())
        risultato.extend(sub_list)

    orfani.sort(key=lambda c: (c.tipo, c.nome.lower()))
    risultato.extend(orfani)
    return risultato


# GET /api/categorie — lista categorie dell'utente
@router.get("/", response_model=list[CategoriaOut])
def lista_categorie(
    request: Request,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cats = db.query(Categoria).filter(Categoria.id_utente == user.id_utente).all()
    if not cats:
        ha_transazioni = db.query(Transazione).filter(Transazione.id_utente == user.id_utente).count() > 0
        if not ha_transazioni:
            accept_lang = request.headers.get("accept-language", "")
            lingua = "en" if accept_lang and accept_lang.lower().startswith("en") else "it"
            cats = crea_categorie_base_per_utente(db, user.id_utente, lingua=lingua)
            db.commit()
    ordinate = _ordina_categorie_gerarchicamente(cats)
    return [_categoria_to_out(c) for c in ordinate]


# GET /api/categorie/per-tipo/{tipo_str} — filtra per tipo
@router.get("/per-tipo/{tipo_str}", response_model=list[CategoriaOut])
def lista_categorie_per_tipo(
    tipo_str: str,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if tipo_str not in TIPI_VALIDI:
        raise HTTPException(status_code=400, detail=f"Tipo non valido. Scegli tra: {', '.join(TIPI_VALIDI)}")
    tipo_int = _tipo_int(tipo_str)
    cats = db.query(Categoria).filter(
        Categoria.id_utente == user.id_utente,
        Categoria.tipo == tipo_int,
    ).all()
    ordinate = _ordina_categorie_gerarchicamente(cats)
    return [_categoria_to_out(c) for c in ordinate]


# POST /api/categorie — aggiungi una nuova categoria o sottocategoria per l'utente
@router.post("/", status_code=status.HTTP_201_CREATED, response_model=CategoriaOut)
def crea_categoria(
    data: CategoriaCreate,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    nome = formatta_nome_categoria(data.nome)
    if not nome:
        raise HTTPException(status_code=400, detail="Il nome non puo' essere vuoto")

    tipo_int = _tipo_int(data.tipo)
    padre = None

    if data.id_categoria_padre is not None:
        padre = db.query(Categoria).filter(
            Categoria.id_categoria == data.id_categoria_padre,
            Categoria.id_utente == user.id_utente,
        ).first()
        if not padre:
            raise HTTPException(status_code=404, detail="Categoria madre non trovata")
        if padre.id_categoria_padre is not None:
            raise HTTPException(
                status_code=400,
                detail="Non e' possibile creare una sottocategoria di una sottocategoria",
            )
        # Eredita il tipo dalla categoria madre
        tipo_int = padre.tipo

    # Controlla duplicati per questo utente (stesso nome e stesso tipo)
    esistente = db.query(Categoria).filter(
        Categoria.id_utente == user.id_utente,
        Categoria.nome.ilike(nome),
        Categoria.tipo == tipo_int,
    ).first()
    if esistente:
        raise HTTPException(status_code=400, detail="Categoria gia' esistente")

    nuova = Categoria(
        id_utente=user.id_utente,
        nome=nome,
        tipo=tipo_int,
        id_categoria_padre=padre.id_categoria if padre else None,
    )
    db.add(nuova)
    db.commit()
    db.refresh(nuova)
    return _categoria_to_out(nuova)


# PUT /api/categorie/{id} — modifica una categoria o sottocategoria dell'utente
@router.put("/{categoria_id}", response_model=CategoriaOut)
def modifica_categoria(
    categoria_id: int,
    data: CategoriaUpdate,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = db.query(Categoria).filter(Categoria.id_categoria == categoria_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Categoria non trovata")
    if cat.id_utente != user.id_utente:
        raise HTTPException(status_code=403, detail="Categoria non associata al tuo account")

    nome = formatta_nome_categoria(data.nome)
    if not nome:
        raise HTTPException(status_code=400, detail="Il nome non puo' essere vuoto")

    nuovo_tipo = _tipo_int(data.tipo)
    padre = None

    if data.id_categoria_padre is not None:
        if data.id_categoria_padre == categoria_id:
            raise HTTPException(status_code=400, detail="Una categoria non puo' essere madre di se stessa")
        # Se questa categoria ha già delle sottocategorie, non può diventare a sua volta sottocategoria
        ha_figli = db.query(Categoria).filter(Categoria.id_categoria_padre == categoria_id).count() > 0
        if ha_figli:
            raise HTTPException(
                status_code=400,
                detail="Una categoria con sottocategorie non puo' diventare sottocategoria",
            )
        padre = db.query(Categoria).filter(
            Categoria.id_categoria == data.id_categoria_padre,
            Categoria.id_utente == user.id_utente,
        ).first()
        if not padre:
            raise HTTPException(status_code=404, detail="Categoria madre non trovata")
        if padre.id_categoria_padre is not None:
            raise HTTPException(
                status_code=400,
                detail="Non e' possibile assegnare una sottocategoria come categoria madre",
            )
        # Eredita il tipo dalla categoria madre
        nuovo_tipo = padre.tipo

    # Verifica duplicati per l'utente corrente
    duplicato = db.query(Categoria).filter(
        Categoria.id_utente == user.id_utente,
        Categoria.id_categoria != categoria_id,
        Categoria.nome.ilike(nome),
        Categoria.tipo == nuovo_tipo,
    ).first()
    if duplicato:
        raise HTTPException(status_code=400, detail="Categoria gia' esistente")

    cat.nome = nome
    cat.tipo = nuovo_tipo
    cat.id_categoria_padre = padre.id_categoria if padre else None

    # Se è una categoria madre e il tipo è cambiato, propaga il tipo alle sue sottocategorie
    if cat.id_categoria_padre is None:
        db.query(Categoria).filter(
            Categoria.id_categoria_padre == cat.id_categoria
        ).update({Categoria.tipo: nuovo_tipo}, synchronize_session=False)

    db.commit()
    db.refresh(cat)
    return _categoria_to_out(cat)


# DELETE /api/categorie/{id} — rimuovi una categoria dell'utente
@router.delete("/{categoria_id}")
def rimuovi_categoria(
    categoria_id: int,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = db.query(Categoria).filter(Categoria.id_categoria == categoria_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Categoria non trovata")
    if cat.id_utente != user.id_utente:
        raise HTTPException(status_code=403, detail="Categoria non associata al tuo account")

    # Se la categoria è referenziata da transazioni dell'utente, se ha una categoria madre
    # riassegna le transazioni alla madre, altrimenti impedisce la cancellazione con messaggio chiaro
    trans_count = db.query(Transazione).filter(Transazione.id_categoria == categoria_id).count()
    if trans_count > 0:
        if cat.id_categoria_padre is not None:
            db.query(Transazione).filter(
                Transazione.id_categoria == categoria_id
            ).update({Transazione.id_categoria: cat.id_categoria_padre}, synchronize_session=False)
        else:
            raise HTTPException(
                status_code=400,
                detail="Impossibile eliminare una categoria principale con transazioni collegate. Rinominala o sposta prima le transazioni.",
            )

    # Eventuali sottocategorie con transazioni vengono promosse a categorie principali
    figli = db.query(Categoria).filter(Categoria.id_categoria_padre == categoria_id).all()
    for figlio in figli:
        figlio.id_categoria_padre = None

    nome_cat = cat.nome
    db.delete(cat)
    db.commit()
    return {"message": f"Categoria '{nome_cat}' rimossa"}

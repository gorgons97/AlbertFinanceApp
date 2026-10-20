from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, validator
from ..database import get_db
from ..models import Categoria, Transazione, Utente, utenti_categorie, TIPO_CATEGORIA, TIPO_CATEGORIA_REV
from .auth import get_current_user

router = APIRouter()

TIPI_VALIDI = list(TIPO_CATEGORIA_REV.keys())  # ['spesa', 'guadagno', 'trasferimento']


def _tipo_str(tipo_int: int) -> str:
    return TIPO_CATEGORIA.get(tipo_int, 'spesa')


def _tipo_int(tipo_str: str) -> int:
    return TIPO_CATEGORIA_REV.get(tipo_str, 1)


class CategoriaCreate(BaseModel):
    nome: str
    tipo: str = 'spesa'

    @validator('tipo')
    def valida_tipo(cls, v):
        if v not in TIPI_VALIDI:
            raise ValueError(f"Tipo non valido. Scegli tra: {', '.join(TIPI_VALIDI)}")
        return v


class CategoriaUpdate(BaseModel):
    nome: str
    tipo: str = 'spesa'

    @validator('tipo')
    def valida_tipo(cls, v):
        if v not in TIPI_VALIDI:
            raise ValueError(f"Tipo non valido. Scegli tra: {', '.join(TIPI_VALIDI)}")
        return v


class CategoriaOut(BaseModel):
    id_categoria: int
    nome: str
    tipo: str

    class Config:
        orm_mode = True


def _categoria_to_out(cat: Categoria) -> dict:
    return {
        "id_categoria": cat.id_categoria,
        "nome": cat.nome,
        "tipo": _tipo_str(cat.tipo),
    }


# GET /api/categorie — lista categorie dell'utente
@router.get("/", response_model=list[CategoriaOut])
def lista_categorie(
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [_categoria_to_out(c) for c in user.categorie]


# GET /api/categorie?tipo=spesa — filtra per tipo
@router.get("/per-tipo/{tipo_str}", response_model=list[CategoriaOut])
def lista_categorie_per_tipo(
    tipo_str: str,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if tipo_str not in TIPI_VALIDI:
        raise HTTPException(status_code=400, detail=f"Tipo non valido. Scegli tra: {', '.join(TIPI_VALIDI)}")
    tipo_int = _tipo_int(tipo_str)
    return [_categoria_to_out(c) for c in user.categorie if c.tipo == tipo_int]


# POST /api/categorie — aggiungi una nuova categoria
@router.post("/", status_code=status.HTTP_201_CREATED, response_model=CategoriaOut)
def crea_categoria(
    data: CategoriaCreate,
    user: Utente = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    nome = data.nome.strip().capitalize()
    if not nome:
        raise HTTPException(status_code=400, detail="Il nome non puo' essere vuoto")

    tipo_int = _tipo_int(data.tipo)

    # Controlla se esiste gia' per questo utente (stesso nome e stesso tipo)
    for cat in user.categorie:
        if cat.nome.lower() == nome.lower() and cat.tipo == tipo_int:
            raise HTTPException(status_code=400, detail="Categoria gia' esistente")

    # Cerca se esiste gia' una categoria globale con stesso nome e tipo
    existing = db.query(Categoria).filter(
        Categoria.nome.ilike(nome),
        Categoria.tipo == tipo_int
    ).first()
    if existing:
        user.categorie.append(existing)
        db.commit()
        db.refresh(existing)
        return _categoria_to_out(existing)

    nuova = Categoria(nome=nome, tipo=tipo_int)
    db.add(nuova)
    db.flush()
    user.categorie.append(nuova)
    db.commit()
    db.refresh(nuova)
    return _categoria_to_out(nuova)


# PUT /api/categorie/{id} — modifica una categoria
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
    if cat not in user.categorie:
        raise HTTPException(status_code=403, detail="Categoria non associata al tuo account")

    nome = data.nome.strip().capitalize()
    if not nome:
        raise HTTPException(status_code=400, detail="Il nome non puo' essere vuoto")

    nuovo_tipo = _tipo_int(data.tipo)

    for c in user.categorie:
        if c.id_categoria != categoria_id and c.nome.lower() == nome.lower() and c.tipo == nuovo_tipo:
            raise HTTPException(status_code=400, detail="Categoria gia' esistente")

    # Verifica se la categoria attuale e' condivisa con altri utenti o usata da transazioni altrui
    altri_utenti = db.query(utenti_categorie).filter(
        utenti_categorie.c.id_categoria == categoria_id,
        utenti_categorie.c.id_utente != user.id_utente,
    ).count()
    altre_transazioni = db.query(Transazione).filter(
        Transazione.id_categoria == categoria_id,
        Transazione.id_utente != user.id_utente,
    ).count()
    is_condivisa = (altri_utenti > 0) or (altre_transazioni > 0)

    # Cerca se esiste gia' una categoria globale con il nuovo (nome, tipo)
    existing_target = db.query(Categoria).filter(
        Categoria.nome.ilike(nome),
        Categoria.tipo == nuovo_tipo,
        Categoria.id_categoria != categoria_id,
    ).first()

    if is_condivisa or existing_target is not None:
        if existing_target is not None:
            target_cat = existing_target
        else:
            target_cat = Categoria(nome=nome, tipo=nuovo_tipo)
            db.add(target_cat)
            db.flush()

        if target_cat not in user.categorie:
            user.categorie.append(target_cat)

        # Aggiorna le transazioni dell'utente corrente verso la nuova categoria
        db.query(Transazione).filter(
            Transazione.id_utente == user.id_utente,
            Transazione.id_categoria == categoria_id,
        ).update({Transazione.id_categoria: target_cat.id_categoria}, synchronize_session=False)

        # Scollega l'utente corrente dalla categoria precedente
        if cat in user.categorie:
            user.categorie.remove(cat)
        db.flush()

        # Se la vecchia categoria non era condivisa ed e' rimasta orfana, rimuovila
        if not is_condivisa:
            db.delete(cat)

        db.commit()
        db.refresh(target_cat)
        return _categoria_to_out(target_cat)

    cat.nome = nome
    cat.tipo = nuovo_tipo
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
    if cat not in user.categorie:
        raise HTTPException(status_code=403, detail="Categoria non associata al tuo account")

    nome_cat = cat.nome
    user.categorie.remove(cat)
    db.flush()

    # Se la categoria non e' piu' associata ad alcun utente ne' referenziata da transazioni, rimuovila
    ancora_associata = db.query(utenti_categorie).filter(
        utenti_categorie.c.id_categoria == categoria_id
    ).count() > 0
    ancora_usata = db.query(Transazione).filter(
        Transazione.id_categoria == categoria_id
    ).count() > 0
    if not ancora_associata and not ancora_usata:
        db.delete(cat)

    db.commit()
    return {"message": f"Categoria '{nome_cat}' rimossa"}
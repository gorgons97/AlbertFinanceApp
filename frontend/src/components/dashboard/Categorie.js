import React, { useState, useEffect, useRef } from 'react';
import { trd } from '../../i18n';
import { useTranslation } from 'react-i18next';
import api from '../../api';
import ConfirmModal from './ConfirmModal';
import './Categorie.css';

const TIPI_ICONE = { spesa: '💸', guadagno: '💰', trasferimento: '🔄' };
const TIPI_LABELS = { spesa: 'Spesa', guadagno: 'Guadagno', trasferimento: 'Trasferimento' };
const TIPI_LIST = ['spesa', 'guadagno', 'trasferimento'];

const Categorie = () => {
    const { t } = useTranslation();
    const [categorie, setCategorie] = useState([]);
    const [nuova, setNuova] = useState('');
    const [tipoCat, setTipoCat] = useState('spesa');
    const [padreId, setPadreId] = useState('');
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState('');

    const [editingId, setEditingId] = useState(null);
    const [editNome, setEditNome] = useState('');
    const [editTipo, setEditTipo] = useState('spesa');
    const [editPadreId, setEditPadreId] = useState('');

    const [deleteTarget, setDeleteTarget] = useState(null);
    const inputNuovaRef = useRef(null);

    useEffect(() => {
        caricaCategorie();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const caricaCategorie = async () => {
        try {
            setLoading(true);
            const res = await api.get('/api/categorie/');
            setCategorie(res.data);
        } catch (err) {
            setError(t('Errore nel caricamento delle categorie'));
        } finally {
            setLoading(false);
        }
    };

    // Categorie principali (che possono fare da categoria madre)
    const categorieMadri = categorie.filter(c => !c.id_categoria_padre);

    const handlePadreChange = (val) => {
        setPadreId(val);
        if (val) {
            const madre = categorie.find(c => c.id_categoria === Number(val));
            if (madre) {
                setTipoCat(madre.tipo);
            }
        }
    };

    const handleTipoChange = (val) => {
        setTipoCat(val);
        if (padreId) {
            const madre = categorie.find(c => c.id_categoria === Number(padreId));
            if (madre && madre.tipo !== val) {
                setPadreId('');
            }
        }
    };

    const preparaSottocategoria = (madre) => {
        setPadreId(String(madre.id_categoria));
        setTipoCat(madre.tipo);
        if (inputNuovaRef.current) {
            inputNuovaRef.current.focus();
        }
    };

    const aggiungiCategoria = async (e) => {
        e.preventDefault();
        if (!nuova.trim()) return;
        try {
            setError('');
            const payload = {
                nome: nuova.trim(),
                tipo: tipoCat,
                id_categoria_padre: padreId ? Number(padreId) : null,
            };
            const res = await api.post('/api/categorie/', payload);
            await caricaCategorie();
            setNuova('');
            setPadreId('');
            setSuccess(`"${res.data.nome}" ${t('aggiunta!')}`);
            setTimeout(() => setSuccess(''), 2500);
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t("Errore durante l'aggiunta"));
        }
    };

    const iniziaModifica = (cat) => {
        setEditingId(cat.id_categoria);
        setEditNome(cat.nome);
        setEditTipo(cat.tipo || 'spesa');
        setEditPadreId(cat.id_categoria_padre ? String(cat.id_categoria_padre) : '');
    };

    const annullaModifica = () => setEditingId(null);

    const handleEditPadreChange = (val) => {
        setEditPadreId(val);
        if (val) {
            const madre = categorie.find(c => c.id_categoria === Number(val));
            if (madre) {
                setEditTipo(madre.tipo);
            }
        }
    };

    const salvaModifica = async (catId) => {
        if (!editNome.trim()) return;
        try {
            setError('');
            const payload = {
                nome: editNome.trim(),
                tipo: editTipo,
                id_categoria_padre: editPadreId ? Number(editPadreId) : null,
            };
            const res = await api.put(`/api/categorie/${catId}`, payload);
            await caricaCategorie();
            setEditingId(null);
            setSuccess(`"${res.data.nome}" ${t('aggiornata!')}`);
            setTimeout(() => setSuccess(''), 2500);
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t('Errore durante la modifica'));
        }
    };

    const confermaElimina = (cat) => setDeleteTarget(cat);

    const eseguiElimina = async () => {
        if (!deleteTarget) return;
        try {
            setError('');
            await api.delete(`/api/categorie/${deleteTarget.id_categoria}`);
            await caricaCategorie();
            setSuccess(`"${deleteTarget.nome}" ${t('rimossa')}`);
            setTimeout(() => setSuccess(''), 2500);
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t('Errore durante la rimozione'));
        } finally {
            setDeleteTarget(null);
        }
    };

    const haSottocategorie = (catId) => categorie.some(c => c.id_categoria_padre === catId);

    if (loading) {
        return <div className="categorie-page"><p className="categorie-loading">{t('Caricamento categorie...')}</p></div>;
    }

    return (
        <div className="categorie-page">
            <h2>{t("Le tue Categorie")}</h2>

            <form onSubmit={aggiungiCategoria} className="categorie-form">
                <input
                    ref={inputNuovaRef}
                    type="text"
                    className="categorie-input"
                    placeholder={padreId ? t("Nuova sottocategoria...") : t("Nuova categoria...")}
                    value={nuova}
                    onChange={e => setNuova(e.target.value)}
                    maxLength={50}
                />
                <select
                    className="categorie-input categorie-input-padre"
                    value={padreId}
                    onChange={e => handlePadreChange(e.target.value)}
                    title={t("Categoria madre (opzionale)")}
                >
                    <option value="">{t("Nessuna madre (principale)")}</option>
                    {categorieMadri.map(m => (
                        <option key={m.id_categoria} value={m.id_categoria}>
                            ↳ {t("Sotto")}: {m.nome} ({t(TIPI_LABELS[m.tipo] || m.tipo)})
                        </option>
                    ))}
                </select>
                <select
                    className="categorie-input categorie-input-tipo"
                    value={tipoCat}
                    onChange={e => handleTipoChange(e.target.value)}
                    disabled={!!padreId}
                    title={padreId ? t("Il tipo è ereditato dalla categoria madre") : t("Tipo categoria")}
                >
                    {TIPI_LIST.map(tipo => (
                        <option key={tipo} value={tipo}>{TIPI_ICONE[tipo]} {t(TIPI_LABELS[tipo])}</option>
                    ))}
                </select>
                <button type="submit" className="categorie-add-btn" title={t("Aggiungi categoria")}>
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                        <path d="M12 5v14M5 12h14"/>
                    </svg>
                    <span className="categorie-add-btn-text">
                        {padreId ? t("Aggiungi sottocategoria") : t("Aggiungi categoria")}
                    </span>
                </button>
            </form>

            {error && <div className="categorie-message error">{error}</div>}
            {success && <div className="categorie-message success">{success}</div>}

            {categorie.length === 0 ? (
                <div className="categorie-empty">
                    <span className="empty-icon">🏷️</span>
                    <p>{t("Nessuna categoria creata.")}</p>
                    <p className="empty-hint">{t("Usa il campo sopra per aggiungerne una.")}</p>
                </div>
            ) : (
                <ul className="categorie-list">
                    {categorie.map(cat => {
                        const isSub = !!cat.id_categoria_padre;
                        const hasChildren = haSottocategorie(cat.id_categoria);
                        return (
                            <li
                                key={cat.id_categoria}
                                className={`categorie-item ${isSub ? 'categorie-item-sub' : 'categorie-item-root'}`}
                            >
                                {editingId === cat.id_categoria ? (
                                    <div className="categorie-edit-row">
                                        <input
                                            type="text"
                                            className="categorie-edit-input"
                                            value={editNome}
                                            onChange={e => setEditNome(e.target.value)}
                                            maxLength={50}
                                            autoFocus
                                        />
                                        {!hasChildren && (
                                            <select
                                                className="categorie-edit-input categorie-edit-padre"
                                                value={editPadreId}
                                                onChange={e => handleEditPadreChange(e.target.value)}
                                            >
                                                <option value="">{t("Categoria principale")}</option>
                                                {categorieMadri
                                                    .filter(m => m.id_categoria !== cat.id_categoria)
                                                    .map(m => (
                                                        <option key={m.id_categoria} value={m.id_categoria}>
                                                            ↳ {m.nome}
                                                        </option>
                                                    ))}
                                            </select>
                                        )}
                                        <select
                                            className="categorie-edit-input categorie-edit-tipo"
                                            value={editTipo}
                                            onChange={e => setEditTipo(e.target.value)}
                                            disabled={!!editPadreId}
                                        >
                                            {TIPI_LIST.map(tipo => (
                                                <option key={tipo} value={tipo}>{TIPI_ICONE[tipo]} {t(TIPI_LABELS[tipo])}</option>
                                            ))}
                                        </select>
                                        <div className="categorie-edit-actions">
                                            <button
                                                className="categorie-edit-save"
                                                onClick={() => salvaModifica(cat.id_categoria)}
                                                title={t("Salva")}
                                            >
                                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                                                    <path d="M5 13l4 4L19 7"/>
                                                </svg>
                                            </button>
                                            <button className="categorie-edit-cancel" onClick={annullaModifica} title={t("Annulla")}>
                                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                                                    <path d="M18 6L6 18M6 6l12 12"/>
                                                </svg>
                                            </button>
                                        </div>
                                    </div>
                                ) : (
                                    <>
                                        {isSub && <span className="cat-sub-arrow" title={t("Sottocategoria")}>↳</span>}
                                        <span className="cat-icon">{TIPI_ICONE[cat.tipo] || '🏷️'}</span>
                                        <div className="cat-name-wrap">
                                            <span className="cat-name">{cat.nome}</span>
                                            {isSub && cat.nome_categoria_padre && (
                                                <span className="cat-parent-badge">{cat.nome_categoria_padre}</span>
                                            )}
                                        </div>
                                        <span className="cat-tipo-label-badge">{t(TIPI_LABELS[cat.tipo] || cat.tipo)}</span>
                                        <div className="cat-actions">
                                            {!isSub && (
                                                <button
                                                    type="button"
                                                    className="cat-add-sub-btn"
                                                    onClick={() => preparaSottocategoria(cat)}
                                                    title={`${t("Aggiungi sottocategoria a")} ${cat.nome}`}
                                                >
                                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                                        <path d="M12 5v14M5 12h14"/>
                                                    </svg>
                                                </button>
                                            )}
                                            <button
                                                className="cat-edit-btn"
                                                onClick={() => iniziaModifica(cat)}
                                                title={`${t("Modifica")} ${cat.nome}`}
                                            >
                                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                                    <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>
                                                    <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>
                                                </svg>
                                            </button>
                                            <button
                                                className="cat-delete-btn"
                                                onClick={() => confermaElimina(cat)}
                                                title={`${t("Elimina")} ${cat.nome}`}
                                            >
                                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                                                    <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                                                </svg>
                                            </button>
                                        </div>
                                    </>
                                )}
                            </li>
                        );
                    })}
                </ul>
            )}

            <ConfirmModal
                isOpen={!!deleteTarget}
                title={t("Elimina categoria")}
                message={`${t('Sei sicuro di voler eliminare')} "${deleteTarget?.nome}"? ${t('Questa azione non può essere annullata.')}`}
                onConfirm={eseguiElimina}
                onCancel={() => setDeleteTarget(null)}
            />
        </div>
    );
};

export default Categorie;

import React from 'react';
import { useTranslation } from 'react-i18next';
import './Sidebar.css';

const menuItems = [
    { id: 'dashboard',    icon: '📊', label: 'Dashboard' },
    { id: 'transazioni',  icon: '💳', label: 'Transazioni' },
    { id: 'portafogli',   icon: '👛', label: 'Portafogli' },
    { id: 'categorie',    icon: '🏷️',  label: 'Categorie' },
    { id: 'report',       icon: '📈', label: 'Report' },
];

const bottomItems = [
    { id: 'impostazioni', icon: '⚙️',  label: 'Impostazioni' },
    { id: 'logout',       icon: '🚪', label: 'Esci' },
];

const Sidebar = ({ collapsed, onToggle, onMenuClick, onLogout, mobileOpen, onMobileClose, activePage, currentUser }) => {
    const { t } = useTranslation();

    const handleClick = (id, label) => {
        if (id === 'logout') {
            onLogout && onLogout();
            return;
        }
        onMenuClick && onMenuClick(id);
        if (mobileOpen) onMobileClose && onMobileClose();
    };

    const sidebarClasses = [
        'sidebar',
        collapsed && !mobileOpen ? 'collapsed' : '',
        mobileOpen ? 'mobile-open' : '',
    ].filter(Boolean).join(' ');

    return (
        <>
            {/* Overlay scuro su mobile quando sidebar e' aperta */}
            {mobileOpen && <div className="sidebar-overlay" onClick={onMobileClose}></div>}

            <aside className={sidebarClasses}>
                <div className="sidebar-header">
                    <div className="sidebar-logo">
                        <span className="logo-text">{collapsed && !mobileOpen ? 'A' : 'Albert'}</span>
                        {currentUser?.is_vip && (
                            <span className={`vip-badge-sidebar ${collapsed && !mobileOpen ? 'collapsed' : ''}`} title={t('Utente VIP')}>
                                {collapsed && !mobileOpen ? '★' : 'VIP'}
                            </span>
                        )}
                    </div>
                    <button className="sidebar-toggle" onClick={onToggle} title={collapsed ? 'Espandi menu' : 'Riduci menu'}>
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                            {collapsed
                                ? <path d="M9 18l6-6-6-6"/>
                                : <path d="M15 18l-6-6 6-6"/>
                            }
                        </svg>
                    </button>
                </div>

                <nav className="sidebar-nav">
                    <ul className="sidebar-menu">
                        {menuItems.map(item => {
                            const isTrans = item.id === 'transazioni';
                            const isActive = item.id === activePage || (isTrans && activePage === 'transazioni-periodiche');
                            return (
                                <li key={item.id}>
                                    <button
                                        className={`sidebar-item ${isActive ? 'active' : ''}`}
                                        onClick={() => handleClick(item.id, item.label)}
                                        title={collapsed && !mobileOpen ? t(item.label) : ''}
                                    >
                                        <span className="sidebar-icon">{item.icon}</span>
                                        {!(collapsed && !mobileOpen) && <span className="sidebar-label">{t(item.label)}</span>}
                                    </button>
                                    {isTrans && !(collapsed && !mobileOpen) && (activePage === 'transazioni' || activePage === 'transazioni-periodiche') && (
                                        <ul className="sidebar-submenu">
                                            <li>
                                                <button
                                                    className={`sidebar-subitem ${activePage === 'transazioni' ? 'active' : ''}`}
                                                    onClick={() => handleClick('transazioni', 'Tutte le transazioni')}
                                                >
                                                    <span className="sidebar-subitem-bullet">•</span>
                                                    <span>{t('Tutte le transazioni')}</span>
                                                </button>
                                            </li>
                                            <li>
                                                <button
                                                    className={`sidebar-subitem ${activePage === 'transazioni-periodiche' ? 'active' : ''}`}
                                                    onClick={() => handleClick('transazioni-periodiche', 'Transazioni periodiche')}
                                                >
                                                    <span className="sidebar-subitem-bullet">•</span>
                                                    <span>{t('Transazioni periodiche')}</span>
                                                </button>
                                            </li>
                                        </ul>
                                    )}
                                </li>
                            );
                        })}
                    </ul>

                    <ul className="sidebar-menu sidebar-bottom">
                        {bottomItems.map(item => (
                            <li key={item.id}>
                                <button
                                    className={`sidebar-item ${item.id === 'logout' ? 'logout-item' : ''}`}
                                    onClick={() => handleClick(item.id, item.label)}
                                    title={collapsed && !mobileOpen ? t(item.label) : ''}
                                >
                                    <span className="sidebar-icon">{item.icon}</span>
                                    {!(collapsed && !mobileOpen) && <span className="sidebar-label">{t(item.label)}</span>}
                                </button>
                            </li>
                        ))}
                    </ul>
                </nav>
            </aside>
        </>
    );
};

export default Sidebar;

import React from 'react';
import { NavLink } from 'react-router-dom';
import { BRAND_NAME, localName } from '../menu';
import { LANGUAGES, useLanguage, useT } from '../i18n';

// the brand mark until the shop has a logo: a single tea leaf
export function LeafMark() {
    return (
        <svg viewBox="0 0 32 32" className="brand-mark" aria-hidden="true">
            <path d="M6 26C6 13 14 6 27 5c0 13-7 21-20 21z" fill="currentColor" />
            <path d="M7 25C12 19 17 14 23 10" stroke="var(--milk)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        </svg>
    );
}

// English / 中文, each written in its own language so a customer finds theirs at a glance
export function LanguageSwitch() {
    const t = useT();
    const { lang, setLang } = useLanguage();
    return (
        <div className="lang-switch" role="group" aria-label={t('nav.language')}>
            {LANGUAGES.map(({ code, label }) => (
                <button key={code} lang={code} aria-pressed={lang === code}
                    className={lang === code ? 'selected' : ''} onClick={() => setLang(code)}>
                    {label}
                </button>
            ))}
        </div>
    );
}

// `categories` come from the shop's menu, so the list follows it
function Sidebar({ categories = [] }) {
    const t = useT();
    const { lang } = useLanguage();
    const link = ({ isActive }) => `nav-link ${isActive ? 'active' : ''}`;
    return (
        <nav className="sidebar">
            <NavLink to="/" className="brand">
                <LeafMark />
                <span>{BRAND_NAME}</span>
            </NavLink>

            <div className="eyebrow nav-heading">{t('nav.menu')}</div>
            <NavLink to="/" end className={link}>{t('nav.all')}</NavLink>
            {categories.map((category) => (
                <NavLink key={category.path} to={`/${category.path}`} className={link}>{localName(category, lang)}</NavLink>
            ))}

            <div className="nav-extras">
                {/* The drink designer is unhooked until the base supports custom drinks; its files stay (see App.jsx). */}
                {/* for customers who ordered ahead in the app */}
                <NavLink to="/collect" className={link}>{t('nav.collect')}</NavLink>
                <LanguageSwitch />
            </div>
        </nav>
    );
}

export default Sidebar;

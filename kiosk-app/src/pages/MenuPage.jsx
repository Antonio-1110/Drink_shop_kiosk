import React, { useState } from 'react';
import DrinkCard from '../components/DrinkCard';
import DrinkSheet from '../components/DrinkSheet';
import { defaultChoices } from '../menu';
import { useLanguage, useT } from '../i18n';
import { closedText } from '../closed';

// Pass in the page's title and list of 'drinks' to make this page reusable. A closed shop shows its
// calm message in place of the drinks.
function MenuPage({ title, subtitle, drinks, addToCart, loading, closed }) {
    const t = useT();
    const { lang } = useLanguage();
    const shut = closed ? closedText(lang, closed) : null;
    const [selected, setSelected] = useState(null);
    return (
        <div className="menu-page">
            <header className="page-header">
                <h1>{title}</h1>
                {subtitle && <p>{subtitle}</p>}
            </header>
            {shut && (
                <div className="closed-notice" role="status">
                    <h2>{t('closed.title')}</h2>
                    <p>{shut}</p>
                </div>
            )}
            {!shut && loading && <p className="empty-note" role="status">{t('menu.loading')}</p>}
            {!shut && !loading && drinks.length === 0 && <p className="empty-note">{t('menu.empty')}</p>}
            {!shut && (
                <div className="drink-grid">
                    {drinks.map((drink) => (
                        <DrinkCard key={drink.id} drink={drink} onSelect={setSelected} />
                    ))}
                </div>
            )}
            {selected && (
                <DrinkSheet
                    item={{ drink: selected, choices: defaultChoices(selected) }}
                    confirmLabel={t('drink.add')}
                    onConfirm={(choices) => { addToCart(selected, choices); setSelected(null); }}
                    onClose={() => setSelected(null)}
                />
            )}
        </div>
    );
}

export default MenuPage;

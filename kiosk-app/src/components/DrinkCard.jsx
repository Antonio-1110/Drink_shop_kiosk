import React from 'react';
import DrinkArt from './DrinkArt';
import NutriGradeMark from './NutriGradeMark';
import { localDescription, localName, money } from '../menu';
import { useLanguage, useT } from '../i18n';
import './DrinkCard.css';

// One drink on the menu. Tapping it opens the drink's options (see DrinkSheet); a sold-out drink
// stays on the menu but can't be picked.
function DrinkCard({ drink, onSelect }) {
    const t = useT();
    const { lang } = useLanguage();
    const description = localDescription(drink, lang);
    return (
        <button className={`drink-card ${drink.sold_out ? 'sold-out' : ''}`} disabled={drink.sold_out}
            onClick={() => onSelect(drink)}>
            <DrinkArt drink={drink} />
            <div className="drink-card-info">
                <h3>{localName(drink, lang)}</h3>
                {description && <p>{description}</p>}
                <NutriGradeMark grade={drink.nutri} />
                <div className="drink-card-foot">
                    <span className="price" aria-label={t('drink.from', { price: money(drink.price) })}>
                        {money(drink.price)}
                    </span>
                    {drink.sold_out
                        ? <span className="sold-out-tag">{t('drink.soldOut')}</span>
                        : <span className="drink-card-add" aria-hidden="true">+</span>}
                </div>
            </div>
        </button>
    );
}

export default DrinkCard;

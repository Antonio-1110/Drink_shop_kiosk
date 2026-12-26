import React, { useEffect, useRef, useState } from 'react';
import { defaultChoices, localDescription, localName, money, togglePick, unitPrice } from '../menu';
import DrinkArt from './DrinkArt';
import NutriGradeMark from './NutriGradeMark';
import { useLanguage, useT } from '../i18n';
import './DrinkSheet.css';

function ChoiceRow({ label, hint, children }) {
    return (
        <div className="sheet-group" role="group" aria-label={label}>
            <div className="eyebrow">{label}{hint && <span className="sheet-hint"> · {hint}</span>}</div>
            <div className="chips">{children}</div>
        </div>
    );
}

// Choose among the options of whatever groups the drink has (size, sugar, ice, toppings, ...),
// as a panel over the menu. `item` is the cart line being added or edited: { drink, choices }.
function DrinkSheet({ item, confirmLabel, onConfirm, onClose }) {
    const t = useT();
    const { lang } = useLanguage();
    const { drink } = item;
    const [choices, setChoices] = useState(() => ({ ...defaultChoices(drink), ...item.choices }));
    const price = unitPrice(drink, choices);
    const description = localDescription(drink, lang);
    const confirmButton = useRef(null);
    const close = useRef(onClose);
    useEffect(() => { close.current = onClose; });

    // a keyboard or screen reader lands on the main button, and Escape closes the panel
    useEffect(() => {
        confirmButton.current?.focus({ preventScroll: true });
        const onKey = (e) => { if (e.key === 'Escape') close.current(); };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, []);

    const tap = (group, code) => setChoices({ ...choices, [group.code]: togglePick(group, choices[group.code] ?? [], code) });

    return (
        <div className="sheet-backdrop" onClick={onClose}>
            <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title"
                onClick={(e) => e.stopPropagation()}>
                <button className="sheet-close" onClick={onClose} aria-label={t('drink.close')}>×</button>
                <div className="sheet-art">
                    <DrinkArt drink={drink} size="lg" />
                </div>
                <div className="sheet-body">
                    <h2 id="sheet-title">{localName(drink, lang)}</h2>
                    {description && <p className="sheet-description">{description}</p>}
                    <NutriGradeMark grade={drink.nutri} size="lg" />

                    {drink.groups.map((group) => {
                        const picks = choices[group.code] ?? [];
                        const label = localName(group, lang);
                        const hint = group.max > 1 ? t('drink.pickUpTo', { max: group.max }) : null;
                        return (
                            <ChoiceRow key={group.code} label={label} hint={hint}>
                                {group.options.map((option) => {
                                    const on = picks.includes(option.code);
                                    const name = localName(option, lang);
                                    return (
                                        <button key={option.code} aria-pressed={on} disabled={option.sold_out}
                                            aria-label={`${label} ${name}`}
                                            className={`chip ${on ? 'selected' : ''} ${option.sold_out ? 'sold-out' : ''}`}
                                            onClick={() => tap(group, option.code)}>
                                            {name}
                                            {option.sold_out
                                                ? <small>{t('drink.soldOut')}</small>
                                                : option.price > 0 && <small className="price">+{money(option.price)}</small>}
                                        </button>
                                    );
                                })}
                            </ChoiceRow>
                        );
                    })}

                    <button ref={confirmButton} className="btn btn-primary btn-block sheet-confirm"
                        onClick={() => onConfirm(choices)}>
                        <span>{confirmLabel}</span>
                        <span className="price">{money(price)}</span>
                    </button>
                </div>
            </div>
        </div>
    );
}

export default DrinkSheet;

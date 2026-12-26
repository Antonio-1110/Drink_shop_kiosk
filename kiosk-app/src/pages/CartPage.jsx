import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { placeOrder } from '../api';
import DrinkArt from '../components/DrinkArt';
import DrinkSheet from '../components/DrinkSheet';
import Steps from '../components/Steps';
import { MAX_ORDER_DRINKS, cartCount, cartTotal, choiceLabels, lineQty, lineTotal, localName, money } from '../menu';
import { useLanguage, useT } from '../i18n';
import { closedText } from '../closed';
import './CartPage.css';

// what the customer should see when the base turns the order down
function orderErrorMessage(err, lang, t) {
    if (err.offline) return t('cart.offline');
    if (err.status === 429 || err.code === 'busy') return t('cart.busy');
    // a closed shop answers 503 with the reason as its code
    if (err.status === 503) return closedText(lang, { code: err.code, message: err.message });
    if (err.code === 'unavailable') return t('cart.unavailable');
    // a drink the menu no longer has
    if (err.status === 400 && err.code === 'bad_item') return t('cart.gone');
    return err.message;
}

// − 2 + : one less (which removes the line at 1) or one more of the same cup
function Quantity({ item, onChange, t }) {
    const { lang } = useLanguage();
    const qty = lineQty(item);
    const name = localName(item.drink, lang);
    return (
        <div className="qty" role="group" aria-label={`${t('cart.quantity')}: ${name}`}>
            <button onClick={() => onChange(qty - 1)} aria-label={t(qty === 1 ? 'cart.remove' : 'cart.less', { name })}>
                {qty === 1 ? <TrashIcon /> : '−'}
            </button>
            <span aria-live="polite">{qty}</span>
            <button onClick={() => onChange(qty + 1)} aria-label={t('cart.more', { name })}>+</button>
        </div>
    );
}

function TrashIcon() {
    return (
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor"
            strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
        </svg>
    );
}

function CartPage({ cartItems, updateCartItem, removeFromCart }) {
    const t = useT();
    const { lang } = useLanguage();
    const navigate = useNavigate();
    const [error, setError] = useState(null);
    const [submitting, setSubmitting] = useState(false);
    const [editing, setEditing] = useState(null); // index of the line whose options are open
    const count = cartCount(cartItems);
    const total = money(cartTotal(cartItems));
    const tooMany = count > MAX_ORDER_DRINKS;

    const checkout = async () => {
        setSubmitting(true);
        setError(null);
        try {
            const order = await placeOrder(cartItems);
            // the token proves this kiosk placed the order; the PIN and pickup QR are only sent now,
            // so they travel along for the screen that shows them once it is paid
            navigate(`/payment/${order.id}`, {
                state: { orderToken: order.token, number: order.number, pin: order.pickup_pin, pickupQr: order.pickup_qr },
            });
        } catch (err) {
            setError(orderErrorMessage(err, lang, t));
        } finally {
            setSubmitting(false);
        }
    };

    const setQty = (index, qty) => {
        setError(null);
        if (qty < 1) removeFromCart(index);
        else updateCartItem(index, { qty });
    };

    if (cartItems.length === 0) {
        return (
            <div className="cart-empty">
                <h1>{t('cart.emptyTitle')}</h1>
                <p>{t('cart.emptyText')}</p>
                <Link to="/" className="btn btn-primary">{t('cart.browse')}</Link>
            </div>
        );
    }

    return (
        <div className="cart-page">
            <Steps current={0} />
            <header className="page-header">
                <h1>{t('cart.title')}</h1>
            </header>

            <div className="cart-columns">
                <ul className="cart-list">
                    {cartItems.map((item, index) => (
                        <li key={index} className="cart-line">
                            <DrinkArt drink={item.drink} size="sm" />
                            <div className="cart-line-main">
                                <div className="cart-line-name">
                                    {localName(item.drink, lang)}
                                </div>
                                <div className="cart-line-detail">
                                    {choiceLabels(item.drink, item.choices, lang).join(' · ')}
                                </div>
                                <div className="cart-line-actions">
                                    <button className="btn-pill" onClick={() => setEditing(index)}>{t('cart.edit')}</button>
                                    <Quantity item={item} t={t} onChange={(qty) => setQty(index, qty)} />
                                </div>
                            </div>
                            <div className="cart-line-price price">{money(lineTotal(item))}</div>
                        </li>
                    ))}
                </ul>

                <aside className="cart-summary">
                    <div className="summary-row">
                        <span>{t('cart.drinks', { count })}</span>
                        <span className="price">{total}</span>
                    </div>
                    <div className="summary-row summary-total">
                        <span>{t('cart.total')}</span>
                        <span className="price">{total}</span>
                    </div>
                    {tooMany && !error && <p className="error-banner" role="alert">{t('cart.tooMany', { max: MAX_ORDER_DRINKS })}</p>}
                    {error && <p className="error-banner" role="alert">{error}</p>}
                    <button className="btn btn-primary btn-block" onClick={checkout} disabled={submitting || tooMany}>
                        {submitting ? t('cart.placing') : t('cart.continue')}
                    </button>
                    <Link to="/" className="btn btn-ghost btn-block">{t('cart.addAnother')}</Link>
                </aside>
            </div>

            {editing !== null && (
                <DrinkSheet
                    item={cartItems[editing]}
                    confirmLabel={t('drink.save')}
                    onConfirm={(choices) => { updateCartItem(editing, { choices }); setEditing(null); }}
                    onClose={() => setEditing(null)}
                />
            )}
        </div>
    );
}

export default CartPage;

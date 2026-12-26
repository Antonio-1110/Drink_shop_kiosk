import React, { useEffect, useRef, useState } from 'react';
import { collectOrder } from '../api';
import { useIdlePause } from '../idleContext';
import { useT } from '../i18n';
import './CollectPage.css';

const PIN_LENGTH = 6;
// how long a result stays on screen before the page is ready for the next customer
const RESULT_MS = 8000;

import { describeFailure } from '../pickup/pickupLogic';

function CollectPage() {
    const t = useT();
    const [pin, setPin] = useState('');
    const [busy, setBusy] = useState(false);
    const [result, setResult] = useState(null);
    const scanInput = useRef(null);

    // don't reset the kiosk under a customer who is waiting for, or reading, their result
    useIdlePause(busy || result !== null);

    const submit = async (code) => {
        if (!code || busy) return;
        setBusy(true);
        try {
            const reply = await collectOrder(code);
            const number = reply.order.number;
            // with pickup lockers the code opens the customer's locker; the pickup station follows the door
            const lockers = (reply.unlocks ?? []).map((u) => u.locker).join(t('pickup.and'));
            setResult(lockers
                ? { tone: 'ok', title: 'pickup.openingTitle', text: 'collect.lockerText', vars: { numbers: lockers, number } }
                : { tone: 'ok', title: 'collect.okTitle', text: 'collect.okText', vars: { number } });
        } catch (err) {
            setResult(describeFailure(err));
        } finally {
            setBusy(false);
            setPin('');
        }
    };

    // clear the result after a while, ready for the next customer
    useEffect(() => {
        if (!result) return undefined;
        const timer = setTimeout(() => setResult(null), RESULT_MS);
        return () => clearTimeout(timer);
    }, [result]);

    // a QR scanner on the machine types the code and presses Enter, so keep an input focused for it
    useEffect(() => {
        if (!result) scanInput.current?.focus();
    }, [result, busy]);

    const press = (digit) => {
        const next = (pin + digit).slice(0, PIN_LENGTH);
        setPin(next);
        if (next.length === PIN_LENGTH) submit(next);
    };

    if (result) {
        return (
            <div className="collect-page">
                <div className={`collect-result collect-${result.tone}`} role="status">
                    <div className="collect-icon" aria-hidden="true">
                        {result.tone === 'ok' ? '✓' : result.tone === 'warn' ? '!' : '✕'}
                    </div>
                    <h1>{t(result.title, result.vars)}</h1>
                    <p>{t(result.text, result.vars)}</p>
                    <button className="btn btn-primary collect-done" onClick={() => setResult(null)}>{t('collect.done')}</button>
                </div>
            </div>
        );
    }

    return (
        <div className="collect-page">
            <h1>{t('collect.title')}</h1>
            <p className="collect-hint">{t('collect.hint')}</p>

            <form className="collect-scan" onSubmit={(e) => {
                e.preventDefault();
                submit(e.target.elements.code.value.trim());
                e.target.reset();
            }}>
                {/* receives the scanner's typing; invisible but focused */}
                <input ref={scanInput} name="code" aria-label={t('collect.scanned')} autoComplete="off"
                    onBlur={() => setTimeout(() => scanInput.current?.focus(), 100)} />
            </form>

            <div className="collect-pin" aria-label={t('collect.pin')}>
                {Array.from({ length: PIN_LENGTH }, (_, i) => (
                    <span key={i} className={i < pin.length ? 'filled' : ''}>{pin[i] ?? ''}</span>
                ))}
            </div>

            <div className="collect-keypad">
                {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((d) => (
                    <button key={d} onClick={() => press(d)} disabled={busy}>{d}</button>
                ))}
                <button onClick={() => setPin(pin.slice(0, -1))} disabled={busy || !pin} aria-label={t('collect.delete')}>⌫</button>
                <button onClick={() => press('0')} disabled={busy}>0</button>
                <button onClick={() => setPin('')} disabled={busy || !pin}>{t('collect.clear')}</button>
            </div>

            {busy && <p className="collect-hint" role="status">{t('collect.checking')}</p>}
        </div>
    );
}

export default CollectPage;

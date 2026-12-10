// The pickup station: its own screen beside the locker wall, separate from the ordering kiosk.
// A customer scans the QR code from their app (camera or barcode scanner) or types their PIN; the
// backend checks it and asks the machine to open their locker; this screen shows which locker and
// follows the door until it has opened. See operation/lockers.py in the backend.
import { useCallback, useEffect, useRef, useState } from 'react';
import { collectOrder, fetchUnlock } from '../api';
import { LanguageSwitch, LeafMark } from '../components/Sidebar';
import { BRAND_NAME } from '../menu';
import { useLanguage, useT } from '../i18n';
import { describeFailure, lockerPhase } from './pickupLogic';
import { startQrCamera } from './qrCamera';
import './PickupStation.css';

const PIN_LENGTH = 6;
// how long a result stays on screen before the station is ready for the next customer
const RESULT_MS = 12000;
// how often to ask whether the door has opened, and when to give up (the backend gives up first)
const POLL_MS = 1000;
const POLL_GIVE_UP_MS = 30000;
// the locker wall drawn on screen has at least this many doors
const WALL_DOORS = 6;

// the locker wall: the customer's door is highlighted, and swings open once the machine says so
function LockerWall({ lockers, phase }) {
    const t = useT();
    const count = Math.max(WALL_DOORS, ...lockers);
    return (
        <div className="locker-wall" role="img" aria-label={t('pickup.lockers')}>
            {Array.from({ length: count }, (_, i) => i + 1).map((number) => {
                const mine = lockers.includes(number);
                return (
                    <div key={number} className={`locker-door ${mine ? `mine ${phase}` : ''}`}>
                        <div className="locker-inside" aria-hidden="true">{mine && <span className="locker-cup" />}</div>
                        <div className="locker-panel">
                            <span className="locker-number">{number}</span>
                            <span className="locker-light" />
                        </div>
                    </div>
                );
            })}
        </div>
    );
}

function Keypad({ pin, setPin, onComplete, disabled }) {
    const t = useT();
    const press = (digit) => {
        const next = (pin + digit).slice(0, PIN_LENGTH);
        setPin(next);
        if (next.length === PIN_LENGTH) onComplete(next);
    };
    return (
        <>
            <div className="collect-pin" aria-label={t('collect.pin')}>
                {Array.from({ length: PIN_LENGTH }, (_, i) => (
                    <span key={i} className={i < pin.length ? 'filled' : ''}>{pin[i] ?? ''}</span>
                ))}
            </div>
            <div className="collect-keypad">
                {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((d) => (
                    <button key={d} onClick={() => press(d)} disabled={disabled}>{d}</button>
                ))}
                <button onClick={() => setPin(pin.slice(0, -1))} disabled={disabled || !pin} aria-label={t('collect.delete')}>⌫</button>
                <button onClick={() => press('0')} disabled={disabled}>0</button>
                <button onClick={() => setPin('')} disabled={disabled || !pin}>{t('collect.clear')}</button>
            </div>
        </>
    );
}

function CameraScanner({ active, onCode }) {
    const t = useT();
    const video = useRef(null);
    const [state, setState] = useState('starting'); // starting, on, off
    const latest = useRef(onCode);
    useEffect(() => { latest.current = onCode; }, [onCode]);

    useEffect(() => {
        if (!active) return undefined;
        let stop = null;
        let cancelled = false;
        if (!navigator.mediaDevices?.getUserMedia) {
            queueMicrotask(() => setState('off'));
            return undefined;
        }
        startQrCamera(video.current, (code) => latest.current(code))
            .then((stopCamera) => {
                if (cancelled) stopCamera();
                else { stop = stopCamera; setState('on'); }
            })
            .catch(() => { if (!cancelled) setState('off'); });
        return () => { cancelled = true; stop?.(); };
    }, [active]);

    return (
        <div className={`camera-box camera-${state}`}>
            <video ref={video} muted playsInline aria-hidden="true" />
            <div className="camera-frame" aria-hidden="true"><i /><i /><i /><i /></div>
            {state !== 'on' && (
                <p className="camera-note" role="status">
                    {t(state === 'starting' ? 'pickup.cameraStarting' : 'pickup.cameraOff')}
                </p>
            )}
        </div>
    );
}

function PickupStation() {
    const t = useT();
    const { lang, setLang } = useLanguage();
    const [pin, setPin] = useState('');
    const [busy, setBusy] = useState(false);
    // { kind: 'lockers', order, unlocks, reopened } | { kind: 'handed', order } | { kind: 'refused', tone, title, text }
    const [result, setResult] = useState(null);
    const scanInput = useRef(null);
    const busyRef = useRef(false);

    const reset = useCallback(() => {
        setResult(null);
        setPin('');
        if (lang !== 'en') setLang('en');
    }, [lang, setLang]);

    const submit = useCallback(async (code) => {
        if (!code || busyRef.current) return;
        busyRef.current = true;
        setBusy(true);
        try {
            const reply = await collectOrder(code);
            const unlocks = reply.unlocks ?? [];
            setResult(unlocks.length
                ? { kind: 'lockers', order: reply, unlocks, reopened: reply.reopened, started: Date.now() }
                : { kind: 'handed', order: reply });
        } catch (err) {
            setResult({ kind: 'refused', ...describeFailure(err) });
        } finally {
            busyRef.current = false;
            setBusy(false);
            setPin('');
        }
    }, []);

    // follow the doors until each has opened or failed
    const waiting = result?.kind === 'lockers' && lockerPhase(result.unlocks) === 'opening';
    useEffect(() => {
        if (!waiting) return undefined;
        const timer = setTimeout(async () => {
            const giveUp = Date.now() - result.started > POLL_GIVE_UP_MS;
            const unlocks = await Promise.all(result.unlocks.map((u) => (u.status !== 'PENDING' ? u
                : fetchUnlock(u.id).catch(() => u).then((now) => (giveUp && now.status === 'PENDING'
                    ? { ...now, status: 'FAILED' } : now)))));
            setResult((current) => (current === result ? { ...result, unlocks } : current));
        }, POLL_MS);
        return () => clearTimeout(timer);
    }, [waiting, result]);

    // back to the start after a while, ready for the next customer (not while a door is opening)
    useEffect(() => {
        if (!result || waiting) return undefined;
        const timer = setTimeout(reset, RESULT_MS);
        return () => clearTimeout(timer);
    }, [result, waiting, reset]);

    // a barcode scanner types the code and presses Enter, so keep an input focused for it
    useEffect(() => {
        if (!result) scanInput.current?.focus();
    }, [result, busy]);

    let screen;
    if (result?.kind === 'lockers') {
        const phase = lockerPhase(result.unlocks);
        const lockers = result.unlocks.map((u) => u.locker);
        const numbers = lockers.join(t('pickup.and'));
        const drinks = t('cart.drinks', { count: result.order.items.length });
        const title = { opening: 'pickup.openingTitle', open: result.reopened ? 'pickup.reopenTitle' : 'pickup.openTitle', failed: 'pickup.failedTitle' }[phase];
        const text = { opening: 'pickup.openingText', open: 'pickup.openText', failed: 'pickup.failedText' }[phase];
        screen = (
            <section className={`pickup-result pickup-${phase}`} role="status" aria-live="polite">
                <LockerWall lockers={lockers} phase={phase} />
                <div className="pickup-message">
                    <div className="eyebrow">{t('pickup.locker', { number: numbers })}</div>
                    <h1>{t(title, { numbers })}</h1>
                    <p>{t(text, { id: result.order.id, drinks })}</p>
                    {phase !== 'opening' && (
                        <button className="btn btn-primary" onClick={reset}>{t('collect.done')}</button>
                    )}
                </div>
            </section>
        );
    } else if (result) {
        const ok = result.kind === 'handed';
        const tone = ok ? 'ok' : result.tone;
        screen = (
            <section className="pickup-result-simple">
                <div className={`collect-result collect-${tone}`} role="status">
                    <div className="collect-icon" aria-hidden="true">{ok ? '✓' : tone === 'warn' ? '!' : '✕'}</div>
                    <h1>{t(ok ? 'collect.okTitle' : result.title)}</h1>
                    <p>{ok ? t('pickup.handedText', { id: result.order.id, drinks: t('cart.drinks', { count: result.order.items.length }) })
                        : t(result.text)}</p>
                    <button className="btn btn-primary collect-done" onClick={reset}>{t('collect.done')}</button>
                </div>
            </section>
        );
    } else {
        screen = (
            <section className="pickup-start">
                <h1>{t('pickup.title')}</h1>
                <p className="collect-hint">{t('pickup.hint')}</p>
                <form className="collect-scan" onSubmit={(e) => {
                    e.preventDefault();
                    submit(e.target.elements.code.value.trim());
                    e.target.reset();
                }}>
                    {/* receives a barcode scanner's typing; invisible but focused */}
                    <input ref={scanInput} name="code" aria-label={t('collect.scanned')} autoComplete="off"
                        onBlur={() => setTimeout(() => scanInput.current?.focus(), 100)} />
                </form>
                <div className="pickup-ways">
                    <div className="pickup-card">
                        <h2>{t('pickup.scanTitle')}</h2>
                        <CameraScanner active={!busy} onCode={submit} />
                        <p className="collect-hint">{t('pickup.scanHint')}</p>
                    </div>
                    <div className="pickup-or" aria-hidden="true"><span>{t('pickup.or')}</span></div>
                    <div className="pickup-card">
                        <h2>{t('pickup.pinTitle')}</h2>
                        <Keypad pin={pin} setPin={setPin} onComplete={submit} disabled={busy} />
                    </div>
                </div>
                {busy && <p className="collect-hint" role="status">{t('collect.checking')}</p>}
            </section>
        );
    }

    return (
        <div className="pickup-station">
            <header className="pickup-header">
                <div className="brand">
                    <LeafMark />
                    <span>{BRAND_NAME}</span>
                    <span className="pickup-tag">{t('pickup.pageTitle')}</span>
                </div>
                <LanguageSwitch />
            </header>
            <main className="pickup-main">{screen}</main>
        </div>
    );
}

export default PickupStation;

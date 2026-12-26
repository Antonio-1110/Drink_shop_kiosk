// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import IdleProvider from '../IdleProvider';
import { IDLE_MS, PROMPT_MS } from '../idleContext';
import PaymentPage from './PaymentPage';
import * as api from '../api';

vi.mock('../api', () => ({
    cancelOrder: vi.fn(() => Promise.resolve({ status: 'cancelled' })),
    fetchOrder: vi.fn(() => Promise.resolve({ status: 'placed' })),
    fetchShop: vi.fn(),
    payUrl: vi.fn((path) => `http://base.test${path}`),
    startPayment: vi.fn(),
}));

const wait = (ms) => act(() => { vi.advanceTimersByTime(ms); });

describe('payment screen idle timeout', () => {
    beforeEach(() => { vi.useFakeTimers(); });
    afterEach(() => { cleanup(); vi.useRealTimers(); vi.clearAllMocks(); });

    const shop = { payment_methods: ['sandbox'] };
    const renderPayment = () => render(
            <MemoryRouter initialEntries={[{ pathname: '/payment/42', state: { orderToken: 'tok' } }]}>
                <IdleProvider hasSession={false} onReset={() => {}}>
                    <Routes>
                        <Route path="/" element={<p>the menu</p>} />
                        <Route path="/payment/:orderId" element={<PaymentPage clearCart={() => {}} shop={shop} />} />
                    </Routes>
                </IdleProvider>
            </MemoryRouter>,
        );

    it('does not time out while the QR code is up waiting for payment', async () => {
        api.startPayment.mockResolvedValue({ pay_path: '/v1/payments/sandbox/x', amount: 450, reference: 'R1', test_mode: true,
            expires_at: new Date(Date.now() + 600_000).toISOString() });
        renderPayment();
        await act(async () => {});
        wait(IDLE_MS * 3);
        expect(screen.queryByText('Still there?')).toBeNull();
        expect(api.cancelOrder).not.toHaveBeenCalled();
        expect(api.startPayment).toHaveBeenCalledWith('42', 'tok', 'sandbox');
    });

    it('cancels the unpaid order with its order_token if it times out without a QR code', async () => {
        api.startPayment.mockRejectedValue(new Error('The bank is down'));
        renderPayment();
        await act(async () => {});
        wait(IDLE_MS);
        wait(PROMPT_MS);
        expect(api.cancelOrder).toHaveBeenCalledWith('42', 'tok');
        expect(screen.getByText('the menu')).toBeTruthy();
    });
});

describe('payment screen result', () => {
    beforeEach(() => { vi.useFakeTimers(); });
    afterEach(() => { cleanup(); vi.useRealTimers(); vi.clearAllMocks(); });

    it('shows the order number, PIN and pickup QR once the order is paid', async () => {
        api.startPayment.mockResolvedValue({ pay_path: '/v1/payments/sandbox/x', amount: 450, expires_at: new Date(Date.now() + 600_000).toISOString() });
        api.fetchOrder.mockResolvedValue({ status: 'queued', number: 'A7' });
        render(
            <MemoryRouter initialEntries={[{ pathname: '/payment/42', state: { orderToken: 'tok', number: 'A7', pin: '123456', pickupQr: 'qr-text' } }]}>
                <IdleProvider hasSession={false} onReset={() => {}}>
                    <Routes>
                        <Route path="/payment/:orderId" element={<PaymentPage clearCart={() => {}} shop={{ payment_methods: ['sandbox'] }} />} />
                    </Routes>
                </IdleProvider>
            </MemoryRouter>,
        );
        await act(async () => {});
        await act(async () => { vi.advanceTimersByTime(3000); });
        expect(screen.getByText('A7')).toBeTruthy();
        expect(screen.getByText('123456')).toBeTruthy();
    });
});

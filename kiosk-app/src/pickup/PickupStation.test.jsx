// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import PickupApp from './PickupApp';
import { describeFailure, lockerPhase } from './pickupLogic';
import * as api from '../api';

vi.mock('../api', () => ({ collectOrder: vi.fn(), fetchUnlock: vi.fn() }));
// no camera in tests: the station says so and the PIN pad still works
vi.mock('./qrCamera', () => ({ startQrCamera: vi.fn(() => Promise.reject(new Error('no camera'))) }));

const order = (unlocks, extra = {}) => ({ id: 42, status: 'READY', items: [{}], unlocks, reopened: false, ...extra });
const typePin = (pin) => [...pin].forEach((d) => fireEvent.click(screen.getByRole('button', { name: d })));
const settle = () => act(async () => {});
const wait = (ms) => act(async () => { vi.advanceTimersByTime(ms); });

describe('pickup station', () => {
    beforeEach(() => { vi.useFakeTimers(); });
    afterEach(() => { cleanup(); vi.useRealTimers(); vi.clearAllMocks(); });

    it('sends the PIN, shows the locker opening, then open once the machine says so', async () => {
        api.collectOrder.mockResolvedValue(order([{ id: 'u1', locker: 3, status: 'PENDING', order: 42, reason: '' }]));
        api.fetchUnlock.mockResolvedValueOnce({ id: 'u1', locker: 3, status: 'PENDING' })
            .mockResolvedValueOnce({ id: 'u1', locker: 3, status: 'OPENED' });
        render(<PickupApp />);
        await settle();
        expect(screen.getByText(/Camera not available/)).toBeTruthy();
        typePin('123456');
        await settle();
        expect(api.collectOrder).toHaveBeenCalledWith('123456');
        expect(screen.getByRole('heading', { name: 'Opening locker 3…' })).toBeTruthy();
        await wait(1000);
        expect(screen.getByRole('heading', { name: 'Opening locker 3…' })).toBeTruthy();
        await wait(1000);
        expect(screen.getByRole('heading', { name: 'Locker 3 is open' })).toBeTruthy();
        expect(api.fetchUnlock).toHaveBeenCalledWith('u1');
        // ready for the next customer after a while
        await wait(12000);
        expect(screen.getByRole('heading', { name: 'Pick up your drink' })).toBeTruthy();
    });

    it("tells the customer to try again when the door doesn't open", async () => {
        api.collectOrder.mockResolvedValue(order([{ id: 'u1', locker: 2, status: 'PENDING' }]));
        api.fetchUnlock.mockResolvedValue({ id: 'u1', locker: 2, status: 'FAILED', reason: 'jammed' });
        render(<PickupApp />);
        typePin('654321');
        await settle();
        await wait(1000);
        expect(screen.getByRole('heading', { name: "The locker didn't open" })).toBeTruthy();
    });

    it('takes a code from a barcode scanner typing into the hidden field', async () => {
        api.collectOrder.mockResolvedValue(order([], { status: 'COLLECTED' }));
        render(<PickupApp />);
        const input = screen.getByLabelText('Scanned pickup code');
        fireEvent.change(input, { target: { value: 'tok-abc' } });
        fireEvent.submit(input.form);
        await settle();
        expect(api.collectOrder).toHaveBeenCalledWith('tok-abc');
        expect(screen.getByRole('heading', { name: 'Order collected' })).toBeTruthy();
    });

    it('explains a refused code', async () => {
        api.collectOrder.mockRejectedValue(Object.assign(new Error('x'), { status: 409, data: { reason: 'preparing' } }));
        render(<PickupApp />);
        typePin('111111');
        await settle();
        expect(screen.getByRole('heading', { name: 'Still being made' })).toBeTruthy();
    });
});

describe('pickup replies', () => {
    it('sums up several lockers', () => {
        expect(lockerPhase([{ status: 'PENDING' }, { status: 'FAILED' }])).toBe('opening');
        expect(lockerPhase([{ status: 'OPENED' }, { status: 'FAILED' }])).toBe('open');
        expect(lockerPhase([{ status: 'FAILED' }])).toBe('failed');
    });

    it('maps refusals to screen text', () => {
        expect(describeFailure({ status: 429, data: {} }).title).toBe('collect.tooManyTitle');
        expect(describeFailure({ status: 404, data: { reason: 'not_found' } }).title).toBe('collect.notFoundTitle');
        expect(describeFailure({ offline: true, data: {} }).title).toBe('offline.title');
    });
});

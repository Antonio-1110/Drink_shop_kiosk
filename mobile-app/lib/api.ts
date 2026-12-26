// Calls the shared base's public API (/v1). Orders are proved by their X-Order-Token.
import { API_BASE, BUSINESS } from './config';
import type { Menu, Money, OrderStatus, PaymentStart, ServerOrder, ShopInfo } from './menu';

export class ApiError extends Error {
  code: string;
  status?: number;
  offline: boolean;
  constructor(message: string, code: string, status?: number, offline = false) {
    super(message);
    this.code = code;
    this.status = status;
    this.offline = offline;
  }
}

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers: Record<string, string> = { ...(options.headers as Record<string, string>) };
  if (options.body) headers['Content-Type'] = 'application/json';
  if (token) headers['X-Order-Token'] = token;
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/v1${path}`, { ...options, headers });
  } catch {
    throw new ApiError("Can't reach the shop server", 'offline', undefined, true);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(data.message ?? 'Request failed', data.error ?? 'failed', res.status);
  return data as T;
}

export const fetchShops = () => request<ShopInfo[]>(`/shops?business=${encodeURIComponent(BUSINESS)}`);
export const fetchMenu = (shopId: string) => request<Menu>(`/shops/${shopId}/menu`);

export type PlaceLine = { item: string; qty: number; options: Record<string, string[]> };

export type Placed = ServerOrder & { token: string; pickup_pin: string; pickup_qr: string };

// The same idempotency key returns the same order, so a retry after a dropped connection never orders twice.
export const placeOrder = (shopId: string, lines: PlaceLine[], pickupAt: string | null, key: string) =>
  request<Placed>(`/shops/${shopId}/orders`, {
    method: 'POST',
    body: JSON.stringify({ lines, channel: 'web', idempotency_key: key, ...(pickupAt ? { pickup_at: pickupAt } : {}) }),
  });

export const fetchOrder = (id: string, token: string) => request<ServerOrder>(`/orders/${id}`, {}, token);

export const cancelOrder = (id: string, token: string) =>
  request<ServerOrder>(`/orders/${id}/cancel`, { method: 'POST', body: '{}' }, token);

export const startPayment = (id: string, token: string, method: string, returnUrl: string) =>
  request<PaymentStart>(`/orders/${id}/payments`, {
    method: 'POST',
    body: JSON.stringify({ method, ...(returnUrl ? { return_url: returnUrl } : {}) }),
  }, token);

// pay_path comes back as /v1/..., relative to wherever the base is served
export const baseUrl = (path: string) => `${API_BASE}${path}`;

export type { Money, OrderStatus };

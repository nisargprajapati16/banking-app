import { apiFetch } from './client';
import type { TransferRequest, TransferResponse } from '../types/api';

export function createTransfer(
  payload: TransferRequest,
  idempotencyKey: string,
): Promise<TransferResponse> {
  return apiFetch<TransferResponse>('/transfers', {
    method: 'POST',
    body: payload,
    headers: {
      'Idempotency-Key': idempotencyKey,
    },
  });
}

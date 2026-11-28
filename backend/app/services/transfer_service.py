from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from app.core.exceptions import (
    AccountFrozenError,
    AccountNotFoundError,
    AccountOwnershipRequiredError,
    AppError,
    IdempotencyKeyConflictError,
    InsufficientFundsError,
    SameAccountTransferError,
)
from app.core.money import format_cents_to_usd
from app.core.security import utc_now_iso
from app.db.connection import DatabaseManager
from app.repositories import account_repo, idempotency_repo, ledger_repo, transfer_repo
from app.schemas.transfer import (
    CreateTransferRequest,
    CreateTransferResponse,
    TransferDetailResponse,
)
from app.services import audit_service


def _compute_request_hash(req: CreateTransferRequest) -> str:
    canonical_payload = {
        "source_account_id": req.source_account_id,
        "destination_account_id": req.destination_account_id,
        "destination_account_number": (
            req.destination_account_number.upper()
            if req.destination_account_number is not None
            else None
        ),
        "amount_cents": req.amount,
        "description": req.description,
    }
    serialized = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def execute_transfer(
    db: DatabaseManager,
    *,
    user_id: str,
    idempotency_key: str,
    req: CreateTransferRequest,
) -> tuple[CreateTransferResponse, int]:
    request_hash = _compute_request_hash(req)
    amount_cents = req.amount
    amount_str = format_cents_to_usd(amount_cents)
    pending_audit: dict[str, Any] | None = None

    try:
        with db.write_transaction() as conn:
            # 1. Check idempotency key inside BEGIN IMMEDIATE for race safety
            existing_idem = idempotency_repo.get_by_user_and_key(
                conn,
                user_id=user_id,
                idempotency_key=idempotency_key,
            )
            if existing_idem is not None:
                if existing_idem["request_hash"] != request_hash:
                    pending_audit = {
                        "actor_user_id": user_id,
                        "actor_role": "customer",
                        "action": "transfer_failed",
                        "outcome": "failure",
                        "target_type": "account",
                        "target_id": req.source_account_id,
                        "metadata": {
                            "idempotency_key": idempotency_key,
                            "reason": "idempotency_key_conflict",
                        },
                    }
                    raise IdempotencyKeyConflictError()

                # Exact replay: return stored response without mutating balances/ledger
                stored_payload = json.loads(existing_idem["response_body"])
                stored_payload["idempotent_replay"] = True
                return (
                    CreateTransferResponse.model_validate(stored_payload),
                    int(existing_idem["response_status"]),
                )

            # 2. Validate source account existence & ownership
            src_row = account_repo.get_by_id(conn, req.source_account_id)
            if src_row is None:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "transfer_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": req.source_account_id,
                    "metadata": {
                        "amount": amount_str,
                        "idempotency_key": idempotency_key,
                        "reason": "source_account_not_found",
                    },
                }
                raise AccountNotFoundError("Source account not found.")

            if src_row["user_id"] != user_id:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "access_denied",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": req.source_account_id,
                    "metadata": {
                        "operation": "transfer",
                        "amount": amount_str,
                        "idempotency_key": idempotency_key,
                        "reason": "account_ownership_required",
                    },
                }
                raise AccountOwnershipRequiredError(
                    "You do not own the source account."
                )

            # 3. Resolve destination account
            if req.destination_account_id is not None:
                dst_row = account_repo.get_by_id(conn, req.destination_account_id)
            else:
                assert req.destination_account_number is not None
                dst_row = account_repo.get_by_account_number(
                    conn, req.destination_account_number
                )

            if dst_row is None:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "transfer_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": src_row["id"],
                    "metadata": {
                        "amount": amount_str,
                        "idempotency_key": idempotency_key,
                        "reason": "destination_account_not_found",
                    },
                }
                raise AccountNotFoundError("Destination account not found.")

            # 4. Same-account guard
            if src_row["id"] == dst_row["id"]:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "transfer_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": src_row["id"],
                    "metadata": {
                        "amount": amount_str,
                        "idempotency_key": idempotency_key,
                        "reason": "same_account_transfer",
                    },
                }
                raise SameAccountTransferError()

            # 5. Deterministic ascending-ID account lock/load & status checks
            ordered_rows = account_repo.get_many_ordered(
                conn, [src_row["id"], dst_row["id"]]
            )
            by_id = {row["id"]: row for row in ordered_rows}
            src = by_id[src_row["id"]]
            dst = by_id[dst_row["id"]]

            if src["status"] != "active" or dst["status"] != "active":
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "transfer_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": src["id"],
                    "metadata": {
                        "source_account_id": src["id"],
                        "source_status": src["status"],
                        "destination_account_id": dst["id"],
                        "destination_status": dst["status"],
                        "amount": amount_str,
                        "idempotency_key": idempotency_key,
                        "reason": "account_frozen",
                    },
                }
                if src["status"] != "active":
                    raise AccountFrozenError(
                        "Source account is frozen; transfers are not permitted."
                    )
                raise AccountFrozenError(
                    "Destination account is frozen; transfers are not permitted."
                )

            # 6. Balance guard
            src_balance_cents = int(src["balance_cents"])
            dst_balance_cents = int(dst["balance_cents"])
            if src_balance_cents < amount_cents:
                available_str = format_cents_to_usd(src_balance_cents)
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "transfer_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": src["id"],
                    "metadata": {
                        "source_account_id": src["id"],
                        "destination_account_id": dst["id"],
                        "amount": amount_str,
                        "available_balance": available_str,
                        "idempotency_key": idempotency_key,
                        "reason": "insufficient_funds",
                    },
                }
                raise InsufficientFundsError(
                    message="Insufficient funds in source account.",
                    details=[
                        {
                            "field": "amount",
                            "reason": (
                                f"Requested transfer of {amount_str} exceeds "
                                f"available balance of {available_str}."
                            ),
                        }
                    ],
                )

            # 7. Atomic debit, credit, transfer record, paired ledger rows, audit, idempotency
            now = utc_now_iso()
            debited = account_repo.debit_active_account(
                conn,
                account_id=src["id"],
                amount_cents=amount_cents,
                updated_at=now,
            )
            if not debited:
                raise InsufficientFundsError("Insufficient funds in source account.")

            credited = account_repo.credit_active_account(
                conn,
                account_id=dst["id"],
                amount_cents=amount_cents,
                updated_at=now,
            )
            if not credited:
                raise AccountFrozenError(
                    "Destination account is frozen; transfers are not permitted."
                )

            new_src_balance_cents = src_balance_cents - amount_cents
            new_dst_balance_cents = dst_balance_cents + amount_cents

            transfer_id = str(uuid.uuid4())
            transfer_repo.create_transfer(
                conn,
                transfer_id=transfer_id,
                source_account_id=src["id"],
                destination_account_id=dst["id"],
                initiated_by_user_id=user_id,
                amount_cents=amount_cents,
                description=req.description,
                created_at=now,
            )

            ledger_repo.create_entry(
                conn,
                tx_id=str(uuid.uuid4()),
                account_id=src["id"],
                transaction_type="transfer_out",
                amount_cents=amount_cents,
                balance_after_cents=new_src_balance_cents,
                transfer_id=transfer_id,
                counterparty_account_id=dst["id"],
                description=req.description,
                created_at=now,
            )
            ledger_repo.create_entry(
                conn,
                tx_id=str(uuid.uuid4()),
                account_id=dst["id"],
                transaction_type="transfer_in",
                amount_cents=amount_cents,
                balance_after_cents=new_dst_balance_cents,
                transfer_id=transfer_id,
                counterparty_account_id=src["id"],
                description=req.description,
                created_at=now,
            )

            audit_service.record_in_tx(
                conn,
                actor_user_id=user_id,
                actor_role="customer",
                action="transfer_succeeded",
                outcome="success",
                target_type="transfer",
                target_id=transfer_id,
                metadata={
                    "source_account_id": src["id"],
                    "source_account_number": src["account_number"],
                    "destination_account_id": dst["id"],
                    "destination_account_number": dst["account_number"],
                    "amount": amount_str,
                    "source_balance_after": format_cents_to_usd(new_src_balance_cents),
                    "idempotency_key": idempotency_key,
                },
                created_at=now,
            )

            response = CreateTransferResponse(
                transfer=TransferDetailResponse(
                    id=transfer_id,
                    source_account_id=src["id"],
                    source_account_number=src["account_number"],
                    destination_account_id=dst["id"],
                    destination_account_number=dst["account_number"],
                    amount=amount_str,
                    currency="USD",
                    description=req.description,
                    source_balance_after=format_cents_to_usd(new_src_balance_cents),
                    created_at=now,
                ),
                idempotency_key=idempotency_key,
                idempotent_replay=False,
            )

            idempotency_repo.create_record(
                conn,
                record_id=str(uuid.uuid4()),
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                transfer_id=transfer_id,
                response_status=201,
                response_body=response.model_dump_json(),
                created_at=now,
            )
            return response, 201

    except AppError:
        if pending_audit is not None:
            audit_service.record_standalone(db, **pending_audit)
        raise

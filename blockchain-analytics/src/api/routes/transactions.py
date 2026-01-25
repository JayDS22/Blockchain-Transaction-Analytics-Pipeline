"""Transaction API Routes."""

from datetime import datetime, timezone
from typing import List, Optional
from enum import Enum

from fastapi import APIRouter, Query, Path
from pydantic import BaseModel, Field

router = APIRouter()


class Chain(str, Enum):
    ETHEREUM = "ethereum"
    BITCOIN = "bitcoin"


class TransactionResponse(BaseModel):
    hash: str
    chain: Chain
    block_number: int
    timestamp: datetime
    from_address: str
    to_address: Optional[str] = None
    value: float
    value_usd: float
    fee: float
    fee_usd: float
    status: str = "confirmed"


class TransactionListResponse(BaseModel):
    transactions: List[TransactionResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


@router.get("/{tx_hash}", response_model=TransactionResponse)
async def get_transaction(
    tx_hash: str = Path(..., description="Transaction hash"),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Get transaction details by hash."""
    return TransactionResponse(
        hash=tx_hash, chain=chain, block_number=18500000, timestamp=datetime.now(timezone.utc),
        from_address="0x" + "a" * 40, to_address="0x" + "b" * 40, value=1.5, value_usd=3750.0, fee=0.002, fee_usd=5.0
    )


@router.get("/", response_model=TransactionListResponse)
async def list_transactions(
    chain: Chain = Query(Chain.ETHEREUM),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    """List transactions with pagination."""
    transactions = [
        TransactionResponse(
            hash=f"0x{'a' * 64}", chain=chain, block_number=18500000 + i,
            timestamp=datetime.now(timezone.utc), from_address="0x" + "a" * 40,
            to_address="0x" + "b" * 40, value=1.5 + i * 0.1, value_usd=3750.0 + i * 250, fee=0.002, fee_usd=5.0
        ) for i in range(min(page_size, 10))
    ]
    return TransactionListResponse(transactions=transactions, total=100, page=page, page_size=page_size, has_more=page * page_size < 100)


@router.get("/address/{address}", response_model=TransactionListResponse)
async def get_transactions_by_address(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    """Get transactions for an address."""
    transactions = [
        TransactionResponse(
            hash=f"0x{'b' * 64}", chain=chain, block_number=18500000,
            timestamp=datetime.now(timezone.utc), from_address=address,
            to_address="0x" + "c" * 40, value=2.0, value_usd=5000.0, fee=0.003, fee_usd=7.5
        )
    ]
    return TransactionListResponse(transactions=transactions, total=1, page=page, page_size=page_size, has_more=False)


@router.get("/stats/summary")
async def get_transaction_stats(
    chain: Chain = Query(Chain.ETHEREUM),
    hours: int = Query(24, ge=1, le=720),
):
    """Get transaction statistics."""
    return {
        "total_count": 150000, "total_volume_usd": 450_000_000.0, "avg_value_usd": 3000.0,
        "max_value_usd": 15_000_000.0, "min_value_usd": 0.01, "avg_fee_usd": 5.50, "time_range_hours": hours
    }


@router.get("/whale-movements", response_model=TransactionListResponse)
async def get_whale_movements(
    chain: Chain = Query(Chain.ETHEREUM),
    min_value_usd: float = Query(1_000_000, ge=100_000),
    hours: int = Query(24, ge=1, le=168),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    """Get whale movements (large transactions)."""
    transactions = [
        TransactionResponse(
            hash=f"0x{'whale' + 'a' * 59}", chain=chain, block_number=18500000,
            timestamp=datetime.now(timezone.utc), from_address="0x" + "2" * 40,
            to_address="0x" + "3" * 40, value=500.0, value_usd=1_250_000.0, fee=0.05, fee_usd=125.0
        )
    ]
    return TransactionListResponse(transactions=transactions, total=1, page=page, page_size=page_size, has_more=False)

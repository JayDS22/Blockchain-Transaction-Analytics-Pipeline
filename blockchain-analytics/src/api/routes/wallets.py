"""Wallet API Routes."""

from datetime import datetime, timezone
from typing import List, Optional
from enum import Enum

from fastapi import APIRouter, Query, Path
from pydantic import BaseModel, Field

router = APIRouter()


class Chain(str, Enum):
    ETHEREUM = "ethereum"
    BITCOIN = "bitcoin"


class WalletType(str, Enum):
    UNKNOWN = "unknown"
    EXCHANGE = "exchange"
    WHALE = "whale"
    RETAIL = "retail"
    BOT = "bot"


class WalletProfile(BaseModel):
    address: str
    chain: Chain
    wallet_type: WalletType = WalletType.UNKNOWN
    balance_native: float = 0.0
    balance_usd: float = 0.0
    total_transactions: int = 0
    total_volume_usd: float = 0.0
    risk_score: float = Field(default=0.0, ge=0.0, le=100.0)
    labels: List[str] = Field(default_factory=list)


@router.get("/{address}", response_model=WalletProfile)
async def get_wallet_profile(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Get wallet profile."""
    return WalletProfile(
        address=address, chain=chain, wallet_type=WalletType.WHALE,
        balance_native=1500.5, balance_usd=3_751_250.0, total_transactions=1542,
        total_volume_usd=45_000_000.0, risk_score=15.5, labels=["whale", "active-trader"]
    )


@router.get("/{address}/balance")
async def get_wallet_balance(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Get wallet balance."""
    return {
        "address": address, "chain": chain, "native_balance": 1500.5,
        "native_symbol": "ETH" if chain == Chain.ETHEREUM else "BTC",
        "usd_value": 3_751_250.0, "last_updated": datetime.now(timezone.utc).isoformat()
    }


@router.get("/{address}/activity")
async def get_wallet_activity(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
    hours: int = Query(24, ge=1, le=720),
):
    """Get wallet activity metrics."""
    return {
        "address": address, "period_hours": hours, "transaction_count": 45,
        "volume_usd": 150_000.0, "unique_counterparties": 18, "activity_score": 75.5
    }


@router.get("/{address}/risk")
async def get_wallet_risk(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Get wallet risk assessment."""
    return {
        "address": address, "chain": chain, "risk_score": 15.5, "risk_level": "low",
        "risk_factors": [{"factor": "counterparty_risk", "score": 8.0}]
    }


@router.get("/top/by-volume")
async def get_top_wallets_by_volume(
    chain: Chain = Query(Chain.ETHEREUM),
    hours: int = Query(24, ge=1, le=168),
    limit: int = Query(50, ge=1, le=100),
):
    """Get top wallets by volume."""
    wallets = [
        {"rank": i + 1, "address": f"0x{str(i) * 40}"[:42], "chain": chain,
         "volume_usd": 100_000_000.0 - i * 5_000_000, "transaction_count": 10000 - i * 500}
        for i in range(min(limit, 10))
    ]
    return {"wallets": wallets, "period_hours": hours, "chain": chain}

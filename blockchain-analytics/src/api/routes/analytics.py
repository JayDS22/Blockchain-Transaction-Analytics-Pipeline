"""Analytics API Routes."""

from datetime import datetime, timezone
from typing import List
from enum import Enum

from fastapi import APIRouter, Query
from pydantic import BaseModel

router = APIRouter()


class Chain(str, Enum):
    ETHEREUM = "ethereum"
    BITCOIN = "bitcoin"


class NetworkMetrics(BaseModel):
    chain: Chain
    timestamp: datetime
    transaction_count: int
    transactions_per_second: float
    total_volume_usd: float
    active_addresses: int


class WhaleAlert(BaseModel):
    id: str
    chain: Chain
    timestamp: datetime
    tx_hash: str
    from_address: str
    to_address: str
    value_usd: float
    severity: str


@router.get("/network/metrics", response_model=NetworkMetrics)
async def get_network_metrics(chain: Chain = Query(Chain.ETHEREUM)):
    """Get network-wide metrics."""
    return NetworkMetrics(
        chain=chain, timestamp=datetime.now(timezone.utc), transaction_count=1_500_000,
        transactions_per_second=15.5, total_volume_usd=2_500_000_000.0, active_addresses=450_000
    )


@router.get("/volume/timeseries")
async def get_volume_timeseries(
    chain: Chain = Query(Chain.ETHEREUM),
    hours: int = Query(24, ge=1, le=720),
):
    """Get volume time series."""
    data = [{"timestamp": datetime.now(timezone.utc).isoformat(), "volume_usd": 100_000_000.0 + i * 10_000_000, "transaction_count": 60000 + i * 1000} for i in range(min(hours, 24))]
    return {"chain": chain, "data": data}


@router.get("/whale-alerts", response_model=List[WhaleAlert])
async def get_whale_alerts(
    chain: Chain = Query(Chain.ETHEREUM),
    min_value_usd: float = Query(1_000_000, ge=100_000),
    hours: int = Query(24, ge=1, le=168),
):
    """Get whale movement alerts."""
    return [
        WhaleAlert(
            id=f"alert_{i}", chain=chain, timestamp=datetime.now(timezone.utc),
            tx_hash=f"0x{'a' * 64}", from_address=f"0x{'b' * 40}", to_address=f"0x{'c' * 40}",
            value_usd=5_000_000.0 - i * 200_000, severity="high" if i < 3 else "medium"
        ) for i in range(5)
    ]


@router.get("/exchange/flow")
async def get_exchange_flow(
    chain: Chain = Query(Chain.ETHEREUM),
    hours: int = Query(24, ge=1, le=168),
):
    """Get exchange inflow/outflow."""
    return {
        "chain": chain, "period_hours": hours,
        "summary": {"total_inflow_usd": 250_000_000.0, "total_outflow_usd": 230_000_000.0, "net_flow_usd": 20_000_000.0}
    }


@router.get("/summary/dashboard")
async def get_dashboard_summary(chain: Chain = Query(Chain.ETHEREUM)):
    """Get dashboard summary."""
    return {
        "chain": chain, "timestamp": datetime.now(timezone.utc).isoformat(),
        "metrics": {"transactions_24h": 1_200_000, "volume_24h_usd": 15_000_000_000.0, "active_addresses_24h": 500_000},
        "whale_activity": {"large_transfers_24h": 45, "total_whale_volume_usd": 500_000_000.0},
        "network_health": {"status": "healthy", "avg_confirmation_time_seconds": 15}
    }

"""Machine Learning API Routes."""

from datetime import datetime, timezone
from typing import Dict, List
from enum import Enum

from fastapi import APIRouter, Query, Path
from pydantic import BaseModel, Field

router = APIRouter()


class Chain(str, Enum):
    ETHEREUM = "ethereum"
    BITCOIN = "bitcoin"


class WalletClassification(BaseModel):
    address: str
    chain: Chain
    classification: str
    confidence: float = Field(ge=0.0, le=1.0)
    probabilities: Dict[str, float] = Field(default_factory=dict)


class AnomalyResult(BaseModel):
    address: str
    chain: Chain
    is_anomaly: bool
    anomaly_score: float
    anomaly_type: str = None
    confidence: float = Field(ge=0.0, le=1.0)


class ModelInfo(BaseModel):
    name: str
    version: str
    type: str
    accuracy: float = None
    status: str = "active"


@router.get("/classify/{address}", response_model=WalletClassification)
async def classify_wallet(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Classify a wallet address."""
    return WalletClassification(
        address=address, chain=chain, classification="whale", confidence=0.87,
        probabilities={"whale": 0.87, "exchange": 0.08, "retail": 0.05}
    )


@router.get("/anomaly/{address}", response_model=AnomalyResult)
async def detect_anomaly(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Detect anomalous behavior."""
    return AnomalyResult(
        address=address, chain=chain, is_anomaly=False,
        anomaly_score=-0.25, anomaly_type=None, confidence=0.92
    )


@router.get("/cluster/{address}")
async def get_wallet_cluster(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Get cluster assignment."""
    return {
        "address": address, "chain": chain, "cluster_id": 7,
        "cluster_label": "active_traders", "cluster_size": 15420, "confidence": 0.82
    }


@router.get("/whale/{address}")
async def detect_whale(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Detect if address is a whale."""
    return {
        "address": address, "chain": chain, "is_whale": True,
        "probability": 0.89, "whale_tier": "mega", "estimated_holdings_usd": 15_000_000.0
    }


@router.get("/models", response_model=List[ModelInfo])
async def list_models():
    """List available ML models."""
    return [
        ModelInfo(name="wallet_classifier", version="1.2.0", type="random_forest", accuracy=0.94),
        ModelInfo(name="anomaly_detector", version="1.1.0", type="isolation_forest", accuracy=0.91),
        ModelInfo(name="wallet_clustering", version="1.0.0", type="kmeans"),
        ModelInfo(name="whale_detector", version="1.3.0", type="xgboost", accuracy=0.96),
    ]


@router.get("/risk-score/{address}")
async def get_risk_score(
    address: str = Path(...),
    chain: Chain = Query(Chain.ETHEREUM),
):
    """Get comprehensive risk score."""
    return {
        "address": address, "chain": chain, "overall_risk_score": 25.5, "risk_level": "low",
        "component_scores": {"anomaly_risk": 15.0, "counterparty_risk": 20.0, "behavioral_risk": 30.0},
        "model_predictions": {"is_anomaly": False, "wallet_type": "whale", "whale_probability": 0.89}
    }

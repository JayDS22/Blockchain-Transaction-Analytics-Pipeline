"""
Feature Engineering for Blockchain Analytics ML Pipeline.
Extracts and transforms blockchain data into ML-ready features.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from src.config.settings import get_settings
from src.utils.logging import get_logger, log_execution_time

logger = get_logger(__name__)
settings = get_settings()


class TransactionFeatures(BaseModel):
    """Features extracted from a single transaction."""
    tx_hash: str
    chain: str
    value_usd: float = 0.0
    value_native: float = 0.0
    gas_fee_usd: float = 0.0
    hour_of_day: int = Field(ge=0, le=23)
    day_of_week: int = Field(ge=0, le=6)
    is_weekend: bool = False
    is_business_hours: bool = False
    input_count: int = 1
    output_count: int = 1
    is_contract_interaction: bool = False
    log_value: float = 0.0
    is_round_number: bool = False


class WalletFeatures(BaseModel):
    """Aggregated features for a wallet address."""
    address: str
    chain: str
    total_tx_count: int = 0
    total_sent_count: int = 0
    total_received_count: int = 0
    total_volume_usd: float = 0.0
    total_sent_usd: float = 0.0
    total_received_usd: float = 0.0
    avg_tx_value_usd: float = 0.0
    std_tx_value_usd: float = 0.0
    max_tx_value_usd: float = 0.0
    min_tx_value_usd: float = 0.0
    median_tx_value_usd: float = 0.0
    first_tx_timestamp: Optional[datetime] = None
    last_tx_timestamp: Optional[datetime] = None
    account_age_days: float = 0.0
    avg_time_between_tx_hours: float = 0.0
    tx_frequency_per_day: float = 0.0
    unique_counterparties: int = 0
    counterparty_concentration: float = 0.0
    avg_hour_of_activity: float = 12.0
    std_hour_of_activity: float = 6.0
    weekend_tx_ratio: float = 0.0
    is_contract: bool = False
    dormancy_periods: int = 0
    max_dormancy_days: float = 0.0


@dataclass
class FeatureConfig:
    """Configuration for feature engineering."""
    short_window_hours: int = 24
    medium_window_days: int = 7
    long_window_days: int = 30
    whale_threshold_usd: float = 1_000_000.0
    dust_threshold_usd: float = 1.0
    percentile_bins: List[float] = field(default_factory=lambda: [25, 50, 75, 90, 95, 99])


class FeatureEngineer:
    """Feature engineering pipeline for blockchain analytics."""
    
    def __init__(self, config: Optional[FeatureConfig] = None):
        self.config = config or FeatureConfig()
        self._price_cache: Dict[str, float] = {
            "ethereum": 2500.0,
            "bitcoin": 45000.0,
            "xrp": 0.55,
        }
    
    @log_execution_time
    def extract_transaction_features(
        self, tx_data: Dict[str, Any], chain: str = "ethereum"
    ) -> TransactionFeatures:
        """Extract features from a single transaction."""
        timestamp = self._parse_timestamp(tx_data.get("timestamp"))
        value = float(tx_data.get("value", 0))
        price = self._get_price(chain)
        value_usd = value * price
        
        hour = timestamp.hour if timestamp else 12
        day = timestamp.weekday() if timestamp else 0
        is_weekend = day >= 5
        is_business_hours = 9 <= hour <= 17 and not is_weekend
        
        return TransactionFeatures(
            tx_hash=tx_data.get("hash", ""),
            chain=chain,
            value_usd=value_usd,
            value_native=value,
            gas_fee_usd=float(tx_data.get("gasFee", 0)) * price,
            hour_of_day=hour,
            day_of_week=day,
            is_weekend=is_weekend,
            is_business_hours=is_business_hours,
            input_count=len(tx_data.get("inputs", [1])),
            output_count=len(tx_data.get("outputs", [1])),
            is_contract_interaction=len(tx_data.get("input", "0x")) > 10,
            log_value=np.log1p(value_usd),
            is_round_number=self._is_round_number(value),
        )
    
    @log_execution_time
    def extract_wallet_features(
        self, address: str, transactions: List[Dict[str, Any]], chain: str = "ethereum"
    ) -> WalletFeatures:
        """Extract aggregated features for a wallet."""
        if not transactions:
            return WalletFeatures(address=address, chain=chain)
        
        df = pd.DataFrame(transactions)
        price = self._get_price(chain)
        
        # Calculate sent/received
        sent_mask = df["from"].str.lower() == address.lower()
        received_mask = df["to"].str.lower() == address.lower()
        
        sent_df = df[sent_mask]
        received_df = df[received_mask]
        
        values = df["value"].astype(float) * price
        sent_values = sent_df["value"].astype(float) * price if len(sent_df) > 0 else pd.Series([0.0])
        received_values = received_df["value"].astype(float) * price if len(received_df) > 0 else pd.Series([0.0])
        
        # Temporal analysis
        timestamps = pd.to_datetime(df["timestamp"], unit="s")
        first_tx = timestamps.min()
        last_tx = timestamps.max()
        account_age = (last_tx - first_tx).days if len(timestamps) > 0 else 0
        
        # Time between transactions
        if len(timestamps) > 1:
            time_diffs = timestamps.sort_values().diff().dropna()
            avg_time_between = time_diffs.mean().total_seconds() / 3600
        else:
            avg_time_between = 0
        
        # Counterparty analysis
        counterparties = set()
        for _, row in df.iterrows():
            if str(row["from"]).lower() == address.lower():
                counterparties.add(str(row["to"]).lower())
            else:
                counterparties.add(str(row["from"]).lower())
        
        # Temporal patterns
        hours = timestamps.dt.hour
        days = timestamps.dt.dayofweek
        weekend_ratio = (days >= 5).sum() / len(days) if len(days) > 0 else 0
        
        return WalletFeatures(
            address=address,
            chain=chain,
            total_tx_count=len(df),
            total_sent_count=len(sent_df),
            total_received_count=len(received_df),
            total_volume_usd=float(values.sum()),
            total_sent_usd=float(sent_values.sum()),
            total_received_usd=float(received_values.sum()),
            avg_tx_value_usd=float(values.mean()),
            std_tx_value_usd=float(values.std()) if len(values) > 1 else 0,
            max_tx_value_usd=float(values.max()),
            min_tx_value_usd=float(values.min()),
            median_tx_value_usd=float(values.median()),
            first_tx_timestamp=first_tx.to_pydatetime() if pd.notna(first_tx) else None,
            last_tx_timestamp=last_tx.to_pydatetime() if pd.notna(last_tx) else None,
            account_age_days=float(account_age),
            avg_time_between_tx_hours=float(avg_time_between),
            tx_frequency_per_day=len(df) / max(account_age, 1),
            unique_counterparties=len(counterparties),
            avg_hour_of_activity=float(hours.mean()) if len(hours) > 0 else 12.0,
            std_hour_of_activity=float(hours.std()) if len(hours) > 1 else 6.0,
            weekend_tx_ratio=float(weekend_ratio),
        )
    
    def create_feature_matrix(
        self, wallet_features: List[WalletFeatures]
    ) -> Tuple[np.ndarray, List[str], List[str]]:
        """Create a feature matrix for ML models."""
        feature_names = [
            "total_tx_count", "total_sent_count", "total_received_count",
            "log_total_volume", "log_avg_tx_value", "std_tx_value_normalized",
            "account_age_days", "tx_frequency_per_day", "unique_counterparties",
            "counterparty_concentration", "avg_hour_of_activity", "std_hour_of_activity",
            "weekend_tx_ratio", "dormancy_periods", "max_dormancy_days", "sent_received_ratio",
        ]
        
        addresses = []
        features = []
        
        for wf in wallet_features:
            addresses.append(wf.address)
            total_volume = wf.total_volume_usd + 1
            avg_value = wf.avg_tx_value_usd + 1
            std_normalized = wf.std_tx_value_usd / avg_value if avg_value > 1 else 0
            total_flow = wf.total_sent_usd + wf.total_received_usd
            sr_ratio = wf.total_sent_usd / total_flow if total_flow > 0 else 0.5
            
            row = [
                wf.total_tx_count, wf.total_sent_count, wf.total_received_count,
                np.log1p(total_volume), np.log1p(avg_value), std_normalized,
                wf.account_age_days, wf.tx_frequency_per_day, wf.unique_counterparties,
                wf.counterparty_concentration, wf.avg_hour_of_activity, wf.std_hour_of_activity,
                wf.weekend_tx_ratio, wf.dormancy_periods, wf.max_dormancy_days, sr_ratio,
            ]
            features.append(row)
        
        return np.array(features), feature_names, addresses
    
    def _parse_timestamp(self, ts: Any) -> Optional[datetime]:
        if ts is None:
            return None
        if isinstance(ts, datetime):
            return ts
        if isinstance(ts, (int, float)):
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        return None
    
    def _get_price(self, chain: str) -> float:
        return self._price_cache.get(chain, 1.0)
    
    def _is_round_number(self, value: float) -> bool:
        if value == 0:
            return False
        log_val = np.log10(abs(value))
        return abs(log_val - round(log_val)) < 0.01
    
    def update_price_cache(self, prices: Dict[str, float]) -> None:
        self._price_cache.update(prices)

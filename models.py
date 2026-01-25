"""
Machine Learning Models for Blockchain Analytics.
Implements clustering, whale detection, and anomaly detection.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
from pydantic import BaseModel, Field
from sklearn.cluster import KMeans, DBSCAN
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import cross_val_score

from src.config.settings import get_settings
from src.utils.logging import get_logger, log_execution_time
from src.utils.exceptions import ModelTrainingError, ModelInferenceError, ModelNotFoundError
from src.ml.features import WalletFeatures, FeatureEngineer

logger = get_logger(__name__)
settings = get_settings()


class WalletLabel(Enum):
    """Labels for wallet classification."""
    UNKNOWN = "unknown"
    EXCHANGE = "exchange"
    DEX = "dex"
    WHALE = "whale"
    RETAIL = "retail"
    MINER = "miner"
    CONTRACT = "contract"
    BOT = "bot"
    DORMANT = "dormant"


class AnomalyType(Enum):
    """Types of anomalies detected."""
    NORMAL = "normal"
    SUSPICIOUS_VOLUME = "suspicious_volume"
    UNUSUAL_TIMING = "unusual_timing"
    RAPID_MOVEMENT = "rapid_movement"


class ClusterProfile(BaseModel):
    """Profile of a wallet cluster."""
    cluster_id: int
    size: int
    label: WalletLabel = WalletLabel.UNKNOWN
    avg_tx_count: float = 0.0
    avg_volume_usd: float = 0.0


class PredictionResult(BaseModel):
    """Result of a model prediction."""
    address: str
    prediction: str
    confidence: float = Field(ge=0.0, le=1.0)
    features_used: Dict[str, float] = Field(default_factory=dict)
    anomaly_score: Optional[float] = None
    cluster_id: Optional[int] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ModelMetrics:
    """Metrics for model evaluation."""
    accuracy: float = 0.0
    precision: float = 0.0
    recall: float = 0.0
    f1_score: float = 0.0
    silhouette_score: Optional[float] = None
    inertia: Optional[float] = None
    anomaly_ratio: Optional[float] = None


class BaseMLModel(ABC):
    """Abstract base class for ML models."""
    
    def __init__(self, model_path: Optional[Path] = None):
        self.model_path = model_path
        self.model = None
        self.scaler = StandardScaler()
        self.is_fitted = False
        self.feature_names: List[str] = []
        self.metrics = ModelMetrics()
    
    @abstractmethod
    def fit(self, X: np.ndarray, y: Optional[np.ndarray] = None) -> "BaseMLModel":
        pass
    
    @abstractmethod
    def predict(self, X: np.ndarray) -> np.ndarray:
        pass
    
    def save(self, path: Optional[Path] = None) -> None:
        save_path = path or self.model_path
        if save_path is None:
            raise ValueError("No path specified")
        
        save_path = Path(save_path)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        
        state = {
            "model": self.model,
            "scaler": self.scaler,
            "is_fitted": self.is_fitted,
            "feature_names": self.feature_names,
            "metrics": self.metrics,
        }
        joblib.dump(state, save_path)
        logger.info(f"Model saved to {save_path}")
    
    def load(self, path: Optional[Path] = None) -> "BaseMLModel":
        load_path = path or self.model_path
        if load_path is None or not Path(load_path).exists():
            raise ModelNotFoundError(f"Model not found: {load_path}")
        
        state = joblib.load(load_path)
        self.model = state["model"]
        self.scaler = state["scaler"]
        self.is_fitted = state["is_fitted"]
        self.feature_names = state["feature_names"]
        self.metrics = state["metrics"]
        return self


class WalletClusteringModel(BaseMLModel):
    """Wallet clustering using K-Means."""
    
    def __init__(self, n_clusters: int = 10, model_path: Optional[Path] = None):
        super().__init__(model_path)
        self.n_clusters = n_clusters
        self.cluster_profiles: Dict[int, ClusterProfile] = {}
        self.model = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    
    @log_execution_time
    def fit(self, X: np.ndarray, y: Optional[np.ndarray] = None, addresses: Optional[List[str]] = None) -> "WalletClusteringModel":
        try:
            X_scaled = self.scaler.fit_transform(X)
            self.model.fit(X_scaled)
            self.is_fitted = True
            self.metrics.inertia = self.model.inertia_
            
            # Generate cluster profiles
            labels = self.model.labels_
            for label in set(labels):
                mask = labels == label
                cluster_data = X[mask]
                self.cluster_profiles[label] = ClusterProfile(
                    cluster_id=int(label),
                    size=int(mask.sum()),
                    avg_tx_count=float(cluster_data[:, 0].mean()) if len(cluster_data) > 0 else 0,
                    avg_volume_usd=float(np.exp(cluster_data[:, 3].mean()) - 1) if len(cluster_data) > 0 else 0,
                )
            
            logger.info(f"Clustering fitted", n_samples=len(X), n_clusters=self.n_clusters)
            return self
        except Exception as e:
            raise ModelTrainingError(f"Clustering failed: {e}")
    
    def predict(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise ModelInferenceError("Model not fitted")
        X_scaled = self.scaler.transform(X)
        return self.model.predict(X_scaled)
    
    def predict_with_profile(self, X: np.ndarray, addresses: List[str]) -> List[PredictionResult]:
        clusters = self.predict(X)
        results = []
        for i, (addr, cluster) in enumerate(zip(addresses, clusters)):
            profile = self.cluster_profiles.get(cluster)
            results.append(PredictionResult(
                address=addr,
                prediction=profile.label.value if profile else "unknown",
                confidence=0.8,
                cluster_id=int(cluster),
            ))
        return results


class WhaleDetectionModel(BaseMLModel):
    """Whale detection using Random Forest."""
    
    def __init__(self, threshold_usd: float = 1_000_000, model_path: Optional[Path] = None):
        super().__init__(model_path)
        self.threshold_usd = threshold_usd
        self.model = RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42)
    
    @log_execution_time
    def fit(self, X: np.ndarray, y: Optional[np.ndarray] = None) -> "WhaleDetectionModel":
        try:
            if y is None:
                volumes = np.exp(X[:, 3]) - 1
                y = (volumes > self.threshold_usd).astype(int)
            
            X_scaled = self.scaler.fit_transform(X)
            self.model.fit(X_scaled, y)
            self.is_fitted = True
            
            scores = cross_val_score(self.model, X_scaled, y, cv=5)
            self.metrics.accuracy = float(scores.mean())
            
            logger.info(f"Whale detection fitted", n_samples=len(X), accuracy=self.metrics.accuracy)
            return self
        except Exception as e:
            raise ModelTrainingError(f"Whale detection failed: {e}")
    
    def predict(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise ModelInferenceError("Model not fitted")
        X_scaled = self.scaler.transform(X)
        return self.model.predict(X_scaled)
    
    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise ModelInferenceError("Model not fitted")
        X_scaled = self.scaler.transform(X)
        return self.model.predict_proba(X_scaled)[:, 1]
    
    def detect_whales(self, X: np.ndarray, addresses: List[str], threshold: float = 0.7) -> List[PredictionResult]:
        probas = self.predict_proba(X)
        results = []
        for i, (addr, prob) in enumerate(zip(addresses, probas)):
            is_whale = prob > threshold
            results.append(PredictionResult(
                address=addr,
                prediction="whale" if is_whale else "non_whale",
                confidence=float(prob) if is_whale else float(1 - prob),
            ))
        return results


class AnomalyDetectionModel(BaseMLModel):
    """Anomaly detection using Isolation Forest."""
    
    def __init__(self, contamination: float = 0.05, model_path: Optional[Path] = None):
        super().__init__(model_path)
        self.contamination = contamination
        self.model = IsolationForest(contamination=contamination, random_state=42, n_estimators=100)
    
    @log_execution_time
    def fit(self, X: np.ndarray, y: Optional[np.ndarray] = None) -> "AnomalyDetectionModel":
        try:
            X_scaled = self.scaler.fit_transform(X)
            self.model.fit(X_scaled)
            self.is_fitted = True
            
            predictions = self.model.predict(X_scaled)
            self.metrics.anomaly_ratio = float((predictions == -1).mean())
            
            logger.info(f"Anomaly detection fitted", n_samples=len(X), anomaly_ratio=self.metrics.anomaly_ratio)
            return self
        except Exception as e:
            raise ModelTrainingError(f"Anomaly detection failed: {e}")
    
    def predict(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise ModelInferenceError("Model not fitted")
        X_scaled = self.scaler.transform(X)
        return self.model.predict(X_scaled)
    
    def score_samples(self, X: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise ModelInferenceError("Model not fitted")
        X_scaled = self.scaler.transform(X)
        return self.model.score_samples(X_scaled)
    
    def detect_anomalies(self, X: np.ndarray, addresses: List[str]) -> List[PredictionResult]:
        predictions = self.predict(X)
        scores = self.score_samples(X)
        results = []
        for i, (addr, pred, score) in enumerate(zip(addresses, predictions, scores)):
            is_anomaly = pred == -1
            anomaly_type = AnomalyType.SUSPICIOUS_VOLUME if is_anomaly else AnomalyType.NORMAL
            results.append(PredictionResult(
                address=addr,
                prediction=anomaly_type.value,
                confidence=abs(float(score)),
                anomaly_score=float(score),
            ))
        return results


class MLPipeline:
    """Unified ML pipeline for blockchain analytics."""
    
    def __init__(self, models_dir: Optional[Path] = None):
        self.models_dir = models_dir or Path("models")
        self.feature_engineer = FeatureEngineer()
        self.clustering_model = WalletClusteringModel(model_path=self.models_dir / "clustering.joblib")
        self.whale_model = WhaleDetectionModel(model_path=self.models_dir / "whale_detection.joblib")
        self.anomaly_model = AnomalyDetectionModel(model_path=self.models_dir / "anomaly_detection.joblib")
    
    @log_execution_time
    def train_all(self, wallet_features: List[WalletFeatures]) -> Dict[str, ModelMetrics]:
        X, feature_names, addresses = self.feature_engineer.create_feature_matrix(wallet_features)
        
        for model in [self.clustering_model, self.whale_model, self.anomaly_model]:
            model.feature_names = feature_names
        
        results = {}
        
        self.clustering_model.fit(X, addresses=addresses)
        results["clustering"] = self.clustering_model.metrics
        
        self.whale_model.fit(X)
        results["whale_detection"] = self.whale_model.metrics
        
        self.anomaly_model.fit(X)
        results["anomaly_detection"] = self.anomaly_model.metrics
        
        return results
    
    @log_execution_time
    def analyze_wallet(self, wallet_features: WalletFeatures) -> Dict[str, PredictionResult]:
        X, _, _ = self.feature_engineer.create_feature_matrix([wallet_features])
        address = wallet_features.address
        results = {}
        
        if self.clustering_model.is_fitted:
            results["cluster"] = self.clustering_model.predict_with_profile(X, [address])[0]
        if self.whale_model.is_fitted:
            results["whale"] = self.whale_model.detect_whales(X, [address])[0]
        if self.anomaly_model.is_fitted:
            results["anomaly"] = self.anomaly_model.detect_anomalies(X, [address])[0]
        
        return results
    
    def save_all(self) -> None:
        self.models_dir.mkdir(parents=True, exist_ok=True)
        for model in [self.clustering_model, self.whale_model, self.anomaly_model]:
            if model.is_fitted:
                model.save()
    
    def load_all(self) -> None:
        for model in [self.clustering_model, self.whale_model, self.anomaly_model]:
            try:
                model.load()
            except ModelNotFoundError:
                logger.warning(f"Model not found: {model.model_path}")

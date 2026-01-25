"""
Custom Exceptions for Blockchain Analytics Pipeline.
Provides structured error handling across all components.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional


class BlockchainAnalyticsError(Exception):
    """Base exception for all blockchain analytics errors."""
    
    error_code: str = "BLOCKCHAIN_ANALYTICS_ERROR"
    http_status_code: int = 500
    
    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__(message)
        self.message = message
        self.details = details or {}
        self.cause = cause
        self.timestamp = datetime.now(timezone.utc)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "error_code": self.error_code,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp.isoformat(),
        }


# =============================================================================
# Data Ingestion Errors
# =============================================================================

class BlockchainAPIError(BlockchainAnalyticsError):
    """Base error for blockchain API issues."""
    error_code = "BLOCKCHAIN_API_ERROR"
    http_status_code = 502


class EtherscanAPIError(BlockchainAPIError):
    """Etherscan API specific error."""
    error_code = "ETHERSCAN_API_ERROR"


class AlchemyAPIError(BlockchainAPIError):
    """Alchemy API specific error."""
    error_code = "ALCHEMY_API_ERROR"


class BlockchainInfoAPIError(BlockchainAPIError):
    """Blockchain.info API specific error."""
    error_code = "BLOCKCHAIN_INFO_API_ERROR"


class RateLimitExceededError(BlockchainAPIError):
    """Rate limit exceeded error."""
    error_code = "RATE_LIMIT_EXCEEDED"
    http_status_code = 429


class WebSocketConnectionError(BlockchainAPIError):
    """WebSocket connection error."""
    error_code = "WEBSOCKET_CONNECTION_ERROR"


# =============================================================================
# Kafka Errors
# =============================================================================

class KafkaError(BlockchainAnalyticsError):
    """Base error for Kafka issues."""
    error_code = "KAFKA_ERROR"


class KafkaProducerError(KafkaError):
    """Kafka producer error."""
    error_code = "KAFKA_PRODUCER_ERROR"


class KafkaConsumerError(KafkaError):
    """Kafka consumer error."""
    error_code = "KAFKA_CONSUMER_ERROR"


class KafkaSerializationError(KafkaError):
    """Kafka serialization error."""
    error_code = "KAFKA_SERIALIZATION_ERROR"


# =============================================================================
# Processing Errors
# =============================================================================

class ProcessingError(BlockchainAnalyticsError):
    """Base error for processing issues."""
    error_code = "PROCESSING_ERROR"


class FlinkJobError(ProcessingError):
    """Flink job error."""
    error_code = "FLINK_JOB_ERROR"


class TransformationError(ProcessingError):
    """Data transformation error."""
    error_code = "TRANSFORMATION_ERROR"


class WindowAggregationError(ProcessingError):
    """Window aggregation error."""
    error_code = "WINDOW_AGGREGATION_ERROR"


# =============================================================================
# Storage Errors
# =============================================================================

class StorageError(BlockchainAnalyticsError):
    """Base error for storage issues."""
    error_code = "STORAGE_ERROR"


class S3Error(StorageError):
    """S3 storage error."""
    error_code = "S3_ERROR"


class DeltaLakeError(StorageError):
    """Delta Lake error."""
    error_code = "DELTA_LAKE_ERROR"


class DatabaseError(StorageError):
    """Database error."""
    error_code = "DATABASE_ERROR"


class CacheError(StorageError):
    """Cache error."""
    error_code = "CACHE_ERROR"


# =============================================================================
# ML Errors
# =============================================================================

class MLError(BlockchainAnalyticsError):
    """Base error for ML issues."""
    error_code = "ML_ERROR"


class ModelTrainingError(MLError):
    """Model training error."""
    error_code = "MODEL_TRAINING_ERROR"


class ModelInferenceError(MLError):
    """Model inference error."""
    error_code = "MODEL_INFERENCE_ERROR"


class FeatureEngineeringError(MLError):
    """Feature engineering error."""
    error_code = "FEATURE_ENGINEERING_ERROR"


class ModelNotFoundError(MLError):
    """Model not found error."""
    error_code = "MODEL_NOT_FOUND"
    http_status_code = 404


# =============================================================================
# API Errors
# =============================================================================

class APIError(BlockchainAnalyticsError):
    """Base error for API issues."""
    error_code = "API_ERROR"


class ValidationError(APIError):
    """Request validation error."""
    error_code = "VALIDATION_ERROR"
    http_status_code = 400


class AuthenticationError(APIError):
    """Authentication error."""
    error_code = "AUTHENTICATION_ERROR"
    http_status_code = 401


class AuthorizationError(APIError):
    """Authorization error."""
    error_code = "AUTHORIZATION_ERROR"
    http_status_code = 403


class ResourceNotFoundError(APIError):
    """Resource not found error."""
    error_code = "RESOURCE_NOT_FOUND"
    http_status_code = 404


class TransactionNotFoundError(ResourceNotFoundError):
    """Transaction not found error."""
    error_code = "TRANSACTION_NOT_FOUND"


class WalletNotFoundError(ResourceNotFoundError):
    """Wallet not found error."""
    error_code = "WALLET_NOT_FOUND"


class ServiceUnavailableError(APIError):
    """Service unavailable error."""
    error_code = "SERVICE_UNAVAILABLE"
    http_status_code = 503


# =============================================================================
# Data Quality Errors
# =============================================================================

class DataQualityError(BlockchainAnalyticsError):
    """Base error for data quality issues."""
    error_code = "DATA_QUALITY_ERROR"


class SchemaValidationError(DataQualityError):
    """Schema validation error."""
    error_code = "SCHEMA_VALIDATION_ERROR"


class DataFreshnessError(DataQualityError):
    """Data freshness error."""
    error_code = "DATA_FRESHNESS_ERROR"


class DataCompletenessError(DataQualityError):
    """Data completeness error."""
    error_code = "DATA_COMPLETENESS_ERROR"


# =============================================================================
# Configuration Errors
# =============================================================================

class ConfigurationError(BlockchainAnalyticsError):
    """Base error for configuration issues."""
    error_code = "CONFIGURATION_ERROR"


class MissingConfigurationError(ConfigurationError):
    """Missing configuration error."""
    error_code = "MISSING_CONFIGURATION"

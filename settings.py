"""
Configuration Settings for Blockchain Analytics Pipeline.
Uses Pydantic Settings for type-safe configuration management.
"""

from functools import lru_cache
from typing import List, Optional
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class KafkaSettings(BaseSettings):
    """Kafka configuration."""
    bootstrap_servers: str = "localhost:9092"
    security_protocol: str = "PLAINTEXT"
    consumer_group_id: str = "blockchain-analytics"
    auto_offset_reset: str = "earliest"
    
    # Topics
    topic_eth_transactions: str = "eth-transactions"
    topic_btc_transactions: str = "btc-transactions"
    topic_token_transfers: str = "token-transfers"
    topic_anomaly_alerts: str = "anomaly-alerts"
    
    model_config = SettingsConfigDict(env_prefix="KAFKA_")


class BlockchainAPISettings(BaseSettings):
    """Blockchain API configuration."""
    etherscan_api_key: SecretStr = SecretStr("")
    etherscan_rate_limit: int = 5
    alchemy_api_key: SecretStr = SecretStr("")
    alchemy_network: str = "eth-mainnet"
    alchemy_rate_limit: int = 30
    blockchain_info_rate_limit: int = 10
    
    model_config = SettingsConfigDict(env_prefix="")


class AWSSettings(BaseSettings):
    """AWS configuration."""
    access_key_id: SecretStr = SecretStr("")
    secret_access_key: SecretStr = SecretStr("")
    region: str = "us-east-1"
    s3_raw_bucket: str = "blockchain-analytics-raw"
    s3_processed_bucket: str = "blockchain-analytics-processed"
    s3_models_bucket: str = "blockchain-analytics-models"
    
    model_config = SettingsConfigDict(env_prefix="AWS_")


class DatabaseSettings(BaseSettings):
    """Database configuration."""
    host: str = "localhost"
    port: int = 5432
    name: str = "blockchain_analytics"
    user: str = "postgres"
    password: SecretStr = SecretStr("postgres")
    pool_size: int = 10
    max_overflow: int = 20
    
    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    
    model_config = SettingsConfigDict(env_prefix="DATABASE_")
    
    @property
    def database_url(self) -> str:
        return f"postgresql+asyncpg://{self.user}:{self.password.get_secret_value()}@{self.host}:{self.port}/{self.name}"
    
    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


class FlinkSettings(BaseSettings):
    """Apache Flink configuration."""
    jobmanager_host: str = "localhost"
    jobmanager_port: int = 8081
    parallelism: int = 4
    checkpoint_interval_ms: int = 60000
    
    model_config = SettingsConfigDict(env_prefix="FLINK_")


class MLSettings(BaseSettings):
    """Machine Learning configuration."""
    models_path: str = "/app/models"
    whale_threshold_usd: float = 1_000_000.0
    anomaly_contamination: float = 0.05
    clustering_n_clusters: int = 10
    
    model_config = SettingsConfigDict(env_prefix="ML_")


class APISettings(BaseSettings):
    """API configuration."""
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    debug: bool = False
    cors_origins: List[str] = ["http://localhost:3000", "http://localhost:8000"]
    
    model_config = SettingsConfigDict(env_prefix="API_")


class LoggingSettings(BaseSettings):
    """Logging configuration."""
    level: str = "INFO"
    format: str = "json"
    
    model_config = SettingsConfigDict(env_prefix="LOG_")


class Settings(BaseSettings):
    """Main settings aggregating all configuration."""
    environment: str = "development"
    debug: bool = True
    
    kafka: KafkaSettings = Field(default_factory=KafkaSettings)
    blockchain_api: BlockchainAPISettings = Field(default_factory=BlockchainAPISettings)
    aws: AWSSettings = Field(default_factory=AWSSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    flink: FlinkSettings = Field(default_factory=FlinkSettings)
    ml: MLSettings = Field(default_factory=MLSettings)
    api: APISettings = Field(default_factory=APISettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()

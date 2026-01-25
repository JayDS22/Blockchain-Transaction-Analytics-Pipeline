"""
Kafka Producer for Blockchain Analytics Pipeline.
Supports exactly-once semantics and transactional writes.
"""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError

from src.config.settings import get_settings
from src.utils.logging import get_logger, log_execution_time, MetricsLogger
from src.utils.exceptions import KafkaProducerError, KafkaSerializationError

logger = get_logger(__name__)
metrics = MetricsLogger(__name__)
settings = get_settings()


class DecimalEncoder(json.JSONEncoder):
    """JSON encoder that handles Decimal and datetime types."""
    
    def default(self, obj):
        if isinstance(obj, Decimal):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


@dataclass
class MessageHeaders:
    """Kafka message headers."""
    trace_id: str = field(default_factory=lambda: str(uuid4()))
    source: str = "blockchain-analytics"
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    content_type: str = "application/json"
    
    def to_list(self) -> List[tuple]:
        return [
            ("trace_id", self.trace_id.encode()),
            ("source", self.source.encode()),
            ("timestamp", self.timestamp.encode()),
            ("content_type", self.content_type.encode()),
        ]


@dataclass
class ProducerMetrics:
    """Producer metrics tracking."""
    messages_sent: int = 0
    messages_failed: int = 0
    bytes_sent: int = 0
    last_send_time: Optional[datetime] = None
    
    def record_success(self, size: int):
        self.messages_sent += 1
        self.bytes_sent += size
        self.last_send_time = datetime.now(timezone.utc)
    
    def record_failure(self):
        self.messages_failed += 1


class BlockchainKafkaProducer:
    """
    Kafka producer for blockchain transaction data.
    Supports exactly-once semantics with transactional writes.
    """
    
    def __init__(
        self,
        bootstrap_servers: Optional[str] = None,
        client_id: Optional[str] = None,
        transactional: bool = False,
    ):
        self.bootstrap_servers = bootstrap_servers or settings.kafka.bootstrap_servers
        self.client_id = client_id or f"blockchain-producer-{uuid4().hex[:8]}"
        self.transactional = transactional
        self._producer: Optional[AIOKafkaProducer] = None
        self._started = False
        self.metrics = ProducerMetrics()
    
    async def start(self) -> None:
        """Start the producer."""
        if self._started:
            return
        
        config = {
            "bootstrap_servers": self.bootstrap_servers,
            "client_id": self.client_id,
            "acks": "all",
            "enable_idempotence": True,
            "max_in_flight_requests_per_connection": 5,
            "compression_type": "lz4",
            "linger_ms": 5,
            "batch_size": 16384,
        }
        
        if self.transactional:
            config["transactional_id"] = f"{self.client_id}-txn"
        
        self._producer = AIOKafkaProducer(**config)
        await self._producer.start()
        self._started = True
        
        logger.info("Kafka producer started", client_id=self.client_id)
    
    async def stop(self) -> None:
        """Stop the producer."""
        if self._producer and self._started:
            await self._producer.stop()
            self._started = False
            logger.info("Kafka producer stopped", client_id=self.client_id)
    
    async def __aenter__(self):
        await self.start()
        return self
    
    async def __aexit__(self, *args):
        await self.stop()
    
    def _serialize(self, data: Any) -> bytes:
        """Serialize data to JSON bytes."""
        try:
            if hasattr(data, "model_dump"):
                data = data.model_dump()
            elif hasattr(data, "dict"):
                data = data.dict()
            return json.dumps(data, cls=DecimalEncoder).encode("utf-8")
        except Exception as e:
            raise KafkaSerializationError(f"Serialization failed: {e}")
    
    @log_execution_time
    async def send(
        self,
        topic: str,
        value: Any,
        key: Optional[str] = None,
        headers: Optional[MessageHeaders] = None,
        partition: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Send a single message."""
        if not self._started:
            await self.start()
        
        headers = headers or MessageHeaders()
        serialized_value = self._serialize(value)
        serialized_key = key.encode("utf-8") if key else None
        
        try:
            result = await self._producer.send_and_wait(
                topic=topic,
                value=serialized_value,
                key=serialized_key,
                headers=headers.to_list(),
                partition=partition,
            )
            
            self.metrics.record_success(len(serialized_value))
            metrics.counter("kafka_messages_sent", 1, topic=topic)
            
            return {
                "topic": result.topic,
                "partition": result.partition,
                "offset": result.offset,
                "timestamp": result.timestamp,
            }
            
        except KafkaError as e:
            self.metrics.record_failure()
            metrics.counter("kafka_messages_failed", 1, topic=topic)
            raise KafkaProducerError(f"Failed to send message: {e}")
    
    @log_execution_time
    async def send_batch(
        self,
        topic: str,
        messages: List[Dict[str, Any]],
        key_field: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Send a batch of messages."""
        if not self._started:
            await self.start()
        
        results = []
        batch = self._producer.create_batch()
        
        for msg in messages:
            headers = MessageHeaders()
            serialized_value = self._serialize(msg)
            key = msg.get(key_field, "").encode() if key_field else None
            
            metadata = batch.append(
                key=key,
                value=serialized_value,
                headers=headers.to_list(),
            )
            
            if metadata is None:
                # Batch is full, send it
                await self._producer.send_batch(batch, topic)
                batch = self._producer.create_batch()
                batch.append(
                    key=key,
                    value=serialized_value,
                    headers=headers.to_list(),
                )
        
        # Send remaining messages
        if batch.record_count() > 0:
            await self._producer.send_batch(batch, topic)
        
        self.metrics.messages_sent += len(messages)
        metrics.counter("kafka_batch_messages_sent", len(messages), topic=topic)
        
        return results
    
    async def flush(self) -> None:
        """Flush all pending messages."""
        if self._producer:
            await self._producer.flush()


class TransactionProducerPool:
    """Pool of producers for high-throughput transaction publishing."""
    
    def __init__(self, pool_size: int = 4):
        self.pool_size = pool_size
        self.producers: List[BlockchainKafkaProducer] = []
        self._current_index = 0
    
    async def start(self) -> None:
        """Start all producers in the pool."""
        for i in range(self.pool_size):
            producer = BlockchainKafkaProducer(
                client_id=f"tx-producer-pool-{i}"
            )
            await producer.start()
            self.producers.append(producer)
        
        logger.info("Producer pool started", pool_size=self.pool_size)
    
    async def stop(self) -> None:
        """Stop all producers."""
        for producer in self.producers:
            await producer.stop()
        self.producers.clear()
    
    async def __aenter__(self):
        await self.start()
        return self
    
    async def __aexit__(self, *args):
        await self.stop()
    
    def _get_producer(self) -> BlockchainKafkaProducer:
        """Get next producer using round-robin."""
        producer = self.producers[self._current_index]
        self._current_index = (self._current_index + 1) % self.pool_size
        return producer
    
    async def publish_ethereum_transaction(self, transaction: Any) -> Dict[str, Any]:
        """Publish an Ethereum transaction."""
        producer = self._get_producer()
        return await producer.send(
            topic=settings.kafka.topic_eth_transactions,
            value=transaction,
            key=transaction.hash if hasattr(transaction, "hash") else None,
        )
    
    async def publish_bitcoin_transaction(self, transaction: Any) -> Dict[str, Any]:
        """Publish a Bitcoin transaction."""
        producer = self._get_producer()
        return await producer.send(
            topic=settings.kafka.topic_btc_transactions,
            value=transaction,
            key=transaction.hash if hasattr(transaction, "hash") else None,
        )
    
    async def publish_anomaly_alert(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        """Publish an anomaly alert."""
        producer = self._get_producer()
        return await producer.send(
            topic=settings.kafka.topic_anomaly_alerts,
            value=alert,
        )

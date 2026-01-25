"""
Kafka Consumer for Blockchain Analytics Pipeline.
Supports consumer groups and message handling with backpressure.
"""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set
from uuid import uuid4

from aiokafka import AIOKafkaConsumer, TopicPartition
from aiokafka.errors import KafkaError

from src.config.settings import get_settings
from src.utils.logging import get_logger, log_execution_time, MetricsLogger
from src.utils.exceptions import KafkaConsumerError

logger = get_logger(__name__)
metrics = MetricsLogger(__name__)
settings = get_settings()


MessageHandler = Callable[[Dict[str, Any], Dict[str, str]], None]


@dataclass
class ConsumerMetrics:
    """Consumer metrics tracking."""
    messages_consumed: int = 0
    messages_processed: int = 0
    messages_failed: int = 0
    bytes_consumed: int = 0
    last_consume_time: Optional[datetime] = None
    lag: Dict[str, int] = field(default_factory=dict)
    
    def record_consume(self, size: int):
        self.messages_consumed += 1
        self.bytes_consumed += size
        self.last_consume_time = datetime.now(timezone.utc)
    
    def record_processed(self):
        self.messages_processed += 1
    
    def record_failure(self):
        self.messages_failed += 1


class BlockchainKafkaConsumer:
    """
    Kafka consumer for blockchain transaction data.
    Supports consumer groups with automatic rebalancing.
    """
    
    def __init__(
        self,
        topics: List[str],
        group_id: Optional[str] = None,
        bootstrap_servers: Optional[str] = None,
        auto_offset_reset: str = "earliest",
    ):
        self.topics = topics
        self.group_id = group_id or settings.kafka.consumer_group_id
        self.bootstrap_servers = bootstrap_servers or settings.kafka.bootstrap_servers
        self.auto_offset_reset = auto_offset_reset
        self._consumer: Optional[AIOKafkaConsumer] = None
        self._started = False
        self._handlers: Dict[str, MessageHandler] = {}
        self.metrics = ConsumerMetrics()
    
    async def start(self) -> None:
        """Start the consumer."""
        if self._started:
            return
        
        self._consumer = AIOKafkaConsumer(
            *self.topics,
            bootstrap_servers=self.bootstrap_servers,
            group_id=self.group_id,
            auto_offset_reset=self.auto_offset_reset,
            enable_auto_commit=False,
            max_poll_records=500,
            fetch_max_bytes=52428800,
        )
        
        await self._consumer.start()
        self._started = True
        
        logger.info(
            "Kafka consumer started",
            topics=self.topics,
            group_id=self.group_id,
        )
    
    async def stop(self) -> None:
        """Stop the consumer."""
        if self._consumer and self._started:
            await self._consumer.stop()
            self._started = False
            logger.info("Kafka consumer stopped")
    
    async def __aenter__(self):
        await self.start()
        return self
    
    async def __aexit__(self, *args):
        await self.stop()
    
    def register_handler(self, topic: str, handler: MessageHandler) -> None:
        """Register a message handler for a topic."""
        self._handlers[topic] = handler
        logger.info("Handler registered", topic=topic)
    
    def _deserialize(self, data: bytes) -> Dict[str, Any]:
        """Deserialize message from JSON."""
        return json.loads(data.decode("utf-8"))
    
    def _extract_headers(self, headers: List[tuple]) -> Dict[str, str]:
        """Extract headers as dictionary."""
        return {k: v.decode("utf-8") for k, v in headers} if headers else {}
    
    @log_execution_time
    async def consume_one(self, timeout_ms: int = 1000) -> Optional[Dict[str, Any]]:
        """Consume a single message."""
        if not self._started:
            await self.start()
        
        try:
            msg = await self._consumer.getone()
            
            if msg is None:
                return None
            
            self.metrics.record_consume(len(msg.value))
            
            return {
                "topic": msg.topic,
                "partition": msg.partition,
                "offset": msg.offset,
                "key": msg.key.decode("utf-8") if msg.key else None,
                "value": self._deserialize(msg.value),
                "headers": self._extract_headers(msg.headers),
                "timestamp": msg.timestamp,
            }
            
        except KafkaError as e:
            raise KafkaConsumerError(f"Failed to consume message: {e}")
    
    @log_execution_time
    async def consume_batch(
        self,
        max_records: int = 100,
        timeout_ms: int = 1000,
    ) -> List[Dict[str, Any]]:
        """Consume a batch of messages."""
        if not self._started:
            await self.start()
        
        try:
            messages = await self._consumer.getmany(
                timeout_ms=timeout_ms,
                max_records=max_records,
            )
            
            results = []
            for tp, msgs in messages.items():
                for msg in msgs:
                    self.metrics.record_consume(len(msg.value))
                    results.append({
                        "topic": msg.topic,
                        "partition": msg.partition,
                        "offset": msg.offset,
                        "key": msg.key.decode("utf-8") if msg.key else None,
                        "value": self._deserialize(msg.value),
                        "headers": self._extract_headers(msg.headers),
                        "timestamp": msg.timestamp,
                    })
            
            metrics.counter("kafka_messages_consumed", len(results))
            return results
            
        except KafkaError as e:
            raise KafkaConsumerError(f"Failed to consume batch: {e}")
    
    async def commit(self) -> None:
        """Commit current offsets."""
        if self._consumer:
            await self._consumer.commit()
    
    async def run(self, shutdown_event: Optional[asyncio.Event] = None) -> None:
        """Run consumer loop with handlers."""
        if not self._started:
            await self.start()
        
        shutdown = shutdown_event or asyncio.Event()
        
        logger.info("Consumer loop started")
        
        while not shutdown.is_set():
            try:
                messages = await self.consume_batch(max_records=100, timeout_ms=1000)
                
                for msg in messages:
                    topic = msg["topic"]
                    handler = self._handlers.get(topic)
                    
                    if handler:
                        try:
                            await handler(msg["value"], msg["headers"])
                            self.metrics.record_processed()
                        except Exception as e:
                            self.metrics.record_failure()
                            logger.error(
                                "Message processing failed",
                                topic=topic,
                                error=str(e),
                            )
                
                if messages:
                    await self.commit()
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Consumer error", error=str(e))
                await asyncio.sleep(1)
        
        logger.info("Consumer loop stopped")


class ConsumerGroup:
    """Manage a group of consumers for parallel processing."""
    
    def __init__(
        self,
        topics: List[str],
        group_id: str,
        num_consumers: int = 4,
    ):
        self.topics = topics
        self.group_id = group_id
        self.num_consumers = num_consumers
        self.consumers: List[BlockchainKafkaConsumer] = []
        self._handlers: Dict[str, MessageHandler] = {}
        self._shutdown = asyncio.Event()
    
    def register_handler(self, topic: str, handler: MessageHandler) -> None:
        """Register handler for all consumers."""
        self._handlers[topic] = handler
    
    async def start(self) -> None:
        """Start all consumers."""
        for i in range(self.num_consumers):
            consumer = BlockchainKafkaConsumer(
                topics=self.topics,
                group_id=self.group_id,
            )
            
            for topic, handler in self._handlers.items():
                consumer.register_handler(topic, handler)
            
            self.consumers.append(consumer)
        
        logger.info(
            "Consumer group started",
            group_id=self.group_id,
            num_consumers=self.num_consumers,
        )
    
    async def stop(self) -> None:
        """Stop all consumers."""
        self._shutdown.set()
        for consumer in self.consumers:
            await consumer.stop()
        self.consumers.clear()
    
    async def run(self) -> None:
        """Run all consumers concurrently."""
        await self.start()
        
        tasks = [
            asyncio.create_task(consumer.run(self._shutdown))
            for consumer in self.consumers
        ]
        
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            await self.stop()

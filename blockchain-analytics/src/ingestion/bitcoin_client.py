"""
Bitcoin Blockchain Client for data ingestion.
Uses Blockchain.info API with rate limiting.
"""

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field

from src.config.settings import get_settings
from src.utils.logging import get_logger, log_execution_time, MetricsLogger
from src.utils.exceptions import BlockchainInfoAPIError, RateLimitExceededError

logger = get_logger(__name__)
metrics = MetricsLogger(__name__)
settings = get_settings()


class BitcoinInput(BaseModel):
    """Bitcoin transaction input."""
    prev_tx_hash: Optional[str] = None
    prev_output_index: Optional[int] = None
    address: Optional[str] = None
    value_satoshi: int = 0
    script: Optional[str] = None
    is_coinbase: bool = False
    
    @property
    def value_btc(self) -> Decimal:
        return Decimal(self.value_satoshi) / Decimal(100_000_000)


class BitcoinOutput(BaseModel):
    """Bitcoin transaction output."""
    index: int
    address: Optional[str] = None
    value_satoshi: int = 0
    script: Optional[str] = None
    spent: bool = False
    
    @property
    def value_btc(self) -> Decimal:
        return Decimal(self.value_satoshi) / Decimal(100_000_000)


class BitcoinTransaction(BaseModel):
    """Bitcoin transaction model."""
    hash: str
    block_height: Optional[int] = None
    block_hash: Optional[str] = None
    timestamp: Optional[datetime] = None
    inputs: List[BitcoinInput] = Field(default_factory=list)
    outputs: List[BitcoinOutput] = Field(default_factory=list)
    fee_satoshi: int = 0
    size_bytes: int = 0
    weight: int = 0
    is_coinbase: bool = False
    confirmations: int = 0
    
    @property
    def fee_btc(self) -> Decimal:
        return Decimal(self.fee_satoshi) / Decimal(100_000_000)
    
    @property
    def total_input_satoshi(self) -> int:
        return sum(inp.value_satoshi for inp in self.inputs)
    
    @property
    def total_output_satoshi(self) -> int:
        return sum(out.value_satoshi for out in self.outputs)
    
    class Config:
        json_encoders = {Decimal: str, datetime: lambda v: v.isoformat() if v else None}


class BitcoinBlock(BaseModel):
    """Bitcoin block model."""
    hash: str
    height: int
    timestamp: datetime
    prev_block_hash: str
    merkle_root: str
    version: int
    bits: int
    nonce: int
    size_bytes: int
    weight: int
    transaction_count: int
    total_btc: Decimal
    fee_total_satoshi: int
    
    class Config:
        json_encoders = {Decimal: str, datetime: lambda v: v.isoformat()}


@dataclass
class RateLimiter:
    """Token bucket rate limiter."""
    rate: float
    capacity: float
    tokens: float = 0.0
    last_update: float = 0.0
    
    def __post_init__(self):
        self.tokens = self.capacity
        self.last_update = time.monotonic()
    
    async def acquire(self, tokens: float = 1.0) -> None:
        while True:
            now = time.monotonic()
            elapsed = now - self.last_update
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.last_update = now
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return
            
            wait_time = (tokens - self.tokens) / self.rate
            await asyncio.sleep(wait_time)


class BlockchainInfoClient:
    """Blockchain.info API client."""
    
    BASE_URL = "https://blockchain.info"
    
    def __init__(self, rate_limit: int = 10):
        self.rate_limiter = RateLimiter(rate=rate_limit, capacity=rate_limit)
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def close(self):
        await self.client.aclose()
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, *args):
        await self.close()
    
    async def _get(self, endpoint: str, params: Optional[Dict] = None) -> Dict[str, Any]:
        """Make GET request with rate limiting."""
        await self.rate_limiter.acquire()
        
        url = f"{self.BASE_URL}/{endpoint}"
        response = await self.client.get(url, params=params)
        
        if response.status_code == 429:
            raise RateLimitExceededError("Blockchain.info rate limit exceeded")
        
        if response.status_code != 200:
            raise BlockchainInfoAPIError(f"API error: {response.status_code}")
        
        return response.json()
    
    @log_execution_time
    async def get_latest_block(self) -> Dict[str, Any]:
        """Get latest block info."""
        return await self._get("latestblock")
    
    @log_execution_time
    async def get_block(self, block_hash: str) -> BitcoinBlock:
        """Get block by hash."""
        data = await self._get(f"rawblock/{block_hash}")
        
        return BitcoinBlock(
            hash=data["hash"],
            height=data["height"],
            timestamp=datetime.fromtimestamp(data["time"], tz=timezone.utc),
            prev_block_hash=data["prev_block"],
            merkle_root=data["mrkl_root"],
            version=data["ver"],
            bits=data["bits"],
            nonce=data["nonce"],
            size_bytes=data["size"],
            weight=data.get("weight", data["size"] * 4),
            transaction_count=data["n_tx"],
            total_btc=Decimal(data.get("total_btc", 0)) / Decimal(100_000_000),
            fee_total_satoshi=data.get("fee", 0),
        )
    
    @log_execution_time
    async def get_block_by_height(self, height: int) -> BitcoinBlock:
        """Get block by height."""
        data = await self._get(f"block-height/{height}", params={"format": "json"})
        blocks = data.get("blocks", [])
        
        if not blocks:
            raise BlockchainInfoAPIError(f"Block not found at height {height}")
        
        block_data = blocks[0]
        return BitcoinBlock(
            hash=block_data["hash"],
            height=block_data["height"],
            timestamp=datetime.fromtimestamp(block_data["time"], tz=timezone.utc),
            prev_block_hash=block_data["prev_block"],
            merkle_root=block_data["mrkl_root"],
            version=block_data["ver"],
            bits=block_data["bits"],
            nonce=block_data["nonce"],
            size_bytes=block_data["size"],
            weight=block_data.get("weight", block_data["size"] * 4),
            transaction_count=block_data["n_tx"],
            total_btc=Decimal(block_data.get("total_btc", 0)) / Decimal(100_000_000),
            fee_total_satoshi=block_data.get("fee", 0),
        )
    
    @log_execution_time
    async def get_transaction(self, tx_hash: str) -> BitcoinTransaction:
        """Get transaction by hash."""
        data = await self._get(f"rawtx/{tx_hash}")
        
        inputs = []
        is_coinbase = False
        for inp in data.get("inputs", []):
            prev_out = inp.get("prev_out", {})
            if not prev_out:
                is_coinbase = True
                inputs.append(BitcoinInput(is_coinbase=True))
            else:
                inputs.append(BitcoinInput(
                    prev_tx_hash=inp.get("prev_tx_hash"),
                    prev_output_index=inp.get("prev_out_index"),
                    address=prev_out.get("addr"),
                    value_satoshi=prev_out.get("value", 0),
                    script=prev_out.get("script"),
                ))
        
        outputs = []
        for i, out in enumerate(data.get("out", [])):
            outputs.append(BitcoinOutput(
                index=i,
                address=out.get("addr"),
                value_satoshi=out.get("value", 0),
                script=out.get("script"),
                spent=out.get("spent", False),
            ))
        
        timestamp = None
        if data.get("time"):
            timestamp = datetime.fromtimestamp(data["time"], tz=timezone.utc)
        
        return BitcoinTransaction(
            hash=data["hash"],
            block_height=data.get("block_height"),
            block_hash=data.get("block_hash"),
            timestamp=timestamp,
            inputs=inputs,
            outputs=outputs,
            fee_satoshi=data.get("fee", 0),
            size_bytes=data.get("size", 0),
            weight=data.get("weight", 0),
            is_coinbase=is_coinbase,
        )
    
    @log_execution_time
    async def get_address_transactions(
        self, address: str, limit: int = 50, offset: int = 0
    ) -> List[BitcoinTransaction]:
        """Get transactions for an address."""
        data = await self._get(f"rawaddr/{address}", params={
            "limit": limit,
            "offset": offset,
        })
        
        transactions = []
        for tx_data in data.get("txs", []):
            inputs = []
            is_coinbase = False
            for inp in tx_data.get("inputs", []):
                prev_out = inp.get("prev_out", {})
                if not prev_out:
                    is_coinbase = True
                    inputs.append(BitcoinInput(is_coinbase=True))
                else:
                    inputs.append(BitcoinInput(
                        address=prev_out.get("addr"),
                        value_satoshi=prev_out.get("value", 0),
                    ))
            
            outputs = []
            for i, out in enumerate(tx_data.get("out", [])):
                outputs.append(BitcoinOutput(
                    index=i,
                    address=out.get("addr"),
                    value_satoshi=out.get("value", 0),
                    spent=out.get("spent", False),
                ))
            
            timestamp = None
            if tx_data.get("time"):
                timestamp = datetime.fromtimestamp(tx_data["time"], tz=timezone.utc)
            
            transactions.append(BitcoinTransaction(
                hash=tx_data["hash"],
                block_height=tx_data.get("block_height"),
                timestamp=timestamp,
                inputs=inputs,
                outputs=outputs,
                fee_satoshi=tx_data.get("fee", 0),
                size_bytes=tx_data.get("size", 0),
                is_coinbase=is_coinbase,
            ))
        
        metrics.counter("bitcoin_transactions_fetched", len(transactions))
        return transactions
    
    @log_execution_time
    async def get_unconfirmed_transactions(self) -> List[Dict[str, Any]]:
        """Get unconfirmed transactions from mempool."""
        data = await self._get("unconfirmed-transactions", params={"format": "json"})
        return data.get("txs", [])


class BitcoinClient:
    """Unified Bitcoin client."""
    
    def __init__(self):
        self.blockchain_info = BlockchainInfoClient(
            rate_limit=settings.blockchain_api.blockchain_info_rate_limit
        )
    
    async def close(self):
        await self.blockchain_info.close()
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, *args):
        await self.close()
    
    async def get_latest_block_height(self) -> int:
        """Get latest block height."""
        data = await self.blockchain_info.get_latest_block()
        return data.get("height", 0)
    
    async def get_block(self, height: int) -> BitcoinBlock:
        """Get block by height."""
        return await self.blockchain_info.get_block_by_height(height)
    
    async def get_transaction(self, tx_hash: str) -> BitcoinTransaction:
        """Get transaction by hash."""
        return await self.blockchain_info.get_transaction(tx_hash)
    
    async def get_address_transactions(
        self, address: str, limit: int = 50
    ) -> List[BitcoinTransaction]:
        """Get transactions for an address."""
        return await self.blockchain_info.get_address_transactions(address, limit=limit)

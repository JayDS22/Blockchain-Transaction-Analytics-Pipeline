"""
Ethereum Blockchain Client for data ingestion.
Supports Etherscan and Alchemy APIs with rate limiting and failover.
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
from src.utils.exceptions import (
    EtherscanAPIError, AlchemyAPIError, RateLimitExceededError, WebSocketConnectionError
)

logger = get_logger(__name__)
metrics = MetricsLogger(__name__)
settings = get_settings()


class EthereumTransaction(BaseModel):
    """Ethereum transaction model."""
    hash: str
    block_number: int
    timestamp: datetime
    from_address: str = Field(alias="from")
    to_address: Optional[str] = Field(None, alias="to")
    value: Decimal
    gas_price: Decimal
    gas_used: int
    gas_limit: int = Field(alias="gas")
    nonce: int
    input_data: str = Field(alias="input")
    status: str = "confirmed"
    
    class Config:
        populate_by_name = True
        json_encoders = {Decimal: str, datetime: lambda v: v.isoformat()}


class TokenTransfer(BaseModel):
    """ERC-20 token transfer model."""
    tx_hash: str
    block_number: int
    timestamp: datetime
    from_address: str
    to_address: str
    contract_address: str
    token_symbol: str
    token_name: str
    token_decimals: int
    value: Decimal
    
    class Config:
        json_encoders = {Decimal: str, datetime: lambda v: v.isoformat()}


class BlockHeader(BaseModel):
    """Ethereum block header model."""
    number: int
    hash: str
    parent_hash: str
    timestamp: datetime
    miner: str
    gas_used: int
    gas_limit: int
    transaction_count: int
    base_fee_per_gas: Optional[Decimal] = None
    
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
        """Acquire tokens, waiting if necessary."""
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


class EtherscanClient:
    """Etherscan API client with rate limiting."""
    
    BASE_URL = "https://api.etherscan.io/api"
    
    def __init__(self, api_key: str, rate_limit: int = 5):
        self.api_key = api_key
        self.rate_limiter = RateLimiter(rate=rate_limit, capacity=rate_limit)
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def close(self):
        await self.client.aclose()
    
    @log_execution_time
    async def get_transactions(
        self, address: str, start_block: int = 0, end_block: int = 99999999
    ) -> List[Dict[str, Any]]:
        """Get transactions for an address."""
        await self.rate_limiter.acquire()
        
        params = {
            "module": "account",
            "action": "txlist",
            "address": address,
            "startblock": start_block,
            "endblock": end_block,
            "sort": "desc",
            "apikey": self.api_key,
        }
        
        response = await self.client.get(self.BASE_URL, params=params)
        data = response.json()
        
        if data.get("status") != "1":
            if "rate limit" in data.get("message", "").lower():
                raise RateLimitExceededError("Etherscan rate limit exceeded")
            raise EtherscanAPIError(f"Etherscan API error: {data.get('message')}")
        
        metrics.counter("etherscan_transactions_fetched", len(data.get("result", [])))
        return data.get("result", [])
    
    @log_execution_time
    async def get_block(self, block_number: int) -> Dict[str, Any]:
        """Get block by number."""
        await self.rate_limiter.acquire()
        
        params = {
            "module": "proxy",
            "action": "eth_getBlockByNumber",
            "tag": hex(block_number),
            "boolean": "true",
            "apikey": self.api_key,
        }
        
        response = await self.client.get(self.BASE_URL, params=params)
        data = response.json()
        
        if "error" in data:
            raise EtherscanAPIError(f"Etherscan API error: {data['error']}")
        
        return data.get("result", {})
    
    @log_execution_time
    async def get_token_transfers(
        self, address: str, contract_address: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get ERC-20 token transfers."""
        await self.rate_limiter.acquire()
        
        params = {
            "module": "account",
            "action": "tokentx",
            "address": address,
            "sort": "desc",
            "apikey": self.api_key,
        }
        
        if contract_address:
            params["contractaddress"] = contract_address
        
        response = await self.client.get(self.BASE_URL, params=params)
        data = response.json()
        
        if data.get("status") != "1" and data.get("message") != "No transactions found":
            raise EtherscanAPIError(f"Etherscan API error: {data.get('message')}")
        
        return data.get("result", [])


class AlchemyClient:
    """Alchemy API client with JSON-RPC and WebSocket support."""
    
    def __init__(self, api_key: str, network: str = "eth-mainnet", rate_limit: int = 30):
        self.api_key = api_key
        self.network = network
        self.base_url = f"https://{network}.g.alchemy.com/v2/{api_key}"
        self.ws_url = f"wss://{network}.g.alchemy.com/v2/{api_key}"
        self.rate_limiter = RateLimiter(rate=rate_limit, capacity=rate_limit)
        self.client = httpx.AsyncClient(timeout=30.0)
        self._request_id = 0
    
    async def close(self):
        await self.client.aclose()
    
    def _next_request_id(self) -> int:
        self._request_id += 1
        return self._request_id
    
    async def _rpc_call(self, method: str, params: List[Any]) -> Any:
        """Make JSON-RPC call."""
        await self.rate_limiter.acquire()
        
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_request_id(),
            "method": method,
            "params": params,
        }
        
        response = await self.client.post(self.base_url, json=payload)
        data = response.json()
        
        if "error" in data:
            raise AlchemyAPIError(f"Alchemy API error: {data['error']}")
        
        return data.get("result")
    
    @log_execution_time
    async def get_block_number(self) -> int:
        """Get latest block number."""
        result = await self._rpc_call("eth_blockNumber", [])
        return int(result, 16)
    
    @log_execution_time
    async def get_block(self, block_number: int, full_transactions: bool = True) -> Dict[str, Any]:
        """Get block by number."""
        result = await self._rpc_call(
            "eth_getBlockByNumber",
            [hex(block_number), full_transactions]
        )
        return result or {}
    
    @log_execution_time
    async def get_transaction(self, tx_hash: str) -> Dict[str, Any]:
        """Get transaction by hash."""
        result = await self._rpc_call("eth_getTransactionByHash", [tx_hash])
        return result or {}
    
    @log_execution_time
    async def get_transaction_receipt(self, tx_hash: str) -> Dict[str, Any]:
        """Get transaction receipt."""
        result = await self._rpc_call("eth_getTransactionReceipt", [tx_hash])
        return result or {}
    
    @log_execution_time
    async def get_balance(self, address: str, block: str = "latest") -> int:
        """Get address balance in wei."""
        result = await self._rpc_call("eth_getBalance", [address, block])
        return int(result, 16)


class EthereumClient:
    """Unified Ethereum client with automatic failover."""
    
    def __init__(self):
        self.etherscan = EtherscanClient(
            api_key=settings.blockchain_api.etherscan_api_key.get_secret_value(),
            rate_limit=settings.blockchain_api.etherscan_rate_limit,
        )
        self.alchemy = AlchemyClient(
            api_key=settings.blockchain_api.alchemy_api_key.get_secret_value(),
            network=settings.blockchain_api.alchemy_network,
            rate_limit=settings.blockchain_api.alchemy_rate_limit,
        )
    
    async def close(self):
        await self.etherscan.close()
        await self.alchemy.close()
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, *args):
        await self.close()
    
    @log_execution_time
    async def get_latest_block_number(self) -> int:
        """Get latest block number with failover."""
        try:
            return await self.alchemy.get_block_number()
        except Exception as e:
            logger.warning(f"Alchemy failed, trying Etherscan: {e}")
            block = await self.etherscan.get_block(99999999)
            return int(block.get("number", "0x0"), 16)
    
    @log_execution_time
    async def get_block(self, block_number: int) -> BlockHeader:
        """Get block header with failover."""
        try:
            data = await self.alchemy.get_block(block_number, full_transactions=False)
        except Exception as e:
            logger.warning(f"Alchemy failed, trying Etherscan: {e}")
            data = await self.etherscan.get_block(block_number)
        
        return BlockHeader(
            number=int(data["number"], 16),
            hash=data["hash"],
            parent_hash=data["parentHash"],
            timestamp=datetime.fromtimestamp(int(data["timestamp"], 16), tz=timezone.utc),
            miner=data["miner"],
            gas_used=int(data["gasUsed"], 16),
            gas_limit=int(data["gasLimit"], 16),
            transaction_count=len(data.get("transactions", [])),
            base_fee_per_gas=Decimal(int(data["baseFeePerGas"], 16)) if "baseFeePerGas" in data else None,
        )
    
    @log_execution_time
    async def get_transaction(self, tx_hash: str) -> EthereumTransaction:
        """Get transaction by hash."""
        tx_data = await self.alchemy.get_transaction(tx_hash)
        receipt = await self.alchemy.get_transaction_receipt(tx_hash)
        
        block = await self.get_block(int(tx_data["blockNumber"], 16))
        
        return EthereumTransaction(
            hash=tx_data["hash"],
            block_number=int(tx_data["blockNumber"], 16),
            timestamp=block.timestamp,
            **{"from": tx_data["from"]},
            to=tx_data.get("to"),
            value=Decimal(int(tx_data["value"], 16)),
            gas_price=Decimal(int(tx_data["gasPrice"], 16)),
            gas_used=int(receipt["gasUsed"], 16),
            gas=int(tx_data["gas"], 16),
            nonce=int(tx_data["nonce"], 16),
            input=tx_data["input"],
        )
    
    @log_execution_time
    async def get_transactions_for_address(
        self, address: str, start_block: int = 0, end_block: int = 99999999
    ) -> List[EthereumTransaction]:
        """Get all transactions for an address."""
        raw_txs = await self.etherscan.get_transactions(address, start_block, end_block)
        
        transactions = []
        for tx in raw_txs:
            transactions.append(EthereumTransaction(
                hash=tx["hash"],
                block_number=int(tx["blockNumber"]),
                timestamp=datetime.fromtimestamp(int(tx["timeStamp"]), tz=timezone.utc),
                **{"from": tx["from"]},
                to=tx.get("to"),
                value=Decimal(tx["value"]),
                gas_price=Decimal(tx["gasPrice"]),
                gas_used=int(tx["gasUsed"]),
                gas=int(tx["gas"]),
                nonce=int(tx["nonce"]),
                input=tx["input"],
                status="confirmed" if tx.get("txreceipt_status") == "1" else "failed",
            ))
        
        return transactions

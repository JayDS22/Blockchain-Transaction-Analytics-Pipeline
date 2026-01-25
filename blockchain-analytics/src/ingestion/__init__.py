"""Data ingestion components."""
from src.ingestion.ethereum_client import EthereumClient, EthereumTransaction
from src.ingestion.bitcoin_client import BitcoinClient, BitcoinTransaction
from src.ingestion.kafka_producer import BlockchainKafkaProducer
from src.ingestion.kafka_consumer import BlockchainKafkaConsumer
__all__ = ["EthereumClient", "EthereumTransaction", "BitcoinClient", "BitcoinTransaction", "BlockchainKafkaProducer", "BlockchainKafkaConsumer"]

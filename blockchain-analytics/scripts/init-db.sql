CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tx_hash VARCHAR(128) NOT NULL UNIQUE,
    chain VARCHAR(20) NOT NULL,
    block_number BIGINT NOT NULL,
    block_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    from_address VARCHAR(128) NOT NULL,
    to_address VARCHAR(128),
    value_native DECIMAL(38, 18) NOT NULL DEFAULT 0,
    value_usd DECIMAL(24, 4) NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS wallets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    address VARCHAR(128) NOT NULL,
    chain VARCHAR(20) NOT NULL,
    wallet_type VARCHAR(50) DEFAULT 'unknown',
    total_transactions INTEGER DEFAULT 0,
    total_volume_usd DECIMAL(24, 4) DEFAULT 0,
    risk_score DECIMAL(5, 2) DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(address, chain)
);

CREATE INDEX IF NOT EXISTS idx_transactions_chain ON transactions(chain);
CREATE INDEX IF NOT EXISTS idx_transactions_from ON transactions(from_address);
CREATE INDEX IF NOT EXISTS idx_wallets_address ON wallets(address);

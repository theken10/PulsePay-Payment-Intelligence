CREATE TABLE accounts (
    id UUID PRIMARY KEY,
    account_number VARCHAR(32) NOT NULL UNIQUE,
    owner_reference VARCHAR(64) NOT NULL,
    display_name VARCHAR(100) NOT NULL,
    currency_code VARCHAR(3) NOT NULL,
    opening_balance NUMERIC(19,2) NOT NULL DEFAULT 0 CHECK (opening_balance >= 0),
    available_balance NUMERIC(19,2) NOT NULL DEFAULT 0 CHECK (available_balance >= 0),
    status VARCHAR(16) NOT NULL CHECK (status IN ('ACTIVE','FROZEN','CLOSED')),
    version BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_accounts_currency CHECK (currency_code ~ '^[A-Z]{3}$')
);

CREATE TABLE transfers (
    id UUID PRIMARY KEY,
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
    source_account_id UUID NOT NULL REFERENCES accounts(id),
    destination_account_id UUID NOT NULL REFERENCES accounts(id),
    amount NUMERIC(19,2) NOT NULL CHECK (amount > 0),
    currency_code VARCHAR(3) NOT NULL,
    status VARCHAR(16) NOT NULL CHECK (status IN ('POSTED')),
    reference VARCHAR(140),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_transfer_different_accounts CHECK (source_account_id <> destination_account_id)
);
CREATE INDEX idx_transfers_source_created ON transfers(source_account_id, created_at DESC);
CREATE INDEX idx_transfers_destination_created ON transfers(destination_account_id, created_at DESC);

CREATE TABLE ledger_entries (
    id UUID PRIMARY KEY,
    transfer_id UUID NOT NULL REFERENCES transfers(id),
    account_id UUID NOT NULL REFERENCES accounts(id),
    entry_type VARCHAR(8) NOT NULL CHECK (entry_type IN ('DEBIT','CREDIT')),
    amount NUMERIC(19,2) NOT NULL CHECK (amount > 0),
    currency_code VARCHAR(3) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_ledger_account_created ON ledger_entries(account_id, created_at DESC);
CREATE INDEX idx_ledger_transfer ON ledger_entries(transfer_id);

CREATE TABLE audit_events (
    id UUID PRIMARY KEY,
    actor_reference VARCHAR(64) NOT NULL,
    action VARCHAR(64) NOT NULL,
    entity_type VARCHAR(32) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    details TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_audit_entity_created ON audit_events(entity_type, entity_id, created_at DESC);

CREATE TABLE outbox_events (
    id UUID PRIMARY KEY,
    aggregate_type VARCHAR(40) NOT NULL,
    aggregate_id VARCHAR(64) NOT NULL,
    event_type VARCHAR(80) NOT NULL,
    payload_json TEXT NOT NULL,
    delivery_status VARCHAR(16) NOT NULL CHECK (delivery_status IN ('PENDING','PUBLISHED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at TIMESTAMPTZ
);
CREATE INDEX idx_outbox_pending ON outbox_events(delivery_status, created_at);

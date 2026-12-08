# BankCore — Ledger-First Banking Transaction Engine

BankCore is an independent Java/Spring Boot backend project in this repository's `bankcore/` directory. It focuses on transaction correctness and operational controls rather than a front-end banking demo.

It is an educational engineering prototype. It does not connect to real banks, payment rails, customer accounts, or production financial infrastructure.

## Engineering capabilities

- **Double-entry transfer postings:** every posted transfer creates one DEBIT and one CREDIT ledger entry for the same amount and currency.
- **Atomic balance updates:** balance changes, transfer record, ledger postings, audit event and outbox event are written in one database transaction.
- **Idempotent transfer API:** a required `Idempotency-Key` makes safe retries deterministic; reusing a key with a different payload returns a conflict.
- **Concurrency control:** both account rows are locked with PostgreSQL `SELECT ... FOR UPDATE` semantics in deterministic UUID order before checking funds and updating balances.
- **Insufficient-funds protection:** rejected transfers roll back without writing transfer, ledger, audit or outbox records.
- **Currency and account-state validation:** transfers are same-currency only and both accounts must be active.
- **Ledger statements and reconciliation:** account statements expose recent postings; reconciliation recomputes expected balances from opening snapshots plus ledger movements under a repeatable-read snapshot.
- **Audit trail and transactional outbox:** important actions are persisted with the transfer. Outbox events remain pending until a downstream publisher is configured.
- **Service API authentication:** a configurable API key is required for business endpoints; secrets are read from environment variables.
- **Operations:** Flyway migrations, Docker Compose, Actuator health/metrics, Prometheus exposition, OpenAPI/Swagger and PostgreSQL integration tests.

## Architecture

```text
API client
   |
   | X-API-Key + Idempotency-Key
   v
Spring Boot REST API
   |
   v
Banking service (@Transactional)
   |---- deterministic account row locks
   |---- balance and currency validation
   |---- transfer record + idempotency key
   |---- DEBIT / CREDIT ledger postings
   |---- audit event
   |---- transactional outbox event
   |
   v
PostgreSQL + Flyway schema
   |
   +---- Account statement
   +---- Balance reconciliation
   +---- Actuator / Prometheus metrics
```

## Money and ledger model

- Monetary values use Java `BigDecimal` and PostgreSQL `NUMERIC(19,2)`; floating-point arithmetic is not used for balances.
- Each transfer is posted atomically with exactly two equal-value entries: a debit from the source account and a credit to the destination account.
- An account's expected balance is calculated as:

  `opening_balance + sum(credits) - sum(debits)`

- Opening balances represent an imported opening snapshot for the demo account. Subsequent movements are represented by balanced transfer postings.
- Foreign-exchange conversion, external settlement, fees, holds, reversals and regulatory controls are intentionally outside this prototype's scope.

## Run locally with Docker Compose

Requirements: Docker Engine and Docker Compose.

```bash
cd bankcore
cp .env.example .env
# Change BANKCORE_API_KEY and the database password in .env.
docker compose up --build
```

Service URLs:

- Health: http://localhost:8080/actuator/health
- OpenAPI UI: http://localhost:8080/swagger-ui.html
- OpenAPI document: http://localhost:8080/v3/api-docs
- Prometheus metrics: http://localhost:8080/actuator/prometheus

Business API calls require the configured `X-API-Key`. Example:

```bash
export BANKCORE_API_KEY='replace-with-your-local-secret'

curl -X POST http://localhost:8080/api/v1/accounts \
  -H "X-API-Key: $BANKCORE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"ownerReference":"customer-a","displayName":"Primary EUR","currencyCode":"EUR","openingBalance":250.00}'
```

Create a second account and use the returned UUIDs for a transfer:

```bash
curl -X POST http://localhost:8080/api/v1/transfers \
  -H "X-API-Key: $BANKCORE_API_KEY" \
  -H "Idempotency-Key: transfer-demo-0001" \
  -H "Content-Type: application/json" \
  -d '{"sourceAccountId":"<source-uuid>","destinationAccountId":"<destination-uuid>","amount":35.50,"currencyCode":"EUR","reference":"demo transfer"}'
```

Repeat the exact request with the same idempotency key to receive the original transfer result. A changed request with the same key returns HTTP 409.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/accounts` | Open a demo account with an opening-balance snapshot |
| GET | `/api/v1/accounts/{id}` | Read account balance and metadata |
| GET | `/api/v1/accounts/{id}/statement` | Read the latest 100 ledger postings |
| POST | `/api/v1/transfers` | Post an atomic same-currency transfer |
| GET | `/api/v1/transfers/{id}` | Read a posted transfer |
| POST | `/api/v1/admin/reconciliation` | Recompute balances from ledger movements |
| GET | `/api/v1/admin/outbox` | Inspect pending integration events |
| GET | `/actuator/health` | Application health |
| GET | `/actuator/prometheus` | Prometheus metrics |

## Run the PostgreSQL integration tests

Requirements: Java 21, Maven and Docker.

```bash
docker compose up -d db
mvn -B verify
```

The integration suite verifies:
- successful transfer balance updates and balanced debit/credit postings;
- idempotent replay and payload mismatch rejection;
- rollback on insufficient funds;
- concurrent transfers cannot overdraw the source account;
- reconciliation matches the ledger;
- API-key enforcement and public health check.

GitHub Actions runs the same Maven verification against PostgreSQL on changes under `bankcore/`.

## Security and production-readiness boundaries

This prototype uses a shared service API key, not customer identity, per-account authorization, OAuth2 or mutual TLS. `ownerReference` is a demo metadata field, not an authentication mechanism. The outbox records events transactionally but does not yet include a broker publisher/relay. Before any real deployment, add customer identity and authorization, secret rotation, rate limiting, TLS termination, security review, operational alerting, outbox delivery/retry handling, retention controls, accounting policy review and external audit.

**Do not connect this demo to real bank accounts or production payment rails.**

## Technology stack

Java 21 · Spring Boot · Spring Security · Spring Data JPA · PostgreSQL · Flyway · Maven · Docker · JUnit 5 · MockMvc · Micrometer · Prometheus · OpenAPI

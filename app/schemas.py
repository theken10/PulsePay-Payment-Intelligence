from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class RetryScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payment_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    amount: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    currency: Literal["EUR", "GBP", "PLN", "AED"]
    hour_utc: int = Field(ge=0, le=23)
    attempt_count_24h: int = Field(ge=1, le=20)
    issuer_load: float = Field(ge=0, le=1, allow_inf_nan=False)
    network_latency_ms: float = Field(ge=1, le=30_000, allow_inf_nan=False)
    device_trusted: bool
    cross_border: bool
    merchant_category: Literal["retail", "travel", "food", "subscription", "utilities"]
    channel: Literal["card", "wallet", "bank_transfer"]
    failure_code: Literal[
        "issuer_unavailable", "network_timeout", "three_ds_timeout",
        "insufficient_funds", "invalid_card", "suspected_fraud",
    ]

    def model_features(self) -> dict:
        return {
            "amount": self.amount,
            "currency": self.currency,
            "hour_utc": self.hour_utc,
            "attempt_count_24h": self.attempt_count_24h,
            "issuer_load": self.issuer_load,
            "network_latency_ms": self.network_latency_ms,
            "device_trusted": int(self.device_trusted),
            "cross_border": int(self.cross_border),
            "merchant_category": self.merchant_category,
            "channel": self.channel,
            "failure_code": self.failure_code,
        }


class BatchScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[RetryScoreRequest] = Field(min_length=1, max_length=100)


class PSIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected: list[float] = Field(min_length=2, max_length=100_000)
    actual: list[float] = Field(min_length=2, max_length=100_000)
    bins: int = Field(default=10, ge=2, le=30)


class OutcomeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    retry_succeeded: StrictBool

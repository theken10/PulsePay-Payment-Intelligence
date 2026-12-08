package dev.kavyanjali.bankcore.api;

import jakarta.validation.constraints.*;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

public final class ApiModels {
    private ApiModels() { }

    public record CreateAccountRequest(
            @NotBlank @Size(max = 64) String ownerReference,
            @NotBlank @Size(max = 100) String displayName,
            @NotBlank @Pattern(regexp = "^[A-Z]{3}$") String currencyCode,
            @NotNull @DecimalMin("0.00") @Digits(integer = 17, fraction = 2) BigDecimal openingBalance) { }

    public record AccountResponse(
            UUID id, String accountNumber, String ownerReference, String displayName,
            String currencyCode, BigDecimal openingBalance, BigDecimal availableBalance,
            String status, Instant createdAt) { }

    public record TransferRequest(
            @NotNull UUID sourceAccountId,
            @NotNull UUID destinationAccountId,
            @NotNull @DecimalMin(value = "0.01") @Digits(integer = 17, fraction = 2) BigDecimal amount,
            @NotBlank @Pattern(regexp = "^[A-Z]{3}$") String currencyCode,
            @Size(max = 140) String reference) { }

    public record TransferResponse(
            UUID id, String idempotencyKey, UUID sourceAccountId, UUID destinationAccountId,
            BigDecimal amount, String currencyCode, String status, String reference, Instant createdAt,
            int ledgerPostingCount) { }

    public record LedgerEntryResponse(
            UUID id, UUID transferId, String entryType, BigDecimal amount,
            String currencyCode, Instant createdAt) { }

    public record ReconciliationItem(
            UUID accountId, BigDecimal expectedBalance, BigDecimal ledgerBalance,
            boolean balanced, int ledgerEntryCount) { }

    public record ReconciliationResponse(
            boolean balanced, int accountCount, int discrepancyCount,
            Instant checkedAt, List<ReconciliationItem> accounts) { }

    public record OutboxResponse(
            UUID id, String aggregateType, String aggregateId, String eventType,
            String payloadJson, String deliveryStatus, Instant createdAt) { }

    public record ApiError(String code, String message, Instant timestamp) { }
}

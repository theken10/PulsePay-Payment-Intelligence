package dev.kavyanjali.bankcore.service;

import dev.kavyanjali.bankcore.api.ApiModels.TransferRequest;
import dev.kavyanjali.bankcore.api.ApiModels.TransferResponse;
import dev.kavyanjali.bankcore.domain.Account;
import dev.kavyanjali.bankcore.domain.AuditEvent;
import dev.kavyanjali.bankcore.domain.LedgerEntry;
import dev.kavyanjali.bankcore.domain.OutboxEvent;
import dev.kavyanjali.bankcore.domain.Transfer;
import dev.kavyanjali.bankcore.repository.AccountRepository;
import dev.kavyanjali.bankcore.repository.AuditEventRepository;
import dev.kavyanjali.bankcore.repository.LedgerEntryRepository;
import dev.kavyanjali.bankcore.repository.OutboxEventRepository;
import dev.kavyanjali.bankcore.repository.TransferRepository;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;
import java.util.UUID;

@Service
public class TransferService {
    private final AccountRepository accounts;
    private final TransferRepository transfers;
    private final LedgerEntryRepository ledgerEntries;
    private final AuditEventRepository auditEvents;
    private final OutboxEventRepository outboxEvents;
    private final MeterRegistry meters;

    public TransferService(AccountRepository accounts, TransferRepository transfers,
                           LedgerEntryRepository ledgerEntries, AuditEventRepository auditEvents,
                           OutboxEventRepository outboxEvents, MeterRegistry meters) {
        this.accounts = accounts;
        this.transfers = transfers;
        this.ledgerEntries = ledgerEntries;
        this.auditEvents = auditEvents;
        this.outboxEvents = outboxEvents;
        this.meters = meters;
    }

    @Transactional
    public TransferResponse transfer(TransferRequest request, String idempotencyKey) {
        if (idempotencyKey == null || idempotencyKey.isBlank() || idempotencyKey.length() > 128) {
            throw new BankingException.InvalidOperation("A valid Idempotency-Key header (1-128 characters) is required");
        }
        if (request.sourceAccountId().equals(request.destinationAccountId())) {
            throw new BankingException.InvalidOperation("Source and destination accounts must be different");
        }

        BigDecimal amount;
        try {
            amount = request.amount().setScale(2, RoundingMode.UNNECESSARY);
        } catch (ArithmeticException exception) {
            throw new BankingException.InvalidOperation("Amount cannot have more than two decimal places");
        }
        if (amount.signum() <= 0) {
            throw new BankingException.InvalidOperation("Transfer amount must be positive");
        }

        Transfer prior = transfers.findByIdempotencyKey(idempotencyKey).orElse(null);
        if (prior != null) {
            return replayOrReject(prior, request, amount);
        }

        // Acquire account locks in deterministic UUID order to reduce deadlock risk.
        List<UUID> lockOrder = List.of(request.sourceAccountId(), request.destinationAccountId())
                .stream().sorted().toList();
        Account first = accounts.findByIdForUpdate(lockOrder.get(0))
                .orElseThrow(() -> new BankingException.NotFound("Account not found: " + lockOrder.get(0)));
        Account second = accounts.findByIdForUpdate(lockOrder.get(1))
                .orElseThrow(() -> new BankingException.NotFound("Account not found: " + lockOrder.get(1)));

        Account source = first.getId().equals(request.sourceAccountId()) ? first : second;
        Account destination = first.getId().equals(request.destinationAccountId()) ? first : second;

        // Re-check after taking locks: repeated requests from the same source are serialized.
        prior = transfers.findByIdempotencyKey(idempotencyKey).orElse(null);
        if (prior != null) {
            return replayOrReject(prior, request, amount);
        }

        if (source.getStatus() != Account.Status.ACTIVE || destination.getStatus() != Account.Status.ACTIVE) {
            throw new BankingException.InvalidOperation("Both accounts must be ACTIVE");
        }
        if (!source.getCurrencyCode().equals(destination.getCurrencyCode())
                || !source.getCurrencyCode().equals(request.currencyCode())) {
            throw new BankingException.InvalidOperation("Cross-currency transfers are not supported");
        }
        if (source.getAvailableBalance().compareTo(amount) < 0) {
            meters.counter("bankcore.transfers.rejected", "reason", "insufficient_funds").increment();
            throw new BankingException.InsufficientFunds("Available balance is lower than the requested amount");
        }

        source.debit(amount);
        destination.credit(amount);
        Transfer transfer = new Transfer(
                idempotencyKey, source.getId(), destination.getId(), amount,
                request.currencyCode(), request.reference()
        );
        try {
            transfers.saveAndFlush(transfer);
        } catch (DataIntegrityViolationException exception) {
            throw new BankingException.Conflict("Idempotency key has already been used");
        }

        ledgerEntries.saveAll(List.of(
                new LedgerEntry(transfer.getId(), source.getId(), LedgerEntry.EntryType.DEBIT,
                        amount, request.currencyCode()),
                new LedgerEntry(transfer.getId(), destination.getId(), LedgerEntry.EntryType.CREDIT,
                        amount, request.currencyCode())
        ));

        auditEvents.save(new AuditEvent(
                "service-client", "TRANSFER_POSTED", "TRANSFER", transfer.getId().toString(),
                "{\"sourceAccountId\":\"" + source.getId() + "\",\"destinationAccountId\":\"" +
                        destination.getId() + "\",\"amount\":\"" + amount.toPlainString() +
                        "\",\"currency\":\"" + request.currencyCode() + "\"}"
        ));
        outboxEvents.save(new OutboxEvent(
                "TRANSFER", transfer.getId().toString(), "bankcore.transfer.posted",
                "{\"transferId\":\"" + transfer.getId() + "\",\"sourceAccountId\":\"" +
                        source.getId() + "\",\"destinationAccountId\":\"" + destination.getId() +
                        "\",\"amount\":\"" + amount.toPlainString() + "\",\"currency\":\"" +
                        request.currencyCode() + "\"}"
        ));

        meters.counter("bankcore.transfers.posted").increment();
        return response(transfer);
    }

    @Transactional(readOnly = true)
    public TransferResponse getTransfer(UUID id) {
        Transfer transfer = transfers.findById(id)
                .orElseThrow(() -> new BankingException.NotFound("Transfer not found: " + id));
        return response(transfer);
    }

    private TransferResponse replayOrReject(Transfer existing, TransferRequest request, BigDecimal amount) {
        boolean sameRequest = existing.getSourceAccountId().equals(request.sourceAccountId())
                && existing.getDestinationAccountId().equals(request.destinationAccountId())
                && existing.getAmount().compareTo(amount) == 0
                && existing.getCurrencyCode().equals(request.currencyCode());
        if (!sameRequest) {
            throw new BankingException.Conflict("Idempotency key was already used with a different request");
        }
        meters.counter("bankcore.transfers.idempotent_replays").increment();
        return response(existing);
    }

    private TransferResponse response(Transfer transfer) {
        int postings = ledgerEntries.findByTransferId(transfer.getId()).size();
        return new TransferResponse(
                transfer.getId(), transfer.getIdempotencyKey(), transfer.getSourceAccountId(),
                transfer.getDestinationAccountId(), transfer.getAmount(), transfer.getCurrencyCode(),
                transfer.getStatus(), transfer.getReference(), transfer.getCreatedAt(), postings
        );
    }
}

package dev.kavyanjali.bankcore.api;

import dev.kavyanjali.bankcore.api.ApiModels.*;
import dev.kavyanjali.bankcore.domain.OutboxEvent;
import dev.kavyanjali.bankcore.repository.OutboxEventRepository;
import dev.kavyanjali.bankcore.service.AccountService;
import dev.kavyanjali.bankcore.service.ReconciliationService;
import dev.kavyanjali.bankcore.service.TransferService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1")
public class BankingController {
    private final AccountService accountService;
    private final TransferService transferService;
    private final ReconciliationService reconciliationService;
    private final OutboxEventRepository outboxEvents;

    public BankingController(AccountService accountService, TransferService transferService,
                             ReconciliationService reconciliationService, OutboxEventRepository outboxEvents) {
        this.accountService = accountService;
        this.transferService = transferService;
        this.reconciliationService = reconciliationService;
        this.outboxEvents = outboxEvents;
    }

    @PostMapping("/accounts")
    @ResponseStatus(HttpStatus.CREATED)
    public AccountResponse createAccount(@Valid @RequestBody CreateAccountRequest request) {
        return accountService.createAccount(request);
    }

    @GetMapping("/accounts/{accountId}")
    public AccountResponse getAccount(@PathVariable UUID accountId) {
        return accountService.getAccount(accountId);
    }

    @GetMapping("/accounts/{accountId}/statement")
    public List<LedgerEntryResponse> getStatement(@PathVariable UUID accountId) {
        return accountService.getStatement(accountId);
    }

    @PostMapping("/transfers")
    @ResponseStatus(HttpStatus.CREATED)
    public TransferResponse transfer(
            @RequestHeader("Idempotency-Key") String idempotencyKey,
            @Valid @RequestBody TransferRequest request) {
        return transferService.transfer(request, idempotencyKey);
    }

    @GetMapping("/transfers/{transferId}")
    public TransferResponse getTransfer(@PathVariable UUID transferId) {
        return transferService.getTransfer(transferId);
    }

    @PostMapping("/admin/reconciliation")
    public ReconciliationResponse reconcile() {
        return reconciliationService.reconcile();
    }

    @GetMapping("/admin/outbox")
    public List<OutboxResponse> pendingOutbox() {
        return outboxEvents.findTop100ByDeliveryStatusOrderByCreatedAtAsc(OutboxEvent.DeliveryStatus.PENDING)
                .stream()
                .map(event -> new OutboxResponse(
                        event.getId(), event.getAggregateType(), event.getAggregateId(),
                        event.getEventType(), event.getPayloadJson(),
                        event.getDeliveryStatus().name(), event.getCreatedAt()))
                .toList();
    }
}

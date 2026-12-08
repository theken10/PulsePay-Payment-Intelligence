package dev.kavyanjali.bankcore.service;

import dev.kavyanjali.bankcore.api.ApiModels.AccountResponse;
import dev.kavyanjali.bankcore.api.ApiModels.CreateAccountRequest;
import dev.kavyanjali.bankcore.api.ApiModels.LedgerEntryResponse;
import dev.kavyanjali.bankcore.domain.Account;
import dev.kavyanjali.bankcore.domain.AuditEvent;
import dev.kavyanjali.bankcore.repository.AccountRepository;
import dev.kavyanjali.bankcore.repository.AuditEventRepository;
import dev.kavyanjali.bankcore.repository.LedgerEntryRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;
import java.util.UUID;

@Service
public class AccountService {
    private final AccountRepository accounts;
    private final AuditEventRepository auditEvents;
    private final LedgerEntryRepository ledgerEntries;

    public AccountService(AccountRepository accounts, AuditEventRepository auditEvents,
                          LedgerEntryRepository ledgerEntries) {
        this.accounts = accounts;
        this.auditEvents = auditEvents;
        this.ledgerEntries = ledgerEntries;
    }

    @Transactional
    public AccountResponse createAccount(CreateAccountRequest request) {
        BigDecimal openingBalance = request.openingBalance().setScale(2, RoundingMode.UNNECESSARY);
        Account account = new Account(
                request.ownerReference().trim(),
                request.displayName().trim(),
                request.currencyCode(),
                openingBalance
        );
        accounts.saveAndFlush(account);
        auditEvents.save(new AuditEvent(
                request.ownerReference(), "ACCOUNT_OPENED", "ACCOUNT",
                account.getId().toString(),
                "{\"accountNumber\":\"" + account.getAccountNumber() + "\",\"currency\":\"" +
                        account.getCurrencyCode() + "\"}"
        ));
        return response(account);
    }

    @Transactional(readOnly = true)
    public AccountResponse getAccount(UUID id) {
        return response(accounts.findById(id)
                .orElseThrow(() -> new BankingException.NotFound("Account not found: " + id)));
    }

    @Transactional(readOnly = true)
    public List<LedgerEntryResponse> getStatement(UUID accountId) {
        if (!accounts.existsById(accountId)) {
            throw new BankingException.NotFound("Account not found: " + accountId);
        }
        return ledgerEntries.findTop100ByAccountIdOrderByCreatedAtDesc(accountId).stream()
                .map(entry -> new LedgerEntryResponse(
                        entry.getId(), entry.getTransferId(), entry.getEntryType().name(),
                        entry.getAmount(), entry.getCurrencyCode(), entry.getCreatedAt()))
                .toList();
    }

    private AccountResponse response(Account account) {
        return new AccountResponse(
                account.getId(), account.getAccountNumber(), account.getOwnerReference(),
                account.getDisplayName(), account.getCurrencyCode(), account.getOpeningBalance(),
                account.getAvailableBalance(), account.getStatus().name(), account.getCreatedAt()
        );
    }
}

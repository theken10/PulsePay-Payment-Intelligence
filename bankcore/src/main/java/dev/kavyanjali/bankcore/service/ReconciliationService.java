package dev.kavyanjali.bankcore.service;

import dev.kavyanjali.bankcore.api.ApiModels.ReconciliationItem;
import dev.kavyanjali.bankcore.api.ApiModels.ReconciliationResponse;
import dev.kavyanjali.bankcore.domain.Account;
import dev.kavyanjali.bankcore.domain.LedgerEntry;
import dev.kavyanjali.bankcore.repository.AccountRepository;
import dev.kavyanjali.bankcore.repository.LedgerEntryRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

@Service
public class ReconciliationService {
    private final AccountRepository accounts;
    private final LedgerEntryRepository entries;

    public ReconciliationService(AccountRepository accounts, LedgerEntryRepository entries) {
        this.accounts = accounts;
        this.entries = entries;
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public ReconciliationResponse reconcile() {
        List<ReconciliationItem> results = new ArrayList<>();
        for (Account account : accounts.findAll()) {
            List<LedgerEntry> accountEntries = entries.findByAccountId(account.getId());
            BigDecimal credits = accountEntries.stream()
                    .filter(e -> e.getEntryType() == LedgerEntry.EntryType.CREDIT)
                    .map(LedgerEntry::getAmount).reduce(BigDecimal.ZERO, BigDecimal::add);
            BigDecimal debits = accountEntries.stream()
                    .filter(e -> e.getEntryType() == LedgerEntry.EntryType.DEBIT)
                    .map(LedgerEntry::getAmount).reduce(BigDecimal.ZERO, BigDecimal::add);
            BigDecimal ledgerBalance = account.getOpeningBalance().add(credits).subtract(debits);
            boolean balanced = ledgerBalance.compareTo(account.getAvailableBalance()) == 0;
            results.add(new ReconciliationItem(
                    account.getId(), account.getAvailableBalance(), ledgerBalance,
                    balanced, accountEntries.size()
            ));
        }
        long discrepancies = results.stream().filter(item -> !item.balanced()).count();
        return new ReconciliationResponse(
                discrepancies == 0, results.size(), (int) discrepancies, Instant.now(), List.copyOf(results)
        );
    }
}

package dev.kavyanjali.bankcore.repository;

import dev.kavyanjali.bankcore.domain.LedgerEntry;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;
import java.util.UUID;

public interface LedgerEntryRepository extends JpaRepository<LedgerEntry, UUID> {
    List<LedgerEntry> findTop100ByAccountIdOrderByCreatedAtDesc(UUID accountId);
    List<LedgerEntry> findByAccountId(UUID accountId);
    List<LedgerEntry> findByTransferId(UUID transferId);
}

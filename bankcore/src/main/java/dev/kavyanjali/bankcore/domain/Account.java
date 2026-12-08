package dev.kavyanjali.bankcore.domain;

import jakarta.persistence.*;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "accounts")
public class Account {
    public enum Status { ACTIVE, FROZEN, CLOSED }

    @Id
    private UUID id;

    @Column(name = "account_number", nullable = false, unique = true, length = 32)
    private String accountNumber;

    @Column(name = "owner_reference", nullable = false, length = 64)
    private String ownerReference;

    @Column(name = "display_name", nullable = false, length = 100)
    private String displayName;

    @Column(name = "currency_code", nullable = false, length = 3)
    private String currencyCode;

    @Column(name = "opening_balance", nullable = false, precision = 19, scale = 2)
    private BigDecimal openingBalance;

    @Column(name = "available_balance", nullable = false, precision = 19, scale = 2)
    private BigDecimal availableBalance;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 16)
    private Status status;

    @Version
    private long version;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    protected Account() { }

    public Account(String ownerReference, String displayName, String currencyCode, BigDecimal openingBalance) {
        this.id = UUID.randomUUID();
        this.accountNumber = "BC-" + UUID.randomUUID().toString().replace("-", "").substring(0, 16).toUpperCase();
        this.ownerReference = ownerReference;
        this.displayName = displayName;
        this.currencyCode = currencyCode;
        this.openingBalance = openingBalance;
        this.availableBalance = openingBalance;
        this.status = Status.ACTIVE;
        this.createdAt = Instant.now();
    }

    public void debit(BigDecimal amount) {
        if (availableBalance.compareTo(amount) < 0) {
            throw new IllegalStateException("Insufficient funds");
        }
        availableBalance = availableBalance.subtract(amount);
    }

    public void credit(BigDecimal amount) {
        availableBalance = availableBalance.add(amount);
    }

    public UUID getId() { return id; }
    public String getAccountNumber() { return accountNumber; }
    public String getOwnerReference() { return ownerReference; }
    public String getDisplayName() { return displayName; }
    public String getCurrencyCode() { return currencyCode; }
    public BigDecimal getOpeningBalance() { return openingBalance; }
    public BigDecimal getAvailableBalance() { return availableBalance; }
    public Status getStatus() { return status; }
    public long getVersion() { return version; }
    public Instant getCreatedAt() { return createdAt; }
}

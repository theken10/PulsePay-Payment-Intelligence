package dev.kavyanjali.bankcore;

import dev.kavyanjali.bankcore.api.ApiModels.CreateAccountRequest;
import dev.kavyanjali.bankcore.api.ApiModels.TransferRequest;
import dev.kavyanjali.bankcore.api.ApiModels.AccountResponse;
import dev.kavyanjali.bankcore.api.ApiModels.TransferResponse;
import dev.kavyanjali.bankcore.repository.AccountRepository;
import dev.kavyanjali.bankcore.repository.AuditEventRepository;
import dev.kavyanjali.bankcore.repository.LedgerEntryRepository;
import dev.kavyanjali.bankcore.repository.OutboxEventRepository;
import dev.kavyanjali.bankcore.repository.TransferRepository;
import dev.kavyanjali.bankcore.service.AccountService;
import dev.kavyanjali.bankcore.service.BankingException;
import dev.kavyanjali.bankcore.service.ReconciliationService;
import dev.kavyanjali.bankcore.service.TransferService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import java.math.BigDecimal;
import java.util.List;
import java.util.concurrent.CompletableFuture;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = "bankcore.security.api-key=test-secret")
class BankingFlowIntegrationTest {
    @Autowired AccountService accountService;
    @Autowired TransferService transferService;
    @Autowired ReconciliationService reconciliationService;
    @Autowired AccountRepository accounts;
    @Autowired TransferRepository transfers;
    @Autowired LedgerEntryRepository ledgerEntries;
    @Autowired AuditEventRepository auditEvents;
    @Autowired OutboxEventRepository outboxEvents;
    @Autowired MockMvc mockMvc;

    @BeforeEach
    void cleanDatabase() {
        outboxEvents.deleteAll();
        auditEvents.deleteAll();
        ledgerEntries.deleteAll();
        transfers.deleteAll();
        accounts.deleteAll();
    }

    @Test
    void transferPostsBalancedLedgerEntriesAndUpdatesBothBalances() {
        AccountResponse alice = account("alice", "100.00");
        AccountResponse bob = account("bob", "10.00");

        TransferResponse result = transferService.transfer(
                request(alice, bob, "25.50"), "transfer-001");

        assertEquals("POSTED", result.status());
        assertEquals(2, result.ledgerPostingCount());
        assertEquals(0, new BigDecimal("74.50").compareTo(
                accountService.getAccount(alice.id()).availableBalance()));
        assertEquals(0, new BigDecimal("35.50").compareTo(
                accountService.getAccount(bob.id()).availableBalance()));

        var ledger = ledgerEntries.findByTransferId(result.id());
        assertEquals(2, ledger.size());
        assertEquals(1, ledger.stream().filter(e -> e.getEntryType().name().equals("DEBIT")).count());
        assertEquals(1, ledger.stream().filter(e -> e.getEntryType().name().equals("CREDIT")).count());
        assertTrue(reconciliationService.reconcile().balanced());
        assertEquals(1, outboxEvents.count());
        assertEquals(3, auditEvents.count()); // two account openings plus one posted transfer
    }

    @Test
    void idempotentReplayDoesNotPostTheTransferTwice() {
        AccountResponse alice = account("alice", "100.00");
        AccountResponse bob = account("bob", "0.00");
        TransferRequest request = request(alice, bob, "20.00");

        TransferResponse first = transferService.transfer(request, "same-request-key");
        TransferResponse replay = transferService.transfer(request, "same-request-key");

        assertEquals(first.id(), replay.id());
        assertEquals(1, transfers.count());
        assertEquals(2, ledgerEntries.count());
        assertEquals(0, new BigDecimal("80.00").compareTo(
                accountService.getAccount(alice.id()).availableBalance()));
    }

    @Test
    void idempotencyKeyCannotBeReusedWithDifferentPayload() {
        AccountResponse alice = account("alice", "100.00");
        AccountResponse bob = account("bob", "0.00");
        AccountResponse carol = account("carol", "0.00");
        transferService.transfer(request(alice, bob, "20.00"), "key-reused");

        assertThrows(BankingException.Conflict.class,
                () -> transferService.transfer(request(alice, carol, "20.00"), "key-reused"));
        assertEquals(1, transfers.count());
        assertEquals(2, ledgerEntries.count());
    }

    @Test
    void insufficientFundsRollsBackEveryWrite() {
        AccountResponse alice = account("alice", "10.00");
        AccountResponse bob = account("bob", "0.00");

        assertThrows(BankingException.InsufficientFunds.class,
                () -> transferService.transfer(request(alice, bob, "15.00"), "too-large"));
        assertEquals(0, transfers.count());
        assertEquals(0, ledgerEntries.count());
        assertEquals(0, outboxEvents.count());
        assertEquals(0, new BigDecimal("10.00").compareTo(
                accountService.getAccount(alice.id()).availableBalance()));
    }

    @Test
    void concurrentTransfersCannotOverdrawTheSourceAccount() {
        AccountResponse alice = account("alice", "100.00");
        AccountResponse bob = account("bob", "0.00");
        AccountResponse carol = account("carol", "0.00");

        CompletableFuture<Boolean> first = CompletableFuture.supplyAsync(() ->
                executeTransfer(request(alice, bob, "80.00"), "parallel-1"));
        CompletableFuture<Boolean> second = CompletableFuture.supplyAsync(() ->
                executeTransfer(request(alice, carol, "80.00"), "parallel-2"));

        List<Boolean> outcomes = List.of(first.join(), second.join());
        assertEquals(1, outcomes.stream().filter(Boolean::booleanValue).count());
        assertEquals(1, outcomes.stream().filter(value -> !value).count());
        assertEquals(0, new BigDecimal("20.00").compareTo(
                accountService.getAccount(alice.id()).availableBalance()));
        assertTrue(reconciliationService.reconcile().balanced());
    }

    @Test
    void apiRequiresServiceKeyButHealthEndpointIsPublic() throws Exception {
        mockMvc.perform(get("/api/v1/admin/outbox")).andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/v1/admin/outbox").header("X-API-Key", "test-secret"))
                .andExpect(status().isOk());
        mockMvc.perform(get("/actuator/health")).andExpect(status().isOk());
    }

    private boolean executeTransfer(TransferRequest request, String key) {
        try {
            transferService.transfer(request, key);
            return true;
        } catch (BankingException.InsufficientFunds exception) {
            return false;
        }
    }

    private AccountResponse account(String owner, String openingBalance) {
        return accountService.createAccount(new CreateAccountRequest(
                owner, owner + " account", "EUR", new BigDecimal(openingBalance)));
    }

    private TransferRequest request(AccountResponse source, AccountResponse destination, String amount) {
        return new TransferRequest(source.id(), destination.id(), new BigDecimal(amount), "EUR", "integration-test");
    }
}

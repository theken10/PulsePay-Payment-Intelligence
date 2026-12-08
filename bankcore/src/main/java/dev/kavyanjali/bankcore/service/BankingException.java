package dev.kavyanjali.bankcore.service;

public class BankingException extends RuntimeException {
    public BankingException(String message) { super(message); }

    public static final class NotFound extends BankingException {
        public NotFound(String message) { super(message); }
    }

    public static final class Conflict extends BankingException {
        public Conflict(String message) { super(message); }
    }

    public static final class InsufficientFunds extends BankingException {
        public InsufficientFunds(String message) { super(message); }
    }

    public static final class InvalidOperation extends BankingException {
        public InvalidOperation(String message) { super(message); }
    }
}

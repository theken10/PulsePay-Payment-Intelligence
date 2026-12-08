package dev.kavyanjali.bankcore.repository;

import dev.kavyanjali.bankcore.domain.OutboxEvent;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;
import java.util.UUID;

public interface OutboxEventRepository extends JpaRepository<OutboxEvent, UUID> {
    List<OutboxEvent> findTop100ByDeliveryStatusOrderByCreatedAtAsc(OutboxEvent.DeliveryStatus status);
}

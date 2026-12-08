package dev.kavyanjali.bankcore.domain;

import jakarta.persistence.*;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "outbox_events")
public class OutboxEvent {
    public enum DeliveryStatus { PENDING, PUBLISHED }

    @Id private UUID id;
    @Column(name = "aggregate_type", nullable = false, length = 40) private String aggregateType;
    @Column(name = "aggregate_id", nullable = false, length = 64) private String aggregateId;
    @Column(name = "event_type", nullable = false, length = 80) private String eventType;
    @Column(name = "payload_json", nullable = false, columnDefinition = "TEXT") private String payloadJson;
    @Enumerated(EnumType.STRING)
    @Column(name = "delivery_status", nullable = false, length = 16) private DeliveryStatus deliveryStatus;
    @Column(name = "created_at", nullable = false) private Instant createdAt;
    @Column(name = "published_at") private Instant publishedAt;

    protected OutboxEvent() { }

    public OutboxEvent(String aggregateType, String aggregateId, String eventType, String payloadJson) {
        this.id = UUID.randomUUID();
        this.aggregateType = aggregateType;
        this.aggregateId = aggregateId;
        this.eventType = eventType;
        this.payloadJson = payloadJson;
        this.deliveryStatus = DeliveryStatus.PENDING;
        this.createdAt = Instant.now();
    }

    public UUID getId() { return id; }
    public String getAggregateType() { return aggregateType; }
    public String getAggregateId() { return aggregateId; }
    public String getEventType() { return eventType; }
    public String getPayloadJson() { return payloadJson; }
    public DeliveryStatus getDeliveryStatus() { return deliveryStatus; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getPublishedAt() { return publishedAt; }
}

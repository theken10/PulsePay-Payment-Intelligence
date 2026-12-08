package dev.kavyanjali.bankcore.domain;

import jakarta.persistence.*;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "audit_events")
public class AuditEvent {
    @Id private UUID id;
    @Column(name = "actor_reference", nullable = false, length = 64) private String actorReference;
    @Column(nullable = false, length = 64) private String action;
    @Column(name = "entity_type", nullable = false, length = 32) private String entityType;
    @Column(name = "entity_id", nullable = false, length = 64) private String entityId;
    @Column(nullable = false, columnDefinition = "TEXT") private String details;
    @Column(name = "created_at", nullable = false) private Instant createdAt;

    protected AuditEvent() { }

    public AuditEvent(String actorReference, String action, String entityType, String entityId, String details) {
        this.id = UUID.randomUUID();
        this.actorReference = actorReference;
        this.action = action;
        this.entityType = entityType;
        this.entityId = entityId;
        this.details = details;
        this.createdAt = Instant.now();
    }
}

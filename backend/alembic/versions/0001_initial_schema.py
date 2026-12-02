"""Initial MemoryMesh bitemporal conflict-aware schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-02 15:15:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("user_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("username", sa.String(100), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="user"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'reviewer', 'admin')", name="ck_users_role"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_username", "users", ["username"])

    op.create_table(
        "entities",
        sa.Column("entity_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("canonical_name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False, server_default="unknown"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "normalized_name", "entity_type", name="uq_entities_owner_norm_type"),
    )
    op.create_index("ix_entities_owner_id", "entities", ["owner_id"])
    op.create_index("ix_entities_canonical_name", "entities", ["canonical_name"])
    op.create_index("ix_entities_normalized_name", "entities", ["normalized_name"])
    op.create_index("ix_entities_entity_type", "entities", ["entity_type"])
    op.create_index("ix_entities_owner_norm", "entities", ["owner_id", "normalized_name"])

    op.create_table(
        "entity_aliases",
        sa.Column("alias_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), sa.ForeignKey("entities.entity_id", ondelete="CASCADE"), nullable=False),
        sa.Column("alias_name", sa.String(255), nullable=False),
        sa.Column("normalized_alias", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "entity_id", "normalized_alias", name="uq_alias_owner_entity_norm"),
    )
    op.create_index("ix_entity_aliases_owner_id", "entity_aliases", ["owner_id"])
    op.create_index("ix_entity_aliases_entity_id", "entity_aliases", ["entity_id"])
    op.create_index("ix_entity_aliases_normalized_alias", "entity_aliases", ["normalized_alias"])

    op.create_table(
        "sources",
        sa.Column("source_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_type", sa.String(64), nullable=False, server_default="user"),
        sa.Column("source_reference", sa.String(512), nullable=True),
        sa.Column("original_content", sa.Text(), nullable=False),
        sa.Column("source_reliability", sa.Float(), nullable=False, server_default="0.75"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source_reliability >= 0.0 AND source_reliability <= 1.0", name="ck_sources_reliability_range"),
    )
    op.create_index("ix_sources_owner_id", "sources", ["owner_id"])
    op.create_index("ix_sources_source_type", "sources", ["source_type"])

    op.create_table(
        "claims",
        sa.Column("claim_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject_id", sa.Uuid(as_uuid=True), sa.ForeignKey("entities.entity_id", ondelete="CASCADE"), nullable=False),
        sa.Column("predicate", sa.String(128), nullable=False),
        sa.Column("object_value", sa.Text(), nullable=False),
        sa.Column("normalized_object", sa.String(512), nullable=False),
        sa.Column("object_entity_id", sa.Uuid(as_uuid=True), sa.ForeignKey("entities.entity_id", ondelete="SET NULL"), nullable=True),
        sa.Column("context", json_type(), nullable=False),
        sa.Column("context_key", sa.String(512), nullable=False, server_default="{}"),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("extraction_confidence", sa.Float(), nullable=False, server_default="0.85"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.8"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="unverified"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("decision", sa.String(32), nullable=False, server_default="ADD"),
        sa.Column("decision_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_id", sa.Uuid(as_uuid=True), sa.ForeignKey("sources.source_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supersedes_claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.claim_id", ondelete="SET NULL"), nullable=True),
        sa.Column("search_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="ck_claims_confidence_range"),
        sa.CheckConstraint("extraction_confidence >= 0.0 AND extraction_confidence <= 1.0", name="ck_claims_extraction_conf_range"),
        sa.CheckConstraint("status IN ('active', 'superseded', 'historical', 'flagged', 'rejected')", name="ck_claims_status"),
        sa.CheckConstraint("decision IN ('ADD', 'UPDATE', 'SUPERSEDE', 'COEXIST', 'REJECT', 'FLAG')", name="ck_claims_decision"),
    )
    op.create_index("ix_claims_owner_id", "claims", ["owner_id"])
    op.create_index("ix_claims_subject_id", "claims", ["subject_id"])
    op.create_index("ix_claims_predicate", "claims", ["predicate"])
    op.create_index("ix_claims_normalized_object", "claims", ["normalized_object"])
    op.create_index("ix_claims_object_entity_id", "claims", ["object_entity_id"])
    op.create_index("ix_claims_context_key", "claims", ["context_key"])
    op.create_index("ix_claims_valid_from", "claims", ["valid_from"])
    op.create_index("ix_claims_valid_to", "claims", ["valid_to"])
    op.create_index("ix_claims_recorded_at", "claims", ["recorded_at"])
    op.create_index("ix_claims_invalidated_at", "claims", ["invalidated_at"])
    op.create_index("ix_claims_status", "claims", ["status"])
    op.create_index("ix_claims_source_id", "claims", ["source_id"])
    op.create_index("ix_claims_created_at", "claims", ["created_at"])
    op.create_index("ix_claims_owner_subj_pred", "claims", ["owner_id", "subject_id", "predicate"])
    op.create_index("ix_claims_bitemporal", "claims", ["owner_id", "valid_from", "valid_to", "recorded_at", "invalidated_at"])

    # PostgreSQL full-text search index when running on PostgreSQL
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE INDEX ix_claims_search_fts ON claims USING gin (to_tsvector('english', search_text))")

    op.create_table(
        "conflicts",
        sa.Column("conflict_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_a", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.claim_id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_b", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.claim_id", ondelete="CASCADE"), nullable=False),
        sa.Column("conflict_type", sa.String(64), nullable=False),
        sa.Column("resolution_status", sa.String(64), nullable=False, server_default="unresolved"),
        sa.Column("resolution_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("resolved_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_conflicts_owner_id", "conflicts", ["owner_id"])
    op.create_index("ix_conflicts_claim_a", "conflicts", ["claim_a"])
    op.create_index("ix_conflicts_claim_b", "conflicts", ["claim_b"])
    op.create_index("ix_conflicts_resolution_status", "conflicts", ["resolution_status"])
    op.create_index("ix_conflicts_created_at", "conflicts", ["created_at"])

    op.create_table(
        "memory_relationships",
        sa.Column("relationship_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_entity", sa.Uuid(as_uuid=True), sa.ForeignKey("entities.entity_id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_entity", sa.Uuid(as_uuid=True), sa.ForeignKey("entities.entity_id", ondelete="CASCADE"), nullable=False),
        sa.Column("relationship_type", sa.String(128), nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.claim_id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "source_entity", "target_entity", "relationship_type", "claim_id", name="uq_mem_rel_unique_edge"),
    )
    op.create_index("ix_memory_relationships_owner_id", "memory_relationships", ["owner_id"])
    op.create_index("ix_memory_relationships_source_entity", "memory_relationships", ["source_entity"])
    op.create_index("ix_memory_relationships_target_entity", "memory_relationships", ["target_entity"])
    op.create_index("ix_memory_relationships_relationship_type", "memory_relationships", ["relationship_type"])
    op.create_index("ix_memory_relationships_claim_id", "memory_relationships", ["claim_id"])

    op.create_table(
        "memory_events",
        sa.Column("event_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.claim_id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("previous_state", json_type(), nullable=True),
        sa.Column("new_state", json_type(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_memory_events_owner_id", "memory_events", ["owner_id"])
    op.create_index("ix_memory_events_claim_id", "memory_events", ["claim_id"])
    op.create_index("ix_memory_events_event_type", "memory_events", ["event_type"])
    op.create_index("ix_memory_events_timestamp", "memory_events", ["timestamp"])

    op.create_table(
        "audit_logs",
        sa.Column("log_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.String(128), nullable=True),
        sa.Column("metadata", json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_resource_type", "audit_logs", ["resource_type"])
    op.create_index("ix_audit_logs_resource_id", "audit_logs", ["resource_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "operation_metrics",
        sa.Column("metric_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("operation_type", sa.String(32), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("llm_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_operation_metrics_owner_id", "operation_metrics", ["owner_id"])
    op.create_index("ix_operation_metrics_operation_type", "operation_metrics", ["operation_type"])
    op.create_index("ix_operation_metrics_created_at", "operation_metrics", ["created_at"])


def downgrade() -> None:
    op.drop_table("operation_metrics")
    op.drop_table("audit_logs")
    op.drop_table("memory_events")
    op.drop_table("memory_relationships")
    op.drop_table("conflicts")
    op.drop_table("claims")
    op.drop_table("sources")
    op.drop_table("entity_aliases")
    op.drop_table("entities")
    op.drop_table("users")

"""support tickets, provider slots, system settings, audit log

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15 08:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.database.base

revision: str = "0002"
down_revision: str = "0001"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "support_tickets",
        sa.Column("tracking_code", sa.String(length=24), nullable=False),
        sa.Column("business_id", sa.String(length=32), nullable=False),
        sa.Column("customer_id", sa.String(length=32), nullable=True),
        sa.Column("conversation_id", sa.String(length=32), nullable=True),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("priority", sa.String(length=12), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("assigned_agent_id", sa.String(length=32), nullable=True),
        sa.Column("first_responded_at", app.database.base.UTCDateTime(), nullable=True),
        sa.Column("resolved_at", app.database.base.UTCDateTime(), nullable=True),
        sa.Column("closed_at", app.database.base.UTCDateTime(), nullable=True),
        sa.Column("created_via", sa.String(length=20), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("created_at", app.database.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", app.database.base.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assigned_agent_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tracking_code", name="uq_support_tickets_tracking"),
    )
    op.create_index("ix_support_tickets_business_status", "support_tickets", ["business_id", "status"])
    op.create_index("ix_support_tickets_business_priority", "support_tickets", ["business_id", "priority"])
    op.create_index("ix_support_tickets_business_created", "support_tickets", ["business_id", "created_at"])
    op.create_index("ix_support_tickets_assigned", "support_tickets", ["assigned_agent_id"])
    op.create_index("ix_support_tickets_customer_id", "support_tickets", ["customer_id"])
    op.create_index("ix_support_tickets_conversation_id", "support_tickets", ["conversation_id"])
    op.create_index("ix_support_tickets_business_id", "support_tickets", ["business_id"])

    op.create_table(
        "support_messages",
        sa.Column("ticket_id", sa.String(length=32), nullable=False),
        sa.Column("author_type", sa.String(length=12), nullable=False),
        sa.Column("author_id", sa.String(length=64), nullable=True),
        sa.Column("author_name", sa.String(length=120), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_internal_note", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("created_at", app.database.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", app.database.base.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["support_tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_support_messages_ticket", "support_messages", ["ticket_id"])

    op.create_table(
        "ai_provider_configurations",
        sa.Column("slot", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=True),
        sa.Column("encrypted_api_key", sa.Text(), nullable=True),
        sa.Column("masked_preview", sa.String(length=40), nullable=True),
        sa.Column("key_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=False),
        sa.Column("base_url", sa.String(length=200), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("health_status", sa.String(length=20), nullable=False),
        sa.Column("last_success_at", app.database.base.UTCDateTime(), nullable=True),
        sa.Column("last_error_at", app.database.base.UTCDateTime(), nullable=True),
        sa.Column("last_error_code", sa.String(length=60), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("cooldown_until", app.database.base.UTCDateTime(), nullable=True),
        sa.Column("total_requests", sa.Integer(), nullable=False),
        sa.Column("total_failures", sa.Integer(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=True),
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("created_at", app.database.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", app.database.base.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slot", name="uq_ai_provider_slot"),
    )
    op.create_index("ix_ai_provider_config_slot", "ai_provider_configurations", ["slot"])

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("business_id", sa.String(length=32), nullable=True),
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("created_at", app.database.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", app.database.base.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_system_settings_key"),
    )
    op.create_index("ix_system_settings_category", "system_settings", ["category"])
    op.create_index("ix_system_settings_business_id", "system_settings", ["business_id"])

    op.create_table(
        "audit_log",
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=40), nullable=True),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("created_at", app.database.base.UTCDateTime(), nullable=False),
        sa.Column("updated_at", app.database.base.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_log_created", "audit_log", ["created_at"])
    op.create_index("ix_audit_log_action", "audit_log", ["action"])
    op.create_index("ix_audit_log_resource", "audit_log", ["resource_type", "resource_id"])


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("system_settings")
    op.drop_table("ai_provider_configurations")
    op.drop_table("support_messages")
    op.drop_table("support_tickets")

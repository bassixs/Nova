"""Harden usage_ledger for idempotency, conservative reserve, and unknown_outcome."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0002"
down_revision: str | Sequence[str] | None = "20261202_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usage_ledger",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("request_fingerprint", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("max_output_tokens", sa.Integer(), nullable=True),
    )
    op.add_column(
        "usage_ledger",
        sa.Column(
            "overage_rub",
            sa.Numeric(precision=12, scale=4),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("reconciliation_note", sa.Text(), nullable=True),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column(
        "usage_ledger",
        "status",
        existing_type=sa.String(length=16),
        type_=sa.String(length=32),
        existing_nullable=False,
    )
    op.drop_constraint("ck_usage_ledger_usage_status", "usage_ledger", type_="check")
    op.create_check_constraint(
        "ck_usage_ledger_usage_status",
        "usage_ledger",
        "status IN ('reserved', 'settled', 'released', 'unknown_outcome')",
    )
    op.create_check_constraint(
        "ck_usage_ledger_usage_prompt_tokens_non_negative",
        "usage_ledger",
        "prompt_tokens >= 0",
    )
    op.create_check_constraint(
        "ck_usage_ledger_usage_completion_tokens_non_negative",
        "usage_ledger",
        "completion_tokens >= 0",
    )
    op.create_check_constraint(
        "ck_usage_ledger_usage_units_non_negative",
        "usage_ledger",
        "units >= 0",
    )
    op.create_check_constraint(
        "ck_usage_ledger_usage_reserved_cost_non_negative",
        "usage_ledger",
        "reserved_cost_rub >= 0",
    )
    op.create_check_constraint(
        "ck_usage_ledger_usage_actual_cost_non_negative",
        "usage_ledger",
        "actual_cost_rub >= 0",
    )
    op.create_check_constraint(
        "ck_usage_ledger_usage_overage_non_negative",
        "usage_ledger",
        "overage_rub >= 0",
    )
    op.create_check_constraint(
        "ck_usage_ledger_usage_max_output_tokens_positive",
        "usage_ledger",
        "max_output_tokens IS NULL OR max_output_tokens > 0",
    )
    op.create_index(
        "uq_usage_ledger_idempotency",
        "usage_ledger",
        ["workspace_id", "user_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    unknown_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM usage_ledger WHERE status = 'unknown_outcome'")
    ).scalar_one()
    if unknown_count > 0:
        raise RuntimeError(
            "Cannot downgrade migration 20261202_0002 while usage_ledger contains "
            f"{unknown_count} 'unknown_outcome' rows; reconcile them first to preserve "
            "financial history."
        )

    op.drop_index("uq_usage_ledger_idempotency", table_name="usage_ledger")
    op.drop_constraint(
        "ck_usage_ledger_usage_max_output_tokens_positive", "usage_ledger", type_="check"
    )
    op.drop_constraint(
        "ck_usage_ledger_usage_overage_non_negative", "usage_ledger", type_="check"
    )
    op.drop_constraint(
        "ck_usage_ledger_usage_actual_cost_non_negative", "usage_ledger", type_="check"
    )
    op.drop_constraint(
        "ck_usage_ledger_usage_reserved_cost_non_negative", "usage_ledger", type_="check"
    )
    op.drop_constraint("ck_usage_ledger_usage_units_non_negative", "usage_ledger", type_="check")
    op.drop_constraint(
        "ck_usage_ledger_usage_completion_tokens_non_negative",
        "usage_ledger",
        type_="check",
    )
    op.drop_constraint(
        "ck_usage_ledger_usage_prompt_tokens_non_negative", "usage_ledger", type_="check"
    )
    op.drop_constraint("ck_usage_ledger_usage_status", "usage_ledger", type_="check")
    op.create_check_constraint(
        "ck_usage_ledger_usage_status",
        "usage_ledger",
        "status IN ('reserved', 'settled', 'released')",
    )
    op.alter_column(
        "usage_ledger",
        "status",
        existing_type=sa.String(length=32),
        type_=sa.String(length=16),
        existing_nullable=False,
    )
    op.drop_column("usage_ledger", "expires_at")
    op.drop_column("usage_ledger", "reconciliation_note")
    op.drop_column("usage_ledger", "overage_rub")
    op.drop_column("usage_ledger", "max_output_tokens")
    op.drop_column("usage_ledger", "request_fingerprint")
    op.drop_column("usage_ledger", "idempotency_key")

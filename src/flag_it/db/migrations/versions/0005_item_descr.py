"""The item description on the normalized transaction (normalizer version 2).

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

UPGRADE = [
    "ALTER TABLE normalized_transaction ADD COLUMN item_descr text",
    "COMMENT ON COLUMN normalized_transaction.item_descr IS "
    "'What was bought, as received. Often a placeholder such as GENERAL PURCHASE. Empty on rows from normalizer version 1.'",
]

DOWNGRADE = [
    "ALTER TABLE normalized_transaction DROP COLUMN item_descr",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)

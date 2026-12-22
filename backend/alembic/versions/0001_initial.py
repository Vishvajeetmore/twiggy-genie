"""Initial PostgreSQL schema frozen at T001."""
from pathlib import Path

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    schema = Path(__file__).with_name("0001_schema.sql").read_text(encoding="utf-8")
    for statement in schema.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    for table in (
        "order_items", "order_confirmations", "orders", "cart_items", "carts",
        "dishes", "auth_tokens", "restaurants", "users",
    ):
        op.drop_table(table)

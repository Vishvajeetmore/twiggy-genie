"""Add profile, cart and order integrity checks."""
from alembic import op

revision = "0002_commerce_constraints"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users ADD CONSTRAINT ck_user_diet CHECK (diet IN ('veg','jain','eggetarian','nonveg'))")
    op.execute("ALTER TABLE users ADD CONSTRAINT ck_user_budget CHECK (default_budget IS NULL OR default_budget > 0)")
    op.create_unique_constraint("uq_cart_id_user", "carts", ["id", "user_id"])
    op.execute("ALTER TABLE carts ADD CONSTRAINT ck_cart_version CHECK (version > 0)")
    op.execute("ALTER TABLE carts ADD CONSTRAINT ck_cart_status CHECK (status IN ('active','ordered'))")
    op.execute("ALTER TABLE cart_items ADD CONSTRAINT ck_cart_item_quantity CHECK (quantity BETWEEN 1 AND 20)")
    op.create_foreign_key("fk_order_cart_owner", "orders", "carts", ["cart_id", "user_id"], ["id", "user_id"])
    op.execute("ALTER TABLE orders ADD CONSTRAINT ck_order_total CHECK (total >= 0)")
    op.execute("ALTER TABLE order_items ADD CONSTRAINT ck_order_item_values CHECK (quantity > 0 AND unit_price >= 0)")
    op.create_foreign_key("fk_confirmation_cart_owner", "order_confirmations", "carts", ["cart_id", "user_id"], ["id", "user_id"])
    op.execute("ALTER TABLE order_confirmations ADD CONSTRAINT ck_confirmation_cart_version CHECK (cart_version > 0)")
    op.create_index("ix_confirmation_cart_version", "order_confirmations", ["cart_id", "cart_version"])


def downgrade():
    op.drop_index("ix_confirmation_cart_version", table_name="order_confirmations")
    op.drop_constraint("ck_confirmation_cart_version", "order_confirmations")
    op.drop_constraint("fk_confirmation_cart_owner", "order_confirmations")
    op.drop_constraint("ck_order_item_values", "order_items")
    op.drop_constraint("ck_order_total", "orders")
    op.drop_constraint("fk_order_cart_owner", "orders")
    op.drop_constraint("ck_cart_item_quantity", "cart_items")
    op.drop_constraint("ck_cart_status", "carts")
    op.drop_constraint("ck_cart_version", "carts")
    op.drop_constraint("uq_cart_id_user", "carts")
    op.drop_constraint("ck_user_budget", "users")
    op.drop_constraint("ck_user_diet", "users")

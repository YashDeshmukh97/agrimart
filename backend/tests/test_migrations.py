from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_alembic_upgrade_downgrade_and_postgresql_sql_generation(tmp_path: Path):
    db_file = tmp_path / "migration_test.db"
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"

    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_file}")

    # Run upgrade to head
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite+pysqlite:///{db_file}")
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    expected_tables = {
        "alembic_version",
        "users",
        "farmer_profiles",
        "buyer_profiles",
        "mandis",
        "crop_listings",
        "group_pools",
        "group_pool_members",
        "bids",
        "bid_negotiations",
        "orders",
        "order_history",
        "payments",
        "payment_refunds",
        "payment_webhook_events",
        "transporter_profiles",
        "buyer_addresses",
        "deliveries",
        "delivery_history",
        "delivery_proofs",
        "mandi_prices",
        "price_alerts",
        "chat_sessions",
        "chat_messages",
        "notifications",
        "admin_audit_logs",
        "refresh_tokens",
    }
    assert expected_tables.issubset(tables)

    # Downgrade cleanly back to base
    command.downgrade(cfg, "base")

    engine = create_engine(f"sqlite+pysqlite:///{db_file}")
    remaining_tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert remaining_tables == {"alembic_version"} or remaining_tables == set()

    # Re-upgrade cleanly
    command.upgrade(cfg, "head")

    # Verify PostgreSQL offline DDL SQL generation executes cleanly without errors
    pg_cfg = Config(str(alembic_ini))
    pg_cfg.set_main_option(
        "sqlalchemy.url",
        "postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/mandimitra",
    )
    command.upgrade(pg_cfg, "head", sql=True)

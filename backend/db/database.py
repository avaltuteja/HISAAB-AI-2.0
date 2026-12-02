"""SQLAlchemy engine/session configuration; SQLite by default, PostgreSQL compatible."""
import os
from pathlib import Path
from sqlalchemy import event, text, inspect
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "hisaab_v2.sqlite3"
DATABASE_URL = os.getenv("HISAAB_DATABASE_URL", f"sqlite:///{DEFAULT_DB}")
if DATABASE_URL.startswith("sqlite:"):
    DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    pool_pre_ping=True,
)
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Idempotently create current schema and record the applied schema revision."""
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL)"))
        current=connection.scalar(text("SELECT COALESCE(MAX(version), 0) FROM schema_migrations")) or 0
        if current < 1:
            connection.execute(text("INSERT INTO schema_migrations(version) VALUES (1) ON CONFLICT (version) DO NOTHING"))
            current=1
        if current < 2:
            # Additive migration from the first receivables schema; safe to repeat.
            additions={
                "organizations":{"timezone":"VARCHAR(80) NOT NULL DEFAULT 'Asia/Kolkata'","currency":"VARCHAR(3) NOT NULL DEFAULT 'INR'","default_credit_days":"INTEGER NOT NULL DEFAULT 30","business_email":"VARCHAR(320)","business_phone":"VARCHAR(30)","demo_workspace":"BOOLEAN NOT NULL DEFAULT 1"},
                "customers":{"company_name":"VARCHAR(200)","billing_address":"TEXT","credit_days":"INTEGER NOT NULL DEFAULT 30","credit_limit":"NUMERIC(14,2)","notes":"TEXT","archived":"BOOLEAN NOT NULL DEFAULT 0"},
                "invoices":{"description":"TEXT","notes":"TEXT"},"payments":{"notes":"TEXT"},
                "reminder_policies":{"template_subject":"VARCHAR(250) NOT NULL DEFAULT 'Payment reminder for invoice {{invoice_number}}'","template_body":"TEXT NOT NULL DEFAULT 'Dear {{customer_name}}, invoice {{invoice_number}} has an outstanding balance of {{outstanding_amount}}.'"},
                "reminder_events":{"subject":"VARCHAR(250)","rendered_body":"TEXT","attempts":"INTEGER NOT NULL DEFAULT 0","last_error":"TEXT"},
                "interest_policies":{"effective_date":f"DATE NOT NULL DEFAULT '{date.today().isoformat()}'","contractual_terms_confirmed":"BOOLEAN NOT NULL DEFAULT 0"},
                "interest_accrual_records":{"approved":"BOOLEAN NOT NULL DEFAULT 0","status":"VARCHAR(20) NOT NULL DEFAULT 'preview'","audit_note":"TEXT"},
                "promise_to_pay":{"created_at":"DATETIME NOT NULL DEFAULT '1970-01-01 00:00:00'"},
            }
            inspector=inspect(connection)
            for table, columns in additions.items():
                if table not in inspector.get_table_names(): continue
                existing={col["name"] for col in inspector.get_columns(table)}
                for name, definition in columns.items():
                    if name not in existing:
                        if connection.dialect.name == "postgresql": definition=definition.replace("BOOLEAN NOT NULL DEFAULT 1","BOOLEAN NOT NULL DEFAULT TRUE").replace("BOOLEAN NOT NULL DEFAULT 0","BOOLEAN NOT NULL DEFAULT FALSE").replace("DATETIME NOT NULL","TIMESTAMP WITHOUT TIME ZONE NOT NULL")
                        connection.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'))
            connection.execute(text("INSERT INTO schema_migrations(version) VALUES (2) ON CONFLICT (version) DO NOTHING"))
            current=2
        if current < 3:
            additions={"email_outbox":{"html_body":"TEXT","sent_at":"DATETIME"}}
            inspector=inspect(connection)
            for table, columns in additions.items():
                if table not in inspector.get_table_names(): continue
                existing={col["name"] for col in inspector.get_columns(table)}
                for name, definition in columns.items():
                    if name not in existing:
                        if connection.dialect.name=="postgresql" and definition=="DATETIME": definition="TIMESTAMP WITHOUT TIME ZONE"
                        connection.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'))
            connection.execute(text("INSERT INTO schema_migrations(version) VALUES (3) ON CONFLICT (version) DO NOTHING"))

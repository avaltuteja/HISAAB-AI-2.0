import os, tempfile
from pathlib import Path
os.environ["HISAAB_DATABASE_URL"] = f"sqlite:///{Path(tempfile.gettempdir()) / f'hisaab-tests-{os.getpid()}.sqlite3'}"

import pytest
from backend.db.database import Base, engine, init_db, SessionLocal
from backend.db.models import Organization

@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    init_db()
    session=SessionLocal()
    session.add(Organization(name="Test Demo Workspace",timezone="Asia/Kolkata",currency="INR",demo_workspace=True))
    session.commit()
    try: yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)

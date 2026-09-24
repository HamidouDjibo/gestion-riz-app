import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base

# Le système cherche s'il y a une adresse de base de données cloud
DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    # --- MODE CLOUD (PostgreSQL) ---
    # Petite correction technique exigée par SQLAlchemy
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    engine = create_engine(DATABASE_URL)
else:
    # --- MODE LOCAL (SQLite) ---
    # Si on ne trouve rien, on utilise ton fichier local habituel
    SQLALCHEMY_DATABASE_URL = "sqlite:///./data/gestion_riz.db"
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
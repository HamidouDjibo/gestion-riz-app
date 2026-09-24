import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Définition des chemins absolus pour garantir la fiabilité
# Cela permet de lancer le script depuis la racine du projet ou depuis /app
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

# [RECOMMANDATION] Création automatique du dossier 'data' pour éviter un crash au premier lancement
DATA_DIR.mkdir(exist_ok=True)

DATABASE_URL = f"sqlite:///{DATA_DIR}/gestion_riz.db"

# L'argument check_same_thread=False est une spécificité requise par SQLite et FastAPI
# pour éviter des erreurs lors des requêtes concurrentes.
engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    """
    Générateur de session de base de données.
    S'assure que la connexion est fermée proprement après chaque requête HTTP.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
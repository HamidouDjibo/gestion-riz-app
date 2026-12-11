import json
import os
from fastapi import FastAPI, Request, Depends, Form
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from pathlib import Path
from app.database import engine
from app import models
from app.routers import clients, produits, commandes, production
from sqlalchemy import text
from sqlalchemy.orm import Session
from datetime import datetime
from .database import get_db
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.base import BaseHTTPMiddleware  # <-- Ajout manquant
from passlib.context import CryptContext
from sqlalchemy.orm import Session as DBSession

# Création des tables
models.Base.metadata.create_all(bind=engine)
with engine.connect() as conn:
    try:
        conn.execute(text("ALTER TABLE commandes ADD COLUMN statut_livraison VARCHAR DEFAULT 'EN_COURS'"))
        conn.commit()
    except Exception:
        pass

# =========================================================
# 1. DÉMARRAGE DE L'APPLICATION (Une seule fois !)
# =========================================================
app = FastAPI(title="Gestion Riz - API Locale")


# =========================================================
# 2. SÉCURITÉ : SESSIONS ET VIGILE (MIDDLEWARE)
# =========================================================
# 1. Définition du Vigile
# Définition du Vigile Intelligent
class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # 1. On laisse toujours passer la page de login
        if path == "/login":
            return await call_next(request)

        # 2. Vérification de la connexion globale
        user_role = request.session.get("role")
        if not user_role:
            return RedirectResponse(url="/login", status_code=303)

        # 3. VERIFICATION DES RÔLES (NOUVEAU)
        # Si c'est un CAISSIER
        if user_role == "CAISSIER":
            # Il n'a droit qu'à ces deux chemins spécifiques
            # (Note : On laisse passer /static pour que le caissier puisse voir le logo)
            if not (path.startswith("/commandes") or path == "/logout" or path.startswith("/static")):
                # S'il essaie d'aller ailleurs (ex: accueil /), on le force à rester à la caisse
                return RedirectResponse(url="/commandes/")

        # 4. Si c'est un ADMIN, ou si le CAISSIER est bien sur sa page, on laisse passer
        return await call_next(request)


# 2. On active D'ABORD le Vigile (couche intérieure)
app.add_middleware(AuthMiddleware)

# 3. On active EN DERNIER les Sessions (couche extérieure, qui s'exécutera en premier !)
SECRET_KEY = os.getenv("SECRET_KEY", "super-cle-secrete-gestion-riz-2026")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)
# =========================================================
# 3. CRÉATION DU COMPTE ADMIN AUTOMATIQUE
# =========================================================
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

with DBSession(engine) as db_session:
    # 1. Vérification et création de l'Admin
    admin = db_session.query(models.Utilisateur).filter(models.Utilisateur.username == "admin").first()
    if not admin:
        compte_admin = models.Utilisateur(
            username="admin",
            hashed_password=pwd_context.hash("GhjU655267_jsTR86!G"),
            role="ADMIN"
        )
        db_session.add(compte_admin)
        db_session.commit()
        print("✅ Compte administrateur créé par défaut (admin / admin123)")

    # 2. Vérification et création du Caissier (MÊME NIVEAU D'INDENTATION QUE L'ADMIN)
    caissier = db_session.query(models.Utilisateur).filter(models.Utilisateur.username == "caissier").first()
    if not caissier:
        compte_caissier = models.Utilisateur(
            username="caissier",
            hashed_password=pwd_context.hash("GFhh57èi4863GFu2F4"),
            role="CAISSIER"
        )
        db_session.add(compte_caissier)
        db_session.commit()
        print("✅ Compte caissier créé par défaut (caissier / caisse123)")

# =========================================================
# CONFIGURATION TEMPLATES
# =========================================================
app.mount("/static", StaticFiles(directory="static"), name="static")
BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# =========================================================
# 4. ROUTES DE CONNEXION / DÉCONNEXION
# =========================================================
# LA ROUTE MANQUANTE POUR AFFICHER LA PAGE !
@app.get("/login")
def page_login(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")

@app.post("/login")
def traitement_login(request: Request, username: str = Form(...), password: str = Form(...),
                     db: DBSession = Depends(get_db)):
    user = db.query(models.Utilisateur).filter(models.Utilisateur.username == username).first()

    if user and pwd_context.verify(password, user.hashed_password):
        request.session["user_id"] = user.id
        request.session["username"] = user.username
        request.session["role"] = user.role
        return RedirectResponse(url="/", status_code=303)

    return templates.TemplateResponse(request=request, name="login.html",
                                      context={"error": "Identifiant ou mot de passe incorrect."})

@app.get("/logout")
def deconnexion(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


# =========================================================
# 5. INCLUSION DES MODULES (ROUTERS)
# =========================================================
app.include_router(clients.router)
app.include_router(produits.router)
app.include_router(commandes.router)
app.include_router(production.router)


# =========================================================
# 6. TABLEAU DE BORD (DASHBOARD)
# =========================================================
@app.get("/")
def read_root(request: Request, db: DBSession = Depends(get_db)):
    # 1. Alerte Stock
    stock_critique = db.query(models.Produit).filter(
        models.Produit.is_deleted == False,
        models.Produit.qte_stock <= 10
    ).order_by(models.Produit.qte_stock.asc()).all()

    # 2. Récupération des ventes
    commandes = db.query(models.Commande).all()
    lignes = db.query(models.LigneCommande).all()

    now = datetime.now()
    prefixe_mois_actuel = f"CMD-{now.strftime('%y%m')}"
    prefixe_annee_actuelle = f"CMD-{now.strftime('%y')}"

    ca_total = ca_mois = ca_annee = 0
    ventes_par_client = {}
    ca_par_mois_dict = {}

    # 3. Calculs et Agrégations
    for cmd in commandes:
        lignes_cmd = [l for l in lignes if l.commande_id == cmd.id]
        total_ht = sum(l.quantite * l.prix_unitaire_ht_historise for l in lignes_cmd)
        total_ttc = total_ht * (1 + (cmd.taux_tva / 100))

        ca_total += total_ttc
        if cmd.reference.startswith(prefixe_mois_actuel):
            ca_mois += total_ttc
        if cmd.reference.startswith(prefixe_annee_actuelle):
            ca_annee += total_ttc

        if cmd.client_id not in ventes_par_client:
            ventes_par_client[cmd.client_id] = 0
        ventes_par_client[cmd.client_id] += total_ttc

        parts = cmd.reference.split('-')
        if len(parts) >= 2:
            yymm = parts[1]
            if len(yymm) == 4:
                mois_label = f"{yymm[2:4]}/{yymm[0:2]}"
                if mois_label not in ca_par_mois_dict:
                    ca_par_mois_dict[mois_label] = 0
                ca_par_mois_dict[mois_label] += total_ttc

    # 4. Tri des données pour le graphique
    def tri_date(label):
        mois, annee = label.split('/')
        return f"{annee}{mois}"

    labels_tries = sorted(ca_par_mois_dict.keys(), key=tri_date)
    donnees_tries = [ca_par_mois_dict[l] for l in labels_tries]

    # 5. Top 5 et Flop 5 Clients
    clients_stats = []
    for cid, montant in ventes_par_client.items():
        client = db.query(models.Client).filter(models.Client.id == cid).first()
        if client:
            clients_stats.append({"nom": f"{client.nom} {client.prenom}", "montant": montant})

    top_clients = sorted(clients_stats, key=lambda x: x["montant"], reverse=True)[:5]
    flop_clients = sorted(clients_stats, key=lambda x: x["montant"], reverse=False)[:5]

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "stock_critique": stock_critique,
            "ca_mois": ca_mois,
            "ca_annee": ca_annee,
            "nb_commandes": len(commandes),
            "top_clients": top_clients,
            "flop_clients": flop_clients,
            "mois_actuel": now.strftime("%m/%Y"),
            "chart_labels": json.dumps(labels_tries),
            "chart_data": json.dumps(donnees_tries)
        }
    )
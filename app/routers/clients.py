from fastapi import APIRouter, Request, Depends, Form
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import or_
from pathlib import Path

from ..database import get_db
from .. import models

router = APIRouter(prefix="/clients", tags=["Clients"])

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# ==========================================
# 1. AFFICHER ET RECHERCHER DES CLIENTS
# ==========================================
@router.get("/")
def liste_clients(request: Request, q: str = "", db: Session = Depends(get_db)):
    # Requête de base : on prend tous les clients non supprimés
    query = db.query(models.Client).filter(models.Client.is_deleted == False)

    # Si l'utilisateur a tapé quelque chose dans la barre de recherche (q)
    if q:
        search_term = f"%{q}%"  # Le % signifie "n'importe quel texte avant ou après"
        # On filtre si le nom OU le prénom OU le téléphone ressemble à la recherche
        query = query.filter(
            or_(
                models.Client.nom.ilike(search_term),
                models.Client.prenom.ilike(search_term),
                models.Client.telephone.ilike(search_term)
            )
        )

    # On exécute la recherche et on trie du plus récent au plus ancien
    clients = query.order_by(models.Client.id.desc()).all()

    return templates.TemplateResponse(request=request, name="clients.html", context={"clients": clients})


# ==========================================
# 2. CRÉER UN NOUVEAU CLIENT
# ==========================================
@router.post("/")
def creer_client(
        request: Request,
        nom: str = Form(...),
        prenom: str = Form(...),
        telephone: str = Form(...),
        adresse: str = Form(None),  # None = Optionnel
        autres_infos: str = Form(None),  # Le nouveau champ !
        db: Session = Depends(get_db)
):
    # 1. On fabrique l'objet Client avec les données reçues
    nouveau_client = models.Client(
        nom=nom.upper(),  # Petite astuce métier : on force le Nom en MAJUSCULES pour que ce soit propre
        prenom=prenom.title(),  # Et le prénom avec la Première Lettre En Majuscule
        telephone=telephone,
        adresse=adresse,
        autres_infos=autres_infos
    )

    # 2. On l'ajoute à la base de données et on sauvegarde
    db.add(nouveau_client)
    db.commit()

    # 3. On récupère la liste mise à jour pour réafficher la page
    clients = db.query(models.Client).filter(models.Client.is_deleted == False).order_by(models.Client.id.desc()).all()

    return templates.TemplateResponse(request=request, name="clients.html", context={"clients": clients})


# ==========================================
# 3. SUPPRIMER UN CLIENT (SOFT DELETE)
# ==========================================
@router.delete("/{client_id}")
def supprimer_client(client_id: int, request: Request, db: Session = Depends(get_db)):
    # On cherche le client correspondant à l'ID
    client = db.query(models.Client).filter(models.Client.id == client_id).first()

    if client:
        # [Règle métier validée] : Soft Delete. On ne le détruit pas, on le cache.
        client.is_deleted = True
        db.commit()

    # On récupère la nouvelle liste des clients (sans celui qui vient d'être caché)
    clients = db.query(models.Client).filter(models.Client.is_deleted == False).order_by(models.Client.id.desc()).all()

    # On renvoie la page mise à jour
    return templates.TemplateResponse(request=request, name="clients.html", context={"clients": clients})


# ==========================================
# 4. CHARGER LE FORMULAIRE DE MODIFICATION
# ==========================================
@router.get("/{client_id}/edit")
def editer_client_form(client_id: int, request: Request, db: Session = Depends(get_db)):
    # On récupère le client
    client = db.query(models.Client).filter(models.Client.id == client_id).first()
    # On renvoie UNIQUEMENT le petit fichier HTML avec le formulaire pré-rempli
    return templates.TemplateResponse(request=request, name="edit_client.html", context={"client": client})


# ==========================================
# 5. ENREGISTRER LA MODIFICATION
# ==========================================
@router.post("/{client_id}/edit")
def modifier_client(
        client_id: int,
        request: Request,
        nom: str = Form(...),
        prenom: str = Form(...),
        telephone: str = Form(...),
        adresse: str = Form(None),
        autres_infos: str = Form(None),
        db: Session = Depends(get_db)
):
    client = db.query(models.Client).filter(models.Client.id == client_id).first()
    if client:
        client.nom = nom.upper()
        client.prenom = prenom.title()
        client.telephone = telephone
        client.adresse = adresse
        client.autres_infos = autres_infos
        db.commit()

    # Une fois enregistré, on renvoie la page entière avec la liste mise à jour
    clients = db.query(models.Client).filter(models.Client.is_deleted == False).order_by(models.Client.id.desc()).all()
    return templates.TemplateResponse(request=request, name="clients.html", context={"clients": clients})
from fastapi import APIRouter, Request, Depends, Form
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import or_
from pathlib import Path

from ..database import get_db
from .. import models

router = APIRouter(prefix="/produits", tags=["Produits"])

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# ==========================================
# 1. AFFICHER ET RECHERCHER
# ==========================================
@router.get("/")
def liste_produits(request: Request, q: str = "", db: Session = Depends(get_db)):
    query = db.query(models.Produit).filter(models.Produit.is_deleted == False)

    if q:
        search_term = f"%{q}%"
        query = query.filter(
            or_(
                models.Produit.reference.ilike(search_term),
                models.Produit.libelle.ilike(search_term)
            )
        )

    produits = query.order_by(models.Produit.id.desc()).all()
    return templates.TemplateResponse(request=request, name="produits.html", context={"produits": produits})


# ==========================================
# 2. CRÉER UN PRODUIT (AVEC AUTO-RÉFÉRENCE)
# ==========================================
@router.post("/")
def creer_produit(
        request: Request,
        libelle: str = Form(...),
        description: str = Form(None),
        prix_ht: int = Form(...),
        qte_stock: int = Form(0),
        db: Session = Depends(get_db)
):
    # Génération de la référence (ex: PRD-0001)
    dernier_produit = db.query(models.Produit).order_by(models.Produit.id.desc()).first()
    prochain_id = (dernier_produit.id + 1) if dernier_produit else 1
    reference_generee = f"PRD-{prochain_id:04d}"

    nouveau_produit = models.Produit(
        reference=reference_generee,
        libelle=libelle,
        description=description,
        prix_ht=prix_ht,
        qte_stock=qte_stock
    )
    db.add(nouveau_produit)
    db.commit()

    produits = db.query(models.Produit).filter(models.Produit.is_deleted == False).order_by(
        models.Produit.id.desc()).all()
    return templates.TemplateResponse(request=request, name="produits.html", context={"produits": produits})


# ==========================================
# 3. SUPPRIMER (SOFT DELETE)
# ==========================================
@router.delete("/{produit_id}")
def supprimer_produit(produit_id: int, request: Request, db: Session = Depends(get_db)):
    produit = db.query(models.Produit).filter(models.Produit.id == produit_id).first()
    if produit:
        produit.is_deleted = True
        db.commit()

    produits = db.query(models.Produit).filter(models.Produit.is_deleted == False).order_by(
        models.Produit.id.desc()).all()
    return templates.TemplateResponse(request=request, name="produits.html", context={"produits": produits})


# ==========================================
# 4. CHARGER LE FORMULAIRE DE MODIFICATION
# ==========================================
@router.get("/{produit_id}/edit")
def editer_produit_form(produit_id: int, request: Request, db: Session = Depends(get_db)):
    produit = db.query(models.Produit).filter(models.Produit.id == produit_id).first()
    return templates.TemplateResponse(request=request, name="edit_produit.html", context={"produit": produit})


# ==========================================
# 5. ENREGISTRER LA MODIFICATION
# ==========================================
@router.post("/{produit_id}/edit")
def modifier_produit(
        produit_id: int,
        request: Request,
        libelle: str = Form(...),
        description: str = Form(None),
        prix_ht: int = Form(...),
        qte_stock: int = Form(...),
        db: Session = Depends(get_db)
):
    produit = db.query(models.Produit).filter(models.Produit.id == produit_id).first()
    if produit:
        produit.libelle = libelle
        produit.description = description
        produit.prix_ht = prix_ht
        produit.qte_stock = qte_stock
        db.commit()

    produits = db.query(models.Produit).filter(models.Produit.is_deleted == False).order_by(
        models.Produit.id.desc()).all()
    return templates.TemplateResponse(request=request, name="produits.html", context={"produits": produits})
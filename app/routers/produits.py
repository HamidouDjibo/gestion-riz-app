from fastapi import APIRouter, Request, Depends, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import or_
from pathlib import Path

from starlette.responses import RedirectResponse

from app.services import enregistrer_mouvement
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
        etat: str = Form(...),
        db: Session = Depends(get_db)
):
    # 1. Génération de la référence (Ton code)
    dernier_produit = db.query(models.Produit).order_by(models.Produit.id.desc()).first()
    prochain_id = (dernier_produit.id + 1) if dernier_produit else 1
    reference_generee = f"PRD-{prochain_id:04d}"

    # 2. Création du produit avec l'état
    nouveau_produit = models.Produit(
        reference=reference_generee,
        libelle=libelle,
        description=description,
        prix_ht=prix_ht,
        qte_stock=0, # ASTUCE : On le crée à 0, le moteur de traçabilité va ajouter le stock juste après !
        etat=etat
    )
    db.add(nouveau_produit)
    db.commit()
    db.refresh(nouveau_produit)

    # 3. Traçabilité du stock initial
    if qte_stock > 0:
        utilisateur_id = request.session.get("user_id")
        enregistrer_mouvement(
            db=db,
            produit=nouveau_produit,
            utilisateur_id=utilisateur_id,
            type_mouvement="STOCK_INITIAL",
            quantite=qte_stock,
            motif="Nouvel arrivage",
            commentaire="Stock initial à la création du produit"
        )

    # 4. Redirection propre vers la liste des produits
    return RedirectResponse(url="/produits/", status_code=303)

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


## ==========================================
# 5. ENREGISTRER LA MODIFICATION
# ==========================================
@router.post("/{produit_id}/edit")
def modifier_produit(
        produit_id: int,
        request: Request,
        libelle: str = Form(...),
        description: str = Form(None),
        prix_ht: int = Form(...),
        etat: str = Form(...),
        qte_stock: int = Form(...),
        db: Session = Depends(get_db)
):
    produit = db.query(models.Produit).filter(models.Produit.id == produit_id).first()
    if produit:
        # 1. Mise à jour des informations classiques
        produit.libelle = libelle
        produit.description = description
        produit.prix_ht = prix_ht
        produit.etat = etat

        # 2. Gestion intelligente du stock via la traçabilité
        difference_stock = qte_stock - produit.qte_stock

        if difference_stock != 0:
            # On récupère l'ID de l'utilisateur connecté
            utilisateur_id = request.session.get("user_id")

            # Détermination du type de mouvement
            type_mouv = "CORRECTION_AJOUT" if difference_stock > 0 else "CORRECTION_RETRAIT"

            # Appel du moteur (qui va mettre à jour la quantité et faire le db.commit() global)
            enregistrer_mouvement(
                db=db,
                produit=produit,
                utilisateur_id=utilisateur_id,
                type_mouvement=type_mouv,
                quantite=difference_stock,
                motif="Correction manuelle depuis la fiche produit"
            )
        else:
            # Si seul le nom ou le prix a changé, on sauvegarde classiquement
            db.commit()

    produits = db.query(models.Produit).filter(models.Produit.is_deleted == False).order_by(
        models.Produit.id.desc()).all()
    return templates.TemplateResponse(request=request, name="produits.html", context={"produits": produits})


@router.get("/{produit_id}/historique")
def voir_historique_produit(request: Request, produit_id: int, db: Session = Depends(get_db)):
    produit = db.query(models.Produit).filter(models.Produit.id == produit_id).first()

    if not produit:
        return RedirectResponse(url="/produits/", status_code=303)

    # On récupère tous les mouvements du produit, du plus récent au plus ancien
    mouvements = db.query(models.MouvementStock).filter(
        models.MouvementStock.produit_id == produit_id
    ).order_by(models.MouvementStock.date_mouvement.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="historique_produit.html",
        context={"produit": produit, "mouvements": mouvements}
    )


# ==========================================
# 6. AJUSTEMENT MANUEL DEPUIS L'HISTORIQUE
# ==========================================
@router.post("/{produit_id}/ajustement")
def ajuster_stock_manuel(
        produit_id: int,
        request: Request,
        quantite: int = Form(...),
        motif: str = Form(...),
        commentaire: str = Form(None),  # NOUVEAU
        db: Session = Depends(get_db)
):
    produit = db.query(models.Produit).filter(models.Produit.id == produit_id).first()
    if not produit:
        return RedirectResponse(url="/produits/", status_code=303)

    if quantite != 0:
        utilisateur_id = request.session.get("user_id")
        type_mouv = "AJUSTEMENT_POSITIF" if quantite > 0 else "AJUSTEMENT_NEGATIF"

        enregistrer_mouvement(
            db=db,
            produit=produit,
            utilisateur_id=utilisateur_id,
            type_mouvement=type_mouv,
            quantite=quantite,
            motif=motif,
            commentaire=commentaire  # NOUVEAU
        )

    return RedirectResponse(url=f"/produits/{produit_id}/historique", status_code=303)
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from datetime import datetime
from pathlib import Path
from fastapi.templating import Jinja2Templates

from app.database import get_db
from app import models
from app.services import enregistrer_mouvement

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter(prefix="/production", tags=["Production"])


@router.get("/")
def page_production(request: Request, db: Session = Depends(get_db)):
    # 1. On récupère les listes pour le formulaire
    produits_bruts = db.query(models.Produit).filter(models.Produit.is_deleted == False,
                                                     models.Produit.etat == "BRUT").all()
    produits_finis = db.query(models.Produit).filter(models.Produit.is_deleted == False,
                                                     models.Produit.etat == "FINI").all()

    # 2. On récupère l'historique des usinages
    transformations = db.query(models.Transformation).order_by(models.Transformation.id.desc()).all()

    # 3. Astuce pour afficher les noms des produits facilement dans le HTML
    dico_produits = {p.id: p.libelle for p in db.query(models.Produit).all()}

    return templates.TemplateResponse(request=request, name="production.html", context={
        "produits_bruts": produits_bruts,
        "produits_finis": produits_finis,
        "transformations": transformations,
        "dico_produits": dico_produits
    })


@router.post("/")
def enregistrer_transformation(
        request: Request,
        produit_brut_id: int = Form(...),
        quantite_brute: int = Form(...),
        produit_fini_id: int = Form(...),
        quantite_finie: int = Form(...),
        notes: str = Form(None),
        db: Session = Depends(get_db)
):
    if quantite_brute <= 0 or quantite_finie <= 0:
        return RedirectResponse(url="/production/", status_code=303)

    produit_brut = db.query(models.Produit).filter(models.Produit.id == produit_brut_id).first()
    produit_fini = db.query(models.Produit).filter(models.Produit.id == produit_fini_id).first()
    utilisateur_id = request.session.get("user_id")

    # Calcul du Taux de Rendement (Rendement = Sortie / Entrée * 100)
    taux_rendement = round((quantite_finie / quantite_brute) * 100, 2)

    # Génération d'une référence d'usinage (ex: USN-2610-001)
    now = datetime.now()
    prefixe = f"USN-{now.strftime('%y%m')}"
    dernier = db.query(models.Transformation).order_by(models.Transformation.id.desc()).first()
    prochain_id = (dernier.id + 1) if dernier else 1
    ref_generee = f"{prefixe}-{prochain_id:03d}"

    # 1. ENREGISTREMENT DANS LE REGISTRE DE PRODUCTION
    transfo = models.Transformation(
        reference=ref_generee,
        utilisateur_id=utilisateur_id,
        produit_brut_id=produit_brut_id,
        quantite_brute=quantite_brute,
        produit_fini_id=produit_fini_id,
        quantite_finie=quantite_finie,
        taux_rendement=taux_rendement,
        notes=notes
    )
    db.add(transfo)

    # 2. DÉDUCTION AUTOMATIQUE DU RIZ BRUT
    enregistrer_mouvement(
        db=db, produit=produit_brut, utilisateur_id=utilisateur_id,
        type_mouvement="PRODUCTION_SORTIE", quantite=-quantite_brute,
        motif="Envoi en production", commentaire=f"Usinage {ref_generee}"
    )

    # 3. AJOUT AUTOMATIQUE DU RIZ FINI
    enregistrer_mouvement(
        db=db, produit=produit_fini, utilisateur_id=utilisateur_id,
        type_mouvement="PRODUCTION_ENTREE", quantite=quantite_finie,
        motif="Nouvel arrivage", commentaire=f"Usinage {ref_generee}"
    )

    db.commit()
    return RedirectResponse(url="/production/", status_code=303)
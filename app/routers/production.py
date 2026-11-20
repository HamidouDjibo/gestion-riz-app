from urllib.parse import quote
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


def redirect_error(message: str) -> RedirectResponse:
    return RedirectResponse(url=f"/production/?error={quote(message)}", status_code=303)


@router.get("/")
def page_production(request: Request, error: str = None, db: Session = Depends(get_db)):
    # 1. On récupère les listes pour le formulaire
    produits_bruts = db.query(models.Produit).filter(
        models.Produit.is_deleted == False,
        models.Produit.etat == "BRUT"
    ).all()
    produits_finis = db.query(models.Produit).filter(
        models.Produit.is_deleted == False,
        models.Produit.etat == "FINI"
    ).all()

    # 2. On récupère l'historique des usinages
    transformations = db.query(models.Transformation).order_by(models.Transformation.id.desc()).all()

    # 3. Astuce pour afficher les noms des produits facilement dans le HTML
    dico_produits = {p.id: p.libelle for p in db.query(models.Produit).all()}

    return templates.TemplateResponse(request=request, name="production.html", context={
        "produits_bruts": produits_bruts,
        "produits_finis": produits_finis,
        "transformations": transformations,
        "dico_produits": dico_produits,
        "error": error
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
        return redirect_error("Les quantités doivent être strictement supérieures à 0.")

    produit_brut = db.query(models.Produit).filter(models.Produit.id == produit_brut_id).first()
    produit_fini = db.query(models.Produit).filter(models.Produit.id == produit_fini_id).first()

    if not produit_brut or not produit_fini:
        return redirect_error("Produit brut ou fini introuvable.")

    # Vérification 1 : Stock brut suffisant
    if quantite_brute > produit_brut.qte_stock:
        return redirect_error(
            f"Stock brut insuffisant pour {produit_brut.libelle} ({produit_brut.qte_stock} sacs disponibles)."
        )

    # Vérification 2 : La sortie finie ne peut pas dépasser l'entrée brute
    if quantite_finie > quantite_brute:
        return redirect_error(
            f"Impossible : la quantité finie ({quantite_finie} sacs) ne peut pas dépasser la quantité brute ({quantite_brute} sacs)."
        )

    utilisateur_id = request.session.get("user_id")

    # Calcul du Taux de Rendement (Rendement = Sortie / Entrée * 100)
    taux_rendement = round((quantite_finie / quantite_brute) * 100, 2)

    # Génération d'une référence d'usinage (ex: USN-2611-001)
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


@router.post("/modifier/{transfo_id}")
def modifier_transformation(
        transfo_id: int,
        request: Request,
        produit_brut_id: int = Form(...),
        quantite_brute: int = Form(...),
        produit_fini_id: int = Form(...),
        quantite_finie: int = Form(...),
        notes: str = Form(None),
        db: Session = Depends(get_db)
):
    transfo = db.query(models.Transformation).filter(models.Transformation.id == transfo_id).first()
    if not transfo:
        return redirect_error("Ligne de production introuvable.")

    if quantite_brute <= 0 or quantite_finie <= 0:
        return redirect_error("Les quantités doivent être strictement supérieures à 0.")

    if quantite_finie > quantite_brute:
        return redirect_error(
            f"Modification refusée : la quantité finie ({quantite_finie}) dépasse la quantité brute ({quantite_brute})."
        )

    ancien_brut = db.query(models.Produit).filter(models.Produit.id == transfo.produit_brut_id).first()
    ancien_fini = db.query(models.Produit).filter(models.Produit.id == transfo.produit_fini_id).first()
    nouveau_brut = db.query(models.Produit).filter(models.Produit.id == produit_brut_id).first()
    nouveau_fini = db.query(models.Produit).filter(models.Produit.id == produit_fini_id).first()

    if not nouveau_brut or not nouveau_fini:
        return redirect_error("Produit sélectionné introuvable.")

    # Vérifier que le riz fini produit n'a pas déjà été vendu
    if ancien_fini and ancien_fini.qte_stock < transfo.quantite_finie:
        return redirect_error(
            f"Modification impossible : une partie du stock de {ancien_fini.libelle} issu de {transfo.reference} a déjà été vendue."
        )

    # Calculer le stock brut réellement disponible après restitution de l'ancienne quantité
    stock_brut_dispo = nouveau_brut.qte_stock + (
        transfo.quantite_brute if ancien_brut and ancien_brut.id == nouveau_brut.id else 0
    )
    if quantite_brute > stock_brut_dispo:
        return redirect_error(
            f"Stock brut insuffisant pour {nouveau_brut.libelle} ({stock_brut_dispo} sacs disponibles au total)."
        )

    utilisateur_id = request.session.get("user_id")

    # 1. Annulation des anciens mouvements de stock
    if ancien_brut:
        enregistrer_mouvement(
            db=db, produit=ancien_brut, utilisateur_id=utilisateur_id,
            type_mouvement="MODIFICATION_PRODUCTION", quantite=transfo.quantite_brute,
            motif="Correction production", commentaire=f"Restitution avant modif {transfo.reference}"
        )
    if ancien_fini:
        enregistrer_mouvement(
            db=db, produit=ancien_fini, utilisateur_id=utilisateur_id,
            type_mouvement="MODIFICATION_PRODUCTION", quantite=-transfo.quantite_finie,
            motif="Correction production", commentaire=f"Retrait avant modif {transfo.reference}"
        )

    # 2. Application des nouveaux mouvements de stock
    enregistrer_mouvement(
        db=db, produit=nouveau_brut, utilisateur_id=utilisateur_id,
        type_mouvement="PRODUCTION_SORTIE", quantite=-quantite_brute,
        motif="Envoi en production", commentaire=f"Modification {transfo.reference}"
    )
    enregistrer_mouvement(
        db=db, produit=nouveau_fini, utilisateur_id=utilisateur_id,
        type_mouvement="PRODUCTION_ENTREE", quantite=quantite_finie,
        motif="Nouvel arrivage", commentaire=f"Modification {transfo.reference}"
    )

    # 3. Mise à jour de la transformation
    transfo.produit_brut_id = produit_brut_id
    transfo.quantite_brute = quantite_brute
    transfo.produit_fini_id = produit_fini_id
    transfo.quantite_finie = quantite_finie
    transfo.taux_rendement = round((quantite_finie / quantite_brute) * 100, 2)
    transfo.notes = notes

    db.commit()
    return RedirectResponse(url="/production/", status_code=303)


@router.post("/supprimer/{transfo_id}")
def supprimer_transformation(
        transfo_id: int,
        request: Request,
        db: Session = Depends(get_db)
):
    transfo = db.query(models.Transformation).filter(models.Transformation.id == transfo_id).first()
    if not transfo:
        return redirect_error("Ligne de production introuvable.")

    brut = db.query(models.Produit).filter(models.Produit.id == transfo.produit_brut_id).first()
    fini = db.query(models.Produit).filter(models.Produit.id == transfo.produit_fini_id).first()

    # Sécurité : empêcher la suppression si les sacs finis ont déjà été écoulés en caisse
    if fini and fini.qte_stock < transfo.quantite_finie:
        return redirect_error(
            f"Suppression impossible : le stock actuel de {fini.libelle} ({fini.qte_stock} sacs) est inférieur aux {transfo.quantite_finie} sacs produits (déjà vendus)."
        )

    utilisateur_id = request.session.get("user_id")

    # 1. Restitution du riz brut
    if brut:
        enregistrer_mouvement(
            db=db, produit=brut, utilisateur_id=utilisateur_id,
            type_mouvement="ANNULATION_PRODUCTION", quantite=transfo.quantite_brute,
            motif="Annulation production", commentaire=f"Suppression {transfo.reference}"
        )

    # 2. Déduction du riz fini
    if fini:
        enregistrer_mouvement(
            db=db, produit=fini, utilisateur_id=utilisateur_id,
            type_mouvement="ANNULATION_PRODUCTION", quantite=-transfo.quantite_finie,
            motif="Annulation production", commentaire=f"Suppression {transfo.reference}"
        )

    db.delete(transfo)
    db.commit()
    return RedirectResponse(url="/production/", status_code=303)
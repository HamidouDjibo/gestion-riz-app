from urllib.parse import quote
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from pathlib import Path
from datetime import datetime
from app import schemas

from app.database import get_db
from app import models

router = APIRouter(prefix="/commandes", tags=["Commandes"])

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def redirect_historique(error: str = None, success: str = None) -> RedirectResponse:
    if error:
        return RedirectResponse(url=f"/commandes/historique?error={quote(error)}", status_code=303)
    if success:
        return RedirectResponse(url=f"/commandes/historique?success={quote(success)}", status_code=303)
    return RedirectResponse(url="/commandes/historique", status_code=303)


@router.get("/")
def interface_caisse(request: Request, db: Session = Depends(get_db)):
    clients = db.query(models.Client).filter(models.Client.is_deleted == False).order_by(models.Client.nom).all()

    produits = db.query(models.Produit).filter(
        models.Produit.is_deleted == False,
        models.Produit.etat == "FINI"
    ).order_by(models.Produit.id.desc()).all()

    return templates.TemplateResponse(
        request=request,
        name="commandes.html",
        context={"clients": clients, "produits": produits}
    )


# ==========================================
# 2. ENREGISTRER UNE NOUVELLE COMMANDE
# ==========================================
@router.post("/")
def creer_commande(commande_data: schemas.CommandeCreate, db: Session = Depends(get_db)):
    prefixe_date = datetime.now().strftime("%y%m")
    derniere_cmd = db.query(models.Commande).order_by(models.Commande.id.desc()).first()
    prochain_id = (derniere_cmd.id + 1) if derniere_cmd else 1
    reference_generee = f"CMD-{prefixe_date}-{prochain_id:04d}"

    nouvelle_commande = models.Commande(
        reference=reference_generee,
        client_id=commande_data.client_id,
        taux_tva=commande_data.taux_tva,
        montant_paye=commande_data.montant_paye,
        statut=models.StatutCommande.VALIDEE,
        statut_livraison="EN_COURS"
    )
    db.add(nouvelle_commande)
    db.flush()

    for ligne in commande_data.lignes:
        produit = db.query(models.Produit).filter(models.Produit.id == ligne.produit_id).first()

        if not produit or produit.qte_stock < ligne.qte:
            db.rollback()
            return {
                "success": False,
                "message": f"Stock insuffisant pour le produit : {produit.libelle if produit else 'Inconnu'}"
            }

        nouvelle_ligne = models.LigneCommande(
            commande_id=nouvelle_commande.id,
            produit_id=produit.id,
            quantite=ligne.qte,
            prix_unitaire_ht_historise=ligne.prix_unitaire,
            libelle_produit_historise=produit.libelle
        )
        db.add(nouvelle_ligne)
        produit.qte_stock -= ligne.qte

    # Si un acompte ou paiement total est versé dès la création, on le trace dans l'historique des paiements
    if commande_data.montant_paye and commande_data.montant_paye > 0:
        paiement_initial = models.PaiementCommande(
            commande_id=nouvelle_commande.id,
            montant=commande_data.montant_paye,
            date_paiement=datetime.now(),
            mode_paiement="Espèces",
            note="Versement initial à la commande"
        )
        db.add(paiement_initial)

    db.commit()
    return {"success": True, "message": "Commande enregistrée avec succès !"}


# ==========================================
# 3. HISTORIQUE DES COMMANDES & SUIVI
# ==========================================
@router.get("/historique")
def historique_commandes(
    request: Request,
    error: str = None,
    success: str = None,
    db: Session = Depends(get_db)
):
    commandes = db.query(models.Commande).order_by(models.Commande.id.desc()).all()
    liste_historique = []

    for cmd in commandes:
        client = db.query(models.Client).filter(models.Client.id == cmd.client_id).first()
        nom_client = f"{client.nom} {client.prenom}" if client else "Client Supprimé/Inconnu"

        lignes = db.query(models.LigneCommande).filter(models.LigneCommande.commande_id == cmd.id).all()
        total_ht = sum(ligne.quantite * ligne.prix_unitaire_ht_historise for ligne in lignes)
        total_ttc = round(total_ht * (1 + (cmd.taux_tva / 100)))
        reste_a_payer = max(0, total_ttc - cmd.montant_paye)

        paiements = (
            db.query(models.PaiementCommande)
            .filter(models.PaiementCommande.commande_id == cmd.id)
            .order_by(models.PaiementCommande.date_paiement.asc(), models.PaiementCommande.id.asc())
            .all()
        )

        liste_historique.append({
            "id": cmd.id,
            "reference": cmd.reference,
            "date_creation": cmd.date_creation,
            "client": nom_client,
            "total_ht": total_ht,
            "total_ttc": total_ttc,
            "montant_paye": cmd.montant_paye,
            "reste_a_payer": reste_a_payer,
            "statut_paiement": cmd.statut_paiement,
            "statut_livraison": cmd.statut_livraison or "EN_COURS",
            "paiements": paiements
        })

    return templates.TemplateResponse(
        request=request,
        name="historique.html",
        context={
            "commandes": liste_historique,
            "error": error,
            "success": success,
            "date_aujourdhui": datetime.now().strftime("%Y-%m-%d")
        }
    )


# ==========================================
# 4. AJOUTER UN VERSEMENT SUR UNE COMMANDE
# ==========================================
@router.post("/{commande_id}/paiement")
def ajouter_paiement(
    commande_id: int,
    montant: int = Form(...),
    date_paiement: str = Form(...),
    mode_paiement: str = Form("Espèces"),
    note: str = Form(None),
    db: Session = Depends(get_db)
):
    commande = db.query(models.Commande).filter(models.Commande.id == commande_id).first()
    if not commande:
        return redirect_historique(error="Commande introuvable.")

    if montant <= 0:
        return redirect_historique(error="Le montant du versement doit être supérieur à 0 FCFA.")

    lignes = db.query(models.LigneCommande).filter(models.LigneCommande.commande_id == commande.id).all()
    total_ht = sum(l.quantite * l.prix_unitaire_ht_historise for l in lignes)
    total_ttc = round(total_ht * (1 + (commande.taux_tva / 100)))
    reste_a_payer = max(0, total_ttc - commande.montant_paye)

    if montant > reste_a_payer:
        return redirect_historique(
            error=f"Montant refusé : le versement ({montant:,} FCFA) dépasse le reste à payer ({reste_a_payer:,} FCFA)."
        )

    # Si une ancienne commande avait un acompte sans ligne dans paiements_commandes, on le préserve
    paiements_existants = db.query(models.PaiementCommande).filter(
        models.PaiementCommande.commande_id == commande.id
    ).all()
    if not paiements_existants and commande.montant_paye > 0:
        db.add(models.PaiementCommande(
            commande_id=commande.id,
            montant=commande.montant_paye,
            date_paiement=commande.date_creation or datetime.now(),
            mode_paiement="Espèces",
            note="Acompte initial"
        ))
        db.flush()

    # Conversion de la date choisie dans le formulaire
    try:
        dt_paiement = datetime.strptime(date_paiement, "%Y-%m-%d")
    except ValueError:
        dt_paiement = datetime.now()

    nouveau_paiement = models.PaiementCommande(
        commande_id=commande.id,
        montant=montant,
        date_paiement=dt_paiement,
        mode_paiement=mode_paiement,
        note=note.strip() if note else None
    )
    db.add(nouveau_paiement)
    db.flush()

    # Recalcul automatique du montant total payé sur la commande
    tous_paiements = db.query(models.PaiementCommande).filter(
        models.PaiementCommande.commande_id == commande.id
    ).all()
    commande.montant_paye = sum(p.montant for p in tous_paiements)

    db.commit()
    return redirect_historique(
        success=f"Versement de {montant:,} FCFA enregistré sur {commande.reference}.".replace(",", " ")
    )


# ==========================================
# 5. SUPPRIMER UN VERSEMENT (EN CAS D'ERREUR)
# ==========================================
@router.post("/{commande_id}/paiement/{paiement_id}/supprimer")
def supprimer_paiement(commande_id: int, paiement_id: int, db: Session = Depends(get_db)):
    commande = db.query(models.Commande).filter(models.Commande.id == commande_id).first()
    paiement = db.query(models.PaiementCommande).filter(
        models.PaiementCommande.id == paiement_id,
        models.PaiementCommande.commande_id == commande_id
    ).first()

    if not commande or not paiement:
        return redirect_historique(error="Versement introuvable.")

    db.delete(paiement)
    db.flush()

    paiements_restants = db.query(models.PaiementCommande).filter(
        models.PaiementCommande.commande_id == commande.id
    ).all()
    commande.montant_paye = sum(p.montant for p in paiements_restants)

    db.commit()
    return redirect_historique(success=f"Versement supprimé et solde recalculé pour {commande.reference}.")


# ==========================================
# 6. METTRE À JOUR LE STATUT DE LIVRAISON
# ==========================================
@router.post("/{commande_id}/livraison")
def modifier_statut_livraison(
    commande_id: int,
    statut_livraison: str = Form(...),
    db: Session = Depends(get_db)
):
    commande = db.query(models.Commande).filter(models.Commande.id == commande_id).first()
    if not commande:
        return redirect_historique(error="Commande introuvable.")

    if statut_livraison not in ("EN_COURS", "LIVREE"):
        return redirect_historique(error="Statut de livraison invalide.")

    commande.statut_livraison = statut_livraison
    if statut_livraison == "LIVREE":
        commande.statut = models.StatutCommande.LIVREE
    else:
        commande.statut = models.StatutCommande.VALIDEE

    db.commit()
    libelle = "Livrée" if statut_livraison == "LIVREE" else "En cours"
    return redirect_historique(success=f"Statut de livraison de {commande.reference} mis à jour : {libelle}.")


# ==========================================
# 7. AFFICHER LA FACTURE (DÉTAIL COMMANDE)
# ==========================================
@router.get("/{commande_id}")
def detail_commande(commande_id: int, request: Request, db: Session = Depends(get_db)):
    commande = db.query(models.Commande).filter(models.Commande.id == commande_id).first()
    client = db.query(models.Client).filter(models.Client.id == commande.client_id).first()
    lignes = db.query(models.LigneCommande).filter(models.LigneCommande.commande_id == commande_id).all()

    total_ht = sum(ligne.quantite * ligne.prix_unitaire_ht_historise for ligne in lignes)
    montant_tva = total_ht * (commande.taux_tva / 100)
    total_ttc = total_ht + montant_tva

    return templates.TemplateResponse(
        request=request,
        name="facture.html",
        context={
            "commande": commande,
            "client": client,
            "lignes": lignes,
            "total_ht": total_ht,
            "montant_tva": montant_tva,
            "total_ttc": total_ttc
        }
    )
from fastapi import APIRouter, Request, Depends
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


@router.get("/")
def interface_caisse(request: Request, db: Session = Depends(get_db)):
    # On charge tous les clients actifs
    clients = db.query(models.Client).filter(models.Client.is_deleted == False).order_by(models.Client.nom).all()

    # On charge uniquement les produits actifs avec un stock positif (on ne peut pas vendre ce qu'on n'a pas)
    produits = db.query(models.Produit).filter(
        models.Produit.is_deleted == False,
        models.Produit.etat == "FINI"  # Le verrou qui bloque le riz brut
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
    # 1. Génération de la référence (Ex: CMD-2609-0001)
    prefixe_date = datetime.now().strftime("%y%m")  # 2609 pour Septembre 2026
    derniere_cmd = db.query(models.Commande).order_by(models.Commande.id.desc()).first()
    prochain_id = (derniere_cmd.id + 1) if derniere_cmd else 1
    reference_generee = f"CMD-{prefixe_date}-{prochain_id:04d}"

    # 2. Création de l'entête de la commande
    nouvelle_commande = models.Commande(
        reference=reference_generee,
        client_id=commande_data.client_id,
        taux_tva=commande_data.taux_tva,
        statut=models.StatutCommande.VALIDEE
    )
    db.add(nouvelle_commande)
    db.flush()  # Astuce : db.flush() génère l'ID de la commande sans valider définitivement la transaction

    # 3. Traitement des lignes du panier
    for ligne in commande_data.lignes:
        produit = db.query(models.Produit).filter(models.Produit.id == ligne.produit_id).first()

        # Double vérification de sécurité côté serveur : le stock est-il suffisant ?
        if not produit or produit.qte_stock < ligne.qte:
            db.rollback()  # On annule TOUT
            return {"success": False,
                    "message": f"Stock insuffisant pour le produit : {produit.libelle if produit else 'Inconnu'}"}

        # [LA RÈGLE D'OR] : On fige le prix et le libellé à l'instant T
        nouvelle_ligne = models.LigneCommande(
            commande_id=nouvelle_commande.id,
            produit_id=produit.id,
            quantite=ligne.qte,
            prix_unitaire_ht_historise=produit.prix_ht,
            libelle_produit_historise=produit.libelle
        )
        db.add(nouvelle_ligne)

        # [RÈGLE LOGISTIQUE] : Décrémentation du stock
        produit.qte_stock -= ligne.qte

    # 4. Si tout s'est bien passé, on valide la transaction globale
    db.commit()

    return {"success": True, "message": "Commande enregistrée avec succès !"}


# ==========================================
# 3. HISTORIQUE DES COMMANDES
# ==========================================
@router.get("/historique")
def historique_commandes(request: Request, db: Session = Depends(get_db)):
    # 1. On récupère toutes les commandes, de la plus récente à la plus ancienne
    commandes = db.query(models.Commande).order_by(models.Commande.id.desc()).all()

    # 2. On prépare une liste enrichie pour l'affichage (calcul des totaux)
    liste_historique = []

    for cmd in commandes:
        # On récupère manuellement le client lié
        client = db.query(models.Client).filter(models.Client.id == cmd.client_id).first()
        nom_client = f"{client.nom} {client.prenom}" if client else "Client Supprimé/Inconnu"

        # On récupère toutes les lignes de cette commande pour calculer le montant
        lignes = db.query(models.LigneCommande).filter(models.LigneCommande.commande_id == cmd.id).all()

        total_ht = sum(ligne.quantite * ligne.prix_unitaire_ht_historise for ligne in lignes)
        total_ttc = total_ht * (1 + (cmd.taux_tva / 100))

        # On regroupe tout dans un dictionnaire propre
        liste_historique.append({
            "id": cmd.id,
            "reference": cmd.reference,
            "client": nom_client,
            "total_ht": total_ht,
            "total_ttc": total_ttc
        })

    # 3. On envoie cette liste calculée à notre page HTML
    return templates.TemplateResponse(
        request=request,
        name="historique.html",
        context={"commandes": liste_historique}
    )


# ==========================================
# 4. AFFICHER LA FACTURE (DÉTAIL COMMANDE)
# ==========================================
@router.get("/{commande_id}")
def detail_commande(commande_id: int, request: Request, db: Session = Depends(get_db)):
    # 1. Récupérer l'entête de la commande
    commande = db.query(models.Commande).filter(models.Commande.id == commande_id).first()

    # 2. Récupérer le client associé
    client = db.query(models.Client).filter(models.Client.id == commande.client_id).first()

    # 3. Récupérer toutes les lignes (les produits achetés)
    lignes = db.query(models.LigneCommande).filter(models.LigneCommande.commande_id == commande_id).all()

    # 4. Refaire les calculs pour la facture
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
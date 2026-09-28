from sqlalchemy.orm import Session
from app import models

def enregistrer_mouvement(db: Session, produit: models.Produit, utilisateur_id: int, type_mouvement: str, quantite: int, motif: str = None, commentaire: str = None):
    """
    Fonction centrale pour modifier un stock de manière sécurisée et tracée.
    """
    mouvement = models.MouvementStock(
        produit_id=produit.id,
        utilisateur_id=utilisateur_id,
        type_mouvement=type_mouvement,
        quantite=quantite,
        quantite_avant=produit.qte_stock,
        quantite_apres=produit.qte_stock + quantite,
        motif=motif,
        commentaire=commentaire # NOUVEAU
    )

    produit.qte_stock += quantite

    db.add(mouvement)
    db.commit()
    db.refresh(mouvement)

    return mouvement
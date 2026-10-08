from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

# ==========================================
# SCHEMAS POUR LE CLIENT
# ==========================================

class ClientBase(BaseModel):
    """Les données communes attendues pour un client."""
    nom: str
    prenom: str
    telephone: str
    adresse: Optional[str] = None
    autres_infos: Optional[str] = None

class ClientCreate(ClientBase):
    """Schéma utilisé lors de la création (identique à la base pour l'instant)."""
    pass

class ClientResponse(ClientBase):
    """Schéma utilisé pour renvoyer les données du client (inclut l'ID généré par la BDD)."""
    id: int
    is_deleted: bool

    # [CORRECTION] Config doit être indenté à l'intérieur de ClientResponse
    class Config:
        from_attributes = True

# ==========================================
# SCHEMAS POUR LA CAISSE (COMMANDES)
# ==========================================

# [CORRECTION] Ces classes doivent être collées au bord gauche
class LignePanier(BaseModel):
    """Représente un produit dans le panier envoyé par le navigateur"""
    produit_id: int
    qte: int
    prix_unitaire: int

class CommandeCreate(BaseModel):
    """Représente la commande globale envoyée par le navigateur"""
    client_id: int
    taux_tva: float
    montant_paye: int = 0
    lignes: List[LignePanier]

class MouvementStockBase(BaseModel):
    type_mouvement: str
    quantite: int
    motif: Optional[str] = None

class MouvementStockCreate(MouvementStockBase):
    pass

class MouvementStockResponse(MouvementStockBase):
    id: int
    produit_id: int
    utilisateur_id: int
    date_mouvement: datetime
    quantite_avant: int
    quantite_apres: int

    model_config = {"from_attributes": True}
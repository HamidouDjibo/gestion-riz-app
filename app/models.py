import enum
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Enum, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
from .database import Base


class StatutCommande(str, enum.Enum):
    VALIDEE = "Validée"
    EN_ROUTE = "En route"
    LIVREE = "Livrée"

class PaiementCommande(Base):
    __tablename__ = "paiements_commandes"

    id = Column(Integer, primary_key=True, index=True)
    commande_id = Column(Integer, ForeignKey("commandes.id"), nullable=False)
    montant = Column(Integer, nullable=False)
    date_paiement = Column(DateTime, default=datetime.now, nullable=False)
    mode_paiement = Column(String, default="Espèces")  # Espèces, Mobile Money, Virement, Chèque
    note = Column(String, nullable=True)

    commande = relationship("Commande", back_populates="paiements")

class Client(Base):
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String(100), nullable=False)
    prenom = Column(String(100), nullable=False)
    telephone = Column(String(20), unique=True, index=True, nullable=False)
    adresse = Column(String(255), nullable=True)
    autres_infos = Column(Text, nullable=True)

    # Soft Delete : on ne supprime jamais vraiment un client
    is_deleted = Column(Boolean, default=False)

    # Relation bidirectionnelle
    commandes = relationship("Commande", back_populates="client")


class Produit(Base):
    __tablename__ = "produits"

    id = Column(Integer, primary_key=True, index=True)
    reference = Column(String(50), unique=True, index=True, nullable=False)
    libelle = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)

    # En Francs CFA, les décimales n'existent pas dans l'usage courant.
    # [DÉDUIT] Un Integer est parfait pour éviter les bugs de précision des Floats.
    prix_ht = Column(Integer, nullable=False)
    # NOUVEAU : L'état du produit (Riz brut à transformer, ou Riz fini à vendre)
    etat = Column(String, default="FINI", index=True)

    qte_stock = Column(Integer, default=0, nullable=False)
    is_deleted = Column(Boolean, default=False)
    mouvements = relationship("MouvementStock", back_populates="produit")


class Commande(Base):
    __tablename__ = "commandes"

    id = Column(Integer, primary_key=True, index=True)
    reference = Column(String(50), unique=True, index=True, nullable=False)

    # Utilisation de func.now() confie la gestion de l'heure au moteur SQL
    date_creation = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    statut = Column(Enum(StatutCommande), default=StatutCommande.VALIDEE, nullable=False)
    taux_tva = Column(Float, default=18.0, nullable=False)
    montant_paye = Column(Integer, default=0, nullable=False)
    statut_livraison = Column(String, default="EN_COURS")  # "EN_COURS" ou "LIVREE"
    paiements = relationship("PaiementCommande", back_populates="commande", cascade="all, delete-orphan")
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)

    # Relations
    client = relationship("Client", back_populates="commandes")
    # cascade="all, delete-orphan" : Si on supprime une commande, on supprime physiquement ses lignes.
    lignes = relationship("LigneCommande", back_populates="commande", cascade="all, delete-orphan")

    # --- RÈGLES MÉTIER INTÉGRÉES AUX MODÈLES ---

    @property
    def total_ht(self) -> int:
        return sum(ligne.quantite * ligne.prix_unitaire_ht_historise for ligne in self.lignes)

    @property
    def total_ttc(self) -> int:
        return int(self.total_ht * (1 + (self.taux_tva / 100)))

    @property
    def statut_paiement(self) -> str:
        """Déduit dynamiquement le statut financier de la commande."""
        ttc = self.total_ttc
        if self.montant_paye <= 0:
            return "Non payé"
        elif self.montant_paye >= ttc:
            return "Soldé"
        else:
            return "Partiel"


class LigneCommande(Base):
    __tablename__ = "lignes_commande"

    id = Column(Integer, primary_key=True, index=True)
    commande_id = Column(Integer, ForeignKey("commandes.id"), nullable=False)
    produit_id = Column(Integer, ForeignKey("produits.id"), nullable=False)

    quantite = Column(Integer, nullable=False)

    # [CONFIRMÉ] La Règle d'or : Copies figées
    prix_unitaire_ht_historise = Column(Integer, nullable=False)
    libelle_produit_historise = Column(String(150), nullable=False)

    # Relations
    commande = relationship("Commande", back_populates="lignes")
    produit = relationship("Produit")
    # Note : Pas besoin de back_populates sur Produit pour la V1 (inutile de lister
    # toutes les lignes de commandes depuis un produit, ça surchargerait la RAM).

# ==========================================
# SÉCURITÉ : UTILISATEURS ET RÔLES
# ==========================================
class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True) # Le nom de connexion (ex: "admin")
    hashed_password = Column(String) # Le mot de passe crypté
    role = Column(String, default="CAISSIER") # "ADMIN" ou "CAISSIER"
    is_active = Column(Boolean, default=True)


class MouvementStock(Base):
    __tablename__ = "mouvements_stock"

    id = Column(Integer, primary_key=True, index=True)
    produit_id = Column(Integer, ForeignKey("produits.id"))
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"))
    date_mouvement = Column(DateTime, default=datetime.utcnow)

    # Ex: "ENTREE_MANUELLE", "SORTIE_MANUELLE", "PRODUCTION", "VENTE"
    type_mouvement = Column(String, index=True)

    quantite = Column(Integer)  # Ex: +50 ou -10
    quantite_avant = Column(Integer)
    quantite_apres = Column(Integer)
    motif = Column(String, nullable=True)  # La catégorie stricte (ex: Vol, Dégradation)
    commentaire = Column(String, nullable=True)  # NOUVEAU : Le texte libre

    # Liaisons avec les autres tables pour récupérer le nom du produit et de l'utilisateur
    produit = relationship("Produit", back_populates="mouvements")
    utilisateur = relationship("Utilisateur")


class Transformation(Base):
    __tablename__ = "transformations"

    id = Column(Integer, primary_key=True, index=True)
    reference = Column(String, unique=True, index=True)  # Ex: USINE-2610-001
    date_transformation = Column(DateTime, default=datetime.now)

    # L'opérateur qui a enregistré la production
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"))

    # 1. CE QUI ENTRE DANS LA MACHINE (La matière première)
    produit_brut_id = Column(Integer, ForeignKey("produits.id"))
    quantite_brute = Column(Integer)

    # 2. CE QUI SORT DE LA MACHINE (Le produit prêt à vendre)
    produit_fini_id = Column(Integer, ForeignKey("produits.id"))
    quantite_finie = Column(Integer)

    # 3. ANALYSE DE PERFORMANCE
    taux_rendement = Column(Float)  # Calculé automatiquement (ex: 65.5 %)

    notes = Column(String, nullable=True)  # Ex: "Machine 2 en surchauffe, beaucoup de brisures"
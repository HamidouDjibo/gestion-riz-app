# 🌾 Gestion Riz — Mini-ERP Industriel & Commercial (ETS R.R.)

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-ORM-D71F00?style=for-the-badge)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)
![SQLite / PostgreSQL](https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-336791?style=for-the-badge)

Application web full-stack de gestion intégrée conçue pour une unité de retraitement et de commercialisation de riz (**Établissement de Retraitement de Riz — ETS R.R.**). 

Ce projet digitalise l'ensemble de la chaîne de valeur de l'usine : de l'approvisionnement en matière première (riz brut) et le suivi des rendements d'usinage, jusqu'à la vente en gros/détail avec gestion des acomptes et génération de factures PDF.

---

## 📸 Aperçu de l'Application

| Tableau de Bord & Pilotage | Production & Usinage |
| :---: | :---: |
| ![Tableau de bord](docs/screenshots/dashboard.png) | ![Module Production](docs/screenshots/production.png) |

| Caisse & Gestion des Acomptes | Facturation & Reçu PDF (Format A4) |
| :---: | :---: |
| ![Caisse et Commandes](docs/screenshots/caisse.png) | ![Facture PDF](docs/screenshots/facture.png) |

---

## ✨ Fonctionnalités Clés

### 1. ⚙️ Module de Production & Usinage
* **Transformation Matière Première $\rightarrow$ Produit Fini :** Déclaration des lots de riz brut envoyés en machine et des sacs de riz fini obtenus.
* **Calcul Automatique du Rendement :** Évaluation en temps réel du taux de rendement industriel ($\frac{\text{Quantité Finie}}{\text{Quantité Brute}} \times 100$) avec indicateurs visuels.
* **Contrôles de Cohérence Stricts :** Double validation (Front-end & Back-end) empêchant de consommer plus de stock brut que disponible ou de déclarer une sortie finie supérieure à l'entrée brute.
* **Correction & Annulation Atomique :** Modification ou suppression d'un usinage avec réajustement automatique des stocks brut/fini et protection contre la suppression si le stock fini a déjà été vendu.

### 2. 🛒 Caisse & Ventes B2B/B2C
* **Filtrage Métier :** Seuls les produits à l'état `FINI` et disponibles en stock sont exposés à la vente.
* **Prix Négociables à la Volée :** Possibilité d'ajuster le prix unitaire lors de la commande tout en conservant l'historique exact du prix appliqué sur la facture (`prix_unitaire_ht_historise`).
* **Gestion des Paiements Partiels (Acomptes) :** Saisie d'un acompte avec calcul dynamique du reste à payer et auto-correction sécurisée pour garantir que le montant encaissé n'excède jamais le Total TTC.

### 3. 📄 Facturation & Export PDF
* **Génération de Reçus Professionnels :** Mise en page calibrée pour l'impression A4 et l'export PDF direct (`html2pdf.js`).
* **Statut Dynamique de Paiement :** Badges automatiques (*Payé / Soldé*, *Acompte versé*, *Non Payé*), récapitulatif des versements, mentions légales et espaces de signature (Client & Gestionnaire).

### 4. 📦 Traçabilité des Stocks & Pilotage
* **Journal d'Audit (`MouvementStock`) :** Chaque entrée, vente, usinage ou annulation génère une trace horodatée avec le stock avant/après mouvement et l'utilisateur responsable.
* **Authentification & Sessions :** Accès sécurisé par session utilisateur.

---

## 🛠️ Stack Technique

* **Back-end :** Python 3.11, FastAPI, Uvicorn, Starlette Sessions
* **Base de Données & ORM :** SQLAlchemy, SQLite (développement & déploiement léger), compatibilité PostgreSQL (`psycopg2`)
* **Front-end :** HTML5, Jinja2 Templates, Bootstrap 5, JavaScript (ES6+), `html2pdf.js`
* **Déploiement :** Render (CI/CD connecté à GitHub)

---

## 📂 Architecture du Projet

```text
gestion-riz-app/
├── app/
│   ├── routers/            # Contrôleurs métier (auth, clients, produits, production, commandes)
│   ├── static/             # Ressources statiques (logos, CSS, images)
│   ├── templates/          # Vues HTML / Jinja2 (base, dashboard, production, commandes, facture...)
│   ├── database.py         # Configuration SQLAlchemy (bascule auto SQLite / PostgreSQL)
│   ├── main.py             # Point d'entrée FastAPI, middlewares et migrations légères
│   ├── models.py           # Modèles relationnels (Produit, Client, Commande, Transformation, MouvementStock)
│   ├── schemas.py          # Validation des données Pydantic
│   └── services.py         # Logique métier partagée (journalisation des mouvements de stock)
├── data/                   # Stockage local de la base SQLite (créé automatiquement)
├── docs/
│   └── screenshots/        # Captures d'écran pour la documentation
├── requirements.txt        # Dépendances Python
└── README.md
```

---

## 🚀 Installation et Lancement en Local

1. **Cloner le dépôt :**
   ```bash
   git clone https://github.com/HamidouDjibo/gestion-riz-app.git
   cd gestion-riz-app
   ```

2. **Créer et activer un environnement virtuel :**
   ```bash
   python -m venv .venv
   # Sous Windows :
   .venv\Scripts\activate
   # Sous Linux / macOS :
   source .venv/bin/activate
   ```

3. **Installer les dépendances :**
   ```bash
   pip install -r requirements.txt
   ```

4. **Lancer le serveur de développement :**
   ```bash
   uvicorn app.main:app --reload
   ```
   L'application sera accessible à l'adresse : `http://127.0.0.1:8000`

---

## ☁️ Déploiement (Render)

L'application est configurée pour détecter automatiquement la variable d'environnement `DATABASE_URL` :
* Si `DATABASE_URL` est absente ou commence par `sqlite:///`, l'application initialise automatiquement le répertoire `./data` et crée les tables SQLite.
* Si `DATABASE_URL` pointe vers une instance PostgreSQL (ex: Neon.tech, Supabase, Render PostgreSQL), SQLAlchemy bascule automatiquement sur `postgresql+psycopg2`.

**Commande de démarrage sur Render :**
```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

---

## 👤 Auteur

**Hamidou Djibo**  
*Développeur Python / Full-Stack & Data Science*
# PharmaSOUSSI — Plateforme Officinale Full-Stack, Document AI (OCR Local) & ML

Plateforme web complète de gestion officinale développée dans le cadre d'un **stage d'été & Projet de Fin d'Année (PFA)** en 5ème année Ingénieur IA & Data Science (**EMSI Marrakech**).

Elle réunit un **Point de Vente (POS)** avec lecteur code-barres webcam, un **Tableau de Bord BI temps réel**, un moteur **Document AI / OCR 100 % local** pour les Bons de Livraison (BL) avec validation **Human-in-the-Loop**, et un modèle **Random Forest** de prévision des ruptures de stock entraîné sur **17 488 transactions réelles**.

---

## Architecture & Fonctionnalités Clés

| Module | Stack & Algorithmes | Points Forts |
|---|---|---|
| **Document AI — Scan BL (100 % Local)** | `OpenCV` (Hough Deskew + HSV Ink Separation + CLAHE), `EasyOCR`, `RapidFuzz` | Zéro API cloud externe ; extraction tabulaire multi-colonnes (`Qté`, `Désignation`, `PPH HT`, `PPV`, `TVA`) avec lexique pharmaceutique marocain et **interface éditable Human-in-the-Loop** (`/api/bl/preview` → `/api/bl/confirm`). |
| **Prédiction de Ruptures (ML)** | `scikit-learn` (`RandomForestClassifier` + `RandomForestRegressor`), `Pandas`, `Joblib` | Entraîné sur **17 488 transactions SQLite** avec split temporel strict (80 % / 20 % sans data leakage) : **ROC-AUC = 0.8815**, **Recall = 83.9 %**, **MAE 7j = 1.66 u.** (`/api/ml/predictions`, `/api/ml/retrain`). |
| **Point de Vente (POS) & BI** | `Next.js 14`, `React`, `TypeScript`, `Tailwind CSS`, `Recharts`, `html5-qrcode` | Caisse rapide, scanner code-barres webcam, ajout rapide, import/export Excel, suivi CA/marges et alertes stock critique. |
| **API & Sécurité** | `FastAPI`, `SQLAlchemy`, `SQLite`, `JWT HS256`, `PBKDF2-HMAC-SHA256` | Authentification JWT signée (RFC 7519), mots de passe salés PBKDF2 (120 000 itérations), protection de tous les endpoints privés et CORS restreint. |

---

## Structure du Projet

```text
PharmaSOUSSI/
├── backend/
│   ├── main.py                # API FastAPI (POS, BL Human-in-the-Loop, BI, Auth)
│   ├── auth.py                # JWT HS256 (RFC 7519) & hachage PBKDF2-HMAC-SHA256
│   ├── bl_ocr_extractor.py    # Pipeline OCR 100 % local (OpenCV + EasyOCR + NLP Pharma)
│   ├── ocr_engine.py          # OCR local pour ordonnances
│   ├── ml_predictor.py        # Random Forest (classification rupture + régression demande 7j)
│   ├── ai_router.py           # Routes /api/ml/* et /api/scan-ordonnance
│   ├── models.py / schemas.py # Modèles SQLAlchemy & schémas Pydantic v2
│   ├── database.py            # Configuration SQLite
│   ├── requirements.txt       # Dépendances Python
│   └── pharma.db              # Base SQLite de démonstration (17 488 ventes)
└── frontend/
    ├── src/app/               # Pages Next.js (/, /pos, /bl, /ordonnance)
    ├── src/components/        # BarcodeScanner, ClientAuthProvider, UI shadcn/ui
    └── src/lib/api.ts         # Client API typé & interfaces TypeScript
```

---

## Démarrage Rapide

### 1. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows : .venv\Scriptsctivate  |  Linux/Mac : source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Documentation interactive Swagger : `http://localhost:8000/docs`

### 2. Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```
Application accessible sur : `http://localhost:3000`

### 3. Identifiants de démonstration
- **Utilisateur :** `1971` *(configurable via `DEFAULT_ADMIN_USER` dans `.env`)*
- **Mot de passe :** `1971` *(configurable via `DEFAULT_ADMIN_PASSWORD` dans `.env`)*

---

## Auteur
**Saad-Eddine ID HAISSOUN** — Élève Ingénieur IA, Data Science & Full-Stack (EMSI Marrakech)  
[Portfolio](https://saad-eddine-idhaissoun.netlify.app) · [GitHub](https://github.com/saadid10) · [LinkedIn](https://www.linkedin.com/in/saad-eddine-id-haissoun-064b993ab/)

from __future__ import annotations

import datetime
import io
import os
from typing import Any, Dict, List

import pandas as pd
from dotenv import load_dotenv

# Charger .env AVANT les imports internes (JWT_SECRET_KEY, CORS_ORIGINS, etc.)
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

import ai_router
import auth
import bl_ocr_extractor
import models
import schemas
from database import SessionLocal, engine, get_db

# Créer les tables SQLite (y compris la table users pour l'authentification PBKDF2)
models.Base.metadata.create_all(bind=engine)


def _ensure_default_user() -> None:
    """Crée le compte pharmacien par défaut (hashé en PBKDF2-HMAC-SHA256) si absent."""
    default_user_name = os.getenv("DEFAULT_ADMIN_USER", "1971")
    default_password = os.getenv("DEFAULT_ADMIN_PASSWORD", "1971")
    db = SessionLocal()
    try:
        existing = db.query(models.User).filter(models.User.username == default_user_name).first()
        if not existing:
            default_user = models.User(
                username=default_user_name,
                full_name="Pharmacien Titulaire",
                role="pharmacien",
                password_hash=auth.hash_password(default_password),
            )
            db.add(default_user)
            db.commit()
    finally:
        db.close()


_ensure_default_user()

app = FastAPI(
    title="PharmaSOUSSI API — POS, Document AI OCR & Random Forest ML",
    version="2.0.0",
)

_cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ai_router.router, prefix="/api")


@app.get("/")
def read_root():
    return {
        "service": "PharmaSOUSSI API",
        "version": "2.0.0",
        "ocr_engine": "EasyOCR + OpenCV Layout Parser (100% Local)",
        "ml_engine": "RandomForestClassifier + Regressor (scikit-learn)",
        "auth": "JWT HS256 + PBKDF2-HMAC-SHA256",
    }


class LoginRequest(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(creds: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == creds.username).first()
    if not user or not auth.verify_password(creds.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Identifiants incorrects")

    access_token = auth.create_access_token(
        subject=user.username,
        role=user.role,
        extra={"full_name": user.full_name},
    )
    return {
        "token": access_token,
        "token_type": "bearer",
        "user": user.full_name,
        "role": user.role,
    }


@app.get("/api/auth/me")
def get_me(current_user: Dict[str, Any] = Depends(auth.get_current_user)):
    """Valide le JWT HS256 et retourne le profil de l'utilisateur connecté."""
    return {
        "username": current_user["sub"],
        "role": current_user.get("role", "pharmacien"),
        "full_name": current_user.get("full_name", "Pharmacien"),
        "exp": current_user.get("exp"),
    }


@app.get("/api/inventory", response_model=List[schemas.Drug], dependencies=[Depends(auth.get_current_user)])
def get_inventory(skip: int = 0, limit: int = 1000, db: Session = Depends(get_db)):
    return (
        db.query(models.Drug)
        .filter(models.Drug.quantite > 0)
        .offset(skip)
        .limit(limit)
        .all()
    )


@app.get("/api/catalog", response_model=List[schemas.Drug], dependencies=[Depends(auth.get_current_user)])
def get_catalog(db: Session = Depends(get_db)):
    return db.query(models.Drug).all()


@app.post("/api/drugs/quick-add", response_model=schemas.Drug, dependencies=[Depends(auth.get_current_user)])
def quick_add_drug(drug_info: schemas.DrugCreate, db: Session = Depends(get_db)):
    total_achat_ht = drug_info.prix_achat_ht * drug_info.quantite
    total_ppv = drug_info.ppv * drug_info.quantite

    existing_drug = (
        db.query(models.Drug)
        .filter(models.Drug.designation == drug_info.designation)
        .first()
    )

    if existing_drug:
        existing_drug.quantite += drug_info.quantite
        existing_drug.code_barre = drug_info.code_barre
        existing_drug.prix_achat_ht = drug_info.prix_achat_ht
        existing_drug.ppv = drug_info.ppv
        existing_drug.total_achat_ht += total_achat_ht
        existing_drug.total_ppv += total_ppv
        db.commit()
        db.refresh(existing_drug)
        return existing_drug

    new_drug = models.Drug(
        reference_document="AJOUT_CAISSE",
        designation=drug_info.designation,
        code_barre=drug_info.code_barre,
        quantite=drug_info.quantite,
        prix_achat_ht=drug_info.prix_achat_ht,
        total_achat_ht=total_achat_ht,
        ppv=drug_info.ppv,
        total_ppv=total_ppv,
        tva_pourcentage=7.0,
    )
    db.add(new_drug)
    db.commit()
    db.refresh(new_drug)
    return new_drug


class BLConfirmItem(BaseModel):
    designation: str
    quantite: int = 1
    prix_achat_ht: float = 0.0
    ppv: float = 0.0
    tva_pourcentage: float = 7.0
    ocr_confidence: float = 0.0


class BLConfirmRequest(BaseModel):
    items: List[BLConfirmItem]
    source: str = "OCR Local (Validé Human-in-the-Loop)"


def _commit_bl_items_to_db(items_data: List[Dict[str, Any]], source_label: str, db: Session) -> Dict[str, Any]:
    """Insère/met à jour les lignes BL validées dans SQLite et exporte l'historique Excel."""
    count = 0
    records_for_excel = []
    for row in items_data:
        desig = str(row.get("designation", "")).strip()
        if not desig:
            continue
        qty = max(1, int(row.get("quantite") or 1))
        pph = float(row.get("prix_achat_ht") or 0.0)
        ppv = float(row.get("ppv") or round(pph * 1.33, 2))
        tva = float(row.get("tva_pourcentage", 7.0))

        existing = db.query(models.Drug).filter(models.Drug.designation == desig).first()
        if existing:
            existing.quantite += qty
            existing.prix_achat_ht = pph
            existing.ppv = ppv
            existing.tva_pourcentage = tva
            existing.total_achat_ht = existing.quantite * pph
            existing.total_ppv = existing.quantite * ppv
        else:
            db.add(
                models.Drug(
                    reference_document="BL_OCR_LOCAL",
                    designation=desig,
                    quantite=qty,
                    prix_achat_ht=pph,
                    total_achat_ht=pph * qty,
                    ppv=ppv,
                    total_ppv=ppv * qty,
                    tva_pourcentage=tva,
                )
            )
        count += 1
        records_for_excel.append(
            {
                "Date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                "Source": source_label,
                "Désignation": desig,
                "Quantité": qty,
                "PPH (Achat HT)": pph,
                "PPV (Public)": ppv,
                "TVA (%)": tva,
                "Confiance OCR (%)": float(row.get("ocr_confidence", 0.0)),
            }
        )

    db.commit()

    export_dir = os.path.join(os.path.dirname(__file__), "exports")
    os.makedirs(export_dir, exist_ok=True)
    excel_path = os.path.join(export_dir, "Export_Factures_Batch.xlsx")
    try:
        df_new = pd.DataFrame(records_for_excel)
        if os.path.exists(excel_path):
            df_existing = pd.read_excel(excel_path)
            pd.concat([df_existing, df_new], ignore_index=True).to_excel(excel_path, index=False)
        else:
            df_new.to_excel(excel_path, index=False)
    except Exception as excel_e:
        print("Erreur export Excel:", excel_e)

    return {"count": count, "excel_export": excel_path}


@app.post("/api/bl/preview", dependencies=[Depends(auth.get_current_user)])
async def preview_bl_ocr(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Étape 1 (Human-in-the-Loop) : extrait les lignes du BL par OCR 100 % local
    sans écrire en base, pour permettre au pharmacien de vérifier/éditer avant validation.
    """
    if not file.filename or not file.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise HTTPException(status_code=400, detail="Veuillez uploader une image valide (JPG, PNG, WEBP).")

    try:
        contents = await file.read()
        catalog_names = [r[0] for r in db.query(models.Drug.designation).distinct().all() if r[0]]
        extraction = bl_ocr_extractor.extract_bl_items(image_bytes=contents, catalog_names=catalog_names)
        items = extraction["items"]
        if not items:
            raise HTTPException(
                status_code=422,
                detail="Aucune ligne médicament lisible n'a été détectée sur cette image de Bon de Livraison.",
            )
        return {
            "status": "preview",
            "message": f"{len(items)} médicaments détectés localement (redressement {extraction['skew_angle_deg']}°). Vérifiez puis validez l'entrée en stock.",
            "engine": extraction["engine"],
            "skew_angle_deg": extraction["skew_angle_deg"],
            "count": len(items),
            "items": items,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de l'extraction OCR locale : {e}")


@app.post("/api/bl/confirm", dependencies=[Depends(auth.get_current_user)])
def confirm_bl_import(payload: BLConfirmRequest, db: Session = Depends(get_db)):
    """Étape 2 (Human-in-the-Loop) : enregistre en base SQLite les lignes validées/corrigées."""
    if not payload.items:
        raise HTTPException(status_code=400, detail="Aucune ligne à importer.")
    res = _commit_bl_items_to_db([it.model_dump() for it in payload.items], payload.source, db)
    return {
        "status": "success",
        "message": f"Succès ! {res['count']} médicaments validés ont été ajoutés au stock et exportés vers Excel.",
        "count": res["count"],
        "excel_export": res["excel_export"],
    }


@app.post("/api/upload-bl", dependencies=[Depends(auth.get_current_user)])
async def upload_bl(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise HTTPException(
            status_code=400,
            detail="Veuillez uploader une image valide (JPG, PNG, WEBP).",
        )

    try:
        contents = await file.read()
        catalog_names = [
            r[0] for r in db.query(models.Drug.designation).distinct().all() if r[0]
        ]

        extraction = bl_ocr_extractor.extract_bl_items(
            image_bytes=contents,
            catalog_names=catalog_names,
        )
        extracted_items = extraction["items"]

        if not extracted_items:
            raise HTTPException(
                status_code=422,
                detail="Aucune ligne médicament lisible n'a été détectée sur cette image de Bon de Livraison.",
            )

        res = _commit_bl_items_to_db(extracted_items, "OCR Local (OpenCV + EasyOCR)", db)
        return {
            "status": "success",
            "message": f"Succès ! {res['count']} médicaments extraits localement (redressement {extraction['skew_angle_deg']}°) et ajoutés au stock.",
            "engine": extraction["engine"],
            "skew_angle_deg": extraction["skew_angle_deg"],
            "count": res["count"],
            "items": extracted_items,
            "excel_export": res["excel_export"],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de l'extraction OCR locale : {e}",
        )


@app.post("/api/upload-bl-excel", dependencies=[Depends(auth.get_current_user)])
async def upload_bl_excel(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith((".xls", ".xlsx")):
        raise HTTPException(status_code=400, detail="Veuillez uploader un fichier Excel valide")

    try:
        contents = await file.read()
        df = pd.read_excel(io.BytesIO(contents))

        if "designation" in df.columns:
            df = df[df["designation"] != "--- TOTAL FACTURE ---"].copy()

        df.fillna(0, inplace=True)
        count = 0

        for _, row in df.iterrows():
            desig = str(row.get("designation", row.get("Désignation", "Inconnu"))).strip()
            qty = int(row.get("quantite", row.get("Quantité", 1)))
            pph = float(row.get("prix_achat_ht", row.get("Prix Achat HT", 0)))
            ppv = float(row.get("ppv", row.get("PPV Estimé", 0)))
            tva = float(row.get("tva_pourcentage", 7.0))

            existing = db.query(models.Drug).filter(models.Drug.designation == desig).first()
            if existing:
                existing.quantite += qty
                existing.prix_achat_ht = pph
                existing.ppv = ppv
                existing.tva_pourcentage = tva
                existing.total_achat_ht = existing.quantite * pph
                existing.total_ppv = existing.quantite * ppv
            else:
                db.add(
                    models.Drug(
                        reference_document="IMPORT_EXCEL",
                        designation=desig,
                        quantite=qty,
                        prix_achat_ht=pph,
                        total_achat_ht=float(row.get("total_achat_ht", pph * qty)),
                        ppv=ppv,
                        total_ppv=float(row.get("total_ppv", ppv * qty)),
                        tva_pourcentage=tva,
                    )
                )
            count += 1

        db.commit()
        return {"message": f"Succès ! {count} médicaments ont été importés du fichier Excel."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur Excel: {e}")


@app.delete("/api/reset", dependencies=[Depends(auth.get_current_user)])
def reset_database(db: Session = Depends(get_db)):
    try:
        db.query(models.Sale).delete()
        db.query(models.Drug).delete()
        db.commit()
        return {"message": "Base de données réinitialisée avec succès."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/reset-stock", dependencies=[Depends(auth.get_current_user)])
def reset_stock(db: Session = Depends(get_db)):
    try:
        db.query(models.Drug).update({models.Drug.quantite: 0})
        db.commit()
        return {"message": "Stock vidé avec succès. L'historique des ventes a été conservé."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/sell", response_model=schemas.Sale, dependencies=[Depends(auth.get_current_user)])
def sell_drug(sale_info: schemas.SaleCreate, db: Session = Depends(get_db)):
    drug = db.query(models.Drug).filter(models.Drug.id == sale_info.drug_id).first()
    if not drug:
        raise HTTPException(status_code=404, detail="Drug not found")

    if drug.quantite < sale_info.quantite:
        raise HTTPException(status_code=400, detail="Insufficient stock")

    drug.quantite -= sale_info.quantite
    drug.total_achat_ht = drug.quantite * drug.prix_achat_ht
    drug.total_ppv = drug.quantite * drug.ppv

    sale_record = models.Sale(
        drug_id=drug.id,
        designation=drug.designation,
        quantite=sale_info.quantite,
        prix_vente_unitaire=drug.ppv,
        total_vente=sale_info.quantite * drug.ppv,
        prix_achat_ht=drug.prix_achat_ht,
        marge_brut=(drug.ppv - drug.prix_achat_ht) * sale_info.quantite,
    )

    db.add(sale_record)
    db.commit()
    db.refresh(sale_record)
    return sale_record


@app.get("/api/sales", response_model=List[schemas.Sale], dependencies=[Depends(auth.get_current_user)])
def get_sales(db: Session = Depends(get_db)):
    return (
        db.query(models.Sale)
        .order_by(models.Sale.date_vente.desc())
        .limit(100)
        .all()
    )


@app.get("/api/stats", dependencies=[Depends(auth.get_current_user)])
def get_stats(db: Session = Depends(get_db)):
    sales_by_month = (
        db.query(
            func.strftime("%Y-%m", models.Sale.date_vente).label("month"),
            func.sum(models.Sale.total_vente).label("revenue"),
            func.sum(models.Sale.marge_brut).label("marge"),
        )
        .group_by("month")
        .order_by("month")
        .all()
    )

    month_map = {
        "01": "Jan", "02": "Fév", "03": "Mar", "04": "Avr",
        "05": "Mai", "06": "Juin", "07": "Juil", "08": "Août",
        "09": "Sep", "10": "Oct", "11": "Nov", "12": "Déc",
    }

    chart_data = []
    total_revenue = 0.0
    total_margin = 0.0
    best_month_name = "N/A"
    best_month_rev = 0.0

    for row in sales_by_month:
        if not row.month:
            continue
        yr, mth = row.month.split("-")
        month_name = f"{month_map.get(mth, mth)} {yr[2:]}"
        rev = float(row.revenue or 0)
        marge = float(row.marge or 0)

        chart_data.append({"name": month_name, "revenue": rev, "marge": marge})
        total_revenue += rev
        total_margin += marge
        if rev > best_month_rev:
            best_month_rev = rev
            best_month_name = month_name

    top_drug_query = (
        db.query(
            models.Sale.designation,
            func.sum(models.Sale.quantite).label("total_qty"),
        )
        .group_by(models.Sale.designation)
        .order_by(func.sum(models.Sale.quantite).desc())
        .first()
    )

    top_drug = top_drug_query.designation if top_drug_query else "N/A"

    return {
        "monthly_data": chart_data,
        "total_revenue": total_revenue,
        "total_margin": total_margin,
        "best_month": best_month_name,
        "top_drug": top_drug,
    }

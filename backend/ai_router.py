"""
Routeur IA & Machine Learning (100 % local — zéro API cloud externe) :
- POST /api/scan-ordonnance : OCR local (OpenCV + EasyOCR) + Fuzzy Matching RapidFuzz sur le stock.
- GET  /api/ml/predictions  : Prédiction des risques de rupture sous 7 jours (Random Forest).
- POST /api/ml/retrain      : Ré-entraînement du modèle Random Forest sur l'historique SQLite.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

import auth
import ml_predictor
import models
import ocr_engine
from database import get_db

router = APIRouter(dependencies=[Depends(auth.get_current_user)])


@router.post("/scan-ordonnance")
async def scan_ordonnance(file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        content = await file.read()
        raw_texts = ocr_engine.process_prescription(content)

        all_drugs = db.query(models.Drug).all()
        drug_names = {}
        for d in all_drugs:
            if d.designation not in drug_names or d.quantite > drug_names[d.designation].quantite:
                drug_names[d.designation] = d

        results = []
        seen = set()

        for text in raw_texts:
            if len(text) < 4:
                continue
            best_match = process.extractOne(text.upper(), list(drug_names.keys()), scorer=fuzz.token_sort_ratio)
            if not best_match:
                continue

            matched_name, score, _ = best_match
            if score >= 62.0 and matched_name not in seen:
                seen.add(matched_name)
                db_drug = drug_names[matched_name]
                results.append(
                    {
                        "prescrit": text,
                        "trouve_en_stock": db_drug.quantite > 0,
                        "details_stock": {
                            "id": db_drug.id,
                            "designation": db_drug.designation,
                            "quantite": db_drug.quantite,
                            "ppv": db_drug.ppv,
                            "prix_achat_ht": db_drug.prix_achat_ht,
                        },
                        "confiance": round(float(score), 1),
                    }
                )

        return {
            "status": "success",
            "engine": "OpenCV + EasyOCR + RapidFuzz (100% Local)",
            "raw_lines_count": len(raw_texts),
            "data": results,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur pipeline OCR local : {e}")


@router.get("/ml/predictions")
def get_ml_stockout_predictions(
    top_n: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Retourne les prédictions Random Forest de risque de rupture de stock sous 7 jours."""
    try:
        return ml_predictor.predict_stockout_risks(db, top_n=top_n)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur prédiction ML : {e}")


@router.post("/ml/retrain")
def retrain_ml_stockout_model(db: Session = Depends(get_db)):
    """Ré-entraîne le modèle Random Forest directement sur les transactions SQLite."""
    try:
        metrics = ml_predictor.train_stockout_model(db)
        return {
            "status": "success",
            "message": "Modèle Random Forest ré-entraîné avec succès sur l'historique SQLite.",
            "metrics": metrics,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur entraînement ML : {e}")

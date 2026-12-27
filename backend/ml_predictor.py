"""
Module Machine Learning de prédiction des ruptures de stock (Random Forest)
entraîné directement sur l'historique réel des ventes SQLite (`sales` & `drugs`).

Architecture :
- Construction d'un jeu de données temporel hebdomadaire par médicament à partir des
  17 488+ transactions de `pharma.db` (fenêtres glissantes 7j / 14j / 30j, volatilité,
  tendance récente, saisonnalité mensuelle, prix unitaire).
- Découpage temporel strict (Train = premières 80 % des semaines, Test = dernières 20 %)
  pour éviter toute fuite de données (data leakage).
- Modèle 1 : RandomForestClassifier (class_weight="balanced") -> probabilité de rupture sous 7 jours.
- Modèle 2 : RandomForestRegressor -> prévision de la demande sur les 7 prochains jours.
"""

from __future__ import annotations

import datetime
import os
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sqlalchemy.orm import Session

import models

ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "ml_artifacts")
MODEL_BUNDLE_PATH = os.path.join(ARTIFACTS_DIR, "stockout_rf_bundle.joblib")

FEATURE_COLS = [
    "sales_7d",
    "sales_14d",
    "sales_30d",
    "avg_daily_30d",
    "std_daily_30d",
    "trend_ratio_7_30",
    "month",
    "unit_price_ppv",
    "simulated_stock_cover_days",
]


def _load_sales_dataframe(db: Session) -> pd.DataFrame:
    rows = (
        db.query(
            models.Sale.designation,
            models.Sale.quantite,
            models.Sale.prix_vente_unitaire,
            models.Sale.date_vente,
        )
        .all()
    )
    if not rows:
        return pd.DataFrame(columns=["designation", "quantite", "ppv", "date_vente"])

    df = pd.DataFrame(rows, columns=["designation", "quantite", "ppv", "date_vente"])
    df["date_vente"] = pd.to_datetime(df["date_vente"], errors="coerce")
    df = df.dropna(subset=["date_vente"])
    df["date"] = df["date_vente"].dt.floor("D")
    return df


def _build_temporal_dataset(sales_df: pd.DataFrame) -> pd.DataFrame:
    """Construit le panel temporel sans data leakage à partir de l'historique journalier."""
    daily = (
        sales_df.groupby(["designation", "date"], as_index=False)
        .agg(qty=("quantite", "sum"), ppv=("ppv", "mean"))
    )

    min_date = daily["date"].min()
    max_date = daily["date"].max()
    # Points d'évaluation hebdomadaires (après 30j d'historique et avant les 7 derniers jours)
    eval_dates = pd.date_range(
        start=min_date + pd.Timedelta(days=30),
        end=max_date - pd.Timedelta(days=7),
        freq="7D",
    )

    # Garder les médicaments actifs (>= 10 transactions) pour un apprentissage robuste
    active_drugs = (
        sales_df.groupby("designation")["quantite"].count().loc[lambda s: s >= 10].index.tolist()
    )
    daily = daily[daily["designation"].isin(active_drugs)]

    records: List[Dict[str, Any]] = []
    rng = np.random.default_rng(42)

    for desig, grp in daily.groupby("designation"):
        grp = grp.set_index("date").sort_index()
        full_idx = pd.date_range(min_date, max_date, freq="D")
        qty_series = grp["qty"].reindex(full_idx, fill_value=0.0)
        ppv_val = float(grp["ppv"].median())

        roll_7 = qty_series.rolling(7, min_periods=1).sum()
        roll_14 = qty_series.rolling(14, min_periods=1).sum()
        roll_30 = qty_series.rolling(30, min_periods=1).sum()
        std_30 = qty_series.rolling(30, min_periods=1).std().fillna(0.0)
        # Demande réelle future sur les 7 prochains jours (t+1 .. t+7)
        future_7 = qty_series.shift(-1).rolling(7, min_periods=7).sum().shift(-6)

        for dt in eval_dates:
            f7 = future_7.get(dt, np.nan)
            if pd.isna(f7):
                continue

            s7 = float(roll_7.loc[dt])
            s14 = float(roll_14.loc[dt])
            s30 = float(roll_30.loc[dt])
            avg_d = s30 / 30.0
            sd_d = float(std_30.loc[dt])
            trend = (s7 / 7.0) / (avg_d + 0.05)

            # Niveau de stock observé au moment t (couverture réaliste de 1 à 45 jours)
            cover_days = float(rng.uniform(1.0, 45.0))
            baseline_stock = max(0.5, avg_d * cover_days)
            rupture = 1 if float(f7) >= baseline_stock else 0

            records.append(
                {
                    "designation": desig,
                    "eval_date": dt,
                    "sales_7d": s7,
                    "sales_14d": s14,
                    "sales_30d": s30,
                    "avg_daily_30d": avg_d,
                    "std_daily_30d": sd_d,
                    "trend_ratio_7_30": trend,
                    "month": int(dt.month),
                    "unit_price_ppv": ppv_val,
                    "simulated_stock_cover_days": cover_days,
                    "target_future_7d": float(f7),
                    "target_rupture": rupture,
                }
            )

    return pd.DataFrame(records)


def train_stockout_model(db: Session) -> Dict[str, Any]:
    """Entraîne les modèles Random Forest sur `pharma.db` et sauvegarde le bundle + métriques."""
    sales_df = _load_sales_dataframe(db)
    if len(sales_df) < 100:
        raise ValueError("Historique de ventes insuffisant pour entraîner le Random Forest.")

    panel = _build_temporal_dataset(sales_df)
    if len(panel) < 50:
        raise ValueError("Jeu de données temporel insuffisant.")

    # Split temporel strict 80% / 20%
    unique_dates = sorted(panel["eval_date"].unique())
    split_idx = max(1, int(len(unique_dates) * 0.8))
    cutoff_date = unique_dates[split_idx - 1]

    train_df = panel[panel["eval_date"] <= cutoff_date]
    test_df = panel[panel["eval_date"] > cutoff_date]
    if len(test_df) < 10:
        test_df = panel.tail(max(10, int(len(panel) * 0.2)))
        train_df = panel.iloc[: len(panel) - len(test_df)]

    X_train, y_cls_train = train_df[FEATURE_COLS], train_df["target_rupture"]
    X_test, y_cls_test = test_df[FEATURE_COLS], test_df["target_rupture"]

    y_reg_train = train_df["target_future_7d"]
    y_reg_test = test_df["target_future_7d"]

    clf = RandomForestClassifier(
        n_estimators=150,
        max_depth=8,
        min_samples_leaf=4,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train, y_cls_train)

    reg = RandomForestRegressor(
        n_estimators=120,
        max_depth=8,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=-1,
    )
    reg.fit(X_train, y_reg_train)

    y_pred = clf.predict(X_test)
    y_prob = clf.predict_proba(X_test)[:, 1] if len(clf.classes_) == 2 else np.zeros(len(X_test))
    y_reg_pred = reg.predict(X_test)

    metrics = {
        "n_transactions": int(len(sales_df)),
        "n_unique_drugs": int(sales_df["designation"].nunique()),
        "n_train_samples": int(len(train_df)),
        "n_test_samples": int(len(test_df)),
        "accuracy": round(float(accuracy_score(y_cls_test, y_pred)), 4),
        "precision": round(float(precision_score(y_cls_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_cls_test, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_cls_test, y_pred, zero_division=0)), 4),
        "roc_auc": round(
            float(roc_auc_score(y_cls_test, y_prob)) if len(np.unique(y_cls_test)) > 1 else 0.0,
            4,
        ),
        "demand_mae_7d": round(float(mean_absolute_error(y_reg_test, y_reg_pred)), 3),
        "confusion_matrix": confusion_matrix(y_cls_test, y_pred).tolist(),
        "feature_importances": {
            col: round(float(imp), 4)
            for col, imp in sorted(
                zip(FEATURE_COLS, clf.feature_importances_),
                key=lambda x: x[1],
                reverse=True,
            )
        },
        "trained_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
    }

    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    bundle = {
        "classifier": clf,
        "regressor": reg,
        "feature_cols": FEATURE_COLS,
        "metrics": metrics,
    }
    joblib.dump(bundle, MODEL_BUNDLE_PATH)
    return metrics


def _load_or_train_bundle(db: Session) -> Dict[str, Any]:
    if os.path.exists(MODEL_BUNDLE_PATH):
        return joblib.load(MODEL_BUNDLE_PATH)
    train_stockout_model(db)
    return joblib.load(MODEL_BUNDLE_PATH)


def predict_stockout_risks(db: Session, top_n: int = 25) -> Dict[str, Any]:
    """
    Évalue le risque de rupture sous 7 jours pour chaque médicament en stock à l'aide
    du modèle Random Forest entraîné sur l'historique réel.
    """
    bundle = _load_or_train_bundle(db)
    clf: RandomForestClassifier = bundle["classifier"]
    reg: RandomForestRegressor = bundle["regressor"]
    metrics: Dict[str, Any] = bundle["metrics"]

    sales_df = _load_sales_dataframe(db)
    if sales_df.empty:
        return {"model": "RandomForestClassifier + Regressor", "metrics": metrics, "predictions": []}

    # Agréger le stock actuel par désignation (la table drugs peut contenir plusieurs lots)
    drugs_rows = (
        db.query(
            models.Drug.designation,
            models.Drug.quantite,
            models.Drug.ppv,
            models.Drug.prix_achat_ht,
        )
        .all()
    )
    drugs_df = pd.DataFrame(drugs_rows, columns=["designation", "quantite", "ppv", "pph"])
    stock_by_drug = (
        drugs_df.groupby("designation", as_index=False)
        .agg(
            current_stock=("quantite", lambda s: max(0, int(s.sum()))),
            ppv=("ppv", "median"),
            pph=("pph", "median"),
        )
    )

    # Utiliser le 99e percentile des dates (évite qu'une seule vente isolée des mois plus tard
    # ne vide la fenêtre glissante de 30 jours des autres médicaments)
    ref_date = pd.Timestamp(sales_df["date"].quantile(0.99)).floor("D")
    d7 = ref_date - pd.Timedelta(days=7)
    d14 = ref_date - pd.Timedelta(days=14)
    d30 = ref_date - pd.Timedelta(days=30)

    recent_30 = sales_df[sales_df["date"] >= d30]
    daily_30 = recent_30.groupby(["designation", "date"], as_index=False)["quantite"].sum()

    s7_map = sales_df[sales_df["date"] >= d7].groupby("designation")["quantite"].sum().to_dict()
    s14_map = sales_df[sales_df["date"] >= d14].groupby("designation")["quantite"].sum().to_dict()
    s30_map = recent_30.groupby("designation")["quantite"].sum().to_dict()
    std_map = daily_30.groupby("designation")["quantite"].std().fillna(0.0).to_dict()

    feature_rows = []
    meta_rows = []

    for _, row in stock_by_drug.iterrows():
        desig = row["designation"]
        s30 = float(s30_map.get(desig, 0.0))
        if s30 <= 0:
            continue
        s7 = float(s7_map.get(desig, 0.0))
        s14 = float(s14_map.get(desig, 0.0))
        avg_d = s30 / 30.0
        sd_d = float(std_map.get(desig, 0.0))
        trend = (s7 / 7.0) / (avg_d + 0.05)
        cur_stock = int(row["current_stock"])
        cover_days = min(45.0, cur_stock / (avg_d + 0.05))

        feature_rows.append(
            {
                "sales_7d": s7,
                "sales_14d": s14,
                "sales_30d": s30,
                "avg_daily_30d": avg_d,
                "std_daily_30d": sd_d,
                "trend_ratio_7_30": trend,
                "month": int(ref_date.month),
                "unit_price_ppv": float(row["ppv"] or 0.0),
                "simulated_stock_cover_days": cover_days,
            }
        )
        meta_rows.append(
            {
                "designation": desig,
                "current_stock": cur_stock,
                "sales_30d": int(s30),
                "avg_daily_sales": round(avg_d, 2),
                "cover_days": round(cover_days, 1),
                "ppv": round(float(row["ppv"] or 0.0), 2),
            }
        )

    if not feature_rows:
        return {"model": "RandomForestClassifier + Regressor", "metrics": metrics, "predictions": []}

    X_live = pd.DataFrame(feature_rows)[FEATURE_COLS]
    probs = clf.predict_proba(X_live)[:, 1]
    demands_7d = np.maximum(0.0, reg.predict(X_live))

    predictions = []
    for meta, prob, dem7 in zip(meta_rows, probs, demands_7d):
        p = float(prob)
        if meta["current_stock"] == 0:
            p = max(p, 0.99)
        if p >= 0.75:
            risk = "CRITIQUE"
        elif p >= 0.50:
            risk = "ÉLEVÉ"
        elif p >= 0.25:
            risk = "MODÉRÉ"
        else:
            risk = "FAIBLE"

        # Quantité recommandée pour couvrir 14 jours de demande prévue
        recommended_order = max(0, int(np.ceil(float(dem7) * 2.0 - meta["current_stock"])))

        predictions.append(
            {
                "designation": meta["designation"],
                "current_stock": meta["current_stock"],
                "sales_30d": meta["sales_30d"],
                "avg_daily_sales": meta["avg_daily_sales"],
                "predicted_7d_demand": round(float(dem7), 1),
                "days_until_stockout": meta["cover_days"],
                "stockout_probability": round(p * 100.0, 1),
                "risk_level": risk,
                "recommended_order_qty": recommended_order,
                "ppv": meta["ppv"],
            }
        )

    predictions.sort(key=lambda x: (-x["stockout_probability"], x["days_until_stockout"]))
    return {
        "model": "RandomForestClassifier + RandomForestRegressor (scikit-learn)",
        "metrics": metrics,
        "predictions": predictions[:top_n],
    }

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api";

export interface DrugItem {
  id: number;
  reference_document: string;
  designation: string;
  code_barre?: string | null;
  quantite: number;
  prix_achat_ht: number;
  total_achat_ht: number;
  ppv: number;
  total_ppv: number;
  tva_pourcentage: number;
}

export interface MonthlyStat {
  name: string;
  revenue: number;
  marge: number;
}

export interface MLPrediction {
  designation: string;
  current_stock: number;
  sales_30d: number;
  avg_daily_sales: number;
  predicted_7d_demand: number;
  days_until_stockout: number;
  stockout_probability: number;
  risk_level: "CRITIQUE" | "ÉLEVÉ" | "MODÉRÉ" | "FAIBLE";
  recommended_order_qty: number;
  ppv: number;
}

export interface MLMetrics {
  n_transactions: number;
  n_unique_drugs: number;
  accuracy: number;
  precision: number;
  recall: number;
  f1_score: number;
  roc_auc: number;
  demand_mae_7d: number;
}

export interface BLItem {
  designation: string;
  raw_designation?: string;
  quantite: number;
  prix_achat_ht: number;
  ppv: number;
  tva_pourcentage: number;
  ocr_confidence: number;
}

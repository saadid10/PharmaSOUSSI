"use client";

import { useState, useEffect } from "react";
import axios from "axios";
import { Upload, FileSpreadsheet, CheckCircle2, AlertCircle, ScanLine, Trash2, Plus, Check } from "lucide-react";
import BarcodeScanner from "@/components/BarcodeScanner";
import { API_BASE, BLItem, DrugItem } from "@/lib/api";

export default function BonDeLivraison() {
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error", text: string } | null>(null);
  const [extractedItems, setExtractedItems] = useState<BLItem[]>([]);
  const [ocrMeta, setOcrMeta] = useState<{ engine?: string; skew?: number } | null>(null);
  const [confirming, setConfirming] = useState(false);
  
  // Manual Add State
  const [showManualAdd, setShowManualAdd] = useState(false);
  const [showScanner, setShowScanner] = useState(false);
  const [catalog, setCatalog] = useState<DrugItem[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [newDrug, setNewDrug] = useState({
    code_barre: "",
    designation: "",
    quantite: 1,
    prix_achat_ht: 0,
    ppv: 0
  });

  // Fetch catalog on mount for autocomplete
  useEffect(() => {
    axios.get<DrugItem[]>(`${API_BASE}/catalog`).then(res => setCatalog(res.data)).catch(console.error);
  }, []);

  const handleManualAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await axios.post<DrugItem>(`${API_BASE}/drugs/quick-add`, newDrug);
      setMessage({ type: "success", text: `Le médicament ${res.data.designation} a été ajouté au stock.` });
      setShowManualAdd(false);
      setNewDrug({ code_barre: "", designation: "", quantite: 1, prix_achat_ht: 0, ppv: 0 });
    } catch {
      setMessage({ type: "error", text: "Erreur lors de l'ajout manuel." });
    }
    setLoading(false);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      setFile(e.target.files[0]);
      setMessage(null);
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    
    setLoading(true);
    setMessage(null);
    
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await axios.post(`${API_BASE}/bl/preview`, formData, {
        headers: {
          "Content-Type": "multipart/form-data"
        }
      });
      setMessage({ type: "success", text: res.data.message });
      setExtractedItems(res.data.items || []);
      setOcrMeta({ engine: res.data.engine, skew: res.data.skew_angle_deg });
      setFile(null);
    } catch (err: unknown) {
      const detail = axios.isAxiosError(err) ? err.response?.data?.detail : undefined;
      setMessage({ type: "error", text: detail || "Erreur lors de l'extraction OCR." });
    }
    setLoading(false);
  };

  const updateRowField = (idx: number, field: keyof BLItem, value: string | number) => {
    setExtractedItems((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row))
    );
  };

  const removeRow = (idx: number) => {
    setExtractedItems((prev) => prev.filter((_, i) => i !== idx));
  };

  const addEmptyRow = () => {
    setExtractedItems((prev) => [
      ...prev,
      { designation: "", quantite: 1, prix_achat_ht: 0, ppv: 0, tva_pourcentage: 7, ocr_confidence: 100 }
    ]);
  };

  const handleConfirmImport = async () => {
    const validItems = extractedItems.filter((it) => it.designation && it.designation.trim().length > 0);
    if (validItems.length === 0) return;
    setConfirming(true);
    try {
      const res = await axios.post(`${API_BASE}/bl/confirm`, {
        items: validItems.map((it) => ({
          designation: it.designation.trim(),
          quantite: Number(it.quantite) || 1,
          prix_achat_ht: Number(it.prix_achat_ht) || 0,
          ppv: Number(it.ppv) || 0,
          tva_pourcentage: Number(it.tva_pourcentage) || 0,
          ocr_confidence: Number(it.ocr_confidence) || 0
        }))
      });
      setMessage({ type: "success", text: res.data.message });
      setExtractedItems([]);
      setOcrMeta(null);
    } catch (err: unknown) {
      const detail = axios.isAxiosError(err) ? err.response?.data?.detail : undefined;
      setMessage({ type: "error", text: detail || "Erreur lors de la validation." });
    }
    setConfirming(false);
  };

  return (
    <div className="p-8 min-h-[calc(100vh-60px)] overflow-y-auto flex flex-col">
      <div className="mb-8">
        <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-teal-400">
          Achats &amp; Bons de Livraison
        </h1>
        <p className="text-slate-400 mt-1">OCR 100 % local (OpenCV + EasyOCR) pour automatiser l&apos;entrée en stock depuis vos BL papier.</p>
      </div>

      <div className="flex-1 flex flex-col items-center justify-center">
        <div className="bg-[#0f172a] p-8 rounded-xl border border-slate-800 shadow-xl max-w-lg w-full flex flex-col items-center">
          
          <div className="w-20 h-20 bg-blue-500/10 rounded-full flex items-center justify-center mb-6">
            <FileSpreadsheet className="text-blue-400" size={40} />
          </div>
          
          <h2 className="text-xl font-bold text-slate-200 mb-2">Scanner un BL</h2>
          <p className="text-slate-400 text-center mb-8 text-sm">
            Prenez en photo votre Bon de Livraison papier ou glissez l&apos;image ici. Le système va extraire les médicaments et les ajouter au stock.
          </p>

          <label className="w-full relative cursor-pointer group">
            <div className={`w-full h-32 border-2 border-dashed rounded-xl flex flex-col items-center justify-center transition-colors ${file ? 'border-teal-500 bg-teal-500/5' : 'border-slate-700 hover:border-blue-500 hover:bg-slate-800/50'}`}>
              <Upload className={`mb-2 ${file ? 'text-teal-400' : 'text-slate-500 group-hover:text-blue-400'}`} size={24} />
              <span className={`font-medium text-center px-4 ${file ? 'text-teal-400' : 'text-slate-400 group-hover:text-blue-400'}`}>
                {file ? file.name : "Prendre en photo / Sélectionner l'image du BL"}
              </span>
            </div>
            <input 
              type="file" 
              accept="image/jpeg,image/png,image/webp" 
              capture="environment"
              className="hidden" 
              onChange={handleFileChange}
            />
          </label>

          {message && (
            <div className={`mt-6 w-full p-4 rounded-lg flex items-start gap-3 ${message.type === 'success' ? 'bg-emerald-500/10 border border-emerald-500/20 text-emerald-400' : 'bg-red-500/10 border border-red-500/20 text-red-400'}`}>
              {message.type === 'success' ? <CheckCircle2 className="mt-0.5 shrink-0" size={18} /> : <AlertCircle className="mt-0.5 shrink-0" size={18} />}
              <p className="text-sm font-medium">{message.text}</p>
            </div>
          )}

          <div className="flex gap-4 w-full mt-8">
            <button
              onClick={() => setShowManualAdd(true)}
              className="flex-1 flex items-center justify-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white py-3 rounded-lg font-bold shadow-lg shadow-emerald-500/20 transition-all text-xs"
            >
              AJOUT MANUEL
            </button>
            <button
              onClick={handleUpload}
              disabled={!file || loading}
              className="flex-1 flex items-center justify-center gap-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed text-white py-3 rounded-lg font-bold shadow-lg shadow-blue-500/20 transition-all text-xs"
            >
              {loading ? "Analyse..." : "EXTRACTION AUTO"}
            </button>
            <label className="flex-1 flex items-center justify-center gap-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-white py-3 rounded-lg font-bold cursor-pointer transition-all text-xs">
              <FileSpreadsheet size={16} />
              EXCEL
              <input type="file" accept=".xls,.xlsx" className="hidden" onChange={async (e) => {
                if (e.target.files && e.target.files.length > 0) {
                  const formData = new FormData();
                  formData.append("file", e.target.files[0]);
                  setLoading(true);
                  try {
                    const res = await axios.post(`${API_BASE}/upload-bl-excel`, formData);
                    setMessage({ type: "success", text: res.data.message });
                  } catch (err: unknown) {
                    const detail = axios.isAxiosError(err) ? err.response?.data?.detail : undefined;
                    setMessage({ type: "error", text: detail || "Erreur" });
                  }
                  setLoading(false);
                }
              }} />
            </label>
          </div>
        </div>

        {extractedItems.length > 0 && (
          <div className="bg-[#0f172a] p-6 rounded-xl border border-teal-500/30 shadow-xl w-full max-w-5xl mt-6">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h3 className="text-lg font-bold text-white">
                  Vérification Human-in-the-Loop ({extractedItems.length} lignes extraites)
                </h3>
                <p className="text-xs text-teal-400">
                  Moteur : {ocrMeta?.engine || "EasyOCR + OpenCV (100% Local)"} · Redressement : {ocrMeta?.skew ?? 0}°
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={addEmptyRow}
                  className="flex items-center gap-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 px-3 py-2 rounded-lg text-xs font-semibold transition-colors"
                >
                  <Plus size={14} /> Ajouter une ligne
                </button>
                <button
                  type="button"
                  onClick={handleConfirmImport}
                  disabled={confirming}
                  className="flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-xs font-bold shadow-lg shadow-emerald-500/20 transition-colors"
                >
                  <Check size={15} /> {confirming ? "Validation..." : "Valider et Ajouter au Stock"}
                </button>
              </div>
            </div>
            <div className="overflow-x-auto max-h-96 overflow-y-auto">
              <table className="w-full text-sm text-left text-slate-300">
                <thead className="text-xs uppercase bg-slate-800/80 text-slate-400 sticky top-0 z-10">
                  <tr>
                    <th className="px-2 py-2">Désignation</th>
                    <th className="px-2 py-2 w-20 text-right">Qté</th>
                    <th className="px-2 py-2 w-28 text-right">PPH HT</th>
                    <th className="px-2 py-2 w-28 text-right">PPV</th>
                    <th className="px-2 py-2 w-20 text-right">TVA %</th>
                    <th className="px-2 py-2 w-20 text-right">Conf.</th>
                    <th className="px-2 py-2 w-10"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {extractedItems.map((it, idx) => (
                    <tr key={idx} className="hover:bg-slate-800/40">
                      <td className="px-2 py-1.5">
                        <input
                          type="text"
                          value={it.designation}
                          onChange={(e) => updateRowField(idx, "designation", e.target.value)}
                          className="w-full bg-slate-900/80 border border-slate-700/80 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-teal-500"
                        />
                      </td>
                      <td className="px-2 py-1.5">
                        <input
                          type="number"
                          min="1"
                          value={it.quantite}
                          onChange={(e) => updateRowField(idx, "quantite", parseInt(e.target.value) || 1)}
                          className="w-full bg-slate-900/80 border border-slate-700/80 rounded px-2 py-1 text-right text-white text-xs focus:outline-none focus:border-teal-500"
                        />
                      </td>
                      <td className="px-2 py-1.5">
                        <input
                          type="number"
                          step="0.01"
                          value={it.prix_achat_ht}
                          onChange={(e) => updateRowField(idx, "prix_achat_ht", parseFloat(e.target.value) || 0)}
                          className="w-full bg-slate-900/80 border border-slate-700/80 rounded px-2 py-1 text-right text-white text-xs focus:outline-none focus:border-teal-500"
                        />
                      </td>
                      <td className="px-2 py-1.5">
                        <input
                          type="number"
                          step="0.01"
                          value={it.ppv}
                          onChange={(e) => updateRowField(idx, "ppv", parseFloat(e.target.value) || 0)}
                          className="w-full bg-slate-900/80 border border-slate-700/80 rounded px-2 py-1 text-right text-teal-400 text-xs focus:outline-none focus:border-teal-500"
                        />
                      </td>
                      <td className="px-2 py-1.5">
                        <input
                          type="number"
                          step="1"
                          value={it.tva_pourcentage}
                          onChange={(e) => updateRowField(idx, "tva_pourcentage", parseFloat(e.target.value) || 0)}
                          className="w-full bg-slate-900/80 border border-slate-700/80 rounded px-2 py-1 text-right text-slate-300 text-xs focus:outline-none focus:border-teal-500"
                        />
                      </td>
                      <td className="px-2 py-1.5 text-right text-xs text-slate-400">{it.ocr_confidence}%</td>
                      <td className="px-2 py-1.5 text-center">
                        <button
                          type="button"
                          onClick={() => removeRow(idx)}
                          className="text-slate-500 hover:text-red-400 p-1 rounded transition-colors"
                          title="Supprimer cette ligne"
                        >
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Quick Add Modal */}
      {showManualAdd && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-40 p-4">
          <div className="bg-[#0f172a] rounded-xl border border-slate-700 p-6 w-full max-w-md shadow-2xl">
            <h2 className="text-xl font-bold text-white mb-2">Ajouter un médicament</h2>
            <p className="text-slate-400 text-sm mb-6">
              Saisissez les informations du médicament ou scannez le code-barre.
            </p>
            
            <form onSubmit={handleManualAdd} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-1">Code-Barre</label>
                <div className="flex gap-2">
                  <input 
                    type="text" 
                    value={newDrug.code_barre}
                    onChange={e => setNewDrug({...newDrug, code_barre: e.target.value})}
                    className="flex-1 bg-slate-800 border border-slate-700 rounded-lg py-2 px-3 text-white focus:outline-none focus:border-blue-500"
                    autoFocus
                  />
                  <button 
                    type="button"
                    onClick={() => setShowScanner(true)}
                    className="bg-blue-600 hover:bg-blue-500 text-white px-3 rounded-lg flex items-center justify-center transition-colors"
                  >
                    <ScanLine size={18} />
                  </button>
                </div>
              </div>
              <div className="relative">
                <label className="block text-sm font-medium text-slate-300 mb-1">Désignation (Nom)</label>
                <input 
                  type="text" 
                  required
                  value={newDrug.designation}
                  onFocus={() => setShowSuggestions(true)}
                  onChange={e => {
                    setNewDrug({...newDrug, designation: e.target.value});
                    setShowSuggestions(true);
                  }}
                  className="w-full bg-slate-800 border border-slate-700 rounded-lg py-2 px-3 text-white focus:outline-none focus:border-blue-500 relative z-20"
                />
                
                {/* Autocomplete Suggestions */}
                {showSuggestions && newDrug.designation.length > 1 && (
                  <>
                    <div className="fixed inset-0 z-10" onClick={() => setShowSuggestions(false)}></div>
                    <div className="absolute top-full left-0 right-0 mt-1 bg-slate-800 border border-slate-700 rounded-lg shadow-xl max-h-48 overflow-y-auto z-30">
                      {catalog
                        .filter(item => item.designation.toLowerCase().includes(newDrug.designation.toLowerCase()))
                        .slice(0, 20)
                        .map(item => (
                          <div 
                            key={item.id}
                            className="p-2 border-b border-slate-700/50 hover:bg-slate-700 cursor-pointer flex justify-between items-center"
                            onClick={() => {
                              setNewDrug({
                                ...newDrug,
                                designation: item.designation,
                                prix_achat_ht: item.prix_achat_ht || 0,
                                ppv: item.ppv || 0
                              });
                              setShowSuggestions(false);
                            }}
                          >
                            <span className="text-white text-sm">{item.designation}</span>
                            <span className="text-xs text-teal-400">{item.ppv} MAD</span>
                          </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-1">Prix Achat (HT)</label>
                  <input 
                    type="number" 
                    step="0.01"
                    required
                    value={newDrug.prix_achat_ht || ""}
                    onChange={e => setNewDrug({...newDrug, prix_achat_ht: parseFloat(e.target.value)})}
                    className="w-full bg-slate-800 border border-slate-700 rounded-lg py-2 px-3 text-white focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-1">Prix Vente (PPV)</label>
                  <input 
                    type="number" 
                    step="0.01"
                    required
                    value={newDrug.ppv || ""}
                    onChange={e => setNewDrug({...newDrug, ppv: parseFloat(e.target.value)})}
                    className="w-full bg-slate-800 border border-slate-700 rounded-lg py-2 px-3 text-white focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-1">Quantité en Stock</label>
                <input 
                  type="number" 
                  required
                  min="1"
                  value={newDrug.quantite}
                  onChange={e => setNewDrug({...newDrug, quantite: parseInt(e.target.value)})}
                  className="w-full bg-slate-800 border border-slate-700 rounded-lg py-2 px-3 text-white focus:outline-none focus:border-blue-500"
                />
              </div>
              
              <div className="flex gap-3 mt-6 pt-4 border-t border-slate-800">
                <button 
                  type="button"
                  onClick={() => setShowManualAdd(false)}
                  className="flex-1 bg-slate-800 hover:bg-slate-700 text-white py-2.5 rounded-lg font-medium transition-colors"
                >
                  Annuler
                </button>
                <button 
                  type="submit"
                  disabled={loading}
                  className="flex-1 bg-teal-600 hover:bg-teal-500 text-white py-2.5 rounded-lg font-medium transition-colors disabled:opacity-50"
                >
                  {loading ? "Enregistrement..." : "Ajouter au Stock"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showScanner && (
        <div className="fixed inset-0 z-50">
          <BarcodeScanner 
            onScan={(code) => {
              setNewDrug({...newDrug, code_barre: code});
              setShowScanner(false);
            }} 
            onClose={() => setShowScanner(false)} 
          />
        </div>
      )}
    </div>
  );
}

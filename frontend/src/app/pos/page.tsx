"use client";

import { useState, useEffect } from "react";
import axios from "axios";
import { Search, ShoppingCart, ScanLine, Trash2, CreditCard, Plus, Minus } from "lucide-react";
import BarcodeScanner from "@/components/BarcodeScanner";
import { API_BASE, DrugItem } from "@/lib/api";

interface CartItem extends DrugItem {
  quantite_achat: number;
}

export default function POS() {
  const [inventory, setInventory] = useState<DrugItem[]>([]);
  const [catalog, setCatalog] = useState<DrugItem[]>([]);
  const [search, setSearch] = useState("");
  const [cart, setCart] = useState<CartItem[]>([]);
  const [showScanner, setShowScanner] = useState(false);
  const [loading, setLoading] = useState(false);
  const [unknownBarcode, setUnknownBarcode] = useState<string | null>(null);
  const [newDrug, setNewDrug] = useState({
    designation: "",
    quantite: 1,
    prix_achat_ht: 0,
    ppv: 0
  });
  const [showSuggestions, setShowSuggestions] = useState(false);

  useEffect(() => {
    fetchInventory();
    fetchCatalog();
  }, []);

  const fetchInventory = async () => {
    try {
      const res = await axios.get<DrugItem[]>(`${API_BASE}/inventory`);
      setInventory(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchCatalog = async () => {
    try {
      const res = await axios.get<DrugItem[]>(`${API_BASE}/catalog`);
      setCatalog(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const filteredInventory = inventory.filter(drug => 
    drug.designation.toLowerCase().includes(search.toLowerCase()) || 
    (drug.code_barre && drug.code_barre.includes(search))
  );

  const addToCart = (drug: DrugItem) => {
    const existing = cart.find(item => item.id === drug.id);
    if (existing) {
      if (existing.quantite_achat < drug.quantite) {
        setCart(cart.map(item => item.id === drug.id ? { ...item, quantite_achat: item.quantite_achat + 1 } : item));
      } else {
        alert("Stock insuffisant pour " + drug.designation);
      }
    } else {
      if (drug.quantite > 0) {
        setCart([...cart, { ...drug, quantite_achat: 1 }]);
      } else {
        alert("Rupture de stock pour " + drug.designation);
      }
    }
  };

  const removeFromCart = (id: number) => {
    setCart(cart.filter(item => item.id !== id));
  };

  const updateQuantity = (id: number, delta: number) => {
    setCart(cart.map(item => {
      if (item.id === id) {
        const newQ = item.quantite_achat + delta;
        if (newQ > 0 && newQ <= item.quantite) {
          return { ...item, quantite_achat: newQ };
        }
      }
      return item;
    }));
  };

  const handleScan = (decodedText: string) => {
    setShowScanner(false);
    
    // Check catalog instead of inventory to detect out-of-stock items
    const match = catalog.find(d => d.code_barre === decodedText || d.designation.toLowerCase().includes(decodedText.toLowerCase()));
    
    if (match) {
      if (match.quantite > 0) {
        addToCart(match);
      } else {
        alert(`❌ RUPTURE DE STOCK : Le médicament "${match.designation}" est épuisé (Stock : 0).`);
      }
      setSearch("");
    } else {
      // Show Quick Add modal for unknown barcode
      setUnknownBarcode(decodedText);
      setNewDrug({
        designation: "",
        quantite: 1,
        prix_achat_ht: 0,
        ppv: 0
      });
    }
  };

  const handleQuickAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!unknownBarcode) return;
    
    setLoading(true);
    try {
      const res = await axios.post<DrugItem>(`${API_BASE}/drugs/quick-add`, {
        code_barre: unknownBarcode,
        ...newDrug
      });
      
      const addedDrug = res.data;
      setInventory([...inventory, addedDrug]);
      setCatalog([...catalog, addedDrug]);
      addToCart(addedDrug);
      setUnknownBarcode(null);
      alert("Médicament ajouté et placé dans le panier !");
    } catch {
      alert("Erreur lors de l'ajout du médicament.");
    }
    setLoading(false);
  };

  const handleCheckout = async () => {
    setLoading(true);
    try {
      for (const item of cart) {
        await axios.post(`${API_BASE}/sell`, {
          drug_id: item.id,
          quantite: item.quantite_achat
        });
      }
      setCart([]);
      fetchInventory();
      fetchCatalog();
      alert("Vente validée avec succès !");
    } catch {
      alert("Erreur lors de la vente.");
    }
    setLoading(false);
  };

  const totalHT = cart.reduce((acc, item) => acc + (item.prix_achat_ht * item.quantite_achat), 0);
  const totalTTC = cart.reduce((acc, item) => acc + (item.ppv * item.quantite_achat), 0);

  return (
    <div className="p-8 h-[calc(100vh-60px)] flex flex-col">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-teal-400">
            Point de Vente (POS)
          </h1>
          <p className="text-slate-400 mt-1">Gérez vos ventes et scannez vos articles.</p>
        </div>
      </div>

      <div className="flex gap-6 h-full min-h-0">
        {/* Left Panel: Inventory & Search */}
        <div className="flex-1 flex flex-col bg-[#0f172a] rounded-xl border border-slate-800 overflow-hidden shadow-lg">
          <div className="p-4 border-b border-slate-800 bg-slate-900/50 flex gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
              <input 
                type="text" 
                placeholder="Rechercher un médicament (nom ou code-barre)..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && search.trim() !== "") {
                    // Try to find exact match by barcode or name
                    const exactMatch = inventory.find(d => 
                      d.code_barre === search.trim() || 
                      d.designation.toLowerCase() === search.trim().toLowerCase()
                    );
                    
                    if (exactMatch) {
                      addToCart(exactMatch);
                      setSearch("");
                    } else if (filteredInventory.length === 1) {
                      addToCart(filteredInventory[0]);
                      setSearch("");
                    } else if (filteredInventory.length === 0) {
                      // Trigger unknown barcode logic
                      handleScan(search.trim());
                    }
                  }
                }}
                className="w-full bg-slate-800 border border-slate-700 rounded-lg py-2.5 pl-10 pr-4 text-white placeholder-slate-400 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-all"
              />
            </div>
            <button 
              onClick={() => setShowScanner(true)}
              className="flex items-center gap-2 bg-blue-600 hover:bg-blue-500 text-white px-4 py-2.5 rounded-lg font-medium transition-colors whitespace-nowrap"
            >
              <ScanLine size={18} />
              <span className="hidden sm:inline">Scanner</span>
            </button>
          </div>
          
          <div className="flex-1 overflow-y-auto p-4 space-y-2">
            {filteredInventory.slice(0, 60).map(drug => (
              <div 
                key={drug.id} 
                onClick={() => addToCart(drug)}
                className="flex items-center justify-between p-3 rounded-lg border border-slate-700/50 hover:border-blue-500/50 hover:bg-blue-500/10 cursor-pointer transition-all group"
              >
                <div>
                  <div className="font-medium text-slate-200 group-hover:text-blue-400 transition-colors">{drug.designation}</div>
                  <div className="text-xs text-slate-500">Stock: {drug.quantite} unités</div>
                </div>
                <div className="font-bold text-teal-400">
                  {drug.ppv.toFixed(2)} MAD
                </div>
              </div>
            ))}
            {filteredInventory.length === 0 && (
              <div className="text-center py-12 text-slate-500">
                Aucun médicament trouvé.
              </div>
            )}
          </div>
        </div>

        {/* Right Panel: Cart */}
        <div className="w-[400px] flex flex-col bg-[#0f172a] rounded-xl border border-slate-800 overflow-hidden shadow-lg">
          <div className="p-4 border-b border-slate-800 bg-slate-900/50 flex items-center gap-2">
            <ShoppingCart size={20} className="text-teal-400" />
            <h2 className="font-semibold text-lg text-slate-200">Panier Actuel</h2>
          </div>
          
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {cart.map(item => (
              <div key={item.id} className="flex flex-col gap-2 p-3 bg-slate-800/50 rounded-lg border border-slate-700/50">
                <div className="flex justify-between items-start">
                  <div className="font-medium text-slate-200 text-sm">{item.designation}</div>
                  <button onClick={() => removeFromCart(item.id)} className="text-red-400 hover:text-red-300">
                    <Trash2 size={16} />
                  </button>
                </div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3 bg-slate-900 rounded-md p-1 border border-slate-700">
                    <button onClick={() => updateQuantity(item.id, -1)} className="p-1 hover:bg-slate-700 rounded text-slate-400 hover:text-white transition-colors"><Minus size={14} /></button>
                    <span className="text-sm font-medium w-6 text-center">{item.quantite_achat}</span>
                    <button onClick={() => updateQuantity(item.id, 1)} className="p-1 hover:bg-slate-700 rounded text-slate-400 hover:text-white transition-colors"><Plus size={14} /></button>
                  </div>
                  <div className="font-bold text-teal-400 text-sm">
                    {(item.ppv * item.quantite_achat).toFixed(2)} MAD
                  </div>
                </div>
              </div>
            ))}
            {cart.length === 0 && (
              <div className="text-center py-12 text-slate-500 flex flex-col items-center gap-3">
                <ShoppingCart size={48} className="opacity-20" />
                <p>Le panier est vide.</p>
              </div>
            )}
          </div>

          <div className="p-4 bg-slate-900 border-t border-slate-800">
            <div className="flex justify-between text-slate-400 text-sm mb-2">
              <span>Sous-total HT</span>
              <span>{totalHT.toFixed(2)} MAD</span>
            </div>
            <div className="flex justify-between text-white text-lg font-bold mb-4">
              <span>Total TTC</span>
              <span className="text-teal-400">{totalTTC.toFixed(2)} MAD</span>
            </div>
            <button 
              onClick={handleCheckout}
              disabled={cart.length === 0 || loading}
              className="w-full flex items-center justify-center gap-2 bg-gradient-to-r from-teal-500 to-emerald-500 hover:from-teal-400 hover:to-emerald-400 disabled:opacity-50 disabled:cursor-not-allowed text-white py-3 rounded-lg font-bold shadow-lg shadow-teal-500/20 transition-all"
            >
              <CreditCard size={20} />
              {loading ? "Encaissement..." : "ENCAISSER"}
            </button>
          </div>
        </div>
      </div>

      {showScanner && (
        <BarcodeScanner 
          onScan={handleScan} 
          onClose={() => setShowScanner(false)} 
        />
      )}

      {/* Quick Add Modal */}
      {unknownBarcode && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
          <div className="bg-[#0f172a] rounded-xl border border-slate-700 p-6 w-full max-w-md shadow-2xl">
            <h2 className="text-xl font-bold text-white mb-2">Code-Barre Inconnu</h2>
            <p className="text-slate-400 text-sm mb-6">
              Le code <span className="font-mono bg-slate-800 px-2 py-1 rounded text-teal-400">{unknownBarcode}</span> n&apos;existe pas. Veuillez saisir les informations pour l&apos;ajouter.
            </p>
            
            <form onSubmit={handleQuickAdd} className="space-y-4">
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
                  onClick={() => setUnknownBarcode(null)}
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
    </div>
  );
}

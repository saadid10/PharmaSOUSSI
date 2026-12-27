"use client";

import { useEffect, useState } from "react";
import axios from "axios";
import { 
  Activity, 
  DollarSign, 
  Package, 
  TrendingUp,
  AlertTriangle,
  Pill
} from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ScrollArea } from "@/components/ui/scroll-area";
import { XAxis, YAxis, Tooltip, ResponsiveContainer, AreaChart, Area } from 'recharts';
import { API_BASE, DrugItem, MLMetrics, MLPrediction, MonthlyStat } from "@/lib/api";

interface DashboardStats {
  total_revenue: number;
  total_margin: number;
  best_month: string;
  top_drug: string;
}

export default function Dashboard() {
  const [inventory, setInventory] = useState<DrugItem[]>([]);
  const [monthlyData, setMonthlyData] = useState<MonthlyStat[]>([]);
  const [mlPredictions, setMlPredictions] = useState<MLPrediction[]>([]);
  const [mlMetrics, setMlMetrics] = useState<MLMetrics | null>(null);
  const [retraining, setRetraining] = useState(false);
  const [loading, setLoading] = useState(true);

  const [stats, setStats] = useState<DashboardStats>({ total_revenue: 0, total_margin: 0, best_month: "N/A", top_drug: "N/A" });

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      const [invRes, statsRes, mlRes] = await Promise.all([
        axios.get(`${API_BASE}/inventory`),
        axios.get(`${API_BASE}/stats`),
        axios.get(`${API_BASE}/ml/predictions?top_n=10`).catch(() => ({ data: { predictions: [], metrics: null } }))
      ]);
      setInventory(invRes.data);
      setMonthlyData(statsRes.data.monthly_data || []);
      setMlPredictions(mlRes.data.predictions || []);
      setMlMetrics(mlRes.data.metrics || null);
      setStats({
        total_revenue: statsRes.data.total_revenue || 0,
        total_margin: statsRes.data.total_margin || 0,
        best_month: statsRes.data.best_month || "N/A",
        top_drug: statsRes.data.top_drug || "N/A"
      });
      setLoading(false);
    } catch (error) {
      console.error("Failed to fetch dashboard data", error);
      setLoading(false);
    }
  };

  const handleRetrain = async () => {
    setRetraining(true);
    try {
      await axios.post(`${API_BASE}/ml/retrain`);
      await fetchData();
    } catch (e) {
      console.error("Retrain failed", e);
    }
    setRetraining(false);
  };

  // KPIs Calculations
  const lowStockItems = inventory.filter(item => item.quantite <= 5).sort((a, b) => a.quantite - b.quantite);

  if (loading) return <div className="flex items-center justify-center h-full text-white">Chargement du Tableau de Bord...</div>;

  return (
    <div className="flex-col md:flex h-full overflow-hidden bg-[#020817]">
      <div className="flex-1 space-y-4 p-8 pt-6 overflow-y-auto">
        <div className="flex items-center justify-between space-y-2 mb-6">
          <div>
            <h2 className="text-3xl font-bold tracking-tight text-white">Tableau de Bord BI</h2>
            <p className="text-slate-400 mt-1">Supervision globale de l&apos;activité de la pharmacie.</p>
          </div>
          <div className="flex gap-2">
            <button
              onClick={async () => {
                if (confirm("Voulez-vous vraiment vider tout le stock à 0 pour tester l'importation de BL ? (Les courbes de ventes resteront intactes)")) {
                  try {
                    await axios.delete(`${API_BASE}/reset-stock`);
                    alert("Stock vidé avec succès !");
                    window.location.reload();
                  } catch {
                    alert("Erreur lors de la réinitialisation du stock");
                  }
                }
              }}
              className="flex items-center gap-2 bg-amber-950/40 hover:bg-amber-900/60 border border-amber-900/50 text-amber-400 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            >
              <Package size={16} />
              Vider uniquement le Stock
            </button>

            <button
              onClick={async () => {
                if (confirm("⚠️ DANGER: Voulez-vous vraiment TOUT effacer (Stock ET Historique des Ventes) ?")) {
                  try {
                    await axios.delete(`${API_BASE}/reset`);
                    alert("Base de données vidée !");
                    window.location.reload();
                  } catch {
                    alert("Erreur lors de la réinitialisation");
                  }
                }
              }}
              className="flex items-center gap-2 bg-red-950/40 hover:bg-red-900/60 border border-red-900/50 text-red-400 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            >
              <AlertTriangle size={16} />
              Vider toute la base
            </button>
          </div>
        </div>

        {/* KPIs */}
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <Card className="bg-[#0f172a] border-slate-800">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-300">Chiffre d&apos;Affaires Global</CardTitle>
              <DollarSign className="h-4 w-4 text-teal-400" />
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold text-white">{stats.total_revenue.toLocaleString('fr-MA', {maximumFractionDigits: 0})} MAD</div>
              <p className="text-sm text-teal-400 flex items-center mt-1">
                <TrendingUp size={14} className="mr-1" /> Marge Nette: {stats.total_margin.toLocaleString('fr-MA', {maximumFractionDigits: 0})} MAD
              </p>
            </CardContent>
          </Card>

          <Card className="bg-[#0f172a] border-slate-800">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-300">Meilleur Mois de Vente</CardTitle>
              <Activity className="h-4 w-4 text-blue-400" />
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold text-white">{stats.best_month}</div>
              <p className="text-sm text-slate-400 mt-1">Pic d&apos;activité saisonnière</p>
            </CardContent>
          </Card>

          <Card className="bg-[#0f172a] border-slate-800">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-300">Top Produit Vendu</CardTitle>
              <TrendingUp className="h-4 w-4 text-purple-400" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-white truncate" title={stats.top_drug}>{stats.top_drug}</div>
              <p className="text-sm text-purple-400 mt-1">Générateur de marge principal</p>
            </CardContent>
          </Card>

          <Card className="bg-red-950/20 border-red-900/50">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-red-400">Alertes Rupture</CardTitle>
              <AlertTriangle className="h-4 w-4 text-red-500" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-red-400">{lowStockItems.length}</div>
              <p className="text-xs text-red-400/80 mt-1">Médicaments en seuil critique</p>
            </CardContent>
          </Card>
        </div>

        {/* Charts & Tables */}
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-7 mt-6">
          
          {/* Revenue Chart */}
          <Card className="col-span-4 bg-[#0f172a] border-slate-800">
            <CardHeader>
              <CardTitle className="text-xl text-white">Évolution du Chiffre d&apos;Affaires</CardTitle>
              <CardDescription className="text-sm text-slate-400">
                Analyse des ventes sur les 7 derniers mois.
              </CardDescription>
            </CardHeader>
            <CardContent className="pl-2">
              <div className="h-[400px] w-full mt-4">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={monthlyData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id="colorRevenue" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2dd4bf" stopOpacity={0.3}/>
                        <stop offset="95%" stopColor="#2dd4bf" stopOpacity={0}/>
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="name" stroke="#64748b" fontSize={14} tickLine={false} axisLine={false} />
                    <YAxis stroke="#64748b" fontSize={14} tickLine={false} axisLine={false} tickFormatter={(value) => `${value} MAD`} />
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#1e293b', border: 'none', borderRadius: '8px', color: '#fff' }}
                      itemStyle={{ color: '#2dd4bf' }}
                    />
                    <Area type="monotone" dataKey="revenue" stroke="#2dd4bf" strokeWidth={4} fillOpacity={1} fill="url(#colorRevenue)" isAnimationActive={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Low Stock Alerts */}
          <Card className="col-span-3 bg-[#0f172a] border-slate-800">
            <CardHeader>
              <CardTitle className="text-xl text-white flex items-center gap-2">
                <AlertTriangle className="text-amber-500" size={24} />
                Produits en Rupture
              </CardTitle>
              <CardDescription className="text-sm text-slate-400">Action requise auprès du fournisseur.</CardDescription>
            </CardHeader>
            <CardContent>
              <ScrollArea className="h-[400px] pr-4">
                {lowStockItems.length === 0 ? (
                  <div className="text-center text-slate-500 mt-10">Stock optimal. Aucune alerte.</div>
                ) : (
                  <div className="space-y-4">
                    {lowStockItems.slice(0, 30).map(item => (
                      <div key={item.id} className="flex items-center justify-between p-3 bg-slate-800/50 rounded-lg border border-slate-800">
                        <div className="flex items-center gap-3">
                          <div className={`p-2 rounded-full ${item.quantite === 0 ? 'bg-red-500/10 text-red-500' : 'bg-amber-500/10 text-amber-500'}`}>
                            <Pill size={16} />
                          </div>
                          <div>
                            <p className="font-semibold text-slate-200 text-sm">{item.designation}</p>
                            <p className="text-xs text-slate-400">Réf: {item.code_barre || 'N/A'}</p>
                          </div>
                        </div>
                        <div className="text-right">
                          <p className={`font-bold ${item.quantite === 0 ? 'text-red-400' : 'text-amber-400'}`}>
                            {item.quantite}
                          </p>
                          <p className="text-xs text-slate-500">en stock</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </ScrollArea>
            </CardContent>
          </Card>

        </div>

        {/* Random Forest ML Stockout Predictions */}
        <Card className="bg-[#0f172a] border-slate-800 mt-6">
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-4">
            <div>
              <CardTitle className="text-xl text-white flex items-center gap-2">
                <Activity className="text-teal-400" size={22} />
                Prédictions IA — Risque de Rupture sous 7 jours (Random Forest)
              </CardTitle>
              <CardDescription className="text-sm text-slate-400 mt-1">
                {mlMetrics
                  ? `Entraîné sur ${mlMetrics.n_transactions.toLocaleString('fr-MA')} transactions réelles · ROC-AUC ${(mlMetrics.roc_auc * 100).toFixed(1)}% · Recall ${(mlMetrics.recall * 100).toFixed(1)}% · MAE 7j : ${mlMetrics.demand_mae_7d} u.`
                  : "Modèle scikit-learn entraîné sur l'historique SQLite."}
              </CardDescription>
            </div>
            <button
              onClick={handleRetrain}
              disabled={retraining}
              className="bg-teal-600/20 hover:bg-teal-600/30 border border-teal-500/40 text-teal-300 px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50"
            >
              {retraining ? "Entraînement en cours..." : "Ré-entraîner le Random Forest"}
            </button>
          </CardHeader>
          <CardContent>
            {mlPredictions.length === 0 ? (
              <div className="text-sm text-slate-500 py-4">Aucune prédiction disponible.</div>
            ) : (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow className="border-slate-800">
                      <TableHead className="text-slate-400">Médicament</TableHead>
                      <TableHead className="text-slate-400 text-right">Stock</TableHead>
                      <TableHead className="text-slate-400 text-right">Ventes 30j</TableHead>
                      <TableHead className="text-slate-400 text-right">Demande prévue 7j</TableHead>
                      <TableHead className="text-slate-400 text-right">Prob. Rupture</TableHead>
                      <TableHead className="text-slate-400 text-center">Niveau</TableHead>
                      <TableHead className="text-slate-400 text-right">Qté à commander</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {mlPredictions.map((p, i) => (
                      <TableRow key={i} className="border-slate-800/70">
                        <TableCell className="font-medium text-slate-200">{p.designation}</TableCell>
                        <TableCell className="text-right text-slate-300">{p.current_stock}</TableCell>
                        <TableCell className="text-right text-slate-300">{p.sales_30d}</TableCell>
                        <TableCell className="text-right text-teal-400 font-medium">{p.predicted_7d_demand}</TableCell>
                        <TableCell className="text-right font-bold text-white">{p.stockout_probability}%</TableCell>
                        <TableCell className="text-center">
                          <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
                            p.risk_level === 'CRITIQUE' ? 'bg-red-500/20 text-red-400' :
                            p.risk_level === 'ÉLEVÉ' ? 'bg-amber-500/20 text-amber-400' :
                            p.risk_level === 'MODÉRÉ' ? 'bg-sky-500/20 text-sky-300' :
                            'bg-emerald-500/20 text-emerald-400'
                          }`}>
                            {p.risk_level}
                          </span>
                        </TableCell>
                        <TableCell className="text-right text-slate-200">{p.recommended_order_qty}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

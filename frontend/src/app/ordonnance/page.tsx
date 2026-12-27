"use client";

import { useState } from "react";
import axios from "axios";
import { Upload, ScanLine, CheckCircle2, ShoppingCart } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { API_BASE } from "@/lib/api";

interface OrdonnanceResult {
  prescrit: string;
  trouve_en_stock: boolean;
  details_stock: {
    id: number;
    designation: string;
    quantite: number;
    ppv: number;
    prix_achat_ht: number;
  } | null;
  confiance: number;
}

export default function OrdonnanceScanner() {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<OrdonnanceResult[]>([]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const selected = e.target.files[0];
      setFile(selected);
      setPreview(URL.createObjectURL(selected));
    }
  };

  const handleScan = async () => {
    if (!file) return;
    setLoading(true);
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await axios.post(`${API_BASE}/scan-ordonnance`, formData);
      setResults(res.data.data || []);
    } catch {
      alert("Erreur lors de l'analyse de l'ordonnance");
    } finally {
      setLoading(false);
    }
  };

  const sellFromPrescription = async (drugId: number) => {
    try {
      await axios.post(`${API_BASE}/sell`, {
        drug_id: drugId,
        quantite: 1,
      });
      alert("Vente enregistrée avec succès !");
    } catch {
      alert("Erreur ou stock insuffisant");
    }
  };

  return (
    <div className="flex-1 space-y-4 p-8 pt-6">
      <div className="flex items-center justify-between space-y-2">
        <h2 className="text-3xl font-bold tracking-tight flex items-center gap-3">
          Scanner d&apos;Ordonnances (OCR Local)
          <span className="text-sm font-medium bg-amber-500/20 text-amber-500 px-3 py-1 rounded-full border border-amber-500/30">
            Mode Expérimental (Bêta)
          </span>
        </h2>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {/* Upload Section */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center">
              <Upload className="h-5 w-5 mr-2" /> Analyser une ordonnance
            </CardTitle>
            <CardDescription>
              Prenez en photo l&apos;ordonnance. <strong>Attention :</strong> Ce module est une preuve de concept (POC) basée sur l&apos;OCR local (OpenCV + EasyOCR + RapidFuzz). La lecture des écritures manuscrites peut être partielle.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center justify-center w-full">
              <label htmlFor="dropzone-file" className="flex flex-col items-center justify-center w-full h-64 border-2 border-dashed rounded-lg cursor-pointer bg-muted/50 hover:bg-muted">
                <div className="flex flex-col items-center justify-center pt-5 pb-6">
                  <Upload className="w-8 h-8 mb-4 text-muted-foreground" />
                  <p className="mb-2 text-sm text-muted-foreground">
                    <span className="font-semibold">Cliquez pour ajouter</span> ou glissez l&apos;image ici
                  </p>
                </div>
                <input id="dropzone-file" type="file" className="hidden" accept="image/*" onChange={handleFileChange} />
              </label>
            </div>

            {preview && (
              <div className="mt-4">
                <p className="font-medium mb-2">Aperçu :</p>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={preview} alt="Ordonnance" className="max-h-48 rounded-md border" />
              </div>
            )}

            <Button className="w-full h-12 text-lg mt-4" onClick={handleScan} disabled={!file || loading}>
              {loading ? (
                <span className="animate-pulse">Analyse en cours...</span>
              ) : (
                <>
                  <ScanLine className="mr-2" /> ANALYSER L&apos;ORDONNANCE
                </>
              )}
            </Button>
          </CardContent>
        </Card>

        {/* Results Section */}
        <Card>
          <CardHeader>
            <CardTitle>Résultats de l&apos;Analyse</CardTitle>
            <CardDescription>Médicaments détectés et disponibilité en stock.</CardDescription>
          </CardHeader>
          <CardContent>
            {results.length === 0 ? (
              <div className="text-center text-muted-foreground py-10">
                Aucune analyse effectuée
              </div>
            ) : (
              <div className="space-y-4">
                <Alert variant="default" className="bg-blue-50 border-blue-200">
                  <CheckCircle2 className="h-4 w-4 text-blue-600" />
                  <AlertTitle className="text-blue-800">Analyse terminée</AlertTitle>
                  <AlertDescription className="text-blue-700">
                    Le système a détecté {results.length} médicament(s) sur cette ordonnance.
                  </AlertDescription>
                </Alert>

                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Prescrit par le médecin</TableHead>
                      <TableHead>Statut Stock</TableHead>
                      <TableHead>Action</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {results.map((r, idx) => (
                      <TableRow key={idx}>
                        <TableCell className="font-medium">{r.prescrit}</TableCell>
                        <TableCell>
                          {r.trouve_en_stock && r.details_stock ? (
                            <Badge className="bg-green-500 hover:bg-green-600">
                              En Stock ({r.details_stock.quantite})
                            </Badge>
                          ) : (
                            <Badge variant="destructive">Rupture / Introuvable</Badge>
                          )}
                        </TableCell>
                        <TableCell>
                          {r.trouve_en_stock && r.details_stock && (
                            <Button size="sm" onClick={() => sellFromPrescription(r.details_stock!.id)}>
                              <ShoppingCart className="h-4 w-4 mr-2" /> Vendre
                            </Button>
                          )}
                        </TableCell>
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

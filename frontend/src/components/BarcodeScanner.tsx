"use client";

import { useEffect, useState } from "react";
import { Html5QrcodeScanner } from "html5-qrcode";
import { X, Camera } from "lucide-react";

interface BarcodeScannerProps {
  onScan: (decodedText: string) => void;
  onClose: () => void;
}

export default function BarcodeScanner({ onScan, onClose }: BarcodeScannerProps) {
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    let scanner: Html5QrcodeScanner | null = null;

    // Délai pour contourner le double-rendu de React 18 Strict Mode
    // L'initialisation est retardée, si le composant est démonté tout de suite (Strict Mode),
    // le timer est annulé et on évite de créer deux instances.
    const timer = setTimeout(() => {
      if (!isMounted) return;

      scanner = new Html5QrcodeScanner(
        "reader",
        { 
          fps: 24, 
          qrbox: { width: 320, height: 80 }, 
          showTorchButtonIfSupported: true,
          disableFlip: false,
        },
        false
      );

      const onScanSuccess = (decodedText: string) => {
        if (scanner) {
          scanner.clear().catch(console.error);
          scanner = null;
        }
        onScan(decodedText);
      };

      const onScanFailure = () => {
        // Ignorer les erreurs de scan
      };

      try {
        scanner.render(onScanSuccess, onScanFailure);
      } catch {
        setError("Impossible d'accéder à la caméra.");
      }
    }, 100);

    return () => {
      isMounted = false;
      clearTimeout(timer);
      if (scanner) {
        scanner.clear().catch(console.error);
      }
    };
  }, [onScan]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
      <div className="bg-[#0f172a] border border-slate-700 rounded-xl overflow-hidden shadow-2xl w-full max-w-md animate-in fade-in zoom-in duration-200">
        
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-slate-800 bg-slate-900/50">
          <div className="flex items-center gap-2">
            <div className="p-2 bg-blue-500/20 text-blue-400 rounded-lg">
              <Camera size={18} />
            </div>
            <h3 className="font-medium text-slate-200">Scanner un Médicament</h3>
          </div>
          <button 
            onClick={onClose}
            className="p-2 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition-colors"
          >
            <X size={20} />
          </button>
        </div>

        {/* Scanner Body */}
        <div className="p-4">
          {error ? (
            <div className="p-4 bg-red-500/10 border border-red-500/20 rounded-lg text-red-400 text-sm text-center">
              {error}
            </div>
          ) : (
            <div className="relative rounded-lg overflow-hidden bg-black flex items-center justify-center">
              <div id="reader" className="w-full h-full"></div>
            </div>
          )}
          <p className="text-center text-sm text-slate-400 mt-4">
            Placez le code-barre de la boîte devant la caméra.
          </p>
        </div>
      </div>
    </div>
  );
}

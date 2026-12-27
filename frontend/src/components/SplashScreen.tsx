"use client";

import { useState } from "react";
import { Activity, ArrowRight } from "lucide-react";

export default function SplashScreen() {
  const [show, setShow] = useState(true);

  if (!show) return null;

  return (
    <div className="fixed inset-0 z-[9999] flex flex-col items-center justify-center bg-[#090e17] overflow-hidden">
      {/* Real Pharmacy Background */}
      <div 
        className="absolute inset-0 bg-cover bg-center bg-no-repeat opacity-40 mix-blend-luminosity scale-105"
        style={{ backgroundImage: "url('/PHARMA.jpg')" }}
      />
      <div className="absolute inset-0 bg-gradient-to-t from-[#090e17] via-[#090e17]/80 to-transparent" />
      
      <div className="relative z-10 flex flex-col items-center animate-in fade-in zoom-in duration-1000 mt-20">
        <div className="mb-8 p-8 bg-slate-900/60 border border-slate-700/50 rounded-3xl shadow-2xl backdrop-blur-md">
          <Activity className="h-24 w-24 text-blue-500 mb-6 mx-auto drop-shadow-[0_0_15px_rgba(59,130,246,0.5)]" />
          <h1 className="text-6xl font-extrabold tracking-tight text-white mb-2 text-center">
            Pharma<span className="text-blue-500">SOUSSI</span>
          </h1>
          <p className="text-slate-300 text-xl text-center font-medium tracking-wide">
            Système Intelligent de Gestion Officinale
          </p>
        </div>
        
        <h2 className="text-4xl font-light text-white mb-12 drop-shadow-md">
          Bonjour Docteur, prêt pour une nouvelle journée ?
        </h2>
        
        <button 
          onClick={() => setShow(false)}
          className="group relative px-10 py-5 bg-gradient-to-r from-blue-600 to-teal-500 rounded-full text-white font-bold text-2xl shadow-[0_0_40px_rgba(59,130,246,0.6)] hover:shadow-[0_0_60px_rgba(59,130,246,0.8)] transition-all hover:scale-105 border border-white/20 flex items-center gap-3"
        >
          Démarrer la session
          <ArrowRight className="w-7 h-7 group-hover:translate-x-2 transition-transform" />
        </button>
      </div>
    </div>
  );
}

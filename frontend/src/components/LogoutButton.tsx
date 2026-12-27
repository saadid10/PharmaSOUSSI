"use client";

import { LogOut } from "lucide-react";

export default function LogoutButton() {
  return (
    <button
      onClick={() => {
        localStorage.removeItem("token");
        window.location.reload();
      }}
      className="flex items-center gap-4 rounded-lg px-4 py-4 text-red-500/70 transition-all hover:text-red-500 hover:bg-red-500/10 mt-10 text-left w-full"
    >
      <LogOut className="h-6 w-6" />
      Déconnexion
    </button>
  );
}

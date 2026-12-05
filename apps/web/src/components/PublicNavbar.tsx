import { Link } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { cn } from "../lib/cn";

export function PublicNavbar({ isClear = false }: { isClear?: boolean }) {
  const { isAuthenticated } = useAuth();

  return (
    <header
      className={cn(
        "fixed top-0 inset-x-0 z-40 [text-shadow:0_1px_6px_rgba(0,0,0,0.65)]",
        isClear ? "kn-nav-clear" : "kn-nav-glass",
      )}
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link to="/" className="font-editorial text-xl font-medium tracking-tight text-[#f5f5f5]">
          Krishi<span className="text-[#c9b8a0]">Netra</span>
        </Link>
        <div className="flex items-center gap-3">
          {isAuthenticated ? (
            <Link
              to="/dashboard"
              className="inline-flex h-9 items-center justify-center rounded-xl bg-[#a78b71] px-3.5 text-sm font-semibold text-[#0a0a0a] border border-[#e8d5b7]/40 hover:bg-[#c9b8a0] transition-colors [text-shadow:none]"
            >
              Open Overview
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="inline-flex h-9 items-center justify-center rounded-xl bg-white/[0.06] px-3.5 text-sm font-medium text-[#f5f5f5] border border-white/20 hover:bg-white/[0.11] hover:border-[#a78b71]/60 transition-colors"
              >
                Sign in
              </Link>
              <Link
                to="/register"
                className="inline-flex h-9 items-center justify-center rounded-xl bg-[#a78b71] px-3.5 text-sm font-semibold text-[#0a0a0a] border border-[#e8d5b7]/40 hover:bg-[#c9b8a0] shadow-[0_0_24px_rgba(167,139,113,0.2)] transition-colors [text-shadow:none]"
              >
                Get started
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

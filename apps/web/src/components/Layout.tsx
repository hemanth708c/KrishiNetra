import { ChevronDown, Compass, FilePlus2, LogOut, Map as MapIcon, Menu, UserCircle2, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { useI18n } from "../i18n/I18nContext";
import { cn } from "../lib/cn";
import { Button, EditorialHeader } from "./ui";

function BrandMark() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <rect x="0.75" y="0.75" width="26.5" height="26.5" rx="8" stroke="#a78b71" strokeOpacity="0.55" />
      <path
        d="M8.5 19.5C8.5 13.5 13 9 19.5 8.5C19 15 14.5 19.5 8.5 19.5Z"
        stroke="#e8d5b7"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path d="M9 19L15 13" stroke="#a78b71" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}

export function AppLayout({
  eyebrow,
  title,
  italicAccent,
  subtitle,
  actions,
  children,
}: {
  eyebrow?: string;
  title: string;
  italicAccent?: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { user, logout } = useAuth();
  const { t } = useI18n();
  const navigate = useNavigate();
  const location = useLocation();
  const [moreOpen, setMoreOpen] = useState(false);
  const [avatarOpen, setAvatarOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const moreRef = useRef<HTMLDivElement | null>(null);
  const avatarRef = useRef<HTMLDivElement | null>(null);

  const primaryLinks = [
    { to: "/dashboard", label: t.nav.overview },
    { to: "/reports", label: t.nav.reports },
    { to: "/crops", label: t.nav.crops },
    { to: "/weather", label: t.nav.weather },
  ];

  const moreLinks = [
    {
      to: "/intelligence",
      label: t.nav.diseaseMap,
      desc: t.nav.diseaseMapDesc,
      icon: MapIcon,
    },
    { to: "/insights", label: t.nav.insights, desc: t.nav.insightsDesc, icon: Compass },
  ];

  const isMoreActive = moreLinks.some((item) => location.pathname.startsWith(item.to));
  const initials = (user?.display_name ?? "F")
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");

  useEffect(() => {
    setMoreOpen(false);
    setAvatarOpen(false);
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    function handleOutside(event: MouseEvent) {
      if (moreRef.current && !moreRef.current.contains(event.target as Node)) {
        setMoreOpen(false);
      }
      if (avatarRef.current && !avatarRef.current.contains(event.target as Node)) {
        setAvatarOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-[#f5f5f5] relative">
      <div className="pointer-events-none fixed inset-0 kn-dot-grid opacity-45" aria-hidden="true" />
      <div className="pointer-events-none fixed inset-x-0 top-0 h-80 kn-ambient-glow" aria-hidden="true" />

      {/* Fixed Top Navigation */}
      <header className="fixed top-0 inset-x-0 z-40 kn-nav-glass transition-colors duration-200 [text-shadow:0_1px_6px_rgba(0,0,0,0.65)]">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          {/* Left: Logo + Wordmark */}
          <Link to="/dashboard" className="flex items-center gap-2.5 shrink-0">
            <BrandMark />
            <span className="font-editorial text-lg font-medium tracking-tight text-[#f5f5f5]">
              Krishi<span className="text-[#c9b8a0]">Netra</span>
            </span>
          </Link>

          {/* Center: Compact Horizontal Nav */}
          <nav className="hidden md:flex items-center gap-1" aria-label="Primary navigation">
            {primaryLinks.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "relative px-3.5 py-2 text-sm font-medium rounded-xl transition-colors",
                    isActive
                      ? "text-[#e8d5b7] bg-white/[0.05]"
                      : "text-[#a1a1aa] hover:text-[#f5f5f5] hover:bg-white/[0.03]",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}

            <div className="relative" ref={moreRef}>
              <button
                type="button"
                onClick={() => setMoreOpen((prev) => !prev)}
                aria-expanded={moreOpen}
                aria-haspopup="menu"
                className={cn(
                  "inline-flex items-center gap-1 px-3.5 py-2 text-sm font-medium rounded-xl transition-colors cursor-pointer",
                  isMoreActive || moreOpen
                    ? "text-[#e8d5b7] bg-white/[0.05]"
                    : "text-[#a1a1aa] hover:text-[#f5f5f5] hover:bg-white/[0.03]",
                )}
              >
                <span>{t.nav.more}</span>
                <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", moreOpen && "rotate-180")} />
              </button>

              {moreOpen && (
                <div
                  role="menu"
                  className="absolute left-1/2 -translate-x-1/2 mt-2 w-72 rounded-2xl border border-[#a78b71]/25 bg-[#111111]/95 backdrop-blur-xl p-2 shadow-2xl"
                >
                  {moreLinks.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        role="menuitem"
                        className={({ isActive }) =>
                          cn(
                            "flex items-start gap-3 rounded-xl px-3 py-2.5 transition-colors",
                            isActive ? "bg-[#a78b71]/15 text-[#e8d5b7]" : "hover:bg-white/[0.05] text-[#f5f5f5]",
                          )
                        }
                      >
                        <Icon className="h-4 w-4 mt-0.5 text-[#a78b71] shrink-0" />
                        <div>
                          <p className="text-sm font-medium">{item.label}</p>
                          <p className="text-xs text-[#a1a1aa]">{item.desc}</p>
                        </div>
                      </NavLink>
                    );
                  })}
                </div>
              )}
            </div>
          </nav>

          {/* Right: New Report CTA + Avatar Menu + Mobile Trigger */}
          <div className="flex items-center gap-2.5 shrink-0">
            <Link to="/report/new">
              <Button size="sm">
                <FilePlus2 className="h-4 w-4" />
                <span className="hidden sm:inline">{t.nav.newReport}</span>
                <span className="sm:hidden">{t.nav.shortReport}</span>
              </Button>
            </Link>

            <div className="relative hidden md:block" ref={avatarRef}>
              <button
                type="button"
                onClick={() => setAvatarOpen((prev) => !prev)}
                aria-expanded={avatarOpen}
                aria-haspopup="menu"
                aria-label={t.nav.accountMenu}
                className="flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.03] pl-1.5 pr-2.5 py-1 text-xs font-medium text-[#e8d5b7] hover:border-[#a78b71]/50 transition-colors cursor-pointer"
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#a78b71]/25 text-[#e8d5b7] font-semibold">
                  {initials || "F"}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-[#a1a1aa]" />
              </button>

              {avatarOpen && (
                <div
                  role="menu"
                  className="absolute right-0 mt-2 w-56 rounded-2xl border border-[#a78b71]/25 bg-[#111111]/95 backdrop-blur-xl p-2 shadow-2xl"
                >
                  <div className="px-3 py-2 border-b border-white/10 mb-1">
                    <p className="text-sm font-medium text-[#f5f5f5] truncate">
                      {user?.display_name ?? "Farmer"}
                    </p>
                    <p className="text-xs text-[#a1a1aa] truncate">{user?.phone_number ?? "Authenticated"}</p>
                  </div>
                  <Link
                    to="/profile"
                    role="menuitem"
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-[#f5f5f5] hover:bg-white/[0.05]"
                  >
                    <UserCircle2 className="h-4 w-4 text-[#a78b71]" />
                    {t.nav.profile}
                  </Link>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={handleLogout}
                    className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-rose-200 hover:bg-rose-950/40 cursor-pointer"
                  >
                    <LogOut className="h-4 w-4" />
                    {t.nav.signOut}
                  </button>
                </div>
              )}
            </div>

            <button
              type="button"
              className="md:hidden rounded-xl border border-white/10 bg-white/[0.03] p-2 text-[#f5f5f5] hover:bg-white/[0.08]"
              onClick={() => setMobileOpen((prev) => !prev)}
              aria-label={mobileOpen ? t.nav.closeMenu : t.nav.openMenu}
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <nav
            className="md:hidden border-t border-white/10 bg-[#0d0d0d]/95 backdrop-blur-xl px-4 py-4 space-y-1"
            aria-label="Mobile navigation"
          >
            {[...primaryLinks, ...moreLinks, { to: "/profile", label: t.nav.profile }].map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "block rounded-xl px-3.5 py-2.5 text-sm font-medium",
                    isActive ? "bg-[#a78b71]/15 text-[#e8d5b7]" : "text-[#a1a1aa] hover:bg-white/[0.05] hover:text-[#f5f5f5]",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
            <div className="pt-3 mt-2 border-t border-white/10">
              <Button variant="secondary" size="sm" className="w-full" onClick={handleLogout}>
                <LogOut className="h-4 w-4" />
                {t.nav.signOut}
              </Button>
            </div>
          </nav>
        )}
      </header>

      <main className="relative z-10 mx-auto max-w-7xl px-4 pt-24 pb-16 sm:px-6 lg:px-8 space-y-8">
        <EditorialHeader
          eyebrow={eyebrow}
          title={title}
          italicAccent={italicAccent}
          subtitle={subtitle}
          actions={actions}
        />
        {children}
      </main>
    </div>
  );
}

import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { get, patch } from "../api/client";
import type { Lang } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { LANGUAGES, useI18n } from "../i18n";
import type { Dict } from "../i18n/en";

export interface NavItem {
  to: string;
  label: keyof Dict;
  icon: string;
  end?: boolean;
}

export function Logo({ to = "/" }: { to?: string }) {
  return (
    <Link to={to} className="logo" aria-label="Tether">
      <svg viewBox="0 0 64 64" width="28" height="28" aria-hidden>
        <rect width="64" height="64" rx="16" fill="#b5654a" />
        <path d="M20 22c6 0 8 6 12 10s6 10 12 10" fill="none" stroke="#fbf6ee" strokeWidth="5" strokeLinecap="round" />
        <circle cx="20" cy="22" r="5" fill="#fbf6ee" />
        <circle cx="44" cy="42" r="5" fill="#fbf6ee" />
      </svg>
      <span>Tether</span>
    </Link>
  );
}

export function LanguageSwitch() {
  const { lang, setLang, t } = useI18n();
  const { me, reload } = useAuth();
  const change = async (l: Lang) => {
    setLang(l);
    if (me) {
      await patch("/me", { language: l });
      await reload();
    }
  };
  return (
    <label className="lang-switch">
      <span className="sr-only">{t("common.language")}</span>
      <select value={lang} onChange={(e) => change(e.target.value as Lang)}>
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function NotificationBell({ to }: { to: string }) {
  const { t } = useI18n();
  const [unread, setUnread] = useState(0);
  const location = useLocation();
  useEffect(() => {
    let alive = true;
    get<{ unread: number }>("/notifications", { limit: 1 })
      .then((r) => alive && setUnread(r.unread))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [location.pathname]);
  return (
    <Link to={to} className="bell" aria-label={t("nav.notificationsCount", { n: unread })}>
      <span aria-hidden>🔔</span>
      {unread > 0 ? <span className="bell-count">{unread > 9 ? "9+" : unread}</span> : null}
    </Link>
  );
}

function UserMenu() {
  const { me, signOut } = useAuth();
  const { t } = useI18n();
  const navigate = useNavigate();
  if (!me) return null;
  return (
    <button
      type="button"
      className="btn btn-ghost small"
      onClick={async () => {
        await signOut();
        navigate("/login");
      }}
    >
      {t("nav.signOut")}
    </button>
  );
}

/**
 * Portal shell. `variant="mobile"` gives the client portal a bottom tab bar on
 * small screens; `variant="desktop"` gives staff portals a sidebar.
 */
export function PortalLayout({
  nav,
  home,
  notificationsPath,
  variant,
  banner,
}: {
  nav: NavItem[];
  home: string;
  notificationsPath: string;
  variant: "mobile" | "desktop";
  banner?: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <div className={`shell shell-${variant}`}>
      <a href="#main" className="skip-link">
        {t("common.skipToContent")}
      </a>
      <header className="topbar">
        <Logo to={home} />
        <div className="topbar-actions">
          <LanguageSwitch />
          <NotificationBell to={notificationsPath} />
          <UserMenu />
        </div>
      </header>
      <nav className="sidenav" aria-label={t("nav.main")}>
        {nav.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => (isActive ? "active" : "")}>
            <span className="nav-icon" aria-hidden>
              {item.icon}
            </span>
            <span className="nav-label">{t(item.label)}</span>
          </NavLink>
        ))}
      </nav>
      <main id="main" className="content" tabIndex={-1}>
        {banner}
        <Outlet />
      </main>
    </div>
  );
}

export function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="public">
      <header className="public-top">
        <Logo />
        <LanguageSwitch />
      </header>
      <main id="main" className="public-main">
        {children}
      </main>
    </div>
  );
}

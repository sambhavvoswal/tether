import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import type { Role } from "./api/types";
import { homePathFor, useAuth } from "./auth/AuthContext";
import { PortalLayout, type NavItem } from "./components/Layout";
import { ReauthDialog } from "./components/ReauthDialog";
import { Notice, Spinner } from "./components/ui";
import { useI18n } from "./i18n";
import { ForgotPassword, ResetPassword, VerifyEmail } from "./pages/public/AccountRecovery";
import { GuardianAccept } from "./pages/public/GuardianAccept";
import { Landing } from "./pages/public/Landing";
import { Login } from "./pages/public/Login";
import { Register } from "./pages/public/Register";

// Portals are loaded on demand so each role downloads only its own pages.
const AdminAudit = lazy(() => import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminAudit })));
const AdminMetrics = lazy(() => import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminMetrics })));
const AdminSafety = lazy(() => import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminSafety })));
const AdminSupport = lazy(() => import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminSupport })));
const AdminUsers = lazy(() => import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminUsers })));
const AdminVerifications = lazy(() => import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminVerifications })));
const ClientCompanion = lazy(() => import("./pages/client/Companion").then((m) => ({ default: m.ClientCompanion })));
const ClientConnect = lazy(() => import("./pages/client/Connect").then((m) => ({ default: m.ClientConnect })));
const ClientHome = lazy(() => import("./pages/client/Home").then((m) => ({ default: m.ClientHome })));
const ClientInsights = lazy(() => import("./pages/client/Insights").then((m) => ({ default: m.ClientInsights })));
const ClientJournal = lazy(() => import("./pages/client/Journal").then((m) => ({ default: m.ClientJournal })));
const JournalEditor = lazy(() => import("./pages/client/Journal").then((m) => ({ default: m.JournalEditor })));
const ClientMood = lazy(() => import("./pages/client/Mood").then((m) => ({ default: m.ClientMood })));
const ClientOnboarding = lazy(() => import("./pages/client/Onboarding").then((m) => ({ default: m.ClientOnboarding })));
const ClientPrivacy = lazy(() => import("./pages/client/Privacy").then((m) => ({ default: m.ClientPrivacy })));
const ClientSettings = lazy(() => import("./pages/client/Settings").then((m) => ({ default: m.ClientSettings })));
const ClientTimeline = lazy(() => import("./pages/client/Timeline").then((m) => ({ default: m.ClientTimeline })));
const VoiceJournal = lazy(() => import("./pages/client/Voice").then((m) => ({ default: m.VoiceJournal })));
const ClinicHome = lazy(() => import("./pages/clinic/ClinicHome").then((m) => ({ default: m.ClinicHome })));
const GuardianHome = lazy(() => import("./pages/guardian/GuardianHome").then((m) => ({ default: m.GuardianHome })));
const HelpPage = lazy(() => import("./pages/shared/Help").then((m) => ({ default: m.HelpPage })));
const NotificationsPage = lazy(() => import("./pages/shared/Notifications").then((m) => ({ default: m.NotificationsPage })));
const SecuritySettings = lazy(() => import("./pages/shared/Security").then((m) => ({ default: m.SecuritySettings })));
const TherapistClient = lazy(() => import("./pages/therapist/ClientDetail").then((m) => ({ default: m.TherapistClient })));
const TherapistClients = lazy(() => import("./pages/therapist/Clients").then((m) => ({ default: m.TherapistClients })));
const TherapistConnections = lazy(() => import("./pages/therapist/Connections").then((m) => ({ default: m.TherapistConnections })));
const TherapistDashboard = lazy(() => import("./pages/therapist/Dashboard").then((m) => ({ default: m.TherapistDashboard })));
const TherapistProfilePage = lazy(() => import("./pages/therapist/Profile").then((m) => ({ default: m.TherapistProfilePage })));

const CLIENT_NAV: NavItem[] = [
  { to: "/client", label: "nav.home", icon: "⌂", end: true },
  { to: "/client/journal", label: "nav.journal", icon: "✎" },
  { to: "/client/mood", label: "nav.mood", icon: "☺" },
  { to: "/client/companion", label: "nav.companion", icon: "✦" },
  { to: "/client/timeline", label: "nav.timeline", icon: "☰" },
  { to: "/client/insights", label: "nav.insights", icon: "◑" },
  { to: "/client/privacy", label: "nav.privacy", icon: "⚿" },
  { to: "/client/settings", label: "nav.settings", icon: "⚙" },
];

const THERAPIST_NAV: NavItem[] = [
  { to: "/therapist", label: "nav.dashboard", icon: "⌂", end: true },
  { to: "/therapist/clients", label: "nav.clients", icon: "☷" },
  { to: "/therapist/connections", label: "nav.connections", icon: "⇄" },
  { to: "/therapist/profile", label: "nav.profile", icon: "✓" },
  { to: "/therapist/security", label: "nav.security", icon: "⚿" },
  { to: "/therapist/help", label: "nav.help", icon: "?" },
];

const ADMIN_NAV: NavItem[] = [
  { to: "/admin", label: "nav.verifications", icon: "✓", end: true },
  { to: "/admin/safety", label: "nav.safety", icon: "⚑" },
  { to: "/admin/support", label: "nav.support", icon: "✉" },
  { to: "/admin/users", label: "nav.users", icon: "☷" },
  { to: "/admin/audit", label: "nav.audit", icon: "≡" },
  { to: "/admin/metrics", label: "nav.metrics", icon: "◑" },
  { to: "/admin/security", label: "nav.security", icon: "⚿" },
];

const CLINIC_NAV: NavItem[] = [
  { to: "/clinic", label: "nav.clinics", icon: "⌂", end: true },
  { to: "/clinic/security", label: "nav.security", icon: "⚿" },
  { to: "/clinic/help", label: "nav.help", icon: "?" },
];

const GUARDIAN_NAV: NavItem[] = [
  { to: "/guardian", label: "nav.home", icon: "⌂", end: true },
  { to: "/guardian/security", label: "nav.security", icon: "⚿" },
  { to: "/guardian/help", label: "nav.help", icon: "?" },
];

function RequireRole({ role, children }: { role: Role; children: ReactNode }) {
  const { me, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner />;
  if (!me) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  if (me.role !== role) return <Navigate to={homePathFor(me)} replace />;
  return <>{children}</>;
}

function MfaBanner() {
  const { me } = useAuth();
  const { t } = useI18n();
  if (!me?.mfa_required) return null;
  return <Notice tone="warn">{t("security.mfaRequiredBanner")}</Notice>;
}

function VerificationBanner() {
  const { me } = useAuth();
  const { t } = useI18n();
  const status = me?.therapist_profile?.verification_status;
  if (!status || status === "approved") return <MfaBanner />;
  return (
    <>
      <MfaBanner />
      <Notice tone="warn">{t(`verification.banner.${status}` as "verification.banner.draft")}</Notice>
    </>
  );
}

function EmailBanner() {
  const { me } = useAuth();
  const { t } = useI18n();
  if (!me || me.email_verified || me.phone_verified) return null;
  return <Notice tone="info">{t("auth.verifyEmailBanner")}</Notice>;
}

function HomeRedirect() {
  const { me, loading } = useAuth();
  if (loading) return <Spinner />;
  if (me) return <Navigate to={homePathFor(me)} replace />;
  return <Landing />;
}

export default function App() {
  return (
    <>
      <ReauthDialog />
      <Suspense fallback={<Spinner />}>
        <Routes>
        <Route path="/" element={<HomeRedirect />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/guardian/accept" element={<GuardianAccept />} />
        <Route path="/help" element={<HelpPage publicPage />} />

        <Route
          path="/client/welcome"
          element={
            <RequireRole role="client">
              <ClientOnboarding />
            </RequireRole>
          }
        />
        <Route
          path="/client"
          element={
            <RequireRole role="client">
              <PortalLayout nav={CLIENT_NAV} home="/client" notificationsPath="/client/notifications" variant="mobile" banner={<EmailBanner />} />
            </RequireRole>
          }
        >
          <Route index element={<ClientHome />} />
          <Route path="journal" element={<ClientJournal />} />
          <Route path="journal/new" element={<JournalEditor />} />
          <Route path="journal/:id" element={<JournalEditor />} />
          <Route path="voice" element={<VoiceJournal />} />
          <Route path="mood" element={<ClientMood />} />
          <Route path="companion" element={<ClientCompanion />} />
          <Route path="companion/:id" element={<ClientCompanion />} />
          <Route path="timeline" element={<ClientTimeline />} />
          <Route path="insights" element={<ClientInsights />} />
          <Route path="privacy" element={<ClientPrivacy />} />
          <Route path="connect" element={<ClientConnect />} />
          <Route path="settings" element={<ClientSettings />} />
          <Route path="settings/:section" element={<ClientSettings />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="help" element={<HelpPage />} />
        </Route>

        <Route
          path="/therapist"
          element={
            <RequireRole role="therapist">
              <PortalLayout nav={THERAPIST_NAV} home="/therapist" notificationsPath="/therapist/notifications" variant="desktop" banner={<VerificationBanner />} />
            </RequireRole>
          }
        >
          <Route index element={<TherapistDashboard />} />
          <Route path="clients" element={<TherapistClients />} />
          <Route path="clients/:clientId" element={<TherapistClient />} />
          <Route path="connections" element={<TherapistConnections />} />
          <Route path="profile" element={<TherapistProfilePage />} />
          <Route path="clinics" element={<TherapistProfilePage />} />
          <Route path="security" element={<SecuritySettings />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="help" element={<HelpPage />} />
        </Route>

        <Route
          path="/admin"
          element={
            <RequireRole role="platform_admin">
              <PortalLayout nav={ADMIN_NAV} home="/admin" notificationsPath="/admin/notifications" variant="desktop" banner={<MfaBanner />} />
            </RequireRole>
          }
        >
          <Route index element={<AdminVerifications />} />
          <Route path="verifications" element={<AdminVerifications />} />
          <Route path="safety" element={<AdminSafety />} />
          <Route path="support" element={<AdminSupport />} />
          <Route path="users" element={<AdminUsers />} />
          <Route path="audit" element={<AdminAudit />} />
          <Route path="metrics" element={<AdminMetrics />} />
          <Route path="security" element={<SecuritySettings />} />
          <Route path="notifications" element={<NotificationsPage />} />
        </Route>

        <Route
          path="/clinic"
          element={
            <RequireRole role="clinic_admin">
              <PortalLayout nav={CLINIC_NAV} home="/clinic" notificationsPath="/clinic/notifications" variant="desktop" banner={<MfaBanner />} />
            </RequireRole>
          }
        >
          <Route index element={<ClinicHome />} />
          <Route path="security" element={<SecuritySettings />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="help" element={<HelpPage />} />
        </Route>

        <Route
          path="/guardian"
          element={
            <RequireRole role="guardian">
              <PortalLayout nav={GUARDIAN_NAV} home="/guardian" notificationsPath="/guardian/notifications" variant="mobile" />
            </RequireRole>
          }
        >
          <Route index element={<GuardianHome />} />
          <Route path="security" element={<SecuritySettings />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="help" element={<HelpPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </>
  );
}

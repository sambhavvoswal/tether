import { Link } from "react-router-dom";
import { get } from "../../api/client";
import type { Dashboard } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Card, Empty, ErrorMessage, PageHeader, Spinner, useLoad } from "../../components/ui";
import { useI18n } from "../../i18n";

export function useIsVerified() {
  const { me } = useAuth();
  return me?.therapist_profile?.verification_status === "approved";
}

export function NotVerified() {
  const { t } = useI18n();
  return (
    <Card>
      <p>{t("therapist.notVerified")}</p>
      <Link to="/therapist/profile" className="btn btn-primary">
        {t("therapist.completeProfile")}
      </Link>
    </Card>
  );
}

export function TherapistDashboard() {
  const { t, formatDate } = useI18n();
  const { me } = useAuth();
  const verified = useIsVerified();
  const { data, loading, error } = useLoad(() => (verified ? get<Dashboard>("/therapist/dashboard") : Promise.resolve(null)), [verified]);

  const stats: [string, number | undefined, string][] = [
    ["therapist.activeClients", data?.active_clients, "/therapist/clients"],
    ["therapist.pendingRequests", data?.pending_requests, "/therapist/connections"],
    ["therapist.unreviewed", data?.unreviewed_shared_items, "/therapist/clients"],
    ["therapist.disconnects", data?.disconnect_requests, "/therapist/connections"],
    ["therapist.draftNotes", data?.draft_notes, "/therapist/clients"],
    ["therapist.newInsights", data?.new_insights, "/therapist/clients"],
  ];

  return (
    <>
      <PageHeader title={t("therapist.welcome", { name: me?.full_name ?? "" })} subtitle={t("therapist.dashboardSubtitle")} />
      {!verified ? (
        <NotVerified />
      ) : loading ? (
        <Spinner />
      ) : error ? (
        <ErrorMessage error={error} />
      ) : data ? (
        <div className="stack">
          <div className="grid">
            {stats.map(([key, value, to]) => (
              <Link key={key} to={to} className="card-link">
                <Card>
                  <div className="stat">{value ?? 0}</div>
                  <div className="muted">{t(key as "therapist.activeClients")}</div>
                </Card>
              </Link>
            ))}
          </div>
          <div className="grid-2">
            <Card title={t("therapist.recentShared")}>
              {!data.recent_shared.length ? (
                <Empty title={t("therapist.noShared")} />
              ) : (
                <ul className="list">
                  {data.recent_shared.map((s) => (
                    <li key={`${s.resource_type}-${s.resource_id}`}>
                      <Link to={`/therapist/clients/${s.client_id}`} className="list-link">
                        <div className="row-between">
                          <span className="list-title">{s.client_name}</span>
                          {!s.reviewed ? <Badge tone="warn">{t("therapist.new")}</Badge> : null}
                        </div>
                        <span className="small">{s.label}</span>
                        <br />
                        <span className="small muted">{s.shared_at ? formatDate(s.shared_at) : ""}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card title={t("therapist.upcoming")}>
              {!data.upcoming_sessions.length ? (
                <Empty title={t("therapist.noUpcoming")} />
              ) : (
                <ul className="list">
                  {data.upcoming_sessions.map((s) => (
                    <li key={s.id}>
                      {s.client_id ? <Link to={`/therapist/clients/${s.client_id}`}>{s.client_name}</Link> : s.client_name}
                      <br />
                      <span className="small muted">
                        {formatDate(s.session_at, { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      ) : null}
    </>
  );
}

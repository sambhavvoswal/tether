import { useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../../api/client";
import type { ClientListItem } from "../../api/types";
import { Badge, Card, Empty, ErrorMessage, Input, PageHeader, Spinner, Tabs, useLoad } from "../../components/ui";
import { useI18n } from "../../i18n";
import { NotVerified, useIsVerified } from "./Dashboard";

export function TherapistClients() {
  const { t, label, formatDate } = useI18n();
  const verified = useIsVerified();
  const [scope, setScope] = useState<"current" | "past" | "all">("current");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const { data, loading, error } = useLoad(
    () => (verified ? get<ClientListItem[]>("/therapist/clients", { scope, q: query || undefined }) : Promise.resolve([])),
    [scope, query, verified],
  );
  if (!verified) return <NotVerified />;
  return (
    <>
      <PageHeader title={t("nav.clients")} />
      <Card>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            setQuery(q.trim());
          }}
        >
          <div style={{ flex: 1, minWidth: 220 }}>
            <Input label={t("therapist.search")} value={q} onChange={(e) => setQ(e.target.value)} type="search" />
          </div>
        </form>
        <div style={{ marginTop: "0.75rem" }}>
          <Tabs
            label={t("nav.clients")}
            value={scope}
            onChange={setScope}
            tabs={(["current", "past", "all"] as const).map((s) => ({ id: s, label: t(`therapist.scope.${s}` as "therapist.scope.current") }))}
          />
        </div>
        <ErrorMessage error={error} />
        {loading ? (
          <Spinner />
        ) : !data?.length ? (
          <Empty title={t("therapist.noClients")}>
            <Link to="/therapist/connections">{t("therapist.inviteClient")}</Link>
          </Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t("therapist.client")}</th>
                  <th>{t("therapist.status")}</th>
                  <th>{t("therapist.since")}</th>
                  <th>{t("therapist.lastShared")}</th>
                  <th>{t("therapist.nextSession")}</th>
                </tr>
              </thead>
              <tbody>
                {data.map((c) => (
                  <tr key={c.client_id}>
                    <td>
                      <Link to={`/therapist/clients/${c.client_id}`}>{c.full_name}</Link>
                      {c.preferred_name ? <span className="muted small"> ({c.preferred_name})</span> : null}
                      {c.is_minor ? (
                        <>
                          {" "}
                          <Badge tone="warn">{t("therapist.minor")}</Badge>
                        </>
                      ) : null}
                    </td>
                    <td>
                      <Badge tone={c.status === "active" ? "ok" : "neutral"}>{label("connStatus", c.status)}</Badge>
                    </td>
                    <td>{c.connected_since ? formatDate(c.connected_since) : "—"}</td>
                    <td>{c.last_shared_at ? formatDate(c.last_shared_at) : "—"}</td>
                    <td>{c.next_session_at ? formatDate(c.next_session_at, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

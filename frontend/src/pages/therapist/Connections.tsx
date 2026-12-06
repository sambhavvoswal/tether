import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { get, post } from "../../api/client";
import type { Connection } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, Empty, ErrorMessage, Input, Notice, PageHeader, Spinner, TextArea, useAction, useLoad } from "../../components/ui";
import { ConfirmButton } from "../../components/widgets";
import { useI18n } from "../../i18n";
import { useIsVerified } from "./Dashboard";

export function TherapistConnections() {
  const { t, formatDate } = useI18n();
  const { me } = useAuth();
  const verified = useIsVerified();
  const conns = useLoad(() => get<Connection[]>("/therapist/connections"));
  const [email, setEmail] = useState("");
  const [invited, setInvited] = useState(false);
  const [reason, setReason] = useState("");
  const { busy, error, run } = useAction();

  const act = (path: string, body?: unknown) =>
    run(async () => {
      await post(path, body);
      await conns.reload();
    });

  const invite = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await post("/therapist/connections/invite", { email });
      setEmail("");
      setInvited(true);
      await conns.reload();
    });
  };

  const requests = conns.data?.filter((c) => c.status === "pending" && c.awaiting === "therapist") ?? [];
  const sent = conns.data?.filter((c) => c.status === "pending" && c.awaiting === "client") ?? [];
  const disconnects = conns.data?.filter((c) => c.status === "disconnect_requested") ?? [];
  const active = conns.data?.filter((c) => c.status === "active") ?? [];
  const who = (c: Connection) => c.client_name ?? c.invited_email ?? "—";

  return (
    <>
      <PageHeader title={t("nav.connections")} subtitle={t("therapist.connectionsSubtitle")} />
      <ErrorMessage error={error} />
      <div className="grid-2" style={{ marginBottom: "1rem" }}>
        <Card title={t("therapist.yourCode")}>
          <p className="small muted">{t("therapist.codeExplain")}</p>
          {me?.therapist_profile ? <span className="code-box">{me.therapist_profile.connect_code}</span> : null}
          {!verified ? <p className="small muted" style={{ marginTop: "0.5rem" }}>{t("therapist.codeAfterVerification")}</p> : null}
        </Card>
        <Card title={t("therapist.inviteClient")}>
          {verified ? (
            <form className="stack" onSubmit={invite}>
              <Input label={t("auth.email")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required hint={t("therapist.inviteHint")} />
              {invited ? <Notice tone="success">{t("therapist.invited")}</Notice> : null}
              <div className="row-end">
                <Button type="submit" busy={busy}>
                  {t("therapist.sendInvite")}
                </Button>
              </div>
            </form>
          ) : (
            <p className="muted">
              {t("therapist.notVerified")} <Link to="/therapist/profile">{t("therapist.completeProfile")}</Link>
            </p>
          )}
        </Card>
      </div>
      {conns.loading ? (
        <Spinner />
      ) : (
        <div className="stack">
          <Card title={t("therapist.requests")}>
            {!requests.length ? (
              <Empty title={t("therapist.noRequests")} />
            ) : (
              <ul className="list">
                {requests.map((c) => (
                  <li key={c.id} className="row-between">
                    <div>
                      <strong>{who(c)}</strong> {c.client_is_minor ? <Badge tone="warn">{t("therapist.minor")}</Badge> : null}
                      <br />
                      <span className="small muted">{formatDate(c.created_at)}</span>
                    </div>
                    <div className="row">
                      <Button className="small" disabled={busy || !verified} onClick={() => act(`/therapist/connections/${c.id}/accept`)}>
                        {t("connect.accept")}
                      </Button>
                      <Button variant="ghost" className="small" disabled={busy} onClick={() => act(`/therapist/connections/${c.id}/decline`)}>
                        {t("connect.decline")}
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          {disconnects.length ? (
            <Card title={t("therapist.disconnectRequests")}>
              <p className="small muted">{t("therapist.disconnectExplain")}</p>
              <ul className="list">
                {disconnects.map((c) => (
                  <li key={c.id} className="row-between">
                    <div>
                      <strong>{who(c)}</strong>
                      <br />
                      <span className="small muted">{t("therapist.requestedOn", { date: formatDate(c.disconnect_requested_at ?? c.created_at) })}</span>
                    </div>
                    <Button variant="secondary" className="small" disabled={busy} onClick={() => act(`/therapist/connections/${c.id}/process-disconnect`)}>
                      {t("therapist.completeDisconnect")}
                    </Button>
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}

          {sent.length ? (
            <Card title={t("therapist.sentInvites")}>
              <ul className="list">
                {sent.map((c) => (
                  <li key={c.id} className="row-between">
                    <div>
                      <strong>{who(c)}</strong>
                      <br />
                      <span className="small muted">{formatDate(c.created_at)}</span>
                    </div>
                    <Button variant="ghost" className="small" disabled={busy} onClick={() => act(`/therapist/connections/${c.id}/decline`)}>
                      {t("therapist.withdraw")}
                    </Button>
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}

          <Card title={t("therapist.activeConnections")}>
            {!active.length ? (
              <Empty title={t("therapist.noClients")} />
            ) : (
              <ul className="list">
                {active.map((c) => (
                  <li key={c.id} className="row-between">
                    <div>
                      {c.client_id ? <Link to={`/therapist/clients/${c.client_id}`}>{who(c)}</Link> : who(c)}
                      <br />
                      <span className="small muted">{c.activated_at ? t("connect.since", { date: formatDate(c.activated_at) }) : ""}</span>
                    </div>
                    <ConfirmButton
                      small
                      label={t("therapist.endConnection")}
                      title={t("therapist.endConnection")}
                      body={t("therapist.endBody")}
                      onConfirm={async () => {
                        await post(`/therapist/connections/${c.id}/end`, { reason: reason.trim() || null });
                        setReason("");
                        await conns.reload();
                      }}
                    >
                      <TextArea label={t("connect.reason")} value={reason} onChange={(e) => setReason(e.target.value)} rows={3} style={{ minHeight: 80 }} maxLength={1000} />
                    </ConfirmButton>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

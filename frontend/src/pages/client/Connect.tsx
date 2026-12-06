import { useState, type FormEvent } from "react";
import { get, post } from "../../api/client";
import type { Connection, TherapistPublic } from "../../api/types";
import { Badge, Button, Card, ErrorMessage, Input, Notice, PageHeader, Spinner, TextArea, useAction, useLoad } from "../../components/ui";
import { ConfirmButton } from "../../components/widgets";
import { useI18n } from "../../i18n";

function TherapistCard({ th }: { th: TherapistPublic }) {
  const { t } = useI18n();
  return (
    <div>
      <div className="row">
        <strong>{th.full_name}</strong>
        {th.verified ? <Badge tone="ok">✓ {t("connect.verified")}</Badge> : null}
      </div>
      {th.professional_title ? <div className="muted small">{th.professional_title}</div> : null}
      {th.specialisations.length ? <div className="small">{th.specialisations.join(" · ")}</div> : null}
      {th.languages.length ? <div className="small muted">{t("connect.languages", { list: th.languages.join(", ") })}</div> : null}
    </div>
  );
}

export function ClientConnect() {
  const { t, label, formatDate } = useI18n();
  const conns = useLoad(() => get<Connection[]>("/connections"));
  const [code, setCode] = useState("");
  const [found, setFound] = useState<TherapistPublic | null>(null);
  const [reason, setReason] = useState("");
  const { busy, error, run } = useAction();

  const current = conns.data?.find((c) => ["active", "disconnect_requested"].includes(c.status));
  const pending = conns.data?.filter((c) => c.status === "pending") ?? [];
  const past = conns.data?.filter((c) => ["ended", "declined", "cancelled"].includes(c.status)) ?? [];

  const lookup = (e: FormEvent) => {
    e.preventDefault();
    setFound(null);
    run(async () => setFound(await get<TherapistPublic>("/connections/lookup", { code: code.trim() })));
  };

  return (
    <>
      <PageHeader title={t("connect.title")} subtitle={t("connect.subtitle")} />
      <ErrorMessage error={error} />
      {conns.loading ? (
        <Spinner />
      ) : (
        <div className="stack">
          {current ? (
            <Card title={t("connect.yourTherapist")}>
              {current.therapist ? <TherapistCard th={current.therapist} /> : null}
              <p className="small muted" style={{ marginTop: "0.5rem" }}>
                {current.activated_at ? t("connect.since", { date: formatDate(current.activated_at) }) : null}
              </p>
              {current.status === "disconnect_requested" ? (
                <Notice tone="warn">
                  {t("connect.disconnectRequested", { date: formatDate(current.disconnect_requested_at ?? current.created_at) })}
                </Notice>
              ) : (
                <ConfirmButton
                  label={t("connect.disconnect")}
                  title={t("connect.disconnectTitle")}
                  body={
                    <ul style={{ paddingLeft: "1.2rem", margin: 0 }} className="stack-sm">
                      <li>{t("connect.disconnect1")}</li>
                      <li>{t("connect.disconnect2")}</li>
                      <li>{t("connect.disconnect3")}</li>
                    </ul>
                  }
                  confirmLabel={t("connect.disconnect")}
                  onConfirm={async () => {
                    await post(`/connections/${current.id}/disconnect`, { reason: reason.trim() || null });
                    await conns.reload();
                  }}
                >
                  <TextArea label={t("connect.reason")} value={reason} onChange={(e) => setReason(e.target.value)} rows={3} maxLength={1000} style={{ minHeight: 80 }} />
                </ConfirmButton>
              )}
            </Card>
          ) : null}

          {pending.map((c) => (
            <Card key={c.id} title={c.awaiting === "client" ? t("connect.invitation") : t("connect.requestSent")}>
              {c.therapist ? <TherapistCard th={c.therapist} /> : null}
              {c.awaiting === "client" ? (
                <>
                  <p className="small" style={{ marginTop: "0.5rem" }}>
                    {t("connect.acceptExplain")}
                  </p>
                  <div className="row">
                    <Button
                      busy={busy}
                      onClick={() =>
                        run(async () => {
                          await post(`/connections/${c.id}/accept`);
                          await conns.reload();
                        })
                      }
                    >
                      {t("connect.accept")}
                    </Button>
                    <Button
                      variant="ghost"
                      disabled={busy}
                      onClick={() =>
                        run(async () => {
                          await post(`/connections/${c.id}/decline`);
                          await conns.reload();
                        })
                      }
                    >
                      {t("connect.decline")}
                    </Button>
                  </div>
                </>
              ) : (
                <div className="row-between" style={{ marginTop: "0.5rem" }}>
                  <span className="small muted">{t("connect.waiting")}</span>
                  <Button
                    variant="ghost"
                    className="small"
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        await post(`/connections/${c.id}/decline`);
                        await conns.reload();
                      })
                    }
                  >
                    {t("connect.cancelRequest")}
                  </Button>
                </div>
              )}
            </Card>
          ))}

          {!current && !pending.some((c) => c.awaiting === "therapist") ? (
            <Card title={t("connect.findTitle")}>
              <form className="stack" onSubmit={lookup}>
                <Input
                  label={t("connect.code")}
                  hint={t("connect.codeHint")}
                  value={code}
                  onChange={(e) => setCode(e.target.value.toUpperCase())}
                  className="mono"
                  required
                  maxLength={20}
                  autoComplete="off"
                />
                <div className="row-end">
                  <Button type="submit" variant="secondary" busy={busy && !found}>
                    {t("connect.find")}
                  </Button>
                </div>
              </form>
              {found ? (
                <div className="stack" style={{ marginTop: "1rem" }}>
                  <TherapistCard th={found} />
                  <Notice>{t("connect.requestExplain")}</Notice>
                  <Button
                    busy={busy}
                    onClick={() =>
                      run(async () => {
                        await post("/connections/request", { connect_code: code.trim() });
                        setFound(null);
                        setCode("");
                        await conns.reload();
                      })
                    }
                  >
                    {t("connect.send")}
                  </Button>
                </div>
              ) : null}
            </Card>
          ) : null}

          {past.length ? (
            <Card title={t("connect.past")}>
              <ul className="list">
                {past.map((c) => (
                  <li key={c.id}>
                    <strong>{c.therapist?.full_name ?? "—"}</strong> <Badge>{label("connStatus", c.status)}</Badge>
                    <br />
                    <span className="small muted">{formatDate(c.ended_at ?? c.created_at)}</span>
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
        </div>
      )}
    </>
  );
}

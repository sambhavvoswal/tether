import { useState, type FormEvent } from "react";
import { del, get, post } from "../../api/client";
import type { ClinicDetail, ClinicSummary } from "../../api/types";
import { Badge, Button, Card, Empty, ErrorMessage, Input, Notice, PageHeader, Spinner, useAction, useLoad } from "../../components/ui";
import { ConfirmButton } from "../../components/widgets";
import { useI18n } from "../../i18n";

export function ClinicHome() {
  const { t } = useI18n();
  const clinics = useLoad(() => get<ClinicSummary[]>("/clinics"));
  const [selected, setSelected] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [email, setEmail] = useState("");
  const { busy, error, run } = useAction();

  const create = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const c = await post<ClinicSummary>("/clinics", { name, city: city || null, contact_email: email || null });
      setName("");
      setCity("");
      setEmail("");
      await clinics.reload();
      setSelected(c.id);
    });
  };

  const current = selected ?? clinics.data?.[0]?.id ?? null;

  return (
    <>
      <PageHeader title={t("clinic.title")} subtitle={t("clinic.subtitle")} />
      <Notice>{t("clinic.privacyNote")}</Notice>
      {clinics.loading ? (
        <Spinner />
      ) : (
        <div className="stack">
          {clinics.data?.length ? (
            <div className="chips" role="group" aria-label={t("clinic.title")}>
              {clinics.data.map((c) => (
                <button key={c.id} type="button" className="chip" aria-pressed={current === c.id} onClick={() => setSelected(c.id)}>
                  {c.name}
                </button>
              ))}
            </div>
          ) : null}
          {current ? <ClinicPanel id={current} /> : null}
          <Card title={t("clinic.create")}>
            <form className="stack" onSubmit={create}>
              <Input label={t("clinic.name")} value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
              <div className="grid-2">
                <Input label={t("clinic.city")} value={city} onChange={(e) => setCity(e.target.value)} maxLength={100} />
                <Input label={t("clinic.contactEmail")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
              </div>
              <ErrorMessage error={error} />
              <div className="row-end">
                <Button type="submit" busy={busy}>
                  {t("clinic.create")}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </>
  );
}

function ClinicPanel({ id }: { id: string }) {
  const { t, label } = useI18n();
  const detail = useLoad(() => get<ClinicDetail>(`/clinics/${id}`), [id]);
  const [email, setEmail] = useState("");
  const { busy, error, run } = useAction();
  if (detail.loading) return <Spinner />;
  if (!detail.data) return <ErrorMessage error={detail.error} />;
  const c = detail.data;
  const members = c.members.filter((m) => m.status !== "removed");
  return (
    <>
      <div className="grid">
        <Card>
          <div className="stat">{c.therapist_count}</div>
          <div className="muted">{t("clinic.therapists")}</div>
        </Card>
        <Card>
          <div className="stat">{c.active_client_count}</div>
          <div className="muted">{t("clinic.activeClients")}</div>
        </Card>
      </div>
      <Card title={t("clinic.members")}>
        {!members.length ? (
          <Empty title={t("clinic.noMembers")} />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t("register.fullName")}</th>
                  <th>{t("therapist.status")}</th>
                  <th>{t("therapist.verification")}</th>
                  <th>{t("therapist.activeClients")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {members.map((m) => (
                  <tr key={m.id}>
                    <td>
                      {m.name ?? m.email}
                      <br />
                      <span className="small muted">{m.email}</span>
                    </td>
                    <td>
                      <Badge tone={m.status === "active" ? "ok" : "warn"}>{label("memberStatus", m.status)}</Badge>
                    </td>
                    <td>{m.verification_status ? label("verification", m.verification_status) : "—"}</td>
                    <td>{m.active_clients}</td>
                    <td>
                      {m.role !== "admin" ? (
                        <ConfirmButton
                          small
                          variant="ghost"
                          label={t("common.remove")}
                          title={t("clinic.removeTitle")}
                          body={t("clinic.removeBody")}
                          onConfirm={async () => detail.setData(await del<ClinicDetail>(`/clinics/${id}/members/${m.id}`))}
                        />
                      ) : (
                        <Badge>{label("clinicRole", m.role)}</Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <form
          className="row"
          style={{ alignItems: "flex-end", marginTop: "1rem" }}
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              detail.setData(await post<ClinicDetail>(`/clinics/${id}/invitations`, { email }));
              setEmail("");
            });
          }}
        >
          <div style={{ flex: 1, minWidth: 220 }}>
            <Input label={t("clinic.inviteTherapist")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <Button type="submit" busy={busy}>
            {t("therapist.sendInvite")}
          </Button>
        </form>
        <ErrorMessage error={error} />
      </Card>
    </>
  );
}

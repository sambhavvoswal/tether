import { useEffect, useState, type FormEvent } from "react";
import { ApiError, get, post, put } from "../../api/client";
import type { TherapistClinic, TherapistProfile } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, ErrorMessage, Input, Notice, PageHeader, Spinner, TextArea, useAction, useLoad } from "../../components/ui";
import { useI18n } from "../../i18n";

const splitList = (s: string) =>
  s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);

export function TherapistProfilePage() {
  const { t, label, formatDate } = useI18n();
  const { me, reload } = useAuth();
  const profile = useLoad(() => get<TherapistProfile>("/therapist/profile"));
  const [form, setForm] = useState({
    professional_title: "",
    qualifications: "",
    registration_body: "",
    registration_number: "",
    years_experience: "",
    specialisations: "",
    languages: "",
    bio: "",
  });
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useAction();

  useEffect(() => {
    const p = profile.data;
    if (!p) return;
    setForm({
      professional_title: p.professional_title ?? "",
      qualifications: p.qualifications ?? "",
      registration_body: p.registration_body ?? "",
      registration_number: p.registration_number ?? "",
      years_experience: p.years_experience?.toString() ?? "",
      specialisations: p.specialisations.join(", "),
      languages: p.languages.join(", "),
      bio: p.bio ?? "",
    });
  }, [profile.data]);

  const p = profile.data;
  const locked = p?.verification_status === "pending" || p?.verification_status === "approved";
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const save = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const body: Record<string, unknown> = {
        years_experience: form.years_experience ? Number(form.years_experience) : null,
        specialisations: splitList(form.specialisations),
        languages: splitList(form.languages),
        bio: form.bio.trim() || null,
      };
      if (!locked) {
        body.professional_title = form.professional_title.trim() || null;
        body.qualifications = form.qualifications.trim() || null;
        body.registration_body = form.registration_body.trim() || null;
        body.registration_number = form.registration_number.trim() || null;
      }
      profile.setData(await put<TherapistProfile>("/therapist/profile", body));
      setSaved(true);
    });
  };

  const submit = () =>
    run(async () => {
      try {
        profile.setData(await post<TherapistProfile>("/therapist/profile/submit"));
        await reload();
      } catch (err) {
        if (err instanceof ApiError && err.code === "profile_incomplete") {
          const missing = (err.extra.missing as string[] | undefined) ?? [];
          throw new Error(`${err.message} (${missing.map((m) => label("profileField", m)).join(", ")})`);
        }
        throw err;
      }
    });

  if (profile.loading || !p) return <Spinner />;

  return (
    <>
      <PageHeader title={t("therapist.profileTitle")} subtitle={t("therapist.profileSubtitle")} />
      <Card
        title={t("therapist.verification")}
        actions={<Badge tone={p.verification_status === "approved" ? "ok" : p.verification_status === "pending" ? "warn" : "neutral"}>{label("verification", p.verification_status)}</Badge>}
      >
        <p>{t(`verification.banner.${p.verification_status}` as "verification.banner.draft")}</p>
        {p.submitted_at ? <p className="small muted">{t("therapist.submittedOn", { date: formatDate(p.submitted_at) })}</p> : null}
        {p.review_notes ? (
          <Notice tone={p.verification_status === "rejected" ? "warn" : "info"}>
            <strong>{t("therapist.reviewNotes")}:</strong> {p.review_notes}
          </Notice>
        ) : null}
        {!me?.email_verified ? <Notice tone="warn">{t("therapist.verifyEmailFirst")}</Notice> : null}
        {p.verification_status === "draft" || p.verification_status === "rejected" ? (
          <Button onClick={submit} busy={busy}>
            {t("therapist.submit")}
          </Button>
        ) : null}
      </Card>
      <Card title={t("therapist.details")}>
        <form className="stack" onSubmit={save}>
          {locked ? <Notice>{t("therapist.credentialsLocked")}</Notice> : null}
          <Input label={t("profileField.professional_title")} value={form.professional_title} onChange={set("professional_title")} disabled={locked} maxLength={120} hint={t("therapist.titleHint")} />
          <TextArea label={t("profileField.qualifications")} value={form.qualifications} onChange={set("qualifications")} disabled={locked} rows={3} style={{ minHeight: 80 }} maxLength={5000} />
          <div className="grid-2">
            <Input label={t("profileField.registration_body")} value={form.registration_body} onChange={set("registration_body")} disabled={locked} maxLength={200} hint={t("therapist.bodyHint")} />
            <Input label={t("profileField.registration_number")} value={form.registration_number} onChange={set("registration_number")} disabled={locked} maxLength={100} />
          </div>
          <Input label={t("therapist.years")} type="number" min={0} max={70} value={form.years_experience} onChange={set("years_experience")} />
          <Input label={t("therapist.specialisations")} value={form.specialisations} onChange={set("specialisations")} hint={t("therapist.commaHint")} />
          <Input label={t("therapist.languages")} value={form.languages} onChange={set("languages")} hint={t("therapist.commaHint")} />
          <TextArea label={t("therapist.bio")} value={form.bio} onChange={set("bio")} rows={4} maxLength={3000} />
          {saved ? <Notice tone="success">{t("common.saved")}</Notice> : null}
          <ErrorMessage error={error} />
          <div className="row-end">
            <Button type="submit" busy={busy}>
              {t("common.save")}
            </Button>
          </div>
        </form>
      </Card>
      <MyClinics />
    </>
  );
}

function MyClinics() {
  const { t, label } = useI18n();
  const clinics = useLoad(() => get<TherapistClinic[]>("/therapist/clinics"));
  const { busy, error, run } = useAction();
  if (clinics.loading) return <Spinner />;
  if (!clinics.data?.length) return null;
  return (
    <Card title={t("nav.clinics")}>
      <ErrorMessage error={error} />
      <ul className="list">
        {clinics.data.map((c) => (
          <li key={c.membership_id} className="row-between">
            <div>
              <strong>{c.clinic_name}</strong> {c.city ? <span className="muted small">· {c.city}</span> : null}{" "}
              <Badge tone={c.status === "active" ? "ok" : "warn"}>{label("memberStatus", c.status)}</Badge>
            </div>
            <div className="row">
              {c.status === "invited" ? (
                <Button className="small" disabled={busy} onClick={() => run(async () => clinics.setData(await post<TherapistClinic[]>(`/therapist/clinics/${c.membership_id}/accept`)))}>
                  {t("connect.accept")}
                </Button>
              ) : null}
              <Button
                variant="ghost"
                className="small"
                disabled={busy}
                onClick={() => run(async () => clinics.setData(await post<TherapistClinic[]>(`/therapist/clinics/${c.membership_id}/leave`)))}
              >
                {c.status === "invited" ? t("connect.decline") : t("clinic.leave")}
              </Button>
            </div>
          </li>
        ))}
      </ul>
      <p className="small muted">{t("clinic.therapistNote")}</p>
    </Card>
  );
}

import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { del, download, get, patch, post, put } from "../../api/client";
import type { AIMode, AIPreferences, GuardianLink, GuardianView, Lang, MemoryItem, NotificationPref } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, Empty, ErrorMessage, Input, Notice, PageHeader, Select, Spinner, Tabs, Toggle, useAction, useLoad } from "../../components/ui";
import { Checkbox, ConfirmButton } from "../../components/widgets";
import { LANGUAGES, useI18n } from "../../i18n";
import { SecurityCards } from "../shared/Security";

type Section = "profile" | "ai" | "notifications" | "guardian" | "data" | "security";

export function ClientSettings() {
  const { section } = useParams();
  const navigate = useNavigate();
  const { t } = useI18n();
  const { me } = useAuth();
  const sections: Section[] = ["profile", "ai", "notifications", ...(me?.client_profile?.is_minor ? (["guardian"] as Section[]) : []), "data", "security"];
  const current = (sections.includes(section as Section) ? section : "profile") as Section;
  return (
    <>
      <PageHeader title={t("nav.settings")} />
      <Tabs
        label={t("nav.settings")}
        value={current}
        onChange={(s) => navigate(`/client/settings/${s}`)}
        tabs={sections.map((s) => ({ id: s, label: t(`settings.${s}` as "settings.profile") }))}
      />
      {current === "profile" ? <ProfileSection /> : null}
      {current === "ai" ? <AISection /> : null}
      {current === "notifications" ? <NotificationPrefs /> : null}
      {current === "guardian" ? <GuardianSection /> : null}
      {current === "data" ? <DataSection /> : null}
      {current === "security" ? <SecurityCards /> : null}
    </>
  );
}

function ProfileSection() {
  const { t, setLang } = useI18n();
  const { me, reload } = useAuth();
  const [fullName, setFullName] = useState(me?.full_name ?? "");
  const [preferred, setPreferred] = useState(me?.client_profile?.preferred_name ?? "");
  const [language, setLanguage] = useState<Lang>(me?.language ?? "en");
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useAction();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await patch("/me", { full_name: fullName, language });
      await patch("/me/client/onboarding", { preferred_name: preferred.trim() || null });
      setLang(language);
      await reload();
      setSaved(true);
    });
  };
  const resend = useAction();
  return (
    <Card>
      <form className="stack" onSubmit={submit}>
        <Input label={t("register.fullName")} value={fullName} onChange={(e) => setFullName(e.target.value)} required maxLength={120} />
        <Input label={t("onboarding.preferredName")} value={preferred} onChange={(e) => setPreferred(e.target.value)} maxLength={80} />
        <Select label={t("common.language")} value={language} onChange={(e) => setLanguage(e.target.value as Lang)}>
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.label}
            </option>
          ))}
        </Select>
        <dl className="kv small">
          {me?.email ? (
            <>
              <dt>{t("auth.email")}</dt>
              <dd>
                {me.email} {me.email_verified ? <Badge tone="ok">{t("settings.verified")}</Badge> : <Badge tone="warn">{t("settings.unverified")}</Badge>}
              </dd>
            </>
          ) : null}
          {me?.phone ? (
            <>
              <dt>{t("auth.phone")}</dt>
              <dd>{me.phone}</dd>
            </>
          ) : null}
        </dl>
        {me?.email && !me.email_verified ? (
          <div>
            <Button
              type="button"
              variant="secondary"
              className="small"
              busy={resend.busy}
              onClick={() => resend.run(async () => post("/auth/verify-email/resend"))}
            >
              {t("settings.resendVerification")}
            </Button>
            <ErrorMessage error={resend.error} />
          </div>
        ) : null}
        {saved ? <Notice tone="success">{t("common.saved")}</Notice> : null}
        <ErrorMessage error={error} />
        <div className="row-end">
          <Button type="submit" busy={busy}>
            {t("common.save")}
          </Button>
        </div>
      </form>
    </Card>
  );
}

const MODES: AIMode[] = ["listen", "ask", "reflect", "guide"];

function AISection() {
  const { t, label, formatDate } = useI18n();
  const { me, reload } = useAuth();
  const profile = me?.client_profile;
  const prefs = profile?.ai_preferences;
  const memory = useLoad(() => get<MemoryItem[]>("/ai/memory"));
  const { busy, error, run } = useAction();

  const update = (body: Record<string, unknown>) =>
    run(async () => {
      await patch("/me/client/settings", body);
      await reload();
    });
  const setPref = (p: Partial<AIPreferences>) => update({ ai_preferences: p });

  if (!profile || !prefs) return <Spinner />;
  const paused = profile.ai_paused_until && new Date(profile.ai_paused_until) > new Date();

  return (
    <div className="stack">
      <ErrorMessage error={error} />
      <Card title={t("settings.aiCompanion")}>
        <Toggle checked={profile.ai_enabled} onChange={(v) => update({ ai_enabled: v })} label={t("settings.aiEnabled")} description={t("settings.aiEnabledHint")} disabled={busy} />
        <div className="toggle-row">
          <div>
            <span className="toggle-label">{t("settings.pause")}</span>
            <p className="hint">
              {paused
                ? t("settings.pausedUntil", { until: formatDate(profile.ai_paused_until!, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) })
                : t("settings.pauseHint")}
            </p>
          </div>
          {paused ? (
            <Button variant="secondary" className="small" onClick={() => update({ ai_pause_hours: 0 })} disabled={busy}>
              {t("settings.resume")}
            </Button>
          ) : (
            <select aria-label={t("settings.pause")} value="" onChange={(e) => e.target.value && update({ ai_pause_hours: Number(e.target.value) })} style={{ width: "auto" }} disabled={busy}>
              <option value="">{t("settings.pauseFor")}</option>
              <option value="24">{t("settings.pause24")}</option>
              <option value="168">{t("settings.pause7d")}</option>
              <option value="720">{t("settings.pause30d")}</option>
            </select>
          )}
        </div>
      </Card>
      <Card title={t("settings.aiStyle")}>
        <div className="stack">
          <Select label={t("settings.defaultMode")} value={prefs.default_mode} onChange={(e) => setPref({ default_mode: e.target.value as AIMode })} disabled={busy}>
            {prefs.allowed_modes.map((m) => (
              <option key={m} value={m}>
                {label("aiMode", m)}
              </option>
            ))}
          </Select>
          <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
            <legend className="toggle-label">{t("settings.allowedModes")}</legend>
            <div className="stack-sm" style={{ marginTop: "0.4rem" }}>
              {MODES.map((m) => (
                <Checkbox
                  key={m}
                  checked={prefs.allowed_modes.includes(m)}
                  onChange={(v) => {
                    const next = v ? [...prefs.allowed_modes, m] : prefs.allowed_modes.filter((x) => x !== m);
                    if (!next.length) return;
                    setPref({ allowed_modes: next, ...(next.includes(prefs.default_mode) ? {} : { default_mode: next[0] }) });
                  }}
                >
                  <strong>{label("aiMode", m)}</strong> — <span className="muted">{label("aiModeHint", m)}</span>
                </Checkbox>
              ))}
            </div>
          </fieldset>
          <Toggle checked={prefs.adaptive} onChange={(v) => setPref({ adaptive: v })} label={t("settings.adaptive")} description={t("settings.adaptiveHint")} disabled={busy} />
          <Select label={t("settings.length")} value={prefs.response_length} onChange={(e) => setPref({ response_length: e.target.value as "short" | "medium" })} disabled={busy}>
            <option value="short">{t("settings.lengthShort")}</option>
            <option value="medium">{t("settings.lengthMedium")}</option>
          </Select>
          <Select label={t("settings.tone")} value={prefs.tone} onChange={(e) => setPref({ tone: e.target.value as "gentle" | "direct" })} disabled={busy}>
            <option value="gentle">{t("settings.toneGentle")}</option>
            <option value="direct">{t("settings.toneDirect")}</option>
          </Select>
        </div>
      </Card>
      <Card title={t("settings.insights")}>
        <Toggle
          checked={profile.insights_use_journals}
          onChange={(v) => update({ insights_use_journals: v })}
          label={t("settings.insightsJournals")}
          description={t("settings.insightsJournalsHint")}
          disabled={busy}
        />
      </Card>
      <Card
        title={t("settings.memory")}
        actions={
          memory.data?.length ? (
            <ConfirmButton
              small
              label={t("settings.forgetAll")}
              title={t("settings.forgetAll")}
              body={t("settings.forgetAllBody")}
              onConfirm={async () => {
                await del("/ai/memory");
                await memory.reload();
              }}
            />
          ) : null
        }
      >
        <p className="small muted">{t("settings.memoryHint")}</p>
        {memory.loading ? (
          <Spinner />
        ) : !memory.data?.length ? (
          <Empty title={t("settings.noMemory")} />
        ) : (
          <ul className="list">
            {memory.data.map((m) => (
              <li key={m.id} className="row-between">
                <span>{m.value}</span>
                <Button
                  variant="ghost"
                  className="small"
                  onClick={async () => {
                    await del(`/ai/memory/${m.id}`);
                    await memory.reload();
                  }}
                >
                  {t("common.remove")}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export function NotificationPrefs() {
  const { t, label } = useI18n();
  const prefs = useLoad(() => get<NotificationPref[]>("/me/notification-preferences"));
  const { busy, error, run } = useAction();
  const update = (p: NotificationPref, changes: Partial<NotificationPref>) =>
    run(async () => {
      const next = { ...p, ...changes };
      prefs.setData(await put<NotificationPref[]>("/me/notification-preferences", [{ kind: next.kind, enabled: next.enabled, email_enabled: next.email_enabled }]));
    });
  return (
    <Card title={t("settings.notifications")}>
      <p className="small muted">{t("settings.notificationsHint")}</p>
      <ErrorMessage error={error} />
      {prefs.loading ? (
        <Spinner />
      ) : (
        prefs.data?.map((p) => (
          <div key={p.kind}>
            <Toggle
              checked={p.enabled}
              disabled={p.mandatory || busy}
              onChange={(v) => update(p, { enabled: v })}
              label={label("notifKind", p.kind)}
              description={p.mandatory ? t("settings.mandatory") : p.opt_in ? t("settings.optIn") : undefined}
            />
            {p.enabled ? (
              <div style={{ margin: "-0.3rem 0 0.5rem" }}>
                <Checkbox checked={p.email_enabled} onChange={(v) => update(p, { email_enabled: v })}>
                  <span className="small">{t("settings.alsoEmail")}</span>
                </Checkbox>
              </div>
            ) : null}
          </div>
        ))
      )}
    </Card>
  );
}

function GuardianSection() {
  const { t, label, formatDate } = useI18n();
  const links = useLoad(() => get<GuardianLink[]>("/guardian-links"));
  const preview = useLoad(() => get<GuardianView>("/guardian-links/preview"));
  const [email, setEmail] = useState("");
  const [relation, setRelation] = useState("parent");
  const { busy, error, run } = useAction();
  const open = links.data?.filter((l) => l.status === "pending" || l.status === "active") ?? [];
  return (
    <div className="stack">
      <Card title={t("guardian.yourGuardians")}>
        <p className="small muted">{t("guardian.clientExplain")}</p>
        {links.loading ? (
          <Spinner />
        ) : !open.length ? (
          <p className="muted">{t("guardian.none")}</p>
        ) : (
          <ul className="list">
            {open.map((l) => (
              <li key={l.id} className="row-between">
                <div>
                  <strong>{l.guardian_name ?? l.email}</strong> <Badge tone={l.status === "active" ? "ok" : "warn"}>{label("guardianStatus", l.status)}</Badge>
                  <br />
                  <span className="small muted">
                    {l.relationship_label} · {formatDate(l.accepted_at ?? l.created_at)}
                  </span>
                </div>
                <ConfirmButton
                  small
                  label={t("guardian.remove")}
                  title={t("guardian.remove")}
                  body={t("guardian.removeBody")}
                  onConfirm={async () => {
                    await del(`/guardian-links/${l.id}`);
                    await links.reload();
                  }}
                />
              </li>
            ))}
          </ul>
        )}
        {open.length < 2 ? (
          <form
            className="stack"
            style={{ marginTop: "1rem" }}
            onSubmit={(e) => {
              e.preventDefault();
              run(async () => {
                await post("/guardian-links", { email, relationship_label: relation });
                setEmail("");
                await links.reload();
              });
            }}
          >
            <Input label={t("guardian.email")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <Input label={t("guardian.relation")} value={relation} onChange={(e) => setRelation(e.target.value)} maxLength={50} />
            <ErrorMessage error={error} />
            <div className="row-end">
              <Button type="submit" busy={busy}>
                {t("guardian.invite")}
              </Button>
            </div>
          </form>
        ) : null}
      </Card>
      <Card title={t("guardian.preview")}>
        {preview.data ? <GuardianPreview view={preview.data} /> : <Spinner />}
      </Card>
    </div>
  );
}

export function GuardianPreview({ view }: { view: GuardianView }) {
  const { t, label, formatDate } = useI18n();
  return (
    <div className="grid-2">
      <div>
        <h3>{t("guardian.canSee")}</h3>
        <ul className="small" style={{ paddingLeft: "1.2rem" }}>
          {view.can_see.map((c) => (
            <li key={c}>✓ {label("guardianScope", c)}</li>
          ))}
        </ul>
      </div>
      <div>
        <h3>{t("guardian.cannotSee")}</h3>
        <ul className="small" style={{ paddingLeft: "1.2rem" }}>
          {view.cannot_see.map((c) => (
            <li key={c}>✕ {label("guardianScope", c)}</li>
          ))}
        </ul>
      </div>
      <dl className="kv small">
        <dt>{t("guardian.therapist")}</dt>
        <dd>{view.therapist_name ?? "—"}</dd>
        <dt>{t("guardian.connection")}</dt>
        <dd>{view.connection_status ? label("connStatus", view.connection_status) : "—"}</dd>
        <dt>{t("guardian.upcoming")}</dt>
        <dd>{view.upcoming_sessions.length ? view.upcoming_sessions.map((s) => formatDate(s, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })).join(", ") : "—"}</dd>
      </dl>
    </div>
  );
}

function DataSection() {
  const { t } = useI18n();
  const [format, setFormat] = useState<"pdf" | "csv" | "docx">("pdf");
  const [include, setInclude] = useState<string[]>(["journals", "reflections", "transcripts", "moods"]);
  const { busy, error, run } = useAction();
  return (
    <Card title={t("settings.export")}>
      <p className="small muted">{t("settings.exportHint")}</p>
      <div className="stack">
        <Select label={t("settings.format")} value={format} onChange={(e) => setFormat(e.target.value as "pdf")}>
          <option value="pdf">PDF</option>
          <option value="docx">Word (DOCX)</option>
          <option value="csv">CSV</option>
        </Select>
        <fieldset style={{ border: 0, padding: 0, margin: 0 }} className="stack-sm">
          <legend className="toggle-label">{t("settings.include")}</legend>
          {["journals", "reflections", "transcripts", "moods"].map((k) => (
            <Checkbox key={k} checked={include.includes(k)} onChange={(v) => setInclude((cur) => (v ? [...cur, k] : cur.filter((x) => x !== k)))}>
              {t(`settings.inc.${k}` as "settings.inc.journals")}
            </Checkbox>
          ))}
        </fieldset>
        <ErrorMessage error={error} />
        <div className="row-end">
          <Button busy={busy} disabled={!include.length} onClick={() => run(() => download("/exports/me", { format, include }))}>
            {t("settings.download")}
          </Button>
        </div>
        <p className="hint">{t("settings.exportNote")}</p>
      </div>
    </Card>
  );
}

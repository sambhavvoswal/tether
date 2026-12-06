import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { del, get, post, setAccessToken } from "../../api/client";
import type { AuthSessionInfo, MFASetup, TokenResponse } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, ErrorMessage, Input, Notice, PageHeader, Spinner, useAction, useLoad } from "../../components/ui";
import { ConfirmButton } from "../../components/widgets";
import { useI18n } from "../../i18n";

function PasswordForm() {
  const { t } = useI18n();
  const { me } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, run } = useAction();
  const hasPassword = !!me?.email;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await post("/auth/password/change", { current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setDone(true);
    });
  };
  return (
    <Card title={hasPassword ? t("security.changePassword") : t("security.setPassword")}>
      <form className="stack" onSubmit={submit}>
        {hasPassword ? (
          <Input label={t("security.currentPassword")} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        ) : null}
        <Input
          label={t("reset.newPassword")}
          type="password"
          autoComplete="new-password"
          hint={t(me?.role === "client" || me?.role === "guardian" ? "register.passwordHint" : "register.passwordHintStaff")}
          value={next}
          onChange={(e) => setNext(e.target.value)}
          required
        />
        {done ? <Notice tone="success">{t("security.passwordChanged")}</Notice> : null}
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

function MfaCard() {
  const { t } = useI18n();
  const { me, reload } = useAuth();
  const [setup, setSetup] = useState<MFASetup | null>(null);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const { busy, error, run } = useAction();
  const enabled = !!me?.totp_enabled;

  return (
    <Card title={t("security.mfa")} actions={<Badge tone={enabled ? "ok" : "neutral"}>{enabled ? t("security.on") : t("security.off")}</Badge>}>
      <p className="muted small">{t("security.mfaExplain")}</p>
      {me?.mfa_required ? <Notice tone="warn">{t("security.mfaRequiredBanner")}</Notice> : null}
      {msg ? <Notice tone="success">{msg}</Notice> : null}
      <ErrorMessage error={error} />
      {!enabled && !setup ? (
        <Button busy={busy} onClick={() => run(async () => setSetup(await post<MFASetup>("/auth/mfa/setup")))}>
          {t("security.setupMfa")}
        </Button>
      ) : null}
      {!enabled && setup ? (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const res = await post<TokenResponse>("/auth/mfa/enable", { code });
              setAccessToken(res.access_token);
              setSetup(null);
              setCode("");
              setMsg(t("security.mfaEnabled"));
              await reload();
            });
          }}
        >
          <ol className="small" style={{ paddingLeft: "1.2rem", margin: 0 }}>
            <li>{t("security.mfaStep1")}</li>
            <li>
              {t("security.mfaStep2")}
              <div className="code-box" style={{ margin: "0.4rem 0", wordBreak: "break-all" }}>
                {setup.secret.match(/.{1,4}/g)?.join(" ")}
              </div>
              <a href={setup.provisioning_uri}>{t("security.openInApp")}</a>
            </li>
            <li>{t("security.mfaStep3")}</li>
          </ol>
          <Input label={t("auth.totpCode")} inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} required />
          <div className="row-end">
            <Button type="submit" busy={busy}>
              {t("security.turnOn")}
            </Button>
          </div>
        </form>
      ) : null}
      {enabled ? (
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              await post("/auth/mfa/disable", { code });
              setCode("");
              setMsg(t("security.mfaDisabled"));
              await reload();
            });
          }}
        >
          <div style={{ flex: 1, minWidth: 180 }}>
            <Input label={t("auth.totpCode")} inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} required />
          </div>
          <Button type="submit" variant="secondary" busy={busy} style={{ alignSelf: "flex-end" }}>
            {t("security.turnOff")}
          </Button>
        </form>
      ) : null}
    </Card>
  );
}

function SessionsCard() {
  const { t, formatDate } = useI18n();
  const { signOut } = useAuth();
  const navigate = useNavigate();
  const sessions = useLoad(() => get<AuthSessionInfo[]>("/me/sessions"));
  return (
    <Card
      title={t("security.sessions")}
      actions={
        <ConfirmButton
          small
          danger={false}
          label={t("security.signOutAll")}
          title={t("security.signOutAll")}
          body={t("security.signOutAllBody")}
          onConfirm={async () => {
            await signOut(true);
            navigate("/login");
          }}
        />
      }
    >
      {sessions.loading ? (
        <Spinner />
      ) : (
        <ul className="list">
          {sessions.data?.map((s) => (
            <li key={s.id}>
              <div className="row">
                <span className="small">{s.user_agent?.slice(0, 90) || t("security.unknownDevice")}</span>
                {s.current ? <Badge tone="ok">{t("security.thisDevice")}</Badge> : null}
              </div>
              <span className="small muted">
                {t("security.lastActive", { date: formatDate(s.last_used_at, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function DeleteAccountCard() {
  const { t } = useI18n();
  const { me, signOut } = useAuth();
  const navigate = useNavigate();
  if (!me || me.role === "platform_admin") return null;
  return (
    <Card title={t("security.deleteAccount")}>
      <p className="small muted">{t(me.role === "client" ? "security.deleteClientBody" : "security.deleteStaffBody")}</p>
      <ConfirmButton
        label={t("security.deleteAccount")}
        title={t("security.deleteTitle")}
        body={t("security.deleteConfirm")}
        confirmLabel={t("security.deleteForever")}
        onConfirm={async () => {
          await del("/me");
          await signOut();
          navigate("/");
        }}
      />
    </Card>
  );
}

export function SecurityCards() {
  const { me } = useAuth();
  return (
    <div className="stack">
      {me?.email ? <PasswordForm /> : null}
      {me?.email ? <MfaCard /> : null}
      <SessionsCard />
      <DeleteAccountCard />
    </div>
  );
}

export function SecuritySettings() {
  const { t } = useI18n();
  return (
    <>
      <PageHeader title={t("nav.security")} subtitle={t("security.subtitle")} />
      <SecurityCards />
    </>
  );
}

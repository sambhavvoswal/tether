import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { post } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { PublicLayout } from "../../components/Layout";
import { Button, Card, ErrorMessage, Input, Notice, Spinner, useAction } from "../../components/ui";
import { useI18n } from "../../i18n";

export function VerifyEmail() {
  const { t } = useI18n();
  const { me, reload } = useAuth();
  const [params] = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<"working" | "done" | "error">(token ? "working" : "error");
  const [err, setErr] = useState<unknown>(null);
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    post("/auth/verify-email", { token })
      .then(async () => {
        setState("done");
        await reload();
      })
      .catch((e) => {
        setErr(e);
        setState("error");
      });
  }, [token, reload]);

  return (
    <PublicLayout>
      <Card className="auth-card">
        <h1>{t("verify.title")}</h1>
        {state === "working" ? <Spinner /> : null}
        {state === "done" ? <Notice tone="success">{t("verify.done")}</Notice> : null}
        {state === "error" ? <ErrorMessage error={err ?? new Error(t("verify.invalid"))} /> : null}
        <Link to={me ? "/" : "/login"} className="btn btn-primary">
          {t("common.continue")}
        </Link>
      </Card>
    </PublicLayout>
  );
}

export function ForgotPassword() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const { busy, error, run } = useAction();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await post("/auth/password/forgot", { email });
      setSent(true);
    });
  };
  return (
    <PublicLayout>
      <Card className="auth-card">
        <h1>{t("auth.forgotPassword")}</h1>
        {sent ? (
          <Notice tone="success">{t("forgot.sent")}</Notice>
        ) : (
          <form className="stack" onSubmit={submit}>
            <p className="muted">{t("forgot.body")}</p>
            <Input label={t("auth.email")} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <ErrorMessage error={error} />
            <Button type="submit" busy={busy}>
              {t("forgot.send")}
            </Button>
          </form>
        )}
        <p className="small" style={{ marginTop: "1rem" }}>
          <Link to="/login">{t("auth.backToSignIn")}</Link>
        </p>
      </Card>
    </PublicLayout>
  );
}

export function ResetPassword() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, run, setError } = useAction();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (password !== confirm) return setError(new Error(t("reset.mismatch")));
    run(async () => {
      await post("/auth/password/reset", { token, new_password: password });
      setDone(true);
    });
  };
  return (
    <PublicLayout>
      <Card className="auth-card">
        <h1>{t("reset.title")}</h1>
        {done ? (
          <>
            <Notice tone="success">{t("reset.done")}</Notice>
            <Link to="/login" className="btn btn-primary">
              {t("auth.signIn")}
            </Link>
          </>
        ) : (
          <form className="stack" onSubmit={submit}>
            <Input
              label={t("reset.newPassword")}
              type="password"
              autoComplete="new-password"
              hint={t("register.passwordHint")}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <Input
              label={t("reset.confirm")}
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              required
            />
            <ErrorMessage error={error} />
            <Button type="submit" busy={busy} disabled={!token}>
              {t("reset.submit")}
            </Button>
          </form>
        )}
      </Card>
    </PublicLayout>
  );
}

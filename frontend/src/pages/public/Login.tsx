import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ApiError, post } from "../../api/client";
import type { TokenResponse } from "../../api/types";
import { homePathFor, useAuth } from "../../auth/AuthContext";
import { PublicLayout } from "../../components/Layout";
import { Button, Card, ErrorMessage, Input, Notice, Tabs, useAction } from "../../components/ui";
import { useI18n } from "../../i18n";

export function Login() {
  const { t } = useI18n();
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const [method, setMethod] = useState<"email" | "phone">("email");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needTotp, setNeedTotp] = useState(false);
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [codeSent, setCodeSent] = useState(false);
  const { busy, error, run, setError } = useAction();

  const finish = async (res: TokenResponse) => {
    const me = await signIn(res);
    const home = homePathFor(me);
    navigate(from && from.startsWith(home.split("/").slice(0, 2).join("/")) ? from : home, { replace: true });
  };

  const submitEmail = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      try {
        const res = await post<TokenResponse>("/auth/login", { email, password, totp_code: needTotp ? totp : undefined });
        await finish(res);
      } catch (err) {
        if (err instanceof ApiError && err.code === "mfa_code_required") {
          setNeedTotp(true);
          return;
        }
        throw err;
      }
    });
  };

  const sendCode = () =>
    run(async () => {
      await post("/auth/otp/request", { phone, purpose: "login" });
      setCodeSent(true);
    });

  const submitPhone = (e: FormEvent) => {
    e.preventDefault();
    if (!codeSent) return void sendCode();
    run(async () => finish(await post<TokenResponse>("/auth/login/otp", { phone, code })));
  };

  return (
    <PublicLayout>
      <Card className="auth-card">
        <h1>{t("auth.welcomeBack")}</h1>
        <Tabs
          label={t("auth.signInMethod")}
          value={method}
          onChange={(m) => {
            setMethod(m);
            setError(null);
          }}
          tabs={[
            { id: "email", label: t("auth.email") },
            { id: "phone", label: t("auth.phone") },
          ]}
        />
        {method === "email" ? (
          <form className="stack" onSubmit={submitEmail}>
            <Input label={t("auth.email")} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <Input
              label={t("auth.password")}
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            {needTotp ? (
              <>
                <Notice>{t("auth.totpPrompt")}</Notice>
                <Input
                  label={t("auth.totpCode")}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  value={totp}
                  onChange={(e) => setTotp(e.target.value)}
                  required
                  autoFocus
                />
              </>
            ) : null}
            <ErrorMessage error={error} />
            <Button type="submit" busy={busy}>
              {t("auth.signIn")}
            </Button>
            <Link to="/forgot-password" className="small">
              {t("auth.forgotPassword")}
            </Link>
          </form>
        ) : (
          <form className="stack" onSubmit={submitPhone}>
            <Input
              label={t("auth.phone")}
              type="tel"
              autoComplete="tel"
              hint={t("auth.phoneHint")}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
            />
            {codeSent ? (
              <Input label={t("auth.otpCode")} inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} required autoFocus />
            ) : null}
            <ErrorMessage error={error} />
            <Button type="submit" busy={busy}>
              {codeSent ? t("auth.signIn") : t("auth.sendCode")}
            </Button>
            {codeSent ? (
              <Button type="button" variant="ghost" onClick={sendCode} disabled={busy}>
                {t("auth.resendCode")}
              </Button>
            ) : null}
          </form>
        )}
        <p className="small" style={{ marginTop: "1rem" }}>
          {t("auth.noAccount")} <Link to="/register">{t("auth.createAccount")}</Link>
        </p>
      </Card>
    </PublicLayout>
  );
}

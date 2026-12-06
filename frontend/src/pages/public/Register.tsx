import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { post } from "../../api/client";
import type { Role, TokenResponse } from "../../api/types";
import { homePathFor, useAuth } from "../../auth/AuthContext";
import { PublicLayout } from "../../components/Layout";
import { Button, Card, ErrorMessage, Input, Notice, Tabs, useAction } from "../../components/ui";
import { Checkbox } from "../../components/widgets";
import { useI18n } from "../../i18n";

type RegRole = Exclude<Role, "platform_admin">;
const SELF_SERVE: RegRole[] = ["client", "therapist", "clinic_admin"];

export function Register() {
  const { t, lang } = useI18n();
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const guardianToken = params.get("guardian_token");
  const initialRole = (guardianToken ? "guardian" : params.get("role")) as RegRole | null;
  const [role, setRole] = useState<RegRole>(initialRole && (SELF_SERVE.includes(initialRole) || initialRole === "guardian") ? initialRole : "client");
  const [method, setMethod] = useState<"email" | "phone">("email");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState(params.get("email") ?? "");
  const [password, setPassword] = useState("");
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [dob, setDob] = useState("");
  const [terms, setTerms] = useState(false);
  const { busy, error, run } = useAction();

  const usePhone = role === "client" && method === "phone";
  const staff = role === "therapist" || role === "clinic_admin";

  const sendOtp = () =>
    run(async () => {
      await post("/auth/otp/request", { phone, purpose: "register" });
      setOtpSent(true);
    });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (usePhone && !otpSent) return void sendOtp();
    run(async () => {
      const res = await post<TokenResponse>("/auth/register", {
        role,
        full_name: fullName,
        email: usePhone ? null : email,
        password: usePhone ? null : password,
        phone: usePhone ? phone : null,
        otp_code: usePhone ? otp : null,
        language: lang,
        date_of_birth: role === "client" ? dob : null,
        guardian_invite_token: role === "guardian" ? guardianToken : null,
        accept_terms: terms,
      });
      const me = await signIn(res);
      if (role === "guardian") navigate("/guardian", { replace: true });
      else if (role === "therapist") navigate("/therapist/profile", { replace: true });
      else navigate(homePathFor(me), { replace: true });
    });
  };

  return (
    <PublicLayout>
      <Card className="auth-card">
        <h1>{t("auth.createAccount")}</h1>
        {role === "guardian" ? (
          <Notice>{t("register.guardianIntro")}</Notice>
        ) : (
          <fieldset className="stack-sm" style={{ border: 0, padding: 0, margin: "0 0 1rem" }}>
            <legend className="toggle-label">{t("register.iAm")}</legend>
            <div className="chips">
              {SELF_SERVE.map((r) => (
                <button key={r} type="button" className="chip" aria-pressed={role === r} onClick={() => setRole(r)}>
                  {t(`register.role.${r}` as "register.role.client")}
                </button>
              ))}
            </div>
            <p className="hint">{t(`register.roleHint.${role}` as "register.roleHint.client")}</p>
          </fieldset>
        )}

        {role === "client" ? (
          <Tabs
            label={t("auth.signInMethod")}
            value={method}
            onChange={setMethod}
            tabs={[
              { id: "email", label: t("auth.email") },
              { id: "phone", label: t("auth.phone") },
            ]}
          />
        ) : null}

        <form className="stack" onSubmit={submit}>
          <Input label={t("register.fullName")} autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} required maxLength={120} />
          {usePhone ? (
            <>
              <Input
                label={t("auth.phone")}
                type="tel"
                autoComplete="tel"
                hint={t("auth.phoneHint")}
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                required
              />
              {otpSent ? (
                <Input label={t("auth.otpCode")} inputMode="numeric" autoComplete="one-time-code" value={otp} onChange={(e) => setOtp(e.target.value)} required />
              ) : null}
            </>
          ) : (
            <>
              <Input
                label={t("auth.email")}
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                readOnly={role === "guardian" && !!params.get("email")}
              />
              <Input
                label={t("auth.password")}
                type="password"
                autoComplete="new-password"
                hint={t(staff ? "register.passwordHintStaff" : "register.passwordHint")}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={staff ? 12 : 10}
              />
            </>
          )}
          {role === "client" ? (
            <Input
              label={t("register.dob")}
              type="date"
              hint={t("register.dobHint")}
              value={dob}
              max={new Date().toISOString().slice(0, 10)}
              onChange={(e) => setDob(e.target.value)}
              required
            />
          ) : null}
          {staff ? <Notice>{t(role === "therapist" ? "register.therapistNote" : "register.clinicNote")}</Notice> : null}
          <Checkbox checked={terms} onChange={setTerms}>
            {t("register.terms")}
          </Checkbox>
          <ErrorMessage error={error} />
          <Button type="submit" busy={busy} disabled={!terms}>
            {usePhone && !otpSent ? t("auth.sendCode") : t("auth.createAccount")}
          </Button>
        </form>
        <p className="small" style={{ marginTop: "1rem" }}>
          {t("auth.haveAccount")} <Link to="/login">{t("auth.signIn")}</Link>
        </p>
      </Card>
    </PublicLayout>
  );
}

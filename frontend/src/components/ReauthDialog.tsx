import { useEffect, useRef, useState, type FormEvent } from "react";
import { post, setAccessToken, setReauthHandler } from "../api/client";
import type { TokenResponse } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { useI18n } from "../i18n";
import { Button, ErrorMessage, Input, Modal, useAction } from "./ui";

/**
 * Sensitive actions (exports, deletion, revoking all sharing, 2FA changes)
 * require a recent re-authentication. When the API answers
 * `reauth_required`, this dialog asks the user to confirm and the request
 * is retried automatically.
 */
export function ReauthDialog() {
  const { t } = useI18n();
  const { me } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [totp, setTotp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const resolver = useRef<((ok: boolean) => void) | null>(null);
  const { busy, error, run, setError } = useAction();
  const phoneOnly = !!me && !me.email && !!me.phone;

  useEffect(() => {
    setReauthHandler(
      () =>
        new Promise<boolean>((resolve) => {
          resolver.current = resolve;
          setPassword("");
          setOtp("");
          setTotp("");
          setOtpSent(false);
          setError(null);
          setOpen(true);
        }),
    );
    return () => setReauthHandler(null);
  }, [setError]);

  const close = (ok: boolean) => {
    setOpen(false);
    resolver.current?.(ok);
    resolver.current = null;
  };

  const sendOtp = () =>
    run(async () => {
      await post("/auth/otp/request", { phone: me?.phone, purpose: "reauth" });
      setOtpSent(true);
    });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const res = await post<TokenResponse>("/auth/reauth", {
        password: phoneOnly ? undefined : password,
        otp_code: phoneOnly ? otp : undefined,
        totp_code: me?.totp_enabled ? totp : undefined,
      });
      setAccessToken(res.access_token);
      close(true);
    });
  };

  return (
    <Modal open={open} title={t("reauth.title")} onClose={() => close(false)}>
      <form onSubmit={submit} className="stack">
        <p>{t("reauth.body")}</p>
        {phoneOnly ? (
          <>
            {!otpSent ? (
              <Button type="button" variant="secondary" onClick={sendOtp} busy={busy}>
                {t("auth.sendCode")}
              </Button>
            ) : null}
            <Input label={t("auth.otpCode")} inputMode="numeric" autoComplete="one-time-code" value={otp} onChange={(e) => setOtp(e.target.value)} required />
          </>
        ) : (
          <Input label={t("auth.password")} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus />
        )}
        {me?.totp_enabled ? (
          <Input label={t("auth.totpCode")} inputMode="numeric" autoComplete="one-time-code" value={totp} onChange={(e) => setTotp(e.target.value)} required />
        ) : null}
        <ErrorMessage error={error} />
        <div className="row-end">
          <Button type="button" variant="ghost" onClick={() => close(false)}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" busy={busy}>
            {t("reauth.confirm")}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

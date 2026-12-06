import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { patch } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { PublicLayout } from "../../components/Layout";
import { Button, Card, ErrorMessage, Input, useAction } from "../../components/ui";
import { Checkbox, SafetyResources } from "../../components/widgets";
import { useI18n } from "../../i18n";

/** First-run flow: name, how privacy works, safety information. */
export function ClientOnboarding() {
  const { t } = useI18n();
  const { me, reload } = useAuth();
  const navigate = useNavigate();
  const profile = me?.client_profile;
  const [step, setStep] = useState(profile?.privacy_reviewed_at ? (profile.safety_info_acknowledged_at ? 2 : 1) : 0);
  const [name, setName] = useState(profile?.preferred_name ?? me?.full_name.split(" ")[0] ?? "");
  const [privacyOk, setPrivacyOk] = useState(!!profile?.privacy_reviewed_at);
  const [safetyOk, setSafetyOk] = useState(!!profile?.safety_info_acknowledged_at);
  const { busy, error, run } = useAction();

  const save = (body: Record<string, unknown>, next: number | "done") =>
    run(async () => {
      await patch("/me/client/onboarding", body);
      if (next === "done") {
        await reload();
        navigate("/client", { replace: true });
      } else setStep(next);
    });

  return (
    <PublicLayout>
      <Card className="auth-card">
        <p className="small muted">{t("onboarding.step", { n: step + 1, total: 3 })}</p>
        {step === 0 ? (
          <div className="stack">
            <h1>{t("onboarding.privacyTitle")}</h1>
            <ul className="stack-sm" style={{ paddingLeft: "1.2rem", margin: 0 }}>
              <li>{t("onboarding.privacy1")}</li>
              <li>{t("onboarding.privacy2")}</li>
              <li>{t("onboarding.privacy3")}</li>
              <li>{t("onboarding.privacy4")}</li>
            </ul>
            <Input label={t("onboarding.preferredName")} value={name} onChange={(e) => setName(e.target.value)} maxLength={80} />
            <Checkbox checked={privacyOk} onChange={setPrivacyOk}>
              {t("onboarding.privacyAck")}
            </Checkbox>
            <ErrorMessage error={error} />
            <Button busy={busy} disabled={!privacyOk} onClick={() => save({ preferred_name: name || null, privacy_reviewed: true }, 1)}>
              {t("common.continue")}
            </Button>
          </div>
        ) : null}
        {step === 1 ? (
          <div className="stack">
            <h1>{t("onboarding.safetyTitle")}</h1>
            <p>{t("onboarding.safetyBody")}</p>
            <SafetyResources />
            <Checkbox checked={safetyOk} onChange={setSafetyOk}>
              {t("onboarding.safetyAck")}
            </Checkbox>
            <ErrorMessage error={error} />
            <Button busy={busy} disabled={!safetyOk} onClick={() => save({ safety_info_acknowledged: true }, 2)}>
              {t("common.continue")}
            </Button>
          </div>
        ) : null}
        {step === 2 ? (
          <div className="stack">
            <h1>{t("onboarding.readyTitle")}</h1>
            <p>{t("onboarding.readyBody")}</p>
            <ErrorMessage error={error} />
            <Button busy={busy} onClick={() => save({ complete: true }, "done")}>
              {t("onboarding.start")}
            </Button>
          </div>
        ) : null}
      </Card>
    </PublicLayout>
  );
}

import { Link } from "react-router-dom";
import { PublicLayout } from "../../components/Layout";
import { Card } from "../../components/ui";
import { SafetyResources } from "../../components/widgets";
import { useI18n } from "../../i18n";

export function Landing() {
  const { t } = useI18n();
  const features: [string, string, string][] = [
    ["🔒", "landing.f1.title", "landing.f1.body"],
    ["✎", "landing.f2.title", "landing.f2.body"],
    ["✦", "landing.f3.title", "landing.f3.body"],
    ["⇄", "landing.f4.title", "landing.f4.body"],
  ];
  return (
    <PublicLayout>
      <section className="hero">
        <h1>{t("landing.title")}</h1>
        <p>{t("landing.subtitle")}</p>
        <div className="row" style={{ marginTop: "1.25rem" }}>
          <Link to="/register" className="btn btn-primary">
            {t("landing.getStarted")}
          </Link>
          <Link to="/login" className="btn btn-secondary">
            {t("auth.signIn")}
          </Link>
          <Link to="/register?role=therapist" className="btn btn-ghost">
            {t("landing.forTherapists")}
          </Link>
        </div>
      </section>
      <div className="grid">
        {features.map(([icon, title, body]) => (
          <Card key={title}>
            <div style={{ fontSize: "1.5rem" }} aria-hidden>
              {icon}
            </div>
            <h2>{t(title as "landing.f1.title")}</h2>
            <p className="muted">{t(body as "landing.f1.body")}</p>
          </Card>
        ))}
      </div>
      <div style={{ marginTop: "1.5rem" }}>
        <Notice />
      </div>
      <p className="footer-note">
        <Link to="/help">{t("nav.help")}</Link>
      </p>
    </PublicLayout>
  );
}

function Notice() {
  const { t } = useI18n();
  return (
    <div className="stack">
      <p className="muted small">{t("landing.notEmergency")}</p>
      <SafetyResources compact />
    </div>
  );
}

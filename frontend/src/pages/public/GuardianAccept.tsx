import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { post } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { PublicLayout } from "../../components/Layout";
import { Button, Card, ErrorMessage, Notice, Spinner, useAction } from "../../components/ui";
import { useI18n } from "../../i18n";

/**
 * Landing page for a guardian invitation link. New guardians create an account
 * from here; existing guardian accounts accept while signed in.
 */
export function GuardianAccept() {
  const { t } = useI18n();
  const { me, loading } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { busy, error, run } = useAction();

  if (loading) return <Spinner />;

  return (
    <PublicLayout>
      <Card className="auth-card">
        <h1>{t("guardianAccept.title")}</h1>
        <p>{t("guardianAccept.body")}</p>
        <Notice>{t("guardianAccept.limits")}</Notice>
        {!token ? <ErrorMessage error={new Error(t("verify.invalid"))} /> : null}
        {me?.role === "guardian" ? (
          <div className="stack">
            <ErrorMessage error={error} />
            <Button
              busy={busy}
              disabled={!token}
              onClick={() =>
                run(async () => {
                  await post("/guardian/accept", { token });
                  navigate("/guardian");
                })
              }
            >
              {t("guardianAccept.accept")}
            </Button>
          </div>
        ) : me ? (
          <Notice tone="warn">{t("guardianAccept.wrongAccount")}</Notice>
        ) : (
          <div className="stack">
            <Link className="btn btn-primary" to={`/register?guardian_token=${encodeURIComponent(token)}`}>
              {t("guardianAccept.create")}
            </Link>
            <Link className="btn btn-secondary" to="/login" state={{ from: `/guardian/accept?token=${encodeURIComponent(token)}` }}>
              {t("guardianAccept.signIn")}
            </Link>
          </div>
        )}
      </Card>
    </PublicLayout>
  );
}

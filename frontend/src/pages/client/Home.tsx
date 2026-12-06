import { Link } from "react-router-dom";
import { get } from "../../api/client";
import type { Connection, JournalEntry, MoodCheckIn } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Card, PageHeader, Spinner, useLoad } from "../../components/ui";
import { MOOD_EMOJI, SafetyResources, SharedBadge } from "../../components/widgets";
import { useI18n } from "../../i18n";

export function ClientHome() {
  const { t, label, formatDate } = useI18n();
  const { me } = useAuth();
  const name = me?.client_profile?.preferred_name || me?.full_name.split(" ")[0] || "";
  const { data, loading } = useLoad(async () => {
    const [journals, moods, connections] = await Promise.all([
      get<JournalEntry[]>("/journals", { limit: 3 }),
      get<MoodCheckIn[]>("/moods", { limit: 1 }),
      get<Connection[]>("/connections"),
    ]);
    return { journals, moods, connections };
  });
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "home.morning" : hour < 17 ? "home.afternoon" : "home.evening";
  const active = data?.connections.find((c) => c.status === "active" || c.status === "disconnect_requested");
  const pending = data?.connections.filter((c) => c.status === "pending" && c.awaiting === "client") ?? [];
  const lastMood = data?.moods[0];

  return (
    <>
      <PageHeader title={t(greeting as "home.morning", { name })} subtitle={t("home.subtitle")} />
      <div className="grid" style={{ marginBottom: "1rem" }}>
        <Link to="/client/mood" className="card-link">
          <Card>
            <h2>☺ {t("home.checkIn")}</h2>
            <p className="muted small">{t("home.checkInBody")}</p>
          </Card>
        </Link>
        <Link to="/client/journal/new" className="card-link">
          <Card>
            <h2>✎ {t("home.write")}</h2>
            <p className="muted small">{t("home.writeBody")}</p>
          </Card>
        </Link>
        <Link to="/client/voice" className="card-link">
          <Card>
            <h2>🎙 {t("home.voice")}</h2>
            <p className="muted small">{t("home.voiceBody")}</p>
          </Card>
        </Link>
        <Link to="/client/companion" className="card-link">
          <Card>
            <h2>✦ {t("home.talk")}</h2>
            <p className="muted small">{t("home.talkBody")}</p>
          </Card>
        </Link>
      </div>
      {loading ? (
        <Spinner />
      ) : (
        <div className="grid-2">
          <Card title={t("home.therapist")}>
            {pending.length > 0 ? (
              <p>
                {t("home.pendingInvite")} <Link to="/client/connect">{t("home.review")}</Link>
              </p>
            ) : null}
            {active ? (
              <>
                <p>
                  <strong>{active.therapist?.full_name}</strong>
                  {active.therapist?.professional_title ? <span className="muted"> · {active.therapist.professional_title}</span> : null}
                </p>
                <Link to="/client/privacy">{t("home.manageSharing")}</Link>
              </>
            ) : pending.length === 0 ? (
              <>
                <p className="muted">{t("home.noTherapist")}</p>
                <Link to="/client/connect">{t("home.connect")}</Link>
              </>
            ) : null}
          </Card>
          <Card title={t("home.lastMood")}>
            {lastMood ? (
              <p>
                <span style={{ fontSize: "1.5rem" }} aria-hidden>
                  {MOOD_EMOJI[lastMood.mood]}
                </span>{" "}
                <strong>{label("mood", lastMood.mood)}</strong> <span className="muted small">· {formatDate(lastMood.created_at)}</span>
              </p>
            ) : (
              <p className="muted">{t("home.noMood")}</p>
            )}
            <Link to="/client/insights">{t("nav.insights")}</Link>
          </Card>
          <Card title={t("home.recent")} actions={<Link to="/client/journal">{t("common.viewAll")}</Link>}>
            {data?.journals.length ? (
              <ul className="list">
                {data.journals.map((j) => (
                  <li key={j.id}>
                    <Link to={`/client/journal/${j.id}`} className="list-link">
                      <div className="row-between">
                        <span className="list-title">{j.title || t("journal.untitled")}</span>
                        <SharedBadge shared={j.is_shared} />
                      </div>
                      <span className="small muted">{formatDate(j.created_at)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">{t("journal.empty")}</p>
            )}
          </Card>
          <SafetyResources compact />
        </div>
      )}
    </>
  );
}

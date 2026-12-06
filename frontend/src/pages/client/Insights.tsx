import { useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../../api/client";
import type { InsightsSummary } from "../../api/types";
import { Card, Empty, ErrorMessage, Notice, PageHeader, Select, Spinner, useLoad } from "../../components/ui";
import { BarChart, HBars, MOOD_EMOJI } from "../../components/widgets";
import { useI18n } from "../../i18n";

const POSITIVE = ["great", "good"];
const HARD = ["low", "struggling", "anxious", "angry", "numb"];

export function ClientInsights() {
  const { t, label, formatDate } = useI18n();
  const [days, setDays] = useState(30);
  const { data, loading, error } = useLoad(() => get<InsightsSummary>("/insights", { days }), [days]);

  const dist = data ? Object.entries(data.mood_distribution).sort((a, b) => b[1] - a[1]) : [];
  const top = dist[0]?.[0];
  const positive = dist.filter(([m]) => POSITIVE.includes(m)).reduce((n, [, c]) => n + c, 0);
  const hard = dist.filter(([m]) => HARD.includes(m)).reduce((n, [, c]) => n + c, 0);

  // Gentle, non-diagnostic reflections built only from the person's own data.
  const reflections: string[] = [];
  if (data) {
    if (data.checkins === 0 && data.journals_written === 0) reflections.push(t("insights.r.nothingYet"));
    if (top) reflections.push(t("insights.r.topMood", { mood: label("mood", top).toLowerCase() }));
    if (data.checkins >= 3 && positive > hard) reflections.push(t("insights.r.moreGood"));
    if (data.checkins >= 3 && hard > positive) reflections.push(t("insights.r.moreHard"));
    if (data.common_emotions[0]) reflections.push(t("insights.r.emotion", { emotion: label("emotion", data.common_emotions[0].word).toLowerCase() }));
    if (data.journals_written >= 3) reflections.push(t("insights.r.writing", { n: data.journals_written }));
  }

  return (
    <>
      <PageHeader
        title={t("insights.title")}
        subtitle={t("insights.subtitle")}
        actions={
          <div style={{ minWidth: 170 }}>
            <Select label={t("timeline.period")} value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {[7, 30, 90, 365].map((d) => (
                <option key={d} value={d}>
                  {label("period", String(d))}
                </option>
              ))}
            </Select>
          </div>
        }
      />
      <Notice>{t("insights.disclaimer")}</Notice>
      <ErrorMessage error={error} />
      {loading || !data ? (
        <Spinner />
      ) : (
        <div className="stack">
          <Card title={t("insights.reflections")}>
            <ul style={{ margin: 0, paddingLeft: "1.2rem" }} className="stack-sm">
              {reflections.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </Card>
          <div className="grid-2">
            <Card title={t("insights.moodMix")}>
              {dist.length ? (
                <HBars data={dist.map(([m, c]) => ({ label: `${MOOD_EMOJI[m] ?? ""} ${label("mood", m)}`, value: c }))} />
              ) : (
                <Empty title={t("home.noMood")}>
                  <Link to="/client/mood">{t("home.checkIn")}</Link>
                </Empty>
              )}
              <p className="small muted">{t("insights.checkins", { n: data.checkins })}</p>
            </Card>
            <Card title={t("insights.emotions")}>
              {data.common_emotions.length ? (
                <HBars data={data.common_emotions.map((e) => ({ label: label("emotion", e.word), value: e.entries }))} />
              ) : (
                <p className="muted">{t("insights.noEmotions")}</p>
              )}
            </Card>
          </div>
          {data.mood_by_week.length ? (
            <Card title={t("insights.weekly")}>
              <BarChart
                caption={t("insights.weekly")}
                data={data.mood_by_week.map((w) => ({
                  label: formatDate(w.week_start, { day: "numeric", month: "short" }),
                  value: Object.values(w.counts).reduce((a, b) => a + b, 0),
                }))}
              />
              <p className="small muted">{t("insights.weeklyHint")}</p>
            </Card>
          ) : null}
          <Card title={t("insights.themes")}>
            {!data.themes_enabled ? (
              <p className="muted">
                {t("insights.themesOff")} <Link to="/client/settings/ai">{t("nav.settings")}</Link>
              </p>
            ) : data.themes.length ? (
              <>
                <div className="chips">
                  {data.themes.map((th) => (
                    <span key={th.word} className="chip" style={{ cursor: "default" }}>
                      {th.word} <span className="muted small">×{th.entries}</span>
                    </span>
                  ))}
                </div>
                {data.connections.length ? (
                  <ul style={{ paddingLeft: "1.2rem", marginTop: "1rem" }}>
                    {data.connections.map((c) => (
                      <li key={c.theme}>
                        {t("insights.connection", {
                          theme: c.theme,
                          dates: c.earlier_dates.map((d) => formatDate(d, { day: "numeric", month: "short" })).join(", "),
                        })}
                      </li>
                    ))}
                  </ul>
                ) : null}
                <p className="small muted">{t("insights.themesPrivate")}</p>
              </>
            ) : (
              <p className="muted">{t("insights.noThemes")}</p>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

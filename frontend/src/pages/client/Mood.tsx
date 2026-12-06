import { useState } from "react";
import { del, get, post } from "../../api/client";
import type { MoodCheckIn, Visibility } from "../../api/types";
import { Button, Card, Empty, ErrorMessage, Notice, PageHeader, Spinner, TextArea, useAction, useLoad } from "../../components/ui";
import { BarChart, ConfirmButton, MOOD_EMOJI, SharedBadge, VisibilityPicker } from "../../components/widgets";
import { useI18n } from "../../i18n";
import { categoryDefault, isConnected, useSharingOverview } from "./Journal";

export function ClientMood() {
  const { t, label, formatDate } = useI18n();
  const options = useLoad(() => get<{ moods: string[]; emotions: string[] }>("/moods/options"));
  const history = useLoad(() => get<MoodCheckIn[]>("/moods", { limit: 60 }));
  const overview = useSharingOverview();
  const [mood, setMood] = useState<string | null>(null);
  const [emotions, setEmotions] = useState<string[]>([]);
  const [intensity, setIntensity] = useState<number | null>(null);
  const [context, setContext] = useState("");
  const [visibility, setVisibility] = useState<Visibility>("inherit");
  const [done, setDone] = useState(false);
  const { busy, error, run } = useAction();

  const toggleEmotion = (e: string) => setEmotions((cur) => (cur.includes(e) ? cur.filter((x) => x !== e) : cur.length >= 8 ? cur : [...cur, e]));

  const submit = () =>
    run(async () => {
      await post("/moods", { mood, emotions, intensity, context: context.trim() || null, visibility });
      setMood(null);
      setEmotions([]);
      setIntensity(null);
      setContext("");
      setVisibility("inherit");
      setDone(true);
      await history.reload();
    });

  // Last 14 days, one bar per day: number of check-ins.
  const days = [...Array(14)].map((_, i) => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - (13 - i));
    return d;
  });
  const perDay = days.map((d) => ({
    label: formatDate(d, { day: "numeric", month: "short" }),
    value: (history.data ?? []).filter((m) => new Date(m.created_at).toDateString() === d.toDateString()).length,
  }));

  return (
    <>
      <PageHeader title={t("mood.title")} subtitle={t("mood.subtitle")} />
      <Card title={t("mood.howAreYou")}>
        {options.loading ? (
          <Spinner />
        ) : (
          <div className="stack">
            <div className="mood-grid" role="group" aria-label={t("mood.howAreYou")}>
              {options.data?.moods.map((m) => (
                <button key={m} type="button" className="mood-btn" aria-pressed={mood === m} onClick={() => setMood(m)}>
                  <span className="emoji" aria-hidden>
                    {MOOD_EMOJI[m]}
                  </span>
                  {label("mood", m)}
                </button>
              ))}
            </div>
            {mood ? (
              <>
                <div>
                  <p className="toggle-label">{t("mood.emotions")}</p>
                  <div className="chips" role="group" aria-label={t("mood.emotions")}>
                    {options.data?.emotions.map((e) => (
                      <button key={e} type="button" className="chip" aria-pressed={emotions.includes(e)} onClick={() => toggleEmotion(e)}>
                        {label("emotion", e)}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="toggle-label">{t("mood.intensity")}</p>
                  <div className="chips" role="group" aria-label={t("mood.intensity")}>
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button key={n} type="button" className="chip" aria-pressed={intensity === n} onClick={() => setIntensity(intensity === n ? null : n)}>
                        {n}
                      </button>
                    ))}
                  </div>
                  <p className="hint">{t("mood.intensityHint")}</p>
                </div>
                <TextArea label={t("mood.context")} value={context} onChange={(e) => setContext(e.target.value)} rows={3} maxLength={2000} style={{ minHeight: 80 }} />
                <VisibilityPicker
                  value={visibility}
                  onChange={setVisibility}
                  defaultShared={categoryDefault(overview.data, "mood_checkin")}
                  connected={isConnected(overview.data)}
                />
                <ErrorMessage error={error} />
                <div className="row-end">
                  <Button busy={busy} onClick={submit}>
                    {t("mood.save")}
                  </Button>
                </div>
              </>
            ) : null}
            {done && !mood ? (
              <Notice tone="success">
                <span role="status">{t("mood.saved")}</span>
              </Notice>
            ) : null}
          </div>
        )}
      </Card>
      <Card title={t("mood.last14")}>
        <BarChart data={perDay} caption={t("mood.last14")} />
      </Card>
      <Card title={t("mood.history")}>
        {history.loading ? (
          <Spinner />
        ) : !history.data?.length ? (
          <Empty title={t("home.noMood")} />
        ) : (
          <ul className="list">
            {history.data.map((m) => (
              <li key={m.id}>
                <div className="row-between">
                  <span>
                    <span aria-hidden>{MOOD_EMOJI[m.mood]} </span>
                    <strong>{label("mood", m.mood)}</strong>
                    {m.intensity ? <span className="muted small"> · {t("mood.intensityShort", { n: m.intensity })}</span> : null}
                  </span>
                  <span className="row">
                    <SharedBadge shared={m.is_shared} />
                    <ConfirmButton
                      small
                      variant="ghost"
                      label={t("common.delete")}
                      title={t("mood.deleteTitle")}
                      body={t("mood.deleteBody")}
                      onConfirm={async () => {
                        await del(`/moods/${m.id}`);
                        await history.reload();
                      }}
                    />
                  </span>
                </div>
                {m.emotions.length ? <p className="small muted" style={{ margin: "0.2rem 0" }}>{m.emotions.map((e) => label("emotion", e)).join(", ")}</p> : null}
                {m.context ? <p className="small pre" style={{ margin: "0.2rem 0" }}>{m.context}</p> : null}
                <span className="small muted">{formatDate(m.created_at, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}

import { useState } from "react";
import { Link } from "react-router-dom";
import { get } from "../../api/client";
import type { TimelineItem } from "../../api/types";
import { Badge, Card, Empty, ErrorMessage, PageHeader, Select, Spinner, useLoad } from "../../components/ui";
import { SharedBadge } from "../../components/widgets";
import { useI18n } from "../../i18n";

const TYPES: TimelineItem["type"][] = ["journal", "session_reflection", "voice_transcript", "milestone", "mood_checkin", "session"];

function linkFor(item: TimelineItem): string | null {
  if (item.type === "mood_checkin") return "/client/mood";
  if (item.type === "session") return null;
  return `/client/journal/${item.id}`;
}

export function ClientTimeline() {
  const { t, label, formatDate } = useI18n();
  const [days, setDays] = useState(90);
  const [include, setInclude] = useState<TimelineItem["type"][]>(TYPES);
  const { data, loading, error } = useLoad(() => get<TimelineItem[]>("/timeline", { days, include }), [days, include.join(",")]);

  const groups: { day: string; items: TimelineItem[] }[] = [];
  for (const item of data ?? []) {
    const day = formatDate(item.at, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    const last = groups[groups.length - 1];
    if (last?.day === day) last.items.push(item);
    else groups.push({ day, items: [item] });
  }

  return (
    <>
      <PageHeader title={t("timeline.title")} subtitle={t("timeline.subtitle")} />
      <Card>
        <div className="row-between">
          <div className="chips" role="group" aria-label={t("timeline.show")}>
            {TYPES.map((ty) => (
              <button
                key={ty}
                type="button"
                className="chip"
                aria-pressed={include.includes(ty)}
                onClick={() => setInclude((cur) => (cur.includes(ty) ? (cur.length > 1 ? cur.filter((x) => x !== ty) : cur) : [...cur, ty]))}
              >
                {label("timelineType", ty)}
              </button>
            ))}
          </div>
          <div style={{ minWidth: 180 }}>
            <Select label={t("timeline.period")} value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {[30, 90, 365, 3650].map((d) => (
                <option key={d} value={d}>
                  {label("period", String(d))}
                </option>
              ))}
            </Select>
          </div>
        </div>
      </Card>
      <ErrorMessage error={error} />
      {loading ? (
        <Spinner />
      ) : !groups.length ? (
        <Empty title={t("timeline.empty")} />
      ) : (
        <div style={{ marginTop: "1rem" }}>
          {groups.map((g) => (
            <section key={g.day}>
              <h2 className="timeline-day">{g.day}</h2>
              <ul className="timeline">
                {g.items.map((item) => {
                  const to = linkFor(item);
                  const inner = (
                    <>
                      <div className="row">
                        <strong>{item.type === "mood_checkin"
                            ? label("mood", item.title)
                            : item.type === "session"
                              ? `${t("timeline.sessionWith")} · ${label("sessionStatus", item.title)}`
                              : item.title || t("journal.untitled")}</strong>
                        <Badge>{label("timelineType", item.type)}</Badge>
                        {item.is_draft ? <Badge tone="warn">{t("journal.draft")}</Badge> : null}
                        {item.type !== "session" ? <SharedBadge shared={item.shared} /> : null}
                      </div>
                      {item.preview ? <p className="small muted" style={{ margin: "0.2rem 0 0" }}>{item.preview}</p> : null}
                      <span className="small muted">{formatDate(item.at, { hour: "numeric", minute: "2-digit" })}</span>
                    </>
                  );
                  return (
                    <li key={`${item.type}-${item.id}`}>
                      {to ? (
                        <Link to={to} className="list-link">
                          {inner}
                        </Link>
                      ) : (
                        inner
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { download, get, patch, post, put } from "../../api/client";
import type { ClientDetail, Insight, SharedJournal, SharedMood, TherapySession } from "../../api/types";
import { Badge, Button, Card, Empty, ErrorMessage, Input, Modal, Notice, PageHeader, Spinner, Tabs, TextArea, useAction, useLoad } from "../../components/ui";
import { MOOD_EMOJI } from "../../components/widgets";
import { useI18n } from "../../i18n";
import { NotVerified, useIsVerified } from "./Dashboard";

type Tab = "shared" | "moods" | "sessions" | "summaries";

export function TherapistClient() {
  const { clientId } = useParams();
  const { t, label, formatDate } = useI18n();
  const verified = useIsVerified();
  const [tab, setTab] = useState<Tab>("shared");
  const detail = useLoad(() => (verified ? get<ClientDetail>(`/therapist/clients/${clientId}`) : Promise.resolve(null)), [clientId, verified]);
  const exporter = useAction();
  const [format, setFormat] = useState<"pdf" | "docx" | "csv">("pdf");

  if (!verified) return <NotVerified />;
  if (detail.loading) return <Spinner />;
  if (detail.error || !detail.data) return <ErrorMessage error={detail.error} />;
  const c = detail.data;
  const tabs: { id: Tab; label: string }[] = [
    ...(c.can_view_shared
      ? [
          { id: "shared" as Tab, label: t("therapist.tab.shared", { n: c.shared_journal_count }) },
          { id: "moods" as Tab, label: t("therapist.tab.moods", { n: c.shared_mood_count }) },
        ]
      : []),
    { id: "sessions", label: t("therapist.tab.sessions") },
    ...(c.can_view_shared ? [{ id: "summaries" as Tab, label: t("therapist.tab.summaries") }] : []),
  ];
  const current = tabs.some((x) => x.id === tab) ? tab : tabs[0].id;

  return (
    <>
      <PageHeader
        title={c.full_name}
        subtitle={
          <>
            {c.preferred_name ? `${t("therapist.prefers", { name: c.preferred_name })} · ` : ""}
            {c.connected_since ? t("connect.since", { date: formatDate(c.connected_since) }) : ""}
            {" · "}
            {label("language", c.language)}
          </>
        }
        actions={
          <div className="row">
            <Badge tone={c.status === "active" ? "ok" : "warn"}>{label("connStatus", c.status)}</Badge>
            {c.is_minor ? <Badge tone="warn">{t("therapist.minor")}</Badge> : null}
            <select aria-label={t("settings.format")} value={format} onChange={(e) => setFormat(e.target.value as "pdf")} style={{ width: "auto" }}>
              <option value="pdf">PDF</option>
              <option value="docx">DOCX</option>
              <option value="csv">CSV</option>
            </select>
            <Button variant="secondary" busy={exporter.busy} onClick={() => exporter.run(() => download(`/therapist/clients/${clientId}/export`, { format }))}>
              {t("therapist.export")}
            </Button>
          </div>
        }
      />
      <ErrorMessage error={exporter.error} />
      {c.status === "disconnect_requested" ? <Notice tone="warn">{t("therapist.disconnectRequestedNote")}</Notice> : null}
      {!c.can_view_shared && c.status !== "disconnect_requested" ? <Notice tone="info">{t("therapist.endedNote")}</Notice> : null}
      {c.is_minor ? <Notice>{t("therapist.minorNote")}</Notice> : null}
      <Tabs label={c.full_name} value={current} onChange={setTab} tabs={tabs} />
      {current === "shared" ? <SharedJournals clientId={clientId!} /> : null}
      {current === "moods" ? <SharedMoods clientId={clientId!} /> : null}
      {current === "sessions" ? <Sessions clientId={clientId!} active={c.status === "active"} /> : null}
      {current === "summaries" ? <Summaries clientId={clientId!} /> : null}
    </>
  );
}

function SharedJournals({ clientId }: { clientId: string }) {
  const { t, label, formatDate } = useI18n();
  const { data, loading, error, setData } = useLoad(() => get<SharedJournal[]>(`/therapist/clients/${clientId}/journals`, { limit: 100 }), [clientId]);
  const markReviewed = async (j: SharedJournal) => {
    await post(`/therapist/clients/${clientId}/reviewed`, { resource_type: "journal_entry", resource_id: j.id });
    setData((cur) => cur?.map((x) => (x.id === j.id ? { ...x, reviewed: true } : x)) ?? null);
  };
  if (loading) return <Spinner />;
  return (
    <>
      <ErrorMessage error={error} />
      <p className="small muted">{t("therapist.sharedNote")}</p>
      {!data?.length ? (
        <Empty title={t("therapist.noShared")} />
      ) : (
        data.map((j) => (
          <Card
            key={j.id}
            title={j.title || t("journal.untitled")}
            actions={
              j.reviewed ? (
                <Badge tone="ok">✓ {t("therapist.reviewed")}</Badge>
              ) : (
                <Button variant="secondary" className="small" onClick={() => markReviewed(j)}>
                  {t("therapist.markReviewed")}
                </Button>
              )
            }
          >
            <p className="small muted">
              {label("journalKind", j.kind)} · {t("therapist.written", { date: formatDate(j.created_at) })}
              {j.shared_at ? ` · ${t("privacy.sharedOn", { date: formatDate(j.shared_at) })}` : ""}
            </p>
            <div className="pre">{j.body}</div>
          </Card>
        ))
      )}
    </>
  );
}

function SharedMoods({ clientId }: { clientId: string }) {
  const { t, label, formatDate } = useI18n();
  const { data, loading, error, setData } = useLoad(() => get<SharedMood[]>(`/therapist/clients/${clientId}/moods`, { limit: 200 }), [clientId]);
  const markReviewed = async (m: SharedMood) => {
    await post(`/therapist/clients/${clientId}/reviewed`, { resource_type: "mood_checkin", resource_id: m.id });
    setData((cur) => cur?.map((x) => (x.id === m.id ? { ...x, reviewed: true } : x)) ?? null);
  };
  if (loading) return <Spinner />;
  return (
    <Card>
      <ErrorMessage error={error} />
      {!data?.length ? (
        <Empty title={t("therapist.noShared")} />
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{t("therapist.date")}</th>
                <th>{t("therapist.mood")}</th>
                <th>{t("mood.emotions")}</th>
                <th>{t("mood.intensity")}</th>
                <th>{t("mood.context")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {data.map((m) => (
                <tr key={m.id}>
                  <td>{formatDate(m.created_at, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}</td>
                  <td>
                    {MOOD_EMOJI[m.mood]} {label("mood", m.mood)}
                  </td>
                  <td>{m.emotions.map((e) => label("emotion", e)).join(", ") || "—"}</td>
                  <td>{m.intensity ?? "—"}</td>
                  <td className="pre">{m.context || "—"}</td>
                  <td>
                    {m.reviewed ? (
                      <Badge tone="ok">✓</Badge>
                    ) : (
                      <Button variant="ghost" className="small" onClick={() => markReviewed(m)}>
                        {t("therapist.markReviewed")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function toLocalInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function Sessions({ clientId, active }: { clientId: string; active: boolean }) {
  const { t, label, formatDate } = useI18n();
  const sessions = useLoad(() => get<TherapySession[]>(`/therapist/clients/${clientId}/sessions`), [clientId]);
  const [when, setWhen] = useState(() => {
    const d = new Date(Date.now() + 7 * 864e5);
    d.setMinutes(0, 0, 0);
    return toLocalInput(d);
  });
  const [duration, setDuration] = useState("50");
  const [openNote, setOpenNote] = useState<TherapySession | null>(null);
  const { busy, error, run } = useAction();

  const create = () =>
    run(async () => {
      await post(`/therapist/clients/${clientId}/sessions`, {
        session_at: new Date(when).toISOString(),
        duration_minutes: duration ? Number(duration) : null,
        status: new Date(when) < new Date() ? "completed" : "upcoming",
      });
      await sessions.reload();
    });

  const setStatus = (s: TherapySession, status: string) =>
    run(async () => {
      await patch(`/therapist/sessions/${s.id}`, { status });
      await sessions.reload();
    });

  return (
    <div className="stack">
      {active ? (
        <Card title={t("therapist.addSession")}>
          <div className="row" style={{ alignItems: "flex-end" }}>
            <div style={{ minWidth: 220 }}>
              <Input label={t("therapist.when")} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
            </div>
            <div style={{ width: 140 }}>
              <Input label={t("therapist.duration")} type="number" min={5} max={480} value={duration} onChange={(e) => setDuration(e.target.value)} />
            </div>
            <Button busy={busy} onClick={create}>
              {t("common.add")}
            </Button>
          </div>
          <ErrorMessage error={error} />
        </Card>
      ) : null}
      <Card title={t("therapist.tab.sessions")}>
        {sessions.loading ? (
          <Spinner />
        ) : !sessions.data?.length ? (
          <Empty title={t("therapist.noSessions")} />
        ) : (
          <ul className="list">
            {sessions.data.map((s) => (
              <li key={s.id} className="row-between">
                <div>
                  <strong>{formatDate(s.session_at, { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })}</strong>
                  {s.duration_minutes ? <span className="muted small"> · {t("therapist.minutes", { n: s.duration_minutes })}</span> : null}
                  <div className="row" style={{ marginTop: "0.25rem" }}>
                    <Badge>{label("sessionStatus", s.status)}</Badge>
                    {s.note ? (
                      <Badge tone={s.note.status === "approved" ? "ok" : "warn"}>{label("noteStatus", s.note.status)}</Badge>
                    ) : null}
                    {s.note?.ai_assisted ? <Badge tone="ai">{t("therapist.aiAssisted")}</Badge> : null}
                  </div>
                </div>
                <div className="row">
                  {active && s.status === "upcoming" ? (
                    <>
                      <Button variant="ghost" className="small" onClick={() => setStatus(s, "completed")} disabled={busy}>
                        {t("therapist.markCompleted")}
                      </Button>
                      <Button variant="ghost" className="small" onClick={() => setStatus(s, "cancelled")} disabled={busy}>
                        {t("therapist.cancelSession")}
                      </Button>
                    </>
                  ) : null}
                  {s.status !== "cancelled" ? (
                    <Button variant="secondary" className="small" onClick={() => setOpenNote(s)}>
                      {s.note ? t("therapist.openNote") : t("therapist.writeNote")}
                    </Button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Modal open={!!openNote} title={t("therapist.sessionNote")} onClose={() => setOpenNote(null)}>
        {openNote ? (
          <NoteEditor
            session={openNote}
            readOnly={!active}
            onSaved={async () => {
              await sessions.reload();
              setOpenNote(null);
            }}
          />
        ) : null}
      </Modal>
    </div>
  );
}

function NoteEditor({ session, readOnly, onSaved }: { session: TherapySession; readOnly: boolean; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const n = session.note;
  const [notes, setNotes] = useState(n?.notes ?? "");
  const [keyPoints, setKeyPoints] = useState(n?.key_points ?? "");
  const [followUps, setFollowUps] = useState(n?.follow_ups ?? "");
  const [goals, setGoals] = useState(n?.goals ?? "");
  const [insightId, setInsightId] = useState<string | null>(null);
  const [aiDraft, setAiDraft] = useState(false);
  const { busy, error, run } = useAction();

  const organise = () =>
    run(async () => {
      const res = await post<Insight>(`/therapist/sessions/${session.id}/note/organise`, { raw_notes: notes });
      const c = res.content;
      const list = (v: unknown) => (Array.isArray(v) ? v.map((x) => `• ${x}`).join("\n") : typeof v === "string" ? v : "");
      setKeyPoints(list(c.key_points));
      setFollowUps(list(c.follow_ups));
      setGoals(list(c.goals));
      setInsightId(res.id);
      setAiDraft(true);
    });

  const save = (approve: boolean) =>
    run(async () => {
      await put(`/therapist/sessions/${session.id}/note`, {
        notes: notes || null,
        key_points: keyPoints || null,
        follow_ups: followUps || null,
        goals: goals || null,
        approve,
        from_insight_id: insightId,
      });
      await onSaved();
    });

  return (
    <div className="stack">
      {readOnly ? <Notice>{t("therapist.readOnlyNote")}</Notice> : null}
      <TextArea label={t("therapist.notes")} value={notes} onChange={(e) => setNotes(e.target.value)} readOnly={readOnly} rows={6} />
      {!readOnly ? (
        <div>
          <Button variant="secondary" className="small" onClick={organise} busy={busy} disabled={!notes.trim()}>
            ✦ {t("therapist.organise")}
          </Button>
          <p className="hint">{t("therapist.organiseHint")}</p>
        </div>
      ) : null}
      {aiDraft ? (
        <div className="alert alert-ai" role="note">
          <Badge tone="ai">{t("ai.aiLabel")}</Badge> {t("therapist.aiDraftNote")}
        </div>
      ) : null}
      <TextArea label={t("therapist.keyPoints")} value={keyPoints} onChange={(e) => setKeyPoints(e.target.value)} readOnly={readOnly} rows={4} style={{ minHeight: 90 }} />
      <TextArea label={t("therapist.followUps")} value={followUps} onChange={(e) => setFollowUps(e.target.value)} readOnly={readOnly} rows={3} style={{ minHeight: 80 }} />
      <TextArea label={t("therapist.goals")} value={goals} onChange={(e) => setGoals(e.target.value)} readOnly={readOnly} rows={3} style={{ minHeight: 80 }} />
      {n?.status === "approved" && !readOnly ? <p className="hint">{t("therapist.editUnapproves")}</p> : null}
      <ErrorMessage error={error} />
      {!readOnly ? (
        <div className="row-end">
          <Button variant="secondary" onClick={() => save(false)} busy={busy}>
            {t("therapist.saveDraft")}
          </Button>
          <Button onClick={() => save(true)} busy={busy}>
            {t("therapist.approve")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function Summaries({ clientId }: { clientId: string }) {
  const { t, formatDate } = useI18n();
  const insights = useLoad(() => get<Insight[]>(`/therapist/clients/${clientId}/insights`), [clientId]);
  const [since, setSince] = useState("");
  const { busy, error, run } = useAction();
  const generate = () =>
    run(async () => {
      await post(`/therapist/clients/${clientId}/insights/pre-session`, { since: since ? new Date(since).toISOString() : null });
      await insights.reload();
    });
  const setStatus = (i: Insight, status: "reviewed" | "dismissed") =>
    run(async () => {
      await patch(`/therapist/insights/${i.id}`, { status });
      await insights.reload();
    });

  const summaries = insights.data?.filter((i) => i.kind !== "note_organisation") ?? [];

  return (
    <div className="stack">
      <Card title={t("therapist.generateSummary")}>
        <p className="small muted">{t("therapist.summaryExplain")}</p>
        <div className="row" style={{ alignItems: "flex-end" }}>
          <div style={{ minWidth: 200 }}>
            <Input label={t("therapist.since")} type="date" value={since} onChange={(e) => setSince(e.target.value)} hint={t("therapist.sinceHint")} />
          </div>
          <Button busy={busy} onClick={generate}>
            ✦ {t("therapist.generate")}
          </Button>
        </div>
        <ErrorMessage error={error} />
      </Card>
      {insights.loading ? (
        <Spinner />
      ) : !summaries.length ? (
        <Empty title={t("therapist.noSummaries")} />
      ) : (
        summaries.map((i) => <SummaryCard key={i.id} insight={i} onStatus={setStatus} formatDate={formatDate} />)
      )}
    </div>
  );
}

function SummaryCard({
  insight,
  onStatus,
  formatDate,
}: {
  insight: Insight;
  onStatus: (i: Insight, s: "reviewed" | "dismissed") => void;
  formatDate: (d: string) => string;
}) {
  const { t, label } = useI18n();
  const c = insight.content;
  const [expanded, setExpanded] = useState(insight.status === "new");
  useEffect(() => setExpanded(insight.status === "new"), [insight.status]);
  const section = (key: string, title: string) => {
    const v = c[key];
    if (!v || (Array.isArray(v) && !v.length)) return null;
    return (
      <div>
        <h3>{title}</h3>
        {Array.isArray(v) ? (
          <ul style={{ paddingLeft: "1.2rem", marginTop: 0 }}>
            {v.map((x, idx) => (
              <li key={idx}>{x}</li>
            ))}
          </ul>
        ) : (
          <p className="pre">{v}</p>
        )}
      </div>
    );
  };
  return (
    <Card
      title={
        <span className="row">
          <Badge tone="ai">{t("ai.aiLabel")}</Badge> {t("therapist.preSession")} · {formatDate(insight.created_at)}
        </span>
      }
      actions={<Badge tone={insight.status === "new" ? "warn" : "neutral"}>{label("insightStatus", insight.status)}</Badge>}
    >
      <div className="alert alert-ai small">{insight.label}</div>
      <p className="small muted">
        {t("therapist.basedOn", { n: insight.source_count })}
        {insight.period_start ? ` · ${formatDate(insight.period_start)} – ${insight.period_end ? formatDate(insight.period_end) : ""}` : ""}
      </p>
      {expanded ? (
        <div className="stack-sm">
          {section("overview", t("therapist.s.overview"))}
          {section("recurring_themes", t("therapist.s.themes"))}
          {section("changes_over_time", t("therapist.s.changes"))}
          {section("important_updates", t("therapist.s.updates"))}
          {section("discussion_areas", t("therapist.s.discussion"))}
        </div>
      ) : null}
      <div className="row-end">
        <Button variant="ghost" className="small" onClick={() => setExpanded((v) => !v)}>
          {expanded ? t("common.hide") : t("common.show")}
        </Button>
        {insight.status === "new" ? (
          <>
            <Button variant="ghost" className="small" onClick={() => onStatus(insight, "dismissed")}>
              {t("therapist.dismiss")}
            </Button>
            <Button variant="secondary" className="small" onClick={() => onStatus(insight, "reviewed")}>
              {t("therapist.markReviewed")}
            </Button>
          </>
        ) : null}
      </div>
      <p className="small">
        <Link to="/therapist/help">{t("therapist.reportIssue")}</Link>
      </p>
    </Card>
  );
}

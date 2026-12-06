import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { del, get, patch, post } from "../../api/client";
import type { JournalEntry, SharingCategory, SharingOverview, Visibility } from "../../api/types";
import { Badge, Button, Card, Empty, ErrorMessage, Input, Notice, PageHeader, Select, Spinner, Tabs, TextArea, useAction, useLoad } from "../../components/ui";
import { ConfirmButton, SharedBadge, VisibilityPicker } from "../../components/widgets";
import { useI18n } from "../../i18n";

type Filter = "all" | "journal" | "session_reflection" | "milestone" | "voice_transcript" | "drafts" | "shared";

export function useSharingOverview() {
  return useLoad(() => get<SharingOverview>("/sharing/overview"));
}

export function categoryDefault(overview: SharingOverview | null, category: SharingCategory) {
  return overview?.categories.find((c) => c.category === category)?.share_by_default ?? false;
}

export function isConnected(overview: SharingOverview | null) {
  return overview?.therapist?.status === "active";
}

export function ClientJournal() {
  const { t, label, formatDate } = useI18n();
  const [filter, setFilter] = useState<Filter>("all");
  const { data, loading, error } = useLoad(
    () =>
      get<JournalEntry[]>("/journals", {
        kind: ["all", "drafts", "shared"].includes(filter) ? undefined : filter,
        drafts: filter === "drafts" ? true : undefined,
        shared: filter === "shared" ? true : undefined,
        limit: 100,
      }),
    [filter],
  );
  const filters: Filter[] = ["all", "journal", "session_reflection", "milestone", "voice_transcript", "drafts", "shared"];
  return (
    <>
      <PageHeader
        title={t("nav.journal")}
        subtitle={t("journal.subtitle")}
        actions={
          <>
            <Link to="/client/voice" className="btn btn-secondary">
              🎙 {t("home.voice")}
            </Link>
            <Link to="/client/journal/new" className="btn btn-primary">
              {t("journal.new")}
            </Link>
          </>
        }
      />
      <Tabs label={t("journal.filter")} value={filter} onChange={setFilter} tabs={filters.map((f) => ({ id: f, label: label("journalFilter", f) }))} />
      <ErrorMessage error={error} />
      {loading ? (
        <Spinner />
      ) : !data?.length ? (
        <Empty title={t("journal.empty")}>
          <Link to="/client/journal/new" className="btn btn-primary">
            {t("journal.new")}
          </Link>
        </Empty>
      ) : (
        <Card>
          <ul className="list">
            {data.map((j) => (
              <li key={j.id}>
                <Link to={`/client/journal/${j.id}`} className="list-link">
                  <div className="row-between">
                    <span className="list-title">{j.title || t("journal.untitled")}</span>
                    <span className="row">
                      {j.is_draft ? <Badge tone="warn">{t("journal.draft")}</Badge> : null}
                      <SharedBadge shared={j.is_shared} />
                    </span>
                  </div>
                  <p className="muted small" style={{ margin: "0.2rem 0" }}>
                    {j.body.slice(0, 160)}
                    {j.body.length > 160 ? "…" : ""}
                  </p>
                  <span className="small muted">
                    {label("journalKind", j.kind)} · {formatDate(j.created_at, { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

const KIND_CATEGORY: Record<string, SharingCategory> = {
  journal: "journal",
  milestone: "journal",
  session_reflection: "session_reflection",
  voice_transcript: "voice_transcript",
};

export function JournalEditor() {
  const { id } = useParams();
  const isNew = !id;
  const { t, label, formatDate } = useI18n();
  const navigate = useNavigate();
  const overview = useSharingOverview();
  const existing = useLoad(() => (id ? get<JournalEntry>(`/journals/${id}`) : Promise.resolve(null)), [id]);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [kind, setKind] = useState<string>("journal");
  const [visibility, setVisibility] = useState<Visibility>("inherit");
  const [saved, setSaved] = useState<string | null>(null);
  const { busy, error, run } = useAction();

  useEffect(() => {
    const e = existing.data;
    if (e) {
      setTitle(e.title ?? "");
      setBody(e.body);
      setKind(e.kind);
      setVisibility(e.visibility);
    }
  }, [existing.data]);

  const entry = existing.data;
  const defaultShared = categoryDefault(overview.data, KIND_CATEGORY[kind] ?? "journal");
  const connected = isConnected(overview.data);
  const willShare = visibility === "shared" || (visibility === "inherit" && defaultShared);

  const save = (isDraft: boolean) =>
    run(async () => {
      const payload = { title: title.trim() || null, body, visibility, is_draft: isDraft };
      const res = isNew
        ? await post<JournalEntry>("/journals", { ...payload, kind })
        : await patch<JournalEntry>(`/journals/${id}`, payload);
      existing.setData(res);
      setSaved(isDraft ? t("journal.savedDraft") : res.is_shared ? t("journal.savedShared") : t("journal.savedPrivate"));
      if (isNew) navigate(`/client/journal/${res.id}`, { replace: true });
    });

  if (existing.loading || overview.loading) return <Spinner />;
  if (existing.error) return <ErrorMessage error={existing.error} />;

  return (
    <>
      <PageHeader
        title={isNew ? t("journal.new") : title || t("journal.untitled")}
        subtitle={entry ? `${label("journalKind", entry.kind)} · ${formatDate(entry.created_at)}` : t("journal.privateByDefault")}
        actions={<SharedBadge shared={entry?.is_shared ?? false} />}
      />
      <Card>
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            save(false);
          }}
        >
          {isNew ? (
            <Select label={t("journal.type")} value={kind} onChange={(e) => setKind(e.target.value)}>
              {["journal", "session_reflection", "milestone"].map((k) => (
                <option key={k} value={k}>
                  {label("journalKind", k)}
                </option>
              ))}
            </Select>
          ) : null}
          {kind === "session_reflection" ? <p className="hint">{t("journal.reflectionPrompt")}</p> : null}
          {kind === "milestone" ? <p className="hint">{t("journal.milestonePrompt")}</p> : null}
          <Input label={t("journal.title")} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
          <TextArea
            label={t("journal.body")}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            rows={12}
            required
            maxLength={50000}
            placeholder={t("journal.placeholder")}
          />
          <VisibilityPicker value={visibility} onChange={setVisibility} defaultShared={defaultShared} connected={connected} />
          {willShare && connected ? <Notice>{t("journal.willShare", { name: overview.data?.therapist?.full_name ?? "" })}</Notice> : null}
          {saved ? (
            <Notice tone="success">
              <span role="status">{saved}</span>
            </Notice>
          ) : null}
          <ErrorMessage error={error} />
          <div className="row-between">
            <div className="row">
              {!isNew ? (
                <ConfirmButton
                  label={t("common.delete")}
                  title={t("journal.deleteTitle")}
                  body={t("journal.deleteBody")}
                  confirmLabel={t("common.delete")}
                  variant="ghost"
                  onConfirm={async () => {
                    await del(`/journals/${id}`);
                    navigate("/client/journal");
                  }}
                />
              ) : null}
              {entry && !entry.is_draft ? null : (
                <Button type="button" variant="secondary" busy={busy} onClick={() => save(true)} disabled={!body.trim()}>
                  {t("journal.saveDraft")}
                </Button>
              )}
            </div>
            <Button type="submit" busy={busy} disabled={!body.trim()}>
              {t("common.save")}
            </Button>
          </div>
        </form>
      </Card>
      {!isNew ? (
        <p style={{ marginTop: "1rem" }}>
          <Link to={`/client/companion?attach=journal_entry:${id}`}>✦ {t("journal.reflectWithAI")}</Link>
        </p>
      ) : null}
    </>
  );
}

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError, del, get, patch, post } from "../../api/client";
import type { AIMessage, AIMode, Conversation, ConversationDetail, JournalEntry, ReplyOut } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, Empty, ErrorMessage, Notice, PageHeader, Select, Spinner, useAction, useLoad } from "../../components/ui";
import { ConfirmButton, SafetyResources } from "../../components/widgets";
import { useI18n } from "../../i18n";

const MODES: AIMode[] = ["listen", "ask", "reflect", "guide"];

export function ClientCompanion() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { t, label, formatDate } = useI18n();
  const { me } = useAuth();
  const profile = me?.client_profile;
  const prefs = profile?.ai_preferences;
  const allowed = prefs?.allowed_modes?.length ? prefs.allowed_modes : MODES;
  const conversations = useLoad(() => get<Conversation[]>("/ai/conversations"));
  const convo = useLoad(() => (id ? get<ConversationDetail>(`/ai/conversations/${id}`) : Promise.resolve(null)), [id]);
  const [messages, setMessages] = useState<AIMessage[]>([]);
  const [mode, setMode] = useState<AIMode>(prefs?.default_mode ?? "listen");
  const [text, setText] = useState("");
  const [attach, setAttach] = useState<{ resource_type: "journal_entry" | "mood_checkin"; resource_id: string; label: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showSafety, setShowSafety] = useState(false);
  const { busy, error, run } = useAction();
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMessages(convo.data?.messages ?? []);
    if (convo.data) setMode(convo.data.mode);
    setShowSafety(!!convo.data?.messages.some((m) => m.safety_flag));
    setNotice(null);
  }, [convo.data]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length]);

  // ?attach=journal_entry:<id> — reflect on a specific entry.
  useEffect(() => {
    const raw = params.get("attach");
    if (!raw) return;
    const [type, rid] = raw.split(":");
    if (type === "journal_entry" && rid) {
      get<JournalEntry>(`/journals/${rid}`)
        .then((j) => setAttach({ resource_type: "journal_entry", resource_id: j.id, label: j.title || t("journal.untitled") }))
        .catch(() => undefined);
    }
    params.delete("attach");
    setParams(params, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const aiOff = profile && !profile.ai_enabled;
  const paused = profile?.ai_paused_until && new Date(profile.ai_paused_until) > new Date();

  const send = (e: FormEvent) => {
    e.preventDefault();
    const content = text.trim();
    if (!content) return;
    run(async () => {
      let cid = id;
      if (!cid) {
        const c = await post<Conversation>("/ai/conversations", { mode });
        cid = c.id;
      }
      try {
        const res = await post<ReplyOut>(`/ai/conversations/${cid}/messages`, {
          content,
          mode,
          attach: attach ? { resource_type: attach.resource_type, resource_id: attach.resource_id } : undefined,
        });
        setText("");
        setAttach(null);
        setMessages((m) => [...m, res.user_message, res.reply]);
        if (res.safety_support_shown) setShowSafety(true);
        const notes: string[] = [];
        if (res.mode_adapted) notes.push(t("ai.modeAdapted", { mode: label("aiMode", res.mode_used) }));
        if (res.remembered.length) notes.push(t("ai.remembered", { items: res.remembered.join(", ") }));
        setNotice(notes.join(" ") || null);
      } finally {
        if (cid !== id) {
          await conversations.reload();
          navigate(`/client/companion/${cid}`, { replace: true });
        }
      }
    });
  };

  const feedback = async (m: AIMessage, helpful: boolean) => {
    const updated = await post<AIMessage>(`/ai/messages/${m.id}/feedback`, { helpful });
    setMessages((all) => all.map((x) => (x.id === m.id ? updated : x)));
  };

  const errCode = error instanceof ApiError ? error.code : null;

  return (
    <>
      <PageHeader title={t("ai.title")} subtitle={t("ai.subtitle")} />
      <Notice>
        {t("ai.disclaimer")} <strong>{t("ai.privateFromTherapist")}</strong>
      </Notice>
      {aiOff || paused ? (
        <Notice tone="warn">
          {aiOff ? t("ai.off") : t("ai.paused", { until: formatDate(profile!.ai_paused_until!, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) })}{" "}
          <Link to="/client/settings/ai">{t("nav.settings")}</Link>
        </Notice>
      ) : null}
      <div className="companion-layout">
        <aside>
          <Card>
            <Button className="small" style={{ width: "100%" }} onClick={() => navigate("/client/companion")} variant="secondary">
              + {t("ai.newChat")}
            </Button>
            {conversations.loading ? (
              <Spinner />
            ) : (
              <ul className="list" style={{ marginTop: "0.5rem" }}>
                {conversations.data?.map((c) => (
                  <li key={c.id} style={{ padding: "0.5rem 0" }}>
                    <Link to={`/client/companion/${c.id}`} className="list-link" aria-current={c.id === id ? "page" : undefined}>
                      <span className="list-title" style={c.id === id ? { color: "var(--primary)" } : undefined}>
                        {c.title || t("ai.untitled")}
                      </span>
                      <br />
                      <span className="small muted">{formatDate(c.updated_at)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </aside>
        <section aria-label={t("ai.conversation")}>
          {id && convo.data ? (
            <div className="row-between" style={{ marginBottom: "0.5rem" }}>
              <div className="row">
                {convo.data.do_not_remember ? <Badge tone="neutral">{t("ai.notRemembering")}</Badge> : null}
              </div>
              <div className="row">
                <ConfirmButton
                  small
                  variant="ghost"
                  danger={false}
                  label={t("ai.forget")}
                  title={t("ai.forgetTitle")}
                  body={t("ai.forgetBody")}
                  onConfirm={async () => {
                    await post(`/ai/conversations/${id}/forget`);
                    await convo.reload();
                  }}
                />
                <ConfirmButton
                  small
                  variant="ghost"
                  label={t("common.delete")}
                  title={t("ai.deleteTitle")}
                  body={t("ai.deleteBody")}
                  onConfirm={async () => {
                    await del(`/ai/conversations/${id}`);
                    await conversations.reload();
                    navigate("/client/companion");
                  }}
                />
              </div>
            </div>
          ) : null}
          {convo.loading ? (
            <Spinner />
          ) : convo.error ? (
            <ErrorMessage error={convo.error} />
          ) : (
            <div className="chat" aria-live="polite">
              {messages.length === 0 ? <Empty title={t("ai.emptyTitle")}>{t("ai.emptyBody")}</Empty> : null}
              {messages.map((m) => (
                <div key={m.id} className={`bubble bubble-${m.role} ${m.role === "assistant" && m.safety_flag ? "bubble-safety" : ""}`}>
                  <span className="sr-only">{m.role === "user" ? t("ai.you") : t("ai.companion")}: </span>
                  {m.content}
                  {m.role === "assistant" ? (
                    <div className="bubble-meta">
                      <Badge tone="ai">{t("ai.aiLabel")}</Badge>
                      {m.mode ? <span>{label("aiMode", m.mode)}</span> : null}
                      {!m.safety_flag ? (
                        <>
                          <button type="button" aria-pressed={m.helpful === true} onClick={() => feedback(m, true)} aria-label={t("ai.helpful")}>
                            👍
                          </button>
                          <button type="button" aria-pressed={m.helpful === false} onClick={() => feedback(m, false)} aria-label={t("ai.notHelpful")}>
                            👎
                          </button>
                        </>
                      ) : null}
                    </div>
                  ) : m.attached_resource_type ? (
                    <div className="bubble-meta" style={{ color: "#fff" }}>
                      📎 {label("resource", m.attached_resource_type)}
                    </div>
                  ) : null}
                </div>
              ))}
              {busy ? <Spinner label={t("ai.thinking")} /> : null}
              <div ref={endRef} />
            </div>
          )}
          {showSafety ? <SafetyResources /> : null}
          {notice ? (
            <p className="small muted" role="status">
              {notice}
            </p>
          ) : null}
          {errCode === "ai_disabled" || errCode === "ai_paused" ? (
            <Notice tone="warn">
              {(error as ApiError).message} <Link to="/client/settings/ai">{t("nav.settings")}</Link>
            </Notice>
          ) : (
            <ErrorMessage error={error} />
          )}
          {attach ? (
            <p className="small">
              📎 {t("ai.attached", { title: attach.label })}{" "}
              <button type="button" className="btn btn-ghost small" onClick={() => setAttach(null)}>
                {t("common.remove")}
              </button>
            </p>
          ) : null}
          <form className="stack-sm" onSubmit={send}>
            <div className="row">
              <div style={{ minWidth: 200 }}>
                <Select
                  label={t("ai.mode")}
                  value={mode}
                  onChange={async (e) => {
                    const m = e.target.value as AIMode;
                    setMode(m);
                    if (id) await patch(`/ai/conversations/${id}`, { mode: m }).catch(() => undefined);
                  }}
                >
                  {allowed.map((m) => (
                    <option key={m} value={m}>
                      {label("aiMode", m)} — {label("aiModeHint", m)}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
            <div className="composer">
              <label className="sr-only" htmlFor="ai-input">
                {t("ai.placeholder")}
              </label>
              <textarea
                id="ai-input"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={t("ai.placeholder")}
                maxLength={8000}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
              />
              <Button type="submit" busy={busy} disabled={!text.trim() || !!aiOff || !!paused}>
                {t("ai.send")}
              </Button>
            </div>
            <p className="hint">{t("ai.forgetHint")}</p>
          </form>
        </section>
      </div>
    </>
  );
}

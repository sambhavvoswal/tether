import { useState, type FormEvent } from "react";
import { ApiError, get, post } from "../../api/client";
import type { SupportRequest } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { PublicLayout } from "../../components/Layout";
import { Badge, Button, Card, ErrorMessage, Input, Notice, PageHeader, Select, TextArea, useAction, useLoad } from "../../components/ui";
import { Checkbox, SafetyResources } from "../../components/widgets";
import { useI18n } from "../../i18n";

const CATEGORIES = ["account", "technical", "privacy", "verification", "billing", "other"];
const FAQ = ["q1", "q2", "q3", "q4", "q5", "q6"];

function SupportForm({ onSent }: { onSent: () => void }) {
  const { t, label } = useI18n();
  const { me } = useAuth();
  const [category, setCategory] = useState("account");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [needsAck, setNeedsAck] = useState(false);
  const [ack, setAck] = useState(false);
  const [sent, setSent] = useState(false);
  const { busy, error, run } = useAction();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      try {
        await post("/support", { category, subject, message, contact_email: me ? undefined : email, acknowledge_sensitive: ack });
      } catch (err) {
        if (err instanceof ApiError && err.code === "sensitive_content") setNeedsAck(true);
        throw err;
      }
      setSubject("");
      setMessage("");
      setAck(false);
      setNeedsAck(false);
      setSent(true);
      onSent();
    });
  };
  return (
    <Card title={t("help.contact")}>
      <form className="stack" onSubmit={submit}>
        <Notice tone="warn">{t("help.noEmergencies")}</Notice>
        {sent ? <Notice tone="success">{t("help.sent")}</Notice> : null}
        <Select label={t("help.category")} value={category} onChange={(e) => setCategory(e.target.value)}>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {label("supportCategory", c)}
            </option>
          ))}
        </Select>
        {!me ? <Input label={t("auth.email")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /> : null}
        <Input label={t("help.subject")} value={subject} onChange={(e) => setSubject(e.target.value)} required minLength={3} maxLength={200} />
        <TextArea
          label={t("help.message")}
          hint={t("help.messageHint")}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          required
          minLength={10}
          maxLength={4000}
        />
        {needsAck ? (
          <>
            <SafetyResources compact />
            <Checkbox checked={ack} onChange={setAck}>
              {t("help.ackSensitive")}
            </Checkbox>
          </>
        ) : null}
        <ErrorMessage error={error} />
        <div className="row-end">
          <Button type="submit" busy={busy}>
            {t("help.send")}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function MyRequests({ version }: { version: number }) {
  const { t, label, formatDate } = useI18n();
  const mine = useLoad(() => get<SupportRequest[]>("/support/mine"), [version]);
  if (!mine.data?.length) return null;
  return (
    <Card title={t("help.myRequests")}>
      <ul className="list">
        {mine.data.map((r) => (
          <li key={r.id}>
            <div className="row-between">
              <strong>{r.subject}</strong>
              <Badge tone={r.status === "resolved" ? "ok" : "warn"}>{label("supportStatus", r.status)}</Badge>
            </div>
            <span className="small muted">
              {label("supportCategory", r.category)} · {formatDate(r.created_at)}
            </span>
            {r.staff_response ? (
              <p className="small pre" style={{ marginTop: "0.4rem" }}>
                <strong>{t("help.response")}:</strong> {r.staff_response}
              </p>
            ) : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function HelpContent() {
  const { t } = useI18n();
  const { me } = useAuth();
  const [version, setVersion] = useState(0);
  return (
    <div className="stack">
      <SafetyResources />
      <Card title={t("help.faq")}>
        {FAQ.map((q) => (
          <details key={q} style={{ padding: "0.5rem 0", borderBottom: "1px solid var(--border)" }}>
            <summary style={{ cursor: "pointer", fontWeight: 600 }}>{t(`help.${q}` as "help.q1")}</summary>
            <p style={{ marginTop: "0.5rem" }}>{t(`help.${q}a` as "help.q1a")}</p>
          </details>
        ))}
      </Card>
      <SupportForm onSent={() => setVersion((v) => v + 1)} />
      {me ? <MyRequests version={version} /> : null}
    </div>
  );
}

export function HelpPage({ publicPage }: { publicPage?: boolean }) {
  const { t } = useI18n();
  const content = (
    <>
      <PageHeader title={t("help.title")} subtitle={t("help.subtitle")} />
      <HelpContent />
    </>
  );
  return publicPage ? <PublicLayout>{content}</PublicLayout> : content;
}

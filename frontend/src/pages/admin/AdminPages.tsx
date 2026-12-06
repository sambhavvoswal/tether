import { useState, type FormEvent } from "react";
import { get, patch, post } from "../../api/client";
import type { AuditEntry, Metrics, Role, SafetyEvent, SupportRequest, UserRow, VerificationItem } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, Empty, ErrorMessage, Input, Notice, PageHeader, Select, Spinner, Tabs, TextArea, useAction, useLoad } from "../../components/ui";
import { ConfirmButton } from "../../components/widgets";
import { useI18n } from "../../i18n";

const when = { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" } as const;

export function AdminVerifications() {
  const { t, label, formatDate } = useI18n();
  const [status, setStatus] = useState("pending");
  const items = useLoad(() => get<VerificationItem[]>("/admin/verifications", { status }), [status]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const { busy, error, run } = useAction();

  const decide = (id: string, decision: "approve" | "reject" | "suspend") =>
    run(async () => {
      await post(`/admin/verifications/${id}`, { decision, notes: notes[id]?.trim() || null });
      await items.reload();
    });

  return (
    <>
      <PageHeader title={t("admin.verifications")} subtitle={t("admin.verificationsSubtitle")} />
      <Tabs
        label={t("admin.verifications")}
        value={status}
        onChange={setStatus}
        tabs={["pending", "approved", "rejected", "suspended"].map((s) => ({ id: s, label: label("verification", s) }))}
      />
      <ErrorMessage error={error ?? items.error} />
      {items.loading ? (
        <Spinner />
      ) : !items.data?.length ? (
        <Empty title={t("admin.nothingHere")} />
      ) : (
        items.data.map((v) => (
          <Card
            key={v.user_id}
            title={v.full_name}
            actions={<Badge tone={v.email_verified ? "ok" : "warn"}>{v.email_verified ? t("settings.verified") : t("settings.unverified")}</Badge>}
          >
            <dl className="kv small">
              <dt>{t("auth.email")}</dt>
              <dd>{v.email}</dd>
              <dt>{t("profileField.professional_title")}</dt>
              <dd>{v.profile.professional_title ?? "—"}</dd>
              <dt>{t("profileField.qualifications")}</dt>
              <dd className="pre">{v.profile.qualifications ?? "—"}</dd>
              <dt>{t("profileField.registration_body")}</dt>
              <dd>{v.profile.registration_body ?? "—"}</dd>
              <dt>{t("profileField.registration_number")}</dt>
              <dd className="mono">{v.profile.registration_number ?? "—"}</dd>
              <dt>{t("therapist.years")}</dt>
              <dd>{v.profile.years_experience ?? "—"}</dd>
              <dt>{t("therapist.submittedOn", { date: "" })}</dt>
              <dd>{v.profile.submitted_at ? formatDate(v.profile.submitted_at, when) : "—"}</dd>
            </dl>
            <p className="hint" style={{ margin: "0.75rem 0" }}>
              {t("admin.verifyCheck")}
            </p>
            <TextArea
              label={t("admin.decisionNotes")}
              value={notes[v.user_id] ?? ""}
              onChange={(e) => setNotes((n) => ({ ...n, [v.user_id]: e.target.value }))}
              rows={2}
              style={{ minHeight: 70 }}
              maxLength={2000}
            />
            <div className="row-end" style={{ marginTop: "0.5rem" }}>
              {v.profile.verification_status === "approved" ? (
                <Button variant="danger" disabled={busy} onClick={() => decide(v.user_id, "suspend")}>
                  {t("admin.suspend")}
                </Button>
              ) : (
                <>
                  <Button variant="secondary" disabled={busy} onClick={() => decide(v.user_id, "reject")}>
                    {t("admin.reject")}
                  </Button>
                  <Button disabled={busy || !v.email_verified} onClick={() => decide(v.user_id, "approve")}>
                    {t("admin.approve")}
                  </Button>
                </>
              )}
            </div>
          </Card>
        ))
      )}
    </>
  );
}

export function AdminSafety() {
  const { t, label, formatDate } = useI18n();
  const [status, setStatus] = useState<"open" | "acknowledged" | "resolved">("open");
  const events = useLoad(() => get<SafetyEvent[]>("/admin/safety-events", { status }), [status]);
  const [note, setNote] = useState<Record<string, string>>({});
  const { busy, error, run } = useAction();
  const update = (e: SafetyEvent, next: "acknowledged" | "resolved") =>
    run(async () => {
      await patch(`/admin/safety-events/${e.id}`, { status: next, note: note[e.id]?.trim() || null });
      await events.reload();
    });
  return (
    <>
      <PageHeader title={t("admin.safety")} subtitle={t("admin.safetySubtitle")} />
      <Notice tone="warn">{t("admin.safetyProtocol")}</Notice>
      <Tabs
        label={t("admin.safety")}
        value={status}
        onChange={setStatus}
        tabs={(["open", "acknowledged", "resolved"] as const).map((s) => ({ id: s, label: label("safetyStatus", s) }))}
      />
      <ErrorMessage error={error ?? events.error} />
      {events.loading ? (
        <Spinner />
      ) : !events.data?.length ? (
        <Empty title={t("admin.nothingHere")} />
      ) : (
        events.data.map((e) => (
          <Card
            key={e.id}
            title={
              <span className="row">
                {e.client_name} {e.client_is_minor ? <Badge tone="warn">{t("therapist.minor")}</Badge> : null}
              </span>
            }
            actions={<Badge tone={e.status === "open" ? "warn" : "neutral"}>{label("safetyStatus", e.status)}</Badge>}
          >
            <dl className="kv small">
              <dt>{t("admin.detected")}</dt>
              <dd>{formatDate(e.created_at, when)}</dd>
              <dt>{t("admin.source")}</dt>
              <dd>{label("safetySource", e.source)}</dd>
              <dt>{t("admin.signal")}</dt>
              <dd>{label("safetySignal", e.signal)}</dd>
              <dt>{t("auth.email")}</dt>
              <dd>{e.client_email ?? "—"}</dd>
              <dt>{t("auth.phone")}</dt>
              <dd>{e.client_phone ? <a href={`tel:${e.client_phone}`}>{e.client_phone}</a> : "—"}</dd>
              <dt>{t("admin.therapistNotified")}</dt>
              <dd>{e.therapist_notified ? t("common.yes") : t("common.no")}</dd>
            </dl>
            {e.status !== "resolved" ? (
              <>
                <TextArea
                  label={t("admin.actionNote")}
                  value={note[e.id] ?? ""}
                  onChange={(ev) => setNote((n) => ({ ...n, [e.id]: ev.target.value }))}
                  rows={2}
                  style={{ minHeight: 70, marginTop: "0.75rem" }}
                />
                <div className="row-end" style={{ marginTop: "0.5rem" }}>
                  {e.status === "open" ? (
                    <Button variant="secondary" disabled={busy} onClick={() => update(e, "acknowledged")}>
                      {t("admin.acknowledge")}
                    </Button>
                  ) : null}
                  <Button disabled={busy} onClick={() => update(e, "resolved")}>
                    {t("admin.resolve")}
                  </Button>
                </div>
              </>
            ) : null}
          </Card>
        ))
      )}
    </>
  );
}

export function AdminSupport() {
  const { t, label, formatDate } = useI18n();
  const [queue, setQueue] = useState("clients");
  const [status, setStatus] = useState("open");
  const items = useLoad(() => get<SupportRequest[]>("/admin/support", { queue, status }), [queue, status]);
  const [reply, setReply] = useState<Record<string, string>>({});
  const { busy, error, run } = useAction();
  const update = (r: SupportRequest, next: string) =>
    run(async () => {
      await patch(`/admin/support/${r.id}`, { status: next, staff_response: reply[r.id]?.trim() || undefined });
      await items.reload();
    });
  return (
    <>
      <PageHeader title={t("admin.support")} />
      <div className="row">
        <div style={{ minWidth: 200 }}>
          <Select label={t("admin.queue")} value={queue} onChange={(e) => setQueue(e.target.value)}>
            {["clients", "therapists", "administrators", "public"].map((q) => (
              <option key={q} value={q}>
                {label("supportQueue", q)}
              </option>
            ))}
          </Select>
        </div>
        <div style={{ minWidth: 200 }}>
          <Select label={t("therapist.status")} value={status} onChange={(e) => setStatus(e.target.value)}>
            {["open", "in_progress", "resolved"].map((s) => (
              <option key={s} value={s}>
                {label("supportStatus", s)}
              </option>
            ))}
          </Select>
        </div>
      </div>
      <ErrorMessage error={error ?? items.error} />
      {items.loading ? (
        <Spinner />
      ) : !items.data?.length ? (
        <Empty title={t("admin.nothingHere")} />
      ) : (
        items.data.map((r) => (
          <Card key={r.id} title={r.subject} actions={<Badge>{label("supportCategory", r.category)}</Badge>}>
            <p className="small muted">
              {r.contact_email ?? "—"} · {label("role", r.requester_role ?? "public")} · {formatDate(r.created_at, when)}
            </p>
            <p className="pre">{r.message}</p>
            {r.staff_response ? (
              <p className="small pre">
                <strong>{t("help.response")}:</strong> {r.staff_response}
              </p>
            ) : null}
            {r.status !== "resolved" ? (
              <>
                <TextArea label={t("admin.reply")} value={reply[r.id] ?? ""} onChange={(e) => setReply((x) => ({ ...x, [r.id]: e.target.value }))} rows={3} style={{ minHeight: 80 }} />
                <div className="row-end" style={{ marginTop: "0.5rem" }}>
                  {r.status === "open" ? (
                    <Button variant="secondary" disabled={busy} onClick={() => update(r, "in_progress")}>
                      {t("admin.inProgress")}
                    </Button>
                  ) : null}
                  <Button disabled={busy} onClick={() => update(r, "resolved")}>
                    {t("admin.resolve")}
                  </Button>
                </div>
              </>
            ) : null}
          </Card>
        ))
      )}
    </>
  );
}

const ROLES: Role[] = ["client", "therapist", "clinic_admin", "guardian", "platform_admin"];

export function AdminUsers() {
  const { t, label, formatDate } = useI18n();
  const { me } = useAuth();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");
  const users = useLoad(() => get<UserRow[]>("/admin/users", { q: query || undefined, role: role || undefined }), [query, role]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setQuery(q.trim());
  };
  return (
    <>
      <PageHeader title={t("nav.users")} subtitle={t("admin.usersSubtitle")} />
      <Card>
        <form className="row" onSubmit={submit} style={{ alignItems: "flex-end" }}>
          <div style={{ flex: 1, minWidth: 220 }}>
            <Input label={t("therapist.search")} type="search" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div style={{ minWidth: 180 }}>
            <Select label={t("admin.role")} value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="">{t("admin.allRoles")}</option>
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {label("role", r)}
                </option>
              ))}
            </Select>
          </div>
          <Button type="submit" variant="secondary">
            {t("therapist.search")}
          </Button>
        </form>
        <ErrorMessage error={users.error} />
        {users.loading ? (
          <Spinner />
        ) : (
          <div className="table-wrap" style={{ marginTop: "1rem" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>{t("register.fullName")}</th>
                  <th>{t("admin.contact")}</th>
                  <th>{t("admin.role")}</th>
                  <th>{t("admin.lastLogin")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {users.data?.map((u) => (
                  <tr key={u.id}>
                    <td>
                      {u.full_name} {!u.is_active ? <Badge tone="warn">{t("admin.deactivated")}</Badge> : null}
                    </td>
                    <td className="small">{u.email ?? u.phone}</td>
                    <td>{label("role", u.role)}</td>
                    <td className="small">{u.last_login_at ? formatDate(u.last_login_at, when) : "—"}</td>
                    <td>
                      {u.id !== me?.id ? (
                        <ConfirmButton
                          small
                          variant="ghost"
                          danger={u.is_active}
                          label={u.is_active ? t("admin.deactivate") : t("admin.reactivate")}
                          title={u.is_active ? t("admin.deactivate") : t("admin.reactivate")}
                          body={u.is_active ? t("admin.deactivateBody", { name: u.full_name }) : t("admin.reactivateBody", { name: u.full_name })}
                          onConfirm={async () => {
                            await patch(`/admin/users/${u.id}`, { is_active: !u.is_active });
                            await users.reload();
                          }}
                        />
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

export function AdminAudit() {
  const { t, formatDate } = useI18n();
  const [action, setAction] = useState("");
  const [subject, setSubject] = useState("");
  const [filters, setFilters] = useState({ action: "", subject: "" });
  const logs = useLoad(
    () => get<AuditEntry[]>("/admin/audit-logs", { action: filters.action || undefined, subject_user_id: filters.subject || undefined, limit: 200 }),
    [filters.action, filters.subject],
  );
  return (
    <>
      <PageHeader title={t("nav.audit")} subtitle={t("admin.auditSubtitle")} />
      <Card>
        <form
          className="row"
          style={{ alignItems: "flex-end" }}
          onSubmit={(e) => {
            e.preventDefault();
            setFilters({ action: action.trim(), subject: subject.trim() });
          }}
        >
          <div style={{ minWidth: 220 }}>
            <Input label={t("admin.action")} value={action} onChange={(e) => setAction(e.target.value)} placeholder="auth.login" />
          </div>
          <div style={{ minWidth: 300 }}>
            <Input label={t("admin.subjectUser")} value={subject} onChange={(e) => setSubject(e.target.value)} className="mono" />
          </div>
          <Button type="submit" variant="secondary">
            {t("admin.filter")}
          </Button>
        </form>
        <ErrorMessage error={logs.error} />
        {logs.loading ? (
          <Spinner />
        ) : (
          <div className="table-wrap" style={{ marginTop: "1rem" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>{t("therapist.date")}</th>
                  <th>{t("admin.action")}</th>
                  <th>{t("admin.actor")}</th>
                  <th>{t("admin.resource")}</th>
                  <th>{t("admin.outcome")}</th>
                  <th>IP</th>
                </tr>
              </thead>
              <tbody>
                {logs.data?.map((l) => (
                  <tr key={l.id}>
                    <td className="small">{formatDate(l.created_at, { ...when, second: "2-digit" })}</td>
                    <td className="mono small">{l.action}</td>
                    <td className="small">
                      {l.actor_role ?? "—"}
                      <br />
                      <span className="mono muted">{l.actor_id?.slice(0, 8) ?? ""}</span>
                    </td>
                    <td className="small">
                      {l.resource_type ?? "—"}
                      <br />
                      <span className="mono muted">{l.resource_id?.slice(0, 8) ?? ""}</span>
                    </td>
                    <td>
                      <Badge tone={l.outcome === "success" ? "ok" : "warn"}>{l.outcome}</Badge>
                    </td>
                    <td className="small mono">{l.ip_address ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

export function AdminMetrics() {
  const { t, label } = useI18n();
  const [days, setDays] = useState(30);
  const m = useLoad(() => get<Metrics>("/admin/metrics", { days }), [days]);
  return (
    <>
      <PageHeader
        title={t("nav.metrics")}
        subtitle={t("admin.metricsSubtitle")}
        actions={
          <div style={{ minWidth: 160 }}>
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
      <ErrorMessage error={m.error} />
      {m.loading || !m.data ? (
        <Spinner />
      ) : (
        <div className="grid">
          {Object.entries(m.data)
            .filter(([k]) => k !== "period_days")
            .map(([k, v]) => (
              <Card key={k}>
                <div className="stat">{v}</div>
                <div className="muted small">{label("metric", k)}</div>
              </Card>
            ))}
        </div>
      )}
    </>
  );
}

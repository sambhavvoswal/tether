import { useState } from "react";
import { Link } from "react-router-dom";
import { get, patch, post, put } from "../../api/client";
import type { SharedItem, SharingCategory, SharingEvent, SharingOverview } from "../../api/types";
import { Badge, Button, Card, Empty, ErrorMessage, Modal, Notice, PageHeader, Spinner, Toggle, useAction, useLoad } from "../../components/ui";
import { Checkbox, ConfirmButton } from "../../components/widgets";
import { useI18n } from "../../i18n";

export function ClientPrivacy() {
  const { t, label, formatDate } = useI18n();
  const overview = useLoad(() => get<SharingOverview>("/sharing/overview"));
  const items = useLoad(() => get<SharedItem[]>("/sharing/shared-items"));
  const history = useLoad(() => get<SharingEvent[]>("/sharing/history", { limit: 50 }));
  const [pending, setPending] = useState<{ category: SharingCategory; share: boolean } | null>(null);
  const [applyExisting, setApplyExisting] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const { busy, error, run } = useAction();

  const reloadAll = async () => {
    await Promise.all([overview.reload(), items.reload(), history.reload()]);
  };

  const confirmDefault = () =>
    run(async () => {
      if (!pending) return;
      const res = await put<SharingOverview>(`/sharing/defaults/${pending.category}`, {
        share_by_default: pending.share,
        apply_to_existing: applyExisting,
      });
      overview.setData(res);
      setPending(null);
      await Promise.all([items.reload(), history.reload()]);
    });

  const makePrivate = (item: SharedItem) =>
    run(async () => {
      await patch(item.resource_type === "mood_checkin" ? `/moods/${item.id}` : `/journals/${item.id}`, { visibility: "private" });
      await reloadAll();
    });

  const therapist = overview.data?.therapist;
  const connected = therapist?.status === "active";

  return (
    <>
      <PageHeader title={t("privacy.title")} subtitle={t("privacy.subtitle")} />
      {done ? <Notice tone="success">{done}</Notice> : null}
      <ErrorMessage error={error} />
      {overview.loading ? (
        <Spinner />
      ) : (
        <div className="stack">
          <Card title={t("privacy.whoCanSee")}>
            {therapist ? (
              <p>
                {t(connected ? "privacy.therapistSees" : "privacy.therapistPending", { name: therapist.full_name })}{" "}
                <Badge tone={connected ? "shared" : "warn"}>{label("connStatus", therapist.status)}</Badge>
              </p>
            ) : (
              <p>
                {t("privacy.noTherapist")} <Link to="/client/connect">{t("home.connect")}</Link>
              </p>
            )}
            <p className="small muted">{t("privacy.neverShared")}</p>
            <ul className="small" style={{ margin: 0, paddingLeft: "1.2rem" }}>
              {overview.data?.never_shared.map((n) => (
                <li key={n}>{label("neverShared", n)}</li>
              ))}
            </ul>
            {overview.data?.guardians.length ? (
              <p className="small" style={{ marginTop: "0.75rem" }}>
                {t("privacy.guardiansNote")} <Link to="/client/settings/guardian">{t("nav.settings")}</Link>
              </p>
            ) : null}
          </Card>

          <Card title={t("privacy.defaults")}>
            <p className="small muted">{t("privacy.defaultsHint")}</p>
            {overview.data?.categories.map((c) => (
              <Toggle
                key={c.category}
                checked={c.share_by_default}
                label={label("category", c.category)}
                description={t("privacy.sharedCount", { n: c.shared_count })}
                onChange={(v) => {
                  setApplyExisting(false);
                  setPending({ category: c.category, share: v });
                }}
              />
            ))}
          </Card>

          <Card
            title={t("privacy.sharedNow")}
            actions={
              items.data?.length ? (
                <ConfirmButton
                  label={t("privacy.revokeAll")}
                  title={t("privacy.revokeAllTitle")}
                  body={t("privacy.revokeAllBody")}
                  confirmLabel={t("privacy.revokeAll")}
                  small
                  onConfirm={async () => {
                    await post("/sharing/revoke-all");
                    setDone(t("privacy.revokedAll"));
                    await reloadAll();
                  }}
                />
              ) : null
            }
          >
            {items.loading ? (
              <Spinner />
            ) : !items.data?.length ? (
              <Empty title={t("privacy.nothingShared")} />
            ) : (
              <ul className="list">
                {items.data.map((i) => (
                  <li key={`${i.resource_type}-${i.id}`} className="row-between">
                    <div>
                      <div className="list-title">{i.resource_type === "mood_checkin" ? label("mood", i.label) : i.label}</div>
                      <span className="small muted">
                        {label("journalKind", i.kind)} · {t("privacy.sharedOn", { date: formatDate(i.shared_at ?? i.created_at) })}
                      </span>
                    </div>
                    <Button variant="secondary" className="small" onClick={() => makePrivate(i)} disabled={busy}>
                      🔒 {t("privacy.makePrivate")}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card title={t("privacy.history")}>
            {history.loading ? (
              <Spinner />
            ) : !history.data?.length ? (
              <p className="muted">{t("privacy.noHistory")}</p>
            ) : (
              <ul className="list">
                {history.data.map((h) => (
                  <li key={h.id}>
                    <span>{label("sharingAction", h.action)}</span>
                    {h.category ? <span className="muted"> · {label("category", h.category)}</span> : null}
                    {h.resource_type && !h.category ? <span className="muted"> · {label("resource", h.resource_type)}</span> : null}
                    <br />
                    <span className="small muted">
                      {formatDate(h.created_at, { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}

      <Modal open={!!pending} title={t("privacy.changeDefault")} onClose={() => setPending(null)}>
        {pending ? (
          <div className="stack">
            <p>
              {t(pending.share ? "privacy.defaultOn" : "privacy.defaultOff", { category: label("category", pending.category).toLowerCase() })}
            </p>
            <Checkbox checked={applyExisting} onChange={setApplyExisting}>
              {t(pending.share ? "privacy.applyExistingShare" : "privacy.applyExistingPrivate")}
            </Checkbox>
            <p className="hint">{t("privacy.overridesKept")}</p>
            <ErrorMessage error={error} />
            <div className="row-end">
              <Button variant="ghost" onClick={() => setPending(null)}>
                {t("common.cancel")}
              </Button>
              <Button busy={busy} onClick={confirmDefault}>
                {t("common.confirm")}
              </Button>
            </div>
          </div>
        ) : null}
      </Modal>
    </>
  );
}

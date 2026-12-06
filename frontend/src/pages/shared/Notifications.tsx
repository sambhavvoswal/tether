import { useNavigate } from "react-router-dom";
import { get, post } from "../../api/client";
import type { NotificationItem } from "../../api/types";
import { Button, Card, Empty, ErrorMessage, PageHeader, Spinner, useLoad } from "../../components/ui";
import { useI18n } from "../../i18n";

export function NotificationsPage() {
  const { t, formatDate } = useI18n();
  const navigate = useNavigate();
  const { data, loading, error, reload } = useLoad(() => get<{ unread: number; items: NotificationItem[] }>("/notifications", { limit: 100 }));

  const open = async (n: NotificationItem) => {
    if (!n.read_at) await post(`/notifications/${n.id}/read`).catch(() => undefined);
    if (n.link) navigate(n.link);
    else await reload();
  };

  return (
    <>
      <PageHeader
        title={t("notifications.title")}
        actions={
          data?.unread ? (
            <Button
              variant="secondary"
              onClick={async () => {
                await post("/notifications/read-all");
                await reload();
              }}
            >
              {t("notifications.markAll")}
            </Button>
          ) : null
        }
      />
      <ErrorMessage error={error} />
      {loading ? (
        <Spinner />
      ) : !data?.items.length ? (
        <Empty title={t("notifications.empty")} />
      ) : (
        <Card>
          <ul className="list">
            {data.items.map((n) => (
              <li key={n.id} className={n.read_at ? "" : "unread"}>
                <button
                  type="button"
                  onClick={() => open(n)}
                  className="plain-btn"
                  aria-label={`${n.read_at ? "" : t("notifications.unread") + ": "}${n.title}`}
                >
                  <div className="list-title">{n.title}</div>
                  <div className="small">{n.body}</div>
                  <div className="small muted">{formatDate(n.created_at, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}</div>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

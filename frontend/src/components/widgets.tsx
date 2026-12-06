import { useId, useState, type ReactNode } from "react";
import type { Visibility } from "../api/types";
import { useI18n } from "../i18n";
import { Badge, Button, ErrorMessage, Modal, useAction } from "./ui";

/** Per-entry sharing choice. "inherit" follows the category default from the privacy centre. */
export function VisibilityPicker({
  value,
  onChange,
  defaultShared,
  connected,
}: {
  value: Visibility;
  onChange: (v: Visibility) => void;
  defaultShared: boolean;
  connected: boolean;
}) {
  const { t } = useI18n();
  const name = useId();
  const options: { v: Visibility; label: string }[] = [
    { v: "inherit", label: t("visibility.inheritWith", { d: defaultShared ? t("visibility.shared") : t("visibility.private") }) },
    { v: "private", label: t("visibility.private") },
    { v: "shared", label: t("visibility.shared") },
  ];
  return (
    <fieldset className="stack-sm" style={{ border: 0, padding: 0, margin: 0 }}>
      <legend className="toggle-label" style={{ marginBottom: "0.35rem" }}>
        {t("visibility.legend")}
      </legend>
      <div className="segmented">
        {options.map((o) => (
          <label key={o.v} className={value === o.v ? "checked" : ""}>
            <input type="radio" name={name} value={o.v} checked={value === o.v} onChange={() => onChange(o.v)} />
            {o.v === "shared" ? "👁 " : o.v === "private" ? "🔒 " : ""}
            {o.label}
          </label>
        ))}
      </div>
      <p className="hint">{connected ? t("visibility.hintConnected") : t("visibility.hintNoTherapist")}</p>
    </fieldset>
  );
}

export function SharedBadge({ shared }: { shared: boolean }) {
  const { t } = useI18n();
  return shared ? <Badge tone="shared">👁 {t("visibility.sharedBadge")}</Badge> : <Badge tone="private">🔒 {t("visibility.privateBadge")}</Badge>;
}

/** Crisis resources for India, shown wherever distress may surface. */
export function SafetyResources({ compact }: { compact?: boolean }) {
  const { t } = useI18n();
  return (
    <div className="safety-box" role="note" aria-label={t("safety.title")}>
      <strong>{t("safety.title")}</strong>
      {!compact ? <p style={{ marginTop: "0.4rem" }}>{t("safety.body")}</p> : null}
      <ul style={{ margin: "0.4rem 0 0", paddingLeft: "1.2rem" }}>
        <li>
          {t("safety.teleManas")}: <a href="tel:14416">14416</a> / <a href="tel:18008914416">1-800-891-4416</a>
        </li>
        <li>
          {t("safety.emergency")}: <a href="tel:112">112</a>
        </li>
      </ul>
      {!compact ? <p className="small" style={{ marginTop: "0.5rem", marginBottom: 0 }}>{t("safety.notMonitored")}</p> : null}
    </div>
  );
}

/** A button that asks for confirmation in a dialog before running a destructive action. */
export function ConfirmButton({
  label,
  title,
  body,
  confirmLabel,
  onConfirm,
  variant = "secondary",
  danger = true,
  small,
  children,
}: {
  label: ReactNode;
  title: ReactNode;
  body: ReactNode;
  confirmLabel?: ReactNode;
  onConfirm: () => Promise<unknown>;
  variant?: "primary" | "secondary" | "ghost" | "danger";
  danger?: boolean;
  small?: boolean;
  children?: ReactNode;
}) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const { busy, error, run, setError } = useAction();
  return (
    <>
      <Button
        type="button"
        variant={variant}
        className={small ? "small" : ""}
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        {label}
      </Button>
      <Modal open={open} title={title} onClose={() => setOpen(false)}>
        <div className="stack">
          <div>{body}</div>
          {children}
          <ErrorMessage error={error} />
          <div className="row-end">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              {t("common.cancel")}
            </Button>
            <Button
              type="button"
              variant={danger ? "danger" : "primary"}
              busy={busy}
              onClick={() =>
                run(async () => {
                  await onConfirm();
                  setOpen(false);
                })
              }
            >
              {confirmLabel ?? t("common.confirm")}
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}

export const MOOD_EMOJI: Record<string, string> = {
  great: "😄",
  good: "🙂",
  okay: "😐",
  low: "😔",
  struggling: "😣",
  anxious: "😟",
  angry: "😠",
  numb: "😶",
};

/** Simple accessible vertical bar chart; the data is also exposed as a table for screen readers. */
export function BarChart({ data, caption }: { data: { label: string; value: number }[]; caption: string }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <figure style={{ margin: 0 }}>
      <div className="bars" aria-hidden>
        {data.map((d, i) => (
          <div className="bar-col" key={`${d.label}-${i}`} title={`${d.label}: ${d.value}`}>
            <span className="small muted">{d.value || ""}</span>
            <div className="bar" style={{ height: `${(d.value / max) * 100}%` }} />
            <span className="bar-label">{d.label}</span>
          </div>
        ))}
      </div>
      <table className="sr-only">
        <caption>{caption}</caption>
        <tbody>
          {data.map((d, i) => (
            <tr key={i}>
              <th scope="row">{d.label}</th>
              <td>{d.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

export function HBars({ data }: { data: { label: string; value: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <div>
      {data.map((d) => (
        <div className="hbar" key={d.label}>
          <span>{d.label}</span>
          <div className="hbar-track" aria-hidden>
            <div className="hbar-fill" style={{ width: `${(d.value / max) * 100}%` }} />
          </div>
          <span className="small muted">{d.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Checkbox({ checked, onChange, children }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode }) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{children}</span>
    </label>
  );
}

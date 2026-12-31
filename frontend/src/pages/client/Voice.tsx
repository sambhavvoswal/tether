import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, del, get, post } from "../../api/client";
import type { Lang, Visibility, VoiceRecording } from "../../api/types";
import { Button, Card, ErrorMessage, Input, Notice, PageHeader, Select, Spinner, TextArea, useAction, useLoad } from "../../components/ui";
import { ConfirmButton, VisibilityPicker } from "../../components/widgets";
import { useI18n } from "../../i18n";
import { categoryDefault, isConnected, useSharingOverview } from "./Journal";

const MAX_SECONDS = 10 * 60;
// Plenty for speech, and keeps a 10-minute note around 2.5 MB: AWS Lambda accepts about 4 MB.
const AUDIO_BITS_PER_SECOND = 32_000;

function pickMime(): string {
  const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  if (typeof MediaRecorder === "undefined") return "";
  return candidates.find((c) => MediaRecorder.isTypeSupported?.(c)) ?? "";
}

export function VoiceJournal() {
  const { t, lang, formatDate } = useI18n();
  const [language, setLanguage] = useState<Lang>(lang);
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const timer = useRef<number | null>(null);
  const list = useLoad(() => get<VoiceRecording[]>("/voice"));
  const { busy, error, run, setError } = useAction();
  const supported = typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";

  useEffect(
    () => () => {
      if (timer.current) window.clearInterval(timer.current);
      recorder.current?.stream.getTracks().forEach((tr) => tr.stop());
    },
    [],
  );

  const upload = (blob: Blob, filename: string) =>
    run(async () => {
      const form = new FormData();
      form.append("file", blob, filename);
      form.append("language", language);
      await api<VoiceRecording>("/voice", { method: "POST", form });
      await list.reload();
    });

  const start = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = pickMime();
      const rec = new MediaRecorder(stream, { audioBitsPerSecond: AUDIO_BITS_PER_SECOND, ...(mime ? { mimeType: mime } : {}) });
      chunks.current = [];
      rec.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const type = (rec.mimeType || "audio/webm").split(";")[0];
        const blob = new Blob(chunks.current, { type });
        const ext = type.includes("ogg") ? "ogg" : type.includes("mp4") ? "m4a" : "webm";
        upload(blob, `voice-note.${ext}`);
      };
      rec.start();
      recorder.current = rec;
      setRecording(true);
      setSeconds(0);
      timer.current = window.setInterval(() => {
        setSeconds((s) => {
          if (s + 1 >= MAX_SECONDS) stop();
          return s + 1;
        });
      }, 1000);
    } catch {
      setError(new Error(t("voice.micDenied")));
    }
  };

  const stop = () => {
    if (timer.current) window.clearInterval(timer.current);
    timer.current = null;
    if (recorder.current?.state === "recording") recorder.current.stop();
    setRecording(false);
  };

  const pending = (list.data ?? []).filter((r) => ["uploaded", "transcribed", "failed"].includes(r.status));
  const mmss = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

  return (
    <>
      <PageHeader title={t("voice.title")} subtitle={t("voice.subtitle")} />
      <Card>
        <div className="stack">
          <div style={{ maxWidth: 260 }}>
            <Select label={t("voice.language")} value={language} onChange={(e) => setLanguage(e.target.value as Lang)} disabled={recording}>
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
            </Select>
          </div>
          {supported ? (
            <div className="row">
              {recording ? (
                <>
                  <span className="recorder-dot" aria-hidden />
                  <span role="timer" aria-live="off">
                    {mmss}
                  </span>
                  <Button onClick={stop}>■ {t("voice.stop")}</Button>
                </>
              ) : (
                <Button onClick={start} busy={busy}>
                  🎙 {t("voice.record")}
                </Button>
              )}
            </div>
          ) : (
            <Notice tone="warn">{t("voice.unsupported")}</Notice>
          )}
          <label className="small">
            {t("voice.orUpload")}{" "}
            <input
              type="file"
              accept="audio/*"
              disabled={busy || recording}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) upload(f, f.name);
                e.target.value = "";
              }}
              style={{ width: "auto", minHeight: 0, border: 0, padding: 0 }}
            />
          </label>
          {busy ? <Spinner label={t("voice.transcribing")} /> : null}
          <ErrorMessage error={error} />
          <p className="hint">{t("voice.privacy")}</p>
        </div>
      </Card>
      {list.loading ? <Spinner /> : null}
      {pending.map((r) => (
        <PendingRecording key={r.id} rec={r} onChange={list.reload} formatDate={formatDate} />
      ))}
    </>
  );
}

function PendingRecording({ rec, onChange, formatDate }: { rec: VoiceRecording; onChange: () => Promise<void>; formatDate: (d: string) => string }) {
  const { t } = useI18n();
  const overview = useSharingOverview();
  const [transcript, setTranscript] = useState(rec.transcript ?? "");
  const [title, setTitle] = useState("");
  const [visibility, setVisibility] = useState<Visibility>("inherit");
  const [savedId, setSavedId] = useState<string | null>(null);
  const { busy, error, run } = useAction();

  useEffect(() => setTranscript(rec.transcript ?? ""), [rec.transcript]);

  if (savedId)
    return (
      <Notice tone="success">
        {t("voice.saved")} <Link to={`/client/journal/${savedId}`}>{t("voice.openEntry")}</Link>
      </Notice>
    );

  return (
    <Card title={t("voice.recordingFrom", { date: formatDate(rec.created_at) })}>
      {rec.status === "failed" || rec.status === "uploaded" ? (
        <div className="stack">
          <Notice tone="warn">
            {rec.status === "failed" ? t("voice.failed") : t("voice.notTranscribed")}
            {rec.error ? <span className="small"> ({rec.error})</span> : null}
          </Notice>
          <p className="small muted">{t("voice.audioKept")}</p>
          <ErrorMessage error={error} />
          <div className="row">
            <Button
              busy={busy}
              disabled={!rec.audio_available}
              onClick={() =>
                run(async () => {
                  await post(`/voice/${rec.id}/retry`);
                  await onChange();
                })
              }
            >
              {t("voice.retry")}
            </Button>
            <Link to="/client/journal/new" className="btn btn-secondary">
              {t("voice.writeInstead")}
            </Link>
            <ConfirmButton
              variant="ghost"
              label={t("voice.discard")}
              title={t("voice.discardTitle")}
              body={t("voice.discardBody")}
              onConfirm={async () => {
                await del(`/voice/${rec.id}`);
                await onChange();
              }}
            />
          </div>
        </div>
      ) : (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const res = await post<VoiceRecording>(`/voice/${rec.id}/save`, { transcript, title: title || null, visibility });
              // Keep this card mounted to show the confirmation; the list refreshes on the next visit.
              setSavedId(res.journal_entry_id);
            });
          }}
        >
          <p className="hint">{t("voice.reviewHint")}</p>
          <Input label={t("journal.title")} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
          <TextArea label={t("voice.transcript")} value={transcript} onChange={(e) => setTranscript(e.target.value)} rows={8} required maxLength={50000} />
          <VisibilityPicker
            value={visibility}
            onChange={setVisibility}
            defaultShared={categoryDefault(overview.data, "voice_transcript")}
            connected={isConnected(overview.data)}
          />
          <ErrorMessage error={error} />
          <div className="row-between">
            <ConfirmButton
              variant="ghost"
              label={t("voice.discard")}
              title={t("voice.discardTitle")}
              body={t("voice.discardBody")}
              onConfirm={async () => {
                await del(`/voice/${rec.id}`);
                await onChange();
              }}
            />
            <Button type="submit" busy={busy} disabled={!transcript.trim()}>
              {t("voice.save")}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}

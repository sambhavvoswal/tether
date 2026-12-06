import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { en } from "./en";
import { hi } from "./hi";
import { labelFor, translate } from "./index";

const SRC = join(__dirname, "..");

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) return sourceFiles(p);
    return /\.tsx?$/.test(name) && !name.includes(".test.") ? [p] : [];
  });
}

describe("dictionaries", () => {
  it("Hindi has exactly the same keys as English", () => {
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
  });

  it("has no empty strings", () => {
    for (const [k, v] of [...Object.entries(en), ...Object.entries(hi)]) expect(v.trim(), k).not.toBe("");
  });

  it("keeps the same {placeholders} in every language", () => {
    const ph = (s: string) => (s.match(/\{[a-z]+\}/gi) ?? []).sort().join(",");
    for (const key of Object.keys(en) as (keyof typeof en)[]) expect(ph(hi[key]), key).toBe(ph(en[key]));
  });

  it("defines every literal key used with t()", () => {
    const missing: string[] = [];
    for (const file of sourceFiles(SRC)) {
      const text = readFileSync(file, "utf8");
      for (const m of text.matchAll(/\bt\(\s*"([a-zA-Z0-9_.]+)"/g)) {
        if (!(m[1] in en)) missing.push(`${file}: ${m[1]}`);
      }
    }
    expect(missing).toEqual([]);
  });

  it("covers every value passed to dynamic keys and label groups", () => {
    const groups: Record<string, string[]> = {
      mood: ["great", "good", "okay", "low", "struggling", "anxious", "angry", "numb"],
      emotion: ["calm", "hopeful", "grateful", "content", "proud", "relieved", "tired", "lonely", "overwhelmed", "worried", "restless", "irritated", "sad", "frustrated", "confused", "disconnected", "hurt", "ashamed", "guilty", "scared", "excited", "loved"],
      journalKind: ["journal", "session_reflection", "voice_transcript", "milestone", "mood_checkin"],
      journalFilter: ["all", "journal", "session_reflection", "milestone", "voice_transcript", "drafts", "shared"],
      category: ["journal", "session_reflection", "voice_transcript", "mood_checkin"],
      timelineType: ["journal", "session_reflection", "voice_transcript", "milestone", "mood_checkin", "session"],
      period: ["7", "30", "90", "365", "3650"],
      aiMode: ["listen", "ask", "reflect", "guide"],
      aiModeHint: ["listen", "ask", "reflect", "guide"],
      connStatus: ["pending", "active", "disconnect_requested", "ended", "declined", "cancelled"],
      verification: ["draft", "pending", "approved", "rejected", "suspended"],
      "verification.banner": ["draft", "pending", "approved", "rejected", "suspended"],
      sessionStatus: ["upcoming", "completed", "cancelled"],
      noteStatus: ["draft", "approved"],
      insightStatus: ["new", "reviewed", "accepted", "dismissed"],
      supportCategory: ["account", "technical", "privacy", "verification", "billing", "other"],
      supportStatus: ["open", "in_progress", "resolved"],
      supportQueue: ["clients", "therapists", "administrators", "public"],
      role: ["client", "therapist", "clinic_admin", "guardian", "platform_admin", "public"],
      safetyStatus: ["open", "acknowledged", "resolved"],
      safetySignal: ["self_harm", "harm_to_others", "immediate_danger"],
      safetySource: ["ai_companion"],
      resource: ["journal_entry", "mood_checkin"],
      sharingAction: ["shared", "unshared", "default_shared", "default_private", "deleted"],
      neverShared: ["ai_conversations", "ai_memory", "drafts"],
      guardianStatus: ["pending", "active", "revoked"],
      guardianScope: ["connection_status", "therapist_name", "upcoming_appointment_dates", "journals", "voice_notes", "mood_check_ins", "ai_conversations", "therapist_notes", "insights"],
      memberStatus: ["invited", "active", "removed"],
      clinicRole: ["admin", "therapist"],
      profileField: ["professional_title", "qualifications", "registration_body", "registration_number"],
      language: ["en", "hi"],
      notifKind: ["therapist_invitation", "connection_request", "connection_update", "new_shared_entry", "session_reminder", "journal_reminder", "checkin_reminder", "unfinished_reflection", "disconnection", "verification", "clinic_invitation", "guardian", "safety", "support"],
      metric: ["clients_total", "clients_active_in_period", "therapists_verified", "therapists_pending", "active_connections", "journal_entries_in_period", "checkins_in_period", "shared_items_in_period", "shared_items_reviewed", "ai_ratings_helpful", "ai_ratings_not_helpful", "transcriptions_succeeded", "transcriptions_failed", "safety_events_open"],
      "register.role": ["client", "therapist", "clinic_admin"],
      "register.roleHint": ["client", "therapist", "clinic_admin"],
      "therapist.scope": ["current", "past", "all"],
      settings: ["profile", "ai", "notifications", "guardian", "data", "security"],
      "settings.inc": ["journals", "reflections", "transcripts", "moods"],
      help: ["q1", "q1a", "q2", "q2a", "q3", "q3a", "q4", "q4a", "q5", "q5a", "q6", "q6a"],
      "landing.f1": ["title", "body"],
      "landing.f2": ["title", "body"],
      "landing.f3": ["title", "body"],
      "landing.f4": ["title", "body"],
    };
    const missing = Object.entries(groups).flatMap(([g, values]) => values.map((v) => `${g}.${v}`).filter((k) => !(k in en)));
    expect(missing).toEqual([]);
  });
});

describe("translate", () => {
  it("fills placeholders", () => {
    expect(translate("en", "home.morning", { name: "Asha" })).toBe("Good morning, Asha");
    expect(translate("hi", "home.morning", { name: "Asha" })).toBe("सुप्रभात, Asha");
  });

  it("labels known values and falls back to readable text for unknown ones", () => {
    expect(labelFor("hi", "mood", "low")).toBe("उदास");
    expect(labelFor("en", "mood", "something_new")).toBe("something new");
  });
});

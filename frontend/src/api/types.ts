export type Role = "client" | "therapist" | "clinic_admin" | "guardian" | "platform_admin";
export type Visibility = "inherit" | "private" | "shared";
export type AIMode = "listen" | "ask" | "reflect" | "guide";
export type Lang = "en" | "hi";

export interface User {
  id: string;
  email: string | null;
  phone: string | null;
  role: Role;
  full_name: string;
  language: Lang;
  email_verified: boolean;
  phone_verified: boolean;
  totp_enabled: boolean;
  created_at: string;
}

export interface AIPreferences {
  default_mode: AIMode;
  allowed_modes: AIMode[];
  adaptive: boolean;
  response_length: "short" | "medium";
  tone: "gentle" | "direct";
}

export interface ClientProfile {
  preferred_name: string | null;
  date_of_birth: string | null;
  is_minor: boolean;
  privacy_reviewed_at: string | null;
  safety_info_acknowledged_at: string | null;
  onboarding_completed_at: string | null;
  ai_enabled: boolean;
  ai_paused_until: string | null;
  ai_preferences: AIPreferences;
  insights_use_journals: boolean;
}

export interface TherapistProfile {
  professional_title: string | null;
  qualifications: string | null;
  registration_body: string | null;
  registration_number: string | null;
  years_experience: number | null;
  specialisations: string[];
  languages: string[];
  bio: string | null;
  verification_status: "draft" | "pending" | "approved" | "rejected" | "suspended";
  submitted_at: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  connect_code: string;
}

export interface Me extends User {
  client_profile: ClientProfile | null;
  therapist_profile: TherapistProfile | null;
  mfa_required: boolean;
}

export interface TokenResponse {
  access_token: string;
  user: User;
}

export interface JournalEntry {
  id: string;
  kind: "journal" | "session_reflection" | "voice_transcript" | "milestone";
  title: string | null;
  body: string;
  is_draft: boolean;
  visibility: Visibility;
  is_shared: boolean;
  shared_at: string | null;
  created_at: string;
  updated_at: string;
  from_voice: boolean;
}

export interface MoodCheckIn {
  id: string;
  mood: string;
  emotions: string[];
  intensity: number | null;
  context: string | null;
  visibility: Visibility;
  is_shared: boolean;
  shared_at: string | null;
  created_at: string;
}

export interface TherapistPublic {
  id: string;
  full_name: string;
  professional_title: string | null;
  languages: string[];
  specialisations: string[];
  verified: boolean;
}

export interface Connection {
  id: string;
  status: "pending" | "active" | "disconnect_requested" | "ended" | "declined" | "cancelled";
  initiated_by: "client" | "therapist";
  created_at: string;
  activated_at: string | null;
  disconnect_requested_at: string | null;
  ended_at: string | null;
  therapist: TherapistPublic | null;
  client_name: string | null;
  client_id: string | null;
  client_is_minor: boolean | null;
  invited_email: string | null;
  awaiting: "client" | "therapist" | null;
}

export interface Conversation {
  id: string;
  title: string | null;
  mode: AIMode;
  language: Lang;
  do_not_remember: boolean;
  created_at: string;
  updated_at: string;
}

export interface AIMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  mode: AIMode | null;
  attached_resource_type: string | null;
  safety_flag: boolean;
  helpful: boolean | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  kind: string;
  title: string;
  body: string;
  link: string | null;
  read_at: string | null;
  created_at: string;
}

export interface Insight {
  id: string;
  kind: string;
  status: string;
  content: Record<string, string | string[]>;
  model: string;
  session_id: string | null;
  period_start: string | null;
  period_end: string | null;
  created_at: string;
  label: string;
  source_count: number;
}

export interface SessionNote {
  notes: string | null;
  key_points: string | null;
  follow_ups: string | null;
  goals: string | null;
  status: "draft" | "approved";
  ai_assisted: boolean;
  approved_at: string | null;
  updated_at: string;
}

export interface TherapySession {
  id: string;
  client_id: string | null;
  session_at: string;
  duration_minutes: number | null;
  status: "upcoming" | "completed" | "cancelled";
  note: SessionNote | null;
}

export type SharingCategory = "journal" | "session_reflection" | "voice_transcript" | "mood_checkin";

export interface MFASetup {
  secret: string;
  provisioning_uri: string;
}

export interface AuthSessionInfo {
  id: string;
  created_at: string;
  last_used_at: string;
  user_agent: string | null;
  current: boolean;
}

export interface NotificationPref {
  kind: string;
  enabled: boolean;
  email_enabled: boolean;
  mandatory: boolean;
  opt_in: boolean;
}

export interface SharingOverview {
  therapist: { id: string; full_name: string; status: string } | null;
  categories: { category: SharingCategory; share_by_default: boolean; shared_count: number }[];
  guardians: { id: string; email: string; relationship_label: string; status: string }[];
  never_shared: string[];
}

export interface SharedItem {
  resource_type: string;
  id: string;
  label: string;
  kind: string;
  shared_at: string | null;
  created_at: string;
}

export interface SharingEvent {
  id: string;
  action: string;
  category: string | null;
  resource_type: string | null;
  resource_id: string | null;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface VoiceRecording {
  id: string;
  status: "uploaded" | "transcribed" | "failed" | "saved" | "discarded";
  language: Lang;
  transcript: string | null;
  error: string | null;
  attempts: number;
  audio_available: boolean;
  journal_entry_id: string | null;
  created_at: string;
}

export interface TimelineItem {
  type: "journal" | "session_reflection" | "voice_transcript" | "milestone" | "mood_checkin" | "session";
  id: string;
  at: string;
  title: string;
  preview: string | null;
  shared: boolean;
  is_draft: boolean;
}

export interface Theme {
  word: string;
  entries: number;
}

export interface InsightsSummary {
  period_days: number;
  checkins: number;
  mood_distribution: Record<string, number>;
  mood_by_week: { week_start: string; counts: Record<string, number> }[];
  common_emotions: Theme[];
  journals_written: number;
  themes_enabled: boolean;
  themes: Theme[];
  connections: { theme: string; recent_entries: number; earlier_dates: string[] }[];
}

export interface ConversationDetail extends Conversation {
  messages: AIMessage[];
}

export interface ReplyOut {
  user_message: AIMessage;
  reply: AIMessage;
  mode_used: AIMode;
  mode_adapted: boolean;
  remembered: string[];
  safety_support_shown: boolean;
}

export interface MemoryItem {
  id: string;
  kind: string;
  value: string;
  created_at: string;
}

export interface GuardianLink {
  id: string;
  email: string;
  relationship_label: string;
  status: string;
  guardian_name: string | null;
  created_at: string;
  accepted_at: string | null;
}

export interface GuardianView {
  client_id: string;
  client_name: string;
  therapist_name: string | null;
  connection_status: string | null;
  upcoming_sessions: string[];
  can_see: string[];
  cannot_see: string[];
}

export interface Dashboard {
  active_clients: number;
  pending_requests: number;
  disconnect_requests: number;
  unreviewed_shared_items: number;
  new_insights: number;
  draft_notes: number;
  recent_shared: {
    client_id: string;
    client_name: string;
    resource_type: string;
    resource_id: string;
    label: string;
    shared_at: string | null;
    reviewed: boolean;
  }[];
  upcoming_sessions: { id: string; client_id: string | null; client_name: string; session_at: string }[];
}

export interface ClientListItem {
  client_id: string;
  full_name: string;
  preferred_name: string | null;
  is_minor: boolean;
  status: string;
  connected_since: string | null;
  last_shared_at: string | null;
  next_session_at: string | null;
}

export interface ClientDetail {
  client_id: string;
  full_name: string;
  preferred_name: string | null;
  is_minor: boolean;
  language: string;
  connection_id: string;
  status: string;
  connected_since: string | null;
  disconnect_requested_at: string | null;
  shared_journal_count: number;
  shared_mood_count: number;
  can_view_shared: boolean;
}

export interface SharedJournal {
  id: string;
  kind: string;
  title: string | null;
  body: string;
  created_at: string;
  shared_at: string | null;
  reviewed: boolean;
}

export interface SharedMood {
  id: string;
  mood: string;
  emotions: string[];
  intensity: number | null;
  context: string | null;
  created_at: string;
  shared_at: string | null;
  reviewed: boolean;
}

export interface ClinicSummary {
  id: string;
  name: string;
  city: string | null;
  contact_email: string | null;
  created_at: string;
  therapist_count: number;
  active_client_count: number;
}

export interface ClinicMember {
  id: string;
  user_id: string | null;
  name: string | null;
  email: string | null;
  role: string;
  status: string;
  verification_status: string | null;
  active_clients: number;
}

export interface ClinicDetail extends ClinicSummary {
  members: ClinicMember[];
}

export interface TherapistClinic {
  membership_id: string;
  clinic_id: string;
  clinic_name: string;
  city: string | null;
  status: string;
}

export interface VerificationItem {
  user_id: string;
  full_name: string;
  email: string | null;
  email_verified: boolean;
  profile: TherapistProfile;
}

export interface SafetyEvent {
  id: string;
  client_id: string;
  client_name: string;
  client_email: string | null;
  client_phone: string | null;
  client_is_minor: boolean;
  signal: string;
  source: string;
  status: "open" | "acknowledged" | "resolved";
  therapist_notified: boolean;
  created_at: string;
  handled_at: string | null;
}

export interface SupportRequest {
  id: string;
  requester_role?: string;
  contact_email?: string | null;
  category: string;
  subject: string;
  message: string;
  status: "open" | "in_progress" | "resolved";
  queue?: string;
  staff_response: string | null;
  created_at: string;
}

export interface UserRow {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface AuditEntry {
  id: string;
  actor_id: string | null;
  actor_role: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  subject_user_id: string | null;
  outcome: string;
  ip_address: string | null;
  detail: Record<string, unknown>;
  created_at: string;
}

export type Metrics = Record<string, number>;

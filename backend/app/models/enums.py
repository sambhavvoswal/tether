from enum import StrEnum


class Role(StrEnum):
    CLIENT = "client"
    THERAPIST = "therapist"
    CLINIC_ADMIN = "clinic_admin"
    GUARDIAN = "guardian"
    PLATFORM_ADMIN = "platform_admin"


STAFF_ROLES = {Role.THERAPIST, Role.CLINIC_ADMIN, Role.PLATFORM_ADMIN}


class Language(StrEnum):
    EN = "en"
    HI = "hi"


class VerificationStatus(StrEnum):
    DRAFT = "draft"  # profile incomplete, not submitted
    PENDING = "pending"  # submitted, awaiting platform review
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class AssignmentStatus(StrEnum):
    PENDING = "pending"  # one side has confirmed, waiting for the other
    ACTIVE = "active"
    DISCONNECT_REQUESTED = "disconnect_requested"
    ENDED = "ended"
    DECLINED = "declined"
    CANCELLED = "cancelled"


# Statuses that occupy the client's single primary-therapist slot.
OPEN_ASSIGNMENT_STATUSES = (
    AssignmentStatus.PENDING,
    AssignmentStatus.ACTIVE,
    AssignmentStatus.DISCONNECT_REQUESTED,
)


class Initiator(StrEnum):
    CLIENT = "client"
    THERAPIST = "therapist"


class SharingCategory(StrEnum):
    JOURNAL = "journal"
    SESSION_REFLECTION = "session_reflection"
    VOICE_TRANSCRIPT = "voice_transcript"
    MOOD_CHECKIN = "mood_checkin"


class Visibility(StrEnum):
    INHERIT = "inherit"  # follow the category default
    PRIVATE = "private"
    SHARED = "shared"


class JournalKind(StrEnum):
    JOURNAL = "journal"
    SESSION_REFLECTION = "session_reflection"
    VOICE_TRANSCRIPT = "voice_transcript"
    MILESTONE = "milestone"


JOURNAL_KIND_CATEGORY = {
    JournalKind.JOURNAL: SharingCategory.JOURNAL,
    JournalKind.SESSION_REFLECTION: SharingCategory.SESSION_REFLECTION,
    JournalKind.VOICE_TRANSCRIPT: SharingCategory.VOICE_TRANSCRIPT,
    # Milestones are personal reflections and follow the journal default.
    JournalKind.MILESTONE: SharingCategory.JOURNAL,
}


class Mood(StrEnum):
    GREAT = "great"
    GOOD = "good"
    OKAY = "okay"
    LOW = "low"
    STRUGGLING = "struggling"
    ANXIOUS = "anxious"
    ANGRY = "angry"
    NUMB = "numb"


class AIMode(StrEnum):
    LISTEN = "listen"
    ASK = "ask"
    REFLECT = "reflect"
    GUIDE = "guide"


class InsightKind(StrEnum):
    PRE_SESSION_SUMMARY = "pre_session_summary"
    NOTE_ORGANISATION = "note_organisation"


class InsightStatus(StrEnum):
    NEW = "new"
    REVIEWED = "reviewed"
    ACCEPTED = "accepted"
    DISMISSED = "dismissed"


class SessionStatus(StrEnum):
    UPCOMING = "upcoming"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class NoteStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class VoiceStatus(StrEnum):
    UPLOADED = "uploaded"
    TRANSCRIBED = "transcribed"
    FAILED = "failed"
    SAVED = "saved"
    DISCARDED = "discarded"


class GuardianStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    REVOKED = "revoked"


class ClinicRole(StrEnum):
    ADMIN = "admin"
    THERAPIST = "therapist"


class MembershipStatus(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    REMOVED = "removed"


class SupportCategory(StrEnum):
    ACCOUNT = "account"
    TECHNICAL = "technical"
    PRIVACY = "privacy"
    VERIFICATION = "verification"
    BILLING = "billing"
    OTHER = "other"


class SupportStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


class SafetyStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class NotificationKind(StrEnum):
    THERAPIST_INVITATION = "therapist_invitation"
    CONNECTION_REQUEST = "connection_request"
    CONNECTION_UPDATE = "connection_update"
    NEW_SHARED_ENTRY = "new_shared_entry"
    SESSION_REMINDER = "session_reminder"
    JOURNAL_REMINDER = "journal_reminder"
    CHECKIN_REMINDER = "checkin_reminder"
    UNFINISHED_REFLECTION = "unfinished_reflection"
    DISCONNECTION = "disconnection"
    VERIFICATION = "verification"
    CLINIC_INVITATION = "clinic_invitation"
    GUARDIAN = "guardian"
    SAFETY = "safety"
    SUPPORT = "support"


# Reminder kinds are opt-in; everything else defaults to on.
OPT_IN_NOTIFICATION_KINDS = {
    NotificationKind.JOURNAL_REMINDER,
    NotificationKind.CHECKIN_REMINDER,
    NotificationKind.UNFINISHED_REFLECTION,
}
# Kinds that cannot be switched off (account and safety critical).
MANDATORY_NOTIFICATION_KINDS = {NotificationKind.SAFETY, NotificationKind.VERIFICATION}

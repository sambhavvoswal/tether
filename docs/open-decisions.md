# Decisions that need review before launch

Tether ships with conservative defaults for each item below, so it can run as is for development
and evaluation. None of these defaults has had clinical, legal or professional language review.
Each one must be confirmed, or changed, by the right reviewer before real clients use the product.

| # | Decision | Current default | Where | Reviewer |
| --- | --- | --- | --- | --- |
| 1 | **Safety phrase detection.** Which words and phrases trigger the safety response | A conservative English, Hindi and Hinglish phrase list. It is a phrase matcher, **not** a risk assessment | `backend/app/ai/safety.py` | Clinical |
| 2 | **Crisis resources.** Helplines shown to users | Tele-MANAS 14416 / 1-800-891-4416 and emergency 112 (India) | `frontend/src/components/widgets.tsx`, `frontend/src/i18n/*.ts`, `backend/app/ai/safety.py`, `backend/app/ai/companion.py`, `backend/app/api/routes/support.py` | Clinical, legal |
| 3 | **Escalation: therapist notification.** Whether a client's therapist is told about a safety alert | Off (`TETHER_ESCALATION_NOTIFY_THERAPIST=false`). Platform administrators are notified and handle each event in the admin safety queue | `backend/app/core/config.py`, `backend/app/api/routes/ai.py` | Clinical, legal |
| 4 | **Escalation: who acts and how fast.** Staffing, response times and what an administrator may do (for example contact emergency services) | Not defined in software. The queue records acknowledgement, resolution and notes only | Admin → Safety | Clinical, legal, operations |
| 5 | **Automatic disconnection.** What happens when a therapist does not answer a client's disconnection request | Processed automatically after 7 days (`TETHER_DISCONNECT_AUTO_PROCESS_DAYS`) | `backend/app/services/jobs.py` | Clinical, legal |
| 6 | **Minimum age.** Youngest age that can register | 13 (`min_client_age`); 13–17 are treated as teens (`adult_age` = 18) | `backend/app/core/config.py`, `backend/app/api/routes/auth.py` | Legal (DPDP Act 2023 parental consent rules) |
| 7 | **Guardian rules.** Whether guardian consent is required before a teen can use the app, and what a guardian may see | A guardian link is optional and started by the teen. Guardians see only connection status, the therapist's name and appointment dates, never journals, moods, AI conversations or notes. The teen sees the same view | `backend/app/api/routes/guardian.py` | Legal, clinical |
| 8 | **Retention.** How long data is kept | Voice audio not saved or discarded is removed after 30 days (`voice_retention_days`). Other content is kept until the user deletes it or their account | `backend/app/core/config.py`, `backend/app/services/jobs.py` | Legal |
| 9 | **External AI providers.** Whether conversation content may be sent to a third-party model or transcription API | Off: the default `local` provider makes no network calls and transcription is disabled | `.env.example` | Legal, security |
| 10 | **Therapist verification.** What evidence is required (e.g. RCI registration) | An administrator reviews the registration number and details the therapist submits | Admin → Verifications | Legal, operations |
| 11 | **Staff two-factor authentication.** Whether it is mandatory | Optional (`TETHER_STAFF_MFA_REQUIRED=false`). Recommended: turn on in production | `backend/app/core/config.py` | Security |
| 12 | **Hindi translation.** Interface text, AI companion replies and safety copy | Machine-quality Hindi written for this build | `frontend/src/i18n/hi.ts`, `backend/app/core/i18n.py`, `backend/app/ai/local.py` | Native-speaker and clinical language review |
| 13 | **Terms of use and privacy policy.** The documents users agree to | Not written: registration asks users to agree to them, but no policy pages exist yet | `frontend/src/i18n/*.ts` (`register.terms`) | Legal |

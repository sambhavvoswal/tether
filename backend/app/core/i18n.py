"""Server-side strings (notifications, emails) in English and Hindi.

Add a language by adding a key to every entry; ``t`` falls back to English.
Notification text is deliberately discreet: it never contains clinical
content, mood, journal text or the word "therapy" on its own lock-screen line.
"""

from app.models.enums import Language

SUPPORTED_LANGUAGES = [lang.value for lang in Language]

MESSAGES: dict[str, dict[str, str]] = {
    # --- Notifications: (title, body) pairs use ".title" / ".body" ---------
    "therapist_invitation.title": {
        "en": "You have a new invitation",
        "hi": "आपके लिए एक नया आमंत्रण है",
    },
    "therapist_invitation.body": {
        "en": "A professional has invited you to connect on Tether. Review it when you're ready.",
        "hi": "एक पेशेवर ने आपको Tether पर जुड़ने के लिए आमंत्रित किया है। जब आप तैयार हों, इसे देखें।",
    },
    "connection_request.title": {
        "en": "New connection request",
        "hi": "नया कनेक्शन अनुरोध",
    },
    "connection_request.body": {
        "en": "Someone has asked to connect with you. Review the request in your dashboard.",
        "hi": "किसी ने आपसे जुड़ने का अनुरोध किया है। अपने डैशबोर्ड में अनुरोध देखें।",
    },
    "connection_update.title": {
        "en": "Connection update",
        "hi": "कनेक्शन अपडेट",
    },
    "connection_update.body": {
        "en": "The status of one of your connections has changed.",
        "hi": "आपके एक कनेक्शन की स्थिति बदल गई है।",
    },
    "new_shared_entry.title": {
        "en": "New shared update",
        "hi": "नया साझा अपडेट",
    },
    "new_shared_entry.body": {
        "en": "A client has shared something new with you.",
        "hi": "एक क्लाइंट ने आपके साथ कुछ नया साझा किया है।",
    },
    "session_reminder.title": {
        "en": "Upcoming appointment",
        "hi": "आने वाली अपॉइंटमेंट",
    },
    "session_reminder.body": {
        "en": "You have an appointment within the next day.",
        "hi": "अगले एक दिन के भीतर आपकी एक अपॉइंटमेंट है।",
    },
    "journal_reminder.title": {
        "en": "A moment for yourself",
        "hi": "अपने लिए एक पल",
    },
    "journal_reminder.body": {
        "en": "If you'd like, take a few minutes to write.",
        "hi": "अगर आप चाहें, तो कुछ मिनट लिखने के लिए निकालें।",
    },
    "checkin_reminder.title": {
        "en": "Checking in",
        "hi": "हालचाल",
    },
    "checkin_reminder.body": {
        "en": "How are you today? A quick check-in is here whenever you want it.",
        "hi": "आज आप कैसे हैं? जब भी आप चाहें, एक छोटा सा चेक-इन यहाँ है।",
    },
    "unfinished_reflection.title": {
        "en": "Something you started",
        "hi": "जो आपने शुरू किया था",
    },
    "unfinished_reflection.body": {
        "en": "You have an unfinished draft. Pick it up again whenever you like.",
        "hi": "आपका एक अधूरा ड्राफ़्ट है। जब चाहें, इसे फिर से शुरू करें।",
    },
    "disconnection_requested.title": {
        "en": "A connection change needs your attention",
        "hi": "एक कनेक्शन बदलाव पर आपका ध्यान चाहिए",
    },
    "disconnection_requested.body": {
        "en": "A client has asked to end your connection. Please review the request.",
        "hi": "एक क्लाइंट ने कनेक्शन समाप्त करने का अनुरोध किया है। कृपया अनुरोध देखें।",
    },
    "disconnection_completed.title": {
        "en": "Connection ended",
        "hi": "कनेक्शन समाप्त",
    },
    "disconnection_completed.body": {
        "en": "A connection has been ended and access has been updated.",
        "hi": "एक कनेक्शन समाप्त कर दिया गया है और पहुँच अपडेट कर दी गई है।",
    },
    "verification_approved.title": {
        "en": "Verification approved",
        "hi": "सत्यापन स्वीकृत",
    },
    "verification_approved.body": {
        "en": "Your professional profile is verified. Client features are now available.",
        "hi": "आपकी पेशेवर प्रोफ़ाइल सत्यापित हो गई है। क्लाइंट सुविधाएँ अब उपलब्ध हैं।",
    },
    "verification_submitted.title": {
        "en": "Verification request waiting",
        "hi": "सत्यापन अनुरोध प्रतीक्षा में",
    },
    "verification_submitted.body": {
        "en": "A therapist has submitted their professional details for review.",
        "hi": "एक थेरेपिस्ट ने समीक्षा के लिए अपनी पेशेवर जानकारी जमा की है।",
    },
    "verification_rejected.title": {
        "en": "Verification update",
        "hi": "सत्यापन अपडेट",
    },
    "verification_rejected.body": {
        "en": "Your verification needs changes. See your profile for details.",
        "hi": "आपके सत्यापन में बदलाव की आवश्यकता है। विवरण के लिए अपनी प्रोफ़ाइल देखें।",
    },
    "clinic_invitation.title": {
        "en": "Clinic invitation",
        "hi": "क्लिनिक आमंत्रण",
    },
    "clinic_invitation.body": {
        "en": "You have been invited to join a clinic on Tether.",
        "hi": "आपको Tether पर एक क्लिनिक से जुड़ने के लिए आमंत्रित किया गया है।",
    },
    "guardian_linked.title": {
        "en": "Guardian access updated",
        "hi": "अभिभावक पहुँच अपडेट",
    },
    "guardian_linked.body": {
        "en": "A guardian link on your account has changed. You can review exactly what they can see.",
        "hi": "आपके खाते पर एक अभिभावक लिंक बदला है। आप देख सकते हैं कि वे वास्तव में क्या देख सकते हैं।",
    },
    "safety_alert.title": {
        "en": "Please follow up with a client",
        "hi": "कृपया एक क्लाइंट से संपर्क करें",
    },
    "safety_alert.body": {
        "en": "A support alert was raised for one of your clients. Please follow your escalation "
        "protocol. Conversation content is not shared.",
        "hi": "आपके एक क्लाइंट के लिए सहायता अलर्ट आया है। कृपया अपने एस्केलेशन प्रोटोकॉल का पालन करें। "
        "बातचीत की सामग्री साझा नहीं की जाती है।",
    },
    "safety_admin.title": {
        "en": "Safety alert requires review",
        "hi": "सुरक्षा अलर्ट की समीक्षा आवश्यक",
    },
    "safety_admin.body": {
        "en": "A new safety alert is waiting for human review.",
        "hi": "एक नया सुरक्षा अलर्ट मानवीय समीक्षा की प्रतीक्षा कर रहा है।",
    },
    "support_update.title": {
        "en": "Support request update",
        "hi": "सहायता अनुरोध अपडेट",
    },
    "support_update.body": {
        "en": "There is an update on your support request.",
        "hi": "आपके सहायता अनुरोध पर एक अपडेट है।",
    },
    # --- Emails -----------------------------------------------------------
    "email.verify.subject": {"en": "Confirm your email", "hi": "अपना ईमेल पुष्टि करें"},
    "email.verify.body": {
        "en": "Welcome to Tether.\n\nConfirm your email address by opening this link:\n{link}\n\n"
        "This link expires in {hours} hours. If you didn't create an account, ignore this email.",
        "hi": "Tether में आपका स्वागत है।\n\nइस लिंक को खोलकर अपना ईमेल पता पुष्टि करें:\n{link}\n\n"
        "यह लिंक {hours} घंटे में समाप्त हो जाएगा। यदि आपने खाता नहीं बनाया है, तो इस ईमेल को अनदेखा करें।",
    },
    "email.reset.subject": {"en": "Reset your password", "hi": "अपना पासवर्ड रीसेट करें"},
    "email.reset.body": {
        "en": "Someone asked to reset the password for your Tether account.\n\n"
        "Open this link to choose a new password:\n{link}\n\n"
        "It expires in {minutes} minutes. If this wasn't you, you can ignore this email.",
        "hi": "किसी ने आपके Tether खाते का पासवर्ड रीसेट करने का अनुरोध किया है।\n\n"
        "नया पासवर्ड चुनने के लिए यह लिंक खोलें:\n{link}\n\n"
        "यह {minutes} मिनट में समाप्त हो जाएगा। यदि यह आप नहीं थे, तो इस ईमेल को अनदेखा करें।",
    },
    "email.invite.subject": {"en": "You've been invited to Tether", "hi": "आपको Tether पर आमंत्रित किया गया है"},
    "email.invite.body": {
        "en": "You've been invited to join Tether, a private space for reflection between "
        "sessions.\n\nCreate your account with this email address to see the invitation:\n{link}",
        "hi": "आपको Tether से जुड़ने के लिए आमंत्रित किया गया है, जो सत्रों के बीच चिंतन के लिए एक निजी जगह है।\n\n"
        "आमंत्रण देखने के लिए इसी ईमेल पते से अपना खाता बनाएँ:\n{link}",
    },
    "email.guardian.subject": {"en": "Guardian access invitation", "hi": "अभिभावक पहुँच आमंत्रण"},
    "email.guardian.body": {
        "en": "You've been invited to a limited guardian view on Tether. Guardians see "
        "administrative and appointment information only — never journals, AI conversations "
        "or clinical notes.\n\nAccept the invitation here:\n{link}",
        "hi": "आपको Tether पर एक सीमित अभिभावक दृश्य के लिए आमंत्रित किया गया है। अभिभावक केवल "
        "प्रशासनिक और अपॉइंटमेंट से संबंधित जानकारी देखते हैं — कभी भी जर्नल, AI बातचीत या क्लिनिकल नोट्स नहीं।\n\n"
        "आमंत्रण यहाँ स्वीकार करें:\n{link}",
    },
    "email.notification.footer": {
        "en": "\n\nOpen Tether to see more. You can change notification settings at any time.",
        "hi": "\n\nअधिक देखने के लिए Tether खोलें। आप कभी भी सूचना सेटिंग बदल सकते हैं।",
    },
    "sms.otp": {
        "en": "Your Tether code is {code}. It expires in {minutes} minutes. Don't share it.",
        "hi": "आपका Tether कोड {code} है। यह {minutes} मिनट में समाप्त होगा। इसे किसी से साझा न करें।",
    },
}


def t(key: str, lang: str | None = "en", **params) -> str:
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    text = entry.get(lang or "en") or entry["en"]
    return text.format(**params) if params else text

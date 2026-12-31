import i18n from "i18next";
import { initReactI18next } from "react-i18next";

const resources = {
  en: {
    translation: {
      brand: "NYAYALIB",
      tagline: "Your case, your documents, your control.",
      hero: {
        title: "Manage your case with traceable AI assistance",
        subtitle:
          "Upload nothing. Your originals stay in your Google Drive — NYAYALIB works with them, never copies them.",
        ctaPrimary: "Get started",
        ctaSecondary: "How it works",
      },
      features: {
        zeroStorage: {
          title: "Zero-storage",
          body: "Documents never leave your Google Drive. We process, we never hoard.",
        },
        traceableAi: {
          title: "Fact-traceable AI",
          body: "Every AI statement cites its source. Uncited claims are flagged, not shown.",
        },
        honestDiscovery: {
          title: "Honest lawyer discovery",
          body: "Merit-based recommendations. Paid placement is badged, never boosted.",
        },
      },
      footer: "© 2026 NYAYALIB. Built in Chennai, for India and France.",
      langToggle: "தமிழ்",
    },
  },
  ta: {
    translation: {
      brand: "நீயாலிப்",
      tagline: "உங்கள் வழக்கு, உங்கள் ஆவணங்கள், உங்கள் கட்டுப்பாடு.",
      hero: {
        title: "மூலம் காட்டும் AI உதவியுடன் உங்கள் வழக்கத்தை நிர்வகிக்கவும்",
        subtitle:
          "எதையும் பதிவேற்ற வேண்டாம். உங்கள் மூல ஆவணங்கள் உங்கள் Google Drive-இலேயே இருக்கும் — நீயாலிப் அவற்றுடன் வேலை செய்யும், நகலெடுக்காது.",
        ctaPrimary: "தொடங்குங்கள்",
        ctaSecondary: "எப்படி செயல்படுகிறது",
      },
      features: {
        zeroStorage: {
          title: "சுழி சேமிப்பு",
          body: "ஆவணங்கள் உங்கள் Google Drive-ஐ விட்டு வெளியேறாது. நாங்கள் செயலாக்குகிறோம், சேமிக்கவில்லை.",
        },
        traceableAi: {
          title: "மூலம் காட்டும் AI",
          body: "ஒவ்வொரு AI கூற்றுக்கும் அதன் மூலம் மேற்கோளிடப்பட்டுள்ளது. மூலமில்லாதவை எச்சரிக்கையுடன் காட்டப்படும்.",
        },
        honestDiscovery: {
          title: "நேர்மை விரிவாக்கம்",
          body: "திறன் அடிப்படையிலான பரிந்துரைகள். கட்டண இடம் குறியீடு செய்யப்படும், முன்னிலைக்கு கொண்டு செல்லப்படாது.",
        },
      },
      footer: "© 2026 நீயாலிப். சென்னைতে உருவாக்கப்பட்டது, இந்தியா மற்றும் பிரான்ஸ் కోக்காக.",
      langToggle: "English",
    },
  },
} as const;

void i18n.use(initReactI18next).init({
  resources,
  lng: "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export default i18n;

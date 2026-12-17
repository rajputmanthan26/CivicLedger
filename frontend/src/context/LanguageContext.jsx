import React, { createContext, useContext, useEffect, useState } from "react";

const TRANSLATIONS = {
  en: {
    portalTag: "Independent Non-Government Civic Governance Platform",
    skipToContent: "Skip to Main Content",
    brandTitle: "CIVICLEDGER",
    brandSubtitle: "Blockchain-Based Smart Complaint & Public Grievance Management System",
    navPublic: "Public Portal",
    navVerify: "Verify On-Chain",
    navSubmit: "Register Complaint",
    navDashboard: "My Dashboard",
    navOfficer: "Officer Desk",
    navAdmin: "Admin & Audit",
    signIn: "Sign In",
    register: "Citizen Register",
    logout: "Logout",
    heroBadge: "Tamper-Evident Civic Grievance Redressal",
    heroHeadline: "Your Voice. Your City. Your Right.",
    heroSubtitle:
      "A transparent, AI-assisted municipal grievance portal where citizens report public infrastructure issues, track SLA timelines, and independently verify every record on an immutable Solidity blockchain.",
    ctaRegister: "Register Complaint",
    ctaTrack: "Track Complaint",
    statsTitle: "Live Civic Redressal Metrics",
    statTotal: "Total Grievances",
    statResolved: "Resolved",
    statResRate: "Resolution Rate",
    statAvgTime: "Avg Resolution Time",
    statOnChain: "On-Chain Records",
    howTitle: "How CivicLedger Works",
    howSubtitle: "Four accountable steps from citizen submission to verified resolution.",
    catsTitle: "Complaint Categories",
    catsSubtitle: "Select a civic service category to filter live grievances or file an issue.",
    deptsTitle: "Municipal Department Directory",
    deptsSubtitle: "Live SLA targets and workload across municipal redressal cells.",
    chainTitle: "Transparency & Blockchain Integrity",
    chainSubtitle: "Cryptographic Keccak-256 verification backed by OpenZeppelin AccessControl.",
    trackTitle: "Public Grievance Tracking & Geo-Ledger",
    trackSubtitle: "Search, filter, sort, export CSV, or inspect on-chain audit proofs.",
    faqTitle: "Frequently Asked Questions",
    contactTitle: "Citizen Support & Grievance Helpdesk",
    exportCsv: "Export CSV",
  },
  hi: {
    portalTag: "स्वतंत्र गैर-सरकारी नागरिक शासन मंच",
    skipToContent: "मुख्य सामग्री पर जाएं",
    brandTitle: "CIVICLEDGER",
    brandSubtitle: "ब्लॉकचेन-आधारित स्मार्ट शिकायत एवं जन-शिकायत निवारण प्रणाली",
    navPublic: "सार्वजनिक पोर्टल",
    navVerify: "ऑन-चेन सत्यापन",
    navSubmit: "शिकायत दर्ज करें",
    navDashboard: "मेरा डैशबोर्ड",
    navOfficer: "अधिकारी डेस्क",
    navAdmin: "प्रशासन एवं ऑडिट",
    signIn: "लॉग इन",
    register: "नागरिक पंजीकरण",
    logout: "लॉग आउट",
    heroBadge: "छेड़छाड़-रोधी नागरिक शिकायत निवारण",
    heroHeadline: "आपकी आवाज़। आपका शहर। आपका अधिकार।",
    heroSubtitle:
      "एक पारदर्शी, एआई-सहायता प्राप्त नगर शिकायत पोर्टल जहाँ नागरिक बुनियादी ढांचे की समस्याएँ दर्ज कर सकते हैं, SLA समयसीमा ट्रैक कर सकते हैं और ब्लॉकचेन पर प्रत्येक रिकॉर्ड को स्वतंत्र रूप से सत्यापित कर सकते हैं।",
    ctaRegister: "शिकायत दर्ज करें",
    ctaTrack: "शिकायत ट्रैक करें",
    statsTitle: "लाइव जन-शिकायत निवारण आँकड़े",
    statTotal: "कुल शिकायतें",
    statResolved: "निस्तारित",
    statResRate: "निस्तारण दर",
    statAvgTime: "औसत निस्तारण समय",
    statOnChain: "ब्लॉकचेन रिकॉर्ड",
    howTitle: "CivicLedger कैसे काम करता है",
    howSubtitle: "शिकायत दर्ज करने से लेकर सत्यापित समाधान तक चार उत्तरदायी चरण।",
    catsTitle: "शिकायत श्रेणियाँ",
    catsSubtitle: "लाइव शिकायतें फ़िल्टर करने के लिए नागरिक सेवा श्रेणी चुनें।",
    deptsTitle: "नगर विभाग निर्देशिका",
    deptsSubtitle: "विभागवार SLA समयसीमा और लाइव कार्यभार।",
    chainTitle: "पारदर्शिता और ब्लॉकचेन अखंडता",
    chainSubtitle: "OpenZeppelin AccessControl द्वारा सुरक्षित Keccak-256 सत्यापन।",
    trackTitle: "सार्वजनिक शिकायत ट्रैकिंग एवं जियो-लेजर",
    trackSubtitle: "खोजें, फ़िल्टर करें, क्रमबद्ध करें, CSV निर्यात करें या ऑन-चेन प्रमाण देखें।",
    faqTitle: "अक्सर पूछे जाने वाले प्रश्न",
    contactTitle: "नागरिक सहायता एवं हेल्पडेस्क",
    exportCsv: "CSV निर्यात करें",
  },
};

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const [lang, setLang] = useState(() => {
    const saved = localStorage.getItem("civicledger_lang");
    return saved === "hi" ? "hi" : "en";
  });

  useEffect(() => {
    localStorage.setItem("civicledger_lang", lang);
    document.documentElement.lang = lang;
  }, [lang]);

  const t = (key) => TRANSLATIONS[lang]?.[key] || TRANSLATIONS.en[key] || key;

  return (
    <LanguageContext.Provider value={{ lang, setLang, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  const ctx = useContext(LanguageContext);
  if (!ctx) throw new Error("useLanguage must be used inside LanguageProvider");
  return ctx;
}

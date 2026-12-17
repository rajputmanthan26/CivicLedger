import json
import math
import pickle
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import requests
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.naive_bayes import ComplementNB
from sklearn.svm import LinearSVC

from .corpus import CATEGORY_DEPARTMENT_MAP, TRAINING_CORPUS

CRITICAL_SIGNALS = [
    "live wire",
    "electrocution",
    "sparking",
    "collapsed",
    "collapse",
    "sewage overflow",
    "raw sewage",
    "contaminated",
    "dengue",
    "ambulance",
    "fire brigade",
    "hospital",
    "school",
    "missing manhole",
    "manhole cover missing",
    "accident",
    "flooding",
    "knee deep",
    "dead animal",
    "medical waste",
    "burst main",
    "toxic",
    "short circuit",
]

HIGH_SIGNALS = [
    "overflowing",
    "broken",
    "pothole",
    "dark",
    "unsafe",
    "clogged",
    "choked",
    "no water",
    "mosquito",
    "leakage",
    "leaking",
    "dangerous",
    "urgent",
    "uncollected",
    "waterlogging",
]

RULE_CATEGORY_KEYWORDS = {
    "Roads and Potholes": ["pothole", "road", "asphalt", "footpath", "tarmac", "paver", "crater"],
    "Water Supply": ["water", "pipeline", "tap", "drinking", "tanker", "handpump", "pressure"],
    "Sanitation and Garbage": ["garbage", "waste", "dustbin", "trash", "dump", "sweeping", "toilet", "mosquito"],
    "Street Lighting": ["streetlight", "street light", "lamp", "floodlight", "high mast", "darkness"],
    "Drainage and Sewage": ["drain", "drainage", "sewer", "sewage", "manhole", "waterlogging", "nallah", "culvert", "septic"],
    "Public Infrastructure": ["bus shelter", "bridge", "library", "playground", "swing", "community hall", "overbridge", "dispensary"],
    "Electricity": ["electric", "transformer", "wire", "cable", "pole", "feeder", "voltage", "power outage"],
    "Public Safety Infrastructure": ["traffic", "signal", "cctv", "fire hydrant", "guardrail", "zebra", "barricade", "ambulance", "crash barrier"],
    "Other Civic Issues": ["stray dog", "noise", "hoarding", "encroachment", "tree", "abandoned", "cattle", "signboard"],
}

PRIORITY_SCORE_MAP = {"low": 0.25, "medium": 0.50, "high": 0.78, "critical": 0.95}
DEFAULT_PRIORITY_SLA_HOURS = {"critical": 24, "high": 48, "medium": 120, "low": 168}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def redact_pii(text: str) -> str:
    """Strip phone numbers, emails, and 12-digit IDs before sending any text externally."""
    if not text:
        return ""
    cleaned = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", text)
    cleaned = re.sub(r"(?:\+91[\-\s]?)?[6-9]\d{9}\b", "[REDACTED_PHONE]", cleaned)
    cleaned = re.sub(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "[REDACTED_ID]", cleaned)
    return cleaned


class GrievanceAIEngine:
    """Hybrid AI/ML grievance engine supporting optional PII-redacted LLM API + deterministic local ML/rule fallback."""

    def __init__(
        self,
        model_path: Path | None = None,
        ai_provider: str = "auto",
        openai_api_key: str = "",
        openai_model: str = "gpt-4o-mini",
        gemini_api_key: str = "",
        gemini_model: str = "gemini-2.0-flash",
    ):
        self.model_path = model_path
        self.ai_provider = ai_provider
        self.openai_api_key = openai_api_key
        self.openai_model = openai_model
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model

        self.model_version = "civic-tfidf-linearsvc-v2.2"
        self.cat_vectorizer: TfidfVectorizer | None = None
        self.cat_clf = None
        self.cat_explain_nb: ComplementNB | None = None
        self.pri_vectorizer: TfidfVectorizer | None = None
        self.pri_clf = None
        self.metrics: dict = {}
        self._load_or_train()

    def provider_status(self) -> dict:
        configured_provider = None
        if self.ai_provider in ("auto", "openai") and self.openai_api_key:
            configured_provider = f"openai ({self.openai_model})"
        elif self.ai_provider in ("auto", "gemini") and self.gemini_api_key:
            configured_provider = f"gemini ({self.gemini_model})"

        return {
            "name": "External AI/LLM Grievance Classifier",
            "configured": configured_provider is not None,
            "setup_required": configured_provider is None,
            "active_mode": configured_provider or "local_ml_and_rule_fallback",
            "required_env_vars": ["AI_PROVIDER", "OPENAI_API_KEY", "GEMINI_API_KEY"],
            "message": (
                f"External AI provider active ({configured_provider}); PII redaction enabled and images never sent externally."
                if configured_provider
                else "Setup required for external LLM API (OPENAI_API_KEY / GEMINI_API_KEY unset). Local scikit-learn TF-IDF + deterministic rule fallback active."
            ),
        }

    def _load_or_train(self):
        if self.model_path and self.model_path.exists():
            try:
                with open(self.model_path, "rb") as f:
                    bundle = pickle.load(f)
                cached_classes = set(getattr(bundle["cat_clf"], "classes_", []))
                expected_classes = set(CATEGORY_DEPARTMENT_MAP.keys())
                if (
                    bundle.get("model_version") == self.model_version
                    and cached_classes == expected_classes
                ):
                    self.cat_vectorizer = bundle["cat_vectorizer"]
                    self.cat_clf = bundle["cat_clf"]
                    self.cat_explain_nb = bundle["cat_explain_nb"]
                    self.pri_vectorizer = bundle["pri_vectorizer"]
                    self.pri_clf = bundle["pri_clf"]
                    self.metrics = bundle["metrics"]
                    return
            except Exception:
                pass
        self.train()

    def _build_cat_clf(self):
        return CalibratedClassifierCV(
            LinearSVC(C=1.5, class_weight="balanced", random_state=42),
            cv=3,
            method="sigmoid",
        )

    def _build_pri_clf(self):
        return CalibratedClassifierCV(
            LinearSVC(C=1.0, class_weight="balanced", random_state=42),
            cv=3,
            method="sigmoid",
        )

    def train(self, extra_samples: list[tuple[str, str, str]] | None = None) -> dict:
        samples = list(TRAINING_CORPUS)
        if extra_samples:
            samples.extend(extra_samples)

        texts = [self._normalize(t) for t, _, _ in samples]
        categories = [c for _, c, _ in samples]
        priorities = [p for _, _, p in samples]

        self.cat_vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=6000,
            stop_words="english",
            sublinear_tf=True,
        )
        X_cat = self.cat_vectorizer.fit_transform(texts)
        self.cat_clf = self._build_cat_clf()
        self.cat_clf.fit(X_cat, categories)

        self.cat_explain_nb = ComplementNB(alpha=0.25)
        self.cat_explain_nb.fit(X_cat, categories)

        self.pri_vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=4000,
            stop_words="english",
            sublinear_tf=True,
        )
        X_pri = self.pri_vectorizer.fit_transform(texts)
        self.pri_clf = self._build_pri_clf()
        self.pri_clf.fit(X_pri, priorities)

        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        cat_preds = cross_val_predict(self._build_cat_clf(), X_cat, categories, cv=skf)
        pri_preds = cross_val_predict(self._build_pri_clf(), X_pri, priorities, cv=skf)

        self.metrics = {
            "model_version": self.model_version,
            "training_samples": len(samples),
            "base_corpus_samples": len(TRAINING_CORPUS),
            "live_feedback_samples": len(extra_samples) if extra_samples else 0,
            "categories": sorted(list(set(categories))),
            "category_cv_accuracy": round(float(accuracy_score(categories, cat_preds)), 4),
            "category_cv_macro_f1": round(float(f1_score(categories, cat_preds, average="macro")), 4),
            "priority_cv_accuracy": round(float(accuracy_score(priorities, pri_preds)), 4),
            "vocabulary_size": len(self.cat_vectorizer.vocabulary_),
            "trained_at": datetime.now(timezone.utc).isoformat(),
        }

        if self.model_path:
            self.model_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.model_path, "wb") as f:
                pickle.dump(
                    {
                        "cat_vectorizer": self.cat_vectorizer,
                        "cat_clf": self.cat_clf,
                        "cat_explain_nb": self.cat_explain_nb,
                        "pri_vectorizer": self.pri_vectorizer,
                        "pri_clf": self.pri_clf,
                        "metrics": self.metrics,
                        "model_version": self.model_version,
                    },
                    f,
                )

        return self.metrics

    @staticmethod
    def _normalize(text: str) -> str:
        text = (text or "").lower()
        text = re.sub(r"[^a-z0-9\s]", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    def _rule_based_category(self, norm_text: str) -> str | None:
        scores = {}
        for cat, kws in RULE_CATEGORY_KEYWORDS.items():
            hits = sum(1 for kw in kws if kw in norm_text)
            if hits > 0:
                scores[cat] = hits
        if not scores:
            return None
        return max(scores, key=scores.get)

    def _call_external_provider(self, title: str, description: str, city: str) -> dict | None:
        if self.ai_provider == "offline":
            return None
        categories_list = list(CATEGORY_DEPARTMENT_MAP.keys())
        safe_title = redact_pii(title)
        safe_desc = redact_pii(description)
        prompt = (
            "Classify this Indian civic grievance into one category from "
            f"{categories_list}, priority from ['low','medium','high','critical'], "
            "and write a 1-2 sentence executive summary. Return strict JSON with keys: "
            "category, priority, summary.\n"
            f"Title: {safe_title}\nDescription: {safe_desc}\nCity: {city}"
        )

        try:
            if self.ai_provider in ("auto", "openai") and self.openai_api_key:
                resp = requests.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self.openai_api_key}"},
                    json={
                        "model": self.openai_model,
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                    },
                    timeout=12,
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                if parsed.get("category") in CATEGORY_DEPARTMENT_MAP:
                    parsed["provider"] = f"openai:{self.openai_model}"
                    return parsed

            if self.ai_provider in ("auto", "gemini") and self.gemini_api_key:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent?key={self.gemini_api_key}"
                resp = requests.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
                    },
                    timeout=12,
                )
                resp.raise_for_status()
                text_out = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text_out)
                if parsed.get("category") in CATEGORY_DEPARTMENT_MAP:
                    parsed["provider"] = f"gemini:{self.gemini_model}"
                    return parsed
        except Exception:
            return None

        return None

    @staticmethod
    def _offline_summary(
        title: str,
        description: str,
        category: str,
        priority: str,
        city: str,
        safety_signals: list[str],
    ) -> str:
        sentences = [s.strip() for s in re.split(r"[.!?]+", description or "") if len(s.strip()) > 8]
        lead = sentences[0] if sentences else title
        if len(lead) > 160:
            lead = lead[:157].rstrip() + "..."
        hazard_note = f" Safety indicators: {', '.join(safety_signals[:3])}." if safety_signals else ""
        loc_note = f" ({city})" if city else ""
        return f"[{priority.upper()} • {category}] {lead}{loc_note}.{hazard_note}"

    def predict(
        self,
        title: str,
        description: str,
        location_address: str = "",
        latitude: float | None = None,
        longitude: float | None = None,
        city: str = "",
        ward_number: str = "",
        existing_complaints: list[dict] | None = None,
        sla_overrides: dict[str, int] | None = None,
    ) -> dict:
        raw_text = f"{title} {description}".strip()
        norm_text = self._normalize(raw_text)

        X_cat = self.cat_vectorizer.transform([norm_text])
        cat_probs = self.cat_clf.predict_proba(X_cat)[0]
        cat_classes = self.cat_clf.classes_
        best_idx = int(np.argmax(cat_probs))
        predicted_category = str(cat_classes[best_idx])
        confidence = round(float(cat_probs[best_idx]), 4)

        rule_cat = self._rule_based_category(norm_text)
        prediction_method = "local_ml_tfidf_model"
        inference_mode = "local_ml_tfidf_model"
        if confidence < 0.25 and rule_cat:
            predicted_category = rule_cat
            confidence = max(confidence, 0.55)
            prediction_method = "deterministic_rule_fallback"
            inference_mode = "deterministic_rule_fallback"

        top_categories = sorted(
            [
                {"category": str(c), "probability": round(float(p), 4)}
                for c, p in zip(cat_classes, cat_probs)
            ],
            key=lambda x: x["probability"],
            reverse=True,
        )[:3]

        X_pri = self.pri_vectorizer.transform([norm_text])
        pri_probs = self.pri_clf.predict_proba(X_pri)[0]
        pri_classes = self.pri_clf.classes_
        ml_priority = str(pri_classes[int(np.argmax(pri_probs))])
        ml_pri_conf = float(np.max(pri_probs))

        matched_critical = [kw for kw in CRITICAL_SIGNALS if kw in norm_text]
        matched_high = [kw for kw in HIGH_SIGNALS if kw in norm_text]

        priority_explanation = [
            f"Local urgency classifier baseline: '{ml_priority}' ({round(ml_pri_conf * 100)}% probability)"
        ]
        predicted_priority = ml_priority
        if matched_critical:
            predicted_priority = "critical"
            priority_explanation.append(
                f"Escalated to CRITICAL due to life-safety/hazard keywords: {', '.join(matched_critical[:4])}"
            )
        elif matched_high and ml_priority in ("low", "medium"):
            predicted_priority = "high"
            priority_explanation.append(
                f"Elevated to HIGH due to service-disruption keywords: {', '.join(matched_high[:4])}"
            )
        else:
            priority_explanation.append("No overriding safety keywords detected; retained classifier priority.")

        base_urgency = PRIORITY_SCORE_MAP.get(predicted_priority, 0.5)
        urgency_score = round(
            min(
                0.99,
                base_urgency * 0.75
                + ml_pri_conf * 0.15
                + min(0.10, 0.04 * len(matched_critical) + 0.02 * len(matched_high)),
            ),
            4,
        )

        # Optional external LLM API (PII-redacted)
        llm_res = self._call_external_provider(title, description, city)
        if llm_res:
            predicted_category = llm_res["category"]
            if llm_res.get("priority") in PRIORITY_SCORE_MAP:
                predicted_priority = llm_res["priority"]
            summary = llm_res.get("summary") or self._offline_summary(
                title, description, predicted_category, predicted_priority, city, matched_critical + matched_high
            )
            prediction_method = "external_llm_api"
            inference_mode = llm_res["provider"]
            confidence = max(confidence, 0.90)
        else:
            summary = self._offline_summary(
                title, description, predicted_category, predicted_priority, city, matched_critical + matched_high
            )

        feature_names = np.array(self.cat_vectorizer.get_feature_names_out())
        row_vec = X_cat.toarray()[0]
        nb_classes = list(self.cat_explain_nb.classes_)
        nb_idx = nb_classes.index(predicted_category) if predicted_category in nb_classes else 0
        token_weights = -self.cat_explain_nb.feature_log_prob_[nb_idx]
        scores = row_vec * token_weights
        nonzero_indices = [i for i in np.argsort(scores)[::-1] if row_vec[i] > 0]
        top_keywords = [str(feature_names[i]) for i in nonzero_indices[:6]]

        # Duplicate detection: unresolved complaints only, combining text + category + geographic proximity
        duplicates = []
        unresolved = [
            c
            for c in (existing_complaints or [])
            if c.get("status") not in ("resolved", "citizen_confirmation", "closed", "rejected")
        ]
        if unresolved:
            corpus_texts = [
                self._normalize(
                    f"{c.get('title', '')} {c.get('description', '')} {c.get('location_address', '')}"
                )
                for c in unresolved
            ]
            query_vec_text = self._normalize(f"{title} {description} {location_address}")
            dup_vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
            matrix = dup_vectorizer.fit_transform([query_vec_text] + corpus_texts)
            sims = cosine_similarity(matrix[0:1], matrix[1:])[0]
            scored = []
            for comp, text_sim in zip(unresolved, sims):
                dist_km = None
                geo_boost = 0.0
                loc_match = "none"
                c_lat = comp.get("latitude")
                c_lng = comp.get("longitude")
                if latitude is not None and longitude is not None and c_lat is not None and c_lng is not None:
                    dist_km = round(haversine_km(float(latitude), float(longitude), float(c_lat), float(c_lng)), 3)
                    if dist_km <= 0.5:
                        geo_boost = 0.25
                        loc_match = f"within {dist_km} km"
                    elif dist_km <= 2.0:
                        geo_boost = 0.15
                        loc_match = f"within {dist_km} km"
                    elif dist_km <= 5.0:
                        geo_boost = 0.08
                        loc_match = f"within {dist_km} km"
                elif city and comp.get("city") and city.lower() == str(comp.get("city")).lower():
                    if ward_number and comp.get("ward_number") and ward_number.lower() == str(comp.get("ward_number")).lower():
                        geo_boost = 0.14
                        loc_match = f"same ward ({ward_number})"
                    else:
                        geo_boost = 0.06
                        loc_match = f"same city ({city})"

                cat_boost = 0.10 if comp.get("category") == predicted_category else 0.0
                combined = min(0.99, float(text_sim) + geo_boost + cat_boost) if text_sim >= 0.15 else float(text_sim)
                if combined >= 0.30:
                    scored.append(
                        {
                            "id": comp.get("id"),
                            "tracking_code": comp.get("tracking_code"),
                            "title": comp.get("title"),
                            "category": comp.get("category"),
                            "status": comp.get("status"),
                            "text_similarity": round(float(text_sim), 4),
                            "distance_km": dist_km,
                            "location_match": loc_match,
                            "similarity": round(combined, 4),
                        }
                    )
            duplicates = sorted(scored, key=lambda x: x["similarity"], reverse=True)[:3]

        dept_meta = CATEGORY_DEPARTMENT_MAP.get(
            predicted_category,
            {"department_code": "DEPT-ROADS", "default_sla_hours": 72},
        )
        sla_map = {**DEFAULT_PRIORITY_SLA_HOURS, **(sla_overrides or {})}
        sla_hours = int(sla_map.get(predicted_priority, dept_meta["default_sla_hours"]))
        priority_explanation.append(f"Configured SLA deadline target for '{predicted_priority}': {sla_hours} hours.")

        return {
            "predicted_category": predicted_category,
            "confidence": confidence,
            "top_categories": top_categories,
            "predicted_priority": predicted_priority,
            "urgency_score": urgency_score,
            "priority_explanation": priority_explanation,
            "summary": summary,
            "prediction_method": prediction_method,
            "inference_mode": inference_mode,
            "recommended_department_code": dept_meta["department_code"],
            "recommended_sla_hours": sla_hours,
            "top_keywords": top_keywords,
            "safety_signals": matched_critical + matched_high,
            "duplicate_candidates": duplicates,
            "model_version": self.model_version,
        }

from conftest import login_token
from app.ml.engine import redact_pii


def test_ai_analyze_classification_geo_duplicates_and_summary(client):
    res = client.post(
        "/api/ai/analyze",
        json={
            "title": "Burst main drinking water pipeline near Ambadi Road",
            "description": "Main drinking water supply pipeline burst causing water wastage and low pressure.",
            "location_address": "Ambadi Road, Vasai-Virar",
            "latitude": 19.3840,
            "longitude": 72.8312,
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["predicted_category"] == "Water Supply"
    assert data["predicted_priority"] in ("high", "critical")
    assert data["confidence"] > 0.4
    assert data["recommended_department"]["code"] == "DEPT-WATER"
    assert data["summary"]
    assert data["inference_mode"] in ("local_ml_tfidf_model", "deterministic_rule_fallback")
    assert data["prediction_method"] in ("local_ml_tfidf_model", "deterministic_rule_fallback")
    assert isinstance(data["priority_explanation"], list) and len(data["priority_explanation"]) >= 1
    # CLG-2026-100101 is already 'resolved', so duplicate check rightly ignores it
    assert all(d["tracking_code"] != "CLG-2026-100101" for d in data["duplicate_candidates"])

    # Unresolved civic complaint nearby (CLG-2026-100103) MUST be flagged by text+geo duplicate detector
    dup_res = client.post(
        "/api/ai/analyze",
        json={
            "title": "Live sparking feeder box near municipal school lane",
            "description": "Exposed electrical feeder box sparking dangerously beside municipal school lane.",
            "location_address": "Municipal School Lane, Vasai-Virar",
            "latitude": 19.3736,
            "longitude": 72.8433,
        },
    )
    assert dup_res.status_code == 200
    dup_data = dup_res.get_json()
    assert len(dup_data["duplicate_candidates"]) >= 1
    assert dup_data["duplicate_candidates"][0]["distance_km"] is not None
    assert dup_data["duplicate_candidates"][0]["distance_km"] < 1.0


def test_pii_redaction_masks_sensitive_tokens():
    cleaned = redact_pii("Contact Aarav at +91 9876543210 or aarav.sharma@example.com near House No 42")
    assert "9876543210" not in cleaned
    assert "aarav.sharma@example.com" not in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED_EMAIL]" in cleaned


def test_ai_metrics_and_admin_retrain(client):
    metrics_res = client.get("/api/ai/metrics")
    assert metrics_res.status_code == 200
    assert metrics_res.get_json()["category_cv_accuracy"] > 0.65

    admin_token = login_token(client, "admin@civicledger.edu", "Admin@1234")
    retrain_res = client.post(
        "/api/ai/retrain",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert retrain_res.status_code == 200
    assert retrain_res.get_json()["metrics"]["training_samples"] >= 162

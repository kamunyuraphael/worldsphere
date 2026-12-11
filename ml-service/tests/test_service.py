"""ML service tests: input validation, prediction contract and evaluation reporting (FR-17 to FR-19)."""
import math
import typing

import pytest
from fastapi.testclient import TestClient

import common as C
from app import schemas
from app.main import app

client = TestClient(app)

VALID = {
    "class": "Amphibia", "habitat": "Wetland", "region": "Africa", "population_trend": "Decreasing",
    "range_size_km2": 300, "generation_length_years": 15,
}


def test_schema_domains_match_the_training_domains():
    assert list(typing.get_args(schemas.TaxClass)) == C.CLASSES
    assert list(typing.get_args(schemas.Habitat)) == C.HABITATS
    assert list(typing.get_args(schemas.Region)) == C.REGIONS
    assert list(typing.get_args(schemas.Trend)) == C.TRENDS


def test_health_reports_model_ready():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["model_ready"] is True


def test_valid_prediction_returns_five_probabilities_that_sum_to_one():
    r = client.post("/predict", json=VALID)
    assert r.status_code == 200
    body = r.json()
    assert [p["category"] for p in body["probabilities"]] == C.CATEGORIES
    assert math.isclose(sum(p["probability"] for p in body["probabilities"]), 1.0, abs_tol=1e-6)
    assert body["predicted_category"] in C.CATEGORIES


def test_threatened_looking_species_scores_higher_risk_than_safe_looking_one():
    risky = client.post("/predict", json=VALID).json()
    safe = client.post("/predict", json={**VALID, "class": "Mammalia", "habitat": "Grassland",
                                         "population_trend": "Increasing", "range_size_km2": 900_000,
                                         "generation_length_years": 3}).json()
    rank = C.CATEGORIES.index
    assert rank(risky["predicted_category"]) > rank(safe["predicted_category"])


@pytest.mark.parametrize("field,value", [
    ("class", "Dinosauria"), ("habitat", "Moon"), ("region", "Atlantis"), ("population_trend", "Exploding"),
    ("range_size_km2", -5), ("range_size_km2", 0), ("range_size_km2", 1e12),
    ("generation_length_years", 0), ("generation_length_years", -1), ("generation_length_years", 500),
    ("range_size_km2", "lots"),
])
def test_out_of_domain_input_is_rejected_with_422(field, value):
    r = client.post("/predict", json={**VALID, field: value})
    assert r.status_code == 422, r.text


@pytest.mark.parametrize("missing", list(VALID))
def test_missing_field_is_rejected(missing):
    payload = {k: v for k, v in VALID.items() if k != missing}
    assert client.post("/predict", json=payload).status_code == 422


def test_non_finite_numbers_are_rejected():
    r = client.post("/predict", content='{"class":"Aves","habitat":"Forest","region":"Asia","population_trend":"Stable",'
                    '"range_size_km2":NaN,"generation_length_years":5}', headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_insights_report_per_class_results_and_label_data_as_synthetic():
    body = client.get("/insights").json()
    assert body["synthetic_data"] is True
    ev = body["evaluation"]
    assert [c["category"] for c in ev["per_class"]] == C.CATEGORIES
    assert ev["holdout_size"] == sum(c["support"] for c in ev["per_class"])
    assert all(0 <= c["precision"] <= 1 and 0 <= c["recall"] <= 1 for c in ev["per_class"])
    assert len(ev["confusion_matrix"]["matrix"]) == len(C.CATEGORIES)
    assert sum(map(sum, ev["confusion_matrix"]["matrix"])) == ev["holdout_size"]
    assert ev["cv_accuracy_mean"] > ev["chance_accuracy"]  # the model learned something beyond chance
    assert math.isclose(body["model_accuracy"], 0.483, abs_tol=0.05)

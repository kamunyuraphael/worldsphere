"""Pydantic schemas — mirror the TypeScript contract in client/src/services/conservationApi.ts."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, ConfigDict

# Allowed values mirror common.py (a test keeps them in sync) and the client's union types.
TaxClass = Literal["Mammalia", "Aves", "Reptilia", "Amphibia", "Actinopterygii"]
Habitat = Literal["Forest", "Grassland", "Wetland", "Marine", "Freshwater", "Desert", "Mountain"]
Region = Literal["Africa", "Asia", "Europe", "North America", "South America", "Oceania"]
Trend = Literal["Decreasing", "Stable", "Increasing", "Unknown"]


class PredictionRequest(BaseModel):
    # `class` is a Python keyword, so accept it via alias.
    model_config = ConfigDict(populate_by_name=True)

    class_: TaxClass = Field(alias="class")
    habitat: Habitat
    region: Region
    population_trend: Trend
    # Bounds: positive, and no larger than Earth's land area / the longest known generation times.
    range_size_km2: float = Field(gt=0, le=150_000_000, allow_inf_nan=False)
    generation_length_years: float = Field(gt=0, le=200, allow_inf_nan=False)


class CategoryProbability(BaseModel):
    category: str
    probability: float


class PredictionResponse(BaseModel):
    predicted_category: str
    category_label: str
    probabilities: list[CategoryProbability]


class FeatureImportance(BaseModel):
    feature: str
    importance: float


class RiskByBucket(BaseModel):
    bucket: str
    species_count: int
    high_risk_rate: float


class ClassResult(BaseModel):
    category: str
    precision: float
    recall: float
    f1: float
    support: int


class ConfusionMatrix(BaseModel):
    labels: list[str]
    matrix: list[list[int]]


class Evaluation(BaseModel):
    holdout_size: int
    per_class: list[ClassResult]
    confusion_matrix: ConfusionMatrix
    cv_accuracy_mean: float
    cv_accuracy_std: float
    chance_accuracy: float
    majority_baseline: float


class InsightsResponse(BaseModel):
    total_species: int
    category_distribution: dict[str, int]
    class_distribution: dict[str, int]
    population_trend_distribution: dict[str, int]
    feature_importance: list[FeatureImportance]
    model_accuracy: float
    average_range_size_by_category: dict[str, float]
    risk_by_generation_length: list[RiskByBucket]
    risk_by_range_size: list[RiskByBucket]
    # Absent when the artifacts were produced by an older training script.
    evaluation: Evaluation | None = None
    synthetic_data: bool = True

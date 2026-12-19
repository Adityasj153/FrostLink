"""Feature preprocessing contract shared between Google Colab training and backend inference.

Export your trained Scikit-learn model from Colab with:
    import joblib
    joblib.dump(pipeline, "cold_risk_model.joblib")
and place it at:
    ml/models/cold_risk_model.joblib
"""

from backend.intelligence.ml_predictor import FEATURE_ORDER, LABEL_MAP, preprocess_features

__all__ = ["FEATURE_ORDER", "LABEL_MAP", "preprocess_features"]

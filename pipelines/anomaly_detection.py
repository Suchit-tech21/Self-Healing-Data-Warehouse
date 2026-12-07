import pandas as pd
import numpy as np

from sklearn.ensemble import IsolationForest


# ============================================================
# ML ANOMALY DETECTION ENGINE
# ============================================================

class AnomalyDetectionEngine:

    def __init__(
        self,
        contamination=0.10,
        random_state=42
    ):

        self.contamination = contamination

        self.model = IsolationForest(
            contamination=contamination,
            random_state=random_state,
            n_estimators=100
        )

    # ========================================================
    # PREPARE NUMERICAL DATA
    # ========================================================

    def prepare_data(self, df):

        numeric_df = (
            df
            .select_dtypes(
                include=["number"]
            )
            .copy()
        )

        # Do not use ID columns as ML features.
        columns_to_remove = []

        for column in numeric_df.columns:

            if (
                column.lower() == "id"
                or column.lower().endswith("_id")
            ):

                columns_to_remove.append(
                    column
                )

        numeric_df = numeric_df.drop(
            columns=columns_to_remove,
            errors="ignore"
        )

        return numeric_df

    # ========================================================
    # DETECT ANOMALIES
    # ========================================================

    def detect(self, df):

        numeric_df = self.prepare_data(df)

        # Not enough numerical information
        if numeric_df.shape[1] == 0:

            return {
                "status": "SKIPPED",
                "message": (
                    "No suitable numerical "
                    "features found."
                ),
                "anomaly_count": 0,
                "anomalies": []
            }

        if len(numeric_df) < 5:

            return {
                "status": "SKIPPED",
                "message": (
                    "Not enough records for "
                    "ML anomaly detection."
                ),
                "anomaly_count": 0,
                "anomalies": []
            }

        # ----------------------------------------------------
        # Handle missing values
        # ----------------------------------------------------

        numeric_df = numeric_df.fillna(
            numeric_df.median()
        )

        # ----------------------------------------------------
        # Train Isolation Forest
        # ----------------------------------------------------

        predictions = self.model.fit_predict(
            numeric_df
        )

        scores = self.model.decision_function(
            numeric_df
        )

        # Isolation Forest:
        #
        #  1  = normal
        # -1  = anomaly

        anomaly_indices = np.where(
            predictions == -1
        )[0]

        anomalies = []

        for index in anomaly_indices:

            row = df.iloc[index]

            anomalies.append({

                "row_index": int(index),

                "anomaly_score": float(
                    scores[index]
                ),

                "record": row.to_dict()

            })

        return {

            "status": "COMPLETED",

            "total_records": len(df),

            "anomaly_count": len(anomalies),

            "anomalies": anomalies

        }


# ============================================================
# DISPLAY RESULTS
# ============================================================

def print_anomaly_report(result):

    print("\n")
    print("=" * 60)
    print("          ML ANOMALY DETECTION")
    print("=" * 60)

    print(
        "Status:",
        result["status"]
    )

    if result["status"] == "SKIPPED":

        print(
            "Reason:",
            result["message"]
        )

        print("=" * 60)

        return

    print(
        "Total Records:",
        result["total_records"]
    )

    print(
        "Anomalies:",
        result["anomaly_count"]
    )

    print("\n")

    if result["anomaly_count"] == 0:

        print(
            "✓ No ML anomalies detected."
        )

    else:

        for anomaly in result["anomalies"]:

            print(
                f"Row: "
                f"{anomaly['row_index']}"
            )

            print(
                f"Anomaly Score: "
                f"{anomaly['anomaly_score']:.4f}"
            )

            print(
                "Record:",
                anomaly["record"]
            )

            print("-" * 60)

    print("=" * 60)


# ============================================================
# STANDALONE TEST
# ============================================================

if __name__ == "__main__":

    df = pd.read_csv(
        "data/sample_sales.csv"
    )

    engine = AnomalyDetectionEngine()

    result = engine.detect(df)

    print_anomaly_report(result)
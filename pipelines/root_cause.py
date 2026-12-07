import os
import sys

# ---------------------------------------------------------
# PROJECT ROOT
# ---------------------------------------------------------

sys.path.insert(
    0,
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)


# =========================================================
# ROOT CAUSE ANALYSIS ENGINE
# =========================================================

class RootCauseAnalyzer:

    def __init__(
        self,
        validation_result,
        ml_result
    ):

        self.validation_result = (
            validation_result
        )

        self.ml_result = ml_result

        self.root_causes = []


    # -----------------------------------------------------
    # ANALYZE VALIDATION ISSUES
    # -----------------------------------------------------

    def analyze_validation_issues(self):

        issues = self.validation_result.get(
            "issues",
            []
        )

        for issue in issues:

            issue_type = issue.get(
                "type"
            )

            column = issue.get(
                "column"
            )

            message = issue.get(
                "message",
                ""
            )

            # ---------------------------------------------
            # MISSING VALUES
            # ---------------------------------------------

            if issue_type == "MISSING_VALUES":

                root_cause = (
                    "Source dataset contains "
                    "missing values in a required "
                    "field."
                )

                recommendation = (
                    "Fill missing values using "
                    "a validated statistical or "
                    "categorical strategy."
                )

                confidence = 0.95


            # ---------------------------------------------
            # DUPLICATES
            # ---------------------------------------------

            elif issue_type == "DUPLICATES":

                root_cause = (
                    "Duplicate records were detected "
                    "in the incoming dataset."
                )

                recommendation = (
                    "Remove exact duplicate records "
                    "before warehouse loading."
                )

                confidence = 0.98


            # ---------------------------------------------
            # INVALID QUANTITY
            # ---------------------------------------------

            elif issue_type == "INVALID_QUANTITY":

                root_cause = (
                    "Quantity contains a value that "
                    "violates the business rule "
                    "quantity > 0."
                )

                recommendation = (
                    "Replace the invalid quantity "
                    "using a validated value derived "
                    "from valid records."
                )

                confidence = 0.98


            # ---------------------------------------------
            # INVALID PRICE
            # ---------------------------------------------

            elif issue_type == "INVALID_PRICE":

                root_cause = (
                    "Price contains an invalid "
                    "negative value."
                )

                recommendation = (
                    "Replace or quarantine the invalid "
                    "price before warehouse loading."
                )

                confidence = 0.98


            # ---------------------------------------------
            # INVALID TYPES
            # ---------------------------------------------

            elif issue_type in [
                "INVALID_QUANTITY_TYPE",
                "INVALID_PRICE_TYPE"
            ]:

                root_cause = (
                    "A field contains data that "
                    "does not match the expected "
                    "numeric data type."
                )

                recommendation = (
                    "Attempt safe type conversion. "
                    "If conversion fails, quarantine "
                    "the affected record."
                )

                confidence = 0.92


            # ---------------------------------------------
            # OUTLIERS
            # ---------------------------------------------

            elif issue_type == "OUTLIERS":

                root_cause = (
                    "A statistical value falls "
                    "outside the expected IQR range."
                )

                recommendation = (
                    "Do not automatically modify the "
                    "value. Send it for business review."
                )

                confidence = 0.75


            # ---------------------------------------------
            # UNKNOWN ISSUE
            # ---------------------------------------------

            else:

                root_cause = (
                    "Data-quality issue detected "
                    "by the validation engine."
                )

                recommendation = (
                    "Review the affected record "
                    "before warehouse loading."
                )

                confidence = 0.60


            self.root_causes.append({

                "issue_type": issue_type,

                "column": column,

                "message": message,

                "root_cause": root_cause,

                "recommendation": recommendation,

                "confidence": confidence,

                "source": "RULE_ENGINE"

            })


    # -----------------------------------------------------
    # ANALYZE ML ANOMALIES
    # -----------------------------------------------------

    def analyze_ml_anomalies(self):

        anomalies = self.ml_result.get(
            "anomalies",
            []
        )

        for anomaly in anomalies:

            row_index = anomaly.get(
                "row_index"
            )

            score = anomaly.get(
                "anomaly_score"
            )

            record = anomaly.get(
                "record"
            )

            # Strong anomaly
            if score < -0.10:

                confidence = 0.90

                recommendation = (
                    "Investigate the anomalous "
                    "record and compare it with "
                    "business rules."
                )

            # Weak anomaly
            else:

                confidence = 0.65

                recommendation = (
                    "Flag the record for review. "
                    "Do not automatically modify "
                    "the value."
                )


            self.root_causes.append({

                "issue_type": "ML_ANOMALY",

                "column": None,

                "message": (
                    f"ML anomaly detected at "
                    f"row {row_index}"
                ),

                "root_cause": (
                    "The record differs from the "
                    "learned distribution of the "
                    "numeric dataset."
                ),

                "recommendation": recommendation,

                "confidence": confidence,

                "ml_score": score,

                "row_index": row_index,

                "record": record,

                "source": "ML_ENGINE"

            })


    # -----------------------------------------------------
    # RUN ANALYSIS
    # -----------------------------------------------------

    def analyze(self):

        print("\n")
        print("=" * 65)
        print("              ROOT CAUSE ANALYSIS")
        print("=" * 65)

        self.root_causes = []

        self.analyze_validation_issues()

        self.analyze_ml_anomalies()

        print(
            f"\nRoot causes identified: "
            f"{len(self.root_causes)}"
        )

        print()

        for index, result in enumerate(
            self.root_causes,
            start=1
        ):

            print(
                f"[{index}] "
                f"{result['issue_type']}"
            )

            if result.get(
                "column"
            ):

                print(
                    f"Column       : "
                    f"{result['column']}"
                )

            if result.get(
                "row_index"
            ) is not None:

                print(
                    f"Row          : "
                    f"{result['row_index']}"
                )

            print(
                f"Root Cause   : "
                f"{result['root_cause']}"
            )

            print(
                f"Confidence   : "
                f"{result['confidence']:.2f}"
            )

            print(
                f"Recommendation: "
                f"{result['recommendation']}"
            )

            print(
                "-" * 65
            )

        print("=" * 65)

        return self.root_causes


# =========================================================
# TEST
# =========================================================

if __name__ == "__main__":

    import pandas as pd

    from pipelines.validation import (
        validate_dataframe
    )

    from pipelines.anomaly_detection import (
        AnomalyDetectionEngine
    )


    # -----------------------------------------------------
    # LOAD DATA
    # -----------------------------------------------------

    df = pd.read_csv(
        "data/sample_sales.csv"
    )


    # -----------------------------------------------------
    # VALIDATION
    # -----------------------------------------------------

    validation_result = (
        validate_dataframe(df)
    )


    # -----------------------------------------------------
    # ML
    # -----------------------------------------------------

    ml_engine = (
        AnomalyDetectionEngine()
    )

    ml_result = (
        ml_engine.detect(df)
    )


    # -----------------------------------------------------
    # ROOT CAUSE ANALYSIS
    # -----------------------------------------------------

    analyzer = RootCauseAnalyzer(
        validation_result,
        ml_result
    )

    results = analyzer.analyze()
import os
import sys

sys.path.insert(
    0,
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)

import pandas as pd


class HealingDecisionEngine:

    def __init__(self, validation_result, ml_result):
        self.validation_result = validation_result
        self.ml_result = ml_result
        self.decisions = []

    # ---------------------------------------------------------
    # RULE-BASED DECISIONS
    # ---------------------------------------------------------

    def process_rule_errors(self):

        errors = self.validation_result.get("errors", [])

        for issue in errors:

            issue_type = issue["type"]

            if issue_type in [
                "MISSING_VALUES",
                "DUPLICATES",
                "INVALID_QUANTITY",
                "INVALID_PRICE",
                "INVALID_QUANTITY_TYPE",
                "INVALID_PRICE_TYPE"
            ]:
                action = "HEAL"
            else:
                action = "REVIEW"

            self.decisions.append({
                "row_index": None,
                "decision": action,
                "priority": issue["severity"],
                "ml_score": None,
                "confidence": 0.95 if action == "HEAL" else 0.60,
                "reason": issue["message"],
                "record": None,
                "issue_type": issue_type,
                "column": issue.get("column")
            })

    # ---------------------------------------------------------
    # ML ANOMALY DECISIONS
    # ---------------------------------------------------------

    def process_ml_anomalies(self):

        anomalies = self.ml_result.get("anomalies", [])

        for anomaly in anomalies:

            row_index = anomaly["row_index"]
            score = anomaly["anomaly_score"]
            record = anomaly["record"]

            rule_error = False

            # Check whether ML anomaly already has a
            # deterministic validation problem.
            if "quantity" in record:

                try:
                    quantity = float(record["quantity"])

                    if quantity <= 0:
                        rule_error = True

                except (ValueError, TypeError):
                    rule_error = True

            # Stronger negative Isolation Forest score
            if score < -0.10:
                ml_confidence = 0.90
            else:
                ml_confidence = 0.65

            # -------------------------------------------------
            # IMPORTANT:
            # If rule engine already detected the problem,
            # do NOT create another HEAL action.
            # -------------------------------------------------

            if rule_error:

                print(
                    f"[INFO] ML anomaly at row {row_index} "
                    f"matches an existing rule-based error. "
                    f"Duplicate healing action skipped."
                )

                continue

            # Strong ML anomaly but no deterministic error
            elif score < -0.10:

                decision = "REVIEW"
                reason = (
                    "Strong ML anomaly detected, but no "
                    "deterministic data-quality error was found."
                )
                priority = "MEDIUM"

            # Weak ML anomaly
            else:

                decision = "FLAG"
                reason = (
                    "Potential anomaly detected by ML but "
                    "insufficient evidence for automatic modification."
                )
                priority = "LOW"

            self.decisions.append({
                "row_index": row_index,
                "decision": decision,
                "priority": priority,
                "ml_score": score,
                "confidence": ml_confidence,
                "reason": reason,
                "record": record,
                "issue_type": "ML_ANOMALY",
                "column": None
            })

    # ---------------------------------------------------------
    # FINAL DECISION
    # ---------------------------------------------------------

    def decide(self):

        print("\n")
        print("=" * 60)
        print("          HEALING DECISION ENGINE")
        print("=" * 60)

        # Rule-based decisions first
        self.process_rule_errors()

        # ML decisions second
        self.process_ml_anomalies()

        print(
            f"\nDecisions generated: "
            f"{len(self.decisions)}"
        )

        print("\n")

        for decision in self.decisions:

            print(
                f"[{decision['decision']}] "
                f"Priority: {decision['priority']}"
            )

            print(
                f"Confidence: "
                f"{decision['confidence']:.2f}"
            )

            print(
                f"Reason: "
                f"{decision['reason']}"
            )

            if decision.get("row_index") is not None:

                print(
                    f"Row Index: "
                    f"{decision['row_index']}"
                )

            print("-" * 60)

        print("=" * 60)

        return self.decisions


# =============================================================
# TEST
# =============================================================

if __name__ == "__main__":

    from pipelines.validation import validate_dataframe
    from pipelines.anomaly_detection import AnomalyDetectionEngine

    # Load sample data
    df = pd.read_csv(
        "data/sample_sales.csv"
    )

    # ---------------------------------------------------------
    # STEP 1: Traditional validation
    # ---------------------------------------------------------

    validation_result = validate_dataframe(df)

    # ---------------------------------------------------------
    # STEP 2: ML anomaly detection
    # ---------------------------------------------------------

    ml_engine = AnomalyDetectionEngine()

    ml_result = ml_engine.detect(df)

    # ---------------------------------------------------------
    # STEP 3: Decision engine
    # ---------------------------------------------------------

    decision_engine = HealingDecisionEngine(
        validation_result,
        ml_result
    )

    decisions = decision_engine.decide()
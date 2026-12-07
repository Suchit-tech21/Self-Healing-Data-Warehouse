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

# ---------------------------------------------------------
# IMPORTS
# ---------------------------------------------------------

from datetime import datetime

from backend.database import (
    Base,
    engine,
    SessionLocal
)

from backend.models import (
    Incident,
    HealingAction,
    QualityIssue
)

from pipelines.ingestion import ingest_csv
from pipelines.validation import validate_dataframe
from pipelines.healing import SelfHealingEngine
from pipelines.anomaly_detection import AnomalyDetectionEngine
from pipelines.root_cause import RootCauseAnalyzer
from pipelines.decision_engine import HealingDecisionEngine
from pipelines.warehouse_loader import load_to_warehouse


# ---------------------------------------------------------
# CREATE DATABASE TABLES
# ---------------------------------------------------------

Base.metadata.create_all(bind=engine)


# ---------------------------------------------------------
# SAVE QUALITY ISSUE
# ---------------------------------------------------------

def save_quality_issue(
    db,
    issue,
    batch_id
):

    quality_issue = QualityIssue(
        batch_id=batch_id,
        issue_type=issue["type"],
        column_name=issue.get("column"),
        message=issue["message"],
        severity=issue["severity"],
        status="OPEN",
        detected_at=datetime.utcnow()
    )

    db.add(
        quality_issue
    )

    return quality_issue


# ---------------------------------------------------------
# SAVE INCIDENT
# ---------------------------------------------------------

def save_incident(
    db,
    issue,
    batch_id
):

    if issue["type"] == "OUTLIERS":

        status = "MONITORING"

    else:

        status = "OPEN"

    incident = Incident(

        incident_type=issue["type"],

        severity=issue["severity"],

        source_id=None,

        pipeline_id=batch_id,

        root_cause=issue["message"],

        status=status,

        detected_at=datetime.utcnow()
    )

    db.add(
        incident
    )

    return incident


# ---------------------------------------------------------
# SAVE HEALING ACTION
# ---------------------------------------------------------

def save_healing_action(
    db,
    decision,
    incident=None
):

    if incident is None:

        return None

    action_type = decision[
        "decision"
    ]

    if action_type == "HEAL":

        status = "COMPLETED"

    elif action_type == "REVIEW":

        status = "PENDING_REVIEW"

    else:

        status = "FLAGGED"

    healing_action = HealingAction(

        incident_id=incident.id,

        action_type=action_type,

        description=decision[
            "reason"
        ],

        confidence=decision.get(
            "confidence"
        ),

        status=status,

        started_at=datetime.utcnow(),

        completed_at=(
            datetime.utcnow()
            if status == "COMPLETED"
            else None
        )
    )

    db.add(
        healing_action
    )

    if action_type == "HEAL":

        incident.status = "RESOLVED"

        incident.resolved_at = (
            datetime.utcnow()
        )

    return healing_action


# ---------------------------------------------------------
# FIND MATCHING INCIDENT
# ---------------------------------------------------------

def find_matching_incident(
    incidents,
    decision
):

    issue_type = decision.get(
        "issue_type"
    )

    for incident in incidents:

        if (
            incident.incident_type
            == issue_type
        ):

            return incident

    return None


# ---------------------------------------------------------
# RUN COMPLETE ETL PIPELINE
# ---------------------------------------------------------

def run_etl(file_path):

    print("\n")

    print("=" * 70)

    print(
        "             SELF-HEALING DATA WAREHOUSE"
    )

    print(
        "                    ETL PIPELINE"
    )

    print("=" * 70)


    db = SessionLocal()


    try:

        # =================================================
        # STEP 1 — DATA INGESTION
        # =================================================

        print(
            "\n[1/9] DATA INGESTION"
        )

        print(
            "-" * 70
        )


        df, batch_id = ingest_csv(

            file_path,

            source_name="CSV Source"

        )


        print(
            f"Batch ID : {batch_id}"
        )

        print(
            f"Records  : {len(df)}"
        )


        # =================================================
        # STEP 2 — DATA QUALITY VALIDATION
        # =================================================

        print(
            "\n[2/9] DATA QUALITY VALIDATION"
        )

        print(
            "-" * 70
        )


        validation_result = (
            validate_dataframe(df)
        )


        print(
            f"Status       : "
            f"{validation_result['status']}"
        )

        print(
            f"Quality Score: "
            f"{validation_result['quality_score']}%"
        )

        print(
            f"Errors       : "
            f"{validation_result['error_count']}"
        )

        print(
            f"Warnings     : "
            f"{validation_result['warning_count']}"
        )


        # =================================================
        # STEP 3 — INCIDENT MANAGEMENT
        # =================================================

        print(
            "\n[3/9] INCIDENT MANAGEMENT"
        )

        print(
            "-" * 70
        )


        incidents = []


        for issue in validation_result[
            "issues"
        ]:


            save_quality_issue(

                db,

                issue,

                batch_id

            )


            incident = save_incident(

                db,

                issue,

                batch_id

            )


            incidents.append(
                incident
            )


            print(

                f"Incident created: "

                f"{issue['type']} "

                f"[{issue['severity']}]"

            )


        db.commit()


        # =================================================
        # STEP 4 — ML ANOMALY DETECTION
        # =================================================

        print(
            "\n[4/9] ML ANOMALY DETECTION"
        )

        print(
            "-" * 70
        )


        ml_engine = (
            AnomalyDetectionEngine()
        )


        ml_result = (
            ml_engine.detect(df)
        )


        print(

            f"ML Status      : "

            f"{ml_result['status']}"

        )


        print(

            f"ML Anomalies   : "

            f"{ml_result['anomaly_count']}"

        )


        # =================================================
        # STEP 5 — ROOT CAUSE ANALYSIS
        # =================================================

        print(
            "\n[5/9] ROOT CAUSE ANALYSIS"
        )

        print(
            "-" * 70
        )


        root_cause_engine = (
            RootCauseAnalyzer(

                validation_result,

                ml_result

            )
        )


        root_causes = (
            root_cause_engine.analyze()
        )


        print(

            f"\nRoot cause findings: "

            f"{len(root_causes)}"

        )


        # =================================================
        # STEP 6 — HEALING DECISION ENGINE
        # =================================================

        print(
            "\n[6/9] HEALING DECISION ENGINE"
        )

        print(
            "-" * 70
        )


        decision_engine = (
            HealingDecisionEngine(

                validation_result,

                ml_result

            )
        )


        decisions = (
            decision_engine.decide()
        )


        # -------------------------------------------------
        # SAVE DECISIONS
        # -------------------------------------------------

        for decision in decisions:


            incident = (
                find_matching_incident(

                    incidents,

                    decision

                )
            )


            # ---------------------------------------------
            # ML-ONLY INCIDENT
            # ---------------------------------------------

            if (

                incident is None

                and

                decision.get(
                    "issue_type"
                ) == "ML_ANOMALY"

            ):


                incident = Incident(

                    incident_type="ML_ANOMALY",

                    severity=decision[
                        "priority"
                    ],

                    source_id=None,

                    pipeline_id=batch_id,

                    root_cause=decision[
                        "reason"
                    ],

                    status="MONITORING",

                    detected_at=datetime.utcnow()

                )


                db.add(
                    incident
                )


                db.flush()


                incidents.append(
                    incident
                )


            save_healing_action(

                db,

                decision,

                incident

            )


        db.commit()


        # =================================================
        # STEP 7 — SELF HEALING
        # =================================================

        print(
            "\n[7/9] SELF-HEALING"
        )

        print(
            "-" * 70
        )


        if (

            validation_result[
                "error_count"
            ]

            > 0

        ):


            print(
                "Data-quality errors detected."
            )


            print(
                "Starting automatic healing..."
            )


            healing_engine = (
                SelfHealingEngine(df)
            )


            healed_df, healing_actions = (
                healing_engine.heal()
            )


        else:


            print(
                "No deterministic errors."
            )


            print(
                "No automatic repair required."
            )


            healed_df = df.copy()


            healing_actions = []


        # -------------------------------------------------
        # SAVE ACTUAL HEALING ACTIONS
        # -------------------------------------------------

        print(
            "\nSaving healing actions..."
        )


        for action in healing_actions:


            action_type = action.get(

                "issue",

                "UNKNOWN"

            )


            matching_incident = None


            for incident in incidents:


                if (

                    incident.incident_type

                    == action_type

                ):


                    matching_incident = (
                        incident
                    )

                    break


            if matching_incident is None:


                matching_incident = Incident(

                    incident_type=action_type,

                    severity="MEDIUM",

                    source_id=None,

                    pipeline_id=batch_id,

                    root_cause=action.get(

                        "action",

                        "Automatic healing"

                    ),

                    status="OPEN",

                    detected_at=datetime.utcnow()

                )


                db.add(
                    matching_incident
                )


                db.flush()


                incidents.append(

                    matching_incident

                )


            if action_type in [

                "MISSING_VALUES",

                "DUPLICATES",

                "INVALID_QUANTITY"

            ]:


                action_status = (
                    "COMPLETED"
                )


            else:


                action_status = (
                    "FLAGGED"
                )


            healing_record = HealingAction(

                incident_id=(
                    matching_incident.id
                ),

                action_type=action_type,

                description=action.get(

                    "action",

                    "Automatic healing"

                ),

                confidence=(

                    0.95

                    if action_status
                    == "COMPLETED"

                    else 0.70

                ),

                status=action_status,

                started_at=datetime.utcnow(),

                completed_at=(

                    datetime.utcnow()

                    if action_status
                    == "COMPLETED"

                    else None

                )

            )


            db.add(
                healing_record
            )


            if action_status == "COMPLETED":


                matching_incident.status = (
                    "RESOLVED"
                )


                matching_incident.resolved_at = (
                    datetime.utcnow()
                )


        db.commit()


        # =================================================
        # STEP 8 — POST HEALING VALIDATION
        # =================================================

        print(
            "\n[8/9] POST-HEALING VALIDATION"
        )

        print(
            "-" * 70
        )


        final_result = (
            validate_dataframe(

                healed_df

            )
        )


        print(

            f"Final Status    : "

            f"{final_result['status']}"

        )


        print(

            f"Final Score     : "

            f"{final_result['quality_score']}%"

        )


        print(

            f"Final Records   : "

            f"{final_result['total_records']}"

        )


        print(

            f"Remaining Errors: "

            f"{final_result['error_count']}"

        )


        print(

            f"Remaining Warns : "

            f"{final_result['warning_count']}"

        )


        # =================================================
        # STEP 9 — WAREHOUSE LOADING
        # =================================================

        print(
            "\n[9/9] WAREHOUSE LOADING"
        )

        print(
            "-" * 70
        )


        from backend.models import (
            IngestionBatch
        )


        batch = (

            db.query(IngestionBatch)

            .filter(

                IngestionBatch.id

                == batch_id

            )

            .first()

        )


        if batch is None:

            raise RuntimeError(

                "Ingestion batch "
                "could not be found."

            )


        source_id = batch.source_id


        db.commit()


        warehouse_result = (

            load_to_warehouse(

                df=healed_df,

                source_id=source_id,

                batch_id=batch_id

            )

        )


        print(

            f"\nWarehouse Status : "

            f"{warehouse_result['status']}"

        )


        print(

            f"Warehouse Loaded : "

            f"{warehouse_result['loaded']}"

        )


        print(

            f"Warehouse Skipped: "

            f"{warehouse_result['skipped']}"

        )


        # =================================================
        # FINAL RESULT
        # =================================================

        print("\n")


        print(
            "=" * 70
        )


        if (

            final_result["status"]

            == "PASSED"

            and

            warehouse_result["status"]

            == "SUCCESS"

        ):


            print(

                "✓ SELF-HEALING DATA WAREHOUSE "

                "PIPELINE COMPLETED SUCCESSFULLY"

            )


        elif (

            final_result["status"]

            == "PASSED_WITH_WARNINGS"

            and

            warehouse_result["status"]

            == "SUCCESS"

        ):


            print(

                "✓ SELF-HEALING DATA WAREHOUSE "

                "COMPLETED"

            )


            print(

                "⚠ Statistical anomalies "

                "remain for review."

            )


        else:


            print(

                "✗ PIPELINE COMPLETED "

                "WITH UNRESOLVED ISSUES"

            )


        print(
            "=" * 70
        )


        return {

            "batch_id": batch_id,

            "validation": final_result,

            "root_causes": root_causes,

            "decisions": decisions,

            "warehouse": warehouse_result,

            "data": healed_df

        }


    except Exception as e:


        db.rollback()


        print("\n")


        print(
            "=" * 70
        )


        print(
            "✗ ETL PIPELINE ERROR"
        )


        print(
            "=" * 70
        )


        print(
            f"Error: {e}"
        )


        raise


    finally:


        db.close()


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":

    run_etl(
        "data/sample_sales.csv"
    )
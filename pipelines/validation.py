import pandas as pd


# ============================================================
# DATA QUALITY VALIDATION ENGINE
# ============================================================

def validate_dataframe(df):

    issues = []
    errors = []
    warnings = []

    # ========================================================
    # 1. EMPTY DATASET
    # ========================================================

    if df.empty:

        issue = {
            "type": "EMPTY_DATASET",
            "column": None,
            "message": "Dataset contains no records",
            "severity": "CRITICAL",
            "category": "ERROR"
        }

        issues.append(issue)
        errors.append(issue)

        # No need to continue checking an empty dataframe
        return {
            "status": "FAILED",
            "issue_count": len(issues),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "issues": issues,
            "errors": errors,
            "warnings": warnings
        }

    # ========================================================
    # 2. MISSING VALUES
    # ========================================================

    for column in df.columns:

        missing_count = int(
            df[column].isna().sum()
        )

        if missing_count > 0:

            issue = {
                "type": "MISSING_VALUES",
                "column": column,
                "message": (
                    f"{missing_count} missing values "
                    f"detected in column '{column}'"
                ),
                "severity": "MEDIUM",
                "category": "ERROR"
            }

            issues.append(issue)
            errors.append(issue)

    # ========================================================
    # 3. DUPLICATE RECORDS
    # ========================================================

    duplicate_count = int(
        df.duplicated().sum()
    )

    if duplicate_count > 0:

        issue = {
            "type": "DUPLICATES",
            "column": None,
            "message": (
                f"{duplicate_count} duplicate "
                f"records detected"
            ),
            "severity": "HIGH",
            "category": "ERROR"
        }

        issues.append(issue)
        errors.append(issue)

    # ========================================================
    # 4. INVALID QUANTITY
    # ========================================================

    if "quantity" in df.columns:

        numeric_quantity = pd.to_numeric(
            df["quantity"],
            errors="coerce"
        )

        # Detect values that could not be converted
        invalid_type_mask = (
            numeric_quantity.isna()
            &
            df["quantity"].notna()
        )

        invalid_type_count = int(
            invalid_type_mask.sum()
        )

        if invalid_type_count > 0:

            issue = {
                "type": "INVALID_QUANTITY_TYPE",
                "column": "quantity",
                "message": (
                    f"{invalid_type_count} quantity "
                    f"values are not numeric"
                ),
                "severity": "HIGH",
                "category": "ERROR"
            }

            issues.append(issue)
            errors.append(issue)

        # Quantity must be greater than zero
        invalid_quantity_mask = (
            numeric_quantity.notna()
            &
            (numeric_quantity <= 0)
        )

        invalid_quantity_count = int(
            invalid_quantity_mask.sum()
        )

        if invalid_quantity_count > 0:

            issue = {
                "type": "INVALID_QUANTITY",
                "column": "quantity",
                "message": (
                    f"{invalid_quantity_count} invalid "
                    f"quantity values detected "
                    f"(quantity must be greater than 0)"
                ),
                "severity": "HIGH",
                "category": "ERROR"
            }

            issues.append(issue)
            errors.append(issue)

    # ========================================================
    # 5. INVALID PRICE
    # ========================================================

    if "price" in df.columns:

        numeric_price = pd.to_numeric(
            df["price"],
            errors="coerce"
        )

        invalid_price_type_mask = (
            numeric_price.isna()
            &
            df["price"].notna()
        )

        invalid_price_type_count = int(
            invalid_price_type_mask.sum()
        )

        if invalid_price_type_count > 0:

            issue = {
                "type": "INVALID_PRICE_TYPE",
                "column": "price",
                "message": (
                    f"{invalid_price_type_count} price "
                    f"values are not numeric"
                ),
                "severity": "HIGH",
                "category": "ERROR"
            }

            issues.append(issue)
            errors.append(issue)

        invalid_price_mask = (
            numeric_price.notna()
            &
            (numeric_price < 0)
        )

        invalid_price_count = int(
            invalid_price_mask.sum()
        )

        if invalid_price_count > 0:

            issue = {
                "type": "INVALID_PRICE",
                "column": "price",
                "message": (
                    f"{invalid_price_count} negative "
                    f"price values detected"
                ),
                "severity": "HIGH",
                "category": "ERROR"
            }

            issues.append(issue)
            errors.append(issue)

    # ========================================================
    # 6. CUSTOMER ID VALIDATION
    # ========================================================

    if "customer_id" in df.columns:

        customer_ids = pd.to_numeric(
            df["customer_id"],
            errors="coerce"
        )

        invalid_customer_id_mask = (
            customer_ids.isna()
            |
            (customer_ids <= 0)
        )

        invalid_customer_id_count = int(
            invalid_customer_id_mask.sum()
        )

        if invalid_customer_id_count > 0:

            issue = {
                "type": "INVALID_CUSTOMER_ID",
                "column": "customer_id",
                "message": (
                    f"{invalid_customer_id_count} invalid "
                    f"customer IDs detected"
                ),
                "severity": "HIGH",
                "category": "ERROR"
            }

            issues.append(issue)
            errors.append(issue)

    # ========================================================
    # 7. STATISTICAL OUTLIER DETECTION
    # ========================================================

    numeric_columns = (
        df
        .select_dtypes(include=["number"])
        .columns
    )

    for column in numeric_columns:

        # IDs should not be treated as business-value outliers.
        if (
            column.lower() == "id"
            or column.lower().endswith("_id")
        ):
            continue

        values = df[column].dropna()

        # Small datasets give unreliable IQR results.
        if len(values) <= 4:
            continue

        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)

        iqr = q3 - q1

        # If all/most values are identical,
        # IQR can become zero.
        if iqr == 0:
            continue

        lower_bound = q1 - (1.5 * iqr)
        upper_bound = q3 + (1.5 * iqr)

        outlier_mask = (
            (df[column] < lower_bound)
            |
            (df[column] > upper_bound)
        )

        outlier_count = int(
            outlier_mask.sum()
        )

        if outlier_count > 0:

            issue = {
                "type": "OUTLIERS",
                "column": column,
                "message": (
                    f"{outlier_count} statistical "
                    f"outliers detected in "
                    f"column '{column}'"
                ),
                "severity": "LOW",
                "category": "WARNING"
            }

            issues.append(issue)
            warnings.append(issue)

    # ========================================================
    # 8. FINAL DATA QUALITY STATUS
    # ========================================================

    if len(errors) > 0:

        status = "FAILED"

    elif len(warnings) > 0:

        status = "PASSED_WITH_WARNINGS"

    else:

        status = "PASSED"

    # ========================================================
    # 9. QUALITY SCORE
    # ========================================================

    total_rows = len(df)

    error_penalty = len(errors) * 15
    warning_penalty = len(warnings) * 5

    quality_score = (
        100
        - error_penalty
        - warning_penalty
    )

    quality_score = max(
        0,
        min(100, quality_score)
    )

    # ========================================================
    # RESULT
    # ========================================================

    return {

        "status": status,

        "quality_score": quality_score,

        "total_records": total_rows,

        "issue_count": len(issues),

        "error_count": len(errors),

        "warning_count": len(warnings),

        "issues": issues,

        "errors": errors,

        "warnings": warnings
    }


# ============================================================
# STANDALONE TEST
# ============================================================

if __name__ == "__main__":

    df = pd.read_csv(
        "data/sample_sales.csv"
    )

    result = validate_dataframe(df)

    print("\n")
    print("=" * 55)
    print("           DATA QUALITY REPORT")
    print("=" * 55)

    print(
        f"Status        : {result['status']}"
    )

    print(
        f"Quality Score : {result['quality_score']}%"
    )

    print(
        f"Records       : {result['total_records']}"
    )

    print(
        f"Total Issues  : {result['issue_count']}"
    )

    print(
        f"Errors        : {result['error_count']}"
    )

    print(
        f"Warnings      : {result['warning_count']}"
    )

    print("\nDetected Issues")
    print("-" * 55)

    if not result["issues"]:

        print(
            "No data-quality problems detected."
        )

    else:

        for issue in result["issues"]:

            print(
                f"\n[{issue['category']}]"
                f"[{issue['severity']}] "
                f"{issue['type']}"
            )

            if issue["column"]:

                print(
                    f"Column  : {issue['column']}"
                )

            print(
                f"Message : {issue['message']}"
            )

    print("\n" + "=" * 55)
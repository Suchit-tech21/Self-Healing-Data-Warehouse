import pandas as pd
import numpy as np


# ============================================================
# SELF-HEALING ENGINE
# ============================================================

class SelfHealingEngine:

    def __init__(self, dataframe):

        self.df = dataframe.copy()

        self.actions = []

    # ========================================================
    # 1. HEAL MISSING VALUES
    # ========================================================

    def heal_missing_values(self):

        for column in self.df.columns:

            missing_count = self.df[column].isna().sum()

            if missing_count == 0:
                continue

            # Numeric column → median
            if pd.api.types.is_numeric_dtype(
                self.df[column]
            ):

                replacement = self.df[column].median()

                self.df[column] = (
                    self.df[column]
                    .fillna(replacement)
                )

                strategy = (
                    f"Filled {missing_count} "
                    f"missing values using median "
                    f"({replacement})"
                )

            # Text column → mode
            else:

                mode_values = self.df[column].mode()

                if len(mode_values) > 0:

                    replacement = mode_values.iloc[0]

                else:

                    replacement = "UNKNOWN"

                self.df[column] = (
                    self.df[column]
                    .fillna(replacement)
                )

                strategy = (
                    f"Filled {missing_count} "
                    f"missing values using mode "
                    f"('{replacement}')"
                )

            self.actions.append({
                "issue": "MISSING_VALUES",
                "column": column,
                "action": strategy,
                "status": "HEALED"
            })

    # ========================================================
    # 2. REMOVE DUPLICATES
    # ========================================================

    def heal_duplicates(self):

        duplicate_count = self.df.duplicated().sum()

        if duplicate_count == 0:
            return

        self.df = (
            self.df
            .drop_duplicates()
            .reset_index(drop=True)
        )

        self.actions.append({
            "issue": "DUPLICATES",
            "column": None,
            "action": (
                f"Removed {duplicate_count} "
                f"duplicate records"
            ),
            "status": "HEALED"
        })

    # ========================================================
    # 3. FIX INVALID QUANTITIES
    # ========================================================

    def heal_invalid_quantities(self):

        if "quantity" not in self.df.columns:
            return

        invalid = (
            pd.to_numeric(
                self.df["quantity"],
                errors="coerce"
            ) <= 0
        )

        invalid_count = invalid.sum()

        if invalid_count == 0:
            return

        valid_values = self.df.loc[
            ~invalid,
            "quantity"
        ]

        if len(valid_values) == 0:
            return

        replacement = int(
            valid_values.median()
        )

        self.df.loc[
            invalid,
            "quantity"
        ] = replacement

        self.actions.append({
            "issue": "INVALID_QUANTITY",
            "column": "quantity",
            "action": (
                f"Replaced {invalid_count} "
                f"invalid quantity values "
                f"with median {replacement}"
            ),
            "status": "HEALED"
        })

    # ========================================================
    # 4. DETECT EXTREME OUTLIERS
    # ========================================================

    def analyze_outliers(self):

        numeric_columns = (
            self.df
            .select_dtypes(
                include=["number"]
            )
            .columns
        )

        for column in numeric_columns:

            values = self.df[column].dropna()

            if len(values) < 5:
                continue

            q1 = values.quantile(0.25)
            q3 = values.quantile(0.75)

            iqr = q3 - q1

            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr

            outlier_mask = (
                (self.df[column] < lower) |
                (self.df[column] > upper)
            )

            count = outlier_mask.sum()

            if count > 0:

                # We DO NOT automatically delete
                # statistical outliers.

                self.actions.append({
                    "issue": "OUTLIERS",
                    "column": column,
                    "action": (
                        f"Detected {count} "
                        f"statistical outliers. "
                        f"Values preserved for "
                        f"business review."
                    ),
                    "status": "FLAGGED"
                })

    # ========================================================
    # RUN COMPLETE HEALING
    # ========================================================

    def heal(self):

        print("\n")
        print("=" * 50)
        print("        SELF-HEALING ENGINE")
        print("=" * 50)

        print("\n[1] Healing missing values...")

        self.heal_missing_values()

        print("[2] Removing duplicate records...")

        self.heal_duplicates()

        print("[3] Checking invalid quantities...")

        self.heal_invalid_quantities()

        print("[4] Analyzing statistical outliers...")

        self.analyze_outliers()

        print("\n==========================================")
        print("          HEALING ACTIONS")
        print("==========================================")

        for action in self.actions:

            print(
                f"\n[{action['status']}] "
                f"{action['issue']}"
            )

            if action["column"]:

                print(
                    f"Column: "
                    f"{action['column']}"
                )

            print(
                f"Action: "
                f"{action['action']}"
            )

        print("\n==========================================")

        print(
            f"Total Actions: "
            f"{len(self.actions)}"
        )

        print("==========================================\n")

        return self.df, self.actions


# ============================================================
# TESTING
# ============================================================

if __name__ == "__main__":

    df = pd.read_csv(
        "data/sample_sales.csv"
    )

    print("\nBEFORE HEALING")
    print("-----------------------------")
    print(df)

    engine = SelfHealingEngine(df)

    healed_df, actions = engine.heal()

    print("\nAFTER HEALING")
    print("-----------------------------")
    print(healed_df)
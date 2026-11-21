
import pandas as pd

from Modules.data_loader import REQUIRED_COLUMNS


VALID_STATUSES = {
    "Operational",
    "Degraded",
    "Offline",
    "Unknown",
}

VALID_SECTORS = {
    "Electricity",
    "Water",
    "Telecommunications",
}


def validate_facilities(df):
    """
    Validate the ARES facility register.

    Returns:
        report: Dictionary containing validation results.
        issues: DataFrame containing individual problems.

    This function does not modify the original DataFrame.
    """

    data = df.copy()
    issues = []

    def add_issue(row_number, facility_id, issue, severity):
        issues.append({
            "row": row_number,
            "facility_id": facility_id,
            "issue": issue,
            "severity": severity,
        })

    # 1. Required columns
    missing_columns = [
        column for column in REQUIRED_COLUMNS
        if column not in data.columns
    ]

    if missing_columns:
        return {
            "valid": False,
            "total_records": len(data),
            "total_issues": len(missing_columns),
            "error_count": len(missing_columns),
            "warning_count": 0,
            "missing_columns": missing_columns,
        }, pd.DataFrame()

    # 2. Missing values and field checks
    for index, row in data.iterrows():

        row_number = index + 2
        facility_id = row.get("facility_id", "Unknown")

        for column in [
            "facility_id",
            "facility_name",
            "sector",
            "facility_type",
            "parish",
        ]:
            value = row.get(column)

            if pd.isna(value) or str(value).strip() == "":
                add_issue(
                    row_number,
                    facility_id,
                    f"Missing required value: {column}",
                    "Error",
                )

        # 3. Sector validation
        sector = row.get("sector")

        if pd.notna(sector) and str(sector).strip() not in VALID_SECTORS:
            add_issue(
                row_number,
                facility_id,
                f"Unrecognised sector: {sector}",
                "Warning",
            )

        # 4. Operational status validation
        status = row.get("operational_status")

        if pd.notna(status) and str(status).strip() not in VALID_STATUSES:
            add_issue(
                row_number,
                facility_id,
                f"Unrecognised operational status: {status}",
                "Warning",
            )

        # 5. Coordinate validation
        latitude = pd.to_numeric(
            pd.Series([row.get("latitude")]),
            errors="coerce",
        ).iloc[0]

        longitude = pd.to_numeric(
            pd.Series([row.get("longitude")]),
            errors="coerce",
        ).iloc[0]

        if pd.isna(latitude) or pd.isna(longitude):
            add_issue(
                row_number,
                facility_id,
                "Missing or invalid coordinates",
                "Error",
            )
        else:
            if not -90 <= latitude <= 90:
                add_issue(
                    row_number,
                    facility_id,
                    f"Invalid latitude: {latitude}",
                    "Error",
                )

            if not -180 <= longitude <= 180:
                add_issue(
                    row_number,
                    facility_id,
                    f"Invalid longitude: {longitude}",
                    "Error",
                )

            # Approximate geographic bounds around Jamaica.
            if (
                -19 <= latitude <= 19
                and -83 <= longitude <= -74
                and not (
                    17.5 <= latitude <= 18.6
                    and -78.5 <= longitude <= -76.0
                )
            ):
                add_issue(
                    row_number,
                    facility_id,
                    "Coordinates appear outside Jamaica",
                    "Warning",
                )

        # 6. Source and verification checks
        for column in [
            "source_reference",
            "coordinate_confidence",
        ]:
            value = row.get(column)

            if pd.isna(value) or str(value).strip() == "":
                add_issue(
                    row_number,
                    facility_id,
                    f"Missing data provenance: {column}",
                    "Warning",
                )

    # 7. Duplicate facility IDs
    duplicate_ids = data[
        data["facility_id"].duplicated(keep=False)
    ]

    for index, row in duplicate_ids.iterrows():
        add_issue(
            index + 2,
            row["facility_id"],
            "Duplicate facility ID",
            "Error",
        )

    # 8. Duplicate coordinates
    coordinate_data = data.copy()

    coordinate_data["latitude"] = pd.to_numeric(
        coordinate_data["latitude"],
        errors="coerce",
    )

    coordinate_data["longitude"] = pd.to_numeric(
        coordinate_data["longitude"],
        errors="coerce",
    )

    valid_coordinates = coordinate_data.dropna(
        subset=["latitude", "longitude"]
    )

    duplicate_coordinates = valid_coordinates[
        valid_coordinates.duplicated(
            subset=["latitude", "longitude"],
            keep=False,
        )
    ]

    for index, row in duplicate_coordinates.iterrows():
        add_issue(
            index + 2,
            row["facility_id"],
            "Duplicate coordinates shared with another record",
            "Warning",
        )

    # 9. Build report
    issues_df = pd.DataFrame(issues)

    error_count = (
        len(issues_df[issues_df["severity"] == "Error"])
        if not issues_df.empty else 0
    )

    warning_count = (
        len(issues_df[issues_df["severity"] == "Warning"])
        if not issues_df.empty else 0
    )

    report = {
        "valid": error_count == 0,
        "total_records": len(data),
        "total_issues": len(issues_df),
        "error_count": error_count,
        "warning_count": warning_count,
        "missing_columns": [],
    }

    return report, issues_df

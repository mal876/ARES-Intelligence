
from modules.data_loader import load_facilities # type: ignore


def validate_facilities():

    df = load_facilities()
    issues = []

   
    required = [
        "facility_id",
        "facility_name",
        "sector",
        "facility_type",
        "parish",
        "latitude",
        "longitude"
    ]

    for column in required:
        missing = df[column].isna() | (
            df[column].astype(str).str.strip() == ""
        )

        if missing.any():
            issues.append(
                f"{column}: {missing.sum()} missing values"
            )

  
    duplicates = df["facility_id"].duplicated(keep=False)

    if duplicates.any():
        issues.append(
            f"Duplicate facility IDs: "
            f"{df.loc[duplicates, 'facility_id'].tolist()}"
        )

  
    duplicate_names = df["facility_name"].duplicated(
        keep=False
    )

    if duplicate_names.any():
        issues.append(
            "Duplicate facility names: "
            f"{df.loc[duplicate_names, 'facility_name'].tolist()}"
        )

    
    invalid_coordinates = (
        ~df["latitude"].between(17.0, 19.0)
        | ~df["longitude"].between(-79.0, -76.0)
    )

    if invalid_coordinates.any():
        issues.append(
            "Coordinates outside broad Jamaica bounds: "
            f"{df.loc[invalid_coordinates, 'facility_id'].tolist()}"
        )

 
    valid_sectors = {
        "Electricity",
        "Water",
        "Telecommunications"
    }

    invalid_sectors = ~df["sector"].isin(valid_sectors)

    if invalid_sectors.any():
        issues.append(
            "Invalid sectors: "
            f"{df.loc[invalid_sectors, 'facility_id'].tolist()}"
        )

    valid_statuses = {
        "Operational",
        "Degraded",
        "Offline",
        "Unknown"
    }

    invalid_statuses = ~df["operational_status"].isin(
        valid_statuses
    )

    if invalid_statuses.any():
        issues.append(
            "Invalid operational statuses: "
            f"{df.loc[invalid_statuses, 'facility_id'].tolist()}"
        )

    return df, issues


if __name__ == "__main__":

    facilities, issues = validate_facilities()

    print("\nARES FACILITY REGISTER VALIDATION")
    print("=" * 40)

    print(f"Total records: {len(facilities)}")

    print("\nSector breakdown:")
    print(facilities["sector"].value_counts().to_string())

    print("\nParish breakdown:")
    print(facilities["parish"].value_counts().to_string())

    print("\nOperational status breakdown:")
    print(
        facilities["operational_status"]
        .value_counts()
        .to_string()
    )

    print("\nValidation results:")

    if issues:
        for issue in issues:
            print(f"[WARNING] {issue}")
    else:
        print("[PASS] No structural validation issues found.")

    print(
        "\nNote: Passing these checks does not independently "
        "verify facility identities or locations."
    )

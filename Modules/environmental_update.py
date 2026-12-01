
from datetime import datetime, timezone, timedelta

import pandas as pd

from Modules.data_loader import load_facilities
from Modules.environmental_store import load_environmental_data
from Modules.environmental_service import update_environmental_database


def identify_facilities_to_update(facilities, environmental_data, max_age_hours=24):
    """
    Identify facilities that have missing or stale environmental records.
    """

    if environmental_data.empty:
        return facilities.copy(), []

    data = environmental_data.copy()

    data["retrieved_at_utc"] = pd.to_datetime(
        data["retrieved_at_utc"],
        utc=True,
        errors="coerce"
    )

    latest_retrieval = (
        data.groupby("facility_id")["retrieved_at_utc"]
        .max()
        .to_dict()
    )

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max_age_hours)

    facilities_to_update = []
    skipped_facilities = []

    for _, facility in facilities.iterrows():
        facility_id = facility["facility_id"]
        last_retrieval = latest_retrieval.get(facility_id)

        if last_retrieval is None or pd.isna(last_retrieval):
            facilities_to_update.append(facility_id)

        elif last_retrieval.to_pydatetime() < cutoff:
            facilities_to_update.append(facility_id)

        else:
            skipped_facilities.append(facility_id)

    update_df = facilities[
        facilities["facility_id"].isin(facilities_to_update)
    ].copy()

    return update_df, skipped_facilities


def run_environmental_update(max_age_hours=24, lookback_days=14):
    """
    Refresh missing or stale environmental data.
    """

    facilities = load_facilities()
    environmental_data = load_environmental_data()

    update_df, skipped_facilities = identify_facilities_to_update(
        facilities,
        environmental_data,
        max_age_hours
    )

    if update_df.empty:
        return {
            "total_facilities": len(facilities),
            "updated_facilities": 0,
            "skipped_facilities": len(skipped_facilities),
            "failed_facilities": 0,
            "failures": []
        }

    summary, new_data, failures = update_environmental_database(
        update_df,
        lookback_days=lookback_days
    )

    return {
        "total_facilities": len(facilities),
        "updated_facilities": (
            int(new_data["facility_id"].nunique())
            if new_data is not None and not new_data.empty
            else 0
        ),
        "records_saved": summary.get("records_saved", 0),
        "skipped_facilities": len(skipped_facilities),
        "failed_facilities": len(failures),
        "failures": failures
    }


if __name__ == "__main__":
    result = run_environmental_update()

    print("\nARES ENVIRONMENTAL UPDATE")
    print("------------------------")
    print("Total facilities:", result["total_facilities"])
    print("Updated:", result["updated_facilities"])
    print("Skipped:", result["skipped_facilities"])
    print("Failed:", result["failed_facilities"])

    if result["failures"]:
        print("\nFAILURES:")
        print(result["failures"])
    else:
        print("\nNo failures reported.")

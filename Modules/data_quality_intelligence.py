
from pathlib import Path
import sqlite3


DB_PATH = Path("Data/processed/ares_environmental.db")
MAX_RECORDS_TO_DISPLAY = 10

# Fields checked by the audit.
# Blank and NULL values are incomplete. Values in "invalid_values"
# are also treated as incomplete (for example, "Unknown").
AUDIT_RULES = [
    {
        "table": "master_assets",
        "column": "last_verified",
        "issue": "Asset verification date is missing",
        "severity": "High",
        "action": "Verify the facility record and enter the date it was last checked.",
    },
    {
        "table": "master_assets",
        "column": "operational_status_source",
        "issue": "Operational status source is missing",
        "severity": "High",
        "action": "Identify and record the source used to establish operational status.",
    },
    {
        "table": "facility_drainage",
        "column": "drainage_condition",
        "issue": "Drainage condition has not been assessed",
        "severity": "High",
        "invalid_values": ["Unknown", "Not Assessed", "Not assessed"],
        "action": "Conduct a drainage assessment and record the observed condition.",
    },
    {
        "table": "facility_drainage",
        "column": "drainage_source",
        "issue": "Drainage assessment source is missing",
        "severity": "Medium",
        "action": "Record the source of the drainage assessment.",
    },
    {
        "table": "facility_drainage",
        "column": "drainage_confidence",
        "issue": "Drainage assessment confidence is missing",
        "severity": "Medium",
        "action": "Assign a confidence level supported by the available evidence.",
    },
    {
        "table": "facility_drainage",
        "column": "assessed_at_utc",
        "issue": "Drainage assessment date is missing",
        "severity": "Medium",
        "action": "Record when the drainage assessment was conducted.",
    },
    {
        "table": "operational_status_evidence",
        "column": "source_url",
        "issue": "Operational evidence source URL is missing",
        "severity": "High",
        "action": "Add a verifiable URL or reference to the original evidence.",
    },
    {
        "table": "operational_status_evidence",
        "column": "evidence_date",
        "issue": "Operational evidence date is missing",
        "severity": "High",
        "action": "Record the date associated with the evidence.",
    },
    {
        "table": "operational_status_proposals",
        "column": "evidence_date",
        "issue": "Proposal evidence date is missing",
        "severity": "High",
        "action": "Add the date of the evidence supporting the proposal.",
    },
    {
        "table": "operational_status_review_queue",
        "column": "current_status_source",
        "issue": "Current operational status source is missing",
        "severity": "Medium",
        "action": "Record the source supporting the facility's current status.",
    },
    {
        "table": "operational_status_review_queue",
        "column": "source_comparison_notes",
        "issue": "Source comparison notes are missing",
        "severity": "Medium",
        "action": "Document how the available sources were compared.",
    },
    {
        "table": "historical_damage",
        "column": "parish",
        "issue": "Historical damage parish is missing",
        "severity": "Medium",
        "action": "Establish the correct parish from the original historical source.",
    },
    {
        "table": "historical_damage",
        "column": "facility_name",
        "issue": "Historical damage facility name is missing",
        "severity": "Medium",
        "action": "Identify the affected facility if the source supports facility-level attribution.",
    },
    {
        "table": "historical_damage",
        "column": "source_page",
        "issue": "Historical damage source page is missing",
        "severity": "Medium",
        "action": "Record the source page or document reference.",
    },
    {
        "table": "historical_events",
        "column": "primary_source",
        "issue": "Historical event primary source is missing",
        "severity": "Medium",
        "action": "Identify and record the primary source for the event.",
    },
    {
        "table": "historical_events",
        "column": "source_url",
        "issue": "Historical event source URL is missing",
        "severity": "Medium",
        "action": "Add a link or reference to the original source.",
    },
    {
        "table": "historical_events",
        "column": "event_date",
        "issue": "Historical event date is missing",
        "severity": "Medium",
        "action": "Verify and record the event date from a reliable source.",
    },
    {
        "table": "historical_events",
        "column": "report_status",
        "issue": "Historical event report has not been reviewed",
        "severity": "Medium",
        "invalid_values": ["Not reviewed"],
        "action": "Review the available report and update its review status.",
    },
]


SEVERITY_ORDER = {
    "High": 1,
    "Medium": 2,
    "Low": 3,
    "Info": 4,
}


def quote_identifier(identifier):
    """Safely quote a SQLite table or column identifier."""
    return '"' + str(identifier).replace('"', '""') + '"'


def connect_read_only(db_path):
    """Open the database in read-only mode."""
    absolute_path = db_path.resolve()

    if not absolute_path.exists():
        raise FileNotFoundError(
            f"Database not found: {absolute_path}"
        )

    uri = absolute_path.as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def get_tables(connection):
    cursor = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        """
    )
    return {row[0] for row in cursor.fetchall()}


def get_columns(connection, table):
    cursor = connection.execute(
        f"PRAGMA table_info({quote_identifier(table)})"
    )
    return {row[1] for row in cursor.fetchall()}


def get_rows(connection, table):
    cursor = connection.execute(
        f"SELECT * FROM {quote_identifier(table)}"
    )
    columns = [item[0] for item in cursor.description]
    return [
        dict(zip(columns, row))
        for row in cursor.fetchall()
    ]


def is_missing(value):
    """Treat NULL, empty strings and whitespace as missing."""
    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def is_invalid(value, invalid_values):
    if is_missing(value):
        return False

    return str(value).strip().casefold() in {
        str(item).strip().casefold()
        for item in invalid_values
    }


def choose_record_identifiers(row):
    """
    Select useful identifiers from whichever columns exist.
    This avoids assuming every table uses the same ID column.
    """
    preferred = [
        "ares_asset_id",
        "facility_id",
        "asset_id",
        "evidence_id",
        "proposal_id",
        "review_id",
        "queue_id",
        "record_id",
        "event_id",
        "id",
    ]

    context = [
        "facility_name",
        "event_name",
        "event_year",
        "parish",
        "source_name",
    ]

    result = {}

    for column in preferred + context:
        if column in row and not is_missing(row[column]):
            result[column] = row[column]

    return result


def audit_database():
    findings = []
    table_completeness = {}
    total_checked = 0
    total_complete = 0

    connection = connect_read_only(DB_PATH)

    try:
        tables = get_tables(connection)

        for rule in AUDIT_RULES:
            table = rule["table"]
            column = rule["column"]

            if table not in tables:
                continue

            columns = get_columns(connection, table)

            if column not in columns:
                continue

            rows = get_rows(connection, table)
            invalid_values = rule.get("invalid_values", [])

            affected_records = []

            for row in rows:
                value = row.get(column)

                missing = is_missing(value)
                invalid = is_invalid(value, invalid_values)

                if missing or invalid:
                    affected_records.append(
                        {
                            "identifiers": choose_record_identifiers(row),
                            "value": value,
                            "reason": (
                                "Missing value" if missing
                                else f"Unacceptable value: {value}"
                            ),
                        }
                    )

            checked = len(rows)
            incomplete = len(affected_records)
            complete = checked - incomplete

            total_checked += checked
            total_complete += complete

            if table not in table_completeness:
                table_completeness[table] = {
                    "checked_cells": 0,
                    "complete_cells": 0,
                }

            table_completeness[table]["checked_cells"] += checked
            table_completeness[table]["complete_cells"] += complete

            if incomplete:
                findings.append(
                    {
                        "table": table,
                        "column": column,
                        "issue": rule["issue"],
                        "severity": rule["severity"],
                        "affected_count": incomplete,
                        "action": rule["action"],
                        "records": affected_records,
                    }
                )

        # An empty evidence table is a table-level issue, not a
        # fabricated affected-record count.
        if "drainage_evidence" in tables:
            drainage_rows = connection.execute(
                "SELECT COUNT(*) FROM drainage_evidence"
            ).fetchone()[0]

            if drainage_rows == 0:
                findings.append(
                    {
                        "table": "drainage_evidence",
                        "column": "(table)",
                        "issue": "No drainage evidence records exist",
                        "severity": "High",
                        "affected_count": 0,
                        "action": (
                            "Populate the evidence table with traceable "
                            "drainage assessment records."
                        ),
                        "records": [],
                        "table_level": True,
                    }
                )

    finally:
        connection.close()

    findings.sort(
        key=lambda item: (
            SEVERITY_ORDER.get(item["severity"], 99),
            -item["affected_count"],
            item["table"],
            item["column"],
        )
    )

    overall_completeness = (
        (total_complete / total_checked) * 100
        if total_checked else 0
    )

    for table, values in table_completeness.items():
        checked = values["checked_cells"]
        complete = values["complete_cells"]

        values["completeness_percent"] = (
            (complete / checked) * 100 if checked else 0
        )

    return {
        "findings": findings,
        "table_completeness": table_completeness,
        "overall_completeness": overall_completeness,
        "total_checked": total_checked,
        "total_complete": total_complete,
    }


def print_report(report):
    findings = report["findings"]

    high = sum(
        item["severity"] == "High" for item in findings
    )
    medium = sum(
        item["severity"] == "Medium" for item in findings
    )
    low = sum(
        item["severity"] == "Low" for item in findings
    )

    print("\nARES DATA QUALITY INTELLIGENCE")
    print("=" * 72)
    print("Rule-based evidence audit | Read-only")
    print()

    print(f"Finding categories: {len(findings)}")
    print(f"High priority:      {high}")
    print(f"Medium priority:    {medium}")
    print(f"Low priority:       {low}")
    print()

    print(
        "Audited-field completeness: "
        f"{report['overall_completeness']:.1f}%"
    )
    print(
        f"Complete checked values: "
        f"{report['total_complete']} / {report['total_checked']}"
    )
    print(
        "Note: This percentage covers configured audit fields only. "
        "It is not an overall platform-quality or hazard-risk score."
    )

    print("\nTABLE COMPLETENESS")
    print("-" * 72)

    for table, values in sorted(
        report["table_completeness"].items()
    ):
        print(
            f"{table}: "
            f"{values['completeness_percent']:.1f}% "
            f"({values['complete_cells']}/"
            f"{values['checked_cells']} checked values complete)"
        )

    print("\nFINDINGS AND AFFECTED RECORDS")
    print("=" * 72)

    for number, finding in enumerate(findings, start=1):
        print(
            f"\n{number}. [{finding['severity']}] "
            f"{finding['table']}.{finding['column']}"
        )
        print(f"   Issue: {finding['issue']}")

        if finding.get("table_level"):
            print("   Affected records: None (table is empty)")
        else:
            print(
                f"   Affected records: {finding['affected_count']}"
            )

            for record in finding["records"][:MAX_RECORDS_TO_DISPLAY]:
                identifiers = record["identifiers"]

                if identifiers:
                    reference = ", ".join(
                        f"{key}={value}"
                        for key, value in identifiers.items()
                    )
                else:
                    reference = (
                        "No recognised record identifier; "
                        "inspect the source row"
                    )

                print(f"      - {reference}")
                print(f"        Reason: {record['reason']}")

            remaining = (
                finding["affected_count"]
                - MAX_RECORDS_TO_DISPLAY
            )

            if remaining > 0:
                print(
                    f"      ... and {remaining} more affected records"
                )

        print(f"   Recommended action: {finding['action']}")

    print("\nPRIORITIZED REMEDIATION LIST")
    print("=" * 72)

    for number, finding in enumerate(findings, start=1):
        print(
            f"{number}. [{finding['severity']}] "
            f"{finding['table']}.{finding['column']} "
            f"— {finding['action']}"
        )

    print("\nAUDIT COMPLETE")
    print("No database records were modified.")
    print("=" * 72)


if __name__ == "__main__":
    try:
        results = audit_database()
        print_report(results)
    except Exception as error:
        print("\nDATA QUALITY AUDIT FAILED")
        print(f"Reason: {error}")
        raise


from Modules.risk_engine import assess_integrated_risk
from Modules.alert_engine import generate_alerts
from Modules.alert_management import (
    sync_generated_alerts,
    get_managed_alerts,
)

print("\nARES ALERT MANAGEMENT TEST")
print("--------------------------")

# Generate current ARES alerts
assessments = assess_integrated_risk()
alerts = generate_alerts(assessments)

print("Generated alerts:", len(alerts))

# Save new alerts into persistent management
new_records = sync_generated_alerts(alerts)

print("New managed records:", new_records)

# Retrieve all managed alerts
managed = get_managed_alerts()

print("Total managed records:", len(managed))

# Display management status
statuses = {}

for alert in managed:
    status = alert["status"]
    statuses[status] = statuses.get(status, 0) + 1

print("\nMANAGEMENT STATUS:")
for status, count in statuses.items():
    print(f"{status}: {count}")

print("\nARES ALERT MANAGEMENT TEST COMPLETE")

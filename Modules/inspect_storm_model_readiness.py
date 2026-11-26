
import sqlite3
from pathlib import Path

DB = Path("Data/processed/ares_environmental.db")


def inspect(connection, table, columns):
    print(f"\n{'=' * 65}")
    print(f"{table}")
    print("=" * 65)

    for column in columns:
        result = connection.execute(
            f'SELECT COUNT("{column}") FROM "{table}" '
            f'WHERE "{column}" IS NOT NULL'
        ).fetchone()[0]

        total = connection.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]

        print(f"{column}: {result}/{total} populated")

    date_column = (
        "observation_time_utc"
        if table == "storm_track_points"
        else "date"
    )

    if date_column in columns:
        dates = connection.execute(
            f'SELECT MIN("{date_column}"), MAX("{date_column}") '
            f'FROM "{table}"'
        ).fetchone()

        print(f"Date range: {dates[0]} to {dates[1]}")


def main():
    if not DB.exists():
        print(f"Database not found: {DB}")
        return

    connection = sqlite3.connect(
        f"file:{DB.resolve().as_posix()}?mode=ro",
        uri=True
    )

    try:
        inspect(
            connection,
            "storm_track_points",
            [
                "storm_id",
                "observation_time_utc",
                "latitude",
                "longitude",
                "maximum_sustained_wind_kt",
                "movement_speed_kt",
                "movement_direction_degrees",
            ],
        )

        inspect(
            connection,
            "environmental_observations",
            [
                "facility_id",
                "date",
                "latitude",
                "longitude",
                "wind_speed_m_s",
                "precipitation_mm_day",
                "temperature_c",
            ],
        )

        print("\nSTORM TRACK COUNTS")
        print("-" * 65)

        results = connection.execute("""
            SELECT storm_id, COUNT(*) AS points
            FROM storm_track_points
            GROUP BY storm_id
            ORDER BY points DESC
            LIMIT 10
        """).fetchall()

        for storm_id, points in results:
            print(f"{storm_id}: {points} points")

    finally:
        connection.close()


if __name__ == "__main__":
    main()

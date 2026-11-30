from pathlib import Path
import pandas as pd

path = Path("Data/processed/ares_historical_storm_features.csv")

df = pd.read_csv(path)

print("\nCOLUMNS:")
print(df.columns.tolist())

print("\nFIRST 10 RECORDS:")
print(df.head(10).to_string(index=False))

print("\nROW COUNT:")
print(len(df))

print("\nDUPLICATE FACILITY IDs:")
print(df.iloc[:, 0].duplicated().sum())
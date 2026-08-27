# find closest census stations
import pandas as pd

locations_path = ROOT_DATA + "/ALL_CENSUS_STATIONS.tsv"
aadt_path = ROOT_DATA + '/418000244_D4/401318/aadt/aadt_text.csv'

# Read TSV
locations_df = pd.read_csv(locations_path, sep="\t").astype(str)

# Rename TSV columns to match script expectations
locations_df = locations_df.rename(columns={
    "CA PM": "state_pm",
    "Fwy": "fwy_raw",
    "District": "dist_id",
    "ID": "segment_id",
    "Name": "name"
})

# Extract numeric freeway ID from TSV (e.g. 'SR1' -> '1', 'I-5' -> '5')
locations_df["fwy_id"] = locations_df["fwy_raw"].str.replace(r'[^0-9]', '', regex=True)

# Clean postmile: extract numeric portion
locations_df["pm_num"] = locations_df["state_pm"].str.replace(r'[A-Za-z]', '', regex=True)

# Read AADT text CSV
aadt_df = pd.read_csv(aadt_path, sep="\t").astype(str)

fwy = aadt_df.iloc[1]["Fwy"]  # e.g., 'I-5-N' or 'S5-N' or 'I5-N'
fwy_clean = fwy[1:] if fwy.startswith(('I', 'S', 'U')) else fwy
fwy_id, fwy_dir = fwy_clean.split("-")
# Ensure fwy_id is purely numeric for clean matching
fwy_id_num = "".join(filter(str.isdigit, fwy_id))

dist_id = aadt_df.iloc[1]["VDS"][0]

# Standardize dist_id e.g. "12.0" -> "12"
locations_df["dist_id"] = (
    pd.to_numeric(locations_df["dist_id"], errors='coerce')
    .fillna(0)
    .astype(int)
    .astype(str)
)

ca_pm = aadt_df.iloc[1]["CA PM"]

# Filter matching locations (matching freeway ID and district)
# Note: If the TSV does not contain a direction column, direction filter is omitted or matched on name if available
filtered_locations = locations_df[
    (locations_df["fwy_id"] == fwy_id_num)
    & ((locations_df["dist_id"] == dist_id) | (locations_df["dist_id"] == "0"))
    & ((locations_df["Type"] == "Mainline"))
].copy()

# Calculate postmile difference
filtered_locations["pm_diff"] = filtered_locations["pm_num"].astype(float) - float(ca_pm)
filtered_locations = filtered_locations.drop_duplicates(subset=["segment_id"])
filtered_locations = filtered_locations.sort_values(by=["pm_diff"], key=abs)

print("Five closest census stations: ")
print(filtered_locations[["segment_id", "fwy_raw", "state_pm", "dist_id", "pm_diff", "name"]].head(5))

# Print Results
print("\n\nRESULTS")
print("-------------------------------------")

station_ids_str = " ".join(filtered_locations.head(5)["segment_id"].astype(str))
dates_str = "\n".join(aadt_df["Starting Month"].astype(str))

print(f"""Five closest census station IDs:
{station_ids_str}

District: {dist_id}

Dates:
{dates_str}
""")

print(filtered_locations.head(5))
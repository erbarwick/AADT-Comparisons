import os
import pandas as pd
import re

CENSUS_ROOT = '../data/CT_CENSUS_AADT'
CENSUS_PM_CANDIDATES = ['PM', 'POSTMILE', 'POST MILE', 'POSTMILE (MI)', 'POSTMILE(MI)']

def normalize_col_name(name):
    if name is None or pd.isna(name):
        return ""
    if not isinstance(name, str):
        name = str(name)
    s = re.sub(r'[\s_\-]+', ' ', name)
    return s.strip().upper()

def process_census_dataframe(df_raw):
    print("  -- process_census_dataframe called")
    print(f"  -- df_raw shape: {df_raw.shape}")
    header_row_idx = None
    for i in range(min(len(df_raw), 20)):
        row_vals = [normalize_col_name(v) for v in df_raw.iloc[i].tolist()]
        # Print row_vals for debugging
        if i < 3:
            print(f"    -- Row {i} normalized: {row_vals}")
        if any(m in row_vals for m in CENSUS_PM_CANDIDATES):
            header_row_idx = i
            print(f"    -- Found header row at index {i}!")
            break
    if header_row_idx is not None:
        cols = [normalize_col_name(c) for c in df_raw.iloc[header_row_idx].tolist()]
        cols = [c if c else f'COL_{idx}' for idx, c in enumerate(cols)]
        df_clean = df_raw.iloc[header_row_idx + 1:].copy()
        df_clean.columns = cols
        df_clean = df_clean.reset_index(drop=True)
        return df_clean
    else:
        print("    -- No header row found in first 20 rows.")
        if df_raw.shape[1] >= 14:
            print("    -- Shape is >= 14 columns, assigning standard columns!")
            standard_cols = [
                'DISTRICT', 'RTE', 'RTE SFX', 'CNTY', 'PM PFX', 'PM', 'PM SFX',
                'DESCRIPTION', 'BACK PEAK HOUR', 'BACK PEAK MADT', 'BACK AADT',
                'AHEAD PEAK HOUR', 'AHEAD PEAK MADT', 'AHEAD AADT'
            ]
            cols = standard_cols + [f'COL_{idx}' for idx in range(len(standard_cols), df_raw.shape[1])]
            df_clean = df_raw.copy()
            df_clean.columns = cols
            return df_clean
        else:
            print("    -- Column count is less than 14!")
    return None

def main():
    for fname in sorted(os.listdir(CENSUS_ROOT)):
        if "2015" not in fname and "2017" not in fname:
            continue
        path = os.path.join(CENSUS_ROOT, fname)
        print("="*60)
        print(f"FILE: {fname}")
        try:
            xls = pd.ExcelFile(path)
            for si, name in enumerate(xls.sheet_names[:2]):
                print(f"Sheet {si} ('{name}'):")
                try:
                    df_raw = pd.read_excel(xls, sheet_name=si, header=None)
                    cand = process_census_dataframe(df_raw)
                    if cand is not None:
                        print("    SUCCESS: processed dataframe.")
                        print(f"    Columns: {list(cand.columns)}")
                        print(f"    First data row:\n{cand.iloc[0].to_dict()}")
                    else:
                        print("    FAILED: process_census_dataframe returned None.")
                except Exception as e:
                    print(f"    ERROR reading/processing sheet: {e}")
                    import traceback
                    traceback.print_exc()
        except Exception as e:
            print(f"  ERROR opening file: {e}")

if __name__ == '__main__':
    main()

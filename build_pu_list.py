import pandas as pd
import os
import glob

# --- CONFIGURATION ---
INPUT_DIR = "sorted_csvs"
OUTPUT_FILE = "master_polling_units.csv"

print("Scanning sorted CSVs to extract DISTINCT Polling Units...")

all_csv_files = glob.glob(os.path.join(INPUT_DIR, "*.csv"))

if not all_csv_files:
    print(f"No CSV files found in '{INPUT_DIR}'.")
    exit()

df_list = []

for file_path in all_csv_files:
    print(f"Reading: {os.path.basename(file_path)}")
    try:
        # Load the CSV
        df = pd.read_csv(file_path, low_memory=False)
        df.columns = df.columns.str.upper() # Standardize headers
        
        # We only need these columns to build the distinct PU list
        required_cols = ['STATE', 'LGA', 'WARD', 'PU', 'PUID', 'LG_ID', 'WARD_ID']
        existing_cols = [c for c in required_cols if c in df.columns]
        
        if 'PUID' in existing_cols:
            # THIS IS THE MAGIC: Drop all duplicate voters, keep only 1 row per unique PUID
            df_subset = df[existing_cols].drop_duplicates(subset=['PUID'])
            df_list.append(df_subset)
            
    except Exception as e:
        print(f"Error reading {os.path.basename(file_path)}: {e}")

# Combine everything into one master table
print("\nMerging and generating Database IDs...")
master_pu_df = pd.concat(df_list, ignore_index=True)

# Drop any cross-file duplicates and sort perfectly by PUID (001, 002, 003...)
master_pu_df = master_pu_df.drop_duplicates(subset=['PUID']).sort_values(by='PUID').reset_index(drop=True)

# --- FORMAT THE FINAL OUTPUT ---
final_df = pd.DataFrame()

# 1. Generate sequential database ID (1, 2, 3...)
final_df['id'] = master_pu_df.index + 1 
final_df['name'] = master_pu_df['PU']
final_df['state'] = "LAGOS"
final_df['localGovernment'] = master_pu_df['LGA']
final_df['ward'] = master_pu_df['WARD']

# Extract PU number from the end of the PUID (e.g., '24-01-01-003' -> 3)
final_df['no'] = master_pu_df['PUID'].apply(lambda x: int(str(x).split('-')[-1]) if '-' in str(x) else '')

final_df['puId'] = master_pu_df['PUID']
final_df['lcda'] = ""
final_df['status'] = "EXISTING PU"

# --- THE ID MAPPING ---
# Hardcode State ID to 24 for Lagos
final_df['state_id'] = 24

# Safely convert LG_ID (1 to 20) and WARD_ID to clean integers (removes decimals/NaNs)
final_df['localgovernment_id'] = pd.to_numeric(master_pu_df.get('LG_ID', 0), errors='coerce').fillna(0).astype(int)
final_df['ward_id'] = pd.to_numeric(master_pu_df.get('WARD_ID', 0), errors='coerce').fillna(0).astype(int)

# Blank coordinates as requested
final_df['lattitude'] = ""
final_df['longitude'] = ""

# Save the pristine file
final_df.to_csv(OUTPUT_FILE, index=False)

print(f"\n🎉 Success! Extracted {len(final_df)} distinct Polling Units.")
print(f"Saved perfectly formatted list to '{OUTPUT_FILE}'.")
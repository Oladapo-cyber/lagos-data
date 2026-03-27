import pandas as pd
import os
import glob

# --- CONFIGURATION ---
MASTER_PU_FILE = "master_polling_units.csv"
INPUT_DIR = "final_csvs"
OUTPUT_DIR = "linked_csvs" # Creating one last safe folder for the absolute final data

os.makedirs(OUTPUT_DIR, exist_ok=True)

print(f"Loading Master PU Dictionary from '{MASTER_PU_FILE}'...")
try:
    master_df = pd.read_csv(MASTER_PU_FILE)
    # Create an instant lookup dictionary: {'24-01-01-001': 1, '24-05-01-001': 3613}
    # We force them to strings and strip spaces to guarantee perfect matches
    pu_id_map = dict(zip(master_df['puId'].astype(str).str.strip(), master_df['id']))
    print(f"Successfully loaded {len(pu_id_map)} unique Polling Unit IDs.")
except Exception as e:
    print(f"❌ Error loading {MASTER_PU_FILE}: {e}")
    exit()

print(f"\nScanning for voter databases in '{INPUT_DIR}'...")
all_csv_files = glob.glob(os.path.join(INPUT_DIR, "*.csv"))

if not all_csv_files:
    print(f"❌ No CSV files found in '{INPUT_DIR}'.")
    exit()

# Process file by file
for file_path in all_csv_files:
    filename = os.path.basename(file_path)
    print(f"Linking NEW_PUID for: {filename}...")
    
    try:
        df = pd.read_csv(file_path, low_memory=False)
        
        # Ensure column names are uppercase
        df.columns = df.columns.str.upper()
        
        if 'PUID' in df.columns:
            # Map the PUID string to the new global integer ID
            df['NEW_PUID'] = df['PUID'].astype(str).str.strip().map(pu_id_map)
            
            # Convert to pandas 'Int64' (this specifically allows integers to exist alongside blank/missing values without turning into decimals)
            df['NEW_PUID'] = df['NEW_PUID'].astype('Int64')
        else:
            print(f"  -> Warning: No 'PUID' column found in {filename}.")

        # Save the finalized, fully linked data
        output_path = os.path.join(OUTPUT_DIR, filename)
        df.to_csv(output_path, index=False)
        
    except Exception as e:
        print(f"  -> ❌ Error processing {filename}: {e}")

print(f"\n🎉 SUCCESS! All voter files are now officially linked with their global NEW_PUID.")
print(f"Your absolute final, ready-to-use database files are in the '{OUTPUT_DIR}' folder.")
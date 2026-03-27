import pandas as pd

OUTPUT_FILE = "master_polling_units.csv"

print(f"Loading {OUTPUT_FILE}...")

try:
    df = pd.read_csv(OUTPUT_FILE)
    print("Slicing IDs directly from the PUID string...")

    # Safe extraction function to pull the exact chunk of the PUID
    def extract_id(puid, index):
        try:
            # Ensure it's a string and has the dashes
            if pd.notna(puid) and '-' in str(puid):
                parts = str(puid).split('-')
                if len(parts) > index:
                    return int(parts[index]) # Convert "01" to 1 automatically
        except Exception:
            pass
        return 0

    # Apply the exact slices based on "24(0)-01(1)-01(2)-001(3)"
    df['state_id'] = df['puId'].apply(lambda x: extract_id(x, 0))
    df['localgovernment_id'] = df['puId'].apply(lambda x: extract_id(x, 1))
    df['ward_id'] = df['puId'].apply(lambda x: extract_id(x, 2))
    df['no'] = df['puId'].apply(lambda x: extract_id(x, 3))

    # Save the perfected file back to disk
    df.to_csv(OUTPUT_FILE, index=False)
    print(f"🎉 BOOM! Perfectly extracted IDs directly from the PUID and saved to '{OUTPUT_FILE}'.")

except FileNotFoundError:
    print(f"❌ Error: Could not find '{OUTPUT_FILE}'. Make sure it's in this folder.")
except Exception as e:
    print(f"❌ An error occurred: {e}")
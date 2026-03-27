import pandas as pd
import requests
import os
import time
import glob

# ==========================================
# 1. XANO CONFIGURATION
# ==========================================
XANO_API_URL = "https://xh4x-hbe9-ianh.n7d.xano.io/api:3bFmLGtD/voters"  
XANO_API_KEY = "eyJhbGciOiJSUzI1NiJ9.eyJ4YW5vIjp7ImRibyI6Im1hc3Rlcjp1c2VyIiwiaWQiOjgzMjI4LCJuYW1lIjoiQXplZXogQWRlanVtbyIsImVtYWlsIjoiYWRtaW5Ab3ppLm5nIiwiYWNjZXNzX3Rva2VuIjp7ImtleWlkIjoiNjk0NWFmNzgtN2I2ZS00YzZjLWExYWItNDEwMTg4ZmI5ZTdmIiwic2NvcGUiOnsidGVuYW50X2NlbnRlcjpiYWNrdXAiOjE1LCJ0ZW5hbnRfY2VudGVyOmRlcGxveSI6MTYsInRlbmFudF9jZW50ZXI6aW1wZXJzb25hdGUiOjE2LCJ0ZW5hbnRfY2VudGVyOm1ldGFkYXRhOmFwaSI6MCwidGVuYW50X2NlbnRlcjpsb2ciOjE2LCJ0ZW5hbnRfY2VudGVyOnJiYWMiOjE2LCJ0ZW5hbnRfY2VudGVyOnNlY3JldHMiOjE1LCJ0ZW5hbnRfY2x1c3RlciI6MTUsInRlbmFudF9jbHVzdGVyOnNlY3JldHMiOjE1LCJ0ZW5hbnRfY2VudGVyIjoxNSwicmVsZWFzZSI6MTUsIndvcmtzcGFjZTphZGRvbiI6MTUsIndvcmtzcGFjZTphcGkiOjE1LCJ3b3Jrc3BhY2U6Y29udGVudCI6MTUsIndvcmtzcGFjZTpkYXRhYmFzZSI6MTUsIndvcmtzcGFjZTpkYXRhc291cmNlOmxpdmUiOjE1LCJ3b3Jrc3BhY2U6ZmlsZSI6MTUsIndvcmtzcGFjZTpmdW5jdGlvbiI6MTUsIndvcmtzcGFjZTpzZXJ2aWNlIjoxNSwid29ya3NwYWNlOmxvZyI6MTUsIndvcmtzcGFjZTptaWRkbGV3YXJlIjoxNSwid29ya3NwYWNlOnJlcXVlc3RoaXN0b3J5IjoxNSwid29ya3NwYWNlOnRhc2siOjE1LCJ3b3Jrc3BhY2U6dG9vbCI6MTUsIndvcmtzcGFjZTpyZWFsdGltZSI6MTUsIndvcmtzcGFjZTp3b3JrZmxvd190ZXN0IjoxNX19fSwiaWF0IjoxNzczODI1NTM5LCJuYmYiOjE3NzM4MjU1MzksImF1ZCI6Inhhbm86bWV0YSJ9.iSE0NTHLSAqmqw6UfJExs_gdyEM8NZoTJVXKv3QGf51mhmHJk1RZlttEYuHgP14cgzoR8PUYDMOwUONiu4RT252nUdU3yElNzt4UTTqeYGIkZTjO_EVCr9nNpDSOdnsVjhouZv6gXLmsZbIHtF05N_hVoyfPhrOJh3NBsejzSxB4JiMAHpnc1inHKNqwC6JeqIjlIs-Wmgml78Z68Hmb1RkIOaptXNonc1Yb4zixaMn6banWSvmFVv4o1JHywwi7ajCjIDikgY_IgFFh1Vn9JtiuiYe-M8QXCgZGlQKCFF0ET3DddA3le0lYG6Yc1qjlgX1gu-mr00J1zbqiuHqel_uuTDW6yK_WOPHPcGQ_INmz7jVxlGKSb6QoC0lizWMLCqm2q-DbHVbQtVpUkmIz7HLIxghO5gvh1NzQBOaJunvw5aL2qEicfm9DYlnI934saT9j5sIjkNKi2oS6UU8aG-pQ13284crg476tkD9V9gb1Ov9bSH3rQhj4lzbcQ_1V530gd24oofUVkZQJrAxJF8gxFgcVx4_Za5KASobNeHWC5RR0PPnwRY-0tZvUifhgGu39pxdvbnW0Aes9mtskkf7-jveqHDKz-Q1qiWVHWNuIzqZkXaDHdtpSYkWHEs8dmBz6s7B1RPiSVwCUU_yjcEIEI0YHoRLfZCKvVXHMxpQ"                     

TARGET_LGA = "01_AGEGE" 
CLEAN_LGA_NAME = TARGET_LGA.split("_", 1)[1].upper()
CSV_SEARCH_NAME = CLEAN_LGA_NAME.replace("_", "-")

CSV_DIRECTORY = "linked_csvs"
IMAGE_TRACKER_CSV = f"Tracking_Files/xano_image_links_{TARGET_LGA}.csv"
UPLOAD_TRACKER_FILE = f"Tracking_Files/uploaded_to_xano_{TARGET_LGA}.txt"

# ==========================================
# 2. LOAD TRACKERS & MASTER DATABASES
# ==========================================
uploaded_voters = set()
if os.path.exists(UPLOAD_TRACKER_FILE):
    with open(UPLOAD_TRACKER_FILE, "r") as f:
        uploaded_voters = set(line.strip() for line in f)

if not os.path.exists(IMAGE_TRACKER_CSV):
    print(f"❌ Error: Cannot find {IMAGE_TRACKER_CSV}")
    exit()
    
img_df = pd.read_csv(IMAGE_TRACKER_CSV)
image_dict = dict(zip(img_df['UNIQUE_VOTER_ID'], img_df['LOCAL_IMAGE_PATH']))

all_csv_files = glob.glob(os.path.join(CSV_DIRECTORY, "*.csv"))
target_csv_files = [f for f in all_csv_files if CSV_SEARCH_NAME in os.path.basename(f).upper()]

if not target_csv_files:
    print(f"❌ Error: Could not find original CSV in '{CSV_DIRECTORY}'.")
    exit()

master_db = pd.concat([pd.read_csv(f, low_memory=False) for f in target_csv_files])
master_db.columns = master_db.columns.str.strip().str.upper()
master_db = master_db.fillna("") 
total_records = len(master_db)

def safe_int(val):
    try:
        if pd.isna(val) or val == "": return 0
        return int(float(val))
    except:
        return 0

# ==========================================
# 3. THE DIRECT FILE UPLOAD ENGINE
# ==========================================
headers = {
    "Authorization": f"Bearer {XANO_API_KEY}"
}

print(f"🚀 Starting Strict-Mapped Upload to Xano for {total_records} records...\n")
success_count = 0

for index, row in master_db.iterrows():
    last = str(row.get('LAST_NAME', '')).strip().upper()
    first = str(row.get('FIRST_NAME', '')).strip().upper()
    
    # We use the original PUID to lookup the image correctly
    tracker_puid = str(row.get('PUID', '')).strip().replace("/", "-")
    voter_id = f"{last}_{first}_{tracker_puid}"

    if voter_id in uploaded_voters:
        continue

    image_path = image_dict.get(voter_id)

    # --- EXACT 1-TO-1 MAPPING TO XANO INPUTS ---
    data_payload = {
        "first_name": first.title(),
        "last_name": last.title(),
        "puid": str(row.get('PUID', '')).strip(),                          # FIXED: Strictly uses the original PUID string
        "dob": str(row.get('DOB', '')).strip(),
        "phone_number": str(row.get('PHONE_NUMBER_MERGED', '')).strip(),
        "state_id": safe_int(row.get('STATE_ID')),
        "localgovernment_lagos_id": safe_int(row.get('LG_ID')),
        "ward_lagos_id": safe_int(row.get('WARD_ID')),
        "pollingunit_lagos_id": safe_int(row.get('NEW_PUID'))              # FIXED: Strictly uses the NEW_PUID integer
    }
    
    if image_path and os.path.exists(image_path):
        with open(image_path, "rb") as image_file:
            files_payload = {
                "image": (os.path.basename(image_path), image_file, "image/jpeg") 
            }
            try:
                response = requests.post(XANO_API_URL, headers=headers, data=data_payload, files=files_payload)
                if response.status_code in [200, 201]:
                    with open(UPLOAD_TRACKER_FILE, "a") as f:
                        f.write(voter_id + "\n")
                    uploaded_voters.add(voter_id)
                    success_count += 1
                    print(f"\r[{len(uploaded_voters)}/{total_records}] ✅ Uploaded {first.title()} {last.title()} with Photo".ljust(80), end="", flush=True)
            except Exception as e:
                time.sleep(5) 
    else:
        try:
            response = requests.post(XANO_API_URL, headers=headers, data=data_payload)
            if response.status_code in [200, 201]:
                with open(UPLOAD_TRACKER_FILE, "a") as f:
                    f.write(voter_id + "\n")
                uploaded_voters.add(voter_id)
                success_count += 1
                print(f"\r[{len(uploaded_voters)}/{total_records}] ⚠️ Uploaded {first.title()} {last.title()} (No Photo)".ljust(80), end="", flush=True)
        except Exception as e:
            time.sleep(5)

print(f"\n\n🎉 FULL UPLOAD COMPLETE FOR {TARGET_LGA}!")
import fitz  # PyMuPDF
import pandas as pd
import os
import glob
import requests
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# --- 1. CONFIGURATION ---
SUPABASE_URL = "https://djxhvopnpdulazzxmaqu.supabase.co"
# PASTE YOUR MASSIVE 'eyJ...' SERVICE_ROLE KEY HERE
SUPABASE_KEY = "eyJ..." 

BUCKET_NAME = "voter_images"
CSV_DIRECTORY = "linked_csvs" # Using your final, fully linked data!
TARGET_PDF_FOLDER = "raw_pdfs"

# CHANGE THIS TO THE LGA YOU WANT TO PROCESS RIGHT NOW
TARGET_LGA = "01_AGEGE" 

TRACKER_FILE = "processed_voters.txt" 
MAX_THREADS = 10 # Processes 10 PDFs simultaneously!

# Thread lock for safely writing to the tracker file from multiple threads
tracker_lock = threading.Lock()

# --- 2. LOAD TRACKER ---
processed_voters = set()
if os.path.exists(TRACKER_FILE):
    with open(TRACKER_FILE, "r") as f:
        processed_voters = set(line.strip() for line in f)
print(f"Loaded {len(processed_voters)} previously completed voters.")

# --- 3. SUPABASE API HELPERS ---
def upload_image_to_supabase(filename, image_bytes):
    url = f"{SUPABASE_URL}/storage/v1/object/{BUCKET_NAME}/{filename}"
    headers = {
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "image/png"
    }
    response = requests.put(url, headers=headers, data=image_bytes, timeout=15)
    if response.status_code in [200, 201]:
        return f"{SUPABASE_URL}/storage/v1/object/public/{BUCKET_NAME}/{filename}"
    else:
        raise Exception(f"Storage Error {response.status_code}")

def insert_voter_to_db(voter_data):
    url = f"{SUPABASE_URL}/rest/v1/voters"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal"
    }
    response = requests.post(url, headers=headers, json=voter_data, timeout=15)
    if response.status_code not in [200, 201, 204]:
        raise Exception(f"Database Error {response.status_code}: {response.text}")

# --- 4. THE ULTIMATE DATA INDEXER ---
print(f"Loading CSV database from '{CSV_DIRECTORY}' into memory...")
all_csv_files = glob.glob(os.path.join(CSV_DIRECTORY, "*.csv"))
df_list = []

for file in all_csv_files:
    df_list.append(pd.read_csv(file, low_memory=False))

master_db = pd.concat(df_list, ignore_index=True)

print("Building High-Speed PUID Lookup Dictionary...")
# Grouping the entire 6.8 million database by PUID so we can fetch a 500-person list instantly
pu_database = {}
for row in master_db.itertuples(index=False):
    puid = str(getattr(row, 'PUID', '')).strip()
    if puid not in pu_database:
        pu_database[puid] = {}
        
    last = str(getattr(row, 'LAST_NAME', '')).strip().upper()
    first = str(getattr(row, 'FIRST_NAME', '')).strip().upper()
    search_key = f"{last}_{first}"
    
    # Store by PUID -> LAST_FIRST
    pu_database[puid][search_key] = row._asdict()

del master_db # Free up your laptop's RAM
print("Memory optimized and ready!")

# --- 5. THE PDF PROCESSING ENGINE ---
def process_single_pdf(pdf_path):
    filename_only = os.path.basename(pdf_path)
    local_matched_count = 0
    
    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        return f"❌ Error opening {filename_only}: {e}"

    # STEP A: Read the Cover Page (Page 0) to find the DELIM code
    cover_text = doc[0].get_text()
    
    # Look for the exact pattern "XX-XX-XX-XXX" anywhere on the cover page
    delim_match = re.search(r"(\d{2}-\d{2}-\d{2}-\d{3})", cover_text)
    
    if not delim_match:
        return f"⚠️ Warning: Could not find DELIM code on cover of {filename_only}. Skipping."
        
    target_puid = delim_match.group(1).strip()
    
    # Fetch ONLY the voters for this specific building!
    voters_in_this_pu = pu_database.get(target_puid)
    if not voters_in_this_pu:
        return f"⚠️ Warning: DELIM {target_puid} found, but no matching voters in CSVs."

    print(f"✅ [{filename_only}] Locked onto PUID: {target_puid}. Scanning pages...")

    # STEP B: Scan the inner pages (Skipping the cover page)
    for page_num in range(1, len(doc)):
        page = doc[page_num]
        blocks = page.get_text("dict")["blocks"]
        image_blocks = [b for b in blocks if b["type"] == 1]
        text_blocks = [b for b in blocks if b["type"] == 0]
        
        for img in image_blocks:
            ix0, iy0, ix1, iy1 = img["bbox"]
            if iy0 < 120: continue # Skip top logos
                
            pdf_name = ""
            for txt in text_blocks:
                tx0, ty0, tx1, ty1 = txt["bbox"]
                if tx0 > ix1 and abs(ty0 - iy0) < 50:
                    lines = txt.get("lines", [])
                    if lines and lines[0].get("spans"):
                        pdf_name = lines[0]["spans"][0].get("text", "").strip().upper()
                        break 
            
            if pdf_name and "," in pdf_name:
                parts = pdf_name.split(",")
                pdf_last = parts[0].strip()
                pdf_first = parts[1].strip().split()[0] if parts[1].strip() else ""
                search_key = f"{pdf_last}_{pdf_first}"
                
                # Check our tiny 500-person dictionary instantly
                voter = voters_in_this_pu.get(search_key)
                
                if voter:
                    safe_puid = str(voter.get('PUID', '')).replace("/", "-")
                    unique_voter_id = f"{pdf_last}_{pdf_first}_{safe_puid}"
                    
                    if unique_voter_id in processed_voters:
                        continue # Skip if already done
                    
                    try:
                        # 1. Upload Image
                        image_url = upload_image_to_supabase(f"{unique_voter_id}.png", img["image"])
                        
                        # 2. Prepare Data WITH THE NEW PUID AND NEW INTEGER IDS
                        voter_data = {
                            "full_name": voter.get('FULL_NAME'),
                            "state": voter.get('STATE'),
                            "lga": voter.get('LGA'),
                            "ward": voter.get('WARD'),
                            "pu": voter.get('PU'),
                            "puid": voter.get('PUID'),
                            "first_name": voter.get('FIRST_NAME'),
                            "last_name": voter.get('LAST_NAME'),
                            "dob": voter.get('DOB'),
                            "status": voter.get('STATUS'),
                            "match_status": voter.get('MATCH_STATUS'),
                            "state_id": int(voter.get('STATE_ID')) if pd.notna(voter.get('STATE_ID')) else None,
                            "lg_id": int(voter.get('LG_ID')) if pd.notna(voter.get('LG_ID')) else None,
                            "ward_id": int(voter.get('WARD_ID')) if pd.notna(voter.get('WARD_ID')) else None,
                            "pollingunit_id": int(voter.get('POLLINGUNIT_ID')) if pd.notna(voter.get('POLLINGUNIT_ID')) else None,
                            "new_puid": int(voter.get('NEW_PUID')) if pd.notna(voter.get('NEW_PUID')) else None,
                            "phone_number_merged": str(voter.get('PHONE_NUMBER_MERGED')) if pd.notna(voter.get('PHONE_NUMBER_MERGED')) else None,
                            "image_url": image_url
                        }
                        
                        clean_data = {k: v for k, v in voter_data.items() if v is not None and v != "" and str(v).lower() != 'nan'}
                        
                        # 3. Insert Row
                        insert_voter_to_db(clean_data)
                        
                        # 4. Safely Update Tracker (Thread-safe)
                        with tracker_lock:
                            processed_voters.add(unique_voter_id)
                            with open(TRACKER_FILE, "a") as f:
                                f.write(unique_voter_id + "\n")
                                
                        print(f"      📸 Uploaded: {voter.get('FULL_NAME')}")
                        local_matched_count += 1
                        
                    except Exception as e:
                        print(f"      ❌ Error for {pdf_last} {pdf_first}: {e}")

    return f"🏁 Finished {filename_only}. Uploaded {local_matched_count} images."

# --- 6. EXECUTION ---
target_path = os.path.join(TARGET_PDF_FOLDER, TARGET_LGA, "**", "*.pdf")
all_pdf_files = glob.glob(target_path, recursive=True)

if not all_pdf_files:
    print(f"Could not find any PDFs in '{TARGET_PDF_FOLDER}/{TARGET_LGA}'. Check your folder names!")
    exit()

print(f"\n🚀 FOUND {len(all_pdf_files)} PDFs in {TARGET_LGA}.")
print(f"Starting Multi-Threaded Engine with {MAX_THREADS} simultaneous workers...\n")

# This launches the 10 simultaneous workers
with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
    # Submit all PDFs to the executor
    futures = [executor.submit(process_single_pdf, pdf) for pdf in all_pdf_files]
    
    # Print results as each PDF finishes
    for future in as_completed(futures):
        print(future.result())

print(f"\n🎉 BATCH COMPLETE FOR {TARGET_LGA}!")
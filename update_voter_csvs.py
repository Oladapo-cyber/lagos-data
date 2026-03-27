import fitz  # PyMuPDF
import pandas as pd
import os
import glob
import re
import psutil
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# --- 1. CONFIGURATION ---
CSV_DIRECTORY = "linked_csvs" 
TARGET_PDF_FOLDER = "raw_pdfs"
TARGET_LGA = "03_ALIMOSHO"

CLEAN_LGA_NAME = TARGET_LGA.split("_", 1)[1].upper()
CSV_SEARCH_NAME = CLEAN_LGA_NAME.replace("_", "-")

IMAGE_OUTPUT_DIR = f"Extracted_Images/{CLEAN_LGA_NAME}" 

# --- THE CLEAN ROOT FIX ---
TRACKING_DIR = "Tracking_Files" 
XANO_LINKS_CSV = f"{TRACKING_DIR}/xano_image_links_{TARGET_LGA}.csv" 
PDF_TRACKER_FILE = f"{TRACKING_DIR}/completed_pdfs_{TARGET_LGA}.txt" 
# -----------------------------

TARGET_SIZE_WIDTH = 300 
MAX_THREADS = 10 

os.makedirs(IMAGE_OUTPUT_DIR, exist_ok=True)
os.makedirs(TRACKING_DIR, exist_ok=True) 

tracker_lock = threading.Lock()
csv_lock = threading.Lock()

if not os.path.exists(XANO_LINKS_CSV):
    with open(XANO_LINKS_CSV, "w") as f:
        f.write("NEW_PUID,UNIQUE_VOTER_ID,LOCAL_IMAGE_PATH\n")

# --- 2. LOAD PDF TRACKER ---
completed_pdfs = set()
if os.path.exists(PDF_TRACKER_FILE):
    with open(PDF_TRACKER_FILE, "r") as f:
        completed_pdfs = set(line.strip() for line in f)

# --- 3. THE SMART DATA INDEXER ---
print(f"Searching for {CSV_SEARCH_NAME} database in '{CSV_DIRECTORY}'...")
all_csv_files = glob.glob(os.path.join(CSV_DIRECTORY, "*.csv"))

target_csv_files = [f for f in all_csv_files if CSV_SEARCH_NAME in os.path.basename(f).upper()]

if not target_csv_files:
    print(f"❌ Error: Could not find any CSV file for '{CSV_SEARCH_NAME}' in '{CSV_DIRECTORY}'.")
    exit()

df_list = []
for file in target_csv_files:
    df_list.append(pd.read_csv(file, low_memory=False))

master_db = pd.concat(df_list, ignore_index=True)

print("Building High-Speed PUID Lookup Dictionary...")
pu_database = {}
for row in master_db.itertuples(index=False):
    puid = str(getattr(row, 'PUID', '')).strip()
    if puid not in pu_database:
        pu_database[puid] = {}
        
    last = str(getattr(row, 'LAST_NAME', '')).strip().upper()
    first = str(getattr(row, 'FIRST_NAME', '')).strip().upper()
    search_key = f"{last}_{first}"
    
    pu_database[puid][search_key] = row._asdict()

del master_db 
print("Memory optimized and ready!\n")

# --- 4. THE BATCH-WRITING PROCESSING ENGINE ---
def process_single_pdf(pdf_path):
    filename_only = os.path.basename(pdf_path)
    ward_folder_name = os.path.basename(os.path.dirname(pdf_path))
    
    if filename_only in completed_pdfs:
        return f"⏭️ Skipped {filename_only[:20]}... (Done)"
        
    local_matched_count = 0
    csv_batch_data = []  # <--- NEW: Temporary memory holding tank for CSV lines
    
    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return f"❌ Error opening {filename_only}"

    cover_text = doc[0].get_text()
    delim_match = re.search(r"(\d{2}-\d{2}-\d{2}-\d{3})", cover_text)
    
    if not delim_match:
        return f"⚠️ No DELIM on {filename_only}"
        
    target_puid = delim_match.group(1).strip()
    voters_in_this_pu = pu_database.get(target_puid)
    
    if not voters_in_this_pu:
        return f"⚠️ No CSV matches for {filename_only}"

    ward_output_dir = os.path.join(IMAGE_OUTPUT_DIR, ward_folder_name)
    os.makedirs(ward_output_dir, exist_ok=True)

    for page_num in range(1, len(doc)):
        page = doc[page_num]
        
        blocks = page.get_text("dict")["blocks"]
        image_blocks = [b for b in blocks if b["type"] == 1]
        text_blocks = [b for b in blocks if b["type"] == 0]
        
        for img_block in image_blocks:
            ix0, iy0, ix1, iy1 = img_block["bbox"]
            
            if iy0 < 120: continue 
                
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
                
                voter = voters_in_this_pu.get(search_key)
                
                if voter:
                    safe_puid = str(voter.get('PUID', '')).replace("/", "-")
                    unique_voter_id = f"{pdf_last}_{pdf_first}_{safe_puid}"
                    
                    image_filename = f"{unique_voter_id}.jpg"
                    local_image_path = os.path.join(ward_output_dir, image_filename)
                    
                    if os.path.exists(local_image_path):
                        continue
                    
                    try:
                        voter_passport_bbox = fitz.Rect(ix0, iy0, ix1, iy1)
                        CUSTOM_SCALE = 4.0 
                        fast_matrix = fitz.Matrix(CUSTOM_SCALE, CUSTOM_SCALE)
                        highres_pixmap = page.get_pixmap(matrix=fast_matrix, clip=voter_passport_bbox)
                        
                        # Save the image instantly without waiting in line
                        highres_pixmap.save(local_image_path)

                        # <--- NEW: Drop the text line into the memory tank instead of writing to disk
                        csv_batch_data.append(f"{voter.get('NEW_PUID')},{unique_voter_id},{local_image_path}\n")
                        local_matched_count += 1
                        
                    except Exception as e:
                        pass 

    # <--- NEW: Once the whole PDF is done, dump all CSV lines to the hard drive in ONE single, massive write
    if csv_batch_data:
        with csv_lock:
            with open(XANO_LINKS_CSV, "a") as f:
                f.writelines(csv_batch_data)

    with tracker_lock:
        with open(PDF_TRACKER_FILE, "a") as f:
            f.write(filename_only + "\n")

    return f"🏁 Finished {filename_only[:20]}... | Added: {local_matched_count}"

# --- 5. EXECUTION ---
target_path = os.path.join(TARGET_PDF_FOLDER, TARGET_LGA, "**", "*.pdf")
all_pdf_files = glob.glob(target_path, recursive=True)

if not all_pdf_files:
    print(f"❌ Could not find PDFs in '{TARGET_PDF_FOLDER}/{TARGET_LGA}'.")
    exit()

completed = 0
total_files = len(all_pdf_files)

print("") 

with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
    futures = [executor.submit(process_single_pdf, pdf) for pdf in all_pdf_files]
    
    for future in as_completed(futures):
        completed += 1
        cpu_usage = psutil.cpu_percent(interval=None)
        ram_usage = psutil.virtual_memory().percent
        
        status_text = f"[{completed}/{total_files}] {future.result()} | CPU: {cpu_usage}% RAM: {ram_usage}%"
        print(f"\r{status_text.ljust(80)}", end="", flush=True)

print(f"\n\n🎉 BATCH COMPLETE FOR {TARGET_LGA}!")
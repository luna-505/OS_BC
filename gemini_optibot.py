import os
from pathlib import Path
from dotenv import load_dotenv
import hashlib, json

import time
from google import genai
from google.genai import types

# --- Config ---------------------------------------------------------------
load_dotenv()
ARTICLES_DIR = Path("articles")       
STORE_NAME_FILE = Path("store_name.txt") 
PROGRESS_FILE = Path("progress.json")

MODEL = "gemini-3.5-flash-lite"

# Chunking: 
MAX_TOKENS_PER_CHUNK = 500
MAX_OVERLAP_TOKENS = 100

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
- Tone: helpful, factual, concise.
- Only answer using the uploaded docs.
- Max 5 bullet points; else link to the doc.
- Cite up to 3 "Article URL:" lines per reply."""

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

# --- Upload ---------------------------------------------------------------
def load_progress():
    if PROGRESS_FILE.exists():
        return json.loads(PROGRESS_FILE.read_text())
    return {}

def save_progress(progress):
    PROGRESS_FILE.write_text(json.dumps(progress, indent=2))

def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def upload(): 
    # Step 1: Create a File Search Store or reuse old one
    if STORE_NAME_FILE.exists():
        store_name = STORE_NAME_FILE.read_text().strip()
        print(f"Already created store: {store_name}")
    else: 
        store = client.file_search_stores.create(
            config={
                "display_name": "optibot-docs", 
                "embedding_model": "gemini-embedding-001"
            }
        )
        store_name = store.name
        STORE_NAME_FILE.write_text(store_name)
        print(f"Created store: {store.name}")

    # Step 2: Upload Documents 
    files = sorted(
        ARTICLES_DIR.glob("*.md"),
        key=lambda p: ("youtube" not in p.read_text(encoding="utf-8").split("\n")[0].lower(), p.name),
    )[:40]

    uploaded, failed = 0, 0 
    progress = load_progress()
    skipped = 0

    for path in files: 
        digest = file_hash(path)
        if progress.get(path.stem, {}).get("hash") == digest:
            skipped += 1
            continue

        try: 
            operation = client.file_search_stores.upload_to_file_search_store(
                file=str(path),
                file_search_store_name=store_name,
                config={
                    "display_name": path.stem,
                    "chunking_config": {
                        "white_space_config": {
                            "max_tokens_per_chunk": MAX_TOKENS_PER_CHUNK, 
                            "max_overlap_tokens": MAX_OVERLAP_TOKENS, 
                        }
                    }
                }
            )
            # Wait for ingestion to complete
            while not operation.done: 
                time.sleep(2)
                operation = client.operations.get(operation)

            # Save progress
            if operation.error:
                raise RuntimeError(operation.error)

            progress[path.stem] = {
                "hash": digest,
                "document_name": operation.response.document_name,
            }
            save_progress(progress)
            uploaded += 1

            print(f" uploaded {path.name}")
        except Exception as e: 
            failed += 1
            print(f" FAILED {path.name}: {e}")

    # Step 3: Log coutns
    print(f"\nFiles found: {len(files)} | uploaded: {uploaded} | skipped: {skipped} | failed: {failed}")

# --- Ask ---------------------------------------------------------------
def ask(question: str): 
    store_name = STORE_NAME_FILE.read_text().strip()

    interaction = client.interactions.create(
        model=MODEL,
        input=question,
        system_instruction=SYSTEM_PROMPT,
        tools=[{
            "type": "file_search",
            "file_search_store_names": [store_name],
        }]
    )
    print(interaction.output_text)


def main(): 
    question = input("Ask OptiBot: ").strip()
    if not question: 
        print("No question entered.")
        return 

    print(f"\nQ: {question}\n")
    ask(question)


if __name__ == "__main__":
    main()
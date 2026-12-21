import os
from pathlib import Path
from dotenv import load_dotenv
import hashlib, json

import time
from google import genai
from google.genai import types

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

# --- Config ---------------------------------------------------------------
load_dotenv()
ARTICLES_DIR = Path("articles")       
STORE_DISPLAY_NAME = "optibot-docs"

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

MAX_WORKERS = 5

# --- Upload ---------------------------------------------------------------
def file_hash(path):
    # Normalise line endings so Windows and Linux give the same hash
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()

def list_documents(store_name):
    """Map display_name -> [(document_name, hash), ...] from the store."""
    docs = {}
    for doc in client.file_search_stores.documents.list(parent=store_name):
        meta = {m.key: m.string_value for m in (doc.custom_metadata or [])}
        failed = doc.state and doc.state.name == "STATE_FAILED"
        digest = None if failed else meta.get("hash")
        docs.setdefault(doc.display_name, []).append((doc.name, digest))
    return docs

def delete_document(name):
    client.file_search_stores.documents.delete(name=name, config={"force": True})

def upload_one(path, store_name, existing):
    try:
        digest = file_hash(path)
        current = next((name for name, h in existing if h == digest), None)

        if current is None:
            operation = client.file_search_stores.upload_to_file_search_store(
                file=str(path),
                file_search_store_name=store_name,
                config={
                    "display_name": path.stem,
                    "custom_metadata": [{"key": "hash", "string_value": digest}],
                    "chunking_config": {
                        "white_space_config": {
                            "max_tokens_per_chunk": MAX_TOKENS_PER_CHUNK,
                            "max_overlap_tokens": MAX_OVERLAP_TOKENS,
                        }
                    },
                },
            )
            while not operation.done:
                time.sleep(2)
                operation = client.operations.get(operation)
            if operation.error:
                raise RuntimeError(operation.error)

        # Remove outdated or duplicate copies, only after the new one is in
        for name, _ in existing:
            if name != current:
                delete_document(name)

        if current:
            return "skipped"
        status = "updated" if existing else "added"
        print(f" {status} {path.name}")
        return status
    except Exception as e:
        print(f" FAILED {path.name}: {e}")
        return "failed"

def get_or_create_store():
    for store in client.file_search_stores.list():
        if store.display_name == STORE_DISPLAY_NAME:
            # print(f"Using existing store: {store.name}")
            return store.name

    store = client.file_search_stores.create(
        config={
            "display_name": STORE_DISPLAY_NAME,
            "embedding_model": "gemini-embedding-001",
        }
    )
    print(f"Created store: {store.name}")
    return store.name

def upload():
    store_name = get_or_create_store()
    files = sorted(ARTICLES_DIR.glob("*.md"))
    docs = list_documents(store_name)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        counts = Counter(pool.map(
            lambda p: upload_one(p, store_name, docs.get(p.stem, [])), files
        ))

    print(f"\nFiles: {len(files)} | added: {counts['added']} | "
          f"updated: {counts['updated']} | skipped: {counts['skipped']} | "
          f"failed: {counts['failed']}")

    if counts["failed"]:
        raise SystemExit(1)

    return 
# --- Ask ---------------------------------------------------------------
def ask(question: str): 
    store_name = get_or_create_store()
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


# upload()

if __name__ == "__main__":
    main()
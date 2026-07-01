"""
Offline Update Pipeline — watches knowledge_base/ for new or modified .txt files
and re-embeds them into ChromaDB without restarting the system.
"""
import time, os
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from llm.chroma_setup import KnowledgeBaseBuilder

WATCH_PATH = "llm/knowledge_base/"

COLLECTION_MAP = {
    "runbook": "runbooks",
    "incident": "incidents",
    "topology": "topology",
    "ip_to": "topology",
    "map": "topology",
}

def infer_collection(filename: str) -> str:
    fname = filename.lower()
    for keyword, collection in COLLECTION_MAP.items():
        if keyword in fname:
            return collection
    return "runbooks"

class RunbookUpdateHandler(FileSystemEventHandler):
    def __init__(self):
        self.kb = KnowledgeBaseBuilder()

    def on_created(self, event):
        if not event.is_directory and event.src_path.endswith('.txt'):
            collection = infer_collection(os.path.basename(event.src_path))
            print(f"[UpdateWatcher] New file detected: {event.src_path} → {collection}")
            try:
                self.kb.ingest_document(collection, event.src_path)
            except Exception as e:
                print(f"[UpdateWatcher] Error during ingestion: {e}")

    def on_modified(self, event):
        if not event.is_directory and event.src_path.endswith('.txt'):
            collection = infer_collection(os.path.basename(event.src_path))
            print(f"[UpdateWatcher] File modified: {event.src_path} → re-embedding")
            try:
                self.kb.ingest_document(collection, event.src_path)
            except Exception as e:
                print(f"[UpdateWatcher] Error during ingestion: {e}")

def start_watcher():
    os.makedirs(WATCH_PATH, exist_ok=True)
    handler = RunbookUpdateHandler()
    observer = Observer()
    observer.schedule(handler, path=WATCH_PATH, recursive=False)
    observer.start()
    print(f"[UpdateWatcher] Watching {WATCH_PATH} for new runbooks...")
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()

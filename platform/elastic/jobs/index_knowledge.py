"""Index runbooks and postmortems from the gitops repo into Elasticsearch.

Each markdown file under runbooks/ becomes one document in the "devon-knowledge"
index, keyed by its path, so re-running is idempotent. Documents for files that
no longer exist in the repo are removed at the end of each run.
"""

import datetime
import io
import json
import os
import re
import sys
import tarfile
import urllib.request

from devon_es import ensure_index, es, find_signals, wait_for_es

REPO = os.environ["REPO"]
REF = os.environ.get("REF", "main")
INDEX = os.environ.get("KNOWLEDGE_INDEX", "devon-knowledge")

MAPPING = {
    "mappings": {
        "properties": {
            "doc_type": {"type": "keyword"},        # runbook | postmortem
            "title": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
            "app": {"type": "keyword"},             # e.g. api (postmortems only)
            "signals": {"type": "keyword"},         # e.g. OOMKilled
            "symptom": {"type": "text"},
            "root_cause": {"type": "text"},
            "resolution": {"type": "text"},
            "body": {"type": "text"},
            "path": {"type": "keyword"},
            "url": {"type": "keyword"},
            "date": {"type": "date"},
            "indexed_at": {"type": "date"},
        }
    }
}


def fetch_markdown():
    url = f"https://codeload.github.com/{REPO}/tar.gz/refs/heads/{REF}"
    with urllib.request.urlopen(url, timeout=60) as resp:
        archive = io.BytesIO(resp.read())
    files = {}
    with tarfile.open(fileobj=archive, mode="r:gz") as tar:
        for member in tar.getmembers():
            # Paths look like "devon-gitops-main/runbooks/x.md"; drop the top folder.
            parts = member.name.split("/", 1)
            if member.isfile() and len(parts) == 2:
                path = parts[1]
                if path.startswith("runbooks/") and path.endswith(".md"):
                    files[path] = tar.extractfile(member).read().decode("utf-8", "replace")
    return files


def sections(text):
    """Split markdown into {lowercased '## heading': content}."""
    out, current = {}, None
    for line in text.splitlines():
        match = re.match(r"^##\s+(.*)", line)
        if match:
            current = match.group(1).strip().lower()
            out[current] = []
        elif current:
            out[current].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def to_doc(path, text, now):
    first = next((l for l in text.splitlines() if l.startswith("# ")), path)
    title = re.sub(r"^#\s+(Runbook|Postmortem):\s*", "", first, flags=re.I).strip()
    is_postmortem = "/postmortems/" in path
    secs = sections(text)
    doc = {
        "doc_type": "postmortem" if is_postmortem else "runbook",
        "title": title,
        "body": text,
        "path": path,
        "url": f"https://github.com/{REPO}/blob/{REF}/{path}",
        "signals": find_signals(text),
        "indexed_at": now,
    }
    if is_postmortem:
        app = re.search(r"\((\w[\w-]*)\)", title)
        if app:
            doc["app"] = app.group(1)
        date = re.search(r"(\d{4}-\d{2}-\d{2})", path)
        if date:
            doc["date"] = date.group(1)
        doc["symptom"] = secs.get("detection", "")
        doc["root_cause"] = secs.get("root cause", "")
        doc["resolution"] = secs.get("fix", "")
    else:
        symptom = re.search(r"\*\*Symptom:\*\*\s*(.*)", text)
        doc["symptom"] = symptom.group(1).strip() if symptom else ""
        # A runbook's numbered steps are its resolution.
        doc["resolution"] = "\n".join(
            l for l in text.splitlines() if re.match(r"^\s*\d+\.", l)
        )
    return doc


def main():
    wait_for_es()
    ensure_index(INDEX, MAPPING)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    files = fetch_markdown()
    lines = []
    for path, text in sorted(files.items()):
        lines.append(json.dumps({"index": {"_index": INDEX, "_id": path}}))
        lines.append(json.dumps(to_doc(path, text, now)))
    if lines:
        result = es("POST", "/_bulk?refresh=true", "\n".join(lines) + "\n", ndjson=True)
        if result.get("errors"):
            failed = [i for i in result["items"] if i["index"].get("error")]
            sys.exit(f"bulk indexing failed for {len(failed)} documents: {failed[:3]}")
    # Remove documents whose files were deleted from the repo.
    removed = es(
        "POST",
        f"/{INDEX}/_delete_by_query?refresh=true",
        {"query": {"range": {"indexed_at": {"lt": now}}}},
    )["deleted"]
    print(f"indexed {len(files)} documents from {REPO}@{REF}, removed {removed} stale")


if __name__ == "__main__":
    main()

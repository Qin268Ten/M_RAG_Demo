"""Probe 2: does passing a partial hnsw configuration silently reset space from cosine to l2?

Writes ONLY to D:\\Cache\\RAG_Demo\\probe_hnsw2. Each variant is created in its OWN client
directory so nothing inherits another's defaults, then we read back BOTH space and ef_search
from sqlite schema_str and from col.configuration.
"""
import gc
import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / "runtime" / "eval" / r"probe_hnsw2"

VARIANTS = [
    ("A configuration hnsw{ef_search+space}",
     {"hnsw": {"ef_search": 400, "space": "cosine"}}, None),
    ("B configuration hnsw{ef_search only}",
     {"hnsw": {"ef_search": 400}}, None),
    ("C metadata legacy only",
     None, {"hnsw:search_ef": 400, "hnsw:space": "cosine"}),
    ("D metadata legacy + configuration ef",
     {"hnsw": {"ef_search": 400}}, {"hnsw:space": "cosine"}),
]


def readback(db, coll_name):
    con = sqlite3.connect("file:{0}?mode=ro".format(db.replace("\\", "/")), uri=True)
    cur = con.cursor()
    cur.execute("select config_json_str, schema_str from collections where name=?", (coll_name,))
    row = cur.fetchone()
    con.close()
    if not row:
        return None, None, None
    cfg, schema = row
    space = ef = None
    try:
        s = json.loads(schema or "{}")
        vi = s.get("defaults", {}).get("float_list", {}).get("vector_index", {}).get("config", {})
        space = vi.get("space")
        ef = vi.get("hnsw", {}).get("ef_search")
    except ValueError:
        pass
    return cfg, space, ef


import chromadb  # noqa: E402

results = []
for i, (label, conf, meta) in enumerate(VARIANTS):
    d = os.path.join(BASE, "v{0}".format(i))
    os.makedirs(d, exist_ok=True)
    name = "probe"
    cli = chromadb.PersistentClient(path=d)
    kw = {}
    if conf is not None:
        kw["configuration"] = conf
    if meta is not None:
        kw["metadata"] = meta
    try:
        col = cli.create_collection(name, **kw)
        got = col.configuration or {}
        hn = got.get("hnsw", {}) if isinstance(got, dict) else {}
        cfg, space, ef = readback(os.path.join(d, "chroma.sqlite3"), name)
        # empirical check: identical vectors, cosine distance vs l2 -> self-match distance tells space
        col.add(ids=["a", "b"], embeddings=[[2.0, 0.0, 0.0], [0.0, 1.0, 0.0]], documents=["x", "y"])
        q = col.query(query_embeddings=[[2.0, 0.0, 0.0]], n_results=2)
        results.append((label, "OK", space, ef, hn.get("space"), hn.get("ef_search"),
                        q["distances"][0], q["ids"][0]))
    except Exception as exc:  # noqa: BLE001
        results.append((label, "FAIL {0}: {1}".format(type(exc).__name__, str(exc)[:120]),
                        None, None, None, None, None, None))
    del col, cli
    gc.collect()

print("{0:44} {1:6} {2:8} {3:5} {4:8} {5:5} {6:22} {7}".format(
    "variant", "status", "space", "ef", "space?", "ef?", "dists(self,other)", "top1"))
for r in results:
    ds = [round(float(x), 4) for x in r[6]] if isinstance(r[6], list) else r[6]
    print("{0:44} {1:6} {2!s:8} {3!s:5} {4!s:8} {5!s:5} {6!s:22} {7}".format(
        r[0], r[1], r[2], r[3], r[4], r[5], ds, r[7]))

print("\n--- cleanup (release handles first) ---")
out = subprocess.run(["python", "-c", "import shutil;shutil.rmtree(r'{0}',ignore_errors=True)".format(BASE)],
                     capture_output=True, text=True)
print("still exists:", os.path.isdir(BASE))
if os.path.isdir(BASE):
    for root, dirs, files in os.walk(BASE):
        for f in files:
            print("  left:", os.path.join(root, f))

"""LAB 19 Starter Template — Day 19: Lakehouse & AI Data Management (LogiX-VN Zero-Key Edition).

Complete the 7 numbered TODO functions across the 5 Core Milestones + Stretch v2->v3:
- Milestone 1 (Core — Primary Grading Proof): build_run_manifest, run_time_travel_proof
- Milestone 2 (Core): run_direct_vs_catalog_drill
- Milestone 3 (Core — Primary Grading Proof): run_delete_but_still_there_drill
- Milestone 4 (Core — Primary Grading Proof): reembed_incremental, run_hash_keyed_reembed_drill
- Milestone 5 (Core): run_partition_pruning_drill
- Stretch S1 (Integrated Drill): run_v2_to_v3_upgrade_drill

Run smoke test anytime:
    python lab/src/template.py
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from lakehouse_engine import (
    DeterministicMrlEmbedder,
    DirectPathTableReader,
    LocalIcebergCatalog,
    compute_chunk_hash,
)

RAW_DATA_DIR = Path(__file__).resolve().parent.parent / "raw-data"
TABLE_NAME = "logix.policy_chunks"


def _load_chunks(file_name: str) -> List[Dict[str, Any]]:
    """Doc file JSON trong raw-data va gan chunk_hash (SHA-256 cua text) cho tung chunk."""
    chunks = json.loads((RAW_DATA_DIR / file_name).read_text(encoding="utf-8"))
    for c in chunks:
        c["chunk_hash"] = compute_chunk_hash(c["text"])
    return chunks


def _base_dir(warehouse_dir: Optional[Path]) -> Path:
    """Neu khong truyen warehouse thi tao thu muc tam rieng (chi dung cho smoke run)."""
    if warehouse_dir is None:
        return Path(tempfile.mkdtemp(prefix="lab19-"))
    return Path(warehouse_dir)


# =============================================================================
# MILESTONE 1 (Core · 25m — Primary Grading Proof): Time-Travel Proof & Run Manifest
# =============================================================================
def build_run_manifest(
    run_id: str,
    table_name: str,
    snapshot_id: int,
    model_id: str = "Qwen3-Embedding-0.6B-LocalZeroKey",
    dimension: int = 64,
    prompt_version: str = "ops-assistant-v2.3",
    index_version: str = "cosine-mrl64-v1",
) -> Dict[str, Any]:
    """TODO 1: Construct the reproducibility contract JSON object pinning
    snapshot_id alongside model_id, dimension, prompt_version, and index_version.
    """
    # Manifest la "hop dong tai lap": du thong tin de dung lai chinh xac dau vao cua mot luot chay.
    # snapshot_id ghim phien ban du lieu; model/dimension/prompt/index ghim phan cau hinh AI.
    return {
        "run_id": str(run_id),
        "table_name": str(table_name),
        "snapshot_id": int(snapshot_id),
        "model_id": str(model_id),
        "dimension": int(dimension),
        "prompt_version": str(prompt_version),
        "index_version": str(index_version),
    }


def run_time_travel_proof(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """TODO 2: Reconstruct the exact historical index input of an older agent answer
    using `run_manifest.json` after the policy corpus has been updated to v2.

    Steps:
        1. Create LocalIcebergCatalog(base_dir) and table 'logix.policy_chunks'.
        2. Load `raw-data/logix_corpus_v1.json` (attach chunk_hash to each chunk) and append -> snap_v1.
        3. Build & write `run_manifest.json` inside `base_dir` pinning `snap_v1`.
        4. Load `raw-data/logix_corpus_v2_update.json` (POL-COD-01 updated 1.5% -> 2.0%),
           commit via `table.replace_rows_by_key(...)` -> snap_v2.
        5. Reload `run_manifest.json` from disk and Time-Travel read `table.read_rows(snapshot_id=manifest['snapshot_id'])`.
        6. Also read latest rows `table.read_rows()` and confirm `table.current_snapshot_id == snap_v2`
           (proving Time Travel read does NOT rollback the table!).

    Expected return keys:
        - manifest_path: str
        - snap_v1: int
        - snap_v2: int
        - current_snapshot_after_time_travel: int
        - historical_cod_text: str   (text of CHUNK-COD-01A at snap_v1 — must contain '1.5%')
        - latest_cod_text: str       (text of CHUNK-COD-01A at snap_v2 — must contain '2.0%')
        - historical_chunk_hashes: List[str]
        - read_did_not_rollback: bool
    """
    base_dir = _base_dir(warehouse_dir)
    catalog = LocalIcebergCatalog(base_dir)
    table = catalog.create_table(TABLE_NAME, format_version=2)

    # 1) Nap corpus v1 -> snapshot v1 (COD 1.5%)
    snap_v1, _ = table.append_rows(_load_chunks("logix_corpus_v1.json"))

    # 2) Ghi run manifest ghim snap_v1 xuong dia (luot chay "hom qua" dung snapshot nay)
    manifest = build_run_manifest(run_id="run-ops-001", table_name=TABLE_NAME, snapshot_id=snap_v1)
    manifest_path = base_dir / "run_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    # 3) Cap nhat corpus v2 (COD 2.0%) bang replace theo chunk_id -> snapshot v2
    snap_v2 = table.replace_rows_by_key(_load_chunks("logix_corpus_v2_update.json"), key_field="chunk_id")

    # 4) Doc lai manifest TU DIA (khong dung bien trong bo nho) roi time travel ve snapshot da ghim
    pinned = json.loads(manifest_path.read_text(encoding="utf-8"))
    historical_rows = table.read_rows(snapshot_id=int(pinned["snapshot_id"]))
    latest_rows = table.read_rows()

    def cod_text(rows: List[Dict[str, Any]]) -> str:
        return next(r["text"] for r in rows if r["chunk_id"] == "CHUNK-COD-01A")

    # 5) Doc snapshot cu khong doi con tro current snapshot (khac voi rollback)
    current_after = table.current_snapshot_id
    return {
        "manifest_path": str(manifest_path),
        "snap_v1": snap_v1,
        "snap_v2": snap_v2,
        "current_snapshot_after_time_travel": current_after,
        "historical_cod_text": cod_text(historical_rows),
        "latest_cod_text": cod_text(latest_rows),
        "historical_chunk_hashes": [str(r["chunk_hash"]) for r in historical_rows],
        "read_did_not_rollback": current_after == snap_v2,
    }


# =============================================================================
# MILESTONE 2 (Core · 15m): Direct Path (Read-Only) vs. Catalog Read/Write
# =============================================================================
def run_direct_vs_catalog_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """TODO 3: Contrast reading directly by file path (read-only) vs. reading & writing
    atomically through LocalIcebergCatalog.

    Expected return keys:
        - direct_read_count: int
        - direct_write_blocked: bool
        - catalog_count_after_write: int
        - catalog_snapshot_advanced: bool
    """
    base_dir = _base_dir(warehouse_dir)
    catalog = LocalIcebergCatalog(base_dir)
    table = catalog.create_table(TABLE_NAME, format_version=2)
    snap_before, _ = table.append_rows(_load_chunks("logix_corpus_v1.json"))

    # Duong 1: doc thang file metadata (giong iceberg_scan(path)) -> chi doc, khong ghi duoc
    direct_reader = DirectPathTableReader(table.metadata_path)
    direct_rows = direct_reader.read_rows()
    try:
        direct_reader.write_rows([{"chunk_id": "CHUNK-DIRECT-X", "text": "should fail"}])
        direct_write_blocked = False
    except PermissionError:
        direct_write_blocked = True

    # Duong 2: di qua catalog -> ghi atomic (CAS tren con tro metadata), snapshot tien len
    cat_table = catalog.load_table(TABLE_NAME)
    extra_chunk = {
        "doc_id": "POL-COD-01",
        "doc_version": 1,
        "team": "dispatch",
        "depot_id": "HN-CG",
        "region": "HN-NORTH",
        "chunk_id": "CHUNK-COD-01C",
        "text": "Chunk bo sung ghi qua catalog cho drill M2.",
    }
    extra_chunk["chunk_hash"] = compute_chunk_hash(extra_chunk["text"])
    snap_after, _ = cat_table.append_rows([extra_chunk])
    after_rows = cat_table.read_rows()

    return {
        "direct_read_count": len(direct_rows),
        "direct_write_blocked": direct_write_blocked,
        "catalog_count_after_write": len(after_rows),
        "catalog_snapshot_advanced": snap_after > snap_before,
    }


# =============================================================================
# MILESTONE 3 (Core · 20m — Primary Grading Proof): Delete-But-Still-There
# =============================================================================
def run_delete_but_still_there_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """TODO 4: Prove that logical DELETE only hides a recalled chunk from the latest snapshot
    while keeping it readable in prior snapshots and physically on disk until BOTH
    `expire_snapshots(keep_last=1)` AND `remove_orphan_files()` run.

    Steps:
        1. Create table 'logix.policy_chunks', append `logix_corpus_v1.json`.
        2. Append `logix_recalled_chunk.json` (`CHUNK-RECALL-01`) in its own commit -> `(snap_before_delete, recall_file)`.
        3. Call `table.logical_delete(['CHUNK-RECALL-01'])` -> `snap_after_delete`.
        4. Verify:
           - `present_in_latest` is False
           - `present_in_prior_snapshot` is True (via Time Travel on `snap_before_delete`)
           - `physical_file_exists_after_delete` is True (`recall_file.exists()`)
        5. Call `table.expire_snapshots(keep_last=1)` -> check reading `snap_before_delete` raises KeyError
           (`prior_snapshot_readable_after_expire == False`), and verify `recall_file.exists()` is STILL True!
        6. Call `table.remove_orphan_files()` -> verify `physical_file_exists_after_orphan_cleanup == False`.
    """
    recall_id = "CHUNK-RECALL-01"
    base_dir = _base_dir(warehouse_dir)
    catalog = LocalIcebergCatalog(base_dir)
    table = catalog.create_table(TABLE_NAME, format_version=2)
    table.append_rows(_load_chunks("logix_corpus_v1.json"))

    # Chunk thu hoi nam trong commit rieng -> nam trong mot data file rieng (recall_file)
    snap_before_delete, recall_file = table.append_rows(_load_chunks("logix_recalled_chunk.json"))

    def has_recall(rows: List[Dict[str, Any]]) -> bool:
        return any(r.get("chunk_id") == recall_id for r in rows)

    # Pha 1 - xoa logic: snapshot moi an chunk, nhung snapshot cu va file van con
    table.logical_delete([recall_id])
    present_in_latest = has_recall(table.read_rows())
    present_in_prior = has_recall(table.read_rows(snapshot_id=snap_before_delete))
    exists_after_delete = recall_file.exists()

    # Pha 2 - expire: bo snapshot cu khoi metadata -> khong time travel duoc nua, file VAN con
    table.expire_snapshots(keep_last=1)
    try:
        table.read_rows(snapshot_id=snap_before_delete)
        prior_readable_after_expire = True
    except KeyError:
        prior_readable_after_expire = False
    exists_after_expire = recall_file.exists()

    # Pha 3 - orphan cleanup: xoa file vat ly khong con snapshot song nao tham chieu
    removed = table.remove_orphan_files()
    exists_after_cleanup = recall_file.exists()

    return {
        "present_in_latest": present_in_latest,
        "present_in_prior_snapshot": present_in_prior,
        "physical_file_exists_after_delete": exists_after_delete,
        "prior_snapshot_readable_after_expire": prior_readable_after_expire,
        "physical_file_exists_after_expire_before_orphan": exists_after_expire,
        "physical_file_exists_after_orphan_cleanup": exists_after_cleanup,
        "removed_orphan_files": removed,
    }


# =============================================================================
# MILESTONE 4 (Core · 25m — Primary Grading Proof): Hash-Keyed Incremental Re-Embed
# =============================================================================
def reembed_incremental(
    chunks: List[Dict[str, Any]],
    existing_embeddings: List[Dict[str, Any]],
    embedder: DeterministicMrlEmbedder,
    model_id: str,
    dimension: int,
) -> List[Dict[str, Any]]:
    """TODO 5: Incrementally embed ONLY chunks whose composite key
    `(chunk_hash, model_id, dimension)` does not yet exist in `existing_embeddings`.

    CRITICAL: Preserve ALL prior rows in `existing_embeddings` so old and new vectors
    coexist on separate rows during model/dimension cutover!
    """
    # Khoa da co: noi dung (hash) + model + dimension. Cung text nhung khac dimension -> khoa khac.
    seen_keys = {
        (str(row["chunk_hash"]), str(row["model_id"]), int(row["dimension"]))
        for row in existing_embeddings
    }
    # Giu TOAN BO hang cu de vector 64d va 128d cung ton tai trong luc cutover.
    output: List[Dict[str, Any]] = list(existing_embeddings)

    for chunk in chunks:
        c_hash = str(chunk.get("chunk_hash") or compute_chunk_hash(chunk["text"]))
        key = (c_hash, str(model_id), int(dimension))
        if key in seen_keys:
            continue  # noi dung chua doi -> dung lai vector, khong goi embedder
        vector = embedder.embed(chunk["text"], dimension=int(dimension))
        output.append(
            {
                "chunk_id": chunk.get("chunk_id"),
                "chunk_hash": c_hash,
                "model_id": str(model_id),
                "dimension": int(dimension),
                "vector": vector,
            }
        )
        seen_keys.add(key)
    return output


def run_hash_keyed_reembed_drill() -> Dict[str, Any]:
    """Run incremental re-embedding on v1 (8 chunks) -> v2 (2 changed chunks) -> MRL dim cutover (64 -> 128).

    Expected return keys:
        - initial_embed_calls: int          (should be 8)
        - incremental_embed_calls: int      (should be 2 — ONLY changed chunks!)
        - cutover_dim128_calls: int         (should be 8)
        - total_embedding_rows: int         (8 initial + 2 changed at dim64 + 8 at dim128 = 18)
        - has_both_dim64_and_dim128: bool   (True — vector coexistence!)
    """
    embedder = DeterministicMrlEmbedder()
    v1_chunks = json.loads((RAW_DATA_DIR / "logix_corpus_v1.json").read_text(encoding="utf-8"))
    v2_chunks = json.loads((RAW_DATA_DIR / "logix_corpus_v2_update.json").read_text(encoding="utf-8"))
    for c in v1_chunks:
        c["chunk_hash"] = compute_chunk_hash(c["text"])
    for c in v2_chunks:
        c["chunk_hash"] = compute_chunk_hash(c["text"])

    embedder.reset_counter()
    embs_v1 = reembed_incremental(v1_chunks, [], embedder, embedder.model_id, dimension=64)
    initial_calls = embedder.call_count

    embedder.reset_counter()
    embs_v2 = reembed_incremental(v2_chunks, embs_v1, embedder, embedder.model_id, dimension=64)
    incremental_calls = embedder.call_count

    embedder.reset_counter()
    embs_cutover = reembed_incremental(v2_chunks, embs_v2, embedder, embedder.model_id, dimension=128)
    cutover_calls = embedder.call_count

    dims_present = {int(r["dimension"]) for r in embs_cutover}
    return {
        "initial_embed_calls": initial_calls,
        "incremental_embed_calls": incremental_calls,
        "cutover_dim128_calls": cutover_calls,
        "total_embedding_rows": len(embs_cutover),
        "has_both_dim64_and_dim128": (64 in dims_present and 128 in dims_present),
    }


# =============================================================================
# MILESTONE 5 (Core · 10m): Partition Pruning (bucket + truncate)
# =============================================================================
def run_partition_pruning_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """TODO 6: Create a partitioned table with `bucket(4, depot_id)` and `truncate(2, region)`,
    append each document's chunks into separate data files by depot/region, and verify
    `explain_pruning(region_prefix='HN', depot_id='HN-CG')` skips non-matching files (`files_pruned >= 2`).
    """
    base_dir = _base_dir(warehouse_dir)
    catalog = LocalIcebergCatalog(base_dir)
    table = catalog.create_table(
        "logix.policy_chunks_partitioned",
        format_version=2,
        partition_spec={"depot_buckets": 4, "region_truncate": 2},
    )

    # Moi buu cuc mot lan append -> 4 data file, moi file co partition summary rieng trong manifest
    by_depot: Dict[str, List[Dict[str, Any]]] = {}
    for chunk in _load_chunks("logix_corpus_v1.json"):
        by_depot.setdefault(chunk["depot_id"], []).append(chunk)
    for depot_rows in by_depot.values():
        table.append_rows(depot_rows)

    # Planner so bucket(depot_id) va truncate(region) voi summary -> bo qua file chac chan khong khop
    plan = table.explain_pruning(region_prefix="HN", depot_id="HN-CG")
    return {
        "total_files": plan["total_files"],
        "files_scanned": plan["files_scanned"],
        "files_pruned": plan["files_pruned"],
        "matched_chunk_ids": sorted(r["chunk_id"] for r in plan["matched_rows"]),
    }


# =============================================================================
# STRETCH S1 (Bonus / Integrated): Iceberg v2 -> v3 Upgrade Drill (Puffin DV + _row_id)
# =============================================================================
def run_v2_to_v3_upgrade_drill(warehouse_dir: Optional[Path] = None) -> Dict[str, Any]:
    """TODO 7: Start with a format-version=2 table, commit snap_v2, upgrade to format-version=3,
    perform a logical delete (writing a JSON sidecar simulating a deletion vector) creating snap_v3,
    and verify Time Travel works across BOTH v2 and v3 snapshots.
    """
    base_dir = _base_dir(warehouse_dir)
    catalog = LocalIcebergCatalog(base_dir)
    table = catalog.create_table("logix.policy_v2_to_v3", format_version=2)

    # 1) Bang v2: nap 8 chunk corpus v1 -> snap_v2
    snap_v2, _ = table.append_rows(_load_chunks("logix_corpus_v1.json"))

    # 2) Nang metadata len format-version 3 (bat row lineage _row_id)
    format_version = table.upgrade_to_v3()

    # 3) Xoa logic 1 chunk o v3 -> engine ghi sidecar puffin/dv-*.json -> snap_v3
    snap_v3 = table.logical_delete(["CHUNK-SLA-04B"])

    # 4) Time travel ca hai snapshot; doc snapshot cu khong bi anh huong boi DV moi
    rows_v2 = table.read_rows(snapshot_id=snap_v2)
    rows_v3 = table.read_rows(snapshot_id=snap_v3)
    dv_files = sorted(table.table_dir.glob("puffin/dv-*.json"))

    return {
        "format_version_after_upgrade": format_version,
        "v2_snapshot_count": len(rows_v2),
        "v3_snapshot_count": len(rows_v3),
        "puffin_dv_created": len(dv_files) > 0,
        "row_ids_present": bool(rows_v3) and all("_row_id" in r for r in rows_v3),
        "snap_v2": snap_v2,
        "snap_v3": snap_v3,
        "deleted_chunk_ids": sorted(
            {r["chunk_id"] for r in rows_v2} - {r["chunk_id"] for r in rows_v3}
        ),
        "dv_files": [str(p.relative_to(table.table_dir)) for p in dv_files],
    }


def main() -> None:
    """Smoke runner so the starter executes cleanly out of the box (Gate G7)."""
    print("=== LAB 19 Smoke Run (Starter Template) ===")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        m1 = run_time_travel_proof(base / "m1")
        print(f"[M1 Time Travel]        read_did_not_rollback={m1['read_did_not_rollback']}")
        m2 = run_direct_vs_catalog_drill(base / "m2")
        print(f"[M2 Direct vs Catalog]  direct_write_blocked={m2['direct_write_blocked']}")
        m3 = run_delete_but_still_there_drill(base / "m3")
        print(
            f"[M3 Delete-Still-There] exists_after_delete={m3['physical_file_exists_after_delete']} "
            f"| exists_after_purge={m3['physical_file_exists_after_orphan_cleanup']}"
        )
        m4 = run_hash_keyed_reembed_drill()
        print(
            f"[M4 Hash Re-Embed]      initial={m4['initial_embed_calls']} "
            f"| incremental={m4['incremental_embed_calls']}"
        )
        m5 = run_partition_pruning_drill(base / "m5")
        print(f"[M5 Partition Pruning]  files_pruned={m5['files_pruned']}")
        s1 = run_v2_to_v3_upgrade_drill(base / "s1")
        print(f"[S1 Iceberg v2 -> v3]   format_version={s1['format_version_after_upgrade']}")
    print("Starter template ran cleanly without crashing. Now complete TODO 1-7!")


if __name__ == "__main__":
    main()

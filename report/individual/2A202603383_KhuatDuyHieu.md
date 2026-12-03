# Báo cáo cá nhân — Lab 19

> **DRAFT** — các số liệu ở mục 1–3 lấy từ lần chạy thật ngày 03/12/2026. Các chỗ đánh dấu `[TỰ VIẾT]` cần bạn tự trình bày bằng lời của mình (theo yêu cầu của mẫu báo cáo / docs/RULES.md).

## 1. Thông tin

- Họ và tên: Khuất Duy Hiếu  `[kiểm tra lại dấu]`
- MSSV: 2A202603383
- Lớp: `[TỰ ĐIỀN]`
- Repo bài nộp: `K5-L3L4-Track2-DAY19-KhuatDuyHieu-2A202603383-Lakehouse-AI-Data` (GitHub: KhuatHieu)
- Commit được nộp: `b51a8ca` (code M1–M5) — `[cập nhật hash commit cuối chứa log + báo cáo]`
- Môi trường: Python 3.15.2, Linux 7.3.6 (Fedora 45), numpy 2.5.5, pytest 8.4.2 (venv `.venv`)

## 2. Tóm tắt cách làm

Hoàn thành TODO 1–6 trong `lab/src/template.py` (5 milestone core), mỗi milestone một commit:

| Milestone | Commit | Hàm |
|---|---|---|
| M1 | `ef294e3` | `build_run_manifest`, `run_time_travel_proof` |
| M2 | `8a54a26` | `run_direct_vs_catalog_drill` |
| M3 | `04a3fc2` | `run_delete_but_still_there_drill` |
| M4 | `6860f99` | `reembed_incremental` |
| M5 | `b51a8ca` | `run_partition_pruning_drill` |

Stretch S1 (TODO 7, `run_v2_to_v3_upgrade_drill`) **chưa làm**.

`[TỰ VIẾT: 3–5 câu mô tả ý tưởng chung — ghim snapshot bằng manifest, đọc theo snapshot thay vì rollback, delete logic vs vật lý, khóa (chunk_hash, model_id, dimension).]`

Giới hạn mô phỏng: engine dùng JSON/JSONL mô phỏng một số khái niệm Iceberg v2/v3, không tạo bảng Iceberg chuẩn để DuckDB/Spark đọc; embedder là test double bằng hash, không phải model Qwen thật.

## 3. Kết quả và bằng chứng

Lệnh đã chạy từ root repo:

```bash
python lab/tools/check_frozen.py
# FROZEN OK: 17/17 protected files match.

python lab/src/template.py   # smoke, exit 0

set -o pipefail
python lab/tools/test_lab.py lab/tests/autograder -q -m "not stretch" 2>&1 | tee lab/results/pytest-core.txt
# 8 passed, 2 deselected in 0.15s   (exit 0)

python lab/tools/test_lab.py lab/tests/test_edge_cases.py lab/tests/test_frozen.py -q 2>&1 | tee lab/results/pytest-edge.txt
# 20 passed in 0.57s   (exit 0)
```

Log: [`lab/results/pytest-core.txt`](../../lab/results/pytest-core.txt), [`lab/results/pytest-edge.txt`](../../lab/results/pytest-edge.txt). Manifest: [`lab/results/run_manifest.json`](../../lab/results/run_manifest.json) (tạo bằng lệnh sao chép trong `docs/student_guide.md`). Code: [`lab/src/template.py`](../../lab/src/template.py).

2 test bị deselect là 2 test stretch S1.

### M1 — Time Travel và Run Manifest

Kết quả `run_time_travel_proof` quan sát được:

| Trường | Giá trị |
|---|---|
| `snap_v1` / `snap_v2` | 1001 / 1002 |
| `current_snapshot_after_time_travel` | 1002 |
| `historical_cod_text` | "...Phi dich vu COD ap dung la **1.5%** gia tri don hang..." |
| `latest_cod_text` | "...Phi dich vu COD cap nhat thanh **2.0%**..." |
| `historical_chunk_hashes` | 8 hash |
| `read_did_not_rollback` | `True` |

`run_manifest.json`:

```json
{
  "run_id": "run-ops-001",
  "table_name": "logix.policy_chunks",
  "snapshot_id": 1001,
  "model_id": "Qwen3-Embedding-0.6B-LocalZeroKey",
  "dimension": 64,
  "prompt_version": "ops-assistant-v2.3",
  "index_version": "cosine-mrl64-v1"
}
```

`[TỰ VIẾT: giải thích vì sao đọc snapshot 1001 qua manifest tái lập được đầu vào index cũ mà bảng vẫn ở 1002.]`

### M2 — Direct Path và Catalog

| Trường | Giá trị |
|---|---|
| `direct_read_count` | 8 |
| `direct_write_blocked` | `True` (PermissionError) |
| `catalog_count_after_write` | 9 |
| `catalog_snapshot_advanced` | `True` |

`[TỰ VIẾT: vai trò control plane của catalog — vì sao ghi phải đi qua catalog.]`

### M3 — Delete-But-Still-There

| Pha | Trường | Giá trị |
|---|---|---|
| Sau `logical_delete` | `present_in_latest` | `False` |
| | `present_in_prior_snapshot` | `True` |
| | `physical_file_exists_after_delete` | `True` |
| Sau `expire_snapshots(keep_last=1)` | `prior_snapshot_readable_after_expire` | `False` |
| | `physical_file_exists_after_expire_before_orphan` | `True` |
| Sau `remove_orphan_files()` | `physical_file_exists_after_orphan_cleanup` | `False` |
| | `removed_orphan_files` | `['data/part-<hash>.jsonl']` (1 file) |

`[TỰ VIẾT: ý nghĩa với yêu cầu thu hồi/xóa dữ liệu — DELETE chưa đủ, cần expire + orphan cleanup.]`

### M4 — Hash-Keyed Incremental Re-Embed

| Trường | Giá trị |
|---|---|
| `initial_embed_calls` | 8 |
| `incremental_embed_calls` | 2 |
| `cutover_dim128_calls` | 8 |
| `total_embedding_rows` | 18 |
| `has_both_dim64_and_dim128` | `True` |

`[TỰ VIẾT: vì sao chỉ 2 lần gọi; vì sao giữ lại vector cũ (output = list(existing)) khi cutover 64→128.]`

### M5 — Partition Pruning

Query `region_prefix="HN", depot_id="HN-CG"`:

| Trường | Giá trị |
|---|---|
| `total_files` | 4 |
| `files_scanned` | 1 |
| `files_pruned` | 3 |
| `matched_chunk_ids` | `CHUNK-COD-01A`, `CHUNK-COD-01B` |

`[TỰ VIẾT: partition spec bucket(4, depot_id) + truncate(2, region) giúp bỏ qua file thế nào.]`

### Stretch S1: v2→v3 (tùy chọn, +5)

Không làm. TODO 7 vẫn là starter; chạy thử `-m stretch` cho 2 failed (`v2_snapshot_count - v3_snapshot_count == 0`, kỳ vọng 1). Không lưu `pytest-stretch.txt`.

## 4. Quyết định kỹ thuật

`[TỰ VIẾT: chọn một quyết định, ví dụ khóa tổ hợp (chunk_hash, model_id, dimension) ở M4, hoặc tách recalled chunk thành commit riêng ở M3. Nêu đầu vào/đầu ra, đánh đổi, và khác biệt giữa production Iceberg và engine mô phỏng.]`

## 5. Khó khăn và cách xử lý

`[TỰ VIẾT: lỗi thực tế bạn gặp khi làm TODO, cách tái hiện, sửa và kiểm tra lại.]`

## 6. Tự đánh giá và sử dụng AI

| Tiêu chí | Điểm tối đa | Tự đánh giá | Bằng chứng |
|---|---:|---|---|
| CP1 / M1 | 25 | Đạt | test M1 pass, `run_manifest.json`, commit `ef294e3` |
| CP2 / M2 | 10 | Đạt | test M2 pass, commit `8a54a26` |
| CP3 / M3 | 25 | Đạt | test M3 pass, commit `04a3fc2` |
| CP4 / M4 | 25 | Đạt | test M4 pass, commit `6860f99` |
| CP5 / M5 | 15 | Đạt | test M5 pass, commit `b51a8ca` |
| S1 (bonus) | +5 | Không làm | — |

Chưa đạt: Stretch S1.

Sử dụng AI:
- Claude Code: chạy check FROZEN, smoke, pytest core/edge và lưu log vào `lab/results`; tạo `run_manifest.json` bằng lệnh trong hướng dẫn; dựng khung báo cáo và điền số liệu từ output thật.
- `[TỰ VIẾT: AI có hỗ trợ gì khi viết code TODO 1–6 không; bạn tự kiểm chứng ra sao.]`

## 7. Tài liệu tham khảo

- `docs/student_guide.md`, `docs/CHECKPOINTS.md`, `docs/RUBRIC.md` của đề bài.
- `docs/references/README.md`, `docs/references/duckdb/iceberg_duckdb_reference.sql`.
- `[bổ sung nguồn ngoài nếu có]`

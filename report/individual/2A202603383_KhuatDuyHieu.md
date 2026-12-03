# Báo cáo cá nhân — Lab 19

> **DRAFT** — các số liệu ở mục 1–3 lấy từ lần chạy thật ngày 03/12/2026. Các đoạn giải thích là bản nháp cần rà soát và diễn đạt lại bằng lời của mình theo `docs/RULES.md`.

## 1. Thông tin

- Họ và tên: Khuất Duy Hiếu
- MSSV: 2A202603383
- Lớp: L3L4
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

Stretch S1 (TODO 7, `run_v2_to_v3_upgrade_drill`) đã làm, commit `[TỰ ĐIỀN hash commit S1]`.

Em dùng run manifest để ghim snapshot và cấu hình của lần lập chỉ mục. Khi cần tái lập đầu vào, em đọc đúng snapshot bằng time travel và giữ nguyên snapshot hiện tại của bảng. Lab kiểm tra riêng việc ẩn dữ liệu bằng xóa logic và việc dọn file vật lý. Với embedding, em dùng khóa `(chunk_hash, model_id, dimension)` để tái sử dụng vector đã có.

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

python lab/tools/test_lab.py lab/tests/autograder -m stretch -q 2>&1 | tee lab/results/pytest-stretch.txt
# 2 passed, 8 deselected in 0.10s   (exit 0)
```

Log: [`lab/results/pytest-core.txt`](../../lab/results/pytest-core.txt), [`lab/results/pytest-edge.txt`](../../lab/results/pytest-edge.txt), [`lab/results/pytest-stretch.txt`](../../lab/results/pytest-stretch.txt). Manifest: [`lab/results/run_manifest.json`](../../lab/results/run_manifest.json) (tạo bằng lệnh sao chép trong `docs/student_guide.md`). Code: [`lab/src/template.py`](../../lab/src/template.py).

2 test bị deselect trong lần chạy core là 2 test stretch S1, được chạy riêng bằng `-m stretch`.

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

Manifest ghim snapshot `1001`, nên em lấy lại đúng 8 chunk đầu vào của index cũ, gồm nội dung COD với mức phí 1,5%. Time travel chỉ đọc snapshot đó, còn snapshot hiện tại của bảng vẫn là `1002`.

### M2 — Direct Path và Catalog

| Trường | Giá trị |
|---|---|
| `direct_read_count` | 8 |
| `direct_write_blocked` | `True` (PermissionError) |
| `catalog_count_after_write` | 9 |
| `catalog_snapshot_advanced` | `True` |

Catalog quản lý con trỏ metadata của bảng. Ghi qua catalog cho phép cập nhật con trỏ một cách nguyên tử để công bố snapshot mới. Đường dẫn trực tiếp trong lab chỉ dùng để đọc.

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

Sau `DELETE`, chunk thu hồi biến mất khỏi snapshot mới nhất nhưng vẫn đọc được từ snapshot cũ. Trong lab, `expire_snapshots()` loại snapshot cũ khỏi lịch sử truy cập. Sau đó, `remove_orphan_files()` xóa file khi các snapshot còn giữ đều đã thôi tham chiếu tới nó.

### M4 — Hash-Keyed Incremental Re-Embed

| Trường | Giá trị |
|---|---|
| `initial_embed_calls` | 8 |
| `incremental_embed_calls` | 2 |
| `cutover_dim128_calls` | 8 |
| `total_embedding_rows` | 18 |
| `has_both_dim64_and_dim128` | `True` |

Chỉ hai chunk đổi nội dung nên chỉ phát sinh hai lần gọi embedder ở 64 chiều. Khi chuyển sang 128 chiều, `list(existing_embeddings)` giữ các vector cũ để index 64 chiều vẫn dùng được trong lúc chuẩn bị index mới.

### M5 — Partition Pruning

Query `region_prefix="HN", depot_id="HN-CG"`:

| Trường | Giá trị |
|---|---|
| `total_files` | 4 |
| `files_scanned` | 1 |
| `files_pruned` | 3 |
| `matched_chunk_ids` | `CHUNK-COD-01A`, `CHUNK-COD-01B` |

Engine dùng `bucket(4, depot_id)` để tính bucket của `HN-CG` và `truncate(2, region)` để phân vùng theo tiền tố như `HN`. Khi đối chiếu hai giá trị với metadata phân vùng, engine loại được 3 trong 4 file và áp dụng điều kiện truy vấn trên các dòng của file còn lại.

### Stretch S1: v2→v3 (tùy chọn, +5)

Các bước: tạo bảng `logix.policy_v2_to_v3` ở `format_version=2`, nạp 8 chunk từ `logix_corpus_v1.json` (`snap_v2`), gọi `upgrade_to_v3()`, rồi `logical_delete(["CHUNK-SLA-04B"])` (`snap_v3`). Sau đó đọc theo time travel cả hai snapshot.

Kết quả `run_v2_to_v3_upgrade_drill` quan sát được:

| Trường | Giá trị |
|---|---|
| `format_version_after_upgrade` | 3 |
| `snap_v2` / `snap_v3` | 1001 / 1002 |
| `v2_snapshot_count` / `v3_snapshot_count` | 8 / 7 |
| `deleted_chunk_ids` (v2 − v3) | `CHUNK-SLA-04B` |
| `row_ids_present` | `True` |
| `puffin_dv_created` | `True` (1 file `puffin/dv-<uid>-0.json`) |

Nội dung sidecar: `{"format": "iceberg-v3-puffin-dv", "referenced_data_file": "data/part-<uid>.jsonl", "deleted_row_ids": [8]}`. Sidecar chỉ ghi `_row_id` bị xóa và trỏ tới data file gốc. Data file không bị viết lại. Đây là JSON mô phỏng vai trò deletion vector, không phải file Puffin nhị phân chuẩn. Metadata cuối có `format-version: 3`.

Snapshot v2 vẫn trả về 8 dòng vì lần xóa chỉ có hiệu lực trong snapshot v3. Engine mô phỏng dùng `_row_id` trong sidecar JSON để xác định dòng bị xóa. Iceberg v3 chuẩn ghi vị trí dòng bị xóa bằng bitmap trong Puffin. Ở v2, position delete ghi đường dẫn file và vị trí dòng, còn equality delete khớp theo giá trị cột. [Đặc tả Apache Iceberg](https://iceberg.apache.org/spec/#delete-formats)

## 4. Quyết định kỹ thuật

Em chọn khóa `(chunk_hash, model_id, dimension)` để xác định vector có thể tái sử dụng. Hàm nhận danh sách chunk và embedding hiện có, rồi trả về danh sách giữ các vector cũ và bổ sung vector cho những khóa còn thiếu. Cách này giảm số lần gọi embedder và cần thêm dung lượng để giữ cả hai cấu hình trong lúc chuyển đổi. Lab xử lý danh sách trong bộ nhớ. Khi triển khai với Iceberg, các bản ghi embedding có thể được lưu vào bảng và mỗi lần commit tạo một snapshot.

## 5. Khó khăn và cách xử lý

## 6. Tự đánh giá và sử dụng AI

| Tiêu chí | Điểm tối đa | Tự đánh giá | Bằng chứng |
|---|---:|---|---|
| CP1 / M1 | 25 | Đạt | test M1 pass, `run_manifest.json`, commit `ef294e3` |
| CP2 / M2 | 10 | Đạt | test M2 pass, commit `8a54a26` |
| CP3 / M3 | 25 | Đạt | test M3 pass, commit `04a3fc2` |
| CP4 / M4 | 25 | Đạt | test M4 pass, commit `6860f99` |
| CP5 / M5 | 15 | Đạt | test M5 pass, commit `b51a8ca` |
| S1 (bonus) | +5 | Đạt | 2 test stretch pass, `pytest-stretch.txt`, commit `[TỰ ĐIỀN]` |

Đã làm đủ M1–M5 và S1.

Sử dụng AI:
- Claude Code: chạy check FROZEN, smoke, pytest core/edge và lưu log vào `lab/results` (gồm `pytest-stretch.txt`); viết TODO 7 (S1); tạo `run_manifest.json` bằng lệnh trong hướng dẫn; dựng khung báo cáo và điền số liệu từ output thật.

## 7. Tài liệu tham khảo

- `docs/student_guide.md`, `docs/CHECKPOINTS.md`, `docs/RUBRIC.md` của đề bài.
- `docs/references/README.md`, `docs/references/duckdb/iceberg_duckdb_reference.sql`.
- `[bổ sung nguồn ngoài nếu có]`

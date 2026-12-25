from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np
import onnx
from onnx import checker
import onnxruntime as ort

from run_stage2_44_onnx_export import (
    CKPT_BEST_PT,
    EXPECTED_VAL_COUNT,
    EXPORTS_DIR,
    MAPPING_JSON,
    OPSET_VERSION,
    OUT_BENCH_CSV,
    OUT_CMP_MD,
    OUT_EXPORT_CFG,
    OUT_MODEL_META,
    OUT_ONNX,
    OUT_ONNX_SHA,
    OUT_VAL_MD,
    preprocess_val_dataset,
)
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


class TestStage244OnnxExport(unittest.TestCase):
    def test_01_protected_hashes_and_deliverables_exist(self):
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.is_file(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp_h.lower())

        for p in [OUT_ONNX, OUT_ONNX_SHA, OUT_EXPORT_CFG, OUT_MODEL_META, OUT_BENCH_CSV, OUT_CMP_MD, OUT_VAL_MD]:
            self.assertTrue(p.is_file(), f"Missing Stage 2.44 deliverable: {p}")

        self.assertEqual([p for p in EXPORTS_DIR.glob("*.data") if p.is_file()], [], "No external .data sidecar allowed")

        sha_lines = {line.split()[1]: line.split()[0] for line in OUT_ONNX_SHA.read_text(encoding="utf-8").splitlines() if line.strip()}
        self.assertEqual(sha256_file(OUT_ONNX).lower(), sha_lines[OUT_ONNX.name].lower())
        self.assertEqual(sha256_file(CKPT_BEST_PT).lower(), sha_lines[CKPT_BEST_PT.name].lower())

    def test_02_onnx_graph_opset_shape_and_metadata_valid(self):
        proto = onnx.load(str(OUT_ONNX), load_external_data=True)
        checker.check_model(proto, full_check=True)
        self.assertEqual(proto.opset_import[0].version, OPSET_VERSION)

        cfg = json.loads(OUT_EXPORT_CFG.read_text(encoding="utf-8"))
        meta = json.loads(OUT_MODEL_META.read_text(encoding="utf-8"))
        mapping = json.loads(MAPPING_JSON.read_text(encoding="utf-8"))

        self.assertFalse(cfg["quantized"])
        self.assertEqual(cfg["precision"], "FP32")
        self.assertFalse(cfg["test_set_touched"])
        self.assertEqual(cfg["input_tensor"]["shape"], [1, 3, 224, 224])
        self.assertEqual(cfg["output_tensor"]["shape"], [1, 15])
        self.assertEqual(meta["num_classes"], 15)
        self.assertEqual(meta["class_to_idx"], mapping["class_to_idx"])

        bench_rows = read_csv_rows(OUT_BENCH_CSV)
        self.assertGreaterEqual(len(bench_rows), 2)
        for r in bench_rows:
            self.assertGreater(float(r["avg_latency_ms"]), 0.0)
            self.assertGreater(float(r["peak_rss_mb"]), 0.0)

    def test_03_ort_smoke_inference_valid_probabilities_and_no_nan(self):
        mapping = json.loads(MAPPING_JSON.read_text(encoding="utf-8"))
        x_val, _, _ = preprocess_val_dataset(mapping)
        self.assertEqual(x_val.shape, (EXPECTED_VAL_COUNT, 3, 224, 224))

        sess = ort.InferenceSession(str(OUT_ONNX), providers=["CPUExecutionProvider"])
        in_name = sess.get_inputs()[0].name
        for i in range(10):
            out = sess.run(None, {in_name: x_val[i : i + 1]})[0]
            self.assertEqual(out.shape, (1, 15))
            self.assertTrue(np.isfinite(out).all())
            e = np.exp(out - np.max(out, axis=1, keepdims=True))
            probs = e / np.sum(e, axis=1, keepdims=True)
            self.assertTrue(np.allclose(probs.sum(axis=1), 1.0, atol=1e-5))
            self.assertTrue((probs >= 0.0).all() and (probs <= 1.0).all())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage244OnnxExport)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)

from __future__ import annotations

import argparse
import csv
import ctypes
import json
import random
import time
import traceback
from pathlib import Path
from PIL import Image, ImageOps

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
import torchvision.models as M
import torchvision.transforms as T

from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


AI_ROOT = Path(r"J:\Nutriscan\ai_model")
MODEL_V2_DIR = AI_ROOT / "models" / "food_recognition_v2_mobilenetv3"
DEFAULT_CONFIG_PATH = MODEL_V2_DIR / "training_config_snapshot.json"
DEFAULT_MAPPING_PATH = MODEL_V2_DIR / "class_mapping.json"

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class FoodManifestDataset(Dataset):
    """Manifest-backed dataset reading verified Stage 2.40 split rows."""

    def __init__(self, manifest_path: Path, class_to_idx: dict[str, int], transform: T.Compose):
        self.rows = read_csv_rows(manifest_path)
        self.class_to_idx = class_to_idx
        self.transform = transform

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int):
        r = self.rows[idx]
        with Image.open(r["local_image_path"]) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
        return self.transform(rgb), self.class_to_idx[r["food_label"]]


def get_process_rss_mb() -> float:
    """Measure current process working set RSS memory in MB on Windows."""
    try:
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        h = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            return round(pmc.WorkingSetSize / (1024 * 1024), 1)
    except Exception:
        pass
    return 0.0


def set_deterministic_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def verify_protected_hashes_and_cache(cfg: dict) -> Path:
    for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items():
        p = Path(p_str)
        if not p.is_file() or sha256_file(p).lower() != exp_h.lower():
            raise RuntimeError(f"Protected baseline hash check failed on {p_str}")

    ckpt_info = cfg["pretrained_checkpoint"]
    ckpt_p = Path(ckpt_info["local_cache_path"])
    if not ckpt_p.is_file():
        raise RuntimeError(f"Cached pretrained checkpoint missing: {ckpt_p}")
    if sha256_file(ckpt_p).lower() != ckpt_info["local_cache_sha256"].lower():
        raise RuntimeError(f"Cached pretrained checkpoint SHA-256 mismatch: {ckpt_p}")
    return ckpt_p


def build_offline_mobilenet_v3_large(pretrained_ckpt: Path, num_classes: int) -> nn.Module:
    """Instantiate MobileNetV3-Large from local verified checkpoint without any network access."""
    model = M.mobilenet_v3_large(weights=None)
    state = torch.load(pretrained_ckpt, map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)
    in_features = model.classifier[3].in_features
    model.classifier[3] = nn.Linear(in_features, num_classes)
    return model


def build_transforms(img_size: int) -> tuple[T.Compose, T.Compose]:
    train_tf = T.Compose([
        T.RandomResizedCrop(img_size, scale=(0.75, 1.0)),
        T.RandomHorizontalFlip(p=0.5),
        T.RandomRotation(degrees=12),
        T.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.15, hue=0.03),
        T.ToTensor(),
        T.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])
    eval_tf = T.Compose([
        T.Resize(256),
        T.CenterCrop(img_size),
        T.ToTensor(),
        T.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])
    return train_tf, eval_tf


def compute_classification_metrics(y_true: list[int], y_pred: list[int], num_classes: int) -> dict:
    cm = np.zeros((num_classes, num_classes), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[t, p] += 1
    per_class = []
    f1s = []
    supports = []
    for c in range(num_classes):
        tp = int(cm[c, c])
        fp = int(cm[:, c].sum() - tp)
        fn = int(cm[c, :].sum() - tp)
        sup = int(cm[c, :].sum())
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_class.append({
            "class_index": c, "support": sup, "tp": tp, "fp": fp, "fn": fn,
            "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
        })
        f1s.append(f1)
        supports.append(sup)
    acc = float(np.trace(cm) / max(1, cm.sum()))
    macro_f1 = float(np.mean(f1s))
    weighted_f1 = float(np.average(f1s, weights=supports)) if sum(supports) > 0 else 0.0
    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
    }


@torch.no_grad()
def evaluate_loader(model: nn.Module, loader: DataLoader, criterion: nn.Module, num_classes: int) -> dict:
    model.eval()
    total_loss = 0.0
    total_n = 0
    y_true: list[int] = []
    y_pred: list[int] = []
    top3_hits = 0
    for xb, yb in loader:
        logits = model(xb)
        loss = criterion(logits, yb)
        bs = yb.size(0)
        total_loss += float(loss.item()) * bs
        total_n += bs
        preds = logits.argmax(dim=1)
        y_true.extend(yb.tolist())
        y_pred.extend(preds.tolist())
        top3 = logits.topk(min(3, num_classes), dim=1).indices
        top3_hits += int((top3 == yb.unsqueeze(1)).any(dim=1).sum().item())
    m = compute_classification_metrics(y_true, y_pred, num_classes)
    m["loss"] = round(total_loss / max(1, total_n), 5)
    m["top3_accuracy"] = round(top3_hits / max(1, total_n), 4)
    m["total_samples"] = total_n
    return m


def save_checkpoint(path: Path, model: nn.Module, epoch: int, val_m: dict, cfg: dict, class_to_idx: dict[str, int]) -> None:
    tmp = path.with_suffix(".pt.tmp")
    torch.save({
        "epoch": epoch,
        "model_state_dict": model.state_dict(),
        "val_macro_f1": val_m["macro_f1"],
        "val_accuracy": val_m["accuracy"],
        "val_loss": val_m["loss"],
        "class_to_idx": class_to_idx,
        "config": cfg,
        "saved_at": now_iso(),
    }, tmp)
    tmp.replace(path)


def run_dry_setup_check(cfg: dict, mapping: dict) -> None:
    ckpt_p = verify_protected_hashes_and_cache(cfg)
    c2i = mapping["class_to_idx"]
    model = build_offline_mobilenet_v3_large(ckpt_p, len(c2i))
    param_count = sum(p.numel() for p in model.parameters())
    tr_rows = read_csv_rows(Path(cfg["dataset"]["splits"]["train"]["manifest"]))
    va_rows = read_csv_rows(Path(cfg["dataset"]["splits"]["val"]["manifest"]))
    te_rows = read_csv_rows(Path(cfg["dataset"]["splits"]["test"]["manifest"]))
    print(
        f"DRY_RUN_VERIFY_OK params={param_count} classes={len(c2i)} train={len(tr_rows)} val={len(va_rows)} test={len(te_rows)} offline_ckpt=OK",
        flush=True,
    )


def run_training(cfg: dict, mapping: dict) -> None:
    run_wall_start = time.perf_counter()
    ckpt_p = verify_protected_hashes_and_cache(cfg)
    tcfg = cfg["training"]
    sched = tcfg["schedule"]
    es_cfg = tcfg["early_stopping"]
    out_p = cfg["output_paths"]
    c2i = mapping["class_to_idx"]
    idx_to_class = mapping["idx_to_class"]
    num_classes = len(c2i)

    reports_dir = Path(out_p["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    log_path = reports_dir / "training.log"

    def log_line(msg: str) -> None:
        line = f"[{now_iso()}] {msg}"
        print(line, flush=True)
        with log_path.open("a", encoding="utf-8") as lf:
            lf.write(line + "\n")

    set_deterministic_seed(int(cfg["random_seed"]))
    torch.set_num_threads(int(tcfg["torch_num_threads"]))

    img_h, _img_w = tcfg["input_image_size"]
    train_tf, eval_tf = build_transforms(int(img_h))

    # ONLY load train & val manifests during training/tuning (test set stays untouched)
    tr_ds = FoodManifestDataset(Path(cfg["dataset"]["splits"]["train"]["manifest"]), c2i, train_tf)
    va_ds = FoodManifestDataset(Path(cfg["dataset"]["splits"]["val"]["manifest"]), c2i, eval_tf)

    bs = int(tcfg["batch_size"])
    g = torch.Generator().manual_seed(int(cfg["random_seed"]))
    tr_loader = DataLoader(tr_ds, batch_size=bs, shuffle=True, num_workers=0, generator=g)
    va_loader = DataLoader(va_ds, batch_size=bs, shuffle=False, num_workers=0)

    weights_vec = torch.tensor([float(tcfg["inv_sqrt_class_weights"][idx_to_class[str(i)]]) for i in range(num_classes)], dtype=torch.float32)
    criterion = nn.CrossEntropyLoss(weight=weights_vec, label_smoothing=0.1)

    model = build_offline_mobilenet_v3_large(ckpt_p, num_classes)
    best_ckpt = Path(out_p["best_checkpoint_path"])
    last_ckpt = Path(out_p["last_checkpoint_path"])
    hist_csv = Path(out_p["history_csv_path"])
    hist_json = Path(out_p["history_json_path"])

    log_line(
        f"Training started: mobilenet_v3_large (IMAGENET1K_V2 offline={ckpt_p.name}), "
        f"train={len(tr_ds)}, val={len(va_ds)}, batch_size={bs}, threads={tcfg['torch_num_threads']}, rss_mb={get_process_rss_mb()}"
    )

    history: list[dict] = []
    best_f1 = -1.0
    best_loss = float("inf")
    best_epoch = 0
    no_improve_p2 = 0

    def record_epoch(row: dict) -> None:
        history.append(row)
        write_csv_rows(hist_csv, list(history[0].keys()), [{k: str(v) for k, v in h.items()} for h in history])
        hist_json.write_text(json.dumps(history, indent=2), encoding="utf-8")
        log_line(
            f"ep={row['epoch']:02d} {row['phase']} tr_loss={row['train_loss']:.4f} tr_acc={row['train_acc']:.4f} "
            f"val_loss={row['val_loss']:.4f} val_acc={row['val_acc']:.4f} val_macro_f1={row['val_macro_f1']:.4f} "
            f"dt={row['epoch_seconds']:.2f}s rss={row['rss_mb']}MB best={row['is_best']}"
        )

    try:
        # Phase 1: Frozen backbone head warmup
        for p in model.features.parameters():
            p.requires_grad = False
        for p in model.classifier.parameters():
            p.requires_grad = True
        opt_p1 = torch.optim.AdamW(model.classifier.parameters(), lr=float(sched["phase_1_lr"]), weight_decay=float(tcfg["weight_decay"]))

        p1_epochs = int(sched["phase_1_head_warmup_epochs"])
        p2_epochs = int(sched["phase_2_finetune_max_epochs"])
        patience = int(es_cfg["patience_epochs"])
        min_delta = float(es_cfg["min_delta"])
        grad_clip = float(sched["grad_clip_norm"])

        for ep in range(1, p1_epochs + 1):
            t0 = time.perf_counter()
            cpu0 = time.process_time()
            model.train()
            model.features.eval()
            tr_loss_sum, tr_correct, tr_n = 0.0, 0, 0
            for xb, yb in tr_loader:
                opt_p1.zero_grad()
                logits = model(xb)
                loss = criterion(logits, yb)
                loss.backward()
                nn.utils.clip_grad_norm_(model.classifier.parameters(), grad_clip)
                opt_p1.step()
                n_b = yb.size(0)
                tr_loss_sum += float(loss.item()) * n_b
                tr_correct += int((logits.argmax(dim=1) == yb).sum().item())
                tr_n += n_b

            va_m = evaluate_loader(model, va_loader, criterion, num_classes)
            is_best = (va_m["macro_f1"] > best_f1 + min_delta) or (abs(va_m["macro_f1"] - best_f1) <= min_delta and va_m["loss"] < best_loss)
            if is_best:
                best_f1, best_loss, best_epoch = va_m["macro_f1"], va_m["loss"], ep
                save_checkpoint(best_ckpt, model, ep, va_m, cfg, c2i)
            save_checkpoint(last_ckpt, model, ep, va_m, cfg, c2i)
            record_epoch({
                "epoch": ep, "phase": "phase1_warmup",
                "train_loss": round(tr_loss_sum / tr_n, 5), "train_acc": round(tr_correct / tr_n, 4),
                "val_loss": va_m["loss"], "val_acc": va_m["accuracy"], "val_macro_f1": va_m["macro_f1"],
                "lr_head": float(sched["phase_1_lr"]), "lr_backbone": 0.0,
                "epoch_seconds": round(time.perf_counter() - t0, 2),
                "cpu_seconds": round(time.process_time() - cpu0, 2),
                "rss_mb": get_process_rss_mb(),
                "is_best": is_best,
            })

        # Phase 2: Unfreeze last 4 inverted residual blocks + classifier
        for p in model.features[-4:].parameters():
            p.requires_grad = True
        opt_p2 = torch.optim.AdamW([
            {"params": [p for p in model.features[-4:].parameters() if p.requires_grad], "lr": float(sched["phase_2_backbone_lr"])},
            {"params": list(model.classifier.parameters()), "lr": float(sched["phase_2_head_lr"])},
        ], weight_decay=float(tcfg["weight_decay"]))
        lr_sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p2, T_max=p2_epochs, eta_min=1e-6)

        for offset in range(1, p2_epochs + 1):
            ep = p1_epochs + offset
            t0 = time.perf_counter()
            cpu0 = time.process_time()
            model.train()
            model.features[:-4].eval()
            tr_loss_sum, tr_correct, tr_n = 0.0, 0, 0
            for xb, yb in tr_loader:
                opt_p2.zero_grad()
                logits = model(xb)
                loss = criterion(logits, yb)
                loss.backward()
                nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], grad_clip)
                opt_p2.step()
                n_b = yb.size(0)
                tr_loss_sum += float(loss.item()) * n_b
                tr_correct += int((logits.argmax(dim=1) == yb).sum().item())
                tr_n += n_b

            lr_sched.step()
            va_m = evaluate_loader(model, va_loader, criterion, num_classes)
            is_best = (va_m["macro_f1"] > best_f1 + min_delta) or (abs(va_m["macro_f1"] - best_f1) <= min_delta and va_m["loss"] < best_loss)
            if is_best:
                best_f1, best_loss, best_epoch = va_m["macro_f1"], va_m["loss"], ep
                no_improve_p2 = 0
                save_checkpoint(best_ckpt, model, ep, va_m, cfg, c2i)
            else:
                no_improve_p2 += 1
            save_checkpoint(last_ckpt, model, ep, va_m, cfg, c2i)
            record_epoch({
                "epoch": ep, "phase": "phase2_finetune",
                "train_loss": round(tr_loss_sum / tr_n, 5), "train_acc": round(tr_correct / tr_n, 4),
                "val_loss": va_m["loss"], "val_acc": va_m["accuracy"], "val_macro_f1": va_m["macro_f1"],
                "lr_head": round(opt_p2.param_groups[1]["lr"], 8), "lr_backbone": round(opt_p2.param_groups[0]["lr"], 8),
                "epoch_seconds": round(time.perf_counter() - t0, 2),
                "cpu_seconds": round(time.process_time() - cpu0, 2),
                "rss_mb": get_process_rss_mb(),
                "is_best": is_best,
            })
            if no_improve_p2 >= patience:
                log_line(f"Early stopping triggered at epoch {ep} (patience={patience} exhausted; best_epoch={best_epoch}, best_val_macro_f1={best_f1})")
                break
    except Exception as exc:
        err_msg = f"Training failed safely at epoch {len(history) + 1}: {exc}\n{traceback.format_exc()}"
        log_line(err_msg)
        (reports_dir / "training_error.txt").write_text(err_msg, encoding="utf-8")
        raise

    total_duration_s = round(time.perf_counter() - run_wall_start, 2)

    # One-shot held-out test set evaluation using best checkpoint ONLY
    best_blob = torch.load(best_ckpt, map_location="cpu", weights_only=True)
    model.load_state_dict(best_blob["model_state_dict"], strict=True)
    te_ds = FoodManifestDataset(Path(cfg["dataset"]["splits"]["test"]["manifest"]), c2i, eval_tf)
    te_loader = DataLoader(te_ds, batch_size=bs, shuffle=False, num_workers=0)
    te_m = evaluate_loader(model, te_loader, criterion, num_classes)

    best_sha = sha256_file(best_ckpt)
    best_bytes = best_ckpt.stat().st_size
    (best_ckpt.with_suffix(".sha256")).write_text(f"{best_sha}  {best_ckpt.name}\n", encoding="utf-8")

    # Verify all 5 protected hashes untouched post-training
    prot_after = {
        p_str: {"expected": exp_h.lower(), "actual": sha256_file(Path(p_str)).lower(), "match": sha256_file(Path(p_str)).lower() == exp_h.lower()}
        for p_str, exp_h in EXPECTED_PROTECTED_HASHES.items()
    }

    per_cls_rows = [
        {
            "class_index": str(pc["class_index"]),
            "class_name": idx_to_class[str(pc["class_index"])],
            "support": str(pc["support"]),
            "precision": str(pc["precision"]),
            "recall": str(pc["recall"]),
            "f1": str(pc["f1"]),
        }
        for pc in te_m["per_class"]
    ]
    weakest_sorted = sorted(per_cls_rows, key=lambda r: (float(r["f1"]), float(r["recall"])))
    weakest_3 = weakest_sorted[:3]

    # Standalone 15-class confusion matrix CSV
    cm_headers = ["actual_class"] + [f"pred_{idx_to_class[str(j)]}" for j in range(num_classes)]
    cm_rows = []
    for i, row_vals in enumerate(te_m["confusion_matrix"]):
        d = {"actual_class": idx_to_class[str(i)]}
        for j, v in enumerate(row_vals):
            d[f"pred_{idx_to_class[str(j)]}"] = str(v)
        cm_rows.append(d)
    cm_csv_path = reports_dir / "final_test_confusion_matrix.csv"
    write_csv_rows(cm_csv_path, cm_headers, cm_rows)
    write_csv_rows(reports_dir / "final_test_per_class_metrics.csv", list(per_cls_rows[0].keys()), per_cls_rows)

    eval_payload = {
        "evaluated_at": now_iso(),
        "epochs_completed": len(history),
        "best_epoch": best_epoch,
        "best_val_macro_f1": best_f1,
        "best_val_loss": best_loss,
        "total_training_seconds": total_duration_s,
        "best_checkpoint_path": str(best_ckpt),
        "best_checkpoint_size_bytes": best_bytes,
        "best_checkpoint_sha256": best_sha,
        "weakest_classes": weakest_3,
        "protected_hashes_after_training": prot_after,
        "test_metrics": te_m,
    }
    Path(out_p["final_test_evaluation_json"]).write_text(json.dumps(eval_payload, indent=2), encoding="utf-8")
    (reports_dir / "final_model_config.json").write_text(json.dumps({
        "stage": "2.43_trained_experimental_v2",
        "completed_at": now_iso(),
        "epochs_completed": len(history),
        "best_epoch": best_epoch,
        "total_training_seconds": total_duration_s,
        "best_checkpoint": {"path": str(best_ckpt), "size_bytes": best_bytes, "sha256": best_sha},
        "training_config": cfg["training"],
        "class_to_idx": c2i,
    }, indent=2), encoding="utf-8")

    weak_str = ", ".join(
        f"`{w['class_name']}` (F1={w['f1']}, P={w['precision']}, R={w['recall']})"
        for w in weakest_3
    )
    md_lines = [
        "# NutriScan V2 15-Class MobileNetV3-Large — Final Evaluation Report",
        "",
        f"- **Completed at:** `{now_iso()}`",
        f"- **Epochs Completed:** `{len(history)}` (Best Epoch: **`{best_epoch}`**, val macro-F1=`{best_f1}`, val loss=`{best_loss}`)",
        f"- **Total Training Duration:** `{total_duration_s}s` (`{round(total_duration_s / 60, 2)} min`)",
        f"- **Held-Out Test Accuracy (`159` images):** **`{te_m['accuracy']}`** (Top-3: `{te_m['top3_accuracy']}`)",
        f"- **Held-Out Test Macro-F1:** **`{te_m['macro_f1']}`** (Weighted-F1: `{te_m['weighted_f1']}`)",
        f"- **Best Checkpoint:** `{best_ckpt}` (`{best_bytes:,}` bytes / `{best_bytes / (1024**2):.2f} MB`, SHA-256 `{best_sha}`)",
        f"- **Confusion Matrix:** `{cm_csv_path}`",
        f"- **Weakest Classes (Lowest F1):** {weak_str}",
        "",
        "## Per-Class Test Metrics",
        "",
        "| Class | Support | Precision | Recall | F1 |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in per_cls_rows:
        md_lines.append(f"| `{r['class_name']}` | {r['support']} | {r['precision']} | {r['recall']} | {r['f1']} |")
    md_lines.extend(["", "## Protected Hashes Verified Post-Training", ""])
    for p_str, info in prot_after.items():
        md_lines.append(f"- `{p_str}`: `{'PASS' if info['match'] else 'FAIL'}` (`{info['actual']}`)")
    Path(out_p["final_evaluation_report_md"]).write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    log_line(
        f"TRAINING_COMPLETE epochs={len(history)} best_epoch={best_epoch} best_val_f1={best_f1} "
        f"test_acc={te_m['accuracy']} test_macro_f1={te_m['macro_f1']} duration={total_duration_s}s ckpt_sha256={best_sha}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="NutriScan V2 Controlled MobileNetV3-Large Training Script")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    ap.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING_PATH)
    ap.add_argument("--dry-run-verify", action="store_true", help="Run non-training model & manifest checks only")
    ap.add_argument("--approve-training", action="store_true", help="Required explicit approval flag to run actual training")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    mapping = json.loads(args.mapping.read_text(encoding="utf-8"))

    if args.approve_training:
        run_training(cfg, mapping)
    elif args.dry_run_verify:
        run_dry_setup_check(cfg, mapping)
    else:
        raise SystemExit("Refusing to train without explicit --approve-training (use --dry-run-verify for non-training checks).")


if __name__ == "__main__":
    main()

"""YOLO-Pose annotation format adapter (.txt with keypoints + data.yaml kpt_shape)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.core.classes import ClassRegistry
from src.core.geometry import (
    KPT_NOT_LABELED,
    KPT_VISIBLE,
    BBox2D,
    Keypoint2D,
)
from src.core.models import BBoxAnnotation, Dataset, ImageRecord, KeypointSchema
from src.core.validation import clamp_and_validate_bbox
from src.formats.base import ExportOptions, format_decimal
from src.formats.yolo import (
    YoloFormat,
    discover_and_load_yolo_classes,
    find_yolo_classes_file,
    save_classes_txt,
)


def load_keypoint_schema_from_yaml(path: Path) -> KeypointSchema | None:
    """Load `kpt_shape`, optional `keypoint_names`, and `skeleton` from a YOLO `data.yaml`."""
    if not path.is_file() or path.suffix.lower() not in (".yaml", ".yml"):
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    if not isinstance(data, dict) or "kpt_shape" not in data:
        return None

    raw_shape = data["kpt_shape"]
    if not isinstance(raw_shape, (list, tuple)) or len(raw_shape) != 2:
        return None
    try:
        num_kpts = int(raw_shape[0])
        dim = int(raw_shape[1])
    except (TypeError, ValueError):
        return None
    if num_kpts <= 0 or dim not in (2, 3):
        return None

    raw_names = data.get("keypoint_names")
    if isinstance(raw_names, list) and len(raw_names) == num_kpts:
        names = [str(n).strip() or f"kp_{i + 1}" for i, n in enumerate(raw_names)]
    else:
        names = [f"kp_{i + 1}" for i in range(num_kpts)]

    skeleton: list[tuple[int, int]] = []
    raw_skel = data.get("skeleton")
    if isinstance(raw_skel, list):
        for pair in raw_skel:
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                try:
                    a, b = int(pair[0]), int(pair[1])
                except (TypeError, ValueError):
                    continue
                if 0 <= a < num_kpts and 0 <= b < num_kpts and a != b:
                    skeleton.append((a, b))

    return KeypointSchema(names=names, dim=dim, skeleton=skeleton)


def save_pose_data_yaml(
    path: Path,
    registry: ClassRegistry,
    schema: KeypointSchema,
    *,
    dataset_root: Path | None = None,
) -> Path:
    """Write Ultralytics-compatible YOLO-Pose `data.yaml` with `kpt_shape`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    classes = registry.all_classes()
    payload: dict[str, Any] = {
        "path": str(dataset_root) if dataset_root else ".",
        "nc": len(classes),
        "kpt_shape": schema.kpt_shape,
        "names": {idx: cls.name for idx, cls in enumerate(classes)},
        "keypoint_names": list(schema.names),
        "skeleton": [[int(a), int(b)] for a, b in schema.skeleton],
    }
    path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return path


def is_yolo_pose_label_file(path: Path) -> bool:
    """Return True if a YOLO `.txt` file contains pose keypoint columns (> 5 tokens per line)."""
    if not path.is_file():
        return False
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) > 5:
                return True
            if len(parts) == 5:
                return False
    except OSError:
        return False
    return False


def _infer_keypoint_dim(kpt_tokens: list[str], schema: KeypointSchema | None) -> int:
    if schema is not None and schema.dim in (2, 3):
        if len(kpt_tokens) % schema.dim == 0:
            return schema.dim
    n = len(kpt_tokens)
    if n % 3 == 0:
        vis_ok = True
        for i in range(2, n, 3):
            try:
                v = float(kpt_tokens[i])
            except ValueError:
                vis_ok = False
                break
            if v not in (0.0, 1.0, 2.0):
                vis_ok = False
                break
        if vis_ok:
            return 3
    if n % 2 == 0:
        return 2
    return 3


class YoloPoseFormat(YoloFormat):
    """Per-image YOLO-Pose `.txt` format (`class cx cy w h x1 y1 [v1] ...`) with float64 precision."""

    name = "yolo_pose"
    display_name = "YOLO-Pose (.txt)"
    kind = "per_image"
    file_extension = ".txt"

    def load_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
        *,
        keypoint_schema: KeypointSchema | None = None,
    ) -> list[BBoxAnnotation]:
        if not label_path.is_file():
            return []
        if record.width <= 0 or record.height <= 0:
            raise ValueError(
                f"Image dimensions must be positive before loading YOLO-Pose labels: "
                f"{record.image_path} ({record.width}x{record.height})"
            )

        annotations: list[BBoxAnnotation] = []
        for raw_line in label_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 5:
                continue
            try:
                yolo_idx = int(parts[0])
                cx_norm = float(parts[1])
                cy_norm = float(parts[2])
                w_norm = float(parts[3])
                h_norm = float(parts[4])
            except ValueError:
                continue
            if yolo_idx < 0:
                continue

            bbox = BBox2D.from_yolo(
                cx_norm,
                cy_norm,
                w_norm,
                h_norm,
                record.width,
                record.height,
            )
            clamped = clamp_and_validate_bbox(bbox, record.width, record.height)
            if clamped is None:
                continue

            keypoints: list[Keypoint2D] = []
            kpt_tokens = parts[5:]
            if kpt_tokens:
                dim = _infer_keypoint_dim(kpt_tokens, keypoint_schema)
                count = len(kpt_tokens) // dim
                for i in range(count):
                    base = i * dim
                    try:
                        xn = float(kpt_tokens[base])
                        yn = float(kpt_tokens[base + 1])
                        if dim == 3:
                            vis = int(round(float(kpt_tokens[base + 2])))
                        else:
                            vis = KPT_NOT_LABELED if (xn == 0.0 and yn == 0.0) else KPT_VISIBLE
                    except ValueError:
                        continue
                    kp_name = keypoint_schema.name_for(i) if keypoint_schema is not None else f"kp_{i + 1}"
                    keypoints.append(
                        Keypoint2D.from_yolo(
                            xn,
                            yn,
                            vis,
                            record.width,
                            record.height,
                            name=kp_name,
                        )
                    )

            class_id = self._resolve_class_for_yolo_index(yolo_idx, classes)
            annotations.append(
                BBoxAnnotation(
                    class_id=class_id,
                    geometry=clamped,
                    keypoints=keypoints,
                )
            )
        return annotations

    def save_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
        options: ExportOptions | None = None,
        *,
        keypoint_schema: KeypointSchema | None = None,
    ) -> Path:
        opts = options or ExportOptions()
        if record.width <= 0 or record.height <= 0:
            raise ValueError(
                f"Image dimensions must be positive before saving YOLO-Pose labels: "
                f"{record.image_path} ({record.width}x{record.height})"
            )

        bboxes = record.bbox_annotations()
        precision = max(1, int(opts.yolo_precision))

        # Determine consistent keypoint count & dimension for every line in the file.
        if keypoint_schema is not None and keypoint_schema.num_keypoints > 0:
            target_kpts = keypoint_schema.num_keypoints
            dim = 2 if keypoint_schema.dim == 2 else 3
        else:
            target_kpts = max((len(a.keypoints) for a in bboxes), default=0)
            dim = 3

        lines: list[str] = []
        for ann in bboxes:
            clamped = clamp_and_validate_bbox(ann.bbox, record.width, record.height)
            if clamped is None:
                continue
            yolo_idx = classes.index_of(ann.class_id)
            if yolo_idx is None:
                classes.ensure_id(ann.class_id)
                yolo_idx = classes.index_of(ann.class_id)
                assert yolo_idx is not None

            cx_n, cy_n, w_n, h_n = clamped.to_yolo(record.width, record.height)
            cx_n = min(max(cx_n, 0.0), 1.0)
            cy_n = min(max(cy_n, 0.0), 1.0)
            w_n = min(max(w_n, 0.0), 1.0)
            h_n = min(max(h_n, 0.0), 1.0)

            tokens = [
                str(yolo_idx),
                format_decimal(cx_n, precision),
                format_decimal(cy_n, precision),
                format_decimal(w_n, precision),
                format_decimal(h_n, precision),
            ]

            for idx in range(target_kpts):
                if idx < len(ann.keypoints):
                    kp = ann.keypoints[idx].clamp(record.width, record.height)
                    xn, yn, vis = kp.to_yolo(record.width, record.height)
                else:
                    xn, yn, vis = 0.0, 0.0, KPT_NOT_LABELED

                if vis == KPT_NOT_LABELED:
                    tokens.append("0")
                    tokens.append("0")
                    if dim == 3:
                        tokens.append("0")
                else:
                    tokens.append(format_decimal(xn, precision))
                    tokens.append(format_decimal(yn, precision))
                    if dim == 3:
                        tokens.append(str(vis))

            lines.append(" ".join(tokens))

        if lines or opts.save_empty_files:
            label_path.parent.mkdir(parents=True, exist_ok=True)
            content = "\n".join(lines)
            if content:
                content += "\n"
            label_path.write_text(content, encoding="utf-8")

        return label_path

    def load_dataset(self, dataset: Dataset, source_path: Path) -> Dataset:
        label_dir = source_path if source_path.is_dir() else source_path.parent
        discover_and_load_yolo_classes(label_dir, dataset.root_dir, dataset.classes)

        classes_file = find_yolo_classes_file(label_dir, image_dir=dataset.root_dir)
        loaded_schema = (
            load_keypoint_schema_from_yaml(classes_file) if classes_file is not None else None
        )
        if loaded_schema is not None:
            dataset.keypoint_schema = loaded_schema

        max_loaded_kpts = 0
        for record in dataset.images:
            lbl_path = self.label_path_for(record.image_path, label_dir)
            if lbl_path.is_file():
                anns = self.load_image(
                    record,
                    lbl_path,
                    dataset.classes,
                    keypoint_schema=loaded_schema,
                )
                record.annotations = list(anns)
                for ann in anns:
                    max_loaded_kpts = max(max_loaded_kpts, len(ann.keypoints))
                record.label_path = lbl_path
                record.dirty = False

        if loaded_schema is None and max_loaded_kpts > 0 and max_loaded_kpts != dataset.keypoint_schema.num_keypoints:
            dataset.keypoint_schema = KeypointSchema.custom(
                max_loaded_kpts,
                dim=3,
                closed_loop=(max_loaded_kpts == 4),
            )

        dataset.label_dir = label_dir
        return dataset

    def save_dataset(
        self,
        dataset: Dataset,
        target_path: Path,
        options: ExportOptions | None = None,
    ) -> Path:
        opts = options or ExportOptions()
        label_dir = target_path
        label_dir.mkdir(parents=True, exist_ok=True)
        for record in dataset.images:
            lbl_path = self.label_path_for(record.image_path, label_dir)
            self.save_image(
                record,
                lbl_path,
                dataset.classes,
                options=opts,
                keypoint_schema=dataset.keypoint_schema,
            )
        if opts.write_classes_file and len(dataset.classes) > 0:
            save_classes_txt(label_dir / "classes.txt", dataset.classes)
            save_pose_data_yaml(
                label_dir / "data.yaml",
                dataset.classes,
                dataset.keypoint_schema,
                dataset_root=dataset.root_dir,
            )
        return label_dir

"""COCO JSON dataset-level annotation format adapter (.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.core.geometry import BBox2D, Keypoint2D
from src.core.models import BBoxAnnotation, Dataset, ImageRecord, KeypointSchema
from src.core.validation import clamp_and_validate_bbox
from src.formats.base import AnnotationFormat, ExportOptions


def _round_if_needed(value: float, precision: int | None) -> float:
    fval = float(value)
    if precision is None:
        return fval
    return round(fval, int(precision))


class CocoFormat(AnnotationFormat):
    """Dataset-level COCO `.json` format (`[x, y, width, height]` float coordinates)."""

    name = "coco"
    display_name = "COCO (.json)"
    kind = "dataset"
    file_extension = ".json"

    def resolve_json_path(self, path: Path) -> Path:
        """Resolve a directory to `<dir>/annotations.json` or keep an explicit `.json` file."""
        if path.suffix.lower() == ".json":
            return path
        return path / "annotations.json"

    def load_dataset(self, dataset: Dataset, source_path: Path) -> Dataset:
        json_path = self.resolve_json_path(source_path)
        if not json_path.is_file():
            return dataset

        payload: dict[str, Any] = json.loads(json_path.read_text(encoding="utf-8"))

        # 1. Load categories and map COCO category_id -> internal ClassRegistry class_id.
        coco_cat_to_class_id: dict[int, int] = {}
        loaded_schema: KeypointSchema | None = None
        for cat in payload.get("categories", []):
            cat_id = int(cat["id"])
            cat_name = str(cat["name"]).strip()
            if not cat_name:
                continue
            cls_item = dataset.classes.get_or_create(cat_name)
            coco_cat_to_class_id[cat_id] = cls_item.id
            if loaded_schema is None and isinstance(cat.get("keypoints"), list) and cat["keypoints"]:
                kpt_names = [str(k) for k in cat["keypoints"]]
                skel: list[tuple[int, int]] = []
                for pair in cat.get("skeleton", []):
                    if isinstance(pair, list) and len(pair) == 2:
                        # COCO skeleton uses 1-based keypoint indices
                        a, b = int(pair[0]) - 1, int(pair[1]) - 1
                        if 0 <= a < len(kpt_names) and 0 <= b < len(kpt_names):
                            skel.append((a, b))
                loaded_schema = KeypointSchema(names=kpt_names, dim=3, skeleton=skel)
        if loaded_schema is not None:
            dataset.keypoint_schema = loaded_schema

        # 2. Index existing records by relative/basename so we attach to loaded images cleanly.
        records_by_name: dict[str, ImageRecord] = {}
        records_by_rel: dict[str, ImageRecord] = {}
        for rec in dataset.images:
            records_by_name[rec.filename] = rec
            if dataset.root_dir is not None:
                try:
                    rel = rec.image_path.resolve().relative_to(dataset.root_dir.resolve()).as_posix()
                    records_by_rel[rel] = rec
                except ValueError:
                    pass

        coco_img_to_record: dict[int, ImageRecord] = {}
        base_dir = dataset.root_dir if dataset.root_dir is not None else json_path.parent

        for img_entry in payload.get("images", []):
            img_id = int(img_entry["id"])
            file_name = str(img_entry["file_name"])
            norm_rel = Path(file_name).as_posix()
            base_name = Path(file_name).name

            record = records_by_rel.get(norm_rel) or records_by_name.get(base_name)
            if record is None:
                record = ImageRecord(
                    image_path=base_dir / file_name,
                    width=int(img_entry.get("width", 0)),
                    height=int(img_entry.get("height", 0)),
                    image_id=img_id,
                )
                dataset.images.append(record)
                records_by_name[record.filename] = record
            else:
                record.image_id = img_id
                if record.width <= 0:
                    record.width = int(img_entry.get("width", 0))
                if record.height <= 0:
                    record.height = int(img_entry.get("height", 0))

            record.annotations = []
            record.label_path = json_path
            record.dirty = False
            coco_img_to_record[img_id] = record

        # 3. Load bounding box annotations.
        for ann_entry in payload.get("annotations", []):
            img_id = int(ann_entry["image_id"])
            record = coco_img_to_record.get(img_id)
            if record is None:
                continue

            raw_bbox = ann_entry.get("bbox")
            if not isinstance(raw_bbox, list) or len(raw_bbox) != 4:
                continue
            try:
                x, y, w, h = (float(raw_bbox[0]), float(raw_bbox[1]), float(raw_bbox[2]), float(raw_bbox[3]))
            except (TypeError, ValueError):
                continue

            bbox = BBox2D.from_xywh(x, y, w, h)
            if record.width > 0 and record.height > 0:
                clamped = clamp_and_validate_bbox(bbox, record.width, record.height)
                if clamped is None:
                    continue
                bbox = clamped
            elif not bbox.is_valid():
                continue

            cat_id = int(ann_entry["category_id"])
            if cat_id in coco_cat_to_class_id:
                internal_class_id = coco_cat_to_class_id[cat_id]
            else:
                cls_item = dataset.classes.ensure_id(cat_id)
                internal_class_id = cls_item.id
                coco_cat_to_class_id[cat_id] = internal_class_id

            keypoints: list[Keypoint2D] = []
            raw_kpts = ann_entry.get("keypoints")
            if isinstance(raw_kpts, list) and len(raw_kpts) >= 3 and len(raw_kpts) % 3 == 0:
                for i in range(0, len(raw_kpts), 3):
                    try:
                        kx = float(raw_kpts[i])
                        ky = float(raw_kpts[i + 1])
                        kv = int(round(float(raw_kpts[i + 2])))
                    except (TypeError, ValueError):
                        continue
                    kp_idx = i // 3
                    kp = Keypoint2D(
                        x=kx,
                        y=ky,
                        visibility=kv,
                        name=dataset.keypoint_schema.name_for(kp_idx),
                    )
                    if record.width > 0 and record.height > 0:
                        kp = kp.clamp(record.width, record.height)
                    keypoints.append(kp)

            record.annotations.append(
                BBoxAnnotation(
                    class_id=internal_class_id,
                    geometry=bbox,
                    keypoints=keypoints,
                    attributes={"coco_id": ann_entry.get("id"), "iscrowd": int(ann_entry.get("iscrowd", 0))},
                )
            )

        dataset.label_dir = json_path.parent
        return dataset

    def save_dataset(
        self,
        dataset: Dataset,
        target_path: Path,
        options: ExportOptions | None = None,
    ) -> Path:
        opts = options or ExportOptions()
        json_path = self.resolve_json_path(target_path)
        json_path.parent.mkdir(parents=True, exist_ok=True)

        has_any_keypoints = any(
            ann.has_keypoints
            for rec in dataset.images
            for ann in rec.bbox_annotations()
        )
        schema = dataset.keypoint_schema

        # Build COCO categories (1-based IDs per standard COCO convention).
        categories: list[dict[str, Any]] = []
        class_to_coco_cat_id: dict[int, int] = {}
        for idx, cls_item in enumerate(dataset.classes.all_classes(), start=1):
            class_to_coco_cat_id[cls_item.id] = idx
            cat_entry: dict[str, Any] = {
                "id": idx,
                "name": cls_item.name,
                "supercategory": "",
            }
            if has_any_keypoints:
                cat_entry["keypoints"] = list(schema.names)
                cat_entry["skeleton"] = [[a + 1, b + 1] for a, b in schema.skeleton]
            categories.append(cat_entry)

        images_out: list[dict[str, Any]] = []
        annotations_out: list[dict[str, Any]] = []
        next_ann_id = 1
        used_image_ids: set[int] = set()
        next_img_id = 1

        for record in dataset.images:
            if record.image_id is not None and record.image_id not in used_image_ids and record.image_id > 0:
                img_id = record.image_id
            else:
                while next_img_id in used_image_ids:
                    next_img_id += 1
                img_id = next_img_id
                next_img_id += 1
            used_image_ids.add(img_id)
            record.image_id = img_id

            file_name = record.filename
            if dataset.root_dir is not None:
                try:
                    file_name = (
                        record.image_path.resolve()
                        .relative_to(dataset.root_dir.resolve())
                        .as_posix()
                    )
                except ValueError:
                    file_name = record.filename

            images_out.append(
                {
                    "id": img_id,
                    "file_name": file_name,
                    "width": int(record.width),
                    "height": int(record.height),
                }
            )

            for ann in record.bbox_annotations():
                bbox = ann.bbox
                if record.width > 0 and record.height > 0:
                    clamped = clamp_and_validate_bbox(bbox, record.width, record.height)
                    if clamped is None:
                        continue
                    bbox = clamped
                elif not bbox.is_valid():
                    continue

                if ann.class_id not in class_to_coco_cat_id:
                    cls_item = dataset.classes.ensure_id(ann.class_id)
                    new_cat_id = len(categories) + 1
                    class_to_coco_cat_id[cls_item.id] = new_cat_id
                    categories.append(
                        {
                            "id": new_cat_id,
                            "name": cls_item.name,
                            "supercategory": "",
                        }
                    )

                x, y, w, h = bbox.to_xywh()
                rx = _round_if_needed(x, opts.coco_precision)
                ry = _round_if_needed(y, opts.coco_precision)
                rw = _round_if_needed(w, opts.coco_precision)
                rh = _round_if_needed(h, opts.coco_precision)
                area = _round_if_needed(rw * rh, opts.coco_precision)

                ann_obj: dict[str, Any] = {
                    "id": next_ann_id,
                    "image_id": img_id,
                    "category_id": class_to_coco_cat_id[ann.class_id],
                    "bbox": [rx, ry, rw, rh],
                    "area": area,
                    "iscrowd": int(ann.attributes.get("iscrowd", 0)),
                    "segmentation": [],
                }
                if ann.has_keypoints:
                    flat_kpts: list[float | int] = []
                    num_labeled = 0
                    for kp in ann.keypoints:
                        ckp = kp.clamp(record.width, record.height) if (record.width > 0 and record.height > 0) else kp
                        if ckp.is_labeled:
                            flat_kpts.extend(
                                [
                                    _round_if_needed(ckp.x, opts.coco_precision),
                                    _round_if_needed(ckp.y, opts.coco_precision),
                                    int(ckp.visibility),
                                ]
                            )
                            num_labeled += 1
                        else:
                            flat_kpts.extend([0, 0, 0])
                    ann_obj["keypoints"] = flat_kpts
                    ann_obj["num_keypoints"] = num_labeled

                annotations_out.append(ann_obj)
                next_ann_id += 1

        payload = {
            "info": {
                "description": "Exported by Easy Label",
                "version": "1.0",
            },
            "licenses": [],
            "images": images_out,
            "annotations": annotations_out,
            "categories": categories,
        }

        json_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return json_path

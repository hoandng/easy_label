"""Pascal VOC XML annotation format adapter (.xml) with float or integer output mode."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from src.core.classes import ClassRegistry
from src.core.geometry import BBox2D
from src.core.models import BBoxAnnotation, Dataset, ImageRecord
from src.core.validation import clamp_and_validate_bbox
from src.formats.base import AnnotationFormat, ExportOptions, format_decimal


def _format_voc_coord(value: float, *, float_mode: bool, precision: int) -> str:
    if float_mode:
        return format_decimal(value, max(1, precision))
    return str(int(round(value)))


def _child_text(parent: ET.Element, tag: str, default: str = "") -> str:
    node = parent.find(tag)
    if node is None or node.text is None:
        return default
    return node.text.strip()


class PascalVocFormat(AnnotationFormat):
    """Per-image Pascal VOC `.xml` format with configurable exact-float or rounded-int output."""

    name = "pascal_voc"
    display_name = "Pascal VOC (.xml)"
    kind = "per_image"
    file_extension = ".xml"

    def load_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
    ) -> list[BBoxAnnotation]:
        if not label_path.is_file():
            return []

        tree = ET.parse(label_path)
        root = tree.getroot()

        img_w = record.width
        img_h = record.height
        size_elem = root.find("size")
        if size_elem is not None:
            if img_w <= 0:
                try:
                    img_w = int(float(_child_text(size_elem, "width", "0")))
                except ValueError:
                    img_w = 0
            if img_h <= 0:
                try:
                    img_h = int(float(_child_text(size_elem, "height", "0")))
                except ValueError:
                    img_h = 0

        annotations: list[BBoxAnnotation] = []
        for obj_elem in root.findall("object"):
            name = _child_text(obj_elem, "name")
            if not name:
                continue
            bndbox_elem = obj_elem.find("bndbox")
            if bndbox_elem is None:
                continue
            try:
                xmin = float(_child_text(bndbox_elem, "xmin"))
                ymin = float(_child_text(bndbox_elem, "ymin"))
                xmax = float(_child_text(bndbox_elem, "xmax"))
                ymax = float(_child_text(bndbox_elem, "ymax"))
            except ValueError:
                continue

            bbox = BBox2D.from_points(xmin, ymin, xmax, ymax)
            if img_w > 0 and img_h > 0:
                clamped = clamp_and_validate_bbox(bbox, img_w, img_h)
                if clamped is None:
                    continue
                bbox = clamped
            elif not bbox.is_valid():
                continue

            cls_item = classes.get_or_create(name)
            pose = _child_text(obj_elem, "pose", "Unspecified") or "Unspecified"
            truncated = _child_text(obj_elem, "truncated", "0") in ("1", "true", "True")
            difficult = _child_text(obj_elem, "difficult", "0") in ("1", "true", "True")

            annotations.append(
                BBoxAnnotation(
                    class_id=cls_item.id,
                    geometry=bbox,
                    pose=pose,
                    truncated=truncated,
                    difficult=difficult,
                )
            )

        return annotations

    def save_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
        options: ExportOptions | None = None,
    ) -> Path:
        opts = options or ExportOptions()
        root = ET.Element("annotation")

        folder_elem = ET.SubElement(root, "folder")
        folder_elem.text = record.image_path.parent.name

        filename_elem = ET.SubElement(root, "filename")
        filename_elem.text = record.filename

        path_elem = ET.SubElement(root, "path")
        path_elem.text = str(record.image_path)

        source_elem = ET.SubElement(root, "source")
        db_elem = ET.SubElement(source_elem, "database")
        db_elem.text = "Easy Label"

        size_elem = ET.SubElement(root, "size")
        ET.SubElement(size_elem, "width").text = str(record.width)
        ET.SubElement(size_elem, "height").text = str(record.height)
        ET.SubElement(size_elem, "depth").text = str(record.depth)

        ET.SubElement(root, "segmented").text = "0"

        for ann in record.bbox_annotations():
            bbox = ann.bbox
            if record.width > 0 and record.height > 0:
                clamped = clamp_and_validate_bbox(bbox, record.width, record.height)
                if clamped is None:
                    continue
                bbox = clamped
            elif not bbox.is_valid():
                continue

            cls_item = classes.get_by_id(ann.class_id)
            if cls_item is None:
                cls_item = classes.ensure_id(ann.class_id)

            obj_elem = ET.SubElement(root, "object")
            ET.SubElement(obj_elem, "name").text = cls_item.name
            ET.SubElement(obj_elem, "pose").text = ann.pose or "Unspecified"
            ET.SubElement(obj_elem, "truncated").text = "1" if ann.truncated else "0"
            ET.SubElement(obj_elem, "difficult").text = "1" if ann.difficult else "0"

            bndbox_elem = ET.SubElement(obj_elem, "bndbox")
            ET.SubElement(bndbox_elem, "xmin").text = _format_voc_coord(
                bbox.xmin, float_mode=opts.voc_float_mode, precision=opts.voc_precision
            )
            ET.SubElement(bndbox_elem, "ymin").text = _format_voc_coord(
                bbox.ymin, float_mode=opts.voc_float_mode, precision=opts.voc_precision
            )
            ET.SubElement(bndbox_elem, "xmax").text = _format_voc_coord(
                bbox.xmax, float_mode=opts.voc_float_mode, precision=opts.voc_precision
            )
            ET.SubElement(bndbox_elem, "ymax").text = _format_voc_coord(
                bbox.ymax, float_mode=opts.voc_float_mode, precision=opts.voc_precision
            )

        ET.indent(root, space="  ")
        label_path.parent.mkdir(parents=True, exist_ok=True)
        tree = ET.ElementTree(root)
        tree.write(label_path, encoding="utf-8", xml_declaration=True)
        return label_path

    def load_dataset(self, dataset: Dataset, source_path: Path) -> Dataset:
        label_dir = source_path if source_path.is_dir() else source_path.parent
        for record in dataset.images:
            lbl_path = self.label_path_for(record.image_path, label_dir)
            if lbl_path.is_file():
                record.annotations = list(self.load_image(record, lbl_path, dataset.classes))
                record.label_path = lbl_path
                record.dirty = False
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
            if record.annotations or opts.save_empty_files:
                self.save_image(record, lbl_path, dataset.classes, options=opts)
        return label_dir

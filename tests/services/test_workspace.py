"""Tests for WorkspaceService folder scanning, saving, filtering, and format switching."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from src.core import BBox2D, BBoxAnnotation, ClassRegistry, Dataset, ImageRecord
from src.formats import CocoFormat, PascalVocFormat, YoloFormat, save_data_yaml
from src.services import WorkspaceService


def test_workspace_open_save_and_filter(sample_image_dir: Path, tmp_path: Path) -> None:
    label_dir = tmp_path / "labels"
    ws = WorkspaceService()
    ws.open_folder(sample_image_dir, label_target=label_dir, format_name="yolo")

    assert len(ws.dataset.images) == 4
    cls = ws.dataset.classes.add("person")

    rec0 = ws.dataset.images[0]
    ws.ensure_record_loaded(rec0)
    assert (rec0.width, rec0.height) == (640, 480)

    rec0.add_annotation(BBoxAnnotation(class_id=cls.id, geometry=BBox2D(10.5, 20.5, 110.5, 220.5)))
    rec0.dirty = True

    out_path = ws.save_record(rec0)
    assert out_path.is_file()
    assert (label_dir / "classes.txt").is_file()
    assert rec0.dirty is False

    # Filtering
    assert ws.filtered_indices(filter_mode="all") == [0, 1, 2, 3]
    assert ws.filtered_indices(filter_mode="labeled") == [0]
    assert ws.filtered_indices(filter_mode="unlabeled") == [1, 2, 3]
    assert ws.filtered_indices(search_text="exif") == [2]

    # Reload in fresh WorkspaceService to verify persistence
    ws2 = WorkspaceService()
    ws2.open_folder(sample_image_dir, label_target=label_dir, format_name="yolo")
    assert ws2.dataset.classes.names() == ["person"]
    assert len(ws2.dataset.images[0].annotations) == 1
    assert ws2.dataset.images[0].annotations[0].geometry.bounding_box().xmin == 10.5


def test_workspace_coco_dataset_save_and_reload(sample_image_dir: Path, tmp_path: Path) -> None:
    coco_file = tmp_path / "dataset.json"
    ws = WorkspaceService()
    ws.open_folder(sample_image_dir, label_target=coco_file, format_name="coco")
    cls = ws.dataset.classes.add("widget")

    rec = ws.dataset.images[0]
    ws.ensure_record_loaded(rec)
    rec.add_annotation(BBoxAnnotation(class_id=cls.id, geometry=BBox2D(5.25, 6.75, 55.25, 66.75)))
    saved = ws.save_record(rec)
    assert saved == coco_file
    assert coco_file.is_file()

    ws_reload = WorkspaceService()
    ws_reload.open_folder(sample_image_dir, label_target=coco_file, format_name="coco")
    assert ws_reload.dataset.classes.names() == ["widget"]
    assert len(ws_reload.dataset.images[0].annotations) == 1


def test_discover_ultralytics_yolo_and_data_yaml_two_levels_up(tmp_path: Path) -> None:
    """dataset/images/train/ <-> dataset/labels/train/ with dataset/data.yaml 2 levels up."""
    img_dir = tmp_path / "dataset" / "images" / "train"
    lbl_dir = tmp_path / "dataset" / "labels" / "train"
    img_dir.mkdir(parents=True)
    lbl_dir.mkdir(parents=True)

    img_path = img_dir / "frame_001.png"
    Image.new("RGB", (640, 480)).save(img_path)

    reg = ClassRegistry()
    cat = reg.add("cat")
    dog = reg.add("dog")
    save_data_yaml(tmp_path / "dataset" / "data.yaml", reg)

    rec = ImageRecord(
        image_path=img_path,
        width=640,
        height=480,
        annotations=[BBoxAnnotation(class_id=dog.id, geometry=BBox2D(20.5, 30.5, 220.5, 330.5))],
    )
    YoloFormat().save_image(rec, lbl_dir / "frame_001.txt", reg)

    ws = WorkspaceService()
    sources = ws.discover_sources_for_folder(img_dir)
    assert len(sources) == 1
    assert sources[0].format_name == "yolo"
    assert sources[0].label_target == lbl_dir.resolve()
    assert sources[0].matched_count == 1
    assert sources[0].classes_file == (tmp_path / "dataset" / "data.yaml").resolve()

    ws.open_folder(img_dir, label_target=sources[0].label_target, format_name=sources[0].format_name)
    assert ws.missing_classes_file is False
    assert ws.dataset.classes.names() == ["cat", "dog"]
    assert len(ws.dataset.images[0].annotations) == 1
    assert ws.dataset.classes.get_by_id(ws.dataset.images[0].annotations[0].class_id).name == "dog"


def test_discover_pascal_voc_and_coco_sibling_layouts(tmp_path: Path) -> None:
    # 1. Pascal VOC standard: JPEGImages/ <-> Annotations/
    voc_root = tmp_path / "voc"
    jpeg_dir = voc_root / "JPEGImages"
    ann_dir = voc_root / "Annotations"
    jpeg_dir.mkdir(parents=True)
    ann_dir.mkdir(parents=True)

    voc_img = jpeg_dir / "sample.jpg"
    Image.new("RGB", (320, 240)).save(voc_img, format="JPEG")
    reg = ClassRegistry()
    car = reg.add("car")
    voc_rec = ImageRecord(
        image_path=voc_img,
        width=320,
        height=240,
        annotations=[BBoxAnnotation(class_id=car.id, geometry=BBox2D(10.0, 20.0, 110.0, 120.0))],
    )
    PascalVocFormat().save_image(voc_rec, ann_dir / "sample.xml", reg)

    ws = WorkspaceService()
    voc_sources = ws.discover_sources_for_folder(jpeg_dir)
    assert len(voc_sources) == 1
    assert voc_sources[0].format_name == "pascal_voc"
    assert voc_sources[0].label_target == ann_dir.resolve()

    # 2. COCO sibling annotations/_annotations.coco.json
    coco_root = tmp_path / "coco_ds"
    coco_imgs = coco_root / "images"
    coco_anns = coco_root / "annotations"
    coco_imgs.mkdir(parents=True)
    coco_anns.mkdir(parents=True)

    c_img = coco_imgs / "pic.png"
    Image.new("RGB", (400, 300)).save(c_img)
    c_reg = ClassRegistry()
    bike = c_reg.add("bicycle")
    c_rec = ImageRecord(
        image_path=c_img,
        width=400,
        height=300,
        annotations=[BBoxAnnotation(class_id=bike.id, geometry=BBox2D(15.25, 25.5, 215.25, 225.5))],
    )
    coco_json = coco_anns / "_annotations.coco.json"
    CocoFormat().save_dataset(Dataset(images=[c_rec], classes=c_reg, root_dir=coco_imgs), coco_json)

    coco_sources = ws.discover_sources_for_folder(coco_imgs)
    assert len(coco_sources) == 1
    assert coco_sources[0].format_name == "coco"
    assert coco_sources[0].label_target == coco_json.resolve()


def test_yolo_missing_classes_file_creates_placeholders_and_flags(tmp_path: Path) -> None:
    img_dir = tmp_path / "yolo_no_classes"
    img_dir.mkdir()
    img_path = img_dir / "a.png"
    Image.new("RGB", (200, 100)).save(img_path)
    (img_dir / "a.txt").write_text("1 0.5 0.5 0.5 0.5\n", encoding="utf-8")

    ws = WorkspaceService()
    ws.open_folder(img_dir, label_target=img_dir, format_name="yolo")
    assert ws.missing_classes_file is True
    assert len(ws.dataset.images[0].annotations) == 1
    assert ws.dataset.classes.names() == ["class_0", "class_1"]


def test_delete_image_removes_per_image_label_but_keeps_classes_and_yaml(tmp_path: Path) -> None:
    """Deleting an image in YOLO/YOLO-Pose moves image + .txt to sibling 'rejected' folder."""
    img_dir = tmp_path / "images"
    lbl_dir = tmp_path / "labels"
    img_dir.mkdir()
    lbl_dir.mkdir()

    img1 = img_dir / "img_1.png"
    img2 = img_dir / "img_2.png"
    Image.new("RGB", (200, 100)).save(img1)
    Image.new("RGB", (200, 100)).save(img2)

    ws = WorkspaceService()
    ws.open_folder(img_dir, label_target=lbl_dir, format_name="yolo_pose")
    cls = ws.dataset.classes.add("cccd")
    for rec in ws.dataset.images:
        ws.ensure_record_loaded(rec)
        rec.add_annotation(BBoxAnnotation(class_id=cls.id, geometry=BBox2D(10.0, 10.0, 100.0, 80.0)))
        ws.save_record(rec)

    assert (lbl_dir / "img_1.txt").is_file()
    assert (lbl_dir / "img_2.txt").is_file()
    assert (lbl_dir / "classes.txt").is_file()
    assert (lbl_dir / "data.yaml").is_file()

    expected_rejected = (tmp_path / "rejected").resolve()
    res = ws.delete_image(0)
    assert res.image_path == img1
    assert not img1.exists()
    assert not (lbl_dir / "img_1.txt").exists()
    assert len(res.deleted_label_paths) == 1
    assert res.rejected_dir == expected_rejected
    assert res.moved_image_path == expected_rejected / "img_1.png"
    assert res.moved_label_paths == (expected_rejected / "img_1.txt",)
    assert (expected_rejected / "img_1.png").is_file()
    assert (expected_rejected / "img_1.txt").is_file()
    assert not (expected_rejected / "classes.txt").exists()
    assert not (expected_rejected / "data.yaml").exists()
    # Sibling image & shared metadata files remain intact
    assert img2.is_file()
    assert (lbl_dir / "img_2.txt").is_file()
    assert (lbl_dir / "classes.txt").is_file()
    assert (lbl_dir / "data.yaml").is_file()
    assert len(ws.dataset.images) == 1
    assert ws.current_index == 0


def test_delete_image_updates_coco_json_dataset(tmp_path: Path) -> None:
    """Deleting an image in COCO moves its image to sibling 'rejected' and updates JSON."""
    img_dir = tmp_path / "coco_imgs"
    img_dir.mkdir()
    img1 = img_dir / "a.png"
    img2 = img_dir / "b.png"
    Image.new("RGB", (300, 200)).save(img1)
    Image.new("RGB", (300, 200)).save(img2)

    coco_file = tmp_path / "annotations.json"
    ws = WorkspaceService()
    ws.open_folder(img_dir, label_target=coco_file, format_name="coco")
    cls = ws.dataset.classes.add("item")
    for rec in ws.dataset.images:
        ws.ensure_record_loaded(rec)
        rec.add_annotation(BBoxAnnotation(class_id=cls.id, geometry=BBox2D(5.0, 5.0, 50.0, 50.0)))
    ws.save_all()

    expected_rejected = (tmp_path / "rejected").resolve()
    res = ws.delete_image(0)
    assert not img1.exists()
    assert (expected_rejected / "a.png").is_file()
    assert res.moved_image_path == expected_rejected / "a.png"
    assert img2.is_file()
    assert res.updated_dataset_file == coco_file

    ws_check = WorkspaceService()
    ws_check.open_folder(img_dir, label_target=coco_file, format_name="coco")
    assert [r.filename for r in ws_check.dataset.images] == ["b.png"]
    assert len(ws_check.dataset.images[0].annotations) == 1


def test_delete_image_avoids_overwrite_and_keeps_label_pair_in_rejected(tmp_path: Path) -> None:
    """If a file already exists in 'rejected', image & label share a collision-free suffix."""
    img_dir = tmp_path / "images"
    lbl_dir = tmp_path / "labels"
    rejected_dir = tmp_path / "rejected"
    img_dir.mkdir()
    lbl_dir.mkdir()
    rejected_dir.mkdir()

    # Pre-existing rejected files with the same name
    old_img = rejected_dir / "dup.png"
    old_lbl = rejected_dir / "dup.txt"
    Image.new("RGB", (10, 10), color=(255, 0, 0)).save(old_img)
    old_lbl.write_text("old-label\n", encoding="utf-8")

    # New image & label in active workspace
    new_img = img_dir / "dup.png"
    new_lbl = lbl_dir / "dup.txt"
    Image.new("RGB", (200, 100), color=(0, 255, 0)).save(new_img)
    new_lbl.write_text("0 0.5 0.5 0.5 0.5\n", encoding="utf-8")

    ws = WorkspaceService()
    ws.open_folder(img_dir, label_target=lbl_dir, format_name="yolo")
    res = ws.delete_image(0)

    assert not new_img.exists()
    assert not new_lbl.exists()
    assert old_lbl.read_text(encoding="utf-8") == "old-label\n"
    assert res.moved_image_path == rejected_dir.resolve() / "dup_1.png"
    assert res.moved_label_paths == (rejected_dir.resolve() / "dup_1.txt",)
    assert (rejected_dir / "dup_1.png").is_file()
    assert (rejected_dir / "dup_1.txt").read_text(encoding="utf-8") == "0 0.5 0.5 0.5 0.5\n"


def test_delete_image_from_rejected_folder_raises(tmp_path: Path) -> None:
    """Deleting when the opened folder itself is 'rejected' fails safely without losing files."""
    rejected_dir = tmp_path / "rejected"
    rejected_dir.mkdir()
    img = rejected_dir / "a.png"
    lbl = rejected_dir / "a.txt"
    Image.new("RGB", (100, 100)).save(img)
    lbl.write_text("0 0.5 0.5 0.5 0.5\n", encoding="utf-8")

    ws = WorkspaceService()
    ws.open_folder(rejected_dir, label_target=rejected_dir, format_name="yolo")
    try:
        ws.delete_image(0)
        raised = False
    except ValueError:
        raised = True

    assert raised is True
    assert img.is_file()
    assert lbl.is_file()
    assert len(ws.dataset.images) == 1

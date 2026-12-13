"""Main application window wiring Canvas, Panels, Dialogs, Workspace, and QUndoStack."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
    QUndoStack,
)
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from src.config.settings import AppSettings
from src.config.shortcuts import DEFAULT_SHORTCUTS, ShortcutMap
from src.core.geometry import (
    KPT_NOT_LABELED,
    KPT_OCCLUDED,
    KPT_VISIBLE,
    BBox2D,
    Keypoint2D,
)
from src.core.models import BBoxAnnotation, ImageRecord
from src.services.converter import ConverterService
from src.services.image_loader import load_image
from src.services.workspace import WorkspaceService
from src.ui.canvas import AnnotationScene, AnnotationView
from src.ui.commands import (
    AddAnnotationCommand,
    ChangeClassCommand,
    DeleteAnnotationCommand,
    UpdateGeometryCommand,
    UpdateKeypointsCommand,
)
from src.ui.dialogs import (
    ClassPickerDialog,
    ExportDialog,
    KeypointSchemaDialog,
    LabelSourcePickerDialog,
    SettingsDialog,
)
from src.ui.panels import ClassPanel, FileListPanel, InspectorPanel, LabelListPanel
from src.ui.themes import CANVAS_BACKGROUNDS, apply_theme, load_svg_icon


class MainWindow(QMainWindow):
    """Primary Easy Label desktop window (100% programmatic PyQt6)."""

    def __init__(
        self,
        *,
        settings: AppSettings | None = None,
        workspace: WorkspaceService | None = None,
        converter: ConverterService | None = None,
        shortcuts: ShortcutMap = DEFAULT_SHORTCUTS,
        persist_settings: bool = True,
    ) -> None:
        super().__init__()
        self.settings: AppSettings = settings if settings is not None else AppSettings.load()
        self.shortcuts: ShortcutMap = shortcuts
        self._persist_settings: bool = persist_settings

        self.workspace: WorkspaceService = (
            workspace
            if workspace is not None
            else WorkspaceService(export_options=self.settings.to_export_options())
        )
        self.workspace.active_format_name = self.settings.active_format
        self.converter: ConverterService = (
            converter
            if converter is not None
            else ConverterService(self.workspace.format_registry)
        )

        self.undo_stack = QUndoStack(self)
        self._active_class_id: int | None = None
        self._syncing_selection: bool = False

        self.setWindowTitle("Easy Label")
        self.resize(1360, 860)

        self._build_central_canvas()
        self._build_docks()
        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_status_bar()
        self._connect_signals()
        self._apply_settings_to_ui()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_central_canvas(self) -> None:
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Non-blocking EXIF orientation warning banner
        self.exif_banner = QFrame()
        self.exif_banner.setObjectName("exifBanner")
        banner_layout = QHBoxLayout(self.exif_banner)
        banner_layout.setContentsMargins(10, 6, 10, 6)
        self.exif_banner_label = QLabel("")
        self.exif_banner_label.setObjectName("exifBannerLabel")
        self.exif_banner_label.setWordWrap(True)
        banner_layout.addWidget(self.exif_banner_label, 1)

        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.clicked.connect(self.exif_banner.hide)
        banner_layout.addWidget(dismiss_btn)
        self.exif_banner.hide()
        layout.addWidget(self.exif_banner)

        # QGraphicsScene + QGraphicsView
        self.scene = AnnotationScene(self)
        self.view = AnnotationView(self.scene, self)
        layout.addWidget(self.view, 1)

        self.setCentralWidget(central)

    def _build_docks(self) -> None:
        self.file_panel = FileListPanel(self)
        self.file_dock = QDockWidget("Images", self)
        self.file_dock.setObjectName("fileDock")
        self.file_dock.setWidget(self.file_panel)
        self.file_dock.setMinimumWidth(220)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.file_dock)

        self.class_panel = ClassPanel(self)
        self.class_dock = QDockWidget("Classes", self)
        self.class_dock.setObjectName("classDock")
        self.class_dock.setWidget(self.class_panel)
        self.class_dock.setMinimumWidth(250)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.class_dock)

        self.label_panel = LabelListPanel(self)
        self.label_dock = QDockWidget("Annotations", self)
        self.label_dock.setObjectName("labelDock")
        self.label_dock.setWidget(self.label_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.label_dock)

        self.inspector_panel = InspectorPanel(self)
        self.inspector_dock = QDockWidget("Inspector", self)
        self.inspector_dock.setObjectName("inspectorDock")
        self.inspector_dock.setWidget(self.inspector_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.inspector_dock)

    def _build_actions(self) -> None:
        sc = self.shortcuts

        # File actions
        self.open_folder_act = QAction("Open Folder...", self)
        self.open_folder_act.setShortcut(QKeySequence(sc.open_folder))
        self.open_folder_act.triggered.connect(self.open_image_folder_dialog)

        self.open_coco_act = QAction("Open COCO JSON...", self)
        self.open_coco_act.triggered.connect(self.open_coco_dialog)

        self.change_label_dir_act = QAction("Change Label Directory...", self)
        self.change_label_dir_act.setShortcut(QKeySequence(sc.change_label_dir))
        self.change_label_dir_act.triggered.connect(self.change_label_dir_dialog)

        self.reload_labels_act = QAction("Reload Labels from Disk", self)
        self.reload_labels_act.setShortcut(QKeySequence("Ctrl+Shift+R"))
        self.reload_labels_act.setToolTip("Reload existing annotations for the active format from disk")
        self.reload_labels_act.triggered.connect(self.reload_labels_from_disk)

        self.save_act = QAction("Save", self)
        self.save_act.setShortcut(QKeySequence(sc.save))
        self.save_act.triggered.connect(self.save_current_image)

        self.save_all_act = QAction("Save All", self)
        self.save_all_act.triggered.connect(self.save_all_images)

        self.export_act = QAction("Export / Convert...", self)
        self.export_act.setShortcut(QKeySequence(sc.export_dataset))
        self.export_act.triggered.connect(self.open_export_dialog)

        self.delete_image_act = QAction("Delete Image && Label...", self)
        self.delete_image_act.setShortcut(QKeySequence(sc.delete_image))
        self.delete_image_act.setToolTip(
            f"Move the current image and its label(s) to the 'rejected' folder ({sc.delete_image})"
        )
        self.delete_image_act.triggered.connect(self.delete_current_image)

        self.settings_act = QAction("Preferences...", self)
        self.settings_act.triggered.connect(self.open_settings_dialog)

        self.quit_act = QAction("Quit", self)
        self.quit_act.setShortcut(QKeySequence("Ctrl+Q"))
        self.quit_act.triggered.connect(self.close)

        # Navigation
        self.prev_act = QAction("Previous Image", self)
        self.prev_act.setShortcut(QKeySequence(sc.prev_image))
        self.prev_act.setToolTip(f"Previous Image ({sc.prev_image})")
        self.prev_act.triggered.connect(self.prev_image)

        self.next_act = QAction("Next Image", self)
        self.next_act.setShortcut(QKeySequence(sc.next_image))
        self.next_act.setToolTip(f"Next Image ({sc.next_image})")
        self.next_act.triggered.connect(self.next_image)

        # Undo / Redo & Edit
        self.undo_act = self.undo_stack.createUndoAction(self, "Undo")
        self.undo_act.setShortcut(QKeySequence(sc.undo))

        self.redo_act = self.undo_stack.createRedoAction(self, "Redo")
        self.redo_act.setShortcuts([QKeySequence(sc.redo), QKeySequence(sc.redo_alt)])

        self.duplicate_act = QAction("Duplicate Box", self)
        self.duplicate_act.setShortcut(QKeySequence(sc.duplicate_box))
        self.duplicate_act.triggered.connect(self.duplicate_selected_annotation)

        self.delete_act = QAction("Delete Box", self)
        self.delete_act.setShortcut(QKeySequence(sc.delete_box))
        self.delete_act.setToolTip(f"Delete selected box ({sc.delete_box})")
        self.delete_act.triggered.connect(self.delete_selected_annotation)

        # Tools (mutually exclusive)
        self.tool_group = QActionGroup(self)
        self.select_tool_act = QAction("Select", self)
        self.select_tool_act.setCheckable(True)
        self.select_tool_act.setChecked(True)
        self.select_tool_act.setShortcut(QKeySequence(sc.select_tool))
        self.select_tool_act.setToolTip(f"Select / Edit Tool ({sc.select_tool})")
        self.select_tool_act.triggered.connect(lambda: self.view.set_tool("select"))
        self.tool_group.addAction(self.select_tool_act)

        self.draw_tool_act = QAction("Draw Box", self)
        self.draw_tool_act.setCheckable(True)
        self.draw_tool_act.setShortcut(QKeySequence(sc.draw_bbox))
        self.draw_tool_act.setToolTip(f"Draw Bounding Box — Click-Drag or 2-Click ({sc.draw_bbox})")
        self.draw_tool_act.triggered.connect(lambda: self.view.set_tool("draw_bbox"))
        self.tool_group.addAction(self.draw_tool_act)

        self.keypoint_tool_act = QAction("Keypoints", self)
        self.keypoint_tool_act.setCheckable(True)
        self.keypoint_tool_act.setShortcut(QKeySequence(sc.draw_keypoint))
        self.keypoint_tool_act.setToolTip(
            f"Draw Keypoints / 4 Corners ({sc.draw_keypoint}) — auto-creates tight BBox"
        )
        self.keypoint_tool_act.triggered.connect(lambda: self.view.set_tool("draw_keypoint"))
        self.tool_group.addAction(self.keypoint_tool_act)

        self.keypoint_schema_act = QAction("Keypoint Schema...", self)
        self.keypoint_schema_act.setToolTip("Configure keypoint count, names, and skeleton (e.g. 4 Corners CCCD)")
        self.keypoint_schema_act.triggered.connect(self.open_keypoint_schema_dialog)

        # Zoom
        self.zoom_in_act = QAction("Zoom In", self)
        self.zoom_in_act.setShortcut(QKeySequence(sc.zoom_in))
        self.zoom_in_act.triggered.connect(self.view.zoom_in)

        self.zoom_out_act = QAction("Zoom Out", self)
        self.zoom_out_act.setShortcut(QKeySequence(sc.zoom_out))
        self.zoom_out_act.triggered.connect(self.view.zoom_out)

        self.zoom_fit_act = QAction("Fit to View", self)
        self.zoom_fit_act.setShortcut(QKeySequence(sc.zoom_fit))
        self.zoom_fit_act.triggered.connect(self.view.fit_to_view)

        self.zoom_actual_act = QAction("Actual Size (100%)", self)
        self.zoom_actual_act.setShortcut(QKeySequence(sc.zoom_actual))
        self.zoom_actual_act.triggered.connect(self.view.zoom_actual)

        # Visual & Precision Toggles
        self.center_toggle_act = self._make_toggle_action(
            "Center", f"Toggle Box Center Marker ({sc.toggle_center})", self._on_visual_toggle, sc.toggle_center
        )
        self.labels_toggle_act = self._make_toggle_action(
            "Labels", f"Toggle Class Labels ({sc.toggle_labels})", self._on_visual_toggle, sc.toggle_labels
        )
        self.dims_toggle_act = self._make_toggle_action(
            "W×H", f"Toggle Box Dimensions ({sc.toggle_dimensions})", self._on_visual_toggle, sc.toggle_dimensions
        )
        self.keypoints_toggle_act = self._make_toggle_action(
            "Kpts", f"Toggle Keypoints & Skeleton ({sc.toggle_keypoints})", self._on_visual_toggle, sc.toggle_keypoints
        )
        self.crosshair_toggle_act = self._make_toggle_action(
            "Crosshair", f"Toggle Full-Canvas Crosshair ({sc.toggle_crosshair})", self._on_visual_toggle, sc.toggle_crosshair
        )
        self.grid_toggle_act = self._make_toggle_action(
            "Grid", f"Toggle Pixel Grid at High Zoom ({sc.toggle_pixel_grid})", self._on_visual_toggle, sc.toggle_pixel_grid
        )
        self.loupe_toggle_act = self._make_toggle_action(
            "Loupe", f"Toggle Magnifier Loupe ({sc.toggle_loupe})", self._on_visual_toggle, sc.toggle_loupe
        )
        self.snap_toggle_act = self._make_toggle_action(
            "Snap", f"Toggle Snap-to-Pixel ({sc.toggle_snap})", self._on_visual_toggle, sc.toggle_snap
        )

        # 1-9 Quick Class Hotkeys
        self._class_shortcuts: list[QShortcut] = []
        for num in range(1, 10):
            shortcut = QShortcut(QKeySequence(str(num)), self)
            shortcut.activated.connect(lambda n=num: self._select_class_by_hotkey(n))
            self._class_shortcuts.append(shortcut)

        self.auto_save_act = QAction("Auto-Save on Switch", self)
        self.auto_save_act.setCheckable(True)
        self.auto_save_act.setChecked(self.settings.auto_save)
        self.auto_save_act.toggled.connect(self._on_auto_save_toggled)

        self.prompt_class_act = QAction("Popup Class Picker on Draw", self)
        self.prompt_class_act.setCheckable(True)
        self.prompt_class_act.setChecked(self.settings.prompt_class_on_create)
        self.prompt_class_act.toggled.connect(self._on_prompt_class_toggled)

        self.theme_toggle_act = QAction("Theme", self)
        self.theme_toggle_act.setToolTip("Switch Dark / Light Theme")
        self.theme_toggle_act.triggered.connect(self.toggle_theme)

        self._refresh_action_icons()

    def _make_toggle_action(
        self, label: str, tooltip: str, slot, shortcut: str = ""
    ) -> QAction:
        act = QAction(label, self)
        act.setCheckable(True)
        act.setToolTip(tooltip)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.toggled.connect(slot)
        return act

    def _refresh_action_icons(self) -> None:
        theme = self.settings.theme
        icon_map = {
            self.open_folder_act: "open_folder",
            self.save_act: "save",
            self.export_act: "export",
            self.prev_act: "prev",
            self.next_act: "next",
            self.undo_act: "undo",
            self.redo_act: "redo",
            self.select_tool_act: "select",
            self.draw_tool_act: "draw_bbox",
            self.keypoint_tool_act: "draw_keypoint",
            self.zoom_in_act: "zoom_in",
            self.zoom_out_act: "zoom_out",
            self.zoom_fit_act: "zoom_fit",
            self.center_toggle_act: "center",
            self.crosshair_toggle_act: "crosshair",
            self.grid_toggle_act: "grid",
            self.loupe_toggle_act: "loupe",
            self.snap_toggle_act: "snap",
            self.theme_toggle_act: "theme",
            self.settings_act: "settings",
        }
        for act, icon_name in icon_map.items():
            act.setIcon(load_svg_icon(icon_name, theme_name=theme))

    def _build_menus(self) -> None:
        mb = self.menuBar()
        assert mb is not None

        file_menu = mb.addMenu("&File")
        assert file_menu is not None
        file_menu.addAction(self.open_folder_act)
        file_menu.addAction(self.open_coco_act)
        file_menu.addAction(self.change_label_dir_act)
        file_menu.addAction(self.reload_labels_act)
        file_menu.addSeparator()
        file_menu.addAction(self.save_act)
        file_menu.addAction(self.save_all_act)
        file_menu.addAction(self.export_act)
        file_menu.addSeparator()
        file_menu.addAction(self.delete_image_act)
        file_menu.addSeparator()
        file_menu.addAction(self.auto_save_act)
        file_menu.addAction(self.settings_act)
        file_menu.addSeparator()
        file_menu.addAction(self.quit_act)

        edit_menu = mb.addMenu("&Edit")
        assert edit_menu is not None
        edit_menu.addAction(self.undo_act)
        edit_menu.addAction(self.redo_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.duplicate_act)
        edit_menu.addAction(self.delete_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self.prompt_class_act)

        tools_menu = mb.addMenu("&Tools")
        assert tools_menu is not None
        tools_menu.addAction(self.select_tool_act)
        tools_menu.addAction(self.draw_tool_act)
        tools_menu.addAction(self.keypoint_tool_act)
        tools_menu.addSeparator()
        tools_menu.addAction(self.keypoint_schema_act)
        tools_menu.addAction(self.snap_toggle_act)

        view_menu = mb.addMenu("&View")
        assert view_menu is not None
        view_menu.addAction(self.zoom_in_act)
        view_menu.addAction(self.zoom_out_act)
        view_menu.addAction(self.zoom_fit_act)
        view_menu.addAction(self.zoom_actual_act)
        view_menu.addSeparator()
        view_menu.addAction(self.center_toggle_act)
        view_menu.addAction(self.labels_toggle_act)
        view_menu.addAction(self.dims_toggle_act)
        view_menu.addAction(self.keypoints_toggle_act)
        view_menu.addAction(self.crosshair_toggle_act)
        view_menu.addAction(self.grid_toggle_act)
        view_menu.addAction(self.loupe_toggle_act)
        view_menu.addSeparator()
        view_menu.addAction(self.theme_toggle_act)

        nav_menu = mb.addMenu("&Navigate")
        assert nav_menu is not None
        nav_menu.addAction(self.prev_act)
        nav_menu.addAction(self.next_act)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main Toolbar", self)
        tb.setObjectName("mainToolbar")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(tb)

        tb.addAction(self.open_folder_act)
        tb.addAction(self.save_act)
        tb.addAction(self.export_act)
        tb.addSeparator()

        tb.addAction(self.prev_act)
        tb.addAction(self.next_act)
        tb.addSeparator()

        tb.addAction(self.select_tool_act)
        tb.addAction(self.draw_tool_act)
        tb.addAction(self.keypoint_tool_act)
        tb.addAction(self.keypoint_schema_act)
        tb.addSeparator()

        tb.addAction(self.undo_act)
        tb.addAction(self.redo_act)
        tb.addSeparator()

        tb.addAction(self.zoom_out_act)
        tb.addAction(self.zoom_in_act)
        tb.addAction(self.zoom_fit_act)
        tb.addSeparator()

        tb.addAction(self.center_toggle_act)
        tb.addAction(self.labels_toggle_act)
        tb.addAction(self.dims_toggle_act)
        tb.addAction(self.keypoints_toggle_act)
        tb.addAction(self.crosshair_toggle_act)
        tb.addAction(self.grid_toggle_act)
        tb.addAction(self.loupe_toggle_act)
        tb.addAction(self.snap_toggle_act)
        tb.addSeparator()

        # Active annotation format selector
        tb.addWidget(QLabel(" Format: "))
        self.format_combo = QComboBox()
        for fmt in self.workspace.format_registry.all_formats():
            self.format_combo.addItem(fmt.display_name, fmt.name)
        self.format_combo.currentIndexChanged.connect(self._on_format_combo_changed)
        tb.addWidget(self.format_combo)

        tb.addSeparator()
        tb.addAction(self.theme_toggle_act)
        tb.addAction(self.settings_act)

    def _build_status_bar(self) -> None:
        sb = QStatusBar(self)
        self.setStatusBar(sb)

        self.status_message_lbl = QLabel("Ready")
        sb.addWidget(self.status_message_lbl, 1)

        self.status_image_lbl = QLabel("No image")
        sb.addPermanentWidget(self.status_image_lbl)

        self.status_cursor_lbl = QLabel("x: —  y: —")
        self.status_cursor_lbl.setMinimumWidth(160)
        sb.addPermanentWidget(self.status_cursor_lbl)

        self.status_zoom_lbl = QLabel("100%")
        self.status_zoom_lbl.setMinimumWidth(64)
        sb.addPermanentWidget(self.status_zoom_lbl)

        self.status_tool_lbl = QLabel("Tool: Select")
        self.status_tool_lbl.setMinimumWidth(100)
        sb.addPermanentWidget(self.status_tool_lbl)

    def _connect_signals(self) -> None:
        # Canvas signals
        self.view.cursor_moved.connect(self._on_cursor_moved)
        self.view.zoom_changed.connect(self._on_zoom_changed)
        self.view.tool_changed.connect(self._on_tool_changed)
        self.view.selection_changed.connect(self._on_selection_changed)
        self.view.box_created.connect(self._on_box_created)
        self.view.keypoints_annotation_created.connect(self._on_keypoints_annotation_created)
        self.view.keypoint_placed_on_selected.connect(self._on_keypoint_placed_on_selected)
        self.view.keypoint_visibility_toggled.connect(self._on_keypoint_visibility_toggled)
        self.view.geometry_preview_changed.connect(self.inspector_panel.preview_bbox)
        self.view.geometry_edit_finished.connect(self._on_geometry_edit_finished)
        self.view.annotation_edit_finished.connect(self._on_annotation_edit_finished)
        self.view.edit_class_requested.connect(self._on_edit_class_requested)
        self.view.tool_status_message.connect(self.status_message_lbl.setText)

        # Panel signals
        self.file_panel.image_selected.connect(self.load_image_at_index)
        self.file_panel.image_delete_requested.connect(self.delete_image_at_index)

        self.label_panel.annotation_selected.connect(self._on_selection_changed)
        self.label_panel.annotation_visibility_toggled.connect(self._on_annotation_visibility_toggled)
        self.label_panel.annotation_delete_requested.connect(self.delete_annotation_by_id)
        self.label_panel.annotation_edit_class_requested.connect(self._on_edit_class_requested)

        self.class_panel.active_class_changed.connect(self._on_active_class_changed)
        self.class_panel.class_added.connect(self._on_class_added)
        self.class_panel.class_renamed.connect(self._on_class_renamed)
        self.class_panel.class_color_changed.connect(self._on_class_color_changed)
        self.class_panel.class_visibility_toggled.connect(self._on_class_visibility_toggled)
        self.class_panel.class_deleted.connect(self._on_class_deleted)
        self.class_panel.load_classes_requested.connect(self.load_classes_dialog)
        self.class_panel.save_classes_requested.connect(self.save_classes_dialog)

        self.inspector_panel.geometry_committed.connect(self._on_inspector_geometry_committed)
        self.inspector_panel.keypoints_committed.connect(self._on_inspector_keypoints_committed)
        self.inspector_panel.class_committed.connect(self._on_inspector_class_committed)
        self.inspector_panel.mode_changed.connect(self._on_inspector_mode_changed)

    def _apply_settings_to_ui(self) -> None:
        s = self.settings
        # Sync toggles without firing cascading redundant saves
        for act, val in (
            (self.center_toggle_act, s.show_center),
            (self.labels_toggle_act, s.show_labels),
            (self.dims_toggle_act, s.show_dimensions),
            (self.keypoints_toggle_act, s.show_keypoints),
            (self.crosshair_toggle_act, s.show_crosshair),
            (self.grid_toggle_act, s.show_pixel_grid),
            (self.loupe_toggle_act, s.show_loupe),
            (self.snap_toggle_act, s.snap_to_pixel),
        ):
            act.blockSignals(True)
            act.setChecked(val)
            act.blockSignals(False)

        self.auto_save_act.setChecked(s.auto_save)
        self.prompt_class_act.setChecked(s.prompt_class_on_create)
        self.inspector_panel.set_mode(s.inspector_mode)

        self.scene.show_center = s.show_center
        self.scene.show_labels = s.show_labels
        self.scene.show_dimensions = s.show_dimensions
        self.scene.show_keypoints = s.show_keypoints
        self._sync_keypoint_schema_to_canvas()

        self.view.snap_to_pixel = s.snap_to_pixel
        self.view.crosshair_overlay.enabled = s.show_crosshair
        self.view.pixel_grid_overlay.enabled = s.show_pixel_grid
        self.view.pixel_grid_overlay.min_zoom = s.pixel_grid_min_zoom
        self.view.loupe_overlay.enabled = s.show_loupe
        self.view.loupe_overlay.magnification = s.loupe_zoom
        self.view.loupe_overlay.size = s.loupe_size
        self.view.set_canvas_background(CANVAS_BACKGROUNDS.get(s.theme, "#14161A"))

        # Sync format combo
        self.format_combo.blockSignals(True)
        for i in range(self.format_combo.count()):
            if self.format_combo.itemData(i) == self.workspace.active_format_name:
                self.format_combo.setCurrentIndex(i)
                break
        self.format_combo.blockSignals(False)

        self.workspace.export_options = s.to_export_options()

        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, s.theme)
        self._refresh_action_icons()

        rec = self.workspace.current_record
        if rec is not None:
            self.scene.refresh_styles(rec.annotations, self.workspace.dataset.classes)
        self.view.viewport().update()

    # ------------------------------------------------------------------
    # Quick-Select Class Hotkey (1-9)
    # ------------------------------------------------------------------

    def _select_class_by_hotkey(self, number: int) -> None:
        cls_item = self.workspace.dataset.classes.hotkey_class(number)
        if cls_item is not None:
            self.class_panel.select_class_id(cls_item.id)
            self.status_message_lbl.setText(f"Active class [{number}]: {cls_item.name}")

    # ------------------------------------------------------------------
    # Dataset / Image Loading & Saving
    # ------------------------------------------------------------------

    def _sync_keypoint_schema_to_canvas(self) -> None:
        schema = self.workspace.dataset.keypoint_schema
        self.view.keypoint_schema = schema
        self.scene.keypoint_skeleton = list(schema.skeleton)

    def _sync_format_combo(self) -> None:
        self.format_combo.blockSignals(True)
        for i in range(self.format_combo.count()):
            if self.format_combo.itemData(i) == self.workspace.active_format_name:
                self.format_combo.setCurrentIndex(i)
                break
        self.format_combo.blockSignals(False)

    def _format_load_status_message(self, total_boxes: int) -> str:
        fmt_display = self.workspace.active_format.display_name
        if total_boxes <= 0:
            return f"Opened folder ({len(self.workspace.dataset.images)} images, {fmt_display})"
        if self.workspace.missing_classes_file:
            return (
                f"Loaded {total_boxes} box(es) ({fmt_display}) — "
                f"no classes.txt/data.yaml found; rename classes in Classes panel"
            )
        target_name = self.workspace.label_target.name if self.workspace.label_target else ""
        return f"Loaded {total_boxes} box(es) from {fmt_display} ({target_name})"

    def open_image_folder(
        self,
        image_dir: Path,
        *,
        label_target: Path | None = None,
        format_name: str | None = None,
        auto_discover: bool = True,
        prompt_on_conflict: bool = True,
    ) -> None:
        self._maybe_auto_save_current()
        image_dir = Path(image_dir)
        resolved_format = format_name
        resolved_target = label_target
        preload_labels = True

        # Auto-discover pre-existing labels across standard folders & formats when not explicitly specified.
        if auto_discover and resolved_target is None and resolved_format is None:
            discovered = self.workspace.discover_sources_for_folder(image_dir)
            if len(discovered) == 1:
                chosen = discovered[0]
                resolved_format = chosen.format_name
                resolved_target = chosen.label_target
            elif len(discovered) > 1:
                if prompt_on_conflict:
                    dlg = LabelSourcePickerDialog(discovered, image_dir, parent=self)
                    if dlg.exec() == LabelSourcePickerDialog.DialogCode.Accepted:
                        chosen = dlg.selected_source()
                        if chosen is not None:
                            resolved_format = chosen.format_name
                            resolved_target = chosen.label_target
                        else:
                            preload_labels = False
                    else:
                        preload_labels = False
                else:
                    chosen = discovered[0]
                    resolved_format = chosen.format_name
                    resolved_target = chosen.label_target

        self.workspace.open_folder(
            image_dir,
            label_target=resolved_target,
            format_name=resolved_format or self.workspace.active_format_name,
            preload_labels=preload_labels,
        )
        self.settings.active_format = self.workspace.active_format_name
        self._sync_format_combo()
        self._sync_keypoint_schema_to_canvas()

        self.settings.last_image_dir = str(image_dir)
        if self.workspace.dataset.label_dir is not None:
            self.settings.last_label_dir = str(self.workspace.dataset.label_dir)

        # Ensure at least one default class exists if none were discovered.
        if len(self.workspace.dataset.classes) == 0:
            self.workspace.dataset.classes.add("object")

        self.class_panel.sync_classes(self.workspace.dataset.classes)
        self._active_class_id = self.class_panel.active_class_id
        self._update_active_class_color()

        self.file_panel.set_records(self.workspace.dataset.images, self.workspace.current_index)

        if self.workspace.dataset.images:
            self.load_image_at_index(0)
            self.status_message_lbl.setText(
                self._format_load_status_message(self.workspace.total_annotation_count())
            )
        else:
            self.scene.clear_image()
            self.exif_banner.hide()
            self._sync_all(None)
            self.status_image_lbl.setText("0 images")

    def reload_labels_from_disk(self, *, confirm_dirty: bool = True) -> None:
        """Reload annotations for the active format from disk."""
        if not self.workspace.dataset.images:
            return
        if confirm_dirty and self.workspace.has_dirty_records():
            ans = QMessageBox.question(
                self,
                "Reload Labels from Disk",
                "You have unsaved annotation edits. Discard them and reload labels from disk?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        fmt_name = self.workspace.active_format_name
        target = self.workspace.label_target
        sources = self.workspace.discover_sources_for_current_dataset(format_filter=fmt_name)
        if sources:
            resolved_target = target.resolve() if target is not None else None
            target_has_matches = any(
                s.label_target.resolve() == resolved_target for s in sources
            )
            if not target_has_matches:
                target = sources[0].label_target

        total = self.workspace.reload_labels_from_disk(format_name=fmt_name, label_target=target)
        if len(self.workspace.dataset.classes) == 0:
            self.workspace.dataset.classes.add("object")

        self.undo_stack.clear()
        self._sync_keypoint_schema_to_canvas()
        self.class_panel.sync_classes(self.workspace.dataset.classes)
        self._active_class_id = self.class_panel.active_class_id
        self._update_active_class_color()
        self.file_panel.set_records(self.workspace.dataset.images, self.workspace.current_index)
        self._sync_all(None)
        self.status_message_lbl.setText(self._format_load_status_message(total))

    def open_image_folder_dialog(self) -> None:
        start_dir = self.settings.last_image_dir or str(Path.cwd())
        folder = QFileDialog.getExistingDirectory(self, "Open Image Folder", start_dir)
        if folder:
            self.open_image_folder(Path(folder))

    def open_coco_dialog(self) -> None:
        start_dir = self.settings.last_label_dir or self.settings.last_image_dir or str(Path.cwd())
        json_path, _ = QFileDialog.getOpenFileName(
            self,
            "Open COCO Annotations JSON",
            start_dir,
            "COCO JSON (*.json);;All Files (*)",
        )
        if not json_path:
            return
        img_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Image Folder for COCO Dataset",
            str(Path(json_path).parent),
        )
        if not img_dir:
            return
        self.open_image_folder(Path(img_dir), label_target=Path(json_path), format_name="coco")
        self._apply_settings_to_ui()

    def change_label_dir_dialog(self) -> None:
        fmt = self.workspace.active_format
        start = str(self.workspace.label_target or self.settings.last_label_dir or Path.cwd())
        if fmt.kind == "dataset":
            path_str, _ = QFileDialog.getSaveFileName(
                self,
                "Select COCO JSON File",
                start,
                "JSON Files (*.json);;All Files (*)",
            )
            if not path_str:
                return
            target = Path(path_str)
        else:
            dir_str = QFileDialog.getExistingDirectory(self, "Select Label Directory", start)
            if not dir_str:
                return
            target = Path(dir_str)
        self.workspace.set_active_format(fmt.name, label_target=target, reload_from_disk=True)
        self.class_panel.sync_classes(self.workspace.dataset.classes, self._active_class_id)
        self.file_panel.set_records(self.workspace.dataset.images, self.workspace.current_index)
        if self.workspace.current_record is not None:
            self._sync_all(None)
        self.status_message_lbl.setText(f"Label target set to: {target}")

    def load_image_at_index(self, index: int) -> None:
        images = self.workspace.dataset.images
        if not (0 <= index < len(images)):
            return

        if index != self.workspace.current_index:
            self._maybe_auto_save_current()

        self.workspace.current_index = index
        record = images[index]
        self.workspace.ensure_record_loaded(record)

        try:
            loaded = load_image(record.image_path)
        except Exception as exc:
            QMessageBox.warning(self, "Image Load Error", f"Failed to load {record.filename}:\n{exc}")
            return

        record.width = loaded.width
        record.height = loaded.height
        record.depth = loaded.depth
        record.exif_orientation = loaded.exif_orientation

        qimg = QImage(
            loaded.rgba_bytes,
            loaded.width,
            loaded.height,
            loaded.width * 4,
            QImage.Format.Format_RGBA8888,
        ).copy()
        pixmap = QPixmap.fromImage(qimg)

        self.undo_stack.clear()
        self.scene.set_image(pixmap)
        self.view.fit_to_view()

        if loaded.exif_warning:
            self.exif_banner_label.setText(f"⚠ {loaded.exif_warning}")
            self.exif_banner.show()
        else:
            self.exif_banner.hide()

        self.file_panel.set_current_index(index)
        self.class_panel.sync_classes(self.workspace.dataset.classes, self._active_class_id)
        self._sync_all(None)
        self.status_image_lbl.setText(
            f"{record.filename}  ({record.width}×{record.height})  [{index + 1}/{len(images)}]"
        )

    def prev_image(self) -> None:
        visible = self.file_panel.visible_dataset_indices()
        if not visible:
            return
        cur = self.workspace.current_index
        if cur in visible:
            pos = visible.index(cur)
            if pos > 0:
                self.load_image_at_index(visible[pos - 1])
        else:
            self.load_image_at_index(visible[0])

    def next_image(self) -> None:
        visible = self.file_panel.visible_dataset_indices()
        if not visible:
            return
        cur = self.workspace.current_index
        if cur in visible:
            pos = visible.index(cur)
            if pos + 1 < len(visible):
                self.load_image_at_index(visible[pos + 1])
        else:
            self.load_image_at_index(visible[0])

    def _maybe_auto_save_current(self) -> None:
        rec = self.workspace.current_record
        if self.settings.auto_save and rec is not None and rec.dirty:
            self.save_current_image()

    def save_current_image(self) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        try:
            out_path = self.workspace.save_record(rec)
            self.file_panel.refresh_record(self.workspace.current_index)
            self.status_message_lbl.setText(f"Saved: {out_path.name}")
        except Exception as exc:
            QMessageBox.warning(self, "Save Error", f"Failed to save annotations:\n{exc}")

    def delete_current_image(self) -> None:
        """Delete the currently displayed image and its label(s)."""
        if 0 <= self.workspace.current_index < len(self.workspace.dataset.images):
            self.delete_image_at_index(self.workspace.current_index)

    def delete_image_at_index(
        self,
        index: int,
        *,
        confirm: bool = True,
    ) -> bool:
        """Move the image at `index` and its label file(s) to the sibling 'rejected' folder."""
        images = self.workspace.dataset.images
        if not (0 <= index < len(images)):
            return False

        record = images[index]
        fmt = self.workspace.active_format
        label_files = self.workspace.label_files_for_record(record)
        rejected_dir = self.workspace.rejected_dir(record)

        if confirm:
            lines = [f"Image: {record.filename}"]
            if fmt.kind == "dataset":
                if self.workspace.label_target is not None and self.workspace.label_target.is_file():
                    lines.append(
                        f"Labels: remove annotations from {self.workspace.label_target.name}"
                    )
                else:
                    lines.append("Labels: remove in-memory annotations")
            elif label_files:
                names = ", ".join(p.name for p in label_files)
                lines.append(f"Label file(s): {names}")
            else:
                lines.append("Label file: (none on disk)")

            if rejected_dir is not None:
                lines.append(f"Destination: {rejected_dir}")

            message = "Move this image and its label to the 'rejected' folder?\n\n" + "\n".join(lines)
            ans = QMessageBox.warning(
                self,
                "Delete Image & Label",
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return False

        # If deleting a non-current image, keep any edits on the active image untouched;
        # if deleting the current image, skip auto-saving it before removal.
        deleting_current = index == self.workspace.current_index

        try:
            result = self.workspace.delete_image(index)
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Delete Error",
                f"Failed to move {record.filename} to 'rejected':\n{exc}",
            )
            return False

        self.file_panel.set_records(self.workspace.dataset.images, self.workspace.current_index)

        if not self.workspace.dataset.images:
            self.undo_stack.clear()
            self.scene.clear_image()
            self.exif_banner.hide()
            self._sync_all(None)
            self.status_image_lbl.setText("0 images")
        elif deleting_current:
            # Force reload of the newly selected image at `self.workspace.current_index`.
            target_idx = self.workspace.current_index
            self.workspace.current_index = -1
            self.load_image_at_index(target_idx)
        else:
            rec = self.workspace.current_record
            if rec is not None:
                self.status_image_lbl.setText(
                    f"{rec.filename}  ({rec.width}×{rec.height})  "
                    f"[{self.workspace.current_index + 1}/{len(self.workspace.dataset.images)}]"
                )

        if result.moved_label_paths:
            lbl_info = f" + {len(result.moved_label_paths)} label file(s)"
        elif result.updated_dataset_file is not None:
            lbl_info = f" + updated {result.updated_dataset_file.name}"
        else:
            lbl_info = ""
        dest_name = result.rejected_dir.name if result.rejected_dir is not None else "rejected"
        self.status_message_lbl.setText(
            f"Moved {result.image_path.name}{lbl_info} to '{dest_name}'"
        )
        return True

    def save_all_images(self) -> None:
        try:
            saved = self.workspace.save_all()
            self.file_panel.set_records(self.workspace.dataset.images, self.workspace.current_index)
            self.status_message_lbl.setText(f"Saved {len(saved)} file(s).")
        except Exception as exc:
            QMessageBox.warning(self, "Save Error", f"Failed to save dataset:\n{exc}")

    # ------------------------------------------------------------------
    # Annotation Mutations (All via QUndoStack)
    # ------------------------------------------------------------------

    def _sync_all(self, selected_id: str | None) -> None:
        rec = self.workspace.current_record
        classes = self.workspace.dataset.classes
        if rec is None:
            self.scene.clear_annotations()
            self.label_panel.sync_annotations([], classes, None)
            self.inspector_panel.set_annotation(None, classes, 0, 0)
            return

        self._syncing_selection = True
        try:
            self.scene.sync_annotations(rec.annotations, classes, preserve_selection=False)
            self.scene.set_selected_id(selected_id)
            self.label_panel.sync_annotations(rec.annotations, classes, selected_id)
            selected_ann = rec.get_annotation(selected_id) if selected_id else None
            self.inspector_panel.set_annotation(selected_ann, classes, rec.width, rec.height)
            self.file_panel.refresh_record(self.workspace.current_index)
        finally:
            self._syncing_selection = False

    def _ensure_active_class_id(self) -> int:
        classes = self.workspace.dataset.classes
        if self._active_class_id is not None and classes.get_by_id(self._active_class_id) is not None:
            return self._active_class_id
        if len(classes) == 0:
            cls_item = classes.add("object")
            self._active_class_id = cls_item.id
            self.class_panel.sync_classes(classes, cls_item.id)
            self._update_active_class_color()
            return cls_item.id
        first = classes.all_classes()[0]
        self._active_class_id = first.id
        return first.id

    def _on_box_created(self, bbox: BBox2D) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        classes = self.workspace.dataset.classes
        class_id = self._ensure_active_class_id()

        if self.settings.prompt_class_on_create:
            cur_cls = classes.get_by_id(class_id)
            dlg = ClassPickerDialog(
                classes.names(),
                default_name=cur_cls.name if cur_cls else "",
                parent=self,
            )
            if dlg.exec() != ClassPickerDialog.DialogCode.Accepted:
                return
            chosen_name = dlg.selected_class_name()
            if not chosen_name:
                return
            cls_item = classes.get_or_create(chosen_name)
            class_id = cls_item.id
            self._active_class_id = class_id
            self.class_panel.sync_classes(classes, class_id)
            self._update_active_class_color()

        ann = BBoxAnnotation(class_id=class_id, geometry=bbox)
        self.undo_stack.push(AddAnnotationCommand(rec, ann, self._sync_all))
        self.status_message_lbl.setText(
            f"Added box ({bbox.width:.1f}×{bbox.height:.1f})"
        )

    def _ensure_pose_format_if_plain_yolo(self) -> bool:
        """Auto-upgrade plain YOLO (.txt) to YOLO-Pose (.txt) when keypoints are created."""
        if self.workspace.active_format_name == "yolo":
            self.workspace.set_active_format("yolo_pose", reload_from_disk=False)
            self.settings.active_format = "yolo_pose"
            self._sync_format_combo()
            return True
        return False

    def _on_keypoints_annotation_created(
        self,
        bbox: BBox2D,
        keypoints: list[Keypoint2D],
    ) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        classes = self.workspace.dataset.classes
        class_id = self._ensure_active_class_id()

        if self.settings.prompt_class_on_create:
            cur_cls = classes.get_by_id(class_id)
            dlg = ClassPickerDialog(
                classes.names(),
                default_name=cur_cls.name if cur_cls else "",
                parent=self,
            )
            if dlg.exec() != ClassPickerDialog.DialogCode.Accepted:
                return
            chosen_name = dlg.selected_class_name()
            if not chosen_name:
                return
            cls_item = classes.get_or_create(chosen_name)
            class_id = cls_item.id
            self._active_class_id = class_id
            self.class_panel.sync_classes(classes, class_id)
            self._update_active_class_color()

        upgraded = self._ensure_pose_format_if_plain_yolo()
        ann = BBoxAnnotation(class_id=class_id, geometry=bbox, keypoints=list(keypoints))
        self.undo_stack.push(
            AddAnnotationCommand(rec, ann, self._sync_all, text="Add Keypoint Object")
        )
        labeled_cnt = sum(1 for kp in keypoints if kp.is_labeled)
        suffix = " · Format switched to YOLO-Pose (.txt)" if upgraded else ""
        self.status_message_lbl.setText(
            f"Added object with {labeled_cnt}/{len(keypoints)} keypoint(s){suffix}"
        )

    def _on_keypoint_placed_on_selected(
        self,
        annotation_id: str,
        slot_index: int,
        keypoint: Keypoint2D,
    ) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        ann = rec.get_annotation(annotation_id)
        if not isinstance(ann, BBoxAnnotation):
            return

        schema = self.workspace.dataset.keypoint_schema
        old_bbox = ann.bbox
        old_kpts = list(ann.keypoints)
        new_kpts = list(old_kpts)
        while len(new_kpts) < max(schema.num_keypoints, slot_index + 1):
            idx = len(new_kpts)
            new_kpts.append(Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name=schema.name_for(idx)))
        new_kpts[slot_index] = keypoint

        new_bbox = old_bbox
        if keypoint.is_labeled:
            new_bbox = BBox2D(
                min(old_bbox.xmin, keypoint.x),
                min(old_bbox.ymin, keypoint.y),
                max(old_bbox.xmax, keypoint.x),
                max(old_bbox.ymax, keypoint.y),
            ).clamp(float(rec.width), float(rec.height))

        self._ensure_pose_format_if_plain_yolo()
        self.undo_stack.push(
            UpdateKeypointsCommand(
                rec,
                annotation_id,
                old_bbox,
                new_bbox,
                old_kpts,
                new_kpts,
                self._sync_all,
                text=f"Place Keypoint #{slot_index + 1}",
            )
        )

    def _on_keypoint_visibility_toggled(
        self,
        annotation_id: str,
        kp_index: int,
        clear_to_zero: bool,
    ) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        ann = rec.get_annotation(annotation_id)
        if not isinstance(ann, BBoxAnnotation) or not (0 <= kp_index < len(ann.keypoints)):
            return

        old_kpts = list(ann.keypoints)
        old_kp = old_kpts[kp_index]
        if clear_to_zero:
            new_kp = Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name=old_kp.name)
        else:
            next_vis = KPT_OCCLUDED if old_kp.visibility == KPT_VISIBLE else KPT_VISIBLE
            new_kp = Keypoint2D(old_kp.x, old_kp.y, next_vis, name=old_kp.name)

        new_kpts = list(old_kpts)
        new_kpts[kp_index] = new_kp
        self.undo_stack.push(
            UpdateKeypointsCommand(
                rec,
                annotation_id,
                ann.bbox,
                ann.bbox,
                old_kpts,
                new_kpts,
                self._sync_all,
                text="Toggle Keypoint Visibility",
            )
        )

    def _on_geometry_edit_finished(
        self,
        annotation_id: str,
        old_bbox: BBox2D,
        new_bbox: BBox2D,
    ) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        self.undo_stack.push(
            UpdateGeometryCommand(rec, annotation_id, old_bbox, new_bbox, self._sync_all)
        )

    def _on_annotation_edit_finished(
        self,
        annotation_id: str,
        old_bbox: BBox2D,
        new_bbox: BBox2D,
        old_keypoints: list[Keypoint2D],
        new_keypoints: list[Keypoint2D],
    ) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        self.undo_stack.push(
            UpdateKeypointsCommand(
                rec,
                annotation_id,
                old_bbox,
                new_bbox,
                old_keypoints,
                new_keypoints,
                self._sync_all,
                text="Edit Keypoint / Box",
            )
        )

    def _on_inspector_keypoints_committed(
        self,
        annotation_id: str,
        new_keypoints: list[Keypoint2D],
    ) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        ann = rec.get_annotation(annotation_id)
        if not isinstance(ann, BBoxAnnotation):
            return
        old_kpts = list(ann.keypoints)
        if old_kpts == new_keypoints:
            return
        self.undo_stack.push(
            UpdateKeypointsCommand(
                rec,
                annotation_id,
                ann.bbox,
                ann.bbox,
                old_kpts,
                new_keypoints,
                self._sync_all,
                text="Edit Keypoint Coordinates",
            )
        )

    def _on_inspector_geometry_committed(self, annotation_id: str, new_bbox: BBox2D) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        ann = rec.get_annotation(annotation_id)
        if ann is None:
            return
        old_bbox = ann.geometry.bounding_box()
        if old_bbox == new_bbox:
            return
        self.undo_stack.push(
            UpdateGeometryCommand(rec, annotation_id, old_bbox, new_bbox, self._sync_all)
        )

    def _on_inspector_class_committed(self, annotation_id: str, new_class_id: int) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        ann = rec.get_annotation(annotation_id)
        if ann is None or ann.class_id == new_class_id:
            return
        self.undo_stack.push(
            ChangeClassCommand(rec, annotation_id, ann.class_id, new_class_id, self._sync_all)
        )

    def _on_edit_class_requested(self, annotation_id: str) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        ann = rec.get_annotation(annotation_id)
        if ann is None:
            return
        classes = self.workspace.dataset.classes
        cur_cls = classes.get_by_id(ann.class_id)
        dlg = ClassPickerDialog(
            classes.names(),
            default_name=cur_cls.name if cur_cls else "",
            parent=self,
        )
        if dlg.exec() != ClassPickerDialog.DialogCode.Accepted:
            return
        chosen_name = dlg.selected_class_name()
        if not chosen_name:
            return
        cls_item = classes.get_or_create(chosen_name)
        self.class_panel.sync_classes(classes, self._active_class_id)
        if cls_item.id != ann.class_id:
            self.undo_stack.push(
                ChangeClassCommand(rec, annotation_id, ann.class_id, cls_item.id, self._sync_all)
            )

    def delete_annotation_by_id(self, annotation_id: str) -> None:
        rec = self.workspace.current_record
        if rec is None or rec.get_annotation(annotation_id) is None:
            return
        self.undo_stack.push(DeleteAnnotationCommand(rec, annotation_id, self._sync_all))

    def delete_selected_annotation(self) -> None:
        if self.scene.selected_id is not None:
            self.delete_annotation_by_id(self.scene.selected_id)

    def duplicate_selected_annotation(self) -> None:
        rec = self.workspace.current_record
        if rec is None or self.scene.selected_id is None:
            return
        ann = rec.get_annotation(self.scene.selected_id)
        if ann is None:
            return
        offset = 10.0
        old_bbox = ann.geometry.bounding_box()
        shifted = old_bbox.translated_clamped(
            offset, offset, float(rec.width), float(rec.height)
        )
        dx = shifted.xmin - old_bbox.xmin
        dy = shifted.ymin - old_bbox.ymin
        dup_kpts = (
            [kp.translated(dx, dy).clamp(float(rec.width), float(rec.height)) for kp in ann.keypoints]
            if isinstance(ann, BBoxAnnotation) and ann.has_keypoints
            else []
        )
        dup = BBoxAnnotation(class_id=ann.class_id, geometry=shifted, keypoints=dup_kpts)
        self.undo_stack.push(
            AddAnnotationCommand(rec, dup, self._sync_all, text="Duplicate Bounding Box")
        )

    # ------------------------------------------------------------------
    # Selection, Visibility & Class Panel Handlers
    # ------------------------------------------------------------------

    def _on_selection_changed(self, annotation_id: str | None) -> None:
        if self._syncing_selection:
            return
        self._syncing_selection = True
        try:
            self.scene.set_selected_id(annotation_id)
            self.label_panel.set_selected_id(annotation_id)
            rec = self.workspace.current_record
            if rec is not None:
                ann = rec.get_annotation(annotation_id) if annotation_id else None
                self.inspector_panel.set_annotation(
                    ann, self.workspace.dataset.classes, rec.width, rec.height
                )
        finally:
            self._syncing_selection = False

    def _on_annotation_visibility_toggled(self, annotation_id: str, visible: bool) -> None:
        rec = self.workspace.current_record
        if rec is None:
            return
        ann = rec.get_annotation(annotation_id)
        if ann is not None:
            ann.visible = visible
            self.scene.refresh_styles(rec.annotations, self.workspace.dataset.classes)

    def _update_active_class_color(self) -> None:
        if self._active_class_id is None:
            return
        cls_item = self.workspace.dataset.classes.get_by_id(self._active_class_id)
        if cls_item is not None:
            self.view.active_class_color = cls_item.color

    def _on_active_class_changed(self, class_id: int) -> None:
        self._active_class_id = class_id
        self._update_active_class_color()

    def _on_class_added(self, name: str) -> None:
        classes = self.workspace.dataset.classes
        try:
            cls_item = classes.add(name)
        except ValueError as exc:
            QMessageBox.information(self, "Class Exists", str(exc))
            return
        self._active_class_id = cls_item.id
        self.class_panel.sync_classes(classes, cls_item.id)
        self._update_active_class_color()
        self._sync_all(self.scene.selected_id)

    def _on_class_renamed(self, class_id: int, new_name: str) -> None:
        try:
            self.workspace.dataset.classes.rename(class_id, new_name)
        except ValueError as exc:
            QMessageBox.information(self, "Rename Class", str(exc))
            return
        self.class_panel.sync_classes(self.workspace.dataset.classes, self._active_class_id)
        self._sync_all(self.scene.selected_id)

    def _on_class_color_changed(self, class_id: int, color: str) -> None:
        self.workspace.dataset.classes.set_color(class_id, color)
        self.class_panel.sync_classes(self.workspace.dataset.classes, self._active_class_id)
        self._update_active_class_color()
        self._sync_all(self.scene.selected_id)

    def _on_class_visibility_toggled(self, class_id: int, visible: bool) -> None:
        self.workspace.dataset.classes.set_visible(class_id, visible)
        rec = self.workspace.current_record
        if rec is not None:
            self.scene.refresh_styles(rec.annotations, self.workspace.dataset.classes)

    def _on_class_deleted(self, class_id: int) -> None:
        classes = self.workspace.dataset.classes
        classes.remove(class_id)
        if self._active_class_id == class_id:
            self._active_class_id = classes.all_classes()[0].id if classes else None
        self.class_panel.sync_classes(classes, self._active_class_id)
        self._update_active_class_color()
        self._sync_all(self.scene.selected_id)

    def load_classes_dialog(self) -> None:
        start = self.settings.last_label_dir or self.settings.last_image_dir or str(Path.cwd())
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Load Classes File",
            start,
            "Class Files (*.txt *.yaml *.yml);;All Files (*)",
        )
        if not path_str:
            return
        self.workspace.load_classes_file(Path(path_str))
        self.class_panel.sync_classes(self.workspace.dataset.classes, self._active_class_id)
        self._update_active_class_color()
        self._sync_all(self.scene.selected_id)

    def save_classes_dialog(self) -> None:
        start = self.settings.last_label_dir or self.settings.last_image_dir or str(Path.cwd())
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Save Classes File",
            str(Path(start) / "classes.txt"),
            "Text Files (*.txt);;YAML Files (*.yaml *.yml)",
        )
        if not path_str:
            return
        out = self.workspace.save_classes_file(Path(path_str))
        self.status_message_lbl.setText(f"Saved classes to {out.name}")

    # ------------------------------------------------------------------
    # Dialogs, Format Switching & Visual Toggles
    # ------------------------------------------------------------------

    def open_export_dialog(self) -> None:
        default_dir = self.workspace.dataset.label_dir or self.workspace.dataset.root_dir
        dlg = ExportDialog(
            self.workspace.format_registry,
            self.settings.to_export_options(),
            default_dir=default_dir,
            parent=self,
        )
        if dlg.exec() != ExportDialog.DialogCode.Accepted:
            return
        try:
            res = self.converter.export_dataset(
                self.workspace.dataset,
                dlg.selected_format_name(),
                dlg.target_path(),
                source_format_name=self.workspace.active_format_name,
                options=dlg.export_options(),
            )
            QMessageBox.information(
                self,
                "Export Complete",
                f"Exported {res.annotation_count} annotation(s) across {res.image_count} image(s) "
                f"({res.class_count} class(es)) to:\n{res.output_path}",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Export Error", f"Failed to export annotations:\n{exc}")

    def open_keypoint_schema_dialog(self) -> None:
        dlg = KeypointSchemaDialog(self.workspace.dataset.keypoint_schema, parent=self)
        if dlg.exec() == KeypointSchemaDialog.DialogCode.Accepted:
            self.workspace.dataset.keypoint_schema = dlg.build_schema()
            self._sync_keypoint_schema_to_canvas()
            rec = self.workspace.current_record
            if rec is not None:
                self.scene.refresh_styles(rec.annotations, self.workspace.dataset.classes)
            schema = self.workspace.dataset.keypoint_schema
            self.status_message_lbl.setText(
                f"Keypoint schema updated: {schema.num_keypoints} keypoints (kpt_shape={schema.kpt_shape})"
            )

    def open_settings_dialog(self) -> None:
        dlg = SettingsDialog(self.settings, parent=self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            dlg.apply_to_settings(self.settings)
            self._apply_settings_to_ui()
            if self._persist_settings:
                self.settings.save()

    def toggle_theme(self) -> None:
        self.settings.theme = "light" if self.settings.theme == "dark" else "dark"
        self._apply_settings_to_ui()
        if self._persist_settings:
            self.settings.save()

    def _on_visual_toggle(self) -> None:
        self.settings.show_center = self.center_toggle_act.isChecked()
        self.settings.show_labels = self.labels_toggle_act.isChecked()
        self.settings.show_dimensions = self.dims_toggle_act.isChecked()
        self.settings.show_keypoints = self.keypoints_toggle_act.isChecked()
        self.settings.show_crosshair = self.crosshair_toggle_act.isChecked()
        self.settings.show_pixel_grid = self.grid_toggle_act.isChecked()
        self.settings.show_loupe = self.loupe_toggle_act.isChecked()
        self.settings.snap_to_pixel = self.snap_toggle_act.isChecked()
        self._apply_settings_to_ui()

    def _on_auto_save_toggled(self, checked: bool) -> None:
        self.settings.auto_save = checked

    def _on_prompt_class_toggled(self, checked: bool) -> None:
        self.settings.prompt_class_on_create = checked

    def _on_inspector_mode_changed(self, mode: str) -> None:
        self.settings.inspector_mode = "cxcywh" if mode == "cxcywh" else "xyxy"

    def _on_format_combo_changed(self) -> None:
        fmt_name = str(self.format_combo.currentData())
        self.settings.active_format = fmt_name

        # Smart reload: if no unsaved edits exist, auto-discover & load disk labels for the new format.
        if self.workspace.dataset.images and not self.workspace.has_dirty_records():
            sources = self.workspace.discover_sources_for_current_dataset(format_filter=fmt_name)
            if sources:
                total = self.workspace.reload_labels_from_disk(
                    format_name=fmt_name,
                    label_target=sources[0].label_target,
                )
                if len(self.workspace.dataset.classes) == 0:
                    self.workspace.dataset.classes.add("object")
                self.undo_stack.clear()
                self._sync_keypoint_schema_to_canvas()
                self.class_panel.sync_classes(self.workspace.dataset.classes)
                self._active_class_id = self.class_panel.active_class_id
                self._update_active_class_color()
                self.file_panel.set_records(self.workspace.dataset.images, self.workspace.current_index)
                self._sync_all(None)
                self.status_message_lbl.setText(self._format_load_status_message(total))
                return

        self.workspace.set_active_format(fmt_name, reload_from_disk=False)
        if self.workspace.has_dirty_records():
            self.status_message_lbl.setText(
                f"Active format: {self.workspace.active_format.display_name} "
                "(kept unsaved edits; use File → Reload Labels to load from disk)"
            )
        else:
            self.status_message_lbl.setText(
                f"Active format: {self.workspace.active_format.display_name}"
            )

    # ------------------------------------------------------------------
    # Status Bar Updates
    # ------------------------------------------------------------------

    def _on_cursor_moved(self, x: float, y: float, inside: bool) -> None:
        if inside:
            self.status_cursor_lbl.setText(f"x: {x:.2f}  y: {y:.2f}")
        else:
            self.status_cursor_lbl.setText("x: —  y: —")

    def _on_zoom_changed(self, zoom: float) -> None:
        self.status_zoom_lbl.setText(f"{zoom * 100.0:.0f}%")

    def _on_tool_changed(self, tool_name: str) -> None:
        if tool_name == "draw_bbox":
            self.draw_tool_act.setChecked(True)
            self.status_tool_lbl.setText("Tool: Draw Box")
        elif tool_name == "draw_keypoint":
            self.keypoint_tool_act.setChecked(True)
            self.status_tool_lbl.setText("Tool: Keypoints")
        elif tool_name == "pan":
            self.status_tool_lbl.setText("Tool: Pan")
        else:
            self.select_tool_act.setChecked(True)
            self.status_tool_lbl.setText("Tool: Select")

    def closeEvent(self, event: QCloseEvent | None) -> None:
        self._maybe_auto_save_current()
        if self._persist_settings:
            self.settings.save()
        super().closeEvent(event)

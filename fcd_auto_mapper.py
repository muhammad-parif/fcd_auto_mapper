# -*- coding: utf-8 -*-
import os
from qgis.PyQt.QtCore import QCoreApplication, QLocale, Qt, QTranslator, pyqtSignal
from qgis.PyQt.QtGui import QColor, QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import QApplication, QMessageBox
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsColorRampShader,
    QgsGeometry,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsSettings,
    QgsSingleBandPseudoColorRenderer,
    QgsTask,
    QgsWkbTypes,
)
from qgis.gui import QgsMapToolEmitPoint, QgsRubberBand

from .fcd_auto_mapper_dialog import FCDAutoMapperDialog, TRANSLATIONS
from .fcd_gee_core import (
    build_fcd_images,
    export_ee_image_to_geotiff,
    extract_local_ti_hotspot_geojson,
    init_gee,
    install_earthengine_api,
    is_ee_installed,
    prepare_aoi_geometry,
    process_fcd_local_offline,
    process_fcd_planetary_computer,
)

POLYGON_GEOM_TYPE = (
    Qgis.GeometryType.Polygon if hasattr(Qgis, "GeometryType") else QgsWkbTypes.GeometryType.PolygonGeometry
)


class AOIPolygonMapTool(QgsMapToolEmitPoint):
    """Tool interaktif Qt6-ready untuk menggambar poligon AOI di kanvas peta QGIS."""

    polygonFinished = pyqtSignal(object, object)
    drawingCancelled = pyqtSignal()

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.points = []
        self.rubber_band = QgsRubberBand(canvas, POLYGON_GEOM_TYPE)
        self.rubber_band.setColor(QColor(27, 67, 50, 220))
        self.rubber_band.setFillColor(QColor(45, 106, 79, 60))
        self.rubber_band.setWidth(2)

    def _event_point(self, event):
        return event.position().toPoint() if hasattr(event, "position") else event.pos()

    def canvasReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pt = self.toMapCoordinates(self._event_point(event))
            self.points.append(pt)
            self._update_rubber_band(pt)
        elif event.button() == Qt.MouseButton.RightButton:
            if len(self.points) >= 3:
                geom = QgsGeometry.fromPolygonXY([list(self.points)])
                crs = self.canvas.mapSettings().destinationCrs()
                self.reset()
                self.polygonFinished.emit(geom, crs)
            else:
                self.reset()
                self.drawingCancelled.emit()

    def canvasMoveEvent(self, event):
        if self.points:
            pt = self.toMapCoordinates(self._event_point(event))
            self._update_rubber_band(pt)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Escape:
            self.reset()
            self.drawingCancelled.emit()

    def _update_rubber_band(self, cursor_pt=None):
        self.rubber_band.reset(POLYGON_GEOM_TYPE)
        pts = list(self.points)
        if cursor_pt is not None:
            pts.append(cursor_pt)
        for i, p in enumerate(pts):
            self.rubber_band.addPoint(p, i == len(pts) - 1)

    def reset(self):
        self.points = []
        self.rubber_band.reset(POLYGON_GEOM_TYPE)

    def deactivate(self):
        self.reset()
        super().deactivate()


def apply_fcd_symbology(raster_layer: QgsRasterLayer, lang: str = "en"):
    """Menerapkan simbologi 5 kelas kerapatan tajuk FCD (0-100%) sesuai bahasa aktif."""
    if not raster_layer or not raster_layer.isValid():
        return

    shader = QgsRasterShader()
    color_ramp = QgsColorRampShader()
    color_ramp.setColorRampType(QgsColorRampShader.Type.Interpolated)

    if lang == "id":
        labels = [
            "0% (Non-Hutan / Terbuka)",
            "20% (Kerapatan Sangat Jarang)",
            "40% (Kerapatan Jarang)",
            "60% (Kerapatan Sedang)",
            "85–100% (Kerapatan Rapat)",
        ]
    else:
        labels = [
            "0% (Non-Forest / Open Land)",
            "20% (Very Sparse Canopy)",
            "40% (Sparse Canopy)",
            "60% (Moderate Canopy)",
            "85–100% (Dense Canopy)",
        ]

    items = [
        QgsColorRampShader.ColorRampItem(0, QColor("#d7191c"), labels[0]),
        QgsColorRampShader.ColorRampItem(20, QColor("#fdae61"), labels[1]),
        QgsColorRampShader.ColorRampItem(40, QColor("#ffffbf"), labels[2]),
        QgsColorRampShader.ColorRampItem(60, QColor("#a6d96a"), labels[3]),
        QgsColorRampShader.ColorRampItem(85, QColor("#1a9641"), labels[4]),
    ]
    color_ramp.setColorRampItemList(items)
    shader.setRasterShaderFunction(color_ramp)

    renderer = QgsSingleBandPseudoColorRenderer(raster_layer.dataProvider(), 1, shader)
    renderer.setClassificationMin(0.0)
    renderer.setClassificationMax(100.0)
    raster_layer.setRenderer(renderer)
    raster_layer.triggerRepaint()


class FCDProcessingTask(QgsTask):
    """Background task untuk menjalankan GEE, Planetary Computer, maupun Local Offline."""

    def __init__(self, params: dict):
        super().__init__("Forest Canopy Density Processing", QgsTask.Flag.CanCancel)
        self.params = params
        self.results = []
        self.scene_count = 0
        self.error_message = ""

    def run(self):
        try:
            engine = self.params["engine_mode"]
            self.setProgress(10)

            if engine == "gee":
                init_gee(self.params["project_id"])
                self.setProgress(30)

                images = build_fcd_images(
                    aoi_geojson=self.params["geojson_wgs84"],
                    start_date=self.params["start_date"],
                    end_date=self.params["end_date"],
                    max_cloud=self.params["max_cloud"],
                    is_mountain=self.params["is_mountain"],
                    ti_mode=self.params["ti_mode"],
                    ti_asset_id=self.params["ti_asset_id"],
                    ti_hotspot_geojson=self.params["ti_hotspot_geojson"],
                    temp_threshold_c=self.params["temp_thresh"],
                    target_resolution=self.params["resolution"],
                    target_crs=self.params["target_crs"],
                )
                self.scene_count = images["scene_count"]
                self.setProgress(65)

                mode, target = export_ee_image_to_geotiff(
                    ee_image=images["FCD"],
                    aoi_geojson=self.params["geojson_wgs84"],
                    target_crs=self.params["target_crs"],
                    scale_m=self.params["resolution"],
                    out_tif_path=self.params["out_fcd_path"],
                )
                self.results.append(("FCD", mode, target))
                self.setProgress(85)

                if self.params["export_sub"]:
                    for sub_key in ("VD", "SSI"):
                        sub_path = self.params[f"out_{sub_key.lower()}_path"]
                        sub_mode, sub_target = export_ee_image_to_geotiff(
                            ee_image=images[sub_key],
                            aoi_geojson=self.params["geojson_wgs84"],
                            target_crs=self.params["target_crs"],
                            scale_m=self.params["resolution"],
                            out_tif_path=sub_path,
                        )
                        self.results.append((sub_key, sub_mode, sub_target))

            elif engine == "mpc":
                out_info = process_fcd_planetary_computer(
                    aoi_geojson=self.params["geojson_wgs84"],
                    bbox_wgs84=self.params["bbox_wgs84"],
                    target_crs=self.params["target_crs"],
                    start_date=self.params["start_date"],
                    end_date=self.params["end_date"],
                    max_cloud=self.params["max_cloud"],
                    is_mountain=self.params["is_mountain"],
                    ti_mode=self.params["ti_mode"],
                    local_ti_path=self.params["local_ti_path"],
                    temp_threshold_c=self.params["temp_thresh"],
                    scale_m=self.params["resolution"],
                    out_fcd_path=self.params["out_fcd_path"],
                    export_sub=self.params["export_sub"],
                    out_vd_path=self.params["out_vd_path"],
                    out_ssi_path=self.params["out_ssi_path"],
                    progress_cb=self.setProgress,
                )
                self.scene_count = out_info["scene_count"]
                self.results.extend(out_info["results"])

            else:
                out_info = process_fcd_local_offline(
                    aoi_geojson=self.params["geojson_wgs84"],
                    target_crs=self.params["target_crs"],
                    band_paths=self.params["local_bands"],
                    is_mountain=self.params["is_mountain"],
                    temp_threshold_c=self.params["temp_thresh"],
                    scale_m=self.params["resolution"],
                    out_fcd_path=self.params["out_fcd_path"],
                    export_sub=self.params["export_sub"],
                    out_vd_path=self.params["out_vd_path"],
                    out_ssi_path=self.params["out_ssi_path"],
                    progress_cb=self.setProgress,
                )
                self.scene_count = 1
                self.results.extend(out_info["results"])

            self.setProgress(100)
            return True

        except Exception as e:
            self.error_message = str(e)
            return False


class FCDAutoMapper:
    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)

        locale = QgsSettings().value("locale/userLocale", QLocale().name())[0:2]
        locale_path = os.path.join(self.plugin_dir, "i18n", f"{locale}.qm")
        if os.path.exists(locale_path):
            self.translator = QTranslator()
            self.translator.load(locale_path)
            QCoreApplication.installTranslator(self.translator)

        self.actions = []
        self.menu = self.tr("Forest Canopy Density Auto Mapper")
        self.dlg = None
        self.current_task = None
        self.draw_tool = None
        self.prev_map_tool = None

    def tr(self, message):
        return QCoreApplication.translate("FCDAutoMapper", message)

    def initGui(self):
        icon_path = os.path.join(self.plugin_dir, "icon.png")
        action = QAction(
            QIcon(icon_path),
            self.tr("Forest Canopy Density Auto Mapper"),
            self.iface.mainWindow(),
        )
        action.triggered.connect(self.run)
        self.iface.addToolBarIcon(action)
        self.iface.addPluginToMenu(self.menu, action)
        self.actions.append(action)

    def unload(self):
        if self.draw_tool and self.iface.mapCanvas().mapTool() == self.draw_tool:
            self.iface.mapCanvas().unsetMapTool(self.draw_tool)
        for action in self.actions:
            self.iface.removePluginMenu(self.menu, action)
            self.iface.removeToolBarIcon(action)

    def run(self):
        if self.dlg is None:
            self.dlg = FCDAutoMapperDialog()
            self.dlg.pushButton_run.clicked.connect(self._start_processing)
            self.dlg.pushButton_draw_aoi.clicked.connect(self._activate_draw_aoi_tool)

        self.dlg.refresh_project_layers()
        self.dlg.show()
        self.dlg.raise_()
        self.dlg.activateWindow()

    def _msg(self, en_text: str, id_text: str) -> str:
        return id_text if self.dlg.current_lang_code() == "id" else en_text

    def _activate_draw_aoi_tool(self):
        canvas = self.iface.mapCanvas()
        self.prev_map_tool = canvas.mapTool()
        if self.draw_tool is None:
            self.draw_tool = AOIPolygonMapTool(canvas)
            self.draw_tool.polygonFinished.connect(self._on_aoi_drawn)
            self.draw_tool.drawingCancelled.connect(self._on_aoi_draw_cancelled)

        self.dlg.hide()
        self.iface.messageBar().pushInfo(
            "Forest Canopy Density Auto Mapper",
            self._msg(
                "Left-click on the map canvas to add AOI polygon vertices, right-click to finish (Esc to cancel).",
                "Klik kiri di kanvas peta untuk menambah titik poligon AOI, klik kanan untuk selesai (Esc untuk batal).",
            ),
        )
        canvas.setMapTool(self.draw_tool)

    def _on_aoi_drawn(self, geom, crs):
        if self.prev_map_tool:
            self.iface.mapCanvas().setMapTool(self.prev_map_tool)
        self.dlg.set_drawn_aoi(geom, crs)
        self.dlg.show()
        self.dlg.raise_()
        self.dlg.activateWindow()

    def _on_aoi_draw_cancelled(self):
        if self.prev_map_tool:
            self.iface.mapCanvas().setMapTool(self.prev_map_tool)
        self.dlg.show()
        self.dlg.raise_()
        self.dlg.activateWindow()

    def _start_processing(self):
        lang = self.dlg.current_lang_code()
        t = TRANSLATIONS[lang]
        engine_mode = self.dlg.current_engine_mode()
        aoi_mode = self.dlg.current_aoi_mode()
        project_id = self.dlg.lineEdit_project.text().strip()
        out_dir = self.dlg.lineEdit_outdir.text().strip()
        temp_thresh = float(self.dlg.spinBox_temp_thresh.value())

        # 1. Validasi & Auto-Install khusus mode GEE
        if engine_mode == "gee":
            if not is_ee_installed():
                reply = QMessageBox.question(
                    self.dlg,
                    "Forest Canopy Density Auto Mapper",
                    self._msg(
                        "The 'earthengine-api' library is not installed in QGIS Python.\n"
                        "Do you want to install it automatically now?",
                        "Library 'earthengine-api' belum terinstal di Python QGIS.\n"
                        "Apakah Anda ingin menginstalnya secara otomatis sekarang?",
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if reply != QMessageBox.StandardButton.Yes:
                    return

                try:
                    self.dlg.pushButton_run.setEnabled(False)
                    self.dlg.label_status.setText(
                        self._msg(
                            "Status: Installing earthengine-api (please wait)...",
                            "Status: Menginstal earthengine-api (mohon tunggu)...",
                        )
                    )
                    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                    QApplication.processEvents()
                    install_earthengine_api()
                except Exception as e:
                    self.dlg.label_status.setText(t["status_failed"])
                    self.iface.messageBar().pushCritical("Forest Canopy Density Auto Mapper", str(e))
                    return
                finally:
                    QApplication.restoreOverrideCursor()
                    self.dlg.pushButton_run.setEnabled(True)

            if not project_id:
                self.iface.messageBar().pushWarning(
                    "Forest Canopy Density Auto Mapper",
                    self._msg(
                        "Please enter your Google Cloud Project ID first (or switch to Planetary Computer Cloud / Local Raster).",
                        "Masukkan Google Cloud Project ID terlebih dahulu (atau pilih Planetary Computer Cloud / Raster Lokal).",
                    ),
                )
                return

            try:
                init_gee(project_id)
            except Exception as e:
                self.iface.messageBar().pushCritical(
                    "Forest Canopy Density Auto Mapper",
                    self._msg(
                        f"GEE authentication/initialization failed: {e}",
                        f"Autentikasi/inisialisasi GEE gagal: {e}",
                    ),
                )
                return

        if not out_dir or not os.path.isdir(out_dir):
            self.iface.messageBar().pushWarning(
                "Forest Canopy Density Auto Mapper",
                self._msg(
                    "Please select a valid output directory.",
                    "Pilih direktori penyimpanan hasil yang valid.",
                ),
            )
            return

        # 2. Siapkan AOI (Layer / Map Canvas Extent / Drawn Polygon)
        aoi_layer = None
        aoi_label = "AOI"
        if aoi_mode == "layer":
            aoi_layer = self.dlg.get_selected_aoi_layer()
            if not aoi_layer:
                self.iface.messageBar().pushWarning(
                    "Forest Canopy Density Auto Mapper",
                    self._msg(
                        "Please select a valid AOI polygon layer.",
                        "Pilih layer poligon AOI yang valid.",
                    ),
                )
                return
            aoi_label = aoi_layer.name()
        elif aoi_mode == "canvas":
            aoi_label = "CanvasExtent"
        elif aoi_mode == "draw":
            if not self.dlg.drawn_aoi_geom or self.dlg.drawn_aoi_geom.isEmpty():
                self.iface.messageBar().pushWarning(
                    "Forest Canopy Density Auto Mapper",
                    self._msg(
                        "Please click 'Draw on Canvas...' to draw an AOI polygon first.",
                        "Klik 'Gambar di Kanvas...' untuk menggambar poligon AOI terlebih dahulu.",
                    ),
                )
                return
            aoi_label = "CanvasPolygon"

        try:
            geojson_wgs84, bbox_wgs84, target_crs = prepare_aoi_geometry(
                aoi_mode=aoi_mode,
                vector_layer=aoi_layer,
                map_canvas=self.iface.mapCanvas(),
                drawn_geom=self.dlg.drawn_aoi_geom,
                drawn_crs=self.dlg.drawn_aoi_crs,
            )
        except Exception as e:
            self.iface.messageBar().pushCritical(
                "Forest Canopy Density Auto Mapper",
                self._msg(
                    f"Failed to process AOI geometry: {e}",
                    f"Gagal memproses geometri AOI: {e}",
                ),
            )
            return

        # 3. Validasi Input Spesifik Mode (Local vs Cloud)
        local_bands = {}
        ti_mode = "auto"
        ti_asset_id = self.dlg.lineEdit_ti_asset.text().strip()
        ti_hotspot_geojson = None
        local_ti_path = None

        if engine_mode == "local":
            local_bands = {
                "B2": self.dlg.comboBox_b2.currentData(),
                "B3": self.dlg.comboBox_b3.currentData(),
                "B4": self.dlg.comboBox_b4.currentData(),
                "B5": self.dlg.comboBox_b5.currentData(),
                "B6": self.dlg.comboBox_b6.currentData(),
                "TI": self.dlg.comboBox_local_ti.currentData(),
                "QA": self.dlg.comboBox_local_qa.currentData(),
                "DEM": self.dlg.comboBox_local_dem.currentData(),
            }
            missing = [
                b
                for b in ("B2", "B3", "B4", "B5", "B6")
                if not local_bands[b] or not os.path.exists(local_bands[b])
            ]
            if missing:
                self.iface.messageBar().pushWarning(
                    "Forest Canopy Density Auto Mapper",
                    self._msg(
                        f"Please select valid raster files for bands: {', '.join(missing)}",
                        f"Pilih file raster yang valid untuk band: {', '.join(missing)}",
                    ),
                )
                return
        else:
            if self.dlg.radioButton_ti_asset.isChecked() and engine_mode == "gee":
                ti_mode = "gee_asset"
                if not ti_asset_id:
                    self.iface.messageBar().pushWarning(
                        "Forest Canopy Density Auto Mapper",
                        self._msg(
                            "Please enter a GEE Image Asset ID for TI/LST.",
                            "Masukkan GEE Image Asset ID untuk TI/LST.",
                        ),
                    )
                    return
            elif self.dlg.radioButton_ti_local.isChecked():
                ti_mode = "local_raster"
                ti_layer = self.dlg.get_selected_ti_layer()
                if not ti_layer:
                    self.iface.messageBar().pushWarning(
                        "Forest Canopy Density Auto Mapper",
                        self._msg(
                            "Please select a local TI/LST raster layer in QGIS.",
                            "Pilih layer raster lokal TI/LST di QGIS.",
                        ),
                    )
                    return
                local_ti_path = ti_layer.source()
                if engine_mode == "gee":
                    try:
                        ti_hotspot_geojson = extract_local_ti_hotspot_geojson(
                            local_ti_path, temp_thresh
                        )
                    except Exception as e:
                        self.iface.messageBar().pushCritical(
                            "Forest Canopy Density Auto Mapper",
                            self._msg(
                                f"Failed to read local TI raster: {e}",
                                f"Gagal membaca raster TI lokal: {e}",
                            ),
                        )
                        return

        settings = QgsSettings()
        settings.setValue("fcd_auto_mapper/engine_mode", engine_mode)
        settings.setValue("fcd_auto_mapper/project_id", project_id)
        settings.setValue("fcd_auto_mapper/out_dir", out_dir)
        settings.setValue("fcd_auto_mapper/ti_asset", ti_asset_id)

        start_date = self.dlg.dateEdit_start.date().toString("yyyy-MM-dd")
        end_date = self.dlg.dateEdit_end.date().toString("yyyy-MM-dd")
        resolution = self.dlg.spinBox_resolution.value()
        is_mountain = self.dlg.radioButton_mountain.isChecked()
        topo_tag = "TopoRot" if is_mountain else "Flat"
        safe_name = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in aoi_label)

        base_prefix = f"FCD_{safe_name}_{engine_mode.upper()}_{topo_tag}_{resolution}m_{end_date}"
        params = {
            "lang": lang,
            "engine_mode": engine_mode,
            "project_id": project_id,
            "geojson_wgs84": geojson_wgs84,
            "bbox_wgs84": bbox_wgs84,
            "target_crs": target_crs,
            "start_date": start_date,
            "end_date": end_date,
            "max_cloud": self.dlg.spinBox_cloud.value(),
            "ti_mode": ti_mode,
            "ti_asset_id": ti_asset_id,
            "ti_hotspot_geojson": ti_hotspot_geojson,
            "local_ti_path": local_ti_path,
            "local_bands": local_bands,
            "temp_thresh": temp_thresh,
            "is_mountain": is_mountain,
            "resolution": resolution,
            "export_sub": self.dlg.checkBox_export_sub.isChecked(),
            "out_fcd_path": os.path.join(out_dir, f"{base_prefix}.tif"),
            "out_vd_path": os.path.join(
                out_dir, f"VD_{safe_name}_{engine_mode.upper()}_{topo_tag}_{resolution}m_{end_date}.tif"
            ),
            "out_ssi_path": os.path.join(
                out_dir, f"SSI_{safe_name}_{engine_mode.upper()}_{topo_tag}_{resolution}m_{end_date}.tif"
            ),
        }

        self.dlg.pushButton_run.setEnabled(False)
        self.dlg.progressBar.setValue(5)
        self.dlg.label_status.setText(t["status_running"])

        self.current_task = FCDProcessingTask(params)
        self.current_task.progressChanged.connect(lambda p: self.dlg.progressBar.setValue(int(p)))
        self.current_task.taskCompleted.connect(self._on_task_finished)
        self.current_task.taskTerminated.connect(self._on_task_finished)
        QgsApplication.taskManager().addTask(self.current_task)

    def _on_task_finished(self):
        lang = self.dlg.current_lang_code()
        t = TRANSLATIONS[lang]

        self.dlg.pushButton_run.setEnabled(True)
        task = self.current_task

        if not task or task.error_message:
            err = task.error_message if task else self._msg("Task cancelled.", "Proses dibatalkan.")
            self.dlg.progressBar.setValue(0)
            self.dlg.label_status.setText(t["status_failed"])
            self.iface.messageBar().pushCritical("Forest Canopy Density Auto Mapper", err)
            return

        result_lang = task.params.get("lang", lang)
        drive_tasks = []
        for idx_name, mode, target in task.results:
            if mode == "LOCAL" and os.path.exists(target):
                layer_title = os.path.splitext(os.path.basename(target))[0]
                rlayer = QgsRasterLayer(target, layer_title)
                if rlayer.isValid():
                    QgsProject.instance().addMapLayer(rlayer)
                    if idx_name == "FCD":
                        apply_fcd_symbology(rlayer, result_lang)
            elif mode == "DRIVE":
                drive_tasks.append(target)

        self.dlg.progressBar.setValue(100)
        if drive_tasks:
            self.dlg.label_status.setText(t["status_drive"])
            self.iface.messageBar().pushInfo(
                "Forest Canopy Density Auto Mapper",
                self._msg(
                    f"AOI size exceeds GEE direct download limit. Export task started to Google Drive folder 'GEE_FCD_Exports': {', '.join(drive_tasks)}",
                    f"Ukuran AOI melebihi batas unduh langsung GEE. Task ekspor otomatis dijalankan ke folder Google Drive 'GEE_FCD_Exports': {', '.join(drive_tasks)}",
                ),
            )
        else:
            self.dlg.label_status.setText(t["status_done"].format(count=task.scene_count))
            self.iface.messageBar().pushSuccess(
                "Forest Canopy Density Auto Mapper",
                self._msg(
                    f"FCD processing completed ({task.scene_count} scene(s)) and added to the map canvas.",
                    f"Pemrosesan FCD selesai ({task.scene_count} scene citra) dan layer berhasil dimuat ke peta.",
                ),
            )
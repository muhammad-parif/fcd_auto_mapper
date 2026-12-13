# -*- coding: utf-8 -*-
import os
from qgis.PyQt import QtWidgets, uic
from qgis.PyQt.QtCore import QDate, QUrl
from qgis.PyQt.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from qgis.PyQt.QtWidgets import QFileDialog
from qgis.core import Qgis, QgsMapLayerType, QgsProject, QgsSettings, QgsWkbTypes

try:
    from qgis.PyQt.QtSvg import QSvgRenderer
except ImportError:
    QSvgRenderer = None

POLYGON_GEOM_TYPE = (
    Qgis.GeometryType.Polygon if hasattr(Qgis, "GeometryType") else QgsWkbTypes.GeometryType.PolygonGeometry
)

FORM_CLASS, _ = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), "fcd_auto_mapper_dialog_base.ui")
)

TRANSLATIONS = {
    "en": {
        "svg_file": "fcd_characteristics_en.svg",
        "tab_concept": "1. Concept and Index Curves",
        "tab_process": "2. Parameters and Auto Processing",
        "btn_to_process": "Proceed to Data Processing →",
        "grp_engine": "Processing Engine and Data Source",
        "rad_engine_mpc": "Planetary Computer Cloud (No Login)",
        "rad_engine_gee": "Google Earth Engine (Cloud Account)",
        "rad_engine_local": "Local Raster (Offline / No Internet)",
        "lbl_project": "GEE Cloud Project ID:",
        "ph_project": "e.g., ee-username-project (saved automatically)",
        "btn_get_project": "Get Project ID",
        "note_mpc": "Free cloud Landsat 8/9 C2 L2 via Microsoft Planetary Computer — no account or Project ID needed.",
        "note_gee": "Cloud processing via Google Earth Engine with NASADEM Empirical Rotation topographic correction.",
        "note_local": "100% offline local computation using QGIS raster layers or GeoTIFF files (no internet required).",
        "grp_aoi": "Area of Interest (AOI)",
        "rad_aoi_layer": "Polygon Layer:",
        "btn_refresh": "Refresh",
        "rad_aoi_canvas": "Map Canvas Extent",
        "rad_aoi_draw": "Draw Polygon on Canvas",
        "btn_draw_aoi": "Draw on Canvas...",
        "aoi_drawn_ok": "Custom polygon ready ({pts} vertices)",
        "aoi_drawn_none": "Click 'Draw on Canvas...' to digitize AOI",
        "grp_imagery": "Landsat 8/9 Cloud Imagery Filter",
        "lbl_dates": "Date Range:",
        "lbl_to": "to",
        "lbl_cloud": "   Max Cloud:",
        "grp_local_bands": "Local Landsat 8/9 Raster Bands (Offline Mode)",
        "lbl_b2": "Blue (Band 2):",
        "lbl_b3": "Green (Band 3):",
        "lbl_b4": "Red (Band 4):",
        "lbl_b5": "NIR (Band 5):",
        "lbl_b6": "SWIR1 (Band 6):",
        "lbl_local_ti": "Thermal / LST (Optional):",
        "lbl_local_qa": "QA_PIXEL Mask (Optional):",
        "lbl_local_dem": "DEM Elevation (Optional):",
        "none_opt": "-- None / Skip --",
        "grp_ti": "Temperature Index (TI / LST in °C) for Advanced Shadow Index (ASI)",
        "rad_ti_auto": "Automatic from Landsat Thermal Band (ST_B10 / lwir11, converted to °C)",
        "rad_ti_asset": "GEE Image Asset ID (LST):",
        "ph_ti_asset": "e.g., projects/username/assets/lst_raster",
        "rad_ti_local": "Local QGIS Raster Layer:",
        "lbl_temp_thresh": "ASI Temperature Threshold:",
        "lbl_thresh_note": "  (Pixels with TI > threshold are zeroed in ASI)",
        "grp_terrain": "Terrain Topography Characteristics",
        "rad_mountain": "Mountainous / Sloped Terrain (Apply Rotation Model Topographic Correction - Tan et al., 2013)",
        "rad_flat": "Flat / Gentle Terrain (Skip Topographic Correction — Faster Computation)",
        "grp_output": "Spatial Resolution and Output Directory",
        "lbl_res": "Output Resolution (m):",
        "suffix_res": " meters",
        "lbl_res_note": "  (Auto resampling: Bilinear for scales < 30 m)",
        "lbl_outdir": "Output Directory:",
        "ph_outdir": "Select folder to save output GeoTIFF files...",
        "btn_browse": "Browse...",
        "chk_sub": "Also export VD (Vegetation Density) and SSI (Scaled Shadow Index) layers",
        "status_ready": "Status: Ready to process.",
        "status_running": "Status: Processing FCD data (please wait)...",
        "status_failed": "Status: Processing failed.",
        "status_drive": "Status: Large AOI redirected to Google Drive Tasks.",
        "status_done": "Status: Completed! ({count} scene(s) processed)",
        "btn_run": "Run FCD Processing",
        "html_doc": """
        <style>
          body { font-family: sans-serif; font-size: 11px; color: #212529; line-height: 1.45; }
          h3 { color: #1b4332; margin-bottom: 4px; margin-top: 8px; }
          .card { background-color: #f8f9fa; border-left: 4px solid #1b7837; padding: 6px 10px; margin-bottom: 6px; border-radius: 3px; }
          .card-soil { border-left-color: #a6611a; }
          .card-shadow { border-left-color: #2b5c8f; }
          .card-temp { border-left-color: #d95f02; }
          .formula { font-family: monospace; background: #e9ecef; padding: 2px 5px; border-radius: 3px; }
        </style>
        <h3>Biophysical Interpretation of the Forest Canopy Density (FCD) Model</h3>
        <p>The <b>FCD</b> model integrates four biophysical indices to estimate canopy closure percentage (0–100%) without requiring ground-truth training samples:</p>

        <div class="card">
          <b>1. Advanced Vegetation Index (AVI)</b> — Increases with chlorophyll biomass and canopy density:<br/>
          <span class="formula">AVI = [(B5 + 1) × (65536 − B4) × (B5 − B4)]^(1/3)</span> (for B5 &gt; B4)
        </div>

        <div class="card card-soil">
          <b>2. Bare Soil Index (BSI)</b> — High in open land, decreases sharply as canopy closure covers soil gaps:<br/>
          <span class="formula">BSI = [((B6 + B4) − (B5 + B2)) / ((B6 + B4) + (B5 + B2)) × 100] + 100</span>
        </div>

        <div class="card card-shadow">
          <b>3. Shadow Index (SI) and Advanced Shadow Index (ASI)</b> — Low in shrubs/sparse trees, rises sharply in multi-strata mature forests. Pixels above the TI threshold are zeroed in ASI:<br/>
          <span class="formula">SI = [(65536 − B2) × (65536 − B3) × (65536 − B4)]^(1/3)</span>
        </div>

        <div class="card card-temp">
          <b>4. Thermal Index (TI)</b> — Land surface temperature (°C) is high in open areas and cooler beneath dense canopy shade. Supports <b>Planetary Computer Cloud (no login)</b>, <b>Google Earth Engine</b>, or <b>Local Offline Rasters</b>.
        </div>

        <div class="card">
          <b>5. Final Integration:</b> <span class="formula">VD = PCA(AVI_norm, BSI_norm)</span> &nbsp;|&nbsp; <span class="formula">SSI = Norm(ASI)</span> &nbsp;|&nbsp; <span class="formula">FCD = √(VD × SSI + 1) − 1</span>
        </div>

        <h3>Scientific References</h3>
        <ul>
          <li><b>Rikimaru, A., Roy, P. S., and Miyatake, S. (2002).</b> Tropical forest cover density mapping. <i>Tropical Ecology</i>, 43(1), 39–47.</li>
          <li><b>Tan, B., Masek, J. G., Wolfe, R., Gao, F., Huang, C., Vermote, E. F., Sexton, J. O., and Ederer, G. (2013).</b> Improved forest change detection with terrain illumination corrected Landsat images (Empirical Rotation Model). <i>Remote Sensing of Environment</i>, 136, 469–483.</li>
        </ul>
        """,
    },
    "id": {
        "svg_file": "fcd_characteristics_id.svg",
        "tab_concept": "1. Konsep dan Kurva Indeks FCD",
        "tab_process": "2. Parameter dan Proses Otomatis",
        "btn_to_process": "Lanjut ke Pemrosesan Data →",
        "grp_engine": "Sumber Data dan Mesin Pemrosesan",
        "rad_engine_mpc": "Planetary Computer Cloud (Tanpa Akun)",
        "rad_engine_gee": "Google Earth Engine (Akun Cloud)",
        "rad_engine_local": "Raster Lokal (Offline / Tanpa Internet)",
        "lbl_project": "GEE Cloud Project ID:",
        "ph_project": "Contoh: ee-username-project (disimpan otomatis)",
        "btn_get_project": "Buat Project ID",
        "note_mpc": "Akses gratis citra Landsat 8/9 C2 L2 via Microsoft Planetary Computer — tanpa perlu akun atau Project ID.",
        "note_gee": "Pemrosesan cloud via Google Earth Engine dengan koreksi topografi NASADEM Empirical Rotation Model.",
        "note_local": "Komputasi lokal 100% offline dari layer raster QGIS atau file GeoTIFF (tanpa koneksi internet).",
        "grp_aoi": "Area of Interest (AOI)",
        "rad_aoi_layer": "Layer Poligon:",
        "btn_refresh": "Muat Ulang",
        "rad_aoi_canvas": "Batas Kanvas Peta (Canvas Extent)",
        "rad_aoi_draw": "Gambar Poligon di Kanvas",
        "btn_draw_aoi": "Gambar di Kanvas...",
        "aoi_drawn_ok": "Poligon kustom siap ({pts} titik)",
        "aoi_drawn_none": "Klik 'Gambar di Kanvas...' untuk mendigitasi AOI",
        "grp_imagery": "Filter Citra Satelit Cloud Landsat 8/9",
        "lbl_dates": "Rentang Tanggal:",
        "lbl_to": "s/d",
        "lbl_cloud": "   Maks. Awan:",
        "grp_local_bands": "Band Raster Lokal Landsat 8/9 (Mode Offline)",
        "lbl_b2": "Blue (Band 2):",
        "lbl_b3": "Green (Band 3):",
        "lbl_b4": "Red (Band 4):",
        "lbl_b5": "NIR (Band 5):",
        "lbl_b6": "SWIR1 (Band 6):",
        "lbl_local_ti": "Termal / LST (Opsional):",
        "lbl_local_qa": "Masker QA_PIXEL (Opsional):",
        "lbl_local_dem": "Elevasi DEM (Opsional):",
        "none_opt": "-- Tidak Ada / Lewati --",
        "grp_ti": "Temperature Index (TI / LST dalam °C) untuk Advanced Shadow Index (ASI)",
        "rad_ti_auto": "Otomatis dari Band Termal Landsat (ST_B10 / lwir11, dikonversi ke °C)",
        "rad_ti_asset": "GEE Image Asset ID (LST):",
        "ph_ti_asset": "Contoh: projects/username/assets/lst_raster",
        "rad_ti_local": "Layer Raster Lokal QGIS:",
        "lbl_temp_thresh": "Batas Suhu Masking ASI:",
        "lbl_thresh_note": "  (Piksel dengan TI > batas suhu dinolkan pada ASI)",
        "grp_terrain": "Karakteristik Topografi Medan",
        "rad_mountain": "Wilayah Pegunungan / Berlereng (Aktifkan Koreksi Topografi Rotation Model - Tan et al., 2013)",
        "rad_flat": "Wilayah Datar / Landai (Tanpa Koreksi Topografi — Komputasi Lebih Cepat)",
        "grp_output": "Resolusi Spasial dan Direktori Penyimpanan Hasil",
        "lbl_res": "Resolusi Output (m):",
        "suffix_res": " meter",
        "lbl_res_note": "  (Resampling otomatis: Bilinear untuk skala < 30 m)",
        "lbl_outdir": "Direktori Hasil:",
        "ph_outdir": "Pilih folder tempat menyimpan file GeoTIFF hasil FCD...",
        "btn_browse": "Telusuri...",
        "chk_sub": "Simpan juga layer VD (Vegetation Density) dan SSI (Scaled Shadow Index)",
        "status_ready": "Status: Siap memproses data.",
        "status_running": "Status: Memproses data FCD (mohon tunggu)...",
        "status_failed": "Status: Gagal memproses data.",
        "status_drive": "Status: AOI besar dialihkan ke Google Drive Tasks.",
        "status_done": "Status: Selesai! ({count} scene citra diproses)",
        "btn_run": "Proses FCD Sekarang",
        "html_doc": """
        <style>
          body { font-family: sans-serif; font-size: 11px; color: #212529; line-height: 1.45; }
          h3 { color: #1b4332; margin-bottom: 4px; margin-top: 8px; }
          .card { background-color: #f8f9fa; border-left: 4px solid #1b7837; padding: 6px 10px; margin-bottom: 6px; border-radius: 3px; }
          .card-soil { border-left-color: #a6611a; }
          .card-shadow { border-left-color: #2b5c8f; }
          .card-temp { border-left-color: #d95f02; }
          .formula { font-family: monospace; background: #e9ecef; padding: 2px 5px; border-radius: 3px; }
        </style>
        <h3>Interpretasi Biofisik Model Forest Canopy Density (FCD)</h3>
        <p>Model <b>FCD</b> menggabungkan empat indeks biofisik untuk mengestimasi persentase penutupan tajuk (0–100%) tanpa bergantung pada sampel pelatihan lapangan:</p>

        <div class="card">
          <b>1. Advanced Vegetation Index (AVI)</b> — Meningkat seiring biomassa klorofil dan kerapatan tajuk:<br/>
          <span class="formula">AVI = [(B5 + 1) × (65536 − B4) × (B5 − B4)]^(1/3)</span> (untuk B5 &gt; B4)
        </div>

        <div class="card card-soil">
          <b>2. Bare Soil Index (BSI)</b> — Tinggi pada lahan terbuka, menurun drastis saat celah tanah tertutup kanopi:<br/>
          <span class="formula">BSI = [((B6 + B4) − (B5 + B2)) / ((B6 + B4) + (B5 + B2)) × 100] + 100</span>
        </div>

        <div class="card card-shadow">
          <b>3. Shadow Index (SI) dan Advanced Shadow Index (ASI)</b> — Rendah pada semak/pohon jarang, melonjak pada tegakan hutan dewasa berlapis. Piksel bersuhu di atas ambang TI dinolkan pada ASI:<br/>
          <span class="formula">SI = [(65536 − B2) × (65536 − B3) × (65536 − B4)]^(1/3)</span>
        </div>

        <div class="card card-temp">
          <b>4. Thermal Index (TI)</b> — Suhu permukaan (°C) tinggi di area terbuka dan menurun di bawah naungan tajuk rapat. Mendukung <b>Planetary Computer Cloud (tanpa login)</b>, <b>Google Earth Engine</b>, atau <b>Raster Lokal Offline</b>.
        </div>

        <div class="card">
          <b>5. Integrasi Akhir:</b> <span class="formula">VD = PCA(AVI_norm, BSI_norm)</span> &nbsp;|&nbsp; <span class="formula">SSI = Norm(ASI)</span> &nbsp;|&nbsp; <span class="formula">FCD = √(VD × SSI + 1) − 1</span>
        </div>

        <h3>Pustaka Rujukan</h3>
        <ul>
          <li><b>Rikimaru, A., Roy, P. S., dan Miyatake, S. (2002).</b> Tropical forest cover density mapping. <i>Tropical Ecology</i>, 43(1), 39–47.</li>
          <li><b>Tan, B., Masek, J. G., Wolfe, R., Gao, F., Huang, C., Vermote, E. F., Sexton, J. O., dan Ederer, G. (2013).</b> Improved forest change detection with terrain illumination corrected Landsat images (Empirical Rotation Model). <i>Remote Sensing of Environment</i>, 136, 469–483.</li>
        </ul>
        """,
    },
}


class FCDAutoMapperDialog(QtWidgets.QDialog, FORM_CLASS):
    def __init__(self, parent=None):
        super(FCDAutoMapperDialog, self).__init__(parent)
        self.setupUi(self)
        self.plugin_dir = os.path.dirname(__file__)

        self.drawn_aoi_geom = None
        self.drawn_aoi_crs = None

        self._init_default_parameters()
        self._connect_signals()
        self._update_engine_mode()
        self._update_aoi_inputs()
        self.apply_language()

    def current_lang_code(self) -> str:
        return "id" if self.comboBox_language.currentIndex() == 1 else "en"

    def current_engine_mode(self) -> str:
        if self.radioButton_engine_gee.isChecked():
            return "gee"
        if self.radioButton_engine_local.isChecked():
            return "local"
        return "mpc"

    def current_aoi_mode(self) -> str:
        if self.radioButton_aoi_canvas.isChecked():
            return "canvas"
        if self.radioButton_aoi_draw.isChecked():
            return "draw"
        return "layer"

    def set_drawn_aoi(self, geom, crs):
        self.drawn_aoi_geom = geom
        self.drawn_aoi_crs = crs
        self.radioButton_aoi_draw.setChecked(True)
        self._update_aoi_status_label()

    def _update_aoi_status_label(self):
        t = TRANSLATIONS[self.current_lang_code()]
        if self.drawn_aoi_geom and not self.drawn_aoi_geom.isEmpty():
            poly = self.drawn_aoi_geom.asPolygon()
            pts = max(len(poly[0]) - 1, 0) if poly else 0
            self.label_aoi_status.setText(t["aoi_drawn_ok"].format(pts=pts))
        else:
            self.label_aoi_status.setText(t["aoi_drawn_none"] if self.radioButton_aoi_draw.isChecked() else "")

    def _render_svg_diagram(self, svg_filename: str):
        svg_path = os.path.join(self.plugin_dir, svg_filename)
        if not os.path.exists(svg_path):
            return
        if QSvgRenderer is not None:
            renderer = QSvgRenderer(svg_path)
            if renderer.isValid():
                pixmap = QPixmap(710, 302)
                pixmap.fill(QColor(0, 0, 0, 0))
                painter = QPainter(pixmap)
                renderer.render(painter)
                painter.end()
                self.label_diagram.setPixmap(pixmap)
                return
        self.label_diagram.setPixmap(QPixmap(svg_path))

    def apply_language(self):
        """Memperbarui seluruh teks UI, HTML penjelasan, dan gambar SVG sesuai bahasa terpilih."""
        lang = self.current_lang_code()
        t = TRANSLATIONS[lang]
        QgsSettings().setValue("fcd_auto_mapper/ui_language", lang)

        self._render_svg_diagram(t["svg_file"])
        self.textBrowser_info.setHtml(t["html_doc"])

        self.tabWidget.setTabText(0, t["tab_concept"])
        self.tabWidget.setTabText(1, t["tab_process"])
        self.pushButton_to_process.setText(t["btn_to_process"])

        self.groupBox_engine.setTitle(t["grp_engine"])
        self.radioButton_engine_mpc.setText(t["rad_engine_mpc"])
        self.radioButton_engine_gee.setText(t["rad_engine_gee"])
        self.radioButton_engine_local.setText(t["rad_engine_local"])
        self.label_project.setText(t["lbl_project"])
        self.lineEdit_project.setPlaceholderText(t["ph_project"])
        self.pushButton_get_project.setText(t["btn_get_project"])

        mode = self.current_engine_mode()
        self.label_engine_note.setText(t[f"note_{mode}"])

        self.groupBox_aoi.setTitle(t["grp_aoi"])
        self.radioButton_aoi_layer.setText(t["rad_aoi_layer"])
        self.pushButton_refresh_aoi.setText(t["btn_refresh"])
        self.radioButton_aoi_canvas.setText(t["rad_aoi_canvas"])
        self.radioButton_aoi_draw.setText(t["rad_aoi_draw"])
        self.pushButton_draw_aoi.setText(t["btn_draw_aoi"])
        self._update_aoi_status_label()

        self.groupBox_imagery.setTitle(t["grp_imagery"])
        self.label_dates.setText(t["lbl_dates"])
        self.label_sd.setText(t["lbl_to"])
        self.label_cloud.setText(t["lbl_cloud"])

        self.groupBox_local_bands.setTitle(t["grp_local_bands"])
        self.label_b2.setText(t["lbl_b2"])
        self.label_b3.setText(t["lbl_b3"])
        self.label_b4.setText(t["lbl_b4"])
        self.label_b5.setText(t["lbl_b5"])
        self.label_b6.setText(t["lbl_b6"])
        self.label_local_ti.setText(t["lbl_local_ti"])
        self.label_local_qa.setText(t["lbl_local_qa"])
        self.label_local_dem.setText(t["lbl_local_dem"])

        for cb in (self.comboBox_local_ti, self.comboBox_local_qa, self.comboBox_local_dem):
            if cb.count() > 0 and cb.itemData(0) is None:
                cb.setItemText(0, t["none_opt"])

        self.groupBox_ti.setTitle(t["grp_ti"])
        self.radioButton_ti_auto.setText(t["rad_ti_auto"])
        self.radioButton_ti_asset.setText(t["rad_ti_asset"])
        self.lineEdit_ti_asset.setPlaceholderText(t["ph_ti_asset"])
        self.radioButton_ti_local.setText(t["rad_ti_local"])
        self.label_temp_thresh.setText(t["lbl_temp_thresh"])
        self.label_thresh_note.setText(t["lbl_thresh_note"])

        self.groupBox_terrain.setTitle(t["grp_terrain"])
        self.radioButton_mountain.setText(t["rad_mountain"])
        self.radioButton_flat.setText(t["rad_flat"])

        self.groupBox_output.setTitle(t["grp_output"])
        self.label_res.setText(t["lbl_res"])
        self.spinBox_resolution.setSuffix(t["suffix_res"])
        self.label_res_note.setText(t["lbl_res_note"])
        self.label_outdir.setText(t["lbl_outdir"])
        self.lineEdit_outdir.setPlaceholderText(t["ph_outdir"])
        self.pushButton_browse.setText(t["btn_browse"])
        self.checkBox_export_sub.setText(t["chk_sub"])

        if self.pushButton_run.isEnabled():
            self.label_status.setText(t["status_ready"])
        self.pushButton_run.setText(t["btn_run"])

    def _init_default_parameters(self):
        settings = QgsSettings()
        saved_lang = settings.value("fcd_auto_mapper/ui_language", "en")
        self.comboBox_language.setCurrentIndex(1 if saved_lang == "id" else 0)

        saved_engine = settings.value("fcd_auto_mapper/engine_mode", "mpc")
        if saved_engine == "gee":
            self.radioButton_engine_gee.setChecked(True)
        elif saved_engine == "local":
            self.radioButton_engine_local.setChecked(True)
        else:
            self.radioButton_engine_mpc.setChecked(True)

        self.lineEdit_project.setText(settings.value("fcd_auto_mapper/project_id", ""))
        self.lineEdit_outdir.setText(settings.value("fcd_auto_mapper/out_dir", os.path.expanduser("~")))
        self.lineEdit_ti_asset.setText(settings.value("fcd_auto_mapper/ti_asset", ""))

        today = QDate.currentDate()
        self.dateEdit_end.setDate(today)
        self.dateEdit_start.setDate(today.addYears(-1))
        self.refresh_project_layers()

    def _connect_signals(self):
        self.comboBox_language.currentIndexChanged.connect(self.apply_language)
        self.pushButton_to_process.clicked.connect(lambda: self.tabWidget.setCurrentIndex(1))
        self.pushButton_refresh_aoi.clicked.connect(self.refresh_project_layers)
        self.pushButton_browse.clicked.connect(self._select_output_directory)
        self.pushButton_get_project.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://code.earthengine.google.com/register"))
        )

        self.radioButton_engine_mpc.toggled.connect(self._update_engine_mode)
        self.radioButton_engine_gee.toggled.connect(self._update_engine_mode)
        self.radioButton_engine_local.toggled.connect(self._update_engine_mode)

        self.radioButton_aoi_layer.toggled.connect(self._update_aoi_inputs)
        self.radioButton_aoi_canvas.toggled.connect(self._update_aoi_inputs)
        self.radioButton_aoi_draw.toggled.connect(self._update_aoi_inputs)

        self.radioButton_ti_auto.toggled.connect(self._update_ti_inputs)
        self.radioButton_ti_asset.toggled.connect(self._update_ti_inputs)
        self.radioButton_ti_local.toggled.connect(self._update_ti_inputs)

        self.pushButton_b2.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_b2))
        self.pushButton_b3.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_b3))
        self.pushButton_b4.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_b4))
        self.pushButton_b5.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_b5))
        self.pushButton_b6.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_b6))
        self.pushButton_local_ti.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_local_ti))
        self.pushButton_local_qa.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_local_qa))
        self.pushButton_local_dem.clicked.connect(lambda: self._browse_raster_for_combo(self.comboBox_local_dem))

    def _update_engine_mode(self):
        mode = self.current_engine_mode()
        t = TRANSLATIONS[self.current_lang_code()]
        self.label_engine_note.setText(t[f"note_{mode}"])

        self.widget_gee_box.setVisible(mode == "gee")
        self.groupBox_imagery.setVisible(mode in ("gee", "mpc"))
        self.groupBox_local_bands.setVisible(mode == "local")

        self.radioButton_ti_asset.setVisible(mode == "gee")
        self.lineEdit_ti_asset.setVisible(mode == "gee")
        if mode != "gee" and self.radioButton_ti_asset.isChecked():
            self.radioButton_ti_auto.setChecked(True)

        self.radioButton_ti_auto.setVisible(mode != "local")
        self.radioButton_ti_local.setVisible(mode != "local")
        self.comboBox_ti_layer.setVisible(mode != "local")
        self._update_ti_inputs()

    def _update_aoi_inputs(self):
        mode = self.current_aoi_mode()
        self.comboBox_aoi.setEnabled(mode == "layer")
        self.pushButton_refresh_aoi.setEnabled(mode == "layer")
        self.pushButton_draw_aoi.setEnabled(mode == "draw")
        self._update_aoi_status_label()

    def _update_ti_inputs(self):
        self.lineEdit_ti_asset.setEnabled(
            self.radioButton_ti_asset.isChecked() and self.current_engine_mode() == "gee"
        )
        self.comboBox_ti_layer.setEnabled(
            self.radioButton_ti_local.isChecked() and self.current_engine_mode() != "local"
        )

    def _browse_raster_for_combo(self, combo: QtWidgets.QComboBox):
        start_dir = self.lineEdit_outdir.text().strip() or os.path.expanduser("~")
        title = (
            "Pilih File Raster GeoTIFF"
            if self.current_lang_code() == "id"
            else "Select GeoTIFF Raster File"
        )
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            title,
            start_dir,
            "GeoTIFF / Raster (*.tif *.tiff *.img *.vrt);;All Files (*.*)",
        )
        if file_path:
            existing_idx = combo.findData(file_path)
            if existing_idx >= 0:
                combo.setCurrentIndex(existing_idx)
            else:
                combo.addItem(os.path.basename(file_path), file_path)
                combo.setCurrentIndex(combo.count() - 1)

    def refresh_project_layers(self):
        t = TRANSLATIONS[self.current_lang_code()]
        curr_aoi = self.comboBox_aoi.currentData()
        curr_ti = self.comboBox_ti_layer.currentData()

        local_combos = [
            self.comboBox_b2,
            self.comboBox_b3,
            self.comboBox_b4,
            self.comboBox_b5,
            self.comboBox_b6,
            self.comboBox_local_ti,
            self.comboBox_local_qa,
            self.comboBox_local_dem,
        ]
        saved_local = {cb: cb.currentData() for cb in local_combos}

        self.comboBox_aoi.clear()
        self.comboBox_ti_layer.clear()
        for cb in local_combos:
            cb.clear()

        for cb in (self.comboBox_local_ti, self.comboBox_local_qa, self.comboBox_local_dem):
            cb.addItem(t["none_opt"], None)

        raster_layers = []
        for layer in QgsProject.instance().mapLayers().values():
            if layer.type() == QgsMapLayerType.VectorLayer:
                if layer.geometryType() == POLYGON_GEOM_TYPE:
                    self.comboBox_aoi.addItem(layer.name(), layer.id())
            elif layer.type() == QgsMapLayerType.RasterLayer:
                if layer.providerType() == "gdal":
                    raster_layers.append((layer.name(), layer.id(), layer.source()))

        for name, lid, src in raster_layers:
            self.comboBox_ti_layer.addItem(name, lid)
            for cb in local_combos:
                cb.addItem(name, src)

        if curr_aoi:
            idx = self.comboBox_aoi.findData(curr_aoi)
            if idx >= 0:
                self.comboBox_aoi.setCurrentIndex(idx)
        if curr_ti:
            idx = self.comboBox_ti_layer.findData(curr_ti)
            if idx >= 0:
                self.comboBox_ti_layer.setCurrentIndex(idx)

        for cb, prev_val in saved_local.items():
            if prev_val:
                idx = cb.findData(prev_val)
                if idx >= 0:
                    cb.setCurrentIndex(idx)
                elif os.path.exists(str(prev_val)):
                    cb.addItem(os.path.basename(str(prev_val)), prev_val)
                    cb.setCurrentIndex(cb.count() - 1)

    def get_selected_aoi_layer(self):
        layer_id = self.comboBox_aoi.currentData()
        return QgsProject.instance().mapLayer(layer_id) if layer_id else None

    def get_selected_ti_layer(self):
        layer_id = self.comboBox_ti_layer.currentData()
        return QgsProject.instance().mapLayer(layer_id) if layer_id else None

    def _select_output_directory(self):
        start_dir = self.lineEdit_outdir.text().strip() or os.path.expanduser("~")
        title = (
            "Pilih Direktori Penyimpanan Hasil FCD"
            if self.current_lang_code() == "id"
            else "Select Output Directory for FCD Results"
        )
        folder = QFileDialog.getExistingDirectory(self, title, start_dir)
        if folder:
            self.lineEdit_outdir.setText(folder)
# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib
import json
import logging
import math
import os
import shutil
import site
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsGeometry,
    QgsProject,
)

try:
    import ee
except ImportError:
    ee = None


def is_ee_installed() -> bool:
    """Mengecek apakah library earthengine-api sudah terinstal di Python QGIS."""
    return ee is not None


def _get_qgis_python_exe() -> str:
    """Mendapatkan path interpreter python.exe asli milik QGIS."""
    if os.name == "nt":
        cand_prefix = os.path.join(sys.prefix, "python.exe")
        if os.path.exists(cand_prefix):
            return cand_prefix
        cand_bin = os.path.join(os.path.dirname(sys.executable), "python.exe")
        if os.path.exists(cand_bin):
            return cand_bin
    return sys.executable


def install_earthengine_api():
    """Menginstal earthengine-api ke user site-packages QGIS secara otomatis tanpa restart."""
    global ee
    if ee is not None:
        return

    python_exe = _get_qgis_python_exe()
    if not python_exe or not os.path.isfile(python_exe):
        raise RuntimeError("QGIS Python interpreter path could not be verified.")
    cmd = [python_exe, "-m", "pip", "install", "--user", "--upgrade", "earthengine-api"]

    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    proc = subprocess.run(cmd, capture_output=True, text=True, shell=False, **kwargs)  # nosec B603
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to auto-install earthengine-api:\n{proc.stderr}")

    user_site = site.getusersitepackages()
    if user_site and os.path.isdir(user_site):
        site.addsitedir(user_site)
    importlib.invalidate_caches()

    import ee as ee_module
    ee = ee_module


def init_gee(project_id: str):
    """Inisialisasi GEE; otomatis membuka browser autentikasi jika kredensial belum ada."""
    if ee is None:
        raise RuntimeError("Library 'earthengine-api' is not installed in QGIS Python.")
    project_id = project_id.strip()
    if not project_id:
        raise ValueError("Google Cloud Project ID is required.")
    try:
        ee.Initialize(project=project_id)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=project_id)


def prepare_aoi_geometry(
    aoi_mode: str = "layer",
    vector_layer=None,
    map_canvas=None,
    drawn_geom: QgsGeometry = None,
    drawn_crs: QgsCoordinateReferenceSystem = None,
):
    """
    Menyiapkan geometri AOI murni dengan PyQGIS (tanpa menyentuh library ee) dari:
    - Layer poligon QGIS ('layer')
    - Batas tampilan kanvas peta ('canvas')
    - Poligon yang digambar langsung di kanvas ('draw')
    Mengembalikan (geojson_wgs84, bbox_wgs84, target_crs).
    """
    if aoi_mode == "canvas":
        if map_canvas is None:
            raise ValueError("Map canvas tidak tersedia.")
        extent = map_canvas.extent()
        if extent.isEmpty():
            raise ValueError("Batas tampilan kanvas peta kosong.")
        merged_geom = QgsGeometry.fromRect(extent)
        crs_src = map_canvas.mapSettings().destinationCrs()
    elif aoi_mode == "draw":
        if drawn_geom is None or drawn_geom.isEmpty():
            raise ValueError("Poligon AOI di kanvas belum digambar.")
        merged_geom = QgsGeometry(drawn_geom)
        crs_src = (
            drawn_crs
            if drawn_crs and drawn_crs.isValid()
            else map_canvas.mapSettings().destinationCrs()
        )
    else:
        if vector_layer is None:
            raise ValueError("Layer poligon AOI belum dipilih.")
        geoms = [f.geometry() for f in vector_layer.getFeatures() if f.hasGeometry()]
        if not geoms:
            raise ValueError("Layer AOI kosong atau tidak memiliki geometri poligon yang valid.")
        merged_geom = QgsGeometry.unaryUnion(geoms)
        crs_src = vector_layer.crs()

    crs_wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")
    geom_wgs84 = QgsGeometry(merged_geom)
    if crs_src != crs_wgs84:
        transform = QgsCoordinateTransform(crs_src, crs_wgs84, QgsProject.instance())
        geom_wgs84.transform(transform)

    rect = geom_wgs84.boundingBox()
    bbox_wgs84 = [rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()]

    if not crs_src.isGeographic() and crs_src.authid():
        target_crs = crs_src.authid()
    else:
        centroid = geom_wgs84.centroid().asPoint()
        utm_zone = int(math.floor((centroid.x() + 180.0) / 6.0)) + 1
        epsg_code = (32600 if centroid.y() >= 0 else 32700) + utm_zone
        target_crs = f"EPSG:{epsg_code}"

    geojson_wgs84 = json.loads(geom_wgs84.asJson())
    return geojson_wgs84, bbox_wgs84, target_crs


# ==============================================================================
# HELPER RASTER LOKAL / NUMPY + GDAL (UNTUK PLANETARY COMPUTER & MODE OFFLINE)
# ==============================================================================

def _build_target_grid_and_mask(aoi_geojson: dict, target_crs: str, scale_m: int):
    """Membangun grid koordinat UTM target & masker biner AOI menggunakan GDAL."""
    src_srs = osr.SpatialReference()
    src_srs.ImportFromEPSG(4326)
    if hasattr(src_srs, "SetAxisMappingStrategy"):
        src_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    dst_srs = osr.SpatialReference()
    dst_srs.SetFromUserInput(target_crs)
    if hasattr(dst_srs, "SetAxisMappingStrategy"):
        dst_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    ogr_geom = ogr.CreateGeometryFromJson(json.dumps(aoi_geojson))
    tx = osr.CoordinateTransformation(src_srs, dst_srs)
    ogr_geom.Transform(tx)

    min_x, max_x, min_y, max_y = ogr_geom.GetEnvelope()
    min_x = math.floor(min_x / scale_m) * scale_m
    min_y = math.floor(min_y / scale_m) * scale_m
    max_x = math.ceil(max_x / scale_m) * scale_m
    max_y = math.ceil(max_y / scale_m) * scale_m

    cols = max(int(round((max_x - min_x) / scale_m)), 1)
    rows = max(int(round((max_y - min_y) / scale_m)), 1)
    geotransform = (min_x, float(scale_m), 0.0, max_y, 0.0, -float(scale_m))
    bounds = (min_x, min_y, max_x, max_y)

    mem_drv = gdal.GetDriverByName("MEM")
    mask_ds = mem_drv.Create("", cols, rows, 1, gdal.GDT_Byte)
    mask_ds.SetGeoTransform(geotransform)
    mask_ds.SetProjection(dst_srs.ExportToWkt())
    mask_band = mask_ds.GetRasterBand(1)
    mask_band.Fill(0)

    ogr_drv = ogr.GetDriverByName("Memory")
    vec_ds = ogr_drv.CreateDataSource("")
    layer = vec_ds.CreateLayer("aoi", srs=dst_srs, geom_type=ogr.wkbPolygon)
    feat = ogr.Feature(layer.GetLayerDefn())
    feat.SetGeometry(ogr_geom)
    layer.CreateFeature(feat)

    gdal.RasterizeLayer(mask_ds, [1], layer, burn_values=[1])
    aoi_mask = mask_band.ReadAsArray().astype(bool)

    mask_ds = None
    vec_ds = None
    return geotransform, dst_srs.ExportToWkt(), bounds, cols, rows, aoi_mask


def _warp_raster_to_grid(
    src_path: str,
    target_crs: str,
    bounds: tuple,
    scale_m: int,
    resample_alg=gdal.GRA_Bilinear,
) -> np.ndarray:
    """Memotong dan mereproyeksikan raster lokal atau /vsicurl/ COG ke grid AOI."""
    warp_opts = gdal.WarpOptions(
        format="MEM",
        dstSRS=target_crs,
        outputBounds=bounds,
        xRes=scale_m,
        yRes=scale_m,
        resampleAlg=resample_alg,
        dstNodata=np.nan,
    )
    ds = gdal.Warp("", src_path, options=warp_opts)
    if ds is None:
        raise RuntimeError(f"Gagal membaca/memotong raster: {src_path}")
    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()
    arr = band.ReadAsArray().astype(np.float64)
    if nodata is not None and not np.isnan(nodata):
        arr[arr == nodata] = np.nan
    ds = None
    return arr


def _write_geotiff(
    out_path: str,
    arr: np.ndarray,
    geotransform: tuple,
    proj_wkt: str,
    nodata_val: float = -9999.0,
):
    """Menyimpan array float32 menjadi GeoTIFF terkompresi LZW."""
    rows, cols = arr.shape
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(
        out_path,
        cols,
        rows,
        1,
        gdal.GDT_Float32,
        options=["COMPRESS=LZW", "TILED=YES"],
    )
    ds.SetGeoTransform(geotransform)
    ds.SetProjection(proj_wkt)
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(nodata_val)
    out_data = np.where(np.isfinite(arr), arr, nodata_val).astype(np.float32)
    band.WriteArray(out_data)
    band.FlushCache()
    ds = None


def _thermal_to_celsius_numpy(arr: np.ndarray) -> np.ndarray:
    """Mengonversi band termal/LST (DN Landsat C2 L2, Kelvin, atau Celsius) ke °C."""
    valid = arr[np.isfinite(arr) & (arr > 0)]
    if valid.size == 0:
        return np.full_like(arr, np.nan, dtype=np.float64)
    med = float(np.nanmedian(valid))
    if med > 1000.0:
        return (arr * 0.00341802 + 149.0) - 273.15
    if med > 150.0:
        return arr - 273.15
    return arr.astype(np.float64)


def _apply_rotation_model_numpy(
    bands_dict: dict,
    dem_arr: np.ndarray,
    scale_m: int,
    sun_azimuth_deg: float = 135.0,
    sun_elevation_deg: float = 55.0,
) -> dict:
    """Koreksi Topografi Empirical Rotation Model (Tan et al., 2013) berbasis NumPy."""
    gy, gx = np.gradient(dem_arr, float(scale_m))
    slope_rad = np.arctan(np.hypot(gx, gy))
    slope_deg = np.degrees(slope_rad)
    aspect_rad = np.mod(np.pi / 2.0 - np.arctan2(-gy, gx), 2.0 * np.pi)

    sun_az_rad = math.radians(sun_azimuth_deg)
    sun_zen_rad = math.radians(90.0 - sun_elevation_deg)
    cos_z = math.cos(sun_zen_rad)
    sin_z = math.sin(sun_zen_rad)

    ic = np.cos(slope_rad) * cos_z + np.sin(slope_rad) * sin_z * np.cos(sun_az_rad - aspect_rad)
    ic_clamped = np.maximum(ic, 0.05)

    # Masker vegetasi (NDVI > 0.4) sesuai protokol Tan et al. (2013)
    base_mask = np.isfinite(ic) & (ic > 0.05) & (slope_deg > 5.0)
    if "B4" in bands_dict and "B5" in bands_dict:
        r4 = bands_dict["B4"] * 0.0000275 - 0.2
        r5 = bands_dict["B5"] * 0.0000275 - 0.2
        ndvi_denom = r5 + r4
        ndvi = np.where(
            np.isfinite(ndvi_denom) & (np.abs(ndvi_denom) > 1e-6),
            (r5 - r4) / ndvi_denom,
            np.nan,
        )
        veg_mask = base_mask & np.isfinite(ndvi) & (ndvi > 0.4)
        reg_mask = veg_mask if np.count_nonzero(veg_mask) > 30 else base_mask
    else:
        reg_mask = base_mask

    corrected = {}
    for bname, dn in bands_dict.items():
        refl = dn * 0.0000275 - 0.2
        valid = reg_mask & np.isfinite(refl)
        if np.count_nonzero(valid) > 30:
            x = ic[valid]
            y = refl[valid]
            x_mean = np.mean(x)
            y_mean = np.mean(y)
            denom = np.sum((x - x_mean) ** 2)
            beta = np.sum((x - x_mean) * (y - y_mean)) / denom if denom > 1e-8 else 0.0
            refl_corr = refl - (ic_clamped - cos_z) * beta
            corrected[bname] = np.where(np.isfinite(dn), (refl_corr + 0.2) / 0.0000275, np.nan)
        else:
            corrected[bname] = dn
    return corrected


def _normalize_p2_p98_numpy(arr: np.ndarray) -> np.ndarray:
    """Normalisasi persentil P2 dan P98 ke rentang 0-100%."""
    valid = arr[np.isfinite(arr)]
    if valid.size == 0:
        return np.full_like(arr, np.nan, dtype=np.float64)
    p2, p98 = np.nanpercentile(valid, [2, 98])
    rng = p98 - p2
    if abs(rng) <= 1e-6:
        rng = 1.0
    return np.clip(((arr - p2) / rng) * 100.0, 0.0, 100.0)


def _compute_fcd_numpy(
    b2: np.ndarray,
    b3: np.ndarray,
    b4: np.ndarray,
    b5: np.ndarray,
    b6: np.ndarray,
    ti_c: np.ndarray = None,
    temp_threshold_c: float = 35.0,
) -> dict:
    """Menjalankan seluruh perhitungan FCD (AVI, BSI, SI/ASI, PCA VD, FCD) di NumPy."""
    valid_b5 = b5[np.isfinite(b5)]
    if valid_b5.size > 0 and np.nanpercentile(valid_b5, 98) <= 1.5:
        b2 = (b2 + 0.2) / 0.0000275
        b3 = (b3 + 0.2) / 0.0000275
        b4 = (b4 + 0.2) / 0.0000275
        b5 = (b5 + 0.2) / 0.0000275
        b6 = (b6 + 0.2) / 0.0000275

    # 1. AVI
    diff_54 = b5 - b4
    avi = np.where(
        np.isfinite(b5) & np.isfinite(b4) & (diff_54 > 0),
        np.cbrt(np.maximum((b5 + 1.0) * np.maximum(65536.0 - b4, 0.0) * diff_54, 0.0)),
        np.where(np.isfinite(b5) & np.isfinite(b4), 0.0, np.nan),
    )

    # 2. BSI
    denom = (b6 + b4) + (b5 + b2)
    bsi = np.where(
        np.isfinite(denom) & (np.abs(denom) > 1e-6),
        (((b6 + b4) - (b5 + b2)) / denom) * 100.0 + 100.0,
        np.nan,
    )

    # 3. SI & ASI
    si = np.cbrt(
        np.maximum(65536.0 - b2, 0.0)
        * np.maximum(65536.0 - b3, 0.0)
        * np.maximum(65536.0 - b4, 0.0)
    )
    if ti_c is not None:
        asi = np.where(np.isfinite(ti_c) & (ti_c > temp_threshold_c), 0.0, si)
    else:
        asi = si.copy()

    # 4. Normalisasi P2-P98
    ssi = _normalize_p2_p98_numpy(asi)
    avi_n = _normalize_p2_p98_numpy(avi)
    bsi_n = _normalize_p2_p98_numpy(bsi)

    # 5. PCA untuk VD
    valid_pca = np.isfinite(avi_n) & np.isfinite(bsi_n)
    if np.count_nonzero(valid_pca) < 10:
        raise RuntimeError("Piksel valid pada AOI terlalu sedikit untuk menghitung PCA FCD.")

    X = np.column_stack([avi_n[valid_pca], bsi_n[valid_pca]])
    mean_vec = np.mean(X, axis=0)
    X_centered = X - mean_vec
    cov = np.cov(X_centered, rowvar=False)
    eigvals, eigvecs = np.linalg.eigh(cov)
    pc1_vec = eigvecs[:, -1]
    if pc1_vec[0] < 0:
        pc1_vec = -pc1_vec

    vd_raw = np.full_like(avi_n, np.nan, dtype=np.float64)
    vd_raw[valid_pca] = X_centered @ pc1_vec
    vd = _normalize_p2_p98_numpy(vd_raw)

    # 6. FCD
    fcd = np.clip(np.sqrt(np.maximum(vd * ssi + 1.0, 0.0)) - 1.0, 0.0, 100.0)
    return {"FCD": fcd, "VD": vd, "SSI": ssi}


# ==============================================================================
# ENGINE 1: MICROSOFT PLANETARY COMPUTER CLOUD (TANPA LOGIN / TANPA AKUN)
# ==============================================================================

def _validate_http_url(url: str) -> None:
    """Memastikan skema URL hanya http/https sebelum membuka koneksi jaringan."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError(f"Unsupported or unsafe URL scheme: {parsed.scheme!r}")


def _http_json(url: str, payload: dict = None) -> dict:
    _validate_http_url(url)
    headers = {"User-Agent": "QGIS-FCD-Auto-Mapper/0.0.1", "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    else:
        req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=45) as resp:  # nosec B310
        return json.loads(resp.read().decode("utf-8"))


def _sign_mpc_href(href: str, token: str) -> str:
    sep = "&" if "?" in href else "?"
    return f"/vsicurl/{href}{sep}{token}"


def process_fcd_planetary_computer(
    aoi_geojson: dict,
    bbox_wgs84: list,
    target_crs: str,
    start_date: str,
    end_date: str,
    max_cloud: int,
    is_mountain: bool,
    ti_mode: str,
    local_ti_path: str,
    temp_threshold_c: float,
    scale_m: int,
    out_fcd_path: str,
    export_sub: bool,
    out_vd_path: str,
    out_ssi_path: str,
    progress_cb=None,
) -> dict:
    """Mengunduh potongan COG Landsat 8/9 C2 L2 dari Planetary Computer tanpa login dan menghitung FCD."""
    stac_url = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
    sas_url = "https://planetarycomputer.microsoft.com/api/sas/v1/token/landsat-c2-l2"

    search_body = {
        "collections": ["landsat-c2-l2"],
        "intersects": aoi_geojson,
        "datetime": f"{start_date}T00:00:00Z/{end_date}T23:59:59Z",
        "query": {
            "platform": {"in": ["landsat-8", "landsat-9"]},
            "eo:cloud_cover": {"lt": max_cloud},
        },
        "limit": 30,
    }
    stac_res = _http_json(stac_url, search_body)
    features = stac_res.get("features", [])
    if not features:
        raise RuntimeError(
            "Tidak ditemukan citra Landsat 8/9 bersih di Planetary Computer pada rentang tanggal & filter awan tersebut."
        )

    # Pilih maksimal 4 scene terbersih per jalur WRS-2 (path, row) agar AOI lintas path tidak terpotong
    features.sort(key=lambda f: f.get("properties", {}).get("eo:cloud_cover", 100.0))
    by_path_row = {}
    for f in features:
        p = f.get("properties", {})
        pr_key = (p.get("landsat:wrs_path"), p.get("landsat:wrs_row"))
        by_path_row.setdefault(pr_key, [])
        if len(by_path_row[pr_key]) < 4:
            by_path_row[pr_key].append(f)
    features = [item for grp in by_path_row.values() for item in grp][:12]

    sas_res = _http_json(sas_url)
    token = sas_res["token"]

    if progress_cb:
        progress_cb(20)

    geotransform, proj_wkt, bounds, cols, rows, aoi_mask = _build_target_grid_and_mask(
        aoi_geojson, target_crs, scale_m
    )

    # Mozaik semua tile DEM cop-dem-glo-30 yang berpotongan dengan AOI (mencegah garis potong 1x1 derajat)
    dem_arr = None
    if is_mountain:
        vrt_path = "/vsimem/fcd_mpc_dem_mosaic.vrt"
        try:
            dem_search = _http_json(
                stac_url,
                {"collections": ["cop-dem-glo-30"], "intersects": aoi_geojson, "limit": 12},
            )
            dem_feats = dem_search.get("features", [])
            if dem_feats:
                dem_token = _http_json(
                    "https://planetarycomputer.microsoft.com/api/sas/v1/token/cop-dem-glo-30"
                )["token"]
                dem_urls = [
                    _sign_mpc_href(df["assets"]["data"]["href"], dem_token)
                    for df in dem_feats
                    if "data" in df.get("assets", {})
                ]
                if dem_urls:
                    vrt_ds = gdal.BuildVRT(vrt_path, dem_urls)
                    if vrt_ds is not None:
                        vrt_ds.FlushCache()
                        vrt_ds = None
                        dem_arr = _warp_raster_to_grid(
                            vrt_path,
                            target_crs,
                            bounds,
                            scale_m,
                            gdal.GRA_Bilinear,
                        )
        except Exception:
            dem_arr = None
        finally:
            try:
                gdal.Unlink(vrt_path)
            except Exception as unlink_err:
                logging.getLogger(__name__).debug("Temporary VRT cleanup skipped: %s", unlink_err)

    stack_b2, stack_b3, stack_b4, stack_b5, stack_b6, stack_ti = [], [], [], [], [], []
    asset_map = {
        "B2": "blue",
        "B3": "green",
        "B4": "red",
        "B5": "nir08",
        "B6": "swir16",
    }

    total_scenes = len(features)
    valid_scene_count = 0
    for idx, feat in enumerate(features):
        assets = feat.get("assets", {})
        props = feat.get("properties", {})
        if not all(k in assets for k in asset_map.values()):
            continue

        qa_mask = np.ones((rows, cols), dtype=bool)
        if "qa_pixel" in assets:
            qa = _warp_raster_to_grid(
                _sign_mpc_href(assets["qa_pixel"]["href"], token),
                target_crs,
                bounds,
                scale_m,
                gdal.GRA_NearestNeighbour,
            )
            qa_int = np.nan_to_num(qa, nan=0.0).astype(np.uint16)
            qa_mask = ((qa_int & (1 << 3)) == 0) & ((qa_int & (1 << 4)) == 0)

        scene_bands = {}
        for bcode, akey in asset_map.items():
            arr = _warp_raster_to_grid(
                _sign_mpc_href(assets[akey]["href"], token),
                target_crs,
                bounds,
                scale_m,
                gdal.GRA_Bilinear,
            )
            valid = aoi_mask & qa_mask & np.isfinite(arr) & (arr > 0) & (arr < 65535)
            scene_bands[bcode] = np.where(valid, arr, np.nan)

        if dem_arr is not None:
            sun_az = float(props.get("view:sun_azimuth", 135.0))
            sun_el = float(props.get("view:sun_elevation", 55.0))
            scene_bands = _apply_rotation_model_numpy(
                scene_bands, dem_arr, scale_m, sun_az, sun_el
            )

        stack_b2.append(scene_bands["B2"])
        stack_b3.append(scene_bands["B3"])
        stack_b4.append(scene_bands["B4"])
        stack_b5.append(scene_bands["B5"])
        stack_b6.append(scene_bands["B6"])

        if ti_mode == "auto" and "lwir11" in assets:
            ti_raw = _warp_raster_to_grid(
                _sign_mpc_href(assets["lwir11"]["href"], token),
                target_crs,
                bounds,
                scale_m,
                gdal.GRA_Bilinear,
            )
            ti_valid = aoi_mask & qa_mask & np.isfinite(ti_raw) & (ti_raw > 0)
            ti_c_scene = _thermal_to_celsius_numpy(np.where(ti_valid, ti_raw, np.nan))
            stack_ti.append(ti_c_scene)

        valid_scene_count += 1
        if progress_cb:
            progress_cb(20 + int(((idx + 1) / max(total_scenes, 1)) * 60))

    if valid_scene_count == 0:
        raise RuntimeError("Tidak ada band spektral Landsat yang valid untuk diproses pada AOI ini.")

    b2_med = np.nanmedian(np.stack(stack_b2, axis=0), axis=0)
    b3_med = np.nanmedian(np.stack(stack_b3, axis=0), axis=0)
    b4_med = np.nanmedian(np.stack(stack_b4, axis=0), axis=0)
    b5_med = np.nanmedian(np.stack(stack_b5, axis=0), axis=0)
    b6_med = np.nanmedian(np.stack(stack_b6, axis=0), axis=0)

    ti_c = None
    if ti_mode == "local_raster" and local_ti_path and os.path.exists(local_ti_path):
        ti_local_raw = _warp_raster_to_grid(
            local_ti_path, target_crs, bounds, scale_m, gdal.GRA_Bilinear
        )
        ti_c = _thermal_to_celsius_numpy(np.where(aoi_mask, ti_local_raw, np.nan))
    elif stack_ti:
        ti_c = np.nanmedian(np.stack(stack_ti, axis=0), axis=0)

    fcd_res = _compute_fcd_numpy(
        b2_med,
        b3_med,
        b4_med,
        b5_med,
        b6_med,
        ti_c=ti_c,
        temp_threshold_c=temp_threshold_c,
    )

    fcd_out = np.where(aoi_mask, fcd_res["FCD"], np.nan)
    _write_geotiff(out_fcd_path, fcd_out, geotransform, proj_wkt)
    results = [("FCD", "LOCAL", out_fcd_path)]

    if export_sub:
        vd_out = np.where(aoi_mask, fcd_res["VD"], np.nan)
        ssi_out = np.where(aoi_mask, fcd_res["SSI"], np.nan)
        _write_geotiff(out_vd_path, vd_out, geotransform, proj_wkt)
        _write_geotiff(out_ssi_path, ssi_out, geotransform, proj_wkt)
        results.append(("VD", "LOCAL", out_vd_path))
        results.append(("SSI", "LOCAL", out_ssi_path))

    if progress_cb:
        progress_cb(95)

    return {"scene_count": valid_scene_count, "results": results}


# ==============================================================================
# ENGINE 2: RASTER LOKAL OFFLINE (100% TANPA INTERNET)
# ==============================================================================

def process_fcd_local_offline(
    aoi_geojson: dict,
    target_crs: str,
    band_paths: dict,
    is_mountain: bool,
    temp_threshold_c: float,
    scale_m: int,
    out_fcd_path: str,
    export_sub: bool,
    out_vd_path: str,
    out_ssi_path: str,
    progress_cb=None,
) -> dict:
    """Menghitung FCD secara offline penuh dari band raster lokal Landsat 8/9."""
    geotransform, proj_wkt, bounds, cols, rows, aoi_mask = _build_target_grid_and_mask(
        aoi_geojson, target_crs, scale_m
    )
    if progress_cb:
        progress_cb(20)

    qa_mask = np.ones((rows, cols), dtype=bool)
    qa_path = band_paths.get("QA")
    if qa_path and os.path.exists(qa_path):
        qa = _warp_raster_to_grid(
            qa_path, target_crs, bounds, scale_m, gdal.GRA_NearestNeighbour
        )
        qa_int = np.nan_to_num(qa, nan=0.0).astype(np.uint16)
        qa_mask = ((qa_int & (1 << 3)) == 0) & ((qa_int & (1 << 4)) == 0)

    scene_bands = {}
    for bcode in ("B2", "B3", "B4", "B5", "B6"):
        arr = _warp_raster_to_grid(
            band_paths[bcode], target_crs, bounds, scale_m, gdal.GRA_Bilinear
        )
        valid = aoi_mask & qa_mask & np.isfinite(arr) & (arr > 0)
        scene_bands[bcode] = np.where(valid, arr, np.nan)

    if progress_cb:
        progress_cb(50)

    dem_path = band_paths.get("DEM")
    if is_mountain and dem_path and os.path.exists(dem_path):
        dem_arr = _warp_raster_to_grid(
            dem_path, target_crs, bounds, scale_m, gdal.GRA_Bilinear
        )
        valid_b5 = scene_bands["B5"][np.isfinite(scene_bands["B5"])]
        if valid_b5.size > 0 and np.nanpercentile(valid_b5, 98) <= 1.5:
            for k in scene_bands:
                scene_bands[k] = (scene_bands[k] + 0.2) / 0.0000275
        scene_bands = _apply_rotation_model_numpy(scene_bands, dem_arr, scale_m)

    ti_c = None
    ti_path = band_paths.get("TI")
    if ti_path and os.path.exists(ti_path):
        ti_raw = _warp_raster_to_grid(
            ti_path, target_crs, bounds, scale_m, gdal.GRA_Bilinear
        )
        ti_valid = aoi_mask & qa_mask & np.isfinite(ti_raw) & (ti_raw > 0)
        ti_c = _thermal_to_celsius_numpy(np.where(ti_valid, ti_raw, np.nan))

    if progress_cb:
        progress_cb(70)

    fcd_res = _compute_fcd_numpy(
        scene_bands["B2"],
        scene_bands["B3"],
        scene_bands["B4"],
        scene_bands["B5"],
        scene_bands["B6"],
        ti_c=ti_c,
        temp_threshold_c=temp_threshold_c,
    )

    fcd_out = np.where(aoi_mask, fcd_res["FCD"], np.nan)
    _write_geotiff(out_fcd_path, fcd_out, geotransform, proj_wkt)
    results = [("FCD", "LOCAL", out_fcd_path)]

    if export_sub:
        vd_out = np.where(aoi_mask, fcd_res["VD"], np.nan)
        ssi_out = np.where(aoi_mask, fcd_res["SSI"], np.nan)
        _write_geotiff(out_vd_path, vd_out, geotransform, proj_wkt)
        _write_geotiff(out_ssi_path, ssi_out, geotransform, proj_wkt)
        results.append(("VD", "LOCAL", out_vd_path))
        results.append(("SSI", "LOCAL", out_ssi_path))

    if progress_cb:
        progress_cb(95)

    return {"scene_count": 1, "results": results}


# ==============================================================================
# ENGINE 3: GOOGLE EARTH ENGINE (CLOUD + NASADEM ROTATION MODEL)
# ==============================================================================

def extract_local_ti_hotspot_geojson(local_ti_path: str, temp_threshold_c: float) -> dict:
    """Mengekstrak poligon hotspot suhu (TI > threshold) dari raster lokal menjadi GeoJSON WGS84."""
    ds = gdal.Open(local_ti_path, gdal.GA_ReadOnly)
    if ds is None:
        raise RuntimeError(f"Tidak dapat membuka raster TI lokal: {local_ti_path}")

    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()
    arr = band.ReadAsArray().astype(np.float64)
    if nodata is not None and not np.isnan(nodata):
        arr[arr == nodata] = np.nan

    ti_c = _thermal_to_celsius_numpy(arr)
    hot_mask = (np.isfinite(ti_c) & (ti_c > float(temp_threshold_c))).astype(np.uint8)

    rows, cols = hot_mask.shape
    mem_drv = gdal.GetDriverByName("MEM")
    mask_ds = mem_drv.Create("", cols, rows, 1, gdal.GDT_Byte)
    mask_ds.SetGeoTransform(ds.GetGeoTransform())
    mask_ds.SetProjection(ds.GetProjection())
    mask_band = mask_ds.GetRasterBand(1)
    mask_band.WriteArray(hot_mask)

    src_srs = osr.SpatialReference()
    src_srs.ImportFromWkt(ds.GetProjection())
    if hasattr(src_srs, "SetAxisMappingStrategy"):
        src_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    dst_srs = osr.SpatialReference()
    dst_srs.ImportFromEPSG(4326)
    if hasattr(dst_srs, "SetAxisMappingStrategy"):
        dst_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    ogr_drv = ogr.GetDriverByName("Memory")
    vec_ds = ogr_drv.CreateDataSource("")
    poly_layer = vec_ds.CreateLayer("hotspots", srs=src_srs, geom_type=ogr.wkbPolygon)
    fld = ogr.FieldDefn("val", ogr.OFTInteger)
    poly_layer.CreateField(fld)

    gdal.Polygonize(mask_band, mask_band, poly_layer, 0)

    tx = osr.CoordinateTransformation(src_srs, dst_srs) if not src_srs.IsSame(dst_srs) else None
    features = []
    for feat in poly_layer:
        if feat.GetField("val") == 1:
            g = feat.GetGeometryRef()
            if g is not None:
                g_clone = g.Clone()
                if tx is not None:
                    g_clone.Transform(tx)
                features.append(
                    {
                        "type": "Feature",
                        "properties": {"hotspot": 1},
                        "geometry": json.loads(g_clone.ExportToJson()),
                    }
                )

    ds = None
    mask_ds = None
    vec_ds = None
    return {"type": "FeatureCollection", "features": features}


def _mask_landsat_c2_l2_ee(image, use_bilinear: bool = False):
    qa = image.select("QA_PIXEL")
    cloud_bit = 1 << 3
    shadow_bit = 1 << 4
    mask = qa.bitwiseAnd(cloud_bit).eq(0).And(qa.bitwiseAnd(shadow_bit).eq(0))
    # Terapkan .resample("bilinear") SEBELUM .median() saat citra masih memiliki proyeksi UTM asli (30m)
    masked = (
        image.updateMask(mask)
        .select(["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6", "ST_B10"])
        .toFloat()
    )
    if use_bilinear:
        masked = masked.resample("bilinear")
    return masked.copyProperties(image, ["SUN_AZIMUTH", "SUN_ELEVATION", "system:time_start"])


def _apply_rotation_model_ee(image, dem_img, aoi):
    """Koreksi Topografi Empirical Rotation Model (Tan et al., 2013) di Google Earth Engine."""
    terrain = ee.Terrain.products(dem_img)
    slope = terrain.select("slope").multiply(math.pi / 180.0)
    aspect = terrain.select("aspect").multiply(math.pi / 180.0)
    ndvi = image.normalizedDifference(["SR_B5", "SR_B4"])

    sun_az = ee.Number(image.get("SUN_AZIMUTH")).multiply(math.pi / 180.0)
    sun_zen = ee.Number(90.0).subtract(ee.Number(image.get("SUN_ELEVATION"))).multiply(math.pi / 180.0)

    cos_z = sun_zen.cos()
    sin_z = sun_zen.sin()

    ic = (
        slope.cos()
        .multiply(cos_z)
        .add(slope.sin().multiply(sin_z).multiply(ee.Image.constant(sun_az).subtract(aspect).cos()))
        .rename("IC")
    )
    ic_clamped = ic.max(0.05)

    # Batasi regresi ke piksel bervegetasi/hutan (NDVI > 0.4) sesuai Tan et al. (2013)
    sloped_mask = terrain.select("slope").gt(5).And(ic.gt(0.05)).And(ndvi.gt(0.4))
    bands = ["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6"]

    corrected_list = []
    for bname in bands:
        refl = image.select(bname).multiply(0.0000275).add(-0.2)
        reg_img = ic.addBands(refl).updateMask(sloped_mask)
        fit = reg_img.reduceRegion(
            reducer=ee.Reducer.linearFit(),
            geometry=aoi,
            scale=90,
            maxPixels=1e9,
            bestEffort=True,
            tileScale=4,
        )
        slope_b = ee.Number(ee.Algorithms.If(fit.get("scale"), fit.get("scale"), 0.0))
        refl_corr = refl.subtract(ic_clamped.subtract(cos_z).multiply(slope_b))
        # Eksplisit .toFloat() menyeragamkan PixelType antar-scene pada ImageCollection
        dn_corr = refl_corr.add(0.2).divide(0.0000275).toFloat().rename(bname)
        corrected_list.append(dn_corr)

    return (
        image.addBands(ee.Image.cat(corrected_list), overwrite=True)
        .select(["SR_B2", "SR_B3", "SR_B4", "SR_B5", "SR_B6", "ST_B10"])
        .toFloat()
    )


def _normalize_p2_p98_ee(img, band_name: str, aoi, scale_m: int):
    stats = img.select(band_name).reduceRegion(
        reducer=ee.Reducer.percentile([2, 98]),
        geometry=aoi,
        scale=max(scale_m, 30),
        maxPixels=1e9,
        bestEffort=True,
        tileScale=4,
    )
    p2 = ee.Number(ee.Algorithms.If(stats.get(f"{band_name}_p2"), stats.get(f"{band_name}_p2"), 0))
    p98 = ee.Number(
        ee.Algorithms.If(stats.get(f"{band_name}_p98"), stats.get(f"{band_name}_p98"), 100)
    )
    rng = p98.subtract(p2)
    safe_rng = ee.Number(ee.Algorithms.If(rng.abs().lte(1e-6), 1.0, rng))
    return img.select(band_name).subtract(p2).divide(safe_rng).multiply(100.0).clamp(0.0, 100.0)


def build_fcd_images(
    aoi_geojson: dict,
    start_date: str,
    end_date: str,
    max_cloud: int,
    is_mountain: bool,
    ti_mode: str,
    ti_asset_id: str,
    ti_hotspot_geojson: dict,
    temp_threshold_c: float,
    target_resolution: int,
    target_crs: str = "EPSG:4326",
) -> dict:
    """Membangun komposit FCD, VD, dan SSI di Google Earth Engine."""
    if ee is None:
        raise RuntimeError("Library 'earthengine-api' belum terinstal.")

    aoi = ee.Geometry(aoi_geojson)
    use_bilinear = int(target_resolution) < 30

    l8 = (
        ee.ImageCollection("LANDSAT/LC08/C02/T1_L2")
        .filterBounds(aoi)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.lt("CLOUD_COVER", max_cloud))
    )
    l9 = (
        ee.ImageCollection("LANDSAT/LC09/C02/T1_L2")
        .filterBounds(aoi)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.lt("CLOUD_COVER", max_cloud))
    )
    col = l8.merge(l9).map(lambda img: _mask_landsat_c2_l2_ee(img, use_bilinear=use_bilinear))

    scene_count = int(col.size().getInfo())
    if scene_count == 0:
        raise RuntimeError(
            "Tidak ditemukan citra Landsat 8/9 di GEE pada rentang tanggal & filter awan tersebut."
        )

    if is_mountain:
        dem = ee.Image("NASA/NASADEM_HGT/001").select("elevation").toFloat()
        if use_bilinear:
            dem = dem.resample("bilinear")
        dem = dem.clip(aoi)
        col = col.map(lambda img: _apply_rotation_model_ee(img, dem, aoi))

    # Kunci proyeksi UTM lokal & skala native 30m setelah .median() agar GEE tidak jatuh ke default 1 derajat (111km)
    comp = col.median().setDefaultProjection(crs=target_crs, scale=30).clip(aoi)

    b2 = comp.select("SR_B2")
    b3 = comp.select("SR_B3")
    b4 = comp.select("SR_B4")
    b5 = comp.select("SR_B5")
    b6 = comp.select("SR_B6")

    # 1. AVI
    diff_54 = b5.subtract(b4)
    avi_raw = (
        b5.add(1.0)
        .multiply(ee.Image.constant(65536.0).subtract(b4).max(0.0))
        .multiply(diff_54.max(0.0))
        .pow(1.0 / 3.0)
    )
    avi = avi_raw.where(diff_54.lte(0.0), 0.0).rename("AVI")

    # 2. BSI
    bsi = (
        b6.add(b4)
        .subtract(b5.add(b2))
        .divide(b6.add(b4).add(b5.add(b2)))
        .multiply(100.0)
        .add(100.0)
        .rename("BSI")
    )

    # 3. SI & ASI
    si = (
        ee.Image.constant(65536.0)
        .subtract(b2)
        .max(0.0)
        .multiply(ee.Image.constant(65536.0).subtract(b3).max(0.0))
        .multiply(ee.Image.constant(65536.0).subtract(b4).max(0.0))
        .pow(1.0 / 3.0)
        .rename("SI")
    )

    if ti_mode == "gee_asset" and ti_asset_id:
        ti_img = ee.Image(ti_asset_id).select(0).toFloat()
        if use_bilinear:
            ti_img = ti_img.resample("bilinear")
        ti_c = ti_img.clip(aoi)
        asi = si.where(ti_c.gt(temp_threshold_c), 0.0).rename("ASI")
    elif ti_mode == "local_raster" and ti_hotspot_geojson:
        feats = ti_hotspot_geojson.get("features", [])
        if feats:
            hot_fc = ee.FeatureCollection(ti_hotspot_geojson)
            hot_mask = ee.Image().byte().paint(hot_fc, 1).unmask(0)
            asi = si.where(hot_mask.eq(1), 0.0).rename("ASI")
        else:
            asi = si.rename("ASI")
    else:
        ti_c = comp.select("ST_B10").multiply(0.00341802).add(149.0).subtract(273.15)
        asi = si.where(ti_c.gt(temp_threshold_c), 0.0).rename("ASI")

    # 4. Normalisasi P2-P98 (hitung statistik pada skala native 30m agar konsisten & bebas timeout)
    ssi = _normalize_p2_p98_ee(asi, "ASI", aoi, 30).rename("SSI")
    avi_n = _normalize_p2_p98_ee(avi, "AVI", aoi, 30).rename("AVI_n")
    bsi_n = _normalize_p2_p98_ee(bsi, "BSI", aoi, 30).rename("BSI_n")

    # 5. PCA untuk VD
    img_pca = avi_n.addBands(bsi_n)
    mean_dict = img_pca.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=aoi,
        scale=30,
        maxPixels=1e9,
        bestEffort=True,
        tileScale=4,
    )
    means = ee.Image.constant([mean_dict.get("AVI_n"), mean_dict.get("BSI_n")])
    centered = img_pca.subtract(means)
    covar = centered.toArray().reduceRegion(
        reducer=ee.Reducer.centeredCovariance(),
        geometry=aoi,
        scale=30,
        maxPixels=1e9,
        bestEffort=True,
        tileScale=4,
    )
    covar_array = ee.Array(covar.get("array"))
    eigens = covar_array.eigen()
    pc1 = eigens.slice(1, 1).slice(0, 0, 1)
    w0 = pc1.get([0, 0])
    sign_fix = ee.Number(ee.Algorithms.If(w0.lt(0), -1, 1))
    pc1_signed = pc1.multiply(sign_fix)

    vd_raw = (
        ee.Image(pc1_signed)
        .matrixMultiply(centered.toArray().toArray(1))
        .arrayProject([0])
        .arrayFlatten([["VD_raw"]])
    )
    vd = _normalize_p2_p98_ee(vd_raw, "VD_raw", aoi, 30).rename("VD")

    # 6. FCD (teruskan resampling bilinear ke output akhir bila resolusi < 30m)
    fcd = vd.multiply(ssi).add(1.0).max(0.0).sqrt().subtract(1.0).clamp(0.0, 100.0).rename("FCD")
    if use_bilinear:
        fcd = fcd.resample("bilinear")
        vd = vd.resample("bilinear")
        ssi = ssi.resample("bilinear")

    return {"scene_count": scene_count, "FCD": fcd, "VD": vd, "SSI": ssi}


def export_ee_image_to_geotiff(
    ee_image,
    aoi_geojson: dict,
    target_crs: str,
    scale_m: int,
    out_tif_path: str,
) -> tuple:
    """Mengunduh hasil GEE langsung ke GeoTIFF lokal, atau mengalihkan ke Google Drive jika AOI sangat besar."""
    if ee is None:
        raise RuntimeError("Library 'earthengine-api' belum terinstal.")

    aoi_geom = ee.Geometry(aoi_geojson)
    region_coords = aoi_geom.bounds(1).getInfo()["coordinates"]
    task_desc = os.path.splitext(os.path.basename(out_tif_path))[0][:95]

    try:
        url = ee_image.clip(aoi_geom).toFloat().getDownloadURL(
            {
                "name": task_desc,
                "region": region_coords,
                "crs": target_crs,
                "scale": scale_m,
                "format": "GEO_TIFF",
            }
        )
        _validate_http_url(url)
        tmp_dl = out_tif_path + ".download"
        dl_req = urllib.request.Request(url, headers={"User-Agent": "QGIS-FCD-Auto-Mapper/0.0.1"})
        with urllib.request.urlopen(dl_req, timeout=300) as resp, open(tmp_dl, "wb") as out_f:  # nosec B310
            shutil.copyfileobj(resp, out_f)

        if zipfile.is_zipfile(tmp_dl):
            with zipfile.ZipFile(tmp_dl, "r") as zf:
                tifs = [n for n in zf.namelist() if n.lower().endswith(".tif")]
                if not tifs:
                    raise RuntimeError("Arsip unduhan GEE tidak berisi file GeoTIFF.")
                with tempfile.TemporaryDirectory() as tmpdir:
                    extracted = zf.extract(tifs[0], tmpdir)
                    shutil.move(extracted, out_tif_path)
            os.remove(tmp_dl)
        else:
            shutil.move(tmp_dl, out_tif_path)

        return ("LOCAL", out_tif_path)

    except Exception as e:
        err_str = str(e).lower()
        size_limit_markers = (
            "must be less than or equal to",
            "total request size",
            "user memory limit",
            "computation timed out",
            "too many pixels",
        )
        if any(m in err_str for m in size_limit_markers):
            task = ee.batch.Export.image.toDrive(
                image=ee_image.clip(aoi_geom).toFloat(),
                description=task_desc,
                folder="GEE_FCD_Exports",
                fileNamePrefix=task_desc,
                region=region_coords,
                scale=scale_m,
                crs=target_crs,
                maxPixels=1e12,
                fileFormat="GeoTIFF",
            )
            task.start()
            return ("DRIVE", task_desc)
        raise
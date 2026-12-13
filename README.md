# Forest Canopy Density Auto Mapper (`fcd_auto_mapper`)

[![QGIS Version](https://img.shields.io/badge/QGIS-3.22%20--%204.9.9-green.svg)](https://qgis.org/)
[![Qt6 Support](https://img.shields.io/badge/Qt6-Supported-blue.svg)](https://qgis.org/)
[![License: GPL v2](https://img.shields.io/badge/License-GPL%20v2-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-0.0.1-orange.svg)](https://github.com/muhammad-parif/FCD-Auto-Mapper)

**Forest Canopy Density Auto Mapper** is a bilingual (**English / Bahasa Indonesia**) QGIS plugin for automated **Forest Canopy Density (FCD, 0–100%)** mapping from Landsat 8/9 Collection 2 Level-2 imagery. Built upon the biophysical FCD model of **Rikimaru et al. (2002)** and the **Empirical Rotation Model** topographic correction of **Tan et al. (2013)**, it integrates three flexible processing backends so users can run analyses with or without a Google Earth Engine account or internet connection.

---

## Key Features

* **Three Processing Engines:**
  1. **Planetary Computer Cloud (No Login):** Streams Cloud-Optimized GeoTIFFs (COG) of Landsat 8/9 C2 L2 and Copernicus DEM (`cop-dem-glo-30`) directly from the Microsoft Planetary Computer STAC API—**no account, API key, or Project ID required**.
  2. **Google Earth Engine (Cloud Account):** Cloud-scale compositing and computation using your own Google Cloud Project ID with automatic `NASADEM` topographic correction and automatic fallback export to Google Drive for very large Areas of Interest (AOI).
  3. **Local Raster (Offline):** 100% offline processing using local Landsat 8/9 GeoTIFF bands (`B2`–`B6`, optional `ST_B10`, `QA_PIXEL`, and `DEM`).
* **Interactive Concept & Index Curves Tab:** Built-in bilingual SVG reference charts illustrating the spectral and thermal response curves of **VI (AVI)**, **BI (BSI)**, **SI / ASI**, and **TI**.
* **Flexible AOI Definition:** Define your study area from an existing **Polygon Vector Layer**, the current **Map Canvas Extent**, or by **Drawing a Polygon Directly on the Map Canvas**.
* **Terrain-Aware Topographic Correction:** Optional **Empirical Rotation Model (Tan et al., 2013)** calibrated on vegetated slopes (`NDVI > 0.4`, `slope > 5°`) to eliminate terrain shadow bias in mountainous forests.
* **Sub-30 m Spatial Resampling & Auto-Symbology:** Supports output spatial resolutions down to `5 m` via pre-composite bilinear resampling and automatically styles the resulting FCD raster into a 5-class canopy density color ramp (`0–100%`).

---

## Sample Outputs

| High-Resolution Canopy Detail (`5 m` Bilinear) | Mountainous Forest with Topographic Correction |
| :---: | :---: |
| ![FCD 5m Detail](docs/images/fcd_result_5m_detail.png) | ![FCD Mountain Topographic Correction](docs/images/fcd_result_mountain_topo.png) |
| *Smooth canopy gradient (`0–100%`) at `5 m` spatial resolution* | *Volcanic/mountainous terrain corrected using the Empirical Rotation Model (Tan et al., 2013)* |

---

## Installation

### Method 1: From QGIS Plugin Repository (Recommended)
1. Open QGIS (`3.22` or newer, including Qt6 builds).
2. Go to **Plugins** → **Manage and Install Plugins...** → **All**.
3. Search for **Forest Canopy Density Auto Mapper**.
4. Click **Install Plugin**.

### Method 2: From ZIP Release (GitHub)
1. Download the latest `fcd_auto_mapper.zip` from the [Releases](https://github.com/muhammad-parif/FCD-Auto-Mapper/releases) page.
2. In QGIS, open **Plugins** → **Manage and Install Plugins...** → **Install from ZIP**.
3. Select `fcd_auto_mapper.zip` and click **Install Plugin**.

---

## User Guide

### Step 1: Explore Model Concepts (Tab 1)
1. Click the **Forest Canopy Density Auto Mapper** icon on the QGIS toolbar (or via **Plugins** → **Forest Canopy Density Auto Mapper**).
2. Switch the interface language at the top-right between **English** and **Bahasa Indonesia**.
3. Review **Tab 1 (`1. Concept and Index Curves`)** to inspect the theoretical response curves of the four biophysical indices before clicking **Proceed to Data Processing →**.

---

### Step 2: Choose Processing Engine & Setup (Tab 2)

#### Option A: Planetary Computer Cloud (No Login — Quickest Start)
1. Select **Planetary Computer Cloud (No Login)**.
2. No credentials or Project ID are required; the plugin automatically queries cloud-filtered Landsat 8/9 scenes and Copernicus GLO-30 DEM tiles via STAC.

#### Option B: Google Earth Engine (Cloud Account)
1. Select **Google Earth Engine (Cloud Account)**.
2. **Automatic `earthengine-api` Setup:** If `earthengine-api` is not yet installed in your QGIS Python environment, the plugin will prompt you to install it automatically with one click (no QGIS restart required):

   ![Automatic earthengine-api Installation Prompt](docs/images/gee_auto_install_prompt.png)

3. **Finding Your GEE Cloud Project ID:**
   * Open the [Google Earth Engine Code Editor](https://code.earthengine.google.com/) (or click the **Get Project ID** button inside the plugin).
   * Look at the top-right corner of the Code Editor header to copy your registered Google Cloud Project ID (for example, `muhammad-parif-project`):

   ![Locating Google Cloud Project ID in GEE Code Editor](docs/images/gee_project_id_location.png)

   * Paste the ID into the **GEE Cloud Project ID** field (the plugin saves it automatically for future sessions) and complete the browser authentication prompt on first run.

#### Option C: Local Raster (100% Offline)
1. Select **Local Raster (Offline / No Internet)**.
2. Assign local GeoTIFF files or loaded QGIS raster layers for **Blue (`B2`)**, **Green (`B3`)**, **Red (`B4`)**, **NIR (`B5`)**, and **SWIR1 (`B6`)**, plus optional **Thermal (`ST_B10`)**, **`QA_PIXEL`**, and **DEM** rasters.

---

### Step 3: Configure AOI, Filters, Terrain & Resolution
1. **Area of Interest (AOI):**
   * **Polygon Layer:** Select any polygon vector layer in your QGIS project (click **Refresh** if newly added).
   * **Map Canvas Extent:** Uses the current visible map extent.
   * **Draw Polygon on Canvas:** Click **Draw on Canvas...**, left-click vertices directly on the map, and right-click to finish (`Esc` to cancel).
2. **Satellite Filter & Thermal Index (TI):**
   * Set the **Date Range** and **Max Cloud Cover (%)** threshold.
   * Keep **Auto from Thermal Band** (default) or supply a custom GEE Asset / local LST raster for the **Advanced Shadow Index (ASI)** thermal threshold (`°C`).
3. **Topographic Characteristics:**
   * Choose **Mountainous / Sloped Terrain** to apply the **Empirical Rotation Model (Tan et al., 2013)**, or **Flat / Gentle Terrain** for faster processing without slope illumination correction.
4. **Spatial Resolution & Output Directory:**
   * Choose an output pixel size between `5 m` and `30 m` (resolutions `< 30 m` automatically apply bilinear resampling).
   * Select the output folder and optionally check **Also export VD (Vegetation Density) and SSI (Scaled Shadow Index)**.
5. Click **Run FCD Processing** (**Proses FCD Sekarang**).

---

## Methodology & Equations

1. **Advance Vegetation Index (AVI):**
   $$\text{AVI} = \left[ (B_5 + 1) \times (65536 - B_4) \times (B_5 - B_4) \right]^{1/3}, \quad (B_5 - B_4 > 0)$$
2. **Bare Soil Index (BSI):**
   $$\text{BSI} = \left( \frac{(B_6 + B_4) - (B_5 + B_2)}{(B_6 + B_4) + (B_5 + B_2)} \right) \times 100 + 100$$
3. **Shadow Index (SI) & Advanced Shadow Index (ASI):**
   $$\text{SI} = \left[ (65536 - B_2)(65536 - B_3)(65536 - B_4) \right]^{1/3}$$
   Pixels exceeding the Thermal Index (`TI`) threshold are masked (`ASI = 0`) to separate cool forest canopy shadows from hot bare/non-forest surfaces.
4. **Vegetation Density (VD) & Scaled Shadow Index (SSI):**
   `AVI` and `BSI` are normalized (`2nd–98th` percentile to `0–100%`) and synthesized via **Principal Component Analysis (PCA)** (`PC1`) to derive **VD**, while `ASI` is normalized (`2nd–98th` percentile) to **SSI**.
5. **Forest Canopy Density (FCD):**
   $$\text{FCD} = \sqrt{\text{VD} \times \text{SSI} + 1} - 1 \quad (0\text{--}100\%)$$

---

## Output Files & Default Symbology

Output GeoTIFFs are automatically loaded into the QGIS Layers panel using standardized filenames:
* `FCD_<AOI>_<ENGINE>_<TOPO>_<RES>m_<ENDDATE>.tif`
* `VD_<AOI>_<ENGINE>_<TOPO>_<RES>m_<ENDDATE>.tif` *(optional)*
* `SSI_<AOI>_<ENGINE>_<TOPO>_<RES>m_<ENDDATE>.tif` *(optional)*

The primary `FCD` layer is automatically rendered with a 5-class pseudo-color ramp:
* **0%:** Non-Forest / Open Land (`#d7191c`)
* **20%:** Very Sparse Canopy (`#fdae61`)
* **40%:** Sparse Canopy (`#ffffbf`)
* **60%:** Moderate Canopy (`#a6d96a`)
* **85–100%:** Dense Canopy (`#1a9641`)

---

## References

* Rikimaru, A., Roy, P. S., & Miyatake, S. (2002). Tropical forest cover density mapping. *Tropical Ecology*, 43(1), 39–47.
* Tan, B., Masek, J. G., Wolfe, R., Gao, F., Huang, C., Vermote, E. F., Sexton, J. O., & Ederer, G. (2013). Improved forest change detection with terrain illumination corrected Landsat images. *Remote Sensing of Environment*, 136, 469–483.

---

## Author & License

* **Author:** Muhammad Parif (`payip28muhammad@apps.ipb.ac.id`)
* **Repository:** [https://github.com/muhammad-parif/FCD-Auto-Mapper](https://github.com/muhammad-parif/FCD-Auto-Mapper)
* **License:** GNU General Public License v2.0 ([GPL-2.0](LICENSE))
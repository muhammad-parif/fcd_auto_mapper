================================================================================

FOREST CANOPY DENSITY AUTO MAPPER (fcd_auto_mapper)

================================================================================

Version  : 0.0.1

QGIS     : 3.22 - 4.9.9 (Qt5 & Qt6 Supported)

License  : GNU General Public License v2.0 (GPL-2.0)

Author   : Muhammad Parif (payip28muhammad@apps.ipb.ac.id)

Repo     : https://github.com/muhammad-parif/FCD-Auto-Mapper



--------------------------------------------------------------------------------

1. OVERVIEW

--------------------------------------------------------------------------------

Forest Canopy Density Auto Mapper is a bilingual (English / Bahasa Indonesia)

QGIS plugin for automated Forest Canopy Density (FCD, 0-100%) mapping from

Landsat 8/9 Collection 2 Level-2 imagery. Built upon the biophysical FCD model

of Rikimaru et al. (2002) and the Empirical Rotation Model topographic

correction of Tan et al. (2013), it integrates three flexible processing

backends so users can run analyses with or without a Google Earth Engine account

or internet connection.



--------------------------------------------------------------------------------

2. KEY FEATURES

--------------------------------------------------------------------------------

* Three Processing Engines:

  1. Planetary Computer Cloud (No Login):

     Streams Cloud-Optimized GeoTIFFs (COG) of Landsat 8/9 C2 L2 and Copernicus

     DEM (cop-dem-glo-30) directly from the Microsoft Planetary Computer STAC

     API without requiring an account, API key, or Project ID.

  2. Google Earth Engine (Cloud Account):

     Cloud-scale compositing and computation using your Google Cloud Project ID

     with automatic NASADEM topographic correction and automatic fallback export

     to Google Drive for very large Areas of Interest (AOI).

  3. Local Raster (Offline):

     100% offline processing using local Landsat 8/9 GeoTIFF bands (B2-B6,

     optional ST_B10, QA_PIXEL, and DEM).



* Interactive Concept & Index Curves Tab:

  Built-in bilingual SVG reference charts illustrating the spectral and thermal

  response curves of VI (AVI), BI (BSI), SI / ASI, and TI.



* Flexible AOI Definition:

  Define your study area from an existing Polygon Vector Layer, the current Map

  Canvas Extent, or by Drawing a Polygon Directly on the Map Canvas.



* Terrain-Aware Topographic Correction:

  Optional Empirical Rotation Model (Tan et al., 2013) calibrated on vegetated

  slopes (NDVI > 0.4, slope > 5 deg) to eliminate terrain shadow bias in

  mountainous forests.



* Sub-30 m Spatial Resampling & Auto-Symbology:

  Supports output spatial resolutions down to 5 m via pre-composite bilinear

  resampling and automatically styles the resulting FCD raster into a 5-class

  canopy density color ramp (0-100%).



--------------------------------------------------------------------------------

3. INSTALLATION

--------------------------------------------------------------------------------

Method 1: From QGIS Plugin Repository

1. Open QGIS (3.22 or newer, including Qt6 builds).

2. Go to Plugins -> Manage and Install Plugins... -> All.

3. Search for "Forest Canopy Density Auto Mapper".

4. Click "Install Plugin".



Method 2: From ZIP Release (GitHub)

1. Download fcd_auto_mapper.zip from:

   https://github.com/muhammad-parif/FCD-Auto-Mapper/releases

2. In QGIS, open Plugins -> Manage and Install Plugins... -> Install from ZIP.

3. Select fcd_auto_mapper.zip and click "Install Plugin".



--------------------------------------------------------------------------------

4. USER GUIDE

--------------------------------------------------------------------------------

STEP 1: Explore Model Concepts (Tab 1)

1. Click the Forest Canopy Density Auto Mapper icon on the QGIS toolbar (or

   via Plugins -> Forest Canopy Density Auto Mapper).

2. Switch the interface language at the top-right between English and Bahasa

   Indonesia.

3. Review Tab 1 ("1. Concept and Index Curves") to inspect the theoretical

   response curves of the four biophysical indices before clicking "Proceed to

   Data Processing ->".



STEP 2: Choose Processing Engine & Setup (Tab 2)

* Option A: Planetary Computer Cloud (No Login - Quickest Start)

  1. Select "Planetary Computer Cloud (No Login)".

  2. No credentials or Project ID are required; the plugin automatically

     queries cloud-filtered Landsat 8/9 scenes and Copernicus GLO-30 DEM tiles

     via STAC.



* Option B: Google Earth Engine (Cloud Account)

  1. Select "Google Earth Engine (Cloud Account)".

  2. Automatic earthengine-api Setup: If earthengine-api is not yet installed

     in your QGIS Python environment, the plugin will prompt you to install it

     automatically with one click (no QGIS restart required).

  3. Finding Your GEE Cloud Project ID:

     - Open the Google Earth Engine Code Editor:

       https://code.earthengine.google.com/

       (or click the "Get Project ID" button inside the plugin).

     - Copy your registered Google Cloud Project ID shown in the top-right

       corner of the Code Editor header.

     - Paste the ID into the "GEE Cloud Project ID" field (saved automatically

       for future sessions) and complete the browser authentication prompt on

       first run.



* Option C: Local Raster (100% Offline)

  1. Select "Local Raster (Offline / No Internet)".

  2. Assign local GeoTIFF files or loaded QGIS raster layers for Blue (B2),

     Green (B3), Red (B4), NIR (B5), and SWIR1 (B6), plus optional Thermal

     (ST_B10), QA_PIXEL, and DEM rasters.



STEP 3: Configure AOI, Filters, Terrain & Resolution

1. Area of Interest (AOI):

   - Polygon Layer: Select any polygon vector layer in your QGIS project.

   - Map Canvas Extent: Uses the current visible map extent.

   - Draw Polygon on Canvas: Click "Draw on Canvas...", left-click vertices

     directly on the map, and right-click to finish (Esc to cancel).

2. Satellite Filter & Thermal Index (TI):

   - Set the Date Range and Max Cloud Cover (%) threshold.

   - Keep "Auto from Thermal Band" (default) or supply a custom GEE Asset /

     local LST raster for the Advanced Shadow Index (ASI) thermal threshold (C).

3. Topographic Characteristics:

   - Choose "Mountainous / Sloped Terrain" to apply the Empirical Rotation

     Model (Tan et al., 2013), or "Flat / Gentle Terrain" for faster

     processing without slope illumination correction.

4. Spatial Resolution & Output Directory:

   - Choose an output pixel size between 5 m and 30 m (resolutions < 30 m

     automatically apply bilinear resampling).

   - Select the output folder and optionally check "Also export VD (Vegetation

     Density) and SSI (Scaled Shadow Index)".

5. Click "Run FCD Processing" ("Proses FCD Sekarang").



--------------------------------------------------------------------------------

5. METHODOLOGY & EQUATIONS

--------------------------------------------------------------------------------

1. Advance Vegetation Index (AVI):

   AVI = [ (B5 + 1) * (65536 - B4) * (B5 - B4) ]^(1/3)   for (B5 - B4 > 0)



2. Bare Soil Index (BSI):

   BSI = [ ((B6 + B4) - (B5 + B2)) / ((B6 + B4) + (B5 + B2)) ] * 100 + 100



3. Shadow Index (SI) & Advanced Shadow Index (ASI):

   SI  = [ (65536 - B2) * (65536 - B3) * (65536 - B4) ]^(1/3)

   Pixels exceeding the Thermal Index (TI) threshold are masked (ASI = 0) to

   separate cool forest canopy shadows from hot bare/non-forest surfaces.



4. Vegetation Density (VD) & Scaled Shadow Index (SSI):

   AVI and BSI are normalized (2nd-98th percentile to 0-100%) and synthesized

   via Principal Component Analysis (PCA, PC1) to derive VD, while ASI is

   normalized (2nd-98th percentile) to SSI.



5. Forest Canopy Density (FCD):

   FCD = sqrt(VD * SSI + 1) - 1   (clamped to 0-100%)



--------------------------------------------------------------------------------

6. OUTPUT FILES & DEFAULT SYMBOLOGY

--------------------------------------------------------------------------------

Output GeoTIFFs are automatically loaded into the QGIS Layers panel:

* FCD_<AOI>_<ENGINE>_<TOPO>_<RES>m_<ENDDATE>.tif

* VD_<AOI>_<ENGINE>_<TOPO>_<RES>m_<ENDDATE>.tif   (optional)

* SSI_<AOI>_<ENGINE>_<TOPO>_<RES>m_<ENDDATE>.tif  (optional)



Default 5-class pseudo-color ramp for FCD:

* 0%      : Non-Forest / Open Land (#d7191c)

* 20%     : Very Sparse Canopy     (#fdae61)

* 40%     : Sparse Canopy          (#ffffbf)

* 60%     : Moderate Canopy        (#a6d96a)

* 85-100% : Dense Canopy           (#1a9641)



--------------------------------------------------------------------------------

7. REFERENCES

--------------------------------------------------------------------------------

* Rikimaru, A., Roy, P. S., & Miyatake, S. (2002). Tropical forest cover

  density mapping. Tropical Ecology, 43(1), 39-47.

* Tan, B., Masek, J. G., Wolfe, R., Gao, F., Huang, C., Vermote, E. F.,

  Sexton, J. O., & Ederer, G. (2013). Improved forest change detection with

  terrain illumination corrected Landsat images. Remote Sensing of Environment,

  136, 469-483.

================================================================================
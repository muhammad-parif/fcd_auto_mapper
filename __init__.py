# -*- coding: utf-8 -*-
"""
/***************************************************************************
 FCDAutoMapper
                                 A QGIS plugin
 Automated Forest Canopy Density (FCD) mapping using GEE, Planetary Computer, or Local Rasters
                             -------------------
        begin                : 2026-12-12
        copyright            : (C) 2026 by Muhammad Parif
        email                : payip28muhammad@apps.ipb.ac.id
 ***************************************************************************/
"""


def classFactory(iface):
    """Load FCDAutoMapper class from file fcd_auto_mapper.py."""
    from .fcd_auto_mapper import FCDAutoMapper
    return FCDAutoMapper(iface)
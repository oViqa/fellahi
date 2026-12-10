"""FAO-56 style irrigation arithmetic (deterministic tool used by SAQI).

1 mm of water over 1 ha = 10 m3.
"""
from __future__ import annotations


def etc_mm(kc: float, et0_mm: float) -> float:
    """Crop evapotranspiration ETc = Kc x ET0 (mm)."""
    if kc <= 0 or et0_mm < 0:
        raise ValueError("kc must be > 0 and et0 >= 0")
    return round(kc * et0_mm, 4)


def net_deficit_mm(etc_total_mm: float, rain_mm: float, rain_effectiveness: float,
                   soil_water_mm: float) -> float:
    """Net irrigation requirement after effective rain and available soil water (never < 0)."""
    effective_rain = rain_mm * rain_effectiveness
    return round(max(0.0, etc_total_mm - effective_rain - soil_water_mm), 4)


def mm_to_m3(depth_mm: float, area_ha: float) -> float:
    if area_ha <= 0:
        raise ValueError("area must be positive")
    return round(depth_mm * 10.0 * area_ha, 4)


def gross_irrigation_m3(net_deficit_mm_value: float, area_ha: float, efficiency: float) -> float:
    """Gross water to apply = net volume / application efficiency."""
    if not 0 < efficiency <= 1:
        raise ValueError("efficiency must be in (0, 1]")
    return round(mm_to_m3(net_deficit_mm_value, area_ha) / efficiency, 3)


def demand_breakdown(et0_daily: list[float], kc: float, rain_mm: float, rain_effectiveness: float,
                     soil_water_mm: float, area_ha: float, efficiency: float) -> dict:
    et0_total = round(sum(et0_daily), 4)
    etc_total = etc_mm(kc, et0_total)
    deficit = net_deficit_mm(etc_total, rain_mm, rain_effectiveness, soil_water_mm)
    net_m3 = mm_to_m3(deficit, area_ha)
    gross = gross_irrigation_m3(deficit, area_ha, efficiency)
    return {
        "et0_total_mm": et0_total,
        "kc": kc,
        "etc_total_mm": round(etc_total, 3),
        "effective_rain_mm": round(rain_mm * rain_effectiveness, 3),
        "soil_water_mm": soil_water_mm,
        "net_deficit_mm": round(deficit, 3),
        "net_m3": round(net_m3, 3),
        "efficiency": efficiency,
        "gross_m3": gross,
    }

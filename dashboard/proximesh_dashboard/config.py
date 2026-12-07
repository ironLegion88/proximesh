"""Arena geometry shown on the map (demonstration-draft values, millimetres).

The real values come from the registration record at the venue; these are
placeholders so the map is drawable before registration exists.
"""
ARENA = {
    "width_mm": 6000, "height_mm": 4000,
    "anchors": [{"id": "A1", "x_mm": 0, "y_mm": 0},
                {"id": "A2", "x_mm": 6000, "y_mm": 0},
                {"id": "A3", "x_mm": 3000, "y_mm": 4000}],
    # Fixed car route (polyline); ROUTE_1D positions are the along-route s in mm.
    "route": {"id": "R1", "points": [[500, 2000], [5500, 2000]]},
    "zone": {"id": "Z1", "x_min_mm": 2500, "x_max_mm": 3500, "y_min_mm": 1000, "y_max_mm": 3000,
             "s_entry_mm": 2000, "s_exit_mm": 3000, "s_stop_line_mm": 1800},
}

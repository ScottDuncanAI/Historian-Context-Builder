"""Write the made-up Pine Hollow Plant inputs: 500 bare tags and an instrument index.

Run from the repository root: python examples/pine-hollow/make_example.py
Everything here is invented. The output is the same on every run.
"""

import csv
from pathlib import Path

HERE = Path(__file__).parent
SITE = "Pine Hollow Plant"

# Measurements by equipment class: (tag prefix, property, description, units).
# A prefix ending in IC is a control loop and gives PV, SP and OP tags.
KINDS = {
    "Reactor": [
        ("TIC", "temperature", "temperature", "degC"),
        ("TI", "jacket_inlet_temperature", "jacket inlet temperature", "degC"),
        ("TI", "jacket_outlet_temperature", "jacket outlet temperature", "degC"),
        ("PIC", "pressure", "pressure", "barg"),
        ("FIC", "feed_mass_flow", "feed flow", "kg/h"),
        ("LIC", "level", "level", "%"),
    ],
    "Tank": [
        ("LIC", "level", "level", "%"),
        ("TI", "temperature", "temperature", "degC"),
        ("PI", "pressure", "pressure", "barg"),
        ("FIC", "inlet_mass_flow", "inlet flow", "kg/h"),
    ],
    "Column": [
        ("TI", "top_temperature", "top temperature", "degC"),
        ("TIC", "bottom_temperature", "bottom temperature", "degC"),
        ("PIC", "top_pressure", "top pressure", "barg"),
        ("PI", "bottom_pressure", "bottom pressure", "barg"),
        ("FIC", "reflux_mass_flow", "reflux flow", "kg/h"),
        ("LIC", "bottom_level", "bottom level", "%"),
    ],
    "Exchanger": [
        ("TIC", "outlet_temperature", "outlet temperature", "degC"),
        ("TI", "inlet_temperature", "inlet temperature", "degC"),
        ("PI", "inlet_pressure", "inlet pressure", "barg"),
        ("FI", "mass_flow", "flow", "kg/h"),
    ],
    "Pump": [
        ("PI", "suction_pressure", "suction pressure", "barg"),
        ("PI", "discharge_pressure", "discharge pressure", "barg"),
        ("FI", "mass_flow", "flow", "kg/h"),
        ("II", "motor_current", "motor current", "A"),
        ("TI", "bearing_temperature", "bearing temperature", "degC"),
    ],
    "Dryer": [
        ("TIC", "inlet_air_temperature", "inlet air temperature", "degC"),
        ("TI", "exhaust_temperature", "exhaust temperature", "degC"),
        ("PI", "pressure", "pressure", "barg"),
        ("AI", "product_moisture", "product moisture", "%"),
    ],
    "Boiler": [
        ("PIC", "steam_pressure", "steam pressure", "barg"),
        ("LIC", "drum_level", "drum level", "%"),
        ("FIC", "fuel_mass_flow", "fuel flow", "kg/h"),
        ("FI", "steam_mass_flow", "steam flow", "kg/h"),
        ("TI", "stack_temperature", "stack temperature", "degC"),
        ("AI", "stack_oxygen", "stack oxygen", "%"),
    ],
    "CoolingTower": [
        ("LIC", "basin_level", "basin level", "%"),
        ("TI", "supply_temperature", "supply temperature", "degC"),
        ("TI", "return_temperature", "return temperature", "degC"),
        ("AI", "conductivity", "conductivity", "uS/cm"),
    ],
    "Basin": [
        ("LIC", "level", "level", "%"),
        ("AI", "ph", "pH", "pH"),
        ("FI", "outlet_mass_flow", "outlet flow", "kg/h"),
    ],
}

# Area, unit, unit number, equipment: (id letter, class, service name).
PLANT = [
    ("Feed Prep", "Feed Storage", 100, "T Tank Feed tank A;T Tank Feed tank B;P Pump Feed pump A;P Pump Feed pump B;E Exchanger Feed heater"),
    ("Feed Prep", "Feed Blending", 150, "T Tank Blend tank;T Tank Additive tank;P Pump Blend pump;P Pump Additive pump"),
    ("Reaction", "Reactor Train 1", 200, "R Reactor Reactor;E Exchanger Feed preheater;T Tank Quench tank;P Pump Product pump A;P Pump Product pump B"),
    ("Reaction", "Reactor Train 2", 250, "R Reactor Reactor;E Exchanger Feed preheater;T Tank Quench tank;P Pump Product pump A;P Pump Product pump B"),
    ("Distillation", "Light Ends", 300, "C Column Column;E Exchanger Condenser;E Exchanger Reboiler;T Tank Reflux drum;P Pump Reflux pump A;P Pump Reflux pump B"),
    ("Distillation", "Product Column", 350, "C Column Column;E Exchanger Condenser;E Exchanger Reboiler;T Tank Reflux drum;P Pump Reflux pump A;P Pump Reflux pump B"),
    ("Product Drying", "Dryer Line 1", 400, "D Dryer Dryer;E Exchanger Air heater;P Pump Slurry pump A;P Pump Slurry pump B;T Tank Slurry tank"),
    ("Product Drying", "Dryer Line 2", 450, "D Dryer Dryer;E Exchanger Air heater;P Pump Slurry pump A;P Pump Slurry pump B;T Tank Slurry tank"),
    ("Tank Farm", "Raw Materials", 500, "T Tank Tank A;T Tank Tank B;T Tank Tank C;P Pump Transfer pump A;P Pump Transfer pump B"),
    ("Tank Farm", "Finished Product", 550, "T Tank Tank A;T Tank Tank B;T Tank Tank C;P Pump Loading pump A;P Pump Loading pump B"),
    ("Boiler House", "Boiler 1", 600, "B Boiler Boiler;P Pump Feedwater pump A;P Pump Feedwater pump B;E Exchanger Economizer"),
    ("Boiler House", "Boiler 2", 650, "B Boiler Boiler;P Pump Feedwater pump A;P Pump Feedwater pump B;E Exchanger Economizer"),
    ("Cooling Water", "Cooling Tower 1", 700, "CT CoolingTower Tower;P Pump Supply pump A;P Pump Supply pump B;T Tank Chemical tank"),
    ("Cooling Water", "Cooling Tower 2", 750, "CT CoolingTower Tower;P Pump Supply pump A;P Pump Supply pump B;T Tank Chemical tank"),
    ("Wastewater", "Equalization", 800, "BA Basin Basin;P Pump Lift pump A;P Pump Lift pump B;T Tank Caustic tank"),
    ("Wastewater", "Treatment", 850, "BA Basin Clarifier;P Pump Sludge pump;P Pump Effluent pump;T Tank Polymer tank"),
]


def rows():
    for area, unit, base, text in PLANT:
        number, seen = base, {}
        for item in text.split(";"):
            letter, kind, service = item.split(" ", 2)
            seen[letter] = seen.get(letter, 0) + 1
            asset = f"{letter}-{base + seen[letter]}"
            for prefix, prop, words, units in KINDS[kind]:
                number += 1
                stem = f"{prefix}-{number}"
                shared = {
                    "area": area,
                    "unit": unit,
                    "asset": asset,
                    "asset_class": kind,
                    "property": prop,
                    "evidence": f"Instrument index, {stem}",
                }
                name = f"{service} {words}"
                if not prefix.endswith("IC"):
                    yield shared | {"tag": stem, "units": units, "role": "IND", "description": name}
                    continue
                for role, tail, u in (
                    ("PV", "", units),
                    ("SP", " setpoint", units),
                    ("OP", " controller output", "%"),
                ):
                    yield shared | {"tag": f"{stem}.{role}", "units": u, "role": role, "description": name + tail}


def write(path, keys, data):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(data)


if __name__ == "__main__":
    index = list(rows())
    # The historian export knows the tag and its units, in alphabetical order. Nothing else.
    write(HERE / "tags.csv", ["tag", "units"], sorted(index, key=lambda r: r["tag"]))
    write(
        HERE / "instrument_index.csv",
        ["tag", "area", "unit", "asset", "asset_class", "property", "role", "description", "evidence"],
        index,
    )
    print(len(index), "tags")

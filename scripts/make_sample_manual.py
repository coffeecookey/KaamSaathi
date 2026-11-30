#!/usr/bin/env python3
# Generates the synthetic sample AC manual committed at
# data/manuals/demo/split_ac_service_manual.pdf, used to build the shipped
# company_demo index (UC-14/19). No real manufacturer manual was available
# for this build, so this is written content covering the same shape a
# real split-AC service manual has (safety, troubleshooting, maintenance).
from pathlib import Path

import fitz

OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "manuals" / "demo" / "split_ac_service_manual.pdf"

_PAGES = [
    # 1 Introduction
    "KaamSaathi Split AC Service Manual\nModel: AR18TY3QBUA\n\n"
    "This manual covers installation, maintenance and troubleshooting of the "
    "split air conditioner: indoor unit, outdoor unit, inverter compressor, "
    "refrigerant circuit, evaporator and condenser coils. Read the safety "
    "precautions before servicing this air conditioner.",
    # 2 Safety Precautions
    "Safety Precautions\n\n"
    "Before servicing the outdoor unit capacitor, switch off the mains and "
    "lock out the breaker. Wait at least 10 minutes for the capacitor to "
    "fully discharge before touching any terminal. Only a trained technician "
    "should test or replace the capacitor, or handle refrigerant gas.",
    # 3 Installation
    "Installation\n\n"
    "Mount the indoor unit on a solid wall at least 2.5 metres from the "
    "floor. Mount the outdoor unit on a level base with free airflow on all "
    "sides. Connect the refrigerant piping and run a vacuum test before "
    "charging the system.",
    # 4 Troubleshooting / E1
    "Troubleshooting\n\n"
    "E1: Power supply voltage fault. Check the incoming mains voltage and "
    "the wiring between the outdoor unit and the indoor unit. Tighten any "
    "loose terminal before restarting the unit.",
    # 5 E4
    "E4: Indoor coil temperature sensor fault. Check the connection of the "
    "indoor coil temperature sensor on the PCB connector CN7. Clean the "
    "sensor and reseat the connector, then restart the unit.",
    # 6 E4 continued
    "If the E4 fault returns after cleaning the sensor, replace the indoor "
    "coil temperature sensor assembly, since a damaged sensor cannot be "
    "repaired by cleaning alone.",
    # 7 F0
    "F0: Refrigerant leak detected. Check all flare joints and the service "
    "valves for oil residue, which indicates a refrigerant leak. Repair the "
    "joint and recharge the refrigerant to the nameplate quantity.",
    # 8 Maintenance / drain
    "Maintenance\n\n"
    "If water drips from the indoor unit, clear the condensate drain line "
    "and check the drain pan for blockage. Clean the pan with a soft brush "
    "and flush the drain line with water to restore free flow.",
    # 9 Maintenance / filter
    "Clean the air filter every two weeks with a soft brush or warm water "
    "to maintain cooling performance and protect the evaporator coil from "
    "dust build-up.",
    # 10 Specifications
    "Specifications\n\n"
    "Cooling capacity: 1.5 ton (18000 BTU). Refrigerant: R32. Power supply: "
    "230V, 50Hz. Indoor unit sound level: 38 dB(A) at low fan speed.",
]
_TOC = [
    [1, "Introduction", 1], [1, "Safety Precautions", 2], [1, "Installation", 3],
    [1, "Troubleshooting", 4], [2, "E1: Power Supply Voltage Fault", 4],
    [2, "E4: Indoor Coil Sensor Fault", 5], [2, "F0: Refrigerant Leak Detection", 7],
    [1, "Maintenance", 8], [1, "Specifications", 10],
]


def build() -> bytes:
    doc = fitz.open()
    for text in _PAGES:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    doc.set_toc(_TOC)
    doc.set_metadata({"title": "KaamSaathi Split AC Service Manual"})
    return doc.tobytes()


if __name__ == "__main__":
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_bytes(build())
    print(f"wrote {OUT_PATH}")

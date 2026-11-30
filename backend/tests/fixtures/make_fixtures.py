# Generates the 3 committed test-fixture PDFs with PyMuPDF (UC-14 tests):
# tiny_manual.pdf (3 text pages with E4/E1), scanned.pdf (image-only pages),
# corrupt.pdf (a truncated file). Run manually when the fixtures need to
# change: `python backend/tests/fixtures/make_fixtures.py`.
from pathlib import Path

import fitz

OUT_DIR = Path(__file__).parent

_PAGES = [
    "Split AC Service Manual\n\n"
    "This manual covers installation, maintenance and troubleshooting of the "
    "split air conditioner: indoor unit, outdoor unit, compressor and "
    "refrigerant circuit. Read all safety warnings before servicing.",
    "Troubleshooting\n\n"
    "E4: Indoor coil sensor fault. Check the connection of the indoor coil "
    "temperature sensor on the PCB (CN7). Replace the sensor if resistance "
    "is out of range.",
    "Maintenance\n\n"
    "E1: Power supply voltage fault. Check the incoming voltage and wiring "
    "before restarting the unit.\n\n"
    "Clean the air filter every two weeks to maintain cooling performance "
    "and protect the evaporator coil.",
]
_TOC = [[1, "Introduction", 1], [1, "Troubleshooting", 2], [1, "Maintenance", 3]]


def make_tiny_manual() -> bytes:
    doc = fitz.open()
    for text in _PAGES:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    doc.set_toc(_TOC)
    return doc.tobytes()


def make_scanned() -> bytes:
    """Two pages with a drawn rectangle but no extractable text, standing
    in for a scanned (image-only) PDF without needing a real scanned image."""
    doc = fitz.open()
    for _ in range(2):
        page = doc.new_page()
        page.draw_rect(fitz.Rect(50, 50, 400, 600))
    return doc.tobytes()


def main() -> None:
    (OUT_DIR / "tiny_manual.pdf").write_bytes(make_tiny_manual())
    (OUT_DIR / "scanned.pdf").write_bytes(make_scanned())
    (OUT_DIR / "corrupt.pdf").write_bytes(make_tiny_manual()[:2000])
    print("wrote tiny_manual.pdf, scanned.pdf, corrupt.pdf")


if __name__ == "__main__":
    main()

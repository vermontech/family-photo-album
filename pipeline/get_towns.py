"""Fetch the town list for place names: GeoNames (https://www.geonames.org), CC BY 4.0. Only the list comes down; no photo or point goes out."""
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402

FOLDER = settings.WORK / "geonames"
FOLDER.mkdir(parents=True, exist_ok=True)
for name in ("cities500.zip", "admin1CodesASCII.txt", "countryInfo.txt"):
    part = FOLDER / f"{name}.part"
    urllib.request.urlretrieve(f"https://download.geonames.org/export/dump/{name}", part)
    part.replace(FOLDER / name)
    print(f"{name}: {(FOLDER / name).stat().st_size:,} bytes")

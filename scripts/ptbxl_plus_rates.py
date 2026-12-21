"""Regenerate src/aetioecg/ptbxl_rates.csv: each PTB-XL record's ventricular rate (bpm) from PTB-XL+.

PTB-XL+ 1.0.1 (CC BY 4.0) holds GE 12SL features for every PTB-XL record; this keeps only `HR_Ventr_Global`.
Streams the 89 MB feature file from PhysioNet; run with `uv run python scripts/ptbxl_plus_rates.py`.
"""

import csv
import io
from pathlib import Path
from urllib.request import urlopen

URL = "https://physionet.org/files/ptb-xl-plus/1.0.1/features/12sl_features.csv"
OUT = Path(__file__).parent.parent / "src" / "aetioecg" / "ptbxl_rates.csv"

with urlopen(URL, timeout=600) as response:
    rows = csv.DictReader(io.TextIOWrapper(response, encoding="utf-8"))
    rates = sorted((int(float(r["ecg_id"])), round(float(r["HR_Ventr_Global"]))) for r in rows if r["HR_Ventr_Global"])
OUT.write_text("ecg_id,heart_rate\n" + "".join(f"{i},{hr}\n" for i, hr in rates))
print(f"wrote {len(rates)} rates to {OUT}")

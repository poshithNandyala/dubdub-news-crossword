"""Read the historical board inputs for the optional headless browser check."""
from zipfile import ZipFile
from pathlib import Path
import json
import re
with ZipFile(Path(__file__).resolve().parents[1]/'study/v2-record.zip') as files:
    games=[json.loads(files.read(name)) for name in files.namelist()
           if re.search(r'/days/[0-9-]+/[a-f0-9]{20}\.json$',name)]
assert len(games)==19
print(json.dumps({g['puzzle_id']:g for g in games}))


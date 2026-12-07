"""Write tests/characterization/golden.json from the current code. Run once, before any move."""

import json
import pathlib
import tempfile

from tests.characterization.scenarios import capture

OUT = pathlib.Path(__file__).with_name("golden.json")

with tempfile.TemporaryDirectory() as tmp:
    data = capture(pathlib.Path(tmp))
OUT.write_text(
    json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
)

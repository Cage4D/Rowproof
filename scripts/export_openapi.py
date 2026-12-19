"""Write docs/openapi.json, the contract the web client generates its types from."""

from pathlib import Path

from rowproof.main import openapi_json

target = Path(__file__).resolve().parents[1] / "docs" / "openapi.json"
target.write_text(openapi_json(), "utf-8")
print(f"wrote {target}")

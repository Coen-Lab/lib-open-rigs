"""Generates the lab rig model's schema and C# classes (`uv run regenerate-lab-rig`).

Writes `schemas/lab_rig.json` from `open_rigs.rigs.lab_rig.LabRig` and runs Bonsai.Sgen on it into
`src/OpenRigs.Devices/Rigs/LabRig.Generated.cs`, namespace `OpenRigs.Devices.Rigs`: every lab
workflow reads its rig.yml with these classes, so no workflow generates or keeps its own.
"""

import json
import re
import subprocess
import tempfile
from pathlib import Path

import pydantic

from open_rigs.rigs.lab_rig import LabRig

SCHEMA_FILE = Path("src/open_rigs/schemas/lab_rig.json")
OUTPUT_DIR = Path("src/OpenRigs.Devices/Rigs")
OUTPUT_NAME = "LabRig.Generated.cs"
CSHARP_NAMESPACE = "OpenRigs.Devices.Rigs"
HOLDER = "SgenRigCameraHolder"
CAMERA_KINDS = ("SpinnakerCamera", "PylonCamera")


def build_schema() -> dict:
    """The lab rig model's schema, as the generated C# reads rig.yml."""
    schema = pydantic.RootModel[LabRig].model_json_schema(
        by_alias=True, mode="serialization", union_format="primitive_type_array"
    )
    # Every camera entry states its kind (M7): the default the serialization schema shows is not one a rig.yml may lean on.
    for kind in CAMERA_KINDS:
        required = schema["$defs"][kind].setdefault("required", [])
        if "discriminatorType" not in required:
            required.append("discriminatorType")
    return schema


def without_class(code: str, name: str) -> str:
    """The generated C# with class `name`, and every Process overload and TypeMapping naming it, cut out."""
    code = re.sub(r"\n\n    \[System\.CodeDom\.Compiler\.GeneratedCodeAttribute[^\n]*\n(?:    \[[^\n]*\n)*"
                  rf"    public partial class {name}\n    \{{\n.*?\n    \}}\n", "\n", code, count=1, flags=re.S)
    code = re.sub(rf"        public System\.IObservable<string> Process\(System\.IObservable<{name}> source\)\n"
                  rf"        \{{\n            return Process<{name}>\(source\);\n        \}}\n\n", "", code)
    code = re.sub(rf"    \[System\.Xml\.Serialization\.XmlIncludeAttribute\(typeof\(Bonsai\.Expressions\.TypeMapping<{name}>\)\)\]\n",
                  "", code)
    if name in code:
        raise SystemExit(f"{OUTPUT_NAME} still names {name}: Bonsai.Sgen's output changed shape; update without_class")
    return code


def main() -> None:
    """Writes the schema and generates the C# classes. Run from the repository root."""
    schema = build_schema()
    SCHEMA_FILE.write_text(json.dumps(schema, indent=2))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # Bonsai.Sgen 0.9 makes a discriminated union a base class only where a property refers to it, and LabRig.camera
    # refers to RigCamera through a dictionary's values: a holder class's property refers to it for Sgen, then is cut out.
    holder = {"type": "object", "properties": {"camera": {"$ref": "#/$defs/RigCamera"}}}
    with tempfile.TemporaryDirectory() as tmp:
        given = Path(tmp) / SCHEMA_FILE.name
        given.write_text(json.dumps({**schema, "$defs": {**schema["$defs"], HOLDER: holder}}, indent=2))
        subprocess.run(
            [
                "dotnet", "bonsai.sgen", str(given),
                "--namespace", CSHARP_NAMESPACE,
                "--output", str(OUTPUT_DIR),
                "--name", OUTPUT_NAME,
                "--serializer", "json",
                "--serializer", "yaml",
            ],
            check=True,
        )
    output = OUTPUT_DIR / OUTPUT_NAME
    with open(output, encoding="utf-8", newline="") as f:
        code = f.read()
    with open(output, "w", encoding="utf-8", newline="") as f:
        f.write(without_class(code, HOLDER))


if __name__ == "__main__":
    main()

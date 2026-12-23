"""
scripts/generate_openapi_types.py

Generates clean TypeScript type declarations in frontend/src/types/api.ts
from backend FastAPI application OpenAPI schema.
"""

import json
import sys
from pathlib import Path

# Ensure backend on sys.path
backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from app.main import app

TYPE_MAPPING = {
    "string": "string",
    "integer": "number",
    "number": "number",
    "boolean": "boolean",
    "null": "null",
    "array": "unknown[]",
    "object": "Record<string, unknown>",
}


def python_type_to_ts(schema: dict, openapi_schemas: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1].replace("-", "")

    if "anyOf" in schema:
        types = [python_type_to_ts(s, openapi_schemas) for s in schema["anyOf"]]
        return " | ".join(types)

    if "const" in schema:
        return json.dumps(schema["const"])
    t = schema.get("type")
    if t == "null":
        return "null"
    if t == "array":
        items = schema.get("items", {})
        item_ts = python_type_to_ts(items, openapi_schemas)
        return f"({item_ts})[]" if " | " in item_ts else f"{item_ts}[]"
    elif t == "object" and isinstance(schema.get("additionalProperties"), dict):
        value = python_type_to_ts(schema["additionalProperties"], openapi_schemas)
        names = schema.get("propertyNames", {})
        if names:
            return f"Partial<Record<{python_type_to_ts(names, openapi_schemas)}, {value}>>"
        return f"Record<string, {value}>"
    elif t in TYPE_MAPPING:
        if t == "string" and "enum" in schema:
            return " | ".join(f'"{e}"' for e in schema["enum"])
        return TYPE_MAPPING[t]
    elif "enum" in schema:
        return " | ".join(f'"{e}"' for e in schema["enum"])
    return "unknown"


def generate_ts():
    openapi = app.openapi()
    schemas = openapi.get("components", {}).get("schemas", {})

    lines = [
        "/**",
        " * Auto-generated Recruit Lens API TypeScript Definitions",
        " * Generated from FastAPI OpenAPI schema.",
        " */",
        "",
    ]

    for name, s in sorted(schemas.items()):
        if "enum" in s:
            lines.append(f"export type {name} = {python_type_to_ts(s, schemas)};\n")
            continue
        name = name.replace("-", "")
        props = s.get("properties", {})
        # The API always sends every field, so only what we send can leave some out.
        is_input = name.endswith(("Request", "Create", "Edit", "Update"))
        required = set(s.get("required", [])) if is_input else set(props)
        desc = s.get("description", "")

        if desc:
            lines.append(f"/** {desc} */")
        lines.append(f"export interface {name} {{")
        for p_name, p_schema in props.items():
            is_req = p_name in required
            ts_type = python_type_to_ts(p_schema, schemas)
            prop_desc = p_schema.get("description")
            if prop_desc:
                lines.append(f"  /** {prop_desc} */")
            lines.append(f"  {p_name}{'' if is_req else '?'}: {ts_type};")
        lines.append("}\n")

    out_file = Path(__file__).resolve().parent.parent / "frontend" / "src" / "types" / "api.ts"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Generated {len(schemas)} schemas into {out_file}")


if __name__ == "__main__":
    generate_ts()

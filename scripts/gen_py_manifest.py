"""Genera py_manifest.json con hashes SHA-256 reales de los módulos backend Python permitidos."""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from utils.py_hotupdate import ALLOWED_FILES

VERSION_FILE = os.path.join(ROOT, "version.json")
OUT_FILE = os.path.join(ROOT, "py_manifest.json")


def main():
    with open(VERSION_FILE, "r", encoding="utf-8") as f:
        ver_data = json.load(f)
    py_version = str(ver_data.get("version") or "2.2.0").strip()
    min_exe = str(ver_data.get("version") or "2.2.0").strip()
    if "--py-version" in sys.argv:
        i = sys.argv.index("--py-version")
        if i + 1 < len(sys.argv):
            py_version = sys.argv[i + 1].strip()
    if "--min-exe" in sys.argv:
        i = sys.argv.index("--min-exe")
        if i + 1 < len(sys.argv):
            min_exe = sys.argv[i + 1].strip()

    files = {}
    for rel in sorted(ALLOWED_FILES.keys()):
        full = os.path.join(ROOT, rel)
        if not os.path.isfile(full):
            raise FileNotFoundError(f"Falta archivo backend permitido: {rel}")
        with open(full, "rb") as f:
            data = f.read()
        files[rel] = {
            "sha256": hashlib.sha256(data).hexdigest().lower(),
            "size": len(data),
        }

    manifest = {
        "py_version": py_version,
        "min_exe_version": min_exe,
        "files": files,
    }
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"py_manifest.json generado ({len(files)} archivos, py_version={py_version}, min_exe={min_exe})")


if __name__ == "__main__":
    main()

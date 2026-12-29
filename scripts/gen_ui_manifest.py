"""Genera ui_manifest.json con hashes SHA-256 reales de ui/*.html, *.css, *.js."""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(ROOT, "ui")
VERSION_FILE = os.path.join(ROOT, "version.json")
OUT_FILE = os.path.join(ROOT, "ui_manifest.json")


def main():
    with open(VERSION_FILE, "r", encoding="utf-8") as f:
        ver_data = json.load(f)
    version = str(ver_data.get("version") or "2.1.0").strip()
    min_exe = str(ver_data.get("min_exe_version") or "2.1.0").strip()
    if "--ui-version" in sys.argv:
        i = sys.argv.index("--ui-version")
        if i + 1 < len(sys.argv):
            version = sys.argv[i + 1].strip()
    if "--min-exe" in sys.argv:
        i = sys.argv.index("--min-exe")
        if i + 1 < len(sys.argv):
            min_exe = sys.argv[i + 1].strip()

    files = {}
    for name in sorted(os.listdir(UI_DIR)):
        if not name.endswith((".html", ".css", ".js")):
            continue
        full = os.path.join(UI_DIR, name)
        if not os.path.isfile(full):
            continue
        with open(full, "rb") as f:
            data = f.read()
        files[f"ui/{name}"] = {
            "sha256": hashlib.sha256(data).hexdigest().lower(),
            "size": len(data),
        }

    manifest = {
        "ui_version": version,
        "min_exe_version": min_exe,
        "files": files,
    }
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"ui_manifest.json generado ({len(files)} archivos, ui_version={version}, min_exe={min_exe})")


if __name__ == "__main__":
    main()

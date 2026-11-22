"""Build the complete runtime ZIP and its separate compatibility asset."""
import argparse
import json
from pathlib import Path
import subprocess
import zipfile


def tracked(root):
    output = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"])
    return [name.decode("utf-8") for name in output.split(b"\0") if name]


def build(root, version, output):
    if not version or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_" for c in version):
        raise ValueError("Version must be a tag containing only letters, numbers, dots, dashes or underscores")
    compat = json.loads((root / "compat.json").read_text(encoding="utf-8"))
    for key in ("dataVersion", "scriptVersion"):
        if type(compat.get(key)) is not int or compat[key] <= 0:
            raise ValueError(f"{key} must be a positive integer")
    if not (root / "Scripts/.git").exists():
        raise ValueError("Initialize submodules first: git submodule update --init --recursive")
    files = {name: root / name for name in tracked(root)
             if name.startswith(("Data/", "Campaigns/")) or name == "about.png"}
    files.update({"Scripts/" + name: root / "Scripts" / name
                  for name in tracked(root / "Scripts")})
    required = ["about.png", "Scripts/Settings.js", "Scripts/random.js", "Scripts/multiplayer.js",
                "Scripts/mapeditor.js", "Scripts/Common/Classes.js", "Scripts/Common/OpenFodder.js"]
    if any(name not in files for name in required):
        raise ValueError("The checkout is missing required runtime resources")
    if not any(name.startswith("Campaigns/") and name.endswith(".ofc") for name in files):
        raise ValueError("No campaigns found")
    if not any(name.startswith("Data/") and name.count("/") == 2 and name.lower().endswith(".blk") for name in files):
        raise ValueError("No demo tilesets found")
    # Generate all records from the one authoritative compatibility asset.
    record = dict(owner="OpenFodder", repo="data", tagName=version, **compat)
    records = {"installed.json": record,
               "Data/installed.json": dict(record, scriptVersion=0),
               "Scripts/installed.json": dict(record, repo="scripts", dataVersion=0),
               "Data/compat.json": dict(dataVersion=compat["dataVersion"], scriptVersion=0),
               "Scripts/compat.json": dict(dataVersion=0, scriptVersion=compat["scriptVersion"])}
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"OpenFodder-data-{version}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
        # Supply an empty save directory for manual extraction, never save files.
        package.writestr("Saves/", "")
        for name, path in sorted(files.items()):
            if name not in records:
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"Unsupported runtime entry: {name}")
                package.write(path, name)
        for name, contents in records.items():
            package.writestr(name, json.dumps(contents, indent=2) + "\n")
    with zipfile.ZipFile(archive) as package:
        bad = package.testzip()
        if bad:
            raise ValueError(f"Corrupt ZIP member: {bad}")
    (output / "compat.json").write_text(json.dumps(compat, indent=2) + "\n", encoding="utf-8")
    print(archive)
    print(output / "compat.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()
    build(Path(__file__).resolve().parents[1], args.version, args.output.resolve())

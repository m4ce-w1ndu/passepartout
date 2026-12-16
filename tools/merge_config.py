#!/usr/bin/env python3
"""Merge Passepartout's settings into a stick's ventoy.json.

usage: merge_config.py CONFIG_DIR STICK

Entries for the same file, folder or keyword are replaced; everything else
already in ventoy.json is kept. The original file is saved once as
ventoy.json.before-passepartout.
"""
import json
import shutil
import sys
from pathlib import Path

IDS = ("image", "dir", "key", "parent")


def entry_id(entry):
    return next(((k, entry[k]) for k in IDS if k in entry), None)


def merge_list(old, new):
    """Entries from `new` win. Other entries from `old` go first, so they take priority."""
    ours = {entry_id(e) for e in new}
    return [e for e in old if entry_id(e) not in ours] + new


def main():
    config, stick = Path(sys.argv[1]), Path(sys.argv[2])
    target = stick / "ventoy" / "ventoy.json"
    new = json.loads((config / "ventoy.json").read_text("utf-8"))

    memdisk = []
    for tool in json.loads((config / "tools.json").read_text("utf-8")):
        if (stick / tool["path"]).is_file():
            image = "/" + tool["path"]
            new["menu_alias"].append({"image": image, "alias": tool["alias"]})
            new["menu_tip"]["tips"].append({"image": image, "tip": tool["tip"]})
            if tool.get("memdisk"):  # old floppy-style images only start when loaded into memory
                memdisk.append(image)

    old = {}
    if target.exists():
        try:
            old = json.loads(target.read_text("utf-8-sig"))
        except ValueError as err:
            sys.exit(f"error: {target} is not valid JSON ({err}). Fix or remove it, then try again")
        backup = target.with_name("ventoy.json.before-passepartout")
        already_ours = "passepartout" in json.dumps(old.get("theme", {}))
        if not backup.exists() and not already_ours:
            shutil.copyfile(target, backup)

    merged = dict(old)
    merged["theme"] = new["theme"]
    changed = {k for option in new["control"] for k in option}
    merged["control"] = [o for o in old.get("control", []) if not changed & set(o)] + new["control"]
    for key in ("menu_alias", "menu_class"):
        merged[key] = merge_list(old.get(key, []), new[key])
    merged["menu_tip"] = {
        **new["menu_tip"],
        "tips": merge_list(old.get("menu_tip", {}).get("tips", []), new["menu_tip"]["tips"]),
    }

    if memdisk:
        merged["auto_memdisk"] = list(dict.fromkeys(old.get("auto_memdisk", []) + memdisk))

    target.parent.mkdir(exist_ok=True)
    temp = target.with_name("ventoy.json.tmp")
    temp.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", "utf-8")
    temp.replace(target)


if __name__ == "__main__":
    main()

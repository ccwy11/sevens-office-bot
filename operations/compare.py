"""Compare legacy folders by content and confirm restored filenames."""

import json
from pathlib import Path
from operations.archive import preserve, digest
from operations.setup_office import DATA, ROOT


def main():
    folder = DATA / "migration"
    office = json.loads(
        max((folder / "office_original").glob("manifest*.json")).read_bytes()
    )["files"]
    mac = json.loads((ROOT / "runtime/mac-inventory.json").read_bytes())
    index = {x["sha256"] for x in office}
    mac_keys = set(mac.values())
    restored = {
        p.name: digest(p) for p in (DATA / "receipts/legacy").glob("*") if p.is_file()
    }
    print(
        "Office only:",
        len(index - mac_keys),
        "Mac only:",
        len(mac_keys - index),
        "Shared:",
        len(index & mac_keys),
    )
    print(
        "Office source names unavailable:",
        sum(
            restored.get(Path(x["source"]).name) != x["sha256"]
            for x in office
            if not x["source"].endswith(".bin")
        ),
    )
    print(
        "Mac source names unavailable:",
        sum(
            restored.get(Path(name).name) != h
            for name, h in mac.items()
            if not name.endswith(".bin")
        ),
    )
    preserve(folder / "mac_original" / "mac-index.json", json.dumps(mac).encode())
    preserve(
        folder / "consolidated" / "unique-hashes.json",
        json.dumps(sorted(index | mac_keys)).encode(),
    )


if __name__ == "__main__":
    main()

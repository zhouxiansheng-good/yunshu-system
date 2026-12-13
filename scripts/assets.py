"""Locate one local visual reference without reading its content."""
from __future__ import annotations

from pathlib import Path, PureWindowsPath
import re


_LEGACY = {
    "brand": "domain-templates/design/design-systems",
    "visual": "domain-templates/visual/references",
}
_EXTERNAL = {"brand": "design-systems", "visual": "visual-references"}
_BRAND_ROLES = ("design", "tokens", "designTokens", "components")


def store(kind, override, skill, api):
    if override is not None:
        return checked_root(override, api), "explicit", _EXTERNAL[kind]
    settings_path = Path.home() / ".yunshu" / "config.json"
    if settings_path.exists():
        settings = api.read_json(settings_path)
        if "assets_dir" in settings:
            assets_dir = api.text_field(settings["assets_dir"], "assets_dir")
            return checked_root(assets_dir, api), "config", _EXTERNAL[kind]
    return skill, "legacy", _LEGACY[kind]


def checked_root(value, api):
    api.require(Path(value).expanduser().is_absolute(), "Supply an absolute asset directory path.")
    try:
        root = api.root_path(value)
    except RuntimeError as exc:
        api.require(False, f"Invalid asset directory link: {exc}")
    api.require(not root.exists() or root.is_dir(), f"Expected an asset directory: {root}")
    return root


def existing(root, relative, api, *, directory=False):
    value = api.text_field(relative, "asset file")
    # Check Windows device/alias spellings as well as containment. The same
    # manifest may be moved between operating systems.
    parts = PureWindowsPath(value).parts
    api.require(not any(PureWindowsPath(p).is_reserved() or p.endswith((".", " ")) for p in parts),
                f"Invalid asset path: {value}")
    try:
        target = api.child(root, value)
        resolved = target.resolve()
    except RuntimeError as exc:
        api.require(False, f"Invalid asset link: {exc}")
    api.require(resolved == target, f"Asset link points away from the requested path: {target}")
    if not target.exists():
        return None
    correct_type = target.is_dir() if directory else target.is_file()
    api.require(correct_type, f"Expected an asset {'directory' if directory else 'file'}: {target}")
    return target


def manifest_files(folder, manifest, identifier, api):
    metadata = api.read_json(manifest)
    api.require(metadata.get("id") == identifier, f"Brand manifest id does not match {identifier}: {manifest}")
    declared = metadata.get("files")
    api.require(isinstance(declared, dict) and "design" in declared, f"Missing brand files map: {manifest}")
    selected = {"manifest": str(manifest)}
    for key in _BRAND_ROLES:
        if key not in declared:
            continue
        path = existing(folder, declared[key], api)
        if path is None:
            return None, f"Missing {key} asset: {declared[key]}"
        selected[key] = str(path)
    return selected, None


def catalog_files(folder, manifest, identifier, api):
    files = {"manifest": str(manifest)}
    if identifier == "manifest":
        return files, None
    categories = api.read_json(manifest).get("categories")
    api.require(isinstance(categories, list) and all(isinstance(row, dict) for row in categories),
                f"Invalid visual categories: {manifest}")
    matches = [row for row in categories if row.get("slug") == identifier]
    api.require(len(matches) < 2, f"Duplicate visual category {identifier}: {manifest}")
    if not matches:
        return None, f"Visual category not listed: {identifier}"
    name = api.text_field(matches[0].get("file"), "visual category file")
    api.require(Path(name).suffix.lower() == ".json", f"Expected a JSON catalog: {name}")
    catalog = existing(folder, name, api)
    if catalog is None:
        return None, f"Missing visual catalog: {name}"
    files["catalog"] = str(catalog)
    return files, None


def locate(kind, identifier, override, skill, api):
    api.require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", identifier) and len(identifier) <= 80,
                "Use a lowercase asset ID containing letters, digits and single hyphens.")
    api.require(not PureWindowsPath(identifier).is_reserved(), f"Invalid asset ID: {identifier}")
    root, source, relative = store(kind, override, skill, api)
    folder = existing(root, relative, api, directory=True)
    if folder is None and source == "legacy":
        return {"ok": True, "status": "not_configured", "kind": kind, "id": identifier,
                "source": None, "assets_dir": None,
                "message": "Set assets_dir in ~/.yunshu/config.json or supply --assets-dir to use optional references."}
    result = {"ok": True, "status": "missing", "kind": kind, "id": identifier,
              "source": source, "assets_dir": str(root)}
    if folder is None:
        return {**result, "message": f"Asset library directory is missing: {root / relative}"}
    if kind == "brand":
        folder = existing(folder, identifier, api, directory=True)
        if folder is None:
            return {**result, "message": f"Brand directory is missing: {identifier}"}
    manifest = existing(folder, "manifest.json", api)
    if manifest is None:
        return {**result, "message": f"Asset manifest is missing: {folder / 'manifest.json'}"}
    get_files = manifest_files if kind == "brand" else catalog_files
    files, error = get_files(folder, manifest, identifier, api)
    if error:
        return {**result, "message": error}
    return {**result, "status": "available", "files": files}

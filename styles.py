"""Private, versioned style recipes shared by the studio and the batch planner."""
import hashlib
import json
import re
from uuid import uuid4

from editing import DEFAULT_ASSETS, contains, overlay_lines, require

DIRECTORY = DEFAULT_ASSETS.parent / "styles"

# Label, default, then either numeric bounds, allowed choices or an asset kind.
CONTROLS = {
    "Captions": {
        "captions": ("Show available captions", True),
        "font": ("Typeface", "Montserrat", ["Montserrat", "Noto Sans", "Liberation Sans",
                                           "Nimbus Sans Narrow", "Noto Serif", "Noto Sans Mono", "Comfortaa"]),
        "bold": ("Bold", True),
        "caps": ("Uppercase", False),
        "text_color": ("Text color", "#FFFFFF"),
        "outline_color": ("Outline color", "#101116"),
        "font_size": ("Size", 76, 28, 138),
        "outline": ("Outline", 4, 0, 12),
        "shadow": ("Shadow", 3, 0, 14),
        "words": ("Words per line", 4, 1, 12),
        "caption_x": ("Horizontal position", 50, 15, 85),
        "caption_y": ("Vertical position", 68, 10, 90),
    },
    "Framing": {
        "layout": ("Layout", "blur", ["fit", "blur", "fill", "split"]),
        "ratio": ("Source crop", "original", ["original", "16:9", "4:3", "1:1", "4:5", "9:16"]),
        "zoom": ("Zoom", 100, 100, 200),
        "x": ("Horizontal focus", 50, 0, 100),
        "y": ("Vertical focus", 50, 0, 100),
        "inset": ("Outer padding", 0, 0, 72),
        "background": ("Canvas color", "#10121B"),
        "blur": ("Blur radius", 18, 1, 40),
        "bg_light": ("Background brightness", -24, -75, 25),
        "bg_sat": ("Background saturation", 85, 0, 200),
        "footage": ("Split footage", "", "footage"),
        "primary": ("Main panel", "top", ["top", "bottom"]),
        "share": ("Main video height", 55, 25, 75),
        "panel_fit": ("Main panel sizing", "fit", ["fit", "fill"]),
        "divider": ("Panel spacing", 4, 0, 72),
        "border": ("Frame border", 0, 0, 20),
        "border_color": ("Border color", "#FFFFFF"),
    },
    "Color": {
        "brightness": ("Exposure", 0, -50, 50),
        "contrast": ("Contrast", 100, 50, 180),
        "saturation": ("Saturation", 100, 0, 200),
        "temperature": ("Temperature", 0, -100, 100),
    },
    "Peak effect": {
        "punch": ("Zoom at peak", 0, 0, 40),
        "accent": ("Color emphasis", 0, 0, 100),
        "effect_ms": ("Duration (ms)", 550, 100, 2500, 50),
    },
    "Audio": {
        "music": ("Music bed", "", "music"),
        "music_level": ("Music level", 85, 1, 100),
        "duck": ("Ducking ratio", 6, 1, 16),
        "sfx": ("Sound effect", "", "sfx"),
        "sfx_level": ("Effect level", 90, 1, 100),
        "fade_ms": ("Fade out (ms)", 150, 0, 2000, 10),
    },
    "Branding": {
        "watermark": ("Extra watermark", "", "text"),
        "brand_size": ("Text size", 46, 24, 90),
        "brand_x": ("Horizontal position", 50, 10, 90),
        "brand_y": ("Vertical position", 12, 8, 92),
        "opacity": ("Opacity", 95, 30, 100),
    },
}
FIELDS = {k: v for group in CONTROLS.values() for k, v in group.items()}
DEFAULTS = {k: v[1] for k, v in FIELDS.items()}


def validate(settings):
    require(isinstance(settings, dict), "Expected a style settings object")
    require(settings.keys() <= FIELDS.keys(), f"Unknown style fields: {settings.keys() - FIELDS.keys()}")
    result = DEFAULTS | settings
    for key, value in result.items():
        label, default, *limits = FIELDS[key]
        require(type(value) is type(default), f"Invalid type for {label}")
        if isinstance(default, str):
            if default.startswith("#"):
                require(re.fullmatch("#[0-9a-fA-F]{6}", value), f"Invalid {label}")
            elif limits[0] == "text":
                overlay_lines({}, value)
            elif isinstance(limits[0], list):
                require(value in limits[0], f"Unsupported {label}")
            else:
                require(not value or re.fullmatch(r"[\w.-]+", value), f"Invalid {label} ID")
        elif limits:
            require(limits[0] <= value <= limits[1], f"{label} must be between {limits[0]} and {limits[1]}")
    return result


def path_for(name):
    require(isinstance(name, str) and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}", name)
            and name.lower() != "auto", "Choose a unique name of up to 48 letters, numbers, - or _ (except auto)")
    path = DIRECTORY / f"{name}.json"
    require(not path.is_symlink(), "Style files cannot be symbolic links")
    return path


def load(name):
    path = path_for(name)
    require(path.is_file(), f"Style not found: {name}. Save it in the style editor first.")
    data = json.loads(path.read_text())
    require(isinstance(data, dict) and data.get("name") == name and type(data.get("version")) is int
            and data["version"] >= 1 and type(data.get("enabled")) is bool, f"Invalid style file: {path}")
    data["settings"] = validate(data["settings"])
    return data


def library():
    return [load(p.stem) for p in sorted(DIRECTORY.glob("*.json"))]


def revision(style):
    # Include the content so even hand-edited JSON cannot inherit an old style's rewards.
    payload = json.dumps(style["settings"], sort_keys=True).encode()
    return f"style/{style['name']}@v{style['version']}-{hashlib.sha256(payload).hexdigest()[:12]}"


def save(name, settings, enabled, previous=None):
    path = path_for(name)
    settings = validate(settings)
    require(type(enabled) is bool, "Choose whether this style is enabled")
    old = load(name) if path.exists() else None
    require((revision(old) if old else None) == previous, "Name taken or version changed. Reload or use a new name.")
    history = old.get("history", []) if old else []
    version = old["version"] if old else 1
    if old and old["settings"] != settings:
        history.append(dict(version=version, settings=old["settings"]))
        version += 1
    data = dict(name=name, version=version, enabled=enabled, settings=settings, history=history)
    DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = DIRECTORY / f".{uuid4().hex}.tmp"
    try:
        temp.write_text(json.dumps(data, indent=2) + "\n")
        temp.chmod(0o600)
        if old:
            temp.replace(path)
        else:
            path.hardlink_to(temp)
    finally:
        temp.unlink(missing_ok=True)
    return data


def selected(name):
    items = library() if name == "auto" else [load(name)]
    active = [s for s in items if s["enabled"]]
    require(active, f"No enabled style for '{name}'. Enable one in the style editor.")
    return active


def treatment(s, rules, clip, presets, footage, split=None):
    """Use the planner's licensed assets and matched events, with a single versioned choice."""
    blocked = set(rules.get("prohibited_edits", []))
    require(s["captions"] or not rules.get("required_captions"), "Campaign requires captions")
    if "captions" in blocked:
        require(not s["captions"], "Turn off captions for this campaign")
    effects = {s["layout"]}
    if s["punch"] or s["accent"]:
        effects.add("accent")
    if s["brightness"] or s["temperature"] or s["contrast"] != 100 or s["saturation"] != 100 or s["accent"]:
        effects.add("color")
    if not s["saturation"]:
        effects.add("mono")
    if s["temperature"] > 0:
        effects.add("warm")
    if s["captions"] and s["text_color"].upper() in ("#FFD939", "#FFD700"):
        effects.add("gold")
    require(not effects & blocked, f"Campaign prohibits {', '.join(sorted(effects & blocked))}")
    lines = overlay_lines(rules, s["watermark"])
    require(not any(contains(" ".join(lines), word) for word in rules.get("prohibited_words", [])),
            "Prohibited word in branding")
    result = dict(layout=s["layout"], peak_at=round(clip["peak"]-clip["start"], 6), overlays=lines)
    require(not split or (s["layout"] == "split" and s["footage"] == split),
            "Remove --split or choose a style using that footage")
    if s["layout"] == "split":
        require(s["footage"] in footage, "Select available split footage allowed by this campaign and platform")
        result["footage"] = footage[s["footage"]]
    for kind in ("music", "sfx"):
        if s[kind]:
            key = f"{kind}/{s[kind]}"
            require(key in presets, f"{key} unavailable. Check licensing, platform, campaign and event tags.")
            result[kind] = presets[key]
    return result


def candidates(items, rules, clip, presets, footage, split):
    choices, errors = {}, []
    for style in items:
        try:
            plan = treatment(style["settings"], rules, clip, presets, footage, split)
        except ValueError as error:
            errors.append(f"{style['name']}: {error}")
            continue
        plan["style"] = {k: style[k] for k in ("name", "version", "settings")}
        choices[revision(style)] = plan
    require(choices, "No compatible style. " + " · ".join(errors))
    return choices

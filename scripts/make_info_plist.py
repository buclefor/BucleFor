#!/usr/bin/env python3
"""Generate Info.plist from app.json and print build settings for the workflow."""
import json
import plistlib
import re
import sys

ICON_FILES_IPHONE = ["AppIcon60x60"]
ICON_FILES_IPAD = ["AppIcon60x60", "AppIcon76x76", "AppIcon83.5x83.5"]


def load_config(path):
    with open(path, encoding="utf-8") as config_file:
        config = json.load(config_file)
    for key in ("name", "bundleId", "version"):
        if not config.get(key):
            sys.exit(f"app.json is missing the required key '{key}'")
    return config


def executable_name(name):
    """Bundle and binary names must not contain spaces or special characters."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "", name)
    if not cleaned:
        sys.exit("app.json 'name' must contain at least one letter or digit")
    return cleaned


def build_plist(config, build_number):
    executable = executable_name(config["name"])
    plist = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleExecutable": executable,
        "CFBundleIdentifier": config["bundleId"],
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": config["name"],
        "CFBundleDisplayName": config.get("displayName", config["name"]),
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": str(config["version"]),
        "CFBundleVersion": str(build_number),
        "CFBundleSupportedPlatforms": ["iPhoneOS"],
        "MinimumOSVersion": str(config.get("minimumOS", "14.0")),
        "UIDeviceFamily": [1, 2],
        "UIRequiredDeviceCapabilities": ["arm64"],
        "UILaunchScreen": {},
        "UISupportedInterfaceOrientations": [
            "UIInterfaceOrientationPortrait",
            "UIInterfaceOrientationLandscapeLeft",
            "UIInterfaceOrientationLandscapeRight",
        ],
        "CFBundleIcons": {
            "CFBundlePrimaryIcon": {"CFBundleIconFiles": ICON_FILES_IPHONE}
        },
        "CFBundleIcons~ipad": {
            "CFBundlePrimaryIcon": {"CFBundleIconFiles": ICON_FILES_IPAD}
        },
    }
    # Extra keys from app.json override or extend the defaults (e.g. permissions).
    plist.update(config.get("infoPlist", {}))
    return plist


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: make_info_plist.py APP_JSON OUTPUT_PLIST BUILD_NUMBER")
    config_path, output_path, build_number = sys.argv[1:]
    config = load_config(config_path)
    plist = build_plist(config, build_number)
    with open(output_path, "wb") as output_file:
        plistlib.dump(plist, output_file, fmt=plistlib.FMT_BINARY)
    # Lines in KEY=VALUE form, ready to append to $GITHUB_ENV.
    print(f"APP_EXECUTABLE={plist['CFBundleExecutable']}")
    print(f"APP_VERSION={plist['CFBundleShortVersionString']}")
    print(f"APP_MIN_OS={plist['MinimumOSVersion']}")


if __name__ == "__main__":
    main()

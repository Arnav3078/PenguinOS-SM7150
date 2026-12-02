#!/usr/bin/env python3
"""Idempotently adapt LineageOS a71-common and vendor_m51 trees for Project-PenguinOS (celerity / A17)."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text and old not in text:
        return text
    if old not in text:
        print(f"WARN: expected block not found for {label}; leaving unchanged.")
        return text
    return text.replace(old, new, 1)


def adapt_board_config_common(path: Path) -> None:
    text = path.read_text(encoding="utf-8")

    # Remove stray Unicode LRM if present in upstream a71-common
    text = text.replace("\u200e", "")

    # Guard Lineage-only BoardConfigReservedSize.mk (idempotent across repeated runs)
    text = re.sub(
        r"^-*include vendor/lineage/config/BoardConfigReservedSize\.mk$",
        "-include vendor/lineage/config/BoardConfigReservedSize.mk",
        text,
        flags=re.MULTILINE,
    )

    # Remove vendor/lineage framework matrix reference
    text = text.replace("    vendor/lineage/config/device_framework_matrix.xml \\\n", "")

    # Remove deprecated/removed BOARD_VNDK_VERSION on Android 17
    text = text.replace("BOARD_VNDK_VERSION := current\n", "# BOARD_VNDK_VERSION removed in Android 17\n")

    # Point SEPolicy.mk to LineageOS legacy-um (which contains msmsteppe) + QCOM common sepolicy
    old_sepolicy = "include device/qcom/sepolicy_vndr/SEPolicy.mk"
    new_sepolicy = (
        "include device/qcom/sepolicy_vndr/legacy-um/SEPolicy.mk\n"
        "include device/qcom/common/sepolicy/SEPolicy.mk"
    )
    if "device/qcom/sepolicy_vndr/legacy-um/SEPolicy.mk" not in text:
        text = replace_once(text, old_sepolicy, new_sepolicy, "legacy-um SEPolicy.mk")

    # Guard hardware/qcom-caf/common compatibility matrices if absent
    text = replace_once(
        text,
        "DEVICE_FRAMEWORK_COMPATIBILITY_MATRIX_FILE +=",
        "DEVICE_FRAMEWORK_COMPATIBILITY_MATRIX_FILE +=",
        "framework_matrix",
    )

    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"Adapted {path}")


def adapt_common_mk(path: Path) -> None:
    text = path.read_text(encoding="utf-8")

    # Prevent duplicate rfs_* symlink modules (device/qcom/common/common.mk already defines them)
    text = text.replace(
        "$(call inherit-product, hardware/qcom-caf/common/common.mk)\n",
        "# Inherited via device/qcom/common/common.mk in PenguinOS\n",
    )

    # Remove overlay-lineage (references lineage-sdk unavailable in AOSPA/PenguinOS)
    text = text.replace("    $(COMMON_PATH)/overlay-lineage \\\n", "")

    # Remove Lineage-specific AIDL services absent in PenguinOS (keep vendor.lineage.health-service.default)
    text = text.replace("    vendor.lineage.livedisplay-service.samsung-qcom \\\n", "")
    text = text.replace("    vendor.lineage.touch-service.samsung \\\n", "")

    # Replace pixel-libperfmgr PowerHAL (hardware/google/pixel not in PenguinOS) with QCOM PowerHAL
    text = text.replace("    android.hardware.power-service.pixel-libperfmgr \\\n", "")

    # Remove duplicate telephony modules already declared in vendor/aospa/target/product/aospa-target.mk
    for dup_pkg in (
        "    qti-telephony-hidl-wrapper \\\n",
        "    qti_telephony_hidl_wrapper.xml \\\n",
        "    qti-telephony-utils \\\n",
        "    qti_telephony_utils.xml \\\n",
        "    telephony-ext \\\n",
    ):
        text = text.replace(dup_pkg, "")

    text = re.sub(
        r"# Telephony\nPRODUCT_PACKAGES \+= \\\n\nPRODUCT_BOOT_JARS \+= \\\n",
        "# Telephony handled by vendor/aospa/target/product/aospa-target.mk\n",
        text,
    )
    text = re.sub(
        r"PRODUCT_BOOT_JARS \+= \\\n\s*\n",
        "",
        text,
    )

    # Remove absent Soong namespaces (bootable/deprecated-ota, hardware/google/pixel)
    text = text.replace("    bootable/deprecated-ota \\\n", "")
    text = text.replace("    hardware/google/pixel \\\n", "")

    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"Adapted {path}")


def adapt_sepolicy(common_dir: Path) -> None:
    vendor_se = common_dir / "sepolicy" / "vendor"
    for te_name in ("hal_lineage_livedisplay_qti.te", "hal_lineage_touch_default.te"):
        te_path = vendor_se / te_name
        if te_path.exists():
            te_path.unlink()
            print(f"Removed incompatible sepolicy file {te_path}")


def ensure_qcom_display_namespace(aosp_root: Path) -> None:
    vendor_m51_bp = aosp_root / "vendor" / "samsung" / "m51" / "Android.bp"
    display_ns_bp = aosp_root / "vendor" / "qcom" / "opensource" / "display" / "Android.bp"
    if vendor_m51_bp.exists():
        content = vendor_m51_bp.read_text(encoding="utf-8")
        if '"vendor/qcom/opensource/display"' in content and not display_ns_bp.exists():
            display_ns_bp.parent.mkdir(parents=True, exist_ok=True)
            display_ns_bp.write_text("soong_namespace {\n}\n", encoding="utf-8", newline="\n")
            print(f"Created stub namespace at {display_ns_bp}")


def ensure_barista_beans(aosp_root: Path) -> None:
    beans_path = aosp_root / "vendor" / "aospa" / "products" / "m51" / "beans.xml"
    if (aosp_root / "vendor" / "aospa").is_dir() and not beans_path.exists():
        beans_path.parent.mkdir(parents=True, exist_ok=True)
        beans_path.write_text('<?xml version="1.0" encoding="utf-8"?>\n<manifest />\n', encoding="utf-8", newline="\n")
        print(f"Created barista manifest stub at {beans_path}")


def adapt_qcom_caf_common(aosp_root: Path) -> None:
    qcom_caf_common = aosp_root / "hardware" / "qcom-caf" / "common"
    if not qcom_caf_common.is_dir():
        return

    # Keep only unique kernel headers and qtiaudio config defaults; drop rfs_*/mountpoint/prebuilt_hidl
    # modules that duplicate AOSPA's device/qcom/common/Android.bp.
    bp_path = qcom_caf_common / "Android.bp"
    if bp_path.exists():
        text = bp_path.read_text(encoding="utf-8")
        marker = "\ninstall_symlink {"
        if marker in text:
            trimmed = text.split(marker, 1)[0].rstrip() + "\n"
            bp_path.write_text(trimmed, encoding="utf-8", newline="\n")
            print(f"Trimmed duplicate modules from {bp_path}")

    # Remove sub-modules duplicated by device/qcom/vendor-common and vendor/qcom/*
    for sub in ("fwk-detect", "memtrack", "nqnfcinfo"):
        sub_bp = qcom_caf_common / sub / "Android.bp"
        if sub_bp.exists():
            sub_bp.unlink()
            print(f"Removed duplicate {sub_bp}")


def adapt_soong_namespaces(aosp_root: Path) -> None:
    """Remove absent or global-namespace imports from LineageOS Android.bp files."""
    bp_import_removals: dict[Path, tuple[str, ...]] = {
        aosp_root / "vendor" / "samsung" / "m51" / "Android.bp": (
            "vendor/qcom/opensource/commonsys/display",
            "vendor/qcom/opensource/commonsys-intf/display",
        ),
        aosp_root / "vendor" / "samsung" / "a71-common" / "Android.bp": (
            "hardware/qcom-caf/wlan",
            "vendor/qcom/opensource/dataservices",
            "vendor/qcom/opensource/commonsys/display",
            "vendor/qcom/opensource/commonsys-intf/display",
        ),
        aosp_root / "hardware" / "qcom-caf" / "sm8150" / "Android.bp": (
            "vendor/qcom/opensource/commonsys-intf/display",
        ),
        aosp_root / "hardware" / "samsung" / "Android.bp": (
            "hardware/google/pixel/usb",
        ),
    }

    for bp_path, targets in bp_import_removals.items():
        if not bp_path.exists():
            continue
        text = bp_path.read_text(encoding="utf-8")
        updated = text
        for ns in targets:
            updated = re.sub(rf'^\s*"{re.escape(ns)}",?\n', "", updated, flags=re.MULTILINE)
        if updated != text:
            bp_path.write_text(updated, encoding="utf-8", newline="\n")
            print(f"Cleaned namespace imports in {bp_path}")

    # hardware/samsung/aidl/usb/gadget depends on hardware/google/pixel/usb (unused by M51)
    pixel_usb_gadget_bp = aosp_root / "hardware" / "samsung" / "aidl" / "usb" / "gadget" / "Android.bp"
    if pixel_usb_gadget_bp.exists():
        pixel_usb_gadget_bp.unlink()
        print(f"Removed unused {pixel_usb_gadget_bp}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("aosp_root", type=Path, help="Path to synced AOSP/PenguinOS root")
    args = parser.parse_args()

    common_dir = args.aosp_root / "device" / "samsung" / "a71-common"
    if not common_dir.is_dir():
        print(f"ERROR: {common_dir} does not exist", file=sys.stderr)
        return 1

    adapt_board_config_common(common_dir / "BoardConfigCommon.mk")
    adapt_common_mk(common_dir / "common.mk")
    adapt_sepolicy(common_dir)
    adapt_qcom_caf_common(args.aosp_root)
    ensure_qcom_display_namespace(args.aosp_root)
    adapt_soong_namespaces(args.aosp_root)
    ensure_barista_beans(args.aosp_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

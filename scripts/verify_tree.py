#!/usr/bin/env python3
"""Pre-build verification to catch bootloops, missing files, and Kati/Soong breakages early."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("aosp_root", type=Path)
    args = parser.parse_args()
    root = args.aosp_root

    errors: list[str] = []

    required_paths = [
        "device/samsung/m51/aospa_m51.mk",
        "device/samsung/m51/BoardConfig.mk",
        "device/samsung/m51/device.mk",
        "device/samsung/a71-common/BoardConfigCommon.mk",
        "device/samsung/a71-common/common.mk",
        "kernel/samsung/a71/arch/arm64/configs/m51_defconfig",
        "vendor/samsung/m51/m51-vendor.mk",
        "vendor/samsung/a71-common/a71-common-vendor.mk",
        "vendor/aospa/target/product/aospa-target.mk",
        "vendor/aospa/target/board/BoardConfigAOSPA.mk",
        "vendor/aospa/products/m51/beans.xml",
        "device/qcom/sepolicy_vndr/legacy-um/SEPolicy.mk",
        "hardware/samsung/Android.bp",
        "hardware/samsung/nfc/Android.bp",
        "hardware/qcom-caf/sm8150/display/Android.bp",
        "hardware/qcom-caf/sm8150/audio/hal/Android.bp",
        "hardware/qcom-caf/sm8150/media/product.mk",
    ]
    for rel in required_paths:
        if not (root / rel).exists():
            errors.append(f"Missing required path: {rel}")

    # Verify BPF override & NetBpfLoad backport patch
    ku = root / "packages/modules/Connectivity/bpf/headers/include/bpf/KernelUtils.h"
    if ku.exists() and "ro.bpf.kver_override" not in ku.read_text(encoding="utf-8"):
        errors.append("KernelUtils.h is missing ro.bpf.kver_override patch!")

    nb = root / "packages/modules/Connectivity/bpf/loader/NetBpfLoad.cpp"
    if nb.exists():
        nb_text = nb.read_text(encoding="utf-8")
        if 'ALOGE("Android 25Q4 requires kernel 5.10.")' in nb_text:
            errors.append("NetBpfLoad.cpp still aborts on 25Q4 <5.10 kernel!")

    # Verify M51 BoardConfig has side-FPS (not UDFPS) and 4KB page size
    m51_bc = (root / "device/samsung/m51/BoardConfig.mk").read_text(encoding="utf-8")
    if "TARGET_HAS_UDFPS := false" not in m51_bc:
        errors.append("device/samsung/m51/BoardConfig.mk must set TARGET_HAS_UDFPS := false")
    if "KERNEL_DEFCONFIG := m51_defconfig" not in m51_bc:
        errors.append("device/samsung/m51/BoardConfig.mk must set KERNEL_DEFCONFIG := m51_defconfig")

    # Verify a71-common incompatibilities were removed
    common_mk = (root / "device/samsung/a71-common/common.mk").read_text(encoding="utf-8")
    for forbidden in (
        "hardware/qcom-caf/common/common.mk",
        "overlay-lineage",
        "    AdvancedDisplay",
        "    SamsungDoze",
        "android.hardware.power-service.pixel-libperfmgr",
        "vendor.lineage.livedisplay-service.samsung-qcom",
        "vendor.lineage.touch-service.samsung",
    ):
        if forbidden in common_mk:
            errors.append(f"a71-common/common.mk still contains incompatible reference: {forbidden.strip()}")

    for removed_bp in (
        "hardware/samsung/packages/AdvancedDisplay/Android.bp",
        "hardware/samsung/packages/Doze/Android.bp",
        "vendor/qcom/common/vendor/gps-legacy/Android.bp",
        "vendor/qcom/common/vendor/display/4.14/Android.bp",
    ):
        if (root / removed_bp).exists():
            errors.append(f"Incompatible Android.bp still exists: {removed_bp}")

    if errors:
        print("PRE-BUILD VERIFICATION FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print("Pre-build verification passed cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

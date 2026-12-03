#!/usr/bin/env python3
"""Idempotently adapt LineageOS a71-common and vendor_m51 trees for Project-PenguinOS (celerity / A17)."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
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
    lrm_board_info = path.parent / "\u200eboard-info.txt"
    clean_board_info = path.parent / "board-info.txt"
    if lrm_board_info.exists() and not clean_board_info.exists():
        clean_board_info.write_bytes(lrm_board_info.read_bytes())
        print(f"Copied {lrm_board_info} -> {clean_board_info}")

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

    # Point SEPolicy.mk to LineageOS legacy-um (which contains msmsteppe);
    # drop device/qcom/common/sepolicy/SEPolicy.mk which duplicates legacy-um types.
    text = text.replace("include device/qcom/common/sepolicy/SEPolicy.mk\n", "")
    old_sepolicy = "include device/qcom/sepolicy_vndr/SEPolicy.mk"
    new_sepolicy = "include device/qcom/sepolicy_vndr/legacy-um/SEPolicy.mk"
    if new_sepolicy not in text:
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

    # Remove Lineage-specific AIDL services & SDK-dependent apps absent in PenguinOS
    for pkg_line in (
        "    vendor.lineage.livedisplay-service.samsung-qcom \\\n",
        "    vendor.lineage.touch-service.samsung \\\n",
        "    AdvancedDisplay \\\n",
        "    SamsungDoze \\\n",
        "    android.hardware.power-service.pixel-libperfmgr \\\n",
    ):
        text = text.replace(pkg_line, "")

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

    # Android 17 libprocessgroup unified cgroups_30.json / task_profiles_30.json into cgroups.json / task_profiles.json
    text = text.replace(
        "system/core/libprocessgroup/profiles/cgroups_30.json",
        "system/core/libprocessgroup/profiles/cgroups.json",
    )
    text = text.replace(
        "system/core/libprocessgroup/profiles/task_profiles_30.json",
        "system/core/libprocessgroup/profiles/task_profiles.json",
    )

    # Remove absent Soong namespaces (bootable/deprecated-ota, hardware/google/pixel)
    text = text.replace("    bootable/deprecated-ota \\\n", "")
    text = text.replace("    hardware/google/pixel \\\n", "")

    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"Adapted {path}")

    manifest_xml = path.parent / "manifest.xml"
    if manifest_xml.exists():
        m_text = manifest_xml.read_text(encoding="utf-8")
        m_cleaned = re.sub(
            r'\n?\s*<hal[^>]*>\s*<name>vendor\.lineage\.(?:livedisplay|touch)</name>.*?</hal>',
            "",
            m_text,
            flags=re.DOTALL,
        )
        if m_cleaned != m_text:
            manifest_xml.write_text(m_cleaned, encoding="utf-8", newline="\n")
            print(f"Removed unused Lineage HALs from {manifest_xml}")


def adapt_sepolicy(common_dir: Path) -> None:
    vendor_se = common_dir / "sepolicy" / "vendor"
    for te_name in ("hal_lineage_livedisplay_qti.te", "hal_lineage_touch_default.te"):
        te_path = vendor_se / te_name
        if te_path.exists():
            te_path.unlink()
            print(f"Removed incompatible sepolicy file {te_path}")

    # Update legacy type names in a71-common vendor sepolicy to match legacy-um
    te_rewrites: tuple[tuple[Path, str, str, str], ...] = (
        (
            vendor_se / "hal_lineage_health_default.te",
            r"^allow hal_lineage_touch_default .*\n",
            "",
            "hal_lineage_touch_default rules",
        ),
        (
            vendor_se / "hal_perf_default.te",
            r"\bhal_perf_default\b",
            "vendor_hal_perf_default",
            "hal_perf_default -> vendor_hal_perf_default",
        ),
        (
            vendor_se / "hal_usb_default.te",
            r"^.*vendor_sysfs_usb_c.*\n",
            "",
            "removed vendor_sysfs_usb_c rule",
        ),
    )
    for te_path, pattern, repl, label in te_rewrites:
        if not te_path.exists():
            continue
        text = te_path.read_text(encoding="utf-8")
        cleaned = re.sub(pattern, repl, text, flags=re.MULTILINE)
        if cleaned != text:
            te_path.write_text(cleaned, encoding="utf-8", newline="\n")
            print(f"Updated {te_path} ({label})")

    for ctx_name in ("file_contexts", "genfs_contexts"):
        ctx_path = vendor_se / ctx_name
        if not ctx_path.exists():
            continue
        text = ctx_path.read_text(encoding="utf-8")
        cleaned = text.replace(":sysfs_graphics:", ":vendor_sysfs_graphics:")
        if ctx_name == "file_contexts":
            cleaned = re.sub(
                r"^.*hal_lineage_(?:livedisplay_qti|touch_default)_exec.*\n",
                "",
                cleaned,
                flags=re.MULTILINE,
            )
        if cleaned != text:
            ctx_path.write_text(cleaned, encoding="utf-8", newline="\n")
            print(f"Updated legacy SELinux labels in {ctx_path}")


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
    # Enable kernel/samsung/a71's standalone UAPI qti_kernel_headers blueprint in AOSPA
    kernel_dir = aosp_root / "kernel" / "samsung" / "a71"
    kernel_androidbp = kernel_dir / "Androidbp"
    kernel_bp = kernel_dir / "Android.bp"
    if kernel_androidbp.exists():
        kernel_bp.write_text(kernel_androidbp.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        print(f"Activated {kernel_bp} from {kernel_androidbp}")

    # Dereference relative symlinks under include/uapi & arch/*/include/uapi (e.g. ion.h, msm_ion.h)
    # so Soong sbox stages actual header contents rather than dangling symlinks.
    kernel_resolved = kernel_dir.resolve()
    for uapi_dir in (
        kernel_resolved / "include" / "uapi",
        kernel_resolved / "arch" / "arm" / "include" / "uapi",
        kernel_resolved / "arch" / "arm64" / "include" / "uapi",
    ):
        if not uapi_dir.is_dir():
            continue
        for hdr in uapi_dir.rglob("*.h"):
            if hdr.is_symlink():
                target = hdr.resolve()
                if target.is_file():
                    content = target.read_bytes()
                    hdr.unlink()
                    hdr.write_bytes(content)
                    print(f"Dereferenced UAPI symlink {hdr}")

    # Sync gen_headers_{arm,arm64}.bp with LostPrime kernel UAPI headers (BPF/WireGuard/close_range),
    # include "unifdef" in genrule tools so Android 17 sbox mounts ./tools/out/bin/unifdef,
    # and exclude POSIX/Bionic-cleaned UAPI headers so qti_kernel_headers never shadows Bionic.
    kernel_headers_py = kernel_resolved / "kernel_headers.py"
    asm_generic_kbuild = kernel_resolved / "include" / "uapi" / "asm-generic" / "Kbuild.asm"
    if kernel_headers_py.exists():
        if (kernel_resolved / ".git").exists():
            subprocess.run(
                ["git", "-C", str(kernel_resolved), "checkout", "--", "kernel_headers.py"],
                check=False,
            )
        kh_text = kernel_headers_py.read_text(encoding="utf-8")
        kh_updated = kh_text.replace(
            '    f.write(\'    tools: ["%s"],\\n\' % headers_install_sh)\n',
            '    f.write(\'    tools: ["%s", "unifdef"],\\n\' % headers_install_sh)\n',
        )
        old_scan_ret = "  return (generated_list, generic_list, mandatory_list)\n"
        new_scan_ret = (
            "  # Exclude all asm/* headers except kvm.h (kept non-empty for Soong locations) so Bionic supplies asm/*.\n"
            "  generated_list = []\n"
            "  generic_list = []\n"
            "  mandatory_list = []\n"
            "  return (generated_list, generic_list, mandatory_list)\n"
        )
        if old_scan_ret in kh_updated:
            kh_updated = kh_updated.replace(old_scan_ret, new_scan_ret, 1)

        old_excludes = (
            '  if header_arch == "arm":\n'
            "    exclude_srcs = ['linux/a.out.h']\n\n"
            '  if header_arch == "arm64":\n'
            "    exclude_srcs = ['linux/a.out.h', 'linux/kvm_para.h']\n\n"
            "  # Scan the arch_asm_kbuild file for files that need to be generated and those\n"
            "  # that are generic (i.e., need to be wrapped).\n\n"
            "  (generated_list, generic_list, mandatory_list) = scan_arch_kbuild(verbose,\n"
            "\t\t\t\t\tarch_asm_kbuild, asm_generic_kbuild, arch_include_uapi)\n\n"
            "  generic_out = []\n"
            "  error_count += find_out(\n"
            "      verbose, module_dir, generic_prefix, rel_glob, exclude_srcs, generic_out)\n\n"
            "  arch_out = []\n"
            "  error_count += find_out(\n"
            "      verbose, module_dir, arch_prefix, rel_glob, None, arch_out)\n"
        )
        new_excludes = (
            "  bionic_uapi_excludes = [\n"
            "      h for h in [\n"
            "          'asm-generic/auxvec.h', 'asm-generic/bitsperlong.h', 'asm-generic/bpf_perf_event.h',\n"
            "          'asm-generic/errno-base.h', 'asm-generic/errno.h', 'asm-generic/fcntl.h',\n"
            "          'asm-generic/hugetlb_encode.h', 'asm-generic/int-l64.h', 'asm-generic/int-ll64.h',\n"
            "          'asm-generic/ioctl.h', 'asm-generic/ioctls.h', 'asm-generic/ipcbuf.h',\n"
            "          'asm-generic/kvm_para.h', 'asm-generic/mman-common.h', 'asm-generic/mman.h',\n"
            "          'asm-generic/msgbuf.h', 'asm-generic/param.h', 'asm-generic/poll.h',\n"
            "          'asm-generic/posix_types.h', 'asm-generic/resource.h', 'asm-generic/sembuf.h',\n"
            "          'asm-generic/setup.h', 'asm-generic/shmbuf.h', 'asm-generic/siginfo.h',\n"
            "          'asm-generic/signal-defs.h', 'asm-generic/signal.h', 'asm-generic/socket.h',\n"
            "          'asm-generic/sockios.h', 'asm-generic/stat.h', 'asm-generic/statfs.h',\n"
            "          'asm-generic/swab.h', 'asm-generic/termbits.h', 'asm-generic/termios.h',\n"
            "          'asm-generic/types.h', 'asm-generic/ucontext.h', 'asm-generic/unistd.h',\n"
            "          'linux/aio_abi.h', 'linux/auxvec.h', 'linux/bpf.h', 'linux/byteorder/big_endian.h',\n"
            "          'linux/byteorder/little_endian.h', 'linux/capability.h',\n"
            "          'linux/const.h', 'linux/elf.h', 'linux/elfcore.h', 'linux/errqueue.h',\n"
            "          'linux/fcntl.h', 'linux/futex.h', 'linux/ipc.h', 'linux/limits.h',\n"
            "          'linux/mman.h', 'linux/msg.h', 'linux/net_tstamp.h', 'linux/poll.h',\n"
            "          'linux/posix_types.h', 'linux/prctl.h', 'linux/ptrace.h', 'linux/resource.h',\n"
            "          'linux/sched.h', 'linux/seccomp.h', 'linux/sem.h', 'linux/shm.h',\n"
            "          'linux/signal.h', 'linux/sockios.h', 'linux/stat.h', 'linux/stddef.h', 'linux/swab.h',\n"
            "          'linux/thermal.h', 'linux/time.h', 'linux/time_types.h', 'linux/timex.h',\n"
            "          'linux/types.h', 'linux/udp.h', 'linux/unistd.h', 'linux/wait.h',\n"
            "      ]\n"
            "      if os.path.exists(os.path.join(module_dir, generic_prefix, h))\n"
            "  ]\n"
            "  arch_excludes = sorted(\n"
            "      'asm/' + f\n"
            "      for f in os.listdir(os.path.join(module_dir, arch_prefix, 'asm'))\n"
            "      if f.endswith('.h') and f != 'kvm.h'\n"
            "  )\n"
            '  if header_arch == "arm":\n'
            "    exclude_srcs = ['linux/a.out.h'] + bionic_uapi_excludes\n\n"
            '  if header_arch == "arm64":\n'
            "    exclude_srcs = ['linux/a.out.h', 'linux/kvm_para.h'] + bionic_uapi_excludes\n\n"
            "  # Scan the arch_asm_kbuild file for files that need to be generated and those\n"
            "  # that are generic (i.e., need to be wrapped).\n\n"
            "  (generated_list, generic_list, mandatory_list) = scan_arch_kbuild(verbose,\n"
            "\t\t\t\t\tarch_asm_kbuild, asm_generic_kbuild, arch_include_uapi)\n\n"
            "  generic_out = []\n"
            "  error_count += find_out(\n"
            "      verbose, module_dir, generic_prefix, rel_glob, exclude_srcs, generic_out)\n\n"
            "  arch_out = []\n"
            "  error_count += find_out(\n"
            "      verbose, module_dir, arch_prefix, rel_glob, arch_excludes, arch_out)\n"
        )
        if old_excludes in kh_updated:
            kh_updated = kh_updated.replace(old_excludes, new_excludes, 1)

        old_bp_excl = (
            "    if exclude_srcs:\n"
            "      f.write('gen_headers_exclude_srcs_%s = [\\n' % header_arch)\n"
            "      for h in exclude_srcs:\n"
            "        f.write('    \"%s\",\\n' % os.path.join(generic_prefix, h))\n"
            "      f.write(']\\n')\n"
        )
        new_bp_excl = (
            "    if exclude_srcs or arch_excludes:\n"
            "      f.write('gen_headers_exclude_srcs_%s = [\\n' % header_arch)\n"
            "      for h in exclude_srcs:\n"
            "        f.write('    \"%s\",\\n' % os.path.join(generic_prefix, h))\n"
            "      for h in arch_excludes:\n"
            "        f.write('    \"%s\",\\n' % os.path.join(arch_prefix, h))\n"
            "      f.write(']\\n')\n"
        )
        if old_bp_excl in kh_updated:
            kh_updated = kh_updated.replace(old_bp_excl, new_bp_excl, 1)

        if kh_updated != kh_text:
            kernel_headers_py.write_text(kh_updated, encoding="utf-8", newline="\n")
            print(f"Patched sbox tools & Bionic UAPI exclusions in {kernel_headers_py}")
    if kernel_headers_py.exists() and asm_generic_kbuild.exists():
        for arch in ("arm", "arm64"):
            arch_uapi_dir = kernel_resolved / "arch" / arch / "include" / "uapi"
            arch_asm_kbuild = arch_uapi_dir / "asm" / "Kbuild"
            if not arch_asm_kbuild.exists():
                continue
            arch_headers = sorted(str(p) for p in arch_uapi_dir.rglob("*.h"))
            subprocess.run(
                [
                    sys.executable,
                    str(kernel_headers_py),
                    "--header_arch",
                    arch,
                    "--gen_dir",
                    str(kernel_resolved),
                    "--arch_asm_kbuild",
                    str(arch_asm_kbuild),
                    "--arch_include_uapi",
                    *arch_headers,
                    "--asm_generic_kbuild",
                    str(asm_generic_kbuild),
                    "blueprints",
                ],
                cwd=kernel_resolved,
                check=True,
            )
            print(f"Regenerated {kernel_resolved / f'gen_headers_{arch}.bp'} from LostPrime UAPI headers")

    # Export LostPrime techpack/audio/include/uapi in qti_kernel_headers for sm8150/audio (audio_effects.h, voice_params.h, etc.)
    kernel_bp = kernel_resolved / "Android.bp"
    if kernel_bp.exists():
        bp_text = kernel_bp.read_text(encoding="utf-8")
        if "techpack/audio/include/uapi" not in bp_text and 'name: "qti_kernel_headers",' in bp_text:
            bp_updated = bp_text.replace(
                '    name: "qti_kernel_headers",\n',
                '    name: "qti_kernel_headers",\n    export_include_dirs: ["techpack/audio/include/uapi"],\n',
                1,
            )
            kernel_bp.write_text(bp_updated, encoding="utf-8", newline="\n")
            print(f"Exported techpack/audio/include/uapi in {kernel_bp}")

    # Rename C23 keyword 'constexpr' in Linux 4.14 scripts/unifdef.c for Clang C23 host compilation
    unifdef_c = kernel_dir / "scripts" / "unifdef.c"
    if unifdef_c.exists():
        text = unifdef_c.read_text(encoding="utf-8")
        updated = re.sub(r"\bconstexpr\b", "is_constexpr", text)
        if updated != text:
            unifdef_c.write_text(updated, encoding="utf-8", newline="\n")
            print(f"Fixed C23 'constexpr' keyword collision in {unifdef_c}")

    # Disable uninitialized KernelSU & NoMount submodule hooks so defconfig & Kbuild succeed cleanly
    for kconfig_rel, source_entry in (
        ("drivers/Kconfig", 'source "drivers/kernelsu/Kconfig"'),
        ("fs/Kconfig", 'source "fs/nomount/Kconfig"'),
    ):
        kconfig_path = kernel_dir / kconfig_rel
        if kconfig_path.exists():
            text = kconfig_path.read_text(encoding="utf-8")
            updated = text.replace(f"{source_entry}\n", f"# {source_entry}\n")
            if updated != text:
                kconfig_path.write_text(updated, encoding="utf-8", newline="\n")
                print(f"Disabled missing submodule Kconfig in {kconfig_path}")

    for makefile_rel, obj_pattern in (
        ("drivers/Makefile", r"^obj-.*kernelsu/.*\n"),
        ("fs/Makefile", r"^obj-.*nomount/.*\n"),
    ):
        mk_path = kernel_dir / makefile_rel
        if mk_path.exists():
            text = mk_path.read_text(encoding="utf-8")
            updated = re.sub(obj_pattern, "", text, flags=re.MULTILINE)
            if updated != text:
                mk_path.write_text(updated, encoding="utf-8", newline="\n")
                print(f"Disabled missing submodule dir in {mk_path}")

    # Synthesize m51_defconfig for LostPrime kernel (sdmmagpie_defconfig + m51.config + ThinLTO + A17 PSI/MEMCG)
    configs_dir = kernel_dir / "arch" / "arm64" / "configs"
    base_defconfig = configs_dir / "sdmmagpie_defconfig"
    m51_fragment = configs_dir / "m51.config"
    m51_defconfig = configs_dir / "m51_defconfig"
    if base_defconfig.exists() and m51_fragment.exists():
        base_clean = re.sub(r"^(?:# )?CONFIG_KSU.*\n", "", base_defconfig.read_text(encoding="utf-8"), flags=re.MULTILINE).rstrip()
        combined = "\n".join(
            [
                base_clean,
                "",
                "# === LostPrime m51.config fragment ===",
                m51_fragment.read_text(encoding="utf-8").rstrip(),
                "",
                "# === ThinLTO & Android 17 lmkd/cgroup requirements ===",
                "CONFIG_THINLTO=y",
                "# CONFIG_LTO_NONE is not set",
                "CONFIG_LTO_CLANG=y",
                "CONFIG_PSI=y",
                "# CONFIG_PSI_DEFAULT_DISABLED is not set",
                "CONFIG_MEMCG=y",
                "CONFIG_MEMCG_SWAP=y",
                "CONFIG_SECCOMP=y",
                "CONFIG_SECCOMP_FILTER=y",
                "",
            ]
        )
        m51_defconfig.write_text(combined, encoding="utf-8", newline="\n")
        print(f"Synthesized LostPrime {m51_defconfig} from {base_defconfig.name} + {m51_fragment.name}")

    # Strip any previously injected soong_namespace from sm8150/display/Android.bp so sm8150/media still sees display_headers.
    sm8150_display_bp = aosp_root / "hardware" / "qcom-caf" / "sm8150" / "display" / "Android.bp"
    if sm8150_display_bp.exists():
        text = sm8150_display_bp.read_text(encoding="utf-8")
        cleaned = re.sub(r"^soong_namespace\s*\{[^}]*\}\s*\n*", "", text, flags=re.DOTALL)
        if cleaned != text:
            sm8150_display_bp.write_text(cleaned, encoding="utf-8", newline="\n")
            print(f"Removed soong_namespace from {sm8150_display_bp}")

    qcom_caf_common = aosp_root / "hardware" / "qcom-caf" / "common"
    if not qcom_caf_common.is_dir():
        return

    # Provide non-colliding alias header libs backed by kernel/samsung/a71's qti_kernel_headers
    # and keep qtiaudio config defaults; drop rfs_*/mountpoint/prebuilt_hidl/qti_kernel_headers.
    bp_path = qcom_caf_common / "Android.bp"
    if bp_path.exists():
        alias_names = (
            "audio_kernel_headers",
            "qti_audio_kernel_uapi",
            "qti_display_kernel_headers",
            "qti_ipa_kernel_headers",
            "smmu_proxy_uapi_header",
        )
        blocks = [
            "// Adapted for PenguinOS (backed by kernel/samsung/a71 qti_kernel_headers)",
            *(
                f'cc_library_headers {{\n'
                f'    name: "{name}",\n'
                f'    header_libs: ["qti_kernel_headers"],\n'
                f'    export_header_lib_headers: ["qti_kernel_headers"],\n'
                f'    vendor_available: true,\n'
                f'    recovery_available: true,\n'
                f'}}'
                for name in alias_names
            ),
            'soong_config_module_type {\n'
            '    name: "android_hardware_qtiaudio_config_default",\n'
            '    module_type: "cc_defaults",\n'
            '    config_namespace: "android_hardware_audio",\n'
            '    bool_variables: [\n'
            '        "run_64bit",\n'
            '    ],\n'
            '    properties: ["compile_multilib"],\n'
            '}\n\n'
            'android_hardware_qtiaudio_config_default {\n'
            '    name: "android_hardware_qtiaudio_config_defaults",\n'
            '    soong_config_variables: {\n'
            '        run_64bit: {\n'
            '            compile_multilib: "64",\n'
            '        },\n'
            '    },\n'
            '}',
        ]
        bp_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8", newline="\n")
        print(f"Rewrote {bp_path} without Lineage generated_kernel_header_defaults or duplicate modules")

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
        aosp_root / "vendor" / "qcom" / "opensource" / "display" / "Android.bp": (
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

    # Remove unused hardware/samsung modules whose Lineage/Pixel dependencies are absent in PenguinOS
    unused_hw_samsung_bps = (
        aosp_root / "hardware" / "samsung" / "aidl" / "livedisplay" / "Android.bp",
        aosp_root / "hardware" / "samsung" / "aidl" / "powershare" / "Android.bp",
        aosp_root / "hardware" / "samsung" / "aidl" / "touch" / "Android.bp",
        aosp_root / "hardware" / "samsung" / "aidl" / "usb" / "gadget" / "Android.bp",
        aosp_root / "hardware" / "samsung" / "packages" / "AdvancedDisplay" / "Android.bp",
        aosp_root / "hardware" / "samsung" / "packages" / "Doze" / "Android.bp",
    )
    for bp_file in unused_hw_samsung_bps:
        if bp_file.exists():
            bp_file.unlink()
            print(f"Removed unused {bp_file}")

    # Remove unused vendor/qcom/common display & gps-legacy blueprints (M51 uses sm8150 CAF + vendor/samsung)
    vqc_vendor = aosp_root / "vendor" / "qcom" / "common" / "vendor"
    for vqc_sub in ("display", "gps-legacy"):
        sub_dir = vqc_vendor / vqc_sub
        if sub_dir.is_dir():
            for bp_file in sub_dir.rglob("Android.bp"):
                bp_file.unlink()
                print(f"Removed unused {bp_file}")

    # Drop prebuilt vendor.qti.hardware.fm@1.0 in vendor/samsung/a71-common (collides with AOSPA hidl_interface)
    vendor_common_bp = aosp_root / "vendor" / "samsung" / "a71-common" / "Android.bp"
    if vendor_common_bp.exists():
        text = vendor_common_bp.read_text(encoding="utf-8")
        cleaned = re.sub(
            r'\ncc_prebuilt_library_shared \{\n    name: "vendor\.qti\.hardware\.fm@1\.0",.*?\n\}\n',
            "\n",
            text,
            flags=re.DOTALL,
        )
        if cleaned != text:
            vendor_common_bp.write_text(cleaned, encoding="utf-8", newline="\n")
            print(f"Removed duplicate vendor.qti.hardware.fm@1.0 prebuilt from {vendor_common_bp}")

    # Skip firmware_mnt / bt_firmware / dsp rules in AndroidBoardCommon.mk (already created by device/qcom/common/Android.bp mkdir.mk)
    board_common_mk = aosp_root / "vendor" / "qcom" / "opensource" / "core-utils" / "build" / "AndroidBoardCommon.mk"
    if board_common_mk.exists():
        text = board_common_mk.read_text(encoding="utf-8")
        updated = text.replace(
            "ALL_DEFAULT_INSTALLED_MODULES += $(FIRMWARE_MOUNT_POINT) \\\n",
            "ALL_DEFAULT_INSTALLED_MODULES += \\\n",
        )
        for var in ("FIRMWARE_MOUNT_POINT", "BT_FIRMWARE_MOUNT_POINT", "DSP_MOUNT_POINT"):
            updated = re.sub(rf'^\s*\$\({var}\)\s*\\?\n', "", updated, flags=re.MULTILINE)
            updated = re.sub(rf'^\$\({var}\):.*?(?=^\$\([A-Z_]+\):|\Z)', "", updated, flags=re.MULTILINE | re.DOTALL)
        if updated != text:
            board_common_mk.write_text(updated, encoding="utf-8", newline="\n")
            print(f"Removed duplicate mountpoint targets from {board_common_mk}")


def adapt_hw_samsung_camera(aosp_root: Path) -> None:
    """Fix Samsung camera common helper against Samsung's camera_common.h struct."""
    cam_mod = aosp_root / "hardware" / "samsung" / "aidl" / "camera" / "common" / "CameraModule.cpp"
    if cam_mod.is_symlink():
        target = cam_mod.resolve()
        if not target.exists():
            return
        content = target.read_text(encoding="utf-8")
        cam_mod.unlink()
        cam_mod.write_text(content, encoding="utf-8", newline="\n")
        print(f"Materialized {cam_mod} from symlink")
    elif cam_mod.exists():
        content = cam_mod.read_text(encoding="utf-8")
    else:
        return

    old_block = (
        "    int ret;\n"
        "    if (getModuleApiVersion() >= CAMERA_MODULE_API_VERSION_2_5 &&\n"
        "            mModule->get_camera_device_version != NULL) {\n"
        "        ret = mModule->get_camera_device_version(cameraId, version);\n"
        "    } else {\n"
        "        struct camera_info info;\n"
        "        ret = getCameraInfo(cameraId, &info);\n"
        "        if (ret == OK) {\n"
        "            *version = info.device_version;\n"
        "        }\n"
        "    }"
    )
    new_block = (
        "    struct camera_info info;\n"
        "    int ret = getCameraInfo(cameraId, &info);\n"
        "    if (ret == OK) {\n"
        "        *version = info.device_version;\n"
        "    }"
    )
    if old_block in content:
        cam_mod.write_text(content.replace(old_block, new_block, 1), encoding="utf-8", newline="\n")
        print(f"Removed AOSP get_camera_device_version usage from {cam_mod}")


def adapt_deprecated_ota(aosp_root: Path) -> None:
    """Restore removed ExtractPackageRecursive & dirUnlinkHierarchy helpers for deprecated-ota."""
    ota_dir = aosp_root / "bootable" / "deprecated-ota"
    install_cpp = ota_dir / "updater" / "install.cpp"
    if not install_cpp.exists():
        return
    if (ota_dir / ".git").exists():
        subprocess.run(
            ["git", "-C", str(ota_dir), "checkout", "--", "updater/install.cpp"],
            check=False,
        )
    content = install_cpp.read_text(encoding="utf-8")
    inc = '#include "otautil/ziputil.h"\n'
    if inc not in content:
        return
    helper = (
        "#include <dirent.h>\n"
        "#include <limits.h>\n\n"
        "// Inline helpers removed from AOSP 17 libotautil\n"
        "static int dirUnlinkHierarchy(const char* path) {\n"
        "  struct stat st;\n"
        "  if (lstat(path, &st) < 0) {\n"
        "    return -1;\n"
        "  }\n"
        "  if (!S_ISDIR(st.st_mode)) {\n"
        "    return unlink(path);\n"
        "  }\n"
        "  DIR* dir = opendir(path);\n"
        "  if (dir == nullptr) {\n"
        "    return -1;\n"
        "  }\n"
        "  int fail = 0;\n"
        "  errno = 0;\n"
        "  struct dirent* de;\n"
        "  while ((de = readdir(dir)) != nullptr) {\n"
        '    if (strcmp(de->d_name, "..") == 0 || strcmp(de->d_name, ".") == 0) {\n'
        "      continue;\n"
        "    }\n"
        "    char dn[PATH_MAX];\n"
        '    snprintf(dn, sizeof(dn), "%s/%s", path, de->d_name);\n'
        "    if (dirUnlinkHierarchy(dn) < 0) {\n"
        "      fail = 1;\n"
        "      break;\n"
        "    }\n"
        "    errno = 0;\n"
        "  }\n"
        "  if (fail || errno < 0) {\n"
        "    int save = errno;\n"
        "    closedir(dir);\n"
        "    errno = save;\n"
        "    return -1;\n"
        "  }\n"
        "  if (closedir(dir) < 0) {\n"
        "    return -1;\n"
        "  }\n"
        "  return rmdir(path);\n"
        "}\n\n"
        "static bool ExtractPackageRecursive(ZipArchiveHandle zip, const std::string& zip_path,\n"
        "                                    const std::string& dest_path,\n"
        "                                    const struct utimbuf* timestamp,\n"
        "                                    struct selabel_handle* sehnd) {\n"
        "  if (!zip_path.empty() && zip_path[0] == '/') {\n"
        '    LOG(ERROR) << "ExtractPackageRecursive(): zip_path must be relative: " << zip_path;\n'
        "    return false;\n"
        "  }\n"
        "  if (dest_path.empty() || dest_path[0] != '/') {\n"
        '    LOG(ERROR) << "ExtractPackageRecursive(): dest_path must be absolute: " << dest_path;\n'
        "    return false;\n"
        "  }\n"
        "  std::string target_dir = dest_path.back() == '/' ? dest_path : dest_path + '/';\n"
        "  std::string prefix_path = (!zip_path.empty() && zip_path.back() != '/') ? zip_path + '/' : zip_path;\n"
        "  void* cookie = nullptr;\n"
        '  if (StartIteration(zip, &cookie, prefix_path, "") != 0) {\n'
        '    LOG(ERROR) << "failed to start iterating zip entries.";\n'
        "    return false;\n"
        "  }\n"
        "  std::unique_ptr<void, decltype(&EndIteration)> guard(cookie, EndIteration);\n"
        "  ZipEntry64 entry;\n"
        "  std::string name;\n"
        "  constexpr mode_t kUnzipDirMode = 0755;\n"
        "  constexpr mode_t kUnzipFileMode = 0644;\n"
        "  while (Next(cookie, &entry, &name) == 0) {\n"
        "    CHECK_LE(prefix_path.size(), name.size());\n"
        "    std::string path = target_dir + name.substr(prefix_path.size());\n"
        "    if (path.back() == '/') {\n"
        "      continue;\n"
        "    }\n"
        "    if (mkdir_recursively(path, kUnzipDirMode, true, sehnd) != 0) {\n"
        '      LOG(ERROR) << "failed to create dir for " << path;\n'
        "      return false;\n"
        "    }\n"
        "    char* secontext = nullptr;\n"
        "    if (sehnd) {\n"
        "      selabel_lookup(sehnd, &secontext, path.c_str(), kUnzipFileMode);\n"
        "      setfscreatecon(secontext);\n"
        "    }\n"
        "    android::base::unique_fd fd(open(path.c_str(), O_CREAT | O_WRONLY | O_TRUNC, kUnzipFileMode));\n"
        "    if (secontext) {\n"
        "      freecon(secontext);\n"
        "      setfscreatecon(nullptr);\n"
        "    }\n"
        "    if (fd == -1) {\n"
        '      PLOG(ERROR) << "Can\'t create target file \\"" << path << "\\"";\n'
        "      return false;\n"
        "    }\n"
        "    int32_t err = ExtractEntryToFile(zip, &entry, fd);\n"
        "    if (err != 0) {\n"
        '      LOG(ERROR) << "Error extracting \\"" << path << "\\": " << ErrorCodeString(err);\n'
        "      return false;\n"
        "    }\n"
        "    if (fsync(fd) != 0 || (timestamp != nullptr && utime(path.c_str(), timestamp) != 0)) {\n"
        '      PLOG(ERROR) << "Error finalizing \\"" << path << "\\"";\n'
        "      return false;\n"
        "    }\n"
        "  }\n"
        "  return true;\n"
        "}\n"
    )
    install_cpp.write_text(content.replace(inc, helper, 1), encoding="utf-8", newline="\n")
    print(f"Inlined ExtractPackageRecursive & dirUnlinkHierarchy in {install_cpp}")

    # Prevent vendor_flash_recovery from ever overwriting TWRP/custom recovery on boot
    flash_rc = ota_dir / "applypatch" / "vendor_flash_recovery.rc"
    if flash_rc.exists():
        rc_text = flash_rc.read_text(encoding="utf-8")
        cleaned_rc = re.sub(
            r"^on property:persist\.vendor\.recovery_update=true\n\s+start vendor_flash_recovery\n?",
            "# Disabled to preserve custom recovery (TWRP)\n",
            rc_text,
            flags=re.MULTILINE,
        )
        if cleaned_rc != rc_text:
            flash_rc.write_text(cleaned_rc, encoding="utf-8", newline="\n")
            print(f"Disabled auto recovery overwrite trigger in {flash_rc}")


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
    adapt_hw_samsung_camera(args.aosp_root)
    adapt_deprecated_ota(args.aosp_root)
    ensure_barista_beans(args.aosp_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

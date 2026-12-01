#!/usr/bin/env bash
set -euo pipefail

AOSP_ROOT="${1:?Usage: $0 <aosp_root>}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Adapting device/samsung/a71-common for PenguinOS (celerity)..."
python3 "${REPO_ROOT}/scripts/adapt_a71_common.py" "${AOSP_ROOT}"

echo "==> Applying platform patches..."
for patch_dir in "${REPO_ROOT}/patches/"*; do
    [ -d "${patch_dir}" ] || continue
    rel_target="$(basename "${patch_dir}" | tr '_' '/')"
    # Map packages_modules_Connectivity -> packages/modules/Connectivity
    case "$(basename "${patch_dir}")" in
        packages_modules_Connectivity)
            rel_target="packages/modules/Connectivity"
            ;;
    esac

    target_path="${AOSP_ROOT}/${rel_target}"
    if [ ! -d "${target_path}" ]; then
        echo "WARN: Target directory ${target_path} not found, skipping ${patch_dir}"
        continue
    fi

    for p in "${patch_dir}"/*.patch; do
        [ -f "${p}" ] || continue
        echo "Applying $(basename "${p}") to ${rel_target}..."
        if git -C "${target_path}" apply --reverse --check "${p}" >/dev/null 2>&1; then
            echo "  Already applied, skipping."
        else
            if [ -d "${target_path}/.git" ]; then
                git -C "${target_path}" apply --3way "${p}" || git -C "${target_path}" apply "${p}"
            else
                # .repo may already have been deleted; apply directly with patch/git apply
                patch -d "${target_path}" -p1 --forward --batch < "${p}"
            fi
        fi
    done
done

echo "==> Running pre-build tree verification..."
python3 "${REPO_ROOT}/scripts/verify_tree.py" "${AOSP_ROOT}"

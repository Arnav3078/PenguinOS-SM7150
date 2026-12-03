#
# Copyright (C) 2024 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

-include device/samsung/a71-common/BoardConfigCommon.mk

DEVICE_PATH := device/samsung/m51

# Sepolicy (msmsteppe lives in lineage-24.0-legacy-um; exclude duplicate AOSPA sepolicy_vndr)
TARGET_EXCLUDE_QCOM_SEPOLICY := true
TARGET_SEPOLICY_DIR := msmsteppe
BOARD_VENDOR_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy/vendor
PRODUCT_PRIVATE_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy/private

# Kernel image must be set before legacy_definitions.mk (avoid Image.gz-dtb forcing APPEND_DTB=true)
BOARD_KERNEL_IMAGE_NAME := Image.gz

# WiFi (match AOSPA qti-wlan.mk explicit namespace syntax to avoid Kati/Soong duplicate)
BOARD_HOSTAPD_PRIVATE_LIB := //hardware/qcom/wlan/qcwcn/wpa_supplicant_8_lib:lib_driver_cmd_$(BOARD_WLAN_DEVICE)
BOARD_WPA_SUPPLICANT_PRIVATE_LIB := //hardware/qcom/wlan/qcwcn/wpa_supplicant_8_lib:lib_driver_cmd_$(BOARD_WLAN_DEVICE)

# Include AOSPA / PenguinOS board configuration (QCOM, Kernel, Soong)
include vendor/aospa/target/board/BoardConfigAOSPA.mk

# Temporary bring-up: boot permissive so keymaster/init/surfaceflinger avc denials don't block boot
BOARD_KERNEL_CMDLINE += androidboot.selinux=permissive

# Assert
TARGET_OTA_ASSERT_DEVICE := m51

# Board
TARGET_BOARD_NAME := SRPTD22A005

# Fingerprint: M51 uses side-mounted capacitive sensor (not UDFPS like A71)
TARGET_HAS_UDFPS := false

# Kernel (both LineageOS & AOSPA kernel variable names; synthesized from LostPrime sdmmagpie+m51)
TARGET_KERNEL_CONFIG := m51_defconfig
KERNEL_DEFCONFIG := m51_defconfig
TARGET_KERNEL_APPEND_DTB := false
KERNEL_LLVM_SUPPORT := true
KERNEL_CLANG_VERSION := r596125

# NFC
TARGET_HAVE_SEC_NFC := true

# Properties
TARGET_PRODUCT_PROP += $(DEVICE_PATH)/product.prop
TARGET_VENDOR_PROP += $(DEVICE_PATH)/vendor.prop

# Security Patch Level (matches M51 stock Android 12 vendor)
VENDOR_SECURITY_PATCH := 2024-05-01

# Get non-open-source specific aspects
include vendor/samsung/m51/BoardConfigVendor.mk

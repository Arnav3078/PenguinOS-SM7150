#
# Copyright (C) 2024 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

-include device/samsung/a71-common/BoardConfigCommon.mk

# Sepolicy (msmsteppe lives in lineage-24.0-legacy-um; exclude duplicate AOSPA sepolicy_vndr)
TARGET_EXCLUDE_QCOM_SEPOLICY := true
TARGET_SEPOLICY_DIR := msmsteppe
BOARD_VENDOR_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy/vendor

# Include AOSPA / PenguinOS board configuration (QCOM, Kernel, Soong)
include vendor/aospa/target/board/BoardConfigAOSPA.mk

DEVICE_PATH := device/samsung/m51

# Assert
TARGET_OTA_ASSERT_DEVICE := m51

# Board
TARGET_BOARD_NAME := SRPTD22A005

# Fingerprint: M51 uses side-mounted capacitive sensor (not UDFPS like A71)
TARGET_HAS_UDFPS := false

# Kernel (both LineageOS & AOSPA kernel variable names)
TARGET_KERNEL_CONFIG := m51_defconfig
KERNEL_DEFCONFIG := m51_defconfig
TARGET_KERNEL_APPEND_DTB := false
KERNEL_LLVM_SUPPORT := true

# NFC
TARGET_HAVE_SEC_NFC := true

# Page size: SM7150 / Linux 4.14 requires 4 KB pages
PRODUCT_MAX_PAGE_SIZE_SUPPORTED := 4096

# Properties
TARGET_PRODUCT_PROP += $(DEVICE_PATH)/product.prop
TARGET_VENDOR_PROP += $(DEVICE_PATH)/vendor.prop

# Security Patch Level (matches M51 stock Android 12 vendor)
VENDOR_SECURITY_PATCH := 2024-05-01

# Get non-open-source specific aspects
include vendor/samsung/m51/BoardConfigVendor.mk

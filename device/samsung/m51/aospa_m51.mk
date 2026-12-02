#
# Copyright (C) 2024 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

# Build PenguinOS with full GMS (GApps) by default; pass -l to rom-build.sh for Vanilla
TARGET_DISABLES_GMS ?= false

# Inherit from m51 device
$(call inherit-product, device/samsung/m51/device.mk)

# Inherit Project-PenguinOS (AOSPA) product configuration
$(call inherit-product, vendor/aospa/target/product/aospa-target.mk)

# M51 uses vendor/samsung/{a71-common,m51} + hardware/qcom-caf/sm8150 instead of AOSPA's barista-synced vendor/qcom/common/vendor
PRODUCT_SOURCE_ROOT_DIRS += -vendor/qcom/common/vendor

# Device identifier. This must come after all inclusions.
PRODUCT_NAME := aospa_m51
PRODUCT_DEVICE := m51
PRODUCT_BRAND := samsung
PRODUCT_MODEL := SM-M515F
PRODUCT_MANUFACTURER := samsung

# Boot animation resolution (1080x2400 panel)
TARGET_BOOT_ANIMATION_RES := 1080

# Use the latest approved GMS/stock identifiers (M51 latest stock Android 12)
PRODUCT_GMS_CLIENTID_BASE := android-samsung

PRODUCT_BUILD_PROP_OVERRIDES += \
    BuildDesc="m51nsxx-user 12 SP1A.210812.016 M515FXXS6DXE3 release-keys" \
    BuildFingerprint=samsung/m51nsxx/qssi:12/SP1A.210812.016/M515FXXS6DXE3:user/release-keys \
    DeviceProduct=m51nsxx \
    SystemName=m51nsxx

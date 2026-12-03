#
# Copyright (C) 2024 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

DEVICE_PATH := device/samsung/m51

# Platform (must be defined in device.mk before vendor/aospa inherits device/qcom/common)
TARGET_BOARD_PLATFORM := sm6150

# Inherit Common Device Tree
$(call inherit-product, device/samsung/a71-common/common.mk)

# Audio
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/rootdir/vendor/etc/mixer_paths_idp.xml:$(TARGET_COPY_OUT_VENDOR)/etc/mixer_paths_idp.xml \

# Fingerprint: Side-mounted capacitive FPS (explicitly not UDFPS)
TARGET_HAS_UDFPS := false

# NFC
PRODUCT_PACKAGES += \
    android.hardware.nfc@1.2-service.samsung \

PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/rootdir/vendor/etc/libnfc-sec-vendor.conf:$(TARGET_COPY_OUT_VENDOR)/etc/libnfc-sec-vendor.conf \
    $(DEVICE_PATH)/rootdir/vendor/etc/libnfc-nci.conf:$(TARGET_COPY_OUT_VENDOR)/etc/libnfc-nci.conf \

# Overlays
PRODUCT_PACKAGE_OVERLAYS += \
    $(DEVICE_PATH)/overlay \

# Ramdisk
PRODUCT_PACKAGES += \
    init.m51.rc \

# Soong Namespaces
PRODUCT_SOONG_NAMESPACES += \
    $(DEVICE_PATH) \
    hardware/qcom-caf/sm8150 \
    vendor/qcom/opensource/display \

# Linux 4.14 RmNet data netlink API for stock QCOM blobs (adpl, etc.)
$(call soong_config_set_bool,rmnetctl,old_rmnet_data,true)

# Linux 4.14 legacy /dev/ion ABI for QSEEComAPI / keymaster (Android 17 defaults libion to stub ion.c)
$(call soong_config_set_bool,libion,legacy_impl,true)

# Enable Gralloc4 (@4.0::IAllocator/default) in hardware/qcom-caf/sm8150/display/gralloc
$(call soong_config_set,qtidisplay,gralloc4,true)

# Android 17 drops Linux 4.14 from framework kernel FCMs; keep HAL VINTF enforcement active
PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS := false

# Override uname version seen by NetBpfLoad/BpfHandler for LostPrime 4.14 + 5.4 BPF backport
# Also mirror auditd avc denials to dmesg/console-ramoops for bring-up debugging
PRODUCT_SYSTEM_PROPERTIES += \
    ro.bpf.kver_override=5.4.186 \
    ro.logd.auditd.dmesg=true

# Get non-open-source specific aspects
$(call inherit-product, vendor/samsung/m51/m51-vendor.mk)

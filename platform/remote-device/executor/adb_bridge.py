#!/usr/bin/env python3
"""Owner-consented Android ADB bridge for Shopnoltd.

Runs on a trusted Windows/Linux host with an already paired ADB device.
It reuses the Shopnoltd executor's HMAC enrollment/heartbeat/job protocol,
but advertises the attached target as Android. Only fixed read-only ADB
operations are exposed; this module never accepts shell text from the gateway.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import agent as executor

ADB_PATH = os.getenv("SHOPNOLTD_ADB_PATH") or shutil.which("adb") or "adb"
ADB_SERIAL = os.getenv("SHOPNOLTD_ADB_SERIAL", "").strip()
ADB_TIMEOUT = 15


def adb(args: list[str], timeout: int = ADB_TIMEOUT) -> dict:
    command = [ADB_PATH]
    if ADB_SERIAL:
        command += ["-s", ADB_SERIAL]
    command += args
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=timeout, shell=False, check=False)
        return {
            "returncode": result.returncode,
            "stdout": result.stdout[-12000:],
            "stderr": result.stderr[-4000:],
        }
    except subprocess.TimeoutExpired:
        return {"returncode": 124, "stdout": "", "stderr": "ADB operation timed out"}
    except OSError as exc:
        return {"returncode": 127, "stdout": "", "stderr": str(exc)[:1000]}


def require_device() -> None:
    if not ADB_SERIAL:
        raise RuntimeError("Set SHOPNOLTD_ADB_SERIAL to the exact owner-authorized device serial; refusing implicit device selection.")
    state = adb(["get-state"])
    if state["returncode"] != 0 or state["stdout"].strip() != "device":
        raise RuntimeError("No authorized ADB device is connected; pair and authorize it on the Android device first.")


def prop(name: str) -> str:
    result = adb(["shell", "getprop", name])
    if result["returncode"] != 0:
        raise RuntimeError(result["stderr"] or "ADB getprop failed")
    return result["stdout"].strip()[:300]


def android_info() -> dict:
    require_device()
    return {
        "transport": "adb",
        "model": prop("ro.product.model"),
        "manufacturer": prop("ro.product.manufacturer"),
        "android_release": prop("ro.build.version.release"),
        "sdk": prop("ro.build.version.sdk"),
        "abi": prop("ro.product.cpu.abi"),
        "device": prop("ro.product.device"),
    }


def battery_info() -> dict:
    require_device()
    result = adb(["shell", "dumpsys", "battery"])
    if result["returncode"] != 0:
        raise RuntimeError(result["stderr"] or "ADB battery query failed")
    parsed = {}
    for line in result["stdout"].splitlines():
        if ":" not in line:
            continue
        key, value = line.strip().split(":", 1)
        key = key.strip().lower().replace(" ", "_")
        value = value.strip()
        if key in {"level", "status", "health", "temperature", "voltage", "present"}:
            parsed[key] = value
    return parsed


def network_info() -> dict:
    require_device()
    result = adb(["shell", "ip", "-brief", "addr", "show"])
    if result["returncode"] != 0:
        # Android builds may not expose ip; do not fall back to arbitrary shell.
        return {"available": False, "reason": result["stderr"][:500]}
    return {"interfaces": result["stdout"][-6000:]}


def storage_info() -> dict:
    require_device()
    result = adb(["shell", "df", "-h", "/data"])
    if result["returncode"] != 0:
        raise RuntimeError(result["stderr"] or "ADB storage query failed")
    return {"data_partition": result["stdout"][-3000:]}


def main() -> None:
    # Reuse the existing signed executor protocol and secure credential storage.
    # The bridge host remains Windows/Linux; the enrolled target is Android.
    executor.reported_platform = lambda: "Android"
    executor.OPERATIONS = {
        "system.info": android_info,
        "android.info": android_info,
        "android.battery": battery_info,
        "android.network": network_info,
        "android.storage": storage_info,
    }
    require_device()  # Never consume a one-time enrollment token unless ADB is already authorized.
    executor.main()


if __name__ == "__main__":
    main()

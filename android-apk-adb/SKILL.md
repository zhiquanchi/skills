---
name: android-apk-adb
description: Install and exercise a completed Android APK on an Android device connected over adb. Use after an APK build or when the user asks to install, launch, inspect, or smoke-test an app through adb.
metadata:
  short-description: Install and test APKs with adb
---

# Android APK install and test

Use this skill after locating a completed APK. Prefer the Android SDK's `adb` command line to determine connection and device state and to collect app/device information. Avoid screenshots unless visual behavior is needed to answer the user's request or diagnose a problem.

## Workflow

1. Locate the APK from the build output or the path the user provided. If there are multiple variants, use the build configuration/output context to choose the intended one; don't guess between materially different flavors or debug/release artifacts.
2. Check that `adb` is available, then run `adb devices -l`. Treat only devices with state `device` as ready. `offline` and `unauthorized` devices are not installable; report the state and actionable next step. If no device is ready, report that and stop device operations. Never try to bypass an authorization prompt.
3. If exactly one ready device is present, use it. If more than one is ready, identify them from `adb devices -l` and select the device already named or implied by the user's request. If no target can be inferred, ask which serial to use before installing. Scope every command with `adb -s SERIAL` when more than one device is attached, and prefer doing so consistently once a target is selected.
4. Install with `adb -s SERIAL install -r /path/to/app.apk` (or `adb install -r` for a single device). `-r` preserves app data when updating an existing install. Do not uninstall, clear app data, grant special permissions, or alter device settings unless the user requested that action or the test explicitly requires it and the user authorized it.
5. Determine the package name and launchable activity from project/build metadata or installed package metadata. Prefer known project configuration; use documented adb shell commands such as `pm list packages`, `pm path PACKAGE`, and `cmd package resolve-activity --brief -c android.intent.category.LAUNCHER PACKAGE` where supported. Launch with `adb shell am start -n PACKAGE/ACTIVITY` once the target is clear.
6. Exercise the requested behavior or run a bounded smoke test: launch, inspect startup and relevant state, and check for crashes. Use `adb logcat` with a bounded time window or filters (for example `adb logcat -d -t 300` and `adb logcat -d -s AndroidRuntime:E`) rather than dumping unlimited logs. Prefer shell-readable state such as `dumpsys activity`, `dumpsys package`, and `pm` output. Keep the test within the user's requested scope; don't invent destructive or account-changing flows.
7. Report the APK path, selected device model/serial as useful, install result, actions performed, and any observed failure. Distinguish confirmed behavior from unverified behavior. Do not claim broad functional coverage from a launch smoke test.

## Evidence and screenshots

Use adb's documented commands for device, package, activity, and log information wherever they answer the question. Capture a screenshot only when visual appearance, layout, or a visual-only bug is being evaluated, or when text/state cannot be reliably inspected through adb. If a screenshot is needed, use `adb exec-out screencap -p > screenshot.png` and place the artifact in the task's output location; avoid capturing personal or sensitive on-screen content unless necessary.

## Command reference

- `adb devices -l` — enumerate devices and connection states.
- `adb -s SERIAL get-state`, `adb -s SERIAL shell getprop ro.product.model` — confirm target and model.
- `adb -s SERIAL install -r APK` — install/update APK.
- `adb -s SERIAL shell pm path PACKAGE` — confirm installed package location.
- `adb -s SERIAL shell cmd package resolve-activity --brief -c android.intent.category.LAUNCHER PACKAGE` — resolve launcher activity (Android versions may vary).
- `adb -s SERIAL shell am start -n PACKAGE/ACTIVITY` — launch a known component.
- `adb -s SERIAL logcat -d -t 300` — retrieve a bounded recent log; use `-s AndroidRuntime:E` for focused crash evidence.

If a command is unavailable on the connected Android version, use an equivalent documented adb/Android shell command and state any limitation. Do not rely on screenshots as the default way to learn device or app state.

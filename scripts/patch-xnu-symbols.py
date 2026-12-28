#!/usr/bin/env python3
"""Patch the sibling UniXNU checkout's xnu_symbols for LTO kernel builds.

With CONFIG_XNU_BUILD_LTO the bootstrap pass leaves compile records and
objects next to the LTO objects, and neither link.filelist nor a recorded
checkpoint kernel exists when the archive builders run, so the stock
kernel_names() dies with "No XNU symbol names" (package run 52253955393,
archive-01-build-corecrypto-14). Append an override that falls back to a
recursive scan of the object directory.
"""
from pathlib import Path

target = Path(__file__).resolve().parent.parent.parent / "UniXNU/scripts/xnu_symbols.py"
marker = "# muyu: LTO fallback for kernel_names"
text = target.read_text()
if marker not in text:
    target.write_text(text + '''
# muyu: LTO fallback for kernel_names
def kernel_names(root=None, global_only=True, *_args, **_kwargs):
    root = Path(root) if root is not None else Path.cwd()
    checkpoint = root / "build/xnu/checkpoints/native-4k-user-abi/kernel.macho"
    if checkpoint.is_file():
        return defined_names([checkpoint], global_only)
    obj = root / OBJ
    paths = [p for p in obj.rglob("*.o") if p.name != "justlto.o"]
    if not paths:
        paths = [p.with_suffix("") for p in obj.rglob("*.o.json")]
    # llvm-nm exits 1 if any object has no (global) symbols (e.g. empty
    # exclaves_* objects), so scan in chunks and skip such objects.
    names = set()
    for i in range(0, len(paths), 256):
        chunk = paths[i:i + 256]
        try:
            names.update(defined_names(chunk, global_only))
        except subprocess.CalledProcessError:
            for p in chunk:
                try:
                    names.update(defined_names([p], global_only))
                except subprocess.CalledProcessError:
                    pass
    if not names:
        raise SystemExit("No XNU symbol names: run the kernel pass first (it writes link.filelist)")
    return names
''')
print(f"patched {target}")

# --- muyu: storage adapter UkeLastLog support ---
# The pinned UniXNU adapter unconditionally requires sheng's package/BootLog.c
# (and BootProcessWorker.c / BootDiagExport.c), which this board does not ship:
# its writer is package/UkeLastLog.c. Port the newer adapter's optional-source
# logic: prefer BootLog when present, otherwise compile UkeLastLog +
# CrashLogProbe into the storage archive and define boot_log_rounds.
storage_target = Path(__file__).resolve().parent.parent.parent / "UniXNU/scripts/build-sheng-source-storage.py"
storage_marker = "# muyu: UkeLastLog storage writer"
storage_text = storage_target.read_text()
if storage_marker not in storage_text:
    replacements = [
        (
            "        parser.error(f'{relative} not found under the device or build tree')\n",
            "        parser.error(f'{relative} not found under the device or build tree')\n"
            "\n"
            "    def optional_source(relative):\n"
            "        for directory in package_dirs + [device, tree]:\n"
            "            candidate = directory / relative\n"
            "            if candidate.is_file():\n"
            "                return candidate\n"
            "        return None\n",
        ),
        (
            "    boot_log_defaults.write_text(weak_defaults(device_source('BootLog.c')))\n",
            "    boot_log = optional_source('BootLog.c')\n"
            "    uke_log = optional_source('UkeLastLog.c') if boot_log is None else None\n"
            "    if boot_log is not None:\n"
            "        boot_log_defaults.write_text(weak_defaults(boot_log))\n"
            "    else:\n"
            "        boot_log_defaults.write_text('#include <stdint.h>\\nvolatile uint32_t boot_log_rounds;\\n')\n",
        ),
        (
            "    bsd_sources = {'BootWatchdogPolicy.c', 'BootDiagExport.c', 'WifiFirmware.c', 'BluetoothFirmware.c'}\n",
            "    bsd_sources = {'BootWatchdogPolicy.c', 'BootDiagExport.c', 'CrashLogProbe.c', 'WifiFirmware.c', 'BluetoothFirmware.c'}\n",
        ),
        (
            "             '-DNATIVE_VERIFIED_BLOCK_MULTI_POLICY=1', '-DNATIVE_VERIFIED_POLICY_HANDOFF=1']\n",
            "             '-DNATIVE_VERIFIED_BLOCK_MULTI_POLICY=1', '-DNATIVE_VERIFIED_POLICY_HANDOFF=1']\n"
            "    if uke_log is not None:\n"
            "        flags.append('-DUKE_SOURCE_STORAGE_LOG=1')\n",
        ),
        (
            "               device_source('SourceRootBinding.cpp'), device_source('BootLog.c'), boot_log_defaults, device_source('BootReset.c'),\n",
            "               device_source('SourceRootBinding.cpp'), boot_log_defaults,\n"
            "               *[source for source in (boot_log, optional_source('BootReset.c')) if source is not None],\n",
        ),
        (
            "               ROOT / 'kits/VerifiedRoot/adapters/xnu_crypto.c', anchor]\n",
            "               ROOT / 'kits/VerifiedRoot/adapters/xnu_crypto.c', anchor]\n"
            "    if uke_log is not None:\n"
            "        sources += [uke_log, device_source('CrashLogProbe.c')]\n",
        ),
        (
            "        sources += [device_source(name) for name in\n"
            "                    ('BootProcessProbe.c', 'BootUiTraceProbe.c', 'BootProcessWorker.c')]\n",
            "        probes = ('BootProcessWorker.c',) if uke_log is not None else ('BootProcessProbe.c', 'BootUiTraceProbe.c', 'BootProcessWorker.c')\n"
            "        sources += [source for source in (optional_source(name) for name in probes) if source is not None]\n",
        ),
        (
            "        sources.append(device_source('BootDiagExport.c'))\n",
            "        for name in ('BootDiagExport.c', 'WifiFirmware.c', 'BluetoothFirmware.c'):\n"
            "            export = optional_source(name)\n"
            "            if export is not None:\n"
            "                sources.append(export)\n",
        ),
        ("        sources.append(device_source('WifiFirmware.c'))\n", ""),
        ("        sources.append(device_source('BluetoothFirmware.c'))\n", ""),
        (
            "    latency = next((directory / 'BootLatencyTrace.c' for directory in package_dirs\n",
            "    latency = next((directory / 'BootLatencyTrace.c' for directory in package_dirs if uke_log is None\n",
        ),
        (
            "        result = subprocess.run(command, cwd=record['directory'], text=True,\n",
            "        if source.name == 'UkeLastLog.c':\n"
            "            command.append('-mstrict-align')\n"
            "        result = subprocess.run(command, cwd=record['directory'], text=True,\n",
        ),
    ]
    for old, new in replacements:
        assert storage_text.count(old) == 1, f"storage adapter patch anchor not unique: {old!r}"
        storage_text = storage_text.replace(old, new)
    storage_target.write_text(storage_text + "\n" + storage_marker + "\n")
print(f"patched {storage_target}")

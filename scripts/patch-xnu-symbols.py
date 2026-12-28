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
    names = defined_names(paths, global_only)
    if not names:
        raise SystemExit("No XNU symbol names: run the kernel pass first (it writes link.filelist)")
    return names
''')
print(f"patched {target}")

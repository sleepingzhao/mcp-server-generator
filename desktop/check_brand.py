"""Verify the actual GUI resource in a finished ZIP, without executing any program."""
import plistlib
import struct
import zipfile
from pathlib import Path


def pe_icons(exe):
    """Return named PE resource types (the GUI must have RT_ICON and RT_GROUP_ICON)."""
    def u16(offset):
        return struct.unpack_from("<H", exe, offset)[0]
    def u32(offset):
        return struct.unpack_from("<I", exe, offset)[0]
    pe = u32(60)
    assert exe[:2] == b"MZ" and exe[pe:pe + 4] == b"PE\0\0"
    opt = pe + 24
    assert u16(opt) == 0x20b  # PE32+ (x64)
    rva = u32(opt + 112 + 16)
    section = opt + u16(pe + 20)
    for i in range(u16(pe + 6)):
        s = section + 40 * i
        va, raw = u32(s + 12), u32(s + 20)
        if va <= rva < va + max(u32(s + 8), u32(s + 16)):
            r = raw + rva - va
            return {u32(r + 16 + j * 8) for j in range(u16(r + 12) + u16(r + 14))}
    return set()


def validate(zip_path, sku, name, mac):
    reference = Path(__file__).parent / "brand" / ("client" if sku == "client" else "studio")
    with zipfile.ZipFile(zip_path) as z:
        if mac:
            base = name + ".app/Contents/"
            pl = plistlib.loads(z.read(base + "Info.plist"))
            assert pl["CFBundleDisplayName"] == pl["CFBundleName"] == pl["CFBundleExecutable"] == name
            assert pl["CFBundleIconFile"] == "AppIcon.icns"
            assert z.read(base + "Resources/AppIcon.icns") == reference.with_suffix(".icns").read_bytes()
        else:
            exe = z.read(name + "/" + name + ".exe")
            assert {3, 14} <= pe_icons(exe), "missing native executable icon"
            assert z.read(name + "/AppIcon.ico") == reference.with_suffix(".ico").read_bytes()
            image = reference.with_suffix(".ico").read_bytes()
            # Match the exact 256px PNG resource embedded by /win32icon.
            last = 6 + (struct.unpack_from("<H", image, 4)[0] - 1) * 16
            length, off = struct.unpack_from("<II", image, last + 8)
            assert image[off:off + length] in exe, "wrong embedded icon image"

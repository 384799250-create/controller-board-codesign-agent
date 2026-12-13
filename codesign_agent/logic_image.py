"""Verify the actual output GPIO table in this ESP32-S3 ELF and its linked flash image."""
import hashlib
import struct

from .production import need


def _slice(data, offset, size):
    need(0 <= offset <= len(data) and 0 <= size <= len(data) - offset, "Truncated firmware artifact")
    return data[offset:offset+size]


def _table(elf, symbol):
    need(elf[:6] == b"\x7fELF\x01\x01" and elf[16:20] == b"\x02\x00\x5e\x00",
         "Expected linked little-endian Xtensa ELF32")
    offsets = struct.unpack("<I", _slice(elf, 32, 4))[0]
    width, count = struct.unpack("<HH", _slice(elf, 46, 4))
    need(width == 40 and 0 < count <= 1024, "Unexpected ELF section table")
    sections = list(struct.iter_unpack("<10I", _slice(elf, offsets, count * width)))
    matches = []
    for section in sections:
        if section[1] != 2:
            continue
        need(section[9] == 16 and section[5] % 16 == 0 and section[6] < count, "Invalid symbol table")
        strings = sections[section[6]]
        names = _slice(elf, strings[4], strings[5])
        symbols = _slice(elf, section[4], section[5])
        for pos, addr, size, info, _, index in struct.iter_unpack("<IIIBBH", symbols):
            if not names.startswith(symbol + b"\0", pos):
                continue
            need(info & 15 == 1 and size == 16 and 0 < index < count, "Wrong linked configuration object")
            target = sections[index]
            delta = addr - target[3]
            need(target[1] == 1 and target[2] & 2 and 0 <= delta <= target[5] - size, "GPIO table outside section")
            matches.append((addr, _slice(elf, target[4] + delta, size)))
    need(len(matches) == 1, "Missing or ambiguous configuration table in unstripped ELF")
    return matches[0]


def verify_application(elf, app, outputs, *, expansion=False):
    """Match the named object in the ELF to exactly one mapped ESP image segment."""
    need(len(app) >= 288 and app[:1] == b"\xe9" and app[2:4] == (b"\x02\x4f" if expansion else b"\x02\x3f") and app[12:14] == b"\x09\x00"
         and 0 < app[1] <= 16 and app[23] == 1 and app[32:36] == b"\x32\x54\xcd\xab",
         "Expected matching ESP32-S3 app with DIO/80MHz boot header")
    need(hashlib.sha256(app[:-32]).digest() == app[-32:], "Appended image hash mismatch")
    need(hashlib.sha256(elf).digest() == app[176:208], "Firmware was built from a different ELF")
    address, raw = _table(elf, b"i2c_profile" if expansion else b"output_pins")
    need(list(struct.unpack("<4I", raw)) == list(outputs), "Compiled GPIO table differs from actual PCB")
    matches, cursor = [], 24
    for _ in range(app[1]):
        start, size = struct.unpack("<II", _slice(app, cursor, 8))
        data = _slice(app, cursor + 8, size)
        if start <= address < start + size:
            matches.append(_slice(data, address - start, 16))
        cursor += size + 8
    need(cursor <= len(app)-33 and matches == [raw], "GPIO table in BIN does not match linked ELF")
    return {"app_sha256": hashlib.sha256(app).hexdigest(), "elf_sha256": hashlib.sha256(elf).hexdigest(),
            ("i2c_table_address" if expansion else "gpio_table_address"): hex(address),
            ("i2c_profile" if expansion else "outputs"): list(outputs), "app_bytes": len(app),
            "version": app[48:80].split(b"\0")[0].decode("ascii"),
            "project": app[80:112].split(b"\0")[0].decode("ascii")}


def merge(build, outputs, *, expansion=False):
    """Build the bounded memory image without touching serial ports or rewriting ROM headers."""
    elf = (build / "firmware.elf").read_bytes()
    app = (build / "firmware.bin").read_bytes()
    boot = (build / "bootloader.bin").read_bytes()
    partitions = (build / "partitions.bin").read_bytes()
    result = verify_application(elf, app, outputs, expansion=expansion)
    need(result["project"] == ("kit_thermometer" if expansion else "mixed_controller") and len(app) <= 0x300000, "Wrong application or size")
    _check_boot_partitions(boot, partitions, expansion=expansion)
    image = boot.ljust(0x8000, b"\xff") + partitions.ljust(0x8000, b"\xff") + app
    return image, {**result, "offsets": {"bootloader.bin": 0, "partitions.bin": 32768, "firmware.bin": 65536},
                   "merged_sha256": hashlib.sha256(image).hexdigest(),
                   "flash_bytes": 16777216 if expansion else 8388608, "rom_header": "DIO 80MHz", "runtime": "QIO 80MHz / 8MiB octal PSRAM"}


def verify_merged(elf, firmware, outputs, *, expansion=False):
    """Check all three regions of the actual Wokwi image, including erased gaps."""
    boot_area = _slice(firmware, 0, 0x8000)
    # The bootloader's segment count determines the aligned checksum and SHA end.
    need(boot_area[23] == 1 and 0 < boot_area[1] <= 16, "Invalid bootloader header")
    cursor = 24
    for _ in range(boot_area[1]):
        _, size = struct.unpack("<II", _slice(boot_area, cursor, 8))
        cursor += size + 8
    length = (cursor // 16 + 1) * 16 + 32
    boot = _slice(boot_area, 0, length)
    need(boot_area[length:] == b"\xff" * (0x8000 - length)
         and firmware[0x8c00:0x10000] == b"\xff" * 0x7400, "Unexpected data in erased flash gaps")
    _check_boot_partitions(boot, _slice(firmware, 0x8000, 3072), expansion=expansion)
    details = verify_application(elf, firmware[0x10000:], outputs, expansion=expansion)
    need(details["project"] == ("kit_thermometer" if expansion else "mixed_controller") and details["app_bytes"] <= 0x300000,
         "Wrong target application or size")
    return details


def _check_boot_partitions(boot, partitions, *, expansion=False):
    need(256 < len(boot) <= 0x8000 and boot[0] == 0xe9 and boot[2:4] == (b"\x02\x4f" if expansion else b"\x02\x3f") and
         boot[12:14] == b"\x09\x00" and hashlib.sha256(boot[:-32]).digest() == boot[-32:],
         "Bad bootloader profile or image hash")
    expected = [(1, 2, 0x9000, 0x6000, b"nvs"), (1, 1, 0xf000, 0x1000, b"phy_init"),
                (0, 0, 0x10000, 0x300000, b"factory")]
    for i, row in enumerate(expected):
        magic, kind, sub, start, size, name, flags = struct.unpack("<HBBII16sI", _slice(partitions, i*32, 32))
        need(magic == 0x50aa and not flags and (kind, sub, start, size, name.rstrip(b"\0")) == row,
             "Unexpected partition layout")
    need(len(partitions) == 3072 and partitions[96:112] == b"\xeb\xeb" + b"\xff" * 14
         and hashlib.md5(partitions[:96]).digest() == partitions[112:128]
         and partitions[128:] == b"\xff" * (3072-128), "Partition checksum or table length differs")

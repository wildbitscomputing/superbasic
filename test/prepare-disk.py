#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "pyfatfs",
#     "setuptools==80.4.0",
# ]
# ///

import struct
import tempfile
from pathlib import Path

from pyfatfs import PyFat, PyFatFS

TESTS_DIR = Path(__file__).parent.resolve()
WORKING_DIR = TESTS_DIR / ".output"

MBR_SIZE = 512
DEFAULT_OFFSET_SECTORS = 2048  # 1 MiB with 512-byte sectors


def create_fat32_image(*, disk_image_path: Path, size_mb: int = 64, label: str) -> None:
    """Create an empty FAT32 volume image of the requested size at the given path"""
    size_bytes = size_mb * 1024 * 1024
    with open(disk_image_path, "wb") as file_handle:
        file_handle.seek(size_bytes - 1)
        file_handle.write(b"\0")

    fat_file = PyFat.PyFat()
    try:
        fat_file.mkfs(
            disk_image_path,
            size=size_bytes,
            fat_type=PyFat.PyFat.FAT_TYPE_FAT32,
            label=label,
        )
    except Exception as exception:
        raise RuntimeError("Error initializing FAT filesystem", exception)
    finally:
        fat_file.close()


def read_uint16(src: bytes, offset: int) -> int:
    return struct.unpack_from("<H", src, offset)[0]


def read_uint32(src: bytes, offset: int) -> int:
    return struct.unpack_from("<I", src, offset)[0]


def write_uint32(dst: bytearray, offset: int, value: int) -> None:
    struct.pack_into("<I", dst, offset, value)


def read_bpb_fields(vbr: bytes):
    """Read the FAT32 BIOS Parameter Block (BPB) from the volume boot sector"""

    if len(vbr) < 90:
        raise ValueError("Boot sector too short")

    # see https://www.pcjs.org/documents/papers/microsoft/MS_FAT_OVERVIEW_103-2000-12-06.pdf#page=9
    # fmt: off
    bytes_per_sector        = read_uint16(vbr, 11)
    sectors_per_cluster     = vbr[13]
    reserved_sector_count   = read_uint16(vbr, 14)
    num_fats                = vbr[16]
    totsec16                = read_uint16(vbr, 19)
    media                   = vbr[21]
    fatsz16                 = read_uint16(vbr, 22)
    sectors_per_track       = read_uint16(vbr, 24)
    num_heads               = read_uint16(vbr, 26)
    hidden_sectors          = read_uint32(vbr, 28)
    totsec32                = read_uint32(vbr, 32)
    fatsz32                 = read_uint32(vbr, 36)
    # fmt: on

    # basic sanity checks
    if bytes_per_sector not in (512, 1024, 2048, 4096):
        raise ValueError(f"Unexpected bytes/sector: {bytes_per_sector}")

    if totsec16 != 0:
        raise ValueError("Invalid FAT32 BPB: `totsec16` must be zero")

    total_sectors = totsec32
    if total_sectors == 0:
        raise ValueError("Invalid FAT BPB: `totsec32` must be non-zero")

    return {
        "bytes_per_sector": bytes_per_sector,
        "sectors_per_cluster": sectors_per_cluster,
        "reserved_sector_count": reserved_sector_count,
        "num_fats": num_fats,
        "fatsz_sectors": fatsz32 if fatsz16 == 0 else fatsz16,
        "media": media,
        "sectors_per_track": sectors_per_track,
        "num_heads": num_heads,
        "hidden_sectors": hidden_sectors,
        "total_sectors": total_sectors,
    }


def build_mbr(*, part_lba_start: int, part_sectors: int) -> bytes:
    """Build a legacy MBR with one FAT32 LBA partition"""

    PARTITION_TYPE = 0x0C  # FAT32 with LBA addressing
    CHS_PLACEHOLDER = [
        0xFE,
        0xFF,
        0xFF,
    ]  # (cylinder, head, and sector) address placeholder

    def partition_entry(*, start: int, sectors: int) -> bytearray:
        # partition entry, see
        # https://uefi.org/specs/UEFI/2.11/05_GUID_Partition_Table_Format.html#legacy-mbr-partition-record
        entry = bytearray(16)
        # fmt: off
        entry[0] = 0x00                     # non-bootable partition
        entry[1:4] = CHS_PLACEHOLDER        # CHS partition start (unused)
        entry[4] = PARTITION_TYPE           # partition type
        entry[5:8] = CHS_PLACEHOLDER        # CHS partition end (unused)
        write_uint32(entry, 8, start)       # LBA start
        write_uint32(entry, 12, sectors)    # sectors in partition
        # fmt: on
        return entry

    # see https://uefi.org/specs/UEFI/2.11/05_GUID_Partition_Table_Format.html#legacy-mbr
    PARTITION_RECORD_START = 446
    SIGNATURE_OFFSET = 510

    mbr = bytearray(MBR_SIZE)

    # first 16-byte partition entry
    mbr[PARTITION_RECORD_START : PARTITION_RECORD_START + 16] = partition_entry(
        start=part_lba_start, sectors=part_sectors
    )

    # signature
    mbr[SIGNATURE_OFFSET : SIGNATURE_OFFSET + 2] = [0x55, 0xAA]

    return bytes(mbr)


def patch_hidden_sectors(*, vbr: bytes, hidden: int) -> bytes:
    """Set `BPB_HiddSec` field to the number of disk sectors before the FAT32 volume"""

    # see https://www.pcjs.org/documents/papers/microsoft/MS_FAT_OVERVIEW_103-2000-12-06.pdf#page=10
    BPB_HIDDSEC_OFFSET = 28

    vbr2 = bytearray(vbr)
    write_uint32(vbr2, BPB_HIDDSEC_OFFSET, hidden)
    return bytes(vbr2)


def create_mbr_image(
    *,
    src_image_path: Path,
    dst_image_path: Path,
    offset_sectors: int = DEFAULT_OFFSET_SECTORS,
):
    """Wrap the FAT32 volume in a whole-disk, MAME-compatible image"""

    raw = src_image_path.read_bytes()
    if len(raw) < 512:
        raise RuntimeError("Input image too small (need at least 512 bytes)")

    vbr = raw[:512]
    bpb = read_bpb_fields(vbr)
    bps = bpb["bytes_per_sector"]

    if len(raw) % bps != 0:
        raise RuntimeError(f"Input size {len(raw)} not multiple of bytes/sector {bps}")

    fs_total_sectors = len(raw) // bps

    # check the BPB sector count against the file length used for the partition size
    if bpb["total_sectors"] != fs_total_sectors:
        # warn but proceed with the actual file length
        print(
            f"Warning: BPB total_sectors={bpb['total_sectors']} != file_sectors={fs_total_sectors}; using file length."
        )

    part_start = offset_sectors
    part_sectors = fs_total_sectors

    mbr = build_mbr(part_lba_start=part_start, part_sectors=part_sectors)
    vbr_patched = patch_hidden_sectors(vbr=vbr, hidden=part_start)
    fs_patched = vbr_patched + raw[512:]

    out_size_bytes = (part_start + part_sectors) * bps
    out = bytearray(out_size_bytes)
    out[:MBR_SIZE] = mbr
    out[part_start * bps : part_start * bps + len(fs_patched)] = fs_patched

    dst_image_path.write_bytes(bytes(out))


def copy_dir(*, fat_handle: PyFatFS.PyFatFS, source_dir: Path, target_dir: str) -> None:
    """Copy directory from a native filesystem to the specified path on a FAT filesystem"""
    for src in source_dir.iterdir():
        dst = str(Path(target_dir) / src.name)

        if src.is_dir():
            fat_handle.makedir(dst)
            copy_dir(fat_handle=fat_handle, source_dir=src, target_dir=dst)
        elif src.is_file():
            copy_file(fat_handle, src, dst)


def copy_file(fat_handle: PyFatFS.PyFatFS, src: Path, dst: str):
    """Copy file from a native filesystem to the specified path on a FAT filesystem"""
    with open(src, "rb") as src_file:
        fat_handle.create(dst)
        with fat_handle.open(dst, "wb") as dst_file:
            dst_file.write(src_file.read())


def build_mame_disk_image(
    *,
    src_dir: Path,
    disk_image_path: Path,
    size_mb: int = 64,
    label: str = "TESTS",
):
    """Prepare MAME-compatible disk image with the contents of the specified source dir"""
    disk_image_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prepare-disk-") as temp_dir:
        temp_image_path = Path(temp_dir) / "disk-image.img"

        create_fat32_image(
            disk_image_path=temp_image_path, size_mb=size_mb, label=label
        )

        fat_handle = PyFatFS.PyFatFS(temp_image_path)
        try:
            copy_dir(
                fat_handle=fat_handle,
                source_dir=src_dir,
                target_dir="/",
            )
        finally:
            fat_handle.close()

        create_mbr_image(src_image_path=temp_image_path, dst_image_path=disk_image_path)


def main(*, test_dir: str):
    build_mame_disk_image(
        src_dir=TESTS_DIR / test_dir,
        disk_image_path=WORKING_DIR / "tests.img",
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Prepare disk image with the specified set of tests"
    )
    parser.add_argument("-t", "--test-dir", help="Test dir'", required=True, type=str)
    main(**vars(parser.parse_args()))

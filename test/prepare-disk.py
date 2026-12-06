#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "pyfatfs",
#     "setuptools==80.4.0",
# ]
#
# [tool.ty.environment]
# extra-paths = ["."]
# ///

from pathlib import Path

from disk_image import build_mame_disk_image

TESTS_DIR = Path(__file__).parent.resolve()
WORKING_DIR = TESTS_DIR / ".output"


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

#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "pyfatfs", "setuptools==80.4.0"]
#
# [tool.ty.environment]
# extra-paths = ["."]
# ///

import os
import re
import shutil
import subprocess
import tempfile
from itertools import chain
from pathlib import Path
from typing import Annotated, Optional

import typer
from disk_image import build_mame_disk_image
from rich import print
from rich.progress import BarColumn, Progress, TextColumn

SELF_DIR = Path(__file__).resolve().parent

MACHINE_NAME = "f256k2x"
DEFAULT_BUILD_DIR = SELF_DIR.parent / ".build"
TEST_RUNNER_SCRIPT = SELF_DIR / "test-runner.lua"
DEFAULT_MAME_TIMEOUT = 180

PASS_COLOR = "green_yellow"
FAIL_COLOR = "red"
PROGRESS_COLOR = "orange1"


def run_mame(
    *,
    working_dir: Path,
    mame_path: Path,
    rom_path: Path,
    disk_path: Path,
    script_path: Path,
    env: dict,
    timeout: int,
):
    cmd = list(
        chain.from_iterable(
            [
                [str(mame_path), MACHINE_NAME],
                ["-rompath", str(rom_path)],
                ["-nvram_directory", str(working_dir / "nvram")],
                ["-cfg_directory", str(working_dir / "cfg")],
                ["-snapshot_directory", str(working_dir / "snap")],
                ["-harddisk", str(disk_path)],
                ["-video", "none"],
                ["-sound", "none"],
                ["-nothrottle"],
                ["-seconds_to_run", str(timeout)],
                ["-skip_gameinfo"],
                ["-autoboot_delay", "0"],
                ["-autoboot_script", str(script_path)],
            ]
        )
    )

    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=dict(
            os.environ,
            SDL_VIDEODRIVER="dummy",
            SDL_AUDIODRIVER="dummy",
            **env,
        ),
        timeout=timeout,
    )


def prepare_working_rom_dir(
    *, working_dir: Path, rom_dir: Path, build_dir: Path
) -> Path:
    working_rom_dir = working_dir / "roms" / MACHINE_NAME
    shutil.copytree(rom_dir, working_rom_dir)

    for path in build_dir.glob("*.bin"):
        shutil.copyfile(path, working_rom_dir / path.name)

    return working_rom_dir


def prepare_disk_image(*, working_dir: Path, test_dir: Path) -> Path:
    fixture_dir = working_dir / "fixture"
    fixture_dir.mkdir()

    for path in test_dir.glob("*.bas"):
        shutil.copyfile(path, fixture_dir / path.name)

    disk_image_path = working_dir / "tests.img"
    build_mame_disk_image(src_dir=fixture_dir, disk_image_path=disk_image_path)
    return disk_image_path


def main(
    test_dir: Annotated[Path, typer.Argument()],
    mame_path: Annotated[Path, typer.Option(help="Path to the MAME executable")],
    rom_dir: Annotated[
        Optional[Path],
        typer.Option(
            help="Default ROM dir; derived from the MAME path if not provided"
        ),
    ] = None,
    build_dir: Annotated[
        Path, typer.Option(help="SuperBASIC build dir")
    ] = DEFAULT_BUILD_DIR,
):
    if not rom_dir:
        rom_dir = mame_path.parent / "roms" / MACHINE_NAME

    with tempfile.TemporaryDirectory(prefix="basic-tests-") as temp_dir:
        working_dir = Path(temp_dir)

        working_rom_dir = prepare_working_rom_dir(
            working_dir=working_dir, rom_dir=rom_dir, build_dir=build_dir
        )

        disk_image_path = prepare_disk_image(working_dir=working_dir, test_dir=test_dir)

        def run_test(test_path: Path):
            env = dict(
                LUA_TEST_DRIVER=str(test_path),
            )

            basic_test_path = test_path.parent / f"{test_path.stem}.bas"
            if basic_test_path.exists():
                env["BASIC_TEST"] = basic_test_path.name

            return run_mame(
                working_dir=working_dir,
                mame_path=mame_path,
                rom_path=working_rom_dir.parent,
                script_path=TEST_RUNNER_SCRIPT,
                disk_path=disk_image_path,
                env=env,
                timeout=DEFAULT_MAME_TIMEOUT,
            )

        def print_result(stdout: str):
            test_output = re.search(
                r"^RESULT: (.*)\nDETAIL: (.*)$", stdout, re.MULTILINE
            )

            success = test_output and test_output[1] == "pass"
            status_msg = (
                f"[bold {PASS_COLOR}]pass[/bold {PASS_COLOR}]"
                if success
                else f"[bold {FAIL_COLOR}]fail[/bold {FAIL_COLOR}]"
            )

            print(f"{status_msg} ({test_output[2] if test_output else stdout})")

        for test_path in test_dir.glob("*.lua"):
            test_label = f"Running [bold]{test_path.name}[/bold]"
            with Progress(
                TextColumn("{task.description}"),
                BarColumn(pulse_style=PROGRESS_COLOR, bar_width=10),
                transient=True,
            ) as progress:
                progress.add_task(test_label, total=None)
                result = run_test(test_path)

            print(test_label, end=": ")
            print_result(result.stdout)


if __name__ == "__main__":
    typer.run(main)

#!/usr/bin/env python3
"""
build_helpers.py - Compile Frida-style bootstrapper + loader into binary shellcode.

Produces:
  build/bootstrapper.bin      - Process probing + libc API resolution shellcode
  build/rustfrida-loader.bin  - Agent loading + IPC handshake shellcode
"""

import os
import sys
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HELPERS_DIR = os.path.join(SCRIPT_DIR, "helpers")
BUILD_DIR = os.path.join(SCRIPT_DIR, "build")

DEFAULT_NDK_BASES = [
    os.environ.get("ANDROID_NDK_HOME", ""),
    os.environ.get("ANDROID_NDK_ROOT", ""),
    os.path.expanduser("~/Android/Sdk/ndk"),
    r"E:\Android\SDK\ndk",
]


def find_ndk():
    for ndk_base in DEFAULT_NDK_BASES:
        if not ndk_base:
            continue
        if os.path.isdir(os.path.join(ndk_base, "toolchains", "llvm", "prebuilt")):
            return ndk_base
        if os.path.isdir(ndk_base):
            versions = sorted(os.listdir(ndk_base), reverse=True)
            for version in versions:
                candidate = os.path.join(ndk_base, version)
                if os.path.isdir(os.path.join(candidate, "toolchains", "llvm", "prebuilt")):
                    return candidate
    print(f"Error: Android NDK not found, checked: {DEFAULT_NDK_BASES}")
    sys.exit(1)


def find_prebuilt_host(ndk_path):
    prebuilt_root = os.path.join(ndk_path, "toolchains", "llvm", "prebuilt")
    for candidate in ["windows-x86_64", "linux-x86_64", "darwin-x86_64", "darwin-arm64"]:
        path = os.path.join(prebuilt_root, candidate)
        if os.path.isdir(path):
            return path
    print(f"Error: NDK prebuilt host not found under {prebuilt_root}")
    sys.exit(1)


def first_existing(paths):
    for path in paths:
        if os.path.isfile(path):
            return path
    return None


def find_tool(ndk_path, tool):
    toolchain = os.path.join(find_prebuilt_host(ndk_path), "bin")
    return first_existing([
        os.path.join(toolchain, f"llvm-{tool}"),
        os.path.join(toolchain, f"llvm-{tool}.exe"),
        os.path.join(toolchain, f"aarch64-linux-android-{tool}"),
        os.path.join(toolchain, f"aarch64-linux-android-{tool}.exe"),
    ])


def find_clang(ndk_path, api=33):
    toolchain = os.path.join(find_prebuilt_host(ndk_path), "bin")
    return first_existing([
        os.path.join(toolchain, f"aarch64-linux-android{api}-clang.cmd"),
        os.path.join(toolchain, f"aarch64-linux-android{api}-clang.exe"),
        os.path.join(toolchain, f"aarch64-linux-android{api}-clang"),
        os.path.join(toolchain, "aarch64-linux-android-clang.cmd"),
        os.path.join(toolchain, "aarch64-linux-android-clang.exe"),
        os.path.join(toolchain, "aarch64-linux-android-clang"),
        os.path.join(toolchain, "clang.exe"),
        os.path.join(toolchain, "clang"),
    ])


def run_cmd(cmd, desc=""):
    if desc:
        print(f"  {desc}")
    print(f"    $ {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  Error: command failed (exit {result.returncode})")
        if result.stderr:
            print(f"  stderr: {result.stderr}")
        if result.stdout:
            print(f"  stdout: {result.stdout}")
        sys.exit(1)
    return result


def build_shellcode(cc, ld, objcopy, sources, output_name, extra_cflags=None):
    if extra_cflags is None:
        extra_cflags = []

    lds = os.path.join(HELPERS_DIR, "helper.lds")
    obj_files = []

    cflags = [
        "-target", "aarch64-linux-android33",
        "-fPIC",
        "-fno-stack-protector",
        "-fvisibility=hidden",
        "-fno-function-sections",
        "-fno-data-sections",
        "-fno-asynchronous-unwind-tables",
        "-fomit-frame-pointer",
        "-O2",
        "-Wall",
        f"-I{HELPERS_DIR}",
    ] + extra_cflags

    ldflags = [
        "-target", "aarch64-linux-android33",
        "-nostdlib",
        "-shared",
        f"-Wl,-T,{lds}",
        "-Wl,--no-undefined",
    ]

    for src in sources:
        src_path = os.path.join(HELPERS_DIR, src)
        obj_path = os.path.join(BUILD_DIR, os.path.splitext(src)[0] + ".o")
        obj_files.append(obj_path)
        run_cmd([cc] + cflags + ["-c", src_path, "-o", obj_path], f"compile {src}")

    so_path = os.path.join(BUILD_DIR, output_name + ".so")
    run_cmd([ld] + ldflags + obj_files + ["-o", so_path], f"link {output_name}.so")

    bin_path = os.path.join(BUILD_DIR, output_name + ".bin")
    run_cmd([objcopy, "-O", "binary", "--only-section=.payload", so_path, bin_path], f"extract {output_name}.bin")

    size = os.path.getsize(bin_path)
    print(f"  OK {output_name}.bin: {size} bytes")
    return bin_path


def main():
    print("=== build Frida-style helpers ===\n")
    ndk = find_ndk()
    print(f"NDK: {ndk}")

    cc = find_clang(ndk)
    if not cc:
        print("Error: clang not found")
        sys.exit(1)

    ld = cc
    objcopy = find_tool(ndk, "objcopy")
    if not objcopy:
        print("Error: objcopy not found")
        sys.exit(1)

    print(f"CC: {cc}")
    print(f"OBJCOPY: {objcopy}\n")
    os.makedirs(BUILD_DIR, exist_ok=True)

    print("[1/2] build bootstrapper...")
    build_shellcode(cc, ld, objcopy, ["bootstrapper.c", "elf-parser.c"], "bootstrapper", [
        "-DNOLIBC",
        "-DNOLIBC_DISABLE_START",
        "-DNOLIBC_IGNORE_ERRNO",
        "-ffreestanding",
    ])
    print()

    print("[2/2] build rustfrida-loader...")
    build_shellcode(cc, ld, objcopy, ["rustfrida-loader.c", "syscall.c"], "rustfrida-loader", [
        "-ffreestanding",
    ])
    print()

    print("=== build complete ===")
    print(f"  bootstrapper.bin:      {BUILD_DIR}/bootstrapper.bin")
    print(f"  rustfrida-loader.bin:  {BUILD_DIR}/rustfrida-loader.bin")


if __name__ == "__main__":
    main()



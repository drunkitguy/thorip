#!/usr/bin/env python3
"""thorip ELF validator - pure stdlib, no readelf/file/objdump needed.

Checks an ELF shared object for the properties AdrenoTools compatibility
depends on (STATUS W5):

  * ELFCLASS64, little-endian, ET_DYN, e_machine == EM_AARCH64 (0xB7)
  * DT_SONAME equals the expected soname
  * a required symbol is exported in .dynsym

Exit status 0 = all checks passed, 1 = a check failed, 2 = usage/parse error.

Usage:
  elfcheck.py --soname libvulkan_freedreno.so \
              --export vk_icdGetInstanceProcAddr \
              path/to/libvulkan_freedreno.so
  elfcheck.py --print path/to/lib.so
"""

from __future__ import annotations

import argparse
import struct
import sys

EM_AARCH64 = 0xB7
ET_DYN = 3
PT_DYNAMIC = 2
DT_NULL, DT_NEEDED, DT_STRTAB, DT_SONAME, DT_STRSZ = 0, 1, 5, 14, 10
SHT_DYNSYM = 11


class ElfError(Exception):
    pass


class Elf64:
    """Minimal ELF64 little-endian reader."""

    def __init__(self, blob: bytes) -> None:
        self.b = blob
        if len(blob) < 64 or blob[:4] != b"\x7fELF":
            raise ElfError("not an ELF file (bad magic)")
        if blob[4] != 2:
            raise ElfError("not ELFCLASS64 (32-bit object?)")
        if blob[5] != 1:
            raise ElfError("not little-endian (ELFDATA2LSB expected)")
        (self.e_type, self.e_machine) = struct.unpack_from("<HH", blob, 16)
        (self.e_phoff, self.e_shoff) = struct.unpack_from("<QQ", blob, 32)
        (self.e_phentsize, self.e_phnum, self.e_shentsize, self.e_shnum,
         self.e_shstrndx) = struct.unpack_from("<HHHHH", blob, 54)

    # -- program headers ----------------------------------------------------
    def segments(self):
        for i in range(self.e_phnum):
            off = self.e_phoff + i * self.e_phentsize
            p_type, = struct.unpack_from("<I", self.b, off)
            p_offset, p_vaddr = struct.unpack_from("<QQ", self.b, off + 8)
            p_filesz, = struct.unpack_from("<Q", self.b, off + 32)
            yield p_type, p_offset, p_vaddr, p_filesz

    def vaddr_to_off(self, vaddr: int) -> int:
        """Translate a virtual address to a file offset using PT_LOAD-ish map."""
        for p_type, p_offset, p_vaddr, p_filesz in self.segments():
            if p_vaddr <= vaddr < p_vaddr + p_filesz:
                return p_offset + (vaddr - p_vaddr)
        raise ElfError("vaddr 0x%x not contained in any segment" % vaddr)

    # -- .dynamic ----------------------------------------------------------
    def dynamic(self):
        for p_type, p_offset, _vaddr, p_filesz in self.segments():
            if p_type != PT_DYNAMIC:
                continue
            n = p_filesz // 16
            for i in range(n):
                tag, val = struct.unpack_from("<qQ", self.b, p_offset + i * 16)
                if tag == DT_NULL:
                    return
                yield tag, val
            return

    def soname(self):
        strtab = soname_off = None
        for tag, val in self.dynamic():
            if tag == DT_STRTAB:
                strtab = val
            elif tag == DT_SONAME:
                soname_off = val
        if strtab is None or soname_off is None:
            return None
        base = self.vaddr_to_off(strtab)
        return self._cstr(base + soname_off)

    def _cstr(self, off: int) -> str:
        end = self.b.index(b"\x00", off)
        return self.b[off:end].decode("utf-8", "replace")

    # -- sections / symbols ------------------------------------------------
    def sections(self):
        shstr_off = struct.unpack_from(
            "<Q", self.b, self.e_shoff + self.e_shstrndx * self.e_shentsize + 24)[0]
        for i in range(self.e_shnum):
            o = self.e_shoff + i * self.e_shentsize
            sh_name, sh_type = struct.unpack_from("<II", self.b, o)
            sh_offset, = struct.unpack_from("<Q", self.b, o + 24)
            sh_size, sh_link = struct.unpack_from("<QI", self.b, o + 32)
            sh_entsize, = struct.unpack_from("<Q", self.b, o + 56)
            name = self._cstr(shstr_off + sh_name)
            yield name, sh_type, sh_offset, sh_size, sh_link, sh_entsize

    def dynsyms(self):
        secs = list(self.sections())
        for name, sh_type, off, size, link, entsize in secs:
            if sh_type != SHT_DYNSYM or entsize == 0:
                continue
            str_off = secs[link][2]
            for i in range(size // entsize):
                st_name, = struct.unpack_from("<I", self.b, off + i * entsize)
                st_shndx, = struct.unpack_from("<H", self.b, off + i * entsize + 6)
                if st_name:
                    yield self._cstr(str_off + st_name), st_shndx
            return


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="thorip ELF validator")
    ap.add_argument("path")
    ap.add_argument("--soname", help="required DT_SONAME")
    ap.add_argument("--export", action="append", default=[],
                    help="required exported symbol (repeatable)")
    ap.add_argument("--print", dest="do_print", action="store_true",
                    help="print what was found and exit 0")
    args = ap.parse_args(argv)

    try:
        with open(args.path, "rb") as fh:
            elf = Elf64(fh.read())
    except OSError as exc:
        print("FAIL: cannot read %s: %s" % (args.path, exc), file=sys.stderr)
        return 2
    except ElfError as exc:
        print("FAIL: %s: %s" % (args.path, exc), file=sys.stderr)
        return 1

    failures = []

    if elf.e_machine != EM_AARCH64:
        failures.append("e_machine is 0x%x, expected 0x%x (EM_AARCH64). "
                        "The cross file or NDK triple is wrong."
                        % (elf.e_machine, EM_AARCH64))
    if elf.e_type != ET_DYN:
        failures.append("e_type is %d, expected %d (ET_DYN shared object)"
                        % (elf.e_type, ET_DYN))

    try:
        found_soname = elf.soname()
    except ElfError as exc:
        found_soname = None
        failures.append("could not read DT_SONAME: %s" % exc)

    if args.soname is not None:
        if found_soname is None:
            failures.append("no DT_SONAME present, expected %r. AdrenoTools "
                            "resolves the driver by this name." % args.soname)
        elif found_soname != args.soname:
            failures.append("DT_SONAME is %r, expected %r (STATUS W5: the "
                            "soname must never carry fork identity)"
                            % (found_soname, args.soname))

    exported = None
    if args.export or args.do_print:
        exported = {n for n, shndx in (elf.dynsyms() or ()) if shndx != 0}
    for sym in args.export:
        if sym not in (exported or set()):
            failures.append("required symbol %r is not exported in .dynsym" % sym)

    if args.do_print:
        print("path       : %s" % args.path)
        print("class      : ELF64 little-endian")
        print("e_type     : %d" % elf.e_type)
        print("e_machine  : 0x%x%s" % (elf.e_machine,
                                       " (EM_AARCH64)" if elf.e_machine == EM_AARCH64 else ""))
        print("DT_SONAME  : %s" % (found_soname or "<none>"))
        print("dynsym cnt : %d" % len(exported or ()))

    if failures:
        for f in failures:
            print("FAIL: %s" % f, file=sys.stderr)
        return 1

    if not args.do_print:
        print("OK: %s is aarch64 ET_DYN, DT_SONAME=%s%s"
              % (args.path, found_soname,
                 ", exports %s" % ", ".join(args.export) if args.export else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())

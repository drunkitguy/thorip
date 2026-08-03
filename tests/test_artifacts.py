#!/usr/bin/env python3
"""Prove the artifact validators work, without a device and without a compiler.

elfcheck.py is the gate that enforces STATUS W5 (filename == DT_SONAME ==
meta.json libraryName, and the ELF really is aarch64). A validator nobody has
exercised is not a gate, so these tests synthesise minimal ELF64 objects with
known-good and known-bad properties and assert the checker's verdict on each.
"""

from __future__ import annotations

import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(REPO, "scripts")
CONFIG = os.path.join(REPO, "config")
ELFCHECK = os.path.join(SCRIPTS, "elfcheck.py")
GEN_META = os.path.join(SCRIPTS, "gen_meta.py")
CHECK_DRICONF = os.path.join(REPO, "tests", "check_driconf.py")

EM_AARCH64 = 0xB7
EM_X86_64 = 0x3E
ET_DYN = 3
PT_DYNAMIC = 2
DT_NULL, DT_STRTAB, DT_SONAME, DT_STRSZ = 0, 5, 14, 10
SHT_STRTAB, SHT_DYNSYM = 3, 11


def build_elf(soname="libvulkan_freedreno.so", machine=EM_AARCH64,
              e_type=ET_DYN, exports=("vk_icdGetInstanceProcAddr",),
              elf_class=2, omit_soname=False):
    """Synthesise a minimal but structurally valid ELF64 LE shared object."""
    # --- string table shared by .dynamic and .dynsym --------------------------
    strtab = b"\x00"
    offsets = {}
    for s in ([] if omit_soname else [soname]) + list(exports):
        offsets[s] = len(strtab)
        strtab += s.encode() + b"\x00"

    # --- .dynsym ------------------------------------------------------------
    # Elf64_Sym: name(4) info(1) other(1) shndx(2) value(8) size(8) = 24 bytes
    dynsym = struct.pack("<IBBHQQ", 0, 0, 0, 0, 0, 0)          # null symbol
    for s in exports:
        dynsym += struct.pack("<IBBHQQ", offsets[s], 0x12, 0, 1, 0x1000, 0)

    # --- layout -------------------------------------------------------------
    ehsize, phentsize, shentsize = 64, 56, 64
    phnum, shnum = 2, 4          # PT_LOAD, PT_DYNAMIC ; null,.dynstr,.dynsym,.shstrtab
    phoff = ehsize
    body_off = phoff + phnum * phentsize

    dyn_entries = []
    if not omit_soname:
        dyn_entries.append((DT_SONAME, offsets[soname]))
    dyn_entries += [(DT_STRSZ, len(strtab))]

    # Place sections; vaddr == file offset keeps the vaddr->offset map trivial.
    dynstr_off = body_off
    dynsym_off = dynstr_off + len(strtab)
    dynamic_off = dynsym_off + len(dynsym)
    # DT_STRTAB must be a vaddr; with identity mapping it equals dynstr_off.
    dynamic = b""
    dynamic += struct.pack("<qQ", DT_STRTAB, dynstr_off)
    for tag, val in dyn_entries:
        dynamic += struct.pack("<qQ", tag, val)
    dynamic += struct.pack("<qQ", DT_NULL, 0)

    shstrtab_names = b"\x00.dynstr\x00.dynsym\x00.shstrtab\x00"
    shstr_off = dynamic_off + len(dynamic)
    total_body_end = shstr_off + len(shstrtab_names)
    shoff = (total_body_end + 7) & ~7

    # --- ELF header ---------------------------------------------------------
    ident = b"\x7fELF" + bytes([elf_class, 1, 1, 0]) + b"\x00" * 8
    eh = ident + struct.pack(
        "<HHIQQQIHHHHHH",
        e_type, machine, 1,      # e_type, e_machine, e_version
        0,                       # e_entry
        phoff, shoff, 0,         # e_phoff, e_shoff, e_flags
        ehsize, phentsize, phnum, shentsize, shnum, 3)   # shstrndx = 3

    # --- program headers ----------------------------------------------------
    load = struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, shoff, shoff, 0x1000)
    dyn_ph = struct.pack("<IIQQQQQQ", PT_DYNAMIC, 4, dynamic_off, dynamic_off,
                         dynamic_off, len(dynamic), len(dynamic), 8)

    # --- section headers ----------------------------------------------------
    def sh(name_off, sh_type, off, size, link=0, entsize=0):
        return struct.pack("<IIQQQQIIQQ", name_off, sh_type, 0, off, off, size,
                           link, 0, 8, entsize)

    sections = b""
    sections += sh(0, 0, 0, 0)                                    # SHN_UNDEF
    sections += sh(1, SHT_STRTAB, dynstr_off, len(strtab))        # .dynstr (idx 1)
    sections += sh(9, SHT_DYNSYM, dynsym_off, len(dynsym), 1, 24)  # .dynsym (idx 2)
    sections += sh(17, SHT_STRTAB, shstr_off, len(shstrtab_names))  # .shstrtab (3)

    blob = bytearray(eh + load + dyn_ph)
    blob += b"\x00" * (dynstr_off - len(blob))
    blob += strtab + dynsym + dynamic + shstrtab_names
    blob += b"\x00" * (shoff - len(blob))
    blob += sections
    return bytes(blob)


def run(cmd):
    proc = subprocess.run([sys.executable] + cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


class ElfCheckSelfTest(unittest.TestCase):
    """The checker must accept a good object and reject each specific defect."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def write(self, blob, name="libvulkan_freedreno.so"):
        path = os.path.join(self.tmp, name)
        with io.open(path, "wb") as fh:
            fh.write(blob)
        return path

    def test_parser_reads_a_synthetic_object(self):
        """Sanity: our fixture is parseable at all (guards the fixture itself)."""
        path = self.write(build_elf())
        rc, out = run([ELFCHECK, "--print", path])
        self.assertEqual(rc, 0, out)
        self.assertIn("EM_AARCH64", out)
        self.assertIn("libvulkan_freedreno.so", out)

    def test_accepts_a_correct_library(self):
        path = self.write(build_elf())
        rc, out = run([ELFCHECK, "--soname", "libvulkan_freedreno.so",
                       "--export", "vk_icdGetInstanceProcAddr", path])
        self.assertEqual(rc, 0, "a correct library must pass:\n" + out)

    def test_rejects_wrong_architecture(self):
        path = self.write(build_elf(machine=EM_X86_64))
        rc, out = run([ELFCHECK, "--soname", "libvulkan_freedreno.so", path])
        self.assertEqual(rc, 1, "an x86-64 object must be rejected")
        self.assertIn("EM_AARCH64", out)

    def test_rejects_soname_mismatch(self):
        """The W5 tripwire: a forked soname must fail the build."""
        path = self.write(build_elf(soname="libvulkan_thorip.so"))
        rc, out = run([ELFCHECK, "--soname", "libvulkan_freedreno.so", path])
        self.assertEqual(rc, 1, "a renamed soname must be rejected")
        self.assertIn("DT_SONAME", out)

    def test_rejects_missing_soname(self):
        path = self.write(build_elf(omit_soname=True))
        rc, out = run([ELFCHECK, "--soname", "libvulkan_freedreno.so", path])
        self.assertEqual(rc, 1)
        self.assertIn("SONAME", out)

    def test_rejects_missing_export(self):
        path = self.write(build_elf(exports=()))
        rc, out = run([ELFCHECK, "--soname", "libvulkan_freedreno.so",
                       "--export", "vk_icdGetInstanceProcAddr", path])
        self.assertEqual(rc, 1, "a driver with no ICD entry point is unusable")
        self.assertIn("vk_icdGetInstanceProcAddr", out)

    def test_rejects_32_bit(self):
        path = self.write(build_elf(elf_class=1))
        rc, out = run([ELFCHECK, path])
        self.assertEqual(rc, 1)
        self.assertIn("ELFCLASS64", out)

    def test_rejects_non_elf(self):
        path = self.write(b"this is not an ELF file at all")
        rc, out = run([ELFCHECK, path])
        self.assertEqual(rc, 1)
        self.assertIn("magic", out)


class MetaGeneration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, "meta.json")

    def gen(self, **over):
        args = {
            "--template": os.path.join(CONFIG, "meta.json.in"),
            "--out": self.out,
            "--schema-version": "1",
            "--name": "thorip",
            "--description": 'thorip build "quoted" \\ backslash',
            "--author": "thorip project",
            "--package-version": "26.2.0-rc3-default-20260803-5db7111ffb9f",
            "--vendor": "Mesa",
            "--driver-version": "26.2.0-rc3",
            "--min-api": "33",
            "--library-name": "libvulkan_freedreno.so",
        }
        args.update(over)
        flat = []
        for k, v in args.items():
            flat += [k, v]
        return run([GEN_META] + flat)

    def test_produces_valid_json_with_all_required_keys(self):
        rc, out = self.gen()
        self.assertEqual(rc, 0, out)
        obj = json.loads(io.open(self.out, encoding="utf-8").read())
        for key in ("schemaVersion", "name", "author", "packageVersion",
                    "vendor", "driverVersion", "minApi", "libraryName"):
            self.assertIn(key, obj)
        self.assertEqual(obj["libraryName"], "libvulkan_freedreno.so")
        self.assertEqual(obj["vendor"], "Mesa")

    def test_numeric_fields_are_json_numbers_not_strings(self):
        rc, out = self.gen()
        self.assertEqual(rc, 0, out)
        obj = json.loads(io.open(self.out, encoding="utf-8").read())
        self.assertIsInstance(obj["minApi"], int)
        self.assertIsInstance(obj["schemaVersion"], int)

    def test_description_with_quotes_does_not_break_json(self):
        """A naive shell substitution would emit invalid JSON here."""
        rc, out = self.gen(**{"--description": 'has "quotes" and \\ backslash'})
        self.assertEqual(rc, 0, out)
        obj = json.loads(io.open(self.out, encoding="utf-8").read())
        self.assertIn('"quotes"', obj["description"])

    def test_rejects_non_integer_min_api(self):
        rc, out = self.gen(**{"--min-api": "thirty-three"})
        self.assertNotEqual(rc, 0, "a non-numeric minApi must be rejected")
        self.assertIn("integer", out)


class DriconfChecker(unittest.TestCase):
    def test_reference_profile_is_valid(self):
        rc, out = run([CHECK_DRICONF, "--conf",
                       os.path.join(CONFIG, "thorip-eden.conf")])
        self.assertEqual(rc, 0, "config/thorip-eden.conf must be valid:\n" + out)

    def test_rejects_malformed_xml(self):
        tmp = tempfile.mkdtemp()
        bad = os.path.join(tmp, "bad.conf")
        io.open(bad, "w", encoding="utf-8").write("<driconf><device></driconf>")
        rc, out = run([CHECK_DRICONF, "--conf", bad])
        self.assertNotEqual(rc, 0)
        self.assertIn("well-formed", out)

    def test_warns_but_accepts_executable_match_key(self):
        """executable= is UNPROVEN on Android, not proven-dead (REVIEW.md R1-3).

        It used to be hard-rejected on the strength of an inference labelled
        VERIFIED, which structurally prevented arm 0101 from probing the one
        match key whose value is knowable without guessing. It must now WARN and
        pass, so the probe can carry it, while still flagging the execName
        NULL-normalisation hazard.
        """
        tmp = tempfile.mkdtemp()
        conf = os.path.join(tmp, "exec.conf")
        io.open(conf, "w", encoding="utf-8").write(
            '<driconf><device driver="turnip">'
            '<application name="x" executable="dev.eden.eden_emulator">'
            '<option name="tu_dont_care_as_load" value="true"/>'
            '</application></device></driconf>')
        rc, out = run([CHECK_DRICONF, "--conf", conf])
        self.assertEqual(rc, 0,
                         "executable= must now be accepted with a warning, not "
                         "rejected:\n" + out)
        self.assertIn("WARN", out, "a bare warning is still required")
        self.assertIn("UNVERIFIED", out)

    def test_only_0107_uses_executable_match_attributes(self):
        """R2-28: the crash-on-launch path must stay isolated in 0107.

        execName is not NULL-normalised upstream and parseAppAttr() does not
        NULL-check it, so an executable= section can fault at instance creation.
        0101 gates arms 0102-0106 and must therefore carry no added fault risk -
        a fault there would destroy the .* CONTROL result, which is the most
        valuable bit in the project and is obtainable at zero risk.
        """
        import glob, re
        offenders = []
        for path in sorted(glob.glob(os.path.join(REPO, "patches", "*.patch"))):
            name = os.path.basename(path)
            added = "".join(
                line[1:] for line in io.open(path, encoding="utf-8",
                                             errors="replace")
                if line.startswith("+") and not line.startswith("+++"))
            # Only real XML attributes count; prose discussing them does not.
            uses = re.search(r'<application[^>]*executable(_regexp)?\s*=', added)
            if uses and not name.startswith("0107-"):
                offenders.append(name)
        self.assertEqual(
            offenders, [],
            "only arm 0107 may carry executable= / executable_regexp= XML "
            "attributes; these patches do: %s" % offenders)

    def test_0101_carries_no_executable_attribute(self):
        """The gating probe must be the least fragile artifact in the repo."""
        import re
        path = os.path.join(REPO, "patches",
                            "0101-eden-driconf-probe-match-key.patch")
        added = "".join(
            line[1:] for line in io.open(path, encoding="utf-8", errors="replace")
            if line.startswith("+") and not line.startswith("+++"))
        self.assertIsNone(
            re.search(r'<application[^>]*executable(_regexp)?\s*=', added),
            "arm 0101 gates arms 0102-0106 and must not inherit the execName "
            "NULL-dereference risk. Put executable probes in 0107.")
        self.assertIn('application_name_match=".*"', added,
                      "0101 must still carry its unconditional CONTROL block")

    def test_rejects_illegal_attribute(self):
        tmp = tempfile.mkdtemp()
        bad = os.path.join(tmp, "attr.conf")
        io.open(bad, "w", encoding="utf-8").write(
            '<driconf><device driver="turnip">'
            '<application name="x" package_name="y">'
            '<option name="tu_dont_care_as_load" value="true"/>'
            '</application></device></driconf>')
        rc, out = run([CHECK_DRICONF, "--conf", bad])
        self.assertNotEqual(rc, 0)
        self.assertIn("driconf.dtd", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)

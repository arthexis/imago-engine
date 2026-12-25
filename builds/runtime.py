"""Imago changes to the pinned mkxp-z source snapshot, before archiving."""
import hashlib
import mmap

from ruby_types import generate

BANK = "assets/GMGSx.sf2"
INPUTS = {
    "libretro/sandbox-bindgen.rb": "a80521c0cd3855195b24bb50b01e28eb65cbf508cf07002824e72346dc23922b",
    "assets/meson.build": "e1c5fa2b1d6b84b01ec28b4ce2d361be31bf8a54aa9e415f9a07cfc487fc0ab5",
    "src/audio/sharedmidistate.h": "afaf073f0cbb9347fe19c8efc85bb3d08decbd37192dbda070c4379cc4ed4802",
    "libretro/Makefile": "ce2ae7a9899739c6bd420e3bff36c81447c791c0f5f0fc7fa6170f57f06770a1",
}


def prepare(engine):
    if (engine / BANK).exists() or (engine / BANK).is_symlink():
        raise ValueError("bundled SoundFont in staging")
    for name, digest in INPUTS.items():
        path = engine / name
        if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"review engine overlay for {name}")

    assets = engine / "assets/meson.build"
    assets.write_text(assets.read_text().split("\nif is_libretro\n")[0])
    midi = engine / "src/audio/sharedmidistate.h"
    code = midi.read_text().replace('#  include "core.h"',
                                    '#  include "core.h"\n#  include "external_sf.h"')
    start = code.index("\t\textern const uint8_t mkxp_gmgsx_sf2")
    end = code.index("#else", start)
    midi.write_text(code[:start] + "\t\timago_sf::load(syn, flSettings, soundFont);\n" + code[end:])

    # Array#hash is salted per Ruby process. Keep the actual type names
    # in these internal C++ symbols and reject any future ambiguity.
    bindings = engine / "libretro/sandbox-bindgen.rb"
    code = bindings.read_text()
    start = code.index("$call_type_hash_salt = 0")
    end = code.index("HEADER_START =", start)
    bindings.write_text(code[:start] + """def call_type_hash(call_type)
  call_type.flatten.join("_")
end

names = CALL_TYPES.map { |type| call_type_hash(type) }
abort "ambiguous callback names" unless names.uniq.length == names.length

""" + code[end:])

    make = engine / "libretro/Makefile"
    code = make.read_text().replace("&: $(WASM2C) $(LIBDIR)/Dist/bin/ruby",
                                    "&: $(WASM2C) $(LIBDIR)/Dist/bin/ruby ruby_types.py")
    start = code.index("\trm -f $(OUTDIR)/ruby/mkxp-sandbox-ruby-func-types.h")
    end = code.index("\t$(SED) -i", start)
    make.write_text(code[:start] + "\tpython3 ruby_types.py $(OUTDIR)/ruby > "
                    "$(OUTDIR)/ruby/mkxp-sandbox-ruby-func-types.h\n" + code[end:])
    for parent, name in ((midi.parent, "external_sf.h"), (make.parent, "ruby_types.py")):
        with (parent / name).open("xb") as dest:
            dest.write((engine.parent / "builds" / name).read_bytes())


def verify_native(work):
    directory = work / "engine/libretro/build/libretro-stage1/ruby"
    header = generate(directory)
    if (directory / "mkxp-sandbox-ruby-func-types.h").read_bytes() != header:
        raise ValueError("non-reproducible Ruby type identifiers")
    with (work / "dist/mkxp-z_libretro.so").open("rb") as stream:
        with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as core:
            # A stripped binary may have no symbols. Check RIFF SoundFont data too.
            offset = core.find(b"RIFF")
            while offset >= 0:
                # FluidSynth itself contains the FourCC table RIFFLISTsfbkINFO.
                # A real RIFF declares a little-endian length after its tag.
                length = int.from_bytes(core[offset+4:offset+8], "little")
                if (core[offset+8:offset+12] == b"sfbk"
                        and 4 <= length <= len(core) - offset - 8):
                    raise ValueError("embedded SoundFont")
                offset = core.find(b"RIFF", offset + 4)
            if core.find(b"mkxp_gmgsx_sf2") >= 0:
                raise ValueError("embedded bank symbol")
    return hashlib.sha256(header).hexdigest()

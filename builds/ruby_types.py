"""Keep wasm2c's signature hashes as C constant expressions for older GCC."""
from pathlib import Path
import re
import sys

COUNT = 90
DECL = re.compile(rb'FUNC_TYPE_DECL_EXTERN_T\(([A-Za-z_]\w*)\);')
VALUE = re.compile(rb'FUNC_TYPE_EXTERN_T\(([A-Za-z_]\w*)\) = "((?:\\x[0-9a-f]{2}){32})";')


def records(path, macro, pattern):
    with path.open("rb") as stream:
        for line in stream:
            line = line.strip()
            if line.startswith(macro):
                match = pattern.fullmatch(line)
                if not match:
                    raise ValueError(f"malformed type record in {path}")
                yield match.groups()


def generate(directory):
    # WABT 1.0.37 emits the module-wide definitions in the first C unit.
    names = [name for name, in records(directory / "mkxp-sandbox-ruby-impl.h",
                                      b"FUNC_TYPE_DECL_EXTERN_T", DECL)]
    pairs = list(records(directory / "mkxp-sandbox-ruby_0.c", b"FUNC_TYPE_EXTERN_T", VALUE))
    values = dict(pairs)
    if not (len(names) == len(pairs) == len(set(values.values())) == COUNT
            and sorted(names) == sorted(values)):
        raise ValueError("expected 90 distinct wasm2c types and matching declarations")
    return b''.join(b'#define %s "%s"\n' % (name, values[name]) for name in sorted(names))


if __name__ == "__main__":
    sys.stdout.buffer.write(generate(Path(sys.argv[1])))

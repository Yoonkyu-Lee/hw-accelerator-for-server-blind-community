"""Read integer coefficient bundles using the standard library. Store wide scales as little-endian s64."""
from json import loads
from math import prod
from struct import iter_unpack
from zipfile import ZipFile


def unpack_rows(data, shape, fmt):
    """Read s8, s16, s32, or s64 arrays as integer rows or vectors."""
    code = {"i1":"<b","i2":"<h","i4":"<i","i8":"<q"}[fmt]
    width = int(fmt[1])
    if len(shape) not in (1,2) or not all(n>0 for n in shape) or len(data) != width*prod(shape):
        raise ValueError("stored array has the wrong size")
    result = [n for n, in iter_unpack(code,data)]
    if len(shape) == 1:
        return result
    return [result[i:i+shape[1]] for i in range(0,len(result),shape[1])]


def load(path, *, unpack=unpack_rows):
    """Connect flat arrays from the coefficient file to the encoder tree."""
    with ZipFile(path) as bundle:
        manifest = loads(bundle.read("manifest.json"))
        if manifest["version"] != 1:
            raise ValueError("unsupported coefficient format")

        def resolve(item):
            if isinstance(item,list):
                return [resolve(child) for child in item]
            if isinstance(item,dict):
                if "array" in item:
                    return unpack(bundle.read(item["array"]),item["shape"],item["dtype"])
                return {k:resolve(v) for k,v in item.items()}
            return item

        return resolve(manifest["network"])

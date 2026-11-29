"""정수 계수 꾸러미를 표준 라이브러리만으로 읽는다. 배열은 s8 또는 little-endian s32다."""
from json import loads
from math import prod
from struct import iter_unpack
from zipfile import ZipFile


def unpack_rows(data, shape, fmt):
    """s8 또는 s32 배열을 정수 행·벡터로 읽는다."""
    code = {"i1": "<b", "i4": "<i"}[fmt]
    width = 1 if fmt == "i1" else 4
    if len(shape) not in (1,2) or not all(n>0 for n in shape) or len(data) != width*prod(shape):
        raise ValueError("저장된 배열 크기가 다르다")
    result = [n for n, in iter_unpack(code,data)]
    if len(shape) == 1:
        return result
    return [result[i:i+shape[1]] for i in range(0,len(result),shape[1])]


def load(path, *, unpack=unpack_rows):
    """계수 파일의 평평한 배열과 인코더 트리를 연결한다."""
    with ZipFile(path) as bundle:
        manifest = loads(bundle.read("manifest.json"))
        if manifest["version"] != 1:
            raise ValueError("읽을 수 없는 계수 형식이다")

        def resolve(item):
            if isinstance(item,list):
                return [resolve(child) for child in item]
            if isinstance(item,dict):
                if "array" in item:
                    return unpack(bundle.read(item["array"]),item["shape"],item["dtype"])
                return {k:resolve(v) for k,v in item.items()}
            return item

        return resolve(manifest["network"])

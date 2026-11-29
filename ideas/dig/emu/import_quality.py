"""첫 관문의 step2.json에서 원래 품질 수치를 그대로 가져온다.

쓰기: python ideas/dig/emu/import_quality.py --run 256 work/측정/dig/2026-11-29-첫관문/step2.json --out work/해상도지도/quality.csv
--run은 그 실행의 입력 상한과 원본 경로다. 서로 다른 길이의 실행은 --run을 더 붙인다.
"""
import argparse
import json
from decimal import Decimal
from pathlib import Path
import re

from resolution import CHEAP, MAP_LENGTHS, QUALITY_FIELDS, UNKNOWN, write_rows

DEPTH = re.compile(r"([a-z][a-z0-9_-]*)_K([1-9][0-9]*)")


def import_rows(runs):
    keys = set()
    for length, path in runs:
        if length not in MAP_LENGTHS:
            raise ValueError(f"지원하는 길이는 {MAP_LENGTHS}이다")
        data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
        for dataset, scores in data.items():
            for name, result in scores.items():
                deep = DEPTH.fullmatch(name)
                if (name != CHEAP and not deep) or not isinstance(result, dict) or not (
                        "ndcg10" in result or "hits10" in result):
                    continue
                model, k = (CHEAP, 0) if name == CHEAP else (deep[1], int(deep[2]))
                key = (dataset, model, length, k)
                if key in keys:
                    raise ValueError(f"같은 자료·모형·길이·후보 수의 품질이 두 번 들어왔다 ({key})")
                keys.add(key)
                row = dict(zip(QUALITY_FIELDS[:4], key))
                source = f"{path}#/{dataset}/{name}"
                metadata = scores.get(f"{model}_meta", {})
                pairs = metadata.get("pairs") if isinstance(metadata, dict) else None
                questions = scores.get("n_q")
                # 끝층 점수가 K×질문 수보다 적으면 그 깊이를 측정할 수 없다.
                short = (k > 0 and type(pairs) is int and type(questions) is int and questions > 0
                         and pairs < k * questions)
                for metric in ("ndcg10", "hits10"):
                    value = None if short else result.get(metric)
                    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, Decimal))):
                        raise ValueError(f"품질이 수치가 아니다 ({key}, {metric})")
                    row[metric] = value
                    row[f"{metric}_kind"] = UNKNOWN if value is None else "측정"
                    row[f"{metric}_source"] = f"{source}/{metric}"
                    if short:
                        row[f"{metric}_source"] += f" (점수 {pairs:,}쌍, 필요 {k*questions:,}쌍)"
                yield row


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", action="append", nargs=2, metavar=("LENGTH", "STEP2_JSON"), required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows = list(import_rows((int(length), Path(path)) for length,path in args.run))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_rows(args.out, QUALITY_FIELDS, rows)
    print(f"첫 관문 품질 {len(rows)}행을 옮김 ({args.out})")


if __name__ == "__main__":
    main()

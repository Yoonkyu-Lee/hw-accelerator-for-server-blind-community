"""첫 관문의 ModernBERT를 기존 MiniLM 칩과 같은 예산의 재설계에서 비교한다.
결정 122의 동적 칩과 지도에 쓰는 수치는 dynamic_sizing.py에서 낸다.
실행: python ideas/dig/emu/chip_medium.py --trial --out work/중간사양
가정: s8 선형 연산은 같은 줄에서 실행한다. RoPE·GeGLU·평균 모으기는 후처리 단가를 빌린다.
가정: 고정 칩의 중간값이 넘치면 층마다 초과량을 외부 메모리에 한 번 쓰고 한 번 읽는다.
"""
import argparse
from collections import Counter
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from chip_sizing import (
    AREA_LIMIT_MM2, GRADE_DIVISORS, HERE, MAP_LENGTHS, MAP_POWER_W, POINT_FIELDS,
    ROUGH, UNKNOWN, WORK_FIELDS, choose, limit, load_inputs, point, positive, write_rows,
)
from integer import attention_window
from modern import layer_radius
from params import (
    ACC_BITS, ACT_BITS, HIDDEN, MODERN_HEADS, MODERN_HIDDEN, MODERN_INTERMEDIATE,
    MODERN_DYNAMIC_PROFILES, MODERN_LAYERS, MODERN_MODEL, MODERN_NARROW_PROFILES, MODERN_REFERENCE_PRECISION,
    MODERN_VOCAB, RESIDUAL_BITS,
)
from precision import narrow_norm

ARCH_SOURCE = "Transformers v4.48.0 ModernBERT 및 첫 관문의 배포 설정 https://huggingface.co/Alibaba-NLP/gte-reranker-modernbert-base"
FIELDS = ("design", "model") + POINT_FIELDS + ("external_bytes_pair", "external_share", "external_j_share", "bandwidth_pairs_s")
MODERN_WORK_FIELDS = WORK_FIELDS + ("rotary_products", "gate_products")
PRECISION_MAC_FIELDS = ("precision", "reference", "length", "mac_8x8", "mac_16x8", "mac_16x16",
                        "qk_s16xs16", "av_u16xs16", "qk_s8xs8", "av_u16xs8",
                        "gate_8x8", "gate_16x16", "rotary_16x16", "kind", "source")
SRAM_BANK_BYTES = 128*1024  # 가정: 재설계에서 시험할 중간값 저장 공간의 간격.


def key_widths(length, layer):
    bounds = (attention_window(length,row,layer_radius(layer)) for row in range(length))
    return tuple(hi-lo for lo,hi in bounds)


@lru_cache
def modern_workload(length):
    """제한된 창은 실제 점 쌍만 센다. 평균 모으기는 마지막 층의 모든 토큰을 쓴다."""
    d, f, h = MODERN_HIDDEN, MODERN_INTERMEDIATE, MODERN_HEADS
    a, r, s = ACT_BITS//8, RESIDUAL_BITS//8, ACC_BITS//8
    norm_coeff = (d+1)*s
    projection_weights = (4*d*d+3*d*f)*a
    activation_table = (1 << ACT_BITS)*a

    def row(layer, norm_rows, shared_weight_bytes, peak_bytes, scratch_traffic_bytes, **counts):
        return dict(length=length, layer=layer, norm_rows=norm_rows,
                    norm_width_ratio=d//HIDDEN, shared_weight_bytes=shared_weight_bytes,
                    peak_bytes=peak_bytes, scratch_traffic_bytes=scratch_traffic_bytes,
                    **(dict(query_rows=length, dense_macs=(), attention_macs=0, lookup_values=0, softmax_rows=0,
                            softmax_values=0, post_values=0, word_bytes=0) | counts))

    rows = [row("embedding", length, norm_coeff, length*d*(a+r), 2*length*d*(a+r),
                word_bytes=length*d*a)]
    for layer in range(MODERN_LAYERS):
        widths = key_widths(length, layer)
        logits = sum(widths)
        norm_count = 1 if layer == 0 else 2
        # RoPE의 cos/sin은 위치·헤드 폭마다 s16 한 벌을 만들고 모든 헤드가 함께 쓴다고 둔다.
        rope = length*(d//h)*r
        main = length*d*a
        scores = logits*(s+a)+length*s
        residual = length*d*r
        attention_live = residual+4*main+scores+rope
        ge_glu_live = residual+length*(d+3*f)*a
        rows.append(row(str(layer+1), norm_count*length,
                        projection_weights+(5*d+2*f+2*h+5)*s+norm_count*norm_coeff+activation_table+rope,
                        max(attention_live, ge_glu_live, 2*main+residual),
                        2*(6*main + h*scores + length*3*f*a + (norm_count+2)*residual + rope),
                        dense_macs=(3*length*d*d, length*d*d, 2*length*d*f, length*f*d),
                        attention_macs=2*logits*d, attention_heads=h, lookup_values=length*f, softmax_rows=h*length,
                        softmax_values=h*logits, softmax_widths=tuple((w,n*h) for w,n in Counter(widths).items()),
                        rotary_products=4*length*d, gate_products=length*f,
                        # 사상 재양자화, RoPE, 잔차, 문맥 나눗셈과 GeGLU 곱.
                        post_values=length*(10*d+3*f)+h*logits, requant_values=length*(5*d+2*f)))
    # 마지막 LayerNorm과 평균, 분류 머리의 Linear–GELU–LayerNorm–Linear.
    rows.append(row("score", length+1, (d*d+d)*a+(d+2)*s+2*norm_coeff+activation_table,
                    length*d*(a+r), 2*length*d*(a+r)+4*d*a, query_rows=1,
                    dense_macs=(d*d,d), lookup_values=d, post_values=(length+1)*d+1, requant_values=d))
    return rows


def matrix_weight_bytes():
    d, f = MODERN_HIDDEN, MODERN_INTERMEDIATE
    return (MODERN_VOCAB*d + MODERN_LAYERS*(4*d*d+3*d*f) + d*d+d)*(ACT_BITS//8)


def precision_macs(length):
    """사상과 주의의 내적 항을 폭별로 센다. 넓은 줄의 에너지 숫자는 여기서 환산하지 않는다."""
    rows=modern_workload(length)
    dense=sum(sum(row["dense_macs"]) for row in rows)
    attention=sum(row["attention_macs"] for row in rows)
    output=MODERN_LAYERS*length*MODERN_HIDDEN**2
    source="model/precision.py의 사상 입력 폭과 배포 주의 창"
    for mode,m8,m16,mwide in (("s8",dense+attention,0,0),
                              ("attention16",dense-output,output,attention),
                              ("all16",0,dense,attention)):
        yield dict(precision=mode,reference=mode==MODERN_REFERENCE_PRECISION,
                   length=length,mac_8x8=m8,mac_16x8=m16,mac_16x16=mwide,
                   qk_s16xs16=mwide//2,av_u16xs16=mwide//2,kind=ROUGH,source=source)
    for mode,groups in MODERN_NARROW_PROFILES.items():
        yield dict(precision=mode,reference=mode==MODERN_REFERENCE_PRECISION,length=length,kind=ROUGH,source=source,
                   **mixed_macs(length,groups))
    for mode,sites in MODERN_DYNAMIC_PROFILES.items():
        yield dict(precision=mode,reference=mode==MODERN_REFERENCE_PRECISION,length=length,kind=ROUGH,source=source,
                   **mixed_macs(length,(),dynamic_inputs=sites))


def mixed_macs(length, groups, *, dynamic_inputs=()):
    """정적 Q·K·V는 RoPE 뒤에 줄인다. 문맥과 주의 출력 사상 사이에는 s16을 쓴다."""
    rows = modern_workload(length)
    dense = sum(sum(row["dense_macs"]) for row in rows)
    dense8 = 0
    for i,row in enumerate(rows[1:-1]):
        qkv,_,mlp_in,mlp_out = row["dense_macs"]
        norm8 = narrow_norm(groups,i)
        if norm8 or "qkv-input" in dynamic_inputs:
            dense8 += qkv
        if norm8 or "mlp-input" in dynamic_inputs:
            dense8 += mlp_in
        if "mlp-gate" in groups or "mlp-gate" in dynamic_inputs:
            dense8 += mlp_out
    if "head" in groups:
        dense8 += sum(rows[-1]["dense_macs"])
    one_attention = sum(row["attention_macs"] for row in rows)//2
    narrow_qkv = "qkv" in groups
    attention8 = one_attention if narrow_qkv else 0
    attention16 = one_attention-attention8
    gate = sum(row.get("gate_products",0) for row in rows)
    rotary = sum(row.get("rotary_products",0) for row in rows)
    return dict(mac_8x8=dense8+attention8,mac_16x8=dense-dense8+attention8,mac_16x16=2*attention16,
                qk_s8xs8=attention8,av_u16xs8=attention8,qk_s16xs16=attention16,av_u16xs16=attention16,
                gate_8x8=gate if "mlp-arms" in groups else 0,
                gate_16x16=0 if "mlp-arms" in groups else gate,rotary_16x16=rotary)


def minimum_sram(length):
    # 가정: s16 남김과 K·V는 SRAM에 둔다. Q·문맥은 행 단위로 흘리거나 초과분을 외부에 둔다.
    a,r = ACT_BITS//8,RESIDUAL_BITS//8
    return length*((2*a+r)*MODERN_HIDDEN+(MODERN_HIDDEN//MODERN_HEADS)*r)


def sram_choices(batch, full, original_sizes):
    floor = batch*max(minimum_sram(length) for length in MAP_LENGTHS)
    first_bank = (floor+SRAM_BANK_BYTES-1)//SRAM_BANK_BYTES*SRAM_BANK_BYTES
    return sorted({floor, full, *range(first_bank,full,SRAM_BANK_BYTES),
                   *(n for n in original_sizes if floor <= n <= full)})


def fixed_grades(small, values):
    for name in GRADE_DIVISORS:
        baseline = [row for row in small if row["device"] == name]
        original = baseline[0]
        base = {key:original[key] for key in ("device", "budget_w", "area_limit_mm2")}
        if "lanes" not in original:
            yield from baseline
            continue
        scratch = max(r["scratch_bytes"] for r in baseline)
        n = original["lanes"]
        # 이미 작은 모형용으로 정한 줄·SRAM을 쓰고, 투입 묶음은 원래 후보 수까지 고른다.
        candidates = [tuple(point(length,n,b,values,modern_workload,scratch) for length in MAP_LENGTHS)
                      for b in range(1,original["batch"]+1)
                      if b*max(minimum_sram(length) for length in MAP_LENGTHS) <= scratch]
        fits = [p for p in candidates if limit(p,base["budget_w"],base["area_limit_mm2"],"면적") == "허용"]
        if not fits:
            for length in MAP_LENGTHS:
                yield dict(base,length=length,kind=UNKNOWN,source="고정 칩에서 최소 SRAM 또는 전력·면적 한도를 맞춘 묶음이 없음")
            continue
        for p in max(fits,key=lambda group:min(row["pairs_s"] for row in group)):
            yield dict(base, **p, kind=ROUGH,
                       source=f"{MODERN_MODEL} 모형 환산, MiniLM의 줄·SRAM 재사용 및 초과량 외부 왕복")


def summarize(design, rows, values):
    for row in rows:
        result = dict(row,design=design,model=MODERN_MODEL)
        if "pairs_s" in row:
            external = row["weight_bytes_batch"]+row["spill_bytes_batch"]
            result.update(kind=ROUGH, external_bytes_pair=Decimal(external)/row["batch"],
                          external_share=Decimal(row["weight_cycles"]+row["spill_cycles"])/row["batch_cycles"],
                          external_j_share=(row["weight_j_pair"]+row["spill_j_pair"])/row["j_pair"],
                          bandwidth_pairs_s=values["weight_gb_s"]*10**9*row["batch"]/external)
        yield result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs",type=Path,default=HERE/"chip_inputs.csv")
    cli.add_argument("--trial",action="store_true")
    cli.add_argument("--power-w",type=positive,default=MAP_POWER_W)
    cli.add_argument("--area-mm2",type=positive,default=AREA_LIMIT_MM2)
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args()
    entries = load_inputs(args.inputs,args.trial)
    values = {name:entry[0] for name,entry in entries.items()}
    baseline = list(choose(entries,args.power_w,args.area_mm2))
    fixed = fixed_grades(baseline,values)
    sizes = {row["scratch_reserved_bytes"] for row in baseline if "lanes" in row}
    resized = choose(entries,args.power_w,args.area_mm2,modern_workload,MODERN_MODEL,
                     lambda batch,full:sram_choices(batch,full,sizes))
    comparison = list(summarize("MiniLM 고정",fixed,values)) + list(summarize("중간 재설계",resized,values))
    args.out.mkdir(parents=True,exist_ok=True)
    write_rows(args.out/"medium_sizing.csv",FIELDS,comparison)
    write_rows(args.out/"medium_workload.csv",MODERN_WORK_FIELDS,(
        dict({key:r[key] for key in MODERN_WORK_FIELDS if key in r},dense_macs=sum(r["dense_macs"]),
             kind=ROUGH,source=ARCH_SOURCE) for length in MAP_LENGTHS for r in modern_workload(length)
    ))
    write_rows(args.out/"medium_precision_macs.csv",PRECISION_MAC_FIELDS,
               (row for length in MAP_LENGTHS for row in precision_macs(length)))
    print(f"{MODERN_MODEL}의 s8 줄 사양 어림. 전체 s8 가중치 행렬 {matrix_weight_bytes()/10**6:.2f} MB.")
    for row in comparison:
        name = f'{row["design"]} · {row["device"]} · {row["length"]}토큰 · {row["kind"]}'
        if "pairs_s" not in row:
            print(f'{name} | {row["source"]}')
            continue
        print(f'{name} | 줄 {row["lanes"]:,}, 후보 {row["batch"]} | {row["pairs_s"]:.2f}쌍/초 '
              f'| {row["j_pair"]*1000:.2f} mJ/쌍 | {row["watts"]:.3f} W | {row["area_mm2"]:.2f} mm² '
              f'| SRAM {row["scratch_reserved_bytes"]/1024:,.0f} KiB '
              f'| 외부 {row["external_bytes_pair"]/10**6:.2f} MB/쌍, 시간 {row["external_share"]:.1%}, '
              f'에너지 {row["external_j_share"]:.1%} | 가장 느린 몫 {row["time_bound"]}')


if __name__ == "__main__":
    main()

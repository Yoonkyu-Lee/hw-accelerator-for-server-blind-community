"""Icarus 층 실행의 단계별 사이클과 메모리 트래픽을 토큰 수와 줄 수로 늘린다.

기준은 9df6598의 실제 계수 L=16, P=16, all16 시뮬레이션이다. 동적 밀기,
보조 회로 복제, 점수 머리와 LateOn은 단계식의 추정이다. 한 후보씩 처리한다.
"""
from collections import Counter
from functools import lru_cache

from chip_medium import key_widths
from params import (
    CHIP_LANES, MODERN_HEADS, MODERN_HIDDEN, MODERN_INTERMEDIATE, MODERN_LAYERS,
    MODERN_GLOBAL_EVERY, WIDE_EXP_STEP, WIDE_GELU_STEP,
)

H, I, HEADS = MODERN_HIDDEN, MODERN_INTERMEDIATE, MODERN_HEADS
HEAD_WIDTH = H // HEADS
LATEON_PROJECTIONS = ((H, 1536), (1536, H), (H, 128))  # 미리계산의 LateOn 투영 세 개.
LATEON_QUERY_TOKENS = (32, 256)  # 미리계산의 두 질의 길이.
VECTOR_POOL = 100  # 첫 관문의 고정 MaxSim 후보 풀.
EXP = (65536 // WIDE_EXP_STEP + 1)
GELU = (65536 // WIDE_GELU_STEP + 1)
ANCHOR_LENGTH = 16  # 측정, rtl16/layer-real/sim16.log
ANCHOR_LINES = CHIP_LANES  # 같은 파일의 줄 수.


def ceildiv(n, d):
    return (n + d - 1) // d


def stage(name, cycles, *, dot=None, dot_ticks=0, post=None, post_ticks=0,
          load=(), weights=0, coeff=0, coeff_load=None, score=0, reads=None, writes=None):
    return dict(stage=name, cycles=cycles, dot=dot, dot_ticks=dot_ticks, post=post, post_ticks=post_ticks,
                load=load, weights=weights, coeff=coeff, coeff_load=coeff if coeff_load is None else coeff_load,
                score_reads=2*score, score_writes=score, reads=reads or {}, writes=writes or {})


def projection(name, tokens, inputs, outputs, lines, src, dst, *, narrow=False, score=False, pipeline=6):
    packs = ceildiv(inputs, CHIP_LANES)
    tiles = ceildiv(outputs, lines)
    # 계수 두 개와 가중치 묶음은 직렬, 같은 활성값 입력은 한 타일에 방송한다.
    # 추적의 타일 끝 8클록은 내적의 이전 5단과 제어 3클록이다. 새 되돌리기는 6단이다.
    weights = inputs * outputs
    out_bytes = (6 if score else 2) * tokens * outputs
    return stage(name, 4 + outputs*(packs+2) + tiles*(tokens*packs+pipeline+3),
                 dot="dot8" if narrow else "dot16x8", dot_ticks=outputs*(tokens*packs+pipeline),
                 weights=weights, coeff=outputs*(6 if score else 11),
                 reads={src:tokens*inputs*tiles*(1 if narrow else 2)}, writes={dst:out_bytes})


def norm(name, length, aux, src, dst):
    # 행마다 2H+87클록(모듈 시험), 층 제어에서 행마다 6과 시작/끝 5 추가.
    return stage(name, 5 + ceildiv(length, aux)*(2*H+93), post="norm", post_ticks=length*(2*H+87),
                 coeff=10*length*H+4, coeff_load=10*H+4, reads={src:4*length*H}, writes={dst:2*length*H})


def narrow(name, length, width, aux, src):
    # 독립 시험은 행당 2W+3클록. 7623274 L8/W128 층 추적은 제어 5클록/행과 전환 4까지 재현한다.
    return stage(name, 4 + ceildiv(length, aux)*(2*width+8), post="shift", post_ticks=length*(2*width+3),
                 reads={src:4*length*width}, writes={"n8":length*width})


def attention(length, layer, aux):
    keys = key_widths(length, layer)
    head_rows = length*HEADS
    key_rows = HEADS*sum(keys)
    # QK와 AV를 합쳐 키당 6클록. 135는 행 제어/출력, 나머지는 머리와 단계 전환.
    ticks = 6*key_rows + 135*head_rows
    parallel_ticks = max(ceildiv(ticks, aux), 6*max(keys)+135)
    # Q·K·V는 같은 물리 버퍼, 48비트 점수는 키마다 1회 쓰고 2회 읽는다.
    return stage("attention", 4+HEADS+parallel_ticks, dot="dot16x16",
                 dot_ticks=key_rows*(HEAD_WIDTH//CHIP_LANES)+6*head_rows,
                 post="attention", post_ticks=2*key_rows+121*head_rows,
                 coeff=4*HEADS, score=key_rows, reads={"qkv":2*length*H+4*HEAD_WIDTH*key_rows},
                 writes={"ctx":2*length*H})


def residual(name, length, aux, src, dst):
    jobs = length*H//HEAD_WIDTH
    return stage(name, 6+71*ceildiv(jobs, aux), post="residual", post_ticks=jobs*(HEAD_WIDTH+2),
                 coeff=8, reads={src:2*length*H,"z":2*length*H}, writes={dst:2*length*H})


@lru_cache
def layer_schedule(length, layer, lines, aux=1, *, dynamic=True):
    """layer=0은 첫 전역 층, 1은 국소 층, 3은 정규화가 있는 전역 층이다."""
    before = layer != 0
    pipeline = 6 if dynamic else 5
    jobs_rotary = 2*length*HEADS
    jobs_geglu = length*I//HEAD_WIDTH
    first = "y" if before else "x"
    rows = [
        stage("control", 45 if dynamic else 43),  # 동적 헤더에 두 낱말 추가.
        stage("tables", 4+EXP+GELU, load=(("attention", EXP), ("geglu", GELU)),
              coeff=(EXP+GELU)*2+(156 if dynamic else 148)),
        norm("norm1", length, aux, "x", "y") if before else stage("norm1",4),
        *([narrow("shift_qkv",length,H,aux,first)] if dynamic else []),
        projection("qkv",length,H,3*H,lines,"n8" if dynamic else first,"qkv",narrow=dynamic,pipeline=pipeline),
        stage("rotary",4+70*ceildiv(jobs_rotary,aux),post="rotary",post_ticks=jobs_rotary*(HEAD_WIDTH+2),
              coeff=8*length*H,coeff_load=length*(HEAD_WIDTH//2)*4,
              reads={"qkv":4*length*H},writes={"qkv":4*length*H}),
        attention(length,layer,aux),
        projection("output",length,H,H,lines,"ctx","z",pipeline=pipeline),
        residual("residual1",length,aux,"x","x2"),
        norm("norm2",length,aux,"x2","y"),
        *([narrow("shift_in",length,H,aux,"y")] if dynamic else []),
        projection("mlp_in",length,H,2*I,lines,"n8" if dynamic else "y","u",narrow=dynamic,pipeline=pipeline),
        stage("geglu",5+74*ceildiv(jobs_geglu,aux),post="geglu",post_ticks=jobs_geglu*(HEAD_WIDTH+5),
              coeff=4,reads={"u":4*length*I},writes={"g":2*length*I}),
        *([narrow("shift_out",length,I,aux,"g")] if dynamic else []),
        projection("mlp_out",length,I,H,lines,"n8" if dynamic else "g","z",narrow=dynamic,pipeline=pipeline),
        residual("residual2",length,aux,"x2","x"),
    ]
    return tuple(rows)


def head_schedule(length, lines, aux, lateon):
    rows = [norm("final_norm",length,aux,"x","y")]
    if lateon:
        places = (("y","u"),("u","z"),("z","ctx"))
        for index,((inputs,outputs),(src,dst)) in enumerate(zip(LATEON_PROJECTIONS,places,strict=True),1):
            rows.append(projection(f"lateon_{index}",length,inputs,outputs,lines,src,dst))
        return rows
    rows += [
        stage("mean",52+length*ceildiv(H,aux),post="mean",post_ticks=52*min(aux,H)+length*H,
              coeff=4,reads={"y":2*length*H},writes={"z":2*H}),
        projection("pooler",1,H,H,lines,"z","ctx"),
        stage("head_gelu",GELU+2+ceildiv(H,aux),post="interp",post_ticks=H+2*min(aux,H),
              load=(("interp",GELU),),coeff=GELU*2,reads={"ctx":2*H},writes={"z":2*H}),
        norm("head_norm",1,aux,"z","ctx"),
        projection("classifier",1,H,1,lines,"ctx","z",score=True),
    ]
    return rows


@lru_cache
def workload(length, lines, aux=1, *, lateon=False):
    representatives = Counter(0 if i == 0 else 3 if i%MODERN_GLOBAL_EVERY == 0 else 1 for i in range(MODERN_LAYERS))
    stages = [(n,s) for i,n in representatives.items() for s in layer_schedule(length,i,lines,aux)]
    stages.extend((1,s) for s in head_schedule(length,lines,aux,lateon))
    return tuple(stages)


def activation_read_requests(stage_row):
    """SRAM에 읽기를 내는 횟수. L16 원본의 ar_en은 380,352회다."""
    transfers = stage_row["reads"]
    name = stage_row["stage"]
    if name=="attention":
        keys = stage_row["score_writes"]
        q_bytes = transfers["qkv"]-4*HEAD_WIDTH*keys
        return {"qkv":q_bytes//(2*CHIP_LANES)+5*keys}
    if stage_row["dot"]:
        size = CHIP_LANES*(1 if stage_row["dot"]=="dot8" else 2)
    elif name=="rotary" or name.startswith("residual") or name=="geglu":
        size = 2*HEAD_WIDTH
    else:
        size = 2
    return {key:ceildiv(value,size) for key,value in transfers.items()}


def row_load_ticks(stage_row):
    """한 클록에 가중치 16바이트를 싣는다. 주의의 Q도 같은 행 레지스터에 쓴다."""
    if stage_row["stage"]=="attention":
        q_bytes = stage_row["reads"]["qkv"]-4*HEAD_WIDTH*stage_row["score_writes"]
        return q_bytes//(2*CHIP_LANES)
    return stage_row["weights"]//CHIP_LANES


def resident_fractions(length, capacity):
    """칩 주소 배치는 쌍 전체에서 고정. 끝에 걸친 영역의 접근은 균등하다고 둔다."""
    sizes = dict(n8=length*max(H,I), qkv=6*length*H, x=2*length*H, ctx=2*length*H,
                 y=2*length*H, x2=2*length*H, u=4*length*I, g=2*length*I, z=2*length*H)
    fractions = {}
    for name, size in sizes.items():
        fit = min(capacity,size)
        fractions[name] = (fit,size)
        capacity -= fit
    return fractions


def lane_options():
    # 현재 층은 마지막 타일이 차므로 폭 H를 나누는 구성만 고른다.
    return tuple(n for n in range(1,H+1) if H%n == 0)


def bottleneck(length, lines, aux):
    totals = Counter()
    for count, s in workload(length, lines, aux):
        family = "post" if s["post"] else "projection" if s["dot"] else "setup"
        totals[family] += count*s["cycles"]
    return totals

"""Scale Icarus layer phase cycles and memory traffic with token count and lane count.

The baseline is the 9df6598 simulation with real coefficients at L=16, P=16, all16. Dynamic shifts,
auxiliary replication, the score head, and LateOn use estimates by phase. Process one candidate at a time.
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
LATEON_PROJECTIONS = ((H, 1536), (1536, H), (H, 128))  # Three LateOn projections from the precomputation experiment.
LATEON_QUERY_TOKENS = (32, 256)  # Two query lengths from the precomputation experiment.
VECTOR_POOL = 100  # Fixed MaxSim candidate pool from the first gate.
EXP = (65536 // WIDE_EXP_STEP + 1)
GELU = (65536 // WIDE_GELU_STEP + 1)
ANCHOR_LENGTH = 16  # measured, rtl16/layer-real/sim16.log
ANCHOR_LINES = CHIP_LANES  # Lane count from the same log.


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
    # Load two coefficients and the weight block in series. Broadcast each activation input across a tile.
    # The trace's 8-cycle tile tail was 5 dot-product stages plus 3 control cycles. The new requantizer has 6 stages.
    weights = inputs * outputs
    out_bytes = (6 if score else 2) * tokens * outputs
    return stage(name, 4 + outputs*(packs+2) + tiles*(tokens*packs+pipeline+3),
                 dot="dot8" if narrow else "dot16x8", dot_ticks=outputs*(tokens*packs+pipeline),
                 weights=weights, coeff=outputs*(6 if score else 11),
                 reads={src:tokens*inputs*tiles*(1 if narrow else 2)}, writes={dst:out_bytes})


def norm(name, length, aux, src, dst):
    # The module test takes 2H+87 cycles per row. Layer control adds 6 per row and 5 for setup and finish.
    return stage(name, 5 + ceildiv(length, aux)*(2*H+93), post="norm", post_ticks=length*(2*H+87),
                 coeff=10*length*H+4, coeff_load=10*H+4, reads={src:4*length*H}, writes={dst:2*length*H})


def narrow(name, length, width, aux, src):
    # The standalone test takes 2W+3 cycles per row. The 7623274 L8/W128 layer trace also includes 5 per row and 4 for transitions.
    return stage(name, 4 + ceildiv(length, aux)*(2*width+8), post="shift", post_ticks=length*(2*width+3),
                 reads={src:4*length*width}, writes={"n8":length*width})


def attention(length, layer, aux):
    keys = key_widths(length, layer)
    head_rows = length*HEADS
    key_rows = HEADS*sum(keys)
    # QK and AV together take 6 cycles per key. Count 135 for row control/output and the rest for head and phase transitions.
    ticks = 6*key_rows + 135*head_rows
    parallel_ticks = max(ceildiv(ticks, aux), 6*max(keys)+135)
    # Q, K, and V share one physical buffer. Write the 48-bit score once and read it twice per key.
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
    """Layer 0 is the first global layer, 1 is local, and 3 is global with normalization."""
    before = layer != 0
    pipeline = 6 if dynamic else 5
    jobs_rotary = 2*length*HEADS
    jobs_geglu = length*I//HEAD_WIDTH
    first = "y" if before else "x"
    rows = [
        stage("control", 45 if dynamic else 43),  # The dynamic header has two extra words.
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
    """Count SRAM read requests. The raw L16 trace shows 380,352 ar_en assertions."""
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
    """Load 16 weight bytes per cycle. Attention writes Q into the same row registers."""
    if stage_row["stage"]=="attention":
        q_bytes = stage_row["reads"]["qkv"]-4*HEAD_WIDTH*stage_row["score_writes"]
        return q_bytes//(2*CHIP_LANES)
    return stage_row["weights"]//CHIP_LANES


def resident_fractions(length, capacity):
    """The chip address map is fixed throughout the pair. Assume uniform accesses in any partly resident region."""
    sizes = dict(n8=length*max(H,I), qkv=6*length*H, x=2*length*H, ctx=2*length*H,
                 y=2*length*H, x2=2*length*H, u=4*length*I, g=2*length*I, z=2*length*H)
    fractions = {}
    for name, size in sizes.items():
        fit = min(capacity,size)
        fractions[name] = (fit,size)
        capacity -= fit
    return fractions


def lane_options():
    # The current layer fills the final tile, so choose only lane counts that divide width H.
    return tuple(n for n in range(1,H+1) if H%n == 0)


def bottleneck(length, lines, aux):
    totals = Counter()
    for count, s in workload(length, lines, aux):
        family = "post" if s["post"] else "projection" if s["dot"] else "setup"
        totals[family] += count*s["cycles"]
    return totals

"""Deployed MiniLM dimensions and the integer tensor and fixed-point interfaces."""
# Deployed configuration: https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/blob/233902d25c440f23af6f7d6e94d2946bac0bee0a/config.json
LAYERS = 6
HIDDEN = 384
HEADS = 12
INTERMEDIATE = 1536
VOCAB = 30522
POSITIONS = 512
SEGMENTS = 2

# Deployed configuration for the first gate's medium reranker.
# https://huggingface.co/Alibaba-NLP/gte-reranker-modernbert-base/blob/f7481e6055501a30fb19d090657df9ec1f79ab2c/config.json
MODERN_MODEL = "Alibaba-NLP/gte-reranker-modernbert-base"
MODERN_REFERENCE_PRECISION = "dynamic"  # Default validated on FiQA and ArguAna (decision 122).
MODERN_NARROW_GROUPS = ("norm-first", "norm-last", "mlp-arms", "mlp-gate", "qkv", "head")
MODERN_NARROW_PROFILES = {"mixed": ("qkv", "head")}
MODERN_DYNAMIC_SITES = ("qkv-input", "mlp-input", "mlp-gate")
MODERN_DYNAMIC_PROFILES = {"dynamic": MODERN_DYNAMIC_SITES}
MODERN_LAYERS = 22
MODERN_HIDDEN = 768
MODERN_HEADS = 12
MODERN_INTERMEDIATE = 1152
MODERN_VOCAB = 50368
MODERN_GLOBAL_EVERY = 3
MODERN_LOCAL_RADIUS = 64
MODERN_ROPE_LOCAL = 10_000
MODERN_ROPE_GLOBAL = 160_000
ROPE_FRAC = 14  # Represent sin/cos exactly at ±1 in s16.
WIDE_ACC_BITS = 48  # Shared accumulator width for s16×s8 projections, s16×s16 scores, and u16×s16 value mixing.
WIDE_MULT_FRAC = 30  # Wide requantization scales for weight projections and GeGLU.
WIDE_DELTA_FRAC = 12  # u16 score distance after subtracting the row maximum.
WIDE_LOGIT_FRAC = 32  # Scale that converts raw dot products to score-distance units.
WIDE_MIX_RECIP_FRAC = 46  # Positive reciprocal of the sum of u16 exponentials.
WIDE_EXP_STEP = 16  # Table spacing in u16 Q12 score-distance units.
WIDE_GELU_STEP = 64  # GELU table spacing in s16 input address units.

ACT_BITS = 8
RESIDUAL_BITS = 16
MODERN_NARROW_SHIFT = RESIDUAL_BITS - ACT_BITS  # Round to the s8 grid while keeping the s16 range fixed.
MODERN_DYNAMIC_MAX_SHIFT = MODERN_NARROW_SHIFT + 1  # Fit the largest absolute s16 value below the positive s8 limit.
CHIP_LANES = 16  # EdgeBERT reports the best energy at a vector MAC width of 16 (decision 109).
ACC_BITS = 32
ACT_MIN, ACT_MAX = -(1 << (ACT_BITS - 1)), (1 << (ACT_BITS - 1)) - 1
RESIDUAL_MIN, RESIDUAL_MAX = -(1 << (RESIDUAL_BITS - 1)), (1 << (RESIDUAL_BITS - 1)) - 1
ACC_MIN, ACC_MAX = -(1 << (ACC_BITS - 1)), (1 << (ACC_BITS - 1)) - 1
PROB_MAX = (1 << ACT_BITS) - 1

# Scales are positive Q24. Projection multipliers are 32-bit Q23.
SCALE_FRAC = 24
SCALE_ONE = 1 << SCALE_FRAC
MULT_FRAC = 23
MULT_ONE = 1 << MULT_FRAC
LOGIT_FRAC = 8
ACTIVATION_FRAC = 12
LUT_FRAC = 4

# Fraction bits for the variance square root and normalized values, plus Q18 for gamma and beta.
NORM_ROOT_FRAC = 7
NORM_VALUE_FRAC = 15
NORM_AFFINE_FRAC = 18
NORM_AFFINE_ONE = 1 << NORM_AFFINE_FRAC
NORM_RECIP_FRAC = 42  # Divide 2**42 by a u32 denominator and round to nearest, with ties up.
ATTENTION_RECIP_FRAC = 24  # Use the same rounding with a u17 denominator after adding fraction bits to the u31 Q23 context scale.
MEAN_RECIP_FRAC = 15  # Use the same rounding with a u10 denominator after adding fraction bits to the u31 Q23 mean scale.

# Set the sum of the wide addition's input scales to this value. Even its product with the largest s8 magnitude fits in s16.
WIDE_SCALE_TARGET = 200

# Resolution map. Corpus and user counts come from archive/decisions/TASK.md condition 6. Wait times come from the map instructions.
MAP_CORPUS_SIZES = (1_000, 100_000, 1_000_000)
MAP_LENGTHS = (128, 256)
MAP_DATASETS = ("fiqa", "webmasters", "scifact", "arguana")
MAP_WAIT_S = (1, 3, 30, 8 * 60 * 60)
MAP_POWER_W = 2  # Assumed by the orchestrator. Average power over the whole wait.

MAP_MEMBERS = (2, 8, 1_024)
MAP_DAYS = 30          # Assume 30 days in a month.
MAP_POSTS_PER_DAY = 1  # Assumed daily posts per user.
MAP_BYTES_PER_POST = 4 * 1_024  # Assumed source size per post.

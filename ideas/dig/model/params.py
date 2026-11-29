"""MiniLM의 배포 크기와 정수 텐서·고정소수점 인터페이스."""
# 배포 설정 https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/blob/233902d25c440f23af6f7d6e94d2946bac0bee0a/config.json
LAYERS = 6
HIDDEN = 384
HEADS = 12
INTERMEDIATE = 1536
VOCAB = 30522
POSITIONS = 512
SEGMENTS = 2

# 첫 관문의 중간 재순위 모형. 사양 어림에만 쓰는 공개 설정.
# https://huggingface.co/Alibaba-NLP/gte-reranker-modernbert-base/blob/f7481e6055501a30fb19d090657df9ec1f79ab2c/config.json
MODERN_MODEL = "Alibaba-NLP/gte-reranker-modernbert-base"
MODERN_LAYERS = 22
MODERN_HIDDEN = 768
MODERN_HEADS = 12
MODERN_INTERMEDIATE = 1152
MODERN_VOCAB = 50368
MODERN_GLOBAL_EVERY = 3
MODERN_LOCAL_RADIUS = 64
MODERN_ROPE_LOCAL = 10_000
MODERN_ROPE_GLOBAL = 160_000
ROPE_FRAC = 14  # s16에서 sin/cos의 ±1까지 정확히 표현한다.

ACT_BITS = 8
RESIDUAL_BITS = 16
ACC_BITS = 32
ACT_MIN, ACT_MAX = -(1 << (ACT_BITS - 1)), (1 << (ACT_BITS - 1)) - 1
RESIDUAL_MIN, RESIDUAL_MAX = -(1 << (RESIDUAL_BITS - 1)), (1 << (RESIDUAL_BITS - 1)) - 1
ACC_MIN, ACC_MAX = -(1 << (ACC_BITS - 1)), (1 << (ACC_BITS - 1)) - 1
PROB_MAX = (1 << ACT_BITS) - 1

# 배율은 양수 Q24, 사상은 32비트 Q23 곱셈 계수다.
SCALE_FRAC = 24
SCALE_ONE = 1 << SCALE_FRAC
MULT_FRAC = 23
MULT_ONE = 1 << MULT_FRAC
LOGIT_FRAC = 8
ACTIVATION_FRAC = 12
LUT_FRAC = 4

# 분산 제곱근과 표준화의 중간 소수 자릿수, 감마와 베타의 Q18.
NORM_ROOT_FRAC = 7
NORM_VALUE_FRAC = 15
NORM_AFFINE_FRAC = 18
NORM_AFFINE_ONE = 1 << NORM_AFFINE_FRAC
NORM_RECIP_FRAC = 42  # 분모 u32, 2**42의 양의 나눗셈을 가장 가까운 정수(절반 올림)로.
ATTENTION_RECIP_FRAC = 24  # 분모 u17, u31 Q23 문맥 배율의 자릿수를 더해 같은 규칙으로.
MEAN_RECIP_FRAC = 15  # 분모 u10, u31 Q23 평균 배율의 자릿수를 더해 같은 규칙으로.

# 넓은 합의 입력 배율 총합을 이 값에 맞춘다. s8의 최대 절댓값과 곱해도 s16에 든다.
WIDE_SCALE_TARGET = 200

# 해상도 지도. 원본과 이용자 규모는 TASK.md 조건 6, 기다림은 지도 지시문에서 가져왔다.
MAP_CORPUS_SIZES = (1_000, 100_000, 1_000_000)
MAP_LENGTHS = (128, 256)
MAP_DATASETS = ("fiqa", "webmasters", "scifact", "arguana")
MAP_WAIT_S = (3, 30, 300, 8 * 60 * 60)
MAP_POWER_W = 2  # 지휘가 가정함. 기다림 전체에 걸친 평균 전력이다.
MAP_SUMMARY_WAIT_S = 30

MAP_MEMBERS = (2, 8, 1_024)
MAP_DAYS = 30          # 한 달을 30일로 둔 가정.
MAP_POSTS_PER_DAY = 1  # 이용자당 하루 게시 수 가정.
MAP_BYTES_PER_POST = 4 * 1_024  # 게시물 하나의 원본 크기 가정.

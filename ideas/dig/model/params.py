"""MiniLM의 배포 크기와 정수 텐서·고정소수점 인터페이스."""
# 배포 설정 https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/blob/233902d25c440f23af6f7d6e94d2946bac0bee0a/config.json
LAYERS = 6
HIDDEN = 384
HEADS = 12
INTERMEDIATE = 1536
VOCAB = 30522
POSITIONS = 512
SEGMENTS = 2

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

# 넓은 합의 입력 배율 총합을 이 값에 맞춘다. s8의 최대 절댓값과 곱해도 s16에 든다.
WIDE_SCALE_TARGET = 200

"""Node-box multiplier parameters. Other files refer to these named values."""

# BN254 base field modulus (EIP-196 field_modulus). The source gen_vectors.py and mont_mul_pipe.sv use the same value.
P = 21888242871839275222246405745257275088696311157297823662689037894645226208583

# Montgomery radix: 256 bits, four 64-bit words of the CIOS datapath (source gen_vectors.py R).
R = 1 << 256

# -P^-1 mod R, the constant NP_FULL in mont_mul_pipe.sv (source gen_vectors.py NP).
NP = -pow(P, -1, R) % R

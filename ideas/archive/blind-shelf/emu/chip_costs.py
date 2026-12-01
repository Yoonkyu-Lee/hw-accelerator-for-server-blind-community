"""Model overlapped shelf scanning and estimate expansion and folding times from operation counts."""
from params import MODULI, N

# Value, label, and source. Each pair serves two moduli in parallel.
CHIP_CLOCK = (250_000_000, "estimated", "Apporto Design Compiler, FreePDK45. Reduction and butterfly meet 4 ns with 0.00 slack. No placement or routing. Streaming transforms and the top lane were not synthesized")
CHIP_SCAN = (1, "measured", "Icarus scan_lane. Two modulus lanes accept one byte and overlap transform with MACs for two ciphertext rows")
CHIP_TRANSFORM = (N, "measured", "Icarus ntt_stream and intt_stream. Interval for consecutive polynomials")
CHIP_FOLD_MAC = (1, "rough", "Expansion and folding control are unimplemented. Assume one cycle per coefficient MAC per modulus")
CHIP_PAIR_W = (0.22, "rough", "Decision 50. Multiply synthesized butterfly power by count and add memory-cell leakage. Excludes memory dynamic power and routing")
INVERSE_BUTTERFLIES = N.bit_length() - 1
INVERSE_BUTTERFLY_W = (6.42e-3, "estimated", "Design Compiler FreePDK45 4 ns dynamic power for butterfly_gs")
INVERSE_SCALE_W = (2.41e-3, "estimated", "Design Compiler FreePDK45 4 ns dynamic power for reduce_q. Apply it to reduction after multiplying by N^-1")
RESIDUE_BITS = max(MODULI).bit_length()
INVERSE_TWIDDLE_BITS = (N - 1) * RESIDUE_BITS
INVERSE_DELAY_BITS = 2 * INVERSE_TWIDDLE_BITS
DFF_LEAK_W = (54.98e-9, "transcribed", "Leakage of a FreePDK45 DFF cell")
MUX2_LEAK_W = (18.55e-9, "transcribed", "Leakage of a FreePDK45 MUX2 cell")
INVERSE_LANE_W = (INVERSE_BUTTERFLIES * INVERSE_BUTTERFLY_W[0] + INVERSE_SCALE_W[0]
                  + (INVERSE_DELAY_BITS + INVERSE_TWIDDLE_BITS) * (DFF_LEAK_W[0] + MUX2_LEAK_W[0]))
CHIP_REDUCED_PAIR_W = (
    CHIP_PAIR_W[0] + len(MODULI) * INVERSE_LANE_W,
    "rough",
    f"forward transform and scan {CHIP_PAIR_W[0]} W + {len(MODULI)} × ({INVERSE_BUTTERFLIES} × {INVERSE_BUTTERFLY_W[0]} W "
    f"+ {INVERSE_SCALE_W[0]} W + ({INVERSE_DELAY_BITS} + {INVERSE_TWIDDLE_BITS}) × "
    f"({DFF_LEAK_W[0]} W + {MUX2_LEAK_W[0]} W)). Butterfly and reduction use Design Compiler FreePDK45 at 4 ns. Cell leakage is transcribed",
)
CHIP_PAIR_COUNTS = (
    (1, "assumed", "minimum grade with two modulus lanes"),
    (2, "assumed", "twice the minimum grade"),
    (18, "rough", "Matches a storage device delivering about 4 GiB/s of source data at 250 MHz"),
)

# Counted by count_fetch (e31f9d1): forward transforms, inverse transforms, and MACs for a 384 MiB fetch, summed across moduli.
# Rough: hold expansion and packing fixed for reduced-query search. Scale only folding with shelf size.
SPIRAL_REFERENCE_BYTES = 384 << 20
SPIRAL_EXPAND_PACK = (14_678, 5_056, 57_647_104)
SPIRAL_FOLD = (20_832, 3_024, 85_327_872)


def chip_time_rates(pairs, reduced, *, instant=False):
    """Fixed seconds per request and seconds per original byte. Use scan_lane's measured overlapped service interval."""
    if instant:
        return 0, 0

    rate = CHIP_CLOCK[0] * pairs
    per_byte = CHIP_SCAN[0] / rate
    fixed = 0
    if reduced:
        # Divide operation counts across both moduli by the number per pair, then apply transform and coefficient-operation cycles.
        def seconds(operations):
            forward, inverse, mac = operations
            cycles = (forward + inverse) * CHIP_TRANSFORM[0] + mac * CHIP_FOLD_MAC[0]
            return cycles / (rate * len(MODULI))

        fixed = seconds(SPIRAL_EXPAND_PACK)
        per_byte += seconds(SPIRAL_FOLD) / SPIRAL_REFERENCE_BYTES
    return fixed, per_byte

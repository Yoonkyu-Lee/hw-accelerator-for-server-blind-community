# Public implementations to run as baselines, and when "download everything" becomes cheap

Survey date 2026-11-28. Labels: **read in the repository** (downloaded and read the files), **confirmed by running** (ran it on this laptop and saw the output), **published**, **measured** (an existing measurement in `ideas/blind-shelf/INTENT.md`), **rough** (calculation only), **not measured**. Files were downloaded outside the repository, to `/tmp/baseline_ext/` (Windows side) and `~/bl/` in WSL. No tracked file of this repository was touched. This laptop has a Core Ultra 9 185H (AVX2 yes, AVX-512 no). WSL (Ubuntu 24.04) uses the same CPU and has 11 GiB of memory. We checked in `/proc/cpuinfo` that it has no `avx512*` flag at all.

## 1. Conclusion first

| Baseline | Can it run on this laptop? | Reason |
|---|---|---|
| **YPIR** (menonsamir/ypir) | **No.** It does not produce correct answers on this CPU. | The core multiplication (`fast_batched_dot_product_avx512`) is written only with AVX-512 instructions. The README also lists AVX-512 as its first requirement. The Windows build failed first while compiling `matmul.cpp` (confirmed by running). |
| **SimplePIR / DoublePIR** (ahenzinger/simplepir) | **Yes** (in WSL, with Go and gcc). Communication numbers were confirmed by running. Throughput is in section 4 below. | It uses only `-march=native` and no AVX-512. It is a single-thread implementation. |
| Download the whole library | No implementation is needed. Compare by formula (section 3). | |
| Download only the index and search on my own box | Same. | |

To measure YPIR we need a machine with AVX-512 (for example the AWS r6i.16xlarge the authors used; whether the Apporto CAD desktop has AVX-512 is unconfirmed). Rewriting the kernel in AVX2 means writing new code, and the speed it gives is not the speed of the public implementation. An emulator such as Intel SDE can be used only to check correctness, and its timing cannot be trusted (rough).

## 2. Situation of each repository

### YPIR — https://github.com/menonsamir/ypir (read in the repository)

- License MIT. Languages: Rust (about 5,800 lines) and C++ (`src/matmul.cpp`). Last commit 2025-04-01 (`a73e550`).
- Toolchain: `rust-toolchain.toml` pins **nightly-2024-02-07**. The source uses `#![feature(stdarch_x86_avx512)]`. Dependencies are `spiral-rs` (menonsamir/spiral-rs, commit 6929441) and `cc`. `.cargo/config.toml` sets `target-cpu=native`.
- AVX-512: item 1 of the README requires "Ubuntu, a CPU with AVX-512". In the code, `fast_batched_dot_product_avx512` is called unconditionally for the server's first multiplication (`server.rs` line 298) and second multiplication (line 812). The fallback for a CPU without `avx512f` is only an empty shell that casts pointers to u64, so it cannot produce correct values (read from the source).
- Windows: we installed nightly-2024-02-07 with rustup (`rustup toolchain install nightly-2024-02-07 --profile minimal`; it succeeded. The rustup self-update in the same command failed with "access denied deleting setup file", but the toolchain was installed) and ran `cargo +nightly-2024-02-07 build --release`. `build.rs` passes `-march=native -std=c++11` to `cl.exe`, and compiling `matmul.cpp` failed with exit code 2 (confirmed by running). WSL has no cargo or rustup, and the Windows ones are for MSVC, so building on Linux needs a rustup install first. Since the CPU has no AVX-512 anyway, we did not try.
- Record size: standard YPIR has an item size of **1 to 8 bits** (`ITEM_SIZE_BITS` above 8 is not supported; `run.rs` and the README). Our chunk (32 KiB) works only with **YPIR+SP** (the `-i` option). An item must be at least 28,672 bits (3.5 KiB), and a large record is turned into `N' = N·B/28672` items of 28,672 bits (README). For our setting (1 GiB library, 32 KiB chunk = 262,144 bits) the item count is `N = 2^15` and `N' ≈ 299,593` (rough). We could not confirm in the code whether the database size must be a power of two.
- Communication: the README example (database about 134 MB, 1-bit items, standard YPIR) gives **604,160 B uploaded for the query, 12,288 B downloaded for the response, 0 offline download** (read in the repository). The same README says that SimplePIR instead of YPIR would have needed a hint of 29,360,128 B (28 MiB). For a 32 GB database the paper gives 2.5 MB total communication and no hint (published; the values read in `survey-1-decentralization.md` and `survey-1-private-search.md`). **YPIR+SP communication at our size (32 KiB chunk, 1 GiB): not measured.**
- When the library changes: the offline step (the server's preprocessing of the database) must be redone. In the README example, a 134 MB database takes 3,965 ms of server time, of which SimplePIR hint computation is 2,539 ms (read in the repository). There is no hint for the client to download and keep ("silent preprocessing"). Time at 1 GiB: not measured (about 30 seconds if almost linear in size; rough).
- Server time example: in the same example the online server time is 402 ms (of which packing LWE to RLWE is 387 ms). That machine is an AWS r6i.16xlarge. It is not a value from this laptop.

### SimplePIR / DoublePIR — https://github.com/ahenzinger/simplepir (read in the repository)

- License MIT. Languages: Go and C (cgo, `pir.c`). Last commit 2023-01-13 (`e9020b0`). Dependencies are only standard Go and a C compiler (`go.mod` has no external module).
- CPU: it uses only `-O3 -march=native` and does not require AVX-512. The README says the flag can be removed on a machine that cannot use `-march=native`. The implementation is single-threaded ("Our code uses a single thread of execution", README).
- Tools: this laptop had no Go. WSL had gcc and g++ but no Go, so we unpacked `go1.23.4.linux-amd64.tar.gz` into the WSL home (`~/bl/go`, outside the repository). The Windows side has neither Go nor gcc. So **WSL is needed**.
- Record and library size: set with the environment variables `LOG_N` (item count 2^n) and `D` (item size, bits). A 1 GiB library with 32 KiB chunks is `LOG_N=15 D=262144`. A long record is split over several columns (paper section 4.3).
- Communication (confirmed by running; values computed analytically with `go test -run=BW`; the unit KB is the code's output as is, and we read it as 1024 B):
  - **SimplePIR, 1 GiB library, 32 KiB chunk (`LOG_N=15 D=262144`)**: offline hint 216,160 KB (about 211 MiB), query upload 64 KB, response download 211 KB. The hint is about 20% of the library size.
  - SimplePIR, same library, 1-bit items `LOG_N=33 D=1`: hint 123,572 KB (about 121 MB), query 120 KB, response 120 KB. This matches the paper summary "121 MB hint, 242 KB per query".
  - DoublePIR: with 1-bit items, hint 16,384 KB, query 312 KB, response 32 KB, which matches the paper. But **with a long record (`D=262144`) the output is abnormal** (it raises the library size to 2^30 and gives a hint of 471,547,904 KB, and so on). We do not use DoublePIR numbers at this size.
- When the library changes: the hint is the product of the whole library and a public matrix, so it must be recomputed when the library changes, and **the client must download the changed hint again** (paper structure). We could not measure the server's hint computation time this time (the benchmark skips preprocessing; section 4).

## 3. When downloading everything or downloading only the index is cheaper than our method

Symbols (for one neighbor's library):
- `S` library size, `Δ` amount that changes per day, `T` number of days watched, `q` number of chunks fetched from that neighbor per day.
- Cost of one chunk in our method (Spiral family) `c = Q + R` (query `Q`, response `R`), and the key `K` uploaded once at the start. Our measurement: `Q = 16 KB`, `R = 86 KB`, `K ≈ 1.7 MB` (32 KiB chunk, 1 GiB library, measured). `c = 102 KB` is about 3.1 times the 32 KiB chunk (rough).
- Lines: my downlink `d`, and the uplink `u` of the neighbor (the serving side).

**When downloading everything wins on communication.** Over `T` days the bytes received from one neighbor are `S + Δ·T` (keeping a copy) versus `K + q·c·T` (blind fetch).
- If `q·c ≤ Δ`, blind fetch is always cheaper.
- If `q·c > Δ`, the copy is cheaper from day `T* = (S − K) / (q·c − Δ)` onward.
- The copy starts only after the neighbor **uploads `S` once**. If the neighbor's uplink is `u`, the first person costs `S/u`, and `n` reading neighbors cost `n·S/u`. With blind fetch the neighbor's uplink is only `R` per chunk.
- With a copy, everything the neighbor uploaded piles up on my storage (storage `S`), and even if the neighbor wants to hand out only a few chunks (an access condition), there is no way to enforce that (rough, from the structure). In a setup where the neighbor's library holds private chunks, a copy does not work.
- Compute side: for a neighbor serving blindly, one chunk means scanning the whole library (1 GiB: 3.3 seconds with all processor cores, 20.4 seconds with one core, measured). It happens `n·q` times per day, so the time the neighbor's box spends per day is `n·q·3.3 s` (all cores). With download-everything, the neighbor's compute is 0. This term is what the chip tries to reduce.

**When downloading only the index beats hidden search.** For search, suppose we download an index with one embedding per document (size `I`, daily change `δ`), search it in plaintext on my own box, and fetch only the found chunks blindly. The difference between the two plans is `I + δ·T` versus `K_s + q_s·c_s·T` (`q_s` searches per day, `c_s` communication of one hidden search). We have not measured `c_s` yet. Setting it equal to the chunk fetch's query and response size (102 KB) is an estimate. The index of 1 million documents (192 dimensions, 4 bits, 96 B per document) is `I ≈ 96 MB` (rough, `survey-1-private-search.md`). This index means **I hold the neighbor's whole list of library contents**, so the neighbor cannot hide who holds what (a remaining objection).

**Two examples with numbers.** One neighbor, library `S = 1 GiB`, `q = 100` chunks per day (what I actually read is about 3.1 MiB per day), and a box read by `n = 8` people. The daily communication of our method is `q·c = 100 × 102 KB ≈ 9.7 MiB` (rough, unit KB = 1000 B).

| | Example 1: home fiber (100 Mbps down, 100 Mbps up) | Example 2: slow uplink (10 Mbps down, 1 Mbps up) |
|---|---|---|
| Time to receive the first copy (1 GiB) | My downlink about 1.4 min. Neighbor's uplink about 1.4 min | My side about 14 min. **Neighbor's uplink about 2.4 hours** (rough) |
| One blind fetch (upload query, download response) | Upload 0.001 s, download 0.007 s | Upload 0.13 s, download 0.07 s. The neighbor needs 0.7 s to send the response out |
| First upload of the 1.7 MB key | 0.14 s | 13.6 s |
| First copy for the `n=8` neighbors who read | About 11 min of uplink | **About 19 hours of uplink** |
| Neighbor's uplink use per day, blind fetch | 8 people × 100 × 86 KB ≈ 66 MiB | Same. About 9 min at 1 Mbps uplink |
| Neighbor box's compute per day, blind serving | 800 times × 3.3 s ≈ 0.73 hours (all cores), 4.5 hours with one core | Same |
| When `Δ = 20 MiB/day` | Keeping the copy costs 20 MiB per day, more than blind fetch (9.7 MiB). Blind fetch is always cheaper | Same |
| When `Δ = 2 MiB/day` (quiet library) | From `T* = (1024 − 1.7) / (9.7 − 2) ≈ 132` days on, the copy is cheaper in communication. The neighbor's compute is also 0 | Same. But the first copy starts only after 2.4 hours of uplink (per neighbor) |
| When downloading only the index (`I = 96 MB`) beats hidden search (10 searches per day, assuming `c_s = c`) | `T = 96 MB / (10 × 102 KB) ≈ 94` days | Same. The first index download is about 77 seconds on my downlink (10 Mbps), and 96 MB / 1 Mbps ≈ 12.8 min on the neighbor's uplink |

How to read it: if the line is generous and the library is quiet, the copy wins. If the library changes often or the neighbor's uplink is slow, blind fetch wins. The range where our chip is useful is **where the neighbor's uplink is slow, many people read, and the library changes often, yet the neighbor must still hide access to chunks**. The conclusion of this formula is that with a generous line the chip is not needed.

## 4. Side-by-side table with our method (32 KiB chunk, 1 GiB library)

| | Our method (Spiral, spiral-rs) | SimplePIR | YPIR+SP | Download everything |
|---|---|---|---|---|
| What is exchanged first | About 1.7 MB key uploaded (measured) | **About 211 MiB hint downloaded** (confirmed by running, analytic computation) | Nothing downloaded (paper and README). Upload at our size: not measured | The 1 GiB library |
| One query upload | 16 KB (measured) | 64 KB (confirmed by running) | Not measured. The 134 MB, 1-bit example is 604,160 B (read in the repository) | 0 |
| One response download | 86 KB (measured) | 211 KB (confirmed by running) | Not measured. The same example is 12,288 B | 0 |
| Total communication for one chunk | 102 KB (measured) | 275 KB (confirmed by running) | Not measured | 0 |
| When the library changes | Library transformation is redone on every request, so nothing separate (kept at original size) | The server recomputes the hint and the client downloads it again | The server redoes preprocessing (about 4 seconds for 134 MB, README). Nothing for the client to download | Only the changed amount `Δ` |
| Server compute, one 1 GiB chunk | 3.3 seconds with all cores, 20.4 seconds with one core (measured) | The paper says about 10 GB/s for one core, so about 0.1 seconds (rough, published). The value on this laptop is below | The paper says 12.1 GB/s for one core at 32 GB (published). It does not run on this laptop | 0 |
| On this laptop | Runs (measured) | Runs (WSL). Throughput below | **Does not run** | Not applicable |

We ran SimplePIR's server throughput once on this laptop. The result is below.

**SimplePIR value on this laptop (preliminary measurement, one run)**: In WSL (Ubuntu 24.04, Go 1.23.4) we ran `LOG_N=15 D=262144 go test -bench BenchmarkSimplePirSingle -timeout 0 -run='^$'` (1 GiB library, 32 KiB chunk, single thread, did not check whether other agents were idle, one run within 3 minutes). The average printed by the code is **15,131 MB per second** (standard deviation 1,490 MB/s, average excluding the first run), and the two runs left in the log computed the response in 61.5 ms (16,655 MB/s) and 68.3 ms (14,987 MB/s). Query generation takes about 19 to 22 ms, and the library is loaded in memory (packed size about 1,024 MB). The communication is 64 KB up, 211 KB down, and 216,160 KB hint, the same as the calculation above. This benchmark puts a random hint in place and **skips preprocessing (hint computation)** (README: "skip the preprocessing step"), so the server time when the library changes is again not measured.

Putting this next to our measurement: our method takes 3.3 seconds with all processor cores for one 1 GiB chunk (from reading storage to the answer, measured), and SimplePIR takes about 0.07 seconds with one core (only scanning a library already in memory). That is a difference of about 50 times (rough). The scope differs (ours includes reading and transformation; SimplePIR's does not). Even so, this is a re-confirmation on this machine that "a general-purpose processor cannot do this work" does not hold for the LWE approach (decision 23). In exchange, communication is about 2.7 times larger (275 KB total versus 102 KB, query and response only), and the 211 MiB hint is needed at the start.

## 5. What is unfavorable to us

- **We cannot measure YPIR on our laptop.** The most important LWE baseline requires an AVX-512 machine. Until we find such a machine, we cannot use the claim "YPIR is this many times faster on this machine" as evidence, and can speak only with published numbers (an AWS server). This does not fit our rule that baselines run side by side on the same machine with the same vectors.
- **SimplePIR runs on this laptop, but it is a single-thread implementation.** It is not a baseline scaled up to all cores. To give the baseline its best conditions we would have to split the library across cores and run each, which is new code. Multiplying the single-thread value by the core count over-estimates, because memory bandwidth caps it.
- **The point that SimplePIR's hint is 211 MiB (about 20% of the library) is favorable to us.** Each neighbor must download a new hint every time the library changes, which is a heavy burden in our setting where the library changes often and there are many neighbors. Conversely, if the library hardly changes, it is downloaded once and done. Which is right depends on the library's change rate (`Δ`), and we have no number for it.
- **To fit YPIR's record size to ours we must use YPIR+SP, and we did not measure its communication.** Because standard YPIR is for items of 1 to 8 bits, there is no guarantee that the paper's "2.5 MB total" applies as is to our 32 KiB chunk.
- **The range where downloading everything wins is wide.** With a quiet library (for example `Δ = 2 MiB/day`), the copy becomes cheaper in communication after about four months and the neighbor's compute is 0. The weaknesses of a copy are only the neighbor's uplink (2.4 hours per neighbor at 1 Mbps) and the access condition (the neighbor cannot hand out only some chunks). We must separately show evidence that these two weaknesses really matter in our use case.
- **We did not measure `c_s` (communication of one hidden search) for our method.** The break-even against downloading only the index (about 94 days) depends on the estimate that sets it to the same size as a fetch.
- **The examples in section 3 are assumptions.** `q = 100`, `Δ = 2 or 20 MiB/day`, and `n = 8` are not values from real use. Even if the shape of the formula is right, this survey cannot tell which example is closer to reality.

## Not found, not measured

- Query, response, and hint bytes and server time of YPIR+SP (at our size).
- Preprocessing time of YPIR and SimplePIR for a 1 GiB library (value on this laptop).
- Whether this laptop's SimplePIR single-thread value is a value from a quiet environment (other agents may have been running).
- Whether the Apporto CAD desktop has AVX-512 (an item to check at first connection).

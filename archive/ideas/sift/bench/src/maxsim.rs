//! CPU baseline: MaxSim and top-10 selection over N documents with int8 document and query token vectors.
//! AVX-VNNI (vpdpbusd) packs eight query tokens into one register and broadcasts four document-token bytes for the multiply-accumulate.
//! Keep each query token's running maximum in registers during the scan, without writing the intermediate matrix to memory.
//! Index layout (first-gate index_N.bin): n (i64), T (i64), n document offsets (i64), T x 128 token values (i8), T scales (f32).
//! Score: sum of qs_i x max_j (s_j x (q8_i · d8_j)) over query tokens i. The same int8 quantizer uses max absolute value / 127 and rounds ties to even.

use std::arch::x86_64::*;
use std::sync::atomic::{AtomicUsize, Ordering};

pub const DIM: usize = 128;
pub const TOPK: usize = 10;
const BLOCK_DOCS: usize = 64; // Documents per task. Small tasks balance work across P-cores and E-cores.

pub struct Index<'a> {
    pub n: usize,
    pub t: usize,
    pub starts: &'a [i64],
    pub tok: &'a [i8],
    pub scale: &'a [f32],
}

/// The index file is a trust boundary. Check size arithmetic, a first offset of zero, strictly increasing starts (no empty documents),
/// a last start within the token range, and an untruncated file. Reject invalid files before the kernel reads them.
pub fn parse(buf: &[u8]) -> Index<'_> {
    assert!(buf.len() >= 16, "index file is shorter than its header");
    assert!(buf.as_ptr() as usize % 8 == 0, "index buffer is not 8-byte aligned");
    let rd = |o: usize| i64::from_le_bytes(buf[o..o + 8].try_into().unwrap());
    let (n, t) = (rd(0), rd(8));
    assert!(n > 0 && t > 0, "document and token counts must be positive");
    let (n, t) = (n as usize, t as usize);
    let need = (|| 16usize.checked_add(n.checked_mul(8)?)?.checked_add(t.checked_mul(DIM + 4)?))();
    assert!(need.is_some_and(|need| buf.len() >= need), "index file is truncated or its size overflowed");
    let off = 16 + 8 * n;
    let starts = unsafe { std::slice::from_raw_parts(buf.as_ptr().add(16) as *const i64, n) };
    assert!(starts[0] == 0, "first document does not start at token 0");
    assert!(starts.windows(2).all(|w| w[0] < w[1]), "document starts are not strictly increasing (empty documents are invalid)");
    assert!((starts[n - 1] as u64) < t as u64, "last document starts outside the token range");
    unsafe {
        Index {
            n,
            t,
            starts,
            tok: std::slice::from_raw_parts(buf.as_ptr().add(off) as *const i8, t * DIM),
            scale: std::slice::from_raw_parts(buf.as_ptr().add(off + t * DIM) as *const f32, t),
        }
    }
}

impl Index<'_> {
    fn bounds(&self, d: usize) -> (usize, usize) {
        let a = self.starts[d] as usize;
        let b = if d + 1 < self.n { self.starts[d + 1] as usize } else { self.t };
        (a, b)
    }
}

/// Per-token int8 query values and scales. Pad to a multiple of 32 tokens with zero scales.
pub struct Query {
    pub q8: Vec<i8>,
    pub qs: Vec<f32>,
    pub nq: usize,
}

pub fn quantize(q: &[f32], nq_real: usize) -> Query {
    let nq = nq_real.div_ceil(32) * 32;
    let mut q8 = vec![0i8; nq * DIM];
    let mut qs = vec![0f32; nq];
    for i in 0..nq_real {
        let row = &q[i * DIM..(i + 1) * DIM];
        let s = row.iter().fold(0f32, |m, v| m.max(v.abs())) / 127.0 + 1e-12;
        for c in 0..DIM {
            q8[i * DIM + c] = (row[c] / s).round_ties_even().clamp(-127.0, 127.0) as i8;
        }
        qs[i] = s;
    }
    Query { q8, qs, nq }
}

/// Golden score: direct integer products and f32 maxima. The kernel test compares against it.
pub fn score_scalar(ix: &Index, q: &Query, d: usize) -> f32 {
    let (a, b) = ix.bounds(d);
    let mut total = 0f32;
    for i in 0..q.nq {
        let mut best = f32::NEG_INFINITY;
        for j in a..b {
            let mut acc = 0i32;
            for c in 0..DIM {
                acc += ix.tok[j * DIM + c] as i32 * q.q8[i * DIM + c] as i32;
            }
            best = best.max(acc as f32 * ix.scale[j]);
        }
        total += best * q.qs[i];
    }
    total
}

/// Each block of 32 query tokens packs bytes c..c+4 of token 8a+k into lane k of register [g][a], with u8 offset correction 128 x sum.
struct Packed {
    w: Vec<[i32; 8]>, // [block][g 32][a 4]
    corr: Vec<[i32; 8]>,
    qs: Vec<[f32; 8]>,
}

fn pack(q: &Query) -> Packed {
    let blocks = q.nq / 32;
    let mut w = vec![[0i32; 8]; blocks * 32 * 4];
    let mut corr = vec![[0i32; 8]; blocks * 4];
    let mut qs = vec![[0f32; 8]; blocks * 4];
    for bl in 0..blocks {
        for a in 0..4 {
            for k in 0..8 {
                let i = bl * 32 + 8 * a + k;
                let row = &q.q8[i * DIM..(i + 1) * DIM];
                corr[bl * 4 + a][k] = 128 * row.iter().map(|&v| v as i32).sum::<i32>();
                qs[bl * 4 + a][k] = q.qs[i];
                for g in 0..32 {
                    let b = [row[4 * g] as u8, row[4 * g + 1] as u8, row[4 * g + 2] as u8, row[4 * g + 3] as u8];
                    w[(bl * 32 + g) * 4 + a][k] = i32::from_le_bytes(b);
                }
            }
        }
    }
    Packed { w, corr, qs }
}

#[target_feature(enable = "avx2,avxvnni")]
unsafe fn score_vnni(ix: &Index, p: &Packed, blocks: usize, d: usize) -> f32 {
    let (a0, b0) = ix.bounds(d);
    let flip = _mm256_set1_epi32(0x8080_8080u32 as i32); // s8 → u8(+128)
    let mut total = _mm256_setzero_ps();
    for bl in 0..blocks {
        let w = p.w.as_ptr().add(bl * 128) as *const __m256i;
        let mut best = [_mm256_set1_ps(f32::NEG_INFINITY); 4];
        for j in a0..b0 {
            let t = ix.tok.as_ptr().add(j * DIM) as *const i32;
            // Split even and odd g into eight accumulator chains to hide vpdpbusd latency.
            let mut acc = [_mm256_setzero_si256(); 8];
            for g in (0..32).step_by(2) {
                let x0 = _mm256_xor_si256(_mm256_set1_epi32(t.add(g).read_unaligned()), flip);
                let x1 = _mm256_xor_si256(_mm256_set1_epi32(t.add(g + 1).read_unaligned()), flip);
                for a in 0..4 {
                    acc[a] = _mm256_dpbusd_avx_epi32(acc[a], x0, _mm256_loadu_si256(w.add(g * 4 + a)));
                    acc[4 + a] = _mm256_dpbusd_avx_epi32(acc[4 + a], x1, _mm256_loadu_si256(w.add((g + 1) * 4 + a)));
                }
            }
            let s = _mm256_set1_ps(*ix.scale.get_unchecked(j));
            for a in 0..4 {
                let corr = _mm256_loadu_si256(p.corr.as_ptr().add(bl * 4 + a) as *const __m256i);
                let dot = _mm256_sub_epi32(_mm256_add_epi32(acc[a], acc[4 + a]), corr);
                best[a] = _mm256_max_ps(best[a], _mm256_mul_ps(_mm256_cvtepi32_ps(dot), s));
            }
        }
        for a in 0..4 {
            total = _mm256_add_ps(total, _mm256_mul_ps(best[a], _mm256_loadu_ps(p.qs[bl * 4 + a].as_ptr())));
        }
    }
    let mut lanes = [0f32; 8];
    _mm256_storeu_ps(lanes.as_mut_ptr(), total);
    lanes.iter().sum()
}

pub fn has_vnni() -> bool {
    is_x86_feature_detected!("avx2") && is_x86_feature_detected!("avxvnni")
}

/// Top-k (score, document ID) ordered by descending score, then ascending document ID.
fn push(top: &mut Vec<(f32, u32)>, s: f32, d: u32) {
    if let Some(&(v, i)) = top.get(TOPK - 1) {
        if !(s > v || (s == v && d < i)) {
            return; // The candidate ranks behind the 10th result, with smaller IDs breaking ties.
        }
    }
    let at = top.partition_point(|&(v, i)| v > s || (v == s && i < d));
    top.insert(at, (s, d));
    top.truncate(TOPK);
}

/// Scores for all documents, for tests and comparisons.
pub fn all_scores(ix: &Index, q: &Query) -> Vec<f32> {
    assert!(has_vnni());
    let p = pack(q);
    (0..ix.n).map(|d| unsafe { score_vnni(ix, &p, q.nq / 32, d) }).collect()
}

/// Each thread scores BLOCK_DOCS documents at a time. Merge the per-thread top 10 at the end.
pub fn search(ix: &Index, q: &Query, threads: usize) -> Vec<(f32, u32)> {
    assert!(has_vnni(), "this CPU lacks AVX-VNNI");
    let p = pack(q);
    let blocks = q.nq / 32;
    let next = AtomicUsize::new(0);
    let parts: Vec<Vec<(f32, u32)>> = std::thread::scope(|sc| {
        let hs: Vec<_> = (0..threads)
            .map(|_| {
                sc.spawn(|| {
                    let mut top = Vec::with_capacity(TOPK + 1);
                    loop {
                        let a = next.fetch_add(BLOCK_DOCS, Ordering::Relaxed);
                        if a >= ix.n {
                            break;
                        }
                        for d in a..(a + BLOCK_DOCS).min(ix.n) {
                            push(&mut top, unsafe { score_vnni(ix, &p, blocks, d) }, d as u32);
                        }
                    }
                    top
                })
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    let mut top = Vec::with_capacity(TOPK + 1);
    for part in parts {
        for (s, d) in part {
            push(&mut top, s, d);
        }
    }
    top
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lcg(state: &mut u64) -> u32 {
        *state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (*state >> 33) as u32
    }

    /// Build a small index in the first-gate format, with 1–40 tokens per document and both -127 and 127.
    fn synthetic(n: usize, seed: u64) -> Vec<u8> {
        let mut st = seed;
        let lens: Vec<usize> = (0..n).map(|_| 1 + (lcg(&mut st) % 40) as usize).collect();
        let t: usize = lens.iter().sum();
        let mut buf = Vec::new();
        buf.extend_from_slice(&(n as i64).to_le_bytes());
        buf.extend_from_slice(&(t as i64).to_le_bytes());
        let mut at = 0i64;
        for l in &lens {
            buf.extend_from_slice(&at.to_le_bytes());
            at += *l as i64;
        }
        for k in 0..t * DIM {
            let v = if k % 97 == 0 { 127 } else if k % 89 == 0 { -127 } else { (lcg(&mut st) % 255) as i32 - 127 };
            buf.push(v as i8 as u8);
        }
        for _ in 0..t {
            buf.extend_from_slice(&(0.001 + (lcg(&mut st) % 1000) as f32 * 1e-5).to_le_bytes());
        }
        buf
    }

    fn query(nq: usize, seed: u64) -> Query {
        let mut st = seed;
        let q: Vec<f32> = (0..nq * DIM).map(|_| (lcg(&mut st) % 2001) as f32 / 1000.0 - 1.0).collect();
        quantize(&q, nq)
    }

    #[test]
    fn kernel_matches_scalar_reference() {
        if !has_vnni() {
            eprintln!("AVX-VNNI unavailable, skipping kernel test");
            return;
        }
        let mut buf = synthetic(300, 7);
        buf.reserve(8);
        let ix = parse(&buf);
        for (nq, seed) in [(32, 1), (20, 2), (64, 3)] {
            let q = query(nq, seed);
            let got = all_scores(&ix, &q);
            for d in 0..ix.n {
                let want = score_scalar(&ix, &q, d);
                assert!((got[d] - want).abs() <= 1e-4 * want.abs().max(1.0), "document {d}: {} != {}", got[d], want);
            }
        }
    }

    fn header(buf: &mut [u8], n: i64, t: i64) {
        buf[0..8].copy_from_slice(&n.to_le_bytes());
        buf[8..16].copy_from_slice(&t.to_le_bytes());
    }

    fn set_start(buf: &mut [u8], d: usize, v: i64) {
        buf[16 + 8 * d..24 + 8 * d].copy_from_slice(&v.to_le_bytes());
    }

    fn rejects(buf: Vec<u8>) -> bool {
        std::panic::catch_unwind(move || {
            parse(&buf);
        })
        .is_err()
    }

    #[test]
    fn parse_rejects_starts_out_of_order() {
        let mut buf = synthetic(5, 3);
        let (a, b) = (i64::from_le_bytes(buf[24..32].try_into().unwrap()), i64::from_le_bytes(buf[32..40].try_into().unwrap()));
        set_start(&mut buf, 1, b);
        set_start(&mut buf, 2, a);
        assert!(rejects(buf));
    }

    #[test]
    fn parse_rejects_starts_out_of_range() {
        let mut buf = synthetic(5, 3);
        set_start(&mut buf, 4, 1 << 40);
        assert!(rejects(buf.clone()));
        set_start(&mut buf, 0, -1);
        assert!(rejects(buf));
    }

    #[test]
    fn parse_rejects_sizes_that_overflow_or_are_cut() {
        let buf = synthetic(5, 3);
        assert!(rejects(buf[..buf.len() - 1].to_vec()));
        assert!(rejects(buf[..10].to_vec()));
        let mut big = buf.clone();
        header(&mut big, i64::MAX / 4, 1);
        assert!(rejects(big));
        let mut big = buf;
        header(&mut big, 5, i64::MAX / 64);
        assert!(rejects(big));
    }

    /// All documents tie, so the top 10 must be IDs 0 through 9 for every thread count.
    #[test]
    fn ties_break_by_document_number_for_any_thread_count() {
        if !has_vnni() {
            return;
        }
        let one = synthetic(1, 9);
        let toks = &one[24..];
        let t1 = i64::from_le_bytes(one[8..16].try_into().unwrap()) as usize;
        let n = 2000usize;
        let mut buf = Vec::new();
        buf.extend_from_slice(&(n as i64).to_le_bytes());
        buf.extend_from_slice(&((n * t1) as i64).to_le_bytes());
        for d in 0..n {
            buf.extend_from_slice(&((d * t1) as i64).to_le_bytes());
        }
        for _ in 0..n {
            buf.extend_from_slice(&toks[..t1 * DIM]);
        }
        for _ in 0..n {
            buf.extend_from_slice(&toks[t1 * DIM..t1 * DIM + 4 * t1]);
        }
        let ix = parse(&buf);
        let q = query(32, 4);
        let want: Vec<u32> = (0..TOPK as u32).collect();
        for _ in 0..20 {
            for threads in [1, 2, 8, 22] {
                let got: Vec<u32> = search(&ix, &q, threads).iter().map(|x| x.1).collect();
                assert_eq!(got, want, "threads: {threads}");
            }
        }
    }

    #[test]
    fn search_returns_the_ten_best_in_order() {
        if !has_vnni() {
            return;
        }
        let buf = synthetic(1000, 11);
        let ix = parse(&buf);
        let q = query(32, 5);
        let all = all_scores(&ix, &q);
        let mut want: Vec<(f32, u32)> = all.iter().enumerate().map(|(d, &s)| (s, d as u32)).collect();
        want.sort_by(|x, y| y.0.partial_cmp(&x.0).unwrap().then(x.1.cmp(&y.1)));
        for threads in [1, 3, 8] {
            assert_eq!(search(&ix, &q, threads), want[..TOPK].to_vec(), "threads: {threads}");
        }
    }
}

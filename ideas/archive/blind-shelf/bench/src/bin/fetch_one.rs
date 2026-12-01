//! Time retrieval of the same fragment from storage end to end with two layouts.
//! A (raw): store the original-width shelf (8 bits per coefficient). Read, transform (NTT), and scan on each request.
//! B (packed): store the pretransformed shelf (8× original size). Read and scan on each request.
//! Usage: fetch_one <shelf size exponent> <threads>   (2^(9+exponent) fragments, 32 KiB each)
//! FILE_FLAG_NO_BUFFERING bypasses the OS cache. Both paths load the entire file before scanning,
//! so peak memory is about 8× the original shelf size. Neither path streams the computation.
use rand::rngs::StdRng;
use rand::{RngCore, SeedableRng};
use spiral_rs::arith::{log2_ceil, recenter_mod};
use spiral_rs::client::Client;
use spiral_rs::params::Params;
use spiral_rs::poly::{to_ntt, PolyMatrix, PolyMatrixNTT, PolyMatrixRaw};
use spiral_rs::server::{generate_random_db_and_get_item, process_query, PACKED_OFFSET_2};
use spiral_rs::util::params_from_json;
use std::alloc::{alloc_zeroed, dealloc, Layout};
use std::fs::OpenOptions;
use std::os::windows::fs::{FileExt, OpenOptionsExt};
use std::time::Instant;

/// Fragment size, from the same configuration as main.rs.
const ITEM_BYTES: usize = 32768;
/// Repetitions per configuration. Use the median.
const RUNS: usize = 3;
/// Windows flag for unbuffered reads.
const FILE_FLAG_NO_BUFFERING: u32 = 0x2000_0000;
/// Buffer-address and length alignment for unbuffered reads. A multiple of the sector size.
const ALIGN: usize = 4096;
/// Maximum bytes per read.
const CHUNK: usize = 16 << 20;
/// u64 values per output cache line.
const LINE: usize = 8;

/// Aligned buffer for unbuffered reads, viewed as bytes or u64 words.
struct Buf {
    ptr: *mut u8,
    len: usize,
}
impl Buf {
    fn new(len: usize) -> Buf {
        let ptr = unsafe { alloc_zeroed(Layout::from_size_align(len, ALIGN).unwrap()) };
        assert!(!ptr.is_null(), "out of memory");
        let b = Buf { ptr, len };
        b.bytes().fill(0); // Touch pages before timing.
        b
    }
    fn bytes(&self) -> &mut [u8] {
        unsafe { std::slice::from_raw_parts_mut(self.ptr, self.len) }
    }
    fn words(&self) -> &mut [u64] {
        unsafe { std::slice::from_raw_parts_mut(self.ptr as *mut u64, self.len / 8) }
    }
}
impl Drop for Buf {
    fn drop(&mut self) {
        unsafe { dealloc(self.ptr, Layout::from_size_align(self.len, ALIGN).unwrap()) }
    }
}

/// Pointer for writing disjoint thread regions.
#[derive(Clone, Copy)]
struct Shared(*mut u64);
unsafe impl Send for Shared {}
unsafe impl Sync for Shared {}

/// Read the whole file into buf without caching. Threads take alternating CHUNKs.
fn read_uncached(path: &str, buf: &Buf, threads: usize) {
    let f = OpenOptions::new().read(true).custom_flags(FILE_FLAG_NO_BUFFERING).open(path).unwrap();
    assert_eq!(f.metadata().unwrap().len() as usize, buf.len);
    let (base, len) = (buf.ptr as usize, buf.len);
    std::thread::scope(|s| {
        for t in 0..threads {
            let f = &f;
            s.spawn(move || {
                let mut off = t * CHUNK;
                while off < len {
                    let n = CHUNK.min(len - off);
                    let dst = unsafe { std::slice::from_raw_parts_mut((base + off) as *mut u8, n) };
                    let mut done = 0;
                    while done < n {
                        let r = f.seek_read(&mut dst[done..], (off + done) as u64).unwrap();
                        assert!(r > 0, "file is truncated");
                        done += r;
                    }
                    off += threads * CHUNK;
                }
            });
        }
    });
}

/// Transform an original-width shelf (byte order: instance, trial, fragment, coefficient) as generate_random_db_and_get_item does.
/// Layout: v[calc_index([instance, trial, z, ii, j], [instances, trials, poly_len, num_per, dim0])]
///     = NTT value (first modulus) | NTT value (second modulus) << PACKED_OFFSET_2, with fragment i = j * num_per + ii.
fn convert(params: &Params, raw: &[u8], out: &mut [u64], threads: usize) {
    let (n, items) = (params.poly_len, params.num_items());
    let (num_per, dim0) = (1usize << params.db_dim_2, 1usize << params.db_dim_1);
    assert_eq!(out.len(), raw.len());
    // Transform LINE adjacent j fragments together and write LINE consecutive words (one cache line) at a time.
    // Separate writes per fragment took 0.508 seconds at 128 MiB with 22 threads (measured in an earlier version).
    let groups = raw.len() / n / LINE;
    let dst = Shared(out.as_mut_ptr());
    std::thread::scope(|s| {
        for t in 0..threads {
            s.spawn(move || {
                let dst = dst;
                let mut r = PolyMatrixRaw::zero(params, 1, 1);
                let mut f: Vec<PolyMatrixNTT> = (0..LINE).map(|_| PolyMatrixNTT::zero(params, 1, 1)).collect();
                for g in (groups * t / threads)..(groups * (t + 1) / threads) {
                    let slab = g / (items / LINE);
                    let col0 = g % (items / LINE) * LINE; // = ii * dim0 + j0
                    let (ii, j0) = (col0 / dim0, col0 % dim0);
                    for k in 0..LINE {
                        let p = slab * items + (j0 + k) * num_per + ii;
                        for z in 0..n {
                            r.data[z] = recenter_mod(raw[p * n + z] as u64, params.pt_modulus, params.modulus);
                        }
                        to_ntt(&mut f[k], &r);
                    }
                    for z in 0..n {
                        let base = (slab * n + z) * items + col0;
                        for k in 0..LINE {
                            let w = f[k].data[z] | (f[k].data[n + z] << PACKED_OFFSET_2);
                            unsafe { *dst.0.add(base + k) = w };
                        }
                    }
                }
            });
        }
    });
}

/// Extract one raw fragment as a matrix for comparison with decode_response.
fn item_of<'a>(params: &'a Params, raw: &[u8], i: usize) -> PolyMatrixRaw<'a> {
    let (n, items) = (params.poly_len, params.num_items());
    let mut m = PolyMatrixRaw::zero(params, params.instances * params.n, params.n);
    for inst in 0..params.instances {
        for trial in 0..params.n * params.n {
            let p = (inst * params.n * params.n + trial) * items + i;
            let poly = m.get_poly_mut(inst * params.n + trial / params.n, trial % params.n);
            for z in 0..n {
                poly[z] = raw[p * n + z] as u64;
            }
        }
    }
    m
}

/// Check the transform layout by decoding and re-transforming a fragment of a shelf from the published implementation.
fn check_form(params: &Params) {
    let i = params.num_items() / 3;
    let (item, v) = generate_random_db_and_get_item(params, i);
    let (n, items) = (params.poly_len, params.num_items());
    let slabs = params.instances * params.n * params.n;
    let mut raw = vec![0u8; slabs * items * n];
    for inst in 0..params.instances {
        for trial in 0..params.n * params.n {
            let poly = item.get_poly(inst * params.n + trial / params.n, trial % params.n);
            let p = (inst * params.n * params.n + trial) * items + i;
            for z in 0..n {
                raw[p * n + z] = poly[z] as u8;
            }
        }
    }
    let mut mine = vec![0u64; v.as_slice().len()];
    convert(params, &raw, &mut mine, 1);
    let (num_per, dim0) = (1usize << params.db_dim_2, 1usize << params.db_dim_1);
    let col = (i % num_per) * dim0 + i / num_per;
    for slab in 0..slabs {
        for z in 0..n {
            let k = (slab * n + z) * items + col;
            assert_eq!(mine[k], v.as_slice()[k], "transformed layout differs from the published implementation (slab {slab}, z {z})");
        }
    }
}

fn median(mut v: Vec<f64>) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[v.len() / 2]
}

fn main() {
    let mut args = std::env::args().skip(1);
    let nu_2: usize = args.next().expect("exponent").parse().expect("expected an integer");
    let threads: usize = args.next().expect("thread count").parse().expect("expected an integer");
    // process_query uses Rayon. Set the thread count before the global pool is built.
    std::env::set_var("RAYON_NUM_THREADS", threads.to_string());
    let cfg = format!(
        r#"{{"n": 2, "nu_1": 9, "nu_2": {nu_2}, "p": 256, "q2_bits": 22, "t_gsw": 7,
            "t_conv": 3, "t_exp_left": 5, "t_exp_right": 5, "instances": 4, "db_item_size": {ITEM_BYTES}}}"#
    );
    let params = params_from_json(&cfg);
    let target = params.num_items() / 3;
    let shelf_mib = (params.num_items() * ITEM_BYTES) as f64 / 1048576.0;

    // Untimed setup: layout check, random shelf, both files, and query.
    check_form(&params);
    let raw = Buf::new(params.instances * params.n * params.n * params.num_items() * params.poly_len);
    StdRng::seed_from_u64(nu_2 as u64).fill_bytes(raw.bytes()); // p = 256, so each coefficient fits one byte.
    let packed = Buf::new(raw.len * 8);
    convert(&params, raw.bytes(), packed.words(), std::thread::available_parallelism().unwrap().get());
    let dir = format!("../../../work/fetch_one_{nu_2}");
    std::fs::create_dir_all(&dir).unwrap();
    let (raw_path, packed_path) = (format!("{dir}/raw.bin"), format!("{dir}/packed.bin"));
    std::fs::write(&raw_path, raw.bytes()).unwrap();
    std::fs::write(&packed_path, packed.bytes()).unwrap();
    let want = item_of(&params, raw.bytes(), target)
        .to_vec(log2_ceil(params.pt_modulus) as usize, params.modp_words_per_chunk());
    drop(raw);
    let mut client = Client::init(&params);
    let keys = client.generate_keys();
    let query = client.generate_query(target);

    println!("method,shelf_mib,threads,run,read_s,ntt_s,scan_s,total_s,correct");
    let raw = Buf::new(packed.len / 8);
    for (method, path) in [("raw", &raw_path), ("packed", &packed_path)] {
        let mut rows = Vec::new();
        for run in 1..=RUNS {
            let t0 = Instant::now();
            let mut ntt_s = 0.0;
            if method == "raw" {
                read_uncached(path, &raw, threads);
                let t1 = Instant::now();
                convert(&params, raw.bytes(), packed.words(), threads);
                ntt_s = t1.elapsed().as_secs_f64();
            } else {
                read_uncached(path, &packed, threads);
            }
            let read_s = t0.elapsed().as_secs_f64() - ntt_s;
            let t2 = Instant::now();
            let response = process_query(&params, &keys, &query, packed.words());
            let scan_s = t2.elapsed().as_secs_f64();
            let ok = client.decode_response(&response) == want;
            let total_s = t0.elapsed().as_secs_f64();
            println!("{method},{shelf_mib:.0},{threads},{run},{read_s:.3},{ntt_s:.3},{scan_s:.3},{total_s:.3},{ok}");
            rows.push((read_s, ntt_s, scan_s, total_s, ok));
            packed.words().fill(0); // Do not carry a previous result into the next run.
        }
        let col = |f: fn(&(f64, f64, f64, f64, bool)) -> f64| median(rows.iter().map(f).collect());
        println!(
            "{method},{shelf_mib:.0},{threads},med,{:.3},{:.3},{:.3},{:.3},{}",
            col(|r| r.0), col(|r| r.1), col(|r| r.2), col(|r| r.3), rows.iter().all(|r| r.4)
        );
    }
    std::fs::remove_dir_all(&dir).unwrap();
}

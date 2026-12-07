//! Benchmark top-10 search with a resident (mem), mapped (mmap), or cold index read in parallel without caching (cold).
//! Print time and RAPL package energy from Windows PDH cumulative counters as one JSON line.
//! Usage: sift-bench run <index> <queries> <threads> <mem|mmap> <minimum seconds>
//!        sift-bench cold <index> <queries> <threads> <read lanes>
//!        sift-bench scores <index> <queries> <output>   (all scores for query 0, for comparison with NumPy)
//! Query file: nq (i64), then a token count (i64) and tokens x 128 f32 values per query.
//! Known limit: all slots in padded 32-token blocks are scored. Only 11 of the 20 first-gate queries had 32 tokens, which slightly penalizes the CPU.
//! Per-query time includes packing, the full scan, and merging the top 10. It excludes reading and quantizing queries, loading the index, and warm-up.

use maxsim::*;
use std::ffi::c_void;
use std::time::Instant;

#[link(name = "pdh")]
extern "system" {
    fn PdhOpenQueryW(src: *const u16, user: usize, q: *mut isize) -> u32;
    fn PdhAddEnglishCounterW(q: isize, path: *const u16, user: usize, c: *mut isize) -> u32;
    fn PdhCollectQueryData(q: isize) -> u32;
    fn PdhGetRawCounterValue(c: isize, kind: *mut u32, v: *mut RawCounter) -> u32;
}

#[link(name = "kernel32")]
extern "system" {
    fn CreateFileW(name: *const u16, access: u32, share: u32, sec: *mut c_void, disp: u32, flags: u32, tmpl: isize) -> isize;
    fn CreateFileMappingW(f: isize, sec: *mut c_void, prot: u32, hi: u32, lo: u32, name: *const u16) -> isize;
    fn MapViewOfFile(m: isize, access: u32, hi: u32, lo: u32, len: usize) -> *mut c_void;
    fn ReadFile(f: isize, buf: *mut c_void, n: u32, got: *mut u32, ov: *mut c_void) -> i32;
    fn SetFilePointerEx(f: isize, dist: i64, newp: *mut i64, how: u32) -> i32;
    fn CloseHandle(h: isize) -> i32;
    fn VirtualAlloc(p: *mut c_void, n: usize, kind: u32, prot: u32) -> *mut c_void;
}

#[repr(C)]
#[derive(Default)]
struct RawCounter {
    status: u32,
    stamp: [u32; 2],
    first: i64,
    second: i64,
    count: u32,
}

const PWH_J: f64 = 3600e-12;

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

struct Meter {
    q: isize,
    c: Vec<isize>,
}

impl Meter {
    fn new() -> Meter {
        let mut q = 0;
        assert_eq!(unsafe { PdhOpenQueryW(std::ptr::null(), 0, &mut q) }, 0);
        let c = ["PKG", "DRAM"]
            .iter()
            .map(|ch| {
                let mut h = 0;
                let path = wide(&format!(r"\Energy Meter(RAPL_Package0_{ch})\Energy"));
                assert_eq!(unsafe { PdhAddEnglishCounterW(q, path.as_ptr(), 0, &mut h) }, 0);
                h
            })
            .collect();
        Meter { q, c }
    }
    fn read(&self) -> (Instant, Vec<f64>) {
        assert_eq!(unsafe { PdhCollectQueryData(self.q) }, 0);
        let v = self
            .c
            .iter()
            .map(|&h| {
                let mut r = RawCounter::default();
                assert_eq!(unsafe { PdhGetRawCounterValue(h, std::ptr::null_mut(), &mut r) }, 0);
                r.first as f64 * PWH_J
            })
            .collect();
        (Instant::now(), v)
    }
    /// Window duration in seconds, package energy in J, and DRAM energy in J.
    fn window<R>(&self, f: impl FnOnce() -> R) -> (R, f64, f64, f64) {
        let (t0, e0) = self.read();
        let r = f();
        let (t1, e1) = self.read();
        (r, (t1 - t0).as_secs_f64(), e1[0] - e0[0], e1[1] - e0[1])
    }
    fn idle_w(&self, secs: f64) -> f64 {
        let (_, dt, pkg, _) = self.window(|| std::thread::sleep(std::time::Duration::from_secs_f64(secs)));
        pkg / dt
    }
}

fn read_queries(path: &str) -> Vec<Query> {
    let b = std::fs::read(path).expect("query file");
    let rd = |o: usize| i64::from_le_bytes(b[o..o + 8].try_into().unwrap()) as usize;
    let mut at = 8;
    (0..rd(0))
        .map(|_| {
            let nq = rd(at);
            at += 8;
            let v: Vec<f32> = b[at..at + nq * DIM * 4].chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().unwrap())).collect();
            at += nq * DIM * 4;
            quantize(&v, nq)
        })
        .collect()
}

/// Read the entire file into 8-byte-aligned memory.
fn read_mem(path: &str) -> Vec<u64> {
    use std::io::Read;
    let len = std::fs::metadata(path).expect("index file").len() as usize;
    let mut v = vec![0u64; len.div_ceil(8)];
    let bytes = unsafe { std::slice::from_raw_parts_mut(v.as_mut_ptr() as *mut u8, len) };
    std::fs::File::open(path).unwrap().read_exact(bytes).unwrap(); // Read directly without a copy (300,000 documents need 7.3 GB).
    v
}

fn map_file(path: &str) -> &'static [u8] {
    let len = std::fs::metadata(path).unwrap().len() as usize;
    unsafe {
        let f = CreateFileW(wide(path).as_ptr(), 0x8000_0000, 1, std::ptr::null_mut(), 3, 0x80, 0);
        assert!(f != -1, "could not open file");
        let m = CreateFileMappingW(f, std::ptr::null_mut(), 0x02, 0, 0, std::ptr::null());
        assert!(m != 0);
        let p = MapViewOfFile(m, 0x0004, 0, 0, 0);
        assert!(!p.is_null());
        std::slice::from_raw_parts(p as *const u8, len)
    }
}

/// Read without caching (FILE_FLAG_NO_BUFFERING) in parallel. Each lane reads its range in 64 MB chunks through its own handle.
fn read_cold(path: &str, lanes: usize) -> &'static [u8] {
    let len = std::fs::metadata(path).unwrap().len() as usize;
    let sector = 4096usize;
    let alloc = len.div_ceil(sector) * sector;
    let p = unsafe { VirtualAlloc(std::ptr::null_mut(), alloc, 0x3000, 0x04) } as usize;
    assert!(p != 0);
    let per = alloc.div_ceil(lanes).div_ceil(sector) * sector;
    let name = wide(path);
    std::thread::scope(|sc| {
        for k in 0..lanes {
            let name = &name;
            sc.spawn(move || unsafe {
                let (a, b) = (k * per, ((k + 1) * per).min(alloc));
                if a >= b {
                    return;
                }
                let f = CreateFileW(name.as_ptr(), 0x8000_0000, 1, std::ptr::null_mut(), 3, 0x2000_0000, 0);
                assert!(f != -1);
                assert!(SetFilePointerEx(f, a as i64, std::ptr::null_mut(), 0) != 0);
                let mut at = a;
                while at < b {
                    let want = (b - at).min(1 << 26) as u32;
                    let mut got = 0u32;
                    assert!(ReadFile(f, (p + at) as *mut c_void, want, &mut got, std::ptr::null_mut()) != 0);
                    at += got as usize;
                    if got < want {
                        break; // End of file.
                    }
                }
                CloseHandle(f);
            });
        }
    });
    unsafe { std::slice::from_raw_parts(p as *const u8, len) }
}

fn pct(v: &mut [f64], p: f64) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v[((v.len() - 1) as f64 * p).round() as usize]
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let vnni = has_vnni();
    match a[1].as_str() {
        "run" => {
            let (path, threads, mode, min_s): (&str, usize, &str, f64) = (&a[2], a[4].parse().unwrap(), &a[5], a[6].parse().unwrap());
            let qs = read_queries(&a[3]);
            let mem;
            let buf: &[u8] = if mode == "mem" {
                mem = read_mem(path);
                unsafe { std::slice::from_raw_parts(mem.as_ptr() as *const u8, std::fs::metadata(path).unwrap().len() as usize) }
            } else {
                map_file(path)
            };
            let ix = parse(buf);
            let short: Vec<&Query> = qs.iter().filter(|q| q.nq == 32).collect();
            for q in &short {
                search(&ix, q, threads); // Warm up, faulting mapped pages into memory for mmap.
            }
            let meter = Meter::new();
            let idle_before = meter.idle_w(5.0);
            let mut times = Vec::new();
            let (passes, dt, pkg, dram) = meter.window(|| {
                let start = Instant::now();
                let mut passes = 0;
                while passes < 3 || start.elapsed().as_secs_f64() < min_s {
                    for q in &short {
                        let t = Instant::now();
                        std::hint::black_box(search(&ix, q, threads));
                        times.push(t.elapsed().as_secs_f64());
                    }
                    passes += 1;
                }
                passes
            });
            let idle_after = meter.idle_w(5.0);
            let long = qs.iter().find(|q| q.nq > 32);
            let t_long = long.map(|q| {
                let t = Instant::now();
                search(&ix, q, threads);
                t.elapsed().as_secs_f64()
            });
            let nq = times.len() as f64;
            let idle = (idle_before + idle_after) / 2.0;
            let touched = ix.t * (DIM + 4) + 8 * ix.n;
            let mean = times.iter().sum::<f64>() / nq;
            println!(
                "{{\"mode\":\"{mode}\",\"n\":{},\"tokens\":{},\"threads\":{threads},\"vnni\":{vnni},\"queries\":{nq},\"passes\":{passes},\"seconds\":{dt:.3},\
                 \"q_mean_s\":{mean:.6},\"q_p95_s\":{:.6},\"pkg_j_per_q\":{:.4},\"inc_j_per_q\":{:.4},\"dram_j_per_q\":{:.4},\
                 \"idle_w_before\":{idle_before:.2},\"idle_w_after\":{idle_after:.2},\"touched_bytes\":{touched},\"effective_gbps\":{:.2},\
                 \"macs\":{},\"q256_s\":{}}}",
                ix.n,
                ix.t,
                pct(&mut times, 0.95),
                pkg / nq,
                (pkg - idle * dt) / nq,
                dram / nq,
                touched as f64 / mean / 1e9,
                32 * ix.t * DIM,
                t_long.map_or("null".into(), |t| format!("{t:.4}"))
            );
        }
        "cold" => {
            let (path, threads, lanes): (&str, usize, usize) = (&a[2], a[4].parse().unwrap(), a[5].parse().unwrap());
            let qs = read_queries(&a[3]);
            let meter = Meter::new();
            let idle = meter.idle_w(5.0);
            let ((read_s, comp_s), dt, pkg, _) = meter.window(|| {
                let t = Instant::now();
                let buf = read_cold(path, lanes);
                let r = t.elapsed().as_secs_f64();
                let ix = parse(buf);
                let t = Instant::now();
                std::hint::black_box(search(&ix, &qs[0], threads));
                (r, t.elapsed().as_secs_f64())
            });
            let len = std::fs::metadata(path).unwrap().len() as f64;
            println!(
                "{{\"mode\":\"cold\",\"file_bytes\":{len},\"threads\":{threads},\"lanes\":{lanes},\"read_s\":{read_s:.4},\"read_gbps\":{:.3},\
                 \"compute_s\":{comp_s:.4},\"total_s\":{dt:.4},\"pkg_j\":{pkg:.3},\"inc_j\":{:.3},\"idle_w\":{idle:.2}}}",
                len / read_s / 1e9,
                pkg - idle * dt
            );
        }
        "scores" => {
            let mem = read_mem(&a[2]);
            let len = std::fs::metadata(&a[2]).unwrap().len() as usize;
            let ix = parse(unsafe { std::slice::from_raw_parts(mem.as_ptr() as *const u8, len) });
            let qs = read_queries(&a[3]);
            let s = all_scores(&ix, &qs[0]);
            std::fs::write(&a[4], s.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<u8>>()).unwrap();
            let top = search(&ix, &qs[0], 8);
            println!("{:?}", top);
        }
        other => panic!("unknown command {other}"),
    }
}

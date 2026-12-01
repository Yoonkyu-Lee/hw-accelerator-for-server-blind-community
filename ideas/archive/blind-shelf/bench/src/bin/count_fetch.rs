//! Count and time one fetch with the published implementation's pretransformed shelf in memory.
//! RUSTFLAGS="-C target-cpu=native" cargo run --release --bin count_fetch -- [128 384 1024]
use rayon::prelude::*;
use rayon::{ThreadPool, ThreadPoolBuilder};
use spiral_rs::arith::log2_ceil_usize;
use spiral_rs::client::{Client, PublicParameters, Query};
use spiral_rs::gadget::gadget_invert_rdim;
use spiral_rs::ntt::{ntt_forward, ntt_inverse};
use spiral_rs::params::Params;
use spiral_rs::poly::{
    automorph, from_ntt, multiply, scalar_multiply, PolyMatrix, PolyMatrixNTT, PolyMatrixRaw,
};
use spiral_rs::server::{
    encode, expand_query, fold_ciphertexts, generate_random_db_and_get_item, get_v_folding_neg,
    multiply_reg_by_database, pack, process_query,
};
use spiral_rs::util::params_from_json;
use std::collections::BTreeMap;
use std::hint::black_box;
use std::time::Instant;

const MIB: usize = 1 << 20;
const FIRST_DIM_LOG: usize = 9;
const RUNS: usize = 3;
const STAGES: [&str; 4] = ["expand", "database", "fold", "pack"];

fn configuration(size: usize) -> Params {
    // Use the same first dimension and three instances for 384 MiB. Only this case has 24 KiB fragments.
    let (second_dim_log, instances) = match size {
        128 => (3, 4),
        384 => (5, 3),
        1024 => (6, 4),
        _ => panic!("shelf size must be 128, 384, or 1024 MiB"),
    };
    params_from_json(&format!(
        r#"{{"n":2,"nu_1":{FIRST_DIM_LOG},"nu_2":{second_dim_log},"p":256,"q2_bits":22,
             "t_gsw":7,"t_conv":3,"t_exp_left":5,"t_exp_right":5,"instances":{instances}}}"#
    ))
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Primitive {
    Forward,
    Inverse,
    Multiply(usize, usize),
    ShiftMultiply,
    Digits(usize, usize),
    Automorph(usize),
}

#[derive(Default)]
struct Stage {
    calls: BTreeMap<Primitive, usize>,
    db_products: usize,
    db_bytes: usize,
    db_reductions: usize,
    split_coeffs: usize,
    join_coeffs: usize,
    rescaled_coeffs: usize,
    reoriented_words: usize,
}

impl Stage {
    fn count(&mut self, primitive: Primitive, times: usize) {
        *self.calls.entry(primitive).or_default() += times;
    }

    fn forward(&mut self, polys: usize, split: bool, p: &Params) {
        self.count(Primitive::Forward, polys);
        if split {
            self.split_coeffs += polys * p.poly_len * p.crt_count;
        }
    }

    fn inverse(&mut self, polys: usize, p: &Params) {
        self.count(Primitive::Inverse, polys);
        self.join_coeffs += polys * p.poly_len;
    }
}

fn operations(p: &Params) -> [Stage; 4] {
    use Primitive::{Automorph, Digits, Multiply, ShiftMultiply};
    let mut stages: [Stage; 4] = Default::default();
    let [expand, db, fold, pack] = &mut stages;
    let dim0 = p.num_expanded();
    let right = p.t_gsw * p.db_dim_2;
    let rounds = log2_ceil_usize(dim0 + right);
    let stop = log2_ceil_usize(right);
    // This request transforms the expand_query input and Params::get_v_neg1 constants.
    expand.forward(2 + p.poly_len_log2, true, p);
    for r in 0..rounds {
        expand.count(ShiftMultiply, 1 << r);
        // coefficient_expansion prunes each half through its own enumerate.
        for i in 0..1 << r {
            if i % 2 == 1 && (r > stop || (r == stop && i / 2 >= right)) {
                continue;
            }
            let digits = if r != 0 && i % 2 == 0 {
                p.t_exp_left
            } else {
                p.t_exp_right
            };
            expand.inverse(4, p);
            expand.count(Automorph(p.poly_len / (1 << r) + 1), 4);
            expand.count(Digits(1, digits), 2);
            expand.forward(2 * digits, false, p);
            expand.forward(2, true, p);
            expand.count(Multiply(2, digits), 2);
        }
    }
    // regev_to_gsw, reorient_reg_ciphertexts, get_v_folding_neg.
    expand.inverse(2 * right, p);
    expand.count(Digits(2, p.t_conv), right);
    expand.forward(2 * p.t_conv * right, true, p);
    expand.count(Multiply(2, 2 * p.t_conv), right);
    expand.reoriented_words = 2 * dim0 * p.poly_len;
    let gsw_polys = 4 * p.t_gsw;
    expand.inverse(gsw_polys * p.db_dim_2, p);
    expand.forward(gsw_polys * (1 + p.db_dim_2), true, p);

    let slabs = p.instances * p.n * p.n;
    let num_per = 1 << p.db_dim_2;
    // multiply_reg_by_database extracts two moduli from a packed word and accumulates into two ciphertext rows.
    db.db_products = slabs * num_per * p.poly_len * dim0 * 2 * p.crt_count;
    db.db_reductions = slabs * num_per * p.poly_len * 2 * p.crt_count;
    db.db_bytes = slabs * num_per * p.poly_len * dim0 * size_of::<u64>();

    // First from_ntt in process_query and internal nodes of the fold_ciphertexts binary tree.
    let nodes = slabs * (num_per - 1);
    fold.inverse(2 * (slabs * num_per + nodes), p);
    fold.count(Digits(2, p.t_gsw), 2 * nodes);
    fold.forward(4 * p.t_gsw * nodes, true, p);
    fold.count(Multiply(2, 2 * p.t_gsw), 2 * nodes);

    // pack and the raw and encode steps in process_query.
    pack.count(Digits(1, p.t_conv), slabs);
    pack.forward(slabs * (1 + p.t_conv), true, p);
    pack.count(Multiply(p.n + 1, p.t_conv), slabs);
    let packed = p.instances * (p.n + 1) * p.n;
    pack.inverse(packed, p);
    pack.rescaled_coeffs = packed * p.poly_len;
    stages
}

fn print_counts(size: usize, p: &Params, stages: &[Stage; 4]) {
    for (name, stage) in STAGES.iter().zip(stages) {
        let (mut forward, mut inverse, mut mac, mut digits, mut pieces, mut auto) =
            (0, 0, 0, 0, 0, 0);
        let lane = p.poly_len * p.crt_count;
        for (&op, &calls) in &stage.calls {
            match op {
                Primitive::Forward => forward += p.crt_count * calls,
                Primitive::Inverse => inverse += p.crt_count * calls,
                Primitive::Multiply(rows, cols) => mac += lane * rows * cols * calls,
                Primitive::ShiftMultiply => mac += lane * 2 * calls,
                Primitive::Digits(rows, width) => {
                    digits += p.poly_len * rows * calls;
                    pieces += p.poly_len * rows * width * calls;
                }
                Primitive::Automorph(_) => auto += calls,
            }
        }
        println!(
            "ops,{size},{name},{forward},{inverse},{},{digits},{pieces},{auto},{},{},{},{},{},{}",
            mac + stage.db_products,
            stage.split_coeffs,
            stage.join_coeffs,
            stage.rescaled_coeffs,
            stage.reoriented_words,
            stage.db_reductions,
            stage.db_bytes
        );
    }
}

fn staged<'a>(
    p: &'a Params,
    keys: &PublicParameters<'a>,
    q: &Query<'a>,
    db: &[u64],
) -> (Vec<u8>, [f64; 4], f64) {
    let total = Instant::now();
    let mut t = total;
    let (expanded, folding) = expand_query(p, keys, q);
    let negative = get_v_folding_neg(p, &folding);
    let expand_s = t.elapsed().as_secs_f64();
    let slots = 1 << p.db_dim_2;
    let words = p.num_items() * p.poly_len;
    let trials = p.n * p.n;
    let mut intermediate: Vec<Vec<Vec<_>>> = (0..p.instances)
        .map(|_| {
            (0..trials)
                .map(|_| (0..slots).map(|_| PolyMatrixNTT::zero(p, 2, 1)).collect())
                .collect()
        })
        .collect();

    t = Instant::now();
    intermediate
        .par_iter_mut()
        .zip(db.par_chunks(words * trials))
        .for_each(|(matrix, part)| {
            for (out, chunk) in matrix.iter_mut().zip(part.chunks_exact(words)) {
                multiply_reg_by_database(
                    out,
                    chunk,
                    expanded.as_slice(),
                    p,
                    p.num_expanded(),
                    slots,
                );
            }
        });
    let db_s = t.elapsed().as_secs_f64();

    t = Instant::now();
    let folded: Vec<Vec<_>> = intermediate
        .par_iter()
        .map(|matrix| {
            let mut raw: Vec<_> = (0..slots).map(|_| PolyMatrixRaw::zero(p, 2, 1)).collect();
            matrix
                .iter()
                .map(|rows| {
                    for (r, a) in raw.iter_mut().zip(rows) {
                        from_ntt(r, a);
                    }
                    fold_ciphertexts(p, &mut raw, &folding, &negative);
                    raw[0].clone()
                })
                .collect()
        })
        .collect();
    let fold_s = t.elapsed().as_secs_f64();

    t = Instant::now();
    let packed = folded
        .par_iter()
        .map(|ct| pack(p, ct, &keys.v_packing).raw())
        .collect();
    let response = encode(p, &packed);
    let pack_s = t.elapsed().as_secs_f64();
    drop(intermediate);
    (
        response,
        [expand_s, db_s, fold_s, pack_s],
        total.elapsed().as_secs_f64(),
    )
}

fn fill(values: &mut [u64], modulus: u64) {
    let mut state = modulus;
    for x in values {
        state = state.wrapping_mul(6364136223846793005).wrapping_add(1);
        *x = state % modulus;
    }
}

fn replay_kernel(p: &Params, op: Primitive, count: usize) -> f64 {
    use Primitive::*;
    match op {
        Forward | Inverse => {
            let mut a = PolyMatrixNTT::zero(p, 1, 1);
            for (residues, &m) in a
                .data
                .as_mut_slice()
                .chunks_exact_mut(p.poly_len)
                .zip(&p.moduli)
            {
                fill(residues, m);
            }
            let apply = if op == Forward {
                ntt_forward
            } else {
                ntt_inverse
            };
            let t = Instant::now();
            for _ in 0..count {
                apply(p, black_box(a.data.as_mut_slice()));
            }
            t.elapsed().as_secs_f64()
        }
        Multiply(..) | ShiftMultiply => {
            let (rows, cols) = match op {
                Multiply(r, c) => (r, c),
                _ => (2, 1),
            };
            let mut a = PolyMatrixNTT::zero(p, rows, cols);
            let mut b = PolyMatrixNTT::zero(p, cols, 1);
            let mut result = PolyMatrixNTT::zero(p, rows, 1);
            let m = *p.moduli[..p.crt_count].iter().min().unwrap();
            fill(a.data.as_mut_slice(), m);
            fill(b.data.as_mut_slice(), m);
            let t = Instant::now();
            if op == ShiftMultiply {
                for _ in 0..count {
                    scalar_multiply(black_box(&mut result), black_box(&b), black_box(&a));
                }
            } else {
                for _ in 0..count {
                    multiply(black_box(&mut result), black_box(&a), black_box(&b));
                }
            }
            t.elapsed().as_secs_f64()
        }
        Digits(_, width) | Automorph(width) => {
            let rows = match op {
                Digits(r, _) => r,
                _ => 1,
            };
            let mut src = PolyMatrixRaw::zero(p, rows, 1);
            fill(src.data.as_mut_slice(), p.modulus);
            let mut out = PolyMatrixRaw::zero(
                p,
                if matches!(op, Digits(..)) {
                    rows * width
                } else {
                    rows
                },
                1,
            );
            let t = Instant::now();
            if matches!(op, Digits(..)) {
                for _ in 0..count {
                    gadget_invert_rdim(black_box(&mut out), black_box(&src), rows);
                }
            } else {
                for _ in 0..count {
                    automorph(black_box(&mut out), black_box(&src), width);
                }
            }
            t.elapsed().as_secs_f64()
        }
    }
}

fn replay(p: &Params, stages: &[Stage; 4], workers: usize) -> [[f64; 5]; 4] {
    let mut times = [[0.0; 5]; 4];
    for (index, stage) in stages.iter().enumerate() {
        let jobs = if index == 0 {
            workers
        } else {
            workers.min(p.instances)
        };
        for (&op, &calls) in &stage.calls {
            let kind = match op {
                Primitive::Forward => 0,
                Primitive::Inverse => 1,
                Primitive::Multiply(..) | Primitive::ShiftMultiply => 2,
                Primitive::Digits(..) => 3,
                Primitive::Automorph(_) => 4,
            };
            // Split the same number of calls and time the slowest concurrent worker.
            // Job gaps and pool scheduling remain in the unassigned measured time.
            times[index][kind] += (0..jobs.min(calls))
                .into_par_iter()
                .map(|i| {
                    replay_kernel(
                        p,
                        op,
                        calls * (i + 1) / jobs.min(calls) - calls * i / jobs.min(calls),
                    )
                })
                .reduce(|| 0.0, f64::max);
        }
    }
    times
}

fn memory_probe(p: &Params, db: &[u64]) -> f64 {
    let t = Instant::now();
    // Control: read the same packed shelf once per instance. Memory time inside the scan cannot be isolated.
    let check = db
        .par_chunks(db.len() / p.instances)
        .map(|part| part.iter().copied().fold(0u64, u64::wrapping_add))
        .reduce(|| 0, u64::wrapping_add);
    black_box(check);
    t.elapsed().as_secs_f64()
}

fn main() {
    let mut sizes: Vec<usize> = std::env::args()
        .skip(1)
        .map(|arg| arg.parse().unwrap())
        .collect();
    if sizes.is_empty() {
        sizes = vec![128, 384, 1024];
    }
    let all = std::thread::available_parallelism().unwrap().get();
    let pools: Vec<(usize, ThreadPool)> = [1, all]
        .into_iter()
        .map(|num| {
            (
                num,
                ThreadPoolBuilder::new().num_threads(num).build().unwrap(),
            )
        })
        .collect();
    println!("ops_header,shelf_mib,stage,forward,inverse,mul_mac,digit_input,digit_output,automorph,crt_split,crt_join,mod_rescale,query_reoriented_words,db_reductions,db_read_bytes");
    println!("time_header,shelf_mib,threads,run,stage,wall_s,forward_s,inverse_s,mat_mac_s,digits_s,automorph_s,db_read_probe_s");
    println!("total_header,shelf_mib,threads,run,stage_sum_s,staged_total_s,public_total_s,reply_bytes,correct");
    for size in sizes {
        let p = configuration(size);
        assert_eq!(p.db_item_size * p.num_items(), size * MIB);
        let counts = operations(&p);
        print_counts(size, &p, &counts);
        eprintln!("Preparing shelf: {size} MiB");
        let target = p.num_items() / 3;
        let (item, db) = generate_random_db_and_get_item(&p, target);
        let want = item.to_vec(8, p.modp_words_per_chunk());
        let mut client = Client::init(&p);
        let keys = client.generate_keys();
        let q = client.generate_query(target);
        let db = db.as_slice();
        assert_eq!(db.len() * size_of::<u64>(), counts[1].db_bytes);

        for (workers, pool) in &pools {
            pool.install(|| {
                for run in 1..=RUNS {
                    let public = || {
                        let t = Instant::now();
                        let answer = process_query(&p, &keys, &q, db);
                        (answer, t.elapsed().as_secs_f64())
                    };
                    let ((answer, public_s), (separated, walls, staged_s)) = if run % 2 == 1 {
                        (public(), staged(&p, &keys, &q, db))
                    } else {
                        let separated = staged(&p, &keys, &q, db);
                        (public(), separated)
                    };
                    assert_eq!(separated, answer, "response assembled by phase differs from the published implementation");
                    assert_eq!(client.decode_response(&answer), want, "retrieved fragment differs from the original");
                    let isolated = replay(&p, &counts, *workers);
                    let memory = memory_probe(&p, db);
                    for (index, name) in STAGES.iter().enumerate() {
                        let [fwd, inv, mac, digits, auto] = isolated[index];
                        let read = if index == 1 { memory } else { 0.0 };
                        println!("time,{size},{workers},{run},{name},{:.9},{fwd:.9},{inv:.9},{mac:.9},{digits:.9},{auto:.9},{read:.9}", walls[index]);
                    }
                    let sum: f64 = walls.iter().sum();
                    println!("total,{size},{workers},{run},{sum:.9},{staged_s:.9},{public_s:.9},{},true", answer.len());
                }
            });
        }
    }
}

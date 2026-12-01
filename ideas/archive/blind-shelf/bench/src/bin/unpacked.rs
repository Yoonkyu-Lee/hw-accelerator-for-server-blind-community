//! Measure the extra work per retrieved fragment when the shelf stays at its original size.
//! The published implementation pretransforms the shelf (NTT), making it 8× larger. At original size, transform it on every request.
//! Transform the same polynomial repeatedly, so this excludes reading from memory or storage.
//! Usage: unpacked <shelf MiB> <threads>
use spiral_rs::poly::{to_ntt, PolyMatrix, PolyMatrixNTT, PolyMatrixRaw};
use spiral_rs::util::{get_seeded_rng, params_from_json};
use std::time::Instant;

/// Original bytes per polynomial: 2048 coefficients at 8 bits each.
const BYTES_PER_POLY: usize = 2048;

fn main() {
    let mut args = std::env::args().skip(1);
    let mib: usize = args.next().expect("shelf MiB").parse().expect("expected an integer");
    let threads: usize = args.next().expect("thread count").parse().expect("expected an integer");
    let params = params_from_json(
        r#"{"n": 2, "nu_1": 9, "nu_2": 5, "p": 256, "q2_bits": 22, "t_gsw": 7,
            "t_conv": 3, "t_exp_left": 5, "t_exp_right": 5, "instances": 4, "db_item_size": 32768}"#,
    );
    let polys_per_thread = mib * 1048576 / BYTES_PER_POLY / threads;

    let t = Instant::now();
    std::thread::scope(|scope| {
        for _ in 0..threads {
            scope.spawn(|| {
                let mut rng = get_seeded_rng();
                let mut raw = PolyMatrixRaw::random_rng(&params, 1, 1, &mut rng);
                raw.reduce_mod(params.pt_modulus);
                let mut out = PolyMatrixNTT::zero(&params, 1, 1);
                let mut sink = 0u64;
                for _ in 0..polys_per_thread {
                    to_ntt(&mut out, &raw);
                    sink ^= out.data[0];
                }
                std::hint::black_box(sink);
            });
        }
    });
    let s = t.elapsed().as_secs_f64();
    println!("shelf_mib,threads,ntt_s,mib_per_s");
    println!("{},{},{:.3},{:.1}", mib, threads, s, mib as f64 / s);
}

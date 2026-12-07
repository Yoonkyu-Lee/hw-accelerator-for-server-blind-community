//! CPU baseline: time private retrieval of one fragment across shelf sizes.
//! Usage: shelf-bench <shelf size exponents...>   (2^(9+exponent) fragments, 32 KiB each)
//! Verify results as well. A configuration's timing is meaningful only with correct answers.
use spiral_rs::arith::log2_ceil;
use spiral_rs::client::Client;
use spiral_rs::server::{generate_random_db_and_get_item, process_query};
use spiral_rs::util::params_from_json;
use std::time::Instant;

/// Fragment size from a spiral-rs author's test configuration.
const ITEM_BYTES: usize = 32768;
/// Repetitions per configuration. Use the fastest result.
const RUNS: usize = 3;

fn main() {
    let exps: Vec<usize> = std::env::args().skip(1).map(|a| a.parse().expect("exponent must be an integer")).collect();
    println!("items,item_bytes,shelf_mib,shelf_ram_mib,keys_bytes,query_bytes,response_bytes,best_s,mib_per_s,correct");
    for nu_2 in exps {
        let cfg = format!(
            r#"{{"n": 2, "nu_1": 9, "nu_2": {nu_2}, "p": 256, "q2_bits": 22, "t_gsw": 7,
                "t_conv": 3, "t_exp_left": 5, "t_exp_right": 5, "instances": 4, "db_item_size": {ITEM_BYTES}}}"#
        );
        let params = params_from_json(&cfg);
        let items = params.num_items();
        let target = items / 3;

        let mut client = Client::init(&params);
        let keys = client.generate_keys();
        let query = client.generate_query(target);
        let (want_item, shelf) = generate_random_db_and_get_item(&params, target);

        let mut best = f64::MAX;
        let mut response = Vec::new();
        for _ in 0..RUNS {
            let t = Instant::now();
            response = process_query(&params, &keys, &query, shelf.as_slice());
            best = best.min(t.elapsed().as_secs_f64());
        }

        let got = client.decode_response(response.as_slice());
        let want = want_item.to_vec(log2_ceil(params.pt_modulus) as usize, params.modp_words_per_chunk());
        let shelf_mib = (items * ITEM_BYTES) as f64 / 1048576.0;
        println!(
            "{},{},{:.0},{:.0},{},{},{},{:.3},{:.1},{}",
            items, ITEM_BYTES, shelf_mib, (shelf.as_slice().len() * 8) as f64 / 1048576.0,
            keys.serialize().len(), query.serialize().len(), response.len(), best, shelf_mib / best, got == want
        );
    }
}

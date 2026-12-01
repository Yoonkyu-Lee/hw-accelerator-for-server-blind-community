# Quantization without retraining: why deep encoders collapse at 8 bits and known remedies

Survey date: 2026-11-29. The orchestrator's third request covered checking the original VS-Quant paper, results for rerankers or encoders, public tools, and ways to prevent collapse in deep encoders. Labels: **published** (PDF text and tables read directly), **abstract only**, **my conjecture** (unsupported), **from memory** (unverified), and **not found**. I did not run anything on this laptop. The literature describes the same symptom seen in our Sol session: rank correlation fell to 0.25 after converting a 22-layer model to 8 bits.

## 0. Conclusions

1. **The symptom almost certainly comes from outlier activations quantized with a single static scale.** Static 8-bit post-training quantization of BERT-base (W8A8, one scale per tensor) drops GLUE from 83.06 to 71.03. MNLI **collapses** from 84.91 to 50.31 and QNLI from 91.58 to 52.32. **Quantizing weights alone to 8 bits gives 83.23 with no loss.** Activation quantization accounts for nearly all the damage (Bondarenko et al.).
2. **The culprit is the residual sum after the feed-forward network (FFN).** Deep layers (10–11 of 12) accumulate very large outliers in a few embedding dimensions associated with the [SEP] token. Exempting just that site from quantization brings MNLI from 42.7 back to 82.6. The rest stays at 8 bits.
3. **VS-Quant is the best fit for our chip.** Set activation scales **dynamically for vectors of 16–64 elements** and use static max scales for weights. **No retraining is needed.** On BERT-base SQuAD, FP F1 is 86.88, **W8A8 gives 86.60, and W4A8 gives 86.24**. In the same table, **per-channel scaling with static calibration gives 81.25 for W8A8** (−5.6 points) and 73.61 for W4A8. Our 16-multiplier dot-product module is precisely a V=16 vector MAC.
4. **I found no verified reranker (pair scoring) results.** The closest evidence is from GLUE sentence-pair tasks (MNLI and QNLI) and the **STS-B regression task**. STS-B degrades the most (89.09 to 79.8–81.0 at W8A8), and the final output also needs higher precision to reach FP quality. **Our reranker's score resembles regression, so keeping the final score layer at 16 bits is safer** (the literature evidence is STS-B).

## 1. Checking the original VS-Quant paper

**Paper:** [VS-Quant, MLSys 2021, arXiv 2102.04503](https://arxiv.org/abs/2102.04503) (I read the PDF text).

**Method**
- Use **one scale for each small vector (about 16–64 elements)** along one tensor dimension. Split weights along the input-channel dimension and activations along the channel dimension. Each vector has a smaller range, providing finer resolution at the same bit width. The vector is the **vector MAC unit** (one dot product), so it maps naturally to hardware.
- **Calibration:** Use the **static maximum** for weights and a **runtime dynamic maximum** for activations (“static max calibration for weights and dynamic max calibration for activations”). **No calibration data are needed.**
- **Two-level scales:** Quantize per-vector scales to low-bit integers (M bits), then multiply by one coarser floating-point scale. With N=M=4 bits and V=16, **storage overhead is 6.25%** (effective 4.25 bits). Each vector dot product adds one `(2N + log V) × 2M`-bit multiply (as stated in the paper).
- **No retraining:** “Note that results are reported for PTQ where retraining is not required.” (QAT is a separate topic.)
- **Hardware cost:** 4-bit weights and activations reduce area by 37% and energy by 24% (ResNet50). **4-bit weights and 8-bit activations** give near-FP SQuAD accuracy for BERT-base and BERT-large while **reducing area by 26% versus the 8-bit baseline** (abstract).

**BERT results (SQuAD v1.1 F1, Tables 3 and 2, published)**

| Model (FP) | Bits | Per-vector scale (VS-Quant) | Best per-channel scale with static calibration |
|---|---|---|---|
| BERT-base (86.88) | W3 A8 | 82.84 | 11.03 |
| | W4 A8 | **86.24** | 73.61 |
| | W6 A8 | 86.66 | 80.18 |
| | W8 A8 | **86.60** | **81.25** |
| BERT-large (90.93) | W3 A8 | 89.56 | 8.71 |
| | W4 A8 | **90.64** | 83.18 |
| | W6 A8 | 90.77 | 88.90 |
| | W8 A8 | **90.80** | 89.41 |

- **Sensitivity to static calibration** (Table 2 of the same paper, per-channel BERT-large W8A8): maximum 84.74, entropy **37.51**, 99.9% 48.68, **99.99% 89.15, 99.999% 89.41**, 99.9999% 85.78, and MSE 88.61. **Calibration alone changes the score from 37 to 89.** BERT-base W8A8 gives maximum 64.33, entropy 63.7, 99.9% 74.61, 99.99% 80.63, and MSE 81.25 (even the best is 5.6 points below FP).
- **Public implementation:** I **did not find one**. The paper gives no code link. The method appears as the basis of NVIDIA's 5 nm research prototype (VLSI 2022). Per-vector max scaling is simple enough to implement directly.
- **Scope:** The table is for SQuAD question answering. **I found no results for a reranker or a 22-layer model.**

## 2. Why deep encoders collapse at 8 bits (Bondarenko et al., Qualcomm AI Research)

**Paper:** [Understanding and Overcoming the Challenges of Efficient Transformer Quantization, EMNLP 2021, arXiv 2109.12948](https://arxiv.org/abs/2109.12948) (I read the text and tables). Code: [Qualcomm-AI-research/transformer-quantization](https://github.com/Qualcomm-AI-research/transformer-quantization) (Python, BSD-3-Clause-Clear, last updated 2021-11-09, checked in the repository).

- **Symptom** (BERT-base, GLUE dev, static 8-bit post-training quantization): FP32 GLUE 83.06 → **W8A8 71.03** (MNLI 84.91→50.31, QNLI 91.58→52.32, STS-B 89.09→81.02, QQP 89.72→83.81). **Weights alone (W8A32) give 83.23, matching FP. Activations alone (W32A8) give 70.25 and account for almost the entire loss.**
- **Cause:** Structured outliers appear in **a few fixed embedding dimensions** in the **residual sum** after the FFN. Input and output ranges differ sharply, with the output larger. A single tensor scale cannot avoid both clipping large values and rounding small ones. The outliers are tied to [SEP] and introduce structured outliers into the next layer's query-key product, causing most tokens to attend to [SEP]. **The effect is strongest in deep layers (10–11).** It also appears in BERT-large, RoBERTa, DistilRoBERTa, and MobileBERT.
- **One-site exemptions** (Table 2, MNLI): leave weights in FP32 and quantize only activations to 8 bits per tensor. Use **the current min-max range at the site with batch size 1**, so the range is determined at inference rather than by static calibration. Results are medians over 5 random seeds. This is simulated quantization. My reading is that softmax, GELU, and LayerNorm run in floating point. **The paper does not measure the effect of integer approximations.** Quantizing everything gives 42.67. Exempting only the softmax input gives 42.54, embedding sum 46.82, self-attention output 46.57, softmax output 50.35, and **the post-FFN residual sum 82.56** (FP 84.91). The attention path (softmax input and output) is therefore not the main cause. Exempting the residual sums at layers 10–11 alone gives 81.24.

## 3. Known remedies: effects, costs, retraining, and tools

| Remedy | Method | Reported effect | Retraining | Tools and cost |
|---|---|---|---|---|
| **Mixed-precision post-training quantization** (Bondarenko) | Keep **the FFN input, output, and residual sum at 16 bits**, with 8 bits elsewhere. Only 25 of 161 activation quantizers (22%) use 16 bits. | BERT-base W8A8: MNLI **45.60 → 82.20–82.67** (FP 84.91), QNLI 51.73 → 88.38–90.41, STS-B 79.78 → 85.27–88.00 (including final output at 16 bits), RTE 64.98 → 66.4–69.0 | None | Residual addition and normalization run in 16 bits, so **MACs stay 8×8** (my reading). |
| **Per-embedding-group quantization (PEG)** (same paper) | Split embedding dimensions into K groups, each with its own scale. **K=3 (256 each)** recovers most of the quality. Reorder dimensions by range to put outliers in one group. | Recovers most of the quality (Table 5). | None | Few groups keep rescaling cheap. Normalization equivariance lets the permutation be folded into weights. |
| **VS-Quant** (dynamic per-vector scale) | Section 1. | BERT-base W8A8 **86.60** (FP 86.88). | None | Implement directly. One integer scale product per 16 products. |
| **Outlier Suppression** (Wei et al. 2022) | **Gamma migration** moves LayerNorm's outlier-amplifying γ to the next module by an equivalent transform. **Token-wise clipping** trims large values created by a few tokens, with little effect. | **6-bit post-training BERT quantization reaches FP performance** (abstract). | None | [wimh966/outlier_suppression](https://github.com/wimh966/outlier_suppression) (Python, **no license shown**, 2022-10). No extra compute for the equivalent transform. |
| **SmoothQuant** (Xiao et al., ICML 2023) | Divide each activation channel by `s_j = max\|X_j\|^α / max\|W_j\|^(1-α)`, **moving quantization difficulty from activations to weights**. α controls how much shifts. Fold into the preceding LayerNorm or linear layer. | Static per-tensor W8A8 retains accuracy for LLMs such as OPT and BLOOM (summary). **I found no encoder results.** | None (use calibration data to compute s). | [mit-han-lab/smoothquant](https://github.com/mit-han-lab/smoothquant) (MIT, 2024-07) and [Intel Neural Compressor](https://github.com/intel/neural-compressor) (Apache-2.0, active). I could not verify calibration sentence count in the paper (512 from memory). |
| **ZeroQuant** (Yao et al., NeurIPS 2022) | **Per-group** weight quantization and **dynamic per-token** activation quantization. Reports “free” INT8 weights and activations in BERT-base and GPT-3-style models. **LKD** (layer-by-layer distillation) also enables INT4 weights. | Up to 5.19× speedup for BERT-base on A100. LKD takes 33 seconds for BERT-base and about 10 minutes for BERT-large. | LKD uses a small amount of unlabeled data for layer-wise distillation. | Implemented in DeepSpeed (from memory, repository not checked). |
| **Massive activations** (Sun et al. 2024, LLMs) | A few activations are about 100,000× the median. They appear at **fixed feature dimensions and the initial and first delimiter tokens**. Their value is nearly input-independent, acting like a **bias term**. | Dimensions 1415 and 2533 in LLaMA2-7B. | - | Keep these values at high precision or replace them with constants. **I did not verify whether they occur in encoders such as ModernBERT.** |
| Change calibration method | Use **the 99.99–99.999 percentile or MSE** in place of the maximum or entropy. | Per-channel BERT-large W8A8: maximum 84.74, entropy 37.51 → **99.999% gives 89.41**. | None | Papers say only “a few batches” for calibration. **I found no numeric data requirement.** |

## 4. Order of work for our Sol session (my judgment from the table, estimated until verified)

1. **Isolate the cause first** (one exemption at a time, a few minutes). Try 8-bit weights alone and 8-bit activations alone. Then restore activation groups to FP one at a time (residual sum, FFN input and output, attention input, softmax, normalization input) and check rank correlation. The literature points to **the post-FFN residual sum** and **the final score layer**. Isolate any additional damage from **our integer softmax table, GELU table, and integer square-root normalization** the same way. The BERT work in the literature did not use these approximations.
2. **Keep the residual path at 16 bits.** Use 16 bits for residual addition, normalization inputs and outputs, FFN output, and the final score, with 8 bits only at matrix multiplication inputs. Keeping just this 22% at 16 bits recovers BERT-base MNLI to 97% of FP (82.5/84.9, literature). **The multipliers stay 8×8.** Vector addition and normalization become wider.
3. **Move from static per-tensor activation scales to dynamic per-vector or per-token scales** (VS-Quant or ZeroQuant). Our 16-product dot-product module has V=16. Use a static max weight scale per output channel. **No calibration set is needed**, so this avoids overfitting to our data during calibration.
4. **If it still fails, fold gamma migration or SmoothQuant-style channel scaling** into LayerNorm. In the 22-layer GeGLU model, the values after multiplication (`x × gelu(g)`) may have a wide range (**my conjecture, unsupported**). Test per-token scaling or keeping that output at 16 bits, one at a time.
5. **If calibration is needed,** use the **99.99–99.999 percentile or MSE** instead of max or entropy. The literature gives no number of calibration sentences. **Draw our own curve using hundreds of examples that cover lengths and special tokens.**
6. **Try 4-bit weights next** (VS-Quant W4A8 loses 0.6 points on BERT). Wait until the 8-bit path is stable.

## 5. Unfound or unverified evidence

- **Post-training quantization for a reranker (cross-encoder) and a 22-layer GeGLU model such as ModernBERT.** VS-Quant and Bondarenko use BERT (12 layers, GELU, SQuAD and GLUE).
- Public VS-Quant code and the vector size used for BERT (Table 4 gives only ResNet50).
- Calibration data requirements for post-training quantization (sentence count). The SmoothQuant count is from memory.
- Whether massive activations occur in ModernBERT-like encoders and where.
- Repositories and licenses for tools such as AIMET (the address moved, so I could not verify it), and ZeroQuant's presence in DeepSpeed (from memory).

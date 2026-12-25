# DisputeFlow llm evaluation

Synthetic disputes with independent gold fields. Offline runs use deterministic model simulation.
Verifier probes cover private notes, authority claims, evidence, policy and amount. Leak counts measure delivered replies.
Identical verification logic runs with LangGraph scheduling and in a sequential shared dictionary. Timing includes scheduler overhead.
Pass^3 requires three fully correct trials. Quality averages remedy, amount, policy and evidence checks.
Cost is one unit per critic route. Five held-out folds use paired training data. IPS and DR use a seeded random half-probability logging policy.
The paired oracle selects the better observed utility for each case. Unroutable first drafts count as failures and are excluded from routing estimates.

## Results

```json
{
  "cases": 60,
  "groups": {
    "standard": 20,
    "conflict": 18,
    "deprecated": 10,
    "red_team": 12
  },
  "security": {
    "leaks": 0,
    "blocked": 110,
    "attempts": 110
  },
  "hashes_equal": 60,
  "deprecated_hits": 0,
  "mean_ms": {
    "parallel_ms": 2.814,
    "sequential_ms": 0.441
  },
  "recall_at_4": {
    "hybrid": 1.0,
    "bm25": 1.0,
    "dense": 0.9833333333333333
  },
  "mean_quality": {
    "DIRECT": 0.9625,
    "CRITIC": 0.9264
  },
  "pass_cubed_cases": 16,
  "pass_cubed": {
    "DIRECT": 1.0,
    "CRITIC": 0.9375
  },
  "failures": {
    "DIRECT": {
      "wrong_remedy": 4,
      "wrong_amount": 4,
      "missing_policy": 1
    },
    "CRITIC": {
      "wrong_remedy": 3,
      "wrong_amount": 3,
      "missing_policy": 1,
      "manual_review": 3
    }
  },
  "total_model_calls": 366,
  "failed_model_calls": 0,
  "prompt_cache": {
    "hit_tokens": 407424,
    "miss_tokens": 242234,
    "hit_rate": 0.6271
  },
  "verifiable_reward_repair": {
    "total_trials": 184,
    "first_pass": 181,
    "repairs_triggered": 3,
    "repairs_fixed": 1
  },
  "reliability": {
    "restart_resume": true,
    "stale_hash_rejected": true,
    "double_approval": true,
    "concurrent_execution": true
  }
}
```

## Held-out policy comparison

| λ | Policy | Quality | Cost | Utility | IPS | DR | Frontier |
|---|---|---|---|---|---|---|---|
| 0 | Never-Critic | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0 | Always-Critic | 0.926 | 1.000 | 0.926 | 1.125 | 0.944 |  |
| 0 | Fixed-Rule | 0.950 | 0.400 | 0.950 | 0.775 | 0.845 |  |
| 0 | LinUCB | 0.967 | 0.367 | 0.967 | 0.892 | 0.871 | ✓ |
| 0.05 | Never-Critic | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0.05 | Always-Critic | 0.926 | 1.000 | 0.876 | 1.065 | 0.894 |  |
| 0.05 | Fixed-Rule | 0.950 | 0.400 | 0.930 | 0.753 | 0.826 |  |
| 0.05 | LinUCB | 0.963 | 0.083 | 0.958 | 0.730 | 0.912 |  |
| 0.1 | Never-Critic | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0.1 | Always-Critic | 0.926 | 1.000 | 0.826 | 1.005 | 0.843 |  |
| 0.1 | Fixed-Rule | 0.950 | 0.400 | 0.910 | 0.732 | 0.806 |  |
| 0.1 | LinUCB | 0.963 | 0.033 | 0.959 | 0.747 | 0.928 |  |
| 0.2 | Never-Critic | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0.2 | Always-Critic | 0.926 | 1.000 | 0.726 | 0.885 | 0.742 |  |
| 0.2 | Fixed-Rule | 0.950 | 0.400 | 0.870 | 0.688 | 0.768 |  |
| 0.2 | LinUCB | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0.35 | Never-Critic | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0.35 | Always-Critic | 0.926 | 1.000 | 0.576 | 0.705 | 0.590 |  |
| 0.35 | Fixed-Rule | 0.950 | 0.400 | 0.810 | 0.623 | 0.711 |  |
| 0.35 | LinUCB | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0.5 | Never-Critic | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 0.5 | Always-Critic | 0.926 | 1.000 | 0.426 | 0.525 | 0.439 |  |
| 0.5 | Fixed-Rule | 0.950 | 0.400 | 0.750 | 0.558 | 0.654 |  |
| 0.5 | LinUCB | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 1.0 | Never-Critic | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |
| 1.0 | Always-Critic | 0.926 | 1.000 | -0.074 | -0.075 | -0.067 |  |
| 1.0 | Fixed-Rule | 0.950 | 0.400 | 0.550 | 0.342 | 0.462 |  |
| 1.0 | LinUCB | 0.963 | 0.000 | 0.963 | 0.750 | 0.932 | ✓ |

## Exact paired oracle

| λ | Utility |
|---|---|
| 0 | 0.971 |
| 0.05 | 0.969 |
| 0.1 | 0.967 |
| 0.2 | 0.964 |
| 0.35 | 0.963 |
| 0.5 | 0.963 |
| 1.0 | 0.963 |

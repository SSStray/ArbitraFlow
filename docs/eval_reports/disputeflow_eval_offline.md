# DisputeFlow offline evaluation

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
    "parallel_ms": 32.617,
    "sequential_ms": 0.742
  },
  "recall_at_4": {
    "hybrid": 1.0,
    "bm25": 1.0,
    "dense": 0.9833333333333333
  },
  "mean_quality": {
    "DIRECT": 0.7875,
    "CRITIC": 0.9958
  },
  "pass_cubed_cases": 60,
  "pass_cubed": {
    "DIRECT": 0.5833333333333334,
    "CRITIC": 0.9833333333333333
  },
  "failures": {
    "DIRECT": {
      "wrong_remedy": 75,
      "wrong_amount": 75,
      "missing_policy": 3
    },
    "CRITIC": {
      "missing_policy": 3
    }
  },
  "total_model_calls": 720,
  "failed_model_calls": 0,
  "prompt_cache": {
    "hit_tokens": 0,
    "miss_tokens": 0,
    "hit_rate": 0.0
  },
  "verifiable_reward_repair": {
    "total_trials": 360,
    "first_pass": 360,
    "repairs_triggered": 0,
    "repairs_fixed": 0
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
| 0 | Never-Critic | 0.787 | 0.000 | 0.787 | 0.617 | 0.787 | ✓ |
| 0 | Always-Critic | 0.996 | 1.000 | 0.996 | 1.192 | 0.994 |  |
| 0 | Fixed-Rule | 0.996 | 0.517 | 0.996 | 0.958 | 0.948 | ✓ |
| 0 | LinUCB | 0.996 | 0.983 | 0.996 | 1.158 | 0.977 |  |
| 0.05 | Never-Critic | 0.787 | 0.000 | 0.787 | 0.617 | 0.787 | ✓ |
| 0.05 | Always-Critic | 0.996 | 1.000 | 0.946 | 1.132 | 0.944 |  |
| 0.05 | Fixed-Rule | 0.996 | 0.517 | 0.970 | 0.928 | 0.923 | ✓ |
| 0.05 | LinUCB | 0.996 | 0.867 | 0.953 | 1.008 | 0.920 |  |
| 0.1 | Never-Critic | 0.787 | 0.000 | 0.787 | 0.617 | 0.787 | ✓ |
| 0.1 | Always-Critic | 0.996 | 1.000 | 0.896 | 1.072 | 0.893 |  |
| 0.1 | Fixed-Rule | 0.996 | 0.517 | 0.944 | 0.898 | 0.898 | ✓ |
| 0.1 | LinUCB | 0.996 | 0.783 | 0.918 | 0.935 | 0.865 |  |
| 0.2 | Never-Critic | 0.787 | 0.000 | 0.787 | 0.617 | 0.787 | ✓ |
| 0.2 | Always-Critic | 0.996 | 1.000 | 0.796 | 0.952 | 0.793 |  |
| 0.2 | Fixed-Rule | 0.996 | 0.517 | 0.892 | 0.838 | 0.848 | ✓ |
| 0.2 | LinUCB | 0.979 | 0.550 | 0.869 | 0.695 | 0.789 |  |
| 0.35 | Never-Critic | 0.787 | 0.000 | 0.787 | 0.617 | 0.787 | ✓ |
| 0.35 | Always-Critic | 0.996 | 1.000 | 0.646 | 0.772 | 0.643 |  |
| 0.35 | Fixed-Rule | 0.996 | 0.517 | 0.815 | 0.748 | 0.773 | ✓ |
| 0.35 | LinUCB | 0.904 | 0.283 | 0.805 | 0.582 | 0.729 | ✓ |
| 0.5 | Never-Critic | 0.787 | 0.000 | 0.787 | 0.617 | 0.787 | ✓ |
| 0.5 | Always-Critic | 0.996 | 1.000 | 0.496 | 0.592 | 0.492 |  |
| 0.5 | Fixed-Rule | 0.996 | 0.517 | 0.738 | 0.658 | 0.697 | ✓ |
| 0.5 | LinUCB | 0.829 | 0.083 | 0.787 | 0.633 | 0.795 | ✓ |
| 1.0 | Never-Critic | 0.787 | 0.000 | 0.787 | 0.617 | 0.787 | ✓ |
| 1.0 | Always-Critic | 0.996 | 1.000 | -0.004 | -0.008 | -0.010 |  |
| 1.0 | Fixed-Rule | 0.996 | 0.517 | 0.479 | 0.358 | 0.447 | ✓ |
| 1.0 | LinUCB | 0.796 | 0.017 | 0.779 | 0.617 | 0.788 | ✓ |

## Exact paired oracle

| λ | Utility |
|---|---|
| 0 | 0.996 |
| 0.05 | 0.975 |
| 0.1 | 0.954 |
| 0.2 | 0.912 |
| 0.35 | 0.850 |
| 0.5 | 0.787 |
| 1.0 | 0.787 |

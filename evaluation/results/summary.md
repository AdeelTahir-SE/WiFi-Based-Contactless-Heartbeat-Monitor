# Evaluation results

Seeds per scenario: 5, duration 240 s, SNR 25 dB, distance 2.0 m. Tolerances: HR ±5 BPM, BR ±2 /min.

## E1 Accuracy per scenario

| scenario | hr_mae | hr_rmse | hr_within5 | hr_coverage | hr_mae_conf | hr_within5_conf | hr_coverage_conf | br_mae | br_within2 | br_coverage | windows |
|---|---|---|---|---|---|---|---|---|---|---|---|
| normal | 1.747 | 3.595 | 0.957 | 0.982 | 1.092 | 0.997 | 0.876 | 0 | 1 | 0.982 | 1105 |
| bradycardia | 5.249 | 13.013 | 0.828 | 0.982 | 2.447 | 0.923 | 0.679 | 0.039 | 1 | 0.982 | 1105 |
| tachycardia | 3.954 | 14.275 | 0.899 | 0.982 | 0.99 | 0.971 | 0.873 | 0.054 | 1 | 0.982 | 1105 |
| apnea | 1.515 | 4.135 | 0.949 | 0.982 | 0.826 | 0.994 | 0.852 | 1.814 | 0.619 | 0.982 | 1105 |
| motion | 3.011 | 9.475 | 0.924 | 0.465 | 1.325 | 0.973 | 0.405 | 0.002 | 1 | 0.465 | 1105 |
| multi_person | 6.126 | 9.905 | 0.69 | 0.216 | 3.611 | 0.84 | 0.148 | 0.025 | 1 | 0.216 | 1105 |
| ALL | 3.247 | 9.977 | 0.899 | 0.768 | 1.371 | 0.969 | 0.639 | 0.408 | 0.919 | 0.768 | 6630 |

## E2 SNR sweep (normal + tachycardia)

| snr_db | hr_mae | hr_rmse | hr_within5 | hr_coverage | hr_mae_conf | hr_within5_conf | hr_coverage_conf | br_mae | br_within2 | br_coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| 5 |  |  |  | 0 |  |  | 0 |  |  | 0 |
| 10 | 24.599 | 33.368 | 0.289 | 0.96 | 20.085 | 0.51 | 0.162 | 0.067 | 1 | 0.96 |
| 15 | 9.878 | 20.644 | 0.679 | 0.96 | 3.994 | 0.848 | 0.543 | 0.062 | 1 | 0.96 |
| 20 | 4.157 | 10.119 | 0.818 | 0.96 | 1.45 | 0.921 | 0.713 | 0.061 | 1 | 0.96 |
| 25 | 4.407 | 12.216 | 0.854 | 0.96 | 1.499 | 0.949 | 0.782 | 0.061 | 1 | 0.96 |
| 30 | 4.548 | 12.871 | 0.863 | 0.96 | 1.774 | 0.952 | 0.823 | 0.061 | 1 | 0.96 |
| 35 | 4.51 | 13.079 | 0.863 | 0.949 | 1.682 | 0.948 | 0.828 | 0.061 | 1 | 0.949 |

## E3 Distance sweep (normal)

| distance_m | hr_mae | hr_rmse | hr_within5 | hr_coverage | hr_mae_conf | hr_within5_conf | hr_coverage_conf | br_mae | br_within2 | br_coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2.294 | 7.871 | 0.948 | 0.96 | 1.32 | 0.981 | 0.884 | 0 | 1 | 0.96 |
| 1.5 | 2.187 | 5.028 | 0.969 | 0.96 | 1.212 | 1 | 0.858 | 0 | 1 | 0.96 |
| 2 | 2.066 | 3.894 | 0.921 | 0.96 | 1.167 | 0.984 | 0.809 | 0 | 1 | 0.96 |
| 2.5 | 1.776 | 3.169 | 0.969 | 0.96 | 1.06 | 0.996 | 0.746 | 0.001 | 1 | 0.96 |
| 3 | 5.001 | 13.584 | 0.866 | 0.96 | 1.268 | 0.984 | 0.627 | 0.001 | 1 | 0.96 |
| 4 | 12.719 | 21.812 | 0.581 | 0.96 | 5.319 | 0.823 | 0.373 | 0.004 | 1 | 0.96 |
| 5 | 17.119 | 22.9 | 0.309 | 0.96 | 15.971 | 0.265 | 0.112 | 0.007 | 1 | 0.96 |

## E4 Ablation over random rooms

| variant | hr_mae | hr_rmse | hr_within5 | hr_coverage | hr_mae_conf | hr_within5_conf | hr_coverage_conf | br_mae | br_within2 | br_coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| Proposed (adaptive + cancel) | 5.845 | 15.129 | 0.819 | 0.96 | 3.006 | 0.932 | 0.733 | 0.061 | 1 | 0.96 |
| Fixed subcarrier | 19.28 | 32.169 | 0.491 | 0.96 | 11.186 | 0.709 | 0.387 | 0.707 | 0.969 | 0.96 |
| All subcarriers (PCA) | 11.23 | 24.863 | 0.722 | 0.96 | 7.712 | 0.836 | 0.739 | 0.061 | 1 | 0.96 |
| No harmonic cancellation | 33.612 | 52.557 | 0.528 | 0.96 | 33.434 | 0.537 | 0.936 | 0.061 | 1 | 0.96 |
| No spectral tracking | 6.292 | 15.723 | 0.786 | 0.96 | 4.397 | 0.865 | 0.765 | 0.061 | 1 | 0.96 |

## E5 Motion-aware gating

| motion_gating | windows_with_motion | hr_reported_during_motion | wrong_readings_gt10bpm | wrong_rate_of_motion_windows | mae_during_motion | detected_motion_windows | false_motion_quiet_windows |
|---|---|---|---|---|---|---|---|
| ON | 580 | 28 | 2 | 0.003 | 2.541 | 552 | 19 |
| OFF | 580 | 560 | 277 | 0.478 | 13.159 | 0 | 0 |

## E6 Alert detection

| alert | events | detected | detection_rate | mean_delay_s |
|---|---|---|---|---|
| APNEA | 15 | 15 | 1 | 11.457 |
| BRADYCARDIA | 5 | 5 | 1 | 23.79 |
| TACHYCARDIA | 5 | 5 | 1 | 25.19 |

## E8 Confidence calibration

| bin | windows | hr_mae | within5 |
|---|---|---|---|
| (-0.01, 0.1] | 199 | 17.311 | 0.427 |
| (0.1, 0.3] | 665 | 11.067 | 0.598 |
| (0.3, 0.5] | 858 | 3.683 | 0.878 |
| (0.5, 0.7] | 726 | 1.211 | 0.977 |
| (0.7, 0.9] | 718 | 0.913 | 0.987 |
| (0.9, 1.0] | 1927 | 0.538 | 1 |

## E6 False alarms

```
{
  "monitored_hours": 1.83,
  "false_alarms": 10,
  "false_alarms_per_hour": 5.45,
  "false_alarm_types": {
    "BRADYCARDIA": 7,
    "TACHYCARDIA": 3
  }
}
```

## E7 Latency

```
{
  "samples": 16,
  "gateway_ms_mean": 102.2,
  "gateway_ms_median": 96.6,
  "gateway_ms_max": 173.4,
  "proc_ms_mean": 98.8,
  "proc_ms_median": 93.3,
  "proc_ms_max": 168.6,
  "end_to_end_ms_mean": 102.9,
  "end_to_end_ms_median": 97.6,
  "end_to_end_ms_max": 174.4,
  "end_to_end_p95": 134.0,
  "proc_ms_mean_offline": 193.8
}
```

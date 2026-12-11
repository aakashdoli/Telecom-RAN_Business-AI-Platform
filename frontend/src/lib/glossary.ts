export interface GlossaryEntry {
  title: string
  items: string[]
}

export const KPI_GLOSSARY: Record<string, GlossaryEntry> = {
  prb_utilization_pct: {
    title: 'PRB Utilization (%)',
    items: [
      'Physical Resource Block (PRB) Utilization — the percentage of available 4G/5G radio spectrum time-frequency slots currently scheduled on this cell tower.',
      'Normal range: ~20%–75% depending on hour of day.',
      'Too high (> 95%): Spectrum saturation / Traffic Congestion — users compete for airtime and DL throughput drops.',
      'Near zero (< 5% during active hours): Strong indicator of a Cell Outage or sleeping cell because no users are being scheduled.',
    ],
  },
  avg_sinr_db: {
    title: 'Average SINR (dB)',
    items: [
      'Signal-to-Interference-plus-Noise Ratio — measures RF signal clarity received from the cell relative to interference and background noise.',
      'Normal range: ~12–18 dB in healthy macro sectors.',
      'Sudden drop (e.g., down 6–10 dB): Classic RF Interference signature (PIM, external jammer, or neighbor PCI collision), driving up drop call rates.',
    ],
  },
  throughput_mbps: {
    title: 'DL User Throughput (Mbps)',
    items: [
      'Average downlink user data speed delivered by the sector over each 15-minute ROP interval.',
      'Drops sharply during Traffic Congestion (PRB saturation), RF Interference (low SINR forcing lower modulation), or Cell Outage.',
    ],
  },
  drop_call_rate_pct: {
    title: 'Drop Call Rate (%)',
    items: [
      'Percentage of active voice/data sessions terminated abnormally before normal release.',
      'Normal range: < 1.0%.',
      'Spikes (> 2–5%): Indicates severe RF interference, coverage holes, or failed handovers between neighboring towers.',
    ],
  },
  handover_success_pct: {
    title: 'Handover Success Rate (%)',
    items: [
      'Percentage of moving user devices successfully transferred from this serving cell to a neighboring cell without dropping.',
      'Normal range: ~98.0%–99.5%.',
      'Drops (< 95%): Signals Mobility / Handover Failure — e.g., broken X2/Xn neighbor links, misconfigured hysteresis/TTT, or target cell admission rejections.',
    ],
  },
  traffic_gb: {
    title: 'Traffic Volume (GB / 15-min)',
    items: [
      'Total downlink + uplink payload volume carried by the sector during the 15-minute Result Output Period (ROP).',
      'Collapsing near 0.00 GB during active hours (e.g., 0.02 GB vs 3.86 GB normal) is the hallmark signature of a Cell Outage / sleeping cell.',
    ],
  },
  active_users: {
    title: 'Active Connected UEs',
    items: [
      'Average number of active User Equipment devices (smartphones, FWA routers, IoT modems) connected to this sector.',
      'Follows a strong diurnal (day/night) curve; sudden drop to ~0 indicates outage, while spikes with >95% PRB indicate congestion.',
    ],
  },
}

export const FAULT_GLOSSARY: Record<string, GlossaryEntry> = {
  outage: {
    title: 'Cell Outage / Sleeping Cell',
    items: [
      'KPI Signature: Traffic volume drops near 0 GB, active UEs collapse, and PRB utilization falls to ~0–2% during normal operating hours.',
      'Why Next Check matters:',
      '1. gNodeB/eNodeB admin state — check if the 4G/5G base station is locked/disabled or in a sleeping-cell hang (fastest remote OSS fix).',
      '2. S1/NG backhaul link — check 4G/5G fiber/microwave transport to the core network.',
      '3. Power / RRU alarms — check site power and tower-mounted Remote Radio Unit (RRU) hardware faults.',
    ],
  },
  congestion: {
    title: 'Traffic Congestion',
    items: [
      'KPI Signature: PRB utilization saturates above 95% while downlink user throughput collapses and drop rate rises.',
      'Why Next Check matters:',
      '1. PRB load balancing & MLB — Mobility Load Balancing offloads edge users to less busy neighboring cells.',
      '2. Carrier aggregation — activates secondary spectrum carriers to expand sector capacity.',
    ],
  },
  interference: {
    title: 'RF Interference',
    items: [
      'KPI Signature: Average SINR crashes sharply while Drop Call Rate spikes, even when PRB load is normal.',
      'Why Next Check matters:',
      '1. RSSI / NI counters — measures uplink/downlink noise floor elevation.',
      '2. PIM alarms — detects Passive Intermodulation from loose or corroded RF feeders/antennas.',
      '3. PCI / antenna tilt conflicts — catches neighboring cells colliding on Physical Cell ID or overshooting.',
    ],
  },
  handover_failure: {
    title: 'Handover / Mobility Failure',
    items: [
      'KPI Signature: Handover Success Rate drops significantly accompanied by elevated Drop Call Rate while SINR and PRB remain near normal.',
      'Why Next Check matters:',
      '1. X2/Xn neighbor relations (ANR) — verifies inter-base-station handover control links and Automatic Neighbor Relations.',
      '2. Hysteresis / TTT — checks handover margin and Time-To-Trigger timers.',
      '3. Target admission rejections — checks if neighbor cells are rejecting incoming handovers.',
    ],
  },
  unusual_activity: {
    title: 'Unusual Multi-KPI Activity',
    items: [
      'KPI Signature: Statistical deviation detected across multiple counters that does not match a single textbook fault signature.',
      'Inspect the top-3 z-score KPI chips and compare recent 15-minute intervals against the cell-hour baseline.',
    ],
  },
}

export const NEXT_CHECK_GLOSSARY: Record<string, GlossaryEntry> = {
  outage: {
    title: 'Why These Outage Checks?',
    items: [
      'gNodeB/eNodeB admin state: Check in OSS whether the 4G (eNodeB) or 5G (gNodeB) cell is locked/disabled or stuck in a sleeping-cell software hang (remote reset is fastest).',
      'S1/NG backhaul link: S1 (4G) and NG (5G) connect the tower to the core network — a backhaul drop stops all traffic even if the tower has power.',
      'Power / RRU alarms: RRU (Remote Radio Unit) is the tower RF transceiver; AC/battery loss or RRU failure stops all RF transmission and requires field dispatch.',
    ],
  },
  congestion: {
    title: 'Why These Congestion Checks?',
    items: [
      'PRB load balancing: Redistributes overloaded spectrum blocks across adjacent frequency layers.',
      'Carrier aggregation activation: Combines secondary carriers so high-demand UEs get more bandwidth.',
      'MLB handover thresholds: Mobility Load Balancing nudges cell-edge users onto less loaded neighbor sectors.',
    ],
  },
  interference: {
    title: 'Why These Interference Checks?',
    items: [
      'UL/DL interference counters (RSSI/NI): Confirms elevated noise floor across specific PRB sub-bands.',
      'PIM alarms: Passive Intermodulation occurs when corroded connectors or metal near antennas create RF distortion.',
      'Neighbor PCI / antenna tilt conflicts: Overshooting neighbor cells or colliding Physical Cell IDs degrade SINR.',
    ],
  },
  handover_failure: {
    title: 'Why These Handover Checks?',
    items: [
      'X2/Xn neighbor relations (ANR): X2 (4G) / Xn (5G) links coordinate handovers between towers; missing or broken neighbor entries cause immediate drops.',
      'Handover hysteresis / TTT: Controls signal margin and Time-To-Trigger before switching towers; mistuning causes ping-pong or late handovers.',
      'Target cell admission rejections: Neighbor cells at capacity refuse incoming handovers, dropping moving users.',
    ],
  },
  unusual_activity: {
    title: 'Why This General Check?',
    items: [
      'Cross-references OSS alarm logs and neighboring sectors to isolate non-standard multi-KPI drifts or configuration changes.',
    ],
  },
}

export const MODEL_GLOSSARY: Record<string, GlossaryEntry> = {
  lof_novelty: {
    title: 'LOF Novelty (Local Outlier Factor)',
    items: [
      'Density-based unsupervised detector fitted in novelty=True mode on compact z-score and RF domain ratio features.',
      'Measures how isolated a 15-min KPI vector is relative to its 35 nearest normal training neighbors; excels at rare multi-KPI faults (highest test F1 = 0.875, PR-AUC = 0.973).',
    ],
  },
  rolling_zscore: {
    title: 'Rolling Z-Score Baseline',
    items: [
      'Statistical baseline scoring each row by the maximum absolute standardized deviation across cell-hour, weekly, and 1-hour rolling z-scores.',
      'Ultra-fast (< 0.05 ms per 1,000 cells, 0.0002 MB footprint) and highly interpretable, though slightly weaker on subtle multi-KPI congestion.',
    ],
  },
  isolation_forest: {
    title: 'Isolation Forest',
    items: [
      'Tree-based unsupervised ensemble (200 trees) that isolates anomalies via shorter random partition paths across all 64 engineered features.',
      'Strong on outage and congestion spikes; lower recall on subtle handover-only faults.',
    ],
  },
  mlp_autoencoder: {
    title: 'MLP Bottleneck Autoencoder',
    items: [
      'Neural network regressor (24 → 8 → 24 hidden bottleneck) trained to reconstruct normal KPI patterns; scores anomalies by MSE reconstruction error.',
      'Tiny serialized footprint (0.036 MB) and fast CPU inference (~0.41 ms per 1,000 cells), though higher false-positive rate on rare 2% faults.',
    ],
  },
}

export const METRIC_GLOSSARY: Record<string, GlossaryEntry> = {
  precision: {
    title: 'Precision',
    items: [
      'Fraction of raised alerts that are true faults (TP / (TP + FP)). High precision minimizes false alarms for NOC engineers.',
    ],
  },
  recall: {
    title: 'Recall (Detection Rate)',
    items: [
      'Fraction of all real faults successfully caught by the detector (TP / (TP + FN)). High recall prevents missed outages.',
    ],
  },
  f1: {
    title: 'F1 Score',
    items: [
      'Harmonic mean of Precision and Recall (2 × P × R / (P + R)). Used as the primary selection metric on imbalanced 2% fault data.',
    ],
  },
  pr_auc: {
    title: 'PR-AUC (Average Precision)',
    items: [
      'Area under the Precision-Recall curve across all score thresholds. Far more informative than ROC-AUC when anomalies are rare (~2%).',
    ],
  },
  roc_auc: {
    title: 'ROC-AUC',
    items: [
      'Area under the True Positive Rate vs False Positive Rate curve across all thresholds.',
    ],
  },
  latency: {
    title: 'p50 / p95 CPU Inference Latency (ms)',
    items: [
      'p50 (median) and p95 (95th percentile) wall-clock milliseconds for detector.predict(X) on CPU-only (no GPU).',
      'Measured for both a 50-cell and a 1,000-cell 15-minute ROP batch (against a 900,000 ms 15-minute ROP budget).',
    ],
  },
  model_size: {
    title: 'Serialized Model Size (MB)',
    items: [
      'Exact uncompressed joblib.dump artifact size on disk in megabytes. Bundle size adds the shared RadioFeaturePipeline (0.2189 MB).',
    ],
  },
  peak_memory: {
    title: 'Peak Inference Memory (MB)',
    items: [
      'Peak Python/NumPy heap allocation measured via tracemalloc during a single 50-cell or 1,000-cell ROP batch inference call.',
    ],
  },
}

export const BUSINESS_KPI_GLOSSARY: Record<string, GlossaryEntry> = {
  'Total Revenue': {
    title: 'Total Revenue',
    items: [
      'Cumulative enterprise revenue across all regions and departments in operations_data, with month-over-month (MoM) growth.',
    ],
  },
  'Gross Margin': {
    title: 'Gross Margin (%)',
    items: [
      'Percentage of revenue remaining after direct cost of goods/services (benchmark range: 15%–55%).',
    ],
  },
  'Operating Margin': {
    title: 'Operating Margin (%)',
    items: [
      'Operating profit as a percentage of total revenue after OPEX (benchmark range: 5%–35%).',
    ],
  },
  'Business Health': {
    title: 'Business Health Score',
    items: [
      'Composite operational health index (0–95 scale) combining margin performance, cost discipline, and workforce efficiency.',
    ],
  },
  'Ops Efficiency': {
    title: 'Operations Efficiency (%)',
    items: [
      'Enterprise operational efficiency benchmarked against 70%–98% target bands across departments.',
    ],
  },
}

export function getKpiInfo(kpiKey: string): GlossaryEntry {
  return (
    KPI_GLOSSARY[kpiKey] || {
      title: kpiKey,
      items: ['Radio Access Network KPI counter monitored at 15-minute Result Output Period (ROP) intervals.'],
    }
  )
}

export function getFaultInfo(cause: string): GlossaryEntry {
  return FAULT_GLOSSARY[cause] || FAULT_GLOSSARY.unusual_activity
}

export function getNextCheckInfo(cause: string): GlossaryEntry {
  return NEXT_CHECK_GLOSSARY[cause] || NEXT_CHECK_GLOSSARY.unusual_activity
}

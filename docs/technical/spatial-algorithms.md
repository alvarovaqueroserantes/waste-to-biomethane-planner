# Biomethane Planner — Spatial & AI Algorithms

**Last Updated:** 2026-05-05  
**Audience:** ML Engineers, Algorithm Designers, Technical Reviewers

This document provides algorithm-level descriptions of the core spatial, topological, and neural methods used in the platform.

---

## 1. Road Network Topology (Non-Euclidean Distance)

### Why road networks, not Euclidean distance?

For biomethane collection logistics, what matters is **travel distance and time**, not straight-line distance. A feedstock source 5 km away across a river may be logistically more expensive than one 15 km away on a highway.

The platform extracts real road networks from OpenStreetMap and computes actual road-network distances between all facility candidates. This produces a **non-Euclidean metric space** where distance reflects real logistics cost.

### OSMnx Graph Properties

- **Node:** Road junction or dead-end, with WGS84 coordinates
- **Edge:** Road segment with attributes: length (m), speed limit, road type, max traversal time
- **Network type:** `drive` (default) — only motor vehicle accessible roads
- **Graph type:** `MultiDiGraph` — directed (one-way streets respected), multiple parallel edges allowed

### Metric CRS Projection

All network computations are performed in a **projected metric CRS** (Coordinate Reference System), not geographic WGS84. This ensures distance calculations are accurate in meters, not degrees.

The platform auto-resolves the appropriate UTM zone from the bounding box center, or accepts a manual override (`--metric-crs-override EPSG:32648`).

---

## 2. Sparse MSSP Distance Computation

### Problem

For a graph with N nodes, computing all-pairs shortest paths (APSP) requires O(N²) space and O(N² log N) time. For a macro-regional road network with 50,000+ nodes, this is impractical.

### Solution: Multi-Source Shortest Path with Landmark Sampling

1. **Landmark selection:** Sample L landmark nodes from the POI registry (default L=64). Landmarks are selected to provide good spatial coverage using farthest-point sampling.

2. **MSSP computation:** Run Dijkstra from each of the L landmarks to all nodes in the graph. Cost: O(L × N log N). Store: O(L × N).

3. **Distance approximation:** For any two nodes u, v:
   ```
   d(u, v) ≈ min over all landmarks k of: d(u, k) + d(k, v)
   ```
   This is the **landmark lower bound** — it underestimates the true distance but provides a fast approximation sufficient for facility selection.

4. **Sparse bundle storage:** Results stored as a `.npz` sparse matrix. Only landmark-to-POI distances are needed for ALNS, not the full N×N matrix.

### Accuracy vs. Speed Trade-off

The landmark count L controls the accuracy/speed trade-off:
- L=64: Fast; ~5-8% distance underestimation for most regional networks
- L=128: Slower; ~2-4% underestimation
- Dense (L=N): Exact APSP; prohibitive for large graphs

For site selection, a 5-8% distance underestimation has negligible impact on facility placement quality, since ALNS optimizes relative rankings rather than absolute distances.

---

## 3. Topological Data Analysis (TDA)

### Why TDA for site selection?

Standard graph metrics (centrality, clustering coefficient) capture local structure. TDA captures **global topological structure** — the number of connected supply clusters, the presence of supply loops, and spatial gaps in feedstock coverage. These are directly relevant to infrastructure resilience and coverage optimization.

### Witness Complex Construction

A witness complex is a computationally efficient approximation of the Čech complex:

1. **Landmark set L:** L representative points sampled from the POI registry (same as MSSP landmarks)
2. **Witness points W:** All POI nodes (potential facility sites, feedstock sources)
3. **Witness relation:** Point w ∈ W witnesses simplex σ ⊆ L if d(w, σ) ≤ d(w, L \ σ) + ε for filtration parameter ε

The witness complex is sparser than the full Čech complex while preserving the same topological features at most scales.

### Persistent Homology (via Ripser)

Persistent homology tracks how topological features (connected components, loops, voids) appear and disappear as the filtration parameter ε increases:

- **β₀ (connected components):** Birth at ε=0 (each point), death when two clusters merge. High β₀ persistence indicates geographically isolated supply clusters.
- **β₁ (1-cycles / loops):** Birth when a loop forms, death when the loop is "filled in." High β₁ persistence indicates supply network redundancy (multiple routes between facilities).

**Feature extraction for site selection:**
- **Void radius:** The filtration value at which the last significant β₀ feature dies — the largest spatial gap in supply coverage.
- **Network resilience:** Fraction of β₁ features with persistence above a threshold — the degree of supply route redundancy.
- **Topological prominence:** For each POI node, its contribution to persistent features — identifies structurally significant facility locations.

### Landmark-Witness Mode vs. Dense Mode

| Mode | Complex | Memory | Time | Accuracy |
|---|---|---|---|---|
| `landmark_witness` | Witness complex over L=64 landmarks | O(L²) | Minutes | Good for macro-regions |
| `dense_legacy` | Vietoris-Rips complex | O(N²) | Hours | Exact; impractical for large regions |

---

## 4. Graph Attention Network v2 (GATv2)

### Problem

We need to assign a financial suitability score to each node in the road network. This score should reflect:
- Proximity to multiple feedstock sources
- Network centrality (can be reached from many directions)
- Thermodynamic compatibility with nearby feedstocks
- Business context (sector mix, competition density)

These factors involve complex interactions between a node and its graph neighborhood — exactly what Graph Neural Networks are designed for.

### Why GATv2 over GCN or GAT v1?

**GCN (Graph Convolutional Network):** Uses the normalized adjacency matrix for message passing. Aggregation weights are static and computed only from graph structure, not node features. Cannot differentiate between equally-connected neighbors with different financial profiles.

**GAT v1 (Brody et al., 2021):** Computes attention weights as a function of node features, but uses an additive attention mechanism that is computationally limited in expressiveness.

**GATv2:** Computes dynamic attention weights conditioned on both source and target node features simultaneously, using a learnable linear combination before the non-linearity. More expressive than GAT v1 for heterogeneous node feature spaces.

```
GATv2 attention for edge (i, j):
e_ij = a^T · LeakyReLU(W[h_i || h_j])   (GATv2 — dynamic)
versus
e_ij = a^T · LeakyReLU(W_1 h_i + W_2 h_j)  (GAT v1 — static)
```

The dynamic formulation allows GATv2 to learn different attention patterns for different pairs of node types (hub vs. satellite, carbon-rich vs. nitrogen-rich).

### Feature Engineering

**Node features (per facility candidate):**

| Feature | Computation | Rationale |
|---|---|---|
| Betweenness centrality | Standard network metric | High-betweenness nodes are on many optimal routes |
| Closeness centrality | Standard network metric | Centrally located nodes minimize average collection distance |
| PageRank | Standard network metric | Captures importance in directed road flow |
| Feedstock proximity score | Inverse-distance weighted sum by tier | Quantifies accessible feedstock supply |
| Carbon richness | NACE sector → C:N ratio mapping | POME/food waste compatibility |
| Nitrogen richness | NACE sector → C:N ratio mapping | Poultry/manure compatibility |
| Sector encoding | One-hot over 12 NACE sectors | Facility type context |
| SiteScout confidence | Candidate confidence score if present | Discovery quality signal |
| Temporal decay | Exponential decay by facility age | Recency preference for active suppliers |

### Current Model Status

The model runs in **inference mode** with pre-trained weights derived from synthetic scenarios. There is no production fine-tuning pipeline yet. The current weights were trained on the Country A reference market and generalize reasonably to other tropical/subtropical regions with similar sector mixes.

Future work: fine-tune per-geography using RLAIF feedback signals from tribunal verdicts and field verification outcomes.

---

## 5. ALNS (Adaptive Large Neighborhood Search)

### Why ALNS for facility selection?

Facility selection is a variant of the **Capacitated Facility Location Problem** (CFLP) — NP-hard for arbitrary instances. Exact solvers (integer programming) are impractical for regional-scale instances with hundreds of candidate facilities.

ALNS is a mature metaheuristic designed for this class of problems. It:
- Systematically explores the solution space through destroy/repair operators
- Adapts operator selection probabilities based on historical performance (the "Adaptive" part)
- Uses Simulated Annealing acceptance to escape local optima

### Destroy Operators

| Operator | Strategy | Use case |
|---|---|---|
| Random removal | Remove k random satellites | Exploration |
| Worst removal | Remove satellites with highest per-unit cost | Exploitation |
| Route removal | Remove all satellites on worst collection route | Route consolidation |
| Shaw removal | Remove satellites similar to a reference satellite | Spatial concentration |

### Repair Operators

| Operator | Strategy | Use case |
|---|---|---|
| Greedy insertion | Insert best-cost satellite at each step | Exploitation |
| Random insertion | Insert random eligible satellite | Exploration |
| Regret insertion | Insert facility with highest regret cost | Anticipatory |

### Adaptive Weight Update

After each iteration, operator weights are updated based on whether the operator:
- Found a new global best solution (weight boost: ×3)
- Improved the current solution (weight boost: ×2)
- Was accepted (weight neutral: ×1)
- Was rejected (weight decay: ×0.8)

This adaptation causes the algorithm to progressively favor operators that work well for the current problem instance.

### Simulated Annealing Acceptance

The algorithm accepts worse solutions with probability:
```
P(accept) = exp(-(cost_new - cost_current) / T)
```
where T is the temperature, which decreases linearly over iterations. This allows the algorithm to escape local optima in early iterations and converge to good solutions in late iterations.

---

## 6. Thermodynamic Co-Digestion Simulation

### ThermoOracle

The `ThermoOracle` in `src/business_case/thermo_oracle.py` simulates anaerobic co-digestion of blended feedstocks to determine:

1. **Carbon:Nitrogen (C:N) ratio:** Optimal range is 20–30:1. Below 20: ammonia inhibition risk. Above 30: reduced biological activity.

2. **Haldane inhibition check:** High ammonium concentrations (> 3 g/L) trigger substrate inhibition. The Haldane model predicts specific growth rate reduction.

3. **Methane yield:** Estimated from feedstock volatile solid (VS) content and biochemical methane potential (BMP) values per feedstock category.

4. **Volatile solid balance:** Adjusts for hydraulic retention time and organic loading rate.

### Feedstock Categories and Properties

| Category | C:N ratio | BMP (Nm³ CH₄/kg VS) | Notes |
|---|---|---|---|
| POME (palm oil mill effluent) | 20–25 | 0.35–0.45 | Carbon-rich; excellent biomethane yield |
| Poultry manure | 5–10 | 0.25–0.35 | Nitrogen-rich; ammonia inhibition risk alone |
| Food waste | 15–25 | 0.35–0.55 | Variable; highest yield potential |
| Municipal sludge | 10–15 | 0.20–0.30 | Consistent; low yield |
| Agricultural residue | 30–50 | 0.15–0.25 | Carbon-rich; dilution agent |

POME + poultry co-digestion is the reference co-digestion pattern for the Region A-Country C scenario, providing complementary C:N ratios.

### Carbon Intensity (CI) Score

The CI score (gCO₂e/MJ of biomethane) is computed following a simplified LCA methodology:

```
CI = CI_feedstock + CI_transport + CI_processing - CI_displacement

where:
  CI_feedstock: Emissions from feedstock decomposition (avoided methane credit)
  CI_transport: Collection route distance × emission factor
  CI_processing: Plant energy consumption × grid emission factor
  CI_displacement: Fossil fuel displacement credit
```

Marketability bands:
- **Premium (CI < 0):** Net negative carbon intensity; maximum carbon credit value
- **Low-carbon (0 ≤ CI < 28):** Below California LCFS threshold; strong market access
- **Standard (28 ≤ CI < 50):** Below EU renewable gas targets
- **Non-compliant (CI ≥ 50):** Limited market access; review feasibility

---

## References

- [Pipeline Stages Deep Dive](pipeline-stages.md)
- [Module Map](../architecture/module-map.md)
- [System Diagrams](../architecture/system-diagram.md)
- For ALNS theory: Ropke & Pisinger (2006), "An Adaptive Large Neighborhood Search Heuristic for the Pickup and Delivery Problem with Time Windows"
- For GATv2: Brody et al. (2021), "How Attentive are Graph Attention Networks?"
- For TDA: Edelsbrunner & Harer (2010), "Computational Topology: An Introduction"

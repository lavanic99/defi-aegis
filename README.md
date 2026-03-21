<div align="center">

# :shield: DeFi Aegis

### Autonomous Aave Risk Policy Agent

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-Dashboard-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com)
[![Venice AI](https://img.shields.io/badge/Venice_AI-Private_Inference-8B5CF6?style=for-the-badge)](https://venice.ai)
[![Aave](https://img.shields.io/badge/Aave_V3-4_Networks-2EBAC6?style=for-the-badge&logo=aave&logoColor=white)](https://aave.com)

**An autonomous agent that continuously monitors Aave V3 markets, detects risk anomalies, and generates governance-ready parameter change proposals — complete with executable calldata verified on mainnet via Tenderly simulation.**

[:globe_with_meridians: Live Demo](http://204.168.168.79:8080) · [:trophy: The Synthesis Hackathon](https://synthesis.devfolio.co)

</div>

---

## :dart: What It Does

DeFi Aegis is a fully autonomous risk policy agent for Aave V3. It operates on a continuous 12-hour cycle, monitoring **4 networks**, analyzing **42+ markets** and **3,000+ at-risk positions** to produce actionable governance proposals.

**The agent:**
- :mag: **Monitors** real-time market parameters across Ethereum Core, Ethereum Prime (Lido), Base, and Arbitrum
- :chart_with_upwards_trend: **Analyzes** per-market risk diagnostics: buffer ratios, cascade exposure, concentration (HHI), liquidation bonus margins, and bad debt stress
- :brain: **Reasons** over sensitive DeFi data using Venice AI private inference — risk models and data never leave the agent
- :page_facing_up: **Generates** complete Aave Improvement Proposals (AIPs) with quantitative rationale, parameter change tables, and executable Solidity calldata
- :white_check_mark: **Verifies** every proposal by simulating calldata on mainnet forks via Tenderly, providing shareable proof links
- :bar_chart: **Visualizes** risk metrics through a professional dashboard with real-time charts

---

## :building_construction: Architecture

DeFi Aegis runs a **6-phase agent loop** inspired by institutional risk management:

```
                        :arrows_counterclockwise: 12h Automated Cycle
    +------------------------------------------------------------------+
    |                                                                  |
    v                                                                  |
+----------+    +---------+    +--------+    +---------+    +--------+ |  +----------+
| OBSERVE  |--->| ASSESS  |--->| DECIDE |--->| PROPOSE |--->| VERIFY |-+->| EVALUATE |
+----------+    +---------+    +--------+    +---------+    +--------+    +----------+
     |               |              |              |              |             |
 Fetch markets   Compute       Rule-based     Venice AI      Tenderly      Supersede
 & positions    diagnostics    decisions     synthesis      simulation    old proposals
     |               |              |              |              |             |
 Sphere API     Buffer ratio    IPS scoring   AIP document   Mainnet fork   Track
 CoinGecko     Cascade curve   Severity       Calldata gen   State diffs    history
 Positions     Concentration   Thresholds     Rationale      Proof URLs
               LB margin
               Bad debt stress
```

### Phase Details

| Phase | Description | Data Sources |
|-------|-------------|-------------|
| **OBSERVE** | Fetches on-chain market parameters, at-risk positions, 30-day volatility, and slippage curves | Sphere/Block Analitica API, CoinGecko API, Sphere Slippage API |
| **ASSESS** | Computes per-market diagnostics: buffer ratio (LT headroom in vol moves), cascade analysis (cumulative borrow at risk per price drop), concentration HHI, LB margin vs real slippage, bad debt under stress | Internal risk models |
| **DECIDE** | Rule-based decision engine evaluates diagnostics against thresholds, assigns severity and IPS (Impact-Priority Score) | Configurable policy rules |
| **PROPOSE** | Venice AI (llama-3.3-70b) synthesizes top decisions into governance-ready proposals with quantitative rationale, tradeoff analysis, and expected benefit | Venice AI private inference |
| **VERIFY** | Generates Solidity calldata for each parameter change, simulates on Tenderly mainnet forks, captures execution traces and state diffs | Tenderly Simulation API |
| **EVALUATE** | Supersedes previous proposals for the same market, maintains proposal history, updates dashboard | Internal state management |

---

## :sparkles: Key Features

- :lock: **Venice AI Private Inference** — Risk data and reasoning stay private; only the final governance proposal is public
- :jigsaw: **Pluggable Risk Model Architecture** — Private models in `models/` (gitignored), public reference stubs in `models_example/`
- :chart_with_downwards_trend: **Real-Time Volatility** — 30-day rolling volatility from CoinGecko for accurate buffer calculations
- :ocean: **Slippage Curves** — Real DEX/CEX slippage data from Sphere for liquidation bonus calibration
- :bar_chart: **Professional Dashboard** — Dark-themed UI with buffer gauges, cascade curves, health factor distributions, and concentration charts
- :page_with_curl: **AIP Document Generation** — Complete Aave Improvement Proposals with executable calldata and markdown formatting
- :test_tube: **Tenderly Fork Simulation** — Every proposal is verified on a mainnet fork with shareable proof URLs showing execution traces and state diffs
- :alarm_clock: **12h Automated Cycle** — Runs autonomously via systemd timer, continuously adapting to market conditions
- :globe_with_meridians: **Multi-Network Coverage** — Ethereum Core, Ethereum Prime (Lido), Base, and Arbitrum

---

## :trophy: Hackathon Tracks

| Track | Why DeFi Aegis Qualifies |
|-------|---------------------------|
| **Venice AI — Private Agents, Trusted Actions** | Private inference for reasoning over sensitive DeFi risk data. Risk models and position data never leave the agent — only governance proposals are public. |
| **Protocol Labs — Let the Agent Cook** | Fully autonomous agent that observes, reasons, and acts without human intervention. Produces verifiable on-chain actions (calldata) with Tenderly simulation proofs. |
| **Lido — Vault Position Monitor + Alert Agent** | Monitors wstETH positions across Ethereum Prime (Lido instance), detects risk anomalies in Lido-collateralized markets, and proposes parameter changes to protect against bad debt. |
| **Synthesis Open Track** | Community-funded open track. DeFi Aegis demonstrates a novel approach to autonomous DeFi risk management combining private AI reasoning, real-time market monitoring, and verifiable governance proposals. |
---

## :wrench: Tech Stack

| Component | Technology |
|-----------|------------|
| **Backend** | Python, Flask |
| **Database** | SQLite (WAL mode) |
| **Charts** | matplotlib, numpy |
| **LLM** | Venice AI (llama-3.3-70b) — private inference |
| **LLM Fallback** | Groq (llama-3.3-70b-versatile) |
| **Simulation** | Tenderly Simulation API |
| **Volatility** | CoinGecko Pro API |
| **Market Data** | Sphere / Block Analitica API |
| **Deployment** | systemd service + timer |

---

## :rocket: Getting Started

### Prerequisites

- Python 3.10+
- API keys for: Venice AI, Tenderly, CoinGecko

### Installation

```bash
# Clone the repository
git clone https://github.com/lavanic99/defi-aegis.git
cd defi-aegis

# Copy environment template and fill in your API keys
cp .env.example .env
# Edit .env with your API keys

# Install dependencies
pip install -r requirements.txt

# Initialize database and run the dashboard
python app.py
```

The dashboard will be available at `http://localhost:8080`.

### Running the Agent

```bash
# Run a single agent cycle (Observe -> Assess -> Decide -> Propose -> Verify -> Evaluate)
python agent.py
```

### Configuration

Edit `config.py` to adjust:
- **Networks**: Which Aave V3 deployments to monitor
- **Thresholds**: Buffer ratio minimums, concentration limits, cascade risk levels
- **Scan settings**: Health factor cutoff, minimum position size

### Custom Risk Models

DeFi Aegis uses a pluggable model architecture:

```
models/               <-- YOUR private models (gitignored, never committed)
  diagnostics.py      <-- Buffer ratio, cascade, bad debt formulas
  decision_engine.py  <-- Rules, thresholds, IPS scoring
  proposal_engine.py  <-- LLM prompts, bad debt impact model
  volatility.py       <-- Volatility data source & computation
  slippage.py         <-- Slippage data source & interpolation

models_example/       <-- PUBLIC reference stubs (committed)
  diagnostics.py      <-- Basic formulas for reference
  decision_engine.py  <-- Example rules
  proposal_engine.py  <-- Example LLM prompts
  volatility.py       <-- Static fallback values
  slippage.py         <-- Tier-based estimates
```

To use your own risk models, create files in `models/` matching the interface defined in `models_example/`. The agent automatically loads private models when present, falling back to example stubs otherwise.

---

## :globe_with_meridians: Live Demo

**Dashboard**: [http://204.168.168.79:8080](http://204.168.168.79:8080)

The live instance monitors Aave V3 across all 4 networks on a 12-hour cycle, with the latest proposals and risk charts available on the dashboard.

---

## :file_folder: Project Structure

```
defi-aegis/
+-- agent.py              # Agent orchestrator (6-phase loop)
+-- app.py                # Flask dashboard & API
+-- config.py             # Configuration & thresholds
+-- db.py                 # SQLite database setup
+-- api.py                # Sphere API client (paginated)
+-- scanner.py            # Position scanner & asset classification
+-- market_analyzer.py    # Market parameter fetcher
+-- chart_engine.py       # matplotlib chart generation
+-- llm_client.py         # Venice AI / Groq unified LLM client
+-- aip_generator.py      # AIP document & calldata generator
+-- fork_simulator.py     # Tenderly fork simulation & verification
+-- model_loader.py       # Pluggable risk model loader
+-- volatility.py         # Volatility model proxy
+-- slippage.py           # Slippage model proxy
+-- diagnostics.py        # Diagnostics model proxy
+-- decision_engine.py    # Decision engine proxy
+-- proposal_engine.py    # Proposal engine proxy
+-- models_example/       # Public reference model stubs
+-- models/               # Private risk models (gitignored)
+-- static/               # Dashboard assets, generated charts & AIPs
+-- .env.example          # Environment variable template
```

---

## :scroll: License

This project was built for [The Synthesis Hackathon](https://synthesis.devfolio.co).

---

<div align="center">

**Built with :purple_heart: by the DeFi Aegis team**

*Autonomous risk management for decentralized finance*

</div>

# MLAppTest
### A Cool Backend ML Application

A FastAPI-based orchestrator that processes member transactions through a multi-stage pipeline of history fetching, ML-driven feature engineering, and offer assignment.

---

## Core Capabilities

* **Graceful Degradation:** The system "fails fast" and "fails soft." If downstream ML or Member services are unreachable or taking a lot of time or circuit breakers are open, it quickly returns a `DEGRADED` status and a `DEFAULT_OFFER` rather than a `500` error.
* **Async Performance:** Utilizes `asyncio.to_thread` with a custom `ThreadPoolExecutor` (32 workers) to offload CPU-intensive NumPy feature engineering, ensuring the main event loop remains responsive.
* **Read-After-Write Consistency:** Implements a **Pending Tracker** in Redis to cache transactions currently in flight, merging them with persistent history to ensure ML models see the most recent data.
* **Idempotency:** Redis-backed keys prevent duplicate processing of identical transaction timestamps for the same member.

---

## Reliability Stack

| Component | Technology | Purpose |
| :--- | :--- | :--- |
| **Circuit Breakers** | Custom `CircuitState` logic | Stops "thundering herds" to failing downstream services. |
| **Concurrency Limiter** | Redis-backed / Semaphores | Restricts simultaneous outgoing requests to protect service health. |
| **DLQ** | Redis List | Captures failed ML payloads for future retry or backtesting. |
| **Audit Tools** | `analyze_performance.py` | Real-time health checks on latency P95s and breaker states. |



---

## Performance Audit 

### Load Test Analysis 
| Intensity (Sleep range) | Success Rate | Processing Time | Verdict |
| :--- | :--- | :--- | :--- |
| **0.1s - 1.0s (Stable)** | 99% | ~40 mins | Production Ready |
| **0.3s - 0.7s (Heavy)** | 98% | ~35 mins | Stable |
| **0.001s (Extreme)** | 25% | ~3 mins | Breaker Triggered |

### Chaos Test Analysis
Under **74 RPS** with 10% partial data and 5% massive (500KB) payloads, the system maintained:
* **Total Requests:** 30,000
* **Concurrent Users:** 50
* **Median Latency:** 30ms
* **Success Rate:** 100% (All errors handled via 422 or Degraded Offer)
* **SLA Protection:** Integrated `check_sla.py` ensures pipeline P95 stays within limits before deploy.



---

## Quick Start

### 1. Infrastructure (Redis)
The system requires Redis for idempotency, the pending tracker, and metrics.

```bash
# Using Docker (recommended)
docker run -d --name transaction-redis -p 6379:6379 redis:alpine
```

### 2. External Services
Start the downstream services (Member Data, Prediction, and Offer Services) so the orchestrator has targets to call.

```bash
# Start the external servers
# Change the ports where applicable
python services/mock_member_service.py --port 8083
python services/mock_prediction_service.py --port 8084
python services/mock_offer_service.py --port 8085
```

### 3. The Orchestrator
Install dependencies and launch the main FastAPI application.

```bash
pip install -r requirements.txt
uvicorn solution.app.main:app --host 0.0.0.0 --port 8080
```

### 4. Automated Testing
Run the suite to catch logic errors, race conditions, and integration issues.

```bash
pytest tests/
```

**Unit Tests:** Validates the FeatureEngine math and data cleaning.

**Integration Tests:** Checks Redis idempotency and "Read-After-Write" consistency.

**E2E Tests:** Confirms the orchestrator talks to all services and persists data correctly.




### 5. Verification
Run the streamer load test, locust chaos test, performance audit and SLA check to confirm the environment is healthy.

```bash
# Run Load Test
python stream/csv_streamer.py

# Run Chaos Load
locust -f tests/load/chaos_load.py --headless -u 50 -r 5 --run-time 2m

# Check if the pipeline meets the <100ms P95 SLA
python scripts/check_sla.py

# View live reliability counters and breaker states
python scripts/analyze_performance.py
```













# MLAppTest
A ML Application
Cool Backend ML Application
A FastAPI-based orchestrator that processes member transactions through a multi-stage pipeline of history fetching, ML-driven feature engineering, and offer assignment.

Core Capabilities
Graceful Degradation: The system "fails soft." If downstream ML or Member services are unreachable or circuit breakers are open, it returns a DEGRADED status and a DEFAULT_OFFER rather than a 500 error.

Async Performance: Utilizes asyncio.to_thread with a custom ThreadPoolExecutor (32 workers) to offload CPU-intensive NumPy feature engineering, ensuring the main event loop remains responsive.

Read-After-Write Consistency: Implements a Pending Tracker in Redis to cache transactions currently in flight, merging them with persistent history to ensure ML models see the most recent data.

Idempotency: Redis-backed keys prevent duplicate processing of identical transaction timestamps for the same member.

Reliability Stack

Component,Technology,Purpose
Circuit Breakers,Custom CircuitState logic,"Stops ""thundering herds"" to failing downstream services."
Concurrency Limiter,Redis-backed/Semaphores,Restricts simultaneous outgoing requests to protect service health.
DLQ,Redis List,Captures failed ML payloads for future retry or backtesting.
Audit Tools,analyze_performance.py,Real-time health checks on latency P95s and breaker states.



Performance Audit 

Load Test Analysis 
Intensity (Sleep range)           Success Rate       Processing Time     Verdict 
0.1s - 1.0s (Stable)  99%   ~40 mins   Production Ready 
0.3s - 0.7s (Heavy)   98%   ~35 mins   Stable 
0.001s (Extreme)   25%   ~3 mins   Breaker Triggered 

Chaos Test Analysis
Under 74 RPS with 10% partial data and 5% massive (500KB) payloads, the system maintained:
Number of Requests: 30000
Users: 50
Median Latency: 30ms.
Success Rate: 100% (All errors handled via 422 or Degraded Offer).
SLA Protection: Integrated check_sla.py ensures pipeline P95 stays within limits before deploy.


Quick Start

1. Infrastructure (Redis)
The system requires Redis for idempotency, the pending tracker, and metrics.

Bash
# Using Docker (recommended)
docker run -d --name transaction-redis -p 6379:6379 redis:alpine


2. External Services
Start the downstream services (Member Data, Prediction, and Offer Services) so the orchestrator has targets to call.

Bash
# Start the external servers
# Change the ports where applicable
python services/mock_member_service.py --port 8083
python services/mock_prediction_service.py --port 8084
python services/mock_offer_service.py --port 8085


3. The Orchestrator
Install dependencies and launch the main FastAPI application.

Bash
pip install -r requirements.txt
uvicorn solution.app.main:app --host 0.0.0.0 --port 8080

4. Automated Testing
Run the suite to catch logic errors, race conditions, and integration issues.

Bash
pytest tests/


Unit Tests: Validates the FeatureEngine math and data cleaning.

Integration Tests: Checks Redis idempotency and "Read-After-Write" consistency.

E2E Tests: Confirms the orchestrator talks to all services and persists data correctly.






6. Verification
Run the streamer load test, locust chaos test, performance audit and SLA check to confirm the environment is healthy.

Bash
# Run Load Test
python stream/csv_streamer.py

# Run Chaos Load
locust -f tests/load/chaos_load.py --headless -u 50 -r 5 --run-time 2m

# Check if the pipeline meets the <100ms P95 SLA
python scripts/check_sla.py

# View live reliability counters and breaker states
python scripts/analyze_performance.py


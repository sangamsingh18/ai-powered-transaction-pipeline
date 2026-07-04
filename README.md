<div align="center">

# 🚀 AI-Powered Transaction Processing Pipeline

[![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-316192?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Redis](https://img.shields.io/badge/redis-%23DD0031.svg?style=for-the-badge&logo=redis&logoColor=white)](https://redis.io/)
[![Celery](https://img.shields.io/badge/celery-%2337814A.svg?style=for-the-badge&logo=celery&logoColor=white)](https://docs.celeryq.dev/)
[![Docker](https://img.shields.io/badge/docker-%230db7ed.svg?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)
[![Groq API](https://img.shields.io/badge/Groq-f55036?style=for-the-badge&logo=groq&logoColor=white)](https://groq.com/)

*An enterprise-grade, asynchronous financial data processing engine built to ingest, clean, analyze, and summarize messy transaction data using Groq's LLaMA 3.3 70B.*

</div>

---

## 1. 📖 Project Overview

Financial transaction data is often messy, inconsistent, and difficult to analyze at scale. This project solves that problem by providing a robust, asynchronous pipeline that ingests raw CSV transaction data, cleans and normalizes it, detects statistical anomalies, and leverages LLMs (Groq LLaMA 3) to categorize expenses and generate comprehensive financial narratives.

The objective is to build a fault-tolerant, scalable backend system that handles long-running data processing tasks without blocking client requests, utilizing an event-driven architecture with background workers and a message broker.

## 2. ✨ Features

- **Asynchronous CSV Upload (`POST /jobs/upload`)**: Instantly accepts large files and returns a tracking ID while processing happens in the background.
- **Background Processing (Celery & Redis)**: Offloads heavy computation and LLM network calls to distributed workers to keep the API responsive.
- **Robust Data Cleaning**: Automatically handles missing values, malformed data, and inconsistent formatting.
- **Duplicate Removal**: Identifies and deduplicates transactions based on ID and content hashes.
- **Date Normalization**: Parses various date formats into a standard ISO format.
- **Currency Formatting**: Strips symbols ($, ₹, etc.) and normalizes monetary values into standard numerical types.
- **Missing Category Handling**: intelligently flags and handles unclassified data before sending to the LLM.
- **Anomaly Detection**: Flags suspicious transactions (e.g., amounts > 3x median, currency mismatches).
- **Groq Batch Categorization**: Uses LLMs to dynamically assign categories to transactions in optimized batches.
- **Groq Narrative Summary**: Generates a human-readable financial summary and risk assessment for the entire dataset.
- **Persistent Storage (PostgreSQL)**: Safely stores jobs, parsed transactions, and generated summaries using SQLAlchemy.
- **Real-time Status Polling**: Allows clients to check job progress (`pending`, `processing`, `completed`, `failed`).
- **Result Retrieval**: Fetches structured output (JSON) for categorized transactions, anomalies, and insights.

## 3. 🛠️ Tech Stack

| Component | Technology | Purpose |
| :--- | :--- | :--- |
| **Framework** | FastAPI | High-performance, async-first Python web framework for building APIs. |
| **Database** | PostgreSQL 16 | Relational database for ACID-compliant storage of jobs and transactions. |
| **ORM & Migrations** | SQLAlchemy & Alembic | Database interactions, schema management, and version control. |
| **Task Queue** | Celery | Distributed task queue for running background jobs asynchronously. |
| **Message Broker** | Redis 7 | In-memory data store acting as the message broker for Celery. |
| **Containerization** | Docker & Compose | Ensures consistent environments across dev, staging, and production. |
| **AI Integration** | Groq API (LLaMA 3) | Advanced LLM for intelligent categorization and narrative generation. |
| **Data Processing** | Pandas | High-performance data manipulation, cleaning, and statistical analysis. |

## 4. 🏛️ High-Level Architecture

### Mermaid Diagram

```mermaid
graph TD
    Client[Client/Frontend] -->|1. POST /jobs/upload| API[FastAPI Server]
    Client -->|2. GET /jobs/status| API
    
    API -->|Validates & Saves Job State| DB[(PostgreSQL)]
    API -->|Enqueues Task| Redis[(Redis Broker)]
    
    Redis -->|Consumes Task| Worker[Celery Worker]
    
    Worker -->|1. Cleans & Dedups| Pandas[Pandas Engine]
    Worker -->|2. Detects Anomalies| Stats[Anomaly Detector]
    Worker -->|3. Categorizes Batch| Groq[Groq API]
    Worker -->|4. Generates Summary| Groq
    
    Worker -->|Updates Job & Txns| DB
```

### ASCII Architecture Diagram

```text
    [ Client ]
        │
        │ (1) POST /jobs/upload
        ▼
   [ FastAPI ] ───(2) Save Job State ───▶ [ PostgreSQL Job Table ]
        │
        │ (3) Enqueue Task
        ▼
   [ Redis Queue ]
        │
        │ (4) Consume Task
        ▼
 [ Celery Worker ]
        │
        ├─▶ [ Data Cleaning & Normalization ]
        │
        ├─▶ [ Anomaly Detection ]
        │
        ├─▶ [ Groq API (Batch Categorization & Summary) ]
        │
        └─(5) Save Results ───▶ [ PostgreSQL ]
                                     ▲
                                     │ (6) Fetch Results
    [ Client ] ◀── GET /jobs/{id} ───┴
```

## 5. 🔄 Request Lifecycle

1. **`POST /jobs/upload`**: The client uploads a CSV file.
2. **Validation**: FastAPI validates the request payload and file format.
3. **Database Insertion**: A new `Job` record is created in PostgreSQL with `status='pending'`.
4. **Queueing**: FastAPI pushes a message to the Redis queue containing the `job_id` and file path, then immediately returns a `202 Accepted` to the client.
5. **Consumption**: A Celery worker picks up the message from Redis and updates the job status to `processing`.
6. **Data Cleaning**: The worker uses Pandas to drop duplicates, normalize dates, and format currencies.
7. **Anomaly Detection**: The worker scans the cleaned data for statistical outliers (e.g., spending spikes).
8. **LLM Processing (Groq API)**: 
    - The worker batches uncategorized transactions and sends them to Groq for categorization.
    - A secondary call generates a risk narrative based on the entire dataset.
9. **Persistence**: Categorized transactions, anomalies, and the summary are saved to PostgreSQL.
10. **Completion**: The worker updates the job status to `completed`.
11. **`GET /jobs/{id}/results`**: The client polls the API and retrieves the final, structured JSON data.

## 6. 📁 Folder Structure

```text
alemeno_sangam/
├── alembic/                 # Database migration scripts (version control for DB schema)
├── app/
│   ├── api/                 # API layer (FastAPI routers and dependencies)
│   ├── core/                # Core configurations, exceptions, and logging setup
│   ├── models/              # SQLAlchemy ORM definitions (Database tables)
│   ├── repositories/        # Data access layer (abstracts DB queries away from business logic)
│   ├── schemas/             # Pydantic models (Request/Response validation and serialization)
│   ├── services/            # Business logic (Cleaning, Groq integration, Anomaly detection)
│   ├── tasks/               # Celery background tasks (Orchestrates the async pipeline)
│   ├── celery_app.py        # Celery initialization and configuration
│   ├── config.py            # Environment variable management via Pydantic Settings
│   └── main.py              # FastAPI application entry point
├── frontend/                # Simple HTML/JS client for manual testing
├── tests/                   # Pytest suite (Unit and Integration tests)
├── docker-compose.yml       # Multi-container orchestration (API, Worker, DB, Redis, Migrations)
├── Dockerfile               # Container definition for the Python environment
└── requirements.txt         # Python dependencies
```

## 7. 🗄️ Database Design

### `Job` Table
Tracks the lifecycle of an uploaded file.
- `id` (UUID): Primary key.
- `filename` (String): Original name of the uploaded CSV.
- `status` (Enum): `pending`, `processing`, `completed`, `failed`.
- `created_at` / `updated_at` (DateTime): Audit timestamps.

### `Transaction` Table
Stores individual, cleaned transactions.
- `id` (UUID): Primary Key.
- `job_id` (UUID): Foreign key linking to the `Job` table.
- `txn_id` (String): Original transaction ID from CSV (if available).
- `date` (Date): Normalized transaction date.
- `merchant` (String): Cleaned merchant name.
- `amount` (Float): Normalized numerical amount.
- `currency` (String): ISO currency code (e.g., INR, USD).
- `status` (String): Transaction status (e.g., success, failed).
- `category` (String): LLM-assigned or pre-existing category.
- `notes` (String): Additional context.
- `is_anomaly` (Boolean): Flag indicating if the transaction triggered anomaly rules.
- `anomaly_reason` (String): Explanation if flagged.

### `JobSummary` Table
Stores the aggregate insights generated by Groq.
- `id` (UUID): Primary Key.
- `job_id` (UUID, Unique): Foreign key to `Job` (1-to-1 relationship).
- `total_spend_inr` / `usd` (Float): Calculated aggregates.
- `anomaly_count` (Integer): Total anomalies detected.
- `risk_level` (String): Assessed risk level (e.g., low, medium, high).
- `narrative` (Text): The paragraph summary written by the LLM.

**Relationships**:
- A `Job` has **many** `Transactions` (1:N).
- A `Job` has **one** `JobSummary` (1:1).

## 8. 🌐 API Endpoints

| Method | Endpoint | Purpose | Request | Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/jobs/upload` | Upload CSV for background processing. | `multipart/form-data` (CSV file) | `202 Accepted` (Returns `job_id` & status) |
| `GET`  | `/jobs` | List all processed jobs with pagination. | Query params: `status`, `limit`, `offset` | `200 OK` (List of jobs) |
| `GET`  | `/jobs/{id}/status` | Poll the current status of a specific job. | Path param: `id` | `200 OK` (Status & basic summary) |
| `GET`  | `/jobs/{id}/results` | Fetch the full cleaned data and AI insights. | Path param: `id` | `200 OK` (Transactions, summary, anomalies) |

## 9. ⚙️ Processing Pipeline

1. **Data Cleaning**: Strips whitespace, removes null bytes, and standardizes column names.
2. **Duplicate Removal**: Hashes rows based on key attributes to drop exact duplicates before processing.
3. **Normalization**: 
   - Dates are parsed using `dateutil` to handle mixed formats.
   - Currency strings (e.g., "$50.00") are regex-parsed into pure floats.
4. **Anomaly Detection**: 
   - Calculates the median spend per account.
   - Flags transactions > 3x the median.
   - Flags suspicious cross-border transactions (e.g., domestic merchants charging foreign currency).
5. **Groq Categorization**: 
   - Uncategorized rows are batched into chunks (e.g., 20 rows per API call).
   - Groq receives a structured prompt and returns an array of JSON objects mapping `txn_id` to `category`.
6. **Groq Summary**: 
   - The aggregated dataset (totals, anomalies, top categories) is passed to Groq to generate a human-readable narrative and risk score.
7. **Database Storage**: Results are bulk-inserted into PostgreSQL to optimize write speeds.
8. **Retry Logic**: Network calls to Groq use exponential backoff via Celery's `autoretry_for` to handle rate limits.

## 10. 🧠 Why These Technologies?

- **FastAPI**: Chosen over Django/Flask because of its native `asyncio` support, auto-generated OpenAPI docs, and unmatched throughput for I/O-bound tasks.
- **PostgreSQL**: The gold standard for ACID compliance and relational integrity, essential for financial data.
- **Redis & Celery**: Python's most robust distributed task ecosystem. Redis is blazing fast for message brokering, while Celery handles retries, delays, and worker scaling out-of-the-box.
- **SQLAlchemy & Alembic**: Provides a secure ORM layer (preventing SQL injection) and tracks database schema evolution.
- **Docker**: Eliminates "it works on my machine" issues and simplifies CI/CD.
- **Groq (LLaMA 3.3 70B)**: Offers lightning-fast inference for JSON generation, perfect for batch processing data instantly.

## 11. 🛡️ Error Handling

- **Validation Errors**: FastAPI automatically returns `422 Unprocessable Entity` for malformed requests (handled by Pydantic).
- **Worker Failures**: If Celery crashes mid-job, the job remains in a `processing` state. Upon worker restart, incomplete tasks can be requeued, or marked as `failed` by a monitor.
- **LLM Rate Limits / Failures**: Handled via exponential backoff. If the LLM ultimately fails, the pipeline safely falls back to marking rows as "Uncategorised", saving the job without crashing the entire batch.
- **API Responses**: Standardized JSON error formats for `400 Bad Request`, `404 Not Found`, and `500 Internal Server Error`.

## 12. 📈 Scalability

### Current Limitations
Currently, the setup runs on a single node (Docker Compose) with a single Postgres instance, 1 Redis broker, 1 API node, and 1 Celery worker (concurrency=2). This handles moderate loads but will bottleneck on CPU and Database I/O under extreme traffic.

### Scaling to 100x Traffic
To achieve true enterprise scale:
- **Load Balancer (Nginx / AWS ALB)**: Distribute incoming traffic across multiple FastAPI containers.
- **Horizontal API Scaling**: Run FastAPI via Kubernetes (K8s) Deployments with auto-scaling (HPA) based on CPU utilization.
- **Multiple Celery Workers**: Spin up dozens of worker nodes tailored to specific queues (e.g., one queue for cleaning, a separate queue for LLM calls).
- **Redis Cluster / AWS ElastiCache**: Transition from a single Redis instance to a highly available cluster for the message broker.
- **Database Read Replicas**: Route `GET` requests to PostgreSQL read replicas to relieve pressure on the primary write database.
- **Connection Pooling**: Implement `PgBouncer` to prevent exhausting Postgres connections.
- **Object Storage (AWS S3)**: Instead of saving CSVs to a local Docker volume, upload them directly to S3 and pass the URL to the worker.
- **Caching**: Cache `/jobs/{id}/results` using Redis to instantly serve heavily requested reports.

## 13. 🔒 Security

- **API Validation**: Pydantic strictly validates all incoming data, ignoring unexpected fields.
- **SQL Injection Prevention**: SQLAlchemy ORM parameterizes all queries automatically.
- **Environment Variables**: Secrets (like `GROQ_API_KEY` and `POSTGRES_PASSWORD`) are injected at runtime via `.env` files and never committed to source control.
- **Docker Security**: Containers run as a non-root user (`appuser`).
- **File Upload Limits**: FastAPI restricts file sizes to prevent memory exhaustion and DDoS attacks.

## 14. 🔮 Future Improvements

- **WebSockets / Server-Sent Events (SSE)**: Push real-time job progress to the frontend instead of requiring the client to poll.
- **OAuth2 / JWT Authentication**: Secure endpoints so users can only view their own jobs.
- **Dead Letter Queues (DLQ)**: Route persistently failing Celery tasks to a DLQ for manual inspection.
- **Multi-Tenant Architecture**: Add `organization_id` to all tables to support B2B SaaS use cases.
- **Data Partitioning**: Partition the `Transaction` table by month/year to maintain query speed as the dataset grows into the billions of rows.

## 15. 🐳 Docker Setup

The `docker-compose.yml` orchestrates the entire stack:
1. `db`: PostgreSQL database with persistent volume mapping.
2. `redis`: In-memory broker.
3. `migrate`: A transient container that runs Alembic migrations (`alembic upgrade head`) and exits.
4. `api`: The FastAPI server, which waits for the database and migrations to complete before accepting traffic.
5. `worker`: The Celery instance, which consumes tasks and requires access to both the DB and Redis.

Start the environment with a single command:
```bash
docker compose up --build -d
```

# Competitive Intelligence System

A Python-based system for monitoring competitors' websites, tracking changes over time, and using AI to identify developments that could have business implications.

I built this project to explore how web crawling, data engineering and LLMs can work together to automate competitive research. Rather than simply collecting website content, the system keeps historical records, identifies what has changed, and turns relevant changes into structured intelligence that can be used for decision-making.

The application also generates weekly reports and can distribute them through Slack and Notion.

## What it does

The system follows a fairly straightforward process:

1. Crawls configured competitor websites and discovers relevant pages.
2. Extracts useful information from those pages.
3. Stores the extracted content and maintains historical snapshots.
4. Compares new content with previous snapshots to identify changes.
5. Filters and prepares relevant changes for AI analysis.
6. Uses an LLM to extract competitive findings and recommendations.
7. Saves the findings and generates weekly intelligence reports.
8. Publishes reports to Slack and Notion when those integrations are configured.

The goal is to make competitor monitoring more consistent and reduce the amount of manual research required.

## Features

### Website crawling and extraction

- Crawls competitor websites using configurable settings.
- Discovers pages through internal links and XML sitemaps.
- Checks sitemap locations declared in robots.txt and supports fallback sitemap paths.
- Extracts page titles, metadata, headings and relevant content.
- Respects robots.txt restrictions.
- Records crawl failures and discovery information.

### Historical tracking and change detection

Website content is not simply overwritten after every crawl.

The system stores historical snapshots so that changes can be examined over time.

It uses SHA-256 hashing to identify changes and classifies pages as:

- New
- Modified
- Unchanged
- Potentially removed

Potentially removed pages are handled carefully. A page is not considered removed simply because it could not be fetched. The system uses sitemap discovery completeness and previously observed URLs before identifying possible removals.

### AI intelligence engine

The intelligence engine analyses relevant website changes and extracts structured findings.

The current provider configuration is:

| Provider      | Role     | Model                     |
| ------------- | -------- | ------------------------- |
| Google Gemini | Primary  | `gemini-3.5-flash-lite` |
| Groq          | Fallback | `openai/gpt-oss-20b`    |

When the primary provider fails, the system can attempt analysis with Groq.

The AI analysis separates:

- What the source actually says.
- The evidence supporting the finding.
- The likely business implication.
- A recommended action.
- Confidence score.
- Priority level.

One important part of the implementation is evidence validation. The system checks whether the evidence returned by the model can be found in the source snapshot being analysed. Fabricated or unsupported evidence is rejected.

### Controlling LLM costs

I did not want the application sending entire websites to an LLM every time a crawl runs.

Several preprocessing steps happen before a model is called:

- Text normalisation.
- Duplicate paragraph removal.
- Content length checks.
- Relevance scoring.
- Input hashing.
- Duplicate content detection.

Only eligible, relevant content is sent for analysis. This helps reduce unnecessary API requests and makes the analysis process more efficient.

### Reporting and integrations

The reporting engine generates weekly Competitive Intelligence Briefs from findings already stored in the database.

Reports include:

- Executive summary.
- Intelligence overview.
- Key competitive developments.
- Competitor-by-competitor analysis.
- Strategic recommendations.
- Monitoring coverage and limitations.

Reports can be published to:

- Slack
- Notion

Each destination has its own delivery record. This means a successful Slack delivery does not prevent a failed Notion delivery from being retried independently.

The system also uses report keys and delivery tracking to avoid creating unnecessary duplicate reports or repeating successful deliveries during normal reruns. Ambiguous delivery outcomes are handled cautiously because an external service may have accepted a request even when the application did not receive a confirmation.

### Automation and execution history

The daily pipeline combines crawling, database persistence and intelligence analysis.

The weekly pipeline generates reports and handles their distribution.

Both can be launched from Python, and PowerShell scripts are provided for Windows Task Scheduler.

Execution history is stored locally and includes:

- Run ID.
- Job name.
- Start and finish timestamps.
- Duration.
- Execution status.
- Result summary or error.

Application logs and scheduler logs are also stored locally.

The system does not need to run continuously as a hosted service. It can be executed when needed or scheduled on a Windows machine.

## Technology stack

| Component           | Technology                                 |
| ------------------- | ------------------------------------------ |
| Language            | Python 3.14.6                              |
| API framework       | FastAPI                                    |
| Web crawling        | Requests, BeautifulSoup                    |
| Data validation     | Pydantic                                   |
| Database            | SQLite                                     |
| ORM                 | SQLAlchemy                                 |
| Database migrations | Alembic                                    |
| Primary LLM         | Google Gemini                              |
| Fallback LLM        | Groq                                       |
| Integrations        | Slack API, Notion API                      |
| Testing             | Pytest                                     |
| Automation          | Python, PowerShell, Windows Task Scheduler |

## Project structure

The application is organised into separate modules so that crawling, database operations, intelligence analysis, reporting and automation can be maintained independently.

```text
competitive-intelligence-system/
│
├── app/
│   ├── automation/
│   │   ├── logging_config.py
│   │   ├── execution_history.py
│   │   ├── run_daily.py
│   │   └── run_weekly.py
│   │
│   ├── crawler/
│   │
│   ├── database/
│   │
│   ├── intelligence/
│   │
│   ├── reporting/
│   │
│   └── main.py
│
├── config/
│   └── competitors.json
│
├── data/
│   └── competitive_intelligence.db
│
├── logs/
│
├── scripts/
│   ├── run_daily.ps1
│   └── run_weekly.ps1
│
├── tests/
│
├── alembic/
│
├── .env.example
├── .gitignore
├── alembic.ini
├── requirements.txt
└── README.md
```

## Getting started

The project is designed to run locally. The following instructions use Windows PowerShell.

### Requirements

- Python 3.14.6
- Git
- A Google Gemini API key
- A Groq API key for the fallback provider

Slack and Notion credentials are only needed if you want to publish reports through those integrations.

### 1. Clone the repository

```powershell
git clone https://github.com/Olami2596/competitive-intelligence-system.git
cd competitive-intelligence-system
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Add your credentials and configuration:

```env
APP_NAME=Competitive Intelligence System
APP_ENV=development

GEMINI_API_KEY=
GROQ_API_KEY=

GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_MODEL=openai/gpt-oss-20b

REPORT_TIMEZONE=Africa/Lagos

SLACK_BOT_TOKEN=
SLACK_CHANNEL_ID=

NOTION_API_KEY=
NOTION_DATABASE_ID=
NOTION_PARENT_PAGE_ID=
NOTION_VERSION=2026-12-01
```

The application uses `GEMINI_API_KEY` for Gemini configuration.

Keep your `.env` file private. Do not commit API keys, tokens or other credentials to GitHub.

### 5. Initialise the database

Run the database migrations:

```powershell
alembic upgrade head
```

The application uses a local SQLite database.

### 6. Configure competitors

Competitors are configured in:

```text
config/competitors.json
```

Add the websites you want to monitor using the configuration structure already defined in the project.

## Running the application

### Start the FastAPI server

```powershell
uvicorn app.main:app --reload
```

API documentation:

http://127.0.0.1:8000/docs

### Run the daily pipeline

```powershell
python -m app.automation.run_daily
```

This runs the configured competitor crawls, saves the results and starts intelligence analysis.

### Run the weekly reporting pipeline

```powershell
python -m app.automation.run_weekly
```

This generates or retrieves the appropriate weekly report and attempts delivery to the configured integrations.

These are real operations, not simulations. The daily pipeline can access external websites and consume AI API credits. The weekly pipeline can publish messages to connected Slack and Notion destinations.

## API endpoints

The main API routes are grouped into intelligence and reporting.

### Intelligence

| Method | Endpoint                                        | Purpose                              |
| ------ | ----------------------------------------------- | ------------------------------------ |
| POST   | `/intelligence/analyze`                       | Run intelligence analysis            |
| GET    | `/intelligence/competitors/{competitor_name}` | Retrieve a competitor's intelligence |
| GET    | `/intelligence/analyses/{analysis_id}`        | Retrieve an individual analysis      |

### Reporting

| Method | Endpoint                                                | Purpose                  |
| ------ | ------------------------------------------------------- | ------------------------ |
| POST   | `/reports/weekly`                                     | Generate a weekly report |
| GET    | `/reports`                                            | List reports             |
| GET    | `/reports/{report_id}`                                | Retrieve a report        |
| POST   | `/reports/{report_id}/publish`                        | Publish a report         |
| POST   | `/reports/{report_id}/deliveries/{destination}/retry` | Retry a delivery         |
| GET    | `/reports/{report_id}/deliveries`                     | View delivery records    |

The interactive API documentation at `/docs` provides the available request and response schemas.

## Scheduling on Windows

Two PowerShell scripts are included:

```text
scripts/run_daily.ps1
scripts/run_weekly.ps1
```

They launch the corresponding Python modules using the project's virtual environment.

Windows Task Scheduler can be used to run these scripts at chosen intervals.

For example:

| Task             | Suggested schedule |
| ---------------- | ------------------ |
| Daily monitoring | Every day          |
| Weekly reporting | Every Monday       |

The schedules are configurable. The application does not require a permanently running scheduler process.

## Logs and execution history

The application writes its logs to the local `logs/` directory.

| File                             | Purpose                      |
| -------------------------------- | ---------------------------- |
| `competitive_intelligence.log` | Application logs             |
| `execution_history.jsonl`      | Automation execution records |
| `task_scheduler.log`           | PowerShell scheduler output  |

Execution history is stored as JSON Lines, with one record per execution.

## Testing

The project uses Pytest.

Run the complete test suite:

```powershell
python -m pytest -v
```

Run the automation tests separately:

```powershell
python -m pytest tests/test_automation.py -v
```

Run the execution history tests:

```powershell
python -m pytest tests/test_execution_history.py -v
```

The latest full regression run completed with:

**76 passed in 4.10 seconds.**

The tests cover:

- Crawling and content extraction.
- Sitemap discovery.
- Change detection.
- Database persistence.
- Intelligence preprocessing.
- Gemini and Groq provider behaviour.
- Evidence validation.
- Intelligence persistence and API endpoints.
- Report generation.
- Slack and Notion integrations.
- Delivery retries and duplicate prevention.
- Daily and weekly automation.
- Execution history and failure recording.

External services are mocked in the automated tests where appropriate, so the test suite does not need to publish real reports or make unnecessary LLM requests.

## Implementation progress

The project was developed in six phases.

| Phase | Work completed                                          |
| ----- | ------------------------------------------------------- |
| 1     | Foundation and project setup                            |
| 2     | Web crawling and data extraction                        |
| 3     | Database, historical snapshots and change detection     |
| 4     | AI intelligence engine                                  |
| 5     | Reporting and integrations                              |
| 6     | Automation, scheduling support, reliability and testing |

All six phases have reached implementation completion for the agreed local-first scope.

Some operational steps, such as registering the Windows scheduled tasks, remain machine-specific configuration rather than requirements for running the application manually.

## Design decisions

A few decisions shaped the implementation:

**SQLite instead of a hosted database**

The project is intended to be locally executable. SQLite provides the persistence needed without requiring a separate database server.

**Gemini with Groq fallback**

Using two providers makes the intelligence engine more resilient to provider failures.

**Preprocessing before LLM analysis**

Not every page change deserves an AI request. Deterministic filtering helps control cost and reduce irrelevant analysis.

**Historical snapshots instead of overwriting content**

Keeping previous versions makes it possible to understand what changed and when.

**Evidence validation**

An AI-generated finding should be traceable to the actual page content. The system checks evidence rather than accepting model output without validation.

**Independent report delivery**

Slack and Notion deliveries are tracked separately, making recovery more controlled when one integration fails.

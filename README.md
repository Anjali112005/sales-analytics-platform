# AI-Powered Sales Analytics and Business Intelligence Platform

Upload a sales spreadsheet and get an interactive dashboard, written insights, a Copilot that answers questions about the data, and reports ready to share.

**Live demo:** https://sales-analytics-platform-five.vercel.app/

The free server sleeps when unused, so the first request can take about a minute.

![React](https://img.shields.io/badge/React-19-149eca) ![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12+-009688) ![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-13aa52) ![Pandas](https://img.shields.io/badge/Pandas-3-150458) ![Gemini](https://img.shields.io/badge/Google-Gemini_API-4285f4)

![Sales dashboard](docs/screenshots/dashboard.png)

## Contents

- [The problem](#the-problem)
- [Features](#features)
- [Screenshots](#screenshots)
- [Tech stack](#tech-stack)
- [Architecture](#architecture)
- [How the AI stays accurate](#how-the-ai-stays-accurate)
- [Getting started](#getting-started)
- [Environment variables](#environment-variables)
- [API reference](#api-reference)
- [Database](#database)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Security](#security)
- [Deployment](#deployment)
- [Known limits](#known-limits)
- [Future enhancements](#future-enhancements)

## The problem

Small businesses keep their sales in Excel, but turning those files into useful answers takes time and spreadsheet skills. The files are also messy: title rows above the table, amounts typed as `₹1,20,000`, mixed date styles, repeated rows and different spellings of the same product.

This platform reads those files as they are, cleans them, and shows the results in a dashboard anyone can use.

## Features

**Data preparation**
- Reads `.xlsx`, `.xls` and `.csv` files up to 10 MB, and finds the header row even when there are titles above it
- Matches columns such as `Bill Dt` or `Total Amt` to the right fields by checking both names and values
- Lets the user correct a match, and remembers it for the next file with the same headers
- Gives a data quality score and flags repeats, total rows, unreadable dates, spelling variants, gaps and outliers
- Fills a missing amount only when it can be calculated from other columns

**Dashboard**
- Up to eight KPIs, with growth compared to the same period last year
- Trend, category, region, product, salesperson and quarterly charts, a heatmap and a monthly table
- Filters for year, quarter, month, region, category, product, salesperson and date range
- Six themes that change colours, card style and filter position

**AI**
- Insights and suggested next steps based on calculated results
- A Copilot for questions such as "Compare this month and last month", with follow-up questions and saved chat history

**Reports**
- PDF report with KPIs, insights, charts and the monthly summary
- Dashboard image as PNG or JPG
- Cleaned data as CSV or Excel
- Report history for downloading earlier PDFs

## Screenshots

The data shown is invented sample data.

| Sign in | Data check |
|---|---|
| ![Sign in page](docs/screenshots/login.png) | ![Data check page](docs/screenshots/data-check.png) |

| AI Copilot | Themes |
|---|---|
| ![AI Copilot](docs/screenshots/copilot.png) | ![Four of the six themes](docs/screenshots/themes.png) |

## Tech stack

| Part | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS, React Router, Axios |
| Charts | Plotly.js, Matplotlib (PDF charts) |
| Backend | Python, FastAPI, Pydantic |
| Data processing | Pandas, NumPy, OpenPyXL, xlrd |
| AI | Google Gemini API |
| Database and files | MongoDB Atlas, GridFS, PyMongo |
| Authentication | JWT, Argon2 |
| Reports | ReportLab, html-to-image |
| Testing | Pytest |

## Architecture

```mermaid
flowchart LR
    U[User] --> R[React frontend]
    R -->|REST API with JWT| F[FastAPI backend]
    F --> P[File reading and cleaning]
    P --> A[Analytics engine in Pandas]
    F --> AI[AI service]
    AI -->|column names, totals and questions| G[Google Gemini]
    AI --> A
    A --> D[Dashboard, insights and PDF]
    F --> M[(MongoDB and GridFS)]
```

One analytics engine calculates every number, so the dashboard, PDF, insights and Copilot always agree.

## How the AI stays accurate

```
Question → Gemini → structured query → checked by Pydantic → calculated by Pandas → answer
```

- Gemini works out **what is being asked**. Pandas calculates **the answer**.
- Gemini never writes code that runs on the server.
- For insights, Gemini rewrites facts that are already calculated. Any sentence with a number that isn't in those facts is removed.
- Spreadsheet rows and the customer list are never sent to Gemini.
- If Gemini is unavailable, built-in rules answer common questions instead.

## Getting started

**You need:** Python 3.12 or newer, Node.js 22 or newer, and Git.

**1. Get the code**

```bash
git clone https://github.com/Anjali112005/sales-analytics-platform.git
cd sales-analytics-platform
```

**2. Start the backend**

```bash
cd backend
python -m venv venv
venv\Scripts\activate              # Mac or Linux: source venv/bin/activate
python -m pip install -r requirements-dev.txt
copy .env.example .env             # Mac or Linux: cp .env.example .env
python -m uvicorn app.main:app --reload
```

**3. Start the frontend** in a second terminal

```bash
cd frontend
npm install
npm run dev
```

**4.** Open http://localhost:5173, create an account and upload a file from `sample_data`.

The default settings need no accounts: data is held in memory until the backend restarts, and built-in rules replace Gemini. To save data and use Gemini, fill in the variables below.

## Environment variables

Set these in `backend/.env`. This file must never be committed.

| Variable | Purpose |
|---|---|
| `MONGODB_URI` | MongoDB Atlas link. `mock://` uses temporary storage |
| `MONGODB_DB` | Database name. Default: `sales_analytics` |
| `JWT_SECRET` | Random text of at least 32 characters that signs login tokens |
| `GEMINI_API_KEY` | Key from Google AI Studio. Optional |
| `GEMINI_MODEL` | Default: `gemini-3.5-flash-lite` |
| `CORS_ORIGINS` | Frontend address. Default: `http://localhost:5173` |

The frontend uses one optional variable, `VITE_API_URL`, for the backend address.

Create a JWT secret with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## API reference

Interactive documentation is at http://localhost:8000/docs while the backend is running. All routes except register, login and health need a JWT.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create an account |
| POST | `/api/auth/login` | Sign in |
| GET | `/api/auth/me` | Current user |
| POST | `/api/datasets/upload` | Upload a file |
| GET | `/api/datasets` | List datasets |
| GET, PATCH, DELETE | `/api/datasets/{id}` | Read, rename or delete a dataset |
| GET | `/api/datasets/{id}/prepare` | Preview, detected columns and quality |
| POST | `/api/datasets/{id}/quality` | Recheck quality after a change |
| POST | `/api/datasets/{id}/process` | Clean the data |
| GET, PUT | `/api/analytics/{id}` | Open or save dashboard settings |
| POST | `/api/analytics/{id}/generate` | Calculate the dashboard for given filters |
| POST | `/api/ai/insights/{id}` | Generate insights |
| POST | `/api/ai/copilot/{id}` | Ask a question |
| GET, DELETE | `/api/ai/copilot/{id}/history` | Read or clear chat history |
| POST | `/api/reports/export/{id}/{pdf, csv or xlsx}` | Download a report or data |
| GET | `/api/reports` | Report history |
| GET, DELETE | `/api/reports/{id}` | Download or delete a saved PDF |
| GET | `/api/health` | Server status |

## Database

| Collection | Contents |
|---|---|
| `users` | Name, email and password hash |
| `datasets` | File details, status and cleaning log |
| `data_mappings` | Confirmed column choices |
| `dashboards` | Title, theme and filters |
| `chat_history` | Copilot questions, queries and answers |
| `reports` | Saved report details |
| `fs.files`, `fs.chunks` | Uploaded files, cleaned data and PDFs |

GridFS splits files into chunks, which avoids MongoDB's 16 MB document limit.

## Project structure

```
sales-analytics-platform/
├── backend/
│   ├── app/
│   │   ├── main.py                  App setup and error handling
│   │   ├── config.py                Settings
│   │   ├── database.py              MongoDB and GridFS
│   │   ├── security.py              Passwords, tokens, access checks
│   │   ├── themes.json
│   │   ├── routes/                  API endpoints
│   │   └── services/
│   │       ├── file_parser.py       File reading and header detection
│   │       ├── values.py            Text to numbers and dates
│   │       ├── column_detection.py  Column matching
│   │       ├── data_cleaning.py     Quality checks and cleaning
│   │       ├── analytics_engine.py  Calculations
│   │       ├── ai_service.py        Gemini and number checks
│   │       ├── question_rules.py    Questions without Gemini
│   │       ├── query_engine.py      Copilot answers
│   │       ├── dataset_service.py   Loading and caching data
│   │       ├── formatting.py        Rupee and dollar formats
│   │       └── report_service.py    PDF reports
│   └── tests/
├── frontend/
│   └── src/
│       ├── pages/                   Sign in, home, data check, dashboard
│       ├── components/              Charts, KPI cards, Copilot
│       └── lib/                     API client, formats, themes
├── sample_data/                     Clean, messy and US-format files
├── docs/screenshots/
└── plan: free                      Render deployment settings
```

## Testing

```bash
cd backend
python -m pytest
```

The tests cover number and date reading, column detection, cleaning, KPI totals checked against the source spreadsheet, Copilot answers, access between users, and exports.

## Security

- Passwords are hashed with Argon2 and never stored as plain text
- Sessions use signed JWTs that expire after 12 hours
- Every dataset and report request checks the owner
- Uploads are checked by extension, content and size
- Sign-in, upload, AI and PDF requests are rate limited
- Exported text cells are protected against spreadsheet formula injection
- Keys are kept in environment variables

## Deployment

**Backend on Render:** choose **New > Blueprint** and select this repository. Enter `MONGODB_URI`, `GEMINI_API_KEY` and `CORS_ORIGINS`. Allow Render's outbound addresses in Atlas under Network Access.

**Frontend on Vercel:** import this repository, set the root directory to `frontend`, and set `VITE_API_URL` to the Render address.

Then set `CORS_ORIGINS` on Render to the Vercel address.

## Known limits

- Each file uses one currency, rupees or dollars
- The limit is 100,000 rows per sheet
- Without an order ID column, each row counts as one sales entry
- Rate limits are held in memory, so they suit a single server
- There is no password reset by email yet

## Future enhancements

- Password reset by email
- Google Sheets import
- Sales forecasting
- Scheduled email reports
- Shared team workspaces

## Author

**Neelam Anjali**, B.Tech Computer Science and Engineering

GitHub: [@Anjali112005](https://github.com/Anjali112005)
Linkedin: [ANJALI NEELAM](https://www.linkedin.com/in/anjali-neelam-a1a1422a6/)

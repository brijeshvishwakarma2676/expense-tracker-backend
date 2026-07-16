# EXPENSE TRACKER — MASTER BUILD SPECIFICATION v1.0

**This document is the single source of truth.** It is written to be handed, as-is, to an AI coding agent (or a human developer) who must build the complete application **without asking a single clarifying question and without guessing any name, rule, status code, or behavior.** If code and this document ever disagree, this document wins unless it is explicitly revised.

---

## 0. INSTRUCTIONS TO THE BUILDER (read before writing any code)

You are acting as a **senior full-stack engineer**. Build the application described in this document exactly. Obey these rules:

1. **Never guess.** Every entity, field, route, error code, screen, button, and validation rule is specified below. Use the exact names given.
2. **Never substitute the stack.** The technology choices in §3 are fixed. Do not swap libraries, even for "better" ones.
3. **No placeholders.** Never write `TODO`, `TBD`, "implement as needed", or stub functions that silently do nothing.
4. **If you hit a genuinely unspecified detail** (it should be rare): make the smallest reasonable choice that is consistent with this document, and record it in a `DECISIONS.md` file at the repository root as: `D-Bxx | <decision> | <why>`. Never let an undocumented assumption live only in code.
5. **All code must be typed** — Python type hints + Pydantic v2 on the backend; TypeScript `strict: true` on the frontend. No `any` without a justifying comment.
6. **Human-maintainable code is a requirement, not a preference.** Small functions, clear names, no clever one-liners, comments only where the "why" is not obvious from the code.
7. **Build in the phase order of §22.** Each phase has acceptance criteria. Do not start a phase until the previous one's criteria pass. Verify by actually running the app.
8. **Follow the folder contracts** in §5 and §6, including the "never contains" and import-direction rules.
9. Copy in the UI must match §15 exactly (button labels, empty states, toasts). Interface copy is part of the spec.
10. Final repository layout:

```
expense-tracker/
├── backend/          # FastAPI app (§5)
├── frontend/         # React app (§6)
├── DECISIONS.md      # builder-added decisions (rule 4)
└── README.md         # setup + run instructions (§21.3)
```

---

## 1. PRODUCT OVERVIEW

### 1.1 One-liner
A personal expense tracker web app: a registered user logs daily expenses under categories, browses and filters them, sets monthly budgets per category, and gets dashboards (totals, category breakdown, trends, month-over-month comparison with spending-spike flags) to make better spending decisions.

### 1.2 Users
Individual registered users. **Every data row belongs to exactly one user, and users can only ever see and modify their own data.** There is one role: `user`. There is no admin UI in v1.

### 1.3 Feature list (IDs used in the traceability matrix §23)

| ID | Feature | Summary |
|---|---|---|
| F-01 | Auth & account | Register, login, logout, JWT access+refresh with rotation, account lockout, change password |
| F-02 | Category management | Per-user categories with name, color, icon; 8 defaults seeded at registration; edit; safe delete |
| F-03 | Expense logging | Create/edit/soft-delete expenses: amount, date, category, payment method, note |
| F-04 | Expense browsing | Paginated, sortable table with search + filters (category, date range, payment method, amount range), filters persisted in URL |
| F-05 | Dashboard analytics | Monthly summary cards, category donut, 6-month trend bar chart, recent expenses |
| F-06 | Budgets | Monthly budget per category, % used, ok/warning/over status, progress bars |
| F-07 | Comparison & spikes | Current vs previous month per category, spike flagging rule |
| F-08 | Settings | Edit name, display currency; change password; log out of all devices |
| F-09 | Operability | Health endpoint, structured JSON logs with request IDs, canonical error envelope |

### 1.4 Explicit non-goals (do NOT build these)
Multi-currency conversion (currency is display-format only), shared/family accounts, receipt image upload, recurring/auto expenses, income tracking, CSV export, offline/PWA support, email sending of any kind (so **no email verification and no forgot-password flow** — consequence: a forgotten password requires a manual database reset in v1; this is an accepted, documented trade-off, see D-17), admin panel, dark mode.

---

## 2. ARCHITECTURE DECISION LOG

Every decision below was made deliberately. Alternatives were considered; do not re-litigate them at build time.

| ID | Decision | Alternatives considered | Rationale |
|---|---|---|---|
| D-01 | Monorepo with `backend/` + `frontend/` | Two repos | One PR/commit can change API + UI together; simpler for a solo developer; nothing shares code so no tooling complexity. |
| D-02 | SQLAlchemy 2.0 **async** engine with `aiomysql` driver | `asyncmy` (faster, compiled), sync `PyMySQL` | FastAPI is async-first; `aiomysql` is pure Python (no compilation issues on any OS) and behaviorally matches PyMySQL, which makes debugging easy. `asyncmy` is an approved fallback if a platform issue appears — record in DECISIONS.md if swapped. |
| D-03 | Stateless JWT auth; refresh tokens tracked in a DB table with **rotation + reuse detection** | Server sessions; Redis blacklist | No Redis in this stack (D-10). A `refresh_tokens` table gives revocation, "logout all devices", and reuse detection with zero extra infrastructure. Access tokens stay stateless (15 min TTL bounds the revocation gap). |
| D-04 | Frontend token storage: **access token in memory (Zustand)**, **refresh token in `localStorage`** | Both in localStorage; refresh in httpOnly cookie | httpOnly cookies are the most secure but force CORS-credentials + CSRF handling, which complicates a first build. Access-in-memory means the most powerful token never touches storage; the stored refresh token is single-use (rotation) and revocable. Accepted residual XSS risk is documented in §17. |
| D-05 | **`snake_case` field names end-to-end**: DB → Python → JSON → TypeScript | camelCase JSON via Pydantic alias generator | One canonical name per field across every layer eliminates an entire class of mapping bugs and makes grep-based debugging trivial. Trade-off: JS style purists lose camelCase; accepted for maintainability. |
| D-06 | Soft delete via `deleted_at DATETIME NULL` on `categories` and `expenses`; **category-name uniqueness enforced in the service layer**, not by a DB unique index | DB unique index on (user_id, name) | MySQL/TiDB has no partial indexes, so a DB unique constraint would forbid re-using the name of a *deleted* category. App-level check (§10, `POST /categories`) returns a clean 409 and keeps UX sane. The tiny race window is acceptable for a personal app. |
| D-07 | All foreign keys are `ON DELETE RESTRICT ON UPDATE RESTRICT` | CASCADE | The app never hard-deletes referenced rows (soft delete everywhere; users are never deleted in v1), so cascades would only ever hide bugs. RESTRICT makes accidental destructive SQL fail loudly. |
| D-08 | **Offset pagination** (`page`, `page_size`) | Cursor pagination | Personal-scale data (thousands of rows, not millions); the UI needs page numbers and "total results"; offset is simpler in SQL and UI. Cursor is noted as the scale-up path in §19. |
| D-09 | Money is `DECIMAL(10,2)` in DB, `decimal.Decimal` in Python, and **serialized as a string** (`"450.00"`) in JSON | JSON numbers | JSON numbers are IEEE floats; `0.1 + 0.2` bugs are unacceptable in a money app. Strings round-trip exactly; frontend converts with `Number()` only for chart math and formats with `Intl.NumberFormat`. |
| D-10 | **No Redis, no Celery/task queue** in v1 | Full meta-stack | There are no background jobs, no shared cache needs, and no multi-instance deployment in v1. Adding them would be resume-driven complexity. Rate limiting uses in-process storage (D-13) with Redis named as the scale path. |
| D-11 | Frontend in **TypeScript** (`strict: true`) | JS + JSDoc | The API surface is fully specified; typing it catches drift at compile time and doubles as documentation. |
| D-12 | **TanStack Query owns all server state**; Zustand holds only auth/session + pure UI state | useEffect fetching; Redux | Query gives caching, retries, invalidation, and loading/error states for free and removes the largest source of React bugs (hand-rolled fetching). |
| D-13 | Rate limiting via `slowapi` with in-memory storage, applied only to auth endpoints | Redis-backed limiter | Single-process deployment in v1; in-memory is sufficient to blunt brute force alongside the account-lockout rule (§8.4). Limitation (per-process counters) documented in §17. |
| D-14 | Alembic runs migrations over a **sync** URL (`mysql+pymysql://`) while the app runs async | Async alembic template | Sync Alembic is the boring, battle-tested path; migrations don't need async. Two URLs (`DATABASE_URL`, `ALEMBIC_DATABASE_URL`) in config, same database. |
| D-15 | React Router **v6** (`react-router-dom@^6`, `createBrowserRouter`) | v7 | v6 is the most widely documented data-router release; zero import ambiguity for a builder. Upgrading later is mechanical. |
| D-16 | Deleting a category that still has active (non-deleted) expenses is **blocked with 409** | Cascade soft-delete; orphan expenses | Blocking preserves history integrity and is explainable in one sentence in the UI. The error payload includes the expense count so the UI message is specific. |
| D-17 | No email flows (verification / password reset) | Wire an email provider | Requires an external provider + secrets + deliverability work; out of scope for v1 (see §1.4). Change-password (logged-in) still exists. |
| D-18 | One display currency per user (`users.currency_code`, default `INR`), affects **formatting only** | Multi-currency amounts | Amounts are stored as plain decimals with no currency column; converting currencies is explicitly out of scope. |
| D-19 | Primary keys are `BIGINT AUTO_INCREMENT` | TiDB `AUTO_RANDOM` | AUTO_RANDOM avoids write hotspots at very high write volume, but complicates the ORM and is unnecessary at personal scale. Documented as the TiDB scale path in §19. |
| D-20 | `created_at`/`updated_at` are **database-managed** (`DEFAULT CURRENT_TIMESTAMP` / `ON UPDATE CURRENT_TIMESTAMP`); application code never sets them | App-managed timestamps | One source of truth for time; impossible to forget in a new code path. All DB timestamps are UTC by convention (§16.6). |
| D-21 | Icons: **lucide-react exclusively.** Charts: **Recharts pinned to ^2.12.** Toasts: **react-hot-toast.** Dates: **dayjs.** | Mixing icon sets; Chart.js | One tool per job; mixing icon sets is the fastest way to a visually incoherent UI. Recharts v2 is pinned to avoid v3 breaking-change ambiguity. |
| D-22 | Expenses cannot be dated in the future (`expense_date <= today`) | Allow future planning | This is a *tracker*, not a planner; future rows would corrupt "spent so far" analytics. Enforced in both Zod and Pydantic. |

---

## 3. TECHNOLOGY STACK (FIXED — do not substitute)

### 3.1 Backend — Python 3.12+

`backend/requirements.txt` (pin at least these; exact patch versions may float within the same minor):

```
fastapi>=0.115,<1.0
uvicorn[standard]>=0.30
sqlalchemy>=2.0.30,<2.1
aiomysql>=0.2.3          # async driver used by the app       (D-02)
PyMySQL>=1.1             # sync driver used ONLY by Alembic   (D-14)
alembic>=1.13
pydantic>=2.8,<3
pydantic-settings>=2.3
email-validator>=2.1     # enables pydantic EmailStr
PyJWT>=2.9,<3            # JWT encode/decode (NOT python-jose)
bcrypt>=4.1,<5           # used directly, no passlib wrapper
slowapi>=0.1.9           # rate limiting (in-memory, D-13)
python-json-logger>=2.0  # structured JSON logs
```

Dev/test only: `pytest>=8`, `pytest-asyncio>=0.23`, `httpx>=0.27`, `ruff>=0.5`.

Linting/formatting: **ruff** (`ruff check` + `ruff format`), line length 100. `mypy` is optional and not a CI gate.

### 3.2 Database — TiDB Cloud (MySQL-compatible)

- TiDB Cloud **Serverless** cluster (free tier is fine). MySQL 8 wire-compatible.
- Three databases on the cluster: `expense_dev`, `expense_test`, `expense_prod`.
- **TLS is mandatory** for TiDB Cloud connections. Engine creation (exact code):

```python
# app/db/session.py
import ssl
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

ssl_ctx = ssl.create_default_context()  # TiDB Cloud certs are signed by a public CA

engine = create_async_engine(
    settings.database_url,            # mysql+aiomysql://USER:PASS@HOST:4000/expense_dev
    pool_pre_ping=True,               # detects connections killed by the gateway
    pool_recycle=280,                 # TiDB serverless closes idle conns ~300s; recycle first
    pool_size=5,
    max_overflow=5,
    connect_args={"ssl": ssl_ctx},
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
```

- Alembic uses `ALEMBIC_DATABASE_URL` = `mysql+pymysql://USER:PASS@HOST:4000/expense_dev?ssl_verify_cert=true&ssl_verify_identity=true` (PyMySQL reads TLS options from the query string).

### 3.3 Frontend — React + Vite + Tailwind CSS v4

`frontend/package.json` dependencies (semver ranges fixed as written):

| Package | Version | Purpose |
|---|---|---|
| react / react-dom | ^19 | UI runtime |
| react-router-dom | ^6.26 | Routing (`createBrowserRouter`) — D-15 |
| @tanstack/react-query | ^5.51 | All server state — D-12 |
| axios | ^1.7 | HTTP client + interceptors |
| react-hook-form | ^7.52 | Forms |
| zod | ^3.23 | Schema validation |
| @hookform/resolvers | ^3.9 | RHF ↔ Zod bridge |
| zustand | ^5 | Auth/session + UI-only state |
| tailwindcss | ^4 | Styling |
| @tailwindcss/vite | ^4 | Tailwind v4 Vite plugin (NOT the old PostCSS setup) |
| lucide-react | ^0.4xx (latest) | Icons — exclusively |
| recharts | ^2.12 | Charts — D-21 |
| react-hot-toast | ^2.4 | Toasts |
| clsx | ^2.1 | Conditional classes |
| dayjs | ^1.11 | Date formatting/manipulation |
| @fontsource-variable/inter | ^5 | Inter font, self-hosted |

Dev: `typescript@^5.5` (strict), `vite@^6`, `@vitejs/plugin-react`, `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`, `eslint` + `typescript-eslint`, `prettier`.

### 3.4 Tailwind CSS v4 setup — follow EXACTLY (this replaces the old `tailwind.config.js` workflow)

```bash
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install tailwindcss @tailwindcss/vite
```

`vite.config.ts`:

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
});
```

`src/index.css` (first line of the file):

```css
@import "tailwindcss";

@theme {
  --font-sans: "Inter Variable", ui-sans-serif, system-ui, sans-serif;
}
```

`src/main.tsx` imports the font once: `import "@fontsource-variable/inter";`

**Do NOT create** `tailwind.config.js`, `postcss.config.js`, or run `npx tailwindcss init` — none of that exists in the v4 Vite-plugin workflow. Tailwind v4 scans source files automatically and generates styles at build time with zero runtime.

### 3.5 Visual design language (fixed)

- **Palette:** Tailwind default palette only. Primary = `indigo-600` (hover `indigo-700`), neutrals = `slate` scale on a `slate-50` app background with white `slate-200`-bordered cards, success = `emerald-600`, warning = `amber-500`, danger = `red-600`. Category colors come from the 12-color palette in §13.8 and appear as dots/chart slices — they are the only "colorful" element, which keeps the UI calm and data-forward.
- **Type:** Inter Variable everywhere. Page titles `text-2xl font-semibold tracking-tight`, card/section titles `text-sm font-medium text-slate-500 uppercase tracking-wide`, body `text-sm text-slate-700`, numbers in tables/cards use `tabular-nums`.
- **Shape & depth:** `rounded-xl` cards, `rounded-lg` controls, `shadow-sm` only (no heavy shadows), 1px `slate-200` borders.
- **Signature element:** money is the hero — large amount figures (`text-3xl font-semibold tabular-nums`) with small uppercase labels, and category-colored progress bars; no decorative illustrations anywhere.
- **Interface copy rules:** sentence case everywhere; buttons say exactly what they do ("Add expense", "Save changes", never "Submit" / "OK"); an action keeps its name through the flow (button "Delete" → toast "Expense deleted"); errors state what happened and what to do next, never apologize; empty states are invitations to act (§15 gives exact copy).

---

## 4. NAMING & CODING CONVENTIONS

### 4.1 Casing per layer (D-05) — one field traced through every layer

| Layer | Convention | The `expense_date` field looks like |
|---|---|---|
| MySQL column | `snake_case` | `expense_date DATE NOT NULL` |
| SQLAlchemy model | `snake_case` attr, `Mapped[]` typed | `expense_date: Mapped[date]` |
| Pydantic schema | `snake_case` | `expense_date: date` |
| JSON (request & response) | `snake_case` | `"expense_date": "2026-07-12"` |
| TypeScript type | `snake_case` (deliberate, D-05) | `expense_date: string` |
| UI label | Human words | `Date` |

Python classes and React components are `PascalCase` (`ExpenseService`, `ExpenseFormModal`). Constants are `UPPER_SNAKE_CASE` in both languages.

### 4.2 File naming

| Location | Convention | Example |
|---|---|---|
| `backend/**` | `snake_case.py` | `expense_service.py` |
| React components/pages | `PascalCase.tsx` | `ExpensesPage.tsx`, `Button.tsx` |
| Hooks | `useThing.ts(x)` | `useDebounce.ts`, `useExpenses.ts` |
| Feature API modules | `<feature>.api.ts` | `expenses.api.ts` |
| Zod schema modules | `<feature>.schemas.ts` | `expenses.schemas.ts` |
| Zustand stores | `<name>.store.ts` | `auth.store.ts` |
| Shared libs | `camelCase.ts` | `format.ts`, `queryClient.ts` |

### 4.3 Code style rules

- Backend: full type hints on every function signature; no bare `except:`; business errors are raised as `AppError` subclasses from `app/core/exceptions.py` — **never** raise `HTTPException` outside `app/api/**`; no raw SQL strings (`text()` is banned except the literal `SELECT 1` in the health check).
- Frontend: named exports everywhere, **except** route pages which are `export default` (required for `React.lazy`); no `any` without a `// why:` comment; no `dangerouslySetInnerHTML` anywhere (banned, §17).
- Commits: Conventional Commits (`feat:`, `fix:`, `chore:`…), at minimum one commit per build phase (§22).

### 4.4 Clean-architecture principles, made concrete in THIS codebase

- **SRP:** routers only parse input, call one service method, shape output. `expenses.py` router contains zero `if` statements about business rules.
- **DRY:** `repositories/base.py` defines `BaseRepository[Model]` with `get_by_id_for_user`, `soft_delete`, shared pagination; each concrete repo adds only its own queries.
- **DIP:** services receive an `AsyncSession` and construct repositories; routers never import repositories or models — enforced by the import-direction table in §5.
- **KISS:** no generic "plugin systems", no premature abstraction: exactly one implementation per interface until a second consumer exists.

---

## 5. BACKEND FOLDER STRUCTURE (contract)

```
backend/
├── alembic/
│   ├── versions/                  # migration files: YYYYMMDDHHMM_slug.py
│   └── env.py                     # reads ALEMBIC_DATABASE_URL (sync, D-14)
├── alembic.ini
├── app/
│   ├── main.py                    # FastAPI() factory, middleware, exception handlers, router include
│   ├── core/
│   │   ├── config.py              # Settings(BaseSettings) — the ONLY place env vars are read
│   │   ├── security.py            # bcrypt hash/verify, JWT create/decode
│   │   ├── exceptions.py          # AppError + all subclasses + error-code constants
│   │   └── logging.py             # JSON logging config + RequestIdMiddleware
│   ├── db/
│   │   ├── base.py                # DeclarativeBase + TimestampMixin + SoftDeleteMixin
│   │   └── session.py             # engine, SessionLocal, get_db dependency
│   ├── models/                    # SQLAlchemy models, one file per table
│   │   ├── user.py  ├── category.py  ├── expense.py  ├── budget.py  └── refresh_token.py
│   ├── schemas/                   # Pydantic v2 request/response models
│   │   ├── common.py              # ErrorEnvelope, Page[T], Money helpers
│   │   ├── auth.py  ├── user.py  ├── category.py  ├── expense.py  ├── budget.py  └── analytics.py
│   ├── repositories/              # ALL SQL lives here, nothing else does
│   │   ├── base.py                # BaseRepository[Model]
│   │   ├── user_repository.py  ├── category_repository.py
│   │   ├── expense_repository.py  ├── budget_repository.py  └── refresh_token_repository.py
│   ├── services/                  # ALL business rules live here
│   │   ├── auth_service.py  ├── category_service.py  ├── expense_service.py
│   │   ├── budget_service.py  └── analytics_service.py
│   └── api/
│       ├── deps.py                # get_db, get_current_user, rate limiter dep
│       └── v1/
│           ├── router.py          # aggregates the routers below under /api/v1
│           ├── auth.py  ├── categories.py  ├── expenses.py
│           ├── budgets.py  ├── analytics.py  └── health.py
├── tests/
│   ├── conftest.py                # app + test-DB fixtures (expense_test), truncation between tests
│   ├── test_auth.py  ├── test_categories.py  ├── test_expenses.py
│   ├── test_budgets.py  └── test_analytics.py
├── scripts/
│   └── seed_demo.py               # idempotent demo data (§21.7)
├── .env.example
├── requirements.txt
├── ruff.toml
└── Dockerfile
```

### 5.1 Per-folder contract

| Folder | Purpose | Belongs here (example) | Must NEVER contain | Grows by |
|---|---|---|---|---|
| `core/` | Cross-cutting plumbing | `config.py` | Business rules, SQL, route handlers | New cross-cutting concern → new small file |
| `db/` | Engine/session/base classes | `session.py` | Models, queries | Rarely changes |
| `models/` | Table definitions only | `expense.py` | Query logic, Pydantic, business rules | One file per new table |
| `schemas/` | API shapes + validation | `expense.py` with `ExpenseCreate/Update/Out` | SQLAlchemy imports, DB access | One file per new entity |
| `repositories/` | SQL/queries only | `expense_repository.py` | Business decisions, HTTP concepts, Pydantic schemas | One file per new aggregate |
| `services/` | Business rules, transactions | `expense_service.py` | `fastapi` imports, raw SQL | One file per new feature |
| `api/v1/` | Thin HTTP layer | `expenses.py` router | SQL, business logic, model imports | One router per new entity; new API version → new `api/v2/` folder, never edit v1 semantics |
| `tests/` | pytest suites | `test_expenses.py` | App code | One file per router/service |

### 5.2 Import direction (violations are build errors in code review)

```
api/v1/*  →  services, schemas, api/deps, core
services  →  repositories, models, schemas, core
repositories → models, db, core
models    →  db.base only
schemas   →  core only (never models, never repositories)
core      →  stdlib + third-party only
```

Request lifecycle: `Router → Service → Repository → DB`, response flows back as `Model → Pydantic Out schema → JSON`. The `get_db` dependency yields a session, **commits after the handler returns successfully, rolls back on any exception** — services call `flush()` when they need generated IDs, and never call `commit()` themselves.

---

## 6. FRONTEND FOLDER STRUCTURE (contract)

```
frontend/
├── index.html
├── vite.config.ts
├── tsconfig.json                  # strict: true, path alias "@/*" -> "src/*"
├── .env.example                   # VITE_API_BASE_URL=http://localhost:8000
├── package.json
└── src/
    ├── main.tsx                   # React root, QueryClientProvider, Toaster, font import
    ├── App.tsx                    # RouterProvider
    ├── index.css                  # Tailwind v4 import + @theme (§3.4)
    ├── routes/
    │   ├── router.tsx             # createBrowserRouter, React.lazy pages
    │   └── ProtectedRoute.tsx     # auth guard + bootstrap gate (§8.8)
    ├── api/
    │   ├── client.ts              # axios instance + interceptors (§13.2) — the ONLY axios import site
    │   ├── auth.api.ts  ├── categories.api.ts  ├── expenses.api.ts
    │   ├── budgets.api.ts  └── analytics.api.ts
    ├── types/
    │   └── api.types.ts           # ALL DTO interfaces, mirrors §10 responses exactly
    ├── lib/
    │   ├── queryClient.ts         # QueryClient with defaults (§13.3)
    │   ├── queryKeys.ts           # key factory (§13.3) — the ONLY place keys are written
    │   ├── format.ts              # formatMoney, formatDate, month helpers (§13.7)
    │   ├── constants.ts           # PAYMENT_METHODS, ICON_SET, COLOR_PALETTE, CURRENCIES (§13.8)
    │   └── utils.ts               # cn() = clsx wrapper
    ├── hooks/
    │   ├── useDebounce.ts         # 400ms default
    │   └── useDisclosure.ts       # {isOpen, open, close, toggle}
    ├── components/
    │   ├── ui/                    # Button, IconButton, Input, PasswordInput, Select, DateInput,
    │   │                          # Textarea, Modal, ConfirmDialog, Badge, ProgressBar, Spinner,
    │   │                          # Skeleton, Pagination, EmptyState, ErrorState  (§14)
    │   ├── layout/                # AppShell, Sidebar, Topbar, MobileDrawer, PageHeader
    │   └── domain/                # CategoryBadge, MoneyText, StatCard
    └── features/
        ├── auth/
        │   ├── pages/LoginPage.tsx, pages/RegisterPage.tsx
        │   ├── auth.store.ts      # Zustand (§13.4)
        │   └── auth.schemas.ts
        ├── dashboard/
        │   ├── pages/DashboardPage.tsx
        │   └── components/MonthPicker.tsx, CategoryDonut.tsx, TrendBars.tsx, RecentExpenses.tsx
        ├── expenses/
        │   ├── pages/ExpensesPage.tsx
        │   ├── components/ExpenseFilters.tsx, ExpensesTable.tsx, ExpenseFormModal.tsx
        │   ├── hooks/useExpenses.ts, useExpenseMutations.ts, useExpenseFilters.ts (URL state §13.6)
        │   └── expenses.schemas.ts
        ├── categories/            # pages/CategoriesPage.tsx, components/CategoryFormModal.tsx, hooks/
        ├── budgets/               # pages/BudgetsPage.tsx, components/BudgetRow.tsx, BudgetFormModal.tsx, hooks/
        └── settings/              # pages/SettingsPage.tsx, components/ProfileForm.tsx, ChangePasswordForm.tsx
```

### 6.1 Per-folder contract

| Folder | Purpose | Must NEVER contain | Grows by |
|---|---|---|---|
| `api/` | HTTP calls only, typed with `types/` | React code, business logic, toast calls | One `<feature>.api.ts` per feature |
| `types/` | DTOs mirroring the backend | UI-only types (those live next to their component) | Extend when API grows |
| `lib/` | Pure utilities | React components, fetching | New pure helper files |
| `components/ui` | Design-system primitives, style-only | Data fetching, feature knowledge, react-query imports | New primitive when 2+ features need it |
| `components/layout` | App chrome | Feature logic | Rarely |
| `components/domain` | Small shared domain visuals | Fetching | When 2+ features share a visual |
| `features/<x>` | Everything owned by one feature | Imports **from another feature** (forbidden) | **Each new entity/feature = one new folder here, never a new top-level folder** |

### 6.2 Import direction

```
features/* → components, hooks, lib, api, types, routes(types only)
components/ui → lib, types only        (never api, never features)
components/domain|layout → components/ui, lib, types, features/auth/auth.store (Topbar only)
api → lib, types only
lib, types → nothing app-level
```

---

## 7. DATABASE DESIGN

### 7.0 Global conventions

- Charset `utf8mb4`. TiDB default collation (`utf8mb4_bin`) is acceptable because the app **normalizes emails to lowercase before storing/querying** (§8.3), so case-insensitive collation is not required.
- No `CHECK` constraints (TiDB support is inconsistent); every rule a CHECK would express is enforced in Pydantic + service layer (§12).
- Audit columns `created_at`, `updated_at` on every table, DB-managed (D-20). `created_by`/`updated_by` columns are deliberately omitted: every row already carries `user_id` and rows are single-owner (documented decision).
- Soft delete = `deleted_at DATETIME NULL` on `categories` and `expenses` only. A row is "active" when `deleted_at IS NULL`. **Every repository query on these tables filters `deleted_at IS NULL`** unless explicitly reading tombstones (nothing in v1 does).
- All `DATETIME` values are UTC (§16.6). `expense_date` / `budgets.month` are calendar `DATE`s with no timezone semantics.

### 7.1 `users`

Purpose: one row per registered account; owns everything else.

```sql
CREATE TABLE users (
  id                 BIGINT       NOT NULL AUTO_INCREMENT,
  email              VARCHAR(255) NOT NULL,
  password_hash      VARCHAR(100) NOT NULL,
  full_name          VARCHAR(100) NOT NULL,
  currency_code      CHAR(3)      NOT NULL DEFAULT 'INR',
  failed_login_count TINYINT      NOT NULL DEFAULT 0,
  locked_until       DATETIME     NULL     DEFAULT NULL,
  created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email)
) DEFAULT CHARSET=utf8mb4;
```

Column notes: `email` stored lowercase (app-normalized); `password_hash` is bcrypt output (60 chars; 100 gives headroom); `currency_code` is ISO-4217, display-only (D-18); `failed_login_count`/`locked_until` implement the lockout rule (§8.4). Users have **no** `deleted_at` — account deletion is out of scope (§1.4).

Sample rows:

| id | email | full_name | currency_code | failed_login_count | locked_until |
|---|---|---|---|---|---|
| 1 | priya@example.com | Priya Sharma | INR | 0 | NULL |
| 2 | alex@example.com | Alex Chen | USD | 2 | NULL |

### 7.2 `categories`

Purpose: per-user expense buckets; 8 defaults seeded at registration (§16.4).

```sql
CREATE TABLE categories (
  id         BIGINT      NOT NULL AUTO_INCREMENT,
  user_id    BIGINT      NOT NULL,
  name       VARCHAR(50) NOT NULL,
  color      CHAR(7)     NOT NULL DEFAULT '#6366F1',   -- hex like '#EF4444'
  icon       VARCHAR(30) NOT NULL DEFAULT 'tag',        -- lucide icon name from ICON_SET (§13.8)
  is_default TINYINT(1)  NOT NULL DEFAULT 0,            -- 1 = created by the registration seeder
  deleted_at DATETIME    NULL     DEFAULT NULL,
  created_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_categories_user_active (user_id, deleted_at),
  CONSTRAINT fk_categories_user FOREIGN KEY (user_id) REFERENCES users (id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) DEFAULT CHARSET=utf8mb4;
```

No DB unique on `(user_id, name)` — uniqueness among *active* rows is a service-layer rule (D-06). `is_default` marks origin only; default categories are fully editable and deletable. Index `ix_categories_user_active` serves the only read pattern: "all active categories for user X".

Soft-delete behavior: deleting a category is **blocked** while active expenses reference it (D-16); on successful delete, that category's `budgets` rows are hard-deleted in the same transaction (§10, DELETE /categories).

Sample rows:

| id | user_id | name | color | icon | is_default | deleted_at |
|---|---|---|---|---|---|---|
| 3 | 1 | Food | #EF4444 | utensils | 1 | NULL |
| 11 | 1 | Gym | #10B981 | heart-pulse | 0 | NULL |

### 7.3 `expenses`

Purpose: the core fact table; one row per spend event.

```sql
CREATE TABLE expenses (
  id             BIGINT        NOT NULL AUTO_INCREMENT,
  user_id        BIGINT        NOT NULL,
  category_id    BIGINT        NOT NULL,
  amount         DECIMAL(10,2) NOT NULL,               -- 0.01 .. 99,999,999.99 (app-enforced)
  expense_date   DATE          NOT NULL,               -- <= today (D-22)
  note           VARCHAR(255)  NULL,
  payment_method VARCHAR(20)   NOT NULL DEFAULT 'other',-- cash|upi|card|netbanking|other
  deleted_at     DATETIME      NULL     DEFAULT NULL,
  created_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_expenses_user_date (user_id, expense_date),
  KEY ix_expenses_user_cat_date (user_id, category_id, expense_date),
  CONSTRAINT fk_expenses_user     FOREIGN KEY (user_id)     REFERENCES users (id)
    ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_expenses_category FOREIGN KEY (category_id) REFERENCES categories (id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) DEFAULT CHARSET=utf8mb4;
```

Index → query mapping: `ix_expenses_user_date` serves the expense list default sort and all date-range analytics; `ix_expenses_user_cat_date` serves category-filtered lists, per-category sums, and budget "spent" math. `deleted_at` is filtered after index narrowing (cheap at this scale — recheck at 100k+ rows, §19).

Sample rows:

| id | user_id | category_id | amount | expense_date | note | payment_method |
|---|---|---|---|---|---|---|
| 101 | 1 | 3 | 450.00 | 2026-07-12 | Lunch with team | upi |
| 102 | 1 | 11 | 1200.00 | 2026-07-01 | July membership | card |

### 7.4 `budgets`

Purpose: one monthly limit per (user, category, month). Hard-deleted (no `deleted_at`) because rows are pure settings with no history value; `PUT` semantics upsert them (§10).

```sql
CREATE TABLE budgets (
  id          BIGINT        NOT NULL AUTO_INCREMENT,
  user_id     BIGINT        NOT NULL,
  category_id BIGINT        NOT NULL,
  month       DATE          NOT NULL,                 -- ALWAYS the first day, e.g. 2026-07-01
  amount      DECIMAL(10,2) NOT NULL,                 -- > 0 (app-enforced)
  created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_budgets_user_cat_month (user_id, category_id, month),
  KEY ix_budgets_user_month (user_id, month),
  CONSTRAINT fk_budgets_user     FOREIGN KEY (user_id)     REFERENCES users (id)
    ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT fk_budgets_category FOREIGN KEY (category_id) REFERENCES categories (id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) DEFAULT CHARSET=utf8mb4;
```

Sample rows:

| id | user_id | category_id | month | amount |
|---|---|---|---|---|
| 7 | 1 | 3 | 2026-07-01 | 8000.00 |
| 8 | 1 | 11 | 2026-07-01 | 1500.00 |

### 7.5 `refresh_tokens`

Purpose: server-side record of every issued refresh token, enabling rotation, revocation, "log out everywhere", and reuse detection (§8.6).

```sql
CREATE TABLE refresh_tokens (
  id         BIGINT    NOT NULL AUTO_INCREMENT,
  user_id    BIGINT    NOT NULL,
  jti        CHAR(36)  NOT NULL,                      -- uuid4 embedded in the JWT
  expires_at DATETIME  NOT NULL,
  revoked_at DATETIME  NULL     DEFAULT NULL,
  created_at DATETIME  NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_refresh_tokens_jti (jti),
  KEY ix_refresh_tokens_user (user_id, revoked_at),
  CONSTRAINT fk_refresh_tokens_user FOREIGN KEY (user_id) REFERENCES users (id)
    ON DELETE RESTRICT ON UPDATE RESTRICT
) DEFAULT CHARSET=utf8mb4;
```

A token is valid iff: signature OK **and** `jti` exists **and** `revoked_at IS NULL` **and** `expires_at > now`. Rows older than 30 days past expiry may be pruned by the demo seed script's `--prune` flag (housekeeping, not a scheduled job in v1).

### 7.6 ER description (drawable from text alone)

`users` 1—N `categories` (via `categories.user_id`) · `users` 1—N `expenses` · `users` 1—N `budgets` · `users` 1—N `refresh_tokens` · `categories` 1—N `expenses` (via `expenses.category_id`) · `categories` 1—N `budgets`. `budgets` is additionally constrained unique on (user_id, category_id, month). There are no many-to-many relationships in this schema.

### 7.7 Data dictionary (DB column ↔ API field ↔ UI label)

| Entity.column | Type | API field (same name, D-05) | UI label |
|---|---|---|---|
| users.email | VARCHAR(255) | email | Email |
| users.full_name | VARCHAR(100) | full_name | Full name |
| users.currency_code | CHAR(3) | currency_code | Currency |
| categories.name | VARCHAR(50) | name | Category name |
| categories.color | CHAR(7) | color | Color |
| categories.icon | VARCHAR(30) | icon | Icon |
| expenses.amount | DECIMAL(10,2) | amount (string in JSON, D-09) | Amount |
| expenses.expense_date | DATE | expense_date | Date |
| expenses.note | VARCHAR(255) | note | Note |
| expenses.payment_method | VARCHAR(20) | payment_method | Payment method |
| budgets.month | DATE | month (as "YYYY-MM" in API, §10) | Month |
| budgets.amount | DECIMAL(10,2) | amount | Budget amount |

### 7.8 Migration workflow (Alembic)

1. File naming: `YYYYMMDDHHMM_short_slug.py` (e.g. `202607151130_initial_schema.py`). Migration 0001 creates all five tables of §7 exactly.
2. Workflow: change models → `alembic revision --autogenerate -m "slug"` → **hand-review the diff** against this checklist: correct index names, RESTRICT FKs present, no accidental drops, server defaults present.
3. Every migration must implement `downgrade()` (rollback path, §21.6).
4. Zero-downtime rule for later changes: additive first (new nullable column → backfill → tighten), never rename a column in one step (add new → dual-write → drop old).

---

## 8. AUTHENTICATION & AUTHORIZATION

### 8.1 Authorization model

One role (`user`). Access rule for the whole API:

| Endpoint group | Access |
|---|---|
| `POST /api/v1/auth/register`, `/login`, `/refresh` and `GET /api/v1/health` | Public |
| Everything else under `/api/v1/**` | Valid **access** token required |

Ownership enforcement: every repository method takes `user_id` and filters by it — there is no code path that queries `expenses`/`categories`/`budgets` without a `user_id` predicate. A resource that exists but belongs to another user returns **404** (never 403), so the API does not leak the existence of other users' data.

### 8.2 Password policy & hashing

- Policy: length 8–72, must contain ≥1 letter and ≥1 digit. Regex both sides: `^(?=.*[A-Za-z])(?=.*\d).{8,72}$` (72 = bcrypt input limit).
- Hashing: `bcrypt` library directly — `bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=12))`; verify with `bcrypt.checkpw`. Rounds=12 from `BCRYPT_ROUNDS` env (why 12: ~250ms on commodity hardware — slow for attackers, imperceptible at login frequency).

### 8.3 Registration flow (`POST /auth/register`) — exact steps

1. Validate body (§10-A1). 2. Normalize: `email = email.strip().lower()`, `full_name = full_name.strip()`. 3. Query active user by email → exists ⇒ **409 EMAIL_TAKEN**. 4. Hash password. 5. INSERT `users`. 6. In the **same transaction**, INSERT the 8 default categories (§16.4) with `is_default=1`. 7. Issue access+refresh pair (§8.5), INSERT `refresh_tokens` row. 8. Return **201** with tokens + user (auto-login). Failure anywhere ⇒ whole transaction rolls back (no user without default categories can exist).

### 8.4 Login flow (`POST /auth/login`) — exact steps incl. lockout

1. Validate body. Normalize email as above. 2. Fetch user by email. If none ⇒ **401 INVALID_CREDENTIALS** (same message as wrong password — no user enumeration). 3. If `locked_until` is set and > now ⇒ **423 ACCOUNT_LOCKED** with `details: {"retry_after_seconds": <int>}`; log WARN `auth.locked_login_attempt`. 4. `bcrypt.checkpw`. On mismatch: increment `failed_login_count`; if it reaches **5**, set `locked_until = now + 15 min` and reset count to 0, log WARN `auth.account_locked`; return **401 INVALID_CREDENTIALS**. 5. On success: reset `failed_login_count=0`, `locked_until=NULL`; issue token pair; INSERT refresh row; log INFO `auth.login_success`; return **200**.

### 8.5 Token format (PyJWT, HS256, secret = `JWT_SECRET_KEY`)

| Claim | Access token | Refresh token |
|---|---|---|
| `sub` | user id as string | user id as string |
| `type` | `"access"` | `"refresh"` |
| `jti` | uuid4 | uuid4 (also stored in `refresh_tokens.jti`) |
| `iat` / `exp` | now / now + **15 min** (`JWT_ACCESS_TTL_MIN`) | now / now + **7 days** (`JWT_REFRESH_TTL_DAYS`) |

Decode always verifies signature + `exp` and asserts the expected `type`; wrong type ⇒ treated as invalid token.

### 8.6 Refresh flow with rotation + reuse detection (`POST /auth/refresh`)

1. Decode refresh JWT. Signature/exp/type failure ⇒ **401 AUTH_REFRESH_INVALID**. 2. Look up row by `jti`. Missing ⇒ **401 AUTH_REFRESH_INVALID**. 3. **If `revoked_at` is NOT NULL ⇒ token reuse detected:** revoke ALL of that user's refresh tokens (`UPDATE ... SET revoked_at=now WHERE user_id=? AND revoked_at IS NULL`), log WARN `auth.refresh_reuse_detected`, return **401 AUTH_REFRESH_REUSED**. (Rationale: a replayed rotated token means theft; nuking the family forces re-login everywhere.) 4. If `expires_at <= now` ⇒ 401 AUTH_REFRESH_INVALID. 5. Rotate: set `revoked_at=now` on this row, issue a NEW pair, INSERT new refresh row, return **200** `{access_token, refresh_token, token_type:"bearer"}`.

### 8.7 Logout

- `POST /auth/logout` body `{refresh_token}` → decode; if valid & found, set `revoked_at=now`. Always **204**, even for unknown/expired tokens (logout must never fail visibly).
- `POST /auth/logout-all` (auth required) → revoke all the caller's active refresh tokens → **204**.

### 8.8 Frontend session handling (exact algorithms)

**Bootstrap (app load), runs once before routes render** (ProtectedRoute shows a full-screen `Spinner` until `is_bootstrapped`):
1. Read `refresh_token` from localStorage. None ⇒ mark bootstrapped, unauthenticated.
2. Call `/auth/refresh`. Success ⇒ store new access token in memory + new refresh in localStorage, then `GET /auth/me` → store user → bootstrapped, authenticated. Failure ⇒ clear storage → bootstrapped, unauthenticated.

**Axios response interceptor (401 handling), single-flight:**
1. If response is 401 AND request URL is not `/auth/login|register|refresh` AND the request hasn't been retried yet:
2. If a refresh is already in flight, `await` the shared promise; otherwise start one (module-level promise = the mutex) calling `/auth/refresh` with the stored refresh token.
3. Refresh success ⇒ update store + localStorage, set `Authorization` on the failed request, retry it once (mark `_retried=true`).
4. Refresh failure ⇒ `clearAuth()` (wipe store + localStorage), `toast.error("Session expired. Please sign in again.")`, redirect to `/login`. Concurrent queued requests all reject.
5. All other errors pass through the normalizer (§11.4).

**After change-password:** backend revokes all refresh tokens; frontend then calls `clearAuth()`, redirects to `/login`, toast success `"Password changed. Please sign in again."` (deliberate re-login, D-03 revocation model).

---

## 9. API GENERAL CONVENTIONS

- Base path: **`/api/v1`**. JSON only (`Content-Type: application/json`). Auth header: `Authorization: Bearer <access_token>`.
- IDs are integers. Timestamps are ISO-8601 UTC with `Z` (`"2026-07-12T09:31:00Z"`). Dates are `"YYYY-MM-DD"`. Months are `"YYYY-MM"` in query/body, expanded to first-of-month DATE internally. Money is a string with exactly 2 decimals (`"450.00"`, D-09); requests may send a JSON number or string — Pydantic coerces to `Decimal`.
- Pagination request: `page` (default 1, min 1) + `page_size` (default 20, min 1, max 100). Response envelope:

```json
{ "items": [...], "page": 1, "page_size": 20, "total_items": 135, "total_pages": 7 }
```

- Sorting: `sort_by` + `sort_dir` (`asc|desc`) with per-endpoint whitelists; ties always broken by `id DESC` for stable pages.
- Filtering: multiple filters combine with **AND**.
- Every response carries `X-Request-ID` (uuid4 hex set by middleware, §18).
- **Standard error sets** referenced by the endpoint tables below (full catalog in §11.2): **SET-AUTH** = 401 `AUTH_MISSING_TOKEN` | `AUTH_INVALID_TOKEN` | `AUTH_TOKEN_EXPIRED` (any protected endpoint). **SET-VAL** = 422 `VALIDATION_ERROR` (any endpoint with input). **500** `INTERNAL_ERROR` is possible everywhere and never listed per-endpoint.
- Rate limits (slowapi, keyed by client IP): `POST /auth/login` **10/min**, `POST /auth/register` **5/min**, `POST /auth/refresh` **20/min**. Exceeding ⇒ **429 RATE_LIMITED**. No limits elsewhere in v1.

## 10. ENDPOINT SPECIFICATIONS

Endpoint block template: **Method Path** — intent. Auth. Params/Body (+rules). Logic (numbered DB ops in order). Success (code + exact shape). Errors (beyond standard sets). Notes (logging/limits).

Shared response shapes (mirrored 1:1 in `types/api.types.ts`):

```jsonc
// UserOut
{ "id": 1, "email": "priya@example.com", "full_name": "Priya Sharma",
  "currency_code": "INR", "created_at": "2026-06-01T10:00:00Z" }
// CategoryOut
{ "id": 3, "name": "Food", "color": "#EF4444", "icon": "utensils",
  "is_default": true, "created_at": "...", "updated_at": "..." }
// ExpenseOut  (category embedded to avoid client joins)
{ "id": 101, "amount": "450.00", "expense_date": "2026-07-12",
  "note": "Lunch with team", "payment_method": "upi",
  "category": { "id": 3, "name": "Food", "color": "#EF4444", "icon": "utensils" },
  "created_at": "...", "updated_at": "..." }
// TokenPairOut
{ "access_token": "<jwt>", "refresh_token": "<jwt>", "token_type": "bearer", "user": { ...UserOut } }
```

### A. Auth — `app/api/v1/auth.py`

**A1 · POST /auth/register** — create account + defaults, auto-login. Auth: public. Body: `full_name` (2–100 after trim), `email` (EmailStr ≤255), `password` (§8.2). Logic: §8.3. Success: **201** TokenPairOut. Errors: 409 `EMAIL_TAKEN`; 429. Notes: rate 5/min; logs INFO `auth.registered` (user_id).

**A2 · POST /auth/login** — exchange credentials for tokens. Public. Body: `email`, `password` (both required, non-empty). Logic: §8.4. Success: **200** TokenPairOut. Errors: 401 `INVALID_CREDENTIALS`; 423 `ACCOUNT_LOCKED` (+`retry_after_seconds`); 429.

**A3 · POST /auth/refresh** — rotate refresh, new pair. Public (the token IS the credential). Body: `refresh_token` (non-empty string). Logic: §8.6. Success: **200** `{access_token, refresh_token, token_type}` (no user). Errors: 401 `AUTH_REFRESH_INVALID`; 401 `AUTH_REFRESH_REUSED`; 429.

**A4 · POST /auth/logout** — revoke one refresh token. Public by design (works even with expired access). Body: `refresh_token`. Logic: §8.7. Success: **204** always.

**A5 · POST /auth/logout-all** — revoke all sessions. Auth required. No body. Success: **204**. Notes: logs INFO `auth.logout_all`.

**A6 · GET /auth/me** — current user. Auth required. Success: **200** UserOut.

**A7 · PATCH /auth/me** — update profile. Auth required. Body (all optional, absent = unchanged): `full_name` (2–100 trim), `currency_code` (one of SUPPORTED_CURRENCIES §13.8). `{}` ⇒ 200 unchanged (idempotent). Success: **200** UserOut. Errors: SET-VAL.

**A8 · POST /auth/change-password** — rotate credential. Auth required. Body: `current_password`, `new_password` (policy §8.2; must differ from current). Logic: 1) verify current via bcrypt ⇒ mismatch **400 CURRENT_PASSWORD_INCORRECT**; 2) hash+update; 3) revoke ALL refresh tokens; 4) **204**. Notes: logs INFO `auth.password_changed`; frontend behavior §8.8.

### B. Categories — `app/api/v1/categories.py` (all require auth)

**B1 · GET /categories** — all active categories, `ORDER BY name ASC`. No params. Success: **200** `{"items": [CategoryOut, ...]}` (not paginated — a user has dozens at most).

**B2 · POST /categories** — create. Body: `name` (1–50 after trim), `color` (regex `^#[0-9A-Fa-f]{6}$`), `icon` (must be in ICON_SET §13.8 ⇒ else 422 field error `"Pick an icon from the list"`). Logic: 1) trim name; 2) case-insensitive uniqueness check among caller's **active** categories ⇒ dup **409 CATEGORY_NAME_TAKEN**; 3) INSERT (`is_default=0`). Success: **201** CategoryOut.

**B3 · PATCH /categories/{category_id}** — edit. Path: int. Body: any of `name|color|icon`, same rules; name-uniqueness check excludes the row itself. Logic: fetch active row scoped to user ⇒ missing **404 CATEGORY_NOT_FOUND**; apply; return. Success: **200** CategoryOut. Errors: 409 `CATEGORY_NAME_TAKEN`.

**B4 · DELETE /categories/{category_id}** — soft delete, guarded (D-16). Logic: 1) fetch active row (user-scoped) ⇒ 404; 2) `SELECT COUNT(*)` active expenses with this category ⇒ if >0 **409 CATEGORY_IN_USE** message `"This category is used by N expenses. Move or delete those expenses first."`, `details: {"expense_count": N}`; 3) set `deleted_at=now`; 4) hard-DELETE this category's `budgets` rows (same txn). Success: **204**.

### C. Expenses — `app/api/v1/expenses.py` (all require auth)

**C1 · GET /expenses** — paginated, filtered, sorted list. Query params:

| Param | Type/default | Rule |
|---|---|---|
| page / page_size | int 1 / int 20 | §9 bounds |
| category_id | int, optional | invalid/foreign id simply matches nothing (filter, not lookup) |
| start_date / end_date | date, optional | inclusive on both ends; `start_date <= end_date` else 422 cross-field on `end_date`: "End date must be on or after start date" |
| q | string ≤100, optional | trimmed; `note LIKE '%q%'` case-insensitive; `%`/`_` in input escaped |
| payment_method | enum, optional | one of §13.8 |
| min_amount / max_amount | decimal, optional | `min <= max` else 422 on `max_amount` |
| sort_by | `expense_date` (default) \| `amount` \| `created_at` | whitelist else 422 |
| sort_dir | `desc` (default) \| `asc` | — |

Logic: one filtered COUNT + one page SELECT with `selectinload(category)` (no N+1, §19); always `AND deleted_at IS NULL AND user_id=:uid`; tiebreak `id DESC`. Success: **200** pagination envelope of ExpenseOut.

**C2 · POST /expenses** — log an expense. Body: `amount` (Decimal, >0, ≤99999999.99, max 2dp — violations are field-level 422s: "Enter an amount above 0", "Amount is too large", "Use at most 2 decimal places"), `expense_date` (≤ today, D-22 ⇒ "Date can't be in the future"), `category_id` (int — must be an **active category owned by caller** ⇒ else **404 CATEGORY_NOT_FOUND**), `note` (optional ≤255; trimmed; empty string→null), `payment_method` (optional, default `"other"`). Logic: validate category; INSERT; re-select with category. Success: **201** ExpenseOut.

**C3 · GET /expenses/{expense_id}** — single active expense (user-scoped). Success: **200** ExpenseOut. Errors: **404 EXPENSE_NOT_FOUND** (also for soft-deleted / other users' rows).

**C4 · PATCH /expenses/{expense_id}** — partial edit. Body: any subset of C2's fields, same rules (`category_id` re-validated if present). `{}` ⇒ 200 unchanged. Success: **200** ExpenseOut. Errors: 404 `EXPENSE_NOT_FOUND`; 404 `CATEGORY_NOT_FOUND`.

**C5 · DELETE /expenses/{expense_id}** — soft delete. Sets `deleted_at=now`. Success: **204**. Errors: 404 `EXPENSE_NOT_FOUND` (idempotence: second delete is a 404 — deliberate, tells the truth).

### D. Budgets — `app/api/v1/budgets.py` (all require auth)

**D1 · GET /budgets?month=YYYY-MM** — budget status board. Query: `month` optional, default = current month; format `^\d{4}-(0[1-9]|1[0-2])$` else 422. Logic: 1) all active categories; 2) LEFT-join budgets for that month; 3) per-category active-expense SUM for that calendar month; 4) compute per item — `spent`; when budget set: `remaining = amount − spent` (may be negative), `percent_used = round(spent/amount*100, 1)`, `status = "over"` if percent>100 else `"warning"` if ≥80 else `"ok"`; when unset: `budget_amount:null, remaining:null, percent_used:null, status:"none"`. Sort: budgeted first by percent_used desc, then unbudgeted by name. Success: **200**

```json
{ "month": "2026-07",
  "items": [ { "category_id": 3, "name": "Food", "color": "#EF4444", "icon": "utensils",
               "budget_amount": "8000.00", "spent": "5200.00", "remaining": "2800.00",
               "percent_used": 65.0, "status": "ok" } ] }
```

**D2 · PUT /budgets/{category_id}** — upsert (idempotent by design ⇒ PUT). Body: `month` `"YYYY-MM"`, `amount` (>0, ≤99999999.99, ≤2dp). Logic: validate active owned category ⇒ 404 `CATEGORY_NOT_FOUND`; INSERT or UPDATE the unique (user, category, month) row. Success: **200** `{"category_id":3,"month":"2026-07","amount":"8000.00"}`.

**D3 · DELETE /budgets/{category_id}?month=YYYY-MM** — remove a budget (month required). Hard delete. Success: **204**. Errors: **404 BUDGET_NOT_FOUND** if no row.

### E. Analytics — `app/api/v1/analytics.py` (all require auth; all computed over **active** expenses only; all SUMs in SQL returning Decimal; rounding §16.5)

**E1 · GET /analytics/summary?month=YYYY-MM** (default current). Returns:

```json
{ "month": "2026-07", "total_spent": "12345.50", "expense_count": 42,
  "daily_average": "398.24",
  "top_category": { "category_id": 3, "name": "Food", "color": "#EF4444", "total": "5200.00" },
  "budget": { "total_budget": "20000.00", "total_spent": "12345.50", "percent_used": 61.7 } }
```

Rules: `daily_average = total / days` where days = days elapsed incl. today for current month, full month length for past months; `top_category` null when no expenses; `budget` null when no budgets that month; percent 1dp.

**E2 · GET /analytics/by-category?start_date&end_date** (defaults = current month bounds; `start<=end` else 422). Returns `{"start_date","end_date","total":"…","items":[{category_id,name,color,total,expense_count,percent}]}` sorted by total desc; `percent` = share of total, 1dp; categories with zero spend omitted; empty range ⇒ `total:"0.00", items:[]`.

**E3 · GET /analytics/trend?months=N** (int 1–24, default 6; else 422). Last N calendar months **including current**, chronological, **zero-filled** (`"total":"0.00"` for silent months): `{"items":[{"month":"2026-02","total":"9100.00"}, …]}`.

**E4 · GET /analytics/compare?month=YYYY-MM** (default current) — vs previous calendar month, with spike flags (F-07). Item per category active in **either** month:

```json
{ "month": "2026-07", "previous_month": "2026-06",
  "flag_rule": { "ratio": 1.3, "min_delta": "500.00" },
  "items": [ { "category_id": 3, "name": "Food", "color": "#EF4444",
               "current_total": "5200.00", "previous_total": "3800.00",
               "change_amount": "1400.00", "change_percent": 36.8, "flagged": true } ] }
```

Rules: `change_amount = current − previous`; `change_percent = change/previous*100` (1dp) — **null when previous is 0**; **flagged = previous > 0 AND current ≥ previous × 1.3 AND (current − previous) ≥ 500** (constants `SPIKE_RATIO=Decimal("1.3")`, `SPIKE_MIN_DELTA=Decimal("500")` in `core/config.py`); sort flagged first, then by current_total desc.

### F. Health — **GET /health** (public, no `/api/v1` auth dependencies beyond router prefix — path IS `/api/v1/health`). Runs `SELECT 1`. DB ok ⇒ **200** `{"status":"ok","database":"ok","version":"1.0.0","time":"<utc iso>"}`; DB failure ⇒ **503** `{"status":"degraded","database":"error", …}`. Never requires auth; never rate-limited.

---

## 11. ERROR HANDLING CONTRACT

### 11.1 Canonical error envelope (every non-2xx response, no exceptions)

```json
{ "error": {
    "code": "CATEGORY_IN_USE",
    "message": "This category is used by 34 expenses. Move or delete those expenses first.",
    "details": { "expense_count": 34 },
    "request_id": "9f2c1a7e4b0d4f0a"
} }
```

`details` is `null`, an object, or — for `VALIDATION_ERROR` only — an array of `{ "field": "amount", "message": "Enter an amount above 0" }` where `field` is the dotted snake_case field name (`body.amount` → `"amount"`; query params keep their name).

### 11.2 Error catalog (complete)

| Code | HTTP | Trigger |
|---|---|---|
| VALIDATION_ERROR | 422 | Any field/cross-field rule in §12 fails |
| AUTH_MISSING_TOKEN | 401 | Protected route, no/blank `Authorization` header |
| AUTH_INVALID_TOKEN | 401 | Bad signature, malformed, wrong `type` claim |
| AUTH_TOKEN_EXPIRED | 401 | Access token `exp` passed |
| AUTH_REFRESH_INVALID | 401 | Refresh token bad/unknown/expired (§8.6 steps 1,2,4) |
| AUTH_REFRESH_REUSED | 401 | Rotated token replayed (§8.6 step 3) |
| INVALID_CREDENTIALS | 401 | Login: unknown email OR wrong password (identical body) |
| ACCOUNT_LOCKED | 423 | Login during lockout; `details.retry_after_seconds` int |
| EMAIL_TAKEN | 409 | Register with existing email |
| CURRENT_PASSWORD_INCORRECT | 400 | Change-password step 1 fails |
| CATEGORY_NOT_FOUND | 404 | Category id not active/owned (B3, B4, C2, C4, D2) |
| CATEGORY_NAME_TAKEN | 409 | Active duplicate name (B2, B3) |
| CATEGORY_IN_USE | 409 | Guarded delete (B4); `details.expense_count` |
| EXPENSE_NOT_FOUND | 404 | Expense id not active/owned (C3–C5) |
| BUDGET_NOT_FOUND | 404 | D3 with no matching row |
| RATE_LIMITED | 429 | slowapi window exceeded (§9) |
| NOT_FOUND | 404 | Unmatched route/method |
| INTERNAL_ERROR | 500 | Any unhandled exception |
| NETWORK_ERROR | — | **Frontend-synthesized only** (no HTTP response received) |

### 11.3 Backend implementation (exact handlers in `app/main.py` + `core/exceptions.py`)

`AppError(code: str, message: str, status: int, details: dict | None = None)` is the base; subclasses per code above (e.g. `CategoryInUseError(expense_count)`). Mapping table:

| Raised | → HTTP | → code | Logged as |
|---|---|---|---|
| `AppError` subclass | its `status` | its `code` | INFO (4xx) with code, path, user_id |
| `RequestValidationError` (FastAPI) | 422 | VALIDATION_ERROR | INFO, field list |
| `jwt.ExpiredSignatureError` (in deps) | 401 | AUTH_TOKEN_EXPIRED | INFO |
| `jwt.InvalidTokenError` | 401 | AUTH_INVALID_TOKEN | INFO |
| `sqlalchemy IntegrityError` | 500 | INTERNAL_ERROR | ERROR + stack (constraint hits mean a service check was bypassed — a bug, not user error) |
| `RateLimitExceeded` (slowapi) | 429 | RATE_LIMITED | WARN |
| anything else | 500 | INTERNAL_ERROR | ERROR + full stack + request_id |

500 bodies never contain exception text — always the fixed message `"Something went wrong on our side. Try again."` Raw SQL/driver errors must never reach the client.

### 11.4 Frontend error normalization (`api/client.ts`)

Every axios rejection passes through `normalizeApiError(err): ApiError` where `ApiError = { status: number; code: string; message: string; details: unknown; request_id: string | null }`. No response object ⇒ `{ status: 0, code: "NETWORK_ERROR", message: "Can't reach the server. Check your connection and try again.", details: null, request_id: null }`. Timeout (15s) is a NETWORK_ERROR.

Display rules: **queries** never toast — pages render `ErrorState` (with `Ref: <request_id>` when present) and a retry button that calls `refetch()`. **Mutations** map `VALIDATION_ERROR` details onto form fields via `setError`; every other code shows `toast.error(message)`. There is no offline banner in v1 (documented omission — NETWORK_ERROR handling covers it).

---

## 12. VALIDATION MATRIX (single source for both Zod and Pydantic)

| Entity.field | Required | Type & bounds | Rule / regex | Error message (exact) |
|---|---|---|---|---|
| user.full_name | yes | string 2–100 (after trim) | any chars | "Enter your name (2–100 characters)" |
| user.email | yes | EmailStr ≤255 | RFC email; stored lowercase | "Enter a valid email" |
| user.password | yes | string 8–72 | `^(?=.*[A-Za-z])(?=.*\d).{8,72}$` | "Use 8+ characters with at least 1 letter and 1 number" |
| register.confirm_password | yes (client-only) | — | equals password | "Passwords don't match" |
| user.currency_code | optional | enum | one of SUPPORTED_CURRENCIES (§13.8) | "Pick a currency from the list" |
| change.current_password | yes | non-empty | — | "Enter your current password" |
| change.new_password | yes | as user.password | must differ from current | policy msg / "New password must be different" |
| category.name | yes | string 1–50 (after trim) | unique (case-insensitive) among caller's **active** categories — enforced in service (D-06), endpoints B2/B3 → 409 | "Enter a name (max 50 characters)" / 409: "You already have a category with this name." |
| category.color | yes (default provided) | string | `^#[0-9A-Fa-f]{6}$` | "Pick a color" |
| category.icon | yes (default provided) | enum | member of ICON_SET | "Pick an icon from the list" |
| expense.amount | yes | Decimal | > 0, ≤ 99999999.99, ≤ 2 decimal places | "Enter an amount above 0" / "Amount is too large" / "Use at most 2 decimal places" |
| expense.expense_date | yes | date | ≤ today (server UTC date) — D-22 | "Date can't be in the future" |
| expense.category_id | yes | int > 0 | must be active + owned → else 404 CATEGORY_NOT_FOUND (C2/C4) | — |
| expense.note | no | string ≤255, trimmed, ""→null | any chars | "Keep the note under 255 characters" |
| expense.payment_method | no (default "other") | enum | one of PAYMENT_METHODS keys | "Pick a payment method" |
| budget.month | yes | string | `^\d{4}-(0[1-9]|1[0-2])$` | "Use the YYYY-MM format" |
| budget.amount | yes | Decimal | same bounds as expense.amount | same messages |
| list.start_date/end_date | no | date | cross-field: start ≤ end (C1, E2) → 422 on end field | "End date must be on or after start date" |
| list.min/max_amount | no | Decimal ≥0 | cross-field: min ≤ max (C1) → 422 on max_amount | "Max must be at least min" |
| list.q | no | string ≤100 trimmed | `%`/`_` escaped before LIKE | "Keep search under 100 characters" |
| list.page / page_size | no | int | ≥1 / 1–100 | FastAPI bounds → VALIDATION_ERROR |
| list.sort_by / sort_dir | no | enum | C1 whitelist / `asc\|desc` | VALIDATION_ERROR |
| analytics.months | no | int | 1–24 (E3) | VALIDATION_ERROR |

Client (Zod) validates for UX; server (Pydantic + services) is authoritative — **every rule above exists on the server even when the client also checks it.**

---

## 13. FRONTEND ARCHITECTURE

### 13.1 Route table (`routes/router.tsx`, all pages `React.lazy`)

| Path | Page | Guard | Notes |
|---|---|---|---|
| /login | LoginPage | public; authed → redirect "/" | |
| /register | RegisterPage | public; authed → redirect "/" | |
| / | DashboardPage | ProtectedRoute | inside AppShell layout route |
| /expenses | ExpensesPage | ProtectedRoute | query params §13.6 + `add=1` opens create modal |
| /categories | CategoriesPage | ProtectedRoute | |
| /budgets | BudgetsPage | ProtectedRoute | |
| /settings | SettingsPage | ProtectedRoute | |
| * | NotFoundPage | public | §15.8 |

`ProtectedRoute`: while `!is_bootstrapped` render full-screen `Spinner`; if unauthenticated `<Navigate to="/login" state={{from: location.pathname + location.search}} replace/>`; else render `<AppShell><Outlet/></AppShell>`.

### 13.2 Axios client contract (`api/client.ts` — the only file that imports axios)

- `baseURL = import.meta.env.VITE_API_BASE_URL + "/api/v1"`, `timeout: 15000`.
- Request interceptor: attach `Authorization: Bearer <access>` from `auth.store` when present.
- Response interceptor: §8.8 single-flight 401 algorithm, then `normalizeApiError` (§11.4) — components only ever see `ApiError`.
- Feature modules export typed functions only, e.g. `expenses.api.ts`: `listExpenses(params: ExpenseListParams): Promise<Page<ExpenseOut>>`, `createExpense(body: ExpenseCreate): Promise<ExpenseOut>`, `updateExpense(id, body)`, `deleteExpense(id)`. No component calls axios directly.

### 13.3 TanStack Query configuration

`lib/queryClient.ts` defaults: `staleTime: 30_000`, `refetchOnWindowFocus: false`, queries `retry: (count, err) => (err.status === 0 || err.status >= 500) && count < 1`, mutations `retry: 0`.

`lib/queryKeys.ts` (only place keys are written):

```ts
export const queryKeys = {
  me: ["auth", "me"] as const,
  categories: ["categories"] as const,
  expenses: (f: ExpenseListParams) => ["expenses", f] as const,
  budgets: (month: string) => ["budgets", month] as const,
  summary: (month: string) => ["analytics", "summary", month] as const,
  byCategory: (s: string, e: string) => ["analytics", "by-category", s, e] as const,
  trend: (n: number) => ["analytics", "trend", n] as const,
  compare: (month: string) => ["analytics", "compare", month] as const,
};
```

Invalidation matrix (run in mutation `onSuccess`):

| Mutation | Invalidate prefixes |
|---|---|
| expense create / update / delete | `["expenses"]`, `["analytics"]`, `["budgets"]` |
| category create | `["categories"]` |
| category update / delete | `["categories"]`, `["expenses"]` (embedded category data), `["analytics"]`, `["budgets"]` |
| budget put / delete | `["budgets"]`, `["analytics"]` |
| profile PATCH | `["auth","me"]` + `auth.store.setUser(updated)` |

No optimistic updates anywhere in v1 (deliberate: pessimistic + spinners is simpler to debug; invalidation is instant at this scale).

### 13.4 Zustand auth store (`features/auth/auth.store.ts`) — the ONLY Zustand store in v1

```ts
type AuthState = {
  user: UserOut | null;
  access_token: string | null;        // memory only (D-04)
  is_bootstrapped: boolean;
  setAuth: (t: {access_token: string; refresh_token: string; user?: UserOut}) => void; // writes refresh to localStorage key "et_refresh_token"
  setUser: (u: UserOut) => void;
  clearAuth: () => void;              // wipes store + localStorage key
  markBootstrapped: () => void;
};
```

Rule: no server *collections* ever live in Zustand — lists/analytics belong to React Query (D-12).

### 13.5 Forms pattern (every form identical)

React Hook Form `useForm({ resolver: zodResolver(schema), mode: "onTouched" })` — errors appear on blur, revalidate on change. Zod schemas live in `<feature>.schemas.ts` and mirror §12 messages exactly. Submit buttons stay enabled; on invalid submit RHF focuses the first invalid field. `isSubmitting` drives Button `isLoading` and Modal `dismissable={false}`. Server 422 → `details[]` mapped with `setError(field, {message})`; unknown fields fall back to `toast.error`.

### 13.6 Expenses URL state (`useExpenseFilters` hook)

| Param | Maps to | Absent means |
|---|---|---|
| q | search text | "" |
| category_id | category select | all |
| start_date / end_date | date range (custom or preset-derived) | all time |
| payment_method | payment select | all |
| min_amount / max_amount | amount inputs | none |
| sort_by / sort_dir | table sort | expense_date / desc |
| page | pagination | 1 |
| add | "1" ⇒ create modal open | closed |

Rules: defaults are **omitted** from the URL; every write uses `setSearchParams(..., { replace: true })`; changing any filter or sort deletes `page`; invalid values found on load are silently dropped to defaults; the hook returns `{filters, setFilter, clearFilters, apiParams}` and is the single reader/writer of search params on the page. Search and amount inputs debounce 400ms via `useDebounce` before writing.

### 13.7 Formatting contracts (`lib/format.ts`)

- `formatMoney(amount: string|number, currency: CurrencyCode): string` → `Intl.NumberFormat` with locale map `{INR:"en-IN", USD:"en-US", EUR:"en-IE", GBP:"en-GB", AED:"en-AE", SGD:"en-SG"}`, `style:"currency"`; `"450"` + INR → `₹450.00`.
- `formatDate(d: string): string` → dayjs → `"12 Jul 2026"` (`DD MMM YYYY`).
- `formatMonth(m: string): string` → `"July 2026"`; `currentMonth(): string` → `"2026-07"`; `shiftMonth(m, delta)`; `monthBounds(m): {start_date, end_date}`.
- `today(): string` → `"YYYY-MM-DD"` local date (used for date input max/default).

### 13.8 Constants (`lib/constants.ts` — exact values)

```ts
export const PAYMENT_METHODS = [
  { value: "cash", label: "Cash" }, { value: "upi", label: "UPI" },
  { value: "card", label: "Card" }, { value: "netbanking", label: "Net banking" },
  { value: "other", label: "Other" },
] as const;

export const ICON_SET = ["utensils","car","home","zap","clapperboard","shopping-bag",
  "heart-pulse","tag","plane","book-open","gamepad-2","gift"] as const;   // lucide names
// constants.ts also exports ICON_COMPONENTS: Record<IconName, LucideIcon> mapping each
// name to its imported lucide-react component (Utensils, Car, Home, Zap, Clapperboard,
// ShoppingBag, HeartPulse, Tag, Plane, BookOpen, Gamepad2, Gift).

export const COLOR_PALETTE = ["#EF4444","#F97316","#F59E0B","#84CC16","#10B981","#14B8A6",
  "#06B6D4","#3B82F6","#6366F1","#8B5CF6","#EC4899","#64748B"] as const;

export const SUPPORTED_CURRENCIES = ["INR","USD","EUR","GBP","AED","SGD"] as const;
```

The backend mirrors `ICON_SET`, `PAYMENT_METHODS` keys, and `SUPPORTED_CURRENCIES` in `app/core/config.py` — if you change one side, change both (noted in code comments on both sides).

---

## 14. SHARED COMPONENT INVENTORY (`components/ui` unless noted)

All interactive elements show `focus-visible:ring-2 ring-indigo-500 ring-offset-2`. Props listed are the complete public API.

- **Button** `{variant?: "primary"|"secondary"|"danger"|"ghost"; size?: "sm"|"md"; isLoading?: boolean; leftIcon?: LucideIcon; type?: "button"|"submit"; disabled?; onClick?; className?; children}` — primary `bg-indigo-600 hover:bg-indigo-700 text-white`, secondary `border border-slate-300 bg-white hover:bg-slate-50`, danger `bg-red-600 hover:bg-red-700 text-white`, ghost `text-slate-600 hover:bg-slate-100`. `isLoading` ⇒ spinner replaces `leftIcon`, button disabled, label remains (no width jump).
- **IconButton** `{label: string /* required aria-label */; icon: LucideIcon; variant?: "ghost"|"danger"; size?: "sm"|"md"; onClick; disabled?}` — square `rounded-lg`; danger hover `text-red-600 bg-red-50`.
- **Input / PasswordInput / Select / DateInput / Textarea** — all `forwardRef` (RHF `register`-compatible) with `{label: string; error?: string; hint?: string; id: string}` + native props. Error ⇒ `border-red-500` + `aria-invalid` + message `text-sm text-red-600 mt-1` linked via `aria-describedby`. PasswordInput adds an eye toggle IconButton (`label` "Show password"/"Hide password"). Select takes `options: {value: string; label: string}[]` + `placeholder`. DateInput is native `type="date"` (accepts `max`). Textarea takes `maxLength` + `showCount` (renders `12/255`).
- **Modal** `{isOpen; onClose; title: string; size?: "sm"|"md"; dismissable?: boolean /* default true */; footer?: ReactNode; children}` — portal; backdrop `bg-slate-900/50`; panel `rounded-xl bg-white p-6 w-full max-w-md (sm) | max-w-lg (md)`; `role="dialog" aria-modal="true" aria-labelledby`; focus trapped; initial focus = first focusable; focus returns to trigger on close; Escape and backdrop-click call `onClose` only when `dismissable`; body scroll locked while open.
- **ConfirmDialog** `{isOpen; onClose; onConfirm; title; body: ReactNode; confirmLabel: string; confirmVariant?: "danger"|"primary"; isLoading?}` — Modal size sm; footer = Cancel (ghost, left) + confirm (right). For `danger`, initial focus is Cancel and Enter does **not** auto-confirm (destructive safety).
- **Badge** `{color?: "slate"|"emerald"|"amber"|"red"|"indigo"; children}` — `rounded-full px-2 py-0.5 text-xs font-medium` tinted bg/text.
- **ProgressBar** `{percent: number|null; status: "ok"|"warning"|"over"|"none"}` — track `h-2 rounded-full bg-slate-100`; fill width `min(percent,100)%`, color emerald-500/amber-500/red-500; `role="progressbar" aria-valuenow`.
- **Pagination** `{page; total_pages; total_items; page_size; onPageChange}` — left text `Showing 1–20 of 135`; right: Prev (ChevronLeft), numbered buttons `1 … p-1 [p] p+1 … last` (current `aria-current="page"` indigo), Next. Prev/Next disabled at bounds.
- **EmptyState** `{icon: LucideIcon; title; description; action?: ReactNode}` — centered, icon in `bg-slate-100 rounded-full p-3 text-slate-400`.
- **ErrorState** `{message?: string; request_id?: string|null; onRetry: () => void}` — title "Something went wrong", default message "We couldn't load this. Try again.", Button secondary "Try again", small `Ref: <request_id>` when present.
- **Skeleton** `{className}` — `animate-pulse rounded bg-slate-200`.
- **Spinner** `{size?: "sm"|"md"|"lg"}` — Loader2 icon `animate-spin`.
- Domain (`components/domain`): **CategoryBadge** `{name; color; icon?: IconName}` — 2.5px color dot (+ optional icon) + name; **MoneyText** `{amount: string; currency: CurrencyCode; className?}` — `tabular-nums`, uses `formatMoney`; **StatCard** `{label; value; sub?; icon: LucideIcon; isLoading?}` — card with small uppercase label, `text-3xl font-semibold tabular-nums` value, icon in tinted square top-right; skeleton layout when loading.
- Layout (`components/layout`): **PageHeader** `{title; description?; action?: ReactNode}`; AppShell/Sidebar/Topbar/MobileDrawer per §15.0.
- **Toasts**: `<Toaster position="top-right" toastOptions={{duration: 3500, error: {duration: 5000}}}/>` mounted once in `main.tsx`. Only mutations trigger toasts; copy is fixed in §15.

---

## 11. ERROR HANDLING CONTRACT

### 11.1 Canonical envelope (every non-2xx JSON response)

```json
{ "error": { "code": "CATEGORY_NAME_TAKEN",
             "message": "You already have a category named \"Food\".",
             "details": null,
             "request_id": "9f1c2e4a1b7d4c3daabbccdd11223344" } }
```

`code` is a stable machine-readable slug (frontend switches on this, never on `message`). `message` is safe to show the user as-is. `details` is an object or `null`, shape varies by code (documented per code below). `request_id` matches the `X-Request-ID` response header, for support/debugging correlation.

### 11.2 Error code catalog

| Code | HTTP | Meaning | `details` |
|---|---|---|---|
| `VALIDATION_ERROR` | 422 | One or more fields failed validation | `{"fields": {"amount": "Enter an amount above 0"}}` |
| `AUTH_MISSING_TOKEN` | 401 | No `Authorization` header on a protected route | null |
| `AUTH_INVALID_TOKEN` | 401 | Signature/format invalid | null |
| `AUTH_TOKEN_EXPIRED` | 401 | Access token `exp` passed | null |
| `INVALID_CREDENTIALS` | 401 | Login: unknown email or wrong password | null |
| `ACCOUNT_LOCKED` | 423 | Login: too many recent failures | `{"retry_after_seconds": 812}` |
| `AUTH_REFRESH_INVALID` | 401 | Refresh token unknown/expired/malformed | null |
| `AUTH_REFRESH_REUSED` | 401 | Rotation reuse detected, whole family revoked | null |
| `EMAIL_TAKEN` | 409 | Register: email already active | null |
| `CURRENT_PASSWORD_INCORRECT` | 400 | Change-password: wrong current password | null |
| `CATEGORY_NAME_TAKEN` | 409 | Duplicate active category name for this user | null |
| `CATEGORY_NOT_FOUND` | 404 | Category missing / soft-deleted / not owned | null |
| `CATEGORY_IN_USE` | 409 | Delete blocked by active expenses | `{"expense_count": 4}` |
| `EXPENSE_NOT_FOUND` | 404 | Expense missing / soft-deleted / not owned | null |
| `BUDGET_NOT_FOUND` | 404 | No budget row for that category+month | null |
| `RATE_LIMITED` | 429 | Too many requests to a limited endpoint | `{"retry_after_seconds": 42}` |
| `INTERNAL_ERROR` | 500 | Unhandled exception | null (never leaks internals) |

### 11.3 Backend exception → response mapping

- `app/core/exceptions.py` defines `AppError(status_code, code, message, details=None)` and subclasses (`NotFoundError`, `ConflictError`, `AuthError`, `LockedError`, `RateLimitError`) — services raise these, **never** `HTTPException`.
- `main.py` registers exception handlers:
  - `AppError` → its own envelope, its own status.
  - `RequestValidationError` (Pydantic/FastAPI) → **422 VALIDATION_ERROR**, `details.fields` built by walking `exc.errors()` and mapping each `loc[-1]` to a human message (never expose Pydantic's raw `msg`/`type` internals to the client — those go to logs only).
  - `IntegrityError` (SQLAlchemy, e.g. a race on the app-level uniqueness check) → mapped to the closest domain `ConflictError`, never surfaced as a raw SQL/database error.
  - `Exception` (catch-all) → **500 INTERNAL_ERROR**, full traceback logged at `error` level with `request_id`; response body never includes the traceback or exception message.
- 401 vs 403: this API **never returns 403**. Missing/expired/invalid auth ⇒ 401 (SET-AUTH). Accessing another user's resource ⇒ 404 (§8.1) — this is a deliberate choice, not an omission.

### 11.4 Frontend error handling

- `api/client.ts` normalizes every axios error into `{code, message, details, status}`, falling back to `{code:"NETWORK_ERROR", message:"Can't reach the server. Check your connection and try again."}` when there's no response (offline/timeout) — this triggers an `ErrorState` with a **Retry** button rather than a toast, wherever the failing call is a page's primary data fetch.
- Mutation errors (add/edit/delete) → `toast.error(message)` from the envelope, except: `VALIDATION_ERROR` responses to a form submission are **not** toasted — they're mapped field-by-field with `setError(field, {message})` (React Hook Form) so the user sees inline errors, matching where they're looking.
- `INTERNAL_ERROR` / anything unmapped → toast with a fixed generic copy: `"Something went wrong. Please try again."` (never show `INTERNAL_ERROR` internals to the user).

---

## 12. VALIDATION MATRIX (every field, every rule, single source of truth — Zod and Pydantic must both encode exactly this)

| Field | Required | Type/Length | Rule | Client error copy |
|---|---|---|---|---|
| `full_name` | yes (register), optional (profile) | string, 2–100 after trim | letters/spaces/`.`/`-`/`'` only | "Enter your full name" / "Name must be 2–100 characters" |
| `email` | yes | string ≤255 | RFC-shape email, lowercased | "Enter a valid email address" |
| `password` | yes | string 8–72 | ≥1 letter and ≥1 digit (§8.2) | "Password needs 8+ characters with a letter and a number" |
| `current_password` / `new_password` | yes | as above | `new_password != current_password` | "New password must be different from your current password" |
| `currency_code` | optional | CHAR(3) | one of SUPPORTED_CURRENCIES (§13.8) | "Choose a supported currency" |
| `category.name` | yes | 1–50 after trim | unique among caller's active categories (case-insensitive) | "You already have a category named \"X\"" |
| `category.color` | yes | 7 chars | `^#[0-9A-Fa-f]{6}$` | "Pick a color from the palette" |
| `category.icon` | yes | string | one of ICON_SET (§13.8) | "Pick an icon from the list" |
| `expense.amount` | yes | Decimal | `> 0`, `<= 99999999.99`, ≤2 decimal places | "Enter an amount above 0" / "Amount is too large" / "Use at most 2 decimal places" |
| `expense.expense_date` | yes | date | `<= today` (D-22) | "Date can't be in the future" |
| `expense.category_id` | yes | int | must reference an active category owned by caller | (surfaces as 404 `CATEGORY_NOT_FOUND`, shown as a form-level error banner: "This category no longer exists. Refresh and try again.") |
| `expense.note` | optional | ≤255 after trim | empty string → null | "Note is too long (max 255 characters)" |
| `expense.payment_method` | optional | enum | one of §13.8, default `other` | "Choose a valid payment method" |
| `budget.amount` | yes | Decimal | `> 0`, `<= 99999999.99`, ≤2dp | "Enter a budget above 0" |
| `budget.month` | yes | string | `^\d{4}-(0[1-9]|1[0-2])$` | "Choose a valid month" |
| `expenses` list `q` | optional | ≤100 after trim | `%`/`_` escaped before LIKE | "Search text is too long" |
| `expenses` list `start_date`/`end_date` | optional | date | `start <= end` | "End date must be on or after start date" |
| `expenses` list `min_amount`/`max_amount` | optional | Decimal | `min <= max` | "Maximum amount must be at least the minimum" |
| `expenses` list `sort_by` | optional | enum | `expense_date`\|`amount`\|`created_at` | (invalid → 422, not user-facing; UI never sends invalid values) |
| `page` / `page_size` | optional | int | `page>=1`; `1<=page_size<=100` | (clamped client-side before request) |

Cross-field/cross-entity validations are all listed above inline where they occur (each names the exact endpoint that enforces it, per §10).

---

## 13. FRONTEND ARCHITECTURE

### 13.1 Routing table (`routes/router.tsx`, `createBrowserRouter`, every page `React.lazy`-loaded)

| Path | Page | Guard | Notes |
|---|---|---|---|
| `/login` | LoginPage | public-only (redirect `/` if authed) | |
| `/register` | RegisterPage | public-only | |
| `/` | DashboardPage | protected | index route inside `AppShell` |
| `/expenses` | ExpensesPage | protected | filters live in URL query params (§13.6) |
| `/categories` | CategoriesPage | protected | |
| `/budgets` | BudgetsPage | protected | `?month=YYYY-MM` optional |
| `/settings` | SettingsPage | protected | |
| `*` | NotFoundPage | protected | any unknown authed path |

Unauthenticated user hitting a protected path directly → `ProtectedRoute` redirects to `/login?next=<path>`, login success returns them to `next`.

### 13.2 Axios instance & interceptors (`api/client.ts`)

```ts
export const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL, timeout: 15000 });
// request interceptor: attach `Authorization: Bearer <access_token>` from the auth store (if present)
// response interceptor: 401 handling per §8.8; all errors passed through normalizeError() (§11.4)
```

`client.ts` is the **only** file that imports `axios`; every `<feature>.api.ts` imports `api` from here and returns typed promises (`Promise<ExpenseOut>`, etc.) — no component ever calls `axios` or `api` directly.

### 13.3 TanStack Query setup

`lib/queryClient.ts` defaults: `staleTime: 30_000`, `refetchOnWindowFocus: false`, `retry: (count, err) => err.status >= 500 && count < 2` (never retry 4xx).

`lib/queryKeys.ts` — the **only** place query keys are constructed:

```ts
export const queryKeys = {
  me: ["me"] as const,
  categories: ["categories"] as const,
  expenses: (filters: ExpenseFilters) => ["expenses", filters] as const,
  expense: (id: number) => ["expenses", id] as const,
  budgets: (month: string) => ["budgets", month] as const,
  analyticsSummary: (month: string) => ["analytics", "summary", month] as const,
  analyticsByCategory: (start: string, end: string) => ["analytics", "byCategory", start, end] as const,
  analyticsTrend: (months: number) => ["analytics", "trend", months] as const,
  analyticsCompare: (month: string) => ["analytics", "compare", month] as const,
};
```

Invalidation matrix (what a mutation invalidates, run in its `onSuccess`):

| Mutation | Invalidates |
|---|---|
| Create/update/delete expense | `["expenses"]` (all filter variants), `["analytics"]` (all), `["budgets", currentMonth]` |
| Create/update/delete category | `["categories"]`, `["expenses"]` (embeds category), `["budgets", currentMonth]` |
| Upsert/delete budget | `["budgets", month]` |
| Change profile (currency) | `["me"]`, `["analytics"]` (money formatting) |

### 13.4 Zustand auth store (`features/auth/auth.store.ts`)

```ts
interface AuthState {
  user: UserOut | null;
  access_token: string | null;
  is_bootstrapped: boolean;
  setAuth: (user: UserOut, access_token: string, refresh_token: string) => void; // also writes refresh_token to localStorage
  clearAuth: () => void; // clears state + localStorage
}
```

No `persist` middleware — access token deliberately does not survive a reload (D-04); the bootstrap flow (§8.8) is what re-establishes a session from the stored refresh token.

### 13.5 Forms (React Hook Form + Zod, every form in the app)

`mode: "onTouched"` (validate on blur first, then on every change after a field has been touched — avoids yelling at the user before they've finished a field). Zod schema colocated per feature (`expenses.schemas.ts`) and **mirrors §12 exactly**. Server-side 422s are mapped with `setError(fieldName, {type:"server", message})` after submit; a top-level non-field error (e.g. stale `CATEGORY_NOT_FOUND`) renders as a red banner above the form's first field.

### 13.6 URL-persisted filter state (Expenses page)

`useExpenseFilters()` reads/writes `useSearchParams`: keys `page,page_size,category_id,start_date,end_date,q,payment_method,min_amount,max_amount,sort_by,sort_dir`. Any filter change **other than page** resets `page=1`. `q` is passed through `useDebounce(400)` before being written to the URL, so typing doesn't thrash the network or history. Reload/back-button restores exact filter state — no filter lives only in React state.

### 13.7 `lib/format.ts` contracts

```ts
formatMoney(amount: string, currencyCode: string): string   // Intl.NumberFormat(locale, {style:"currency", currency: currencyCode})
formatDate(iso: string): string                              // dayjs(iso).format("DD MMM YYYY")
monthLabel(yyyyMm: string): string                            // dayjs(yyyyMm+"-01").format("MMMM YYYY")
currentMonth(): string                                        // dayjs().format("YYYY-MM")
```

### 13.8 Shared constants (`lib/constants.ts`) — exact values, do not invent alternatives

```ts
export const PAYMENT_METHODS = [
  { value: "cash", label: "Cash" }, { value: "upi", label: "UPI" },
  { value: "card", label: "Card" }, { value: "netbanking", label: "Net banking" },
  { value: "other", label: "Other" },
] as const;

export const ICON_SET = [
  "utensils", "car", "home", "zap", "clapperboard", "shopping-bag",
  "heart-pulse", "tag", "plane", "book-open", "gamepad-2", "gift",
] as const; // all valid lucide-react icon names

export const COLOR_PALETTE = [
  "#EF4444","#F97316","#F59E0B","#84CC16","#10B981","#06B6D4",
  "#3B82F6","#6366F1","#8B5CF6","#D946EF","#EC4899","#64748B",
] as const;

export const SUPPORTED_CURRENCIES = ["INR","USD","EUR","GBP","AED","SGD"] as const;
```

---

## 14. COMPONENT INVENTORY (`components/ui`) — props for every shared primitive

| Component | Props | Notes |
|---|---|---|
| `Button` | `variant: "primary"\|"secondary"\|"danger"\|"ghost"`, `size?: "sm"\|"md"`, `isLoading?`, `disabled?`, standard button attrs | shows inline `Spinner` + keeps label when `isLoading` (never swaps to a bare spinner, avoids layout jump) |
| `IconButton` | `icon: LucideIcon`, `aria-label` (**required, no default**), `variant?`, `size?` | enforced required at the type level — icon-only controls must be labeled |
| `Input` / `Textarea` | `label`, `error?`, `hint?`, standard input/textarea attrs | error text rendered via `aria-describedby` |
| `PasswordInput` | same as `Input` + built-in show/hide toggle icon | |
| `Select` | `label`, `options: {value,label}[]`, `error?` | native `<select>` styled, not a custom listbox (simplicity, KISS) |
| `DateInput` | `label`, `value`, `onChange`, `max?` (used to enforce D-22 client-side) | wraps native `<input type="date">` |
| `Modal` | `isOpen`, `onClose`, `title`, `children` | focus-trapped, `Escape` and backdrop-click both call `onClose` |
| `ConfirmDialog` | `isOpen`, `title`, `body`, `confirmLabel`, `onConfirm`, `onCancel`, `isDanger?` | built on `Modal`; used for every delete |
| `Badge` | `color?`, `children` | small pill, used for payment method |
| `ProgressBar` | `percent: number`, `status: "ok"\|"warning"\|"over"\|"none"` | color maps to emerald/amber/red/slate-200 |
| `Spinner` / `Skeleton` | `size?` / `shape: "row"\|"card"\|"stat"` | Skeleton shapes match the real layout they replace |
| `Pagination` | `page`, `totalPages`, `onChange` | prev/next + page numbers, disables at bounds |
| `EmptyState` | `icon`, `title`, `body`, `actionLabel?`, `onAction?` | exact copy is specified per screen in §15 |
| `ErrorState` | `message`, `onRetry` | used when a page's primary query fails |

`components/domain`: `CategoryBadge` (`{name,color,icon}` → colored dot + name), `MoneyText` (`{amount,currencyCode,size?}` → `tabular-nums` formatted figure), `StatCard` (`{label,value,icon?,tone?}`).

Toasts (react-hot-toast, top-right): success duration **3500ms**, error duration **5000ms**. Exact copy given per action throughout §15.

---

## 15. SCREEN SPECIFICATIONS (every screen, complete — none omitted)

### 15.0 AppShell (wraps every protected route)

**Layout:** Desktop (>1024px): fixed left sidebar `w-60`, `bg-white border-r border-slate-200`, logo/wordmark top, nav links with lucide icons — Dashboard (`LayoutDashboard`, `/`), Expenses (`ReceiptText`, `/expenses`), Categories (`Tags`, `/categories`), Budgets (`Wallet`, `/budgets`), Settings (`Settings`, `/settings`); active link gets `bg-indigo-50 text-indigo-600` + left accent bar. Topbar `h-14 border-b` shows page title (left) and a user menu (right: avatar-initial circle + name, click → dropdown with "Settings" and "Log out"). Content area `max-w-6xl mx-auto p-6`. Tablet (640–1024px): sidebar collapses to icons-only (`w-16`, labels in `title` tooltip). Mobile (<640px): sidebar hidden entirely; topbar gains a leading hamburger `IconButton` (`aria-label="Open menu"`) that opens `MobileDrawer` — a slide-over from the left (`transform translate-x` transition 200ms), same nav links, focus-trapped, `Escape`/backdrop-click closes, closes automatically on navigation.

**Keyboard:** Tab order = hamburger (mobile only) → nav links top-to-bottom → user menu → page content. User menu opens on `Enter`/`Space`, closes on `Escape` returning focus to the trigger.

### 15.1 Login — `/login`

**Purpose:** returning user signs in. **Layout:** centered card `max-w-sm`, app name above, no sidebar/topbar. **Form:** `email` (Input, type email, autofocus), `password` (PasswordInput). Validation: onTouched; empty ⇒ "Enter your email" / "Enter your password". **Buttons:** primary "Sign in" (`isLoading` while pending, disabled until both fields non-empty); text link below "Don't have an account? Create one" → `/register`. **Submit behavior:** on success → `setAuth`, navigate to `next` param or `/`. On 401 `INVALID_CREDENTIALS` → top-of-form banner "That email or password isn't right." (not a toast — the form is still on screen). On 423 `ACCOUNT_LOCKED` → banner using `retry_after_seconds`: "Too many attempts. Try again in N minutes." On 429 → toast "Too many attempts. Please wait a moment." **Keyboard:** Tab email→password→Sign in→link; `Enter` in either field submits. **Responsive:** card `w-full` with `px-4` gutter on mobile.

### 15.2 Register — `/register`

**Purpose:** create account. **Form fields in order:** `full_name` (Input, autofocus), `email` (Input), `password` (PasswordInput, hint text below: "8+ characters, with a letter and a number"). **Button:** primary "Create account" disabled until all three pass client validation. **Submit:** 201 → `setAuth`, navigate `/` (dashboard opens with 8 seeded categories, zero expenses — the empty states in §15.3 immediately guide the user). 409 `EMAIL_TAKEN` → inline error under the email field: "An account with this email already exists." (not a banner — it's field-specific) + a text link "Sign in instead" appended to that message. **Keyboard/responsive:** same pattern as Login.

### 15.3 Dashboard — `/` (DashboardPage)

**Purpose:** at-a-glance monthly picture. **Layout:** `PageHeader` "Dashboard" + `MonthPicker` (prev `IconButton` `ChevronLeft` / label e.g. "July 2026" / next `IconButton` `ChevronRight`, **next disabled when viewing the current month** — can't view unreached future months). Below: 4 `StatCard`s in a `grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4` — Total spent (E1 `total_spent`), Daily average (E1 `daily_average`), Top category (E1 `top_category.name` + amount, dash "—" if null), Budget used (E1 `budget.percent_used`%, "No budget set" if null). Below that, two-column `grid lg:grid-cols-2 gap-6`: left = **CategoryDonut** (Recharts `PieChart`, `innerRadius` donut, one slice per E2 item colored by `category.color`, center label = month total, legend = name + percent below); right = **TrendBars** (Recharts `BarChart`, E3 `months=6`, x-axis = short month labels, bars `fill="var(--color-indigo-500)"`, tooltip shows exact amount). Below: **RecentExpenses** — last 5 active expenses (reuse of C1 sorted by `created_at desc, page_size=5`) as a simple list (date, category dot+name, amount right-aligned), "View all" link → `/expenses`. **Loading:** each block renders its own `Skeleton` (`"stat"` ×4, `"card"` ×2, `"row"` ×5) so the page never blocks as a whole. **Empty state (zero expenses ever):** the whole content area below the header replaces with `EmptyState` — icon `ReceiptText`, title "No expenses yet", body "Log your first expense to see it show up here.", action "Add expense" → opens the same `ExpenseFormModal` used on the Expenses page. **Error:** any of the 3 analytics queries failing shows `ErrorState` in that block only, others still render. **Responsive:** stat grid reflows per breakpoints above; charts stack to one column <1024px.

### 15.4 Expenses — `/expenses` (ExpensesPage)

**Purpose:** the main workhorse screen — browse, search, filter, add, edit, delete. **Layout:** `PageHeader` "Expenses" with a primary "Add expense" button (`+` icon) top-right. Below: **ExpenseFilters** bar (`flex flex-wrap gap-3`): search `Input` (icon `Search`, placeholder "Search notes…", 400ms debounce), category `Select` ("All categories" + list), date-range `Select` with presets **This month / Last month / Last 90 days / All time** (custom range not offered in v1 — keeps the control simple; documented as a v2 idea, not built), payment method `Select` ("All methods" + §13.8 list), "Clear filters" ghost `Button` (shown only when ≥1 filter active). All filters write to the URL (§13.6). Below: **ExpensesTable** — desktop columns: Date (`formatDate`) | Category (`CategoryBadge`) | Note (truncate, `title` attr = full text) | Payment (`Badge`) | Amount (right-aligned, `MoneyText`) | Actions (`IconButton Edit` + `IconButton Trash2`, both `aria-label` set). Sortable columns: Date, Amount (click header toggles `sort_dir`, arrow icon shows direction); default sort `expense_date desc`. Footer: `Pagination` + text "Showing {start}–{end} of {total_items}". **Mobile (<640px):** table becomes a stacked card list — each card shows date + amount on one line, category+payment on the next, note below, edit/delete icons top-right of the card. **States:** loading → 5 `Skeleton("row")`; **no results with active filters** → `EmptyState` icon `SearchX`, title "No expenses match your filters", body "Try adjusting or clearing your filters.", action "Clear filters"; **zero expenses ever (no filters active)** → `EmptyState` icon `ReceiptText`, title "No expenses yet", body "Add your first expense to start tracking.", action "Add expense"; error → `ErrorState` "Couldn't load your expenses." + Retry.

**ExpenseFormModal** (shared by Add and Edit): title "Add expense" / "Edit expense". Fields in order: Amount (Input type=number step=0.01, autofocus, prefix = currency symbol from user's `currency_code`), Date (DateInput, `max=today`, default = today on Add), Category (Select, options = active categories), Payment method (Select, default "Other"), Note (Textarea, optional, 2 rows). Buttons: ghost "Cancel" (closes, discarding unsaved input — no confirm needed, nothing was saved), primary "Add expense" / "Save changes" (`isLoading` while pending). **Submit:** success → close modal, invalidate per §13.3, `toast.success("Expense added.")` / `toast.success("Expense updated.")`. Server 404 `CATEGORY_NOT_FOUND` (stale dropdown) → banner inside modal: "This category no longer exists. Refresh the page and try again." **Delete:** `IconButton Trash2` → `ConfirmDialog` title "Delete expense?" body "This can't be undone." confirmLabel "Delete" isDanger. Confirm → 204 → row removed, `toast.success("Expense deleted.")`. Second/failed delete (404, already gone) → `toast.error("This expense was already deleted.")`, list refetched.

**Numbered interaction flow (happy path + 2 failure paths), Add expense:**
1. User clicks "Add expense". 2. Modal opens, Amount focused. 3. User fills Amount, Date (kept as today), Category, optional Note. 4. Clicks "Add expense". 5. Button shows loading state. 6. **201** → modal closes, toast "Expense added.", new row appears at the top of the (default-sorted) list.
- *Failure A (validation):* step 4 blocked client-side; the first invalid field is focused and its error shown; nothing is sent.
- *Failure B (server 404 category stale)*: step 6 becomes a modal banner instead of closing; user must refresh the page to get a current category list (documented UX trade-off — this only happens if a category was deleted in another tab during the same session, so a refresh guidance is acceptable for v1).

**Keyboard:** table header sort toggles via `Enter`/`Space` on the header cell (`role="columnheader"` button); modal traps focus, `Escape` = Cancel.

### 15.5 Categories — `/categories` (CategoriesPage)

**Purpose:** manage the buckets expenses roll up into. **Layout:** `PageHeader` "Categories" + primary "Add category" button. Grid of category cards (`grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4`): each card shows icon in a color-tinted circle (`background: color+"20"`, `color: color`), name, "Default" `Badge` if `is_default`, and `IconButton Edit` / `IconButton Trash2` top-right. **CategoryFormModal:** fields — Name (Input, autofocus), Color (12-swatch `radiogroup` of `COLOR_PALETTE`, selected swatch gets a ring), Icon (12-item grid of lucide icons from `ICON_SET`, `radiogroup`, selected gets `bg-indigo-50` ring). Buttons: "Cancel" / "Add category" \| "Save changes". Submit success → toast "Category added." / "Category updated." 409 `CATEGORY_NAME_TAKEN` → inline error under Name: "You already have a category named \"X\"." **Delete:** `ConfirmDialog` "Delete category?" body "This can't be undone." If server returns 409 `CATEGORY_IN_USE` → **no dialog error state needed** — instead, before opening the confirm dialog at all, the button click first checks: dialog opens with dynamic body text when blocked is not attempted client-side (server is the source of truth); on 409 the dialog is dismissed and a toast shows the exact server message (§10 B4), e.g. "This category is used by 4 expenses. Move or delete those expenses first." Confirm success → 204 → toast "Category deleted.", card removed. **Empty state:** cannot realistically occur (8 defaults always exist) — not built. **Responsive:** grid reflows per breakpoints above.

### 15.6 Budgets — `/budgets` (BudgetsPage)

**Purpose:** set/monitor monthly caps per category. **Layout:** `PageHeader` "Budgets" + `MonthPicker` (same component as Dashboard, next-month arrow disabled beyond current month — you can still set a budget *for* the current month but not browse future ones in v1). Below: one **BudgetRow** per active category (D1 order — budgeted-by-usage-desc, then unbudgeted by name): icon+name+color dot, `ProgressBar` (full width on mobile, fixed width on desktop) colored by `status`, right-aligned text `"₹5,200 / ₹8,000"` or "No budget set" (muted) when `status:"none"`, trailing `IconButton Edit` (opens BudgetFormModal) and, only when a budget exists, `IconButton Trash2`. **BudgetFormModal:** single field Amount (Input, prefix currency symbol, autofocus); Cancel / "Save budget". Submit → `PUT` (D2), success → toast "Budget saved.", row updates in place. **Remove:** `ConfirmDialog` "Remove this budget?" body "Spending will still be tracked, but no limit will be shown for this category this month." confirmLabel "Remove" isDanger. Success → toast "Budget removed.", row shows "No budget set" again. **Empty state:** none needed (rows = active categories, always ≥1 after registration). **Responsive:** row layout stacks label above bar on <640px.

### 15.7 Settings — `/settings` (SettingsPage)

**Purpose:** profile + security controls. **Layout:** single column `max-w-lg`, three stacked cards. **ProfileForm:** Name (Input), Currency (Select, `SUPPORTED_CURRENCIES`), Email (Input, `disabled`, hint "Email can't be changed."). Button "Save changes" (disabled until a field actually changed, i.e. dirty-check against loaded values). Success → toast "Profile updated." **ChangePasswordForm:** Current password, New password, Confirm new password (client-only check `new === confirm`, error "Passwords don't match" — this field is never sent to the server). Button "Change password". Success → per §8.8: redirect to `/login`, toast "Password changed. Please sign in again." 400 `CURRENT_PASSWORD_INCORRECT` → inline error under Current password: "That's not your current password." **Sessions card:** one line of body text ("Log out of this device only from the user menu.") + danger `Button` "Log out of all devices" → `ConfirmDialog` "Log out everywhere?" body "You'll need to sign in again on every device, including this one." confirmLabel "Log out everywhere" isDanger → success (204) → `clearAuth()`, redirect `/login`, toast "Logged out of all devices."

### 15.8 Not Found — `*` (NotFoundPage, inside AppShell)

**Purpose:** graceful catch-all for any unmatched authenticated path. **Layout:** centered, icon `Compass`, title "Page not found", body "The page you're looking for doesn't exist.", primary button "Back to dashboard" → `/`.

---

## 16. BUSINESS RULES REFERENCE

16.1 **Calendar month** = a real Gregorian month, always addressed as `"YYYY-MM"` in the API and stored internally as its first-of-month `DATE` (`budgets.month`). "Current month" = the server's UTC date's month (§16.6 — no per-user timezone in v1).

16.2 **Budget math** (recap, source of truth is §10 D1): `percent_used = round(spent / amount * 100, 1)`; `status`: `over` (>100%) › `warning` (≥80%) › `ok` (<80%) › `none` (no budget row). `remaining` can go negative when over budget — displayed as-is (e.g. "-₹450.00"), never clamped to zero (hiding overspend would defeat the app's purpose).

16.3 **Spike flag** (recap, source of truth §10 E4): `flagged = previous_total > 0 AND current_total >= previous_total * 1.3 AND (current_total - previous_total) >= 500`. Both constants live in `core/config.py` as `SPIKE_RATIO` / `SPIKE_MIN_DELTA` — change them in one place only, never inline.

16.4 **8 default categories** seeded verbatim at registration (§8.3 step 6), in this order:

| name | color | icon |
|---|---|---|
| Food | #EF4444 | utensils |
| Transport | #F97316 | car |
| Housing | #3B82F6 | home |
| Utilities | #F59E0B | zap |
| Entertainment | #8B5CF6 | clapperboard |
| Shopping | #EC4899 | shopping-bag |
| Health | #10B981 | heart-pulse |
| Other | #64748B | tag |

16.5 **Rounding:** money uses `Decimal` with `ROUND_HALF_UP` at 2 decimal places for anything computed (never bankers' rounding — matches everyday expectations for a personal-finance UI). Percentages round to 1 decimal place, same rounding mode.

16.6 **Time convention:** all `DATETIME` columns and all JSON timestamps are UTC (`Z` suffix). There is no per-user timezone setting in v1 (documented non-goal); "today" for D-22 and "current month" for analytics both use the server's UTC date. This is acceptable for a personal-scale app and is called out here explicitly so it is never "fixed" as a bug later without a deliberate timezone design.

---

## 17. SECURITY

- **Transport:** TiDB Cloud connection is TLS-mandatory (§3.2). The API itself must be served over HTTPS in any non-local environment (terminated at the platform load balancer in most PaaS deployments); `SECURE_COOKIES`/HSTS are not applicable since no cookies are used (D-04 uses header-based bearer tokens).
- **SQL injection:** 100% SQLAlchemy Core/ORM parameterized queries. `text()` is banned except the literal `SELECT 1` health check (§4.3) — code review must reject any raw string-interpolated SQL.
- **XSS:** React escapes all rendered text by default; `dangerouslySetInnerHTML` is banned outright (§4.3) — there is no user-generated HTML anywhere in this app (notes are plain text), so no exception is ever needed.
- **CSRF:** not applicable — the app uses `Authorization: Bearer` headers, never cookies for auth, so there is no ambient credential a cross-site request could ride on (CSRF specifically targets cookie-based auth).
- **XSS-adjacent residual risk (documented, D-04):** the refresh token sits in `localStorage`, which is readable by any script executing on the page (i.e., in the event of a successful XSS despite the mitigations above). This is an accepted trade-off for v1 simplicity (no CORS-credentials/cookie complexity); the mitigation is rotation + reuse detection (§8.6), which limits the blast radius of a stolen refresh token to one use before detection.
- **Secrets:** `.env` files are never committed (`.gitignore` includes `.env`, `.env.*` except `.env.example`); `JWT_SECRET_KEY` and the TiDB password are read only via `core/config.py`'s `Settings`, never hardcoded, never logged.
- **CORS:** `CORS_ORIGINS` is an env-driven allow-list — local dev `http://localhost:5173`; production is set to the deployed frontend origin only, never `"*"`.
- **Rate limiting:** slowapi, in-memory, keyed by client IP, applied only to `login` (10/min), `register` (5/min), `refresh` (20/min) — §9. **Documented limitation:** in-memory counters are per-process; a multi-instance deployment would need a shared store (Redis) to enforce limits globally — noted as the scale-up path, not built in v1 (D-10, D-13).
- **Brute force:** the account lockout policy (§8.4: 5 failures → 15 min lock) is the primary defense; rate limiting is a secondary blunt instrument against distributed attempts.

---

## 18. LOGGING & OBSERVABILITY

- **Format:** one JSON object per line (`python-json-logger`), fields: `ts` (ISO UTC), `level`, `request_id`, `method`, `path`, `status`, `duration_ms`, `user_id` (null if unauthenticated). A `RequestIdMiddleware` generates/propagates `X-Request-ID` and binds it to a `contextvar` so every log line inside that request's lifecycle carries it automatically, including inside services.
- **Levels:** `debug` — verbose internals, off in prod; `info` — normal lifecycle events (`auth.login_success`, `auth.registered`, request completion lines); `warn` — recoverable/suspicious (`auth.locked_login_attempt`, `auth.refresh_reuse_detected`, 4xx business errors); `error` — unhandled exceptions (full traceback), 5xx responses; there is no separate audit-log store in v1 — application logs are the only log, retained per the hosting platform's default (documented as sufficient for a single-user-per-account personal app, not a multi-tenant compliance system).
- **Health check** (`GET /api/v1/health`, §10 F) verifies DB connectivity via `SELECT 1`; used by the hosting platform's liveness/readiness probe.

---

## 19. PERFORMANCE

- **Indexes** (recap, §7): `ix_expenses_user_date` and `ix_expenses_user_cat_date` cover every list/filter/analytics query pattern in §10 C1 and §10 E1–E4; `ix_categories_user_active` covers the category list; `uq_budgets_user_cat_month` doubles as the lookup index for D1.
- **N+1 avoidance:** every expense read path uses `selectinload(Expense.category)` — the category is never fetched in a per-row query.
- **Pagination:** offset-based (D-08) is correct at personal scale (thousands of rows). **Scale-up path documented, not built:** past ~100k rows per user, switch `expenses` list to keyset/cursor pagination on `(expense_date, id)`, and reconsider `AUTO_RANDOM` primary keys (D-19) to avoid TiDB write hotspots at very high insert rates.
- **Frontend:** every route is `React.lazy`-loaded (code-split by route, §13.1) so a first paint never downloads screens the user hasn't visited. `React.memo` is applied to `ExpensesTable` rows and `CategoryDonut`/`TrendBars` (chart re-renders are the most expensive thing on the page); `useMemo` for any derived-from-query computed arrays passed to Recharts.
- **Compression/images:** gzip/brotli is enabled at the reverse-proxy/hosting layer (not application code) for static assets and API responses. There are no user-uploaded images in this app (§1.4 non-goal), so no image-optimization pipeline is needed.

---

## 20. TESTING STRATEGY

- **Backend:** `pytest` + `pytest-asyncio` + `httpx.AsyncClient` against the FastAPI app, pointed at the `expense_test` TiDB database (§3.2); `conftest.py` truncates all tables between tests (not full re-migration, for speed) and provides `authed_client` (registers a user, returns a client with the access token pre-attached) and `other_authed_client` (a second user, for ownership tests).
- **Enumerated edge-case tests (minimum set, one test per row):**

| # | Test |
|---|---|
| 1 | Register with an already-taken email → 409 `EMAIL_TAKEN` |
| 2 | Register seeds exactly 8 default categories |
| 3 | Login with wrong password 5 times → 423 on the 6th attempt (not the 5th) |
| 4 | Login while locked → 423 with `retry_after_seconds` > 0 |
| 5 | Refresh with a valid token rotates and old token now fails |
| 6 | Reusing an already-rotated refresh token revokes the whole family (a second valid token from the same chain also then fails) |
| 7 | Accessing another user's expense by ID → 404, not 403, not 200 |
| 8 | Accessing another user's category by ID → 404 |
| 9 | Creating an expense with a soft-deleted category ID → 404 `CATEGORY_NOT_FOUND` |
| 10 | Deleting a category with active expenses → 409 `CATEGORY_IN_USE` with correct `expense_count` |
| 11 | Deleting a category with zero active expenses succeeds and cascades its budget rows |
| 12 | Creating a duplicate active category name → 409; creating with the same name as a *soft-deleted* one succeeds |
| 13 | Expense with `expense_date` in the future → 422 |
| 14 | Expense list filter `start_date > end_date` → 422 |
| 15 | Budget upsert (PUT) twice for the same month updates in place, not duplicates |
| 16 | Analytics compare: previous month total 0 → `change_percent` is `null`, not divide-by-zero |
| 17 | Analytics trend zero-fills months with no expenses |
| 18 | Change password revokes all refresh tokens (a previously-valid refresh token then fails) |

- **Frontend:** Vitest + React Testing Library for component-level tests (form validation messages, `ProtectedRoute` redirect behavior, the axios 401-refresh-retry flow with mocked responses). No E2E tool in v1 (Playwright/Cypress) — the backend edge-case suite plus component tests are judged sufficient for a personal-scale app; adding Playwright is a documented, reasonable v2 addition, not a v1 requirement.
- **CI gate (all must pass before merge):** `ruff check` + `ruff format --check` → `pytest` → `tsc --noEmit` → `vitest run` → frontend `npm run build`.

---

## 21. DEPLOYMENT & OPERATIONS

### 21.1 Environment variables — backend (`.env.example`)

```
DATABASE_URL=mysql+aiomysql://USER:PASS@HOST:4000/expense_dev
ALEMBIC_DATABASE_URL=mysql+pymysql://USER:PASS@HOST:4000/expense_dev?ssl_verify_cert=true&ssl_verify_identity=true
JWT_SECRET_KEY=change-me-to-a-long-random-string
JWT_ACCESS_TTL_MIN=15
JWT_REFRESH_TTL_DAYS=7
BCRYPT_ROUNDS=12
CORS_ORIGINS=http://localhost:5173
ENV=local                     # local | staging | production
```

Per environment, only `DATABASE_URL`/`ALEMBIC_DATABASE_URL` (pointing at `expense_dev`/`expense_test`/`expense_prod`) and `CORS_ORIGINS` change; `JWT_SECRET_KEY` differs per environment and is never reused between them (a leaked staging secret must not compromise production).

### 21.2 Environment variables — frontend (`.env.example`)

```
VITE_API_BASE_URL=http://localhost:8000
```

### 21.3 Local setup (README.md content)

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # fill in TiDB Cloud credentials
alembic upgrade head
python scripts/seed_demo.py        # optional demo data
uvicorn app.main:app --reload      # http://localhost:8000

# Frontend
cd frontend
npm install
cp .env.example .env
npm run dev                        # http://localhost:5173
```

### 21.4 Docker

`backend/Dockerfile`: `python:3.12-slim` base → `pip install -r requirements.txt` (no dev deps) → copy `app/` → `CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]`. `frontend/Dockerfile`: multi-stage — `node:20-slim` builds (`npm ci && npm run build`), final stage serves `dist/` via `nginx:alpine`. A `docker-compose.yml` at the repo root wires both services together for local full-stack testing (TiDB Cloud is remote, so there is no local DB container).

### 21.5 CI/CD pipeline stages

`lint → test → build → deploy`. Lint/test as §20's CI gate. Build: backend has no build step beyond dependency install; frontend `npm run build` must succeed with zero TypeScript errors. Deploy is blocked if any prior stage fails — no stage is ever skipped for "just this once."

### 21.6 Deployment checklist & rollback

**Before each deploy:** migrations applied against target DB (`alembic upgrade head`), health check returns 200 post-deploy, smoke-test login with a known seed account. **Rollback — code:** redeploy the previous container image/tag. **Rollback — a bad migration:** `alembic downgrade -1` against the target database (every migration's `downgrade()` must actually work, §7.8 rule 3) **before** rolling back the code that depended on the new schema, never after.

### 21.7 Seed script (`scripts/seed_demo.py`)

Idempotent: checks for a known demo email (`demo@example.com`) before inserting; safe to run repeatedly. Creates one demo user, the 8 default categories, ~40 expenses spread over the last 3 months (varied categories/amounts/dates), and 2–3 budgets — enough to make the Dashboard, Expenses, and Budgets screens look populated immediately for manual testing or a demo.

---

## 22. BUILD PHASES (build and verify in this order; each phase's acceptance criteria must pass before the next begins)

| Phase | Scope | Acceptance criteria |
|---|---|---|
| 0 | Repo scaffold | Both `backend/` and `frontend/` run locally with zero features (`/health` 200; blank React page loads) |
| 1 | DB + Alembic | `alembic upgrade head` creates all 5 tables exactly per §7; `alembic downgrade base` cleanly reverses it |
| 2 | Auth (F-01) | Register/login/refresh/logout/logout-all/me all work per §8/§10-A; edge-case tests 1–6, 18 (§20) pass; frontend Login/Register pages + bootstrap + 401-retry flow work end-to-end |
| 3 | Categories (F-02) | CRUD + safe-delete guard per §10-B; Categories page fully functional; tests 2, 9–12 pass |
| 4 | Expenses (F-03, F-04) | CRUD + filtered/paginated list per §10-C; Expenses page (table, filters, modal, delete) fully functional per §15.4; tests 7, 8, 13–15 pass |
| 5 | Analytics + Dashboard (F-05) | §10-E endpoints correct; Dashboard page renders all 4 blocks with real data; tests 16, 17 pass |
| 6 | Budgets (F-06, F-07) | §10-D endpoints + Budgets page per §15.6; spike-flag math (§16.3) verified against a hand-computed example |
| 7 | Settings + polish (F-08) | Settings page complete; all empty/loading/error states from §15 present on every screen; responsive breakpoints checked at 375px/768px/1280px |
| 8 | Tests + seed + docs (F-09) | Full CI gate (§20) green; `seed_demo.py` runs idempotently twice with no duplicate rows; README setup steps verified from a clean clone |

---

## 23. TRACEABILITY MATRIX (feature → screens → endpoints → tables)

| Feature | Screens | Endpoints | Tables |
|---|---|---|---|
| F-01 Auth & account | Login, Register, Settings (password/sessions) | A1–A8 | users, refresh_tokens |
| F-02 Categories | Categories | B1–B4 | categories, expenses (guard check), budgets (cascade) |
| F-03 Expense logging | Expenses (modal) | C2, C3, C4, C5 | expenses, categories (FK) |
| F-04 Expense browsing | Expenses (table/filters) | C1 | expenses, categories |
| F-05 Dashboard analytics | Dashboard | E1, E3, C1 (recent list) | expenses, categories, budgets |
| F-06 Budgets | Budgets | D1, D2, D3 | budgets, categories, expenses |
| F-07 Comparison & spikes | Dashboard (implicit), future Compare view hook | E2, E4 | expenses, categories |
| F-08 Settings | Settings | A6, A7, A8, A5 | users |
| F-09 Operability | (none — cross-cutting) | F (health) | — |

---

## 24. FINAL ACCEPTANCE CHECKLIST

- [ ] Every table in §7 exists with exact columns, types, indexes, and FK cascade rules.
- [ ] Every endpoint in §10 returns the exact success shape and every listed error code with the exact `code` string.
- [ ] Every screen in §15 implements every state (loading/empty/error/success) with the exact copy given.
- [ ] All 18 edge-case tests in §20 pass.
- [ ] `ruff check`, `ruff format --check`, `tsc --noEmit`, `pytest`, `vitest run`, and `npm run build` all pass with zero errors.
- [ ] No `TODO`/`TBD`/placeholder strings exist anywhere in the codebase.
- [ ] Every deviation from this document (if any) is recorded in `DECISIONS.md` with a `D-Bxx` entry and rationale.
- [ ] `seed_demo.py` run twice produces no duplicate rows.
- [ ] App is walkable end-to-end by hand: register → see 8 categories → add an expense → see it on the dashboard → set a budget → see status update → change password → land back on login.

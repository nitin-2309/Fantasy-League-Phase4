# Fantasy League Points Calculator (Phase 4 — Flask + MongoDB)

## 1. Project Overview
The **Fantasy League Points Calculator** is a full-stack Python web application that enables users to register, manage a cricket player catalogue, build fantasy teams (up to 5 players per team), record or simulate match round statistics, calculate fantasy points using configurable scoring rules, and compete on cumulative and round-wise leaderboards.

---

## 2. Project Phases
1. **Phase 1 — Procedural Implementation**: Core procedural logic for player catalogue, scoring rules, team selection, and basic leaderboard calculations.
2. **Phase 2 — Object-Oriented Implementation**: Modular OOP architecture with `Player`, `PlayerCatalog`, `ScoringRule`, `FantasyTeam`, `PointsCalculator`, and `LeagueEngine`.
3. **Phase 3 — Error Handling & Edge-Case Testing**: Input validation, duplicate-selection prevention, squad-size enforcement (`MAX_PLAYERS = 5`), negative/zero stat checks, and `unittest` test suites.
4. **Phase 4 — Flask Web Application & MongoDB Integration**: RESTful + static HTML5/CSS3 web application powered by Flask, persistent MongoDB storage via `pymongo`, and full integration testing.

---

## 3. Technology Stack
- **Backend**: Python 3, Flask
- **Frontend**: Plain HTML5, CSS3, Vanilla JavaScript (`fetch()`) — no Jinja2, React, Bootstrap, or Tailwind
- **Database**: MongoDB (`pymongo`)
- **Configuration**: `python-dotenv`
- **Testing**: Python built-in `unittest` (with `mongomock` for isolated test runs)

---

## 4. Project Architecture
- **Domain / Business Logic Layer** (`player_catalog/`, `fantasy_team/`, `points_calculation/`, `league_engine/`): Preserved OOP classes that enforce squad size, duplicate checks, scoring formulas, and leaderboard sorting.
- **Database Layer** (`database/`): MongoDB connection/index management (`connection.py`) and `FantasyRepository` (`repository.py`) that synchronizes MongoDB collections (`users`, `players`, `fantasy_teams`, `rounds`, `player_statistics`, `scoring_rules`, `counters`) with `LeagueEngine`.
- **Web / Controller Layer** (`routes/`, `app.py`): Thin Flask Blueprints serving static HTML pages via `send_from_directory()` and JSON API endpoints with centralized error handling (`200`, `201`, `400`, `404`, `409`, `500`).
- **Presentation Layer** (`templates/`, `public/`): Responsive HTML5 pages, shared `style.css`, and `app.js`.

---

## 5. Folder Structure
```text
Phase3/
├── app.py
├── config.py
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── database/
│   ├── __init__.py
│   ├── connection.py
│   └── repository.py
├── routes/
│   ├── __init__.py
│   ├── dashboard_routes.py
│   ├── helpers.py
│   ├── leaderboard_routes.py
│   ├── player_routes.py
│   ├── statistics_routes.py
│   ├── team_routes.py
│   └── user_routes.py
├── player_catalog/
│   ├── __init__.py
│   ├── player.py
│   ├── player_catalog.py
│   ├── sample_players.py
│   └── test_player_catalog.py
├── fantasy_team/
│   ├── __init__.py
│   ├── fantasy_team.py
│   └── test_fantasy_team.py
├── points_calculation/
│   ├── __init__.py
│   ├── points_calculation.py
│   ├── scoring_rule.py
│   └── test_points_calculation.py
├── league_engine/
│   ├── __init__.py
│   ├── league_engine.py
│   └── test_league_engine.py
├── public/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── app.js
├── templates/
│   ├── index.html
│   ├── users.html
│   ├── players.html
│   ├── teams.html
│   ├── create_team.html
│   ├── team_details.html
│   ├── statistics.html
│   ├── points.html
│   └── leaderboard.html
└── tests/
    ├── __init__.py
    ├── test_database.py
    └── test_flask_routes.py
```

---

## 6. MongoDB Setup Instructions
You can use either **local MongoDB** or a free **MongoDB Atlas** cloud cluster:

- **Option A — Local MongoDB (macOS Homebrew)**:
  ```bash
  brew tap mongodb/brew
  brew install mongodb-community
  brew services start mongodb-community
  ```
  Default URI: `mongodb://localhost:27017/`

- **Option B — MongoDB Atlas (Cloud)**:
  Create a free cluster on MongoDB Atlas, copy your connection string, and set `MONGO_URI` in `.env`.

The application automatically creates unique indexes and seeds `scoring_rules` and the 30 `sample_players` on startup if empty.

---

## 7. Environment Variable Configuration
```bash
cp .env.example .env
```
Key variables in `.env`:
- `SECRET_KEY`
- `PORT` (e.g., `8000`)
- `MONGO_URI` (e.g., `mongodb://localhost:27017/` or your Atlas `mongodb+srv://...` URI)
- `MONGO_DB_NAME` (default: `fantasy_league`)
- `MONGO_TEST_DB_NAME` (default: `fantasy_league_test`)
- `AUTO_SEED_SAMPLE_PLAYERS` (`true`)

---

## 8. Dependency Installation
```bash
python3 -m pip install -r requirements.txt
```

---

## 9. Application Startup Instructions
Start the Flask web server:
```bash
PORT=8000 python3 app.py
```
Then open `http://localhost:8000` in your browser.

To run the original CLI mode (Phases 1–3):
```bash
python3 main.py
```

---

## 10. Test Execution Instructions
Run the entire `unittest` suite (Phases 1–4):
```bash
python3 -m unittest discover -p "test_*.py" -v
```

---

## 11. Main Application Features
- **Dashboard (`/`)**: Live counts for users, players, teams, current round, scoring rules, and leaderboard preview.
- **User Management (`/users`)**: Register users, enforce unique username/email, and view team ownership.
- **Player Catalogue (`/players`)**: View, search, add, and remove players (`PlayerCatalog`).
- **Fantasy Team Management (`/teams`, `/create-team`, `/team-details`)**: Create teams, enforce max 5 players (`FantasyTeam.MAX_PLAYERS`), prevent duplicates, and manage rosters.
- **Round Statistics (`/statistics`)**: Enter match statistics with non-negative integer validation or simulate rounds via `LeagueEngine.simulate_round()`.
- **Points Calculator (`/points`)**: Interactive points breakdown using `ScoringRule` and `PointsCalculator`.
- **Leaderboard (`/leaderboard`)**: Cumulative and round-wise team rankings with consistent tie handling.

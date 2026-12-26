# Fantasy League Points Calculator (Phase 4 — Flask + PostgreSQL)

## 1. Project Overview
The **Fantasy League Points Calculator** is a full-stack Python web application that enables users to register, manage a cricket player catalogue, build fantasy teams (up to 5 players per team), record or simulate match round statistics, calculate fantasy points using configurable scoring rules, and compete on cumulative and round-wise leaderboards.

---

## 2. Project Phases
1. **Phase 1 — Procedural Implementation**: Core procedural logic for player catalogue, scoring rules, team selection, and basic leaderboard calculations.
2. **Phase 2 — Object-Oriented Implementation**: Modular OOP architecture with `Player`, `PlayerCatalog`, `ScoringRule`, `FantasyTeam`, `PointsCalculator`, and `LeagueEngine`.
3. **Phase 3 — Error Handling & Edge-Case Testing**: Input validation, duplicate-selection prevention, squad-size enforcement (`MAX_PLAYERS = 5`), negative/zero stat checks, and `unittest` test suites.
4. **Phase 4 — Flask Web Application & PostgreSQL Integration**: RESTful + static HTML5/CSS3 web application powered by Flask, persistent PostgreSQL storage via `psycopg`, and full integration testing.

---

## 3. Technology Stack
- **Backend**: Python 3.12, Flask 3.1.3
- **Frontend**: Plain HTML5, CSS3, Vanilla JavaScript (`fetch()`) — no Jinja2, React, Bootstrap, or Tailwind
- **Database**: PostgreSQL 16 (`psycopg[binary]`)
- **Configuration**: `python-dotenv`
- **Testing**: Python built-in `unittest`

---

## 4. Project Architecture
- **Domain / Business Logic Layer** (`player_catalog/`, `fantasy_team/`, `points_calculation/`, `league_engine/`): Preserved OOP classes that enforce squad size, duplicate checks, scoring formulas, and leaderboard sorting.
- **Database Layer** (`database/`): PostgreSQL schema (`schema.sql`), connection/transaction management (`connection.py`), and `FantasyRepository` (`repository.py`) that synchronizes PostgreSQL records with `LeagueEngine`.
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
│   ├── repository.py
│   └── schema.sql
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

## 6. PostgreSQL Setup Instructions
1. Install and start PostgreSQL:
   ```bash
   sudo apt-get update && sudo apt-get install -y postgresql postgresql-contrib
   sudo service postgresql start
   ```
2. Create the database role and databases:
   ```bash
   sudo -u postgres psql -c "CREATE ROLE fantasy_user WITH LOGIN PASSWORD 'fantasy_pass';"
   sudo -u postgres createdb -O fantasy_user fantasy_league
   sudo -u postgres createdb -O fantasy_user fantasy_league_test
   ```
3. The application automatically runs `database/schema.sql` and seeds `scoring_rules` and the 30 `sample_players` on startup if empty.

---

## 7. Environment Variable Configuration
Copy `.env.example` to `.env` and set your PostgreSQL credentials:
```bash
cp .env.example .env
```
Key variables in `.env`:
- `SECRET_KEY`
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- `TEST_DB_NAME`
- `AUTO_SEED_SAMPLE_PLAYERS`

---

## 8. Dependency Installation
```bash
python3 -m pip install -r requirements.txt
```

---

## 9. Application Startup Instructions
Start the Flask web server:
```bash
python3 app.py
```
Then open `http://localhost:5000` in your browser.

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

---

## 12. Screenshots
*(Add screenshots of the Dashboard, Player Catalogue, Team Builder, and Leaderboard pages after running locally.)*

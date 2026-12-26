-- PostgreSQL Schema for Fantasy League Points Calculator

CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username_lower ON users (LOWER(username));
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower ON users (LOWER(email));

CREATE TABLE IF NOT EXISTS players (
    player_id VARCHAR(20) PRIMARY KEY,
    player_name VARCHAR(120) NOT NULL,
    country VARCHAR(80) NOT NULL,
    team VARCHAR(80) NOT NULL,
    role VARCHAR(50) NOT NULL,
    batting_style VARCHAR(80) NOT NULL,
    bowling_style VARCHAR(80) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'Active'
);

CREATE TABLE IF NOT EXISTS fantasy_teams (
    team_id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
    team_name VARCHAR(120) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_fantasy_teams_name_lower ON fantasy_teams (LOWER(team_name));

CREATE TABLE IF NOT EXISTS team_players (
    team_id INTEGER NOT NULL REFERENCES fantasy_teams(team_id) ON DELETE CASCADE,
    player_id VARCHAR(20) NOT NULL REFERENCES players(player_id) ON DELETE RESTRICT,
    PRIMARY KEY (team_id, player_id)
);

CREATE TABLE IF NOT EXISTS rounds (
    round_id SERIAL PRIMARY KEY,
    round_name VARCHAR(100) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_rounds_name_lower ON rounds (LOWER(round_name));

CREATE TABLE IF NOT EXISTS player_statistics (
    stats_id SERIAL PRIMARY KEY,
    player_id VARCHAR(20) NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
    round_id INTEGER NOT NULL REFERENCES rounds(round_id) ON DELETE CASCADE,
    runs INTEGER NOT NULL DEFAULT 0 CHECK (runs >= 0),
    fours INTEGER NOT NULL DEFAULT 0 CHECK (fours >= 0),
    sixes INTEGER NOT NULL DEFAULT 0 CHECK (sixes >= 0),
    wickets INTEGER NOT NULL DEFAULT 0 CHECK (wickets >= 0),
    catches INTEGER NOT NULL DEFAULT 0 CHECK (catches >= 0),
    stumpings INTEGER NOT NULL DEFAULT 0 CHECK (stumpings >= 0),
    run_outs INTEGER NOT NULL DEFAULT 0 CHECK (run_outs >= 0),
    played BOOLEAN NOT NULL DEFAULT TRUE,
    points INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT uq_player_round_stats UNIQUE (player_id, round_id)
);

CREATE TABLE IF NOT EXISTS scoring_rules (
    rule_id SERIAL PRIMARY KEY,
    event_name VARCHAR(50) NOT NULL UNIQUE,
    points INTEGER NOT NULL
);

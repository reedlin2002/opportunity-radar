-- Runs once when the Postgres volume is first created.
-- The application database gets the extensions through Alembic; the test database is created here
-- so `pytest` can run against a real Postgres without touching development data.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE DATABASE radar_test;
\connect radar_test
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

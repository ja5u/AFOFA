-- Runs only when PostgreSQL initializes an empty data volume.
\set ON_ERROR_STOP on
\getenv app_password APP_DB_PASSWORD
CREATE ROLE afofa LOGIN PASSWORD :'app_password';
CREATE EXTENSION IF NOT EXISTS vector;
GRANT CREATE, USAGE ON SCHEMA public TO afofa;
SET ROLE afofa;
\i /opt/catalog.sql


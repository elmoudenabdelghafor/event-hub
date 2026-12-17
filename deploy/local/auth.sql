CREATE SCHEMA IF NOT EXISTS auth;
ALTER ROLE postgres IN DATABASE auth SET search_path TO auth, public;

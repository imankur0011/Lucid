-- ==============================================================================
-- Lucid — PostgreSQL Database Initialization Script
-- ==============================================================================
-- Usage:
--   psql -U postgres -f database/create_database.sql
-- ==============================================================================

-- 1. Create development database if not exists
DO $$
BEGIN
   IF NOT EXISTS (SELECT FROM pg_database WHERE datname = 'portfolio_dev') THEN
      PERFORM dblink_exec('dbname=' || current_database(), 'CREATE DATABASE portfolio_dev');
   END IF;
END
$$;

-- Alternative direct execution:
-- CREATE DATABASE portfolio_dev;

-- 2. Connect to the portfolio_dev database
\c portfolio_dev;

-- 3. Required Extensions
-- pgcrypto provides gen_random_uuid() for standard UUID primary keys
-- btree_gist enables temporal non-overlap GiST exclusion constraints
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

-- 4. Verification Query
SELECT 
    current_database() AS database_name,
    current_user AS database_user,
    version() AS postgresql_version;


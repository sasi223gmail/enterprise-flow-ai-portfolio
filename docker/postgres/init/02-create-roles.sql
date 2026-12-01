SELECT format(
    'CREATE ROLE ef_portfolio_migration_user LOGIN PASSWORD %L',
    :'migration_password'
) \gexec

SELECT format(
    'CREATE ROLE ef_portfolio_app_user LOGIN PASSWORD %L',
    :'app_password'
) \gexec

GRANT CONNECT, CREATE, TEMPORARY
ON DATABASE enterpriseflow_portfolio_db
TO ef_portfolio_migration_user;

GRANT CONNECT, TEMPORARY
ON DATABASE enterpriseflow_portfolio_db
TO ef_portfolio_app_user;

GRANT USAGE, CREATE
ON SCHEMA public
TO ef_portfolio_migration_user;

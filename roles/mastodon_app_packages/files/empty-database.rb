# Check the Rails database configuration without booting models that need the schema.
require_relative 'config/application'
abort unless Rails.env.production?
Dotenv::Rails.load
ActiveRecord::Base.configurations = Rails.application.config.database_configuration
targets = ActiveRecord::Base.configurations.configs_for(env_name: 'production')
abort unless targets.map(&:name) == ['primary']
ActiveRecord::Base.establish_connection(targets.first)
c = ActiveRecord::Base.connection
abort unless c.current_database == ENV.fetch('EXPECTED_DB')
abort unless c.select_value(<<~SQL)
  SELECT NOT EXISTS (
    SELECT FROM pg_catalog.pg_class AS c
    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
    WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND n.nspname NOT LIKE 'pg_toast%'
      AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
      AND NOT EXISTS (
        SELECT FROM pg_catalog.pg_depend AS d
        WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid
          AND c.relkind = 'v' AND d.deptype = 'e' AND d.refclassid = 'pg_extension'::regclass
      )
  )
SQL

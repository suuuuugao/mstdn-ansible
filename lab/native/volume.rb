# frozen_string_literal: true
# Dedicated synthetic account. Only the first 20 rows exercise the full posting pipeline.
abort unless system('/usr/local/bin/lab-verify-guest') && ENV['LOCAL_DOMAIN'] == 'mastodon.test'
abort unless ActiveRecord::Base.connection.current_database == 'mastodon_lab'
abort unless Account.find_local('labprobe')
account = Account.find_local('loadprobe')
unless account
  user = User.new(email: 'load@mastodon.test', password: SecureRandom.hex(32),
                  account: Account.new(username: 'loadprobe'), agreement: true,
                  confirmed_at: Time.current, bypass_registration_checks: true)
  user.define_singleton_method(:validate_email_dns?) { false }
  user.save!
  user.approve! unless user.approved?
  account = user.account
end
if account.statuses.count.zero?
  20.times do |i|
    PostStatusService.new.call(account, text: "Synthetic test #{i}", visibility: :public)
  end
end
if account.statuses.count == 20
  ActiveRecord::Base.connection.execute(<<~SQL)
    INSERT INTO statuses (id, account_id, created_at, updated_at, text, local, language)
    SELECT 110000000000000000 + n, #{Integer(account.id)}, now(), now(), '負荷検証 ' || n || repeat(md5(n::text), 6), true, 'ja'
    FROM generate_series(21, 100000) AS n
  SQL
  ActiveRecord::Base.connection.execute('ANALYZE statuses')
end
abort 'Incomplete synthetic data' unless account.statuses.count == 100_000
puts ActiveRecord::Base.connection.select_value('SELECT pg_size_pretty(pg_database_size(current_database()))')

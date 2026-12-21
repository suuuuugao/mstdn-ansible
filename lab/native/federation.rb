# frozen_string_literal: true

# Only run under lab-run in the two loopback-only VMs described in docs/federation-lab.md.
require 'sidekiq/api'
require 'resolv'

domain = ENV.fetch('LOCAL_DOMAIN')
abort 'Wrong lab' unless %w[mastodon.test peer.test].include?(domain) &&
                         ActiveRecord::Base.connection.current_database == 'mastodon_lab' &&
                         ENV['SMTP_SERVER'] == '127.0.0.1' && ENV['SMTP_PORT'] == '1025' &&
                         ENV['ALLOWED_PRIVATE_ADDRESSES'] == '127.0.0.2/32'
other = domain == 'mastodon.test' ? 'peer.test' : 'mastodon.test'
abort 'Invalid peer address' unless Resolv.getaddresses(other) == ['127.0.0.2']
local = Account.find_local('labprobe')
abort 'Missing lab user' unless local&.user&.email == 'probe@mastodon.test'

label = 'Isolated delivery with retry'
case [domain, ENV.fetch('LAB_ACTION')]
when %w[mastodon.test mail]
  UserMailer.welcome(local.user).deliver_later
when %w[mastodon.test follow]
  remote = ResolveAccountService.new.call('labprobe@peer.test', suppress_errors: false)
  abort 'Unexpected peer' unless remote&.domain == other
  FollowService.new.call(local, remote) unless local.following?(remote) || local.requested?(remote)
when %w[peer.test publish]
  abort 'Follow not accepted' unless Account.find_remote('labprobe', other)&.following?(local)
  PostStatusService.new.call(local, text: label, visibility: :public) unless local.statuses.exists?(text: label)
when %w[mastodon.test check]
  remote = Account.find_remote('labprobe', other)
  abort 'Missing follow' unless remote && local.following?(remote)
  abort 'Expected one delivery' unless remote.statuses.where("text LIKE ?", "%#{label}%").count == 1
  abort 'Pending retries' unless Sidekiq::RetrySet.new.size.zero?
else
  abort 'Unexpected action'
end
puts 'Lab step completed'

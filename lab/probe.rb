# frozen_string_literal: true

require 'sidekiq/api'
require 'digest'
abort 'Unexpected environment' unless ENV['LOCAL_DOMAIN'] == 'mastodon.test' && ActiveRecord::Base.connection.current_database == 'mastodon_lab'
initial = ENV.fetch('LAB_INITIAL_VERSION', '4.7.2')
abort 'Unknown initial release' unless %w[4.7.2 5.0.4].include?(initial)
version = Mastodon::Version.to_s
account = Account.find_local('labprobe')
if account.nil?
  abort 'Missing original account' unless version == initial && ENV['LAB_SEED'] == 'yes'
  user = User.new(email: 'probe@mastodon.test', password: SecureRandom.hex(32),
                  account: Account.new(username: 'labprobe'), agreement: true,
                  confirmed_at: Time.now.utc, bypass_registration_checks: true)
  # The reserved .test domain has no mail exchanger in this offline lab.
  user.define_singleton_method(:validate_email_dns?) { false }
  user.save!
  user.approve! unless user.approved?
  account = user.account
end
abort 'No worker registered' if Sidekiq::ProcessSet.new.size.zero?
label = "Mastodon upgrade probe #{version}"
unless account.statuses.exists?(text: label)
  abort 'Missing fixture' unless ENV['LAB_SEED'] == 'yes'
  options = { text: label, visibility: :public }
  if version == initial
    media = File.open('public/badge.png', 'rb') do |file|
      account.media_attachments.create!(file: file, description: 'isolated upgrade fixture')
    end
    options[:media_ids] = [media.id]
  end
  PostStatusService.new.call(account, options)
end
first = account.statuses.find_by!(text: "Mastodon upgrade probe #{initial}")
image = first.media_attachments.first!
puts "LAB_RESULT=#{JSON.generate(version: version, account: account.id.to_s,
                                  posts: account.statuses.order(:id).pluck(:text, :id).to_h.transform_values(&:to_s),
                                  media: Digest::SHA256.file(image.file.path).hexdigest)}"

from email.message import EmailMessage
import unittest

from lab.native.mail_sink import welcome


class TestMailbox(unittest.TestCase):
    def test_validate_only_the_expected_welcome_mail(self):
        message = EmailMessage()
        message["To"] = "probe@mastodon.test"
        message["From"] = "Lab <notice@mastodon.test>"
        message["Subject"] = "Welcome"
        message.set_content("Welcome labprobe")
        self.assertTrue(welcome(message.as_bytes()))
        message.replace_header("To", "different@mastodon.test")
        self.assertFalse(welcome(message.as_bytes()))
        message.replace_header("To", "probe@mastodon.test")
        message.set_content("No account here")
        self.assertFalse(welcome(message.as_bytes()))

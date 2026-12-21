"""Accept a single lab recipient on loopback. Check the message without storing it."""
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
import socketserver

RECIPIENT = 'probe@mastodon.test'


def welcome(data):
    message = BytesParser(policy=policy.default).parsebytes(data)
    body = message.get_body(preferencelist=('plain',))
    return (parseaddr(message['To'] or '')[1] == RECIPIENT and
            parseaddr(message['From'] or '')[1] == 'notice@mastodon.test' and
            bool(message['Subject']) and body is not None and 'labprobe' in body.get_content())


class Mailbox(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        self.wfile.write(b'220 mastodon.test ESMTP\r\n')
        accepted = False
        for line in self.rfile:
            command = line.upper().strip()
            if command == b'QUIT':
                self.wfile.write(b'221 bye\r\n')
                break
            if command.startswith(b'MAIL FROM:'):
                accepted = False
            elif command.startswith(b'RCPT TO:'):
                accepted = command.split(b':', 1)[1].strip() == b'<PROBE@MASTODON.TEST>'
                if not accepted:
                    self.wfile.write(b'550 lab only\r\n')
                    continue
            elif command == b'DATA':
                if not accepted:
                    self.wfile.write(b'503 no recipient\r\n')
                    continue
                self.wfile.write(b'354 ready\r\n')
                data = bytearray()
                for row in self.rfile:
                    if row == b'.\r\n':
                        break
                    data.extend(row[1:] if row.startswith(b'..') else row)
                    if len(data) > 1024 * 1024:
                        return
                else:
                    return
                if welcome(bytes(data)):
                    print('Verified welcome message', flush=True)
                accepted = False
            self.wfile.write(b'250 OK\r\n')


if __name__ == '__main__':
    with socketserver.TCPServer(('127.0.0.1', 1025), Mailbox) as server:
        server.serve_forever()

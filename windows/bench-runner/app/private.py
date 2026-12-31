"""What never goes into an export: credentials, who uses this computer and its accounts, folders of this computer, and the private reasoning of a model. For whole structures, so also for the answer
of a tool that is JSON in a text, for free text, for the names of keys and for file names.

Taking out too much is no harm here, and leaving something in is. So a secret is known by the name in front of it as well as by its form, and a folder ends at the first thing that cannot be a part of one.
"""
import getpass
import json
import os
from pathlib import Path
import re
import socket

GONE, FOLDER = '<private>', '<folder>'
# The value of such a key goes, whatever it is. Names are compared in small letters without - and _.
NAMES = {'email', 'emailaddress', 'account', 'accountid', 'accountuuid', 'accountname', 'accounttype', 'organization', 'organisation', 'organizationid', 'organizationname', 'organizationuuid', 'orgid', 'workspaceid',
         'userid', 'username', 'login', 'subscriptiontype', 'plantype', 'ratelimits', 'ratelimit', 'usedpercent', 'usagewindows', 'subscriptionwindows', 'jwt', 'auth', 'passwd', 'pwd', 'pat', 'sessionkey', 'sessiontoken',
         'reasoningtext', 'reasoningcontent', 'encryptedcontent', 'thinking', 'chainofthought', 'signature', 'cwd', 'homedir', 'hostname', 'computername'}
PARTS = 'password', 'secret', 'credential', 'apikey', 'accesstoken', 'refreshtoken', 'authtoken', 'idtoken', 'bearer', 'authorization', 'cookie', 'privatekey', 'connectionstring'
# Every repetition that can begin anywhere has a limit. Without one a long text without spaces takes minutes.
SECRET = r'(?:[\w-]{0,40}(?:password|passwd|secret|credentials?|api[_-]?key|private[_-]?key|(?:access|refresh|auth|id|api|session|bearer|client|oauth)[_-]?token))'
QUOTE = r'''(?:\\*["'])?'''
TEXT = [
    (re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)', re.S), GONE),
    (re.compile(r'(?im)\b((?:proxy-)?authorization|(?:set-)?cookie|x-api-key)(' + QUOTE + r'\s*[:=]\s*' + QUOTE + r')[^\r\n"\'\\]+'), r'\1\2' + GONE),
    (re.compile(r'(?i)\b(bearer|basic)\s+[\w.~+/=-]{12,}'), r'\1 ' + GONE),
    (re.compile(r'(?i)\b(' + SECRET + r')(' + QUOTE + r'\s*(?:[:=]|=>)\s*' + QUOTE + r')[^\s"\'\\,;&(){}\[\]]{4,}'), r'\1\2' + GONE),
    (re.compile(r'(?i)(\w{1,20}://)[^/\s:@"\']{1,200}:[^/\s@"\']{1,200}@'), r'\1' + GONE + '@'),
    (re.compile(r'[\w.+%-]{1,64}(?:@|%40)[\w-]{1,63}(?:\.[\w-]{1,63})+'), GONE),
    (re.compile(r'\b(?:sk|pk|rk|sess|rt|gh[pousr]|github_pat|glpat|xox[abeoprs]|npm|hf|ya29|AKIA|ASIA|AIza)[-_.]?[\w-]{12,}'), GONE),
    (re.compile(r'\beyJ[\w-]{8,}(?:\.[\w-]+)*'), GONE),
    (re.compile(r'\b(?:org|user|acct|account|usr)[-_](?=[A-Za-z]*\d)[A-Za-z0-9]{8,}\b'), GONE),
    # folders of Windows, also with doubled strokes, as a file address, in a share, from Git Bash or WSL, or escaped for an address
    (re.compile(r'(?i)(?:file:/{2,3})?(?<![a-z0-9])[a-z]:[\\/]+(?:[^\\/:*?"\'<>|\r\n]{1,255}[\\/]+)*[^\\/:*?"\'<>|\r\n\s,;)\]}]*'), FOLDER),
    (re.compile(r'(?i)(?<![a-z0-9%])[a-z]%3A(?:%5C|%2F|/)[^\s"\'<>&]*'), FOLDER),
    (re.compile(r'(?<![\\\w:])\\\\{1,2}[\w.$?-]+\\+[^\s"\'<>|]+'), FOLDER),
    (re.compile(r'(?i)(?<![\w.:/])(?:/mnt/[a-z]|/[a-z]|/cygdrive/[a-z])?/(?:users|home|documents and settings)/[^\s"\'<>|,;)\]}]+'), FOLDER),
    (re.compile(r'(?<![\w/])~[\\/]+[^\s"\'<>|,;)\]}]+'), FOLDER),
]
COMMON = {'user', 'admin', 'administrator', 'guest', 'default', 'public', 'test', 'owner', 'desktop', 'localhost', 'laptop', 'home'}


def own():
    """The names of this computer and of who uses it, which can be in a text without any folder"""
    names = {getpass.getuser(), Path.home().name, os.environ.get('COMPUTERNAME') or '', os.environ.get('USERDOMAIN') or '', socket.gethostname()}
    return sorted((n for n in names if len(n) > 2 and n.lower() not in COMMON), key=len, reverse=True)


class Cleaner:
    def __init__(self, names=()):
        """names: more words that nobody else may see"""
        words = [re.escape(n) for n in dict.fromkeys([*names, *own()]) if n]
        self.words = re.compile(r'(?i)(?<![^\W_])(?:' + '|'.join(words) + r')(?![^\W_])') if words else None

    def text(self, value):
        for pattern, put in TEXT:
            value = pattern.sub(put, value)
        return self.words.sub(GONE, value) if self.words else value

    @staticmethod
    def private(key):
        name = re.sub('[^a-z0-9]', '', key.lower())
        return name in NAMES or any(part in name for part in PARTS)

    def __call__(self, value, depth=0):
        """The same without all of that"""
        if isinstance(value, str):
            if value[:1] in '{["' and depth < 6:            # an answer of a tool, or a text in it that is JSON again
                try:
                    inner = json.loads(value)
                except ValueError:
                    inner = None
                if isinstance(inner, (dict, list, str)):
                    clean = self(inner, depth + 1)
                    return value if clean == inner else json.dumps(clean, separators=(',', ':'), ensure_ascii=False)
            return self.text(value)
        if isinstance(value, dict):
            return {k if re.fullmatch('[a-z_]{1,40}', k) else self.text(k): GONE if self.private(k) and v not in (None, True, False) else self(v, depth) for k, v in value.items()}
        return [self(v, depth) for v in value] if isinstance(value, list) else value

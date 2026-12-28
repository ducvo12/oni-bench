"""read_file, write_file, edit_file, list_files and delete_file: the private files of one run, for the agent and for its scripts.

All access goes through this module, whoever asks. The folder is workspace in the session folder, so a new run starts with an empty one, and what is in it stays when
the server or the contestant's context starts anew. Paths are checked here and never leave the folder.
"""
import os
import re
import stat
import time

from configuration import Refusal

QUOTA = 32 << 20            # bytes of all files together
MOST_FILES = 10_000         # files and folders. Empty ones have no size, but they are not free
ANSWER = 100_000            # characters of one answer for the model. Scripts read files of any length
NAME = re.compile(r'[^\x00-\x1f\x7f<>:"/\\|?*]{1,100}(?<![. ])')
DEVICE = re.compile(r'(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\..*)?', re.I)       # names that Windows keeps for itself

PATHS = 'Paths are relative to your workspace and use /, for example "notes/plan.md". Upper and lower case are the same file.'
ONLY = 'Your workspace is a private folder for this run. It starts empty, and it stays when time passes and when your context is shortened. Your scripts see the same files.'
PATH = dict(type='string', description='The file, relative to the workspace, with /.')


def tool(name, description, required, **properties):
    return dict(name=name, description=description, inputSchema=dict(type='object', additionalProperties=False, required=required, properties=properties))


TOOLS = [
    tool('read_file', f'Returns the `content` of one text file of your workspace. {PATHS} A file over {ANSWER} characters gives `too_large`: read the part you need with a script. '
         'Errors: `not_found`, `not_a_file` for a folder, `not_text` for a file that is not UTF-8, `too_large`, `invalid_path` and `invalid_parameter`.', ['path'], path=PATH),
    tool('write_file', f'Creates a text file in your workspace, or replaces it. {ONLY} {PATHS} Missing folders are created. All files together can have {QUOTA >> 20} MB. Returns the `path` and the size '
         'in `bytes`. Errors, which leave the old file as it was: `quota_exceeded`, `too_many_files`, `not_a_file`, `invalid_path` and `invalid_parameter`.',
         ['path', 'content'], path=PATH, content=dict(type='string', description='The whole new content.')),
    tool('edit_file', 'Replaces a piece of text in one file of your workspace. `old_text` must occur exactly once, unless `replace_all` is true. Returns the `path`, the new size in `bytes` and the '
         'number of `replacements`. Errors, which leave the file as it was: `text_not_found`, `text_not_unique`, and those of `read_file` and `write_file`.', ['path', 'old_text', 'new_text'], path=PATH,
         old_text=dict(type='string', minLength=1, description='The text to replace, exactly as it is in the file.'), new_text=dict(type='string', description='The text to put there. Empty deletes it.'),
         replace_all=dict(type='boolean', description='Replace every occurrence. Default: false.')),
    tool('list_files', 'Lists the files of your workspace with their sizes, in all folders, sorted by path. `used_bytes` and `quota_bytes` are for the whole workspace. '
         'Errors: `not_found` or `not_a_folder` for `path`, `too_large` if the list is too long for one answer, `invalid_path` and `invalid_parameter`.', [],
         path=dict(type='string', description='Only this folder and what is in it. Omit it for everything.')),
    tool('delete_file', 'Deletes one file of your workspace, and the folders that become empty. This cannot be undone. Returns the `path`. '
         'Errors: `not_found`, `not_a_file`, `invalid_path` and `invalid_parameter`.', ['path'], path=PATH)]


def wrong(code, message):
    return Refusal(dict(error=code, message=message))


def settle(name, given):
    """The arguments, if they have the right names and types."""
    shape = next(t for t in TOOLS if t['name'] == name)['inputSchema']
    if not isinstance(given, dict):
        raise wrong('invalid_parameter', 'The arguments must be an object.')
    for key in [*given, *shape['required']]:
        if key not in shape['properties']:
            raise wrong('invalid_parameter', f'Unknown parameter {key[:60]!r}.')
        if key not in given:
            raise wrong('invalid_parameter', f'{key} is missing.')
        kind = dict(string=str, boolean=bool)[shape['properties'][key]['type']]
        if type(given[key]) is not kind:
            raise wrong('invalid_parameter', f'{key} must be a {shape["properties"][key]["type"]}.')
    if given.get('old_text') == '':
        raise wrong('invalid_parameter', 'old_text must not be empty.')
    return given


class Workspace:
    def __init__(self, folder):
        """folder: the session folder. The server gives none before a run."""
        self.root = '\\\\?\\' + os.path.join(os.path.realpath(folder), 'workspace')         # so that Windows takes every name as it is, and long ones too
        self.spare = f'{self.root}.{os.getpid()}'
        os.makedirs(self.root, exist_ok=True)
        self.plain(self.root)
        self.count()

    @staticmethod
    def plain(path):
        """What is there: file, folder or None. Nothing here makes links, and one from somewhere else is not followed."""
        try:
            facts = os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            return None
        if facts.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise wrong('invalid_path', 'Links are not allowed.')
        return 'folder' if stat.S_ISDIR(facts.st_mode) else 'file'

    def place(self, path):
        """The full path. Every folder on the way is a real folder, or missing."""
        parts = path.split('/')
        if len(path) > 200 or len(parts) > 10 or not all(NAME.fullmatch(p) and not DEVICE.fullmatch(p) for p in parts):
            raise wrong('invalid_path', 'Use a relative path with /, without "..", with at most 200 characters and 10 parts, and only names that Windows allows.')
        try:
            path.encode()
        except UnicodeEncodeError:
            raise wrong('invalid_path', 'The path is not valid text.') from None
        at = self.root
        for i, part in enumerate(parts):
            at = f'{at}\\{part}'
            if self.plain(at) == 'file' and i < len(parts) - 1:
                raise wrong('not_found', 'A folder of this path is a file.')
        return at

    def walk(self, top):
        for entry in sorted(os.scandir(top), key=lambda e: e.name):
            kind = self.plain(entry.path)
            yield entry.path, kind
            if kind == 'folder':
                yield from self.walk(entry.path)

    def count(self):
        """Files can only change through this object while it is used. So it counts once, and then keeps the sum."""
        self.used = self.entries = 0
        for path, kind in self.walk(self.root):
            self.entries += 1
            self.used += os.lstat(path).st_size if kind == 'file' else 0

    # ---- for the tools and for the files of a script
    def kind(self, path):
        return self.plain(self.place(path))

    def read(self, path):
        at = self.place(path)
        kind = self.plain(at)
        if kind != 'file':
            raise wrong(*(('not_a_file', 'This is a folder.') if kind else ('not_found', 'There is no such file.')))
        with open(at, 'rb') as f:
            return f.read()

    def write(self, path, data):
        at = self.place(path)
        kind = self.plain(at)
        if kind == 'folder':
            raise wrong('not_a_file', 'This is a folder.')
        old = os.lstat(at).st_size if kind else 0
        if self.used - old + len(data) > QUOTA:
            raise wrong('quota_exceeded', f'The workspace has {QUOTA} bytes and {self.used} are used. This file would need {len(data)}.')
        parent, missing = os.path.dirname(at), []
        while not os.path.isdir(parent):
            missing.append(parent)
            parent = os.path.dirname(parent)
        if self.entries + len(missing) + (not kind) > MOST_FILES:
            raise wrong('too_many_files', f'The workspace can have {MOST_FILES} files and folders.')
        try:
            with open(self.spare, 'wb') as f:
                f.write(data)
            for folder in reversed(missing):
                os.mkdir(folder)
                self.entries += 1
            for wait in [.02] * 50 + [0]:       # Windows can refuse this while a virus scanner reads the file.
                try:
                    os.replace(self.spare, at)
                    break
                except PermissionError:
                    if not wait:
                        raise
                    time.sleep(wait)
        finally:
            if os.path.exists(self.spare):
                os.unlink(self.spare)
        self.used += len(data) - old
        self.entries += not kind

    def delete(self, path):
        at = self.place(path)
        size = len(self.read(path))
        os.unlink(at)
        self.used, self.entries, folder = self.used - size, self.entries - 1, os.path.dirname(at)
        while folder != self.root and not os.listdir(folder):
            os.rmdir(folder)
            self.entries, folder = self.entries - 1, os.path.dirname(folder)

    # ---- the tools
    def text(self, path):
        try:
            return self.read(path).decode('utf-8')
        except UnicodeDecodeError:
            raise wrong('not_text', 'The file is not UTF-8 text. A script can open it in binary mode.') from None

    @staticmethod
    def coded(text):
        try:
            return text.encode()
        except UnicodeEncodeError:
            raise wrong('invalid_parameter', 'The text has characters that cannot be stored.') from None

    def read_file(self, path):
        return dict(content=self.text(path))

    def write_file(self, path, content):
        data = self.coded(content)
        self.write(path, data)
        return dict(path=path, bytes=len(data))

    def edit_file(self, path, old_text, new_text, replace_all=False):
        text = self.text(path)
        n = text.count(old_text)
        if not n:
            raise wrong('text_not_found', 'old_text is not in the file.')
        if n > 1 and not replace_all:
            raise wrong('text_not_unique', f'old_text occurs {n} times. Give more of the text around it, or set replace_all.')
        if len(self.coded(text)) + n * (len(self.coded(new_text)) - len(self.coded(old_text))) > QUOTA:         # before it is made
            raise wrong('quota_exceeded', f'The workspace has {QUOTA} bytes.')
        return dict(self.write_file(path, text.replace(old_text, new_text)), replacements=n)

    def list_files(self, path=None):
        top = self.root if path is None else self.place(path)
        kind = self.plain(top)
        if kind != 'folder':
            raise wrong(*(('not_a_folder', 'This is a file.') if kind else ('not_found', 'There is no such folder.')))
        rows = sorted([at[len(self.root) + 1:].replace('\\', '/'), os.lstat(at).st_size] for at, k in self.walk(top) if k == 'file')
        return dict(files=dict(fields=['path', 'bytes'], rows=rows), used_bytes=self.used, quota_bytes=QUOTA)

    def delete_file(self, path):
        self.delete(path)
        return dict(path=path)

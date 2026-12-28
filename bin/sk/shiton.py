# Runtime for Shiton compiled to Python (bin/shiton/python.sk), aimed at
# readable, idiomatic bootstrap code.
from dataclasses import dataclass, field as _field, fields as _fields
import datetime
import errno
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib


class Thrown_(Exception):
    def __init__(self, why):
        self.why = why


def ended_(status):
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)


def signed_(x, bits):
    x &= (1 << bits) - 1
    return x - (1 << bits) if x >> (bits - 1) else x


def quot_(a, b):
    return a // b if (a < 0) == (b < 0) else -(-a // b)


def rem_(a, b):
    return a - quot_(a, b) * b


def cmp_(a, b):
    return (a > b) - (a < b)


class Box_:
    __slots__ = ("v",)

    def __init__(self, v):
        self.v = v


class Field_:
    __slots__ = ("of", "name")

    def __init__(self, of, name):
        self.of, self.name = of, name

    @property
    def v(self):
        return getattr(self.of, self.name)

    @v.setter
    def v(self, value):
        setattr(self.of, self.name, value)

    def __eq__(self, other):
        return isinstance(other, Field_) and self.of is other.of and self.name == other.name


class Item_:
    __slots__ = ("of", "at")

    def __init__(self, of, at):
        self.of, self.at = of, at

    @property
    def v(self):
        return self.of[self.at]

    @v.setter
    def v(self, value):
        self.of[self.at] = value

    def __eq__(self, other):
        return isinstance(other, Item_) and self.of is other.of and self.at == other.at

    def __getitem__(self, s):
        if isinstance(s, slice):
            stop = None if s.stop is None else self.at + s.stop
            return self.of[self.at + (s.start or 0):stop:s.step]
        return self.of[self.at + s]


class Struct_:
    _vals = {}
    _names = None

    def __init_subclass__(cls):
        super().__init_subclass__()
        cls._names = None

    @classmethod
    def _field_names(cls):
        if cls._names is None:
            cls._names = tuple(f.name for f in _fields(cls))
        return cls._names

    def copy(self):
        out = self.__class__.__new__(self.__class__)
        vals = self._vals
        for name in self._field_names():
            v = getattr(self, name)
            setattr(out, name, copy_(v, vals[name]) if name in vals else v)
        return out

    def set(self, other):
        vals = self._vals
        for name in self._field_names():
            v = getattr(other, name)
            if name in vals:
                cur = getattr(self, name)
                if cur is None or v is None or isinstance(cur, tuple) or isinstance(v, tuple):
                    setattr(self, name, copy_(v, vals[name]))
                else:
                    set_(cur, v, vals[name])
            else:
                setattr(self, name, v)

    def swap(self, other):
        if self is other:
            return
        vals = self._vals
        for name in self._field_names():
            a, b = getattr(self, name), getattr(other, name)
            if name in vals and not (a is None or b is None or isinstance(a, tuple) or isinstance(b, tuple)):
                swap_(a, b, vals[name])
            else:
                setattr(self, name, b)
                setattr(other, name, a)


_UNSET = object()


class Union_:
    __slots__ = ("tag", "val")
    _tag0 = ""
    _val0 = staticmethod(lambda: None)
    _vals = {}

    def __init__(self, tag=None, val=_UNSET):
        if tag is None:
            self.tag = self._tag0
            self.val = self._val0()
        else:
            self.tag = tag
            self.val = self._val0() if val is _UNSET else val

    def get(self, tag):
        if self.tag != tag:
            return None
        if tag in self._vals:
            return copy_(self.val, self._vals[tag])
        return self.val

    def at(self, tag):
        return self.val if self.tag == tag else None

    def field(self, tag):
        return Field_(self, "val") if self.tag == tag else None

    def copy(self):
        v = copy_(self.val, self._vals[self.tag]) if self.tag in self._vals else self.val
        return self.__class__(self.tag, v)

    def set(self, other):
        self.tag = other.tag
        self.val = copy_(other.val, self._vals[other.tag]) if other.tag in self._vals else other.val

    def swap(self, other):
        self.tag, other.tag = other.tag, self.tag
        self.val, other.val = other.val, self.val


def copy_(x, deep=0):
    if deep:
        return [copy_(e, deep - 1) for e in x]
    if isinstance(x, (Struct_, Union_, bytearray, list)):
        return x.copy()
    if isinstance(x, tuple):
        return tuple(copy_(e) for e in x)
    return x


def set_(to, src, deep=0):
    if deep:
        for i, b in enumerate(src):
            a = to[i]
            if deep == 1 and (a is None or b is None or isinstance(a, tuple) or isinstance(b, tuple)):
                to[i] = copy_(b)
            else:
                set_(a, b, deep - 1)
    elif isinstance(to, (Struct_, Union_)):
        to.set(src)
    else:
        to[:] = src


def swap_(a, b, deep=0):
    if a is b:
        return
    if deep:
        for i in range(len(a)):
            x, y = a[i], b[i]
            if deep == 1 and (x is None or y is None or isinstance(x, tuple) or isinstance(y, tuple)):
                a[i], b[i] = y, x
            else:
                swap_(x, y, deep - 1)
    elif isinstance(a, (Struct_, Union_)):
        a.swap(b)
    else:
        a[:], b[:] = b[:], a[:]


def swap_box_(a, b):
    a.v, b.v = b.v, a.v


def filled_(of, *parts):
    for at, x in parts:
        of[at] = x
    return of


def len_vec_(b):
    v = b.v
    return 0 if v is None else len(v)


def vec_all_(b):
    v = b.v
    return [] if v is None else v


def buf_all_(b):
    v = b.v
    return bytearray() if v is None else v


def bytes_vec_(b):
    v = b.v
    return b"" if v is None else bytes(v)


def part_vec_(b, off, count):
    v = b.v
    return [] if v is None else v[off:off + count]


def part_buf_(b, off, count):
    v = b.v
    return bytearray() if v is None else v[off:off + count]


def part_bytes_(b, off, count):
    v = b.v
    return b"" if v is None else bytes(v[off:off + count])


def push_vec_(b, x):
    v = b.v
    if v is None:
        v = b.v = []
    v.append(x)


def push_buf_(b, x):
    v = b.v
    if v is None:
        v = b.v = bytearray()
    v.append(x)


def extend_vec_(b, items):
    v = b.v
    if v is None:
        v = b.v = []
    v.extend(items)


def extend_buf_(b, items):
    v = b.v
    if v is None:
        v = b.v = bytearray()
    v.extend(items)


def pop_vec_(b):
    v = b.v
    return v.pop() if v else None


def pop_double_(b):
    v = b.v
    return (v.pop(),) if v else None


def cut_vec_(b, n):
    v = b.v
    if v is not None:
        del v[n:]


_buf_pending_ = {}


def buf_next_(b, need):
    v = b.v
    if v is None:
        v = b.v = bytearray()
    buf = bytearray(need)
    _buf_pending_[id(v)] = buf
    return buf


def buf_commit_(b, n):
    v = b.v
    pending = None if v is None else _buf_pending_.pop(id(v), None)
    if not n:
        return
    if pending is None or n > len(pending):
        outside_(n, 0 if pending is None else len(pending))
    v.extend(pending[:n])


def clear_vec_(b):
    v = b.v
    if v is not None:
        v.clear()


def resize_buf_(b, n):
    v = b.v
    if v is None:
        if not n:
            return
        v = b.v = bytearray()
    if n < len(v):
        del v[n:]
    elif n > len(v):
        v.extend(bytes(n - len(v)))


def resize_vec_(b, n, make):
    v = b.v
    if v is None:
        if not n:
            return
        v = b.v = []
    if n < len(v):
        del v[n:]
    elif n > len(v):
        v.extend(make() for _ in range(n - len(v)))


def added_(b, x):
    v = b.v
    if v is None:
        v = b.v = []
    v.append(x)
    return v[-1]


def added_box_(b, x):
    v = b.v
    if v is None:
        v = b.v = []
    v.append(x)
    return Item_(v, len(v) - 1)


def added_buf_(b):
    v = b.v
    if v is None:
        v = b.v = bytearray()
    v.append(0)
    return Item_(v, len(v) - 1)


def only_(b, pred):
    v = b.v
    if v is not None:
        v[:] = [x for x in v if pred(x)]


def only_box_(b, pred):
    v = b.v
    if v is not None:
        v[:] = [v[i] for i in range(len(v)) if pred(Item_(v, i))]


def vec_iter_(b):
    v = b.v
    return iter(() if v is None else v)


def has_map_(b, k):
    d = b.v
    return d is not None and k in d


def get_map_(b, k):
    d = b.v
    return None if d is None else d.get(k)


def get_double_(b, k):
    d = b.v
    return (d[k],) if d is not None and k in d else None


def find_map_(b, k):
    d = b.v
    return Item_(d, k) if d is not None and k in d else None


def put_map_(b, k, val):
    d = b.v
    if d is None:
        d = b.v = {}
    d[k] = val


def remove_map_(b, k):
    d = b.v
    if d is not None and k in d:
        del d[k]
        return True
    return False


def clear_map_(b):
    d = b.v
    if d is not None:
        d.clear()


def map_items_(b):
    d = b.v
    return [] if d is None else list(d.items())


def map_iter_(b):
    d = b.v
    return iter(() if d is None else list(d.items()))


def add_set_(b, k):
    d = b.v
    if d is None:
        d = b.v = {}
    d[k] = None


def set_items_(b):
    d = b.v
    return [] if d is None else list(d)


def set_iter_(b):
    d = b.v
    return iter(() if d is None else list(d))


def add_hashset_(b, k):
    s = b.v
    if s is None:
        s = b.v = set()
    s.add(k)


def remove_hashset_(b, k):
    s = b.v
    if s is not None and k in s:
        s.remove(k)
        return True
    return False


class Iter_:
    __slots__ = ("make", "args")

    def __init__(self, make, *args):
        self.make, self.args = make, args

    def __iter__(self):
        return self.make(*self.args)

    def __call__(self, put):
        for x in self:
            if put(x):
                return


@dataclass(eq=False)
class c__wasi_ciovec(Struct_):
    buf: object = None
    buf_len: object = 0


@dataclass(eq=False)
class c__wasi_iovec(Struct_):
    buf: object = None
    buf_len: object = 0


@dataclass(eq=False)
class c__wasi_prestat(Struct_):
    tag: object = 0
    name_len: object = 0


_WASI_ERRNO = {
    errno.EACCES: 2,
    errno.EAGAIN: 6,
    errno.EBADF: 8,
    errno.EEXIST: 20,
    errno.EFAULT: 21,
    errno.EINTR: 27,
    errno.EINVAL: 28,
    errno.EIO: 29,
    errno.EISDIR: 31,
    errno.ENAMETOOLONG: 37,
    errno.ENOENT: 44,
    errno.ENOMEM: 48,
    errno.ENOTDIR: 54,
    errno.EPERM: 63,
    errno.ERANGE: 68,
}


def wasi_errno_(code):
    return _WASI_ERRNO.get(code, 29)


def get_bytes_(of, count):
    if not count:
        return b""
    return bytes(of.of[of.at:of.at + count] if isinstance(of, Item_) else of[:count])


def put_bytes_(to, data):
    if not data:
        return
    if isinstance(to, Item_):
        to.of[to.at:to.at + len(data)] = data
    else:
        to[:len(data)] = data


def c__proc_exit(status):
    ended_(status & 0xff)


def c__fd_read(fd, iovs, iovs_len, nread):
    if not iovs_len:
        nread.v = 0
        return 0
    vecs = [iovs[i] for i in range(iovs_len)] if isinstance(iovs, (list, Item_)) else [iovs]
    for iov in vecs:
        if not iov.buf_len:
            continue
        try:
            got = os.read(fd, iov.buf_len)
        except OSError as error:
            return wasi_errno_(error.errno)
        put_bytes_(iov.buf, got)
        nread.v = len(got)
        return 0
    nread.v = 0
    return 0


def c__fd_write(fd, iovs, iovs_len, nwritten):
    if not iovs_len:
        nwritten.v = 0
        return 0
    vecs = [iovs[i] for i in range(iovs_len)] if isinstance(iovs, (list, Item_)) else [iovs]
    for iov in vecs:
        if not iov.buf_len:
            continue
        try:
            n = os.write(fd, get_bytes_(iov.buf, iov.buf_len))
        except OSError as error:
            return wasi_errno_(error.errno)
        nwritten.v = n
        return 0
    nwritten.v = 0
    return 0


def c__fd_close(fd):
    try:
        os.close(fd)
        return 0
    except OSError as error:
        return wasi_errno_(error.errno)


def c__fd_prestat_get(fd, buf):
    if fd in (3, 4):
        buf.tag = 0
        buf.name_len = 1
        return 0
    return 8


def c__fd_prestat_dir_name(fd, path, path_len):
    if fd == 3:
        put_bytes_(path, b"."[:path_len])
        return 0
    if fd == 4:
        put_bytes_(path, b"/"[:path_len])
        return 0
    return 8


def c__path_open(dirfd, dirflags, path, path_len, oflags, rights_base, rights_inh, fdflags, opened_fd):
    rel = get_bytes_(path, path_len)
    if dirfd == 3:
        full = rel
    elif dirfd == 4:
        full = b"/" if rel in (b".", b"") else b"/" + rel
    else:
        return 8
    want_read = bool(rights_base & 0x2)
    want_write = bool(rights_base & 0x40)
    flags = getattr(os, "O_CLOEXEC", 0)
    if want_read and want_write:
        flags |= os.O_RDWR
    elif want_write:
        flags |= os.O_WRONLY
    else:
        flags |= os.O_RDONLY
    if oflags & 1:
        flags |= os.O_CREAT
    if oflags & 2:
        flags |= getattr(os, "O_DIRECTORY", 0)
    if oflags & 4:
        flags |= os.O_EXCL
    if oflags & 8:
        flags |= os.O_TRUNC
    if fdflags & 1:
        flags |= os.O_APPEND
    try:
        opened_fd.v = os.open(full, flags, 0o666)
        return 0
    except OSError as error:
        return wasi_errno_(error.errno)


def c__clock_time_get(clock_id, precision, out_t):
    out_t.v = time.time_ns() if clock_id == 0 else time.monotonic_ns()
    return 0


class _JsonNum:
    __slots__ = ("raw",)

    def __init__(self, s):
        self.raw = s.encode("ascii")


class _JsonObj:
    __slots__ = ("pairs",)

    def __init__(self, pairs):
        self.pairs = pairs


def _json_bad_const(s):
    raise ValueError("invalid JSON constant: " + s)


def py_parse_json_(raw, emit, out_line, out_col):
    b = bytes(raw)
    if b.startswith(b"\xef\xbb\xbf"):
        out_line.v, out_col.v = 1, 1
        return b"unexpected UTF-8 BOM"
    try:
        text = b.decode("utf-8")
    except UnicodeDecodeError as e:
        out_line.v, out_col.v = 1, 1
        return str(e).encode("utf-8")
    try:
        doc = json.loads(
            text,
            parse_int=_JsonNum,
            parse_float=_JsonNum,
            parse_constant=_json_bad_const,
            object_pairs_hook=_JsonObj,
        )
    except json.JSONDecodeError as e:
        out_line.v, out_col.v = e.lineno, e.colno
        return e.msg.encode("utf-8")
    except (ValueError, RecursionError) as e:
        out_line.v, out_col.v = 1, 1
        return str(e).encode("utf-8")

    # Iterative traversal so deep nesting never hits Python recursion limits.
    stack = [(0, doc, 0)]
    while stack:
        kind, val, depth = stack.pop()
        if kind == 1:
            if not emit(6, False, b""):
                return b"aborted by sink"
            continue
        if kind == 2:
            if not emit(8, False, b""):
                return b"aborted by sink"
            continue
        if kind == 3:
            try:
                kb = val.encode("utf-8")
            except UnicodeEncodeError:
                return b"unpaired surrogate escape"
            if not emit(4, False, kb):
                return b"aborted by sink"
            continue
        if val is None:
            if not emit(0, False, b""):
                return b"aborted by sink"
        elif isinstance(val, bool):
            if not emit(1, val, b""):
                return b"aborted by sink"
        elif isinstance(val, _JsonNum):
            if not emit(2, False, val.raw):
                return b"aborted by sink"
        elif isinstance(val, str):
            try:
                sb = val.encode("utf-8")
            except UnicodeEncodeError:
                return b"unpaired surrogate escape"
            if not emit(3, False, sb):
                return b"aborted by sink"
        elif isinstance(val, list):
            if depth >= 512:
                return b"nesting too deep"
            if not emit(5, False, b""):
                return b"aborted by sink"
            stack.append((1, None, depth))
            for item in reversed(val):
                stack.append((0, item, depth + 1))
        elif isinstance(val, _JsonObj):
            if depth >= 512:
                return b"nesting too deep"
            if not emit(7, False, b""):
                return b"aborted by sink"
            stack.append((2, None, depth))
            for k, v in reversed(val.pairs):
                stack.append((0, v, depth + 1))
                stack.append((3, k, depth + 1))
    return None


def py_parse_toml_(raw, emit):
    b = bytes(raw)
    if b.startswith(b"\xef\xbb\xbf"):
        b = b[3:]
    try:
        text = b.decode("utf-8")
        doc = tomllib.loads(text)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        return str(e).encode("utf-8")

    def walk_val(val, depth):
        if isinstance(val, bool):
            return None if emit(1, 3, b"true" if val else b"false") else b"aborted"
        if isinstance(val, int):
            if val < -(1 << 63) or val > (1 << 63) - 1:
                return b"integer out of range"
            return None if emit(1, 1, str(val).encode("ascii")) else b"aborted"
        if isinstance(val, float):
            if math.isnan(val):
                sb = b"nan"
            elif math.isinf(val):
                sb = b"inf" if val > 0 else b"-inf"
            else:
                sb = repr(val).encode("ascii")
            return None if emit(1, 2, sb) else b"aborted"
        if isinstance(val, str):
            return None if emit(1, 0, val.encode("utf-8")) else b"aborted"
        if isinstance(val, datetime.datetime):
            kind = 4 if val.tzinfo is not None else 5
            return None if emit(1, kind, val.isoformat().encode("ascii")) else b"aborted"
        if isinstance(val, datetime.date):
            return None if emit(1, 6, val.isoformat().encode("ascii")) else b"aborted"
        if isinstance(val, datetime.time):
            s = val.isoformat()
            if val.microsecond:
                s = s.rstrip("0")
            return None if emit(1, 7, s.encode("ascii")) else b"aborted"
        if isinstance(val, list):
            if depth >= 64:
                return b"nesting too deep"
            if not emit(2, 0, b""):
                return b"aborted"
            for item in val:
                err = walk_val(item, depth + 1)
                if err is not None:
                    return err
            return None if emit(3, 0, b"") else b"aborted"
        if isinstance(val, dict):
            if depth >= 64:
                return b"nesting too deep"
            if not emit(4, 0, b""):
                return b"aborted"
            for k, v in val.items():
                if not emit(0, 0, k.encode("utf-8")):
                    return b"aborted"
                err = walk_val(v, depth + 1)
                if err is not None:
                    return err
            return None if emit(5, 0, b"") else b"aborted"
        return b"unsupported TOML value"

    for k, v in doc.items():
        if not emit(0, 0, k.encode("utf-8")):
            return b"aborted"
        err = walk_val(v, 0)
        if err is not None:
            return err
    return None


def proc_run_(argv, stdin, out, err_out):
    if not argv:
        return -28
    try:
        got = subprocess.run(argv, input=bytes(stdin), capture_output=True)
    except OSError as error:
        return -wasi_errno_(error.errno)
    out.v = got.stdout
    err_out.v = got.stderr
    return (128 - got.returncode) if got.returncode < 0 else got.returncode


def fs_abs_(path, out):
    try:
        out.v = os.fsencode(os.path.realpath(os.fsdecode(path)))
        return 0
    except OSError as error:
        return wasi_errno_(error.errno)


def fs_is_dir_(path):
    return os.path.isdir(path)


def fs_mkdir_all_(path):
    if not path:
        return 0
    try:
        os.makedirs(path, exist_ok=True)
        return 0
    except OSError as error:
        return wasi_errno_(error.errno)


def fs_temp_dir_(prefix, out):
    try:
        d = tempfile.mkdtemp(prefix=os.fsdecode(prefix))
        out.v = os.fsencode(os.path.realpath(d))
        return 0
    except OSError as error:
        return wasi_errno_(error.errno)


def fs_remove_all_(path):
    if not os.path.lexists(path):
        return 0
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)
        return 0
    except OSError as error:
        return wasi_errno_(error.errno)


def fs_exists_(path):
    return os.path.exists(path)


def fs_read_dir_(path, out):
    try:
        names = sorted(os.listdir(path))
    except OSError as error:
        return wasi_errno_(error.errno)
    out.v = [os.fsencode(n) for n in names]
    return 0


def os_get_env_(name, out):
    v = os.environ.get(os.fsdecode(name))
    if v is None:
        return False
    out.v = os.fsencode(v)
    return True


class G:
    pass


def run_(main):
    def go():
        try:
            ended_(main([os.fsencode(arg) for arg in sys.argv]) & 0xff)
        except BaseException:
            sys.excepthook(*sys.exc_info())
            ended_(70)

    sys.setrecursionlimit(1 << 20)
    threading.stack_size(1 << 28)
    t = threading.Thread(target=go)
    t.start()
    t.join()


# ---- shiton ----


@dataclass(eq=False)
class File(Struct_):
    fd: int = 0

    def close(self):
        if self.fd >= 0:
            _u_1 = c__fd_close(self.fd)
            self.fd = -1

    def read(self, buf):
        if len(buf) == 0:
            return 0
        iov = c__wasi_iovec(buf=buf, buf_len=len(buf))
        n = Box_(0)
        while True:
            _gives_2 = c__fd_read(self.fd, iov, 1, n)
            break
            break
        err = _gives_2
        if not err == 0:
            raise Thrown_(Err.make(err))
        return n.v

    def write(self, bytes_):
        if len(bytes_) == 0:
            return 0
        iov = c__wasi_ciovec(buf=bytes_, buf_len=len(bytes_))
        n = Box_(0)
        while True:
            _gives_3 = c__fd_write(self.fd, iov, 1, n)
            break
            break
        err = _gives_3
        if not err == 0:
            raise Thrown_(Err.make(err))
        return n.v


class Err(Union_):
    _tag0 = 'code'
    _val0 = staticmethod(lambda: 0)

    @classmethod
    def make(cls, x_):
        self = cls()
        _t_4 = Err('code', x_)
        self.set(_t_4)
        return self

    @classmethod
    def make_2(cls, x_):
        self = cls()
        _t_5 = Err('wrong', x_)
        self.set(_t_5)
        return self

    @classmethod
    def make_3(cls, x_):
        self = cls()
        _t_6 = Err('parse', x_)
        self.set(_t_6)
        return self

    def what(self):
        return self.visit(What())

    def visit(self, vis_):
        if (v_ := self.get('code')) is not None:
            return vis_.copy().visitValue(b'code', v_)
        if (v_ := self.get('msg')) is not None:
            return vis_.copy().visitValue_2(b'msg', v_)
        if (v_ := self.get('parse')) is not None:
            return vis_.copy().visitValue_3(b'parse', v_)
        if (v_ := self.get('wrong')) is not None:
            return vis_.copy().visitValue_3(b'wrong', v_)
        while True:
            pass


@dataclass(eq=False)
class ParseError(Struct_):
    line: int = 0
    column: int = 0
    message: bytes = b''

    def what(self):
        def _fn_7(f):
            _u_8 = f.out(b'line ').out_2(self.line).outChar(58).out_2(self.column).out(b': ').out(self.message)
        return fmtStr(_fn_7)


@dataclass(eq=False)
class Wrong(Struct_):
    at: object = None
    text: bytes = b''

    def what(self):
        def _fn_9(f):
            _u_10 = f.out_3(self)
        return fmtStr(_fn_9)


@dataclass(eq=False)
class Token(Struct_):
    kind: int = 0
    text: bytes = b''
    path: bytes = b''
    line: int = 0
    column: int = 0
    binds: int = 0
    word: bool = False

    def error(self, what):
        return Wrong(self, what)

    def error_2(self, what, of):
        return self.error(filled([what], [of]))

    def error_3(self, what, a):
        return self.error(filled_3(what, a, a, a))

    def says(self, what):
        return (self.kind == 1 or self.kind == 5) and self.text == what

    def isHeader(self):
        if not self.kind == 1 or not self.word:
            return False
        for word in split(G.HEADERS, 32):
            if self.text == word:
                return True
        return self.text == b'return' or self.text == b'yield' or self.text == b'tail'

    def said(self):
        if self.kind == 10:
            return b'the end of a line'
        if self.kind == 8:
            return b'a deeper line'
        if self.kind == 9:
            return b'the end of a block'
        if self.kind == 11:
            return b'the end'
        return quoted(self.text)

    def error_4(self, what, a, b):
        return self.error(filled_3(what, a, b, b))

    def isBodyHeader(self):
        if not self.kind == 1 or not self.word:
            return False
        for word in split(G.BODY_HEADERS, 32):
            if self.text == word:
                return True
        return False

    def isAssign(self):
        if not self.kind == 5:
            return False
        for op in split(G.ASSIGNS, 32):
            if self.text == op:
                return True
        return False

    def error_5(self, what, of):
        return self.error(filled([what], of))

    def error_6(self, what, more, a):
        return self.error_4(what, more, a)

    def touch(self, b):
        return self.line == b.line and self.column + 1 == b.column

    def string(self):
        return self.literal()

    def literal(self):
        s = self.text[1:1 + len(self.text) - 2]
        made = Box_(None)
        i = 0
        while i < len(s):
            if not s[i] == 92:
                push_buf_(made, s[i])
                i += 1
            elif s[i + 1] == 120:
                if i + 3 >= len(s) or digit(s[i + 2]) > 15 or digit(s[i + 3]) > 15:
                    raise Thrown_(Err.make_2(self.error(b'\\x takes two digits of hex')))
                push_buf_(made, digit(s[i + 2]) * 16 + digit(s[i + 3]))
                i += 4
            else:
                push_buf_(made, self.escaped(s[i + 1]))
                i += 2
        return bytes(buf_all_(made))

    def escaped(self, letter):
        if letter == 48:
            return 0
        of = G.ESCAPES
        i = 0
        while i < len(of):
            if of[i] == letter:
                return of[i + 1]
            i += 2
        raise Thrown_(Err.make_2(self.error_2(b'no escape \\%', bytes(bytearray([letter])))))

    def error_7(self, what, of):
        return self.error(filled(what, [of]))

    def isNamed(self):
        if self.text == b'_':
            raise Thrown_(Err.make_2(self.error(b'_ is a local or a parameter nobody reads: it names nothing here')))

    def atNamed(self, name):
        return Token(kind=1, text=name, path=self.path, line=self.line, column=self.column)

    def checkCompilerStruct(self, id_, typeCount):
        got = 0
        targets = 0
        wantN = 0
        if id_ == b'str':
            got = 1
            targets = 6
        elif id_ == b'fam':
            got = 2
            targets = 1
            wantN = 2
        elif id_ == b'span':
            got = 3
            targets = 6
            wantN = 1
        elif id_ == b'mutSpan':
            got = 4
            targets = 6
            wantN = 1
        elif id_ == b'vec':
            got = 5
            targets = 6
            wantN = 1
        elif id_ == b'hashmap':
            got = 6
            targets = 2
            wantN = 2
        elif id_ == b'map':
            got = 7
            targets = 4
            wantN = 2
        elif id_ == b'set':
            got = 8
            targets = 4
            wantN = 1
        elif id_ == b'hashset':
            got = 9
            targets = 6
            wantN = 1
        if got == 0 or targets & targetBit() == 0:
            raise Thrown_(Err.make_2(self.error_2(b'the compiler makes no struct @intrinsic("%")', id_)))
        if not typeCount == wantN:
            raise Thrown_(Err.make_2(self.error_5(b'@intrinsic("%") takes % type parameters, not %', [id_, num_1(wantN).said(), num_1(typeCount).said()])))
        return got

    def isGlobalName(self):
        if not isUpperSnake(self.text):
            raise Thrown_(Err.make_2(self.error_2(b'% is not UPPER_SNAKE_CASE: a global is XYZ_ABC', self.text)))

    def areAll(self, name, count, given_):
        if not count == given_:
            raise Thrown_(Err.make_2(self.error_5(b'% is of % types, not of %', [name, num_1(count).said(), num_1(given_).said()])))

    def isLocalName(self):
        if self.text != b'_' and not isCamelCase(self.text):
            raise Thrown_(Err.make_2(self.error_2(b'% is not camelCase: a local is camelCase', self.text)))

    def error_8(self, what, of):
        return self.error(filled(what, of))

    def agreedValues(self, values, what, nullHint, mixHint, deferNull):
        types = Box_(None)
        for v in values:
            there_ = False
            for t in (types.v or ()):
                there_ = there_ or t is v.t
            if not there_:
                push_vec_(types, v.t)
        if len_vec_(types) == 1 and types.v[0].kind == 12:
            return types.v[0]
        ways_ = Box_(None)
        for t in (types.v or ()):
            if not t.kind == 12 and not t.kind == 13:
                push_vec_(ways_, t)
        count = len_vec_(ways_)
        for i in range(count):
            if not ways_.v[i].kind == 7:
                push_vec_(ways_, ways_.v[i].maybe())
        for t in (ways_.v or ()):
            right = True
            for v in values:
                right = right and v.goes(t)
            if right:
                return t
        if count == 0:
            if deferNull:
                return basic(13)
            raise Thrown_(Err.make_2(self.error(nullHint)))
        b = Box_(None)
        for i in range(len_vec_(types)):
            if i != 0:
                extend_buf_(b, b' and ')
            extend_buf_(b, types.v[i].article())
        raise Thrown_(Err.make_2(self.error_5(b'% %: of which type is it? Say it, %', [what, bytes(buf_all_(b)), mixHint])))

    def error_9(self, what):
        return self.error_7(what, b'')

    def agreedReady(self, values):
        return self.agreedValues(values, b'this function gives', b'which type is null of here? Say it: -> ?T', b'-> T', True)

    def agreed(self, label):
        values = Box_(None)
        for x in (Field_(label, 'gives').v or ()):
            if (v := x.value) is not None:
                push_vec_(values, v)
        return self.agreedValues(vec_all_(values), b'this block gives', b'which type is null of here? Say it: block -> ?T:', b'block -> T:', False)

    def worked(self, t, n):
        if t.kind == 0 and not t.holds(n.copy()):
            raise Thrown_(Err.make_2(self.error_5(b'% is no %', [n.copy().said(), t.said()])))
        return n.copy().constant(t, self)

    def number(self):
        s = self.text
        base = 10
        if len(s) > 2 and s[0] == 48:
            while True:
                if s[1] == 120 or s[1] == 88:
                    _gives_11 = 16
                    break
                elif s[1] == 98 or s[1] == 66:
                    _gives_11 = 2
                    break
                else:
                    _gives_11 = 10
                    break
                break
            base = _gives_11
        digits = s[0 if base == 10 else 2:]
        n = 0
        octal = 0
        count = 0
        isOctal = True
        for b in digits:
            if not b == 95:
                x = digit(b)
                if x >= base:
                    raise Thrown_(Err.make_2(self.error_2(b'% is no number', self.text)))
                if n > (18446744073709551615 - x) // base:
                    raise Thrown_(Err.make_2(self.error(b'a number too large for the compiler')))
                n = n * base + x
                octal = (((octal * 8) & 18446744073709551615) + x) & 18446744073709551615
                isOctal = isOctal and x < 8
                count += 1
        if s[0] == 48 and base == 10 and count > 1:
            if not isOctal:
                raise Thrown_(Err.make_2(self.error(b'a number begins with no 0')))
            raise Thrown_(Err.make_2(self.error_2(b'a number of base 8 is written in hex: %', hexed(octal))))
        return num_3(n)

    def begun(self):
        return Steps(at=self, label=newLabel(True, None))

    def no(self, what, of):
        return self.error(filled_2(b'the Go has no %', filled_5(what, [of])))

    def noPython(self, what, of):
        return self.error_2(b'the Python %', filled_5(what, of))


@dataclass(eq=False)
class Reader(Struct_):
    tbl_: object = None
    obj_: object = None

    @classmethod
    def make(cls, val_):
        self = cls()
        self.tbl_ = G.c2097__tbl_
        while True:
            _gives_12 = val_
            break
            break
        self.obj_ = _gives_12
        return self

    def readAll(self):
        got = Box_(None)
        _u_13 = copy(Writer.make_2(got), self.copy())
        return got.v

    def read(self, buf):
        return self.tbl_.read(self.obj_, buf)


@dataclass(eq=False)
class Reader_VTable(Struct_):
    read: object = None


@dataclass(eq=False)
class Reader_Obj(Struct_):
    tag_: int = 0

    def unnamed(self, a0_):
        while True:
            _gives_14 = self
            break
            break
        p_ = _gives_14
        return p_.read(a0_)


@dataclass(eq=False)
class Writer(Struct_):
    tbl_: object = None
    obj_: object = None

    @classmethod
    def make(cls, src_):
        self = cls()
        self.tbl_ = src_.tbl_.e0_
        while True:
            _gives_15 = src_.obj_
            break
            break
        self.obj_ = _gives_15
        return self

    @classmethod
    def make_2(cls, val_):
        self = cls()
        self.tbl_ = G.c2114__tbl_
        while True:
            _gives_16 = val_
            break
            break
        self.obj_ = _gives_16
        return self

    @classmethod
    def make_3(cls, val_):
        self = cls()
        self.tbl_ = G.c2101__tbl_
        while True:
            _gives_17 = val_
            break
            break
        self.obj_ = _gives_17
        return self

    def asBuffered(self):
        return self.tbl_.asBuffered(self.obj_)

    def writeAll(self, bytes_):
        left = bytes_
        while len(left) != 0:
            n = self.copy().write(left)
            if n == 0:
                onWriteZero()
            left = left[n:]

    def write(self, data):
        return self.tbl_.write(self.obj_, data)

    def bufferedFor(self):
        if (bw := self.copy().asBuffered()) is not None:
            return bw.copy()
        return BufferedWriter.make_2(BufWriter.make(self.copy()))


@dataclass(eq=False)
class Writer_VTable(Struct_):
    write: object = None
    asBuffered: object = None


@dataclass(eq=False)
class Writer_Obj(Struct_):
    tag_: int = 0

    def unnamed(self, a0_):
        while True:
            _gives_18 = self
            break
            break
        p_ = _gives_18
        return write(p_, a0_)

    def unnamed_2(self):
        while True:
            _gives_19 = self
            break
            break
        p_ = _gives_19
        return asBuffered(p_)

    def unnamed_3(self, a0_):
        while True:
            _gives_20 = self
            break
            break
        p_ = _gives_20
        return write(p_, a0_)

    def unnamed_4(self):
        while True:
            _gives_21 = self
            break
            break
        p_ = _gives_21
        return asBuffered(p_)

    def unnamed_5(self, a0_):
        while True:
            _gives_22 = self
            break
            break
        p_ = _gives_22
        return p_.write(a0_)

    def unnamed_6(self):
        while True:
            _gives_23 = self
            break
            break
        p_ = _gives_23
        return asBuffered_2(p_)

    def unnamed_7(self, a0_):
        while True:
            _gives_24 = self
            break
            break
        p_ = _gives_24
        return p_.write(a0_)

    def unnamed_8(self):
        while True:
            _gives_25 = self
            break
            break
        p_ = _gives_25
        return asBuffered_3(p_)


@dataclass(eq=False)
class BufferedWriter(Struct_):
    tbl_: object = None
    obj_: object = None

    @classmethod
    def make(cls, val_):
        self = cls()
        self.tbl_ = G.c2139__tbl_
        while True:
            _gives_26 = val_
            break
            break
        self.obj_ = _gives_26
        return self

    @classmethod
    def make_2(cls, val_):
        self = cls()
        self.tbl_ = G.c2109__tbl_
        while True:
            _gives_27 = val_
            break
            break
        self.obj_ = _gives_27
        return self

    def next_(self, need):
        return self.tbl_.next_(self.obj_, need)

    def commit(self, n):
        return self.tbl_.commit(self.obj_, n)

    def flush(self):
        return self.tbl_.flush(self.obj_)


@dataclass(eq=False)
class BufferedWriter_VTable(Struct_):
    _vals = {'e0_': 0}
    e0_: object = _field(default_factory=lambda: Writer_VTable())
    next_: object = None
    commit: object = None
    flush: object = None


@dataclass(eq=False)
class BufferedWriter_Obj(Struct_):
    tag_: int = 0

    def unnamed(self, a0_):
        while True:
            _gives_28 = self
            break
            break
        p_ = _gives_28
        return buf_next_(p_, a0_)

    def unnamed_2(self, a0_):
        while True:
            _gives_29 = self
            break
            break
        p_ = _gives_29
        buf_commit_(p_, a0_)

    def unnamed_3(self):
        while True:
            _gives_30 = self
            break
            break
        p_ = _gives_30
        flush(p_)

    def unnamed_4(self, a0_):
        while True:
            _gives_31 = self
            break
            break
        p_ = _gives_31
        return p_.next_(a0_)

    def unnamed_5(self, a0_):
        while True:
            _gives_32 = self
            break
            break
        p_ = _gives_32
        p_.commit(a0_)

    def unnamed_6(self):
        while True:
            _gives_33 = self
            break
            break
        p_ = _gives_33
        p_.flush()


@dataclass(eq=False)
class ArEntry(Struct_):
    kind: int = 0
    name: bytes = b''
    data: bytes = b''

    def unnamed(self, b):
        if self.name == b.name:
            return self.kind < b.kind
        return compare(self.name, b.name) < 0


@dataclass(eq=False)
class Fmt(Struct_):
    _vals = {'w': 0}
    w: object = _field(default_factory=lambda: BufferedWriter())

    @classmethod
    def make(cls, target):
        self = cls()
        _t_34 = bufferedTarget(target)
        self.w.set(_t_34)
        return self

    @classmethod
    def make_2(cls, target):
        self = cls()
        _t_35 = bufferedTarget_2(target)
        self.w.set(_t_35)
        return self

    def output(self, s):
        _u_36 = self.outBytes(s)

    def outBytes(self, data):
        if len(data) != 0:
            Writer.make(self.w.copy()).writeAll(data)
        return self

    def outChar(self, ch):
        dst = self.w.copy().next_(1)
        dst[0] = ch
        self.w.copy().commit(1)
        return self

    def nl(self):
        return self.outChar(10)

    def flush(self):
        self.w.copy().flush()

    def output_2(self, v):
        self.fmtU64Base(v, 10, False, 0, 48)

    def fmtU64Base(self, v, base, upper, width, fill):
        tmp = bytearray(64)
        at = len(tmp)
        left = v
        hexA = 65 if upper else 97
        _out_37 = False
        while True:
            while True:
                at -= 1
                d = left % base
                tmp[at] = 48 + d if d < 10 else hexA + (d - 10)
                left //= base
                if left == 0:
                    _out_37 = True
                    break
            if _out_37:
                break
            break
        dlen = len(tmp) - at
        pad = width - dlen if width > dlen else 0
        if pad > 64:
            _u_38 = self.outRepeat(fill, pad)
            pad = 0
        total = pad + dlen
        dst = self.w.copy().next_(total)
        for i in range(pad):
            dst[i] = fill
        for i in range(dlen):
            dst[pad + i] = tmp[at + i]
        self.w.copy().commit(total)

    def outRepeat(self, ch, count):
        left = count
        while left != 0:
            dst = self.w.copy().next_(min(left, 64))
            n = min(left, len(dst))
            for i in range(n):
                dst[i] = ch
            self.w.copy().commit(n)
            left -= n
        return self

    def output_3(self, w):
        _u_39 = self.out(w.at.path)
        if w.at.line != 0:
            _u_40 = self.outChar(58).out_2(w.at.line).outChar(58).out_2(w.at.column)
        _u_41 = self.out(b': ')
        s = w.text
        for i in range(len(s)):
            _u_42 = self.outChar(s[i])
            if s[i] == 97 and (i == 0 or not isWord(s[i - 1])) and i + 3 < len(s) and s[i + 1] == 32 and isVowel(s[i + 2], s[i + 3]):
                _u_43 = self.outChar(110)

    def output_4(self, e):
        _u_44 = self.outBytes(e.copy().what())

    def output_5(self, s):
        _u_45 = self.outBytes(s)

    def output_6(self, n):
        if n.below:
            _u_46 = self.outChar(45)
        _u_47 = self.out_7(n.size)

    def output_7(self, v):
        self.fmtU64Base(v, 10, False, 0, 48)

    def output_8(self, t):
        if t.kind == 6:
            _u_48 = self.out(b'*mut ' if t.changes else b'*').out_8(t.to())
        elif t.isSlice():
            _u_49 = self.out(b'[]mut ' if t.sliceMut() else b'[]').out_8(t.to())
        elif t.kind == 8:
            _u_50 = self.outChar(91).out_2(t.count).outChar(93).out_8(t.to())
        elif t.kind == 7:
            _u_51 = self.outChar(63).out_8(t.to())
        elif t.kind == 9:
            _u_52 = self.outChar(40)
            self.listed(vec_all_(Field_(t, 'of')))
            _u_53 = self.outChar(41)
        elif (item := t.iterated()) is not None:
            _u_54 = self.out(b'TryIter<' if t.throws_ else b'Iter<').out_8(item).outChar(62)
        elif t.kind == 10:
            _u_55 = self.out(b'c.fn(' if t.isFnOfC() else b'fn(')
            self.listed(t.takes())
            if t.count != 0:
                _u_56 = self.out(b', ...' if len_vec_(Field_(t, 'of')) > 1 else b'...')
            _u_57 = self.out(b') throws' if t.throws_ else b')')
            if not t.to() is nothing():
                _u_58 = self.out(b' -> ').out_8(t.to())
        elif t.kind == 16:
            _u_59 = self.out(b'a function')
        else:
            _u_60 = self.out(t.name)
            if len_vec_(Field_(t, 'of')) != 0:
                _u_61 = self.outChar(60)
                self.listed(vec_all_(Field_(t, 'of')))
                _u_62 = self.outChar(62)

    def listed(self, all_):
        for i in range(len(all_)):
            if i != 0:
                _u_63 = self.out(b', ')
            _u_64 = self.out_8(all_[i])

    def part(self, lines):
        if len(lines) == 0:
            return
        _u_65 = self.out(b'\n\n')
        for line in lines:
            _u_66 = self.out(line).nl()

    def out(self, x):
        self.output(x)
        return self

    def out_2(self, x):
        self.output_2(x)
        return self

    def out_3(self, x):
        self.output_3(x)
        return self

    def out_4(self, x):
        self.output_4(x.copy())
        return self

    def out_5(self, x):
        self.output_5(x)
        return self

    def out_6(self, x):
        self.output_6(x.copy())
        return self

    def out_7(self, x):
        self.output_7(x)
        return self

    def out_8(self, x):
        self.output_8(x)
        return self

    def outHex(self, v):
        self.fmtU64Base(fmtAsU64(v), 16, False, 0, 48)
        return self

    def outHex_2(self, v, width):
        self.fmtU64Base(fmtAsU64_2(v), 16, False, width, 48)
        return self


@dataclass(eq=False)
class BufWriter(Struct_):
    _vals = {'sink': 0}
    sink: object = _field(default_factory=lambda: Writer())
    buf: object = None
    chunk: int = 0

    @classmethod
    def make(cls, sink):
        self = cls()
        self.sink.set(sink.copy())
        self.chunk = 16384
        return self

    def write(self, data):
        if len(data) == 0:
            return 0
        if len_vec_(Field_(self, 'buf')) + len(data) < self.chunk:
            extend_buf_(Field_(self, 'buf'), data)
            return len(data)
        self.flush()
        if len(data) < self.chunk:
            extend_buf_(Field_(self, 'buf'), data)
            return len(data)
        self.sink.copy().writeAll(data)
        return len(data)

    def flush(self):
        if len_vec_(Field_(self, 'buf')) != 0:
            try:
                self.sink.copy().writeAll(buf_all_(Field_(self, 'buf')))
            finally:
                cut_vec_(Field_(self, 'buf'), 0)

    def next_(self, need):
        if len_vec_(Field_(self, 'buf')) != 0 and len_vec_(Field_(self, 'buf')) + need > self.chunk:
            self.flush()
        return buf_next_(Field_(self, 'buf'), need)

    def commit(self, n):
        buf_commit_(Field_(self, 'buf'), n)
        if len_vec_(Field_(self, 'buf')) >= self.chunk:
            self.flush()


@dataclass(eq=False)
class What(Struct_):

    def visitValue(self, _u_67, x):
        return what(x)

    def visitValue_2(self, _u_68, x):
        return what_2(x)

    def visitValue_3(self, _u_69, x):
        return x.what()


@dataclass(eq=False)
class Type(Struct_):
    kind: int = 0
    name: bytes = b''
    of: object = None
    changes: bool = False
    throws_: bool = False
    count: int = 0
    id_: int = 0

    def theOne(self):
        if (t := get_map_(Field_(G, 'FORMED'), Form(self))) is not None:
            return t
        self.id_ = len_vec_(Field_(G, 'FORMED'))
        put_map_(Field_(G, 'FORMED'), Form(self), self)
        return self

    def isNumeric(self):
        return self.kind == 0 or self.kind == 12

    def article(self):
        if self.kind < 12 or self.kind == 17:
            return filled_2(b'a %', self.said())
        return self.said()

    def said(self):
        def _fn_70(f):
            _u_71 = f.out_8(self)
        return fmtStr(_fn_70)

    def to(self):
        return Field_(self, 'of').v[0]

    def isSlice(self):
        return self.kind == 4 and len_vec_(Field_(self, 'of')) == 1 and (not len(G.SPAN_NAME) == 0 and self.name == G.SPAN_NAME or not len(G.MUT_SPAN_NAME) == 0 and self.name == G.MUT_SPAN_NAME)

    def sliceMut(self):
        return self.kind == 4 and len_vec_(Field_(self, 'of')) == 1 and not len(G.MUT_SPAN_NAME) == 0 and self.name == G.MUT_SPAN_NAME

    def iterated(self):
        if not self.kind == 10 or not len_vec_(Field_(self, 'of')) == 2:
            return None
        put = Field_(self, 'of').v[1]
        if not self.to() is nothing() or not put.kind == 10 or put.throws_ or not len_vec_(Field_(put, 'of')) == 2 or not put.to() is boolean() or self.isFnOfC() or put.isFnOfC():
            return None
        return Field_(put, 'of').v[1]

    def isFnOfC(self):
        return self.kind == 10 and self.name == b'c.fn'

    def takes(self):
        return vec_all_(Field_(self, 'of'))[1:]

    def isRecord(self):
        return self.kind == 4 or self.kind == 5

    def array(self, count):
        t = Type(kind=8, name=b'', count=count)
        push_vec_(Field_(t, 'of'), self)
        return t.theOne()

    def functionOfC(self, takes, any_):
        t = Type(kind=10, name=b'c.fn', count=1 if any_ else 0)
        push_vec_(Field_(t, 'of'), self)
        extend_vec_(Field_(t, 'of'), takes)
        return t.theOne()

    def maybe(self):
        return one(7, self, False)

    def pointer(self, changes):
        return one(6, self, changes)

    def replaced(self, l):
        if self.kind == 11:
            _got_72 = l.indexGet(self.name)
            if _got_72 is None:
                return self
            return _got_72
        if not self.isOpen():
            return self
        made = Type(kind=self.kind, name=self.name, changes=self.changes, throws_=self.throws_, count=self.count)
        for x in (Field_(self, 'of').v or ()):
            push_vec_(Field_(made, 'of'), x.replaced(l))
        return made.theOne()

    def isOpen(self):
        if self.kind == 11:
            return True
        for x in (Field_(self, 'of').v or ()):
            if x.isOpen():
                return True
        return False

    def slice_(self, changes):
        return compound(4, G.MUT_SPAN_NAME if changes else G.SPAN_NAME, [self])

    def function(self, takes, throws_):
        t = Type(kind=10, name=b'', throws_=throws_)
        push_vec_(Field_(t, 'of'), self)
        extend_vec_(Field_(t, 'of'), takes)
        return t.theOne()

    def relaxed(self, of, l, wrapMaybe):
        if wrapMaybe and of.kind == 7 and not self.kind == 7:
            return self.relaxed(of.to(), l, True)
        if of.kind == 7:
            if not self.kind == 7:
                return False
            return self.to().relaxed(of.to(), l, wrapMaybe)
        if of.kind == self.kind and self.kind == 6:
            if of.changes and not self.changes:
                return False
            return self.to().unified(of.to(), l)
        if self.isSlice() and of.isSlice():
            if of.sliceMut() and not self.sliceMut():
                return False
            return self.to().unified(of.to(), l)
        return self.unified(of, l)

    def unified(self, of, l):
        if of.kind == 11:
            if (was := l.indexGet(of.name)) is not None:
                return was is self
            l.indexPut(of.name, self)
            return True
        if self is of:
            return True
        if len_vec_(Field_(of, 'of')) == 0 or not self.kind == of.kind or not self.changes == of.changes or not self.throws_ == of.throws_ or not self.count == of.count or not len_vec_(Field_(self, 'of')) == len_vec_(Field_(of, 'of')) or self.name != of.name:
            return False
        for i in range(len_vec_(Field_(self, 'of'))):
            if not Field_(self, 'of').v[i].unified(Field_(of, 'of').v[i], l):
                return False
        return True

    def lettersOf(self):
        if self.kind == 11:
            yield self.name
        for x in (Field_(self, 'of').v or ()):
            for name in x.lettersOf():
                yield name

    def there(self):
        if self.kind == 7:
            return self.to()
        return self

    def maybes(self):
        n = 0
        of = self
        while of.kind == 7:
            n += 1
            of = of.to()
        return n

    def holds(self, n):
        if n.below:
            return self.isSigned() and n.size <= (1 << self.count - 1 & 18446744073709551615)
        bits = self.count - (1 if self.isSigned() else 0)
        return n.size <= 18446744073709551615 >> 64 - bits

    def isSigned(self):
        return indexAt(self.name, 0).v == 105

    def iterOf(self, throws_):
        put = boolean().function([self], False)
        return nothing().function([put], throws_)

    def widens(self, t):
        if self.isSigned() == t.isSigned():
            return self.count <= t.count
        return t.isSigned() and self.count < t.count

    def relaxed_2(self, of, l):
        return self.relaxed(of, l, True)

    def says(self, letter):
        if self.kind == 11:
            return self.name == letter
        for x in (Field_(self, 'of').v or ()):
            if x.says(letter):
                return True
        return False

    def wrapped(self, n):
        bits = n.copy().bitsOf() & 18446744073709551615 >> 64 - self.count
        if not self.isSigned() or bits >> self.count - 1 == 0:
            return num_3(bits)
        return ofBits(True, bits | (18446744073709551614 << self.count - 1 & 18446744073709551615))

    def typeKnown(self):
        if self.kind == 12:
            return None
        return self

    def isAddress(self):
        t = self.there()
        return t.kind == 6 or t.isFnOfC()

    def kSize(self):
        return Kind('vSize', self)

    def isPtrTo(self, mutOnly):
        return self.kind == 6 and (not mutOnly or self.changes)

    def isByteSlice(self, mutOnly):
        return self.isSlice() and self.to() is int_(4) and (not mutOnly or self.sliceMut())

    def iterOf_2(self):
        return self.iterOf(False)

    def isImmutBytes(self):
        return self.isByteSlice(False) and not self.sliceMut()

    def behind(self):
        if self.kind == 6:
            return self.to()
        return self

    def typeToShape(self, at):
        if self.kind == 6:
            return ptrShape(self.changes, self.to().typeToShape(at), at)
        if self.kind == 7:
            return MaybeOf(of=self.to().typeToShape(at)).asShape(at)
        if self.kind == 9:
            xs = Box_(None)
            for x in (Field_(self, 'of').v or ()):
                push_vec_(xs, x.typeToShape(at))
            return TupleOf(items=xs.v).asShape(at)
        if self.kind == 8:
            numTok = Token(kind=2, text=num_1(self.count).said(), path=at.path, line=at.line, column=at.column)
            return ArrayOf(count=Literal(numTok.text).asExpr(numTok), of=self.to().typeToShape(at)).asShape(at)
        if self.kind == 10:
            ps = Box_(None)
            for x in self.takes():
                push_vec_(ps, Param(None, x.typeToShape(at)))
            res = None
            if not self.to() is nothing():
                res = self.to().typeToShape(at)
            return FnOf(Head(params=ps.v, throws_=self.throws_, result=None if res is None else res.copy())).asShape(at)
        args = Box_(None)
        for x in (Field_(self, 'of').v or ()):
            push_vec_(args, x.typeToShape(at))
        return namedShape(self.name, vec_all_(args), at)

    def isNil(self):
        return self.kind == 7 and self.to().kind == 6

    def isByte(self):
        return self is int_(4)

    def around(self, of):
        if self.isSigned():
            return filled_5(b'signed_(%, %)', [of, num_1(self.count).said()])
        most = 18446744073709551615 >> 64 - self.count
        return filled_5(b'(% & %)', [of, num_3(most).said()])


@dataclass(eq=False)
class Form(Struct_):
    of: object = None

    def __hash__(self):
        return self.hash_()

    def __eq__(self, o):
        return self.same(o)

    def hash_(self):
        t = self.of
        h = (hash(t.name) & 0xffffffff) ^ t.kind
        for x in (Field_(t, 'of').v or ()):
            h = ((h ^ x.id_) * 16777619) & 4294967295
        return (h + (t.count & 4294967295)) & 4294967295

    def same(self, b):
        s = self.of
        t = b.of
        if not s.kind == t.kind or not s.changes == t.changes or not s.throws_ == t.throws_ or not s.count == t.count or not len_vec_(Field_(s, 'of')) == len_vec_(Field_(t, 'of')) or s.name != t.name:
            return False
        for i in range(len_vec_(Field_(s, 'of'))):
            if not Field_(s, 'of').v[i] is Field_(t, 'of').v[i]:
                return False
        return True


@dataclass(eq=False)
class Options(Struct_):
    flags: object = None
    names: object = None
    assets: object = None
    archives: object = None
    given: bool = False
    files: object = None
    items: object = None
    name: object = None
    to: object = None

    def options(self, args):
        i = 0
        while i < len(args):
            arg = args[i]
            if same(arg, b'--flag') and i + 1 < len(args):
                i += 1
                push_vec_(Field_(self, 'flags'), args[i])
            elif same(arg, b'--c') and i + 1 < len(args):
                i += 1
                try:
                    _got_73 = readFile(args[i])
                except Thrown_ as _err_74:
                    e = _err_74.why.copy()
                    saidOf(args[i], e.copy())
                    raise Thrown_(e.copy())
                else:
                    of = Box_(_got_73)
                self.names.add(bytes(buf_all_(of)))
                self.given = True
            elif same(arg, b'--name') and i + 1 < len(args):
                i += 1
                self.name = args[i]
            elif same(arg, b'-o') and i + 1 < len(args):
                i += 1
                self.to = args[i]
            else:
                push_vec_(Field_(self, 'files'), i)
            i += 1

    def loadArchive(self, path):
        if has_map_(Field_(self, 'archives'), path):
            return
        raw = Box_(readFile(path))
        entries = readArchive(path, buf_all_(raw))
        ar = LoadedArchive(path=path, entries=entries)
        put_map_(Field_(self, 'archives'), path, ar)
        for e in (Field_(ar, 'entries').v or ()):
            if e.kind == 2:
                self.names.add(e.data)
                self.given = True
            elif e.kind == 1:
                put_map_(Field_(self, 'assets'), e.name, e.data)

    def raiseAll(self):
        own = [b'go', b'python', b'wasm']
        ends_ = [b'.go', b'.py', b'.wasm']
        made = False
        if len_vec_(Field_(G, 'KNOWN')) == 0:
            knowAll()
        if (to_ := self.to) is not None:
            for i in range(3):
                if to_.endswith(ends_[i]):
                    raise_(own[i])
                    made = True
            made
            if not made:
                raise Thrown_(Err.make_2(placeOf(to_, 0).error_2(b'what is made is a .go, .py or .wasm, as its %', b'name ends')))
        if not self.given:
            raise_(b'wasi')
        for flag in (Field_(self, 'flags').v or ()):
            for name in own:
                if flag == name:
                    raise Thrown_(Err.make_2(wrongFlag(flag, b'the compiler itself says it')))
            if not isFlag(flag):
                raise Thrown_(Err.make_2(wrongFlag(flag, b'a flag is a name')))
            raise_(flag)

    def parsedArchive(self, ar):
        for e in (Field_(ar, 'entries').v or ()):
            if e.kind == 0:
                if isBuilt(e.name, e.data):
                    p = Parser.make_2(e.name, e.data)
                    items = Box_(p.file())
                    extend_vec_(Field_(self, 'items'), [_x.copy() for _x in vec_all_(items)])

    def parsed(self, path):
        all_ = Box_(readFile(path))
        all_.v
        built = isBuilt(path, buf_all_(all_))
        if not built:
            return
        p = Parser.make_2(path, buf_all_(all_))
        items = Box_(p.file())
        if built:
            extend_vec_(Field_(self, 'items'), [_x.copy() for _x in vec_all_(items)])


@dataclass(eq=False)
class NamesOfC(Struct_):
    of: object = None
    twice: object = None

    def add(self, file):
        group = None
        at = 0
        for line in split(file, 10):
            s = rstrip(line)
            while True:
                if len(s) > 2 and s[0] == 34:
                    name = upTo(s[1:], 34)
                    rest_ = s[len(name) + 2:]
                    if len(rest_) != 0 and rest_[len(rest_) - 1] == 44:
                        rest_ = rest_[:len(rest_) - 1]
                    if same(rest_, b': {') or same(rest_, b': ['):
                        group = groupOf(name)
                        break
                    if (which_ := group) is not None:
                        self.put(which_, name, file, at + len(name) + 2, len(rest_))
                break
            _t_75 = len(line) + 1
            at += _t_75

    def put(self, group, name, file, from_, count):
        e = Entry(of=file, from_=from_, count=count, read=None)
        of = Item_(Field_(self, 'of').v, group)
        if (was := get_map_(of, bytes(name))) is not None:
            if was.said() != e.said() and not group == 7:
                put_map_(Field_(self, 'twice'), bytes(name), True)
        put_map_(of, bytes(name), e)

    def record(self, name):
        made = Record(name=name, at=nowhere(name))
        layout = Layout(align=1, opaque=True)
        made.layout = layout
        if (e := get_map_(Item_(Field_(self, 'of').v, 5), bytes(name[2:]))) is None:
            return made
        of = e.json()
        fields = of.copy().must(b'fields').mustArr()
        for field in fields:
            if same_2(self.room(field.copy().mustArr()[1].copy()), None):
                return made
        size = of.copy().must(b'size').count()
        end = 0
        most = 1
        bitStart = Box_(None)
        bitEnd = Box_(None)
        for field in fields:
            fa = field.copy().mustArr()
            if (room := self.room(fa[1].copy())) is None:
                return made
            fname = fa[0].copy().mustStr()
            push_vec_(Field_(made, 'fields'), Column(nowhere(fname), None, fa[1].copy().typeOfC()))
            some = len(fa) == 4
            at_ = fa[2].copy().count()
            push_vec_(Field_(layout, 'at'), at_)
            wide = fa[3].copy().count() if some else 0
            push_vec_(Field_(layout, 'wide'), wide)
            if some:
                push_vec_(Field_(layout, 'bits'), fname)
                push_vec_(bitStart, at_)
                push_vec_(bitEnd, at_ + wide)
            else:
                push_vec_(bitStart, at_ * 8)
                push_vec_(bitEnd, (at_ + room.size) * 8)
            most = max(most, room.align)
            end = (end + room.align - 1) // room.align * room.align
            fits = end == at_ and not room.size == 0
            end = end + room.size if fits else size + 1
        for i in range(len_vec_(bitStart)):
            if bitEnd.v[i] > bitStart.v[i]:
                _out_76 = False
                while True:
                    for j in range(len_vec_(bitStart)):
                        if not i == j and bitStart.v[i] < bitEnd.v[j] and bitStart.v[j] < bitEnd.v[i]:
                            push_vec_(Field_(layout, 'overlaps'), fields[i].copy().mustArr()[0].copy().mustStr())
                            _out_76 = True
                            break
                    if _out_76:
                        break
                    break
        layout.size = size
        layout.align = of.copy().must(b'align').count()
        layout.opaque = False
        layout.plain = len_vec_(Field_(layout, 'bits')) == 0 and most == layout.align and (end + most - 1) // most * most == size
        return made

    def room(self, j):
        if not same_1(j.get('str'), None):
            t = j.copy().typeOfC()
            if t.kind == 0:
                size = t.count // 8
            elif t.name == b'f32':
                size = 4
            elif t.name == b'f64':
                size = 8
            else:
                size = 1
            return Room(size, size)
        arr = j.copy().mustArr()
        kind = arr[0].copy().mustStr()
        if kind == b'struct':
            if (e := get_map_(Item_(Field_(self, 'of').v, 5), arr[1].copy().mustStr())) is None:
                return None
            of = e.json()
            return Room(of.copy().must(b'size').count(), of.copy().must(b'align').count())
        if kind == b'[]':
            if (of := self.room(arr[2].copy())) is None:
                return None
            return Room(of.size * arr[1].copy().countOf(), of.align)
        return Room(4, 4)

    def typeNamed(self, name, at):
        got_ = self.find(name, 4, 7, at)
        if (got := None if got_ is None else got_.copy()) is None:
            return self.none(name, at).of.typeOfC()
        if got.group == 4:
            return got.of.copy().typeOfC()
        return structOfC(bytes(name[2:]))

    def find(self, name, from_, until_, at):
        s = name[2:]
        for group in range(from_, until_):
            if (e := get_map_(Item_(Field_(self, 'of').v, group), bytes(s))) is not None:
                if has_map_(Field_(self, 'twice'), bytes(s)):
                    raise Thrown_(Err.make_2(at.error_2(b'two libraries have a c.%, and each its own', bytes(s))))
                return Found(group, e.json())
        return None

    def none(self, name, at):
        if (e := get_map_(Item_(Field_(self, 'of').v, 7), bytes(name[2:]))) is not None:
            raise Thrown_(Err.make_2(at.error_5(b'% is %', [name, e.json().mustStr()])))
        raise Thrown_(Err.make_2(at.error_2(b'C has no %', name)))

    def value(self, name, at):
        got_ = self.find(name, 0, 4, at)
        _got_77 = None if got_ is None else got_.copy()
        if _got_77 is None:
            return self.none(name, at)
        return _got_77


@dataclass(eq=False)
class Entry(Struct_):
    _vals = {'read': 0}
    of: bytes = b''
    from_: int = 0
    count: int = 0
    read: object = _field(default_factory=lambda: None)

    def said(self):
        return part(self.of, self.from_, self.count)

    def json(self):
        if (of := None if self.read is None else self.read.copy()) is not None:
            return of.copy()
        s = self.said()
        raw = s[1:] if len(s) > 1 else b'0'
        try:
            of = parseJson(raw)
        except Thrown_:
            fatal(b'shiton: a file of names that is no JSON')
        self.read = of.copy()
        return of.copy()


class JsonValue(Union_):
    _tag0 = 'nil'
    _val0 = staticmethod(lambda: ())

    def must(self, key):
        _got_78 = self.copy().indexGet(key)
        if _got_78 is None:
            fatal(key)
        return _got_78

    def indexGet(self, key):
        return get(self.copy(), key)

    def mustArr(self):
        _u_79 = self
        _got_80 = (_u_79.val,) if _u_79.tag == 'items' else None
        if _got_80 is None:
            fatal(b'shiton: expected JSON array')
        a = Box_(_got_80[0])
        return vec_all_(a)

    def typeOfC(self):
        if (s := self.get('str')) is not None:
            if s == b'char':
                return int_(4)
            if s == b'void':
                return nothing()
            if s == b'f32' or s == b'f64':
                return named(1, s)
            _got_81 = get_map_(Field_(G, 'PLAIN'), s)
            if _got_81 is None:
                fatal(b"shiton: a type of C's nobody knows")
            return _got_81
        arr = self.copy().mustArr()
        kind = arr[0].copy().mustStr()
        of = arr[1].copy()
        if kind == b'struct':
            return structOfC(of.copy().mustStr())
        if kind == b'[]':
            return arr[2].copy().typeOfC().array(of.copy().countOf())
        if kind == b'fn':
            takes_ = Box_(None)
            for x in of.copy().mustArr():
                push_vec_(takes_, x.copy().typeOfC())
            return arr[2].copy().typeOfC().functionOfC(vec_all_(takes_), len(arr) > 3)
        to_ = of.copy().typeOfC()
        if to_.kind == 10:
            return to_.maybe()
        return to_.pointer(kind == b'*mut').maybe()

    def mustStr(self):
        _got_82 = self.get('str')
        if _got_82 is None:
            fatal(b'shiton: expected JSON string')
        return _got_82

    def countOf(self):
        if not same_1(self.get('num'), None):
            return self.copy().count()
        return 0

    def count(self):
        _got_83 = number(self.copy().mustNum())
        if _got_83 is None:
            fatal(b'shiton: a size that is no number')
        return _got_83

    def mustNum(self):
        _got_84 = self.get('num')
        if _got_84 is None:
            fatal(b'shiton: expected JSON number')
        return _got_84

    def isCallable(self, name, at):
        if self.copy().has(b'twice'):
            raise Thrown_(Err.make_2(at.error_2(b'% comes back twice: no function here does', name)))
        if self.copy().has(b'inline'):
            raise Thrown_(Err.make_2(at.error_2(b"% is in a header of C's, and in no library", name)))

    def has(self, key):
        return not same_2(self.copy().indexGet(key), None)

    def takesOfC(self):
        all_ = Types()
        for param in self.copy().must(b'params').mustArr():
            push_vec_(Field_(all_, 'of'), param.copy().mustArr()[1].copy().typeOfC())
        return all_

    def symbolOf(self, name):
        if (of := self.copy().indexGet(b'symbol')) is not None:
            return of.copy().mustStr()
        return name

    def firstField(self):
        _u_85 = self
        _got_86 = (_u_85.val,) if _u_85.tag == 'obj' else None
        if _got_86 is not None:
            obj = _got_86[0]
            obj = Box_(obj)
            for k, v in map_items_(obj):
                return (k, v.copy())
        fatal(b'shiton: empty JSON object')

    def numeral(self):
        s = self.copy().mustNum()
        below = s[0] == 45
        n = 0
        for b in s:
            if not b == 45:
                n = n * 10 + digit(b)
        return signed(below, n)


@dataclass(eq=False)
class LoadedArchive(Struct_):
    path: bytes = b''
    entries: object = None


@dataclass(eq=False)
class Item(Struct_):
    _vals = {'is_': 0}
    at: object = None
    first: object = None
    is_: object = _field(default_factory=lambda: ItemIs())


class ItemIs(Union_):
    _tag0 = 'function'
    _val0 = staticmethod(lambda: None)


@dataclass(eq=False)
class Function(Struct_):
    _vals = {'said': 0}
    types: object = None
    head: object = None
    body: object = None
    foreign: bool = False
    said: object = _field(default_factory=lambda: Said())

    def asItem(self, at, first):
        return Item(at, first, ItemIs('function', self))


@dataclass(eq=False)
class Head(Struct_):
    _vals = {'result': 0}
    params: object = None
    throws_: bool = False
    result: object = _field(default_factory=lambda: None)


@dataclass(eq=False)
class Param(Struct_):
    _vals = {'of': 0}
    name: object = None
    of: object = _field(default_factory=lambda: None)


@dataclass(eq=False)
class Shape(Struct_):
    _vals = {'is_': 0}
    at: object = None
    is_: object = _field(default_factory=lambda: ShapeIs())

    def shapeSame(self, b):
        if (ma := self.is_.get('maybeOf')) is not None:
            if (mb := b.is_.get('maybeOf')) is not None:
                return ma.of.shapeSame(mb.of)
            return False
        if (pa := self.is_.get('pointerTo')) is not None:
            if (pb := b.is_.get('pointerTo')) is not None:
                return pa.changes == pb.changes and pa.of.shapeSame(pb.of)
            return False
        if (sa := self.is_.get('sliceOf')) is not None:
            if (sb := b.is_.get('sliceOf')) is not None:
                return sa.changes == sb.changes and sa.of.shapeSame(sb.of)
            return False
        if (ta := self.is_.get('tupleOf')) is not None:
            if (tb := b.is_.get('tupleOf')) is not None:
                if not len_vec_(Field_(ta, 'items')) == len_vec_(Field_(tb, 'items')):
                    return False
                for i in range(len_vec_(Field_(ta, 'items'))):
                    if not Field_(ta, 'items').v[i].shapeSame(Field_(tb, 'items').v[i]):
                        return False
                return True
            return False
        if (fa := self.is_.get('fnOf')) is not None:
            if (fb := b.is_.get('fnOf')) is not None:
                ha = fa.head
                hb = fb.head
                if not ha.throws_ == hb.throws_ or not len_vec_(Field_(ha, 'params')) == len_vec_(Field_(hb, 'params')):
                    return False
                for i in range(len_vec_(Field_(ha, 'params'))):
                    p1 = None if Field_(ha, 'params').v[i].of is None else Field_(ha, 'params').v[i].of.copy()
                    p2 = None if Field_(hb, 'params').v[i].of is None else Field_(hb, 'params').v[i].of.copy()
                    if same_2(None if p1 is None else p1.copy(), None) or same_2(None if p2 is None else p2.copy(), None):
                        if not same_2(None if p1 is None else p1.copy(), None) or not same_2(None if p2 is None else p2.copy(), None):
                            return False
                    elif (s1 := None if p1 is None else p1.copy()) is not None:
                        if (s2 := None if p2 is None else p2.copy()) is not None:
                            if not s1.shapeSame(s2):
                                return False
                r1 = None if ha.result is None else ha.result.copy()
                r2 = None if hb.result is None else hb.result.copy()
                if same_2(None if r1 is None else r1.copy(), None) or same_2(None if r2 is None else r2.copy(), None):
                    return same_2(None if r1 is None else r1.copy(), None) and same_2(None if r2 is None else r2.copy(), None)
                if (s1 := None if r1 is None else r1.copy()) is not None:
                    if (s2 := None if r2 is None else r2.copy()) is not None:
                        return s1.shapeSame(s2)
                return False
            return False
        if (na := self.is_.get('named')) is not None:
            if (nb := b.is_.get('named')) is not None:
                if na.name != nb.name or not len_vec_(Field_(na, 'args')) == len_vec_(Field_(nb, 'args')):
                    return False
                for i in range(len_vec_(Field_(na, 'args'))):
                    if not Field_(na, 'args').v[i].shapeSame(Field_(nb, 'args').v[i]):
                        return False
                return True
            return False
        return False

    def shapeSubst(self, params, args):
        if len(params) == 0:
            return self.copy()
        if (x := self.is_.get('maybeOf')) is not None:
            return MaybeOf(of=x.of.shapeSubst(params, args)).asShape(self.at)
        if (x := self.is_.get('pointerTo')) is not None:
            return PointerTo(changes=x.changes, of=x.of.shapeSubst(params, args)).asShape(self.at)
        if (x := self.is_.get('sliceOf')) is not None:
            return SliceOf(changes=x.changes, of=x.of.shapeSubst(params, args)).asShape(self.at)
        if (x := self.is_.get('arrayOf')) is not None:
            return ArrayOf(count=x.count.copy(), of=x.of.shapeSubst(params, args)).asShape(self.at)
        if (x := self.is_.get('tupleOf')) is not None:
            items = Box_(None)
            for i in range(len_vec_(Field_(x, 'items'))):
                push_vec_(items, Field_(x, 'items').v[i].shapeSubst(params, args))
            return TupleOf(items=items.v).asShape(self.at)
        if (x := self.is_.get('fnOf')) is not None:
            h = x.head
            ps = Box_(None)
            for i in range(len_vec_(Field_(h, 'params'))):
                of = None
                if (sh := None if Field_(h, 'params').v[i].of is None else Field_(h, 'params').v[i].of.copy()) is not None:
                    of = sh.shapeSubst(params, args)
                push_vec_(ps, Param(Field_(h, 'params').v[i].name, None if of is None else of.copy()))
            res = None
            if (r := None if h.result is None else h.result.copy()) is not None:
                res = r.shapeSubst(params, args)
            return FnOf(Head(params=ps.v, throws_=h.throws_, result=None if res is None else res.copy())).asShape(self.at)
        if (x := self.is_.get('named')) is not None:
            if len_vec_(Field_(x, 'args')) == 0:
                for i in range(len(params)):
                    if x.name == params[i]:
                        return args[i].copy()
            xs = Box_(None)
            for i in range(len_vec_(Field_(x, 'args'))):
                push_vec_(xs, Field_(x, 'args').v[i].shapeSubst(params, args))
            return Named(name=x.name, args=xs.v).asShape(self.at)
        return self.copy()

    def unsafeCastExpr(self, inner, at):
        castTypes = Box_(None)
        push_vec_(castTypes, self.copy())
        castArgs = Args()
        push_vec_(Field_(castArgs, 'of'), inner.copy())
        castCall = Call(on=None, name=b'cast', types=castTypes.v, args=castArgs).asExpr(at)
        unsafeBody = Body()
        push_vec_(Field_(unsafeBody, 'steps'), Break(b'', castCall.copy()).asStep(at, at))
        blockBody = Body()
        push_vec_(Field_(blockBody, 'steps'), Unsafe(unsafeBody).asStep(at, at))
        return Giving(at.atNamed(b'block'), b'', None, blockBody).asExpr(at)


class ShapeIs(Union_):
    _tag0 = 'maybeOf'
    _val0 = staticmethod(lambda: None)
    _vals = {'fnOf': 0}


@dataclass(eq=False)
class MaybeOf(Struct_):
    _vals = {'of': 0}
    of: object = _field(default_factory=lambda: Shape())

    def asShape(self, at):
        return Shape(at, ShapeIs('maybeOf', self))


@dataclass(eq=False)
class PointerTo(Struct_):
    _vals = {'of': 0}
    changes: bool = False
    of: object = _field(default_factory=lambda: Shape())

    def asShape(self, at):
        return Shape(at, ShapeIs('pointerTo', self))


@dataclass(eq=False)
class SliceOf(Struct_):
    _vals = {'of': 0}
    changes: bool = False
    of: object = _field(default_factory=lambda: Shape())

    def asShape(self, at):
        return Shape(at, ShapeIs('sliceOf', self))


@dataclass(eq=False)
class ArrayOf(Struct_):
    _vals = {'count': 0, 'of': 0}
    count: object = _field(default_factory=lambda: Expr())
    of: object = _field(default_factory=lambda: Shape())

    def asShape(self, at):
        return Shape(at, ShapeIs('arrayOf', self))


@dataclass(eq=False)
class Expr(Struct_):
    _vals = {'is_': 0}
    at: object = None
    is_: object = _field(default_factory=lambda: ExprIs())

    def ending(self):
        if (binary := self.is_.get('binary')) is not None:
            return binary.right.ending()
        if (unary := self.is_.get('unary')) is not None:
            return unary.of.ending()
        return self.is_.get('giving')

    def isOf(self):
        if (of := self.is_.get('within')) is not None:
            return of.of.isOf()
        if (of := self.is_.get('unary')) is not None:
            if of.op == b'not':
                return not of.of.isOf()
        if (of := self.is_.get('binary')) is not None:
            if of.op == b'and' or of.op == b'or':
                left = of.left.isOf()
                right = of.right.isOf()
                if of.op == b'and':
                    return left and right
                else:
                    return left or right
        if (of := self.is_.get('name')) is not None:
            if 46 not in of.name:
                add_hashset_(Field_(G, 'FLAGS_ASKED'), of.name)
                return isRaised(of.name)
        raise Thrown_(Err.make_2(self.at.error(b'what a file is of are flags, with and, or, not and brackets')))

    def pathExpr(self, path, at):
        cur = self.copy()
        for seg in path:
            cur = Field(of=cur.copy(), name=seg).asExpr(at)
        return cur.copy()

    def walk(self, look):
        what = look(None, self)
        return what == 2 or what == 0 and self.inner(look)

    def inner(self, look):
        if (x := self.is_.get('binary')) is not None:
            return x.inner(look)
        if (x := self.is_.get('unary')) is not None:
            return x.inner(look)
        if (x := self.is_.get('within')) is not None:
            return x.inner(look)
        if (x := self.is_.get('several')) is not None:
            return x.inner(look)
        if (x := self.is_.get('listed')) is not None:
            return x.inner(look)
        if (x := self.is_.get('gather')) is not None:
            return x.inner(look)
        if (x := self.is_.get('field')) is not None:
            return x.inner(look)
        if (x := self.is_.get('index')) is not None:
            return x.inner(look)
        if (x := self.is_.get('call')) is not None:
            return x.inner(look)
        if (x := self.is_.get('lambda')) is not None:
            return x.inner(look)
        if (x := self.is_.get('sizeOf')) is not None:
            return x.inner(look)
        if (x := self.is_.get('whole')) is not None:
            return x.inner(look)
        if (x := self.is_.get('name')) is not None:
            return x.inner(look)
        if (x := self.is_.get('literal')) is not None:
            return x.inner(look)
        if (x := self.is_.get('giving')) is not None:
            return x.inner(look)
        if (x := self.is_.get('make')) is not None:
            return x.inner(look)
        fatal(b'sk: an Expr of none')

    def mentions(self, name):
        _t_88 = self
        def _fn_87(s, e):
            return isMention(s, e, name)
        return _t_88.walk(_fn_87)

    def unwrapped(self):
        of = self
        while True:
            if (inner := of.is_.get('within')) is None:
                return of
            of = inner.of

    def rootOf(self):
        if (field := self.is_.get('field')) is not None:
            return field.of.rootOf()
        if (index := self.is_.get('index')) is not None:
            return index.of.rootOf()
        if (within := self.is_.get('within')) is not None:
            return within.of.rootOf()
        if (name := self.is_.get('name')) is not None:
            return name.name
        return None

    def isString(self):
        return not same_2(self.is_.get('literal'), None) and self.at.kind == 3


class ExprIs(Union_):
    _tag0 = 'binary'
    _val0 = staticmethod(lambda: None)
    _vals = {'sizeOf': 0, 'whole': 0, 'name': 0, 'literal': 0, 'giving': 0}


@dataclass(eq=False)
class Binary(Struct_):
    _vals = {'left': 0, 'right': 0}
    op: bytes = b''
    left: object = _field(default_factory=lambda: Expr())
    right: object = _field(default_factory=lambda: Expr())

    def asExpr(self, at):
        return Expr(at, ExprIs('binary', self))

    def inner(self, look):
        return self.left.walk(look) or self.right.walk(look)


@dataclass(eq=False)
class Unary(Struct_):
    _vals = {'of': 0}
    op: bytes = b''
    of: object = _field(default_factory=lambda: Expr())

    def asExpr(self, at):
        return Expr(at, ExprIs('unary', self))

    def inner(self, look):
        return self.of.walk(look)


@dataclass(eq=False)
class Within(Struct_):
    _vals = {'of': 0}
    of: object = _field(default_factory=lambda: Expr())

    def asExpr(self, at):
        return Expr(at, ExprIs('within', self))

    def inner(self, look):
        return self.of.walk(look)


@dataclass(eq=False)
class Several(Struct_):
    items: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('several', self))

    def inner(self, look):
        return walk(Field_(self, 'items'), look)


@dataclass(eq=False)
class Listed(Struct_):
    items: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('listed', self))

    def inner(self, look):
        return walk(Field_(self, 'items'), look)


@dataclass(eq=False)
class Gather(Struct_):
    _vals = {'item': 0}
    item: object = _field(default_factory=lambda: Expr())
    heads: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('gather', self))

    def inner(self, look):
        if self.item.walk(look):
            return True
        return not len_vec_(Field_(self, 'heads')) == 0 and Field_(self, 'heads').v[0].walk(look)


@dataclass(eq=False)
class Step(Struct_):
    _vals = {'is_': 0}
    at: object = None
    first: object = None
    is_: object = _field(default_factory=lambda: StepIs())

    def hasBody(self):
        return not same_1(self.is_.get('if_'), None) or not same_1(self.is_.get('for_'), None) or not same_1(self.is_.get('loop_'), None) or not same_1(self.is_.get('stepping'), None) or not same_2(self.is_.get('block_'), None) or not same_2(self.is_.get('defer_'), None) or not same_2(self.is_.get('unsafe_'), None) or not same_1(self.is_.get('otherwise_'), None)

    def walk(self, look):
        what = look(self, None)
        return what == 2 or what == 0 and self.inner(look)

    def inner(self, look):
        if (x := self.is_.get('if_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('for_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('loop_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('stepping')) is not None:
            return x.inner(look)
        if (x := self.is_.get('block_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('defer_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('unsafe_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('break_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('yield_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('return_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('tail_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('throw_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('const_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('names_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('assign_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('say_')) is not None:
            return x.inner(look)
        if (x := self.is_.get('otherwise_')) is not None:
            return x.inner(look)
        fatal(b'sk: a Step of none')

    def mentions(self, name):
        _t_90 = self
        def _fn_89(s, e):
            return isMention(s, e, name)
        return _t_90.walk(_fn_89)

    def valueOf(self):
        if (return_ := self.is_.get('return_')) is not None:
            return None if return_.value is None else return_.value.copy()
        if (break_ := self.is_.get('break_')) is not None:
            return None if break_.value is None else break_.value.copy()
        if (yield_ := self.is_.get('yield_')) is not None:
            return yield_.value.copy()
        if (throw_ := self.is_.get('throw_')) is not None:
            return throw_.value.copy()
        if (cs := self.is_.get('const_')) is not None:
            return cs.value.copy()
        if (names := self.is_.get('names_')) is not None:
            return names.value.copy()
        if (assign := self.is_.get('assign_')) is not None:
            return assign.value.copy()
        if (say := self.is_.get('say_')) is not None:
            return say.value.copy()
        return None

    def nameIn(self):
        if (names := self.is_.get('names_')) is not None:
            return Field_(names, 'names').v[0].text
        if (assign := self.is_.get('assign_')) is not None:
            if assign.op == b'=':
                if (name := assign.to.is_.get('name')) is not None:
                    return name.name
        return b'value'

    def isWhenOpen(self):
        if (of := self.is_.get('if_')) is not None:
            if of.word == b'when':
                if (other := of.otherwise) is None:
                    return True
                return len_vec_(Field_(other, 'steps')) == 1 and Field_(other, 'steps').v[0].isWhenOpen()
        return False


class StepIs(Union_):
    _tag0 = 'if_'
    _val0 = staticmethod(lambda: None)
    _vals = {'block_': 0, 'defer_': 0, 'unsafe_': 0, 'break_': 0, 'yield_': 0, 'return_': 0, 'tail_': 0, 'throw_': 0, 'say_': 0}


@dataclass(eq=False)
class If(Struct_):
    _vals = {'test': 0}
    word: bytes = b''
    name: object = None
    test: object = _field(default_factory=lambda: Expr())
    body: object = None
    other: object = None
    otherwise: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('if_', self))

    def inner(self, look):
        if self.test.walk(look) or self.body.walk(look):
            return True
        if (other := self.otherwise) is not None:
            return other.walk(look)
        return False


@dataclass(eq=False)
class Body(Struct_):
    steps: object = None
    chains: bool = False

    def walk(self, look):
        for i in range(len_vec_(Field_(self, 'steps'))):
            if Field_(self, 'steps').v[i].walk(look):
                return True
        return False

    def canDirectInline(self, f, args):
        if not len_vec_(Field_(self, 'steps')) == 1:
            return False
        if (ret := Field_(self, 'steps').v[0].is_.get('return_')) is None:
            return False
        if (expr := None if ret.value is None else ret.value.copy()) is None:
            return False
        counts = Box_(None)
        for _u_91 in range(len_vec_(Field_(f, 'params'))):
            push_vec_(counts, 0)
        last = -1
        _t_94 = expr
        def _fn_92(s, e):
            nonlocal last
            if not same_1(s, None):
                return 2
            if (of := e) is None:
                return 0
            if not same_2(of.is_.get('giving'), None) or not same_1(of.is_.get('lambda'), None) or not same_1(of.is_.get('gather'), None):
                return 2
            if (b := of.is_.get('binary')) is not None:
                if b.op == b'and' or b.op == b'or':
                    return 2
            if (nm := of.is_.get('name')) is not None:
                for i in range(len_vec_(Field_(f, 'names'))):
                    if (tok := Field_(f, 'names').v[i]) is not None:
                        if tok.text == nm.name:
                            _p_93 = Item_(counts.v, i)
                            _p_93.v += 1
                            if same_2(None if args[i].known is None else args[i].known.copy(), None):
                                if i < last:
                                    return 2
                                last = i
            return 0
        bad = _t_94.walk(_fn_92)
        if bad:
            return False
        for i in range(len_vec_(Field_(f, 'params'))):
            if same_2(None if args[i].known is None else args[i].known.copy(), None):
                if not counts.v[i] == 1:
                    return False
        return True

    def yielding(self):
        found = None
        _t_96 = self
        def _fn_95(s, e):
            nonlocal found
            if (step_ := s) is not None:
                if not same_2(step_.is_.get('yield_'), None):
                    found = step_.at
                    return 2
            if (of := e) is not None:
                if of.is_.tag == 'lambda' or of.is_.tag == 'gather':
                    return 1
            return 0
        _t_96.walk(_fn_95)
        return found


@dataclass(eq=False)
class For(Struct_):
    _vals = {'of': 0}
    names: object = None
    of: object = _field(default_factory=lambda: Expr())
    body: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('for_', self))

    def inner(self, look):
        return self.of.walk(look) or self.body.walk(look)


@dataclass(eq=False)
class Loop(Struct_):
    _vals = {'test': 0}
    test: object = _field(default_factory=lambda: None)
    body: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('loop_', self))

    def inner(self, look):
        return walk_2(None if self.test is None else self.test.copy(), look) or self.body.walk(look)


@dataclass(eq=False)
class Stepping(Struct_):
    steps: object = None
    body: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('stepping', self))

    def inner(self, look):
        for i in range(len_vec_(Field_(self, 'steps'))):
            if Field_(self, 'steps').v[i].walk(look):
                return True
        return self.body.walk(look)


@dataclass(eq=False)
class Block(Struct_):
    name: bytes = b''
    body: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('block_', self.copy()))

    def inner(self, look):
        return self.body.walk(look)


@dataclass(eq=False)
class Deferred(Struct_):
    body: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('defer_', self.copy()))

    def inner(self, look):
        return self.body.walk(look)


@dataclass(eq=False)
class Unsafe(Struct_):
    body: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('unsafe_', self.copy()))

    def inner(self, look):
        return self.body.walk(look)


@dataclass(eq=False)
class Break(Struct_):
    _vals = {'value': 0}
    name: bytes = b''
    value: object = _field(default_factory=lambda: None)

    def asStep(self, at, first):
        return Step(at, first, StepIs('break_', self.copy()))

    def inner(self, look):
        return walk_2(None if self.value is None else self.value.copy(), look)


@dataclass(eq=False)
class Yield(Struct_):
    _vals = {'value': 0}
    value: object = _field(default_factory=lambda: Expr())

    def asStep(self, at, first):
        return Step(at, first, StepIs('yield_', self.copy()))

    def inner(self, look):
        return self.value.walk(look)


@dataclass(eq=False)
class Return(Struct_):
    _vals = {'value': 0}
    value: object = _field(default_factory=lambda: None)

    def asStep(self, at, first):
        return Step(at, first, StepIs('return_', self.copy()))

    def inner(self, look):
        return walk_2(None if self.value is None else self.value.copy(), look)


@dataclass(eq=False)
class Tail(Struct_):
    _vals = {'value': 0}
    value: object = _field(default_factory=lambda: Expr())

    def asStep(self, at, first):
        return Step(at, first, StepIs('tail_', self.copy()))

    def inner(self, look):
        return self.value.walk(look)


@dataclass(eq=False)
class Throw(Struct_):
    _vals = {'value': 0}
    value: object = _field(default_factory=lambda: Expr())

    def asStep(self, at, first):
        return Step(at, first, StepIs('throw_', self.copy()))

    def inner(self, look):
        return self.value.walk(look)


@dataclass(eq=False)
class Const(Struct_):
    _vals = {'value': 0}
    name: object = None
    value: object = _field(default_factory=lambda: Expr())

    def asStep(self, at, first):
        return Step(at, first, StepIs('const_', self))

    def inner(self, look):
        return self.value.walk(look)


@dataclass(eq=False)
class Names(Struct_):
    _vals = {'value': 0}
    names: object = None
    value: object = _field(default_factory=lambda: Expr())

    def asStep(self, at, first):
        return Step(at, first, StepIs('names_', self))

    def inner(self, look):
        return self.value.walk(look)


@dataclass(eq=False)
class Assign(Struct_):
    _vals = {'to': 0, 'value': 0}
    op: bytes = b''
    to: object = _field(default_factory=lambda: Expr())
    value: object = _field(default_factory=lambda: Expr())

    def asStep(self, at, first):
        return Step(at, first, StepIs('assign_', self))

    def inner(self, look):
        return self.to.walk(look) or self.value.walk(look)


@dataclass(eq=False)
class Say(Struct_):
    _vals = {'value': 0}
    value: object = _field(default_factory=lambda: Expr())

    def asStep(self, at, first):
        return Step(at, first, StepIs('say_', self.copy()))

    def inner(self, look):
        return self.value.walk(look)


@dataclass(eq=False)
class Otherwise(Struct_):
    _vals = {'of': 0}
    of: object = _field(default_factory=lambda: Step())
    error: object = None
    body: object = None

    def asStep(self, at, first):
        return Step(at, first, StepIs('otherwise_', self))

    def inner(self, look):
        return self.of.walk(look) or self.body.walk(look)


@dataclass(eq=False)
class Field(Struct_):
    _vals = {'of': 0}
    of: object = _field(default_factory=lambda: Expr())
    name: bytes = b''

    def asExpr(self, at):
        return Expr(at, ExprIs('field', self))

    def inner(self, look):
        return self.of.walk(look)


@dataclass(eq=False)
class Index(Struct_):
    _vals = {'of': 0, 'index': 0}
    of: object = _field(default_factory=lambda: Expr())
    index: object = _field(default_factory=lambda: Expr())

    def asExpr(self, at):
        return Expr(at, ExprIs('index', self))

    def inner(self, look):
        return self.of.walk(look) or self.index.walk(look)


@dataclass(eq=False)
class Call(Struct_):
    _vals = {'on': 0}
    on: object = _field(default_factory=lambda: None)
    name: bytes = b''
    types: object = None
    args: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('call', self))

    def inner(self, look):
        return walk_2(None if self.on is None else self.on.copy(), look) or walk(Field_(self.args, 'of'), look)


@dataclass(eq=False)
class Args(Struct_):
    of: object = None
    under: int = 0
    chains: bool = False


@dataclass(eq=False)
class Lambda(Struct_):
    head: object = None
    body: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('lambda', self))

    def inner(self, look):
        return self.body.walk(look)

    def kUntyped(self):
        return Kind('vUntyped', self)


@dataclass(eq=False)
class SizeOf(Struct_):
    _vals = {'of': 0}
    of: object = _field(default_factory=lambda: Shape())

    def asExpr(self, at):
        return Expr(at, ExprIs('sizeOf', self.copy()))

    def inner(self, _u_97):
        return False


@dataclass(eq=False)
class Whole(Struct_):
    _vals = {'of': 0}
    of: object = _field(default_factory=lambda: Shape())
    parts: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('whole', self.copy()))

    def inner(self, look):
        return self.parts.walk(look)


@dataclass(eq=False)
class Parts(Struct_):
    of: object = None

    def walk(self, look):
        for i in range(len_vec_(Field_(self, 'of'))):
            if walk_2(None if Field_(self, 'of').v[i].index is None else Field_(self, 'of').v[i].index.copy(), look) or Field_(self, 'of').v[i].value.walk(look):
                return True
        return False


@dataclass(eq=False)
class Part(Struct_):
    _vals = {'index': 0, 'value': 0}
    first: object = None
    name: bytes = b''
    index: object = _field(default_factory=lambda: None)
    value: object = _field(default_factory=lambda: Expr())


@dataclass(eq=False)
class Name(Struct_):
    name: bytes = b''

    def asExpr(self, at):
        return Expr(at, ExprIs('name', self.copy()))

    def inner(self, _u_98):
        return False


@dataclass(eq=False)
class Literal(Struct_):
    text: bytes = b''

    def asExpr(self, at):
        return Expr(at, ExprIs('literal', self.copy()))

    def inner(self, _u_99):
        return False


@dataclass(eq=False)
class Giving(Struct_):
    _vals = {'of': 0}
    word: object = None
    name: bytes = b''
    of: object = _field(default_factory=lambda: None)
    body: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('giving', self.copy()))

    def inner(self, look):
        return self.body.walk(look)


@dataclass(eq=False)
class Make(Struct_):
    _vals = {'of': 0}
    of: object = _field(default_factory=lambda: Shape())
    args: object = None

    def asExpr(self, at):
        return Expr(at, ExprIs('make', self))

    def inner(self, look):
        return walk(Field_(self.args, 'of'), look)


@dataclass(eq=False)
class TupleOf(Struct_):
    items: object = None

    def asShape(self, at):
        return Shape(at, ShapeIs('tupleOf', self))


@dataclass(eq=False)
class FnOf(Struct_):
    head: object = None

    def asShape(self, at):
        return Shape(at, ShapeIs('fnOf', self.copy()))


@dataclass(eq=False)
class Named(Struct_):
    name: bytes = b''
    args: object = None

    def asShape(self, at):
        return Shape(at, ShapeIs('named', self))


@dataclass(eq=False)
class Said(Struct_):
    cold: bool = False
    inline: bool = False
    opaque: bool = False
    zero: bool = False
    nozero: bool = False
    entry: bool = False
    unsafe_: bool = False
    intrinsic: object = None
    errorName: object = None
    errorAt: object = None
    auto_: bool = False
    autoThrows: bool = False

    def typeAttr(self):
        if self.opaque:
            return b'opaque'
        if self.zero:
            return b'zero'
        if self.nozero:
            return b'nozero'
        return None

    def fnAttr(self):
        if self.entry:
            return b'entry'
        if self.cold:
            return b'cold'
        if self.inline:
            return b'inline'
        return None


@dataclass(eq=False)
class Struct(Struct_):
    _vals = {'said': 0}
    types: object = None
    fields: object = None
    foreign: bool = False
    isUnion: bool = False
    said: object = _field(default_factory=lambda: Said())

    def asItem(self, at, first):
        return Item(at, first, ItemIs('struct_', self))


@dataclass(eq=False)
class Slot(Struct_):
    _vals = {'of': 0}
    name: object = None
    of: object = _field(default_factory=lambda: Shape())


@dataclass(eq=False)
class Interface(Struct_):
    _vals = {'said': 0}
    types: object = None
    embeds: object = None
    methods: object = None
    said: object = _field(default_factory=lambda: Said())

    def asItem(self, at, first):
        return Item(at, first, ItemIs('iface', self))


@dataclass(eq=False)
class IfaceMethod(Struct_):
    name: object = None
    head: object = None


@dataclass(eq=False)
class Enum(Struct_):
    members: object = None

    def asItem(self, at, first):
        return Item(at, first, ItemIs('enum_', self))


@dataclass(eq=False)
class Member(Struct_):
    _vals = {'value': 0}
    name: object = None
    value: object = _field(default_factory=lambda: None)


@dataclass(eq=False)
class Alias(Struct_):
    _vals = {'of': 0, 'said': 0}
    types: object = None
    of: object = _field(default_factory=lambda: Shape())
    said: object = _field(default_factory=lambda: Said())

    def asItem(self, at, first):
        return Item(at, first, ItemIs('alias', self))


@dataclass(eq=False)
class Global(Struct_):
    _vals = {'value': 0, 'said': 0}
    constant: bool = False
    value: object = _field(default_factory=lambda: Expr())
    said: object = _field(default_factory=lambda: Said())

    def asItem(self, at, first):
        return Item(at, first, ItemIs('global', self))


@dataclass(eq=False)
class ConstBlock(Struct_):
    body: object = None

    def asItem(self, at, first):
        return Item(at, first, ItemIs('constBlock', self))


@dataclass(eq=False)
class Lexer(Struct_):
    path: bytes = b''
    tokens: object = None
    comments: object = None
    depths: object = None
    brackets: object = None
    line: int = 0
    canDot: bool = False
    dotComment: object = None

    def wrongAt(self, column, what):
        return self.wrongAt_2(column, what, b'')

    def wrongAt_2(self, column, what, s):
        return self.token(0, s, column).error_3(what, quoted(s))

    def token(self, kind, of, column):
        t = Token(kind=kind, text=bytes(of), path=self.path, line=self.line, column=column)
        if kind == 1 or kind == 5:
            if (binds := get_map_(Field_(G, 'KNOWN'), bytes(of))) is not None:
                t.binds = binds
                t.word = kind == 1
        return t

    def read(self, line):
        at = while_(line, unnamed_2)
        if at == len(line):
            if len_vec_(Field_(self, 'brackets')) == 0:
                self.canDot = False
                self.dotComment = None
            return
        if line[at:].startswith(b'//'):
            self.comment(self.token(7, rstrip(line[at:]), at + 1), True)
            if len_vec_(Field_(self, 'brackets')) == 0:
                self.canDot = False
                self.dotComment = None
            return
        if line[at] == 9:
            raise Thrown_(Err.make_2(self.wrongAt(at + 1, b'a tab: a line is indented by spaces')))
        if len_vec_(Field_(self, 'brackets')) == 0:
            if line[at] == 46 and at > Field_(self, 'depths').v[len_vec_(Field_(self, 'depths')) - 1]:
                if (cm := self.dotComment) is not None:
                    raise Thrown_(Err.make_2(cm.error_2(b'a comment within a continued line: it goes above the %', b'line, or after its end')))
                if self.canDot and len_vec_(Field_(self, 'tokens')) != 0 and Field_(self, 'tokens').v[len_vec_(Field_(self, 'tokens')) - 1].kind == 10:
                    cut_vec_(Field_(self, 'tokens'), len_vec_(Field_(self, 'tokens')) - 1)
                else:
                    self.indented(at)
            else:
                self.indented(at)
        more = 0
        lineComment = None
        while at < len(line):
            s = line[at:]
            column = at + 1 - more
            of = tokenOf(s)
            kind, count = (of.kind, of.count)
            if s[0] == 35:
                raise Thrown_(Err.make_2(self.wrongAt(column, b'a comment begins with //')))
            if kind == 0:
                raise Thrown_(Err.make_2(self.wrongAt_2(column, b'no token begins with %', s[:count])))
            at += count
            t = self.token(kind, rstrip(s[:count]), column)
            if kind == 7:
                self.comment(t, False)
                lineComment = t
            elif not kind == 6:
                self.bracket(t)
                push_vec_(Field_(self, 'tokens'), t)
            if kind == 3 or kind == 4:
                _t_100 = count - width(s[:count])
                more += _t_100
        if len_vec_(Field_(self, 'brackets')) == 0:
            last = Field_(self, 'tokens').v[len_vec_(Field_(self, 'tokens')) - 1]
            self.canDot = same_1(lineComment, None) and not last.says(b':')
            self.dotComment = lineComment if not last.says(b':') else None
            self.put(10, len(line) + 1)

    def comment(self, t, own):
        push_vec_(Field_(self, 'comments'), Comment(t, own))
        if len_vec_(Field_(self, 'brackets')) != 0:
            raise Thrown_(Err.make_2(t.error_2(b'a comment within brackets: it goes above the line, or %', b'after its end')))

    def indented(self, at):
        if at > Field_(self, 'depths').v[len_vec_(Field_(self, 'depths')) - 1]:
            push_vec_(Field_(self, 'depths'), at)
            self.put(8, 1)
        while at < Field_(self, 'depths').v[len_vec_(Field_(self, 'depths')) - 1]:
            cut_vec_(Field_(self, 'depths'), len_vec_(Field_(self, 'depths')) - 1)
            self.put(9, 1)
        if not at == Field_(self, 'depths').v[len_vec_(Field_(self, 'depths')) - 1]:
            raise Thrown_(Err.make_2(self.wrongAt(at + 1, b'a line as deep as none before it')))

    def put(self, kind, column):
        push_vec_(Field_(self, 'tokens'), self.token(kind, b'', column))

    def bracket(self, t):
        if not t.kind == 5 or not len(t.text) == 1:
            return
        b = indexAt(t.text, 0).v
        if b == 40 or b == 91 or b == 123:
            push_vec_(Field_(self, 'brackets'), t)
        elif b == 41 or b == 93 or b == 125:
            if b == 41:
                opens = b'('
            elif b == 93:
                opens = b'['
            else:
                opens = b'{'
            if (open_ := pop_vec_(Field_(self, 'brackets'))) is not None:
                if open_.text == opens:
                    return
            raise Thrown_(Err.make_2(t.error_3(b'% closes nothing', quoted(t.text))))


@dataclass(eq=False)
class Comment(Struct_):
    token: object = None
    own: bool = False


@dataclass(eq=False)
class TokSpan(Struct_):
    kind: int = 0
    count: int = 0


@dataclass(eq=False)
class Parser(Struct_):
    tokens: object = None
    comments: object = None
    i: int = 0
    inside: int = 0
    blocks: object = None
    others: int = 0
    inIf: bool = False

    @classmethod
    def make(cls, l):
        self = cls()
        self.takeOver(l)
        return self

    @classmethod
    def make_2(cls, path, of):
        self = cls()
        self.takeOver(lex(path, of))
        for x in (Field_(self, 'comments').v or ()):
            if x.token.line > 1:
                if begins(x.token.text, G.BUILDING):
                    raise Thrown_(Err.make_2(x.token.error_2(b'% is what a file begins with', G.BUILDING)))
        return self

    def takeOver(self, l):
        swap_box_(Field_(self, 'tokens'), Field_(l, 'tokens'))
        swap_box_(Field_(self, 'comments'), Field_(l, 'comments'))

    def expression(self):
        return self.expression_2(1, False)

    def expression_2(self, least, gives):
        at = self.now()
        left = Unary(op=at.text, of=self.expression_2(3, gives)).asExpr(at) if self.takes(b'not') else self.unary(gives)
        while True:
            if gives and self.ended():
                return left.copy()
            op = self.now()
            shifts = op.says(b'>') and self.ahead(1).says(b'>') and op.touch(self.ahead(1))
            binds = 8 if shifts else op.binds
            if binds < least:
                return left.copy()
            _t_101 = 2 if shifts else 1
            self.i += _t_101
            word = b'>>' if shifts else op.text
            left = Binary(op=word, left=left.copy(), right=self.expression_2(binds + 1, gives)).asExpr(op)
            if binds == 4 and self.now().binds == 4:
                raise Thrown_(Err.make_2(self.now().error(b'a comparison of a comparison: say which with and')))

    def now(self):
        return Field_(self, 'tokens').v[self.i]

    def takes(self, what):
        if not self.sees(what):
            return False
        self.i += 1
        return True

    def sees(self, what):
        return self.now().says(what)

    def unary(self, gives):
        at = self.now()
        if self.takes(b'-') or self.takes(b'~') or self.takes(b'*') or self.takes(b'&'):
            return Unary(op=at.text, of=self.unary(gives)).asExpr(at)
        if self.takes(b'block'):
            if not gives:
                raise Thrown_(Err.make_2(at.error_2(b'no block is here: one that gives a value is the last %', b'of what something is given, x = a + block:')))
            return self.giving(at)
        return self.postfix(self.primary())

    def giving(self, at):
        name = b'' if self.sees(b':') or self.sees(b'->') or self.now().isHeader() else self.name().text
        of = None
        if self.takes(b'->'):
            of = self.shape()
        return Giving(at, name, None if of is None else of.copy(), self.within(name, True)).asExpr(at)

    def name(self):
        t = self.now()
        if t.says(b'c'):
            raise Thrown_(Err.make_2(t.error_2(b"c is what all of C's is said by, c.open: another name is %", b'needed here')))
        if not t.kind == 1 or t.word:
            raise Thrown_(Err.make_2(t.error_3(b'a name is needed here, not %', t.said())))
        self.i += 1
        return t

    def shape(self):
        at = self.now()
        if self.takes(b'?'):
            return MaybeOf(of=self.shape()).asShape(at)
        if self.takes(b'*'):
            changes = self.takes(b'mut')
            return PointerTo(changes=changes, of=self.shape()).asShape(at)
        if self.takes(b'('):
            items = Box_(None)
            push_vec_(items, self.shape())
            while self.takes(b','):
                push_vec_(items, self.shape())
            self.need(b')')
            if len_vec_(items) == 1:
                return items.v[0].copy()
            return TupleOf(items=items.v).asShape(at)
        if self.takes(b'['):
            if self.takes(b']'):
                changes = self.takes(b'mut')
                return SliceOf(changes=changes, of=self.shape()).asShape(at)
            count = self.expression()
            self.need(b']')
            return ArrayOf(count=count.copy(), of=self.shape()).asShape(at)
        if self.takes(b'fn'):
            return FnOf(self.head(False, True)).asShape(at)
        args = None
        if self.sees(b'c'):
            name = self.ofC()
            while self.takes(b'.'):
                name = filled_4(b'%.%', name, self.member().text)
            return Named(name=name, args=args).asShape(at)
        name = self.name()
        if self.takes(b'<'):
            args = self.shapes()
        return Named(name=name.text, args=args).asShape(at)

    def need(self, what):
        t = self.now()
        if not self.takes(what):
            raise Thrown_(Err.make_2(t.error_4(b'% is needed here, not %', quoted(what), t.said())))
        return t

    def head(self, named, typed):
        head = Head()
        self.need(b'(')
        while not self.takes(b')'):
            param = Param()
            if named or self.ahead(1).says(b':'):
                param.name = self.name()
                if typed:
                    self.need(b':')
            if typed or self.takes(b':'):
                param.of = self.shape()
            push_vec_(Field_(head, 'params'), param.copy())
            if not self.sees(b')'):
                self.need(b',')
        head.throws_ = self.takes(b'throws')
        if self.takes(b'->'):
            head.result = self.shape()
        return head

    def ahead(self, count):
        return Field_(self, 'tokens').v[min(self.i + count, len_vec_(Field_(self, 'tokens')) - 1)]

    def ofC(self):
        if not self.ahead(1).says(b'.'):
            self.name()
        self.i += 2
        return filled_2(b'c.%', self.member().text)

    def member(self):
        if not self.now().kind == 1:
            return self.name()
        self.i += 1
        return Field_(self, 'tokens').v[self.i - 1]

    def shapes(self):
        all_ = Box_(None)
        push_vec_(all_, self.shape())
        while self.takes(b','):
            push_vec_(all_, self.shape())
        self.need(b'>')
        return all_.v

    def within(self, name, gives):
        if gives or len(name) != 0 and name != b'_':
            push_vec_(Field_(self, 'blocks'), Around(name, gives))
            body = self.under(True, gives)
            pop_vec_(Field_(self, 'blocks'))
            return body
        return self.under(True, False)

    def under(self, over, other):
        body = Body()
        self.fill(body, over, other)
        return body

    def fill(self, body, over, other):
        if self.takes(b':'):
            was = self.inIf
            self.inIf = False
            self.begins()
            while not self.takes_2(9):
                push_vec_(Field_(body, 'steps'), self.statement(False))
            self.inIf = was
            return
        if self.over() or not over and not self.now().isHeader():
            raise Thrown_(Err.make_2(self.now().error_4(b"':' is needed here, not %%", self.now().said(), b'' if self.over() else b': what goes on from this begins with a word, as block _ is')))
        body.chains = True
        chained = not other or not self.sees(b'if') and not self.sees(b'when')
        push_vec_(Field_(body, 'steps'), self.statement(chained))

    def begins(self):
        if self.inside != 0:
            raise Thrown_(Err.make_2(self.now().error_2(b'no block is in brackets: what a function does there goes on %', b'from it, fn(x) return x, or it is under the call, f fn(x):')))
        if not self.takes_2(10):
            raise Thrown_(Err.make_2(self.now().error(b'a block begins on the next line')))
        if not self.takes_2(8):
            raise Thrown_(Err.make_2(self.now().error(b'a block is needed here, deeper than what it is of')))

    def takes_2(self, kind):
        if not self.now().kind == kind:
            return False
        self.i += 1
        return True

    def statement(self, chained):
        at = self.now()
        if self.takes(b'if') or self.takes(b'when'):
            return self.condition(at, chained)
        if self.takes(b'for'):
            body = Body()
            head_ = self.through(body)
            self.fill(body, False, False)
            return head_.copy()
        if self.takes(b'while'):
            test = self.expression()
            loop_ = Loop(test=test.copy(), body=self.under(False, False))
            return loop_.asStep(at, at)
        if self.takes(b'loop'):
            body = self.under(True, False)
            return Loop(test=None, body=body).asStep(at, at)
        if self.takes(b'step'):
            steps = self.stepping()
            body = self.under(False, False)
            return Stepping(steps=steps, body=body).asStep(at, at)
        if self.takes(b'block'):
            name = b'' if self.sees(b':') or self.now().isHeader() else self.name().text
            return Block(name, self.within(name, False)).asStep(at, at)
        if self.takes(b'defer'):
            others = self.others
            self.others = len_vec_(Field_(self, 'blocks'))
            body = self.under(True, False)
            self.others = others
            return Deferred(body).asStep(at, at)
        if self.takes(b'unsafe'):
            return Unsafe(self.under(True, False)).asStep(at, at)
        if self.takes(b'break'):
            return self.leaving(at)
        if self.takes(b'yield'):
            return self.otherwise(Yield(self.apart(at)).asStep(at, at), True)
        if self.takes(b'return'):
            of = None
            if not self.over():
                of = self.apart(at)
            return self.otherwise(Return(None if of is None else of.copy()).asStep(at, at), not same_2(None if of is None else of.copy(), None))
        if self.takes(b'tail'):
            of = self.expression()
            self.ends()
            if of.is_.tag != 'call':
                raise Thrown_(Err.make_2(at.error(b'tail is of a call')))
            return Tail(of.copy()).asStep(at, at)
        if self.takes(b'throw'):
            return self.otherwise(Throw(self.apart(at)).asStep(at, at), True)
        if self.takes(b'const'):
            name = self.name()
            if self.takes(b':'):
                raise Thrown_(Err.make_2(Field_(self, 'tokens').v[self.i - 1].error(b'a const has no : T: say const x = T(...)')))
            self.need(b'=')
            of = self.value()
            self.end()
            return Const(name=name, value=of.copy()).asStep(name, at)
        if at.kind == 1 and self.ahead(1).says(b':') and not self.ahead(2).kind == 10:
            raise Thrown_(Err.make_2(self.ahead(1).error_5(b'say % = T(), not %: T', [at.text, at.text])))
        left = self.given(self.expression())
        if self.sees(b',') and self.inside == 0:
            return self.names(left.copy(), at)
        op = self.now()
        if self.ended() or not op.isAssign():
            return self.otherwise(Say(left.copy()).asStep(at, at), True)
        self.i += 1
        of = self.value() if op.text == b'=' else self.expression_2(1, True)
        return self.otherwise(Assign(op=op.text, to=left.copy(), value=of.copy()).asStep(op, at), True)

    def condition(self, at, chained):
        body = Body()
        head_ = self.tested(body)
        was = self.inIf
        self.inIf = not chained and not self.sees(b':') and not self.now().isBodyHeader()
        self.fill(body, False, False)
        self.inIf = was
        other = self.now()
        if not other.says(b'else'):
            return head_.copy()
        if chained or body.chains and Field_(body, 'steps').v[0].hasBody():
            raise Thrown_(Err.make_2(other.error_2(b'an else after headers in a row: of which? Give the if a %', b'block of its own')))
        self.i += 1
        if (if_ := head_.is_.get('if_')) is not None:
            if_.other = other
            if_.otherwise = self.under(True, True)
        return head_.copy()

    def tested(self, body):
        at = Field_(self, 'tokens').v[self.i - 1]
        name = None
        if self.now().kind == 1 and self.ahead(1).says(b'='):
            name = self.name()
            self.need(b'=')
            if at.says(b'when'):
                raise Thrown_(Err.make_2(at.error(b'a when names nothing: what it asks the compiler knows')))
        return If(word=at.text, name=name, test=self.expression(), body=body, other=None, otherwise=None).asStep(at, at)

    def through(self, body):
        at = Field_(self, 'tokens').v[self.i - 1]
        names = Box_(None)
        push_vec_(names, self.name())
        while self.takes(b','):
            push_vec_(names, self.name())
        self.need(b'in')
        of = self.expression()
        return For(names=names.v, of=of.copy(), body=body).asStep(at, at)

    def stepping(self):
        steps = Box_(None)
        while len_vec_(steps) == 0 or self.takes(b','):
            first = self.now()
            of = self.expression()
            op = self.now()
            if op.isAssign():
                self.i += 1
                given = Assign(op=op.text, to=of.copy(), value=self.expression())
                push_vec_(steps, given.asStep(op, first))
            else:
                push_vec_(steps, Say(of.copy()).asStep(first, first))
        return steps.v

    def leaving(self, at):
        named = self.now().kind == 1 and not same_2(self.around(self.now().text), None)
        nameless = not same_2(self.around(b''), None)
        i = len_vec_(Field_(self, 'blocks'))
        while i > self.others and not named and not nameless:
            i -= 1
            if Field_(self, 'blocks').v[i].gives:
                raise Thrown_(Err.make_2(at.error_4(b'this block has a name, and its break says it: break %, %', Field_(self, 'blocks').v[i].name, b'and what it gives')))
        name = self.name().text if named or not nameless else b''
        if (of := self.around(name)) is not None:
            gives = of.gives
        else:
            gives = False
        if not gives:
            self.ends()
            return Break(name, None).asStep(at, at)
        if self.over():
            raise Thrown_(Err.make_2(at.error(b'this break gives no value, and its block is one')))
        return self.otherwise(Break(name, self.apart(at)).asStep(at, at), True)

    def around(self, name):
        i = len_vec_(Field_(self, 'blocks'))
        while i > self.others:
            i -= 1
            if Field_(self, 'blocks').v[i].name == name:
                return Field_(self, 'blocks').v[i].copy()
        return None

    def ends(self):
        if not self.over():
            what = b'what a function in brackets does' if self.inside > 0 else b'a line'
            raise Thrown_(Err.make_2(self.now().error_4(b'% ends here, not with %', what, self.now().said())))
        self.takes_2(10)

    def over(self):
        if self.now().kind == 10:
            return True
        if self.inIf and self.sees(b'else'):
            return True
        return self.inside > 0 and (self.sees(b')') or self.sees(b']') or self.sees(b','))

    def apart(self, at):
        of = self.value()
        if (last := of.ending()) is not None:
            raise Thrown_(Err.make_2(last.word.error_4(b'each way of a block may % by itself: there is no value %', at.text, b'for it to give')))
        return of.copy()

    def value(self):
        if self.sees(b'fn'):
            return self.made()
        at = self.now()
        i = self.i
        addr = self.takes(b'&')
        shapeAt = self.now()
        of = None
        _t_103 = self
        def _fn_102():
            nonlocal of
            of = self.shape()
            return self.sees(b':') and self.fields()
        right = _t_103.tried(_fn_102)
        if (shape := None if of is None else of.copy()) is not None:
            if right:
                self.need(b':')
                self.begins()
                parts = self.parts()
                whole = Whole(shape.copy(), parts).asExpr(shapeAt)
                if addr:
                    return Unary(op=b'&', of=whole.copy()).asExpr(at)
                return whole.copy()
        self.i = i
        return self.given(self.expression_2(1, True))

    def made(self):
        at = self.need(b'fn')
        head = self.head(True, False)
        others = self.others
        self.others = len_vec_(Field_(self, 'blocks'))
        body = self.under(True, True)
        self.others = others
        return Lambda(head=head, body=body).asExpr(at)

    def fields(self):
        if not self.ahead(1).kind == 10 or not self.ahead(2).kind == 8:
            return True
        i = 3
        deep = 0
        if self.ahead(i).says(b'['):
            _out_106 = False
            while True:
                while not self.ahead(i).kind == 10:
                    _t_104 = 1 if self.ahead(i).says(b'[') else 0
                    deep += _t_104
                    _t_105 = 1 if self.ahead(i).says(b']') else 0
                    deep -= _t_105
                    if deep == 0:
                        _out_106 = True
                        break
                    i += 1
                if _out_106:
                    break
                break
        return self.ahead(i + 1).says(b'=')

    def tried(self, rule):
        i = self.i
        inside = self.inside
        try:
            right = rule()
        except Thrown_:
            self.i = i
            self.inside = inside
            return False
        if not right:
            self.i = i
        return right

    def parts(self):
        parts = Parts()
        while not self.takes_2(9):
            first = self.now()
            name = b''
            index = None
            if self.takes(b'['):
                index = self.expression()
                self.need(b']')
            else:
                name = self.member().text
            self.need(b'=')
            push_vec_(Field_(parts, 'of'), Part(first, name, None if index is None else index.copy(), self.value()))
            self.end()
        return parts

    def end(self):
        if not self.ended():
            self.ends()

    def ended(self):
        kind = Field_(self, 'tokens').v[self.i - 1].kind
        return kind == 10 or kind == 9

    def given(self, call):
        chains = self.sees(b'fn')
        if not chains and not self.sees(b':'):
            return call.copy()
        made = call.copy()
        types = None
        while True:
            if (name := call.is_.get('name')) is not None:
                args = Args()
                made = Call(on=None, name=name.name, types=types, args=args).asExpr(call.at)
                _gives_107 = args
                break
            elif (field := call.is_.get('field')) is not None:
                args = Args()
                on = field.of.copy()
                made = Call(on=on.copy(), name=field.name, types=types, args=args).asExpr(call.at)
                _gives_107 = args
                break
            elif (other := call.is_.get('call')) is not None:
                _gives_107 = other.args
                break
            elif (u := call.is_.get('unary')) is not None:
                if u.op == b'&':
                    if (other := u.of.is_.get('call')) is not None:
                        _gives_107 = other.args
                        break
                return call.copy()
            else:
                return call.copy()
            break
        args = _gives_107
        was = len_vec_(Field_(args, 'of'))
        if chains:
            push_vec_(Field_(args, 'of'), self.value())
        else:
            self.need(b':')
            self.begins()
            while not self.takes_2(9):
                push_vec_(Field_(args, 'of'), self.value())
                self.end()
        args.under = len_vec_(Field_(args, 'of')) - was
        args.chains = chains
        return made.copy()

    def otherwise(self, of, says):
        if not says or self.ended() or self.inIf or not self.takes(b'else'):
            self.end()
            return of.copy()
        error = None
        then = self.ahead(1)
        if self.now().kind == 1 and not self.now().word and (then.says(b':') or then.kind == 1 and then.binds == 0):
            error = self.name()
        body = self.under(True, False)
        return Otherwise(of=of.copy(), error=error, body=body).asStep(of.first, of.first)

    def names(self, left, at):
        all_ = Box_(None)
        push_vec_(all_, left.copy())
        while self.takes(b','):
            push_vec_(all_, self.expression())
        names = Box_(None)
        for e in (all_.v or ()):
            if same_2(e.is_.get('name'), None):
                raise Thrown_(Err.make_2(e.at.error(b'a value of several is given to names')))
            push_vec_(names, e.at)
        self.need(b'=')
        return self.otherwise(Names(names=names.v, value=self.value()).asStep(at, at), True)

    def primary(self):
        at = self.now()
        if at.kind == 2 or at.kind == 4 or at.kind == 3 or at.says(b'true') or at.says(b'false') or at.says(b'null'):
            self.i += 1
            return Literal(at.text).asExpr(at)
        if self.takes(b'sizeof'):
            self.need(b'(')
            of = self.shape()
            self.need(b')')
            return SizeOf(of.copy()).asExpr(at)
        if self.sees(b'('):
            of = None
            _t_109 = self
            def _fn_108():
                nonlocal of
                of = self.shape()
                if (sh := None if of is None else of.copy()) is not None:
                    return not same_1(sh.is_.get('tupleOf'), None) and self.sees(b'(')
                return False
            right = _t_109.tried(_fn_108)
            if (shape := None if of is None else of.copy()) is not None:
                if right:
                    return Make(of=shape.copy(), args=self.args()).asExpr(at)
            self.need(b'(')
            first = self.argument()
            if self.sees(b'for'):
                gathered = self.gathered(first.copy())
                self.need(b')')
                return gathered.copy()
            if self.takes(b')'):
                return Within(of=first.copy()).asExpr(at)
            several = Several()
            push_vec_(Field_(several, 'items'), first.copy())
            while self.takes(b','):
                push_vec_(Field_(several, 'items'), self.argument())
            self.need(b')')
            return several.asExpr(at)
        if self.sees(b'['):
            of = None
            _t_111 = self
            def _fn_110():
                nonlocal of
                of = self.shape()
                return self.sees(b'(')
            right = _t_111.tried(_fn_110)
            if (shape := None if of is None else of.copy()) is not None:
                if right:
                    return Make(of=shape.copy(), args=self.args()).asExpr(at)
            self.need(b'[')
            list_ = Listed()
            while not self.takes(b']'):
                push_vec_(Field_(list_, 'items'), self.argument())
                if self.sees(b'for'):
                    raise Thrown_(Err.make_2(self.now().error_2(b'[a, b] is an array of so many: what comes of a for %', b'is made a list of by its type, Vec(x for x in y)')))
                if not self.sees(b']'):
                    self.need(b',')
            return list_.asExpr(at)
        if self.sees(b'?'):
            of = self.shape()
            return Make(of=of.copy(), args=self.args()).asExpr(at)
        if self.sees(b'c'):
            return Name(self.ofC()).asExpr(at)
        if self.sees(b'sk'):
            return Name(self.flag()).asExpr(at)
        if self.sees(b'{'):
            raise Thrown_(Err.make_2(at.error(b'a value has no braces: T(a, b), or T: and its fields under it')))
        return Name(self.name().text).asExpr(at)

    def args(self):
        args = Args()
        self.need(b'(')
        while not self.takes(b')'):
            push_vec_(Field_(args, 'of'), self.argument())
            if self.sees(b'for'):
                if len_vec_(Field_(args, 'of')) > 1:
                    raise Thrown_(Err.make_2(self.now().error_2(b'what a for gives is in brackets of its own when it %', b'is not all that is given: f(a, (x for x in y))')))
                _t_112 = self.gathered(Field_(args, 'of').v[0].copy())
                Field_(args, 'of').v[0].set(_t_112)
                self.need(b')')
                return args
            if not self.sees(b')'):
                self.need(b',')
        return args

    def argument(self):
        was = self.inIf
        self.inIf = False
        self.inside += 1
        made = self.made() if self.sees(b'fn') else self.expression_2(1, True)
        self.inside -= 1
        self.inIf = was
        return made.copy()

    def gathered(self, item):
        all_ = Gather(item=item.copy())
        token = self.now()
        under = None
        while not self.sees(b')'):
            head = self.now()
            body = Body()
            while True:
                if self.takes(b'for'):
                    _gives_113 = self.through(body)
                    break
                elif self.takes(b'if'):
                    _gives_113 = self.tested(body)
                    break
                else:
                    raise Thrown_(Err.make_2(head.error_6(b'what a for gives goes on with a for or an if, or ends: % %', b"')' is needed here, not", head.said())))
                break
            head_ = _gives_113
            push_vec_(Field_(all_, 'heads'), head_.copy())
            if (around := under) is not None:
                push_vec_(Field_(around, 'steps'), head_.copy())
                around.chains = True
            under = body
        if (last := under) is not None:
            push_vec_(Field_(last, 'steps'), Yield(item.copy()).asStep(token, token))
        return all_.asExpr(token)

    def flag(self):
        if not self.ahead(1).says(b'.'):
            raise Thrown_(Err.make_2(self.now().error(b'sk is what the flags of the compiler are said by, sk.wasm')))
        self.i += 2
        name = self.name().text
        add_hashset_(Field_(G, 'FLAGS_ASKED'), name)
        return filled_2(b'sk.%', name)

    def postfix(self, first):
        left = first.copy()
        while True:
            at = self.now()
            if self.takes(b'.'):
                name = self.member()
                types = Box_(None)
                if self.explicit(types) or self.sees(b'('):
                    left = self.called(left.copy(), name.text, types.v, name)
                else:
                    left = Field(of=left.copy(), name=name.text).asExpr(name)
            elif self.takes(b'['):
                index = self.argument()
                self.need(b']')
                left = Index(of=left.copy(), index=index.copy()).asExpr(at)
            elif (name := left.is_.get('name')) is not None:
                types = Box_(None)
                if not self.explicit(types) and not self.sees(b'('):
                    return left.copy()
                left = self.called(None, name.name, types.v, left.at)
            else:
                return left.copy()

    def explicit(self, types):
        if not self.sees(b'<'):
            return False
        _t_115 = self
        def _fn_114():
            self.need(b'<')
            all_ = Box_(self.shapes())
            swap_box_(types, all_)
            return self.sees(b'(') or self.sees(b':') or self.sees(b'fn')
        return _t_115.tried(_fn_114)

    def called(self, on, name, types, at):
        args = self.args() if self.sees(b'(') else Args()
        return Call(on=None if on is None else on.copy(), name=name, types=types, args=args).asExpr(at)

    def file(self):
        items = Box_(None)
        while not self.now().kind == 11:
            push_vec_(items, self.item())
        return items.v

    def item(self):
        first = self.now()
        noted = self.attributes()
        at = self.now()
        if self.takes(b'fn'):
            name = self.name()
            types = self.letters()
            head = self.head(True, True)
            if (word := noted.copy().typeAttr()) is not None:
                raise Thrown_(Err.make_2(at.error_3(b'@% is of a struct', word)))
            if not same_1(noted.errorName, None):
                raise Thrown_(Err.make_2(at.error(b'@error is of a struct, union or type')))
            foreign = not same_1(noted.intrinsic, None) and (self.now().kind == 10 or self.now().kind == 11)
            if foreign:
                if (word := noted.copy().fnAttr()) is not None:
                    raise Thrown_(Err.make_2(at.error_3(b'@% is of a function that is written here', word)))
            elif noted.entry and not same_1(noted.intrinsic, None):
                raise Thrown_(Err.make_2(at.error(b'@entry is not an @intrinsic')))
            if noted.entry and noted.unsafe_:
                raise Thrown_(Err.make_2(at.error(b'@entry is not @unsafe')))
            if noted.cold and noted.inline:
                raise Thrown_(Err.make_2(at.error_2(b'@cold keeps a function out of who calls it, and %', b'@inline puts it there')))
            body = None
            if foreign:
                self.ends()
            else:
                body = self.under(True, True)
            made = Function(types=types, head=head, body=body, foreign=foreign, said=noted.copy())
            return made.asItem(name, first)
        if self.takes(b'struct'):
            if (word := noted.copy().fnAttr()) is not None:
                raise Thrown_(Err.make_2(at.error_3(b'@% is of a function', word)))
            if noted.unsafe_:
                raise Thrown_(Err.make_2(at.error(b'@unsafe is of a function')))
            return self.struct_(first, at, False, noted.copy())
        if self.takes(b'union'):
            if (word := noted.copy().fnAttr()) is not None:
                raise Thrown_(Err.make_2(at.error_3(b'@% is of a function', word)))
            if noted.unsafe_:
                raise Thrown_(Err.make_2(at.error(b'@unsafe is of a function')))
            return self.struct_(first, at, True, noted.copy())
        if self.takes(b'interface'):
            if (word := noted.copy().fnAttr()) is not None:
                raise Thrown_(Err.make_2(at.error_3(b'@% is of a function', word)))
            if noted.unsafe_:
                raise Thrown_(Err.make_2(at.error(b'@unsafe is of a function')))
            if (word := noted.copy().typeAttr()) is not None:
                raise Thrown_(Err.make_2(at.error_3(b'@% is of a struct', word)))
            if not same_1(noted.intrinsic, None):
                raise Thrown_(Err.make_2(at.error(b'@intrinsic is not of an interface')))
            if not same_1(noted.errorName, None):
                raise Thrown_(Err.make_2(at.error(b'@error is of a struct, union or type')))
            return self.iface_(first, at, noted.copy())
        if (word := noted.copy().typeAttr()) is not None:
            raise Thrown_(Err.make_2(at.error_3(b'@% is of a struct', word)))
        if (word := noted.copy().fnAttr()) is not None:
            raise Thrown_(Err.make_2(at.error_3(b'@% is of a function', word)))
        if noted.unsafe_:
            raise Thrown_(Err.make_2(at.error(b'@unsafe is of a function')))
        if self.takes(b'enum'):
            if not same_1(noted.intrinsic, None):
                raise Thrown_(Err.make_2(at.error(b'@intrinsic is not of an enum')))
            if not same_1(noted.errorName, None):
                raise Thrown_(Err.make_2(at.error(b'@error is of a struct, union or type')))
            members = Box_(None)
            self.need(b':')
            self.begins()
            while not self.takes_2(9):
                name = self.name()
                value = None
                if self.takes(b'='):
                    value = self.expression()
                push_vec_(members, Member(name, None if value is None else value.copy()))
                self.ends()
            return Enum(members=members.v).asItem(at, first)
        if self.takes(b'type'):
            if not same_1(noted.intrinsic, None):
                raise Thrown_(Err.make_2(at.error(b'@intrinsic is not of a type alias')))
            name = self.name()
            types = self.letters()
            self.need(b'=')
            of = self.shape()
            self.ends()
            return Alias(types=types, of=of.copy(), said=noted.copy()).asItem(name, first)
        if self.takes(b'const') or self.takes(b'var'):
            constant = at.says(b'const')
            if constant and not same_1(noted.intrinsic, None):
                raise Thrown_(Err.make_2(at.error(b'@intrinsic is not of a const')))
            if not same_1(noted.errorName, None):
                raise Thrown_(Err.make_2(at.error(b'@error is of a struct, union or type')))
            if constant and self.sees(b':'):
                return ConstBlock(body=self.under(False, False)).asItem(at, first)
            name = self.name()
            if self.takes(b':'):
                word = b'const' if constant else b'var'
                raise Thrown_(Err.make_2(Field_(self, 'tokens').v[self.i - 1].error_5(b'say % % = T(), not % %: T', [word, name.text, word, name.text])))
            self.need(b'=')
            value = self.value()
            self.end()
            return Global(constant=constant, value=value.copy(), said=noted.copy()).asItem(name, first)
        if at.says(b'when'):
            raise Thrown_(Err.make_2(at.error_2(b'a when is in a function: which files are of a program %', b'their first lines say, // sk:build')))
        raise Thrown_(Err.make_2(at.error_7([b'a file is of functions, structs, unions, enums, types, consts ', b'and vars, not %'], at.said())))

    def attributes(self):
        noted = Said()
        while self.takes(b'@'):
            what = self.member()
            name = what.text
            if name == b'cold' and noted.cold or name == b'inline' and noted.inline or name == b'opaque' and noted.opaque or name == b'zero' and noted.zero or name == b'nozero' and noted.nozero or name == b'entry' and noted.entry or name == b'unsafe' and noted.unsafe_ or name == b'intrinsic' and not same_1(noted.intrinsic, None) or name == b'error' and not same_1(noted.errorName, None):
                raise Thrown_(Err.make_2(what.error_3(b'@% is said twice', name)))
            if name == b'cold':
                noted.cold = True
            elif name == b'inline':
                noted.inline = True
            elif name == b'opaque':
                noted.opaque = True
            elif name == b'zero':
                noted.zero = True
            elif name == b'nozero':
                noted.nozero = True
            elif name == b'entry':
                noted.entry = True
            elif name == b'unsafe':
                noted.unsafe_ = True
            elif name == b'intrinsic':
                self.need(b'(')
                if not self.now().kind == 3:
                    raise Thrown_(Err.make_2(self.now().error(b'@intrinsic takes a string')))
                noted.intrinsic = self.now().string()
                self.i += 1
                self.need(b')')
            elif name == b'error':
                self.need(b'(')
                if not self.now().kind == 3:
                    raise Thrown_(Err.make_2(self.now().error(b'@error takes a string')))
                noted.errorName = self.now().string()
                noted.errorAt = self.now()
                self.i += 1
                self.need(b')')
            else:
                raise Thrown_(Err.make_2(what.error_3(b'no attribute %', name)))
            self.ends()
        return noted.copy()

    def letters(self):
        types = Box_(None)
        if not self.takes(b'<'):
            return types.v
        _out_116 = False
        while True:
            while True:
                name = self.name()
                letter = name.text
                if not len(letter) == 1 or letter[0] < 65 or letter[0] > 90:
                    raise Thrown_(Err.make_2(name.error(b'a type that something is of is one capital letter')))
                push_vec_(types, name.text)
                if not self.takes(b','):
                    _out_116 = True
                    break
            if _out_116:
                break
            break
        self.need(b'>')
        return types.v

    def struct_(self, first, at, isUnion, noted):
        name = self.name()
        types = self.letters()
        fields = Box_(None)
        foreign = not isUnion and not same_1(noted.intrinsic, None) and not self.sees(b':')
        if foreign:
            if noted.opaque:
                raise Thrown_(Err.make_2(at.error(b'@opaque is of a struct that is written here')))
            if noted.nozero:
                raise Thrown_(Err.make_2(at.error(b'@nozero is of a struct that is written here')))
            self.ends()
        elif not self.sees(b':'):
            if isUnion and same_1(noted.intrinsic, None):
                raise Thrown_(Err.make_2(at.error(b'a union needs variants')))
            if noted.opaque:
                raise Thrown_(Err.make_2(at.error(b'@opaque is of a struct that is written here')))
            if noted.zero:
                raise Thrown_(Err.make_2(at.error(b'@zero is of an @intrinsic struct without fields')))
            self.ends()
        else:
            if noted.zero:
                raise Thrown_(Err.make_2(at.error(b'@zero is of an @intrinsic struct without fields')))
            self.need(b':')
            self.begins()
            while not self.takes_2(9):
                part = self.name()
                self.need(b':')
                push_vec_(fields, Slot(part, self.shape()))
                self.ends()
        made = Struct(types=types, fields=fields.v, foreign=foreign, isUnion=isUnion, said=noted.copy())
        return made.asItem(name, first)

    def iface_(self, first, _u_117, noted):
        name = self.name()
        types = self.letters()
        embeds = Box_(None)
        methods = Box_(None)
        self.need(b':')
        self.begins()
        while not self.takes_2(9):
            if self.takes(b'fn'):
                mname = self.name()
                head = self.head(True, True)
                push_vec_(methods, IfaceMethod(mname, head))
                self.ends()
            else:
                push_vec_(embeds, self.shape())
                self.ends()
        return Interface(types=types, embeds=embeds.v, methods=methods.v, said=noted.copy()).asItem(name, first)


@dataclass(eq=False)
class Around(Struct_):
    name: bytes = b''
    gives: bool = False


@dataclass(eq=False)
class Program(Struct_):
    names: object = None
    assets: object = None
    records: object = None
    aliases: object = None
    globals_: object = None
    functions: object = None
    errVariants: object = None
    fielded: object = None
    zeros: object = None
    known: object = None
    behind: object = None
    within: object = None
    closures: object = None
    intFn: object = None
    intRecord: object = None
    intGlobal: object = None
    entry: object = None
    initActs: object = None
    initVars: object = None
    initFn: object = None
    all_: object = None
    waiting: object = None
    pending: object = None
    probe: object = None
    checked: int = 0
    count: int = 0
    inlineDepth: int = 0
    spanOk: bool = False
    mspanOk: bool = False
    strOk: bool = False

    def named(self, item):
        at = item.at
        self.free(at)
        if (of := item.is_.get('struct_')) is not None:
            intId = 0
            if of.foreign:
                if (id_ := of.said.intrinsic) is None:
                    fatal(b'shiton: intrinsic struct without id')
                intId = at.checkCompilerStruct(id_, len_vec_(Field_(of, 'types')))
            record = Record(name=at.text, at=at, foreign=of.foreign, isUnion=of.isUnion, opaque=of.said.opaque or of.foreign, zero=of.said.zero, nozero=of.said.nozero, intrinsic=intId, errorName=of.said.errorName, errorAt=of.said.errorAt)
            extend_vec_(Field_(record, 'types'), vec_all_(Field_(of, 'types')))
            for i in range(len_vec_(Field_(of, 'fields'))):
                field = Field_(of, 'fields').v[i]
                push_vec_(Field_(record, 'fields'), Column(field.name, field.of.copy(), None))
            if of.foreign and (intId == 1 or intId == 3 or intId == 4):
                if has_map_(Field_(self, 'intRecord'), intId):
                    id_ = orElse(of.said.intrinsic, b'')
                    raise Thrown_(Err.make_2(at.error_2(b'@intrinsic("%") is already defined', id_)))
                put_map_(Field_(self, 'intRecord'), intId, record)
                if intId == 3:
                    G.SPAN_NAME = record.name
                elif intId == 4:
                    G.MUT_SPAN_NAME = record.name
            elif not of.foreign:
                if (hook := of.said.intrinsic) is not None:
                    record.intrinsic = self.registerHookStruct(record, hook)
            put_map_(Field_(self, 'records'), at.text, record)
        if (of := item.is_.get('alias')) is not None:
            types = Box_(None)
            extend_vec_(types, vec_all_(Field_(of, 'types')))
            put_map_(Field_(self, 'aliases'), at.text, Aliased(name=at.text, at=at, types=types.v, of=of.of.copy(), open_=False, errorName=of.said.errorName, errorAt=of.said.errorAt))
        if (of := item.is_.get('global')) is not None:
            at.isGlobalName()
            g = Global_(name=at.text, at=at, fixed=of.constant, given=of.value.copy())
            if (hook := of.said.intrinsic) is not None:
                g.intrinsic = self.registerHookGlobal(g, hook)
            put_map_(Field_(self, 'globals_'), at.text, g)

    def free(self, at):
        at.isNamed()
        if self.isThere(at.text) or has_map_(Field_(self, 'functions'), at.text):
            raise Thrown_(Err.make_2(at.error_2(b'% is there already', at.text)))

    def isThere(self, name):
        return has_map_(Field_(G, 'PLAIN'), name) or has_map_(Field_(self, 'records'), name) or has_map_(Field_(self, 'aliases'), name) or has_map_(Field_(self, 'globals_'), name)

    def registerHookStruct(self, r, id_):
        if id_ == b'str':
            if 1 & targetBit() == 0:
                raise Thrown_(Err.make_2(r.at.error_2(b'no struct intrinsic "%"', id_)))
            if r.isUnion or not len_vec_(Field_(r, 'types')) == 0:
                raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("str") takes 0 type parameters')))
            key = 1
            if has_map_(Field_(self, 'intRecord'), key):
                raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("str") is already defined')))
            put_map_(Field_(self, 'intRecord'), key, r)
            return key
        if id_ == b'span' or id_ == b'mutSpan':
            if 1 & targetBit() == 0:
                raise Thrown_(Err.make_2(r.at.error_2(b'no struct intrinsic "%"', id_)))
            if r.isUnion or not len_vec_(Field_(r, 'types')) == 1:
                raise Thrown_(Err.make_2(r.at.error_2(b'@intrinsic("%") takes 1 type parameter', id_)))
            key = 4 if id_ == b'mutSpan' else 3
            if has_map_(Field_(self, 'intRecord'), key):
                raise Thrown_(Err.make_2(r.at.error_2(b'@intrinsic("%") is already defined', id_)))
            put_map_(Field_(self, 'intRecord'), key, r)
            if key == 4:
                G.MUT_SPAN_NAME = r.name
            else:
                G.SPAN_NAME = r.name
            return key
        if id_ == b'err':
            if not r.isUnion or not len_vec_(Field_(r, 'types')) == 0:
                raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("err") is a non-generic union')))
            if not len_vec_(Field_(r, 'fields')) == 0:
                raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("err") has no explicit variants: use @error("name")')))
            key = 89
            if has_map_(Field_(self, 'intRecord'), key):
                raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("err") is already defined')))
            put_map_(Field_(self, 'intRecord'), key, r)
            return key
        if id_ != b'error':
            raise Thrown_(Err.make_2(r.at.error_2(b'no struct intrinsic "%"', id_)))
        if not len_vec_(Field_(r, 'types')) == 1:
            raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("error") takes 1 type parameter')))
        key = 90
        if has_map_(Field_(self, 'intRecord'), key):
            raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("error") is already defined')))
        put_map_(Field_(self, 'intRecord'), key, r)
        return key

    def registerHookGlobal(self, g, id_):
        if id_ != b'gc.heap':
            raise Thrown_(Err.make_2(g.at.error_2(b'no var intrinsic "%"', id_)))
        key = 100
        if has_map_(Field_(self, 'intGlobal'), key):
            raise Thrown_(Err.make_2(g.at.error(b'@intrinsic("gc.heap") is already defined')))
        put_map_(Field_(self, 'intGlobal'), key, g)
        return key

    def enumerated(self, of):
        after = num_2(0)
        for i in range(len_vec_(Field_(of, 'members'))):
            member = Field_(of, 'members').v[i]
            self.free(member.name)
            member.name.isGlobalName()
            if (value := None if member.value is None else member.value.copy()) is not None:
                got = self.nobody().value(value)
                while True:
                    if (n := None if got.known is None else got.known.copy()) is not None:
                        if got.t.isNumeric():
                            _gives_118 = n.copy()
                            break
                    raise Thrown_(Err.make_2(value.at.error(b'a member of an enum is a number the compiler knows')))
                    break
                after = _gives_118
            g = Global_(name=member.name.text, at=member.name, fixed=True, t=basic(12), value=after.copy().constant(basic(12), member.name))
            put_map_(Field_(self, 'globals_'), g.name, g)
            after = orElse_2(after.copy().plus(num_2(1)), num_2(0))

    def nobody(self):
        k = Checker(p=self, letters=Letters())
        first = frameOf(b'nothing here', nothing(), False)
        first.named = True
        push_vec_(Field_(k, 'frames'), first)
        return k

    def constructOverloads(self, recName, at):
        closed = False
        if (name := recName) is not None:
            rec = self.record(name)
            self.addRecordConstructs(rec)
            kind_ = 5 if rec.isUnion else 4
            closed = self.isClosed(compound(kind_, name, []), at)
        of = Fns()
        all_ = self.constructFns()
        for f in (Field_(all_, 'of').v or ()):
            selfT = Field_(f, 'params').v[0].to()
            if selfT.kind == 11:
                push_vec_(Field_(of, 'of'), f)
            elif (name := recName) is not None:
                if selfT.name == name:
                    if not f.maker == 1 or not closed:
                        push_vec_(Field_(of, 'of'), f)
        return of

    def record(self, name):
        if (record := get_map_(Field_(self, 'records'), name)) is not None:
            return record
        made = self.names.record(name)
        put_map_(Field_(self, 'records'), name, made)
        return made

    def addRecordConstructs(self, record):
        if record.madeAuto:
            return
        record.madeAuto = True
        if (layout := record.layout) is not None:
            if layout.opaque:
                return
        letters = asLetters(Field_(record, 'types'))
        types = Box_(None)
        for x in (Field_(letters, 'types').v or ()):
            if (t := x) is not None:
                push_vec_(types, t)
        kind_ = 5 if record.isUnion else 4
        selfT = compound(kind_, record.name, vec_all_(types))
        selfP = selfT.pointer(True)
        right = not record.foreign and not record.isUnion and len_vec_(Field_(record, 'fields')) > 0
        if (layout := record.layout) is not None:
            right = layout.plain and len_vec_(Field_(record, 'fields')) > 0
        if right:
            fields = Fn(name=b'construct', at=record.at, result=nothing(), maker=1)
            extend_vec_(Field_(fields, 'letters'), vec_all_(Field_(record, 'types')))
            push_vec_(Field_(fields, 'names'), None)
            push_vec_(Field_(fields, 'params'), selfP)
            for i in range(len_vec_(Field_(record, 'fields'))):
                field = Field_(record, 'fields').v[i]
                push_vec_(Field_(fields, 'names'), field.name)
                push_vec_(Field_(fields, 'params'), self.typeOf(field, letters))
            self.addAutoConstruct(fields)
        copy__ = Fn(name=b'construct', at=record.at, result=nothing(), maker=3)
        extend_vec_(Field_(copy__, 'letters'), vec_all_(Field_(record, 'types')))
        push_vec_(Field_(copy__, 'names'), None)
        push_vec_(Field_(copy__, 'names'), None)
        push_vec_(Field_(copy__, 'params'), selfP)
        push_vec_(Field_(copy__, 'params'), selfT)
        self.addAutoConstruct(copy__)

    def typeOf(self, field, letters):
        if (t := field.of) is not None:
            return t.replaced(letters)
        if (shape := None if field.said is None else field.said.copy()) is None:
            fatal(b'shiton: a field of no type')
        return self.typeOf_2(shape, letters)

    def typeOf_2(self, s, letters):
        return self.typeOf_3(s, s.at, letters, None)

    def typeOf_3(self, s, at, letters, auto):
        if (x := s.is_.get('maybeOf')) is not None:
            return self.typeOf_4(x, at, letters, auto)
        if (x := s.is_.get('pointerTo')) is not None:
            return self.typeOf_6(x, at, letters, auto)
        if (x := s.is_.get('sliceOf')) is not None:
            return self.typeOf_7(x, at, letters, auto)
        if (x := s.is_.get('arrayOf')) is not None:
            return self.typeOf_8(x, at, letters, auto)
        if (x := s.is_.get('tupleOf')) is not None:
            return self.typeOf_9(x, at, letters, auto)
        if (x := s.is_.get('fnOf')) is not None:
            return self.typeOf_10(x, at, letters, auto)
        if (x := s.is_.get('named')) is not None:
            return self.typeOf_11(x, at, letters, auto)
        fatal(b'sk: a Shape of none')

    def typeOf_4(self, s, at, letters, auto):
        of = self.typeOf_5(s.of, letters, auto)
        if of.kind == 17:
            raise Thrown_(Err.make_2(at.error(b'a ? is of what may be there: nothing is a Never')))
        return of.maybe()

    def typeOf_5(self, s, letters, auto):
        return self.typeOf_3(s, s.at, letters, auto)

    def typeOf_6(self, s, _u_119, letters, auto):
        return self.typeOf_5(s.of, letters, auto).pointer(s.changes)

    def typeOf_7(self, s, at, letters, auto):
        return self.spanOf(self.typeOf_5(s.of, letters, auto), s.changes, at)

    def spanOf(self, of, changes, at):
        key = 4 if changes else 3
        ok = self.mspanOk if changes else self.spanOk
        if not ok:
            if (record := get_map_(Field_(self, 'intRecord'), key)) is None:
                hook = b'mutSpan' if changes else b'span'
                raise Thrown_(Err.make_2(at.error_2(b'a slice needs @intrinsic("%")', hook)))
            name = record.name
            if record.isUnion or not len_vec_(Field_(record, 'types')) == 1:
                raise Thrown_(Err.make_2(record.at.error_5(b'% is struct %<T>', [name, name])))
            if record.foreign:
                if len_vec_(Field_(record, 'fields')) > 0:
                    raise Thrown_(Err.make_2(record.at.error_2(b'intrinsic % has no fields', name)))
            else:
                letter = Field_(record, 'types').v[0]
                made = compound(4, name, [named(11, letter)])
                fields = self.fieldsOf(made)
                wantP = named(11, letter).pointer(changes).maybe()
                if not len_vec_(Field_(fields, 'names')) == 2 or not Field_(fields, 'types').v[0] is wantP or not Field_(fields, 'types').v[1] is int_(6):
                    raise Thrown_(Err.make_2(record.at.error_5(b'% has fields of % and usize', [name, wantP.said()])))
            if changes:
                self.mspanOk = True
            else:
                self.spanOk = True
        return of.slice_(changes)

    def fieldsOf(self, t):
        if (known_ := get_map_(Field_(self, 'fielded'), t)) is not None:
            return known_
        record = self.record(t.name)
        letters = Letters()
        for i in range(len_vec_(Field_(record, 'types'))):
            letters.indexPut(Field_(record, 'types').v[i], Field_(t, 'of').v[i])
        made = Fields()
        put_map_(Field_(self, 'fielded'), t, made)
        found = Fields()
        for i in range(len_vec_(Field_(record, 'fields'))):
            field = Field_(record, 'fields').v[i]
            name = field.name.text
            if found.indexGet(name) is not None:
                raise Thrown_(Err.make_2(field.name.error_5(b'% has a % already', [t.name, name])))
            push_vec_(Field_(found, 'names'), name)
            push_vec_(Field_(found, 'types'), self.typeOf(field, letters))
        put_map_(Field_(self, 'fielded'), t, found)
        return found

    def typeOf_8(self, s, at, letters, auto):
        of = self.typeOf_5(s.of, letters, auto)
        count = self.nobody().value(s.count)
        if (n := None if count.known is None else count.known.copy()) is not None:
            if count.t.isNumeric():
                if not n.below and n.size != 0 and n.size < 2147483648:
                    return of.array(n.size & 4294967295)
        raise Thrown_(Err.make_2(at.error(b'an array is of a number the compiler knows')))

    def typeOf_9(self, s, _u_120, letters, auto):
        of = Box_(None)
        for x in (Field_(s, 'items').v or ()):
            push_vec_(of, self.typeOf_5(x, letters, auto))
        return compound(9, b'', vec_all_(of))

    def typeOf_10(self, s, _u_121, letters, auto):
        if (shape := None if s.head.result is None else s.head.result.copy()) is not None:
            result = self.typeOf_5(shape, letters, auto)
        else:
            result = nothing()
        takes_ = Box_(None)
        for param in (Field_(s.head, 'params').v or ()):
            if (shape := None if param.of is None else param.of.copy()) is not None:
                push_vec_(takes_, self.typeOf_5(shape, letters, auto))
        return result.function(vec_all_(takes_), s.head.throws_)

    def typeOf_11(self, s, at, letters, auto):
        name = s.name
        if name.startswith(b'c.'):
            return self.names.typeNamed(name, at)
        if (t := letters.indexGet(name)) is not None:
            return t
        if (new_ := auto) is not None:
            if says(new_, name) or self.isLetter(name):
                if not says(new_, name):
                    push_vec_(new_, name)
                return named(11, name)
        args = Box_(None)
        for x in (Field_(s, 'args').v or ()):
            push_vec_(args, self.typeOf_5(x, letters, auto))
        if (t := get_map_(Field_(G, 'PLAIN'), name)) is not None:
            if len_vec_(args) == 0:
                return t
        if (record := get_map_(Field_(self, 'records'), name)) is not None:
            at.areAll(name, len_vec_(Field_(record, 'types')), len_vec_(args))
            kind_ = 5 if record.isUnion else 4
            return compound(kind_, name, vec_all_(args))
        if (alias := get_map_(Field_(self, 'aliases'), name)) is not None:
            at.areAll(name, len_vec_(Field_(alias, 'types')), len_vec_(args))
            return self.aliased(alias, vec_all_(args), at)
        raise Thrown_(Err.make_2(at.error_2(b'no type is named %', name)))

    def isLetter(self, name):
        s = name
        return len(s) == 1 and s[0] >= 65 and s[0] <= 90 and not has_map_(Field_(self, 'records'), name) and not has_map_(Field_(self, 'aliases'), name)

    def aliased(self, of, args, at):
        all_ = Box_(None)
        for t in args:
            push_vec_(all_, t)
        return self.aliased_2(of, vec_all_(all_), at)

    def aliased_2(self, of, args, at):
        l = Letters()
        for i in range(len(args)):
            l.indexPut(Field_(of, 'types').v[i], args[i])
        if of.open_:
            raise Thrown_(Err.make_2(at.error_2(b'% is of itself', of.name)))
        of.open_ = True
        t = self.typeOf_2(of.of, l)
        of.open_ = False
        return t

    def addAutoConstruct(self, cand):
        fns = self.constructFns()
        for f in (Field_(fns, 'of').v or ()):
            if f.maker == 0:
                if self.takesAll(cand, f) and self.takesAll(f, cand):
                    return
        push_vec_(Field_(fns, 'of'), cand)

    def constructFns(self):
        if (fns := get_map_(Field_(self, 'functions'), b'construct')) is not None:
            return fns
        fns = Fns()
        put_map_(Field_(self, 'functions'), b'construct', fns)
        return fns

    def takesAll(self, f, g):
        if not len_vec_(Field_(f, 'params')) == len_vec_(Field_(g, 'params')):
            return False
        opaque = Letters()
        for name in (Field_(g, 'letters').v or ()):
            opaque.indexPut(name, named(4, filled_2(b'% of another', name)))
        letters = Letters()
        for i in range(len_vec_(Field_(f, 'params'))):
            if not Field_(g, 'params').v[i].replaced(opaque).relaxed(Field_(f, 'params').v[i], letters, False):
                return False
        return True

    def isClosed(self, t, at):
        if not t.isRecord():
            return False
        record = self.record(t.name)
        return record.foreign or record.at.path != at.path and record.opaque

    def sound(self, t, at):
        self.sound_2(t, at, False)

    def sound_2(self, t, at, behind):
        if not behind:
            for x in (Field_(self, 'within').v or ()):
                if x is t:
                    raise Thrown_(Err.make_2(at.error_5(b'a % has a % in it, which has no end: put it behind a *%', [t.said(), t.said(), t.said()])))
        known_ = Field_(self, 'behind') if behind else Field_(self, 'known')
        if has_map_(known_, t):
            return
        put_map_(known_, t, True)
        try:
            self.soundBody(t, at, behind)
        except Thrown_ as _err_122:
            e = _err_122.why.copy()
            _u_123 = remove_map_(known_, t)
            raise Thrown_(e.copy())

    def soundBody(self, t, at, behind):
        if t.kind == 12:
            raise Thrown_(Err.make_2(at.error(b'Int is only a compile-time parameter type')))
        if (layout := self.layout(t)) is not None:
            if layout.opaque and not behind:
                raise Thrown_(Err.make_2(at.error_2(b'C does not say what is in a %: it is only behind a pointer', t.said())))
            return
        if not t.isRecord():
            if t.kind == 10:
                self.sound_2(Field_(t, 'of').v[0], at, True)
                for i in range(1, len_vec_(Field_(t, 'of'))):
                    if Field_(t, 'of').v[i].kind == 17:
                        raise Thrown_(Err.make_2(at.error(b'nothing is a Never')))
                    self.sound_2(Field_(t, 'of').v[i], at, False)
                return
            inner = t.kind == 6
            for of in (Field_(t, 'of').v or ()):
                if of.kind == 17:
                    raise Thrown_(Err.make_2(at.error(b'nothing is a Never')))
                self.sound_2(of, at, inner)
            return
        around = Box_(None)
        swap_box_(around, Field_(self, 'within'))
        if not behind:
            extend_vec_(Field_(self, 'within'), vec_all_(around))
        if self.record(t.name).foreign and not t.isSlice() and len_vec_(Field_(t, 'of')) != 0:
            saved = Box_(None)
            swap_box_(saved, Field_(self, 'within'))
            for of in (Field_(t, 'of').v or ()):
                if of.kind == 17:
                    raise Thrown_(Err.make_2(at.error(b'nothing is a Never')))
                self.sound_2(of, at, False)
            swap_box_(saved, Field_(self, 'within'))
        push_vec_(Field_(self, 'within'), t)
        fields = self.fieldsOf(t)
        for of in (Field_(fields, 'types').v or ()):
            if of.kind == 17:
                raise Thrown_(Err.make_2(at.error(b'nothing is a Never')))
            self.sound(of, at)
        swap_box_(around, Field_(self, 'within'))

    def layout(self, t):
        if not t.kind == 4:
            return None
        return self.record(t.name).layout

    def ensureResolved(self, x, at):
        self.ensure(x)
        if not x.state == 3:
            raise Thrown_(Err.make_2(at.error_2(b'% calls itself: say its return type, -> T', x.fn_.name)))

    def ensure(self, x):
        if not x.state == 0:
            return
        x.state = 1
        try:
            w = self.runBody(x)
        except Thrown_ as _err_124:
            e = _err_124.why.copy()
            x.state = 0
            raise Thrown_(x.blamed(e.copy()))
        if (waiting := w) is None:
            x.state = 3
            return
        if x.fn_.inferred and self.patchFrame(waiting):
            x.state = 2
            x.waiting = waiting
            push_vec_(Field_(self, 'waiting'), waiting)
        else:
            try:
                waiting.finishOne()
            except Thrown_ as _err_125:
                e = _err_125.why.copy()
                x.state = 0
                raise Thrown_(x.blamed(e.copy()))
        self.drainWaiting()
        self.patchCalls()

    def runBody(self, x):
        f = x.fn_
        k = Checker(p=self, of=x, letters=x.letters)
        want = None
        if not f.inferred:
            want = x.result
        first = frameOf(f.name, want, f.throws_ or f.autoThrows)
        first.named = True
        first.inUnsafe = f.unsafe_
        first.autoThrows = f.autoThrows
        push_vec_(Field_(k, 'frames'), first)
        scope = Scope()
        push_vec_(Field_(k, 'scopes'), scope)
        if (of := f.of) is None:
            return None
        if (body := of.body) is None:
            return None
        constructs = f.name == b'construct'
        for i in range(len_vec_(Field_(x, 'params'))):
            if (name := Field_(f, 'names').v[i]) is not None:
                t = Field_(x, 'params').v[i]
                self.sound(t, name)
                var_ = k.declared(name, t)
                var_.param = True
                var_.fixed = constructs and i == 0
        if constructs:
            k.wholeOf(Field_(x, 'params').v[0].to(), body)
        if not f.inferred:
            self.sound(x.result, f.at)
        extend_vec_(Field_(x, 'vars_'), vec_all_(Field_(scope, 'of')))
        leaves = k.block_(body, Field_(x, 'body'))
        return Waiting(x=x, k=k, first=first, leaves=leaves, cur=None)

    def lacks(self, t):
        if t.kind == 17:
            return b'Never has none'
        if t.kind == 6 or t.kind == 10:
            return filled_2(b'% is one', t.said())
        if t.kind == 8 or t.kind == 9:
            for x in (Field_(t, 'of').v or ()):
                if (why := self.lacks(x)) is not None:
                    return why
        if not t.isRecord():
            return None
        _got_126 = get_double_(Field_(self, 'zeros'), t)
        if _got_126 is not None:
            known_ = _got_126[0]
            return known_
        put_map_(Field_(self, 'zeros'), t, None)
        rec = self.record(t.name)
        if rec.nozero:
            why = filled_5(b'% is @nozero', [t.name])
            put_map_(Field_(self, 'zeros'), t, why)
            return why
        if rec.foreign and not rec.zero:
            why = filled_5(b'% is not @zero', [t.name])
            put_map_(Field_(self, 'zeros'), t, why)
            return why
        fields = self.fieldsOf(t)
        count = min(len_vec_(Field_(fields, 'names')), 1) if t.kind == 5 else len_vec_(Field_(fields, 'names'))
        for i in range(count):
            of = Field_(fields, 'types').v[i]
            if (why := self.lacks(of)) is not None:
                all_ = why if of.isRecord() else filled_5(b'%.% is %', [t.name, Field_(fields, 'names').v[i], of.said()])
                put_map_(Field_(self, 'zeros'), t, all_)
                return all_
        return None

    def patchFrame(self, w):
        still = False
        for r in (Field_(w.first, 'returns').v or ()):
            if (v := r.value) is not None:
                if (of := v.pendingOf()) is not None:
                    if of.state == 3:
                        v.patchPending(of.result)
                        self.sound(of.result, v.at)
                    else:
                        still = True
        for tl in (Field_(w.first, 'tails').v or ()):
            if (of := tl.value.pendingOf()) is not None:
                if of.state == 3:
                    tl.value.patchPending(of.result)
                    self.sound(of.result, tl.value.at)
                else:
                    still = True
        return still

    def drainWaiting(self):
        if len_vec_(Field_(self, 'waiting')) == 0:
            return
        blocked = Box_(None)
        for i in range(len_vec_(Field_(self, 'waiting'))):
            w = Field_(self, 'waiting').v[i]
            is_ = False
            for r in (Field_(w.first, 'returns').v or ()):
                if (v := r.value) is not None:
                    if (of := v.pendingOf()) is not None:
                        if of.state == 1:
                            is_ = True
            for tl in (Field_(w.first, 'tails').v or ()):
                if (of := tl.value.pendingOf()) is not None:
                    if of.state == 1:
                        is_ = True
            push_vec_(blocked, is_)
        more = True
        while more:
            more = False
            for i in range(len_vec_(Field_(self, 'waiting'))):
                if not blocked.v[i]:
                    w = Field_(self, 'waiting').v[i]
                    for r in (Field_(w.first, 'returns').v or ()):
                        if (v := r.value) is not None:
                            if (of := v.pendingOf()) is not None:
                                if of.state == 2:
                                    for j in range(len_vec_(Field_(self, 'waiting'))):
                                        if Field_(self, 'waiting').v[j].x is of and blocked.v[j]:
                                            blocked.v[i] = True
                                            more = True
                    for tl in (Field_(w.first, 'tails').v or ()):
                        if (of := tl.value.pendingOf()) is not None:
                            if of.state == 2:
                                for j in range(len_vec_(Field_(self, 'waiting'))):
                                    if Field_(self, 'waiting').v[j].x is of and blocked.v[j]:
                                        blocked.v[i] = True
                                        more = True
        ready = Box_(None)
        kept = Box_(None)
        for i in range(len_vec_(Field_(self, 'waiting'))):
            if blocked.v[i]:
                push_vec_(kept, Field_(self, 'waiting').v[i])
            else:
                push_vec_(ready, Field_(self, 'waiting').v[i])
        if len_vec_(ready) == 0:
            return
        self.waiting = kept.v
        self.resolveReady(vec_all_(ready))

    def resolveReady(self, ready):
        for w in ready:
            _u_127 = self.patchFrame(w)
        propagateReady(ready)
        seeded = False
        for w in ready:
            if w.cur is None:
                if not same_1(w.first.bare, None) or not w.leaves and not w.x.fn_.yields:
                    w.cur = nothing()
                    seeded = True
        if seeded:
            propagateReady(ready)
        for w in ready:
            if (t := w.cur) is None:
                raise Thrown_(w.x.blamed(Err.make_2(w.x.fn_.at.error_2(b'% calls itself: say its return type, -> T', w.x.fn_.name))))
            if t.kind == 13:
                raise Thrown_(w.x.blamed(Err.make_2(w.x.fn_.at.error(b'which type is null of here? Say it: -> ?T'))))
            if t.kind == 12:
                w.cur = int_(2)
        for w in ready:
            if (t := w.cur) is None:
                fatal(b'shiton: ready type')
            w.x.result = t
            w.x.state = 3
            w.x.waiting = None
            if len_vec_(Field_(w.x.fn_, 'letters')) == 0:
                w.x.fn_.result = t
        for w in ready:
            _u_128 = self.patchFrame(w)
            try:
                w.finishOne()
            except Thrown_ as _err_129:
                e = _err_129.why.copy()
                raise Thrown_(w.x.blamed(e.copy()))

    def patchCalls(self):
        if len_vec_(Field_(self, 'pending')) == 0:
            return
        kept = Box_(None)
        for call in (Field_(self, 'pending').v or ()):
            if call.target.state == 3:
                call.value.patchPending(call.target.result)
                self.sound(call.target.result, call.value.at)
            else:
                push_vec_(kept, call.copy())
        self.pending = kept.v

    def thrownType(self):
        if (f := self.hookFn(92)) is not None:
            if len_vec_(Field_(f, 'params')) != 0:
                return Field_(f, 'params').v[0]
        return int_(2)

    def hookFn(self, id_):
        return get_map_(Field_(self, 'intFn'), id_)

    def instance(self, f, letters, at):
        own = Letters()
        for name in (Field_(f, 'letters').v or ()):
            own.indexPut(name, letters.indexGet(name))
        for x in (Field_(f, 'instances').v or ()):
            if x.letters.isSame(own):
                return x
        self.count += 1
        made = Instance(fn_=f, letters=own, result=f.result.replaced(own), throws_=f.throws_, at=at, id_=self.count)
        for t in (Field_(f, 'params').v or ()):
            push_vec_(Field_(made, 'params'), t.replaced(own))
        push_vec_(Field_(f, 'instances'), made)
        if (pr := self.probe) is not None:
            push_vec_(Field_(pr, 'instFns'), f)
        if not f.foreign:
            push_vec_(Field_(self, 'all_'), made)
            if f.isSynthMaker():
                self.fillAutoInstance(made)
        return made

    def fillAutoInstance(self, made):
        _u_130 = self
        f = made.fn_
        at = orElse(made.at, f.at)
        for i in range(len_vec_(Field_(made, 'params'))):
            if (n := Field_(f, 'names').v[i]) is not None:
                vName = n.text
            else:
                vName = filled_5(b'p_%', [num_1(i).said()])
            vr = variable(vName, Field_(made, 'params').v[i], at, 0)
            vr.param = True
            push_vec_(Field_(made, 'vars_'), vr)
        selfT = Field_(made, 'params').v[0].to()
        selfRef = Field_(made, 'vars_').v[0].kLocal().asValue(Field_(made, 'params').v[0], at)
        if f.maker == 3:
            lhs = kDeref().asValue(selfT, at).with_(selfRef)
            rhs = Field_(made, 'vars_').v[1].kLocal().asValue(Field_(made, 'params').v[1], at)
            push_vec_(Field_(made, 'body'), DoAssign(lhs, rhs).asAct(at))
        elif f.maker == 1:
            lhs = kDeref().asValue(selfT, at).with_(selfRef)
            rhs = kMake().asValue(selfT, at)
            for i in range(1, len_vec_(Field_(made, 'vars_'))):
                push_vec_(Field_(rhs, 'of'), Field_(made, 'vars_').v[i].kLocal().asValue(Field_(made, 'params').v[i], at))
            push_vec_(Field_(made, 'body'), DoAssign(lhs, rhs).asAct(at))
        made.state = 3

    def errorOf(self, says_):
        if (rec := self.hookRecord(90)) is not None:
            kind = 5 if rec.isUnion else 4
            return compound(kind, rec.name, [says_])
        return compound(5, b'Error', [says_])

    def hookRecord(self, id_):
        return get_map_(Field_(self, 'intRecord'), id_)

    def defaultCtor(self, t, at):
        if not t.isRecord():
            return None
        if (fns := get_map_(Field_(self, 'functions'), b'construct')) is None:
            return None
        for f in (Field_(fns, 'of').v or ()):
            if len_vec_(Field_(f, 'params')) == 1 and f.maker == 0 and not f.throws_ and not f.unsafe_ and not f.foreign and Field_(f, 'params').v[0].to().name == t.name:
                letters = Letters()
                if t.unified(Field_(f, 'params').v[0].to(), letters):
                    return self.instance(f, letters, at)
        return None

    def zeroed(self, t, at, what):
        if (why := self.lacks(t)) is not None:
            raise Thrown_(Err.make_2(at.error_5(b'%: there is no % of zeros, %', [what, t.said(), why])))

    def strOf(self, at):
        if (r := get_map_(Field_(self, 'intRecord'), 1)) is None:
            raise Thrown_(Err.make_2(at.error(b'a string needs @intrinsic("str")')))
        t = compound(4, r.name, [])
        if not self.strOk:
            if not r.foreign:
                fields = self.fieldsOf(t)
                while True:
                    if not len_vec_(Field_(fields, 'types')) == 1:
                        _gives_131 = False
                        break
                    famT = Field_(fields, 'types').v[0]
                    if not self.typeIntrinsic(famT) == 2 or not len_vec_(Field_(famT, 'of')) == 2:
                        _gives_131 = False
                        break
                    if not Field_(famT, 'of').v[1] is int_(4) or not Field_(famT, 'of').v[0].isRecord():
                        _gives_131 = False
                        break
                    hf = self.fieldsOf(Field_(famT, 'of').v[0])
                    _gives_131 = len_vec_(Field_(hf, 'types')) == 1 and Field_(hf, 'types').v[0] is int_(6)
                    break
                    break
                ok = _gives_131
                if not ok:
                    raise Thrown_(Err.make_2(r.at.error(b'@intrinsic("str") has one field of Fam<H, u8> with H = usize')))
            self.strOk = True
        return t

    def typeIntrinsic(self, t):
        if not t.isRecord():
            return 0
        if (rec := get_map_(Field_(self, 'records'), t.name)) is not None:
            return rec.intrinsic
        return 0

    def knownGlobal(self, g):
        if (t := g.t) is not None:
            if not same_1(g.value, None) or g.initDone or g.given is None:
                return t
        if g.open_:
            raise Thrown_(Err.make_2(g.at.error_2(b'% is given a value that is of itself', g.name)))
        g.open_ = True
        try:
            checker = self.nobody()
            if (value := None if g.given is None else g.given.copy()) is not None:
                checker.enter()
                got = checker.value_3(value, g.t)
                if same_1(g.t, None) and (got.t.kind == 14 or not g.fixed and got.t.kind == 12 or not same_1(got.is_.get('vUntyped'), None)):
                    got = checker.concrete(got)
                t = orElse(g.t, got.t)
                v = checker.given(got, t, value.at)
                checker.leave()
                g.t = t
                if v.isConstant():
                    g.value = v
                else:
                    if g.fixed:
                        raise Thrown_(Err.make_2(value.at.error(b"a global's value is one the compiler knows")))
                    if not g.intrinsic == 0:
                        raise Thrown_(Err.make_2(value.at.error(b"a global's value is one the compiler knows")))
                    g.value = None
                    g.initDone = True
                    loc = g.kGlobal().asValue(t, g.at)
                    loc.place = True
                    loc.changes = True
                    push_vec_(Field_(self, 'initActs'), DoAssign(loc, v).asAct(g.at))
                    extend_vec_(Field_(self, 'initVars'), vec_all_(Field_(Field_(checker, 'frames').v[0], 'vars_')))
            t = orElse(g.t, nothing())
            if t.kind == 13 or t.kind == 14 or t.kind == 15:
                raise Thrown_(Err.make_2(g.at.error_5(b'which type is % of? Say it, % = T(...)', [g.name, g.name])))
            if not (g.fixed and t.kind == 12):
                self.sound(t, g.at)
            g.open_ = False
            return t
        finally:
            g.open_ = False

    def beginProbe(self):
        pr = Probe(prev=self.probe, allLen=len_vec_(Field_(self, 'all_')), count=self.count)
        extend_vec_(Field_(pr, 'waiting'), vec_all_(Field_(self, 'waiting')))
        extend_vec_(Field_(pr, 'pending'), [_x.copy() for _x in vec_all_(Field_(self, 'pending'))])
        extend_vec_(Field_(pr, 'within'), vec_all_(Field_(self, 'within')))
        self.probe = pr
        return pr

    def endProbe(self, pr):
        i = len_vec_(Field_(pr, 'instFns'))
        while i != 0:
            i -= 1
            _u_132 = pop_vec_(Field_(Field_(pr, 'instFns').v[i], 'instances'))
        for key in (Field_(pr, 'globalKeys').v or ()):
            _u_133 = remove_map_(Field_(self, 'globals_'), key)
        for t in (Field_(pr, 'closureKeys').v or ()):
            _u_134 = remove_map_(Field_(self, 'closures'), t)
        cut_vec_(Field_(self, 'all_'), pr.allLen)
        clear_vec_(Field_(self, 'waiting'))
        extend_vec_(Field_(self, 'waiting'), vec_all_(Field_(pr, 'waiting')))
        clear_vec_(Field_(self, 'pending'))
        extend_vec_(Field_(self, 'pending'), [_x.copy() for _x in vec_all_(Field_(pr, 'pending'))])
        clear_vec_(Field_(self, 'within'))
        extend_vec_(Field_(self, 'within'), vec_all_(Field_(pr, 'within')))
        self.count = pr.count
        self.probe = pr.prev

    def isOpaque(self, t):
        if (layout := self.layout(t)) is not None:
            return layout.opaque
        return False

    def function(self, at, of):
        name = at.text
        if self.isThere(name) or isOfLanguage(name):
            raise Thrown_(Err.make_2(at.error_2(b'% is there already', name)))
        head = of.head
        letters = asLetters(Field_(of, 'types'))
        auto = Box_(None)
        extend_vec_(auto, vec_all_(Field_(of, 'types')))
        f = Fn(name=name, at=at, of=of, result=nothing(), throws_=head.throws_, autoThrows=of.said.autoThrows, maker=4 if of.said.auto_ else 0, foreign=of.foreign, unsafe_=of.said.unsafe_, inferred=same_2(None if head.result is None else head.result.copy(), None) and not of.foreign)
        for param in (Field_(head, 'params').v or ()):
            push_vec_(Field_(f, 'names'), param.name)
            if (shape := None if param.of is None else param.of.copy()) is not None:
                push_vec_(Field_(f, 'params'), self.typeOf_5(shape, letters, auto))
        if (shape := None if head.result is None else head.result.copy()) is not None:
            f.result = self.typeOf_5(shape, letters, auto)
        extend_vec_(Field_(f, 'letters'), vec_all_(auto))
        if (body := of.body) is not None:
            gives = body.yielding()
        else:
            gives = None
        f.yields = not same_1(gives, None)
        if f.foreign:
            if (id_ := of.said.intrinsic) is None:
                fatal(b'shiton: intrinsic fn without id')
            f.intrinsic = self.checkCompilerFn(f, id_)
        elif (hook := of.said.intrinsic) is not None:
            f.intrinsic = self.registerHookFn(f, hook)
        if of.said.entry:
            if not same_1(self.entry, None):
                raise Thrown_(Err.make_2(at.error(b'@entry is already defined')))
            while True:
                if (r := get_map_(Field_(self, 'intRecord'), 1)) is not None:
                    if has_map_(Field_(self, 'intRecord'), 3):
                        _gives_135 = compound(4, r.name, []).slice_(False)
                        break
                    _gives_135 = nothing()
                    break
                else:
                    _gives_135 = nothing()
                    break
                break
            strArg = _gives_135
            if len_vec_(Field_(f, 'letters')) > 0 or not len_vec_(Field_(f, 'params')) == 1 or not Field_(f, 'params').v[0] is strArg or not f.inferred and not f.result is int_(2) or f.throws_ or f.yields:
                raise Thrown_(Err.make_2(at.error(b'@entry is fn(args: []Str) -> i32')))
            self.entry = f
        if (yields := gives) is not None:
            if not f.inferred:
                if f.result is nothing() or f.result is basic(17):
                    raise Thrown_(Err.make_2(yields.error_5(b'% says what it yields: fn %(...) -> T', [name, name])))
        if name == b'construct':
            while True:
                if len_vec_(Field_(f, 'params')) != 0:
                    if Field_(f, 'params').v[0].kind == 6:
                        to_ = Field_(f, 'params').v[0]
                        _gives_136 = to_.changes and to_.to().isRecord() and f.result is nothing() and same_1(gives, None)
                        break
                _gives_136 = False
                break
                break
            right = _gives_136
            if not right:
                raise Thrown_(Err.make_2(at.error_9([b'construct makes what is behind its first parameter: fn ', b'construct(x: *mut T, ...), and gives nothing'])))
        for each in (Field_(f, 'names').v or ()):
            if (param := each) is not None:
                param.isLocalName()
        all_ = orElse(get_map_(Field_(self, 'functions'), name), Fns())
        for other in (Field_(all_, 'of').v or ()):
            if self.takesAll(f, other) and self.takesAll(other, f):
                raise Thrown_(Err.make_2(at.error_5(b'% is there already, at %:%', [f.said(), other.at.path, num_1(other.at.line).said()])))
        push_vec_(Field_(all_, 'of'), f)
        put_map_(Field_(self, 'functions'), name, all_)

    def checkCompilerFn(self, f, id_):
        got, targets = lookupCompilerFn(id_)
        if got == 0 or targets & targetBit() == 0:
            raise Thrown_(Err.make_2(f.at.error_2(b'the compiler makes no @intrinsic("%")', id_)))
        if not self.compilerFnFits(f, got):
            raise Thrown_(Err.make_2(f.at.error_5(b'@intrinsic("%") does not match %', [id_, f.said()])))
        return got

    def compilerFnFits(self, f, got):
        n = len_vec_(Field_(f, 'params'))
        res = f.result
        u = int_(6)
        b = boolean()
        v = nothing()
        if f.throws_ and not got == 36 and not got == 62:
            return False
        if got == 10:
            return n == 2 and Field_(f, 'params').v[0].isPtrTo(True) and Field_(f, 'params').v[1] is Field_(f, 'params').v[0] and Field_(f, 'params').v[0].to().kind == 11 and res is v
        if got == 11:
            return n == 2 and Field_(f, 'params').v[0].isSlice() and Field_(f, 'params').v[0].sliceMut() and Field_(f, 'params').v[1].isSlice() and not Field_(f, 'params').v[1].sliceMut() and Field_(f, 'params').v[0].to() is Field_(f, 'params').v[1].to() and res is v
        if got == 12:
            return n == 3 and Field_(f, 'params').v[0].isPtrTo(True) and Field_(f, 'params').v[0].to() is int_(4) and Field_(f, 'params').v[1] is int_(2) and Field_(f, 'params').v[2] is u and res is v
        if got == 13:
            return n == 3 and Field_(f, 'params').v[0].isPtrTo(True) and Field_(f, 'params').v[0].to() is int_(4) and Field_(f, 'params').v[1].kind == 7 and Field_(f, 'params').v[1].to().kind == 6 and not Field_(f, 'params').v[1].to().changes and Field_(f, 'params').v[1].to().to() is int_(4) and Field_(f, 'params').v[2] is u and res is v
        if got == 14:
            return n == 2 and Field_(f, 'params').v[0].kind == 6 and Field_(f, 'params').v[0].to().kind == 11 and Field_(f, 'params').v[1] is u and res is Field_(f, 'params').v[0]
        if got == 15:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 2, False) and res.kind == 7 and res.to().kind == 6 and res.to().changes == Field_(f, 'params').v[0].changes and res.to().to() is Field_(Field_(f, 'params').v[0].to(), 'of').v[0]
        if got == 16:
            return n == 3 and self.isPtrToInt(Field_(f, 'params').v[0], 2, False) and Field_(f, 'params').v[1].kind == 6 and Field_(f, 'params').v[1].changes == Field_(f, 'params').v[0].changes and Field_(f, 'params').v[1].to() is Field_(Field_(f, 'params').v[0].to(), 'of').v[0] and Field_(f, 'params').v[2] is u and res.isSlice() and res.sliceMut() == Field_(f, 'params').v[0].changes and res.to() is Field_(Field_(f, 'params').v[0].to(), 'of').v[1]
        if got == 17:
            return n == 3 and self.isPtrToInt(Field_(f, 'params').v[0], 2, True) and Field_(f, 'params').v[1] is u and Field_(f, 'params').v[2] is u and res is v
        if got == 18:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 1, True) and Field_(f, 'params').v[1].isByteSlice(False) and not Field_(f, 'params').v[1].sliceMut() and res is v
        if got == 19:
            return n == 1 and self.isTypeInt(Field_(f, 'params').v[0], 1) and res is u
        if got == 20:
            return n == 1 and self.isTypeInt(Field_(f, 'params').v[0], 1) and res.isByteSlice(False) and not res.sliceMut()
        if got == 21:
            return n == 2 and self.isTypeInt(Field_(f, 'params').v[0], 1) and (self.isTypeInt(Field_(f, 'params').v[1], 1) or Field_(f, 'params').v[1].isByteSlice(False) and not Field_(f, 'params').v[1].sliceMut()) and res is b
        if got == 22:
            return n == 1 and self.isTypeInt(Field_(f, 'params').v[0], 1) and res is u
        if got == 23:
            if not (n == 3 and Field_(f, 'params').v[0].isPtrTo(True) and res is v):
                return False
            st = Field_(f, 'params').v[0].to()
            return st.isSlice() and Field_(f, 'params').v[1] is st.to().pointer(st.sliceMut()).maybe() and Field_(f, 'params').v[2] is u
        if got == 24:
            return n == 1 and Field_(f, 'params').v[0].isSlice() and res is u
        if got == 25:
            return n == 1 and Field_(f, 'params').v[0].isSlice() and res is Field_(f, 'params').v[0].to().pointer(Field_(f, 'params').v[0].sliceMut()).maybe()
        if got == 26:
            return n == 3 and Field_(f, 'params').v[0].isSlice() and Field_(f, 'params').v[1] is u and Field_(f, 'params').v[2] is u and res is Field_(f, 'params').v[0]
        if got == 27:
            return n == 2 and Field_(f, 'params').v[0].isSlice() and Field_(f, 'params').v[1] is u and res is Field_(f, 'params').v[0]
        if got == 28:
            return n == 1 and Field_(f, 'params').v[0].isSlice() and res is Field_(f, 'params').v[0]
        if got == 29:
            return n == 1 and Field_(f, 'params').v[0].isSlice() and not Field_(f, 'params').v[0].sliceMut() and res is Field_(f, 'params').v[0].to().iterOf_2()
        if got == 30:
            return n == 2 and Field_(f, 'params').v[0].isImmutBytes() and Field_(f, 'params').v[1].isImmutBytes() and res is b
        if got == 31:
            return n == 2 and Field_(f, 'params').v[0].isImmutBytes() and self.isTypeInt(Field_(f, 'params').v[1], 1) and res is b
        if got == 32:
            return n == 2 and Field_(f, 'params').v[0].isImmutBytes() and Field_(f, 'params').v[1].isImmutBytes() and res is b
        if got == 33:
            return n == 2 and Field_(f, 'params').v[0].isImmutBytes() and Field_(f, 'params').v[1] is int_(4) and res is b
        if got == 34:
            return n == 1 and Field_(f, 'params').v[0].isImmutBytes() and res is u
        if got == 35:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and Field_(f, 'params').v[1].isSlice() and not Field_(f, 'params').v[1].sliceMut() and Field_(f, 'params').v[1].to() is Field_(f, 'params').v[0].to().to() and res is v
        if got == 36:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and Field_(f, 'params').v[1] is Field_(f, 'params').v[0].to().to().iterOf(f.throws_) and res is v
        if got == 37 or got == 38:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 5, False) and res is u
        if got == 39:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 5, False) and res.isSlice() and res.sliceMut() == Field_(f, 'params').v[0].changes and res.to() is Field_(f, 'params').v[0].to().to()
        if got == 40:
            return n == 3 and self.isPtrToInt(Field_(f, 'params').v[0], 5, False) and Field_(f, 'params').v[1] is u and Field_(f, 'params').v[2] is u and res.isSlice() and res.sliceMut() == Field_(f, 'params').v[0].changes and res.to() is Field_(f, 'params').v[0].to().to()
        if got == 41:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, False) and Field_(f, 'params').v[1] is u and res.kind == 6 and res.changes == Field_(f, 'params').v[0].changes and res.to() is Field_(f, 'params').v[0].to().to()
        if got == 42:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and Field_(f, 'params').v[1] is Field_(f, 'params').v[0].to().to() and res is v
        if got == 43:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and res is Field_(f, 'params').v[0].to().to().maybe()
        if got == 44:
            if not (n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and res is v):
                return False
            elem = Field_(f, 'params').v[0].to().to()
            return Field_(f, 'params').v[1].isSlice() and not Field_(f, 'params').v[1].sliceMut() and Field_(f, 'params').v[1].to() is elem or elem is int_(4) and self.isTypeInt(Field_(f, 'params').v[1], 1)
        if got == 45 or got == 46:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and Field_(f, 'params').v[1] is u and res is v
        if got == 47:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and res is v
        if got == 48:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and res is Field_(f, 'params').v[0].to().to().pointer(True)
        if got == 49:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and Field_(f, 'params').v[0].to().to() is int_(4) and Field_(f, 'params').v[1] is u and res is int_(4).slice_(True)
        if got == 50:
            return n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and Field_(f, 'params').v[0].to().to() is int_(4) and Field_(f, 'params').v[1] is u and res is v
        if got == 51:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 5, False) and res is Field_(f, 'params').v[0].to().to().iterOf_2()
        if got == 52:
            if not (n == 2 and self.isPtrToInt(Field_(f, 'params').v[0], 5, True) and res is v):
                return False
            elem = Field_(f, 'params').v[0].to().to()
            return Field_(f, 'params').v[1] is b.function([elem.pointer(False)], False)
        if got == 59:
            return n == 1 and self.isMapPtr(Field_(f, 'params').v[0], True) and res is v
        if got == 53:
            return n == 1 and self.isMapPtr(Field_(f, 'params').v[0], False) and res is u
        if got == 54:
            return n == 2 and self.isMapPtr(Field_(f, 'params').v[0], False) and res is b
        if got == 55:
            return n == 2 and self.isMapPtr(Field_(f, 'params').v[0], False) and res is Field_(Field_(f, 'params').v[0].to(), 'of').v[1].maybe()
        if got == 56:
            return n == 2 and self.isMapPtr(Field_(f, 'params').v[0], False) and res is Field_(Field_(f, 'params').v[0].to(), 'of').v[1].pointer(Field_(f, 'params').v[0].changes).maybe()
        if got == 57:
            return n == 3 and self.isMapPtr(Field_(f, 'params').v[0], True) and Field_(f, 'params').v[1] is Field_(Field_(f, 'params').v[0].to(), 'of').v[0] and Field_(f, 'params').v[2] is Field_(Field_(f, 'params').v[0].to(), 'of').v[1] and res is v
        if got == 58:
            return n == 2 and self.isMapPtr(Field_(f, 'params').v[0], True) and res is b
        if got == 60:
            if not (n == 1 and self.isMapPtr(Field_(f, 'params').v[0], False)):
                return False
            mt = Field_(f, 'params').v[0].to()
            return res is compound(9, b'', [Field_(mt, 'of').v[0], Field_(mt, 'of').v[1]]).iterOf_2()
        if got == 67:
            return n == 1 and self.isSetPtr(Field_(f, 'params').v[0], True) and res is v
        if got == 61:
            return n == 2 and self.isSetPtr(Field_(f, 'params').v[0], True) and Field_(f, 'params').v[1].isSlice() and not Field_(f, 'params').v[1].sliceMut() and Field_(f, 'params').v[1].to() is Field_(f, 'params').v[0].to().to() and res is v
        if got == 62:
            return n == 2 and self.isSetPtr(Field_(f, 'params').v[0], True) and Field_(f, 'params').v[1] is Field_(f, 'params').v[0].to().to().iterOf(f.throws_) and res is v
        if got == 63:
            return n == 1 and self.isSetPtr(Field_(f, 'params').v[0], False) and res is u
        if got == 64:
            return n == 2 and self.isSetPtr(Field_(f, 'params').v[0], False) and res is b
        if got == 65:
            return n == 2 and self.isSetPtr(Field_(f, 'params').v[0], True) and Field_(f, 'params').v[1] is Field_(f, 'params').v[0].to().to() and res is v
        if got == 66:
            return n == 2 and self.isSetPtr(Field_(f, 'params').v[0], True) and res is b
        if got == 68:
            return n == 1 and self.isPtrToInt(Field_(f, 'params').v[0], 8, False) and res is Field_(f, 'params').v[0].to().to().iterOf_2()
        if got == 69 or got == 70 or got == 72 or got == 73 or got == 74:
            return n == 2 and Field_(f, 'params').v[0].kind == 11 and Field_(f, 'params').v[1] is Field_(f, 'params').v[0] and res is Field_(f, 'params').v[0]
        if got == 75:
            if not n == 2 or not Field_(f, 'params').v[1] is Field_(f, 'params').v[0] or not res is boolean():
                return False
            a0 = Field_(f, 'params').v[0]
            return a0.kind == 0 or a0 is boolean() or a0.kind == 12 or a0.kind == 6 and a0.to().kind == 11 or a0.kind == 7 and a0.to().kind == 6 and a0.to().to().kind == 11
        if got == 76:
            if not n == 2 or not Field_(f, 'params').v[1] is Field_(f, 'params').v[0] or not res is int_(2):
                return False
            a0 = Field_(f, 'params').v[0]
            return a0.kind == 0 or a0.kind == 12
        if got == 71:
            return n == 1 and (Field_(f, 'params').v[0] is int_(6) or Field_(f, 'params').v[0] is int_(7)) and res is u
        if got == 77:
            return (n == 1 or n == 2 and Field_(f, 'params').v[1] is Field_(f, 'params').v[0]) and (Field_(f, 'params').v[0].kind == 11 or Field_(f, 'params').v[0] is u) and res is Field_(f, 'params').v[0].iterOf_2()
        if got == 78:
            return n == 4 and Field_(f, 'params').v[0].isImmutBytes() and Field_(f, 'params').v[1].kind == 10 and not Field_(f, 'params').v[1].throws_ and len_vec_(Field_(Field_(f, 'params').v[1], 'of')) == 4 and Field_(Field_(f, 'params').v[1], 'of').v[0] is b and Field_(Field_(f, 'params').v[1], 'of').v[1] is int_(4) and Field_(Field_(f, 'params').v[1], 'of').v[2] is b and Field_(Field_(f, 'params').v[1], 'of').v[3].isImmutBytes() and Field_(f, 'params').v[2].isPtrTo(True) and Field_(f, 'params').v[2].to() is u and Field_(f, 'params').v[3].isPtrTo(True) and Field_(f, 'params').v[3].to() is u and res.kind == 7 and self.isTypeInt(res.to(), 1)
        if got == 79:
            return n == 2 and Field_(f, 'params').v[0].isImmutBytes() and Field_(f, 'params').v[1].kind == 10 and not Field_(f, 'params').v[1].throws_ and len_vec_(Field_(Field_(f, 'params').v[1], 'of')) == 4 and Field_(Field_(f, 'params').v[1], 'of').v[0] is b and Field_(Field_(f, 'params').v[1], 'of').v[1] is int_(4) and Field_(Field_(f, 'params').v[1], 'of').v[2] is int_(4) and Field_(Field_(f, 'params').v[1], 'of').v[3].isImmutBytes() and res.kind == 7 and self.isTypeInt(res.to(), 1)
        if got == 80:
            return n == 4 and Field_(f, 'params').v[0].isSlice() and not Field_(f, 'params').v[0].sliceMut() and self.isTypeInt(Field_(f, 'params').v[0].to(), 1) and Field_(f, 'params').v[1].isImmutBytes() and self.isPtrToInt(Field_(f, 'params').v[2], 1, True) and self.isPtrToInt(Field_(f, 'params').v[3], 1, True) and res is int_(2)
        if got == 81 or got == 84:
            return n == 2 and self.isTypeInt(Field_(f, 'params').v[0], 1) and self.isPtrToInt(Field_(f, 'params').v[1], 1, True) and res is int_(2)
        if got == 82 or got == 86:
            return n == 1 and self.isTypeInt(Field_(f, 'params').v[0], 1) and res is b
        if got == 88:
            return n == 2 and self.isTypeInt(Field_(f, 'params').v[0], 1) and self.isPtrToInt(Field_(f, 'params').v[1], 1, True) and res is b
        if got == 87:
            return n == 2 and self.isTypeInt(Field_(f, 'params').v[0], 1) and self.isPtrToInt(Field_(f, 'params').v[1], 5, True) and self.isTypeInt(Field_(Field_(f, 'params').v[1].to(), 'of').v[0], 1) and res is int_(2)
        if got == 83 or got == 85:
            return n == 1 and self.isTypeInt(Field_(f, 'params').v[0], 1) and res is int_(2)
        return False

    def isPtrToInt(self, t, want, mutOnly):
        return t.isPtrTo(mutOnly) and self.typeIntrinsic(t.to()) == want

    def isTypeInt(self, t, want):
        return self.typeIntrinsic(t) == want

    def isMapPtr(self, t, mutOnly):
        return t.isPtrTo(mutOnly) and (self.typeIntrinsic(t.to()) == 7 or self.typeIntrinsic(t.to()) == 6)

    def isSetPtr(self, t, mutOnly):
        return t.isPtrTo(mutOnly) and (self.typeIntrinsic(t.to()) == 8 or self.typeIntrinsic(t.to()) == 9)

    def registerHookFn(self, f, id_):
        got = lookupHookFn(id_)
        if got == 0:
            raise Thrown_(Err.make_2(f.at.error_2(b'no function intrinsic "%"', id_)))
        if not self.hookFnFits(f, got):
            raise Thrown_(Err.make_2(f.at.error_5(b'@intrinsic("%") does not match %', [id_, f.said()])))
        if has_map_(Field_(self, 'intFn'), got):
            raise Thrown_(Err.make_2(f.at.error_2(b'@intrinsic("%") is already defined', id_)))
        if f.inferred:
            f.inferred = False
        put_map_(Field_(self, 'intFn'), got, f)
        return got

    def hookFnFits(self, f, got):
        if f.throws_ or f.yields:
            return False
        n = len_vec_(Field_(f, 'params'))
        res = f.result
        u = int_(6)
        v = nothing()
        if got == 91:
            return len_vec_(Field_(f, 'letters')) == 1 and n == 1 and Field_(f, 'params').v[0].kind == 11 and self.isTypeInt(res, 90) and Field_(res, 'of').v[0] is Field_(f, 'params').v[0]
        if got == 92:
            return len_vec_(Field_(f, 'letters')) == 1 and n == 1 and not Field_(f, 'params').v[0] is nothing() and not Field_(f, 'params').v[0].kind == 11 and self.isTypeInt(res, 90) and Field_(res, 'of').v[0].kind == 11
        if not len_vec_(Field_(f, 'letters')) == 0:
            return False
        if got == 93 or got == 94 or got == 95:
            return n == 0 and res is basic(17)
        if got == 96:
            return n == 2 and Field_(f, 'params').v[0] is u and Field_(f, 'params').v[1] is u and res is basic(17)
        if got == 97:
            return n == 3 and Field_(f, 'params').v[0] is u and Field_(f, 'params').v[1] is u and Field_(f, 'params').v[2] is u and res is v
        if got == 98:
            return n == 2 and Field_(f, 'params').v[0] is int_(7) and Field_(f, 'params').v[1] is int_(7) and res is int_(7)
        if got == 99:
            return n == 2 and Field_(f, 'params').v[0] is int_(3) and Field_(f, 'params').v[1] is int_(3) and res is int_(3)
        if got == 101 or got == 102:
            return n == 2 and Field_(f, 'params').v[0] is u and Field_(f, 'params').v[1] is int_(4).pointer(False).maybe() and res.isPtrTo(True)
        if got == 103:
            return n == 1 and Field_(f, 'params').v[0] is u and res is v
        if got == 104:
            return n == 1 and Field_(f, 'params').v[0].isPtrTo(False) and res is int_(4).pointer(True)
        if got == 105:
            return n == 2 and Field_(f, 'params').v[0] is int_(4).pointer(False) and Field_(f, 'params').v[1] is u and res is v
        if got == 106:
            return n == 6 and Field_(f, 'params').v[0].kind == 7 and Field_(f, 'params').v[0].to().isPtrTo(True) and Field_(f, 'params').v[1] is u and Field_(f, 'params').v[2] is u and Field_(f, 'params').v[3] is u and Field_(f, 'params').v[4] is u and Field_(f, 'params').v[5] is int_(4).pointer(False).maybe() and res is Field_(f, 'params').v[0]
        if got == 107:
            return n == 0 and res.isSlice() and not res.sliceMut() and self.isTypeInt(res.to(), 1)
        if got == 108:
            return n == 1 and Field_(f, 'params').v[0] is int_(2) and res is v
        return False

    def apart(self):
        for name, record in map_items_(Field_(self, 'records')):
            for i in range(len_vec_(Field_(record, 'fields'))):
                part = Field_(record, 'fields').v[i].name
                fns = orElse(get_map_(Field_(self, 'functions'), part.text), Fns())
                for f in (Field_(fns, 'of').v or ()):
                    if len_vec_(Field_(f, 'params')) != 0:
                        to_ = Field_(f, 'params').v[0].behind()
                        if to_.isRecord() and to_.name == name:
                            raise Thrown_(Err.make_2(f.at.error_5(b'% is a field of %: x.% would be two things', [part.text, name, part.text])))

    def synthesizeErr(self, items):
        found = Box_(None)
        for item in (items.v or ()):
            if not same_1(item.is_.get('struct_'), None):
                rec = self.record(item.at.text)
                if (ename := rec.errorName) is not None:
                    eat = orElse(rec.errorAt, rec.at)
                    if not len_vec_(Field_(rec, 'types')) == 0:
                        raise Thrown_(Err.make_2(eat.error(b'@error is not of a generic type')))
                    if rec.intrinsic == 89:
                        raise Thrown_(Err.make_2(eat.error(b'@error is not of @intrinsic("err")')))
                    eat.atNamed(ename).isNamed()
                    kind_ = 5 if rec.isUnion else 4
                    srcT = compound(kind_, rec.name, [])
                    boxed = not rec.intrinsic == 1
                    fieldT = srcT.pointer(False) if boxed else srcT
                    push_vec_(found, ErrorVariant(ename, eat, srcT, fieldT, boxed))
            elif not same_1(item.is_.get('alias'), None):
                if (alias := get_map_(Field_(self, 'aliases'), item.at.text)) is None:
                    fatal(b'shiton: missing alias')
                if (ename := alias.errorName) is not None:
                    eat = orElse(alias.errorAt, alias.at)
                    if not len_vec_(Field_(alias, 'types')) == 0:
                        raise Thrown_(Err.make_2(eat.error(b'@error is not of a generic type')))
                    eat.atNamed(ename).isNamed()
                    none = Box_(None)
                    srcT = self.aliased(alias, vec_all_(none), eat)
                    if srcT is nothing() or srcT.kind == 17:
                        raise Thrown_(Err.make_2(eat.error_2(b'@error is not of %', srcT.said())))
                    if (errRec := self.hookRecord(89)) is not None:
                        if srcT.kind == 5 and srcT.name == errRec.name:
                            raise Thrown_(Err.make_2(eat.error(b'@error is not of @intrinsic("err")')))
                    boxed = srcT.isRecord() and not self.typeIntrinsic(srcT) == 1
                    fieldT = srcT.pointer(False) if boxed else srcT
                    push_vec_(found, ErrorVariant(ename, eat, srcT, fieldT, boxed))
        if (errRec := self.hookRecord(89)) is None:
            if len_vec_(found) != 0:
                raise Thrown_(Err.make_2(found.v[0].at.error(b'@error requires @intrinsic("err") union Err')))
            return
        if len_vec_(found) == 0:
            raise Thrown_(Err.make_2(errRec.at.error(b'@intrinsic("err") has no @error types in the program')))
        for i in range(len_vec_(found)):
            for j in range(i):
                if found.v[i].name == found.v[j].name:
                    raise Thrown_(Err.make_2(found.v[i].at.error_2(b'error variant "%" is declared twice', found.v[i].name)))
                if found.v[i].srcT is found.v[j].srcT:
                    raise Thrown_(Err.make_2(found.v[i].at.error_5(b'error type % is already registered as @error("%")', [found.v[i].srcT.said(), found.v[j].name])))
                if found.v[i].boxed and found.v[j].srcT is found.v[i].fieldT or found.v[j].boxed and found.v[i].srcT is found.v[j].fieldT:
                    raise Thrown_(Err.make_2(found.v[i].at.error_5(b'error type % conflicts with @error("%")', [found.v[i].srcT.said(), found.v[j].name])))
        for i in range(1, len_vec_(found)):
            cur = found.v[i].copy()
            j = i
            while j > 0 and lessStr(cur.name, found.v[j - 1].name):
                _t_137 = found.v[j - 1].copy()
                found.v[j].set(_t_137)
                j -= 1
            _t_138 = cur.copy()
            found.v[j].set(_t_138)
        first = 0
        has0 = False
        for i in range(len_vec_(found)):
            if not has0:
                if same_1(self.lacks(found.v[i].fieldT), None):
                    first = i
                    has0 = True
        if has0 and not first == 0:
            lead = found.v[first].copy()
            j = first
            while j > 0:
                _t_139 = found.v[j - 1].copy()
                found.v[j].set(_t_139)
                j -= 1
            _t_140 = lead.copy()
            found.v[0].set(_t_140)
        self.errVariants = found.v
        for v in (Field_(self, 'errVariants').v or ()):
            push_vec_(Field_(errRec, 'fields'), Column(v.at.atNamed(v.name), None, v.fieldT))
        self.emitErrFns(errRec)

    def emitErrFns(self, errRec):
        fnames = Box_(None)
        fats = Box_(None)
        for v in (Field_(self, 'errVariants').v or ()):
            push_vec_(fnames, v.name)
            push_vec_(fats, v.at)
            f1 = errConstructFn(errRec.name, v.name, v.srcT, v.boxed, v.at)
            self.function(v.at.atNamed(b'construct'), f1)
            if v.boxed:
                f2 = errConstructFn(errRec.name, v.name, v.fieldT, False, v.at)
                self.function(v.at.atNamed(b'construct'), f2)
        none = Box_(None)
        visitItem = emitUnionVisit(errRec.name, vec_all_(none), vec_all_(fnames), vec_all_(fats), errRec.at, errRec.at)
        if (vf := visitItem.is_.get('function')) is not None:
            self.function(visitItem.at, vf)

    def checkZeroConstructs(self):
        if (fns := get_map_(Field_(self, 'functions'), b'construct')) is None:
            return
        for f in (Field_(fns, 'of').v or ()):
            if len_vec_(Field_(f, 'params')) == 1 and f.maker == 0:
                selfT = Field_(f, 'params').v[0].to()
                seen = Box_(None)
                if not self.mayLack(selfT, seen):
                    raise Thrown_(Err.make_2(f.at.error_2(b'construct(x: *mut %) needs @nozero or a non-zeroable field', selfT.said())))

    def mayLack(self, t, seen):
        if t.kind == 11 or t.kind == 17 or t.kind == 6 or t.kind == 10:
            return True
        if t.kind == 8 or t.kind == 9:
            for x in (Field_(t, 'of').v or ()):
                if self.mayLack(x, seen):
                    return True
        if not t.isRecord():
            return False
        if has_map_(seen, t):
            return False
        add_hashset_(seen, t)
        rec = self.record(t.name)
        if rec.nozero or rec.foreign and not rec.zero:
            return True
        fields = self.fieldsOf(t)
        count = min(len_vec_(Field_(fields, 'names')), 1) if t.kind == 5 else len_vec_(Field_(fields, 'names'))
        for i in range(count):
            if self.mayLack(Field_(fields, 'types').v[i], seen):
                return True
        return False

    def synthesizeConstructs(self):
        fns = self.constructFns()
        tNames = Box_(None)
        push_vec_(tNames, b'T')
        tLetters = asLetters(tNames)
        if (tType := tLetters.indexGet(b'T')) is None:
            fatal(b'shiton: missing T letter')
        zero = Fn(name=b'construct', at=nowhere(b'construct'), result=nothing(), maker=2)
        push_vec_(Field_(zero, 'letters'), b'T')
        push_vec_(Field_(zero, 'names'), None)
        push_vec_(Field_(zero, 'params'), tType.pointer(True))
        push_vec_(Field_(fns, 'of'), zero)
        for _u_141, record in map_items_(Field_(self, 'records')):
            self.addRecordConstructs(record)

    def makeInitFn(self):
        at = nowhere(b'__init_globals')
        f = Fn(name=b'__init_globals', at=at, result=nothing())
        self.count += 1
        inst = Instance(fn_=f, letters=Letters(), result=nothing(), id_=self.count, state=3)
        extend_vec_(Field_(inst, 'vars_'), vec_all_(Field_(self, 'initVars')))
        extend_vec_(Field_(inst, 'body'), [_x.copy() for _x in vec_all_(Field_(self, 'initActs'))])
        push_vec_(Field_(f, 'instances'), inst)
        push_vec_(Field_(self, 'all_'), inst)
        self.initFn = inst

    def checkAll(self):
        while self.checked < len_vec_(Field_(self, 'all_')):
            instance = Field_(self, 'all_').v[self.checked]
            if instance.state == 0:
                self.ensure(instance)
            self.checked += 1
        if len_vec_(Field_(self, 'waiting')) != 0 or len_vec_(Field_(self, 'pending')) != 0:
            fatal(b'shiton: pending left')

    def checkConst(self, body):
        k = Checker(p=self, letters=Letters())
        first = frameOf(b'const', nothing(), False)
        first.constBlock = True
        push_vec_(Field_(k, 'frames'), first)
        acts = Box_(None)
        _u_142 = k.block_(body, acts)

    def unthrown(self):
        e = Errors(p=self)
        i = 0
        more = True
        while more or i < len_vec_(Field_(self, 'all_')):
            more = False
            for gname, g in map_items_(Field_(self, 'globals_')):
                if not has_map_(Field_(e, 'globalsDone'), gname):
                    put_map_(Field_(e, 'globalsDone'), gname, True)
                    if (v := g.value) is not None:
                        g.value = e.value(v)
                        more = True
            while i < len_vec_(Field_(self, 'all_')):
                e.function(Field_(self, 'all_').v[i])
                i += 1
            self.checkAll()

    def madeAs(self, name, to_):
        if isRaised(b'go'):
            return self.asGo(name)
        if isRaised(b'python'):
            return self.asPython(name)
        raise Thrown_(Err.make_2(placeOf(to_, 0).error(b'this compiler has no such output')))

    def asGo(self, name):
        g = Go(p=self)
        words_2(Field_(g, 'words'), G.GO_WORDS)
        for line in split(G.GO_RUNTIME, 10):
            if (of := after(line, b'func c__')) is not None:
                put_map_(Field_(g, 'cs'), bytes(upTo(of, 40)), True)
            elif (of := after(line, b'type c__')) is not None:
                put_map_(Field_(g, 'cStructs'), bytes(upTo(of, 32)), True)
        initName = None
        if (init := self.initFn) is not None:
            initName = g.function(init)
        g.say(b'// ---- % ----', name)
        g.say_2(b'')
        g.say(b'func main() { run__(%) }', g.function(self.wayIn(name)))
        i = 0
        while i < len_vec_(Field_(g, 'todo')):
            of = Field_(g, 'todo').v[i].copy()
            g.say_2(b'')
            if (x := of.of) is not None:
                g.body(x, of.name)
            elif (t := of.struct_) is not None:
                g.structOf(t, of.name)
            i += 1
        if (name_ := initName) is not None:
            push_vec_(Field_(g, 'inits'), filled_5(b'\t%()', [name_]))
        def _fn_143(o):
            _u_144 = o.out_5(G.GO_RUNTIME).nl()
            for line in (Field_(g, 'lines').v or ()):
                _u_145 = o.out(line).nl()
            _u_146 = o.nl()
            for line in (Field_(g, 'globals_').v or ()):
                _u_147 = o.out(line).nl()
            if len_vec_(Field_(g, 'inits')) != 0:
                _u_148 = o.nl().out(b'func init() {').nl()
                for line in (Field_(g, 'inits').v or ()):
                    _u_149 = o.out(line).nl()
                _u_150 = o.outChar(125).nl()
        return fmtStr(_fn_143)

    def wayIn(self, name):
        if (f := self.entry) is not None:
            if len_vec_(Field_(f, 'instances')) != 0:
                return Field_(f, 'instances').v[0]
        raise Thrown_(Err.make_2(noWayIn(name)))

    def gives(self, t):
        if t.throws_:
            return self.errorOf(t.to())
        return t.to()

    def hasCustomSame(self, t):
        if (fns := get_map_(Field_(self, 'functions'), b'same')) is None:
            return False
        for f in (Field_(fns, 'of').v or ()):
            if len_vec_(Field_(f, 'params')) == 2 and not f.intrinsic == 75:
                p0 = Field_(f, 'params').v[0]
                p1 = Field_(f, 'params').v[1]
                if not p0.kind == 11 and not p1.kind == 11:
                    l = Letters()
                    if t.unified(p0, l) and t.unified(p1, l):
                        return True
                    if t.isRecord():
                        l2 = Letters()
                        if t.unified(p0.behind(), l2) and t.unified(p1.behind(), l2):
                            return True
        return False

    def asPython(self, name):
        y = Py(p=self, frame=PyFrame())
        words_2(Field_(y, 'words'), G.PY_WORDS)
        for line in split(G.PY_RUNTIME, 10):
            if (of := after(line, b'def c__')) is not None:
                put_map_(Field_(y, 'cs'), bytes(upTo(of, 40)), True)
            elif (of := after(line, b'class c__')) is not None:
                put_map_(Field_(y, 'cStructs'), bytes(upTo(of, 40)), True)
        mainInst = self.wayIn(name)
        y.reachInst(mainInst)
        if (init := self.initFn) is not None:
            y.reachInst(init)
        y.plan()
        if (mainPf := get_map_(Field_(y, 'byInst'), mainInst.id_)) is None:
            fatal(b'shiton: missing entry')
        b = Box_(None)
        o = Fmt.make_2(b)
        _u_151 = o.out_5(G.PY_RUNTIME)
        o.part([filled_5(b'# ---- % ----', [name])])
        for cls in (Field_(y, 'classList').v or ()):
            clear_vec_(Field_(y, 'lines'))
            y.emitClass(cls)
            o.part(vec_all_(Field_(y, 'lines')))
        for pf in (Field_(y, 'freeFns').v or ()):
            clear_vec_(Field_(y, 'lines'))
            y.emitFn(pf, 0)
            o.part(vec_all_(Field_(y, 'lines')))
        for g in (Field_(y, 'globalList').v or ()):
            clear_vec_(Field_(y, 'lines'))
            y.deep = 0
            y.frame = PyFrame()
            t = y.p.knownGlobal(g)
            if (v := g.value) is not None:
                val = y.given(v)
            else:
                val = y.zero(t)
            y.say_3(b'G.% = %', [y.own(g.name), val])
            extend_vec_(Field_(y, 'globals_'), vec_all_(Field_(y, 'lines')))
        o.part(vec_all_(Field_(y, 'globals_')))
        if (init := self.initFn) is not None:
            if (initPf := get_map_(Field_(y, 'byInst'), init.id_)) is None:
                fatal(b'shiton: missing init')
            o.part([filled_5(b'%()', [initPf.name])])
        o.part([b'if __name__ == "__main__":', filled_5(b'    run_(%)', [mainPf.name])])
        return bytes(buf_all_(b))


@dataclass(eq=False)
class Record(Struct_):
    name: bytes = b''
    at: object = None
    types: object = None
    fields: object = None
    foreign: bool = False
    isUnion: bool = False
    opaque: bool = False
    zero: bool = False
    nozero: bool = False
    madeAuto: bool = False
    intrinsic: int = 0
    errorName: object = None
    errorAt: object = None
    layout: object = None


@dataclass(eq=False)
class Column(Struct_):
    _vals = {'said': 0}
    name: object = None
    said: object = _field(default_factory=lambda: None)
    of: object = None


@dataclass(eq=False)
class Layout(Struct_):
    size: int = 0
    align: int = 0
    bits: object = None
    at: object = None
    wide: object = None
    overlaps: object = None
    plain: bool = False
    opaque: bool = False

    def hasOverlap(self, name):
        for x in (Field_(self, 'overlaps').v or ()):
            if x == name:
                return True
        return False

    def hasBits(self, name):
        for x in (Field_(self, 'bits').v or ()):
            if x == name:
                return True
        return False


@dataclass(eq=False)
class Aliased(Struct_):
    _vals = {'of': 0}
    name: bytes = b''
    at: object = None
    types: object = None
    of: object = _field(default_factory=lambda: Shape())
    open_: bool = False
    errorName: object = None
    errorAt: object = None


@dataclass(eq=False)
class Global_(Struct_):
    _vals = {'given': 0}
    name: bytes = b''
    at: object = None
    fixed: bool = False
    given: object = _field(default_factory=lambda: None)
    t: object = None
    value: object = None
    open_: bool = False
    initDone: bool = False
    intrinsic: int = 0
    called: object = None

    def kGlobal(self):
        return Kind('vGlobal', self)


@dataclass(eq=False)
class Value(Struct_):
    _vals = {'is_': 0, 'known': 0}
    is_: object = _field(default_factory=lambda: Kind())
    t: object = None
    at: object = None
    of: object = None
    known: object = _field(default_factory=lambda: None)
    place: bool = False
    changes: bool = False
    escapes: bool = False
    root: object = None
    throws_: bool = False

    def truth(self):
        self.some()
        if self.t is boolean():
            return self
        if self.t.isNumeric() or self.t.kind == 7:
            made = kTruth().asValue(boolean(), self.at).with_(self)
            if (n := None if self.known is None else self.known.copy()) is not None:
                made.known = num(not n.copy().isZero())
            return made
        raise Thrown_(Err.make_2(self.at.error_2(b'a condition is a bool, a number or what may be none, not %', self.t.article())))

    def some(self):
        if self.t.kind == 17:
            raise Thrown_(Err.make_2(self.at.error(b'this gives nothing')))
        return self

    def with_(self, part):
        push_vec_(Field_(self, 'of'), part)
        return self

    def received(self, of, mat):
        t = self.t
        if of.kind == 11 or t.kind == 7:
            return self
        if of.kind == 6 and not t.kind == 6:
            if self.place:
                if self.changes or not of.changes:
                    return self.address(self.at)
                return None
            if self.canMaterialize():
                mat.v = 1
                return kAddress().asValue(t.pointer(True), self.at).with_(self)
            return None
        if of.isSlice() and (t.kind == 8 or t.kind == 6):
            array_ = self.behind(self.at) if t.kind == 6 else self
            if not array_.t.kind == 8:
                return None
            if array_.place:
                if of.sliceMut() and not array_.changes:
                    return None
                _u_152 = array_.address(self.at)
                s = array_.t.to().slice_(of.sliceMut())
                return kSlice().asValue(s, self.at).with_(array_)
            if t.kind == 8 and self.canMaterialize():
                mat.v = 3 if of.sliceMut() else 2
                return kSlice().asValue(t.to().slice_(of.sliceMut()), self.at).with_(self)
            return None
        if t.kind == 6 and not of.kind == 6 and not of.kind == 7:
            return self.behind(self.at)
        return self

    def address(self, at):
        if not self.place:
            raise Thrown_(Err.make_2(at.error(b'this is nowhere: name it, and then say where it is')))
        if (bits := self.is_.get('vBits')) is not None:
            raise Thrown_(Err.make_2(at.error_2(b'% is some bits: no pointer is to them', bits)))
        made = kAddress().asValue(self.t.pointer(self.changes), at).with_(self)
        if (x := self.root) is not None:
            x.changed = True
            x.shared = True
        return made

    def canMaterialize(self):
        t = self.t
        if t.kind == 3 or t.kind == 7 or t.kind >= 11:
            return False
        return same_1(self.is_.get('vBits'), None) and same_1(self.is_.get('vVariant'), None) and same_1(self.is_.get('vUntyped'), None) and same_2(self.is_.get('vMade'), None)

    def behind(self, at):
        if self.t.kind == 7:
            raise Thrown_(Err.make_2(at.error_2(b'this is a %, which may be none: if x = ..., or an else', self.t.said())))
        if not self.t.kind == 6:
            raise Thrown_(Err.make_2(at.error_2(b'a * is of a pointer, not of a %', self.t.said())))
        made = kDeref().asValue(self.t.to(), at).with_(self)
        made.place = True
        made.changes = self.t.changes
        return made

    def as_(self, t):
        return kAs().asValue(t, self.at).with_(self)

    def copied(self):
        made = Value(is_=self.is_.copy(), t=self.t, at=self.at, known=None if self.known is None else self.known.copy(), place=self.place, changes=self.changes, escapes=self.escapes, root=self.root, throws_=self.throws_)
        extend_vec_(Field_(made, 'of'), vec_all_(Field_(self, 'of')))
        return made

    def suits(self, t):
        if not t.kind == 0:
            return False
        all_ = self.numbers()
        for n in (Field_(all_, 'of').v or ()):
            if not t.holds(n.copy()):
                return False
        if self.is_.tag == 'vBinary':
            if self.known is None:
                return Field_(self, 'of').v[0].suits(t) and Field_(self, 'of').v[1].suits(t)
        return True

    def numbers(self):
        all_ = Vec_()
        if (n := None if self.known is None else self.known.copy()) is not None:
            push_vec_(Field_(all_, 'of'), n.copy())
            return all_
        if (of := self.is_.get('vBinary')) is not None:
            a = Field_(self, 'of').v[0].numbers()
            b = Field_(self, 'of').v[1].numbers()
            for x in (Field_(a, 'of').v or ()):
                for y in (Field_(b, 'of').v or ()):
                    push_vec_(Field_(all_, 'of'), folded(of, x.copy(), y.copy(), self.at, None))
            return all_
        for x in self.ways():
            got = x.numbers()
            extend_vec_(Field_(all_, 'of'), [_x.copy() for _x in vec_all_(Field_(got, 'of'))])
        return all_

    def ways(self):
        if (of := self.is_.get('vBlock')) is not None:
            if (label := of.label) is not None:
                for x in (Field_(label, 'gives').v or ()):
                    if (value := x.value) is not None:
                        yield value

    def numbered(self, t):
        if (n := None if self.known is None else self.known.copy()) is not None:
            return n.copy().constant(t, self.at)
        made = self.copied()
        made.t = t
        for i in range(len_vec_(Field_(made, 'of'))):
            if Field_(made, 'of').v[i].t.kind == 12:
                Field_(made, 'of').v[i] = Field_(made, 'of').v[i].numbered(t)
        if (of := made.is_.get('vBlock')) is not None:
            if (label := of.label) is not None:
                for x in (Field_(label, 'gives').v or ()):
                    if (val := x.value) is not None:
                        if val.t.kind == 12:
                            x.value = val.numbered(t)
        return made

    def isNumber(self):
        return self.t.kind == 12

    def goes(self, t):
        s = self.t
        if s is t:
            return True
        if t.kind == 7:
            if s.kind == 13 or self.goes(t.to()):
                return True
        if s.kind == 12:
            return self.suits(t)
        if s.kind == 0 and t.kind == 0 and s.widens(t):
            return True
        if s.kind == 14:
            if not t.kind == 8 or not t.count == len_vec_(Field_(self, 'of')):
                return False
            for item in (Field_(self, 'of').v or ()):
                if not item.goes(t.to()):
                    return False
            return True
        return not s.kind == 13 and s.relaxed_2(t, Letters())

    def pendingOf(self):
        if not self.t.kind == 18:
            return None
        if (of := self.callOf()) is not None:
            return of
        if not same_1(self.is_.get('vRaise'), None):
            if (of := Field_(self, 'of').v[0].callOf()) is not None:
                return of
        return None

    def callOf(self):
        if (call := self.is_.get('vCall')) is not None:
            return call
        return None

    def isYielding(self):
        if (of := self.callOf()) is not None:
            return of.fn_.yields
        return False

    def callee_(self):
        _got_153 = self.callOf()
        if _got_153 is None:
            fatal(b'shiton: a call of no function')
        return _got_153

    def callee(self):
        if self.is_.tag == 'vConstruct':
            return self.t.name
        if self.is_.tag == 'vNewConstruct':
            return self.t.to().name
        if (of := self.callOf()) is not None:
            return of.fn_.name
        if (of := self.is_.get('vThrough')) is not None:
            return of
        if (of := self.is_.get('vCallOfC')) is not None:
            return of.name
        if (of := self.is_.get('vLocal')) is not None:
            return of.name
        return b'this'

    def stepTarget(self):
        if (x := self.is_.get('vLocal')) is not None:
            return StepTarget(x, None)
        if (f := self.is_.get('vField')) is not None:
            if (x := Field_(self, 'of').v[0].is_.get('vLocal')) is not None:
                return StepTarget(x, f)
            if (inner := Field_(self, 'of').v[0].stepTarget()) is not None:
                return StepTarget(inner.var_, inner.field)
            return None
        if self.is_.tag == 'vIndex':
            return Field_(self, 'of').v[0].stepTarget()
        return None

    def forbidStepMutVal(self, targets):
        if self.is_.tag == 'vAddress' and self.t.changes:
            if (t := Field_(self, 'of').v[0].stepTarget()) is not None:
                if hasConflict(targets, t.copy()):
                    raise Thrown_(Err.make_2(self.at.error_2(b'% is changed by step: not inside its block', t.var_.name)))
        for arg in (Field_(self, 'of').v or ()):
            arg.forbidStepMutVal(targets)
        if (blk := self.is_.get('vBlock')) is not None:
            forbidStepMut(vec_all_(Field_(blk, 'body')), targets)
        if (lam := self.is_.get('vLambda')) is not None:
            forbidStepMut(vec_all_(Field_(lam, 'body')), targets)

    def patchPending(self, t):
        self.t = t
        if not same_1(self.is_.get('vRaise'), None):
            Field_(self, 'of').v[0].t = t

    def isConstant(self):
        is_ = self.is_
        if not same_2(None if self.known is None else self.known.copy(), None) or not same_1(is_.get('vUnit'), None) or not same_1(is_.get('vNull'), None) or not same_1(is_.get('vText'), None) or not same_1(is_.get('vEmbed'), None) or not same_1(is_.get('vFunction'), None) or not same_2(is_.get('vOfC'), None):
            return True
        if same_1(is_.get('vWhole'), None) and same_1(is_.get('vList'), None) and same_1(is_.get('vMake'), None) and same_1(is_.get('vTuple'), None) and same_1(is_.get('vAs'), None) and same_1(is_.get('vCast'), None):
            return False
        for x in (Field_(self, 'of').v or ()):
            if not x.isConstant():
                return False
        return True

    def numeric(self, at):
        self.some()
        if not self.t.isNumeric():
            raise Thrown_(Err.make_2(at.error_2(b'this is of numbers, not of %', self.t.article())))
        return self

    def items(self, at):
        t = self.t.to().pointer(self.changes)
        _u_154 = self.address(at)
        return kItems().asValue(t, at).with_(self)

    def later(self):
        return self.kLater().asValue(self.t.iterOf(self.throws_), self.at)

    def kLater(self):
        return Kind('vLater', self)

    def isFixed(self):
        is_ = self.is_
        if (of := is_.get('vBlock')) is not None:
            if (label := of.label) is not None:
                if label.last:
                    return False
            return True
        return not same_2(None if self.known is None else self.known.copy(), None) or not same_1(is_.get('vUnit'), None) or not same_1(is_.get('vNull'), None) or not same_1(is_.get('vText'), None) or not same_1(is_.get('vEmbed'), None) or not same_1(is_.get('vFunction'), None) or not same_1(is_.get('vSize'), None) or not same_1(is_.get('vGot'), None)

    def isPlain(self):
        return not same_1(self.is_.get('vCall'), None) or not same_1(self.is_.get('vThrough'), None)

    def hasTailVal(self):
        if not same_1(self.is_.get('vLambda'), None):
            return False
        if (blk := self.is_.get('vBlock')) is not None:
            if hasTail(vec_all_(Field_(blk, 'body'))):
                return True
        for arg in (Field_(self, 'of').v or ()):
            if arg.hasTailVal():
                return True
        return False

    def hasFunction(self):
        if not same_1(self.is_.get('vFunction'), None):
            return True
        for of in (Field_(self, 'of').v or ()):
            if of.hasFunction():
                return True
        return False

    def isQuiet(self):
        is_ = self.is_
        if is_.tag == 'vCall' or not same_2(is_.get('vCallOfC'), None) or is_.tag == 'vThrough' or is_.tag == 'vConstruct' or is_.tag == 'vNewConstruct' or is_.tag == 'vBlock' or is_.tag == 'vLater':
            return not same_2(None if self.known is None else self.known.copy(), None)
        for x in (Field_(self, 'of').v or ()):
            if not x.isQuiet():
                return False
        return True

    def isStill(self):
        is_ = self.is_
        if self.isFixed() or is_.tag == 'vLambda':
            return True
        if (x := is_.get('vLocal')) is not None:
            return not x.shared
        if is_.tag == 'vAddress' or is_.tag == 'vSlice':
            return Field_(self, 'of').v[0].isStillThere()
        if is_.tag == 'vGlobal' or is_.tag == 'vDeref' or not self.isQuiet():
            return False
        if is_.tag == 'vIndex' and Field_(self, 'of').v[0].t.isSlice():
            return False
        for x in (Field_(self, 'of').v or ()):
            if not x.isStill():
                return False
        return True

    def isStillThere(self):
        is_ = self.is_
        if is_.tag == 'vLocal' or is_.tag == 'vGlobal':
            return True
        if is_.tag == 'vField':
            return Field_(self, 'of').v[0].isStillThere()
        if is_.tag == 'vDeref':
            return Field_(self, 'of').v[0].isStill()
        if is_.tag == 'vIndex':
            base = Field_(self, 'of').v[0]
            there_ = base.isStill() if base.t.isSlice() else base.isStillThere()
            return there_ and Field_(self, 'of').v[1].isStill()
        return self.isStill()

    def isCall(self):
        is_ = self.is_
        if (call := is_.get('vCall')) is not None:
            return not call.fn_.foreign
        if (ctor := is_.get('vConstruct')) is not None:
            return not ctor.fn_.foreign
        if (ctor := is_.get('vNewConstruct')) is not None:
            return not ctor.fn_.foreign
        return not same_2(is_.get('vCallOfC'), None) or not same_1(is_.get('vThrough'), None) or not same_1(is_.get('vLater'), None)

    def isMade(self):
        is_ = self.is_
        return not same_1(is_.get('vFunction'), None) or not same_1(is_.get('vLambda'), None) or not same_2(is_.get('vOfC'), None) or not same_1(is_.get('vLater'), None)

    def scanYieldVal(self, sc):
        if not same_1(self.is_.get('vLambda'), None):
            sc.ok = False
            return
        if (b := self.is_.get('vBlock')) is not None:
            scanYieldActs(vec_all_(Field_(b, 'body')), sc)
        for arg in (Field_(self, 'of').v or ()):
            arg.scanYieldVal(sc)

    def notByHand(self):
        if self.t.there().iterated() is not None:
            raise Thrown_(Err.make_2(self.at.error_9([b'the Python goes through what yields, and x for x in y: not ', b'through a function that is given put'])))

    def isSame(self):
        return self.isFixed() and self.is_.tag != 'vGot' and self.is_.tag != 'vBlock'

    def hasSteps(self):
        is_ = self.is_
        if is_.tag == 'vLambda' or is_.tag == 'vCaught':
            return True
        if (x := is_.get('vBlock')) is not None:
            return not x.isTernaryBlock()
        if (x := is_.get('vLater')) is not None:
            return x.hasSteps()
        for x in (Field_(self, 'of').v or ()):
            if x.hasSteps():
                return True
        return False

    def isVecAt(self):
        if (x := self.is_.get('vCall')) is not None:
            return x.fn_.foreign and x.fn_.intrinsic == 41
        return False

    def isIdle(self):
        is_ = self.is_
        if is_.tag == 'vCast' or is_.tag == 'vWhole' or is_.tag == 'vNew' or is_.tag == 'vListed' or is_.tag == 'vLambda' or not same_2(is_.get('vPlaceOfC'), None) or is_.tag == 'vBits':
            return False
        if not self.isQuiet():
            return False
        return areIdle(vec_all_(Field_(self, 'of')))


class Kind(Union_):
    _tag0 = 'vConst'
    _val0 = staticmethod(lambda: ())
    _vals = {'vOfC': 0, 'vPlaceOfC': 0, 'vMade': 0, 'vCallOfC': 0}

    def asValue(self, t, at):
        return Value(is_=self.copy(), t=t, at=at)


@dataclass(eq=False)
class Instance(Struct_):
    fn_: object = None
    letters: object = None
    params: object = None
    result: object = None
    throws_: bool = False
    vars_: object = None
    body: object = None
    leaves: bool = False
    gives: object = None
    at: object = None
    id_: int = 0
    state: int = 0
    waiting: object = None
    called: object = None

    def blamed(self, e):
        if (at := self.at) is not None:
            if (error := e.get('wrong')) is not None:
                if len_vec_(Field_(self.letters, 'names')) != 0:
                    far = error.at.path == self.fn_.at.path and error.at.path != at.path
                    by = error.at if far else at
                    def _fn_155(o):
                        _u_156 = o.out(error.text).out(b'\n    in ').out(self.fn_.name).out(b' of ')
                        for i in range(len_vec_(Field_(self.letters, 'names'))):
                            if i != 0:
                                _u_157 = o.out(b', ')
                            _u_158 = o.out(Field_(self.letters, 'names').v[i]).out(b' = ')
                            if (t := Field_(self.letters, 'types').v[i]) is not None:
                                _u_159 = o.out_8(t)
                        _u_160 = o.out(b', ').out(by.path).outChar(58).out_2(by.line).outChar(58).out_2(by.column)
                    msg = fmtStr(_fn_155)
                    return Err.make_2((at if far else error.at).error(msg))
        return e.copy()

    def kConstruct(self):
        return Kind('vConstruct', self)

    def kFunction(self):
        return Kind('vFunction', self)

    def kCall(self):
        return Kind('vCall', self)

    def kNewConstruct(self):
        return Kind('vNewConstruct', self)

    def constructs(self, x, v):
        made = self.kCall().asValue(nothing(), v.at).with_(x)
        extend_vec_(Field_(made, 'of'), vec_all_(Field_(v, 'of')))
        return made

    def call(self, x):
        return self.kCall().asValue(self.result, x.at).with_(x)

    def given(self, i):
        names = Field_(self.fn_, 'names')
        if len_vec_(names) == 0 or self.fn_.isSynthMaker():
            return Field_(self, 'vars_').v[i]
        if (at := names.v[i]) is not None:
            for x in (Field_(self, 'vars_').v or ()):
                if x.name == at.text:
                    return x
        return None


@dataclass(eq=False)
class Fn(Struct_):
    name: bytes = b''
    at: object = None
    names: object = None
    of: object = None
    letters: object = None
    params: object = None
    result: object = None
    throws_: bool = False
    autoThrows: bool = False
    yields: bool = False
    maker: int = 0
    foreign: bool = False
    unsafe_: bool = False
    inferred: bool = False
    intrinsic: int = 0
    instances: object = None

    def said(self):
        def _fn_161(o):
            _u_162 = o.out(self.name).outChar(40)
            for i in range(len_vec_(Field_(self, 'params'))):
                if i != 0:
                    _u_163 = o.out(b', ')
                if (name := Field_(self, 'names').v[i]) is not None:
                    _u_164 = o.out(name.text).out(b': ')
                _u_165 = o.out_8(Field_(self, 'params').v[i])
            _u_166 = o.out(b') throws' if self.throws_ else b')')
            if not self.result is nothing():
                _u_167 = o.out(b' -> ').out_8(self.result)
        return fmtStr(_fn_161)

    def isSynthMaker(self):
        return self.maker == 1 or self.maker == 2 or self.maker == 3

    def hasIntParam(self):
        for t in (Field_(self, 'params').v or ()):
            if t.kind == 12:
                return True
        return False

    def autoRank(self):
        if self.maker == 0:
            return 0
        if self.maker == 1:
            return 1
        return 2

    def blamedInline(self, at, e):
        if (error := e.get('wrong')) is None:
            return e.copy()
        far = error.at.path == self.at.path and error.at.path != at.path
        by = error.at if far else at
        def _fn_168(o):
            _u_169 = o.out(error.text).out(b'\n    in ').out(self.name).out(b', ').out(by.path).outChar(58).out_2(by.line).outChar(58).out_2(by.column)
        msg = fmtStr(_fn_168)
        return Err.make_2((at if far else error.at).error(msg))


@dataclass(eq=False)
class Letters(Struct_):
    names: object = None
    types: object = None

    def indexPut(self, name, t):
        if (i := self.which(name)) is not None:
            Field_(self, 'types').v[i] = t
        else:
            push_vec_(Field_(self, 'names'), name)
            push_vec_(Field_(self, 'types'), t)

    def which(self, name):
        for i in range(len_vec_(Field_(self, 'names'))):
            if Field_(self, 'names').v[i] == name:
                return i
        return None

    def indexGet(self, name):
        if (i := self.which(name)) is None:
            return None
        return Field_(self, 'types').v[i]

    def has(self, name):
        return not same_1(self.which(name), None)

    def isSame(self, b):
        for i in range(len_vec_(Field_(self, 'types'))):
            if (x := Field_(self, 'types').v[i]) is not None:
                if (y := Field_(b, 'types').v[i]) is not None:
                    if not x is y:
                        return False
        return True

    def copied(self):
        made = Letters()
        extend_vec_(Field_(made, 'names'), vec_all_(Field_(self, 'names')))
        extend_vec_(Field_(made, 'types'), vec_all_(Field_(self, 'types')))
        return made


@dataclass(eq=False)
class Var(Struct_):
    id_: int = 0
    name: bytes = b''
    t: object = None
    at: object = None
    depth: int = 0
    fixed: bool = False
    param: bool = False
    read: bool = False
    number: int = 0
    changed: bool = False
    shared: bool = False
    escapes: bool = False
    called: object = None
    boxed: bool = False
    global_: object = None
    subst: object = None

    def kLocal(self):
        return Kind('vLocal', self)

    def there(self, at):
        return kAddress().asValue(self.t.pointer(True), at).with_(self.of(at))

    def of(self, at):
        v = self.kLocal().asValue(self.t, at)
        v.place = True
        v.changes = True
        v.root = self
        return v


@dataclass(eq=False)
class Act(Struct_):
    _vals = {'is_': 0}
    at: object = None
    is_: object = _field(default_factory=lambda: Do())

    def done(self):
        return Done(self.copy(), False)

    def hasBreakTo(self, label):
        is_ = self.is_
        if (b := is_.get('doBreak')) is not None:
            return b.label is label
        if (s := is_.get('doIf')) is not None:
            return anyBreakTo(vec_all_(Field_(s, 'then')), label) or anyBreakTo(vec_all_(Field_(s, 'other')), label)
        if (s := is_.get('doEach')) is not None:
            return anyBreakTo(vec_all_(Field_(s, 'body')), label)
        if (s := is_.get('doLoop')) is not None:
            return anyBreakTo(vec_all_(Field_(s, 'body')), label)
        if (s := is_.get('doStep')) is not None:
            return anyBreakTo(vec_all_(Field_(s, 'body')), label) or anyBreakTo(vec_all_(Field_(s, 'steps')), label)
        if (s := is_.get('doBlock')) is not None:
            return anyBreakTo(vec_all_(Field_(s, 'body')), label)
        if (s := is_.get('doOtherwise')) is not None:
            if anyBreakTo(vec_all_(Field_(s, 'body')), label):
                return True
            if (then := None if s.then is None else s.then.copy()) is not None:
                return then.hasBreakTo(label)
        return False


class Do(Union_):
    _tag0 = 'doIf'
    _val0 = staticmethod(lambda: None)
    _vals = {'doTail': 0, 'doThrow': 0, 'doLocal': 0, 'doAssign': 0, 'doChange': 0, 'doSay': 0}


@dataclass(eq=False)
class DoIf(Struct_):
    named: object = None
    test: object = None
    then: object = None
    other: object = None

    def asAct(self, at):
        return Act(at, Do('doIf', self))


@dataclass(eq=False)
class DoEach(Struct_):
    named: object = None
    of: object = None
    body: object = None
    err: object = None

    def asAct(self, at):
        return Act(at, Do('doEach', self))


@dataclass(eq=False)
class DoLoop(Struct_):
    test: object = None
    body: object = None

    def asAct(self, at):
        return Act(at, Do('doLoop', self))


@dataclass(eq=False)
class DoStep(Struct_):
    body: object = None
    steps: object = None

    def asAct(self, at):
        return Act(at, Do('doStep', self))


@dataclass(eq=False)
class DoBlock(Struct_):
    name: bytes = b''
    label: object = None
    body: object = None

    def asAct(self, at):
        return Act(at, Do('doBlock', self))

    def kBlock(self):
        return Kind('vBlock', self)

    def allButLast(self):
        return vec_all_(Field_(self, 'body'))[:len_vec_(Field_(self, 'body')) - 1]

    def lastOf(self):
        if (left := Field_(self, 'body').v[len_vec_(Field_(self, 'body')) - 1].is_.get('doBreak')) is None:
            fatal(b'shiton: a block whose last step does not leave it')
        _got_170 = left.value
        if _got_170 is None:
            fatal(b'shiton: a block that is left with nothing')
        return _got_170

    def isTernaryBlock(self):
        if (label := self.label) is None:
            return False
        if not len_vec_(Field_(self, 'body')) == 1:
            return False
        if (s := Field_(self, 'body').v[0].is_.get('doIf')) is None:
            return False
        if not same_1(s.named, None) or s.test.hasSteps():
            return False
        if not len_vec_(Field_(s, 'then')) == 1 or not len_vec_(Field_(s, 'other')) == 1:
            return False
        if (bt := Field_(s, 'then').v[0].is_.get('doBreak')) is None:
            return False
        if (bo := Field_(s, 'other').v[0].is_.get('doBreak')) is None:
            return False
        if not bt.label is label or not bo.label is label:
            return False
        if (vt := bt.value) is None:
            return False
        if (vo := bo.value) is None:
            return False
        return not vt.hasSteps() and not vo.hasSteps()


@dataclass(eq=False)
class Label(Struct_):
    id_: int = 0
    used: bool = False
    last: bool = False
    passed: bool = False
    gives: object = None
    want: object = None
    called: object = None
    into: object = None
    t: object = None


@dataclass(eq=False)
class DoBreak(Struct_):
    label: object = None
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doBreak', self))


@dataclass(eq=False)
class DoDefer(Struct_):
    body: object = None

    def asAct(self, at):
        return Act(at, Do('doDefer', self))


@dataclass(eq=False)
class DoYield(Struct_):
    value: object = None
    stop: object = None

    def asAct(self, at):
        return Act(at, Do('doYield', self))


@dataclass(eq=False)
class DoReturn(Struct_):
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doReturn', self))


@dataclass(eq=False)
class DoTail(Struct_):
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doTail', self.copy()))


@dataclass(eq=False)
class DoThrow(Struct_):
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doThrow', self.copy()))


@dataclass(eq=False)
class DoLocal(Struct_):
    named: object = None
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doLocal', self.copy()))


@dataclass(eq=False)
class DoNames(Struct_):
    named: object = None
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doNames', self))


@dataclass(eq=False)
class DoAssign(Struct_):
    to: object = None
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doAssign', self.copy()))


@dataclass(eq=False)
class DoChange(Struct_):
    to: object = None
    value: object = None
    op: bytes = b''

    def asAct(self, at):
        return Act(at, Do('doChange', self.copy()))


@dataclass(eq=False)
class DoSay(Struct_):
    value: object = None

    def asAct(self, at):
        return Act(at, Do('doSay', self.copy()))


@dataclass(eq=False)
class DoOtherwise(Struct_):
    _vals = {'then': 0}
    value: object = None
    body: object = None
    then: object = _field(default_factory=lambda: None)
    got: object = None
    cold: bool = False

    def asAct(self, at):
        return Act(at, Do('doOtherwise', self))


@dataclass(eq=False)
class Waiting(Struct_):
    x: object = None
    k: object = None
    first: object = None
    leaves: bool = False
    cur: object = None

    def finishOne(self):
        x = self.x
        f = x.fn_
        k = self.k
        if f.inferred:
            x.result = k.finishFrame(self.first, f.at, f.yields)
            if f.name == b'construct' and not x.result is nothing():
                raise Thrown_(Err.make_2(f.at.error_9([b'construct makes what is behind its first parameter: fn ', b'construct(x: *mut T, ...), and gives nothing'])))
        if f.autoThrows:
            x.throws_ = self.first.threw
        x.leaves = self.leaves
        if not self.leaves and not x.result is nothing() and not f.yields:
            raise Thrown_(Err.make_2(f.at.error_5(b'% ends without the % it gives', [f.name, x.result.said()])))
        x.state = 3
        x.waiting = None
        if len_vec_(Field_(f, 'letters')) == 0:
            f.result = x.result


@dataclass(eq=False)
class Checker(Struct_):
    p: object = None
    of: object = None
    letters: object = None
    scopes: object = None
    labels: object = None
    ahead: object = None
    count: int = 0
    frames: object = None

    def value(self, e):
        return self.value_2(e, None, 0)

    def value_2(self, e, want, by):
        v = self.valued_Expr(e, e.at, want)
        mayPend = by == 3 or by == 4
        if not same_1(v.pendingOf(), None):
            if not mayPend or v.isYielding():
                self.resolved(v)
        if v.isYielding():
            if by == 2:
                return v
            return v.later()
        if v.throws_ and not by == 1 and not by == 4:
            self.passes(v)
            return kRaise().asValue(v.t, v.at).with_(v)
        return v

    def valued_Expr(self, e, at, want):
        if (x := e.is_.get('binary')) is not None:
            return self.valued_Binary(x, at, want)
        if (x := e.is_.get('unary')) is not None:
            return self.valued_Unary(x, at, want)
        if (x := e.is_.get('within')) is not None:
            return self.valued_Within(x, at, want)
        if (x := e.is_.get('several')) is not None:
            return self.valued_Several(x, at, want)
        if (x := e.is_.get('listed')) is not None:
            return self.valued_Listed(x, at, want)
        if (x := e.is_.get('gather')) is not None:
            return self.valued_Gather(x, at, want)
        if (x := e.is_.get('field')) is not None:
            return self.valued_Field(x, at, want)
        if (x := e.is_.get('index')) is not None:
            return self.valued_Index(x, at, want)
        if (x := e.is_.get('call')) is not None:
            return self.valued_Call(x, at, want)
        if (x := e.is_.get('lambda')) is not None:
            return self.valued_Lambda(x, at, want)
        if (x := e.is_.get('sizeOf')) is not None:
            return self.valued_SizeOf(x, at, want)
        if (x := e.is_.get('whole')) is not None:
            return self.valued_Whole(x, at, want)
        if (x := e.is_.get('name')) is not None:
            return self.valued_Name(x, at, want)
        if (x := e.is_.get('literal')) is not None:
            return self.valued_Literal(x, at, want)
        if (x := e.is_.get('giving')) is not None:
            return self.valued_Giving(x, at, want)
        if (x := e.is_.get('make')) is not None:
            return self.valued_Make(x, at, want)
        fatal(b'sk: an Expr of none')

    def valued_Binary(self, e, at, _u_171):
        op = e.op
        if op == b'and' or op == b'or':
            a = self.value(e.left).truth()
            b = self.value(e.right).truth()
            if (x := None if a.known is None else a.known.copy()) is not None:
                if (y := None if b.known is None else b.known.copy()) is not None:
                    right = not x.copy().isZero() and not y.copy().isZero() if op == b'and' else not x.copy().isZero() or not y.copy().isZero()
                    return num(right).constant(boolean(), at)
            return kLogic(op).asValue(boolean(), at).with_(a).with_(b)
        a = self.value(e.left).some()
        b = self.value(e.right).some()
        if bindsOf(op) == 4:
            return self.comparison(op, a, b, at)
        if a.t is boolean() and b.t is boolean():
            if op == b'&' or op == b'|' or op == b'^':
                if (x := None if a.known is None else a.known.copy()) is not None:
                    if (y := None if b.known is None else b.known.copy()) is not None:
                        return folded(op, x.copy(), y.copy(), at, None).constant(boolean(), at)
                return kBinary(op).asValue(boolean(), at).with_(a).with_(b)
        if op == b'<<' or op == b'>>':
            return self.shift(op, a.numeric(at), b.numeric(at), at)
        two = self.peers(a, b, at)
        if (x := None if two.a.known is None else two.a.known.copy()) is not None:
            if (y := None if two.b.known is None else two.b.known.copy()) is not None:
                return at.worked(two.a.t, folded(op, x.copy(), y.copy(), at, two.a.t.typeKnown()))
        if op == b'/' or op == b'%':
            if (y := None if two.b.known is None else two.b.known.copy()) is not None:
                if y.copy().isZero():
                    raise Thrown_(Err.make_2(at.error(b'a division by 0')))
            two = self.peers(self.settled(two.a), self.settled(two.b), at)
        return kBinary(op).asValue(two.a.t, at).with_(two.a).with_(two.b)

    def comparison(self, op, a, b, at):
        if op == b'==' or op == b'!=':
            res = self.chosen(b'same', at, [a, b], None, [])
            if res.throws_:
                raise Thrown_(Err.make_2(at.error_2(b'a same() of % cannot throw', op)))
            if not res.t is boolean():
                raise Thrown_(Err.make_2(at.error_5(b'same() for % gives a %, and a bool is needed', [op, res.t.said()])))
            if op == b'==':
                return res
            made = kNot().asValue(boolean(), at).with_(res)
            if (n := None if res.known is None else res.known.copy()) is not None:
                made.known = num(n.copy().isZero())
            return made
        res = self.chosen(b'compare', at, [a, b], None, [])
        if res.throws_:
            raise Thrown_(Err.make_2(at.error_2(b'a compare() of % cannot throw', op)))
        if not res.t is int_(2):
            raise Thrown_(Err.make_2(at.error_5(b'compare() for % gives a %, and an i32 is needed', [op, res.t.said()])))
        if (x := None if res.known is None else res.known.copy()) is not None:
            return num(isRight(op, x.copy(), num_2(0))).constant(boolean(), at)
        return kCompare(op).asValue(boolean(), at).with_(res).with_(num_2(0).constant(int_(2), at))

    def chosen(self, name, at, args, on, types):
        if name == b'construct':
            recName = None
            if (v := on) is not None:
                first = v
            elif len(args) != 0:
                first = args[0]
            else:
                first = None
            if (v := first) is not None:
                target = v.t.to() if v.t.kind == 6 else v.t
                if target.isRecord():
                    recName = target.name
            fns = self.p.constructOverloads(recName, at)
            return self.chosenFrom(name, at, fns, args, on, types)
        fns = orElse(get_map_(Field_(self.p, 'functions'), name), Fns())
        return self.chosenFrom(name, at, fns, args, on, types)

    def chosenFrom(self, name, at, fns, args, on, types):
        one_ = self.choice(name, at, fns, args, on, types)
        f = one_.f
        self.sure(f, one_.letters, at)
        if f.maker == 2:
            selfT = Field_(one_, 'values').v[0].t.to()
            self.p.sound(selfT, at)
            self.p.zeroed(selfT, at, name)
        if f.hasIntParam() and not f.foreign:
            return self.inlineIntCall(f, one_, at)
        if f.intrinsic == 75:
            if (x := None if Field_(one_, 'values').v[0].known is None else Field_(one_, 'values').v[0].known.copy()) is not None:
                if (y := None if Field_(one_, 'values').v[1].known is None else Field_(one_, 'values').v[1].known.copy()) is not None:
                    return num(x.copy().same(y.copy())).constant(boolean(), at)
            if Field_(f, 'params').v[0].kind == 12:
                return self.chosen(b'same', at, [self.concrete(Field_(one_, 'values').v[0]), self.concrete(Field_(one_, 'values').v[1])], None, [])
        if f.intrinsic == 76:
            if (x := None if Field_(one_, 'values').v[0].known is None else Field_(one_, 'values').v[0].known.copy()) is not None:
                if (y := None if Field_(one_, 'values').v[1].known is None else Field_(one_, 'values').v[1].known.copy()) is not None:
                    if x.copy().isLess(y.copy()):
                        res = signed(True, 1)
                    elif y.copy().isLess(x.copy()):
                        res = num_2(1)
                    else:
                        res = num_2(0)
                    return res.copy().constant(int_(2), at)
            if Field_(f, 'params').v[0].kind == 12:
                return self.chosen(b'compare', at, [self.concrete(Field_(one_, 'values').v[0]), self.concrete(Field_(one_, 'values').v[1])], None, [])
        instance = self.p.instance(f, one_.letters, at)
        result = instance.result
        if f.inferred:
            self.p.ensure(instance)
            if instance.state == 3:
                result = instance.result
                self.p.sound(result, at)
            else:
                result = basic(18)
        else:
            self.p.sound(result, at)
        if f.intrinsic == 72 or f.intrinsic == 73 or f.intrinsic == 74:
            if (x := None if Field_(one_, 'values').v[0].known is None else Field_(one_, 'values').v[0].known.copy()) is not None:
                if (y := None if Field_(one_, 'values').v[1].known is None else Field_(one_, 'values').v[1].known.copy()) is not None:
                    if f.intrinsic == 72:
                        op = b'+'
                    elif f.intrinsic == 73:
                        op = b'-'
                    else:
                        op = b'*'
                    return result.wrapped(folded(op, x.copy(), y.copy(), at, None)).constant(result, at)
        made = instance.kCall().asValue(result, at)
        extend_vec_(Field_(made, 'of'), vec_all_(Field_(one_, 'values')))
        made.throws_ = instance.throws_
        return made

    def choice(self, name, at, fns, args, on, types):
        all_ = Box_(None)
        if (first := on) is not None:
            push_vec_(all_, first)
        extend_vec_(all_, args)
        fit = Box_(None)
        self.fitting(fns, vec_all_(all_), types, not same_1(on, None), fit)
        if len_vec_(fit) > 1:
            bestRank = fit.v[0].choiceRank()
            for one_ in (fit.v or ()):
                bestRank = min(bestRank, one_.choiceRank())
            kept = Box_(None)
            for one_ in (fit.v or ()):
                if one_.choiceRank() == bestRank:
                    push_vec_(kept, one_)
            swap_box_(fit, kept)
        best = None
        count = 0
        for one_ in (fit.v or ()):
            least_ = True
            if len_vec_(fit) > 1:
                for other in (fit.v or ()):
                    if not self.p.takesAll(other.f, one_.f):
                        least_ = False
            if least_:
                best = one_
                count += 1
        if not count == 1:
            self.unchosen(name, at, vec_all_(all_), not same_1(on, None), not len(types) == 0, fit, fns)
        if (got := best) is None:
            fatal(b'shiton: no function was chosen')
        if got.f.unsafe_:
            who = got.f.name if name == b'index' else name
            self.needUnsafe(filled_2(b'@unsafe %', who), at)
        self.inferred(got.f, vec_all_(Field_(got, 'values')), got.letters)
        if not got.materialize == 0:
            Field_(got, 'values').v[0] = self.materialized(Field_(Field_(got, 'values').v[0], 'of').v[0], got.materialize)
        given_ = Box_(None)
        for i in range(len_vec_(Field_(got, 'values'))):
            v = Field_(got, 'values').v[i]
            t = Field_(got.f, 'params').v[i].replaced(got.letters)
            push_vec_(given_, self.given_2(v, t, v.at, got.f.maker == 1))
        return Choice(f=got.f, letters=got.letters, values=given_.v, materialize=0, recvRank=0, convRank=0)

    def fitting(self, fns, args, types, allowOn, to_):
        for f in (Field_(fns, 'of').v or ()):
            if len(args) == len_vec_(Field_(f, 'params')):
                if len(types) <= len_vec_(Field_(f, 'letters')):
                    if (one_ := self.fits(f, args, types, False)) is not None:
                        push_vec_(to_, one_)
                    elif allowOn:
                        if (one_ := self.fits(f, args, types, True)) is not None:
                            push_vec_(to_, one_)

    def fits(self, f, args, types, on):
        values = Box_(None)
        extend_vec_(values, args)
        mat = Box_(0)
        recvRank = 0
        if on:
            first_ = args[0].received(Field_(f, 'params').v[0], mat)
            _got_172 = first_
            if _got_172 is None:
                return None
            values.v[0] = _got_172
            while True:
                if not mat.v == 0:
                    _gives_173 = 2
                    break
                elif not values.v[0] is args[0]:
                    _gives_173 = 1
                    break
                else:
                    _gives_173 = 0
                    break
                break
            recvRank = _gives_173
        letters = Letters()
        names = Box_(None)
        for i in range(len(types)):
            letters.indexPut(Field_(f, 'letters').v[i], types[i])
            push_vec_(names, Field_(f, 'letters').v[i])
        for i in range(len_vec_(values)):
            of = Field_(f, 'params').v[i]
            if of.kind == 6 or of.isSlice():
                if same_2(values.v[i].is_.get('vMade'), None):
                    for name in of.lettersOf():
                        push_vec_(names, name)
        widen = f.maker == 1
        for i in range(len_vec_(values)):
            if not self.matches(values.v[i], Field_(f, 'params').v[i], letters, names, widen):
                return None
        for t in (Field_(letters, 'types').v or ()):
            if t is None:
                return None
        for name in (Field_(f, 'letters').v or ()):
            if not letters.has(name):
                said_ = False
                for i in range(len_vec_(values)):
                    if values.v[i].is_.tag == 'vUntyped':
                        said_ = said_ or Field_(f, 'params').v[i].says(name)
                if not said_:
                    return None
        for i in range(len_vec_(Field_(letters, 'types'))):
            if (t := Field_(letters, 'types').v[i]) is not None:
                if t.kind == 12:
                    Field_(letters, 'types').v[i] = int_(2)
        convRank = 0
        for i in range(len_vec_(values)):
            argT = values.v[i].t
            paramT = Field_(f, 'params').v[i].replaced(letters)
            if argT.kind == 8 and paramT.there().isSlice():
                convRank += 1
            if argT.kind == 12 and not Field_(f, 'params').v[i].kind == 12:
                convRank += 1
            if argT.kind == 13 and not Field_(f, 'params').v[i].kind == 13:
                convRank += 1
            if not argT.kind == 7 and not argT.kind == 13 and paramT.kind == 7:
                convRank += 1
        return Choice(f=f, letters=letters, values=values.v, materialize=mat.v, recvRank=recvRank, convRank=convRank)

    def matches(self, v, of, letters, said_, widen):
        t = v.t
        if (made := v.is_.get('vMade')) is not None:
            if (x := made.of) is not None:
                return x.unified(of.to(), letters)
            return True
        if (e := v.is_.get('vUntyped')) is not None:
            return self.takes(v, e, of, letters)
        if (lam := v.is_.get('vLambda')) is not None:
            if lam.gather:
                if (item := t.iterated()) is not None:
                    if item.kind == 12:
                        if not t.throws_ == of.throws_:
                            return False
                        if (to_ := of.iterated()) is None:
                            return False
                        if (puts := lam.puts) is None:
                            fatal(b'shiton: a for that gives nothing')
                        return self.matches(puts.value, to_, letters, None, widen)
        if of.kind == 7 and (t.kind == 12 or t.kind == 14):
            return self.matches(v, of.to(), letters, None, widen)
        if of.kind == 11:
            was = letters.indexGet(of.name)
            if (x := was) is not None:
                settled = not x.kind == 12
            else:
                settled = False
            if t.kind == 12 or t.kind == 13 or t.kind == 14 or t.kind == 15:
                if (x := was) is not None:
                    if settled:
                        return not same_1(self.fitted(v, x, widen), None)
                is_ = t.kind == 12 and (not same_1(was, None) or not letters.has(of.name))
                letters.indexPut(of.name, None)
                if is_:
                    letters.indexPut(of.name, t)
                return True
            if not settled and (not same_1(was, None) or not letters.has(of.name)):
                letters.indexPut(of.name, t)
                return True
            if same_1(was, None):
                letters.indexPut(of.name, t)
                return True
            if (x := was) is not None:
                if (names := said_) is not None:
                    if says(names, of.name):
                        if t.relaxed_2(x, Letters()):
                            return True
        if t.kind == 12:
            if of.kind == 12:
                return True
            return v.suits(of)
        if t.kind == 13:
            return of.kind == 7 or of.kind == 13
        if t.kind == 14:
            array_ = of.kind == 8 and of.count == len_vec_(Field_(v, 'of'))
            if not array_ and (not of.isSlice() or of.sliceMut()):
                return False
            for item in (Field_(v, 'of').v or ()):
                if not self.matches(item, of.to(), letters, None, widen):
                    return False
            return True
        if (named_ := v.is_.get('vNamed')) is not None:
            return self.isNamedSo(named_, of.there(), letters, v.at)
        if widen:
            to_ = of.replaced(letters).there()
            if t.kind == 0 and to_.kind == 0 and t.widens(to_):
                return True
        if t.kind == 8 and v.place:
            to_ = of.there()
            if to_.isSlice() and (not to_.sliceMut() or v.changes):
                if t.to().unified(to_.to(), letters):
                    return True
        return t.relaxed_2(of, letters)

    def takes(self, v, e, to_, letters):
        of = to_.there()
        says_ = self.saysOf(e)
        count = len_vec_(Field_(says_, 'types'))
        if of.kind == 11:
            if (t := letters.indexGet(of.name)) is not None:
                if not t.kind == 12:
                    return self.takes(v, e, t, letters)
            all_ = Box_(None)
            for x in (Field_(says_, 'types').v or ()):
                if (t := x) is not None:
                    push_vec_(all_, t)
            if len_vec_(all_) < count:
                return False
            t = all_.v[0].function(vec_all_(all_)[1:], e.head.throws_)
            asVal = kAs().asValue(t, v.at)
            return self.matches_2(asVal, of, letters, None)
        if not of.kind == 10 or not count == len_vec_(Field_(of, 'of')) or e.head.throws_ and not of.throws_:
            return False
        for i in range(count):
            if (t := Field_(says_, 'types').v[i]) is not None:
                if not t.unified(Field_(of, 'of').v[i], letters):
                    return False
        return True

    def saysOf(self, e):
        all_ = Letters()
        result = None
        if (shape := None if e.head.result is None else e.head.result.copy()) is not None:
            result = self.p.typeOf_2(shape, self.letters)
        push_vec_(Field_(all_, 'types'), result)
        for param in (Field_(e.head, 'params').v or ()):
            t = None
            if (shape := None if param.of is None else param.of.copy()) is not None:
                t = self.p.typeOf_2(shape, self.letters)
            push_vec_(Field_(all_, 'types'), t)
        return all_

    def matches_2(self, v, of, letters, said_):
        return self.matches(v, of, letters, said_, False)

    def fitted(self, v, t, widen):
        s = v.t
        if s is t:
            return v.some()
        if not same_2(v.is_.get('vMade'), None):
            return v
        if t.kind == 7 and t.maybes() > s.maybes() and not s.kind == 13 and not s.kind == 15:
            got_ = self.fitted(v, t.to(), widen)
            if (got := got_) is None:
                return None
            return got.as_(t)
        if (of := v.is_.get('vLambda')) is not None:
            if of.gather:
                if (item := t.iterated()) is not None:
                    if not s.throws_ == t.throws_:
                        return None
                    if (puts := of.puts) is None:
                        fatal(b'shiton: a for that gives nothing')
                    got_ = self.fitted(puts.value, item, widen)
                    if (got := got_) is None:
                        return None
                    puts.value = got
                    made = v.copied()
                    made.t = t
                    return made
        if s.kind == 12:
            if v.suits(t):
                return v.numbered(t)
            return None
        if s.kind == 13:
            if t.kind == 7:
                return kNull().asValue(t, v.at)
            return None
        if s.kind == 14:
            return self.listFitted(v, t, widen)
        if (of := v.is_.get('vUntyped')) is not None:
            to_ = t.there()
            if to_.isFnOfC():
                raise Thrown_(Err.make_2(v.at.error(b'C is given a function of a name')))
            if to_.isOpen() or not self.takes(v, of, to_, Letters()):
                return None
            got = self.lambda_(v, of, to_.takes(), to_.to(), to_.throws_)
            if got.is_.tag == 'vLambda':
                if not t is to_:
                    return got.as_(t)
            made = got.copied()
            made.t = t
            return made
        if (of := v.is_.get('vNamed')) is not None:
            return self.nameFitted(v, of, t)
        if not same_2(v.is_.get('vOfC'), None):
            if s.count == 0 and s.to().function(s.takes(), False) is t.there():
                made = v.copied()
                made.t = t
                return made
        if s.kind == 0 and t.kind == 0:
            if not widen or not s.widens(t):
                return None
            if (n := None if v.known is None else v.known.copy()) is not None:
                return n.copy().constant(t, v.at)
            return kWiden().asValue(t, v.at).with_(v)
        if s.kind == 8 and v.place:
            to_ = t.there()
            if to_.isSlice() and (not to_.sliceMut() or v.changes):
                if s.to() is to_.to():
                    _u_174 = v.address(v.at)
                    sl = kSlice().asValue(to_, v.at).with_(v)
                    return sl.as_(t)
        if s.relaxed_2(t, Letters()):
            return v.as_(t)
        return None

    def listFitted(self, v, t, widen):
        if t.isSlice() and not t.sliceMut():
            of_ = self.fitted(v, t.to().array(len_vec_(Field_(v, 'of'))), widen)
            if (of := of_) is None:
                return None
            return kListed().asValue(t, v.at).with_(of)
        if not t.kind == 8 or not t.count == len_vec_(Field_(v, 'of')):
            return None
        made = kList().asValue(t, v.at)
        for item in (Field_(v, 'of').v or ()):
            got_ = self.fitted(item, t.to(), widen)
            if (got := got_) is None:
                return None
            push_vec_(Field_(made, 'of'), got)
        return made

    def lambda_(self, v, e, params, says_, throws_):
        frame = frameOf(b'this function', says_, throws_)
        frame.depth = self.depth()
        push_vec_(Field_(self, 'frames'), frame)
        labels = Box_(None)
        swap_box_(labels, Field_(self, 'labels'))
        self.enter()
        for i in range(len(params)):
            if (name := Field_(e.head, 'params').v[i].name) is not None:
                self.p.sound(params[i], name)
                x = self.declared(name, params[i])
                x.param = True
                push_vec_(Field_(frame, 'vars_'), x)
        leaves = self.block_(e.body, Field_(frame, 'body'))
        if (of := says_) is not None:
            result = of
        else:
            result = self.finishFrame(frame, v.at, False)
        self.leave()
        swap_box_(labels, Field_(self, 'labels'))
        pop_vec_(Field_(self, 'frames'))
        if not leaves and not result is nothing():
            raise Thrown_(Err.make_2(v.at.error_2(b'this function ends without the % it gives', result.said())))
        self.p.sound(result, v.at)
        t = result.function(params, throws_)
        if frame.closes:
            frame.result = result
            frame.leaves = leaves
            if not has_map_(Field_(self.p, 'closures'), t):
                if (pr := self.p.probe) is not None:
                    push_vec_(Field_(pr, 'closureKeys'), t)
                put_map_(Field_(self.p, 'closures'), t, True)
            return frame.kLambda().asValue(t, v.at)
        f = Fn(name=b'unnamed', at=v.at, result=result, throws_=throws_)
        self.p.count += 1
        made = Instance(fn_=f, letters=Letters(), result=result, throws_=throws_, id_=self.p.count)
        extend_vec_(Field_(f, 'params'), params)
        extend_vec_(Field_(made, 'params'), params)
        extend_vec_(Field_(made, 'vars_'), vec_all_(Field_(frame, 'vars_')))
        made.leaves = leaves
        swap_box_(Field_(made, 'body'), Field_(frame, 'body'))
        return made.kFunction().asValue(t, v.at)

    def depth(self):
        return len_vec_(Field_(self, 'scopes'))

    def enter(self):
        push_vec_(Field_(self, 'scopes'), Scope())

    def declared(self, at, given_):
        name = at.text
        if name == b'_':
            self.p.sound(given_, at)
            unread = variable(name, given_, at, self.depth())
            unread.read = True
            return unread
        at.isLocalName()
        if self.find(name) is not None:
            raise Thrown_(Err.make_2(at.error_2(b'% is there already', name)))
        if self.labelOf(name) is not None:
            raise Thrown_(Err.make_2(at.error_2(b'% is the name of a block around this', name)))
        if given_.kind == 13 or given_.kind == 14:
            raise Thrown_(Err.make_2(at.error_5(b'which type is % of? Say it, % = T(...)', [name, name])))
        if given_.kind == 17:
            raise Thrown_(Err.make_2(at.error_2(b'this gives nothing to name %', name)))
        t = int_(2) if given_.kind == 12 else given_
        self.p.sound(t, at)
        self.count += 1
        made = variable(name, t, at, self.depth())
        made.number = self.count
        push_vec_(Field_(Field_(self, 'scopes').v[len_vec_(Field_(self, 'scopes')) - 1], 'of'), made)
        return made

    def find(self, name):
        i = len_vec_(Field_(self, 'scopes'))
        while i != 0:
            i -= 1
            for x in (Field_(Field_(self, 'scopes').v[i], 'of').v or ()):
                if x.name == name:
                    return x
        return None

    def labelOf(self, name):
        i = len_vec_(Field_(self, 'labels'))
        while i != 0:
            i -= 1
            if Field_(self, 'labels').v[i].name == name:
                return Field_(self, 'labels').v[i].label
        return None

    def block_(self, b, to_):
        self.enter()
        leaves = False
        chosen_ = False
        for i in range(len_vec_(Field_(b, 'steps'))):
            s = Field_(b, 'steps').v[i]
            if chosen_:
                self.pass__Step(s, to_)
            elif leaves:
                raise Thrown_(Err.make_2(s.first.error(b'nothing comes here')))
            else:
                done = self.step__Step(s, s.at)
                extend_vec_(to_, [_x.copy() for _x in vec_all_(Field_(self, 'ahead'))])
                clear_vec_(Field_(self, 'ahead'))
                push_vec_(to_, done.act.copy())
                leaves = done.leaves
                chosen_ = leaves and s.isWhenOpen()
        self.leave()
        return leaves

    def pass__Step(self, step_, to_):
        unread = Box_(None)
        _t_176 = step_
        def _fn_175(s, e):
            if (of := e) is not None:
                if (name := of.is_.get('name')) is not None:
                    if (x := self.find(name.name)) is not None:
                        if not x.read:
                            push_vec_(unread, x)
                        x.read = True
            if (of := s) is not None:
                if (left := of.is_.get('break_')) is not None:
                    if (label := self.labelOf(left.name)) is not None:
                        label.passed = True
            return 0
        _t_176.walk(_fn_175)
        at = step_.at
        for x in (unread.v or ()):
            if not x.param and same_1(x.global_, None):
                push_vec_(to_, DoSay(x.kLocal().asValue(x.t, at)).asAct(at))

    def step__Step(self, s, at):
        if (x := s.is_.get('if_')) is not None:
            return self.step__If(x, at)
        if (x := s.is_.get('for_')) is not None:
            return self.step__For(x, at)
        if (x := s.is_.get('loop_')) is not None:
            return self.step__Loop(x, at)
        if (x := s.is_.get('stepping')) is not None:
            return self.step__Stepping(x, at)
        if (x := s.is_.get('block_')) is not None:
            return self.step__Block(x, at)
        if (x := s.is_.get('defer_')) is not None:
            return self.step__Deferred(x, at)
        if (x := s.is_.get('unsafe_')) is not None:
            return self.step__Unsafe(x, at)
        if (x := s.is_.get('break_')) is not None:
            return self.step__Break(x, at)
        if (x := s.is_.get('yield_')) is not None:
            return self.step__Yield(x, at)
        if (x := s.is_.get('return_')) is not None:
            return self.step__Return(x, at)
        if (x := s.is_.get('tail_')) is not None:
            return self.step__Tail(x, at)
        if (x := s.is_.get('throw_')) is not None:
            return self.step__Throw(x, at)
        if (x := s.is_.get('const_')) is not None:
            return self.step__Const(x, at)
        if (x := s.is_.get('names_')) is not None:
            return self.step__Names(x, at)
        if (x := s.is_.get('assign_')) is not None:
            return self.step__Assign(x, at)
        if (x := s.is_.get('say_')) is not None:
            return self.step__Say(x, at)
        if (x := s.is_.get('otherwise_')) is not None:
            return self.step__Otherwise(x, at)
        fatal(b'sk: a Step of none')

    def step__If(self, s, at):
        if s.word == b'when':
            return self.choice_2(s, at)
        named_ = None
        then = Box_(None)
        other = Box_(None)
        test = self.value(s.test)
        if (name := s.name) is not None:
            v = test.some()
            if not v.t.kind == 7:
                got = self.chosen(b'value', s.test.at, [], self.concrete(v), [])
                self.resolved(got)
                if not got.t.kind == 7 or got.throws_ or got.isYielding():
                    raise Thrown_(Err.make_2(s.test.at.error_5(b'an if asks for a ?T, and this is a %: %', [got.t.said(), got.callee_().fn_.said()])))
                v = got
            test = v
            x = self.fresh(name, v.t.to())
            named_ = x
            leaves = self.bound([x], s.body, then)
        else:
            test = test.truth()
            leaves = self.block_(s.body, then)
        if (body := s.otherwise) is not None:
            others = self.block_(body, other)
        else:
            others = False
        made = DoIf(named=named_, test=test, then=then.v, other=other.v)
        return Done(made.asAct(at), leaves and others)

    def choice_2(self, s, at):
        body = Box_(None)
        right = self.knows(s.test)
        if right:
            leaves = self.block_(s.body, body)
        else:
            self.pass__Body(s.body, body)
            leaves = False
        if (other := s.otherwise) is not None:
            if right:
                self.pass__Body(other, body)
            else:
                leaves = self.block_(other, body)
        made = DoBlock(name=b'_', label=None, body=body.v)
        return Done(made.asAct(at), leaves)

    def knows(self, e):
        return self.knows_2(e, b'a when')

    def knows_2(self, e, who):
        if (of := e.is_.get('within')) is not None:
            return self.knows_2(of.of, who)
        if (of := e.is_.get('unary')) is not None:
            if of.op == b'not':
                return not self.knows_2(of.of, who)
        if (of := e.is_.get('binary')) is not None:
            if of.op == b'and':
                return self.knows_2(of.left, who) and self.knows_2(of.right, who)
            if of.op == b'or':
                return self.knows_2(of.left, who) or self.knows_2(of.right, who)
            if self.isType(of.left) or self.isType(of.right):
                if of.op != b'==' and of.op != b'!=':
                    raise Thrown_(Err.make_2(e.at.error_2(b'of two types % asks == or !=', who)))
                is_ = self.typeSaid(of.left, who) is self.typeSaid(of.right, who)
                return is_ == (of.op == b'==')
        v = self.value(e).truth()
        if (n := None if v.known is None else v.known.copy()) is None:
            raise Thrown_(Err.make_2(e.at.error_7([b'% asks what the compiler knows: a flag, sk.wasm, a const, ', b"the size of a number's type, or which type one is"], who)))
        return not n.copy().isZero()

    def isType(self, e):
        if (of := e.is_.get('name')) is None:
            return False
        return self.letters.has(of.name) or has_map_(Field_(G, 'PLAIN'), of.name) or has_map_(Field_(self.p, 'records'), of.name) or has_map_(Field_(self.p, 'aliases'), of.name)

    def typeSaid(self, e, who):
        if (of := e.is_.get('name')) is None:
            raise Thrown_(Err.make_2(e.at.error_2(b'% asks of a type that has a name', who)))
        none = None
        named_ = Named(name=of.name, args=none).asShape(e.at)
        return self.p.typeOf_2(named_, self.letters)

    def pass__Body(self, b, to_):
        for i in range(len_vec_(Field_(b, 'steps'))):
            self.pass__Step(Field_(b, 'steps').v[i], to_)

    def concrete(self, v):
        if v.isNumber():
            return self.given(v, int_(2), v.at)
        if (item := v.t.iterated()) is not None:
            if item.kind == 12:
                return self.given(v, int_(2).iterOf(v.t.throws_), v.at)
        if (of := v.is_.get('vUntyped')) is not None:
            return self.unplaced(v, of)
        if v.t.kind == 14:
            return self.listConcrete(v)
        if v.t.kind == 13 or v.t.kind == 15:
            raise Thrown_(Err.make_2(v.at.error(b'which type is this of? Say it, T(...)')))
        return v

    def given(self, v, t, at):
        return self.given_2(v, t, at, True)

    def given_2(self, v, t, at, widen):
        v.some()
        got_ = self.fitted(v, t, widen)
        _got_177 = got_
        if _got_177 is None:
            raise Thrown_(Err.make_2(at.error(self.misfit(v, t))))
        return _got_177

    def misfit(self, v, t):
        s = v.t
        if s.kind == 12 and t.kind == 0:
            return filled_5(b'% is no %', [v.numbers().leastOut(t).said(), t.said()])
        if s.kind == 0 and t.kind == 0:
            return filled_5(b'this is a %, and a % is needed: say %(...)', [s.said(), t.said(), t.said()])
        if s.kind == 7 and t is s.to():
            return filled([b'this is a %, which may be none, and a % is needed: if x = ', b'..., or an else'], [s.said(), t.said()])
        if (of := v.is_.get('vUntyped')) is not None:
            return filled_5(b'this is %, and a % is needed', [self.saidOf(of), t.said()])
        if (of := v.is_.get('vNamed')) is not None:
            if t.there().kind == 10:
                if (fns := get_map_(Field_(self.p, 'functions'), of)) is not None:
                    for f in (Field_(fns, 'of').v or ()):
                        if f.unsafe_:
                            return filled_2(b'% is @unsafe: wrap it in a fn(...) with unsafe', of)
        return filled_5(b'this is %, and a % is needed', [s.article(), t.said()])

    def saidOf(self, of):
        b = Box_(None)
        f = Fmt.make_2(b)
        _u_178 = f.out(b'fn(')
        for i in range(len_vec_(Field_(of.head, 'params'))):
            if i != 0:
                _u_179 = f.out(b', ')
            if (name := Field_(of.head, 'params').v[i].name) is not None:
                _u_180 = f.out(name.text)
            if (shape := None if Field_(of.head, 'params').v[i].of is None else Field_(of.head, 'params').v[i].of.copy()) is not None:
                _u_181 = f.out(b': ').out_8(self.p.typeOf_2(shape, self.letters))
        _u_182 = f.out(b') throws' if of.head.throws_ else b')')
        if (shape := None if of.head.result is None else of.head.result.copy()) is not None:
            _u_183 = f.out(b' -> ').out_8(self.p.typeOf_2(shape, self.letters))
        return bytes(buf_all_(b))

    def unplaced(self, v, e):
        says_ = self.saysOf(e)
        params = Box_(None)
        for i in range(len_vec_(Field_(e.head, 'params'))):
            if (name := Field_(e.head, 'params').v[i].name) is not None:
                if (t := Field_(says_, 'types').v[i + 1]) is None:
                    raise Thrown_(Err.make_2(name.error_5(b'what is %? Nothing says it here: fn(%: T)', [name.text, name.text])))
                push_vec_(params, t)
        return self.lambda_(v, e, vec_all_(params), Field_(says_, 'types').v[0], e.head.throws_)

    def listConcrete(self, v):
        if len_vec_(Field_(v, 'of')) == 0:
            raise Thrown_(Err.make_2(v.at.error(b'an empty list has no type here')))
        types = Box_(None)
        for item in (Field_(v, 'of').v or ()):
            there_ = False
            for t in (types.v or ()):
                there_ = there_ or t is item.t
            if not there_:
                push_vec_(types, item.t)
        if len_vec_(types) == 1 and types.v[0].kind == 12:
            return self.given(v, int_(2).array(len_vec_(Field_(v, 'of'))), v.at)
        if len_vec_(types) == 1 and types.v[0].kind == 14:
            first = self.listConcrete(Field_(v, 'of').v[0])
            return self.given(v, first.t.array(len_vec_(Field_(v, 'of'))), v.at)
        ways_ = Box_(None)
        for t in (types.v or ()):
            if not t.kind == 12 and not t.kind == 13 and not t.kind == 14 and not t.kind == 15 and not t.kind == 16:
                push_vec_(ways_, t)
        count = len_vec_(ways_)
        for i in range(count):
            if not ways_.v[i].kind == 7:
                push_vec_(ways_, ways_.v[i].maybe())
        for t in (ways_.v or ()):
            right = True
            for item in (Field_(v, 'of').v or ()):
                right = right and item.goes(t)
            if right:
                return self.given(v, t.array(len_vec_(Field_(v, 'of'))), v.at)
        if count == 0:
            raise Thrown_(Err.make_2(v.at.error(b'which type is this list of?')))
        def _fn_184(f):
            for i in range(len_vec_(types)):
                if i != 0:
                    _u_185 = f.out(b' and ')
                _u_186 = f.out(types.v[i].article())
        parts = fmtStr(_fn_184)
        raise Thrown_(Err.make_2(v.at.error_2(b'this list has %: of which type is it?', parts)))

    def resolved(self, v):
        if (of := v.pendingOf()) is not None:
            raise Thrown_(Err.make_2(v.at.error_2(b'% calls itself: say its return type, -> T', of.fn_.name)))

    def fresh(self, at, t):
        self.enter()
        made = self.declared(at, t)
        pop_vec_(Field_(self, 'scopes'))
        return made

    def bound(self, vars_, body, to_):
        self.enter()
        scope = Field_(self, 'scopes').v[len_vec_(Field_(self, 'scopes')) - 1]
        for x in vars_:
            if x.name != b'_':
                push_vec_(Field_(scope, 'of'), x)
        leaves = self.block_(body, to_)
        self.leave()
        return leaves

    def leave(self):
        if (scope := pop_vec_(Field_(self, 'scopes'))) is None:
            return
        for x in (Field_(scope, 'of').v or ()):
            if not x.read and not x.param:
                raise Thrown_(Err.make_2(x.at.error_2(b'% is never read', x.name)))

    def step__For(self, s, at):
        return self.each(s, at).done()

    def each(self, s, at):
        first = s.of.at
        of = self.value_2(s.of, None, 2).some()
        if of.t.kind == 14:
            for i in range(len_vec_(Field_(of, 'of'))):
                if not Field_(of, 'of').v[i].isNumber() and not Field_(of, 'of').v[i].t.kind == 13:
                    Field_(of, 'of').v[i] = self.concrete(Field_(of, 'of').v[i])
        if of.t.iterated() is not None:
            of = self.concrete(of)
        elif not of.isYielding():
            of = self.chosen(b'each', first, [], of, [])
            self.resolved(of)
            if not of.isYielding() and same_1(of.t.iterated(), None):
                if (by := of.callOf()) is not None:
                    what = by.fn_.said()
                else:
                    what = b''
                raise Thrown_(Err.make_2(first.error_2(b'% yields nothing', what)))
        if of.throws_ or not same_1(of.t.iterated(), None) and of.t.throws_:
            self.passes(of)
        item = orElse(of.t.iterated(), of.t)
        types = Box_(None)
        if len_vec_(Field_(s, 'names')) == 1:
            push_vec_(types, item)
        elif item.kind == 9:
            extend_vec_(types, vec_all_(Field_(item, 'of')))
        if not len_vec_(types) == len_vec_(Field_(s, 'names')):
            raise Thrown_(Err.make_2(Field_(s, 'names').v[0].error_5(b'a for is given a % here, not % values', [item.said(), num_1(len_vec_(Field_(s, 'names'))).said()])))
        for i in range(len_vec_(Field_(s, 'names'))):
            if Field_(s, 'names').v[i].text != b'_':
                for j in range(i):
                    if Field_(s, 'names').v[i].text == Field_(s, 'names').v[j].text:
                        raise Thrown_(Err.make_2(Field_(s, 'names').v[i].error_2(b'% is there already', Field_(s, 'names').v[i].text)))
        made = DoEach(of=of)
        for i in range(len_vec_(Field_(s, 'names'))):
            x = self.fresh(Field_(s, 'names').v[i], types.v[i])
            x.fixed = True
            push_vec_(Field_(made, 'named'), x)
        self.bound(vec_all_(Field_(made, 'named')), s.body, Field_(made, 'body'))
        return made.asAct(at)

    def passes(self, v):
        if self.frame().autoThrows:
            self.frame().threw = True
            return
        if not self.flies():
            if self.frame().deferred:
                raise Thrown_(Err.make_2(v.at.error_2(b'% throws, and a defer does not: an else takes the error', v.callee())))
            raise Thrown_(Err.make_2(v.at.error_5(b'% throws, and % does not say so: an else takes the error', [v.callee(), self.frame().name])))

    def frame(self):
        return Field_(self, 'frames').v[len_vec_(Field_(self, 'frames')) - 1]

    def flies(self):
        frame = self.frame()
        if frame.deferred:
            return False
        if frame.throws_:
            return True
        if frame.gather:
            frame.throws_ = True
            return True
        return False

    def step__Loop(self, s, at):
        test = None
        if (e := None if s.test is None else s.test.copy()) is not None:
            test = self.value(e).truth()
        body = Box_(None)
        _u_187 = self.block_(s.body, body)
        return Done(DoLoop(test=test, body=body.v).asAct(at), same_1(test, None))

    def step__Stepping(self, s, at):
        body = Box_(None)
        steps = Box_(None)
        if self.block_(s.body, body):
            raise Thrown_(Err.make_2(at.error(b'this step is never done: what is under it always leaves')))
        for i in range(len_vec_(Field_(s, 'steps'))):
            one_ = Field_(s, 'steps').v[i]
            done = self.step__Step(one_, one_.at)
            extend_vec_(steps, [_x.copy() for _x in vec_all_(Field_(self, 'ahead'))])
            clear_vec_(Field_(self, 'ahead'))
            if (x := done.act.is_.get('doLocal')) is not None:
                raise Thrown_(Err.make_2(x.named.at.error_2(b'a step names nothing: % is to be there before it', x.named.at.text)))
            push_vec_(steps, done.act.copy())
        changed = Box_(None)
        collectStepMut(vec_all_(steps), changed)
        if len_vec_(changed) != 0:
            forbidStepMut(vec_all_(body), vec_all_(changed))
        return DoStep(body=body.v, steps=steps.v).asAct(at).done()

    def step__Block(self, s, at):
        body = Box_(None)
        if s.name == b'_' or len(s.name) == 0:
            leaves = self.block_(s.body, body)
            return Done(DoBlock(name=s.name, label=None, body=body.v).asAct(at), leaves)
        label = newLabel(False, None)
        leaves = self.labelled(s.name, s.body, at, label, body)
        if label.used:
            return DoBlock(name=s.name, label=label, body=body.v).asAct(at).done()
        if not label.passed:
            raise Thrown_(Err.make_2(at.error_2(b'no break is of %', s.name)))
        made = DoBlock(name=s.name, label=None, body=body.v)
        return Done(made.asAct(at), leaves)

    def labelled(self, name, b, at, label, to_):
        if len(name) != 0:
            if self.labelOf(name) is not None:
                raise Thrown_(Err.make_2(at.error_2(b'a block % is around this one', name)))
            if self.find(name) is not None:
                raise Thrown_(Err.make_2(at.error_2(b"% is there already: a block's name is of nothing else", name)))
        push_vec_(Field_(self, 'labels'), Labelled(name, label))
        leaves = self.block_(b, to_)
        cut_vec_(Field_(self, 'labels'), len_vec_(Field_(self, 'labels')) - 1)
        return leaves

    def step__Deferred(self, s, at):
        frame = self.frame()
        wasDeferred = frame.deferred
        wasThrows = frame.throws_
        labels = Box_(None)
        swap_box_(labels, Field_(self, 'labels'))
        frame.deferred = True
        frame.throws_ = False
        body = Box_(None)
        _u_188 = self.block_(s.body, body)
        frame.deferred = wasDeferred
        frame.throws_ = wasThrows
        swap_box_(labels, Field_(self, 'labels'))
        return DoDefer(body=body.v).asAct(at).done()

    def step__Unsafe(self, s, at):
        frame = self.frame()
        wasUnsafe = frame.inUnsafe
        frame.inUnsafe = True
        body = Box_(None)
        leaves = self.block_(s.body, body)
        frame.inUnsafe = wasUnsafe
        return Done(DoBlock(name=b'', label=None, body=body.v).asAct(at), leaves)

    def step__Break(self, s, at):
        label = self.left(s, at)
        if (e := None if s.value is None else s.value.copy()) is not None:
            return self.give(label, self.value_3(e, label.want), at)
        label.used = True
        return Done(DoBreak(label=label, value=None).asAct(at), True)

    def left(self, s, at):
        _got_189 = self.labelOf(s.name)
        if _got_189 is None:
            raise Thrown_(Err.make_2(at.error_2(b'no block % is around this', s.name)))
        return _got_189

    def value_3(self, e, want):
        return self.value_2(e, want, 0)

    def give(self, label, of, at):
        v = of.some()
        if (t := label.want) is not None:
            v = self.given(v, t, v.at)
        elif v.t.kind == 15:
            v = self.functionOf(v)
        elif not v.t.kind == 12 and not v.t.kind == 13:
            v = self.concrete(v)
        made = DoBreak(label=label, value=v)
        label.used = True
        push_vec_(Field_(label, 'gives'), made)
        return Done(made.asAct(at), True)

    def functionOf(self, v):
        if (name := v.is_.get('vNamed')) is None:
            return v
        fns = orElse(get_map_(Field_(self.p, 'functions'), name), Fns())
        for f in (Field_(fns, 'of').v or ()):
            if f.yields:
                raise Thrown_(Err.make_2(v.at.error_2(b'% yields: it is what a for goes through', name)))
        if not len_vec_(Field_(fns, 'of')) == 1 or len_vec_(Field_(Field_(fns, 'of').v[0], 'letters')) != 0:
            raise Thrown_(Err.make_2(v.at.error_2(b'which % is this? Give it a type', name)))
        f = Field_(fns, 'of').v[0]
        if f.foreign:
            raise Thrown_(Err.make_2(v.at.error_2(b'% is made by the compiler: wrap it in a fn(...)', name)))
        if f.unsafe_:
            raise Thrown_(Err.make_2(v.at.error_2(b'% is @unsafe: wrap it in a fn(...) with unsafe', name)))
        if f.inferred:
            if len_vec_(Field_(f, 'instances')) != 0:
                self.p.ensureResolved(Field_(f, 'instances').v[0], v.at)
        return self.given(v, f.result.function(vec_all_(Field_(f, 'params')), f.throws_), v.at)

    def wholeOf(self, t, body):
        if (x := self.of) is None:
            return
        maybeLacks = self.p.lacks(t)
        if (lacks_ := maybeLacks) is None:
            return
        f = x.fn_
        if (first := Field_(f, 'names').v[0]) is None:
            return
        name = first.text
        fields = self.p.fieldsOf(t)
        left = Box_(None)
        if t.kind == 5:
            if len_vec_(Field_(fields, 'names')) != 0:
                push_vec_(left, Field_(fields, 'names').v[0])
        else:
            for i in range(len_vec_(Field_(fields, 'names'))):
                if self.p.lacks(Field_(fields, 'types').v[i]) is not None:
                    push_vec_(left, Field_(fields, 'names').v[i])
        if len_vec_(left) == 0:
            return
        for i in range(len_vec_(Field_(body, 'steps'))):
            if len_vec_(left) != 0:
                s = Field_(body, 'steps').v[i]
                while True:
                    if (of := s.is_.get('assign_')) is not None:
                        if of.op == b'=':
                            if (field := of.to.is_.get('field')) is not None:
                                field = Box_(field)
                                if (to_ := field.v.of.is_.get('name')) is not None:
                                    if to_.name == name:
                                        if not of.value.mentions(name):
                                            _t_191 = left
                                            def _fn_190(y, *, field=field):
                                                return y.v != field.v.name
                                            only_box_(_t_191, _fn_190)
                                            break
                            elif (star := of.to.is_.get('unary')) is not None:
                                if star.op == b'*':
                                    if (to_ := star.of.is_.get('name')) is not None:
                                        if to_.name == name:
                                            if not of.value.mentions(name):
                                                clear_vec_(left)
                                                break
                    if (say := s.is_.get('say_')) is not None:
                        if (call := say.value.is_.get('call')) is not None:
                            if call.name == b'construct':
                                target = None
                                start = 0
                                if (onExpr := None if call.on is None else call.on.copy()) is not None:
                                    target = onExpr.copy()
                                elif len_vec_(Field_(call.args, 'of')) != 0:
                                    firstArg = Field_(call.args, 'of').v[0]
                                    if (u := firstArg.is_.get('unary')) is not None:
                                        if u.op == b'&':
                                            target = u.of.copy()
                                        else:
                                            target = firstArg.copy()
                                    else:
                                        target = firstArg.copy()
                                    start = 1
                                if (tgt := None if target is None else target.copy()) is not None:
                                    clean = True
                                    for j in range(start, len_vec_(Field_(call.args, 'of'))):
                                        if Field_(call.args, 'of').v[j].mentions(name):
                                            clean = False
                                    if clean:
                                        if (field := tgt.is_.get('field')) is not None:
                                            field = Box_(field)
                                            if (to_ := field.v.of.is_.get('name')) is not None:
                                                if to_.name == name:
                                                    _t_193 = left
                                                    def _fn_192(y, *, field=field):
                                                        return y.v != field.v.name
                                                    only_box_(_t_193, _fn_192)
                                                    break
                                        elif (to_ := tgt.is_.get('name')) is not None:
                                            if to_.name == name:
                                                clear_vec_(left)
                                                break
                    if s.mentions(name) or s.mentions(None):
                        raise Thrown_(Err.make_2(s.first.error_8([b'%.% is said before this: it is of zeros, and % has ', b'none'], [name, left.v[0], lacks_])))
                    break
        if len_vec_(left) != 0:
            raise Thrown_(Err.make_2(f.at.error_5(b'this construct never says %.%, which there are no zeros of: %', [name, left.v[0], lacks_])))

    def finishFrame(self, frame, at, yields):
        if yields:
            if len_vec_(Field_(frame, 'yields')) == 0:
                raise Thrown_(Err.make_2(at.error_5(b'% says what it yields: fn %(...) -> T', [frame.name, frame.name])))
            values = Box_(None)
            for y in (Field_(frame, 'yields').v or ()):
                push_vec_(values, y.value)
            t = at.agreedValues(vec_all_(values), b'this function yields', b'which type is null of here? Say it: -> ?T', b'-> T', False)
            if t.kind == 12:
                t = int_(2)
            if t is nothing() or t is basic(17):
                raise Thrown_(Err.make_2(at.error_5(b'% says what it yields: fn %(...) -> T', [frame.name, frame.name])))
            for y in (Field_(frame, 'yields').v or ()):
                y.value = self.given(y.value, t, y.value.at)
            self.p.sound(t, at)
            return t
        if len_vec_(Field_(frame, 'returns')) == 0 and len_vec_(Field_(frame, 'tails')) == 0:
            if frame.autoThrows and same_1(frame.bare, None):
                return basic(17)
            return nothing()
        values = Box_(None)
        for r in (Field_(frame, 'returns').v or ()):
            if (v := r.value) is not None:
                push_vec_(values, v)
        for tl in (Field_(frame, 'tails').v or ()):
            push_vec_(values, tl.value)
        t = at.agreedValues(vec_all_(values), b'this function gives', b'which type is null of here? Say it: -> ?T', b'-> T', False)
        if t.kind == 12:
            t = int_(2)
        if (bare := frame.bare) is not None:
            if not t is nothing():
                raise Thrown_(Err.make_2(bare.error_5(b'% gives a %', [frame.name, t.said()])))
        for r in (Field_(frame, 'returns').v or ()):
            if (v := r.value) is not None:
                r.value = self.given(v, t, v.at)
        for tl in (Field_(frame, 'tails').v or ()):
            if not tl.value.t is t:
                raise Thrown_(Err.make_2(tl.at.error_5(b'a tail call gives what % does, a %: this is a %', [frame.name, t.said(), tl.value.t.said()])))
        self.p.sound(t, at)
        return t

    def step__Yield(self, s, at):
        frame = self.frame()
        if frame.deferred:
            raise Thrown_(Err.make_2(at.error(b'a defer does not yield')))
        if frame.constBlock:
            raise Thrown_(Err.make_2(at.error(b'a const block does not yield')))
        if frame.gather:
            v = self.value(s.value).some()
            if not v.isNumber():
                v = self.concrete(v)
            made = DoYield(value=v, stop=None)
            frame.puts = made
            return made.asAct(at).done()
        return self.yields(self.value_3(s.value, frame.result), at)

    def yields(self, of, at):
        if not self.frame().named:
            raise Thrown_(Err.make_2(at.error(b'what yields has a name: fn f(...) -> T')))
        frame = self.frame()
        if (t := frame.result) is not None:
            v = self.given(of, t, of.at)
            return DoYield(value=v, stop=None).asAct(at).done()
        v = of.some()
        if v.t.kind == 15:
            v = self.functionOf(v)
        elif not v.t.kind == 12 and not v.t.kind == 13:
            v = self.concrete(v)
        made = DoYield(value=v, stop=None)
        push_vec_(Field_(frame, 'yields'), made)
        return made.asAct(at).done()

    def step__Return(self, s, at):
        frame = self.frame()
        if frame.deferred:
            raise Thrown_(Err.make_2(at.error(b'a defer does not return')))
        if frame.constBlock:
            raise Thrown_(Err.make_2(at.error(b'a const block does not return')))
        if (e := None if s.value is None else s.value.copy()) is None:
            if (t := frame.result) is not None:
                if not t is nothing() and not self.isYielding():
                    raise Thrown_(Err.make_2(at.error_5(b'% gives a %', [frame.name, t.said()])))
            if frame.result is None and frame.bare is None:
                frame.bare = at
            if (lbl := frame.inlineTo) is not None:
                lbl.used = True
                return Done(DoBreak(label=lbl, value=None).asAct(at), True)
            return Done(DoReturn(value=None).asAct(at), True)
        self.gives(at)
        by = 3 if same_1(frame.result, None) and frame.named else 0
        return self.returns(self.value_2(e, frame.result, by), at)

    def isYielding(self):
        if (x := self.of) is not None:
            return x.fn_.yields and Field_(self, 'frames').v[len_vec_(Field_(self, 'frames')) - 1].named
        return False

    def gives(self, at):
        frame = self.frame()
        if self.isYielding():
            raise Thrown_(Err.make_2(at.error_2(b'% yields what it gives: its return has no value', frame.name)))
        if (t := frame.result) is not None:
            if t.kind == 17:
                raise Thrown_(Err.make_2(at.error_2(b'% gives nothing', frame.name)))

    def returns(self, v, at):
        frame = self.frame()
        if (lbl := frame.inlineTo) is not None:
            lbl.used = True
            if (t := frame.result) is not None:
                got = self.given(v, t, v.at)
            else:
                g = v.some()
                if g.t.kind == 15:
                    g = self.functionOf(g)
                elif not g.t.kind == 12 and not g.t.kind == 13:
                    g = self.concrete(g)
                got = g
            br = DoBreak(label=lbl, value=got)
            push_vec_(Field_(lbl, 'gives'), br)
            return Done(br.asAct(at), True)
        if (t := frame.result) is not None:
            got = self.given(v, t, v.at)
            return Done(DoReturn(value=got).asAct(at), True)
        if frame.autoThrows:
            if v.t.kind == 17:
                return Done(DoSay(v).asAct(at), True)
            if v.t is nothing():
                if frame.bare is None:
                    frame.bare = at
                steps = Box_(None)
                push_vec_(steps, DoSay(v).asAct(at))
                push_vec_(steps, DoReturn(value=None).asAct(at))
                return Done(DoBlock(name=b'_', label=None, body=steps.v).asAct(at), True)
        got = v.some()
        if got.t.kind == 15:
            got = self.functionOf(got)
        elif not got.t.kind == 12 and not got.t.kind == 13 and not got.t.kind == 18:
            got = self.concrete(got)
        made = DoReturn(value=got)
        push_vec_(Field_(frame, 'returns'), made)
        return Done(made.asAct(at), True)

    def step__Tail(self, s, at):
        frame = self.frame()
        if frame.deferred:
            raise Thrown_(Err.make_2(at.error(b'a defer has no tail call')))
        if frame.constBlock:
            raise Thrown_(Err.make_2(at.error(b'a const block has no tail call')))
        if frame.gather:
            raise Thrown_(Err.make_2(at.error(b'what a for gives yields: no call is the last')))
        if not same_1(frame.inlineTo, None):
            raise Thrown_(Err.make_2(at.error(b'a function with an Int parameter has no tail call')))
        if frame.named:
            if (x := self.of) is None:
                fatal(b'shiton: a tail of nobody')
            if x.fn_.yields:
                raise Thrown_(Err.make_2(at.error_2(b'% yields: no call is the last', x.fn_.name)))
        by = 4 if same_1(frame.result, None) else 1
        v = self.value_2(s.value, None, by)
        if same_1(v.is_.get('vCall'), None) and same_1(v.is_.get('vThrough'), None):
            raise Thrown_(Err.make_2(at.error(b'tail is of a call')))
        if frame.throws_ and not v.throws_:
            raise Thrown_(Err.make_2(at.error_2(b'% throws, and what it calls last does not', frame.name)))
        if v.throws_ and not frame.throws_:
            self.passes(v)
        if (t := frame.result) is not None:
            if not v.t is t:
                raise Thrown_(Err.make_2(at.error_5(b'a tail call gives what % does, a %: this is a %', [frame.name, t.said(), v.t.said()])))
        else:
            push_vec_(Field_(frame, 'tails'), Tails(at, v))
        return Done(DoTail(v).asAct(at), True)

    def step__Throw(self, s, at):
        return self.throws_(self.value(s.value), at)

    def throws_(self, of, at):
        if self.frame().deferred:
            raise Thrown_(Err.make_2(at.error(b'a defer does not throw')))
        if not self.flies():
            raise Thrown_(Err.make_2(at.error_2(b'% does not say it throws', self.frame().name)))
        v = self.toThrown(of, self.p.thrownType(), of.at)
        return Done(DoThrow(v).asAct(at), True)

    def toThrown(self, of, want, at):
        if (got := self.fitted(of, want, True)) is not None:
            return got
        if want.isRecord():
            makers = self.p.constructOverloads(want.name, at)
            fns = Fns()
            for f in (Field_(makers, 'of').v or ()):
                if f.maker == 0 and not f.throws_:
                    push_vec_(Field_(fns, 'of'), f)
            if len_vec_(Field_(fns, 'of')) != 0:
                given_ = [kMade(want).asValue(want.pointer(True), at), of.some()]
                one_ = self.choice(want.name, at, fns, given_, None, [])
                got = self.p.instance(one_.f, one_.letters, at).kConstruct().asValue(want, at)
                extend_vec_(Field_(got, 'of'), vec_all_(Field_(one_, 'values'))[1:])
                return got
        return self.given(of, want, at)

    def step__Const(self, s, at):
        name = s.name.text
        s.name.isNamed()
        if not isCamelCase(name) and not isUpperSnake(name):
            raise Thrown_(Err.make_2(s.name.error_2(b'% is not camelCase or UPPER_SNAKE_CASE', name)))
        if self.find(name) is not None:
            raise Thrown_(Err.make_2(s.name.error_2(b'% is there already', name)))
        if self.labelOf(name) is not None:
            raise Thrown_(Err.make_2(s.name.error_2(b'% is the name of a block around this', name)))
        v = self.value(s.value).some()
        if v.t.kind == 14 or not same_1(v.is_.get('vUntyped'), None):
            v = self.concrete(v)
        if not v.isConstant():
            raise Thrown_(Err.make_2(s.value.at.error(b"a const's value is one the compiler knows")))
        t = v.t
        if t.kind == 13 or t.kind == 14 or t.kind == 15:
            raise Thrown_(Err.make_2(s.name.error_5(b'which type is % of? Say it, const % = T(...)', [name, name])))
        self.p.sound(t, s.name)
        self.p.count += 1
        gname = filled_5(b'c%__%', [num_1(self.p.count).said(), name])
        g = Global_(name=gname, at=s.name, fixed=True, t=t, value=v)
        put_map_(Field_(self.p, 'globals_'), gname, g)
        if (pr := self.p.probe) is not None:
            push_vec_(Field_(pr, 'globalKeys'), gname)
        made = variable(name, t, s.name, self.depth())
        made.fixed = True
        made.global_ = g
        push_vec_(Field_(Field_(self, 'scopes').v[len_vec_(Field_(self, 'scopes')) - 1], 'of'), made)
        body = None
        return Done(DoBlock(name=b'_', label=None, body=body).asAct(at), False)

    def step__Names(self, s, at):
        return self.apart(s, at, self.value(s.value).some()).done()

    def apart(self, s, at, v):
        if not v.t.kind == 9 or not len_vec_(Field_(v.t, 'of')) == len_vec_(Field_(s, 'names')):
            raise Thrown_(Err.make_2(at.error_5(b'this is a %, and is given to % names', [v.t.said(), num_1(len_vec_(Field_(s, 'names'))).said()])))
        made = DoNames(value=v)
        for i in range(len_vec_(Field_(s, 'names'))):
            name = Field_(s, 'names').v[i]
            if self.find(name.text) is not None:
                raise Thrown_(Err.make_2(name.error_2(b'% is there already: a value of several is given to new names', name.text)))
            t = Field_(v.t, 'of').v[i]
            act = self.new_(name, t, kGot().asValue(t, name))
            if (local := act.is_.get('doLocal')) is not None:
                push_vec_(Field_(made, 'named'), local.named)
        return made.asAct(at)

    def new_(self, at, t, given_):
        return DoLocal(self.declared(at, t), given_).asAct(at)

    def step__Assign(self, s, at):
        e = s.value
        if s.op == b'=':
            if (name := s.to.is_.get('name')) is not None:
                if self.isNew(name.name):
                    v = self.value(e).some()
                    v = self.functionOf(v) if v.t.kind == 15 else self.concrete(v)
                    return self.new_(s.to.at, v.t, v).done()
                if name.name == b'_':
                    v = self.concrete(self.value(e).some())
                    return self.new_(s.to.at, v.t, v).done()
        if s.op == b'=':
            return self.assign(s.to, e, None, at)
        if (idx := s.to.unwrapped().is_.get('index')) is not None:
            name = s.to.rootOf()
            if (of := name) is not None:
                x = self.find(of)
            else:
                x = None
            if (of := x) is not None:
                was = of.read
            else:
                was = False
            v = self.value(idx.of).some()
            i = self.value(idx.index).some()
            t = v.t
            if not t.kind == 8 and not t.isSlice() and not t.kind == 7:
                atFit = Box_(None)
                if (ats := get_map_(Field_(self.p, 'functions'), b'indexAt')) is not None:
                    self.fitting(ats, [v, i], [], True, atFit)
                getFit = Box_(None)
                if len_vec_(atFit) == 0:
                    if (gets := get_map_(Field_(self.p, 'functions'), b'indexGet')) is not None:
                        self.fitting(gets, [v, i], [], True, getFit)
                if len_vec_(atFit) == 0 and len_vec_(getFit) != 0:
                    ahead = Box_(None)
                    base = self.aside(v, ahead)
                    key = self.hoistVal(i, ahead)
                    got = self.chosen(b'indexGet', s.to.at, [key], base, [])
                    self.resolved(got)
                    if got.t is nothing():
                        raise Thrown_(Err.make_2(s.to.at.error(b'an indexGet() of an index gives a value')))
                    if got.isYielding():
                        raise Thrown_(Err.make_2(s.to.at.error(b'an indexGet() of an index yields nothing')))
                    if got.throws_:
                        self.passes(got)
                        got = kRaise().asValue(got.t, s.to.at).with_(got)
                    if (of := got.pendingOf()) is not None:
                        push_vec_(Field_(self.p, 'pending'), PendingCall(got, of))
                    got.numeric(at)
                    op = bytes(s.op[:len(s.op) - 1])
                    shifts = op == b'<<' or op == b'>>'
                    want = None
                    if not shifts:
                        want = got.t
                    rhs = self.value_3(e, want).numeric(at)
                    rhs = self.concrete(rhs) if shifts else self.given(rhs, got.t, rhs.at)
                    if (n := None if rhs.known is None else rhs.known.copy()) is not None:
                        wrong_ = n.below or compare_3(n.size, got.t.count) >= 0 if shifts else n.copy().isZero() and (op == b'/' or op == b'%')
                        if wrong_:
                            raise Thrown_(Err.make_2(at.error_5(b'% % of a %', [s.op, n.copy().said(), got.t.said()])))
                    res = kBinary(op).asValue(got.t, at).with_(got).with_(rhs)
                    put = self.chosen(b'indexPut', at, [key.copied(), res], base.copied(), [])
                    if put.isYielding():
                        raise Thrown_(Err.make_2(at.error(b'an indexPut() of an index yields nothing')))
                    if put.throws_:
                        self.passes(put)
                        put = kRaise().asValue(put.t, at).with_(put)
                    if (of := put.pendingOf()) is not None:
                        push_vec_(Field_(self.p, 'pending'), PendingCall(put, of))
                    push_vec_(ahead, DoSay(put).asAct(at))
                    if len_vec_(ahead) == 1:
                        return Done(ahead.v[0].copy(), put.t.kind == 17)
                    return Done(DoBlock(name=b'_', label=None, body=ahead.v).asAct(at), put.t.kind == 17)
            place = self.checkPlace(self.indexed(v, i, idx.index.at, s.to.at), name, x, was, s.to.at)
            want = None
            if s.op != b'<<=' and s.op != b'>>=':
                want = place.t
            return self.change(place, s.op, self.value_3(e, want), at).done()
        place = self.target(s.to)
        t = place.t
        want = None
        if s.op != b'<<=' and s.op != b'>>=':
            want = t
        return self.change(place, s.op, self.value_3(e, want), at).done()

    def isNew(self, name):
        return name != b'_' and not name.startswith(b'c.') and self.find(name) is None and not has_map_(Field_(self.p, 'globals_'), name)

    def assign(self, to_, rhs, given_, at):
        if (idx := to_.unwrapped().is_.get('index')) is not None:
            name = to_.rootOf()
            if (of := name) is not None:
                x = self.find(of)
            else:
                x = None
            if (of := x) is not None:
                was = of.read
            else:
                was = False
            v = self.value(idx.of).some()
            i = self.value(idx.index).some()
            t = v.t
            if not t.kind == 8 and not t.isSlice() and not t.kind == 7:
                atFit = Box_(None)
                if (ats := get_map_(Field_(self.p, 'functions'), b'indexAt')) is not None:
                    self.fitting(ats, [v, i], [], True, atFit)
                if len_vec_(atFit) != 0:
                    gotAt = self.chosen(b'indexAt', to_.at, [i], v, [])
                    self.resolved(gotAt)
                    if gotAt.isYielding() or gotAt.throws_:
                        raise Thrown_(Err.make_2(to_.at.error_9([b'an indexAt() of an index gives a pointer: it ', b'yields nothing and throws nothing'])))
                    placeExpr = gotAt.behind(to_.at)
                    while True:
                        if (g := given_) is not None:
                            _gives_194 = g
                            break
                        elif (e := rhs) is not None:
                            _gives_194 = self.value_3(e, placeExpr.t).some()
                            break
                        else:
                            fatal(b'shiton: an assign of nothing')
                        break
                    val = _gives_194
                    putFit = Box_(None)
                    if (puts := get_map_(Field_(self.p, 'functions'), b'indexPut')) is not None:
                        self.fitting(puts, [v, i, val], [], True, putFit)
                    if len_vec_(putFit) != 0:
                        both = Box_(None)
                        extend_vec_(both, vec_all_(atFit))
                        extend_vec_(both, vec_all_(putFit))
                        self.unchosen(b'index', at, [v, i, val], True, False, both, Fns())
                    place = self.checkPlace(placeExpr, name, x, was, to_.at)
                    if (e := rhs) is not None:
                        valAt = e.at
                    else:
                        valAt = at
                    return DoAssign(place, self.given(val, place.t, valAt)).asAct(at).done()
                while True:
                    if (g := given_) is not None:
                        _gives_195 = g
                        break
                    elif (e := rhs) is not None:
                        _gives_195 = self.value(e).some()
                        break
                    else:
                        fatal(b'shiton: an assign of nothing')
                    break
                val = _gives_195
                putFit = Box_(None)
                if (puts := get_map_(Field_(self.p, 'functions'), b'indexPut')) is not None:
                    self.fitting(puts, [v, i, val], [], True, putFit)
                if len_vec_(putFit) != 0:
                    got = self.chosen(b'indexPut', at, [i, val], v, [])
                    if got.isYielding():
                        raise Thrown_(Err.make_2(at.error(b'an indexPut() of an index yields nothing')))
                    if got.throws_:
                        self.passes(got)
                        got = kRaise().asValue(got.t, at).with_(got)
                    if (of := got.pendingOf()) is not None:
                        push_vec_(Field_(self.p, 'pending'), PendingCall(got, of))
                    return Done(DoSay(got).asAct(at), got.t.kind == 17)
                all_ = Fns()
                if (puts := get_map_(Field_(self.p, 'functions'), b'indexPut')) is not None:
                    extend_vec_(Field_(all_, 'of'), vec_all_(Field_(puts, 'of')))
                if (ats := get_map_(Field_(self.p, 'functions'), b'indexAt')) is not None:
                    extend_vec_(Field_(all_, 'of'), vec_all_(Field_(ats, 'of')))
                if len_vec_(Field_(all_, 'of')) == 0:
                    raise Thrown_(Err.make_2(to_.at.error_2(b'a % has no index', t.said())))
                none = Box_(None)
                self.unchosen(b'index', at, [v, i, val], True, False, none, all_)
            place = self.checkPlace(self.indexed(v, i, idx.index.at, to_.at), name, x, was, to_.at)
            while True:
                if (g := given_) is not None:
                    _gives_196 = self.given(g, place.t, at)
                    break
                elif (e := rhs) is not None:
                    _gives_196 = self.given(self.value_3(e, place.t), place.t, e.at)
                    break
                else:
                    fatal(b'shiton: an assign of nothing')
                break
            val = _gives_196
            return DoAssign(place, val).asAct(at).done()
        place = self.target(to_)
        while True:
            if (g := given_) is not None:
                _gives_197 = self.given(g, place.t, at)
                break
            elif (e := rhs) is not None:
                _gives_197 = self.given(self.value_3(e, place.t), place.t, e.at)
                break
            else:
                fatal(b'shiton: an assign of nothing')
            break
        val = _gives_197
        return DoAssign(place, val).asAct(at).done()

    def unchosen(self, name, at, given_, on, typed_, fit, all_):
        fns = Box_(None)
        for one_ in (fit.v or ()):
            push_vec_(fns, one_.f)
        if len_vec_(fns) == 0:
            extend_vec_(fns, vec_all_(Field_(all_, 'of')))
        if len_vec_(fns) == 1 and not typed_:
            self.misgiven(name, at, given_, on, fns.v[0])
        def _fn_198(o):
            first = True
            for v in given_:
                if same_2(v.is_.get('vMade'), None):
                    if not first:
                        _u_199 = o.out(b', ')
                    first = False
                    _u_200 = o.out_8(v.t)
        said_ = fmtStr(_fn_198)
        if len_vec_(fit) == 0 and len_vec_(fns) > 16:
            raise Thrown_(Err.make_2(at.error_5(b'no % takes (%)', [name, said_])))
        def _fn_201(o):
            for f in (fns.v or ()):
                _u_202 = o.out(b'\n    ').out(f.said())
        list_ = fmtStr(_fn_201)
        if len_vec_(fit) != 0:
            raise Thrown_(Err.make_2(at.error_5(b'each of these takes (%), and none is of less than the others%', [said_, list_])))
        raise Thrown_(Err.make_2(at.error_5(b'none of these takes (%)%', [said_, list_])))

    def misgiven(self, name, at, given_, on, f):
        if not len_vec_(Field_(f, 'params')) == len(given_):
            while True:
                if len(given_) != 0:
                    if not same_2(given_[0].is_.get('vMade'), None):
                        _gives_203 = 1
                        break
                _gives_203 = 0
                break
                break
            more = _gives_203
            raise Thrown_(Err.make_2(at.error_5(b'% takes %, not %: %', [name, orElse_2(num_1(len_vec_(Field_(f, 'params'))).plus(num_1(more).minus()), num_2(0)).said(), num_1(len(given_) - more).said(), f.said()])))
        letters = Letters()
        for i in range(len(given_)):
            v = given_[i]
            of = Field_(f, 'params').v[i]
            first = i == 0 and on
            asVal = v
            if first:
                mat = Box_(0)
                asIs = v.received(of, mat)
                _got_204 = asIs
                if _got_204 is None:
                    if v.place:
                        raise Thrown_(Err.make_2(at.error_8([b'% changes what it is of, and this is not to be ', b'changed: %'], [name, f.said()])))
                    raise Thrown_(Err.make_2(at.error_2(b'this is nowhere: name it, and then % it', name)))
                asVal = _got_204
            if first and v.t.kind == 7 and not of.kind == 7:
                raise Thrown_(Err.make_2(at.error_2(b'this is a %, which may be none: if x = ..., or an else', v.t.said())))
            if not self.matches_2(asVal, of, letters, None):
                raise Thrown_(Err.make_2(v.at.error_5(b'%, by %', [self.misfit(asVal, of.replaced(letters)), f.said()])))

    def checkPlace(self, place, name, x, was, at):
        while True:
            if (of := x) is not None:
                if (root := place.root) is not None:
                    _gives_205 = root is of
                    break
            _gives_205 = False
            break
            break
        own = _gives_205
        if (of := x) is not None:
            if own:
                of.read = was
        if not place.place:
            if place.is_.tag == 'vVariant':
                raise Thrown_(Err.make_2(at.error(b'a union is changed as a whole: u = U: variant = ...')))
            raise Thrown_(Err.make_2(at.error(b'this is no place to put a value in')))
        if place.changes:
            if (of := place.root) is not None:
                of.changed = True
                for i in range(1, len_vec_(Field_(self, 'frames'))):
                    of.shared = of.shared or of.depth <= Field_(self, 'frames').v[i].depth
            return place
        while True:
            if (of := name) is not None:
                if own or x is None:
                    _gives_206 = of
                    break
            _gives_206 = b'what is behind a *T, with no mut,'
            break
            break
        what = _gives_206
        raise Thrown_(Err.make_2(at.error_2(b'% is not to be changed', what)))

    def indexed(self, v, index, indexAt, at):
        t = v.t
        if t.kind == 8:
            i = self.given(index, int_(6), indexAt)
            if (n := None if i.known is None else i.known.copy()) is not None:
                if compare_3(n.size, t.count) >= 0:
                    raise Thrown_(Err.make_2(indexAt.error_5(b'% of %', [n.copy().said(), num_1(t.count).said()])))
            made = kIndex().asValue(t.to(), at).with_(v).with_(i)
            made.place = v.place
            made.changes = v.changes
            made.root = v.root
            return made
        if t.isSlice():
            i = self.given(index, int_(6), indexAt)
            made = kIndex().asValue(t.to(), at).with_(v).with_(i)
            made.place = True
            made.changes = t.sliceMut()
            return made
        if t.kind == 7:
            raise Thrown_(Err.make_2(at.error_2(b'this is a %, which may be none: if x = ..., or an else', t.said())))
        fns = Fns()
        if (ats := get_map_(Field_(self.p, 'functions'), b'indexAt')) is not None:
            extend_vec_(Field_(fns, 'of'), vec_all_(Field_(ats, 'of')))
        if (gets := get_map_(Field_(self.p, 'functions'), b'indexGet')) is not None:
            extend_vec_(Field_(fns, 'of'), vec_all_(Field_(gets, 'of')))
        if len_vec_(Field_(fns, 'of')) == 0:
            raise Thrown_(Err.make_2(at.error_2(b'a % has no index', t.said())))
        got = self.chosenFrom(b'index', at, fns, [index], v, [])
        self.resolved(got)
        if (by := got.callOf()) is not None:
            if by.fn_.name == b'indexAt':
                if got.isYielding() or got.throws_:
                    raise Thrown_(Err.make_2(at.error_9([b'an indexAt() of an index gives a pointer: it yields ', b'nothing and throws nothing'])))
                return got.behind(at)
        if got.t is nothing():
            raise Thrown_(Err.make_2(at.error(b'an indexGet() of an index gives a value')))
        return got

    def target(self, e):
        name = e.rootOf()
        if (of := name) is not None:
            x = self.find(of)
        else:
            x = None
        if (of := x) is not None:
            was = of.read
        else:
            was = False
        place = self.value(e)
        return self.checkPlace(place, name, x, was, e.at)

    def aside(self, v, ahead):
        while True:
            if v.throws_:
                t = self.p.errorOf(v.t)
                self.p.sound(t, v.at)
                _gives_207 = kCaught().asValue(t, v.at).with_(v)
                break
            elif v.is_.tag == 'vLocal':
                return v
            elif v.place:
                _gives_207 = v.address(v.at)
                break
            else:
                _gives_207 = self.concrete(v)
                break
            break
        of = _gives_207
        self.count += 1
        name = filled_2(b'asked__%', num_1(self.count).said())
        x = variable(name, of.t, v.at, self.depth())
        x.number = self.count
        push_vec_(ahead, DoLocal(x, of).asAct(v.at))
        got = x.kLocal().asValue(x.t, v.at)
        got.place = True
        got.changes = True
        got.root = x
        return got

    def hoistVal(self, v, ahead):
        if v.t.kind >= 12 or not same_2(None if v.known is None else v.known.copy(), None) or not same_1(v.is_.get('vLocal'), None):
            return v
        self.count += 1
        name = filled_2(b'tmp__%', num_1(self.count).said())
        x = variable(name, v.t, v.at, self.depth())
        x.number = self.count
        x.read = True
        push_vec_(ahead, DoLocal(x, v).asAct(v.at))
        got = x.kLocal().asValue(x.t, v.at)
        got.place = True
        got.root = x
        return got

    def change(self, place, op_, of, at):
        if (bits := place.is_.get('vBits')) is not None:
            raise Thrown_(Err.make_2(at.error_2(b'% is some bits: it is given what it is by =', bits)))
        place.numeric(at)
        t = place.t
        op = bytes(op_[:len(op_) - 1])
        shifts = op == b'<<' or op == b'>>'
        v = of.numeric(at)
        v = self.concrete(v) if shifts else self.given(v, t, v.at)
        if (n := None if v.known is None else v.known.copy()) is not None:
            wrong_ = n.below or compare_3(n.size, t.count) >= 0 if shifts else n.copy().isZero() and (op == b'/' or op == b'%')
            if wrong_:
                raise Thrown_(Err.make_2(at.error_5(b'% % of a %', [op_, n.copy().said(), t.said()])))
        return DoChange(place, v, op).asAct(at)

    def step__Say(self, s, at):
        e = s.value.unwrapped()
        if not same_1(e.is_.get('index'), None):
            raise Thrown_(Err.make_2(at.error(b'this says nothing by itself')))
        if (call := e.is_.get('call')) is not None:
            if call.name == b'assert':
                self.asserted(call, e.at)
                empty = None
                return DoBlock(name=b'_', label=None, body=empty).asAct(at).done()
        v = self.value_2(s.value, None, 3)
        if v.is_.tag != 'vCall' and same_2(v.is_.get('vCallOfC'), None) and v.is_.tag != 'vThrough' and v.is_.tag != 'vRaise':
            raise Thrown_(Err.make_2(at.error(b'this says nothing by itself')))
        if (of := v.pendingOf()) is not None:
            push_vec_(Field_(self.p, 'pending'), PendingCall(v, of))
        return Done(DoSay(v).asAct(at), v.t.kind == 17)

    def asserted(self, e, at):
        args = Field_(e.args, 'of')
        if len_vec_(Field_(e, 'types')) != 0 or len_vec_(args) < 1 or len_vec_(args) > 2:
            raise Thrown_(Err.make_2(at.error(b'assert takes a condition, and an optional message string')))
        msg = None
        if len_vec_(args) == 2:
            if not args.v[1].isString():
                raise Thrown_(Err.make_2(args.v[1].at.error(b"assert's message is a string")))
            msg = args.v[1].at.string()
        if not self.knows_2(args.v[0], b'assert'):
            if (text := msg) is not None:
                raise Thrown_(Err.make_2(at.error_2(b'assert failed: %', text)))
            raise Thrown_(Err.make_2(at.error(b'assert failed')))

    def step__Otherwise(self, s, _u_208):
        if (e := s.of.valueOf()) is None:
            fatal(b'shiton: an else of nothing')
        at = s.of.at
        v = self.value_2(e, None, 1)
        throws_ = v.throws_
        may = not throws_ and v.t.kind == 7
        ahead = Box_(None)
        asked = v.some() if may else self.aside(v, ahead)
        test = asked if may else self.valueOf(asked, e.at)
        t = v.t if throws_ else test.t.there()
        made = DoOtherwise(value=test, got=kGot().asValue(t, v.at), cold=throws_)
        then = self.leaving(s.of, made.got, at)
        if (name := s.error) is not None:
            if may:
                raise Thrown_(Err.make_2(name.error(b'null says nothing of why it is')))
            why = self.errorOf(asked, name)
            x = self.fresh(name, why.t)
            push_vec_(Field_(made, 'body'), DoLocal(x, why).asAct(name))
            leaves = self.bound([x], s.body, Field_(made, 'body'))
        else:
            leaves = self.block_(s.body, Field_(made, 'body'))
        if not leaves and same_2(s.of.is_.get('say_'), None):
            raise Thrown_(Err.make_2(s.of.first.error_7([b'this else goes on, and there is no % then: it returns, ', b'throws or breaks'], s.of.nameIn())))
        extend_vec_(Field_(self, 'ahead'), [_x.copy() for _x in vec_all_(ahead)])
        if (of := None if then is None else then.copy()) is not None:
            made.then = of.act.copy()
            return Done(made.asAct(at), of.leaves)
        self.afterElse(s, made)
        return made.asAct(at).done()

    def valueOf(self, x, at):
        got = self.chosen(b'value', at, [], x, [])
        self.resolved(got)
        if not got.t.kind == 7 or got.throws_ or got.isYielding():
            raise Thrown_(Err.make_2(at.error_5(b'an else asks for a ?T, and this is a %: %', [got.t.said(), got.callee_().fn_.said()])))
        return got

    def leaving(self, s, v, at):
        if (of := s.is_.get('break_')) is not None:
            return self.give(self.left(of, at), v.some(), at)
        if not same_2(s.is_.get('return_'), None):
            self.gives(at)
            return self.returns(v.some(), at)
        if not same_2(s.is_.get('yield_'), None):
            return self.yields(v.some(), at)
        if not same_2(s.is_.get('throw_'), None):
            return self.throws_(v.some(), at)
        return None

    def errorOf(self, x, at):
        got = self.chosen(b'error', at, [], x, [])
        self.resolved(got)
        if got.throws_ or got.isYielding() or got.t is nothing():
            raise Thrown_(Err.make_2(at.error_2(b'an else asks for a value, and this is a %', got.callee_().fn_.said())))
        return got.some()

    def afterElse(self, s, made):
        of = s.of
        at = of.first
        got = made.got
        if not same_2(of.is_.get('say_'), None):
            return
        got.some()
        if (names := of.is_.get('names_')) is not None:
            made.then = self.apart(names, of.at, got)
        if (x := of.is_.get('assign_')) is not None:
            if x.op != b'=':
                made.then = self.change(self.target(x.to), x.op, got, of.at)
                return
            if (name := x.to.is_.get('name')) is not None:
                if name.name == b'_' or self.isNew(name.name):
                    made.then = self.new_(x.to.at, got.t, got)
                    return
            made.then = self.assign(x.to, None, got, at).act

    def nameFitted(self, v, name, t):
        to_ = t.there()
        if not to_.kind == 10:
            return None
        asFn = to_.to().function(to_.takes(), to_.throws_)
        if (fns := get_map_(Field_(self.p, 'functions'), name)) is None:
            return None
        for f in (Field_(fns, 'of').v or ()):
            if len_vec_(Field_(f, 'letters')) == 0 and not f.yields and not f.foreign and not f.unsafe_:
                if f.throws_ == asFn.throws_ and len_vec_(Field_(f, 'params')) == len(asFn.takes()):
                    sameParams = True
                    for i in range(len_vec_(Field_(f, 'params'))):
                        if not Field_(f, 'params').v[i] is asFn.takes()[i]:
                            sameParams = False
                    if sameParams:
                        if f.inferred:
                            if len_vec_(Field_(f, 'instances')) != 0:
                                self.p.ensureResolved(Field_(f, 'instances').v[0], v.at)
                        if f.result is asFn.to():
                            of = self.p.instance(f, Letters(), None)
                            return of.kFunction().asValue(t, v.at)
        return None

    def isNamedSo(self, name, of, letters, at):
        known_ = Letters()
        for i in range(len_vec_(Field_(letters, 'names'))):
            if (t := Field_(letters, 'types').v[i]) is not None:
                if not t.kind == 12:
                    known_.indexPut(Field_(letters, 'names').v[i], t)
        fits_ = None
        count = 0
        fns = orElse(get_map_(Field_(self.p, 'functions'), name), Fns())
        for f in (Field_(fns, 'of').v or ()):
            if len_vec_(Field_(f, 'letters')) == 0 and not f.yields and not f.foreign and not f.unsafe_ and not f.hasIntParam():
                asCopy = known_.copied()
                if f.inferred:
                    if of.kind == 10:
                        if f.throws_ == of.throws_ and len_vec_(Field_(f, 'params')) == len(of.takes()):
                            paramsOk = True
                            for i in range(len_vec_(Field_(f, 'params'))):
                                paramsOk = paramsOk and Field_(f, 'params').v[i].unified(of.takes()[i], asCopy)
                            if paramsOk:
                                if len_vec_(Field_(f, 'instances')) != 0:
                                    self.p.ensureResolved(Field_(f, 'instances').v[0], at)
                                    if f.result.unified(of.to(), asCopy):
                                        fits_ = asCopy
                                        count += 1
                    elif of.kind == 11 and len_vec_(Field_(f, 'instances')) != 0:
                        self.p.ensureResolved(Field_(f, 'instances').v[0], at)
                        if f.result.function(vec_all_(Field_(f, 'params')), f.throws_).unified(of, asCopy):
                            fits_ = asCopy
                            count += 1
                elif f.result.function(vec_all_(Field_(f, 'params')), f.throws_).unified(of, asCopy):
                    fits_ = asCopy
                    count += 1
        if not count == 1:
            return False
        if (fit_ := fits_) is not None:
            for i in range(len_vec_(Field_(fit_, 'names'))):
                letters.indexPut(Field_(fit_, 'names').v[i], Field_(fit_, 'types').v[i])
        return True

    def needUnsafe(self, what, at):
        if not self.inUnsafe():
            raise Thrown_(Err.make_2(at.error_2(b'% is only inside unsafe', what)))

    def inUnsafe(self):
        if len_vec_(Field_(self, 'frames')) == 0:
            return False
        return Field_(self, 'frames').v[len_vec_(Field_(self, 'frames')) - 1].inUnsafe

    def inferred(self, f, values, letters):
        for i in range(len(values)):
            if (e := values[i].is_.get('vUntyped')) is not None:
                v = values[i]
                of = Field_(f, 'params').v[i].there()
                if of.kind == 10:
                    params = Box_(None)
                    for t in of.takes():
                        push_vec_(params, t.replaced(letters))
                    for j in range(len_vec_(params)):
                        if params.v[j].isOpen():
                            if (name := Field_(e.head, 'params').v[j].name) is not None:
                                raise Thrown_(Err.make_2(name.error_8([b'what is %? Nothing that is given here says it: ', b'fn(%: T)'], [name.text, name.text])))
                    if of.to().replaced(letters).isOpen():
                        result = self.lambda_(v, e, vec_all_(params), None, of.throws_).t.to()
                        if not result.relaxed_2(of.to(), letters):
                            raise Thrown_(Err.make_2(v.at.error_8([b'this function gives a %, and a % is needed, by ', b'%'], [result.said(), of.to().replaced(letters).said(), f.said()])))

    def materialized(self, on, kind_):
        self.count += 1
        name = filled_5(b'tmp__%', [num_1(self.count).said()])
        tmp = variable(name, on.t, on.at, self.depth())
        tmp.number = self.count
        tmp.read = True
        tmp.changed = True
        tmp.shared = True
        loc = tmp.kLocal().asValue(on.t, on.at)
        loc.place = True
        loc.changes = True
        loc.root = tmp
        res = kSlice().asValue(on.t.to().slice_(kind_ == 3), on.at).with_(loc) if kind_ == 2 or kind_ == 3 else kAddress().asValue(on.t.pointer(True), on.at).with_(loc)
        label = newLabel(True, None)
        label.last = True
        brk = DoBreak(label=label, value=res)
        push_vec_(Field_(label, 'gives'), brk)
        body = Box_(None)
        push_vec_(body, DoLocal(tmp, on).asAct(on.at))
        push_vec_(body, brk.asAct(on.at))
        return DoBlock(name=b'block', label=label, body=body.v).kBlock().asValue(res.t, on.at)

    def sure(self, f, letters, at):
        if not f.foreign:
            return
        if f.intrinsic == 72 or f.intrinsic == 73 or f.intrinsic == 74:
            if (t := Field_(letters, 'types').v[0]) is not None:
                if not t.kind == 0:
                    raise Thrown_(Err.make_2(at.error_5(b'% takes integers, not %', [f.name, t.said()])))
            return
        if not intrinsicNeedsZero(f.intrinsic):
            return
        for i in range(len_vec_(Field_(letters, 'names'))):
            if (t := Field_(letters, 'types').v[i]) is not None:
                if not same_1(self.p.lacks(t), None):
                    if same_1(self.p.defaultCtor(t, at), None):
                        self.p.zeroed(t, at, filled_2(b'% makes zeros', f.name))

    def inlineIntCall(self, f, one_, at):
        if f.yields:
            raise Thrown_(Err.make_2(at.error(b'a function with an Int parameter cannot yield')))
        if f.throws_:
            raise Thrown_(Err.make_2(at.error(b'a function with an Int parameter cannot throw')))
        if self.p.inlineDepth >= 64:
            raise Thrown_(Err.make_2(at.error_2(b'compile-time inline of % is too deep', f.name)))
        self.p.inlineDepth += 1
        try:
            if (of := f.of) is None:
                fatal(b'shiton: Int fn has no body')
            if (body := of.body) is None:
                fatal(b'shiton: Int fn has no body')
            want = None
            if not f.inferred:
                w = f.result.replaced(one_.letters)
                self.p.sound(w, at)
                want = w
            sub = Checker(p=self.p, of=self.of, letters=one_.letters, count=self.count)
            if body.canDirectInline(f, vec_all_(Field_(one_, 'values'))):
                frame = frameOf(f.name, want, False)
                frame.named = True
                frame.inUnsafe = f.unsafe_
                push_vec_(Field_(sub, 'frames'), frame)
                sub.enter()
                for i in range(len_vec_(Field_(f, 'names'))):
                    if (tok := Field_(f, 'names').v[i]) is not None:
                        v_ = variable(tok.text, Field_(one_, 'values').v[i].t, tok, sub.depth())
                        v_.param = True
                        v_.fixed = True
                        v_.subst = Field_(one_, 'values').v[i]
                        push_vec_(Field_(Field_(sub, 'scopes').v[0], 'of'), v_)
                if (ret := Field_(body, 'steps').v[0].is_.get('return_')) is None:
                    fatal(b'shiton: direct inline')
                if (expr := None if ret.value is None else ret.value.copy()) is None:
                    fatal(b'shiton: direct inline value')
                try:
                    got = sub.value_3(expr, want)
                except Thrown_ as _err_209:
                    e = _err_209.why.copy()
                    raise Thrown_(f.blamedInline(at, e.copy()))
                while True:
                    if (t := want) is not None:
                        try:
                            _got_211 = sub.given(got, t, got.at)
                        except Thrown_ as _err_212:
                            e = _err_212.why.copy()
                            raise Thrown_(f.blamedInline(at, e.copy()))
                        else:
                            _gives_210 = _got_211
                            break
                    elif not got.t.kind == 12 and not got.t.kind == 13:
                        try:
                            _got_213 = sub.concrete(got)
                        except Thrown_ as _err_214:
                            e = _err_214.why.copy()
                            raise Thrown_(f.blamedInline(at, e.copy()))
                        else:
                            _gives_210 = _got_213
                            break
                    else:
                        _gives_210 = got
                        break
                    break
                res = _gives_210
                self.count = sub.count
                extend_vec_(Field_(self, 'ahead'), [_x.copy() for _x in vec_all_(Field_(sub, 'ahead'))])
                return res
            label = newLabel(False, want)
            frame = frameOf(f.name, want, False)
            frame.named = True
            frame.inUnsafe = f.unsafe_
            frame.inlineTo = label
            push_vec_(Field_(sub, 'frames'), frame)
            sub.enter()
            acts = Box_(None)
            for i in range(len_vec_(Field_(f, 'params'))):
                if Field_(f, 'params').v[i].kind == 12:
                    if same_2(None if Field_(one_, 'values').v[i].known is None else Field_(one_, 'values').v[i].known.copy(), None):
                        raise Thrown_(Err.make_2(Field_(one_, 'values').v[i].at.error(b'Int parameter needs a compile-time constant')))
                    if (tok := Field_(f, 'names').v[i]) is not None:
                        v_ = variable(tok.text, Field_(one_, 'values').v[i].t, tok, sub.depth())
                        v_.param = True
                        v_.fixed = True
                        v_.subst = Field_(one_, 'values').v[i]
                        push_vec_(Field_(Field_(sub, 'scopes').v[0], 'of'), v_)
                elif not same_2(None if Field_(one_, 'values').v[i].known is None else Field_(one_, 'values').v[i].known.copy(), None):
                    if (tok := Field_(f, 'names').v[i]) is not None:
                        v_ = variable(tok.text, Field_(one_, 'values').v[i].t, tok, sub.depth())
                        v_.param = True
                        v_.fixed = True
                        v_.subst = Field_(one_, 'values').v[i]
                        push_vec_(Field_(Field_(sub, 'scopes').v[0], 'of'), v_)
                elif (tok := Field_(f, 'names').v[i]) is not None:
                    t = Field_(f, 'params').v[i].replaced(one_.letters)
                    sub.p.sound(t, tok)
                    v_ = sub.declared(tok, t)
                    v_.param = True
                    v_.read = True
                    push_vec_(acts, DoLocal(v_, Field_(one_, 'values').v[i]).asAct(at))
                else:
                    push_vec_(acts, DoSay(Field_(one_, 'values').v[i]).asAct(at))
            try:
                leaves = sub.block_(body, acts)
            except Thrown_ as _err_215:
                e = _err_215.why.copy()
                raise Thrown_(f.blamedInline(at, e.copy()))
            self.count = sub.count
            if (t := want) is not None:
                if not t is nothing() and not leaves:
                    raise Thrown_(Err.make_2(f.at.error_5(b'% ends without a %', [f.name, t.said()])))
                resT = t
            elif len_vec_(Field_(label, 'gives')) == 0:
                resT = nothing()
            else:
                if not leaves:
                    raise Thrown_(Err.make_2(f.at.error_2(b'% can end without giving a value', f.name)))
                try:
                    t = at.agreed(label)
                except Thrown_ as _err_216:
                    e = _err_216.why.copy()
                    raise Thrown_(f.blamedInline(at, e.copy()))
                for br in (Field_(label, 'gives').v or ()):
                    if (v := br.value) is not None:
                        while True:
                            if t.kind == 12:
                                _gives_217 = v
                                break
                            else:
                                try:
                                    _got_218 = sub.given(v, t, v.at)
                                except Thrown_ as _err_219:
                                    e = _err_219.why.copy()
                                    raise Thrown_(f.blamedInline(at, e.copy()))
                                else:
                                    _gives_217 = _got_218
                                    break
                            break
                        br.value = _gives_217
                resT = t
            kept = Box_(None)
            for act in (acts.v or ()):
                noop = False
                if (blk := act.is_.get('doBlock')) is not None:
                    if same_1(blk.label, None) and len_vec_(Field_(blk, 'body')) == 0:
                        noop = True
                if not noop:
                    push_vec_(kept, act.copy())
            acts.v = kept.v
            if len_vec_(acts) == 1:
                if (br := acts.v[0].is_.get('doBreak')) is not None:
                    if br.label is label:
                        if (v := br.value) is not None:
                            return v
                        return kUnit().asValue(nothing(), at)
            if len_vec_(acts) == 0 and resT is nothing():
                return kUnit().asValue(nothing(), at)
            made = DoBlock(name=f.name, label=label, body=acts.v)
            return made.kBlock().asValue(resT, at)
        finally:
            self.p.inlineDepth -= 1

    def shift(self, op, a, b, at):
        if (x := None if a.known is None else a.known.copy()) is not None:
            if (y := None if b.known is None else b.known.copy()) is not None:
                return at.worked(a.t, folded(op, x.copy(), y.copy(), at, a.t.typeKnown()))
        if a.isNumber():
            raise Thrown_(Err.make_2(a.at.error(b'which type is shifted? Say it, u32(...)')))
        if (y := None if b.known is None else b.known.copy()) is not None:
            if y.below or compare_3(y.size, a.t.count) >= 0:
                raise Thrown_(Err.make_2(at.error_5(b'a shift by % of a %', [y.copy().said(), a.t.said()])))
        return kBinary(op).asValue(a.t, at).with_(a).with_(self.concrete(b))

    def peers(self, a, b, at):
        a.numeric(at)
        b.numeric(at)
        s = a.t
        t = b.t
        if s is t:
            return Pair(a, b)
        if a.isNumber() and not a.suits(t):
            raise Thrown_(Err.make_2(a.at.error_2(b'%, which it is with here', self.misfit(a, t))))
        if b.isNumber() and not b.suits(s):
            raise Thrown_(Err.make_2(b.at.error_2(b'%, which it is with here', self.misfit(b, s))))
        to_ = t if a.isNumber() or not b.isNumber() and s.widens(t) else s
        if not a.isNumber() and not b.isNumber():
            if not s.widens(to_) or not t.widens(to_):
                raise Thrown_(Err.make_2(at.error_8([b'a % and a %: neither has every value of the other. Say ', b'which it is, %(...)'], [s.said(), t.said(), s.said()])))
        return Pair(self.given(a, to_, a.at), self.given(b, to_, b.at))

    def settled(self, v):
        if v.isNumber() and v.known is None:
            return self.concrete(v)
        return v

    def valued_Unary(self, e, at, want):
        if e.op == b'*':
            return self.value(e.of).some().behind(at)
        if e.op == b'&':
            of = e.of.unwrapped()
            if (field := of.is_.get('field')) is not None:
                return self.variantOrAddress(field, of.at, at)
            if (whole := of.is_.get('whole')) is not None:
                return self.newWhole(whole, at)
            if (make := of.is_.get('make')) is not None:
                return self.newMake(make, at)
            if (cal := of.is_.get('call')) is not None:
                if self.isTypeCall(cal, of.at):
                    return self.newCall(cal, at)
            if not same_1(of.is_.get('listed'), None) or not same_1(of.is_.get('several'), None):
                inner = None
                if (w := want) is not None:
                    base = w.there()
                    if base.kind == 6:
                        inner = base.to()
                v = self.value_3(e.of, inner).some()
                while True:
                    if (t := inner) is not None:
                        if v.t.kind == 14 and t.kind == 8:
                            _gives_220 = self.given(v, t, at)
                            break
                    _gives_220 = self.concrete(v)
                    break
                    break
                v = _gives_220
                self.p.sound_2(v.t, at, False)
                return VNew().kNew().asValue(v.t.pointer(True), at).with_(v)
            return self.value(e.of).some().address(at)
        if e.op == b'not':
            v = self.value(e.of).truth()
            made = kNot().asValue(boolean(), at).with_(v)
            if (n := None if v.known is None else v.known.copy()) is not None:
                made.known = num(n.copy().isZero())
            return made
        v = self.settled(self.value(e.of).numeric(at))
        if e.op == b'-':
            if not v.isNumber() and not v.t.isSigned():
                raise Thrown_(Err.make_2(at.error_2(b'a % has no sign', v.t.said())))
            if (n := None if v.known is None else v.known.copy()) is not None:
                return at.worked(v.t, n.copy().minus())
            zero = num_2(0).constant(v.t, at)
            return kBinary(b'-').asValue(v.t, at).with_(zero).with_(v)
        if (n := None if v.known is None else v.known.copy()) is not None:
            all_ = orElse_2(signed(True, 1).plus(n.copy().minus()), num_2(0))
            if v.isNumber():
                return all_.copy().constant(v.t, at)
            return v.t.wrapped(all_.copy()).constant(v.t, at)
        return kFlip().asValue(v.t, at).with_(v)

    def variantOrAddress(self, field, fieldAt, at):
        of = self.value(field.of).some()
        if of.t.kind == 5 or of.t.kind == 6 and of.t.to().kind == 5:
            raise Thrown_(Err.make_2(at.error(b'no pointer is to a variant of a union: read it by value')))
        return self.fieldOf(of, field.name, fieldAt).some().address(at)

    def fieldOf(self, of, name, at):
        of.some()
        v = of.behind(at) if of.t.kind == 6 or of.t.kind == 7 else of
        t = v.t
        if t.kind == 5:
            fields = self.p.fieldsOf(t)
            if (i := fields.which(name)) is None:
                raise Thrown_(Err.make_2(at.error_5(b'a % has no %', [t.said(), name])))
            if self.p.isClosed(t, at):
                raise Thrown_(Err.make_2(at.error_8([b'% is what a % knows of its memory: only its file uses ', b'it'], [name, t.said()])))
            to_ = Field_(fields, 'types').v[i]
            return kVariant(i).asValue(to_.maybe(), at).with_(v)
        fields = self.p.fieldsOf(t) if t.kind == 4 else Fields()
        if (to_ := fields.indexGet(name)) is None:
            raise Thrown_(Err.make_2(at.error_5(b'a % has no %', [t.said(), name])))
        if self.p.isClosed(t, at):
            raise Thrown_(Err.make_2(at.error_5(b'% is what a % knows of its memory: only its file uses it', [name, t.said()])))
        isBits = False
        if (layout := self.p.layout(t)) is not None:
            if layout.hasOverlap(name):
                self.needUnsafe(filled_5(b'field % of %', [name, t.said()]), at)
            isBits = layout.hasBits(name)
        got = kBits(name).asValue(to_, at) if isBits else kField(name).asValue(to_, at)
        push_vec_(Field_(got, 'of'), v)
        got.place = v.place
        got.root = v.root
        got.changes = v.changes
        if to_.kind == 8 and to_.count == 0 and v.place:
            self.needUnsafe(filled_2(b'flexible array %', name), at)
            return got.items(at)
        return got

    def newWhole(self, e, at):
        t = self.p.typeOf_2(e.of, self.letters)
        if t.kind == 17:
            raise Thrown_(Err.make_2(at.error(b'nothing is a Never')))
        self.p.sound_2(t, at, False)
        of = VNew()
        parts = Box_(None)
        self.partsOf(e.parts, t, at, Field_(of, 'which'), parts)
        made = of.kNew().asValue(t.pointer(True), at)
        extend_vec_(Field_(made, 'of'), vec_all_(parts))
        return made

    def partsOf(self, parts, t, at, which, values):
        if not t.isRecord() and not t.kind == 8:
            raise Thrown_(Err.make_2(at.error_2(b'a % has no parts', t.said())))
        if self.p.isClosed(t, at):
            raise Thrown_(Err.make_2(at.error_2(b'a % is what its file makes: nobody else knows of its memory', t.said())))
        fields = self.p.fieldsOf(t) if t.isRecord() else Fields()
        if t.kind == 5:
            if len_vec_(Field_(parts, 'of')) == 0:
                self.p.zeroed(t, at, b'this is given no variant')
                return
            if len_vec_(Field_(parts, 'of')) > 1:
                raise Thrown_(Err.make_2(Field_(parts, 'of').v[1].first.error_2(b'a union % has one variant at a time', t.said())))
            part = Field_(parts, 'of').v[0]
            if part.index is not None:
                raise Thrown_(Err.make_2(part.first.error_2(b'a % has no index', t.said())))
            if (i := fields.which(part.name)) is None:
                raise Thrown_(Err.make_2(part.first.error_5(b'a % has no %', [t.said(), part.name])))
            to_ = Field_(fields, 'types').v[i]
            push_vec_(which, Which(part.name, i))
            v = self.value_3(part.value, to_)
            push_vec_(values, self.given(v, to_, part.value.at))
            return
        for i in range(len_vec_(Field_(parts, 'of'))):
            part = Field_(parts, 'of').v[i]
            one_ = Which(part.name, 0)
            while True:
                if (index := None if part.index is None else part.index.copy()) is not None:
                    n = self.partAt(t, index, part.first)
                    one_.index = n
                    _gives_221 = t.to()
                    break
                else:
                    _got_222 = fields.indexGet(part.name)
                    if _got_222 is None:
                        raise Thrown_(Err.make_2(part.first.error_5(b'a % has no %', [t.said(), part.name])))
                    _gives_221 = _got_222
                    break
                break
            to_ = _gives_221
            for x in (which.v or ()):
                if x.name == one_.name and x.index == one_.index:
                    raise Thrown_(Err.make_2(part.first.error_2(b'% is said twice', one_.copy().said())))
            push_vec_(which, one_.copy())
            v = self.value_3(part.value, to_)
            push_vec_(values, self.given(v, to_, part.value.at))
        for i in range(len_vec_(Field_(fields, 'names')) if t.kind == 4 else t.count):
            one_ = Which(Field_(fields, 'names').v[i], 0) if t.kind == 4 else Which(b'', i)
            _out_223 = False
            while True:
                for x in (which.v or ()):
                    if x.name == one_.name and x.index == one_.index:
                        _out_223 = True
                        break
                if _out_223:
                    break
                of = Field_(fields, 'types').v[i] if t.kind == 4 else t.to()
                self.p.zeroed(of, at, filled_2(b'% is not said', one_.copy().said()))
                break

    def partAt(self, t, index, at):
        i = self.given(self.value(index), int_(6), index.at)
        if not t.kind == 8:
            raise Thrown_(Err.make_2(at.error_2(b'a % has no index', t.said())))
        if (n := None if i.known is None else i.known.copy()) is not None:
            if compare_3(n.size, t.count) < 0:
                return n.size & 4294967295
        raise Thrown_(Err.make_2(at.error_2(b'which of the % is this? A number the compiler knows says', num_1(t.count).said())))

    def newMake(self, e, at):
        v = self.valued_Make(e, at, None)
        if not same_1(v.is_.get('vWhole'), None):
            return VNew().kNew().asValue(v.t.pointer(True), at)
        return VNew().kNew().asValue(v.t.pointer(True), at).with_(v)

    def valued_Make(self, e, at, _u_224):
        t = self.p.typeOf_2(e.of, self.letters)
        if len_vec_(Field_(e.args, 'of')) == 0:
            return self.zeroValue(t, at)
        if len_vec_(Field_(e.args, 'of')) == 1:
            self.p.sound_2(t, at, False)
            arg = Field_(e.args, 'of').v[0]
            return self.given(self.value_3(arg, t), t, arg.at)
        raise Thrown_(Err.make_2(at.error_2(b'no % is made so', t.said())))

    def zeroValue(self, t, at):
        if t.kind == 17:
            raise Thrown_(Err.make_2(at.error(b'nothing is a Never')))
        self.p.sound_2(t, at, False)
        self.p.zeroed(t, at, filled_5(b'%() is given no value', [t.said()]))
        if t is nothing():
            return kUnit().asValue(t, at)
        if t.kind == 0 or t.kind == 2:
            return num_2(0).constant(t, at)
        if t.kind == 7:
            return self.given(kNull().asValue(basic(13), at), t, at)
        return VWhole().kWhole().asValue(t, at)

    def isTypeCall(self, e, at):
        if not same_2(None if e.on is None else e.on.copy(), None):
            return False
        name = e.name
        if name.startswith(b'c.'):
            return same_2(self.p.names.find(name, 0, 4, at), None)
        if self.find(name) is not None or has_map_(Field_(self.p, 'globals_'), name):
            return False
        if has_map_(Field_(G, 'PLAIN'), name):
            return True
        p = self.p
        return has_map_(Field_(p, 'records'), name) or has_map_(Field_(p, 'aliases'), name) or not same_1(self.letters.indexGet(name), None)

    def newCall(self, e, at):
        made = self.valued_Call(e, at, None)
        t = made.t
        if (x := made.is_.get('vConstruct')) is not None:
            got = x.kNewConstruct().asValue(t.pointer(True), at)
            extend_vec_(Field_(got, 'of'), vec_all_(Field_(made, 'of')))
            got.throws_ = made.throws_
            return got
        if not same_1(made.is_.get('vMake'), None):
            fields = self.p.fieldsOf(t)
            of = VNew()
            for name in (Field_(fields, 'names').v or ()):
                push_vec_(Field_(of, 'which'), Which(name, 0))
            got = of.kNew().asValue(t.pointer(True), at)
            extend_vec_(Field_(got, 'of'), vec_all_(Field_(made, 'of')))
            return got
        if made.is_.tag == 'vAs':
            return VNew().kNew().asValue(t.pointer(True), at).with_(Field_(made, 'of').v[0])
        if not same_1(made.is_.get('vWhole'), None) or t is nothing():
            return VNew().kNew().asValue(t.pointer(True), at)
        return VNew().kNew().asValue(t.pointer(True), at).with_(made)

    def valued_Call(self, e, at, _u_225):
        name = e.name
        p = self.p
        on = None
        if (of := None if e.on is None else e.on.copy()) is not None:
            v = self.value(of).some()
            on = v
            t = v.t.to() if v.t.kind == 6 or v.t.kind == 7 else v.t
            if t.kind == 4 and not p.isClosed(t, at):
                if p.fieldsOf(t).indexGet(name) is not None:
                    return self.through(self.fieldOf(v, name, at), e, at)
        elif name.startswith(b'c.'):
            return self.callIn(e, at)
        else:
            if self.find(name) is not None:
                return self.through(self.nameOf(name, at), e, at)
            if not same_1(self.letters.indexGet(name), None):
                return self.makeOfType(self.saidIn(e, at), e.args, at)
            if has_map_(Field_(p, 'globals_'), name):
                return self.through(self.nameOf(name, at), e, at)
            if isOfLanguage(name):
                return self.ofLanguage(e, at)
            if (t := get_map_(Field_(G, 'PLAIN'), name)) is not None:
                if len_vec_(Field_(e, 'types')) != 0:
                    raise Thrown_(Err.make_2(at.error_2(b'no % is made so', t.said())))
                if t.kind == 17 and len_vec_(Field_(e.args, 'of')) == 0:
                    raise Thrown_(Err.make_2(at.error(b'nothing is a Never')))
                if t.kind == 12:
                    raise Thrown_(Err.make_2(at.error(b'Int is only a compile-time parameter type')))
                if t.kind == 13:
                    if len_vec_(Field_(e.args, 'of')) != 0:
                        raise Thrown_(Err.make_2(at.error(b'Null() takes nothing')))
                    return kNull().asValue(basic(13), at)
                return self.casting(e.args, t, at)
            if has_map_(Field_(p, 'records'), name) or has_map_(Field_(p, 'aliases'), name) or not same_1(self.letters.indexGet(name), None):
                if (record := get_map_(Field_(p, 'records'), name)) is not None:
                    if len_vec_(Field_(record, 'types')) != 0 and len_vec_(Field_(e, 'types')) == 0:
                        return self.madeOf(name, None, e.args, at)
                return self.makeOfType(self.saidIn(e, at), e.args, at)
        if not has_map_(Field_(p, 'functions'), name):
            raise Thrown_(Err.make_2(at.error_2(b'no function is named %', name)))
        types = Box_(None)
        for i in range(len_vec_(Field_(e, 'types'))):
            push_vec_(types, p.typeOf_2(Field_(e, 'types').v[i], self.letters))
        args = Box_(None)
        for i in range(len_vec_(Field_(e.args, 'of'))):
            push_vec_(args, self.value(Field_(e.args, 'of').v[i]).some())
        return self.chosen(name, at, vec_all_(args), on, vec_all_(types))

    def through(self, v, e, at):
        if v.t.kind == 7:
            raise Thrown_(Err.make_2(at.error_5(b'% may be none: if f = %, or an else', [e.name, e.name])))
        if not v.t.kind == 10:
            raise Thrown_(Err.make_2(at.error_2(b'a % is not called', v.t.said())))
        if v.t.isFnOfC():
            self.needUnsafe(b'calling a c.fn', at)
        if v.t.count != 0:
            raise Thrown_(Err.make_2(at.error_7([b"% takes any arguments: only a function of C's by its name is ", b'called so'], e.name)))
        takes_ = v.t.takes()
        count = len_vec_(Field_(e.args, 'of'))
        if not len(takes_) == count:
            raise Thrown_(Err.make_2(at.error_5(b'% takes %, not %', [e.name, num_1(len(takes_)).said(), num_1(count).said()])))
        made = kThrough(e.name).asValue(v.t.to(), at).with_(v)
        for i in range(count):
            arg = Field_(e.args, 'of').v[i]
            push_vec_(Field_(made, 'of'), self.given_2(self.value(arg), takes_[i], arg.at, False))
        made.throws_ = v.t.throws_
        return made

    def callIn(self, e, at):
        name = e.name
        if len_vec_(Field_(e, 'types')) != 0:
            raise Thrown_(Err.make_2(at.error(b"what is C's is of no types")))
        if (got := self.p.names.find(name, 0, 4, at)) is not None:
            if not self.isTypeCtorOfC(name, got, len_vec_(Field_(e.args, 'of')), at):
                v = self.ofC(name, at)
                if same_2(v.is_.get('vOfC'), None):
                    return self.through(v, e, at)
                args = Box_(None)
                for i in range(len_vec_(Field_(e.args, 'of'))):
                    push_vec_(args, self.value(Field_(e.args, 'of').v[i]).some())
                return self.callOfC(name, vec_all_(args), at)
        return self.makeOfType(self.saidIn(e, at), e.args, at)

    def isTypeCtorOfC(self, name, got, argc, at):
        if argc != 0:
            return False
        if self.p.names.find(name, 4, 7, at) is None:
            return False
        if got.group == 0:
            if (ps := got.of.copy().indexGet(b'params')) is not None:
                return len(ps.copy().mustArr()) > 0
            return False
        if got.group == 3:
            return not got.of.copy().typeOfC().kind == 10
        return True

    def ofC(self, name, at):
        names = self.p.names
        got = names.value(name, at)
        short_ = bytes(name[2:])
        what = got.of.copy()
        if got.group == 0:
            what.copy().isCallable(name, at)
            self.needUnsafe(name, at)
            takes_ = what.copy().takesOfC()
            t = what.copy().must(b'result').typeOfC().functionOfC(vec_all_(Field_(takes_, 'of')), what.copy().has(b'variadic'))
            return kOfC(what.copy().symbolOf(short_), what.copy()).asValue(t, at)
        if got.group == 3:
            self.needUnsafe(name, at)
            v = kPlaceOfC(short_, what.copy()).asValue(what.copy().typeOfC(), at)
            v.place = True
            v.changes = True
            return v
        if got.group == 2:
            self.needUnsafe(name, at)
            how, val = what.copy().firstField()
            of = filled_2(b'c.%', val.copy().mustStr())
            if how == b'is':
                return self.ofC(of, at)
            v = self.callOfC(of, [], at)
            if how == b'call':
                return v
            return v.as_(v.t.to()).behind(at)
        pair = what.copy().mustArr()
        t = pair[0].copy().typeOfC()
        value = pair[1].copy()
        if t.kind == 1:
            raise Thrown_(Err.make_2(at.error_5(b'% is a %, and there are none in the language', [name, t.said()])))
        if t is boolean():
            bval = orElse(value.get('flag'), orElse(value.get('num'), b'') == b'1')
            return num(bval).constant(t, at)
        if t.kind == 0:
            return value.copy().numeral().constant(basic(12), at)
        if (s := value.get('str')) is not None:
            return kText(s).asValue(self.p.strOf(at), at)
        n = value.copy().numeral()
        if n.size != 0:
            self.needUnsafe(name, at)
        return kCast().asValue(t, at).with_(n.copy().constant(int_(6), at))

    def callOfC(self, name, args, at):
        names = self.p.names
        got_ = names.find(name, 0, 1, at)
        if (got := None if got_ is None else got_.copy()) is None:
            names.none(name, at)
            return num_2(0).constant(nothing(), at)
        what = got.of.copy()
        what.copy().isCallable(name, at)
        self.needUnsafe(name, at)
        params = what.copy().takesOfC()
        count = len_vec_(Field_(params, 'of'))
        any_ = what.copy().has(b'variadic')
        if not len(args) == count and (not any_ or len(args) < count):
            raise Thrown_(Err.make_2(at.error_5(b'% takes %%, not %', [name, b'at least ' if any_ else b'', num_1(count).said(), num_1(len(args)).said()])))
        given_ = Box_(None)
        for i in range(len(args)):
            v = args[i]
            if i < count:
                push_vec_(given_, self.given(v, Field_(params, 'of').v[i], v.at))
            else:
                push_vec_(given_, self.anything(name, v))
        t = basic(17) if what.copy().has(b'never') else what.copy().must(b'result').typeOfC()
        self.p.sound(t, at)
        symbol = what.copy().symbolOf(bytes(name[2:]))
        made = kCallOfC(symbol, what.copy()).asValue(t, at)
        extend_vec_(Field_(made, 'of'), vec_all_(given_))
        return made

    def anything(self, name, v):
        v.some()
        t = v.t.there()
        if t.kind == 12:
            for name_ in split(b'i32 u32 i64', 32):
                if (of := get_map_(Field_(G, 'PLAIN'), bytes(name_))) is not None:
                    if v.suits(of):
                        return self.given(v, of, v.at)
            return self.given(v, int_(7), v.at)
        if t.kind == 13:
            return self.given(v, int_(4).pointer(False).maybe(), v.at)
        if t.kind == 6:
            return kCast().asValue(int_(4).pointer(False).maybe(), v.at).with_(v)
        if not t.kind == 0 and not t.kind == 2 and not t.kind == 1 and not t.isFnOfC():
            raise Thrown_(Err.make_2(v.at.error_5(b'% is given numbers and pointers, not %', [name, t.article()])))
        return v

    def saidIn(self, e, at):
        args = Box_(None)
        extend_vec_(args, [_x.copy() for _x in vec_all_(Field_(e, 'types'))])
        shape = Named(name=e.name, args=args.v).asShape(at)
        return self.p.typeOf_2(shape, self.letters)

    def makeOfType(self, t, args, at):
        if t.isRecord():
            return self.madeOf(t.name, t, args, at)
        if t.kind == 0 or t.kind == 2 or t is nothing():
            return self.casting(args, t, at)
        if len_vec_(Field_(args, 'of')) == 0:
            return self.zeroValue(t, at)
        if t.kind == 17:
            raise Thrown_(Err.make_2(at.error_2(b'no % is made so', t.said())))
        if t.kind == 12:
            raise Thrown_(Err.make_2(at.error(b'Int is only a compile-time parameter type')))
        if t.kind == 13:
            raise Thrown_(Err.make_2(at.error(b'Null() takes nothing')))
        if len_vec_(Field_(args, 'of')) == 1:
            self.p.sound_2(t, at, False)
            arg = Field_(args, 'of').v[0]
            return self.given(self.value_3(arg, t), t, arg.at)
        raise Thrown_(Err.make_2(at.error_2(b'no % is made so', t.said())))

    def madeOf(self, name, said_, args, at):
        record = self.p.record(name)
        kind_ = 5 if record.isUnion else 4
        plain_ = compound(kind_, name, [])
        if (t := said_) is not None:
            target = t
        elif len_vec_(Field_(record, 'types')) == 0:
            target = plain_
        else:
            target = None
        if (t := target) is not None:
            self.p.sound(t, at)
        given_ = Box_(None)
        push_vec_(given_, kMade(target).asValue(orElse(target, plain_).pointer(True), at))
        for i in range(len_vec_(Field_(args, 'of'))):
            push_vec_(given_, self.value(Field_(args, 'of').v[i]).some())
        fns = self.p.constructOverloads(name, at)
        if len_vec_(Field_(fns, 'of')) == 0:
            raise Thrown_(Err.make_2(at.error_5(b'%(...) is of a construct(x: *mut %, ...), and there is none', [name, name])))
        one_ = self.choice(name, at, fns, vec_all_(given_), None, [])
        f = one_.f
        letters = one_.letters
        made = orElse(target, Field_(f, 'params').v[0].to().replaced(letters))
        self.p.sound(made, at)
        if f.maker == 2:
            self.p.zeroed(made, at, name)
            return self.zeroValue(made, at)
        if f.maker == 3:
            return kAs().asValue(made, at).with_(Field_(one_, 'values').v[1])
        if f.maker == 1:
            got = kMake().asValue(made, at)
            extend_vec_(Field_(got, 'of'), vec_all_(Field_(one_, 'values'))[1:])
            return got
        got = self.p.instance(f, letters, at).kConstruct().asValue(made, at)
        extend_vec_(Field_(got, 'of'), vec_all_(Field_(one_, 'values'))[1:])
        got.throws_ = f.throws_
        return got

    def casting(self, args, t, at):
        if t is nothing():
            if len_vec_(Field_(args, 'of')) == 1:
                arg = Field_(args, 'of').v[0]
                v = self.value_3(arg, t)
                if v.t is nothing():
                    return self.given(v, t, arg.at)
            if len_vec_(Field_(args, 'of')) != 0:
                raise Thrown_(Err.make_2(at.error(b'Unit() takes nothing')))
            return kUnit().asValue(nothing(), at)
        if len_vec_(Field_(args, 'of')) == 0 and (t.kind == 0 or t.kind == 2):
            return num_2(0).constant(t, at)
        if not len_vec_(Field_(args, 'of')) == 1 or not t.kind == 0 and not t.kind == 2:
            raise Thrown_(Err.make_2(at.error_2(b'no % is made so', t.said())))
        v = self.value(Field_(args, 'of').v[0]).some()
        if t is boolean():
            return v.truth()
        if v.t is boolean():
            if (n := None if v.known is None else v.known.copy()) is not None:
                return n.copy().constant(t, at)
            return kWrap().asValue(t, at).with_(v)
        v.numeric(at)
        if v.isNumber():
            return self.given(v, t, at)
        if (n := None if v.known is None else v.known.copy()) is not None:
            return at.worked(t, n.copy())
        if v.t.widens(t):
            return kWiden().asValue(t, at).with_(v)
        return kTo().asValue(t, at).with_(v)

    def nameOf(self, name, at):
        if name.startswith(b'c.'):
            return self.ofC(name, at)
        if name.startswith(b'sk.'):
            return num(isRaised(name[3:])).constant(boolean(), at)
        if (x := self.find(name)) is not None:
            x.read = True
            if (sub := x.subst) is not None:
                return sub
            if (g := x.global_) is not None:
                t = self.p.knownGlobal(g)
                if (value := g.value) is not None:
                    if g.fixed:
                        if (n := None if value.known is None else value.known.copy()) is not None:
                            return n.copy().constant(t, at)
                v = g.kGlobal().asValue(t, at)
                v.place = True
                v.changes = False
                return v
            for i in range(1, len_vec_(Field_(self, 'frames'))):
                if x.depth <= Field_(self, 'frames').v[i].depth:
                    Field_(self, 'frames').v[i].closes = True
            v = x.kLocal().asValue(x.t, at)
            v.place = True
            v.changes = not x.fixed
            v.root = x
            return v
        if (g := get_map_(Field_(self.p, 'globals_'), name)) is not None:
            t = self.p.knownGlobal(g)
            if (value := g.value) is not None:
                if g.fixed:
                    if (n := None if value.known is None else value.known.copy()) is not None:
                        return n.copy().constant(t, at)
            v = g.kGlobal().asValue(t, at)
            v.place = True
            v.changes = not g.fixed
            return v
        if has_map_(Field_(self.p, 'functions'), name):
            return kNamed(name).asValue(named(15, name), at)
        raise Thrown_(Err.make_2(at.error_2(b'nothing is named %', name)))

    def ofLanguage(self, e, at):
        if e.name == b'wrap':
            return self.wrapOf(e, at)
        if e.name == b'cast':
            return self.pointed(e, at)
        if e.name == b'embed':
            return self.embedded(e, at)
        if e.name == b'assert':
            raise Thrown_(Err.make_2(at.error(b'assert is a statement, not a value')))
        return self.compilesOf(e, at)

    def wrapOf(self, e, at):
        t = self.typeIn(e)
        if not t.kind == 0 or not len_vec_(Field_(e.args, 'of')) == 1:
            raise Thrown_(Err.make_2(at.error(b'wrap<T>(x) is the bits of a number that a T has')))
        v = self.settled(self.value(Field_(e.args, 'of').v[0]).numeric(at))
        if (n := None if v.known is None else v.known.copy()) is not None:
            return t.wrapped(n.copy()).constant(t, at)
        return kWrap().asValue(t, at).with_(v)

    def typeIn(self, e):
        if not len_vec_(Field_(e, 'types')) == 1:
            return nothing()
        return self.p.typeOf_2(Field_(e, 'types').v[0], self.letters)

    def pointed(self, e, at):
        self.needUnsafe(b'cast', at)
        t = self.typeIn(e)
        size = int_(6)
        if not t.isAddress() and not t is size or not len_vec_(Field_(e.args, 'of')) == 1:
            raise Thrown_(Err.make_2(at.error_9([b'cast<*T>(p) is of a pointer, and cast<usize>(p) is where it ', b'is to'])))
        v = self.value(Field_(e.args, 'of').v[0]).some()
        if v.isNumber():
            v = self.given(v, size, v.at)
        if not v.t.isAddress() and (not v.t is size or t is size):
            raise Thrown_(Err.make_2(v.at.error_5(b'no % is made of % so', [t.said(), v.t.article()])))
        if v.t.kind == 7 and not t.kind == 7 and not t is size:
            raise Thrown_(Err.make_2(v.at.error_2(b'this is a %, which may be none: if x = ..., or an else', v.t.said())))
        self.p.sound(t, at)
        return kCast().asValue(t, at).with_(v)

    def embedded(self, e, at):
        args = Field_(e.args, 'of')
        if not len_vec_(args) == 1 or len_vec_(Field_(e, 'types')) != 0 or not args.v[0].isString():
            raise Thrown_(Err.make_2(at.error(b"embed takes a file's name, a string")))
        name = args.v[0].at.string()
        if 0 in name:
            raise Thrown_(Err.make_2(args.v[0].at.error(b'a file name has no 0 byte')))
        dir_ = pathDir(at.path)
        rawPath = name if dir_ == b'.' else pathJoin(dir_, name)
        bytesT = self.p.spanOf(int_(4), False, at)
        if (data := get_map_(self.p.assets, pathClean(rawPath))) is not None:
            return kEmbed(data).asValue(bytesT, at)
        try:
            _got_226 = readFile(rawPath)
        except Thrown_:
            raise Thrown_(Err.make_2(args.v[0].at.error_2(b'there is no file %', name)))
        else:
            of = Box_(_got_226)
        return kEmbed(bytes(buf_all_(of))).asValue(bytesT, at)

    def compilesOf(self, e, at):
        if len_vec_(Field_(e, 'types')) != 0 or not len_vec_(Field_(e.args, 'of')) == 1:
            raise Thrown_(Err.make_2(at.error(b'compiles takes one expression')))
        arg = Field_(e.args, 'of').v[0]
        _t_229 = arg
        def _fn_227(_u_228, ex):
            if (of := ex) is not None:
                if (name := of.is_.get('name')) is not None:
                    if (x := self.find(name.name)) is not None:
                        x.read = True
            return 0
        _t_229.walk(_fn_227)
        snaps = Box_(None)
        for sc in (Field_(self, 'scopes').v or ()):
            for v in (Field_(sc, 'of').v or ()):
                push_vec_(snaps, VarSnap(v, v.changed, v.shared))
        p = self.p
        pr = p.beginProbe()
        try:
            sub = self.sandbox()
            _out_232 = False
            while True:
                try:
                    v = sub.value(arg)
                except Thrown_:
                    _gives_230 = False
                    break
                if not v.t.kind == 3 and not v.t.kind == 17:
                    try:
                        _u_231 = sub.concrete(v)
                    except Thrown_:
                        _gives_230 = False
                        break
                idx = pr.allLen
                while idx < len_vec_(Field_(p, 'all_')):
                    inst = Field_(p, 'all_').v[idx]
                    if inst.state == 0:
                        try:
                            p.ensure(inst)
                        except Thrown_:
                            _gives_230 = False
                            _out_232 = True
                            break
                    idx += 1
                if _out_232:
                    break
                _gives_230 = True
                break
                break
            ok = _gives_230
            return num(ok).constant(boolean(), at)
        finally:
            p.endProbe(pr)
            for sn in (snaps.v or ()):
                sn.v.changed = sn.changed
                sn.v.shared = sn.shared

    def sandbox(self):
        sub = Checker(p=self.p, of=self.of, letters=self.letters, count=self.count)
        for sc in (Field_(self, 'scopes').v or ()):
            sc2 = Scope()
            extend_vec_(Field_(sc2, 'of'), vec_all_(Field_(sc, 'of')))
            push_vec_(Field_(sub, 'scopes'), sc2)
        for f in (Field_(self, 'frames').v or ()):
            cf = Frame(name=f.name, result=f.result, throws_=f.throws_, deferred=f.deferred, inUnsafe=f.inUnsafe, gather=f.gather, constBlock=f.constBlock, depth=f.depth, named=f.named)
            push_vec_(Field_(sub, 'frames'), cf)
        return sub

    def valued_Within(self, e, _u_233, want):
        return self.valued_Expr(e.of, e.of.at, want)

    def valued_Several(self, e, at, want):
        types = Box_(None)
        items = Box_(None)
        while True:
            if (t := want) is not None:
                u = t.there()
                if u.kind == 9 and len_vec_(Field_(u, 'of')) == len_vec_(Field_(e, 'items')):
                    _gives_234 = u
                    break
                _gives_234 = None
                break
            else:
                _gives_234 = None
                break
            break
        of = _gives_234
        for i in range(len_vec_(Field_(e, 'items'))):
            if (u := of) is not None:
                itemWant = Field_(u, 'of').v[i]
            else:
                itemWant = None
            v = self.value_3(Field_(e, 'items').v[i], itemWant).some()
            while True:
                if (wt := itemWant) is not None:
                    _gives_235 = self.given(v, wt, v.at)
                    break
                else:
                    _gives_235 = self.concrete(v)
                    break
                break
            v = _gives_235
            push_vec_(items, v)
            push_vec_(types, v.t)
        made = kTuple().asValue(compound(9, b'', vec_all_(types)), at)
        extend_vec_(Field_(made, 'of'), vec_all_(items))
        return made

    def valued_Listed(self, e, at, want):
        item = None
        if (t := want) is not None:
            if t.kind == 8:
                item = t.to()
        made = kList().asValue(basic(14), at)
        for i in range(len_vec_(Field_(e, 'items'))):
            push_vec_(Field_(made, 'of'), self.value_3(Field_(e, 'items').v[i], item))
        return made

    def valued_Gather(self, e, at, _u_236):
        frame = frameOf(b'what a for gives', nothing(), False)
        frame.depth = self.depth()
        frame.gather = True
        frame.inUnsafe = self.inUnsafe()
        push_vec_(Field_(self, 'frames'), frame)
        steps = Box_(None)
        body = Body()
        push_vec_(Field_(body, 'steps'), Field_(e, 'heads').v[0].copy())
        self.block_(body, steps)
        pop_vec_(Field_(self, 'frames'))
        if (puts := frame.puts) is None:
            fatal(b'shiton: a for that gives nothing')
        frame.body = steps.v
        t = puts.value.t.iterOf(frame.throws_)
        return frame.kLambda().asValue(t, at)

    def valued_Field(self, e, at, _u_237):
        return self.fieldOf(self.value(e.of), e.name, at)

    def valued_Index(self, e, at, _u_238):
        v = self.value(e.of).some()
        index = self.value(e.index).some()
        return self.indexed(v, index, e.index.at, at)

    def valued_Lambda(self, e, at, _u_239):
        return e.kUntyped().asValue(basic(16), at)

    def valued_SizeOf(self, e, at, _u_240):
        t = self.p.typeOf_2(e.of, self.letters)
        self.p.sound_2(t, at, True)
        if self.p.isOpaque(t) or t.kind == 17:
            raise Thrown_(Err.make_2(at.error_2(b'nobody says how large a % is', t.said())))
        made = t.kSize().asValue(int_(6), at)
        if t is nothing() or t.kind == 13:
            made.known = num_2(0)
        elif t.kind == 0:
            made.known = num_1(t.count // 8)
        return made

    def valued_Whole(self, e, at, _u_241):
        t = self.p.typeOf_2(e.of, self.letters)
        of = VWhole()
        parts = Box_(None)
        self.partsOf(e.parts, t, at, Field_(of, 'which'), parts)
        made = of.kWhole().asValue(t, at)
        extend_vec_(Field_(made, 'of'), vec_all_(parts))
        return made

    def valued_Name(self, e, at, _u_242):
        return self.nameOf(e.name, at)

    def valued_Literal(self, _u_243, at, _u_244):
        if at.kind == 2:
            return at.number().constant(basic(12), at)
        if at.kind == 4:
            s = at.literal()
            if not len(s) == 1:
                raise Thrown_(Err.make_2(at.error(b'a character is one byte')))
            return num_4(indexAt(s, 0).v).constant(basic(12), at)
        if at.kind == 3:
            return kText(at.string()).asValue(self.p.strOf(at), at)
        if at.text == b'null':
            return kNull().asValue(basic(13), at)
        return num(at.text == b'true').constant(boolean(), at)

    def valued_Giving(self, e, _u_245, want):
        at = e.word
        if e.name == b'_':
            raise Thrown_(Err.make_2(at.error_9([b'a block that gives a value is left by a break: it is of no ', b'name, or of one'])))
        want_ = want
        if (of := None if e.of is None else e.of.copy()) is not None:
            t_ = self.p.typeOf_2(of, self.letters)
            self.p.sound(t_, at)
            want_ = t_
        label = newLabel(False, want_)
        body = Box_(None)
        leaves = self.labelled(e.name, e.body, at, label, body)
        if len_vec_(Field_(label, 'gives')) == 0:
            raise Thrown_(Err.make_2(at.error(b"no break gives this block's value")))
        if not leaves:
            raise Thrown_(Err.make_2(at.error_2(b'this block has a way with no value: each ends with a break, or %', b'leaves')))
        if (of := want_) is not None:
            t = of
        else:
            t = at.agreed(label)
        for x in (Field_(label, 'gives').v or ()):
            if (v := x.value) is not None:
                got = v if t.kind == 12 else self.given(v, t, v.at)
                x.value = got
        name = e.name if not len(e.name) == 0 else b'block'
        made = DoBlock(name=name, label=label, body=body.v)
        return made.kBlock().asValue(t, at)


@dataclass(eq=False)
class Scope(Struct_):
    of: object = None


@dataclass(eq=False)
class Labelled(Struct_):
    name: bytes = b''
    label: object = None


@dataclass(eq=False)
class Frame(Struct_):
    name: bytes = b''
    result: object = None
    throws_: bool = False
    autoThrows: bool = False
    threw: bool = False
    deferred: bool = False
    inUnsafe: bool = False
    gather: bool = False
    constBlock: bool = False
    depth: int = 0
    closes: bool = False
    escapes: bool = False
    named: bool = False
    vars_: object = None
    body: object = None
    leaves: bool = False
    puts: object = None
    bare: object = None
    returns: object = None
    yields: object = None
    tails: object = None
    inlineTo: object = None

    def kLambda(self):
        return Kind('vLambda', self)


@dataclass(eq=False)
class Tails(Struct_):
    at: object = None
    value: object = None


@dataclass(eq=False)
class VOfC(Struct_):
    _vals = {'of': 0}
    name: bytes = b''
    of: object = _field(default_factory=lambda: JsonValue())


@dataclass(eq=False)
class VMade(Struct_):
    of: object = None


@dataclass(eq=False)
class VWhole(Struct_):
    which: object = None

    def kWhole(self):
        return Kind('vWhole', self)


@dataclass(eq=False)
class Which(Struct_):
    name: bytes = b''
    index: int = 0

    def said(self):
        if self.copy().isNamed():
            return self.name
        return filled_2(b'[%]', num_1(self.index).said())

    def isNamed(self):
        return not len(self.name) == 0


@dataclass(eq=False)
class VNew(Struct_):
    which: object = None

    def kNew(self):
        return Kind('vNew', self)


@dataclass(eq=False)
class VGot(Struct_):
    id_: int = 0
    text: object = None


@dataclass(eq=False)
class Num(Struct_):
    below: bool = False
    size: int = 0

    def said(self):
        def _fn_246(f):
            _u_247 = f.out_6(self.copy())
        return fmtStr(_fn_246)

    def isZero(self):
        return self.size == 0

    def constant(self, t, at):
        v = kConst().asValue(t, at)
        v.known = self.copy()
        return v

    def plus(self, b):
        if self.below == b.below:
            size = (self.size + b.size) & 18446744073709551615
            if size < self.size:
                return None
            return signed(self.below, size)
        if self.size >= b.size:
            return signed(self.below, self.size - b.size)
        return signed(b.below, b.size - self.size)

    def minus(self):
        return signed(not self.below, self.size)

    def times(self, b):
        size = (self.size * b.size) & 18446744073709551615
        if self.size != 0 and not size // self.size == b.size:
            return None
        return signed(not self.below == b.below, size)

    def bitsOf(self):
        if self.below:
            return (0 - self.size) & 18446744073709551615
        else:
            return self.size

    def isLess(self, b):
        if not self.below == b.below:
            return self.below
        if self.below:
            return b.size < self.size
        else:
            return self.size < b.size

    def same(self, b):
        return self.below == b.below and self.size == b.size


@dataclass(eq=False)
class Fns(Struct_):
    of: object = None


@dataclass(eq=False)
class ErrorVariant(Struct_):
    name: bytes = b''
    at: object = None
    srcT: object = None
    fieldT: object = None
    boxed: bool = False


@dataclass(eq=False)
class Fields(Struct_):
    names: object = None
    types: object = None

    def indexGet(self, name):
        if (i := self.which(name)) is None:
            return None
        return Field_(self, 'types').v[i]

    def which(self, name):
        for i in range(len_vec_(Field_(self, 'names'))):
            if Field_(self, 'names').v[i] == name:
                return i
        return None


@dataclass(eq=False)
class PendingCall(Struct_):
    value: object = None
    target: object = None


@dataclass(eq=False)
class Probe(Struct_):
    prev: object = None
    allLen: int = 0
    count: int = 0
    waiting: object = None
    pending: object = None
    within: object = None
    instFns: object = None
    globalKeys: object = None
    closureKeys: object = None


@dataclass(eq=False)
class IfaceInfo(Struct_):
    name: bytes = b''
    at: object = None
    first: object = None
    ast: object = None
    state: int = 0
    isMut: bool = False
    directEmbeds: object = None
    allEmbeds: object = None
    ownMethods: object = None
    slots: object = None


@dataclass(eq=False)
class IfaceEmbedInfo(Struct_):
    targetName: bytes = b''
    targetArgs: object = None
    path: object = None
    fieldName: bytes = b''


@dataclass(eq=False)
class IfaceMethodInfo(Struct_):
    _vals = {'result': 0}
    name: bytes = b''
    at: object = None
    recMut: bool = False
    params: object = None
    paramNames: object = None
    result: object = _field(default_factory=lambda: None)
    throws_: bool = False
    originName: bytes = b''
    originArgs: object = None
    path: object = None


@dataclass(eq=False)
class JsonDomSink(Struct_):
    _vals = {'root': 0}
    root: object = _field(default_factory=lambda: None)
    isObj: object = None
    arrs: object = None
    objs: object = None
    keys: object = None

    def onNull(self):
        self.place(jsonNull())
        return True

    def place(self, val):
        if len_vec_(Field_(self, 'isObj')) == 0:
            self.root = val.copy()
            return
        if Field_(self, 'isObj').v[len_vec_(Field_(self, 'isObj')) - 1]:
            if (key := pop_vec_(Field_(self, 'keys'))) is None:
                fatal(b'parse: missing JSON object key')
            put_map_(Item_(Field_(self, 'objs').v, len_vec_(Field_(self, 'objs')) - 1), key, val.copy())
        else:
            push_vec_(Item_(Field_(self, 'arrs').v, len_vec_(Field_(self, 'arrs')) - 1), val.copy())

    def onBool(self, v):
        self.place(jsonBool(v))
        return True

    def onNumber(self, raw):
        self.place(jsonNumber(bytes(raw)))
        return True

    def onString(self, text):
        self.place(jsonString(bytes(text)))
        return True

    def onKey(self, key):
        push_vec_(Field_(self, 'keys'), bytes(key))
        return True

    def onArrayBegin(self):
        push_vec_(Field_(self, 'isObj'), False)
        _u_248 = added_box_(Field_(self, 'arrs'), None)
        return True

    def onArrayEnd(self):
        _u_249 = pop_vec_(Field_(self, 'isObj'))
        _got_250 = pop_double_(Field_(self, 'arrs'))
        if _got_250 is None:
            fatal(b'parse: unbalanced JSON array')
        arr = _got_250[0]
        self.place(jsonArray(arr))
        return True

    def onObjectBegin(self):
        push_vec_(Field_(self, 'isObj'), True)
        _u_251 = added_box_(Field_(self, 'objs'), None)
        return True

    def onObjectEnd(self):
        _u_252 = pop_vec_(Field_(self, 'isObj'))
        _got_253 = pop_double_(Field_(self, 'objs'))
        if _got_253 is None:
            fatal(b'parse: unbalanced JSON object')
        obj = _got_253[0]
        self.place(jsonObject(obj))
        return True


@dataclass(eq=False)
class JsonSink(Struct_):
    tbl_: object = None
    obj_: object = None

    @classmethod
    def make(cls, val_):
        self = cls()
        self.tbl_ = G.c2124__tbl_
        while True:
            _gives_254 = val_
            break
            break
        self.obj_ = _gives_254
        return self

    def onNull(self):
        return self.tbl_.onNull(self.obj_)

    def onBool(self, v):
        return self.tbl_.onBool(self.obj_, v)

    def onNumber(self, raw):
        return self.tbl_.onNumber(self.obj_, raw)

    def onString(self, text):
        return self.tbl_.onString(self.obj_, text)

    def onKey(self, key):
        return self.tbl_.onKey(self.obj_, key)

    def onArrayBegin(self):
        return self.tbl_.onArrayBegin(self.obj_)

    def onArrayEnd(self):
        return self.tbl_.onArrayEnd(self.obj_)

    def onObjectBegin(self):
        return self.tbl_.onObjectBegin(self.obj_)

    def onObjectEnd(self):
        return self.tbl_.onObjectEnd(self.obj_)


@dataclass(eq=False)
class JsonSink_VTable(Struct_):
    onNull: object = None
    onBool: object = None
    onNumber: object = None
    onString: object = None
    onKey: object = None
    onArrayBegin: object = None
    onArrayEnd: object = None
    onObjectBegin: object = None
    onObjectEnd: object = None


@dataclass(eq=False)
class JsonSink_Obj(Struct_):
    tag_: int = 0

    def unnamed(self):
        while True:
            _gives_255 = self
            break
            break
        p_ = _gives_255
        return p_.onNull()

    def unnamed_2(self, a0_):
        while True:
            _gives_256 = self
            break
            break
        p_ = _gives_256
        return p_.onBool(a0_)

    def unnamed_3(self, a0_):
        while True:
            _gives_257 = self
            break
            break
        p_ = _gives_257
        return p_.onNumber(a0_)

    def unnamed_4(self, a0_):
        while True:
            _gives_258 = self
            break
            break
        p_ = _gives_258
        return p_.onString(a0_)

    def unnamed_5(self, a0_):
        while True:
            _gives_259 = self
            break
            break
        p_ = _gives_259
        return p_.onKey(a0_)

    def unnamed_6(self):
        while True:
            _gives_260 = self
            break
            break
        p_ = _gives_260
        return p_.onArrayBegin()

    def unnamed_7(self):
        while True:
            _gives_261 = self
            break
            break
        p_ = _gives_261
        return p_.onArrayEnd()

    def unnamed_8(self):
        while True:
            _gives_262 = self
            break
            break
        p_ = _gives_262
        return p_.onObjectBegin()

    def unnamed_9(self):
        while True:
            _gives_263 = self
            break
            break
        p_ = _gives_263
        return p_.onObjectEnd()


@dataclass(eq=False)
class Room(Struct_):
    size: int = 0
    align: int = 0


@dataclass(eq=False)
class Found(Struct_):
    _vals = {'of': 0}
    group: int = 0
    of: object = _field(default_factory=lambda: JsonValue())


@dataclass(eq=False)
class Choice(Struct_):
    f: object = None
    letters: object = None
    values: object = None
    materialize: int = 0
    recvRank: int = 0
    convRank: int = 0

    def choiceRank(self):
        throwsPen = 0
        for i in range(len_vec_(Field_(self, 'values'))):
            if (e := Field_(self, 'values').v[i].is_.get('vUntyped')) is not None:
                if not e.head.throws_ == Field_(self.f, 'params').v[i].there().throws_:
                    throwsPen = 1
        return self.f.autoRank() * 1000 + self.recvRank * 100 + min(self.convRank, 49) * 2 + throwsPen


@dataclass(eq=False)
class Vec_(Struct_):
    of: object = None

    def leastOut(self, t):
        found = None
        any_ = None
        for n in (Field_(self, 'of').v or ()):
            any_ = lesser(None if any_ is None else any_.copy(), n.copy())
            if not t.holds(n.copy()):
                found = lesser(None if found is None else found.copy(), n.copy())
        return orElse_2(None if found is None else found.copy(), orElse_2(None if any_ is None else any_.copy(), num_2(0)))


@dataclass(eq=False)
class Done(Struct_):
    _vals = {'act': 0}
    act: object = _field(default_factory=lambda: Act())
    leaves: bool = False


@dataclass(eq=False)
class StepTarget(Struct_):
    var_: object = None
    field: object = None

    def conflicts(self, b):
        if not self.var_ is b.var_:
            return False
        if (fa := self.field) is not None:
            if (fb := b.field) is not None:
                return fa == fb
        return True


@dataclass(eq=False)
class Pair(Struct_):
    a: object = None
    b: object = None


@dataclass(eq=False)
class Types(Struct_):
    of: object = None


@dataclass(eq=False)
class VarSnap(Struct_):
    v: object = None
    changed: bool = False
    shared: bool = False


@dataclass(eq=False)
class Errors(Struct_):
    p: object = None
    asked: object = None
    within: object = None
    made: object = None
    globalsDone: object = None
    count: int = 0

    def value(self, v):
        is_ = v.is_
        if is_.tag == 'vRaise':
            return self.raised(Field_(v, 'of').v[0], None, v.at.begun())
        if is_.tag == 'vCaught':
            return self.caught(v)
        if (x := is_.get('vLater')) is not None:
            self.parts(x)
            x.throws_ = False
            return v
        self.parts(v)
        if (x := is_.get('vBlock')) is not None:
            self.steps(Field_(x, 'body'))
        if (x := is_.get('vFunction')) is not None:
            if x.fn_.of is None:
                self.function(x)
        if (of_ := is_.get('vLambda')) is not None:
            says_ = orElse(of_.result, nothing())
            w = Thrower(says=says_, gives=self.p.errorOf(says_) if of_.throws_ else says_)
            of_.result = w.gives
            self.under(w, Field_(of_, 'body'), of_.leaves, v.at)
        return v

    def raised(self, v, caught_, s):
        self.parts(v)
        says_ = v.t
        made = None
        tried = v
        if (of_ := v.is_.get('vConstruct')) is not None:
            x = self.local(b'made', says_, s.at)
            s.put_DoLocal(DoLocal(x, None))
            made = x
            tried = of_.constructs(x.there(s.at), v)
        if (of_ := v.is_.get('vNewConstruct')) is not None:
            for i in range(len_vec_(Field_(v, 'of'))):
                if not Field_(v, 'of').v[i].isFixed():
                    Field_(v, 'of').v[i] = self.aside(b'given', Field_(v, 'of').v[i], s).of(s.at)
            x = self.aside(b'made', VNew().kNew().asValue(says_, s.at), s)
            made = x
            tried = of_.constructs(x.of(s.at), v)
        tried.t = self.p.errorOf(tried.t)
        tried.throws_ = False
        of_ = self.local(b'tried', tried.t, s.at)
        s.put_DoLocal(DoLocal(of_, tried))
        got = kGot().asValue(says_, s.at)
        asked = self.asks(of_, s.at)
        to_ = DoOtherwise(value=asked.value.call(of_.there(s.at)), got=got, cold=True)
        s.put_DoOtherwise(to_)
        why = asked.error.call(of_.there(s.at))
        if (t := caught_) is not None:
            none = DoBreak(label=s.label, value=self.wrong_(t, why, s.at)).asAct(s.at)
            push_vec_(Field_(to_, 'body'), none.copy())
        else:
            self.throws_(why, Field_(to_, 'body'), s.at)
        if (x := made) is not None:
            gives_ = x.of(s.at)
            gives_.place = False
            if (t := caught_) is not None:
                return s.gives(self.right(t, gives_, s.at), False)
            return s.gives(gives_, True)
        if says_ is nothing():
            return v
        return s.gives(got, True)

    def parts(self, v):
        for i in range(len_vec_(Field_(v, 'of'))):
            Field_(v, 'of').v[i] = self.value(Field_(v, 'of').v[i])

    def local(self, name, t, at):
        self.count += 1
        name_ = filled_5(b'%__%', [name, num_1(self.count).said()])
        x = variable(name_, t, at, 0)
        x.changed = True
        x.shared = True
        return x

    def aside(self, name, v, s):
        x = self.local(name, v.t, s.at)
        s.put_DoLocal(DoLocal(x, v))
        return x

    def asks(self, x, at):
        if (known_ := get_map_(Field_(self, 'asked'), x.t)) is not None:
            return known_
        k = self.p.nobody()
        value_ = k.valueOf(x.of(at), at)
        error_ = k.errorOf(x.of(at), at)
        made = Asks(value=value_.callee_(), error=error_.callee_())
        put_map_(Field_(self, 'asked'), x.t, made)
        return made

    def wrong_(self, t, why, at):
        says_ = Field_(t, 'of').v[0]
        if (f := self.p.hookFn(92)) is None:
            raise Thrown_(Err.make_2(at.error(b'the library has no @intrinsic("error.why")')))
        letters = Letters()
        letters.indexPut(Field_(f, 'letters').v[0], says_)
        return self.p.instance(f, letters, at).call(why)

    def throws_(self, why, to_, at):
        w = self.frame()
        push_vec_(to_, DoReturn(value=self.wrong_(w.gives, why, at)).asAct(at))

    def frame(self):
        return Field_(self, 'within').v[len_vec_(Field_(self, 'within')) - 1]

    def right(self, t, v, at):
        says_ = Field_(t, 'of').v[0]
        of_ = orElse(v, kUnit().asValue(nothing(), at))
        if (f := self.p.hookFn(91)) is None:
            raise Thrown_(Err.make_2(at.error(b'the library has no @intrinsic("error.ok")')))
        letters = Letters()
        letters.indexPut(Field_(f, 'letters').v[0], says_)
        return self.p.instance(f, letters, at).call(of_)

    def caught(self, v):
        of_ = Field_(v, 'of').v[0]
        if not same_1(of_.is_.get('vConstruct'), None) or not same_1(of_.is_.get('vNewConstruct'), None):
            return self.raised(of_, v.t, v.at.begun())
        self.parts(of_)
        of_.t = v.t
        of_.throws_ = False
        return of_

    def steps(self, all_):
        was = Box_(None)
        swap_box_(was, all_)
        for i in range(len_vec_(was)):
            self.step__Act(was.v[i], was.v[i].at, all_)

    def step__Act(self, s, at, to_):
        if (x := s.is_.get('doIf')) is not None:
            self.step__DoIf(x, at, to_)
        elif (x := s.is_.get('doEach')) is not None:
            self.step__DoEach(x, at, to_)
        elif (x := s.is_.get('doLoop')) is not None:
            self.step__DoLoop(x, at, to_)
        elif (x := s.is_.get('doStep')) is not None:
            self.step__DoStep(x, at, to_)
        elif (x := s.is_.get('doBlock')) is not None:
            self.step__DoBlock(x, at, to_)
        elif (x := s.is_.get('doDefer')) is not None:
            self.step__DoDefer(x, at, to_)
        elif (x := s.is_.get('doBreak')) is not None:
            self.step__DoBreak(x, at, to_)
        elif (x := s.is_.get('doYield')) is not None:
            self.step__DoYield(x, at, to_)
        elif (x := s.is_.get('doReturn')) is not None:
            self.step__DoReturn(x, at, to_)
        elif (x := s.is_.get('doTail')) is not None:
            self.step__DoTail(x, at, to_)
        elif (x := s.is_.get('doThrow')) is not None:
            self.step__DoThrow(x, at, to_)
        elif (x := s.is_.get('doLocal')) is not None:
            self.step__DoLocal(x, at, to_)
        elif (x := s.is_.get('doNames')) is not None:
            self.step__DoNames(x, at, to_)
        elif (x := s.is_.get('doAssign')) is not None:
            self.step__DoAssign(x, at, to_)
        elif (x := s.is_.get('doChange')) is not None:
            self.step__DoChange(x, at, to_)
        elif (x := s.is_.get('doSay')) is not None:
            self.step__DoSay(x, at, to_)
        elif (x := s.is_.get('doOtherwise')) is not None:
            self.step__DoOtherwise(x, at, to_)
        else:
            fatal(b'sk: an Act of none')

    def step__DoIf(self, s, at, to_):
        s.test = self.value(s.test)
        self.steps(Field_(s, 'then'))
        self.steps(Field_(s, 'other'))
        push_vec_(to_, s.asAct(at))

    def step__DoEach(self, s, at, to_):
        iterated_ = not same_1(s.of.t.iterated(), None)
        throws_ = s.of.throws_ or iterated_ and s.of.t.throws_
        err = None
        if throws_:
            x = self.local(b'tried', self.p.errorOf(nothing()), at)
            push_vec_(to_, DoLocal(x, None).asAct(at))
            err = x
            s.err = x
        if iterated_:
            s.of = self.value(s.of)
        else:
            self.parts(s.of)
        s.of.throws_ = False
        self.steps(Field_(s, 'body'))
        push_vec_(to_, s.asAct(at))
        if (x := err) is not None:
            asked = self.asks(x, at)
            got = kGot().asValue(nothing(), at)
            other = DoOtherwise(value=asked.value.call(x.there(at)), got=got, cold=True)
            why = asked.error.call(x.there(at))
            self.throws_(why, Field_(other, 'body'), at)
            push_vec_(to_, other.asAct(at))

    def step__DoLoop(self, s, at, to_):
        if (test := s.test) is not None:
            s.test = self.value(test)
        self.steps(Field_(s, 'body'))
        push_vec_(to_, s.asAct(at))

    def step__DoStep(self, s, at, to_):
        self.steps(Field_(s, 'body'))
        self.steps(Field_(s, 'steps'))
        push_vec_(to_, s.asAct(at))

    def step__DoBlock(self, s, at, to_):
        self.steps(Field_(s, 'body'))
        push_vec_(to_, s.asAct(at))

    def step__DoDefer(self, s, at, to_):
        self.steps(Field_(s, 'body'))
        push_vec_(to_, s.asAct(at))

    def step__DoBreak(self, s, at, to_):
        if (v := s.value) is not None:
            s.value = self.value(v)
        push_vec_(to_, s.asAct(at))

    def step__DoYield(self, s, at, to_):
        s.value = self.value(s.value)
        w = self.frame()
        if not w.gives is w.says:
            s.stop = self.right(w.gives, None, at)
        push_vec_(to_, s.asAct(at))

    def step__DoReturn(self, s, at, to_):
        w = self.frame()
        more = not w.gives is w.says
        if (v := s.value) is None:
            if more:
                s.value = self.right(w.gives, None, at)
            push_vec_(to_, s.asAct(at))
            return
        while True:
            if not more:
                _gives_264 = self.value(v)
                break
            elif not same_1(v.is_.get('vRaise'), None) and Field_(v, 'of').v[0].isPlain() and v.t is w.says:
                _gives_264 = self.caught(kCaught().asValue(w.gives, v.at).with_(Field_(v, 'of').v[0]))
                break
            else:
                _gives_264 = self.right(w.gives, self.value(v), at)
                break
            break
        s.value = _gives_264
        push_vec_(to_, s.asAct(at))

    def step__DoTail(self, s, at, to_):
        v = s.value
        self.parts(v)
        if v.throws_:
            v.t = self.p.errorOf(v.t)
            v.throws_ = False
        push_vec_(to_, s.copy().asAct(at))

    def step__DoThrow(self, s, at, to_):
        self.throws_(self.value(s.value), to_, at)

    def step__DoLocal(self, s, at, to_):
        if (v := s.value) is not None:
            s.value = self.value(v)
        push_vec_(to_, s.copy().asAct(at))

    def step__DoNames(self, s, at, to_):
        s.value = self.value(s.value)
        push_vec_(to_, s.asAct(at))

    def step__DoAssign(self, s, at, to_):
        s.value = self.value(s.value)
        s.to = self.value(s.to)
        push_vec_(to_, s.copy().asAct(at))

    def step__DoChange(self, s, at, to_):
        s.value = self.value(s.value)
        s.to = self.value(s.to)
        push_vec_(to_, s.copy().asAct(at))

    def step__DoSay(self, s, at, to_):
        v = s.value
        none = v.t is nothing() or v.t.kind == 17
        if none and not same_1(v.is_.get('vRaise'), None):
            of_ = at.begun()
            _u_265 = self.raised(Field_(v, 'of').v[0], None, of_)
            made = DoBlock(name=b'_', label=None, body=of_.of)
            push_vec_(to_, made.asAct(at))
            return
        s.value = self.value(v)
        push_vec_(to_, s.copy().asAct(at))

    def step__DoOtherwise(self, s, at, to_):
        s.value = self.value(s.value)
        self.steps(Field_(s, 'body'))
        if (then := None if s.then is None else s.then.copy()) is not None:
            s.then = self.alone(then)
        push_vec_(to_, s.asAct(at))

    def alone(self, s):
        all_ = Box_(None)
        self.step__Act(s, s.at, all_)
        if len_vec_(all_) == 1:
            return all_.v[0].copy()
        return DoBlock(name=b'_', label=None, body=all_.v).asAct(s.at)

    def function(self, x):
        f = x.fn_
        if f.foreign or has_map_(Field_(self, 'made'), x.id_):
            return
        put_map_(Field_(self, 'made'), x.id_, True)
        w = Thrower(says=x.result, gives=x.result)
        if f.yields:
            w.says = nothing()
            if x.throws_:
                w.gives = self.p.errorOf(nothing())
                x.gives = w.gives
            else:
                w.gives = nothing()
        elif x.throws_:
            w.gives = self.p.errorOf(x.result)
            x.result = w.gives
        self.under(w, Field_(x, 'body'), x.leaves, f.at)

    def under(self, w, of, leaves, at):
        push_vec_(Field_(self, 'within'), w)
        self.steps(of)
        pop_vec_(Field_(self, 'within'))
        if not leaves and not w.gives is w.says:
            push_vec_(of, DoReturn(value=self.right(w.gives, None, at)).asAct(at))


@dataclass(eq=False)
class Asks(Struct_):
    value: object = None
    error: object = None


@dataclass(eq=False)
class Thrower(Struct_):
    says: object = None
    gives: object = None


@dataclass(eq=False)
class Steps(Struct_):
    at: object = None
    label: object = None
    of: object = None

    def gives(self, v, last):
        self.put_DoBreak(DoBreak(label=self.label, value=v))
        return self.asValue(v.t, last)

    def asValue(self, t, last):
        self.label.last = last
        made = DoBlock(name=b'block', label=self.label, body=self.of)
        return made.kBlock().asValue(t, self.at)

    def put_DoLocal(self, of_):
        push_vec_(Field_(self, 'of'), of_.copy().asAct(self.at))

    def put_DoOtherwise(self, of_):
        push_vec_(Field_(self, 'of'), of_.asAct(self.at))

    def put_DoBreak(self, of_):
        push_vec_(Field_(self, 'of'), of_.asAct(self.at))


@dataclass(eq=False)
class Go(Struct_):
    p: object = None
    words: object = None
    cs: object = None
    cStructs: object = None
    counts: object = None
    types: object = None
    todo: object = None
    globals_: object = None
    inits: object = None
    lines: object = None
    deep: int = 0
    count: int = 0
    defers: object = None
    at: object = None
    yielding: bool = False
    yieldErr: object = None
    inlineEach: object = None
    within: object = None

    def function(self, of):
        if (name := of.called) is not None:
            return name
        name = self.once(of.fn_.name)
        of.called = name
        push_vec_(Field_(self, 'todo'), Todo(name, None, of))
        return name

    def once(self, name):
        count = orElse(get_map_(Field_(self, 'counts'), name), 0) + 1
        put_map_(Field_(self, 'counts'), name, count)
        return filled_5(b'%__%', [name, num_1(count).said()])

    def say(self, what, of):
        self.say_2(filled_5(what, [of]))

    def say_2(self, what):
        _t_268 = Field_(self, 'lines')
        def _fn_266(o):
            _u_267 = o.outRepeat(9, self.deep).out(what)
        push_vec_(_t_268, fmtStr(_fn_266))

    def body(self, of, name):
        f = of.fn_
        self.at = f.at
        vars_ = Box_(None)
        named_ = Box_(None)
        for i in range(len_vec_(Field_(of, 'params'))):
            x = of.given(i)
            if (y := x) is not None:
                push_vec_(named_, y)
            push_vec_(vars_, x)
        head = self.heads(vec_all_(vars_), vec_all_(Field_(of, 'params')))
        while True:
            if f.yields:
                if (errT := of.gives) is not None:
                    _gives_269 = filled_5(b' func(*%) func(func(%) bool)', [self.goType(errT), self.goType(of.result)])
                    break
                _gives_269 = filled_5(b' func(func(%) bool)', [self.goType(of.result)])
                break
            else:
                _gives_269 = self.resulting(of.result)
                break
            break
        result = _gives_269
        self.say_3(b'// %:%', [fileOf(f.at.path), num_1(f.at.line).said()])
        self.say_3(b'func %(%)% {', [name, head, result])
        self.deep += 1
        if f.yields:
            if (errT := of.gives) is not None:
                self.say_3(b'return func(res__ *%) func(func(%) bool) {', [self.goType(errT), self.goType(of.result)])
                self.deep += 1
            self.say(b'return func(yield__ func(%) bool) {', self.goType(of.result))
            self.deep += 1
            for x in (named_.v or ()):
                if x.changed:
                    self.say_3(b'% := %', [self.local(x), self.local(x)])
        was = self.yielding
        wasE = self.yieldErr
        self.yielding = f.yields
        self.yieldErr = None
        if f.yields and not same_1(of.gives, None):
            self.yieldErr = b'res__'
        self.steps(vec_all_(Field_(of, 'body')))
        if not f.yields:
            self.lastly(of.result)
        self.yielding = was
        self.yieldErr = wasE
        if f.yields:
            self.deep -= 1
            self.say_2(b'}')
            if not same_1(of.gives, None):
                self.deep -= 1
                self.say_2(b'}')
        self.deep -= 1
        self.say_2(b'}')

    def heads(self, vars_, types):
        b = Box_(None)
        o = Fmt.make_2(b)
        for i in range(len(types)):
            if i != 0:
                _u_270 = o.out(b', ')
            name = b'_'
            if (x := vars_[i]) is not None:
                name = self.local(x)
            _u_271 = o.out(name).outChar(32).out(self.goType(types[i]))
        return bytes(buf_all_(b))

    def local(self, x):
        _got_272 = x.called
        if _got_272 is None:
            return self.own(x.name)
        return _got_272

    def own(self, name):
        if has_map_(Field_(self, 'words'), name):
            return filled_5(b'%__', [name])
        return name

    def goType(self, t):
        if (known_ := get_map_(Field_(self, 'types'), t)) is not None:
            return known_
        made = self.typeAs(t)
        put_map_(Field_(self, 'types'), t, made)
        return made

    def typeAs(self, t):
        kind = t.kind
        if kind == 0:
            return filled_5(b'int%' if t.isSigned() else b'uint%', [num_1(t.count).said()])
        if kind == 1:
            return filled_2(b'float%', t.name[1:])
        if kind == 2:
            return b'bool'
        if kind == 3 or kind == 13:
            return b'struct{}'
        if kind == 17:
            return b''
        if kind == 6:
            return filled_5(b'*%', [self.goType(t.to())])
        if kind == 7:
            of = self.goType(t.to())
            if t.isNil():
                return of
            else:
                return filled_5(b'maybe__[%]', [of])
        if t.isSlice():
            return filled_5(b'[]%', [self.goType(t.to())])
        if kind == 8:
            return filled_5(b'[%]%', [num_1(t.count).said(), self.goType(t.to())])
        if kind == 9:
            b = Box_(None)
            o = Fmt.make_2(b)
            _u_273 = o.out(b'struct{')
            for i in range(len_vec_(Field_(t, 'of'))):
                _u_274 = o.out(b'a' if i == 0 else b'; a').out_2(i).outChar(32).out(self.goType(Field_(t, 'of').v[i]))
            _u_275 = o.outChar(125)
            return bytes(buf_all_(b))
        if kind == 10:
            if (item := t.iterated()) is not None:
                if t.throws_:
                    return filled_5(b'func(*%) func(func(%) bool)', [self.goType(self.p.errorOf(nothing())), self.goType(item)])
                return filled_5(b'func(func(%) bool)', [self.goType(item)])
            b = Box_(None)
            o = Fmt.make_2(b)
            _u_276 = o.out(b'func(')
            takes_ = t.takes()
            for i in range(len(takes_)):
                if i != 0:
                    _u_277 = o.out(b', ')
                _u_278 = o.out(self.goType(takes_[i]))
            _u_279 = o.out(b') ').out(self.goType(self.p.gives(t)))
            return bytes(rstrip(buf_all_(b)))
        if t.isRecord():
            return self.structAs(t)
        fatal(b'shiton: a type Go is not to come to')

    def structAs(self, t):
        ti = self.p.typeIntrinsic(t)
        if ti == 1:
            return b'string'
        if ti == 5:
            return filled_5(b'[]%', [self.goType(t.to())])
        if ti == 6:
            if not self.isComparableKey(Field_(t, 'of').v[0]):
                if (at := self.at) is None:
                    fatal(b'shiton: a HashMap nowhere')
                raise Thrown_(Err.make_2(at.no(b'HashMap of %, which Go cannot compare as a key: use Map', Field_(t, 'of').v[0].said())))
            return filled_5(b'map[%]%', [self.goType(Field_(t, 'of').v[0]), self.goType(Field_(t, 'of').v[1])])
        if ti == 9:
            if not self.isComparableKey(Field_(t, 'of').v[0]):
                if (at := self.at) is None:
                    fatal(b'shiton: a HashSet nowhere')
                raise Thrown_(Err.make_2(at.no(b'HashSet of %, which Go cannot compare as a key: use Set', Field_(t, 'of').v[0].said())))
            return filled_5(b'map[%]struct{}', [self.goType(Field_(t, 'of').v[0])])
        if self.p.layout(t) is not None:
            cname = t.name[2:]
            if has_map_(Field_(self, 'cStructs'), bytes(cname)):
                name = filled_5(b'c__%', [bytes(cname)])
                put_map_(Field_(self, 'types'), t, name)
                return name
            if (at := self.at) is None:
                fatal(b"shiton: a struct of C's, nowhere")
            raise Thrown_(Err.make_2(at.no(b"%, a struct of C's", t.said())))
        name = self.once(t.name)
        push_vec_(Field_(self, 'todo'), Todo(name, t, None))
        put_map_(Field_(self, 'types'), t, name)
        return name

    def isComparableKey(self, t):
        kind = t.kind
        if kind == 0 or kind == 2 or kind == 1:
            return True
        if kind == 6:
            return not self.p.hasCustomSame(t)
        if kind == 8 or kind == 7:
            return self.isComparableKey(t.to())
        if kind == 9:
            for x in (Field_(t, 'of').v or ()):
                if not self.isComparableKey(x):
                    return False
            return True
        if kind == 4:
            ti = self.p.typeIntrinsic(t)
            if ti == 1:
                return True
            if t.isSlice() or ti == 5 or ti == 7 or ti == 6 or ti == 8 or ti == 9:
                return False
            if not same_1(self.p.layout(t), None) or self.p.hasCustomSame(t):
                return False
            for ft in (Field_(self.p.fieldsOf(t), 'types').v or ()):
                if not self.isComparableKey(ft):
                    return False
            return True
        return False

    def resulting(self, t):
        if t.kind == 17:
            return b''
        return filled_5(b' %', [self.goType(t)])

    def say_3(self, what, of):
        self.say_2(filled_5(what, of))

    def steps(self, all_):
        for i in range(len(all_)):
            if (d := all_[i].is_.get('doDefer')) is not None:
                self.deferred(d, all_[i + 1:])
                return
            self.at = all_[i].at
            does(self, all_[i])

    def deferred(self, d, rest):
        needFlag = hasTail(rest) or inlineHasTail(self.inlineEach)
        flag = None
        if needFlag:
            name = self.named(b'done')
            self.say(b'% := false', name)
            flag = name
        self.say_2(b'for range ending__(func() {')
        saved = Box_(None)
        swap_box_(saved, Field_(self, 'defers'))
        if (name := flag) is not None:
            self.deep += 1
            self.say(b'if !% {', name)
            self.under(vec_all_(Field_(d, 'body')))
            self.say_2(b'}')
            self.deep -= 1
        else:
            self.under(vec_all_(Field_(d, 'body')))
        swap_box_(saved, Field_(self, 'defers'))
        self.say_2(b'}) {')
        if (name := flag) is not None:
            push_vec_(Field_(self, 'defers'), GoDefer(d, name))
        self.deep += 1
        self.steps(rest)
        self.deep -= 1
        if flag is not None:
            pop_vec_(Field_(self, 'defers'))
        self.say_2(b'}')

    def named(self, name):
        self.count += 1
        return filled_5(b'%__%', [name, num_1(self.count).said()])

    def under(self, steps):
        self.deep += 1
        self.steps(steps)
        self.deep -= 1

    def does_DoIf(self, s):
        if (x := s.named) is None:
            self.say(b'if % {', self.go(s.test))
            self.under(vec_all_(Field_(s, 'then')))
            self.otherwise(s)
            return
        of = self.go(s.test)
        name = self.target(x)
        if s.test.t.isNil() and name != b'_':
            self.say_3(b'if % := %; % != nil {', [name, of, name])
        else:
            got = self.named(b'got')
            form = b'if % := %; % != nil {' if s.test.t.isNil() else b'if % := %; %.ok {'
            self.say_3(form, [got, of, got])
            form = b'\t% = %.v' if name == b'_' else b'\t% := %.v'
            if not s.test.t.isNil():
                self.say_3(form, [name, got])
        self.under(vec_all_(Field_(s, 'then')))
        self.otherwise(s)

    def go(self, v):
        if (n := None if v.known is None else v.known.copy()) is None:
            of = written(self, v.is_, v)
            if v.isMade():
                if v.t.kind == 7:
                    return filled_5(b'some__[%](%)', [self.goType(v.t.to()), of])
            return of
        if v.t.kind == 2:
            if n.copy().isZero():
                return b'false'
            return b'true'
        if not v.t.kind == 0:
            fatal(b'shiton: a number of no type, in Go')
        return filled_5(b'%(%)', [self.goType(v.t), n.copy().said()])

    def onConst(self, _u_280):
        fatal(b'shiton: a number nobody knows, in Go')

    def onUnit(self, _u_281):
        return b'struct{}{}'

    def onNull(self, v):
        t = self.goType(v.t)
        if v.t.isNil():
            return filled_5(b'(%)(nil)', [t])
        return filled_5(b'(%{})', [t])

    def onText(self, x, _u_282):
        return inGo(x)

    def onEmbed(self, x, _u_283):
        return filled_5(b'bytesOf__(%)', [inGo(x)])

    def onFunction(self, x, _u_284):
        return self.function(x)

    def onOfC(self, x, v):
        return self.ofC(x.name, v.at)

    def ofC(self, name, at):
        if not has_map_(Field_(self, 'cs'), name):
            raise Thrown_(Err.make_2(at.no(b'c.%: bin/shiton/rt.go is where it would be', name)))
        return filled_5(b'c__%', [name])

    def onPlaceOfC(self, x, v):
        raise Thrown_(Err.make_2(v.at.no(b'c.%', x.name)))

    def onSize(self, x, v):
        if not x.kind == 0:
            raise Thrown_(Err.make_2(v.at.no(b'size of a %', x.said())))
        return filled_5(b'%(%)', [self.goType(v.t), num_1(x.count // 8).said()])

    def onLocal(self, x, _u_285):
        return self.local(x)

    def onGlobal(self, x, _u_286):
        of = x
        if (name := of.called) is not None:
            return name
        name = filled_5(b'%__g', [of.name])
        of.called = name
        t = self.p.knownGlobal(of)
        b = Box_(None)
        o = Fmt.make_2(b)
        _u_287 = o.out(b'var ').out(name).outChar(32).out(self.goType(t))
        if (v := of.value) is not None:
            val = self.go(v)
            if v.hasFunction():
                push_vec_(Field_(self, 'inits'), filled_5(b'\t% = %', [name, val]))
            else:
                _u_288 = o.out(b' = ').out(val)
        push_vec_(Field_(self, 'globals_'), bytes(buf_all_(b)))
        return name

    def onNamed(self, _u_289, _u_290):
        fatal(b'shiton: functions of a name, in Go')

    def onMade(self, _u_291, _u_292):
        fatal(b'shiton: what is to be made, in Go')

    def onUntyped(self, _u_293, _u_294):
        fatal(b'shiton: a function of no type, in Go')

    def onLambda(self, x, v):
        if x.gather:
            if (item := v.t.iterated()) is None:
                fatal(b'shiton: a for that gives nothing')
            head = filled_5(b'func(yield__ func(%) bool)', [self.goType(item)])
            was = self.yielding
            wasE = self.yieldErr
            self.yielding = True
            self.yieldErr = None
            if v.t.throws_:
                self.yieldErr = b'res__'
            got = self.made(head, vec_all_(Field_(x, 'body')), basic(17))
            self.yielding = was
            self.yieldErr = wasE
            if v.t.throws_:
                errT = self.goType(self.p.errorOf(nothing()))
                return filled_5(b'func(res__ *%) func(func(%) bool) { return % }', [errT, self.goType(item), got])
            return got
        t = v.t.there()
        result = orElse(x.result, nothing())
        vars_ = Box_(None)
        for of in (Field_(x, 'vars_').v or ()):
            push_vec_(vars_, of)
        head = filled_5(b'func(%)%', [self.heads(vec_all_(vars_), t.takes()), self.resulting(result)])
        was = self.yielding
        wasE = self.yieldErr
        self.yielding = False
        self.yieldErr = None
        got = self.made(head, vec_all_(Field_(x, 'body')), result)
        self.yielding = was
        self.yieldErr = wasE
        return got

    def made(self, head, steps, t):
        was = Box_(None)
        defers = Box_(None)
        swap_box_(was, Field_(self, 'lines'))
        swap_box_(defers, Field_(self, 'defers'))
        self.deep += 1
        self.steps(steps)
        self.lastly(t)
        self.deep -= 1
        swap_box_(defers, Field_(self, 'defers'))
        swap_box_(was, Field_(self, 'lines'))
        def _fn_295(o):
            _u_296 = o.outChar(40).out(head).out(b' {\n')
            for line in (was.v or ()):
                _u_297 = o.out(line).nl()
            _u_298 = o.outRepeat(9, self.deep).out(b'})')
        return fmtStr(_fn_295)

    def lastly(self, t):
        if t.kind == 17:
            return
        if len_vec_(Field_(self, 'lines')) != 0:
            last = Field_(self, 'lines').v[len_vec_(Field_(self, 'lines')) - 1]
            if last[min(self.deep, len(last)):].startswith(b'return '):
                return
        if t is nothing():
            self.say_2(b'return struct{}{}')
            return
        self.say_2(b'panic("nothing comes here")')

    def onLater(self, x, _u_299):
        return self.go(x)

    def onRaise(self, _u_300):
        fatal(b'shiton: a call that throws, in Go')

    def onCaught(self, _u_301):
        fatal(b'shiton: a call that throws, in Go')

    def onAs(self, v):
        s = Field_(v, 'of').v[0].t
        t = v.t
        of = self.go(Field_(v, 'of').v[0])
        if self.goType(s) == self.goType(t):
            return of
        if t.kind == 7:
            return filled_5(b'some__[%](%)', [self.goType(t.to()), of])
        raise Thrown_(Err.make_2(v.at.no(b'% of that', t.said())))

    def onWiden(self, v):
        return filled_5(b'%(%)', [self.goType(v.t), self.go(Field_(v, 'of').v[0])])

    def onWrap(self, v):
        form = b'bit__[%](%)' if Field_(v, 'of').v[0].t is boolean() else b'%(%)'
        return filled_5(form, [self.goType(v.t), self.go(Field_(v, 'of').v[0])])

    def onTo(self, v):
        form = b'bit__[%](%)' if Field_(v, 'of').v[0].t is boolean() else b'to__[%](%)'
        return filled_5(form, [self.goType(v.t), self.go(Field_(v, 'of').v[0])])

    def onCast(self, v):
        s = Field_(v, 'of').v[0].t.there()
        t = v.t.there()
        of = self.go(Field_(v, 'of').v[0])
        if self.goType(Field_(v, 'of').v[0].t) == self.goType(v.t):
            return of
        if s.kind == 6 and t.kind == 6:
            return filled_5(b'(%)(unsafe.Pointer(%))', [self.goType(t), of])
        raise Thrown_(Err.make_2(v.at.no(b'cast of % so', Field_(v, 'of').v[0].t.article())))

    def onTruth(self, v):
        of = Field_(v, 'of').v[0]
        if of.t.isNil():
            return filled_5(b'(% != nil)', [self.go(of)])
        if of.t.kind == 7:
            return filled_5(b'%.ok', [within(self.go(of))])
        return filled_5(b'(% != 0)', [self.go(of)])

    def onNot(self, v):
        return filled_5(b'!%', [self.go(Field_(v, 'of').v[0])])

    def onLogic(self, x, v):
        both_ = x == b'and'
        a = self.go(Field_(v, 'of').v[0])
        b = self.piece(Field_(v, 'of').v[1])
        if len_vec_(Field_(b, 'lines')) == 0:
            return filled_5(b'(% && %)' if both_ else b'(% || %)', [a, b.text])
        got = self.kept(a)
        self.say(b'if % {' if both_ else b'if !% {', got)
        extend_vec_(Field_(self, 'lines'), vec_all_(Field_(b, 'lines')))
        self.say_3(b'\t% = %', [got, b.text])
        self.say_2(b'}')
        return got

    def piece(self, v):
        made = GoPiece(text=b'')
        swap_box_(Field_(made, 'lines'), Field_(self, 'lines'))
        made.text = self.go(v)
        swap_box_(Field_(made, 'lines'), Field_(self, 'lines'))
        return made

    def kept(self, what):
        name = self.named(b't')
        self.say_3(b'% := %', [name, what])
        return name

    def onCompare(self, x, v):
        a = Field_(v, 'of').v[0]
        b = Field_(v, 'of').v[1]
        if (call := a.is_.get('vCall')) is not None:
            if call.fn_.foreign and call.fn_.intrinsic == 76:
                if (n := None if b.known is None else b.known.copy()) is not None:
                    if n.copy().isZero():
                        two = self.several(vec_all_(Field_(a, 'of')))
                        return filled_5(b'(% % %)', [Field_(two, 'of').v[0], x, Field_(two, 'of').v[1]])
        if same_1(a.is_.get('vNull'), None) and same_1(b.is_.get('vNull'), None):
            two = self.several(vec_all_(Field_(v, 'of')))
            return filled_5(b'(% % %)', [Field_(two, 'of').v[0], x, Field_(two, 'of').v[1]])
        of = a if same_1(a.is_.get('vNull'), None) else b
        if of.t.isNil():
            return filled_5(b'(% % nil)', [self.go(of), x])
        form = b'!%.ok' if x == b'==' else b'%.ok'
        return filled_5(form, [within(self.go(of))])

    def several(self, values):
        made = Texts()
        if len(values) == 1:
            push_vec_(Field_(made, 'of'), self.go(values[0]))
            return made
        pieces = Box_(None)
        for v in values:
            push_vec_(pieces, self.piece(v))
        lined = len(values)
        acts = len(values)
        while lined != 0 and len_vec_(Field_(pieces.v[lined - 1], 'lines')) == 0:
            lined -= 1
        while acts != 0 and values[acts - 1].isQuiet():
            acts -= 1
        before = Box_(None)
        resize_vec_(before, len(values), lambda: False)
        kept_ = False
        left = len(values)
        while left != 0:
            left -= 1
            i = left
            v = values[i]
            before.v[i] = i + 1 < lined and not v.isFixed() or i + 1 < acts and not v.isStill() and not v.isCall() or kept_ and not v.isQuiet()
            kept_ = kept_ or before.v[i]
        for i in range(len(values)):
            extend_vec_(Field_(self, 'lines'), vec_all_(Field_(pieces.v[i], 'lines')))
            if before.v[i]:
                push_vec_(Field_(made, 'of'), self.kept(pieces.v[i].text))
            else:
                push_vec_(Field_(made, 'of'), pieces.v[i].text)
        return made

    def onBinary(self, x, v):
        two = self.several(vec_all_(Field_(v, 'of')))
        return self.worked(x, v.t, Field_(two, 'of').v[0], Field_(two, 'of').v[1], Field_(v, 'of').v[1])

    def worked(self, op, t, a, b, by):
        if t is boolean():
            if op == b'^':
                return filled_5(b'(% != %)', [a, b])
            return filled_5(b'and__(%, %)' if op == b'&' else b'or__(%, %)', [a, b])
        if op == b'<<' or op == b'>>':
            if (n := None if by.known is None else by.known.copy()) is not None:
                return filled_5(b'(% % %)', [a, op, n.copy().said()])
            width_ = num_1(t.count).said()
            return filled_5(b'(% % by__(%, %))', [a, op, b, width_])
        if op == b'&' or op == b'|' or op == b'^':
            return filled_5(b'(% % %)', [a, op, b])
        if op == b'+':
            name = b'add'
        elif op == b'-':
            name = b'sub'
        elif op == b'*':
            name = b'mul'
        elif op == b'/':
            name = b'quotient'
        else:
            name = b'rest'
        form = b'%__(%, %)' if t.isSigned() else b'%U__(%, %)'
        return filled_5(form, [name, a, b])

    def onFlip(self, v):
        return filled_5(b'(^%)', [self.go(Field_(v, 'of').v[0])])

    def onField(self, x, v):
        of = Field_(v, 'of').v[0]
        self.goType(of.t)
        return filled_5(b'%.%', [self.base(of), self.own(x)])

    def base(self, v):
        if v.is_.tag == 'vDeref':
            of = Field_(v, 'of').v[0]
            if of.is_.tag == 'vAddress':
                return self.base(Field_(of, 'of').v[0])
            return within(self.go(of))
        return within(self.go(v))

    def onVariant(self, x, v):
        of = Field_(v, 'of').v[0]
        self.goType(of.t)
        fields = self.p.fieldsOf(of.t)
        fname = self.own(Field_(fields, 'names').v[x])
        u = self.kept(self.go(of))
        got = self.named(b't')
        self.say_3(b'var % %', [got, self.goType(v.t)])
        self.say_3(b'if %.tag__ == % {', [u, num_1(x).said()])
        val = filled_5(b'%.%', [u, fname])
        of_ = val if v.t.isNil() else filled_5(b'some__(%)', [val])
        self.say_3(b'\t% = %', [got, of_])
        self.say_2(b'}')
        return got

    def onBits(self, x, v):
        raise Thrown_(Err.make_2(v.at.no(b'%, which is some bits', x)))

    def onIndex(self, v):
        of = Field_(v, 'of').v[0]
        at = Field_(v, 'of').v[1]
        if of.t.isSlice():
            two = self.several(vec_all_(Field_(v, 'of')))
            return filled_5(b'(*at__(%, %))', [Field_(two, 'of').v[0], Field_(two, 'of').v[1]])
        index = self.piece(at)
        lined = not len_vec_(Field_(index, 'lines')) == 0
        base_ = self.base(of)
        if lined or not at.isQuiet():
            if of.place and not of.isStillThere():
                base_ = self.kept(filled_5(b'&%', [base_]))
            elif not of.place and not of.isStill():
                base_ = self.kept(base_)
        extend_vec_(Field_(self, 'lines'), vec_all_(Field_(index, 'lines')))
        if (n := None if at.known is None else at.known.copy()) is not None:
            return filled_5(b'%[%]', [base_, n.copy().said()])
        count = num_1(of.t.count).said()
        return filled_5(b'%[in__(%, %)]', [base_, index.text, count])

    def onDeref(self, v):
        return self.behind(Field_(v, 'of').v[0])

    def behind(self, v):
        if v.is_.tag == 'vAddress':
            return self.go(Field_(v, 'of').v[0])
        return filled_5(b'(*%)', [self.go(v)])

    def onAddress(self, v):
        of = Field_(v, 'of').v[0]
        if of.is_.tag == 'vDeref':
            return self.go(Field_(of, 'of').v[0])
        if of.is_.tag == 'vIndex' and Field_(of, 'of').v[0].t.isSlice():
            two = self.several(vec_all_(Field_(of, 'of')))
            return filled_5(b'at__(%, %)', [Field_(two, 'of').v[0], Field_(two, 'of').v[1]])
        return filled_5(b'&%', [self.go(of)])

    def onItems(self, v):
        return filled_5(b'&%[0]', [self.base(Field_(v, 'of').v[0])])

    def onSlice(self, v):
        return filled_5(b'%[:]', [self.base(Field_(v, 'of').v[0])])

    def onListed(self, v):
        all_ = self.several(vec_all_(Field_(Field_(v, 'of').v[0], 'of')))
        return filled_5(b'(%{%})', [self.goType(v.t), listed(vec_all_(Field_(all_, 'of')))])

    def onList(self, v):
        all_ = self.several(vec_all_(Field_(v, 'of')))
        return filled_5(b'(%{%})', [self.goType(v.t), listed(vec_all_(Field_(all_, 'of')))])

    def onTuple(self, v):
        all_ = self.several(vec_all_(Field_(v, 'of')))
        return filled_5(b'(%{%})', [self.goType(v.t), listed(vec_all_(Field_(all_, 'of')))])

    def onWhole(self, x, v):
        return filled_5(b'(%)', [self.whole(v.t, Field_(x, 'which'), v)])

    def whole(self, t, which, v):
        all_ = self.several(vec_all_(Field_(v, 'of')))
        if t.isSlice():
            return filled_5(b'(%)(nil)', [self.goType(t)])
        if t.kind == 1:
            return b'0'
        if t.kind == 4:
            ti = self.p.typeIntrinsic(t)
            if ti == 5 or ti == 6 or ti == 9:
                return filled_5(b'(%)(nil)', [self.goType(t)])
            if ti == 1:
                return b'""'
        b = Box_(None)
        o = Fmt.make_2(b)
        _u_302 = o.out(self.goType(t)).outChar(123)
        if t.kind == 5:
            if len_vec_(which) != 0:
                _u_303 = o.out(b'tag__: ').out_2(which.v[0].index).out(b', ').out(self.own(which.v[0].name)).out(b': ').out(Field_(all_, 'of').v[0])
            _u_304 = o.outChar(125)
            return bytes(buf_all_(b))
        for i in range(len_vec_(which)):
            part_ = which.v[i].copy()
            if i != 0:
                _u_305 = o.out(b', ')
            if part_.copy().isNamed():
                _u_306 = o.out(self.own(part_.name))
            else:
                _u_307 = o.out_2(part_.index)
            _u_308 = o.out(b': ').out(Field_(all_, 'of').v[i])
        _u_309 = o.outChar(125)
        return bytes(buf_all_(b))

    def onNew(self, x, v):
        t = v.t.to()
        if len_vec_(Field_(x, 'which')) == 0 and len_vec_(Field_(v, 'of')) == 1:
            return filled_5(b'ptr__[%](%)', [self.goType(t), self.go(Field_(v, 'of').v[0])])
        if len_vec_(Field_(x, 'which')) == 0 and len_vec_(Field_(v, 'of')) == 0:
            return filled_5(b'new(%)', [self.goType(t)])
        ti = self.p.typeIntrinsic(t)
        if t.isSlice() or ti == 5 or ti == 6 or ti == 9 or ti == 1:
            return filled_5(b'ptr__(%)', [self.whole(t, Field_(x, 'which'), v)])
        return filled_5(b'(&%)', [self.whole(t, Field_(x, 'which'), v)])

    def onMake(self, v):
        all_ = self.several(vec_all_(Field_(v, 'of')))
        return filled_5(b'(%{%})', [self.goType(v.t), listed(vec_all_(Field_(all_, 'of')))])

    def onConstruct(self, _u_310, v):
        return self.call(v)

    def call(self, v):
        all_ = self.several(vec_all_(Field_(v, 'of')))
        return self.called(v, vec_all_(Field_(all_, 'of')))

    def called(self, v, args):
        if v.is_.tag == 'vThrough':
            if (item := Field_(v, 'of').v[0].t.iterated()) is not None:
                put = self.kept(args[1])
                cb = filled_5(b'func(x__ %) bool { return !%(x__) }', [self.goType(item), put])
                if Field_(v, 'of').v[0].t.throws_:
                    errT = self.goType(self.p.errorOf(nothing()))
                    return filled_5(b'func() % { var res__ %; %(&res__)(%); return res__ }()', [errT, errT, within(args[0]), cb])
                return filled_5(b'%(%)', [within(args[0]), cb])
            return filled_5(b'%(%)', [within(args[0]), listed(args[1:])])
        if (x := v.is_.get('vCallOfC')) is not None:
            return filled_5(b'%(%)', [self.ofC(x.name, v.at), listed(args)])
        if (x := v.is_.get('vCall')) is not None:
            if x.fn_.foreign:
                return self.foreign(x, v, args)
            return filled_5(b'%(%)', [self.function(x), listed(args)])
        if (x := v.is_.get('vConstruct')) is not None:
            if x.fn_.foreign:
                return self.foreign(x, v, args)
            return self.constructed(x, v.t, args, b'made__(%)')
        if (x := v.is_.get('vNewConstruct')) is not None:
            if x.fn_.foreign:
                return filled_5(b'ptr__(%)', [self.foreign(x, v, args)])
            return self.constructed(x, v.t.to(), args, b'madeNew__(%)')
        fatal(b'shiton: a call of nothing')

    def foreign(self, of, v, args):
        id_ = of.fn_.intrinsic
        if id_ == 53 or id_ == 63:
            return filled_5(b'uint32(len(*%))', [args[0]])
        if id_ == 59 or id_ == 67:
            return filled_5(b'clearMap__(%)', [args[0]])
        if id_ == 57:
            return filled_5(b'putMap__(%, %, %)', [args[0], args[1], args[2]])
        if id_ == 65:
            return filled_5(b'putMap__(%, %, struct{}{})', [args[0], args[1]])
        if id_ == 54 or id_ == 55 or id_ == 58 or id_ == 64 or id_ == 66:
            hm = Field_(of, 'params').v[0].behind()
            k = Field_(hm, 'of').v[0]
            q = Field_(of, 'params').v[1]
            isBytes = self.p.typeIntrinsic(k) == 1 and q.isSlice() and q.to() is int_(4)
            if not isBytes and self.goType(q) != self.goType(k):
                kindName = b'HashSet lookup of %' if id_ == 64 or id_ == 66 else b'HashMap lookup of %'
                raise Thrown_(Err.make_2(v.at.no(kindName, filled_5(b'% with %', [k.said(), q.said()]))))
            if id_ == 54 or id_ == 64:
                fn_ = b'hasMapBytes__(%, %)' if isBytes else b'hasMap__(%, %)'
                return filled_5(fn_, [args[0], args[1]])
            if id_ == 58 or id_ == 66:
                fn_ = b'removeMapBytes__(%, %)' if isBytes else b'removeMap__(%, %)'
                return filled_5(fn_, [args[0], args[1]])
            if v.t.isNil():
                fn_ = b'getMapBytesNil__(%, %)' if isBytes else b'getMapNil__(%, %)'
                return filled_5(fn_, [args[0], args[1]])
            fn_ = b'getMapBytesMaybe__(%, %)' if isBytes else b'getMapMaybe__(%, %)'
            return filled_5(fn_, [args[0], args[1]])
        if id_ == 18:
            return filled_5(b'string(%)', [args[0]])
        if id_ == 37:
            return filled_5(b'uint32(len(*%))', [args[0]])
        if id_ == 19:
            return filled_5(b'uint32(len(%))', [args[0]])
        if id_ == 38:
            return filled_5(b'uint32(cap(*%))', [args[0]])
        if id_ == 39:
            return filled_5(b'(*%)', [args[0]])
        if id_ == 20:
            return filled_5(b'bytesOf__(%)', [args[0]])
        if id_ == 21:
            if Field_(of, 'params').v[1].isSlice():
                return filled_5(b'(% == string(%))', [args[0], args[1]])
            return filled_5(b'(% == %)', [args[0], args[1]])
        if id_ == 41:
            return filled_5(b'at__(*%, %)', [args[0], args[1]])
        if id_ == 45:
            elem = Field_(of, 'params').v[0].behind().to()
            if (ctor := self.p.defaultCtor(elem, v.at)) is not None:
                return filled_5(b'resizeVecInit__(%, %, %)', [args[0], args[1], self.function(ctor)])
            return filled_5(b'resizeVec__(%, %)', [args[0], args[1]])
        if id_ == 48:
            elem = Field_(of, 'params').v[0].behind().to()
            if (ctor := self.p.defaultCtor(elem, v.at)) is not None:
                return filled_5(b'addedInit__(%, %)', [args[0], self.function(ctor)])
            return filled_5(b'added__(%)', [args[0]])
        if id_ == 49:
            return filled_5(b'bufNext__(%, %)', [args[0], args[1]])
        if id_ == 50:
            return filled_5(b'bufCommit__(%, %)', [args[0], args[1]])
        if id_ == 43:
            if v.t.isNil():
                return filled_5(b'popNil__(%)', [args[0]])
            return filled_5(b'popMaybe__(%)', [args[0]])
        if id_ == 23:
            return filled_5(b'unsafe.Slice(%, %)', [args[0], args[1]])
        if id_ == 24:
            return filled_5(b'uint32(len(%))', [args[0]])
        if id_ == 25:
            return filled_5(b'items__(%)', [args[0]])
        if id_ == 72 or id_ == 73 or id_ == 74:
            if id_ == 72:
                op = b'+'
            elif id_ == 73:
                op = b'-'
            else:
                op = b'*'
            return filled_5(b'(% % %)', [args[0], op, args[1]])
        if id_ == 75:
            return filled_5(b'(% == %)', [args[0], args[1]])
        if id_ == 76:
            return filled_5(b'cmp__(%, %)', [args[0], args[1]])
        while True:
            if id_ == 10:
                _gives_311 = b'swap'
                break
            if id_ == 11:
                _gives_311 = b'copy'
                break
            if id_ == 26:
                _gives_311 = b'part'
                break
            if id_ == 42:
                _gives_311 = b'pushBack'
                break
            if id_ == 44:
                _gives_311 = b'append'
                break
            if id_ == 46:
                _gives_311 = b'cut'
                break
            if id_ == 47:
                _gives_311 = b'clear'
                break
            if id_ == 80:
                _gives_311 = b'procRun'
                break
            if id_ == 81:
                _gives_311 = b'fsAbs'
                break
            if id_ == 82:
                _gives_311 = b'fsIsDir'
                break
            if id_ == 83:
                _gives_311 = b'fsMkdirAll'
                break
            if id_ == 84:
                _gives_311 = b'fsTempDir'
                break
            if id_ == 85:
                _gives_311 = b'fsRemoveAll'
                break
            if id_ == 86:
                _gives_311 = b'fsExists'
                break
            if id_ == 87:
                _gives_311 = b'fsReadDir'
                break
            if id_ == 88:
                _gives_311 = b'osGetEnv'
                break
            fatal(b'shiton: unhandled intrinsic in Go')
            break
        helper = _gives_311
        return filled_5(b'%__(%)', [helper, listed(args)])

    def constructed(self, of, t, args, form):
        all_ = Box_(None)
        push_vec_(all_, b'x__')
        extend_vec_(all_, args)
        made = filled_5(b'func(x__ *%) { %(%) }', [self.goType(t), self.function(of), listed(vec_all_(all_))])
        return filled_5(form, [made])

    def onNewConstruct(self, _u_312, v):
        return self.call(v)

    def onCall(self, _u_313, v):
        return self.call(v)

    def onCallOfC(self, _u_314, v):
        return self.call(v)

    def onThrough(self, _u_315, v):
        return self.call(v)

    def onBlock(self, x, v):
        if (label := x.label) is None:
            fatal(b'shiton: a block that gives, and no label')
        if label.last:
            self.steps(x.allButLast())
            return self.go(x.lastOf())
        got = self.named(b'gives')
        label.into = got
        label.t = v.t
        self.say_3(b'var % %', [got, self.goType(v.t)])
        self.blockOf(x)
        return got

    def blockOf(self, s):
        if (label := s.label) is None:
            self.say_2(b'{')
            self.under(vec_all_(Field_(s, 'body')))
            self.say_2(b'}')
            return
        name = self.named(b'out')
        was = label.called
        label.called = name
        self.say(b'%:', name)
        self.say_2(b'switch {')
        self.say_2(b'default:')
        self.under(vec_all_(Field_(s, 'body')))
        self.say_2(b'}')
        label.called = was

    def onGot(self, x, _u_316):
        _got_317 = x.text
        if _got_317 is None:
            fatal(b'shiton: what an else is of, and nothing is there')
        return _got_317

    def otherwise(self, s):
        if len_vec_(Field_(s, 'other')) != 0:
            self.say_2(b'} else {')
            self.under(vec_all_(Field_(s, 'other')))
        self.say_2(b'}')

    def target(self, x):
        if x.name == b'_':
            x.called = b'_'
        return self.local(x)

    def does_DoEach(self, s):
        if same_1(s.err, None) and s.of.t.iterated() is None:
            if (x := s.of.is_.get('vCall')) is not None:
                again = False
                for y in (Field_(self, 'within').v or ()):
                    again = again or y is x
                if not again:
                    sc = YieldScan(ok=True)
                    scanYieldActs(vec_all_(Field_(x, 'body')), sc)
                    if sc.ok and sc.yields == 1:
                        self.inlineFor(s, x, sc.hasRet, vec_all_(Field_(sc, 'locals_')))
                        return
        of = self.go(s.of)
        if (err := s.err) is not None:
            of = filled_5(b'%(&%)', [within(of), self.local(err)])
        if len_vec_(Field_(s, 'named')) == 1:
            name = self.target(Field_(s, 'named').v[0])
            if name == b'_':
                self.say(b'for range % {', of)
            else:
                self.say_3(b'for % := range % {', [name, of])
        else:
            got = self.named(b'got')
            self.say_3(b'for % := range % {', [got, of])
            self.say(b'\t_ = %', got)
            for i in range(len_vec_(Field_(s, 'named'))):
                name = self.target(Field_(s, 'named').v[i])
                if name != b'_':
                    self.say_3(b'\t% := %.a%', [name, got, num_1(i).said()])
        self.under(vec_all_(Field_(s, 'body')))
        self.say_2(b'}')

    def inlineFor(self, s, x, hasRet, locals_):
        args = Box_(None)
        if len_vec_(Field_(s.of, 'of')) != 0:
            got = self.several(vec_all_(Field_(s.of, 'of')))
            extend_vec_(args, vec_all_(Field_(got, 'of')))
        allVars = Box_(None)
        extend_vec_(allVars, vec_all_(Field_(x, 'vars_')))
        extend_vec_(allVars, locals_)
        saved = Box_(None)
        for v in (allVars.v or ()):
            push_vec_(saved, v.called)
            if v.name != b'_':
                v.called = self.namedText(v.name)
        outLabel = None
        if hasRet:
            lbl = self.named(b'out')
            outLabel = lbl
            self.say(b'%:', lbl)
            self.say_2(b'switch {')
            self.say_2(b'default:')
        else:
            self.say_2(b'{')
        self.deep += 1
        for i in range(len_vec_(Field_(x, 'params'))):
            if (p := x.given(i)) is not None:
                name = self.target(p)
                self.say_3(b'% := %', [name, args.v[i]])
                self.say(b'_ = %', name)
            elif not Field_(s.of, 'of').v[i].isQuiet():
                self.say(b'_ = %', args.v[i])
        around = self.inlineEach
        wasY = self.yielding
        wasE = self.yieldErr
        e = GoEach(s=s, around=around, yielding=wasY, yieldErr=wasE, outLabel=outLabel)
        extend_vec_(Field_(e, 'within'), vec_all_(Field_(self, 'within')))
        self.inlineEach = e
        self.yielding = True
        self.yieldErr = None
        push_vec_(Field_(self, 'within'), x)
        self.steps(vec_all_(Field_(x, 'body')))
        pop_vec_(Field_(self, 'within'))
        self.inlineEach = around
        self.yielding = wasY
        self.yieldErr = wasE
        self.deep -= 1
        self.say_2(b'}')
        for i in range(len_vec_(allVars)):
            allVars.v[i].called = saved.v[i]

    def namedText(self, name):
        self.count += 1
        return filled_5(b'%__%', [name, num_1(self.count).said()])

    def does_DoLoop(self, s):
        if (test := s.test) is None:
            self.say_2(b'for {')
            self.under(vec_all_(Field_(s, 'body')))
            self.say_2(b'}')
            return
        self.deep += 1
        of = self.piece(test)
        self.deep -= 1
        if len_vec_(Field_(of, 'lines')) == 0:
            self.say(b'for % {', of.text)
            self.under(vec_all_(Field_(s, 'body')))
            self.say_2(b'}')
            return
        self.say_2(b'for {')
        extend_vec_(Field_(self, 'lines'), vec_all_(Field_(of, 'lines')))
        self.say(b'\tif !% {', of.text)
        self.say_2(b'\t\tbreak')
        self.say_2(b'\t}')
        self.under(vec_all_(Field_(s, 'body')))
        self.say_2(b'}')

    def does_DoStep(self, s):
        self.say_2(b'{')
        self.under(vec_all_(Field_(s, 'body')))
        self.say_2(b'}')
        self.steps(vec_all_(Field_(s, 'steps')))

    def does_DoBlock(self, s):
        self.blockOf(s)

    def does_DoDefer(self, _u_318):
        fatal(b'shiton: a defer, in Go')

    def does_DoBreak(self, s):
        label = s.label
        if (v := s.value) is not None:
            if (into := label.into) is not None:
                if (t := label.t) is not None:
                    of = v.numbered(t) if v.isNumber() else v
                    self.say_3(b'% = %', [into, self.go(of)])
        if (name := label.called) is None:
            fatal(b'shiton: a break of no block')
        self.say(b'break %', name)

    def does_DoYield(self, s):
        if (e := self.inlineEach) is not None:
            val = self.go(s.value)
            self.say_2(b'{')
            self.deep += 1
            if len_vec_(Field_(e.s, 'named')) == 1:
                name = self.target(Field_(e.s, 'named').v[0])
                if name == b'_':
                    if not s.value.isQuiet():
                        self.say(b'_ = %', val)
                else:
                    self.say_3(b'% := %', [name, val])
            else:
                got = self.named(b'got')
                self.say_3(b'% := %', [got, val])
                self.say(b'_ = %', got)
                for i in range(len_vec_(Field_(e.s, 'named'))):
                    name = self.target(Field_(e.s, 'named').v[i])
                    if name != b'_':
                        self.say_3(b'% := %.a%', [name, got, num_1(i).said()])
            self.inlineEach = e.around
            self.yielding = e.yielding
            self.yieldErr = e.yieldErr
            swap_box_(Field_(self, 'within'), Field_(e, 'within'))
            self.steps(vec_all_(Field_(e.s, 'body')))
            swap_box_(Field_(self, 'within'), Field_(e, 'within'))
            self.inlineEach = e
            self.yielding = True
            self.yieldErr = None
            self.deep -= 1
            self.say_2(b'}')
            return
        self.say(b'if !yield__(%) {', self.go(s.value))
        if (res := self.yieldErr) is not None:
            if (stop := s.stop) is not None:
                self.say_3(b'\t*% = %', [res, self.go(stop)])
        self.say_2(b'\treturn')
        self.say_2(b'}')

    def does_DoReturn(self, s):
        if (e := self.inlineEach) is not None:
            if (lbl := e.outLabel) is not None:
                self.say(b'break %', lbl)
            else:
                fatal(b'shiton: a return in an inlined for with no label')
            return
        if (res := self.yieldErr) is not None:
            if (v := s.value) is not None:
                self.say_3(b'*% = %', [res, self.go(v)])
            self.say_2(b'return')
            return
        if (v := s.value) is not None:
            self.say(b'return %', self.go(v))
        elif self.yielding:
            self.say_2(b'return')
        else:
            self.say_2(b'return struct{}{}')

    def does_DoTail(self, s):
        if len_vec_(Field_(self, 'defers')) != 0:
            all_ = self.several(vec_all_(Field_(s.value, 'of')))
            args = Box_(None)
            for a in (Field_(all_, 'of').v or ()):
                push_vec_(args, self.kept(a))
            saved = Box_(None)
            swap_box_(saved, Field_(self, 'defers'))
            i = len_vec_(saved)
            while i != 0:
                i -= 1
                df = saved.v[i].copy()
                self.say(b'% = true', df.flag)
                self.say_2(b'{')
                self.under(vec_all_(Field_(df.body, 'body')))
                self.say_2(b'}')
            swap_box_(saved, Field_(self, 'defers'))
            expr = self.called(s.value, vec_all_(args))
        else:
            expr = self.go(s.value)
        if s.value.t.kind == 17:
            self.say_2(expr)
            self.say_2(b'return')
        else:
            self.say(b'return %', expr)

    def does_DoThrow(self, _u_319):
        fatal(b'shiton: a throw, in Go')

    def does_DoLocal(self, s):
        x = s.named
        if (v := s.value) is not None:
            of = self.go(v)
            name = self.target(x)
            self.say_3(b'% = %' if name == b'_' else b'% := %', [name, of])
        else:
            self.say_3(b'var % %', [self.target(x), self.goType(x.t)])
        if x.t.kind == 8:
            self.say(b'_ = %', self.local(x))

    def does_DoNames(self, s):
        got = self.kept(self.go(s.value))
        for i in range(len_vec_(Field_(s, 'named'))):
            x = Field_(s, 'named').v[i]
            name = self.target(x)
            if name != b'_':
                self.say_3(b'% := %.a%', [name, got, num_1(i).said()])

    def does_DoAssign(self, s):
        place = s.to
        v = self.go(s.value)
        to_ = self.piece(place)
        if len_vec_(Field_(to_, 'lines')) != 0 and not s.value.isFixed() or not place.isQuiet() and not s.value.isStill() or not s.value.isQuiet() and not place.isStillThere():
            v = self.kept(v)
        extend_vec_(Field_(self, 'lines'), vec_all_(Field_(to_, 'lines')))
        self.say_3(b'% = %', [to_.text, v])

    def does_DoChange(self, s):
        place = s.to
        by = self.go(s.value)
        if not s.value.isQuiet():
            by = self.kept(by)
        to_ = self.piece(place)
        if len_vec_(Field_(to_, 'lines')) != 0 and not s.value.isFixed():
            by = self.kept(by)
        extend_vec_(Field_(self, 'lines'), vec_all_(Field_(to_, 'lines')))
        name = to_.text
        if not place.isQuiet() or place.is_.tag == 'vIndex':
            name = filled_5(b'(*%)', [self.kept(filled_5(b'&%', [name]))])
        self.say_3(b'% = %', [name, self.worked(s.op, place.t, name, by, s.value)])

    def does_DoSay(self, s):
        t = s.value.t
        of = self.go(s.value)
        if t.kind == 17 or not same_1(s.value.is_.get('vThrough'), None) and not same_1(Field_(s.value, 'of').v[0].t.iterated(), None) and not Field_(s.value, 'of').v[0].t.throws_:
            self.say_2(of)
        else:
            self.say(b'_ = %', of)

    def does_DoOtherwise(self, s):
        t = s.value.t
        got = self.kept(self.go(s.value))
        if (told := s.got.is_.get('vGot')) is None:
            fatal(b'shiton: an else of nothing')
        told.text = got if t.isNil() else filled_5(b'%.v', [got])
        self.say(b'if % == nil {' if t.isNil() else b'if !%.ok {', got)
        self.under(vec_all_(Field_(s, 'body')))
        self.say_2(b'}')
        if (then := None if s.then is None else s.then.copy()) is not None:
            does(self, then)

    def structOf(self, t, name):
        fields = self.p.fieldsOf(t)
        self.say(b'type % struct {', name)
        if t.kind == 5:
            self.say_2(b'\ttag__ uint32')
        for i in range(len_vec_(Field_(fields, 'names'))):
            of = self.goType(Field_(fields, 'types').v[i])
            self.say_3(b'\t% %', [self.own(Field_(fields, 'names').v[i]), of])
        self.say_2(b'}')


@dataclass(eq=False)
class Todo(Struct_):
    name: bytes = b''
    struct_: object = None
    of: object = None


@dataclass(eq=False)
class GoDefer(Struct_):
    body: object = None
    flag: bytes = b''


@dataclass(eq=False)
class GoEach(Struct_):
    s: object = None
    around: object = None
    yielding: bool = False
    yieldErr: object = None
    outLabel: object = None
    within: object = None


@dataclass(eq=False)
class GoPiece(Struct_):
    text: bytes = b''
    lines: object = None


@dataclass(eq=False)
class Texts(Struct_):
    of: object = None


@dataclass(eq=False)
class YieldScan(Struct_):
    yields: int = 0
    hasRet: bool = False
    ok: bool = False
    locals_: object = None


@dataclass(eq=False)
class Py(Struct_):
    p: object = None
    words: object = None
    cs: object = None
    cStructs: object = None
    classes: object = None
    classNames: object = None
    classList: object = None
    reached: object = None
    seenInst: object = None
    directCtors: object = None
    byInst: object = None
    freeFns: object = None
    globalList: object = None
    seenGlobal: object = None
    seenType: object = None
    lines: object = None
    globals_: object = None
    deep: int = 0
    count: int = 0
    frame: object = None
    homes: object = None
    aliased: object = None
    usedTop: object = None
    boxLoop: int = 0
    inLoop: object = None
    varFrame: object = None
    boxFrames: object = None
    pyCaps: object = None
    at: object = None

    def reachInst(self, of):
        if has_map_(Field_(self, 'seenInst'), of.id_):
            return
        put_map_(Field_(self, 'seenInst'), of.id_, True)
        push_vec_(Field_(self, 'reached'), of)
        was = self.at
        self.at = of.fn_.at
        for pt in (Field_(of, 'params').v or ()):
            self.reachType(pt)
        self.reachType(of.result)
        self.reachSteps(vec_all_(Field_(of, 'body')))
        self.at = was

    def reachType(self, t):
        if has_map_(Field_(self, 'seenType'), t):
            return
        put_map_(Field_(self, 'seenType'), t, True)
        if t.kind == 6 or t.kind == 7 or t.isSlice() or t.kind == 8:
            self.reachType(t.to())
            return
        if t.kind == 9 or t.kind == 10:
            for x in (Field_(t, 'of').v or ()):
                self.reachType(x)
            return
        if self.isVec(t):
            self.reachType(t.to())
            return
        if self.isMap(t):
            k = Field_(t, 'of').v[0]
            v = Field_(t, 'of').v[1]
            self.reachType(k)
            self.reachType(v)
            if self.isOwnRecord(k):
                self.reachMapKey(k)
            return
        if self.isSet(t):
            k = Field_(t, 'of').v[0]
            self.reachType(k)
            if self.isOwnRecord(k):
                self.reachMapKey(k)
            return
        if not self.isOwnRecord(t):
            return
        if self.p.layout(t) is not None:
            if has_map_(Field_(self, 'cStructs'), bytes(t.name[2:])):
                return
            if (at := self.at) is None:
                fatal(b"shiton: a struct of C's, nowhere")
            raise Thrown_(Err.make_2(at.noPython(b"has no %, a struct of C's", [t.said()])))
        if not has_map_(Field_(self, 'classes'), t):
            base = self.own(t.name)
            name = base
            n = 2
            while has_map_(Field_(self, 'classNames'), name):
                name = filled_5(b'%_%', [base, num_1(n).said()])
                n += 1
            put_map_(Field_(self, 'classNames'), name, True)
            cls = PyClass(name=name, t=t)
            put_map_(Field_(self, 'classes'), t, cls)
            push_vec_(Field_(self, 'classList'), cls)
            fields = self.p.fieldsOf(t)
            for fname in (Field_(fields, 'names').v or ()):
                put_map_(Field_(cls, 'fields'), self.own(fname), True)
            for ft in (Field_(fields, 'types').v or ()):
                self.reachType(ft)

    def isVec(self, t):
        return self.p.typeIntrinsic(t) == 5

    def isMap(self, t):
        return self.p.typeIntrinsic(t) == 7

    def isOwnRecord(self, t):
        if not t.isRecord() or t.isSlice():
            return False
        ti = self.p.typeIntrinsic(t)
        return not ti == 5 and not ti == 7 and not ti == 8 and not ti == 9 and not ti == 1

    def reachMapKey(self, k):
        if (fns := get_map_(Field_(self.p, 'functions'), b'hash')) is not None:
            for f in (Field_(fns, 'of').v or ()):
                for inst in (Field_(f, 'instances').v or ()):
                    if len_vec_(Field_(inst, 'params')) == 1 and Field_(inst, 'params').v[0].behind() is k:
                        self.reachInst(inst)
        if (fns := get_map_(Field_(self.p, 'functions'), b'same')) is not None:
            for f in (Field_(fns, 'of').v or ()):
                for inst in (Field_(f, 'instances').v or ()):
                    if len_vec_(Field_(inst, 'params')) == 2 and Field_(inst, 'params').v[0].behind() is k and Field_(inst, 'params').v[1].behind() is k:
                        self.reachInst(inst)

    def isSet(self, t):
        ti = self.p.typeIntrinsic(t)
        return ti == 8 or ti == 9

    def own(self, name):
        if has_map_(Field_(self, 'words'), name):
            return filled_5(b'%_', [name])
        return name

    def reachSteps(self, all_):
        i = 0
        while i < len(all_):
            if isThrowsPair(all_, i):
                if (loc := all_[i].is_.get('doLocal')) is None:
                    fatal(b'shiton: throws pair')
                if (v := loc.value) is None:
                    fatal(b'shiton: throws pair')
                if (other := all_[i + 1].is_.get('doOtherwise')) is None:
                    fatal(b'shiton: throws pair')
                self.reachVal(Field_(v, 'of').v[0])
                if (ev := errorBind(vec_all_(Field_(other, 'body')), loc.named)) is not None:
                    self.reachType(ev.t)
                    self.reachSteps(vec_all_(Field_(other, 'body'))[1:])
                else:
                    self.reachSteps(vec_all_(Field_(other, 'body')))
                if (then := None if other.then is None else other.then.copy()) is not None:
                    self.reachAct(then)
                i += 2
            else:
                self.reachAct(all_[i])
                i += 1

    def reachVal(self, v):
        was = self.at
        self.at = v.at
        self.reachType(v.t)
        is_ = v.is_
        if (x := is_.get('vGlobal')) is not None:
            if not has_map_(Field_(self, 'seenGlobal'), x.name):
                put_map_(Field_(self, 'seenGlobal'), x.name, True)
                t = self.p.knownGlobal(x)
                self.reachType(t)
                if (init := x.value) is not None:
                    self.reachVal(init)
                push_vec_(Field_(self, 'globalList'), x)
        elif (x := is_.get('vFunction')) is not None:
            self.reachInst(x)
        elif (x := is_.get('vCall')) is not None:
            for a in (Field_(v, 'of').v or ()):
                self.reachVal(a)
            if x.fn_.foreign:
                for lt in (Field_(x.letters, 'types').v or ()):
                    if (t := lt) is not None:
                        self.reachType(t)
                if x.fn_.intrinsic == 45 or x.fn_.intrinsic == 48:
                    elem = Field_(x, 'params').v[0].behind().to()
                    if (ctor := self.p.defaultCtor(elem, v.at)) is not None:
                        self.reachInst(ctor)
            else:
                if x.fn_.name == b'construct' and x.fn_.maker == 0:
                    add_hashset_(Field_(self, 'directCtors'), x.id_)
                self.reachInst(x)
            self.at = was
            return
        elif (x := is_.get('vConstruct')) is not None:
            for a in (Field_(v, 'of').v or ()):
                self.reachVal(a)
            if x.fn_.foreign:
                for lt in (Field_(x.letters, 'types').v or ()):
                    if (t := lt) is not None:
                        self.reachType(t)
            else:
                self.reachInst(x)
            self.at = was
            return
        elif (x := is_.get('vNewConstruct')) is not None:
            for a in (Field_(v, 'of').v or ()):
                self.reachVal(a)
            if x.fn_.foreign:
                for lt in (Field_(x.letters, 'types').v or ()):
                    if (t := lt) is not None:
                        self.reachType(t)
            else:
                self.reachInst(x)
            self.at = was
            return
        elif (x := is_.get('vLambda')) is not None:
            for vr in (Field_(x, 'vars_').v or ()):
                self.reachType(vr.t)
            self.reachSteps(vec_all_(Field_(x, 'body')))
        elif (x := is_.get('vBlock')) is not None:
            self.reachSteps(vec_all_(Field_(x, 'body')))
        elif (x := is_.get('vLater')) is not None:
            self.reachVal(x)
        for a in (Field_(v, 'of').v or ()):
            self.reachVal(a)
        self.at = was

    def reachAct(self, act):
        was = self.at
        self.at = act.at
        is_ = act.is_
        if (s := is_.get('doIf')) is not None:
            self.reachVal(s.test)
            if (x := s.named) is not None:
                self.reachType(x.t)
            self.reachSteps(vec_all_(Field_(s, 'then')))
            self.reachSteps(vec_all_(Field_(s, 'other')))
        elif (s := is_.get('doEach')) is not None:
            self.reachVal(s.of)
            for x in (Field_(s, 'named').v or ()):
                self.reachType(x.t)
            self.reachSteps(vec_all_(Field_(s, 'body')))
        elif (s := is_.get('doLoop')) is not None:
            self.reachVal_2(s.test)
            self.reachSteps(vec_all_(Field_(s, 'body')))
        elif (s := is_.get('doStep')) is not None:
            self.reachSteps(vec_all_(Field_(s, 'body')))
            self.reachSteps(vec_all_(Field_(s, 'steps')))
        elif (s := is_.get('doBlock')) is not None:
            self.reachSteps(vec_all_(Field_(s, 'body')))
        elif (s := is_.get('doDefer')) is not None:
            self.reachSteps(vec_all_(Field_(s, 'body')))
        elif (s := is_.get('doBreak')) is not None:
            self.reachVal_2(s.value)
        elif (s := is_.get('doYield')) is not None:
            self.reachVal(s.value)
        elif (s := is_.get('doReturn')) is not None:
            self.reachVal_2(s.value)
        elif (s := is_.get('doTail')) is not None:
            self.reachVal(s.value)
        elif (s := is_.get('doThrow')) is not None:
            self.reachVal(s.value)
        elif (s := is_.get('doLocal')) is not None:
            self.reachType(s.named.t)
            self.reachVal_2(s.value)
        elif (s := is_.get('doNames')) is not None:
            for x in (Field_(s, 'named').v or ()):
                self.reachType(x.t)
            self.reachVal(s.value)
        elif (s := is_.get('doAssign')) is not None:
            self.reachVal(s.to)
            self.reachVal(s.value)
        elif (s := is_.get('doChange')) is not None:
            self.reachVal(s.to)
            self.reachVal(s.value)
        elif (s := is_.get('doSay')) is not None:
            self.reachVal(s.value)
        elif (s := is_.get('doOtherwise')) is not None:
            self.reachVal(s.value)
            self.reachSteps(vec_all_(Field_(s, 'body')))
            if (then := None if s.then is None else s.then.copy()) is not None:
                self.reachAct(then)
        self.at = was

    def reachVal_2(self, v):
        if (x := v) is not None:
            self.reachVal(x)

    def plan(self):
        generics = Box_(None)
        for inst in (Field_(self, 'reached').v or ()):
            if len_vec_(Field_(inst.fn_, 'letters')) > 0:
                push_vec_(generics, inst)
            else:
                self.registerOne(inst)
        topUsed = Box_(None)
        for cls in (Field_(self, 'classList').v or ()):
            put_map_(topUsed, cls.name, True)
        classUsed = Box_(None)
        resize_vec_(classUsed, len_vec_(Field_(self, 'classList')), lambda: None)
        for i in range(len_vec_(Field_(self, 'classList'))):
            cls = Field_(self, 'classList').v[i]
            for k, _u_320 in map_items_(Field_(cls, 'fields')):
                put_map_(Item_(classUsed.v, i), k, True)
            self.nameClassMethods(cls, Item_(classUsed.v, i))
        self.nameFreeFns(topUsed, 0)
        byFn = Box_(None)
        fnKeys = Box_(None)
        for inst in (generics.v or ()):
            key = filled_5(b'%:%:%', [inst.fn_.name, inst.fn_.at.path, num_1(inst.fn_.at.line).said()])
            if (g := get_map_(byFn, key)) is not None:
                grp = g
            else:
                made = InstGroup()
                put_map_(byFn, key, made)
                push_vec_(fnKeys, key)
                grp = made
            push_vec_(Field_(grp, 'of'), inst)
        freeStart = len_vec_(Field_(self, 'freeFns'))
        addedOnClass = Box_(None)
        for key in (fnKeys.v or ()):
            if (grp := get_map_(byFn, key)) is not None:
                groups = Box_(None)
                for inst in (Field_(grp, 'of').v or ()):
                    owner = self.ownerOf(inst)
                    ctor = not same_1(owner, None) and inst.fn_.name == b'construct' and inst.fn_.maker == 0
                    ck = self.callsKey(vec_all_(Field_(inst, 'body')))
                    merged = False
                    if (keyStr := ck) is not None:
                        _out_321 = False
                        while True:
                            for g in (groups.v or ()):
                                if g.poly and g.owner is owner and g.ctor == ctor and self.sameSignature(g.of, inst):
                                    if (gk := self.callsKey(vec_all_(Field_(g.of, 'body')))) is not None:
                                        if gk == keyStr:
                                            push_vec_(Field_(g, 'insts'), inst)
                                            put_map_(Field_(self, 'byInst'), inst.id_, g)
                                            merged = True
                                            _out_321 = True
                                            break
                            if _out_321:
                                break
                            break
                    if not merged:
                        pf = PyFn(of=inst, owner=owner, ctor=ctor, name=b'', poly=not same_1(ck, None))
                        push_vec_(Field_(pf, 'insts'), inst)
                        put_map_(Field_(self, 'byInst'), inst.id_, pf)
                        push_vec_(groups, pf)
                        if (cls := owner) is not None:
                            if ctor:
                                push_vec_(Field_(cls, 'ctors'), pf)
                            else:
                                push_vec_(Field_(cls, 'methods'), pf)
                            put_map_(addedOnClass, cls.name, True)
                        else:
                            push_vec_(Field_(self, 'freeFns'), pf)
        for i in range(len_vec_(Field_(self, 'classList'))):
            cls = Field_(self, 'classList').v[i]
            if has_map_(addedOnClass, cls.name):
                self.nameClassMethods(cls, Item_(classUsed.v, i))
        self.nameFreeFns(topUsed, freeStart)
        for cls in (Field_(self, 'classList').v or ()):
            for m in (Field_(cls, 'methods').v or ()):
                if m.of.fn_.name == b'hash' and len_vec_(Field_(m.of, 'params')) == 1:
                    cls.hashFn = m
                if m.of.fn_.name == b'same' and len_vec_(Field_(m.of, 'params')) == 2 and Field_(m.of, 'params').v[1].behind() is cls.t:
                    cls.sameFn = m

    def registerOne(self, inst):
        owner = self.ownerOf(inst)
        ctor = not same_1(owner, None) and inst.fn_.name == b'construct' and inst.fn_.maker == 0
        pf = PyFn(of=inst, owner=owner, ctor=ctor, name=b'')
        push_vec_(Field_(pf, 'insts'), inst)
        put_map_(Field_(self, 'byInst'), inst.id_, pf)
        if (cls := owner) is not None:
            if ctor:
                push_vec_(Field_(cls, 'ctors'), pf)
            else:
                push_vec_(Field_(cls, 'methods'), pf)
        else:
            push_vec_(Field_(self, 'freeFns'), pf)

    def ownerOf(self, of):
        if len_vec_(Field_(of, 'params')) == 0:
            return None
        if Field_(of.fn_, 'params').v[0].behind().kind == 11:
            return None
        b0 = Field_(of, 'params').v[0].behind()
        if not self.isOwnRecord(b0):
            return None
        if (cls := get_map_(Field_(self, 'classes'), b0)) is None:
            return None
        if of.fn_.name == b'construct':
            return cls
        if cls.isReservedMethod(self.own(of.fn_.name)):
            return None
        return cls

    def nameClassMethods(self, cls, used):
        unnamedCtors = Box_(None)
        for m in (Field_(cls, 'ctors').v or ()):
            if len(m.name) == 0:
                push_vec_(unnamedCtors, m)
        if len_vec_(unnamedCtors) > 0:
            self.nameGroup(b'make', vec_all_(unnamedCtors), 1, used, True)
        groups = Box_(None)
        order = Box_(None)
        for m in (Field_(cls, 'methods').v or ()):
            if len(m.name) == 0:
                base = self.own(m.of.fn_.name)
                if (g_ := get_map_(groups, base)) is not None:
                    g = g_
                else:
                    made = PyGroup()
                    put_map_(groups, base, made)
                    push_vec_(order, base)
                    g = made
                push_vec_(Field_(g, 'of'), m)
        for base in (order.v or ()):
            if (g := get_map_(groups, base)) is not None:
                self.nameGroup(base, vec_all_(Field_(g, 'of')), 1, used, True)

    def nameGroup(self, base, group, argIdx, used, isMethod):
        if len(group) == 1 and not has_map_(used, base):
            group[0].name = base
            put_map_(used, base, True)
            return
        distinct = len(group) > 1
        seen = Box_(None)
        if distinct:
            _out_322 = False
            while True:
                for f in group:
                    if len_vec_(Field_(f.of, 'params')) <= argIdx:
                        distinct = False
                        _out_322 = True
                        break
                    bt = Field_(f.of, 'params').v[argIdx].behind()
                    if not self.isOwnRecord(bt) or has_map_(seen, bt.name):
                        distinct = False
                        _out_322 = True
                        break
                    put_map_(seen, bt.name, True)
                if _out_322:
                    break
                break
        if distinct:
            for f in group:
                tname = Field_(f.of, 'params').v[argIdx].behind().name
                cand = filled_5(b'%_%', [base, tname])
                n = 2
                while has_map_(used, cand):
                    cand = filled_5(b'%_%_%', [base, tname, num_1(n).said()])
                    n += 1
                f.name = cand
                put_map_(used, cand, True)
            return
        for i in range(len(group)):
            cand = base
            n = 2
            if i > 0 or has_map_(used, cand):
                if not isMethod and has_map_(used, cand) and i == 0:
                    cand = filled_5(b'%_1', [base])
                while has_map_(used, cand):
                    cand = filled_5(b'%_%', [base, num_1(n).said()])
                    n += 1
            group[i].name = cand
            put_map_(used, cand, True)

    def nameFreeFns(self, used, from_):
        groups = Box_(None)
        order = Box_(None)
        for i in range(from_, len_vec_(Field_(self, 'freeFns'))):
            f = Field_(self, 'freeFns').v[i]
            if len(f.name) == 0:
                base = self.own(f.of.fn_.name)
                if (g_ := get_map_(groups, base)) is not None:
                    g = g_
                else:
                    made = PyGroup()
                    put_map_(groups, base, made)
                    push_vec_(order, base)
                    g = made
                push_vec_(Field_(g, 'of'), f)
        for base in (order.v or ()):
            if (g := get_map_(groups, base)) is not None:
                self.nameGroup(base, vec_all_(Field_(g, 'of')), 0, used, False)

    def callsKey(self, all_):
        b = Box_(None)
        o = Fmt.make_2(b)
        try:
            ok = self.callsKey_2(all_, o)
        except Thrown_:
            fatal(b'shiton: callsKey failed')
        if not ok:
            return None
        return bytes(buf_all_(b))

    def callsKey_2(self, all_, o):
        for i in range(len(all_)):
            is_ = all_[i].is_
            if (s := is_.get('doIf')) is not None:
                if not self.valCallsKey(s.test, o) or not self.callsKey_2(vec_all_(Field_(s, 'then')), o) or not self.callsKey_2(vec_all_(Field_(s, 'other')), o):
                    return False
            elif (s := is_.get('doEach')) is not None:
                if not self.valCallsKey(s.of, o) or not self.callsKey_2(vec_all_(Field_(s, 'body')), o):
                    return False
            elif (s := is_.get('doLoop')) is not None:
                if (v := s.test) is not None:
                    if not self.valCallsKey(v, o):
                        return False
                if not self.callsKey_2(vec_all_(Field_(s, 'body')), o):
                    return False
            elif (s := is_.get('doStep')) is not None:
                if not self.callsKey_2(vec_all_(Field_(s, 'body')), o) or not self.callsKey_2(vec_all_(Field_(s, 'steps')), o):
                    return False
            elif (s := is_.get('doBlock')) is not None:
                if not self.callsKey_2(vec_all_(Field_(s, 'body')), o):
                    return False
            elif (s := is_.get('doDefer')) is not None:
                if not self.callsKey_2(vec_all_(Field_(s, 'body')), o):
                    return False
            elif (s := is_.get('doBreak')) is not None:
                if (v := s.value) is not None:
                    if not self.valCallsKey(v, o):
                        return False
            elif (s := is_.get('doYield')) is not None:
                if not self.valCallsKey(s.value, o):
                    return False
            elif (s := is_.get('doReturn')) is not None:
                if (v := s.value) is not None:
                    if not self.valCallsKey(v, o):
                        return False
            elif (s := is_.get('doTail')) is not None:
                if not self.valCallsKey(s.value, o):
                    return False
            elif (s := is_.get('doThrow')) is not None:
                if not self.valCallsKey(s.value, o):
                    return False
            elif (s := is_.get('doLocal')) is not None:
                if same_1(s.value, None):
                    return False
                if (v := s.value) is not None:
                    if not self.valCallsKey(v, o):
                        return False
            elif (s := is_.get('doNames')) is not None:
                if not self.valCallsKey(s.value, o):
                    return False
            elif (s := is_.get('doAssign')) is not None:
                if not self.valCallsKey(s.to, o) or not self.valCallsKey(s.value, o):
                    return False
            elif (s := is_.get('doChange')) is not None:
                if not self.valCallsKey(s.to, o) or not self.valCallsKey(s.value, o):
                    return False
            elif (s := is_.get('doSay')) is not None:
                if not self.valCallsKey(s.value, o):
                    return False
            elif (s := is_.get('doOtherwise')) is not None:
                if not self.valCallsKey(s.value, o) or not self.callsKey_2(vec_all_(Field_(s, 'body')), o):
                    return False
                if (then := None if s.then is None else s.then.copy()) is not None:
                    if not self.callsKey_2([then.copy()], o):
                        return False
        return True

    def valCallsKey(self, v, o):
        if self.isDouble(v.t):
            return False
        is_ = v.is_
        if is_.tag == 'vSize' or is_.tag == 'vWhole' or is_.tag == 'vNew' or is_.tag == 'vMake' or is_.tag == 'vCast':
            return False
        if (x := is_.get('vCall')) is not None:
            if x.fn_.foreign:
                id_ = x.fn_.intrinsic
                if not id_ == 69 and not id_ == 70 and not id_ == 72 and not id_ == 73 and not id_ == 74 and not id_ == 75 and not id_ == 76 and not id_ == 77 and not id_ == 21 and not id_ == 24 and not id_ == 27 and not id_ == 30 and not id_ == 31 and not id_ == 32 and not id_ == 33:
                    return False
                _u_323 = o.out(b'B:').out_2(id_).outChar(59)
            elif (f := get_map_(Field_(self, 'byInst'), x.id_)) is not None:
                _u_324 = o.out(b'M:' if not same_1(f.owner, None) else b'F:').out(f.name).outChar(59)
            else:
                return False
        elif (x := is_.get('vConstruct')) is not None:
            if (f := get_map_(Field_(self, 'byInst'), x.id_)) is not None:
                _u_325 = o.out(b'C:')
                if (cls := f.owner) is not None:
                    _u_326 = o.out(cls.name).outChar(46)
                _u_327 = o.out(f.name).outChar(59)
            else:
                return False
        elif (x := is_.get('vNewConstruct')) is not None:
            if (f := get_map_(Field_(self, 'byInst'), x.id_)) is not None:
                _u_328 = o.out(b'C:')
                if (cls := f.owner) is not None:
                    _u_329 = o.out(cls.name).outChar(46)
                _u_330 = o.out(f.name).outChar(59)
            else:
                return False
        elif (x := is_.get('vLambda')) is not None:
            if not self.callsKey_2(vec_all_(Field_(x, 'body')), o):
                return False
        elif (x := is_.get('vBlock')) is not None:
            if not self.callsKey_2(vec_all_(Field_(x, 'body')), o):
                return False
        elif (x := is_.get('vLater')) is not None:
            if not self.valCallsKey(x, o):
                return False
        for a in (Field_(v, 'of').v or ()):
            if not self.valCallsKey(a, o):
                return False
        return True

    def isDouble(self, t):
        if not t.kind == 7:
            return False
        inner = t.to()
        return inner.kind == 7 or self.isVec(inner) or self.isMap(inner) or self.isSet(inner)

    def sameSignature(self, a, b):
        if not len_vec_(Field_(a, 'params')) == len_vec_(Field_(b, 'params')):
            return False
        if not self.isDouble(a.result) == self.isDouble(b.result):
            return False
        for i in range(len_vec_(Field_(a, 'params'))):
            pa = Field_(a, 'params').v[i]
            pb = Field_(b, 'params').v[i]
            if not self.isDouble(pa) == self.isDouble(pb) or not self.isThing(pa) == self.isThing(pb) or not self.hasThings(pa) == self.hasThings(pb):
                return False
        return True

    def isThing(self, t):
        return t.kind == 8 or self.isOwnRecord(t)

    def hasThings(self, t):
        if self.isThing(t):
            return True
        if not t.kind == 7 and not t.kind == 9:
            return False
        for x in (Field_(t, 'of').v or ()):
            if self.hasThings(x):
                return True
        return False

    def emitClass(self, cls):
        t = cls.t
        fields = self.p.fieldsOf(t)
        count = len_vec_(Field_(fields, 'names'))
        self.deep = 0
        if t.kind == 5:
            self.say(b'class %(Union_):', cls.name)
            self.deep = 1
            self.say(b"_tag0 = '%'", Field_(fields, 'names').v[0])
            z0 = self.zero(Field_(fields, 'types').v[0])
            self.say(b'_val0 = staticmethod(lambda: %)', z0)
            vals = Box_(None)
            for i in range(count):
                if self.hasThings(Field_(fields, 'types').v[i]):
                    push_vec_(vals, filled_5(b"'%': %", [Field_(fields, 'names').v[i], num_1(self.depth(Field_(fields, 'types').v[i])).said()]))
            if len_vec_(vals) > 0:
                self.say(b'_vals = {%}', listed(vec_all_(vals)))
            if (hf := cls.hashFn) is not None:
                if (sf := cls.sameFn) is not None:
                    self.say_2(b'')
                    self.say_2(b'def __hash__(self):')
                    self.say(b'    return self.%()', hf.name)
                    self.say_2(b'')
                    self.say_2(b'def __eq__(self, o):')
                    self.say(b'    return self.%(o)', sf.name)
            for m in (Field_(cls, 'ctors').v or ()):
                self.say_2(b'')
                self.emitFn(m, 1)
            for m in (Field_(cls, 'methods').v or ()):
                self.say_2(b'')
                self.emitFn(m, 1)
            return
        self.say_2(b'@dataclass(eq=False)')
        self.say(b'class %(Struct_):', cls.name)
        self.deep = 1
        vals = Box_(None)
        for i in range(count):
            of = Field_(fields, 'types').v[i]
            fname = self.own(Field_(fields, 'names').v[i])
            if self.hasThings(of):
                push_vec_(vals, filled_5(b"'%': %", [fname, num_1(self.depth(of)).said()]))
        if len_vec_(vals) > 0:
            self.say(b'_vals = {%}', listed(vec_all_(vals)))
        if count == 0 and len_vec_(Field_(cls, 'ctors')) == 0 and len_vec_(Field_(cls, 'methods')) == 0:
            self.say_2(b'pass')
            return
        for i in range(count):
            of = Field_(fields, 'types').v[i]
            fname = self.own(Field_(fields, 'names').v[i])
            self.say_3(b'%: %', [fname, self.fieldSpec(of)])
        if (hf := cls.hashFn) is not None:
            if (sf := cls.sameFn) is not None:
                self.say_2(b'')
                self.say_2(b'def __hash__(self):')
                self.say(b'    return self.%()', hf.name)
                self.say_2(b'')
                self.say_2(b'def __eq__(self, o):')
                self.say(b'    return self.%(o)', sf.name)
        for m in (Field_(cls, 'ctors').v or ()):
            self.say_2(b'')
            self.emitFn(m, 1)
        for m in (Field_(cls, 'methods').v or ()):
            self.say_2(b'')
            self.emitFn(m, 1)

    def say(self, what, of):
        self.say_2(filled_5(what, [of]))

    def say_2(self, what):
        n = self.deep * 4 if not len(what) == 0 else 0
        _t_333 = Field_(self, 'lines')
        def _fn_331(o):
            _u_332 = o.outRepeat(32, n).out(what)
        push_vec_(_t_333, fmtStr(_fn_331))

    def zero(self, t):
        kind = t.kind
        if kind == 2:
            return b'False'
        if kind == 3:
            return b'()'
        if kind == 13:
            return b'None'
        if kind == 0:
            return b'0'
        if kind == 1:
            return b'0.0'
        if t.isSlice():
            if t.to().isByte():
                return b"b''"
            return b'[]'
        if kind == 9:
            all_ = Box_(None)
            for x in (Field_(t, 'of').v or ()):
                push_vec_(all_, self.zero(x))
            return filled_5(b'(%)', [listed(vec_all_(all_))])
        if kind == 8:
            count = num_1(t.count).said()
            if t.to().isByte():
                return filled_5(b'bytearray(%)', [count])
            form = b'[% for _ in range(%)]' if self.hasThings(t.to()) else b'[%] * %'
            return filled_5(form, [self.zero(t.to()), count])
        if self.isVec(t) or self.isMap(t) or self.isSet(t):
            return b'None'
        if self.isStr(t):
            return b"b''"
        if self.isOwnRecord(t):
            return filled_5(b'%()', [self.className(t)])
        return b'None'

    def isStr(self, t):
        return self.p.typeIntrinsic(t) == 1

    def className(self, t):
        if self.p.layout(t) is not None:
            cname = bytes(t.name[2:])
            if has_map_(Field_(self, 'cStructs'), cname):
                return filled_5(b'c__%', [cname])
            if (at := self.at) is None:
                fatal(b"shiton: a struct of C's, nowhere")
            raise Thrown_(Err.make_2(at.noPython(b"has no %, a struct of C's", [t.said()])))
        if (cls := get_map_(Field_(self, 'classes'), t)) is not None:
            return cls.name
        return self.own(t.name)

    def depth(self, t):
        if t.kind == 8 and self.isThing(t.to()):
            return 1 + self.depth(t.to())
        return 0

    def emitFn(self, pf, indent):
        of = pf.of
        f = of.fn_
        self.at = f.at
        clear_map_(Field_(self, 'aliased'))
        clear_map_(Field_(self, 'usedTop'))
        clear_map_(Field_(self, 'inLoop'))
        clear_map_(Field_(self, 'varFrame'))
        clear_vec_(Field_(self, 'boxFrames'))
        clear_vec_(Field_(self, 'pyCaps'))
        self.boxLoop = 0
        self.box(vec_all_(Field_(of, 'body')))
        vars_ = Box_(None)
        for i in range(len_vec_(Field_(of, 'params'))):
            push_vec_(vars_, of.given(i))
        isMethod = not same_1(pf.owner, None) and not pf.ctor
        directCtor = False
        if pf.ctor:
            for inst in (Field_(pf, 'insts').v or ()):
                if has_map_(Field_(self, 'directCtors'), inst.id_):
                    directCtor = True
        savedCalled = None
        if not same_1(pf.owner, None):
            if (x0 := vars_.v[0]) is not None:
                savedCalled = x0.called
                x0.called = b'self'
        before = Box_(None)
        swap_box_(before, Field_(self, 'lines'))
        self.deep = indent + 1
        self.frame = PyFrame(yielding=f.yields)
        ctorParams = Box_(None)
        if pf.ctor:
            params = Box_(None)
            push_vec_(params, b'self' if directCtor else b'cls')
            for i in range(1, len_vec_(vars_)):
                if (x := vars_.v[i]) is not None:
                    pName = self.target(x)
                else:
                    pName = self.named(b'u')
                push_vec_(params, pName)
                push_vec_(ctorParams, pName)
            if not directCtor:
                self.say_2(b'self = cls()')
            if (x0 := vars_.v[0]) is not None:
                put_map_(Field_(self, 'homes'), x0.id_, self.frame)
            for i in range(1, len_vec_(vars_)):
                if (x := vars_.v[i]) is not None:
                    self.boxes(x)
            headStr = listed(vec_all_(params))
        else:
            headStr = self.heads(vec_all_(vars_), isMethod)
        self.steps(vec_all_(Field_(of, 'body')))
        if pf.ctor and not directCtor:
            self.say_2(b'return self')
        self.framed()
        if not same_1(pf.owner, None):
            if (x0 := vars_.v[0]) is not None:
                x0.called = savedCalled
        lines = Box_(None)
        swap_box_(lines, Field_(self, 'lines'))
        swap_box_(Field_(self, 'lines'), before)
        self.deep = indent
        if directCtor:
            self.say_3(b'def _%(%):', [pf.name, headStr])
            extend_vec_(Field_(self, 'lines'), vec_all_(lines))
            self.say_2(b'')
            clsParams = Box_(None)
            push_vec_(clsParams, b'cls')
            extend_vec_(clsParams, vec_all_(ctorParams))
            self.say_2(b'@classmethod')
            self.say_3(b'def %(%):', [pf.name, listed(vec_all_(clsParams))])
            self.deep = indent + 1
            self.say_2(b'self = cls()')
            self.say_3(b'self._%(%)', [pf.name, listed(vec_all_(ctorParams))])
            self.say_2(b'return self')
            self.deep = indent
        else:
            if pf.ctor:
                self.say_2(b'@classmethod')
            self.say_3(b'def %(%):', [pf.name, headStr])
            extend_vec_(Field_(self, 'lines'), vec_all_(lines))

    def box(self, steps):
        for i in range(len(steps)):
            box(self, steps[i])

    def box_2(self, s):
        self.box_3(s.test)
        if (x := s.named) is not None:
            self.noteVar(x)
        self.box(vec_all_(Field_(s, 'then')))
        self.box(vec_all_(Field_(s, 'other')))

    def box_3(self, v):
        is_ = v.is_
        if is_.tag == 'vAddress':
            if (x := Field_(v, 'of').v[0].is_.get('vLocal')) is not None:
                if self.isThing(x.t):
                    put_map_(Field_(self, 'aliased'), x.number, True)
                else:
                    x.boxed = True
        if (x := is_.get('vLocal')) is not None:
            if len_vec_(Field_(self, 'boxFrames')) > 0:
                if has_map_(Field_(self, 'inLoop'), x.number):
                    own = orElse(get_map_(Field_(self, 'varFrame'), x.number), 0)
                    if own < len_vec_(Field_(self, 'boxFrames')):
                        if self.isThing(x.t):
                            put_map_(Field_(self, 'aliased'), x.number, True)
                        else:
                            x.boxed = True
                        for i in range(own, len_vec_(Field_(self, 'boxFrames'))):
                            cap = Field_(self, 'boxFrames').v[i]
                            has = False
                            for existing in (Field_(cap, 'vars_').v or ()):
                                if existing.number == x.number:
                                    has = True
                            if not has:
                                push_vec_(Field_(cap, 'vars_'), x)
        if (x := is_.get('vCall')) is not None:
            if not x.fn_.foreign:
                if (pf := get_map_(Field_(self, 'byInst'), x.id_)) is not None:
                    if same_1(pf.owner, None):
                        put_map_(Field_(self, 'usedTop'), pf.name, True)
        elif (x := is_.get('vConstruct')) is not None:
            if not x.fn_.foreign:
                if (pf := get_map_(Field_(self, 'byInst'), x.id_)) is not None:
                    if (cls := pf.owner) is not None:
                        put_map_(Field_(self, 'usedTop'), cls.name, True)
        elif (x := is_.get('vNewConstruct')) is not None:
            if not x.fn_.foreign:
                if (pf := get_map_(Field_(self, 'byInst'), x.id_)) is not None:
                    if (cls := pf.owner) is not None:
                        put_map_(Field_(self, 'usedTop'), cls.name, True)
        elif (x := is_.get('vFunction')) is not None:
            if (pf := get_map_(Field_(self, 'byInst'), x.id_)) is not None:
                if (cls := pf.owner) is not None:
                    put_map_(Field_(self, 'usedTop'), cls.name, True)
                else:
                    put_map_(Field_(self, 'usedTop'), pf.name, True)
        elif is_.tag == 'vMake' or is_.tag == 'vWhole' or is_.tag == 'vNew':
            bt = v.t.behind()
            if self.isOwnRecord(bt):
                if (cls := get_map_(Field_(self, 'classes'), bt)) is not None:
                    put_map_(Field_(self, 'usedTop'), cls.name, True)
        for x in (Field_(v, 'of').v or ()):
            self.box_3(x)
        if (x := is_.get('vLambda')) is not None:
            wasLoop = self.boxLoop
            self.boxLoop = 0
            cap = PyCap(frame=x)
            push_vec_(Field_(self, 'pyCaps'), cap)
            push_vec_(Field_(self, 'boxFrames'), cap)
            for v_ in (Field_(x, 'vars_').v or ()):
                self.noteVar(v_)
            self.box(vec_all_(Field_(x, 'body')))
            pop_vec_(Field_(self, 'boxFrames'))
            self.boxLoop = wasLoop
        if (x := is_.get('vBlock')) is not None:
            self.box(vec_all_(Field_(x, 'body')))
        if (x := is_.get('vLater')) is not None:
            self.box_3(x)

    def noteVar(self, x):
        if x.name == b'_':
            return
        put_map_(Field_(self, 'varFrame'), x.number, len_vec_(Field_(self, 'boxFrames')))
        if self.boxLoop > 0:
            put_map_(Field_(self, 'inLoop'), x.number, True)

    def box_4(self, s):
        self.box_3(s.of)
        self.boxLoop += 1
        for x in (Field_(s, 'named').v or ()):
            self.noteVar(x)
        self.box(vec_all_(Field_(s, 'body')))
        self.boxLoop -= 1

    def box_5(self, s):
        self.boxLoop += 1
        self.box_6(s.test)
        self.box(vec_all_(Field_(s, 'body')))
        self.boxLoop -= 1

    def box_6(self, v):
        if (x := v) is not None:
            self.box_3(x)

    def box_7(self, s):
        self.box(vec_all_(Field_(s, 'body')))
        self.box(vec_all_(Field_(s, 'steps')))

    def box_8(self, s):
        self.box(vec_all_(Field_(s, 'body')))

    def box_9(self, s):
        self.box(vec_all_(Field_(s, 'body')))

    def box_10(self, s):
        self.box_6(s.value)

    def box_11(self, s):
        self.box_3(s.value)

    def box_12(self, s):
        self.box_6(s.value)

    def box_13(self, s):
        self.box_3(s.value)

    def box_14(self, s):
        self.box_3(s.value)

    def box_15(self, s):
        self.box_6(s.value)
        self.noteVar(s.named)

    def box_16(self, s):
        self.box_3(s.value)
        for x in (Field_(s, 'named').v or ()):
            self.noteVar(x)

    def box_17(self, s):
        self.box_3(s.to)
        self.box_3(s.value)

    def box_18(self, s):
        self.box_3(s.to)
        self.box_3(s.value)

    def box_19(self, s):
        self.box_3(s.value)

    def box_20(self, s):
        self.box_3(s.value)
        self.box(vec_all_(Field_(s, 'body')))
        if (then := None if s.then is None else s.then.copy()) is not None:
            box(self, then)

    def target(self, x):
        if x.name != b'_':
            name = self.own(x.name)
            if has_map_(Field_(self, 'usedTop'), name):
                while has_map_(Field_(self, 'usedTop'), name):
                    name = filled_5(b'%_', [name])
                x.called = name
            return name
        name = self.named(b'u')
        x.called = name
        return name

    def named(self, name):
        self.count += 1
        return filled_5(b'_%_%', [name, num_1(self.count).said()])

    def boxes(self, x):
        put_map_(Field_(self, 'homes'), x.id_, self.frame)
        if x.boxed:
            name = orElse(x.called, self.own(x.name))
            self.say_3(b'% = Box_(%)', [name, name])

    def say_3(self, what, of):
        self.say_2(filled_5(what, of))

    def heads(self, vars_, isMethod):
        names = Box_(None)
        for i in range(len(vars_)):
            if i == 0 and isMethod:
                push_vec_(names, b'self')
            elif (x := vars_[i]) is not None:
                push_vec_(names, self.target(x))
            else:
                push_vec_(names, self.named(b'u'))
        for i in range(len(vars_)):
            if (x := vars_[i]) is not None:
                self.boxes(x)
        return listed(vec_all_(names))

    def steps(self, all_):
        i = 0
        while i < len(all_):
            if (d := all_[i].is_.get('doDefer')) is not None:
                self.deferred(d, all_[i + 1:])
                return
            self.at = all_[i].at
            if isThrowsPair(all_, i):
                self.throwsElse(all_[i], all_[i + 1])
                i += 2
            else:
                self.doStep(all_[i])
                i += 1

    def deferred(self, d, rest):
        flag = None
        if hasTail(rest):
            name = self.named(b'done')
            self.say(b'% = False', name)
            flag = name
        self.say_2(b'try:')
        if (name := flag) is not None:
            push_vec_(Field_(self.frame, 'defers'), PyDefer(d, name))
        self.deep += 1
        before = len_vec_(Field_(self, 'lines'))
        self.steps(rest)
        if len_vec_(Field_(self, 'lines')) == before:
            self.say_2(b'pass')
        self.deep -= 1
        if flag is not None:
            pop_vec_(Field_(self.frame, 'defers'))
        self.say_2(b'finally:')
        saved = Box_(None)
        swap_box_(saved, Field_(self.frame, 'defers'))
        if (name := flag) is not None:
            self.deep += 1
            self.say(b'if not %:', name)
            self.under(vec_all_(Field_(d, 'body')), [])
            self.deep -= 1
        else:
            self.under(vec_all_(Field_(d, 'body')), [])
        swap_box_(saved, Field_(self.frame, 'defers'))

    def under(self, steps, vars_):
        self.deep += 1
        before = len_vec_(Field_(self, 'lines'))
        self.within(steps, vars_)
        if len_vec_(Field_(self, 'lines')) == before:
            self.say_2(b'pass')
        self.deep -= 1

    def within(self, steps, vars_):
        for x in vars_:
            self.boxes(x)
        self.steps(steps)

    def throwsElse(self, locAct, otherAct):
        if (loc := locAct.is_.get('doLocal')) is None:
            fatal(b'shiton: throwsElse')
        if (v := loc.value) is None:
            fatal(b'shiton: throwsElse')
        call = Field_(v, 'of').v[0]
        if (other := otherAct.is_.get('doOtherwise')) is None:
            fatal(b'shiton: throwsElse')
        if (told := other.got.is_.get('vGot')) is None:
            fatal(b'shiton: throwsElse')
        errVar = errorBind(vec_all_(Field_(other, 'body')), loc.named)
        directLocal = None
        if (then := None if other.then is None else other.then.copy()) is not None:
            if (dl := then.is_.get('doLocal')) is not None:
                if (dv := dl.value) is not None:
                    if not same_1(dv.is_.get('vGot'), None) and not dl.named.boxed:
                        directLocal = dl.named
        directReturn = False
        if (then := None if other.then is None else other.then.copy()) is not None:
            if (dr := then.is_.get('doReturn')) is not None:
                if (dv := dr.value) is not None:
                    if not same_1(dv.is_.get('vGot'), None):
                        directReturn = True
        self.say_2(b'try:')
        self.deep += 1
        gotName = None
        if (x := directLocal) is not None:
            rhs = self.given(call)
            self.say_3(b'% = %', [self.target(x), rhs])
            put_map_(Field_(self, 'homes'), x.id_, self.frame)
        elif directReturn:
            rhs = self.given(call)
            self.say(b'return %', rhs)
        elif same_2(None if other.then is None else other.then.copy(), None):
            self.say_2(self.py(call))
        else:
            gn = self.named(b'got')
            gotName = gn
            told.text = gn
            rhs = self.given(call)
            self.say_3(b'% = %', [gn, rhs])
        self.deep -= 1
        if (ev := errVar) is not None:
            en = self.named(b'err')
            self.say(b'except Thrown_ as %:', en)
            self.deep += 1
            whyExpr = filled_5(b'%.why.copy()', [en]) if self.isThing(ev.t) else filled_5(b'%.why', [en])
            self.say_3(b'% = Box_(%)' if ev.boxed else b'% = %', [self.target(ev), whyExpr])
            put_map_(Field_(self, 'homes'), ev.id_, self.frame)
            self.within(vec_all_(Field_(other, 'body'))[1:], [])
            self.deep -= 1
        else:
            self.say_2(b'except Thrown_:')
            self.under(vec_all_(Field_(other, 'body')), [])
        if not same_1(gotName, None):
            if (then := None if other.then is None else other.then.copy()) is not None:
                self.say_2(b'else:')
                self.deep += 1
                self.doStep(then)
                self.deep -= 1

    def given(self, v):
        of = self.py(v)
        if v.place:
            return self.another(v.t, of)
        return of

    def py(self, v):
        if (n := None if v.known is None else v.known.copy()) is None:
            return written(self, v.is_, v)
        if v.t.kind == 2:
            if n.copy().isZero():
                return b'False'
            return b'True'
        return n.copy().said()

    def onConst(self, _u_334):
        fatal(b'shiton: a number nobody knows, in Python')

    def onUnit(self, _u_335):
        return b'()'

    def onNull(self, _u_336):
        return b'None'

    def onText(self, x, _u_337):
        return inPython(x)

    def onEmbed(self, x, _u_338):
        return inPython(x)

    def onFunction(self, x, v):
        v.notByHand()
        if (pf := get_map_(Field_(self, 'byInst'), x.id_)) is None:
            fatal(b'shiton: unreached function in Python')
        if (cls := pf.owner) is not None:
            return filled_5(b'%.%', [cls.name, pf.name])
        return pf.name

    def onOfC(self, x, v):
        return self.ofC(x.name, v.at)

    def ofC(self, name, at):
        if not has_map_(Field_(self, 'cs'), name):
            raise Thrown_(Err.make_2(at.noPython(b'has no c.%: bin/shiton/rt.py is where it would be', [name])))
        return filled_5(b'c__%', [name])

    def onPlaceOfC(self, x, v):
        return self.ofC(x.name, v.at)

    def onSize(self, x, v):
        if not x.kind == 0:
            raise Thrown_(Err.make_2(v.at.noPython(b'does not know how large a % is', [x.said()])))
        return num_1(x.count // 8).said()

    def onLocal(self, x, _u_339):
        return self.local(x, False)

    def local(self, x, changed):
        name = orElse(x.called, self.own(x.name))
        if x.boxed:
            return filled_5(b'%.v', [name])
        if changed and not get_map_(Field_(self, 'homes'), x.id_) is self.frame:
            put(Field_(self.frame, 'outer'), name)
        return name

    def onGlobal(self, x, _u_340):
        return filled_5(b'G.%', [self.own(x.name)])

    def onNamed(self, _u_341, _u_342):
        fatal(b'shiton: functions of a name, in Python')

    def onMade(self, _u_343, _u_344):
        fatal(b'shiton: what is to be made, in Python')

    def onUntyped(self, _u_345, _u_346):
        fatal(b'shiton: a function of no type, in Python')

    def onLambda(self, x, v):
        if x.gather:
            return filled_5(b'Iter_(%)', [self.made([], vec_all_(Field_(x, 'body')), True, x)])
        v.notByHand()
        vars_ = Box_(None)
        for of in (Field_(x, 'vars_').v or ()):
            push_vec_(vars_, of)
        return self.made(vec_all_(vars_), vec_all_(Field_(x, 'body')), False, x)

    def made(self, vars_, steps, yielding, frame):
        name = self.named(b'fn')
        was = Box_(None)
        swap_box_(was, Field_(self, 'lines'))
        self.frame = PyFrame(around=self.frame, yielding=yielding)
        self.deep += 1
        heads_ = self.heads(vars_, False)
        for cap in (Field_(self, 'pyCaps').v or ()):
            if cap.frame is frame:
                if len_vec_(Field_(cap, 'vars_')) != 0:
                    caps = Box_(None)
                    for cv in (Field_(cap, 'vars_').v or ()):
                        cname = orElse(cv.called, self.own(cv.name))
                        push_vec_(caps, filled_5(b'%=%', [cname, cname]))
                    heads_ = filled_5(b'%, *, %', [heads_, listed(vec_all_(caps))]) if len(heads_) != 0 else filled_5(b'*, %', [listed(vec_all_(caps))])
        self.steps(steps)
        self.framed()
        self.deep -= 1
        swap_box_(was, Field_(self, 'lines'))
        _got_347 = self.frame.around
        if _got_347 is None:
            fatal(b'shiton: a function made in none')
        self.frame = _got_347
        self.say_3(b'def %(%):', [name, heads_])
        extend_vec_(Field_(self, 'lines'), vec_all_(was))
        return name

    def framed(self):
        lines = Box_(None)
        swap_box_(lines, Field_(self, 'lines'))
        if len_vec_(Field_(self.frame, 'outer')) != 0:
            self.say(b'nonlocal %', listed(vec_all_(Field_(self.frame, 'outer'))))
        extend_vec_(Field_(self, 'lines'), vec_all_(lines))
        if len_vec_(lines) == 0:
            self.say_2(b'pass')

    def onLater(self, x, _u_348):
        if (of := x.is_.get('vCall')) is None:
            fatal(b'shiton: a call for later of nothing')
        if (pf := get_map_(Field_(self, 'byInst'), of.id_)) is None:
            fatal(b'shiton: unreached later in Python')
        args = self.several(vec_all_(Field_(x, 'of')))
        if (cls := pf.owner) is not None:
            fnExpr = filled_5(b'%.%', [cls.name, pf.name])
        else:
            fnExpr = pf.name
        hasVal = False
        for pt in (Field_(of, 'params').v or ()):
            if self.hasThings(pt):
                hasVal = True
        if hasVal:
            binds = Box_(None)
            callArgs = Box_(None)
            for i in range(len_vec_(Field_(args, 'of'))):
                pName = filled_5(b'_a%', [num_1(i).said()])
                push_vec_(binds, filled_5(b'%=%', [pName, Field_(args, 'of').v[i]]))
                if self.hasThings(Field_(of, 'params').v[i]):
                    push_vec_(callArgs, self.another(Field_(of, 'params').v[i], pName))
                else:
                    push_vec_(callArgs, pName)
            return filled_5(b'Iter_(lambda %: %(%))', [listed(vec_all_(binds)), fnExpr, listed(vec_all_(callArgs))])
        all_ = Box_(None)
        push_vec_(all_, fnExpr)
        extend_vec_(all_, vec_all_(Field_(args, 'of')))
        return filled_5(b'Iter_(%)', [listed(vec_all_(all_))])

    def several(self, values):
        return self.several_2(values, False)

    def several_2(self, values, looked):
        made = Texts()
        for i in range(len(values)):
            was = Box_(None)
            swap_box_(was, Field_(self, 'lines'))
            v = values[i]
            of = self.py(v) if looked else self.given(v)
            swap_box_(was, Field_(self, 'lines'))
            if len_vec_(was) != 0:
                for j in range(i):
                    if not values[j].isSame():
                        Field_(made, 'of').v[j] = self.kept(Field_(made, 'of').v[j], b't')
                extend_vec_(Field_(self, 'lines'), vec_all_(was))
            push_vec_(Field_(made, 'of'), of)
        return made

    def kept(self, what, name):
        name_ = self.named(name)
        self.say_3(b'% = %', [name_, what])
        return name_

    def another(self, t, of):
        if not self.hasThings(t):
            return of
        if self.isOwnRecord(t):
            return filled_5(b'%.copy()', [of])
        if t.kind == 8:
            if not self.hasThings(t.to()):
                return filled_5(b'%.copy()', [of])
            return filled_5(b'copy_(%, %)', [of, num_1(self.depth(t)).said()])
        if t.kind == 9:
            all_ = Box_(None)
            for i in range(len_vec_(Field_(t, 'of'))):
                push_vec_(all_, self.another(Field_(t, 'of').v[i], filled_5(b'%[%]', [of, num_1(i).said()])))
            return filled_5(b'(%)', [listed(vec_all_(all_))])
        inner = self.another(t.to(), self.whatIs(t, of))
        if self.isDouble(t):
            return filled_5(b'None if % is None else (%,)', [of, inner])
        return filled_5(b'None if % is None else %', [of, inner])

    def whatIs(self, t, of):
        return filled_5(b'%[0]' if self.isDouble(t) else b'%', [of])

    def onRaise(self, v):
        return self.py(Field_(v, 'of').v[0])

    def onCaught(self, _u_349):
        fatal(b'shiton: a caught value left behind')

    def onAs(self, v):
        if Field_(v, 'of').v[0].t is nothing():
            if Field_(v, 'of').v[0].is_.tag != 'vUnit':
                self.say_2(self.py(Field_(v, 'of').v[0]))
            return b'()'
        double = self.isDouble(v.t) and v.t.maybes() > Field_(v, 'of').v[0].t.maybes()
        return filled_5(b'(%,)' if double else b'%', [self.given(Field_(v, 'of').v[0])])

    def onWiden(self, v):
        return self.given(Field_(v, 'of').v[0])

    def onWrap(self, v):
        of = self.py(Field_(v, 'of').v[0])
        if Field_(v, 'of').v[0].t is boolean():
            return filled_5(b'int(%)', [of])
        return self.aroundExpr(v.t, of, Field_(v, 'of').v[0])

    def aroundExpr(self, t, of, v):
        if t.isSigned():
            return filled_5(b'signed_(%, %)', [of, num_1(t.count).said()])
        most = 18446744073709551615 >> 64 - t.count
        return filled_5(b'% & %', [self.paren(of, v, 55), num_3(most).said()])

    def paren(self, s, v, need):
        if self.precOf(v) < need:
            return filled_5(b'(%)', [s])
        return s

    def precOf(self, v):
        if not same_2(None if v.known is None else v.known.copy(), None):
            return 100
        is_ = v.is_
        if (x := is_.get('vBlock')) is not None:
            if x.isTernaryBlock():
                return 5
            else:
                return 100
        if (op := is_.get('vLogic')) is not None:
            if op == b'and':
                return 20
            else:
                return 10
        if is_.tag == 'vNot':
            return 30
        if is_.tag == 'vCompare' or is_.tag == 'vTruth':
            return 40
        if (op := is_.get('vBinary')) is not None:
            if op == b'<<' and not v.t.isSigned():
                return 55
            if (op == b'/' or op == b'%') and v.t.isSigned():
                return 100
            return binPrec(op)
        if is_.tag == 'vWrap':
            if Field_(v, 'of').v[0].t is boolean() or v.t.isSigned():
                return 100
            return 55
        if is_.tag == 'vFlip':
            if v.t.isSigned():
                return 90
            else:
                return 50
        if is_.tag == 'vWiden' or is_.tag == 'vTo' or is_.tag == 'vRaise':
            return self.precOf(Field_(v, 'of').v[0])
        if is_.tag == 'vAs':
            if self.isDouble(v.t) and v.t.maybes() > Field_(v, 'of').v[0].t.maybes():
                return 100
            return self.precOf(Field_(v, 'of').v[0])
        if is_.tag == 'vVariant':
            if self.isDouble(v.t):
                return 5
            else:
                return 100
        if (x := is_.get('vCall')) is not None:
            if x.fn_.foreign:
                id_ = x.fn_.intrinsic
                if id_ == 25:
                    return self.precOf(Field_(v, 'of').v[0])
                if id_ == 72 or id_ == 73 or id_ == 74:
                    if v.t.isSigned():
                        return 100
                    else:
                        return 55
                if id_ == 21 or id_ == 30 or id_ == 33 or id_ == 75:
                    return 40
        return 100

    def onTo(self, v):
        of = self.py(Field_(v, 'of').v[0])
        if Field_(v, 'of').v[0].t is boolean():
            return filled_5(b'int(%)', [of])
        return of

    def onCast(self, v):
        s = Field_(v, 'of').v[0].t.there()
        t = v.t.there()
        of = self.py(Field_(v, 'of').v[0])
        if s is t:
            return of
        if s.kind == 6 and t.kind == 6:
            return of
        raise Thrown_(Err.make_2(v.at.noPython(b'has no cast of a % to a %', [Field_(v, 'of').v[0].t.said(), v.t.said()])))

    def onTruth(self, v):
        of = Field_(v, 'of').v[0]
        if (idx := of.is_.get('vVariant')) is not None:
            u = Field_(of, 'of').v[0]
            return filled_5(b'%.tag == %', [self.pySub(u, 100), self.variantTag(u.t, idx)])
        may = of.t.kind == 7
        return filled_5(b'% is not None' if may else b'% != 0', [self.pySub(of, 41)])

    def pySub(self, v, need):
        return self.paren(self.py(v), v, need)

    def variantTag(self, t, idx):
        fields = self.p.fieldsOf(t)
        return filled_5(b"'%'", [Field_(fields, 'names').v[idx]])

    def onNot(self, v):
        inner = Field_(v, 'of').v[0]
        if inner.is_.tag == 'vTruth':
            of = Field_(inner, 'of').v[0]
            if (idx := of.is_.get('vVariant')) is not None:
                u = Field_(of, 'of').v[0]
                return filled_5(b'%.tag != %', [self.pySub(u, 100), self.variantTag(u.t, idx)])
            may = of.t.kind == 7
            return filled_5(b'% is None' if may else b'% == 0', [self.pySub(of, 41)])
        if (x := inner.is_.get('vCall')) is not None:
            if x.fn_.foreign:
                id_ = x.fn_.intrinsic
                if id_ == 33:
                    two = self.several(vec_all_(Field_(inner, 'of')))
                    return filled_5(b'% not in %', [self.paren(Field_(two, 'of').v[1], Field_(inner, 'of').v[1], 41), self.paren(Field_(two, 'of').v[0], Field_(inner, 'of').v[0], 41)])
                if id_ == 21 or id_ == 30:
                    two = self.several(vec_all_(Field_(inner, 'of')))
                    return filled_5(b'% != %', [self.paren(Field_(two, 'of').v[0], Field_(inner, 'of').v[0], 41), self.paren(Field_(two, 'of').v[1], Field_(inner, 'of').v[1], 41)])
        return filled_5(b'not %', [self.pySub(inner, 30)])

    def onLogic(self, x, v):
        a = Field_(v, 'of').v[0]
        b = Field_(v, 'of').v[1]
        if not b.hasSteps():
            p = 20 if x == b'and' else 10
            return filled_5(b'% % %', [self.pySub(a, p), x, self.pySub(b, p + 1)])
        got = self.kept(self.py(a), b't')
        self.say(b'if %:' if x == b'and' else b'if not %:', got)
        self.deep += 1
        self.say_3(b'% = %', [got, self.py(b)])
        self.deep -= 1
        return got

    def onCompare(self, x, v):
        a = Field_(v, 'of').v[0]
        b = Field_(v, 'of').v[1]
        if (call := a.is_.get('vCall')) is not None:
            if call.fn_.foreign and call.fn_.intrinsic == 76:
                if (n := None if b.known is None else b.known.copy()) is not None:
                    if n.copy().isZero():
                        two = self.several_2(vec_all_(Field_(a, 'of')), True)
                        return filled_5(b'% % %', [self.paren(Field_(two, 'of').v[0], Field_(a, 'of').v[0], 41), x, self.paren(Field_(two, 'of').v[1], Field_(a, 'of').v[1], 41)])
        two = self.several_2(vec_all_(Field_(v, 'of')), True)
        t = a.t.there()
        op = x
        if not same_1(a.is_.get('vNull'), None) or not same_1(b.is_.get('vNull'), None) or t.kind == 6 and self.isThing(t.to()):
            op = b'is' if op == b'==' else b'is not'
        return filled_5(b'% % %', [self.paren(Field_(two, 'of').v[0], a, 41), op, self.paren(Field_(two, 'of').v[1], b, 41)])

    def onBinary(self, x, v):
        two = self.several(vec_all_(Field_(v, 'of')))
        return self.operated(x, v.t, Field_(two, 'of').v[0], Field_(two, 'of').v[1], Field_(v, 'of').v[0], Field_(v, 'of').v[1])

    def operated(self, op, t, a, b, va, vb):
        p = binPrec(op)
        sa = a
        if (v_ := va) is not None:
            sa = self.paren(a, v_, p)
        sb = b
        if (v_ := vb) is not None:
            sb = self.paren(b, v_, p + 1)
        if op == b'<<':
            of = filled_5(b'% << %', [sa, sb])
            return t.around(of)
        if op == b'/':
            if t.isSigned():
                return filled_5(b'quot_(%, %)', [a, b])
            return filled_5(b'% // %', [sa, sb])
        if op == b'%':
            if t.isSigned():
                return filled_5(b'rem_(%, %)', [a, b])
            return filled_5(b'% % %', [sa, b'%', sb])
        return filled_5(b'% % %', [sa, op, sb])

    def onFlip(self, v):
        of = self.py(Field_(v, 'of').v[0])
        if v.t.isSigned():
            return filled_5(b'~%', [self.paren(of, Field_(v, 'of').v[0], 90)])
        most = 18446744073709551615 >> 64 - v.t.count
        return filled_5(b'% ^ %', [self.paren(of, Field_(v, 'of').v[0], 50), num_3(most).said()])

    def onField(self, x, v):
        of = Field_(v, 'of').v[0]
        self.className(of.t)
        return filled_5(b'%.%', [self.pySub(of, 100), self.own(x)])

    def onVariant(self, x, v):
        of = Field_(v, 'of').v[0]
        self.className(of.t)
        tag = self.variantTag(of.t, x)
        if self.isDouble(v.t):
            u = self.kept(self.py(of), b'u')
            val = self.another(v.t.to(), filled_5(b'%.val', [u]))
            return filled_5(b'(%,) if %.tag == % else None', [val, u, tag])
        return filled_5(b'%.get(%)', [self.pySub(of, 100), tag])

    def onBits(self, x, v):
        raise Thrown_(Err.make_2(v.at.noPython(b'has no %, which is some bits', [x])))

    def onIndex(self, v):
        two = self.several_2(vec_all_(Field_(v, 'of')), True)
        return filled_5(b'%[%]', [self.paren(Field_(two, 'of').v[0], Field_(v, 'of').v[0], 100), Field_(two, 'of').v[1]])

    def onDeref(self, v):
        of = Field_(v, 'of').v[0]
        if of.isVecAt():
            two = self.several_2(vec_all_(Field_(of, 'of')), True)
            return filled_5(b'%.v[%]', [self.paren(Field_(two, 'of').v[0], Field_(of, 'of').v[0], 100), Field_(two, 'of').v[1]])
        if self.isThing(v.t):
            return self.py(of)
        return filled_5(b'%.v', [self.pySub(of, 100)])

    def onAddress(self, v):
        return self.whereIs(Field_(v, 'of').v[0])

    def whereIs(self, of):
        is_ = of.is_
        if self.isThing(of.t):
            return self.py(of)
        if (x := is_.get('vLocal')) is not None:
            return orElse(x.called, self.own(x.name))
        if (x := is_.get('vGlobal')) is not None:
            return filled_5(b"Field_(G, '%')", [self.own(x.name)])
        if (x := is_.get('vField')) is not None:
            self.className(Field_(of, 'of').v[0].t)
            return filled_5(b"Field_(%, '%')", [self.py(Field_(of, 'of').v[0]), self.own(x)])
        if is_.tag == 'vDeref':
            return self.py(Field_(of, 'of').v[0])
        if is_.tag == 'vIndex':
            two = self.several_2(vec_all_(Field_(of, 'of')), True)
            return filled_5(b'Item_(%, %)', [Field_(two, 'of').v[0], Field_(two, 'of').v[1]])
        raise Thrown_(Err.make_2(of.at.error(b'the Python has no pointer to that')))

    def onItems(self, v):
        of = Field_(v, 'of').v[0]
        self.ofNoThings(v, of.t.to())
        return self.py(of)

    def ofNoThings(self, v, t):
        if self.isThing(t):
            raise Thrown_(Err.make_2(v.at.noPython(b'has no pointer to several %', [t.said()])))

    def onSlice(self, v):
        return self.py(Field_(v, 'of').v[0])

    def onListed(self, v):
        return self.py(Field_(v, 'of').v[0])

    def onList(self, v):
        form = b'bytearray([%])' if v.t.to().isByte() else b'[%]'
        return filled_5(form, [listed(vec_all_(Field_(self.several(vec_all_(Field_(v, 'of'))), 'of')))])

    def onTuple(self, v):
        return filled_5(b'(%)', [listed(vec_all_(Field_(self.several(vec_all_(Field_(v, 'of'))), 'of')))])

    def onWhole(self, x, v):
        all_ = self.several(vec_all_(Field_(v, 'of')))
        return self.whole(v.t, Field_(x, 'which'), vec_all_(Field_(all_, 'of')))

    def whole(self, t, which, of):
        if len_vec_(which) == 0:
            return self.zero(t)
        if t.kind == 5:
            class_ = self.className(t)
            if len_vec_(which) != 0:
                tag = filled_5(b"'%'", [which.v[0].name])
                return filled_5(b'%(%, %)', [class_, tag, of[0]])
            return filled_5(b'%()', [class_])
        if self.isVec(t) or self.isMap(t) or self.isSet(t) or self.isStr(t):
            return self.zero(t)
        parts = Box_(None)
        first = self.zero(t) if t.kind == 8 else self.className(t)
        for i in range(len_vec_(which)):
            part_ = which.v[i].copy()
            if t.kind == 8:
                push_vec_(parts, filled_5(b'(%, %)', [num_1(part_.index).said(), of[i]]))
            else:
                push_vec_(parts, filled_5(b'%=%', [self.own(part_.name), of[i]]))
        form = b'filled_(%, %)' if t.kind == 8 else b'%(%)'
        return filled_5(form, [first, listed(vec_all_(parts))])

    def onNew(self, x, v):
        t = v.t.to()
        if len_vec_(Field_(x, 'which')) == 0 and len_vec_(Field_(v, 'of')) == 1:
            got = self.given(Field_(v, 'of').v[0])
        elif len_vec_(Field_(x, 'which')) == 0 and len_vec_(Field_(v, 'of')) == 0:
            got = self.zero(t)
        else:
            all_ = self.several(vec_all_(Field_(v, 'of')))
            got = self.whole(t, Field_(x, 'which'), vec_all_(Field_(all_, 'of')))
        if not self.isThing(t):
            return filled_5(b'Box_(%)', [got])
        return got

    def onMake(self, v):
        class_ = self.className(v.t)
        all_ = self.several(vec_all_(Field_(v, 'of')))
        return filled_5(b'%(%)', [class_, listed(vec_all_(Field_(all_, 'of')))])

    def onConstruct(self, _u_350, v):
        return self.call(v)

    def call(self, v):
        all_ = self.several(vec_all_(Field_(v, 'of')))
        return self.called(v, vec_all_(Field_(all_, 'of')))

    def called(self, v, args):
        if v.is_.tag == 'vThrough':
            return filled_5(b'%(%)', [self.paren(args[0], Field_(v, 'of').v[0], 100), listed(args[1:])])
        if (x := v.is_.get('vCallOfC')) is not None:
            if x.name == b'strlen' and len(args) == 1:
                return filled_5(b'len(%)', [args[0]])
            return filled_5(b'%(%)', [self.ofC(x.name, v.at), listed(args)])
        if (x := v.is_.get('vCall')) is not None:
            if x.fn_.foreign:
                return self.foreign(x, v, args)
            return self.callFn(x, vec_all_(Field_(v, 'of')), args)
        if (x := v.is_.get('vConstruct')) is not None:
            if x.fn_.foreign:
                return self.foreign(x, v, args)
            return self.callCtor(x, args)
        if (x := v.is_.get('vNewConstruct')) is not None:
            got = self.foreign(x, v, args) if x.fn_.foreign else self.callCtor(x, args)
            if not self.isThing(v.t.to()):
                return filled_5(b'Box_(%)', [got])
            return got
        fatal(b'shiton: a call of nothing')

    def foreign(self, of, v, args):
        return self.foreignOf(of, v, args, False)

    def foreignOf(self, of, v, args, direct):
        id_ = of.fn_.intrinsic
        if id_ == 11:
            if (t := Field_(of.letters, 'types').v[0]) is None:
                fatal(b'shiton: a call of no type')
            r0 = self.paren(args[0], Field_(v, 'of').v[0], 100)
            if not self.hasThings(t):
                return filled_5(b'%[:len(%)] = %', [r0, args[1], args[1]])
            return filled_5(b'set_(%, %, %)', [args[0], args[1], num_1(self.depth(t) + 1).said()])
        if id_ == 10:
            if (t := Field_(of.letters, 'types').v[0]) is None:
                fatal(b'shiton: a call of no type')
            d = self.depth(t)
            if not self.isThing(t):
                return filled_5(b'swap_box_(%, %)', [args[0], args[1]])
            if d == 0:
                return filled_5(b'swap_(%, %)', [args[0], args[1]])
            return filled_5(b'swap_(%, %, %)', [args[0], args[1], num_1(d).said()])
        p0 = Field_(of, 'params').v[0]
        b0 = p0.behind()
        if id_ == 35 or id_ == 36:
            elem = b0.to()
            if self.isBuffer(b0):
                return filled_5(b'bytearray(%)', [args[0]])
            if id_ == 35 and self.hasThings(elem):
                cp = self.another(elem, b'_x')
                return filled_5(b'[% for _x in %]', [cp, args[0]])
            return filled_5(b'list(%)', [args[0]])
        if id_ == 37:
            return filled_5(b'len_vec_(%)', [args[0]])
        if id_ == 39:
            if self.isBuffer(b0):
                if not v.t.sliceMut():
                    return filled_5(b'bytes_vec_(%)', [args[0]])
                return filled_5(b'buf_all_(%)', [args[0]])
            return filled_5(b'vec_all_(%)', [args[0]])
        if id_ == 40:
            if self.isBuffer(b0):
                if not v.t.sliceMut():
                    return filled_5(b'part_bytes_(%, %, %)', [args[0], args[1], args[2]])
                return filled_5(b'part_buf_(%, %, %)', [args[0], args[1], args[2]])
            return filled_5(b'part_vec_(%, %, %)', [args[0], args[1], args[2]])
        if id_ == 42:
            if self.isBuffer(b0):
                return filled_5(b'push_buf_(%, %)', [args[0], args[1]])
            return filled_5(b'push_vec_(%, %)', [args[0], args[1]])
        if id_ == 43:
            if self.isDouble(v.t):
                return filled_5(b'pop_double_(%)', [args[0]])
            return filled_5(b'pop_vec_(%)', [args[0]])
        if id_ == 44:
            elem = b0.to()
            if self.isBuffer(b0):
                return filled_5(b'extend_buf_(%, %)', [args[0], args[1]])
            if self.hasThings(elem):
                cp = self.another(elem, b'_x')
                return filled_5(b'extend_vec_(%, [% for _x in %])', [args[0], cp, args[1]])
            return filled_5(b'extend_vec_(%, %)', [args[0], args[1]])
        if id_ == 41:
            r0 = self.paren(args[0], Field_(v, 'of').v[0], 100)
            elem = b0.to()
            if self.isThing(elem):
                return filled_5(b'%.v[%]', [r0, args[1]])
            return filled_5(b'Item_(%.v, %)', [r0, args[1]])
        if id_ == 51:
            r0 = self.paren(args[0], Field_(v, 'of').v[0], 100)
            if direct:
                return filled_5(b'(%.v or ())', [r0])
            return filled_5(b'Iter_(vec_iter_, %)', [args[0]])
        if id_ == 46:
            return filled_5(b'cut_vec_(%, %)', [args[0], args[1]])
        if id_ == 47:
            return filled_5(b'clear_vec_(%)', [args[0]])
        if id_ == 49:
            return filled_5(b'buf_next_(%, %)', [args[0], args[1]])
        if id_ == 50:
            return filled_5(b'buf_commit_(%, %)', [args[0], args[1]])
        if id_ == 45:
            elem = b0.to()
            if self.isBuffer(b0):
                return filled_5(b'resize_buf_(%, %)', [args[0], args[1]])
            if (ctor := self.p.defaultCtor(elem, v.at)) is not None:
                makeExpr = self.callCtor(ctor, [])
            else:
                makeExpr = self.zero(elem)
            return filled_5(b'resize_vec_(%, %, lambda: %)', [args[0], args[1], makeExpr])
        if id_ == 48:
            elem = b0.to()
            if self.isBuffer(b0):
                return filled_5(b'added_buf_(%)', [args[0]])
            if (ctor := self.p.defaultCtor(elem, v.at)) is not None:
                makeExpr = self.callCtor(ctor, [])
            else:
                makeExpr = self.zero(elem)
            if self.isThing(elem):
                return filled_5(b'added_(%, %)', [args[0], makeExpr])
            return filled_5(b'added_box_(%, %)', [args[0], makeExpr])
        if id_ == 52:
            elem = b0.to()
            if self.isThing(elem):
                return filled_5(b'only_(%, %)', [args[0], args[1]])
            return filled_5(b'only_box_(%, %)', [args[0], args[1]])
        if id_ == 53:
            return filled_5(b'len_vec_(%)', [args[0]])
        if id_ == 54:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            return filled_5(b'has_map_(%, %)', [args[0], k])
        if id_ == 55:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            if self.isDouble(v.t):
                return filled_5(b'get_double_(%, %)', [args[0], k])
            return filled_5(b'get_map_(%, %)', [args[0], k])
        if id_ == 56:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            val = Field_(b0, 'of').v[1]
            if self.isThing(val):
                return filled_5(b'get_map_(%, %)', [args[0], k])
            return filled_5(b'find_map_(%, %)', [args[0], k])
        if id_ == 57:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            return filled_5(b'put_map_(%, %, %)', [args[0], k, args[2]])
        if id_ == 58:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            return filled_5(b'remove_map_(%, %)', [args[0], k])
        if id_ == 59:
            return filled_5(b'clear_map_(%)', [args[0]])
        if id_ == 60:
            items = filled_5(b'map_items_(%)', [args[0]])
            if direct:
                return items
            return filled_5(b'Iter_(map_iter_, %)', [args[0]])
        if id_ == 61 or id_ == 62:
            elem = b0.to()
            isHash = self.p.typeIntrinsic(b0) == 9
            isB = elem.isSlice() and elem.to().isByte()
            if isB:
                if isHash:
                    return filled_5(b'{bytes(_x) for _x in %}', [args[0]])
                return filled_5(b'dict.fromkeys(bytes(_x) for _x in %)', [args[0]])
            if id_ == 61 and self.hasThings(elem):
                cp = self.another(elem, b'_x')
                if isHash:
                    return filled_5(b'{% for _x in %}', [cp, args[0]])
                return filled_5(b'dict.fromkeys(% for _x in %)', [cp, args[0]])
            if isHash:
                return filled_5(b'set(%)', [args[0]])
            return filled_5(b'dict.fromkeys(%)', [args[0]])
        if id_ == 63:
            return filled_5(b'len_vec_(%)', [args[0]])
        if id_ == 64:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            return filled_5(b'has_map_(%, %)', [args[0], k])
        if id_ == 65:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            if self.p.typeIntrinsic(b0) == 9:
                return filled_5(b'add_hashset_(%, %)', [args[0], k])
            return filled_5(b'add_set_(%, %)', [args[0], k])
        if id_ == 66:
            k = self.mapKey(args[1], Field_(v, 'of').v[1], Field_(of, 'params').v[1])
            if self.p.typeIntrinsic(b0) == 9:
                return filled_5(b'remove_hashset_(%, %)', [args[0], k])
            return filled_5(b'remove_map_(%, %)', [args[0], k])
        if id_ == 67:
            return filled_5(b'clear_map_(%)', [args[0]])
        if id_ == 68:
            items = filled_5(b'set_items_(%)', [args[0]])
            if direct:
                return items
            return filled_5(b'Iter_(set_iter_, %)', [args[0]])
        if id_ == 18:
            if self.isExactBytes(Field_(v, 'of').v[0]):
                return args[0]
            return filled_5(b'bytes(%)', [args[0]])
        if id_ == 19:
            return filled_5(b'len(%)', [args[0]])
        if id_ == 20:
            return args[0]
        if id_ == 21:
            return filled_5(b'% == %', [self.paren(args[0], Field_(v, 'of').v[0], 41), self.paren(args[1], Field_(v, 'of').v[1], 41)])
        if id_ == 22:
            return filled_5(b'(hash(%) & 0xffffffff)', [args[0]])
        if id_ == 78:
            return filled_5(b'py_parse_json_(%, %, %, %)', [args[0], args[1], args[2], args[3]])
        if id_ == 79:
            return filled_5(b'py_parse_toml_(%, %)', [args[0], args[1]])
        if id_ == 80:
            return filled_5(b'proc_run_(%, %, %, %)', [args[0], args[1], args[2], args[3]])
        if id_ == 81:
            return filled_5(b'fs_abs_(%, %)', [args[0], args[1]])
        if id_ == 82:
            return filled_5(b'fs_is_dir_(%)', [args[0]])
        if id_ == 83:
            return filled_5(b'fs_mkdir_all_(%)', [args[0]])
        if id_ == 84:
            return filled_5(b'fs_temp_dir_(%, %)', [args[0], args[1]])
        if id_ == 85:
            return filled_5(b'fs_remove_all_(%)', [args[0]])
        if id_ == 86:
            return filled_5(b'fs_exists_(%)', [args[0]])
        if id_ == 87:
            return filled_5(b'fs_read_dir_(%, %)', [args[0], args[1]])
        if id_ == 88:
            return filled_5(b'os_get_env_(%, %)', [args[0], args[1]])
        if id_ == 23:
            st = v.t.behind()
            self.ofNoThings(v, st.to())
            if Field_(v, 'of').v[0].is_.tag == 'vNull':
                return self.zero(st)
            return filled_5(b'%[:%]', [self.paren(args[0], Field_(v, 'of').v[0], 100), args[1]])
        if id_ == 24:
            return filled_5(b'len(%)', [args[0]])
        if id_ == 25:
            self.ofNoThings(v, Field_(of, 'params').v[0].to())
            return args[0]
        if id_ == 28:
            return args[0]
        if id_ == 29:
            if direct:
                return args[0]
            return filled_5(b'Iter_(iter, %)', [args[0]])
        if id_ == 26:
            r0 = self.paren(args[0], Field_(v, 'of').v[0], 100)
            if args[1] == b'0':
                return filled_5(b'%[:%]', [r0, args[2]])
            off = args[1]
            if not Field_(v, 'of').v[1].isFixed() and same_1(Field_(v, 'of').v[1].is_.get('vLocal'), None):
                off = self.kept(off, b'off')
            return filled_5(b'%[%:% + %]', [r0, off, off, args[2]])
        if id_ == 27:
            r0 = self.paren(args[0], Field_(v, 'of').v[0], 100)
            return filled_5(b'%[%:]', [r0, args[1]])
        if id_ == 30:
            return filled_5(b'% == %', [self.paren(args[0], Field_(v, 'of').v[0], 41), self.paren(args[1], Field_(v, 'of').v[1], 41)])
        if id_ == 31:
            r0 = self.paren(args[0], Field_(v, 'of').v[0], 100)
            return filled_5(b'%.startswith(%)', [r0, args[1]])
        if id_ == 32:
            r0 = self.paren(args[0], Field_(v, 'of').v[0], 100)
            return filled_5(b'%.endswith(%)', [r0, args[1]])
        if id_ == 33:
            return filled_5(b'% in %', [self.paren(args[1], Field_(v, 'of').v[1], 41), self.paren(args[0], Field_(v, 'of').v[0], 41)])
        if id_ == 34:
            return filled_5(b'(hash(%) & 0xffffffff)', [self.mapKey(args[0], Field_(v, 'of').v[0], p0)])
        if id_ == 72 or id_ == 73 or id_ == 74:
            if id_ == 72:
                op = b'+'
            elif id_ == 73:
                op = b'-'
            else:
                op = b'*'
            p = binPrec(op)
            sa = self.paren(args[0], Field_(v, 'of').v[0], p)
            sb = self.paren(args[1], Field_(v, 'of').v[1], p + 1)
            expr = filled_5(b'% % %', [sa, op, sb])
            if v.t.isSigned():
                return filled_5(b'signed_(%, %)', [expr, num_1(v.t.count).said()])
            most = 18446744073709551615 >> 64 - v.t.count
            return filled_5(b'(%) & %', [expr, num_3(most).said()])
        if id_ == 75:
            t = Field_(v, 'of').v[0].t.there()
            op = b'is' if t.kind == 6 and self.isThing(t.to()) else b'=='
            return filled_5(b'% % %', [self.paren(args[0], Field_(v, 'of').v[0], 41), op, self.paren(args[1], Field_(v, 'of').v[1], 41)])
        if id_ == 76:
            return filled_5(b'cmp_(%, %)', [args[0], args[1]])
        if id_ == 69:
            return filled_5(b'min(%, %)', [args[0], args[1]])
        if id_ == 70:
            return filled_5(b'max(%, %)', [args[0], args[1]])
        if id_ == 71:
            return filled_5(b'(hash(%) & 0xffffffff)', [args[0]])
        if id_ == 77:
            rng = filled_5(b'range(%)', [args[1]]) if len(args) == 2 and args[0] == b'0' else filled_5(b'range(%)', [listed(args)])
            if direct:
                return rng
            return filled_5(b'Iter_(iter, %)', [rng])
        fatal(b'shiton: unhandled intrinsic in Python')

    def isBuffer(self, t):
        return self.isVec(t) and t.to().isByte()

    def callCtor(self, of, args):
        if (pf := get_map_(Field_(self, 'byInst'), of.id_)) is None:
            fatal(b'shiton: unreached ctor in Python')
        if (cls := pf.owner) is None:
            fatal(b'shiton: ctor with no class')
        return filled_5(b'%.%(%)', [cls.name, pf.name, listed(args)])

    def mapKey(self, key, v, t):
        if t.isSlice() and t.to().isByte():
            if self.isExactBytes(v):
                return key
            return filled_5(b'bytes(%)', [key])
        return key

    def isExactBytes(self, v):
        is_ = v.is_
        if not same_1(is_.get('vText'), None) or not same_1(is_.get('vEmbed'), None):
            return True
        if self.isStr(v.t):
            return True
        if (of := is_.get('vCall')) is not None:
            if of.fn_.foreign:
                id_ = of.fn_.intrinsic
                if id_ == 20:
                    return True
                if (id_ == 39 or id_ == 40) and self.isBuffer(Field_(of, 'params').v[0].behind()) and not v.t.sliceMut():
                    return True
        return False

    def callFn(self, of, argVals, args):
        if (pf := get_map_(Field_(self, 'byInst'), of.id_)) is None:
            fatal(b'shiton: unreached call in Python')
        if not same_1(pf.owner, None):
            recv = self.paren(args[0], argVals[0], 100)
            mname = filled_5(b'_%', [pf.name]) if pf.ctor else pf.name
            return filled_5(b'%.%(%)', [recv, mname, listed(args[1:])])
        return filled_5(b'%(%)', [pf.name, listed(args)])

    def onNewConstruct(self, _u_351, v):
        return self.call(v)

    def onCall(self, _u_352, v):
        return self.call(v)

    def onCallOfC(self, _u_353, v):
        return self.call(v)

    def onThrough(self, _u_354, v):
        return self.call(v)

    def onBlock(self, x, v):
        if (label := x.label) is None:
            fatal(b'shiton: a block that gives, and no label')
        if x.isTernaryBlock():
            if (s := Field_(x, 'body').v[0].is_.get('doIf')) is None:
                fatal(b'shiton: ternary')
            if (bt := Field_(s, 'then').v[0].is_.get('doBreak')) is None:
                fatal(b'shiton: ternary')
            if (bo := Field_(s, 'other').v[0].is_.get('doBreak')) is None:
                fatal(b'shiton: ternary')
            if (vt := bt.value) is None:
                fatal(b'shiton: ternary')
            if (vo := bo.value) is None:
                fatal(b'shiton: ternary')
            et = vt.numbered(v.t) if vt.isNumber() else vt
            eo = vo.numbered(v.t) if vo.isNumber() else vo
            a = self.given(et)
            cond = self.py(s.test)
            b = self.given(eo)
            return filled_5(b'% if % else %', [self.paren(a, et, 6), self.paren(cond, s.test, 6), self.paren(b, eo, 5)])
        if label.last:
            self.steps(x.allButLast())
            return self.py(x.lastOf())
        got = self.named(b'gives')
        label.into = got
        label.t = v.t
        self.doBlock(x)
        return got

    def doBlock(self, s):
        if same_1(s.label, None):
            self.steps(vec_all_(Field_(s, 'body')))
            return
        self.level(b'while True:', s.label, vec_all_(Field_(s, 'body')), [], None)

    def level(self, head, label, steps, vars_, first):
        level_ = Level(label=label)
        was = Box_(None)
        swap_box_(was, Field_(self, 'lines'))
        self.say_2(head)
        push_vec_(Field_(self.frame, 'levels'), level_)
        self.deep += 1
        before = len_vec_(Field_(self, 'lines'))
        if (test := first) is not None:
            self.leaves(test)
        self.within(steps, vars_)
        if label is not None:
            self.say_2(b'break')
        if len_vec_(Field_(self, 'lines')) == before:
            self.say_2(b'pass')
        self.deep -= 1
        pop_vec_(Field_(self.frame, 'levels'))
        swap_box_(was, Field_(self, 'lines'))
        if (out := level_.out) is not None:
            self.say(b'% = False', out)
        extend_vec_(Field_(self, 'lines'), vec_all_(was))
        for name in (Field_(level_, 'through').v or ()):
            self.say(b'if %:', name)
            self.say_2(b'    break')

    def leaves(self, test):
        self.say(b'if not %:', self.pySub(test, 30))
        self.say_2(b'    break')

    def onGot(self, x, _u_355):
        _got_356 = x.text
        if _got_356 is None:
            fatal(b'shiton: what an else is of, and nothing is there')
        return _got_356

    def doStep(self, act):
        is_ = act.is_
        if (s := is_.get('doIf')) is not None:
            self.conditional(s, b'if')
        elif (s := is_.get('doEach')) is not None:
            self.doEach(s)
        elif (s := is_.get('doLoop')) is not None:
            self.doLoop(s)
        elif (s := is_.get('doStep')) is not None:
            self.steps(vec_all_(Field_(s, 'body')))
            self.steps(vec_all_(Field_(s, 'steps')))
        elif (s := is_.get('doBlock')) is not None:
            self.doBlock(s)
        elif (s := is_.get('doBreak')) is not None:
            self.doBreak(s)
        elif (s := is_.get('doYield')) is not None:
            self.say(b'yield %', self.given(s.value))
        elif (s := is_.get('doReturn')) is not None:
            self.doReturn(s)
        elif (s := is_.get('doTail')) is not None:
            self.doTail(s)
        elif (s := is_.get('doThrow')) is not None:
            self.say(b'raise Thrown_(%)', self.given(s.value))
        elif (s := is_.get('doLocal')) is not None:
            self.doLocal(s)
        elif (s := is_.get('doNames')) is not None:
            self.doNames(s)
        elif (s := is_.get('doAssign')) is not None:
            self.doAssign(s)
        elif (s := is_.get('doChange')) is not None:
            self.doChange(s)
        elif (s := is_.get('doSay')) is not None:
            self.doSay(s)
        elif (s := is_.get('doOtherwise')) is not None:
            self.doOtherwise(s)

    def conditional(self, s, word):
        t = s.test.t
        if (x := s.named) is not None:
            if self.isDouble(t):
                got = self.kept(self.given(s.test), b'got')
                self.say(b'if % is not None:', got)
                self.say_3(b'    % = %[0]', [self.target(x), got])
            else:
                of = self.given(s.test)
                self.say_3(b'% (% := %) is not None:', [word, self.target(x), of])
            self.under(vec_all_(Field_(s, 'then')), [x])
        else:
            self.say_3(b'% %:', [word, self.py(s.test)])
            self.under(vec_all_(Field_(s, 'then')), [])
        if len_vec_(Field_(s, 'other')) == 0:
            return
        if len_vec_(Field_(s, 'other')) == 1:
            if (other := Field_(s, 'other').v[0].is_.get('doIf')) is not None:
                if not other.test.hasSteps():
                    if same_1(other.named, None) or not self.isDouble(other.test.t):
                        self.conditional(other, b'elif')
                        return
        self.say_2(b'else:')
        self.under(vec_all_(Field_(s, 'other')), [])

    def doEach(self, s):
        while True:
            if (lat := s.of.is_.get('vLater')) is not None:
                _gives_357 = self.call(lat)
                break
            if (x := s.of.is_.get('vCall')) is not None:
                if x.fn_.foreign:
                    all_ = self.several(vec_all_(Field_(s.of, 'of')))
                    _gives_357 = self.foreignOf(x, s.of, vec_all_(Field_(all_, 'of')), True)
                    break
            _gives_357 = self.py(s.of)
            break
            break
        of = _gives_357
        names = Box_(None)
        for x in (Field_(s, 'named').v or ()):
            push_vec_(names, self.target(x))
        head = filled_5(b'for % in %:', [listed(vec_all_(names)), of])
        self.level(head, None, vec_all_(Field_(s, 'body')), vec_all_(Field_(s, 'named')), None)

    def doLoop(self, s):
        head = b'while True:'
        first = None
        if (test := s.test) is not None:
            if test.hasSteps():
                first = test
            else:
                head = filled_5(b'while %:', [self.py(test)])
        self.level(head, None, vec_all_(Field_(s, 'body')), [], first)

    def doBreak(self, s):
        label = s.label
        if (v := s.value) is not None:
            if (into := label.into) is not None:
                if (t := label.t) is not None:
                    of = v.numbered(t) if v.isNumber() else v
                    self.say_3(b'% = %', [into, self.given(of)])
        levels = Field_(self.frame, 'levels')
        last = len_vec_(levels) - 1
        at = last
        while not levels.v[at].label is label:
            at -= 1
        if levels.v[at].plain:
            return
        if at < last:
            to_ = levels.v[at]
            if same_1(to_.out, None):
                to_.out = self.named(b'out')
            if (out := to_.out) is None:
                fatal(b'shiton: a loop that is left, and no name')
            self.say(b'% = True', out)
            for i in range(at + 1, len_vec_(levels)):
                put(Field_(levels.v[i], 'through'), out)
        self.say_2(b'break')

    def doReturn(self, s):
        if (v := s.value) is not None:
            if v.t is nothing():
                if v.is_.tag != 'vUnit':
                    self.say_2(self.py(v))
                self.say_2(b'return')
                return
            self.say(b'return %', self.given(v))
        else:
            self.say_2(b'return')

    def doTail(self, s):
        if len_vec_(Field_(self.frame, 'defers')) != 0:
            all_ = self.several(vec_all_(Field_(s.value, 'of')))
            args = Box_(None)
            for a in (Field_(all_, 'of').v or ()):
                push_vec_(args, self.kept(a, b'arg'))
            saved = Box_(None)
            swap_box_(saved, Field_(self.frame, 'defers'))
            i = len_vec_(saved)
            while i != 0:
                i -= 1
                df = saved.v[i].copy()
                self.say(b'% = True', df.flag)
                self.steps(vec_all_(Field_(df.body, 'body')))
            swap_box_(saved, Field_(self.frame, 'defers'))
            self.say(b'return %', self.called(s.value, vec_all_(args)))
            return
        self.say(b'return %', self.given(s.value))

    def doLocal(self, s):
        x = s.named
        if (v := s.value) is not None:
            if not x.boxed:
                if (b := v.is_.get('vBlock')) is not None:
                    if (label := b.label) is not None:
                        if not b.isTernaryBlock() and not label.last and isPlainBlock(vec_all_(Field_(b, 'body')), label):
                            tname = self.target(x)
                            label.into = tname
                            label.t = x.t
                            level_ = Level(label=label, plain=True)
                            push_vec_(Field_(self.frame, 'levels'), level_)
                            self.steps(vec_all_(Field_(b, 'body')))
                            pop_vec_(Field_(self.frame, 'levels'))
                            put_map_(Field_(self, 'homes'), x.id_, self.frame)
                            return
        if (v := s.value) is not None:
            value = self.given(v)
        else:
            value = self.zero(x.t)
        form = b'% = Box_(%)' if x.boxed else b'% = %'
        self.say_3(form, [self.target(x), value])
        put_map_(Field_(self, 'homes'), x.id_, self.frame)

    def doNames(self, s):
        value = self.given(s.value)
        names = Box_(None)
        for x in (Field_(s, 'named').v or ()):
            push_vec_(names, self.target(x))
        self.say_3(b'% = %', [listed(vec_all_(names)), value])
        for x in (Field_(s, 'named').v or ()):
            self.boxes(x)

    def doAssign(self, s):
        place = s.to
        thing = self.isThing(place.t)
        v = self.given(s.value)
        local_ = place.is_.get('vLocal')
        unaliasedLocal = False
        if (x := local_) is not None:
            unaliasedLocal = not has_map_(Field_(self, 'aliased'), x.number)
        if place.hasSteps() or thing and not unaliasedLocal and not (place.isIdle() and s.value.isIdle()):
            v = self.kept(v, b't')
        if (x := local_) is not None:
            to_ = self.local(x, not thing or unaliasedLocal)
        else:
            to_ = self.py(place)
        if not thing or unaliasedLocal:
            self.say_3(b'% = %', [to_, v])
        elif self.isOwnRecord(place.t):
            self.say_3(b'%.set(%)', [to_, v])
        elif self.depth(place.t) == 0:
            self.say_3(b'set_(%, %)', [to_, v])
        else:
            self.say_3(b'set_(%, %, %)', [to_, v, num_1(self.depth(place.t)).said()])

    def doChange(self, s):
        place = s.to
        by = self.py(s.value)
        if not s.value.isIdle():
            by = self.kept(by, b't')
        if (x := place.is_.get('vLocal')) is not None:
            to_ = self.local(x, True)
        elif place.isIdle():
            to_ = self.py(place)
        else:
            to_ = filled_5(b'%.v', [self.kept(self.whereIs(place), b'p')])
        op = s.op
        if op == b'+' or op == b'-' or op == b'*' or op == b'&' or op == b'|' or op == b'^' or op == b'>>':
            self.say_3(b'% %= %', [to_, op, by])
            return
        if not place.t.isSigned() and (op == b'/' or op == b'%'):
            pyOp = b'//' if op == b'/' else b'%'
            self.say_3(b'% %= %', [to_, pyOp, by])
            return
        self.say_3(b'% = %', [to_, self.operated(op, place.t, to_, by, None, None)])

    def doSay(self, s):
        self.say_2(self.py(s.value))

    def doOtherwise(self, s):
        t = s.value.t
        if (told := s.got.is_.get('vGot')) is None:
            fatal(b'shiton: an else of nothing')
        if not self.isDouble(t) and not s.value.hasSteps():
            if (then := None if s.then is None else s.then.copy()) is not None:
                if (dl := then.is_.get('doLocal')) is not None:
                    if (dv := dl.value) is not None:
                        if not same_1(dv.is_.get('vGot'), None):
                            if not dl.named.boxed and dl.named.name != b'_':
                                tname = self.target(dl.named)
                                self.say_3(b'if (% := %) is None:', [tname, self.given(s.value)])
                                self.under(vec_all_(Field_(s, 'body')), [])
                                put_map_(Field_(self, 'homes'), dl.named.id_, self.frame)
                                return
        got = self.kept(self.given(s.value), b'got')
        told.text = self.whatIs(t, got)
        self.say(b'if % is None:', got)
        self.under(vec_all_(Field_(s, 'body')), [])
        if (then := None if s.then is None else s.then.copy()) is not None:
            self.doStep(then)

    def fieldSpec(self, t):
        kind = t.kind
        if kind == 2:
            return b'bool = False'
        if kind == 0:
            return b'int = 0'
        if kind == 1:
            return b'float = 0.0'
        if kind == 3:
            return b'object = ()'
        if kind == 13:
            return b'object = None'
        if t.isSlice():
            if t.to().isByte():
                return b"bytes = b''"
            return b'list = _field(default_factory=list)'
        if self.isVec(t) or self.isMap(t) or self.isSet(t):
            return b'object = None'
        if self.isStr(t):
            return b"bytes = b''"
        if self.hasThings(t):
            return filled_5(b'object = _field(default_factory=lambda: %)', [self.zero(t)])
        if kind == 9:
            return filled_5(b'tuple = %', [self.zero(t)])
        return b'object = None'


@dataclass(eq=False)
class PyClass(Struct_):
    name: bytes = b''
    t: object = None
    fields: object = None
    methods: object = None
    ctors: object = None
    hashFn: object = None
    sameFn: object = None

    def isReservedMethod(self, name):
        if has_map_(Field_(self, 'fields'), name):
            return True
        if name == b'copy' or name == b'set' or name == b'swap' or name == b'make':
            return True
        if self.t.kind == 5:
            return name == b'tag' or name == b'val' or name == b'get' or name == b'at' or name == b'field'
        return False


@dataclass(eq=False)
class PyFn(Struct_):
    of: object = None
    owner: object = None
    ctor: bool = False
    name: bytes = b''
    poly: bool = False
    insts: object = None


@dataclass(eq=False)
class PyFrame(Struct_):
    around: object = None
    levels: object = None
    outer: object = None
    defers: object = None
    yielding: bool = False


@dataclass(eq=False)
class Level(Struct_):
    label: object = None
    out: object = None
    through: object = None
    plain: bool = False


@dataclass(eq=False)
class PyDefer(Struct_):
    body: object = None
    flag: bytes = b''


@dataclass(eq=False)
class PyCap(Struct_):
    frame: object = None
    vars_: object = None


@dataclass(eq=False)
class PyGroup(Struct_):
    of: object = None


@dataclass(eq=False)
class InstGroup(Struct_):
    of: object = None


def main(args):
    status = 0
    if len(args) > 1:
        cmd = args[1]
        if same(cmd, b'fmt') and len(args) > 2:
            status
        if same(cmd, b'ar') and len(args) > 2:
            try:
                buildArchive(args[2:])
            except Thrown_:
                return 1
            return 0
        if same(cmd, b'bind') and len(args) > 2:
            pass
        if same(cmd, b'check') and len(args) > 2:
            try:
                program(args[2:], False)
            except Thrown_:
                return 1
            return 0
        if same(cmd, b'cc') and len(args) > 2:
            try:
                program(args[2:], True)
            except Thrown_:
                return 1
            return 0
    for line in G.USAGE:
        said(b'', line)
    return 2


def same(a, b):
    return b == a


def buildArchive(args):
    outPath = None
    listPath = None
    rawPaths = Box_(None)
    kinds = Box_(None)
    i = 0
    while i < len(args):
        arg = args[i]
        if same(arg, b'-o') and i + 1 < len(args):
            i += 1
            outPath = args[i]
        elif same(arg, b'-t') and i + 1 < len(args):
            i += 1
            listPath = args[i]
        elif same(arg, b'--c') and i + 1 < len(args):
            i += 1
            push_vec_(rawPaths, args[i])
            push_vec_(kinds, 2)
        else:
            push_vec_(rawPaths, args[i])
            if arg.endswith(b'.sk'):
                push_vec_(kinds, 0)
            else:
                push_vec_(kinds, 1)
        i += 1
    if (lp := listPath) is not None:
        try:
            listArchive(lp)
        except Thrown_ as _err_358:
            e = _err_358.why.copy()
            saidOf(lp, e.copy())
            raise Thrown_(e.copy())
        return
    if (out := outPath) is None:
        e = placeOf(b'shiton ar', 0).error(b'missing -o OUT.a')
        saidOf(b'shiton', Err.make_2(e.copy()))
        raise Thrown_(Err.make_2(e.copy()))
    if len_vec_(rawPaths) == 0:
        e = placeOf(b'shiton ar', 0).error(b'no input files')
        saidOf(b'shiton', Err.make_2(e.copy()))
        raise Thrown_(Err.make_2(e.copy()))
    names = Box_(archiveNames(vec_all_(rawPaths)))
    entries = Box_(None)
    for j in range(len_vec_(rawPaths)):
        rawPath = rawPaths.v[j]
        kind = kinds.v[j]
        try:
            _got_359 = readFile(rawPath)
        except Thrown_ as _err_360:
            e = _err_360.why.copy()
            saidOf(rawPath, e.copy())
            raise Thrown_(e.copy())
        else:
            bytes_ = Box_(_got_359)
        if kind == 0:
            bytes_.v
        push_vec_(entries, ArEntry(kind, names.v[j], bytes(buf_all_(bytes_))))
    sortEntries(entries)
    for j in range(1, len_vec_(entries)):
        if entries.v[j - 1].name == entries.v[j].name:
            e = placeOf(entries.v[j].name, 0).error(b'duplicate archive entry')
            saidOf(b'shiton', Err.make_2(e.copy()))
            raise Thrown_(Err.make_2(e.copy()))
    packed = Box_(packArchive(vec_all_(entries)))
    writeAs(out, bytes(buf_all_(packed)))


def listArchive(path):
    raw = Box_(readFile(path))
    entries = Box_(readArchive(path, buf_all_(raw)))
    f = sysO()
    for e in (entries.v or ()):
        _u_361 = f.out(arKindName(e.kind)).outChar(9).out(e.name).nl()
    f.flush()


def readFile(path):
    f = File(openFile(path, 524288, 0))
    try:
        return Reader.make(f).readAll()
    finally:
        f.close()


def openFile(path, flags, _u_362):
    s = path
    if len(s) == 0:
        raise Thrown_(Err.make(44))
    wasiInitPaths()
    dirfd = 3
    rel = s
    joined = Box_(None)
    if s[0] == 47:
        dirfd = G.WASI_ROOT_FD if G.WASI_ROOT_FD >= 0 else 3
        while len(rel) != 0 and rel[0] == 47:
            rel = rel[1:]
        if len(rel) == 0:
            rel = b'.'
    elif G.WASI_CWD_FD >= 0:
        dirfd = G.WASI_CWD_FD
    elif G.WASI_ROOT_FD >= 0 and len(G.WASI_CWD) != 0:
        dirfd = G.WASI_ROOT_FD
        cwd = G.WASI_CWD
        while len(cwd) != 0 and cwd[0] == 47:
            cwd = cwd[1:]
        if len(cwd) != 0:
            extend_buf_(joined, cwd)
            push_buf_(joined, 47)
        extend_buf_(joined, s)
        rel = buf_all_(joined)
    oflags = 0
    if flags & 64 != 0:
        oflags = oflags | 1
    if flags & 512 != 0:
        oflags = oflags | 8
    fdflags = 0
    if flags & 1024 != 0:
        fdflags = fdflags | 1
    mode = flags & 3
    if mode == 1:
        rights = 6684773
    elif mode == 2:
        rights = 6684775
    else:
        rights = 2490406
    fd = Box_(0)
    while True:
        _gives_363 = c__path_open(dirfd, 1, rel, len(rel), oflags, rights, rights, fdflags, fd)
        break
        break
    err = _gives_363
    if not err == 0:
        raise Thrown_(Err.make(err))
    return fd.v


def wasiInitPaths():
    if G.WASI_INIT:
        return
    G.WASI_INIT = True
    fd = 3
    _out_365 = False
    while True:
        while True:
            ps = c__wasi_prestat()
            while True:
                _gives_364 = c__fd_prestat_get(fd, ps)
                break
                break
            err = _gives_364
            if not err == 0:
                _out_365 = True
                break
            if ps.tag == 0:
                name = Box_(None)
                resize_buf_(name, ps.name_len)
                ok = True
                if ps.name_len != 0:
                    while True:
                        _gives_366 = c__fd_prestat_dir_name(fd, at(name, 0), ps.name_len)
                        break
                        break
                    err2 = _gives_366
                    if not err2 == 0:
                        ok = False
                if ok:
                    s = buf_all_(name)
                    while len(s) != 0 and s[len(s) - 1] == 0:
                        s = s[:len(s) - 1]
                    if same(s, b'.') and G.WASI_CWD_FD < 0:
                        G.WASI_CWD_FD = fd
                    elif (same(s, b'/') or len(s) == 0) and G.WASI_ROOT_FD < 0:
                        G.WASI_ROOT_FD = fd
            fd += 1
        if _out_365:
            break
        break
    if G.WASI_CWD_FD >= 0 or G.WASI_ROOT_FD < 0:
        return


def write(b, data):
    extend_buf_(b, data)
    return len(data)


def flush(_u_367):
    return


def copy(dst, src):
    total = 0
    if (bw := dst.copy().asBuffered()) is not None:
        while True:
            room = bw.copy().next_(16384)
            n = src.copy().read(room)
            if n == 0:
                return total
            bw.copy().commit(n)
            total += n
    buf = bytearray(16384)
    while True:
        n = src.copy().read(buf)
        if n == 0:
            return total
        dst.copy().writeAll(buf[:n])
        total += n


def onWriteZero():
    raise Thrown_(Err.make(29))


def readArchive(path, raw):
    if len(raw) < 12 or not same(raw[:4], G.AR_MAGIC):
        raise Thrown_(Err.make_2(badArchive(path, b'not a shiton archive')))
    ver = getU32Le(raw, 4)
    if not ver == 1:
        raise Thrown_(Err.make_2(badArchive(path, b'unsupported shiton archive version')))
    count = getU32Le(raw, 8)
    pos = 12
    entries = Box_(None)
    for _u_368 in range(count):
        if pos > len(raw) or len(raw) - pos < 16:
            raise Thrown_(Err.make_2(badArchive(path, b'truncated shiton archive index')))
        kind = getU32Le(raw, pos)
        nameLen = getU32Le(raw, pos + 4)
        dataOff = getU32Le(raw, pos + 8)
        dataLen = getU32Le(raw, pos + 12)
        pos += 16
        if kind > 2 or nameLen > len(raw) - pos:
            raise Thrown_(Err.make_2(badArchive(path, b'corrupt shiton archive index')))
        name = bytes(raw[pos:pos + nameLen])
        pos += nameLen
        if dataOff > len(raw) or dataLen > len(raw) - dataOff:
            raise Thrown_(Err.make_2(badArchive(path, b'corrupt shiton archive data range')))
        data = bytes(raw[dataOff:dataOff + dataLen])
        push_vec_(entries, ArEntry(kind, name, data))
    return entries.v


def badArchive(path, why):
    return placeOf(path, 0).error(why)


def placeOf(path, line):
    return Token(text=b'', path=path, line=line, column=1)


def getU32Le(s, at):
    return s[at] | (s[at + 1] << 8 & 4294967295) | (s[at + 2] << 16 & 4294967295) | (s[at + 3] << 24 & 4294967295)


def sysO():
    return Fmt.make(File(fd=1))


def arKindName(kind):
    if kind == 0:
        return b'src'
    if kind == 1:
        return b'asset'
    return b'c'


def saidOf(path, e):
    if not same_1(e.get('wrong'), None):
        said(b'', e.copy().what())
        return
    def _fn_369(f):
        _u_370 = f.out(path).out(b': ').out_4(e.copy())
    said(b'', fmtStr(_fn_369))


def what(e):
    return words(e)


def words(e):
    if e == 2:
        return b'Permission denied'
    if e == 6:
        return b'Resource temporarily unavailable'
    if e == 8:
        return b'Bad file descriptor'
    if e == 20:
        return b'File exists'
    if e == 21:
        return b'Bad address'
    if e == 27:
        return b'Interrupted system call'
    if e == 28:
        return b'Invalid argument'
    if e == 29:
        return b'I/O error'
    if e == 31:
        return b'Is a directory'
    if e == 37:
        return b'File name too long'
    if e == 44:
        return b'No such file or directory'
    if e == 48:
        return b'Cannot allocate memory'
    if e == 54:
        return b'Not a directory'
    if e == 63:
        return b'Operation not permitted'
    if e == 68:
        return b'Numerical result out of range'
    return b'I/O error'


def what_2(s):
    return s


def fmtStr(build):
    b = Box_(None)
    f = Fmt.make_2(b)
    try:
        build(f)
    except Thrown_:
        fatal(b'sk: fmtStr failed on Buffer')
    return bytes(buf_all_(b))


def fatal(text):
    said(b'', text)
    leave(1)


def said(what, text):
    wasiStderr(what)
    wasiStderr(text)
    wasiStderr(b'\n')


def wasiStderr(bytes_):
    if len(bytes_) == 0:
        return
    iov = c__wasi_ciovec(buf=bytes_, buf_len=len(bytes_))
    written = Box_(0)
    _u_371 = c__fd_write(2, iov, 1, written)


def leave(status):
    c__proc_exit(status)


def isWord(b):
    return b >= 97 and b <= 122 or b >= 65 and b <= 90 or b == 95 or isDigit(b)


def isDigit(b):
    return b >= 48 and b <= 57


def isVowel(first, second):
    if first == 105:
        return isDigit(second)
    return first in b'AEIO' and isWord(second)


def archiveNames(rawPaths):
    norms = Box_(None)
    baseCounts = Box_(None)
    seenNorm = Box_(None)
    allAbs = len(rawPaths) > 0
    for p in rawPaths:
        n = pathClean(p)
        push_vec_(norms, n)
        if len(n) == 0 or not indexAt(n, 0).v == 47:
            allAbs = False
        if not has_map_(seenNorm, n):
            add_hashset_(seenNorm, n)
            base = fileOf(n)
            put_map_(baseCounts, base, orElse(get_map_(baseCounts, base), 0) + 1)
    out = Box_(None)
    drop = commonDir(vec_all_(norms)) if allAbs else 0
    for n in (norms.v or ()):
        base = fileOf(n)
        if orElse(get_map_(baseCounts, base), 0) == 1:
            push_vec_(out, base)
        elif allAbs:
            push_vec_(out, bytes(n[drop:]))
        elif len(n) != 0 and indexAt(n, 0).v == 47:
            push_vec_(out, base)
        else:
            push_vec_(out, n)
    return out.v


def pathClean(path):
    s = path
    if len(s) == 0:
        return b'.'
    abs_ = s[0] == 47
    parts = Box_(None)
    for seg in split(s, 47):
        if len(seg) != 0 and not same(seg, b'.'):
            if same(seg, b'..'):
                if len_vec_(parts) != 0 and not same(parts.v[len_vec_(parts) - 1], b'..'):
                    _u_372 = pop_vec_(parts)
                elif not abs_:
                    push_vec_(parts, seg)
            else:
                push_vec_(parts, seg)
    if len_vec_(parts) == 0:
        if abs_:
            return b'/'
        return b'.'
    b = Box_(None)
    if abs_:
        push_buf_(b, 47)
    for i in range(len_vec_(parts)):
        if i != 0:
            push_buf_(b, 47)
        extend_buf_(b, parts.v[i])
    return bytes(buf_all_(b))


def split(s, by):
    at = 0
    while at < len(s):
        item = upTo(s[at:], by)
        yield item
        _t_373 = len(item) + 1
        at += _t_373


def upTo(s, b):
    for i in range(len(s)):
        if s[i] == b:
            return s[:i]
    return s


def indexAt(s, i):
    return Item_(s, i)


def fileOf(path):
    name = b''
    for part_ in split(path, 47):
        name = part_
    return bytes(name)


def commonDir(paths):
    if len(paths) == 0:
        return 0
    first = paths[0]
    best = 0
    for i in range(len(first)):
        if first[i] == 47:
            best = i + 1
    for i in range(1, len(paths)):
        s = paths[i]
        lim = min(best, len(s))
        k = 0
        while k < lim and first[k] == s[k]:
            k += 1
        while k > 0 and not first[k - 1] == 47:
            k -= 1
        best = k
    return best


def sortEntries(entries):
    sort(vec_all_(entries), ArEntry.unnamed)


def compare(a, b):
    return compare_2(a, b)


def compare_2(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if not a[i] == b[i]:
            return cmp_(a[i], b[i])
    return cmp_(len(a), len(b))


def packArchive(entries):
    indexSize = 12
    for e in entries:
        _t_374 = 16 + len(e.name)
        indexSize += _t_374
    b = Box_(None)
    extend_buf_(b, G.AR_MAGIC)
    pushU32Le(b, 1)
    pushU32Le(b, len(entries))
    off = indexSize
    for e in entries:
        pushU32Le(b, e.kind)
        pushU32Le(b, len(e.name))
        pushU32Le(b, off)
        pushU32Le(b, len(e.data))
        extend_buf_(b, e.name)
        _t_375 = len(e.data)
        off += _t_375
    for e in entries:
        extend_buf_(b, e.data)
    return b.v


def pushU32Le(b, n):
    push_buf_(b, n & 255)
    push_buf_(b, n >> 8 & 255)
    push_buf_(b, n >> 16 & 255)
    push_buf_(b, n >> 24 & 255)


def writeAs(path, of):
    try:
        writeFile(path, of)
    except Thrown_ as _err_376:
        e = _err_376.why.copy()
        saidOf(path, e.copy())
        raise Thrown_(e.copy())


def writeFile(path, data):
    flags = 524865
    f = File(openFile(path, flags, 438))
    try:
        Writer.make_3(f).writeAll(data)
    finally:
        f.close()


def program(args, emit):
    knowTypes()
    o = Options(names=noNames())
    o.options(args)
    if emit and same_1(o.to, None):
        e = placeOf(b'shiton cc', 0).error(b'missing -o OUT')
        saidOf(b'shiton', Err.make_2(e.copy()))
        raise Thrown_(Err.make_2(e.copy()))
    for i in (Field_(o, 'files').v or ()):
        path = args[i]
        if isArchivePath(path):
            try:
                o.loadArchive(path)
            except Thrown_ as _err_377:
                e = _err_377.why.copy()
                saidOf(path, e.copy())
                raise Thrown_(e.copy())
    try:
        o.raiseAll()
    except Thrown_ as _err_378:
        e = _err_378.why.copy()
        saidOf(b'shiton', e.copy())
        raise Thrown_(e.copy())
    seenAr = Box_(None)
    for i in (Field_(o, 'files').v or ()):
        path = args[i]
        if isArchivePath(path):
            if not has_map_(seenAr, path):
                add_hashset_(seenAr, path)
                if (ar := get_map_(Field_(o, 'archives'), path)) is None:
                    fatal(b'shiton: missing archive')
                try:
                    o.parsedArchive(ar)
                except Thrown_ as _err_379:
                    e = _err_379.why.copy()
                    saidOf(path, e.copy())
                    raise Thrown_(e.copy())
        else:
            try:
                o.parsed(path)
            except Thrown_ as _err_380:
                e = _err_380.why.copy()
                saidOf(path, e.copy())
                raise Thrown_(e.copy())
    if not o.given:
        o.names.add(bytes(G.WASI_NAMES))
    try:
        p = checked(Field_(o, 'items'), o.names, Field_(o, 'assets'))
    except Thrown_ as _err_381:
        e = _err_381.why.copy()
        saidOf(b'shiton', e.copy())
        raise Thrown_(e.copy())
    if (to_ := o.to) is None:
        return
    if not isRaised(b'python'):
        try:
            p.unthrown()
        except Thrown_ as _err_382:
            e = _err_382.why.copy()
            saidOf(b'shiton', e.copy())
            raise Thrown_(e.copy())
    outName = orElse(o.name, pathStem(to_))
    try:
        made = p.madeAs(outName, to_)
    except Thrown_ as _err_383:
        e = _err_383.why.copy()
        saidOf(b'shiton', e.copy())
        raise Thrown_(e.copy())
    writeAs(to_, made)


def knowTypes():
    kind_ = 0
    for name in split(G.KINDS, 124):
        push_vec_(Field_(G, 'BASICS'), named(kind_, bytes(name)))
        kind_ += 1
    for name in split(b'i8 i16 i32 i64 u8 u16 u32 u64', 32):
        t = Type(kind=0, name=bytes(name), count=orElse(number(name[1:]), 0))
        push_vec_(Field_(G, 'INTS'), t.theOne())
        put_map_(Field_(G, 'PLAIN'), t.name, t.theOne())
    put_map_(Field_(G, 'PLAIN'), b'usize', int_(6))
    put_map_(Field_(G, 'PLAIN'), b'isize', int_(2))
    put_map_(Field_(G, 'PLAIN'), b'bool', boolean())
    put_map_(Field_(G, 'PLAIN'), b'Unit', nothing())
    put_map_(Field_(G, 'PLAIN'), b'Never', basic(17))
    put_map_(Field_(G, 'PLAIN'), b'Int', basic(12))
    put_map_(Field_(G, 'PLAIN'), b'Null', basic(13))


def named(kind, name):
    t = Type(kind=kind, name=name)
    return t.theOne()


def number(s):
    if (n := parseAccumU64(s, 10, 4294967295)) is None:
        return None
    return n


def parseAccumU64(digits, base, limit):
    if len(digits) == 0:
        return None
    b = base
    val = 0
    for ch in digits:
        d = 0
        if ch >= 48 and ch <= 57:
            d = ch - 48
        elif ch >= 97 and ch <= 122:
            d = ch - 97 + 10
        elif ch >= 65 and ch <= 90:
            d = ch - 65 + 10
        else:
            return None
        if d >= b:
            return None
        if val > (limit - d) // b:
            return None
        val = val * b + d
    return val


def int_(which):
    return Field_(G, 'INTS').v[which]


def boolean():
    return basic(2)


def basic(kind):
    return Field_(G, 'BASICS').v[kind]


def nothing():
    return basic(3)


def noNames():
    n = NamesOfC()
    for _u_384 in range(8):
        added_box_(Field_(n, 'of'), None)
    return n


def rstrip(s):
    end = len(s)
    while end != 0 and isSpace(s[end - 1]):
        end -= 1
    return s[:end]


def isSpace(b):
    return b == 32 or b >= 9 and b <= 13


def groupOf(name):
    i = 0
    for word in split(G.C_GROUP_NAMES, 32):
        if word == name:
            return i
        i += 1
    return None


def part(t, off, count):
    return t[off:off + count]


def isArchivePath(path):
    return ends(path, b'.a')


def ends(s, with_):
    return s.endswith(with_)


def knowAll():
    know(b'fn struct union interface enum type const var if when else for in', 0)
    know(b'while loop step block defer unsafe break return tail throw throws yield', 0)
    know(b'not mut true false null sizeof c sk', 0)
    know(b'or', 1)
    know(b'and', 2)
    know(b'== != < > <= >=', 4)
    know(b'|', 5)
    know(b'^', 6)
    know(b'&', 7)
    know(b'<< >>', 8)
    know(b'+ -', 9)
    know(b'* / %', 10)


def know(all_, binds):
    for word in split(all_, 32):
        put_map_(Field_(G, 'KNOWN'), bytes(word), binds)


def raise_(flag):
    add_hashset_(Field_(G, 'FLAGS_UP'), flag)


def filled(what, of):
    def _fn_385(f):
        at = 0
        for part in what:
            for letter in part:
                if not letter == 37:
                    _u_386 = f.outChar(letter)
                else:
                    _u_387 = f.out(of[at])
                    at += 1
    return fmtStr(_fn_385)


def wrongFlag(flag, what):
    return placeOf(filled_2(b'--flag %', flag), 0).error(what)


def filled_2(what, a):
    return filled_3(what, a, a, a)


def filled_3(what, a, b, d):
    def _fn_388(f):
        at = 0
        for letter in what:
            if not letter == 37:
                _u_389 = f.outChar(letter)
            else:
                _t_391 = f
                while True:
                    if at == 0:
                        _gives_390 = a
                        break
                    elif at == 1:
                        _gives_390 = b
                        break
                    else:
                        _gives_390 = d
                        break
                    break
                _u_392 = _t_391.out_5(_gives_390)
                at += 1
    return fmtStr(_fn_388)


def isFlag(flag):
    s = flag
    for b in s:
        if not isWord(b):
            return False
    return len(s) > 0 and not isDigit(s[0]) and not has_map_(Field_(G, 'KNOWN'), flag)


def isBuilt(path, of):
    line = upTo(of, 10)
    count = len(G.BUILDING)
    if not begins(line, G.BUILDING):
        return True
    asks = Box_(None)
    for _u_393 in range(count):
        push_buf_(asks, 32)
    extend_buf_(asks, line[count:])
    l = lexer(path, while_(buf_all_(asks), unnamed))
    l.line = 1
    if len_vec_(asks) == count or not asks.v[count] == 32:
        raise Thrown_(Err.make_2(l.wrongAt(count + 1, b'a flag is needed here, after a space')))
    l.read(buf_all_(asks))
    l.put(11, len(line) + 1)
    p = Parser.make(l)
    e = p.expression()
    p.ends()
    return e.isOf()


def begins(s, with_):
    return len(s) >= len(with_) and s[:len(with_)] == with_


def unnamed(b):
    return b == 32


def while_(s, right):
    for i in range(len(s)):
        if not right(s[i]):
            return i
    return len(s)


def lexer(path, depth):
    if len_vec_(Field_(G, 'KNOWN')) == 0:
        knowAll()
    l = Lexer(path=path)
    push_vec_(Field_(l, 'depths'), depth)
    return l


def quoted(s):
    by = 34 if 39 in s and 34 not in s else 39
    def _fn_394(f):
        _u_395 = f.outChar(by).out_5(s).outChar(by)
    return fmtStr(_fn_394)


def unnamed_2(b):
    return b == 32


def tokenOf(s):
    b = s[0]
    if isSpace(b):
        return TokSpan(6, while_(s, isSpace))
    if isDigit(b):
        return TokSpan(2, while_(s, isWord))
    if isWord(b):
        return TokSpan(1, while_(s, isWord))
    if b == 34 or b == 39:
        if (count := quotedIn(s)) is None:
            return TokSpan(0, 1)
        return TokSpan(3 if b == 34 else 4, count)
    if s.startswith(b'//'):
        return TokSpan(7, len(s))
    if len(s) > 1 and s[1] in b'=<>.':
        for mark in split(G.TOKEN_MARKS, 32):
            if begins(s, mark):
                return TokSpan(5, len(mark))
    if b in b'{}[]();,:?~!+*/%&|^<>=.@-':
        return TokSpan(5, 1)
    return TokSpan(0, 1)


def quotedIn(s):
    i = 1
    while i < len(s):
        if s[i] == s[0]:
            return i + 1
        _t_396 = 2 if s[i] == 92 else 1
        i += _t_396
    return None


def width(s):
    count = 0
    for b in s:
        if not b & 192 == 128:
            count += 1
    return count


def filled_4(what, a, b):
    return filled_3(what, a, b, b)


def isRaised(flag):
    return has_map_(Field_(G, 'FLAGS_UP'), bytes(flag))


def lex(path, of):
    l = lexer(path, 0)
    for line in split(of, 10):
        l.line += 1
        l.read(line)
    if (open_ := pop_vec_(Field_(l, 'brackets'))) is not None:
        raise Thrown_(Err.make_2(open_.error_3(b'% is not closed', quoted(open_.text))))
    l.line += 1
    for _u_397 in range(1, len_vec_(Field_(l, 'depths'))):
        l.put(9, 1)
    l.put(11, 1)
    return l


def digit(b):
    if isDigit(b):
        return b - 48
    if b >= 97 and b <= 102:
        return b - 97 + 10
    if b >= 65 and b <= 70:
        return b - 65 + 10
    return 99


def checked(rawItems, names, assets):
    flatIfaces = Box_(desugarIfaces(rawItems))
    flat = Box_(desugarUnions(flatIfaces))
    items = flat
    p = Program(names=names, assets=assets)
    G.SPAN_NAME = b''
    G.MUT_SPAN_NAME = b''
    for item in (items.v or ()):
        if item.is_.tag == 'function':
            item.at.isNamed()
        if (struct_ := item.is_.get('struct_')) is not None:
            for i in range(len_vec_(Field_(struct_, 'fields'))):
                Field_(struct_, 'fields').v[i].name.isNamed()
    for item in (items.v or ()):
        if item.is_.tag != 'function' and item.is_.tag != 'enum_' and item.is_.tag != 'constBlock':
            p.named(item)
    for item in (items.v or ()):
        if (enum_ := item.is_.get('enum_')) is not None:
            p.enumerated(enum_)
    for item in (items.v or ()):
        if (f := item.is_.get('function')) is not None:
            p.function(item.at, f)
    p.apart()
    for _u_398, alias in map_items_(Field_(p, 'aliases')):
        letters = asLetters(Field_(alias, 'types'))
        p.aliased_2(alias, vec_all_(Field_(letters, 'types')), alias.at)
    p.synthesizeErr(items)
    p.checkZeroConstructs()
    p.synthesizeConstructs()
    for _u_399, g in map_items_(Field_(p, 'globals_')):
        p.knownGlobal(g)
    if len_vec_(Field_(p, 'initActs')) != 0:
        p.makeInitFn()
    for _u_400, fns in map_items_(Field_(p, 'functions')):
        for f in (Field_(fns, 'of').v or ()):
            if len_vec_(Field_(f, 'letters')) == 0 and not f.foreign and not f.isSynthMaker() and not f.hasIntParam():
                p.instance(f, Letters(), None)
    for _u_401, record in map_items_(Field_(p, 'records')):
        if len_vec_(Field_(record, 'types')) == 0:
            for i in range(len_vec_(Field_(record, 'fields'))):
                field = Field_(record, 'fields').v[i]
                p.sound(p.typeOf(field, Letters()), field.name)
    p.checkAll()
    for item in (items.v or ()):
        if (cb := item.is_.get('constBlock')) is not None:
            p.checkConst(cb.body)
    p.checkAll()
    if (f := p.entry) is not None:
        if len_vec_(Field_(f, 'instances')) != 0:
            if not Field_(f, 'instances').v[0].result is int_(2):
                raise Thrown_(Err.make_2(f.at.error(b'@entry is fn(args: []Str) -> i32')))
    return p


def desugarIfaces(items):
    infos = Box_(None)
    order = Box_(None)
    for i in range(len_vec_(items)):
        item = items.v[i]
        if (iface := item.is_.get('iface')) is not None:
            name = item.at.text
            item.at.isNamed()
            if has_map_(infos, name):
                raise Thrown_(Err.make_2(item.at.error_2(b'% is there already', name)))
            info = IfaceInfo(name=name, at=item.at, first=item.first, ast=iface)
            put_map_(infos, name, info)
            push_vec_(order, info)
    out = Box_(None)
    if len_vec_(order) == 0:
        extend_vec_(out, [_x.copy() for _x in vec_all_(items)])
        return out.v
    for info in (order.v or ()):
        resolveIface(infos, info)
    for i in range(len_vec_(items)):
        item = items.v[i]
        if not same_1(item.is_.get('iface'), None):
            if (info := get_map_(infos, item.at.text)) is None:
                fatal(b'shiton: missing iface info')
            emitIfaceItems(infos, info, out)
        else:
            push_vec_(out, item.copy())
    return out.v


def resolveIface(infos, info):
    if info.state == 2:
        return
    if info.state == 1:
        raise Thrown_(Err.make_2(info.at.error_2(b'interface % embeds itself', info.name)))
    info.state = 1
    selfArgs = Box_(ifaceSelfArgs(vec_all_(Field_(info.ast, 'types')), info.at))
    selfSh = namedShape(info.name, vec_all_(selfArgs), info.at)
    for i in range(len_vec_(Field_(info.ast, 'embeds'))):
        embSh = Field_(info.ast, 'embeds').v[i]
        if (embNamed := embSh.is_.get('named')) is None:
            raise Thrown_(Err.make_2(embSh.at.error_2(b'interface % embeds only interfaces', info.name)))
        if (sub := get_map_(infos, embNamed.name)) is None:
            raise Thrown_(Err.make_2(embSh.at.error_5(b'interface % embeds only interfaces, not %', [info.name, embNamed.name])))
        if not len_vec_(Field_(embNamed, 'args')) == len_vec_(Field_(sub.ast, 'types')):
            raise Thrown_(Err.make_2(embSh.at.error_5(b'% is of % types, not of %', [sub.name, num_1(len_vec_(Field_(sub.ast, 'types'))).said(), num_1(len_vec_(Field_(embNamed, 'args'))).said()])))
        resolveIface(infos, sub)
        if sub.isMut:
            info.isMut = True
        fname = filled_5(b'e%_', [num_1(i).said()])
        dPath = Box_(None)
        push_vec_(dPath, fname)
        dArgs = Box_(None)
        extend_vec_(dArgs, [_x.copy() for _x in vec_all_(Field_(embNamed, 'args'))])
        push_vec_(Field_(info, 'directEmbeds'), IfaceEmbedInfo(sub.name, dArgs.v, dPath.v, fname))
        hasDirect = False
        for prev in (Field_(info, 'allEmbeds').v or ()):
            if prev.targetName == sub.name and shapesSame(vec_all_(Field_(prev, 'targetArgs')), vec_all_(Field_(embNamed, 'args'))):
                hasDirect = True
        if not hasDirect:
            eArgs = Box_(None)
            ePath = Box_(None)
            extend_vec_(eArgs, [_x.copy() for _x in vec_all_(Field_(embNamed, 'args'))])
            push_vec_(ePath, fname)
            push_vec_(Field_(info, 'allEmbeds'), IfaceEmbedInfo(sub.name, eArgs.v, ePath.v, fname))
        for te in (Field_(sub, 'allEmbeds').v or ()):
            tArgs = Box_(None)
            for j in range(len_vec_(Field_(te, 'targetArgs'))):
                push_vec_(tArgs, Field_(te, 'targetArgs').v[j].shapeSubst(vec_all_(Field_(sub.ast, 'types')), vec_all_(Field_(embNamed, 'args'))))
            hasTrans = False
            for prev in (Field_(info, 'allEmbeds').v or ()):
                if prev.targetName == te.targetName and shapesSame(vec_all_(Field_(prev, 'targetArgs')), vec_all_(tArgs)):
                    hasTrans = True
            if not hasTrans:
                tPath = Box_(None)
                push_vec_(tPath, fname)
                extend_vec_(tPath, vec_all_(Field_(te, 'path')))
                push_vec_(Field_(info, 'allEmbeds'), IfaceEmbedInfo(te.targetName, tArgs.v, tPath.v, fname))
        for sl in (Field_(sub, 'slots').v or ()):
            oArgs = Box_(None)
            for j in range(len_vec_(Field_(sl, 'originArgs'))):
                push_vec_(oArgs, Field_(sl, 'originArgs').v[j].shapeSubst(vec_all_(Field_(sub.ast, 'types')), vec_all_(Field_(embNamed, 'args'))))
            dupSame = False
            for prev in (Field_(info, 'slots').v or ()):
                if prev.name == sl.name:
                    if prev.originName == sl.originName and shapesSame(vec_all_(Field_(prev, 'originArgs')), vec_all_(oArgs)):
                        dupSame = True
                    else:
                        raise Thrown_(Err.make_2(embSh.at.error_5(b'method % is declared twice in interface %', [sl.name, info.name])))
            if not dupSame:
                sParams = Box_(None)
                for j in range(len_vec_(Field_(sl, 'params'))):
                    push_vec_(sParams, Field_(sl, 'params').v[j].shapeSubst(vec_all_(Field_(sub.ast, 'types')), vec_all_(Field_(embNamed, 'args'))))
                sNames = Box_(None)
                extend_vec_(sNames, vec_all_(Field_(sl, 'paramNames')))
                sRes = None
                if (r := None if sl.result is None else sl.result.copy()) is not None:
                    sRes = r.shapeSubst(vec_all_(Field_(sub.ast, 'types')), vec_all_(Field_(embNamed, 'args')))
                sPath = Box_(None)
                push_vec_(sPath, fname)
                extend_vec_(sPath, vec_all_(Field_(sl, 'path')))
                push_vec_(Field_(info, 'slots'), IfaceMethodInfo(sl.name, sl.at, sl.recMut, sParams.v, sNames.v, None if sRes is None else sRes.copy(), sl.throws_, sl.originName, oArgs.v, sPath.v))
    for m in (Field_(info.ast, 'methods').v or ()):
        m.name.isNamed()
        for prev in (Field_(info, 'slots').v or ()):
            if prev.name == m.name.text:
                raise Thrown_(Err.make_2(m.name.error_5(b'method % is declared twice in interface %', [m.name.text, info.name])))
        if len_vec_(Field_(m.head, 'params')) == 0:
            raise Thrown_(Err.make_2(m.name.error_5(b'first parameter of % in interface % is %, *% or *mut %', [m.name.text, info.name, info.name, info.name, info.name])))
        if (sh0 := None if Field_(m.head, 'params').v[0].of is None else Field_(m.head, 'params').v[0].of.copy()) is None:
            fatal(b'shiton: untyped iface param')
        recMut = False
        recTo = sh0.copy()
        if (ptr := sh0.is_.get('pointerTo')) is not None:
            recMut = ptr.changes
            recTo.set(ptr.of.copy())
        if not recTo.shapeSame(selfSh):
            raise Thrown_(Err.make_2(sh0.at.error_5(b'first parameter of % in interface % is %, *% or *mut %', [m.name.text, info.name, info.name, info.name, info.name])))
        if recMut:
            info.isMut = True
        sParams = Box_(None)
        sNames = Box_(None)
        push_vec_(sNames, Field_(m.head, 'params').v[0].name)
        for i in range(1, len_vec_(Field_(m.head, 'params'))):
            if (shi := None if Field_(m.head, 'params').v[i].of is None else Field_(m.head, 'params').v[i].of.copy()) is None:
                fatal(b'shiton: untyped iface param')
            push_vec_(sParams, shi.copy())
            push_vec_(sNames, Field_(m.head, 'params').v[i].name)
        oArgs = ifaceSelfArgs(vec_all_(Field_(info.ast, 'types')), m.name)
        emptyPath = None
        mi = IfaceMethodInfo(m.name.text, m.name, recMut, sParams.v, sNames.v, None if m.head.result is None else m.head.result.copy(), m.head.throws_, info.name, oArgs, emptyPath)
        push_vec_(Field_(info, 'ownMethods'), mi.copy())
        oArgs2 = ifaceSelfArgs(vec_all_(Field_(info.ast, 'types')), m.name)
        sParams2 = Box_(None)
        sNames2 = Box_(None)
        emptyPath2 = None
        extend_vec_(sParams2, [_x.copy() for _x in vec_all_(sParams)])
        extend_vec_(sNames2, vec_all_(sNames))
        push_vec_(Field_(info, 'slots'), IfaceMethodInfo(m.name.text, m.name, recMut, sParams2.v, sNames2.v, None if m.head.result is None else m.head.result.copy(), m.head.throws_, info.name, oArgs2, emptyPath2))
    info.state = 2


def ifaceSelfArgs(types, at):
    out = Box_(None)
    for t in types:
        push_vec_(out, simpleShape(t, at))
    return out.v


def simpleShape(name, at):
    none = None
    return Named(name=name, args=none).asShape(at)


def namedShape(name, args, at):
    xs = Box_(None)
    extend_vec_(xs, [_x.copy() for _x in args])
    return Named(name=name, args=xs.v).asShape(at)


def filled_5(what, of):
    return filled([what], of)


def shapesSame(a, b):
    if not len(a) == len(b):
        return False
    for i in range(len(a)):
        if not a[i].shapeSame(b[i]):
            return False
    return True


def emitIfaceItems(infos, info, out):
    at = info.at
    first = info.first
    objName = ifaceObjName(info.name)
    vtName = ifaceVtName(info.name)
    objTypes = None
    objFields = Box_(None)
    push_vec_(objFields, Slot(at.atNamed(b'tag_'), simpleShape(b'u8', at)))
    objStruct = Struct(types=objTypes, fields=objFields.v, foreign=False, isUnion=False, said=Said())
    push_vec_(out, objStruct.asItem(at.atNamed(objName), first))
    vtTypes = Box_(None)
    extend_vec_(vtTypes, vec_all_(Field_(info.ast, 'types')))
    vtFields = Box_(None)
    for emb in (Field_(info, 'directEmbeds').v or ()):
        subVt = namedShape(ifaceVtName(emb.targetName), vec_all_(Field_(emb, 'targetArgs')), at)
        push_vec_(vtFields, Slot(at.atNamed(emb.fieldName), subVt.copy()))
    objSh = simpleShape(objName, at)
    for m in (Field_(info, 'ownMethods').v or ()):
        fnParams = Box_(None)
        push_vec_(fnParams, Param(None, ptrShape(m.recMut, objSh.copy(), m.at)))
        for j in range(len_vec_(Field_(m, 'params'))):
            push_vec_(fnParams, Param(None, Field_(m, 'params').v[j].copy()))
        fnSh = FnOf(Head(params=fnParams.v, throws_=m.throws_, result=None if m.result is None else m.result.copy())).asShape(m.at)
        push_vec_(vtFields, Slot(m.at.atNamed(m.name), fnSh.copy()))
    if len_vec_(vtFields) == 0:
        push_vec_(vtFields, Slot(at.atNamed(b'tag_'), simpleShape(b'u8', at)))
    vtStruct = Struct(types=vtTypes.v, fields=vtFields.v, foreign=False, isUnion=False, said=Said())
    push_vec_(out, vtStruct.asItem(at.atNamed(vtName), first))
    selfArgs = Box_(ifaceSelfArgs(vec_all_(Field_(info.ast, 'types')), at))
    selfSh = namedShape(info.name, vec_all_(selfArgs), at)
    vtSelfSh = namedShape(vtName, vec_all_(selfArgs), at)
    ifaceTypes = Box_(None)
    extend_vec_(ifaceTypes, vec_all_(Field_(info.ast, 'types')))
    ifaceFields = Box_(None)
    push_vec_(ifaceFields, Slot(at.atNamed(b'tbl_'), ptrShape(False, vtSelfSh.copy(), at)))
    push_vec_(ifaceFields, Slot(at.atNamed(b'obj_'), ptrShape(info.isMut, objSh.copy(), at)))
    ifaceStruct = Struct(types=ifaceTypes.v, fields=ifaceFields.v, foreign=False, isUnion=False, said=Said())
    push_vec_(out, ifaceStruct.asItem(at, first))
    for sl in (Field_(info, 'slots').v or ()):
        sat = sl.at
        while True:
            if (tok := Field_(sl, 'paramNames').v[0]) is not None:
                if tok.text == b'_':
                    _gives_402 = b'self_'
                    break
                _gives_402 = tok.text
                break
            else:
                _gives_402 = b'self_'
                break
            break
        p0Name = _gives_402
        wParams = Box_(None)
        push_vec_(wParams, Param(sat.atNamed(p0Name), selfSh.copy()))
        argNames = Box_(None)
        for j in range(len_vec_(Field_(sl, 'params'))):
            while True:
                if (tok := Field_(sl, 'paramNames').v[j + 1]) is not None:
                    if tok.text == b'_' or tok.text == p0Name:
                        _gives_403 = filled_5(b'a%_', [num_1(j).said()])
                        break
                    taken = False
                    for prev in (argNames.v or ()):
                        if prev == tok.text:
                            taken = True
                    if taken:
                        _gives_403 = filled_5(b'a%_', [num_1(j).said()])
                        break
                    _gives_403 = tok.text
                    break
                else:
                    _gives_403 = filled_5(b'a%_', [num_1(j).said()])
                    break
                break
            an = _gives_403
            push_vec_(argNames, an)
            push_vec_(wParams, Param(sat.atNamed(an), Field_(sl, 'params').v[j].copy()))
        wHead = Head(params=wParams.v, throws_=sl.throws_, result=None if sl.result is None else sl.result.copy())
        wBody = Body()
        tblExpr = Field(of=Name(p0Name).asExpr(sat), name=b'tbl_').asExpr(sat).pathExpr(vec_all_(Field_(sl, 'path')), sat)
        rawObj = Field(of=Name(p0Name).asExpr(sat), name=b'obj_').asExpr(sat)
        if len_vec_(Field_(sl, 'path')) != 0:
            origObj = ptrShape(sl.recMut, simpleShape(ifaceObjName(sl.originName), sat), sat)
            objExpr = origObj.copy().unsafeCastExpr(rawObj.copy(), sat)
        else:
            objExpr = rawObj.copy()
        wArgs = Args()
        push_vec_(Field_(wArgs, 'of'), objExpr.copy())
        for an in (argNames.v or ()):
            push_vec_(Field_(wArgs, 'of'), Name(an).asExpr(sat))
        wCallTypes = None
        wCall = Call(on=tblExpr.copy(), name=sl.name, types=wCallTypes, args=wArgs).asExpr(sat)
        push_vec_(Field_(wBody, 'steps'), Tail(wCall.copy()).asStep(sat, sat))
        wTypes = Box_(None)
        extend_vec_(wTypes, vec_all_(Field_(info.ast, 'types')))
        wSaid = Said(inline=True)
        wFn = Function(types=wTypes.v, head=wHead, body=wBody, foreign=False, said=wSaid.copy())
        push_vec_(out, wFn.asItem(sat.atNamed(sl.name), sat))
    implLetter = pickImplLetter(vec_all_(Field_(info.ast, 'types')))
    cTypes = Box_(None)
    extend_vec_(cTypes, vec_all_(Field_(info.ast, 'types')))
    push_vec_(cTypes, implLetter)
    cParams = Box_(None)
    push_vec_(cParams, Param(at.atNamed(b'self_'), ptrShape(True, selfSh.copy(), at)))
    push_vec_(cParams, Param(at.atNamed(b'val_'), ptrShape(info.isMut, simpleShape(implLetter, at), at)))
    cHead = Head(params=cParams.v, throws_=False, result=None)
    cBody = Body()
    vtExpr = buildVTableExpr(infos, info, vec_all_(selfArgs), implLetter, at)
    push_vec_(Field_(cBody, 'steps'), Const(name=at.atNamed(b'tbl_'), value=vtExpr.copy()).asStep(at, at))
    push_vec_(Field_(cBody, 'steps'), Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'tbl_').asExpr(at), value=Unary(op=b'&', of=Name(b'tbl_').asExpr(at)).asExpr(at)).asStep(at, at))
    push_vec_(Field_(cBody, 'steps'), Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'obj_').asExpr(at), value=ptrShape(info.isMut, objSh.copy(), at).unsafeCastExpr(Name(b'val_').asExpr(at), at)).asStep(at, at))
    cSaid = Said(inline=True)
    cFn = Function(types=cTypes.v, head=cHead, body=cBody, foreign=False, said=cSaid.copy())
    push_vec_(out, cFn.asItem(at.atNamed(b'construct'), first))
    for emb in (Field_(info, 'allEmbeds').v or ()):
        if (sub := get_map_(infos, emb.targetName)) is None:
            fatal(b'shiton: missing sub iface')
        targetSh = namedShape(emb.targetName, vec_all_(Field_(emb, 'targetArgs')), at)
        targetObj = ptrShape(sub.isMut, simpleShape(ifaceObjName(emb.targetName), at), at)
        nTypes = Box_(None)
        extend_vec_(nTypes, vec_all_(Field_(info.ast, 'types')))
        nParams = Box_(None)
        push_vec_(nParams, Param(at.atNamed(b'self_'), ptrShape(True, targetSh.copy(), at)))
        push_vec_(nParams, Param(at.atNamed(b'src_'), selfSh.copy()))
        nHead = Head(params=nParams.v, throws_=False, result=None)
        nBody = Body()
        subTbl = Field(of=Name(b'src_').asExpr(at), name=b'tbl_').asExpr(at).pathExpr(vec_all_(Field_(emb, 'path')), at)
        push_vec_(Field_(nBody, 'steps'), Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'tbl_').asExpr(at), value=Unary(op=b'&', of=subTbl.copy()).asExpr(at)).asStep(at, at))
        push_vec_(Field_(nBody, 'steps'), Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'obj_').asExpr(at), value=targetObj.copy().unsafeCastExpr(Field(of=Name(b'src_').asExpr(at), name=b'obj_').asExpr(at), at)).asStep(at, at))
        nSaid = Said(inline=True)
        nFn = Function(types=nTypes.v, head=nHead, body=nBody, foreign=False, said=nSaid.copy())
        push_vec_(out, nFn.asItem(at.atNamed(b'construct'), first))


def ifaceObjName(name):
    return filled_5(b'%_Obj', [name])


def ifaceVtName(name):
    return filled_5(b'%_VTable', [name])


def ptrShape(changes, to_, at):
    return PointerTo(changes=changes, of=to_.copy()).asShape(at)


def pickImplLetter(used):
    pool = b'IXYZUVWABCDEFGHJKLMNOPQRST'
    for i in range(len(pool)):
        cand = bytes(pool[i:i + 1])
        taken = False
        for u in used:
            if u == cand:
                taken = True
        if not taken:
            return cand
    fatal(b'shiton: too many type parameters on interface')


def buildVTableExpr(infos, info, typeArgs, implLetter, at):
    vtShape = namedShape(ifaceVtName(info.name), typeArgs, at)
    parts = Parts()
    for i in range(len_vec_(Field_(info, 'directEmbeds'))):
        emb = Field_(info, 'directEmbeds').v[i]
        if (sub := get_map_(infos, emb.targetName)) is None:
            fatal(b'shiton: missing sub iface')
        subArgs = Box_(None)
        for j in range(len_vec_(Field_(emb, 'targetArgs'))):
            push_vec_(subArgs, Field_(emb, 'targetArgs').v[j].shapeSubst(vec_all_(Field_(info.ast, 'types')), typeArgs))
        subExpr = buildVTableExpr(infos, sub, vec_all_(subArgs), implLetter, at)
        push_vec_(Field_(parts, 'of'), Part(at, emb.fieldName, None, subExpr.copy()))
    objType = simpleShape(ifaceObjName(info.name), at)
    for m in (Field_(info, 'ownMethods').v or ()):
        mat = m.at
        objParam = ptrShape(m.recMut, objType.copy(), mat)
        lParams = Box_(None)
        push_vec_(lParams, Param(mat.atNamed(b'obj_'), objParam.copy()))
        callArgs = Args()
        for j in range(len_vec_(Field_(m, 'params'))):
            pt = Field_(m, 'params').v[j].shapeSubst(vec_all_(Field_(info.ast, 'types')), typeArgs)
            pn = filled_5(b'a%_', [num_1(j).said()])
            push_vec_(lParams, Param(mat.atNamed(pn), pt.copy()))
            push_vec_(Field_(callArgs, 'of'), Name(pn).asExpr(mat))
        lRes = None
        if (r := None if m.result is None else m.result.copy()) is not None:
            lRes = r.shapeSubst(vec_all_(Field_(info.ast, 'types')), typeArgs)
        lHead = Head(params=lParams.v, throws_=m.throws_, result=None if lRes is None else lRes.copy())
        lBody = Body()
        implPtr = ptrShape(m.recMut, simpleShape(implLetter, mat), mat)
        castExpr = implPtr.copy().unsafeCastExpr(Name(b'obj_').asExpr(mat), mat)
        push_vec_(Field_(lBody, 'steps'), Assign(op=b'=', to=Name(b'p_').asExpr(mat.atNamed(b'p_')), value=castExpr.copy()).asStep(mat, mat))
        callTypes = None
        mCall = Call(on=Name(b'p_').asExpr(mat), name=m.name, types=callTypes, args=callArgs).asExpr(mat)
        if not same_2(None if lRes is None else lRes.copy(), None):
            push_vec_(Field_(lBody, 'steps'), Return(mCall.copy()).asStep(mat, mat))
        else:
            push_vec_(Field_(lBody, 'steps'), Say(mCall.copy()).asStep(mat, mat))
        lam = Lambda(head=lHead, body=lBody).asExpr(mat)
        push_vec_(Field_(parts, 'of'), Part(mat, m.name, None, lam.copy()))
    if len_vec_(Field_(parts, 'of')) == 0:
        push_vec_(Field_(parts, 'of'), Part(at, b'tag_', None, Literal(b'0').asExpr(at)))
    return Whole(vtShape.copy(), parts).asExpr(at)


def desugarUnions(items):
    out = Box_(None)
    for i in range(len_vec_(items)):
        item = items.v[i]
        push_vec_(out, item.copy())
        if (st := item.is_.get('struct_')) is not None:
            if st.isUnion and len_vec_(Field_(st, 'fields')) != 0:
                fnames = Box_(None)
                fats = Box_(None)
                for j in range(len_vec_(Field_(st, 'fields'))):
                    push_vec_(fnames, Field_(st, 'fields').v[j].name.text)
                    push_vec_(fats, Field_(st, 'fields').v[j].name)
                push_vec_(out, emitUnionVisit(item.at.text, vec_all_(Field_(st, 'types')), vec_all_(fnames), vec_all_(fats), item.at, item.first))
    return out.v


def emitUnionVisit(name, types, fieldNames, fieldAts, at, first):
    visLetter = pickVisitorLetter(types)
    fnTypes = Box_(None)
    extend_vec_(fnTypes, types)
    push_vec_(fnTypes, visLetter)
    selfArgs = Box_(ifaceSelfArgs(types, at))
    selfSh = namedShape(name, vec_all_(selfArgs), at)
    params = Box_(None)
    push_vec_(params, Param(at.atNamed(b'u_'), ptrShape(False, selfSh.copy(), at)))
    push_vec_(params, Param(at.atNamed(b'vis_'), simpleShape(visLetter, at)))
    body = Body()
    for i in range(len(fieldNames)):
        fname = fieldNames[i]
        fat = fieldAts[i]
        uExpr = Name(b'u_').asExpr(fat.atNamed(b'u_'))
        visExpr = Name(b'vis_').asExpr(fat.atNamed(b'vis_'))
        vExpr = Name(b'v_').asExpr(fat.atNamed(b'v_'))
        test = Field(of=uExpr.copy(), name=fname).asExpr(fat)
        callArgs = Args()
        push_vec_(Field_(callArgs, 'of'), strLitExpr(fname, fat))
        push_vec_(Field_(callArgs, 'of'), vExpr.copy())
        callTypes = None
        call = Call(on=visExpr.copy(), name=b'visitValue', types=callTypes, args=callArgs).asExpr(fat)
        thenBody = Body()
        push_vec_(Field_(thenBody, 'steps'), Return(call.copy()).asStep(fat, fat))
        ifStep = If(word=b'if', name=fat.atNamed(b'v_'), test=test.copy(), body=thenBody, other=None, otherwise=None).asStep(fat, fat)
        push_vec_(Field_(body, 'steps'), ifStep.copy())
    push_vec_(Field_(body, 'steps'), Loop(test=None, body=Body()).asStep(at, at))
    head = Head(params=params.v, throws_=False, result=None)
    said = Said(auto_=True, autoThrows=True)
    return Function(types=fnTypes.v, head=head, body=body, foreign=False, said=said.copy()).asItem(at.atNamed(b'visit'), first)


def pickVisitorLetter(used):
    taken = False
    for u in used:
        if u == b'V':
            taken = True
    if not taken:
        return b'V'
    return pickImplLetter(used)


def strLitExpr(text, at):
    quoted = filled_5(b'"%"', [text])
    tok = Token(kind=3, text=quoted, path=at.path, line=at.line, column=at.column)
    return Literal(quoted).asExpr(tok)


def targetBit():
    if isRaised(b'go'):
        return 2
    if isRaised(b'python'):
        return 4
    return 1


def isUpperSnake(s):
    if len(s) == 0 or s[0] < 65 or s[0] > 90 or s[len(s) - 1] == 95:
        return False
    for i in range(1, len(s)):
        b = s[i]
        if b == 95:
            if s[i - 1] == 95:
                return False
        elif (b < 65 or b > 90) and (b < 48 or b > 57):
            return False
    return True


def frameOf(name, result, throws_):
    return Frame(name=name, result=result, throws_=throws_)


def kTruth():
    return Kind('vTruth', ())


def num(is_):
    return Num(False, 1 if is_ else 0)


def kConst():
    return Kind('vConst', ())


def kLogic(op):
    return Kind('vLogic', op)


def bindsOf(op):
    _got_404 = get_map_(Field_(G, 'KNOWN'), op)
    if _got_404 is None:
        return 0
    return _got_404


def nowhere(name):
    return Token(kind=1, text=name, path=b'<none>', line=1, column=1)


def parseJson(text):
    dom = JsonDomSink()
    parseJson_2(text, JsonSink.make(dom))
    _got_405 = None if dom.root is None else dom.root.copy()
    if _got_405 is None:
        raise Thrown_(Err.make_3(ParseError(1, 1, b'empty JSON document')))
    return _got_405


def jsonNull():
    return JsonValue('nil', ())


def jsonBool(v):
    return JsonValue('flag', v)


def jsonNumber(raw):
    return JsonValue('num', raw)


def jsonString(s):
    return JsonValue('str', s)


def jsonArray(items):
    return JsonValue('items', items)


def jsonObject(obj):
    return JsonValue('obj', obj)


def parseJson_2(text, sink):
    line = Box_(1)
    col = Box_(1)
    def _fn_406(tag, flag, data):
        if tag == 0:
            return sink.copy().onNull()
        if tag == 1:
            return sink.copy().onBool(flag)
        if tag == 2:
            return sink.copy().onNumber(data)
        if tag == 3:
            return sink.copy().onString(data)
        if tag == 4:
            return sink.copy().onKey(data)
        if tag == 5:
            return sink.copy().onArrayBegin()
        if tag == 6:
            return sink.copy().onArrayEnd()
        if tag == 7:
            return sink.copy().onObjectBegin()
        return sink.copy().onObjectEnd()
    emit = _fn_406
    if (err := py_parse_json_(text, emit, line, col)) is not None:
        raise Thrown_(Err.make_3(ParseError(line.v, col.v, err)))


def get(v, key):
    _u_407 = v
    _got_408 = (_u_407.val,) if _u_407.tag == 'obj' else None
    if _got_408 is not None:
        o = _got_408[0]
        o = Box_(o)
        return get_map_(o, key)
    return None


def structOfC(name):
    return compound(4, filled_2(b'c.%', name), [])


def compound(kind, name, of):
    t = Type(kind=kind, name=name)
    extend_vec_(Field_(t, 'of'), of)
    return t.theOne()


def one(kind, of, changes):
    t = Type(kind=kind, name=b'', changes=changes)
    push_vec_(Field_(t, 'of'), of)
    return t.theOne()


def asLetters(types):
    l = Letters()
    for name in (types.v or ()):
        l.indexPut(name, named(11, name))
    return l


def says(all_, name):
    for x in (all_.v or ()):
        if x == name:
            return True
    return False


def kAddress():
    return Kind('vAddress', ())


def kDeref():
    return Kind('vDeref', ())


def kSlice():
    return Kind('vSlice', ())


def kAs():
    return Kind('vAs', ())


def folded(op, a, b, at, t):
    got_ = foldedIn(op, a.copy(), b.copy(), at, t)
    _got_409 = None if got_ is None else got_.copy()
    if _got_409 is None:
        raise Thrown_(Err.make_2(at.error(b'a number too large for the compiler')))
    return _got_409


def foldedIn(op, a, b, at, t):
    if op == b'+':
        return a.copy().plus(b.copy())
    if op == b'-':
        return a.copy().plus(b.copy().minus())
    if op == b'*':
        return a.copy().times(b.copy())
    if op == b'/' or op == b'%':
        if b.copy().isZero():
            raise Thrown_(Err.make_2(at.error(b'a division by 0')))
        if op == b'/':
            return signed(not a.below == b.below, a.size // b.size)
        return signed(a.below, a.size % b.size)
    if op == b'<<' or op == b'>>':
        if (of := t) is not None:
            width_ = of.count
        else:
            width_ = 64
        if b.below or compare_3(b.size, width_) >= 0:
            if (of := t) is not None:
                what = of.said()
            else:
                what = b'number'
            raise Thrown_(Err.make_2(at.error_5(b'a shift by % of a %', [b.copy().said(), what])))
        by = b.size & 4294967295
        if op == b'<<':
            return a.copy().times(num_3((1 << by & 18446744073709551615)))
        if a.below:
            return signed(True, (a.size - 1 >> by) + 1)
        return num_3(a.size >> by)
    x = a.copy().bitsOf()
    y = b.copy().bitsOf()
    if op == b'&':
        return ofBits(a.below and b.below, x & y)
    if op == b'|':
        return ofBits(a.below or b.below, x | y)
    return ofBits(not a.below == b.below, x ^ y)


def signed(below, size):
    return Num(below and not size == 0, size)


def compare_3(a, b):
    return cmp_(a, b)


def ofBits(below, bits):
    return signed(below, (0 - bits) & 18446744073709551615 if below else bits)


def kNull():
    return Kind('vNull', ())


def kListed():
    return Kind('vListed', ())


def kList():
    return Kind('vList', ())


def variable(name, t, at, depth_):
    G.NEXT_VAR_ID += 1
    return Var(id_=G.NEXT_VAR_ID, name=name, t=t, at=at, depth=depth_)


def isCamelCase(s):
    if len(s) == 0 or s[0] < 97 or s[0] > 122:
        return False
    for i in range(1, len(s)):
        b = s[i]
        if b == 95:
            if not i + 1 == len(s):
                return False
        elif (b < 97 or b > 122) and (b < 65 or b > 90) and (b < 48 or b > 57):
            return False
    return True


def walk(all_, look):
    for i in range(len_vec_(all_)):
        if all_.v[i].walk(look):
            return True
    return False


def walk_2(e, look):
    if (of := None if e is None else e.copy()) is not None:
        return of.walk(look)
    return False


def lesser(a, b):
    if (x := None if a is None else a.copy()) is not None:
        if x.copy().isLess(b.copy()):
            return x.copy()
    return b.copy()


def collectStepMut(acts, out):
    for act in acts:
        is_ = act.is_
        if (a := is_.get('doAssign')) is not None:
            if (t := a.to.stepTarget()) is not None:
                if not hasTarget(vec_all_(out), t.copy()):
                    push_vec_(out, t.copy())
        elif (ch := is_.get('doChange')) is not None:
            if (t := ch.to.stepTarget()) is not None:
                if not hasTarget(vec_all_(out), t.copy()):
                    push_vec_(out, t.copy())
        elif (b := is_.get('doBlock')) is not None:
            collectStepMut(vec_all_(Field_(b, 'body')), out)
        elif (o := is_.get('doOtherwise')) is not None:
            collectStepMut(vec_all_(Field_(o, 'body')), out)
            if (then := None if o.then is None else o.then.copy()) is not None:
                collectStepMut([then.copy()], out)


def hasTarget(targets, t):
    for y in targets:
        if y.var_ is t.var_:
            if same_1(y.field, None) and same_1(t.field, None):
                return True
            if (fy := y.field) is not None:
                if (ft := t.field) is not None:
                    if fy == ft:
                        return True
    return False


def forbidStepMut(acts, targets):
    for act in acts:
        is_ = act.is_
        if (a := is_.get('doAssign')) is not None:
            if (t := a.to.stepTarget()) is not None:
                if hasConflict(targets, t.copy()):
                    raise Thrown_(Err.make_2(act.at.error_2(b'% is changed by step: not inside its block', t.var_.name)))
            a.to.forbidStepMutVal(targets)
            a.value.forbidStepMutVal(targets)
        elif (ch := is_.get('doChange')) is not None:
            if (t := ch.to.stepTarget()) is not None:
                if hasConflict(targets, t.copy()):
                    raise Thrown_(Err.make_2(act.at.error_2(b'% is changed by step: not inside its block', t.var_.name)))
            ch.to.forbidStepMutVal(targets)
            ch.value.forbidStepMutVal(targets)
        elif (l := is_.get('doLocal')) is not None:
            if (v := l.value) is not None:
                v.forbidStepMutVal(targets)
        elif (n := is_.get('doNames')) is not None:
            n.value.forbidStepMutVal(targets)
        elif (s := is_.get('doSay')) is not None:
            s.value.forbidStepMutVal(targets)
        elif (i := is_.get('doIf')) is not None:
            i.test.forbidStepMutVal(targets)
            forbidStepMut(vec_all_(Field_(i, 'then')), targets)
            forbidStepMut(vec_all_(Field_(i, 'other')), targets)
        elif (e := is_.get('doEach')) is not None:
            e.of.forbidStepMutVal(targets)
            forbidStepMut(vec_all_(Field_(e, 'body')), targets)
        elif (lp := is_.get('doLoop')) is not None:
            if (t := lp.test) is not None:
                t.forbidStepMutVal(targets)
            forbidStepMut(vec_all_(Field_(lp, 'body')), targets)
        elif (st := is_.get('doStep')) is not None:
            forbidStepMut(vec_all_(Field_(st, 'body')), targets)
            forbidStepMut(vec_all_(Field_(st, 'steps')), targets)
        elif (b := is_.get('doBlock')) is not None:
            forbidStepMut(vec_all_(Field_(b, 'body')), targets)
        elif (d := is_.get('doDefer')) is not None:
            forbidStepMut(vec_all_(Field_(d, 'body')), targets)
        elif (br := is_.get('doBreak')) is not None:
            if (v := br.value) is not None:
                v.forbidStepMutVal(targets)
        elif (y := is_.get('doYield')) is not None:
            y.value.forbidStepMutVal(targets)
        elif (r := is_.get('doReturn')) is not None:
            if (v := r.value) is not None:
                v.forbidStepMutVal(targets)
        elif (t := is_.get('doTail')) is not None:
            t.value.forbidStepMutVal(targets)
        elif (th := is_.get('doThrow')) is not None:
            th.value.forbidStepMutVal(targets)
        elif (o := is_.get('doOtherwise')) is not None:
            o.value.forbidStepMutVal(targets)
            forbidStepMut(vec_all_(Field_(o, 'body')), targets)
            if (then := None if o.then is None else o.then.copy()) is not None:
                forbidStepMut([then.copy()], targets)


def hasConflict(targets, t):
    for y in targets:
        if y.copy().conflicts(t.copy()):
            return True
    return False


def newLabel(used_, want_):
    G.NEXT_LABEL_ID += 1
    return Label(id_=G.NEXT_LABEL_ID, used=used_, want=want_)


def isMention(s, e, name):
    if (of := name) is not None:
        if (x := e) is not None:
            if (named_ := x.is_.get('name')) is not None:
                if named_.name == of:
                    return 2
    else:
        if (x := e) is not None:
            if x.is_.tag == 'lambda' or x.is_.tag == 'gather':
                return 1
        if (step_ := s) is not None:
            if not same_2(step_.is_.get('return_'), None):
                return 2
    return 0


def propagateReady(ready):
    more = True
    while more:
        more = False
        for w in ready:
            values = Box_(None)
            for r in (Field_(w.first, 'returns').v or ()):
                if (v := r.value) is not None:
                    if (of := v.pendingOf()) is not None:
                        if of.state == 3:
                            push_vec_(values, kGot().asValue(of.result, v.at))
                        elif (tw := of.waiting) is not None:
                            if (t := tw.cur) is not None:
                                push_vec_(values, kGot().asValue(t, v.at))
                    else:
                        push_vec_(values, v)
            for tl in (Field_(w.first, 'tails').v or ()):
                v = tl.value
                if (of := v.pendingOf()) is not None:
                    if of.state == 3:
                        push_vec_(values, kGot().asValue(of.result, v.at))
                    elif (tw := of.waiting) is not None:
                        if (t := tw.cur) is not None:
                            push_vec_(values, kGot().asValue(t, v.at))
                else:
                    push_vec_(values, v)
            if len_vec_(values) != 0:
                try:
                    got = w.x.fn_.at.agreedReady(vec_all_(values))
                except Thrown_ as _err_410:
                    e = _err_410.why.copy()
                    raise Thrown_(w.x.blamed(e.copy()))
                if not w.cur is got:
                    w.cur = got
                    more = True


def kGot():
    G.NEXT_GOT_ID += 1
    return Kind('vGot', VGot(id_=G.NEXT_GOT_ID))


def kMade(of):
    return Kind('vMade', VMade(of))


def kMake():
    return Kind('vMake', ())


def kRaise():
    return Kind('vRaise', ())


def kIndex():
    return Kind('vIndex', ())


def kCaught():
    return Kind('vCaught', ())


def kBinary(op):
    return Kind('vBinary', op)


def kWiden():
    return Kind('vWiden', ())


def intrinsicNeedsZero(id_):
    return id_ == 45 or id_ == 48


def kUnit():
    return Kind('vUnit', ())


def kNot():
    return Kind('vNot', ())


def isRight(op, a, b):
    if op == b'==':
        return a.copy().same(b.copy())
    if op == b'!=':
        return not a.copy().same(b.copy())
    if op == b'<':
        return a.copy().isLess(b.copy())
    if op == b'>':
        return b.copy().isLess(a.copy())
    if op == b'<=':
        return not b.copy().isLess(a.copy())
    return not a.copy().isLess(b.copy())


def kCompare(op):
    return Kind('vCompare', op)


def kVariant(tag):
    return Kind('vVariant', tag)


def kBits(name):
    return Kind('vBits', name)


def kField(name):
    return Kind('vField', name)


def kItems():
    return Kind('vItems', ())


def kThrough(name):
    return Kind('vThrough', name)


def kOfC(name, of):
    return Kind('vOfC', VOfC(name, of.copy()))


def kPlaceOfC(name, of):
    return Kind('vPlaceOfC', VOfC(name, of.copy()))


def kCast():
    return Kind('vCast', ())


def kCallOfC(name, of):
    return Kind('vCallOfC', VOfC(name, of.copy()))


def kText(bytes_):
    return Kind('vText', bytes_)


def kWrap():
    return Kind('vWrap', ())


def kTo():
    return Kind('vTo', ())


def kNamed(name):
    return Kind('vNamed', name)


def isOfLanguage(name):
    return name == b'wrap' or name == b'cast' or name == b'embed' or name == b'assert' or name == b'compiles'


def pathDir(path):
    s = path
    if len(s) == 0:
        return b'.'
    while len(s) > 1 and s[len(s) - 1] == 47:
        s = s[:len(s) - 1]
    if len(s) == 1 and s[0] == 47:
        return b'/'
    slash = len(s)
    for i in range(len(s)):
        if s[i] == 47:
            slash = i
    if slash == len(s):
        return b'.'
    if slash == 0:
        return b'/'
    while slash > 1 and s[slash - 1] == 47:
        slash -= 1
    return bytes(s[:slash])


def pathJoin(a, b):
    if len(b) == 0:
        return a
    if len(a) == 0 or indexAt(b, 0).v == 47:
        return b
    sa = a
    while len(sa) > 1 and sa[len(sa) - 1] == 47:
        sa = sa[:len(sa) - 1]
    out = Box_(None)
    extend_buf_(out, sa)
    if not sa[len(sa) - 1] == 47:
        push_buf_(out, 47)
    extend_buf_(out, b)
    return bytes(buf_all_(out))


def kEmbed(bytes_):
    return Kind('vEmbed', bytes_)


def kFlip():
    return Kind('vFlip', ())


def kTuple():
    return Kind('vTuple', ())


def hexed(n):
    def _fn_411(f):
        _u_412 = f.out(b'0x').outHex(n)
    return fmtStr(_fn_411)


def fmtAsU64(v):
    return v


def lookupCompilerFn(id_):
    if id_ == b'swap':
        return intHit(10, 7)
    if id_ == b'copy':
        return intHit(11, 7)
    if id_ == b'mem.fill':
        return intHit(12, 1)
    if id_ == b'mem.copy':
        return intHit(13, 1)
    if id_ == b'ptr.offset':
        return intHit(14, 1)
    if id_ == b'fam.head':
        return intHit(15, 1)
    if id_ == b'fam.items':
        return intHit(16, 1)
    if id_ == b'fam.resizeRaw':
        return intHit(17, 1)
    if id_ == b'str.fromBytes':
        return intHit(18, 6)
    if id_ == b'str.size':
        return intHit(19, 6)
    if id_ == b'str.all':
        return intHit(20, 6)
    if id_ == b'str.same':
        return intHit(21, 6)
    if id_ == b'str.hash':
        return intHit(22, 4)
    if id_ == b'span.new':
        return intHit(23, 6)
    if id_ == b'span.size':
        return intHit(24, 6)
    if id_ == b'span.items':
        return intHit(25, 6)
    if id_ == b'span.part':
        return intHit(26, 6)
    if id_ == b'span.rest':
        return intHit(27, 4)
    if id_ == b'span.all':
        return intHit(28, 4)
    if id_ == b'span.each':
        return intHit(29, 4)
    if id_ == b'span.same':
        return intHit(30, 4)
    if id_ == b'span.begins':
        return intHit(31, 4)
    if id_ == b'span.ends':
        return intHit(32, 4)
    if id_ == b'span.has':
        return intHit(33, 4)
    if id_ == b'span.hash':
        return intHit(34, 4)
    if id_ == b'vec.fromSlice':
        return intHit(35, 4)
    if id_ == b'vec.fromIter':
        return intHit(36, 4)
    if id_ == b'vec.size':
        return intHit(37, 6)
    if id_ == b'vec.room':
        return intHit(38, 2)
    if id_ == b'vec.all':
        return intHit(39, 6)
    if id_ == b'vec.part':
        return intHit(40, 4)
    if id_ == b'vec.at':
        return intHit(41, 6)
    if id_ == b'vec.pushBack':
        return intHit(42, 6)
    if id_ == b'vec.pop':
        return intHit(43, 6)
    if id_ == b'vec.append':
        return intHit(44, 6)
    if id_ == b'vec.resize':
        return intHit(45, 6)
    if id_ == b'vec.cut':
        return intHit(46, 6)
    if id_ == b'vec.clear':
        return intHit(47, 6)
    if id_ == b'vec.added':
        return intHit(48, 6)
    if id_ == b'vec.next':
        return intHit(49, 6)
    if id_ == b'vec.commit':
        return intHit(50, 6)
    if id_ == b'vec.each':
        return intHit(51, 4)
    if id_ == b'vec.only':
        return intHit(52, 4)
    if id_ == b'map.size':
        return intHit(53, 6)
    if id_ == b'map.has':
        return intHit(54, 6)
    if id_ == b'map.get':
        return intHit(55, 6)
    if id_ == b'map.find':
        return intHit(56, 4)
    if id_ == b'map.put':
        return intHit(57, 6)
    if id_ == b'map.remove':
        return intHit(58, 6)
    if id_ == b'map.clear':
        return intHit(59, 6)
    if id_ == b'map.each':
        return intHit(60, 4)
    if id_ == b'set.fromSlice':
        return intHit(61, 4)
    if id_ == b'set.fromIter':
        return intHit(62, 4)
    if id_ == b'set.size':
        return intHit(63, 6)
    if id_ == b'set.has':
        return intHit(64, 6)
    if id_ == b'set.add':
        return intHit(65, 6)
    if id_ == b'set.remove':
        return intHit(66, 6)
    if id_ == b'set.clear':
        return intHit(67, 6)
    if id_ == b'set.each':
        return intHit(68, 4)
    if id_ == b'math.min':
        return intHit(69, 4)
    if id_ == b'math.max':
        return intHit(70, 4)
    if id_ == b'math.hash':
        return intHit(71, 4)
    if id_ == b'math.wrapAdd':
        return intHit(72, 7)
    if id_ == b'math.wrapSub':
        return intHit(73, 7)
    if id_ == b'math.wrapMul':
        return intHit(74, 7)
    if id_ == b'eq':
        return intHit(75, 7)
    if id_ == b'cmp':
        return intHit(76, 7)
    if id_ == b'iter.range':
        return intHit(77, 4)
    if id_ == b'json.parse':
        return intHit(78, 4)
    if id_ == b'toml.parse':
        return intHit(79, 4)
    if id_ == b'proc.run':
        return intHit(80, 6)
    if id_ == b'fs.abs':
        return intHit(81, 6)
    if id_ == b'fs.isDir':
        return intHit(82, 6)
    if id_ == b'fs.mkdirAll':
        return intHit(83, 6)
    if id_ == b'fs.tempDir':
        return intHit(84, 6)
    if id_ == b'fs.removeAll':
        return intHit(85, 6)
    if id_ == b'fs.exists':
        return intHit(86, 6)
    if id_ == b'fs.readDir':
        return intHit(87, 6)
    if id_ == b'os.getEnv':
        return intHit(88, 6)
    return intHit(0, 0)


def intHit(id_, targets):
    return (id_, targets)


def lookupHookFn(id_):
    if id_ == b'error.ok':
        return 91
    if id_ == b'error.why':
        return 92
    if id_ == b'trap.notFits':
        return 93
    if id_ == b'trap.byZero':
        return 94
    if id_ == b'trap.pastShift':
        return 95
    if id_ == b'trap.outside':
        return 96
    if id_ == b'trap.insidePart':
        return 97
    if id_ == b'math.mulU64':
        return 98
    if id_ == b'math.mulI64':
        return 99
    if id_ == b'gc.new':
        return 101
    if id_ == b'gc.more':
        return 102
    if id_ == b'gc.room':
        return 103
    if id_ == b'gc.pushed':
        return 104
    if id_ == b'gc.marked':
        return 105
    if id_ == b'gc.resizedFam':
        return 106
    if id_ == b'rt.started':
        return 107
    if id_ == b'rt.ended':
        return 108
    return 0


def lessStr(a, b):
    sa = a
    sb = b
    n = min(len(sa), len(sb))
    for i in range(n):
        if not sa[i] == sb[i]:
            return sa[i] < sb[i]
    return len(sa) < len(sb)


def errConstructFn(errName, variantName, paramT, boxArg, at):
    errSh = simpleShape(errName, at)
    paramSh = paramT.typeToShape(at)
    params = Box_(None)
    push_vec_(params, Param(at.atNamed(b'e_'), ptrShape(True, errSh.copy(), at)))
    push_vec_(params, Param(at.atNamed(b'x_'), paramSh.copy()))
    xExpr = Name(b'x_').asExpr(at.atNamed(b'x_'))
    valExpr = Unary(op=b'&', of=xExpr.copy()).asExpr(at) if boxArg else xExpr.copy()
    parts = Parts()
    push_vec_(Field_(parts, 'of'), Part(at, variantName, None, valExpr.copy()))
    whole = Whole(errSh.copy(), parts).asExpr(at)
    lhs = Unary(op=b'*', of=Name(b'e_').asExpr(at.atNamed(b'e_'))).asExpr(at)
    body = Body()
    push_vec_(Field_(body, 'steps'), Assign(op=b'=', to=lhs.copy(), value=whole.copy()).asStep(at, at))
    types = None
    said = Said(inline=True)
    return Function(types=types, head=Head(params=params.v, throws_=False, result=None), body=body, foreign=False, said=said.copy())


def pathStem(path):
    base = pathBase(path)
    ext = pathExt(base)
    return bytes(base[:len(base) - len(ext)])


def pathBase(path):
    s = path
    if len(s) == 0:
        return b'.'
    while len(s) > 1 and s[len(s) - 1] == 47:
        s = s[:len(s) - 1]
    if len(s) == 1 and s[0] == 47:
        return b'/'
    slash = len(s)
    for i in range(len(s)):
        if s[i] == 47:
            slash = i
    if slash == len(s):
        return bytes(s)
    return bytes(s[slash + 1:])


def pathExt(path):
    base = pathBase(path)
    if same(base, b'.') or same(base, b'..') or same(base, b'/'):
        return b''
    dot = len(base)
    for i in range(len(base)):
        if base[i] == 46:
            dot = i
    if dot == 0 or dot == len(base):
        return b''
    return bytes(base[dot:])


def words_2(of, all_):
    for line in all_:
        for word in split(line, 32):
            put_map_(of, bytes(word), True)


def after(s, start):
    if not s.startswith(start):
        return None
    return s[len(start):]


def noWayIn(name):
    return placeOf(name, 1).error(b'no way in: a program has an @entry fn(args: []Str) -> i32')


def hasTail(all_):
    for i in range(len(all_)):
        is_ = all_[i].is_
        if not same_2(is_.get('doTail'), None):
            return True
        if (s := is_.get('doIf')) is not None:
            if s.test.hasTailVal() or hasTail(vec_all_(Field_(s, 'then'))) or hasTail(vec_all_(Field_(s, 'other'))):
                return True
        elif (s := is_.get('doEach')) is not None:
            if s.of.hasTailVal() or hasTail(vec_all_(Field_(s, 'body'))):
                return True
        elif (s := is_.get('doLoop')) is not None:
            if (v := s.test) is not None:
                if v.hasTailVal():
                    return True
            if hasTail(vec_all_(Field_(s, 'body'))):
                return True
        elif (s := is_.get('doStep')) is not None:
            if hasTail(vec_all_(Field_(s, 'body'))) or hasTail(vec_all_(Field_(s, 'steps'))):
                return True
        elif (s := is_.get('doBlock')) is not None:
            if hasTail(vec_all_(Field_(s, 'body'))):
                return True
        elif (s := is_.get('doBreak')) is not None:
            if (v := s.value) is not None:
                if v.hasTailVal():
                    return True
        elif (s := is_.get('doYield')) is not None:
            if s.value.hasTailVal():
                return True
        elif (s := is_.get('doReturn')) is not None:
            if (v := s.value) is not None:
                if v.hasTailVal():
                    return True
        elif (s := is_.get('doThrow')) is not None:
            if s.value.hasTailVal():
                return True
        elif (s := is_.get('doLocal')) is not None:
            if (v := s.value) is not None:
                if v.hasTailVal():
                    return True
        elif (s := is_.get('doNames')) is not None:
            if s.value.hasTailVal():
                return True
        elif (s := is_.get('doAssign')) is not None:
            if s.to.hasTailVal() or s.value.hasTailVal():
                return True
        elif (s := is_.get('doChange')) is not None:
            if s.to.hasTailVal() or s.value.hasTailVal():
                return True
        elif (s := is_.get('doSay')) is not None:
            if s.value.hasTailVal():
                return True
        elif (s := is_.get('doOtherwise')) is not None:
            if s.value.hasTailVal() or hasTail(vec_all_(Field_(s, 'body'))):
                return True
            if (then := None if s.then is None else s.then.copy()) is not None:
                if hasTail([then.copy()]):
                    return True
    return False


def inlineHasTail(e):
    cur = e
    while True:
        if (of := cur) is None:
            return False
        if hasTail(vec_all_(Field_(of.s, 'body'))):
            return True
        cur = of.around


def inGo(s):
    def _fn_413(o):
        _u_414 = o.outChar(34)
        for x in s:
            if x == 34 or x == 92:
                _u_415 = o.outChar(92).outChar(x)
            elif x >= 32 and x < 127:
                _u_416 = o.outChar(x)
            else:
                _u_417 = o.out(b'\\x').outHex_2(x, 2)
        _u_418 = o.outChar(34)
    return fmtStr(_fn_413)


def fmtAsU64_2(v):
    return v


def within(s):
    first = indexAt(s, 0).v
    if first == 40 or isWord(first):
        return s
    return filled_5(b'(%)', [s])


def listed(all_):
    return join(b', ', all_)


def join(sep, items):
    b = Box_(None)
    for i in range(len(items)):
        if i != 0:
            extend_buf_(b, sep)
        extend_buf_(b, items[i])
    return bytes(buf_all_(b))


def scanYieldActs(all_, sc):
    for a in all_:
        is_ = a.is_
        if (y := is_.get('doYield')) is not None:
            sc.yields += 1
            y.value.scanYieldVal(sc)
        elif (r := is_.get('doReturn')) is not None:
            sc.hasRet = True
            if (v := r.value) is not None:
                v.scanYieldVal(sc)
        elif not same_2(is_.get('doTail'), None):
            sc.ok = False
        elif (l := is_.get('doLocal')) is not None:
            push_vec_(Field_(sc, 'locals_'), l.named)
            if (v := l.value) is not None:
                v.scanYieldVal(sc)
        elif (n := is_.get('doNames')) is not None:
            extend_vec_(Field_(sc, 'locals_'), vec_all_(Field_(n, 'named')))
            n.value.scanYieldVal(sc)
        elif (as_ := is_.get('doAssign')) is not None:
            as_.to.scanYieldVal(sc)
            as_.value.scanYieldVal(sc)
        elif (ch := is_.get('doChange')) is not None:
            ch.to.scanYieldVal(sc)
            ch.value.scanYieldVal(sc)
        elif (e := is_.get('doSay')) is not None:
            e.value.scanYieldVal(sc)
        elif (fi := is_.get('doIf')) is not None:
            if (nm := fi.named) is not None:
                push_vec_(Field_(sc, 'locals_'), nm)
            fi.test.scanYieldVal(sc)
            scanYieldActs(vec_all_(Field_(fi, 'then')), sc)
            scanYieldActs(vec_all_(Field_(fi, 'other')), sc)
        elif (ea := is_.get('doEach')) is not None:
            extend_vec_(Field_(sc, 'locals_'), vec_all_(Field_(ea, 'named')))
            if (er := ea.err) is not None:
                push_vec_(Field_(sc, 'locals_'), er)
            ea.of.scanYieldVal(sc)
            scanYieldActs(vec_all_(Field_(ea, 'body')), sc)
        elif (lp := is_.get('doLoop')) is not None:
            if (t := lp.test) is not None:
                t.scanYieldVal(sc)
            scanYieldActs(vec_all_(Field_(lp, 'body')), sc)
        elif (st := is_.get('doStep')) is not None:
            scanYieldActs(vec_all_(Field_(st, 'body')), sc)
            scanYieldActs(vec_all_(Field_(st, 'steps')), sc)
        elif (bl := is_.get('doBlock')) is not None:
            scanYieldActs(vec_all_(Field_(bl, 'body')), sc)
        elif (df := is_.get('doDefer')) is not None:
            scanYieldActs(vec_all_(Field_(df, 'body')), sc)
        elif (br := is_.get('doBreak')) is not None:
            if (v := br.value) is not None:
                v.scanYieldVal(sc)
        elif (ow := is_.get('doOtherwise')) is not None:
            ow.value.scanYieldVal(sc)
            scanYieldActs(vec_all_(Field_(ow, 'body')), sc)
            if (then := None if ow.then is None else ow.then.copy()) is not None:
                scanYieldActs([then.copy()], sc)


def isThrowsPair(all_, i):
    if i + 1 >= len(all_):
        return False
    if (loc := all_[i].is_.get('doLocal')) is None:
        return False
    if (v := loc.value) is None:
        return False
    if v.is_.tag != 'vCaught':
        return False
    if (other := all_[i + 1].is_.get('doOtherwise')) is None:
        return False
    return other.cold


def errorBind(body, asked):
    if len(body) == 0:
        return None
    if (loc := body[0].is_.get('doLocal')) is None:
        return None
    if (v := loc.value) is None:
        return None
    if (cal := v.is_.get('vCall')) is None:
        return None
    if cal.fn_.name != b'error' or not len_vec_(Field_(v, 'of')) == 1:
        return None
    arg = Field_(v, 'of').v[0]
    while arg.is_.tag == 'vWiden' or arg.is_.tag == 'vAs' or arg.is_.tag == 'vAddress':
        arg = Field_(arg, 'of').v[0]
    if (x := arg.is_.get('vLocal')) is not None:
        if x is asked:
            return loc.named
    return None


def inPython(s):
    quote = 34 if 39 in s and 34 not in s else 39
    def _fn_419(o):
        _u_420 = o.outChar(98).outChar(quote)
        for x in s:
            if x == quote or x == 92:
                _u_421 = o.outChar(92).outChar(x)
            elif x == 10:
                _u_422 = o.out(b'\\n')
            elif x == 13:
                _u_423 = o.out(b'\\r')
            elif x == 9:
                _u_424 = o.out(b'\\t')
            elif x >= 32 and x < 127:
                _u_425 = o.outChar(x)
            else:
                _u_426 = o.out(b'\\x').outHex_2(x, 2)
        _u_427 = o.outChar(quote)
    return fmtStr(_fn_419)


def put(all_, name):
    for x in (all_.v or ()):
        if x == name:
            return
    push_vec_(all_, name)


def binPrec(op):
    if op == b'*' or op == b'/' or op == b'%':
        return 80
    if op == b'+' or op == b'-':
        return 70
    if op == b'<<' or op == b'>>':
        return 60
    if op == b'&':
        return 55
    if op == b'^':
        return 50
    if op == b'|':
        return 45
    return 40


def isPlainBlock(steps, label):
    if len(steps) == 0:
        return False
    for i in range(len(steps) - 1):
        if steps[i].hasBreakTo(label):
            return False
    last = steps[len(steps) - 1].is_
    if (b := last.get('doBreak')) is not None:
        return b.label is label
    if (s := last.get('doIf')) is not None:
        if len_vec_(Field_(s, 'other')) == 0:
            return False
        return isPlainBlock(vec_all_(Field_(s, 'then')), label) and isPlainBlock(vec_all_(Field_(s, 'other')), label)
    return False


def anyBreakTo(all_, label):
    for i in range(len(all_)):
        if all_[i].hasBreakTo(label):
            return True
    return False


def areIdle(vs):
    def _fn_428():
        for v in vs:
            yield v.isIdle()
    return all_(Iter_(_fn_428))


def all_(items):
    for x in items:
        if not x:
            return False
    return True


def at(v, i):
    return Item_(v.v, i)


def asBuffered(w):
    return BufferedWriter.make(w)


def asBuffered_2(w):
    return None


def asBuffered_3(w):
    return BufferedWriter.make_2(w)


def bufferedTarget(target):
    return Writer.make_3(target).bufferedFor()


def bufferedTarget_2(target):
    return BufferedWriter.make(target)


def same_1(a, _u_429):
    if (_u_430 := a) is not None:
        return False
    return True


def same_2(a, _u_431):
    if (_u_432 := None if a is None else a.copy()) is not None:
        return False
    return True


def orElse(x, fallback):
    _got_433 = x
    if _got_433 is None:
        return fallback
    return _got_433


def orElse_2(x, fallback):
    _got_434 = None if x is None else x.copy()
    if _got_434 is None:
        return fallback.copy()
    return _got_434


def sort(s, less):
    n = len(s)
    if n <= 16:
        for i in range(1, n):
            j = i
            while j != 0 and less(s[j].copy(), s[j - 1].copy()):
                swap_(s[j - 1], s[j])
                j -= 1
        return
    start = n // 2
    while start != 0:
        start -= 1
        siftDown(s, start, n, less)
    end = n
    while end > 1:
        end -= 1
        swap_(s[0], s[end])
        siftDown(s, 0, end, less)


def siftDown(s, start, end, less):
    root = start
    while True:
        child = root * 2 + 1
        if child >= end:
            return
        if child + 1 < end and less(s[child].copy(), s[child + 1].copy()):
            child += 1
        if not less(s[root].copy(), s[child].copy()):
            return
        swap_(s[root], s[child])
        root = child


def num_1(n):
    return Num(False, n)


def num_2(n):
    return Num(False, n)


def num_3(n):
    return Num(False, n)


def num_4(n):
    return Num(False, n)


def does(o, s):
    if (x := s.is_.get('doIf')) is not None:
        o.does_DoIf(x)
    elif (x := s.is_.get('doEach')) is not None:
        o.does_DoEach(x)
    elif (x := s.is_.get('doLoop')) is not None:
        o.does_DoLoop(x)
    elif (x := s.is_.get('doStep')) is not None:
        o.does_DoStep(x)
    elif (x := s.is_.get('doBlock')) is not None:
        o.does_DoBlock(x)
    elif (x := s.is_.get('doDefer')) is not None:
        o.does_DoDefer(x)
    elif (x := s.is_.get('doBreak')) is not None:
        o.does_DoBreak(x)
    elif (x := s.is_.get('doYield')) is not None:
        o.does_DoYield(x)
    elif (x := s.is_.get('doReturn')) is not None:
        o.does_DoReturn(x)
    elif (x := s.is_.get('doTail')) is not None:
        o.does_DoTail(x)
    elif (x := s.is_.get('doThrow')) is not None:
        o.does_DoThrow(x)
    elif (x := s.is_.get('doLocal')) is not None:
        o.does_DoLocal(x)
    elif (x := s.is_.get('doNames')) is not None:
        o.does_DoNames(x)
    elif (x := s.is_.get('doAssign')) is not None:
        o.does_DoAssign(x)
    elif (x := s.is_.get('doChange')) is not None:
        o.does_DoChange(x)
    elif (x := s.is_.get('doSay')) is not None:
        o.does_DoSay(x)
    elif (x := s.is_.get('doOtherwise')) is not None:
        o.does_DoOtherwise(x)
    else:
        fatal(b'sk: an Act of none')


def written(o, x, v):
    if x.tag == 'vConst':
        return o.onConst(v)
    if x.tag == 'vUnit':
        return o.onUnit(v)
    if x.tag == 'vNull':
        return o.onNull(v)
    if (y := x.get('vText')) is not None:
        return o.onText(y, v)
    if (y := x.get('vEmbed')) is not None:
        return o.onEmbed(y, v)
    if (y := x.get('vFunction')) is not None:
        return o.onFunction(y, v)
    if (y := x.get('vOfC')) is not None:
        return o.onOfC(y, v)
    if (y := x.get('vPlaceOfC')) is not None:
        return o.onPlaceOfC(y, v)
    if (y := x.get('vSize')) is not None:
        return o.onSize(y, v)
    if (y := x.get('vLocal')) is not None:
        return o.onLocal(y, v)
    if (y := x.get('vGlobal')) is not None:
        return o.onGlobal(y, v)
    if (y := x.get('vNamed')) is not None:
        return o.onNamed(y, v)
    if (y := x.get('vMade')) is not None:
        return o.onMade(y, v)
    if (y := x.get('vUntyped')) is not None:
        return o.onUntyped(y, v)
    if (y := x.get('vLambda')) is not None:
        return o.onLambda(y, v)
    if (y := x.get('vLater')) is not None:
        return o.onLater(y, v)
    if x.tag == 'vRaise':
        return o.onRaise(v)
    if x.tag == 'vCaught':
        return o.onCaught(v)
    if x.tag == 'vAs':
        return o.onAs(v)
    if x.tag == 'vWiden':
        return o.onWiden(v)
    if x.tag == 'vWrap':
        return o.onWrap(v)
    if x.tag == 'vTo':
        return o.onTo(v)
    if x.tag == 'vCast':
        return o.onCast(v)
    if x.tag == 'vTruth':
        return o.onTruth(v)
    if x.tag == 'vNot':
        return o.onNot(v)
    if (y := x.get('vLogic')) is not None:
        return o.onLogic(y, v)
    if (y := x.get('vCompare')) is not None:
        return o.onCompare(y, v)
    if (y := x.get('vBinary')) is not None:
        return o.onBinary(y, v)
    if x.tag == 'vFlip':
        return o.onFlip(v)
    if (y := x.get('vField')) is not None:
        return o.onField(y, v)
    if (y := x.get('vVariant')) is not None:
        return o.onVariant(y, v)
    if (y := x.get('vBits')) is not None:
        return o.onBits(y, v)
    if x.tag == 'vIndex':
        return o.onIndex(v)
    if x.tag == 'vDeref':
        return o.onDeref(v)
    if x.tag == 'vAddress':
        return o.onAddress(v)
    if x.tag == 'vItems':
        return o.onItems(v)
    if x.tag == 'vSlice':
        return o.onSlice(v)
    if x.tag == 'vListed':
        return o.onListed(v)
    if x.tag == 'vList':
        return o.onList(v)
    if x.tag == 'vTuple':
        return o.onTuple(v)
    if (y := x.get('vWhole')) is not None:
        return o.onWhole(y, v)
    if (y := x.get('vNew')) is not None:
        return o.onNew(y, v)
    if x.tag == 'vMake':
        return o.onMake(v)
    if (y := x.get('vConstruct')) is not None:
        return o.onConstruct(y, v)
    if (y := x.get('vNewConstruct')) is not None:
        return o.onNewConstruct(y, v)
    if (y := x.get('vCall')) is not None:
        return o.onCall(y, v)
    if (y := x.get('vCallOfC')) is not None:
        return o.onCallOfC(y, v)
    if (y := x.get('vThrough')) is not None:
        return o.onThrough(y, v)
    if (y := x.get('vBlock')) is not None:
        return o.onBlock(y, v)
    if (y := x.get('vGot')) is not None:
        return o.onGot(y, v)
    fatal(b'sk: a Kind of none')


def box(o, s):
    if (x := s.is_.get('doIf')) is not None:
        o.box_2(x)
    elif (x := s.is_.get('doEach')) is not None:
        o.box_4(x)
    elif (x := s.is_.get('doLoop')) is not None:
        o.box_5(x)
    elif (x := s.is_.get('doStep')) is not None:
        o.box_7(x)
    elif (x := s.is_.get('doBlock')) is not None:
        o.box_8(x)
    elif (x := s.is_.get('doDefer')) is not None:
        o.box_9(x)
    elif (x := s.is_.get('doBreak')) is not None:
        o.box_10(x)
    elif (x := s.is_.get('doYield')) is not None:
        o.box_11(x)
    elif (x := s.is_.get('doReturn')) is not None:
        o.box_12(x)
    elif (x := s.is_.get('doTail')) is not None:
        o.box_13(x)
    elif (x := s.is_.get('doThrow')) is not None:
        o.box_14(x)
    elif (x := s.is_.get('doLocal')) is not None:
        o.box_15(x)
    elif (x := s.is_.get('doNames')) is not None:
        o.box_16(x)
    elif (x := s.is_.get('doAssign')) is not None:
        o.box_17(x)
    elif (x := s.is_.get('doChange')) is not None:
        o.box_18(x)
    elif (x := s.is_.get('doSay')) is not None:
        o.box_19(x)
    elif (x := s.is_.get('doOtherwise')) is not None:
        o.box_20(x)
    else:
        fatal(b'sk: an Act of none')


G.WASI_INIT = False
G.WASI_CWD_FD = -1
G.WASI_ROOT_FD = -1
G.WASI_CWD = b''
G.c2097__tbl_ = Reader_VTable(read=Reader_Obj.unnamed)
G.c2139__tbl_ = BufferedWriter_VTable(e0_=Writer_VTable(write=Writer_Obj.unnamed_3, asBuffered=Writer_Obj.unnamed_4), next_=BufferedWriter_Obj.unnamed, commit=BufferedWriter_Obj.unnamed_2, flush=BufferedWriter_Obj.unnamed_3)
G.c2114__tbl_ = Writer_VTable(write=Writer_Obj.unnamed, asBuffered=Writer_Obj.unnamed_2)
G.AR_MAGIC = b'SKAR'
G.c2101__tbl_ = Writer_VTable(write=Writer_Obj.unnamed_5, asBuffered=Writer_Obj.unnamed_6)
G.c2109__tbl_ = BufferedWriter_VTable(e0_=Writer_VTable(write=Writer_Obj.unnamed_7, asBuffered=Writer_Obj.unnamed_8), next_=BufferedWriter_Obj.unnamed_4, commit=BufferedWriter_Obj.unnamed_5, flush=BufferedWriter_Obj.unnamed_6)
G.KINDS = b'||bool|Unit|||||||||a number|null|a list|||Never|pending'
G.BASICS = None
G.FORMED = None
G.INTS = None
G.PLAIN = None
G.C_GROUP_NAMES = b'functions consts values vars types structs opaque absent'
G.KNOWN = None
G.FLAGS_UP = None
G.BUILDING = b'// sk:build'
G.TOKEN_MARKS = b'<<= >>= -> <= >= == != << += -= *= /= %= &= |= ^='
G.HEADERS = b'if when for while loop step block defer unsafe throw break'
G.BODY_HEADERS = b'if when for while loop step block defer unsafe'
G.ASSIGNS = b'= += -= *= /= %= <<= >>= &= |= ^='
G.FLAGS_ASKED = None
G.ESCAPES = b'a\x07b\x08f\x0cn\nr\rt\tv\x0b\\\\\'\'""'
G.WASI_NAMES = b'{\n"consts": {\n"EACCES": ["i32", 2],\n"EAGAIN": ["i32", 6],\n"EBADF": ["i32", 8],\n"EEXIST": ["i32", 20],\n"EFAULT": ["i32", 21],\n"EINTR": ["i32", 27],\n"EINVAL": ["i32", 28],\n"EIO": ["i32", 29],\n"EISDIR": ["i32", 31],\n"ENAMETOOLONG": ["i32", 37],\n"ENOENT": ["i32", 44],\n"ENOMEM": ["i32", 48],\n"ENOTDIR": ["i32", 54],\n"EPERM": ["i32", 63],\n"ERANGE": ["i32", 68],\n"O_APPEND": ["i32", 1024],\n"O_CLOEXEC": ["i32", 524288],\n"O_CREAT": ["i32", 64],\n"O_RDONLY": ["i32", 0],\n"O_RDWR": ["i32", 2],\n"O_TRUNC": ["i32", 512],\n"O_WRONLY": ["i32", 1],\n"STDERR_FILENO": ["i32", 2],\n"STDIN_FILENO": ["i32", 0],\n"STDOUT_FILENO": ["i32", 1],\n"WASI_CLOCK_MONOTONIC": ["u32", 1],\n"WASI_CLOCK_REALTIME": ["u32", 0],\n"WASI_FD_APPEND": ["u32", 1],\n"WASI_LOOKUP_SYMLINK_FOLLOW": ["u32", 1],\n"WASI_O_CREAT": ["u32", 1],\n"WASI_O_DIRECTORY": ["u32", 2],\n"WASI_O_EXCL": ["u32", 4],\n"WASI_O_TRUNC": ["u32", 8]\n},\n"values": {\n\n},\n"functions": {\n"args_get": {"params": [["argv", ["*mut", "u32"]], ["argv_buf", ["*mut", "u8"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"args_sizes_get": {"params": [["argc", ["*mut", "u32"]], ["argv_buf_size", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"clock_time_get": {"params": [["id", "u32"], ["precision", "u64"], ["time", ["*mut", "u64"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"environ_get": {"params": [["environ", ["*mut", "u32"]], ["environ_buf", ["*mut", "u8"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"environ_sizes_get": {"params": [["count", ["*mut", "u32"]], ["buf_size", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_close": {"params": [["fd", "i32"]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_prestat_dir_name": {"params": [["fd", "i32"], ["path", ["*mut", "u8"]], ["path_len", "u32"]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_prestat_get": {"params": [["fd", "i32"], ["buf", ["*mut", ["struct", "wasi_prestat"]]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_read": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_iovec"]]], ["iovs_len", "u32"], ["nread", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_write": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_ciovec"]]], ["iovs_len", "u32"], ["nwritten", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"gc_collect": {"params": [["full", "u32"]], "result": "void", "module": "shiton_gc", "collects": true},\n"gc_manual": {"params": [["on", "u32"]], "result": "void", "module": "shiton_gc"},\n"gc_new": {"params": [["size", "u32"], ["map", ["*", "u8"]]], "result": ["*mut", "u8"], "module": "shiton_gc", "collects": true},\n"gc_room": {"params": [["heap", ["*mut", "u8"]], ["size", "u32"]], "result": "void", "module": "shiton_gc"},\n"path_open": {"params": [["dirfd", "i32"], ["dirflags", "u32"], ["path", ["*", "u8"]], ["path_len", "u32"], ["oflags", "u32"], ["fs_rights_base", "u64"], ["fs_rights_inheriting", "u64"], ["fdflags", "u32"], ["opened_fd", ["*mut", "i32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"proc_exit": {"params": [["rval", "i32"]], "result": "void", "never": true, "module": "wasi_snapshot_preview1"}\n},\n"vars": {\n\n},\n"structs": {\n"wasi_ciovec": {"size": 8, "align": 4, "fields": [["buf", ["*", "u8"], 0], ["buf_len", "u32", 4]]},\n"wasi_iovec": {"size": 8, "align": 4, "fields": [["buf", ["*mut", "u8"], 0], ["buf_len", "u32", 4]]},\n"wasi_prestat": {"size": 8, "align": 4, "fields": [["tag", "u8", 0], ["name_len", "u32", 4]]}\n},\n"opaque": [\n\n],\n"types": {\n\n},\n"absent": {\n\n}\n}\n'
G.SPAN_NAME = b''
G.MUT_SPAN_NAME = b''
G.c2124__tbl_ = JsonSink_VTable(onNull=JsonSink_Obj.unnamed, onBool=JsonSink_Obj.unnamed_2, onNumber=JsonSink_Obj.unnamed_3, onString=JsonSink_Obj.unnamed_4, onKey=JsonSink_Obj.unnamed_5, onArrayBegin=JsonSink_Obj.unnamed_6, onArrayEnd=JsonSink_Obj.unnamed_7, onObjectBegin=JsonSink_Obj.unnamed_8, onObjectEnd=JsonSink_Obj.unnamed_9)
G.NEXT_VAR_ID = 0
G.NEXT_LABEL_ID = 0
G.NEXT_GOT_ID = 0
G.GO_WORDS = [b'break case chan const continue default defer else for func go ', b'goto if import interface map package range return select ', b'struct switch type var any bool string true false nil iota len ', b'cap append copy make new min max clear close complex delete ', b'imag panic print println real recover int uint int8 int16 ', b'int32 int64 uint8 uint16 uint32 uint64 uintptr float32 float64 ', b'error byte rune comparable fallthrough debug fmt os syscall ', b'time unsafe main init']
G.GO_RUNTIME = b'//go:build go1.23\n\n// What a program of Shiton stands on, as Go: it is the first part of each file\n// bin/shiton/go.sk writes. What ends in __ or has c__ before it is ours: no name\n// of a program is so.\n//\n// A *T is a pointer of Go\'s, nil where a ?*T is none; what else may be none is\n// a maybe__. A []T is a slice, and so is a Vec, whose room is all its own. An\n// error is a panic, for the first who has an else.\npackage main\n\nimport (\n\t"bytes"\n\t"errors"\n\t"fmt"\n\t"os"\n\t"os/exec"\n\t"path/filepath"\n\t"runtime/debug"\n\t"syscall"\n\t"time"\n\t"unsafe"\n)\n\ntype signed__ interface {\n\t~int8 | ~int16 | ~int32 | ~int64\n}\n\ntype unsigned__ interface {\n\t~uint8 | ~uint16 | ~uint32 | ~uint64\n}\n\ntype int__ interface{ signed__ | unsigned__ }\n\ntype maybe__[T any] struct {\n\tv  T\n\tok bool\n}\n\nfunc some__[T any](x T) maybe__[T] { return maybe__[T]{x, true} }\n\n// ---- the end of a program ---------------------------------------------------\n\n// Of what the language does not let be, as a wasm has it: status 134 is an\n// abort\'s.\nfunc stop__(text string) {\n\tos.Stderr.WriteString("sk: " + text + "\\n")\n\tos.Exit(134)\n}\n\nfunc over__() { stop__("a number does not fit") }\n\nfunc outside__(at, count int) { stop__(fmt.Sprintf("%d of %d", at, count)) }\n\n// ---- numbers ----------------------------------------------------------------\n\nfunc cmp__[T int__](a, b T) int32 {\n\tif a < b {\n\t\treturn -1\n\t}\n\tif a > b {\n\t\treturn 1\n\t}\n\treturn 0\n}\n\nfunc add__[T signed__](a, b T) T {\n\tc := a + b\n\tif (c < a) != (b < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc addU__[T unsigned__](a, b T) T {\n\tc := a + b\n\tif c < a {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc sub__[T signed__](a, b T) T {\n\tc := a - b\n\tif (c > a) != (b < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc subU__[T unsigned__](a, b T) T {\n\tif b > a {\n\t\tover__()\n\t}\n\treturn a - b\n}\n\nfunc mul__[T signed__](a, b T) T {\n\tc := a * b\n\tif b != 0 && (c/b != a || b == -1 && a < 0 && c < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc mulU__[T unsigned__](a, b T) T {\n\tc := a * b\n\tif b != 0 && c/b != a {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc quotient__[T signed__](a, b T) T {\n\tif b == 0 {\n\t\tstop__("a division by 0")\n\t}\n\tif b == -1 && a < 0 && -a < 0 {\n\t\tover__()\n\t}\n\treturn a / b\n}\n\nfunc quotientU__[T unsigned__](a, b T) T {\n\tif b == 0 {\n\t\tstop__("a division by 0")\n\t}\n\treturn a / b\n}\n\nfunc rest__[T signed__](a, b T) T { return a - quotient__(a, b)*b }\n\nfunc restU__[T unsigned__](a, b T) T { return a - quotientU__(a, b)*b }\n\nfunc by__[T int__](x T, width uint64) uint64 {\n\tif x < 0 || uint64(x) >= width {\n\t\tstop__("a shift by more than there is")\n\t}\n\treturn uint64(x)\n}\n\nfunc to__[T, S int__](x S) T {\n\ty := T(x)\n\tif S(y) != x || (y < 0) != (x < 0) {\n\t\tover__()\n\t}\n\treturn y\n}\n\nfunc bit__[T int__](x bool) T {\n\tif x {\n\t\treturn 1\n\t}\n\treturn 0\n}\n\nfunc and__(a, b bool) bool { return a && b }\nfunc or__(a, b bool) bool  { return a || b }\n\n// ---- places -----------------------------------------------------------------\n\nfunc in__(at, count uint32) uint32 {\n\tif at >= count {\n\t\toutside__(int(at), int(count))\n\t}\n\treturn at\n}\n\nfunc at__[T any](s []T, at uint32) *T {\n\tif uint64(at) >= uint64(len(s)) {\n\t\toutside__(int(at), len(s))\n\t}\n\treturn &s[at]\n}\n\n// Where the first is, or would be: of none of what there is room for, too.\nfunc items__[T any](s []T) *T { return unsafe.SliceData(s) }\n\nfunc part__[T any](s []T, off, count uint32) []T {\n\tif uint64(off) > uint64(len(s)) || uint64(count) > uint64(len(s))-uint64(off) {\n\t\toutside__(int(uint64(off)+uint64(count)), len(s))\n\t}\n\treturn s[off : off+count]\n}\n\nfunc pushBack__[T any](v *[]T, item T) struct{} {\n\t*v = append(*v, item)\n\treturn struct{}{}\n}\n\nfunc append__[T any](v *[]T, items []T) struct{} {\n\t*v = append(*v, items...)\n\treturn struct{}{}\n}\n\nfunc popNil__[T any](v *[]T) T {\n\tvar zero T\n\ts := *v\n\tn := len(s)\n\tif n == 0 {\n\t\treturn zero\n\t}\n\tx := s[n-1]\n\ts[n-1] = zero\n\t*v = s[:n-1]\n\treturn x\n}\n\nfunc popMaybe__[T any](v *[]T) maybe__[T] {\n\ts := *v\n\tn := len(s)\n\tif n == 0 {\n\t\treturn maybe__[T]{}\n\t}\n\tvar zero T\n\tx := s[n-1]\n\ts[n-1] = zero\n\t*v = s[:n-1]\n\treturn some__(x)\n}\n\nfunc cut__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tif uint64(count) > uint64(len(s)) {\n\t\toutside__(int(count), len(s))\n\t}\n\tclear(s[count:])\n\t*v = s[:count]\n\treturn struct{}{}\n}\n\nfunc clear__[T any](v *[]T) struct{} {\n\tclear(*v)\n\t*v = nil\n\treturn struct{}{}\n}\n\nfunc hasMap__[K comparable, V any](m *map[K]V, k K) bool {\n\t_, ok := (*m)[k]\n\treturn ok\n}\n\nfunc hasMapBytes__[V any](m *map[string]V, k []byte) bool {\n\t_, ok := (*m)[string(k)]\n\treturn ok\n}\n\nfunc getMapNil__[K comparable, V any](m *map[K]V, k K) V {\n\treturn (*m)[k]\n}\n\nfunc getMapBytesNil__[V any](m *map[string]V, k []byte) V {\n\treturn (*m)[string(k)]\n}\n\nfunc getMapMaybe__[K comparable, V any](m *map[K]V, k K) maybe__[V] {\n\tv, ok := (*m)[k]\n\tif !ok {\n\t\treturn maybe__[V]{}\n\t}\n\treturn some__(v)\n}\n\nfunc getMapBytesMaybe__[V any](m *map[string]V, k []byte) maybe__[V] {\n\tv, ok := (*m)[string(k)]\n\tif !ok {\n\t\treturn maybe__[V]{}\n\t}\n\treturn some__(v)\n}\n\nfunc putMap__[K comparable, V any](m *map[K]V, k K, v V) struct{} {\n\tif *m == nil {\n\t\t*m = make(map[K]V)\n\t}\n\t(*m)[k] = v\n\treturn struct{}{}\n}\n\nfunc removeMap__[K comparable, V any](m *map[K]V, k K) bool {\n\tif *m == nil {\n\t\treturn false\n\t}\n\t_, ok := (*m)[k]\n\tif ok {\n\t\tdelete(*m, k)\n\t}\n\treturn ok\n}\n\nfunc removeMapBytes__[V any](m *map[string]V, k []byte) bool {\n\tif *m == nil {\n\t\treturn false\n\t}\n\t_, ok := (*m)[string(k)]\n\tif ok {\n\t\tdelete(*m, string(k))\n\t}\n\treturn ok\n}\n\nfunc clearMap__[K comparable, V any](m *map[K]V) struct{} {\n\tclear(*m)\n\treturn struct{}{}\n}\n\nfunc added__[T any](v *[]T) *T {\n\tvar zero T\n\t*v = append(*v, zero)\n\treturn &(*v)[len(*v)-1]\n}\n\nfunc addedInit__[T any](v *[]T, init func(*T) struct{}) *T {\n\tvar zero T\n\t*v = append(*v, zero)\n\tp := &(*v)[len(*v)-1]\n\tinit(p)\n\treturn p\n}\n\nfunc resizeVecInit__[T any](v *[]T, count uint32, init func(*T) struct{}) struct{} {\n\told := len(*v)\n\tresizeVec__(v, count)\n\tfor i := old; i < len(*v); i++ {\n\t\tinit(&(*v)[i])\n\t}\n\treturn struct{}{}\n}\n\nfunc copy__[T any](to, of []T) struct{} {\n\tif len(of) > len(to) {\n\t\toutside__(len(of), len(to))\n\t}\n\tcopy(to, of)\n\treturn struct{}{}\n}\n\nfunc resizeVec__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tn := int(count)\n\tif n <= len(s) {\n\t\tclear(s[n:])\n\t\t*v = s[:n]\n\t\treturn struct{}{}\n\t}\n\tif n <= cap(s) {\n\t\told := len(s)\n\t\t*v = s[:n]\n\t\tclear((*v)[old:])\n\t\treturn struct{}{}\n\t}\n\tmore := make([]T, n, max(cap(s)*2, n))\n\tcopy(more, s)\n\t*v = more\n\treturn struct{}{}\n}\n\nfunc bufNext__(v *[]byte, need uint32) []byte {\n\ts := *v\n\tn := len(s)\n\twant := n + int(need)\n\tif want > cap(s) {\n\t\tnc := cap(s) * 2\n\t\tif nc < want {\n\t\t\tnc = want\n\t\t}\n\t\tif nc < 64 {\n\t\t\tnc = 64\n\t\t}\n\t\tmore := make([]byte, n, nc)\n\t\tcopy(more, s)\n\t\t*v = more\n\t\ts = more\n\t}\n\treturn s[n:cap(s)]\n}\n\nfunc bufCommit__(v *[]byte, count uint32) struct{} {\n\ts := *v\n\tif uint64(len(s))+uint64(count) > uint64(cap(s)) {\n\t\toutside__(len(s)+int(count), cap(s))\n\t}\n\t*v = s[:len(s)+int(count)]\n\treturn struct{}{}\n}\n\nfunc swap__[T any](a, b *T) struct{} { *a, *b = *b, *a; return struct{}{} }\n\nfunc bytesOf__(text string) []byte { return unsafe.Slice(unsafe.StringData(text), len(text)) }\n\n// ---- what is made, and what ends --------------------------------------------\n\nfunc made__[T any](construct func(x *T)) T {\n\tvar x T\n\tconstruct(&x)\n\treturn x\n}\n\nfunc madeNew__[T any](construct func(x *T)) *T {\n\tx := new(T)\n\tconstruct(x)\n\treturn x\n}\n\nfunc ptr__[T any](x T) *T { return &x }\n\n// A for of one turn, whose steps are those of a block: whatever leaves it, the\n// end is come to.\nfunc ending__(end func()) func(func() bool) {\n\treturn func(steps func() bool) {\n\t\tdefer end()\n\t\tsteps()\n\t}\n}\n\n// ---- WASI preview1 host runtime ---------------------------------------------\n\ntype c__wasi_ciovec struct {\n\tbuf     *uint8\n\tbuf_len uint32\n}\n\ntype c__wasi_iovec struct {\n\tbuf     *uint8\n\tbuf_len uint32\n}\n\ntype c__wasi_prestat struct {\n\ttag      uint8\n\tname_len uint32\n}\n\nvar startTime__ = time.Now()\n\nfunc wasiErrno__(err error) int32 {\n\tif err == nil {\n\t\treturn 0\n\t}\n\tif errors.Is(err, exec.ErrNotFound) {\n\t\treturn 44\n\t}\n\tvar e syscall.Errno\n\tif errors.As(err, &e) {\n\t\tswitch e {\n\t\tcase syscall.EACCES:\n\t\t\treturn 2\n\t\tcase syscall.EAGAIN:\n\t\t\treturn 6\n\t\tcase syscall.EBADF:\n\t\t\treturn 8\n\t\tcase syscall.EEXIST:\n\t\t\treturn 20\n\t\tcase syscall.EFAULT:\n\t\t\treturn 21\n\t\tcase syscall.EINTR:\n\t\t\treturn 27\n\t\tcase syscall.EINVAL:\n\t\t\treturn 28\n\t\tcase syscall.EIO:\n\t\t\treturn 29\n\t\tcase syscall.EISDIR:\n\t\t\treturn 31\n\t\tcase syscall.ENAMETOOLONG:\n\t\t\treturn 37\n\t\tcase syscall.ENOENT:\n\t\t\treturn 44\n\t\tcase syscall.ENOMEM:\n\t\t\treturn 48\n\t\tcase syscall.ENOTDIR:\n\t\t\treturn 54\n\t\tcase syscall.EPERM:\n\t\t\treturn 63\n\t\tcase syscall.ERANGE:\n\t\t\treturn 68\n\t\t}\n\t}\n\treturn 29\n}\n\nfunc c__proc_exit(status int32) { os.Exit(int(status & 0xff)) }\n\nfunc c__fd_read(fd int32, iovs *c__wasi_iovec, iovs_len uint32, nread *uint32) int32 {\n\tif iovs_len == 0 {\n\t\t*nread = 0\n\t\treturn 0\n\t}\n\tvecs := unsafe.Slice(iovs, iovs_len)\n\tfor _, iov := range vecs {\n\t\tif iov.buf_len == 0 {\n\t\t\tcontinue\n\t\t}\n\t\tbuf := unsafe.Slice(iov.buf, iov.buf_len)\n\t\tfor {\n\t\t\tn, err := syscall.Read(int(fd), buf)\n\t\t\tif err == syscall.EINTR {\n\t\t\t\tcontinue\n\t\t\t}\n\t\t\tif err != nil {\n\t\t\t\treturn wasiErrno__(err)\n\t\t\t}\n\t\t\t*nread = uint32(n)\n\t\t\treturn 0\n\t\t}\n\t}\n\t*nread = 0\n\treturn 0\n}\n\nfunc c__fd_write(fd int32, iovs *c__wasi_ciovec, iovs_len uint32, nwritten *uint32) int32 {\n\tif iovs_len == 0 {\n\t\t*nwritten = 0\n\t\treturn 0\n\t}\n\tvecs := unsafe.Slice(iovs, iovs_len)\n\tfor _, iov := range vecs {\n\t\tif iov.buf_len == 0 {\n\t\t\tcontinue\n\t\t}\n\t\tbuf := unsafe.Slice(iov.buf, iov.buf_len)\n\t\tfor {\n\t\t\tn, err := syscall.Write(int(fd), buf)\n\t\t\tif err == syscall.EINTR {\n\t\t\t\tcontinue\n\t\t\t}\n\t\t\tif err != nil {\n\t\t\t\treturn wasiErrno__(err)\n\t\t\t}\n\t\t\t*nwritten = uint32(n)\n\t\t\treturn 0\n\t\t}\n\t}\n\t*nwritten = 0\n\treturn 0\n}\n\nfunc c__fd_close(fd int32) int32 {\n\treturn wasiErrno__(syscall.Close(int(fd)))\n}\n\nfunc c__fd_prestat_get(fd int32, buf *c__wasi_prestat) int32 {\n\tif fd == 3 || fd == 4 {\n\t\tbuf.tag = 0\n\t\tbuf.name_len = 1\n\t\treturn 0\n\t}\n\treturn 8\n}\n\nfunc c__fd_prestat_dir_name(fd int32, path *uint8, path_len uint32) int32 {\n\tvar ch byte\n\tswitch fd {\n\tcase 3:\n\t\tch = \'.\'\n\tcase 4:\n\t\tch = \'/\'\n\tdefault:\n\t\treturn 8\n\t}\n\tif path_len > 0 {\n\t\tunsafe.Slice(path, path_len)[0] = ch\n\t}\n\treturn 0\n}\n\nfunc c__path_open(dirfd int32, dirflags uint32, path *uint8, path_len uint32, oflags uint32, rightsBase uint64, rightsInh uint64, fdflags uint32, openedFd *int32) int32 {\n\trel := ""\n\tif path_len > 0 {\n\t\trel = string(unsafe.Slice(path, path_len))\n\t}\n\tvar full string\n\tswitch dirfd {\n\tcase 3:\n\t\tfull = rel\n\tcase 4:\n\t\tif rel == "." || rel == "" {\n\t\t\tfull = "/"\n\t\t} else {\n\t\t\tfull = "/" + rel\n\t\t}\n\tdefault:\n\t\treturn 8\n\t}\n\twantRead := rightsBase&0x2 != 0\n\twantWrite := rightsBase&0x40 != 0\n\tflags := syscall.O_CLOEXEC\n\tswitch {\n\tcase wantRead && wantWrite:\n\t\tflags |= syscall.O_RDWR\n\tcase wantWrite:\n\t\tflags |= syscall.O_WRONLY\n\tdefault:\n\t\tflags |= syscall.O_RDONLY\n\t}\n\tif oflags&1 != 0 {\n\t\tflags |= syscall.O_CREAT\n\t}\n\tif oflags&2 != 0 {\n\t\tflags |= syscall.O_DIRECTORY\n\t}\n\tif oflags&4 != 0 {\n\t\tflags |= syscall.O_EXCL\n\t}\n\tif oflags&8 != 0 {\n\t\tflags |= syscall.O_TRUNC\n\t}\n\tif fdflags&1 != 0 {\n\t\tflags |= syscall.O_APPEND\n\t}\n\tfor {\n\t\tfd, err := syscall.Open(full, flags, 0o666)\n\t\tif err == syscall.EINTR {\n\t\t\tcontinue\n\t\t}\n\t\tif err != nil {\n\t\t\treturn wasiErrno__(err)\n\t\t}\n\t\t*openedFd = int32(fd)\n\t\treturn 0\n\t}\n}\n\nfunc c__clock_time_get(id uint32, precision uint64, out *uint64) int32 {\n\tif id == 0 {\n\t\t*out = uint64(time.Now().UnixNano())\n\t} else {\n\t\t*out = uint64(time.Since(startTime__).Nanoseconds())\n\t}\n\treturn 0\n}\n\n// ---- host OS intrinsics -----------------------------------------------------\n\nfunc procRun__(argv []string, stdin []byte, out *string, errOut *string) int32 {\n\tif len(argv) == 0 {\n\t\treturn -28\n\t}\n\tcmd := exec.Command(argv[0], argv[1:]...)\n\tif len(stdin) > 0 {\n\t\tcmd.Stdin = bytes.NewReader(stdin)\n\t}\n\tvar so, se bytes.Buffer\n\tcmd.Stdout = &so\n\tcmd.Stderr = &se\n\terr := cmd.Run()\n\t*out = so.String()\n\t*errOut = se.String()\n\tif err == nil {\n\t\treturn 0\n\t}\n\tvar ee *exec.ExitError\n\tif errors.As(err, &ee) {\n\t\tcode := ee.ExitCode()\n\t\tif code < 0 {\n\t\t\treturn 128\n\t\t}\n\t\treturn int32(code)\n\t}\n\treturn -wasiErrno__(err)\n}\n\nfunc fsAbs__(path string, out *string) int32 {\n\tabs, err := filepath.Abs(path)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tif resolved, err := filepath.EvalSymlinks(abs); err == nil {\n\t\tabs = resolved\n\t}\n\t*out = abs\n\treturn 0\n}\n\nfunc fsIsDir__(path string) bool {\n\tinfo, err := os.Stat(path)\n\treturn err == nil && info.IsDir()\n}\n\nfunc fsMkdirAll__(path string) int32 {\n\tif path == "" {\n\t\treturn 0\n\t}\n\treturn wasiErrno__(os.MkdirAll(path, 0o777))\n}\n\nfunc fsTempDir__(prefix string, out *string) int32 {\n\tdir, err := os.MkdirTemp("", prefix)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tif resolved, err := filepath.EvalSymlinks(dir); err == nil {\n\t\tdir = resolved\n\t}\n\t*out = dir\n\treturn 0\n}\n\nfunc fsRemoveAll__(path string) int32 {\n\treturn wasiErrno__(os.RemoveAll(path))\n}\n\nfunc fsExists__(path string) bool {\n\t_, err := os.Stat(path)\n\treturn err == nil\n}\n\nfunc fsReadDir__(path string, out *[]string) int32 {\n\tentries, err := os.ReadDir(path)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tnames := make([]string, len(entries))\n\tfor i, e := range entries {\n\t\tnames[i] = e.Name()\n\t}\n\t*out = names\n\treturn 0\n}\n\nfunc osGetEnv__(name string, out *string) bool {\n\tv, ok := os.LookupEnv(name)\n\tif ok {\n\t\t*out = v\n\t}\n\treturn ok\n}\n\n// ---- the program ------------------------------------------------------------\n\n// A program is a compiler, mostly, which is done before it has filled the memory:\n// the collector may come later than Go has it, unless GOGC says when.\nfunc run__(main func(args []string) int32) {\n\tif os.Getenv("GOGC") == "" {\n\t\tdebug.SetGCPercent(400)\n\t}\n\tc__proc_exit(main(os.Args))\n}\n'
G.PY_WORDS = [b'ArithmeticError AssertionError AttributeError BaseException', b'BaseExceptionGroup BlockingIOError BrokenPipeError BufferError', b'BytesWarning ChildProcessError ConnectionAbortedError', b'ConnectionError ConnectionRefusedError ConnectionResetError', b'DeprecationWarning EOFError Ellipsis EncodingWarning', b'EnvironmentError Exception ExceptionGroup False FileExistsError', b'FileNotFoundError FloatingPointError FutureWarning GeneratorExit', b'IOError ImportError ImportWarning IndentationError IndexError', b'InterruptedError IsADirectoryError KeyError KeyboardInterrupt', b'LookupError MemoryError ModuleNotFoundError NameError None', b'NotADirectoryError NotImplemented NotImplementedError OSError', b'OverflowError PendingDeprecationWarning PermissionError', b'ProcessLookupError PythonFinalizationError RecursionError', b'ReferenceError ResourceWarning RuntimeError RuntimeWarning', b'StopAsyncIteration StopIteration SyntaxError SyntaxWarning', b'SystemError SystemExit TabError TimeoutError True TypeError', b'UnboundLocalError UnicodeDecodeError UnicodeEncodeError', b'UnicodeError UnicodeTranslateError UnicodeWarning UserWarning', b'ValueError Warning ZeroDivisionError _ _IncompleteInputError', b'__build_class__ __debug__ __doc__ __import__ __loader__ __name__', b'__package__ __spec__ abs aiter all and anext any as ascii assert', b'async await bin bool break breakpoint bytearray bytes callable', b'case chr class classmethod compile complex continue copyright', b'credits def del delattr dict dir divmod elif else enumerate errno eval', b'except exec exit filter finally float for format from frozenset', b'getattr global globals hasattr hash help hex id if import in input', b'int is isinstance issubclass iter lambda len license list locals', b'map match max memoryview min next nonlocal not object oct open or', b'ord os pass pow print property quit raise range repr return', b'reversed round set setattr slice sorted staticmethod str sum super', b'sys threading time try tuple type vars while with yield zip', b'dataclass Thrown_ G Struct_ Union_ Box_ Field_ Item_ Iter_ run_', b'signed_ quot_ rem_ copy_ set_ swap_ swap_box_', b'filled_ len_vec_ vec_all_ buf_all_ bytes_vec_ part_vec_ part_buf_', b'part_bytes_ push_vec_ push_buf_ extend_vec_ extend_buf_ pop_vec_', b'pop_double_ cut_vec_ clear_vec_ resize_buf_ resize_vec_ added_', b'added_box_ added_buf_ only_ only_box_ vec_iter_ has_map_ get_map_', b'get_double_ find_map_ put_map_ remove_map_ clear_map_ map_items_', b'map_iter_ add_set_ set_items_ set_iter_ add_hashset_ remove_hashset_', b'get_bytes_ put_bytes_ wasi_errno_ as_type_']
G.PY_RUNTIME = b'# Runtime for Shiton compiled to Python (bin/shiton/python.sk), aimed at\n# readable, idiomatic bootstrap code.\nfrom dataclasses import dataclass, field as _field, fields as _fields\nimport datetime\nimport errno\nimport json\nimport math\nimport os\nimport shutil\nimport subprocess\nimport sys\nimport tempfile\nimport threading\nimport time\nimport tomllib\n\n\nclass Thrown_(Exception):\n    def __init__(self, why):\n        self.why = why\n\n\ndef ended_(status):\n    sys.stdout.flush()\n    sys.stderr.flush()\n    os._exit(status)\n\n\ndef signed_(x, bits):\n    x &= (1 << bits) - 1\n    return x - (1 << bits) if x >> (bits - 1) else x\n\n\ndef quot_(a, b):\n    return a // b if (a < 0) == (b < 0) else -(-a // b)\n\n\ndef rem_(a, b):\n    return a - quot_(a, b) * b\n\n\ndef cmp_(a, b):\n    return (a > b) - (a < b)\n\n\nclass Box_:\n    __slots__ = ("v",)\n\n    def __init__(self, v):\n        self.v = v\n\n\nclass Field_:\n    __slots__ = ("of", "name")\n\n    def __init__(self, of, name):\n        self.of, self.name = of, name\n\n    @property\n    def v(self):\n        return getattr(self.of, self.name)\n\n    @v.setter\n    def v(self, value):\n        setattr(self.of, self.name, value)\n\n    def __eq__(self, other):\n        return isinstance(other, Field_) and self.of is other.of and self.name == other.name\n\n\nclass Item_:\n    __slots__ = ("of", "at")\n\n    def __init__(self, of, at):\n        self.of, self.at = of, at\n\n    @property\n    def v(self):\n        return self.of[self.at]\n\n    @v.setter\n    def v(self, value):\n        self.of[self.at] = value\n\n    def __eq__(self, other):\n        return isinstance(other, Item_) and self.of is other.of and self.at == other.at\n\n    def __getitem__(self, s):\n        if isinstance(s, slice):\n            stop = None if s.stop is None else self.at + s.stop\n            return self.of[self.at + (s.start or 0):stop:s.step]\n        return self.of[self.at + s]\n\n\nclass Struct_:\n    _vals = {}\n    _names = None\n\n    def __init_subclass__(cls):\n        super().__init_subclass__()\n        cls._names = None\n\n    @classmethod\n    def _field_names(cls):\n        if cls._names is None:\n            cls._names = tuple(f.name for f in _fields(cls))\n        return cls._names\n\n    def copy(self):\n        out = self.__class__.__new__(self.__class__)\n        vals = self._vals\n        for name in self._field_names():\n            v = getattr(self, name)\n            setattr(out, name, copy_(v, vals[name]) if name in vals else v)\n        return out\n\n    def set(self, other):\n        vals = self._vals\n        for name in self._field_names():\n            v = getattr(other, name)\n            if name in vals:\n                cur = getattr(self, name)\n                if cur is None or v is None or isinstance(cur, tuple) or isinstance(v, tuple):\n                    setattr(self, name, copy_(v, vals[name]))\n                else:\n                    set_(cur, v, vals[name])\n            else:\n                setattr(self, name, v)\n\n    def swap(self, other):\n        if self is other:\n            return\n        vals = self._vals\n        for name in self._field_names():\n            a, b = getattr(self, name), getattr(other, name)\n            if name in vals and not (a is None or b is None or isinstance(a, tuple) or isinstance(b, tuple)):\n                swap_(a, b, vals[name])\n            else:\n                setattr(self, name, b)\n                setattr(other, name, a)\n\n\n_UNSET = object()\n\n\nclass Union_:\n    __slots__ = ("tag", "val")\n    _tag0 = ""\n    _val0 = staticmethod(lambda: None)\n    _vals = {}\n\n    def __init__(self, tag=None, val=_UNSET):\n        if tag is None:\n            self.tag = self._tag0\n            self.val = self._val0()\n        else:\n            self.tag = tag\n            self.val = self._val0() if val is _UNSET else val\n\n    def get(self, tag):\n        if self.tag != tag:\n            return None\n        if tag in self._vals:\n            return copy_(self.val, self._vals[tag])\n        return self.val\n\n    def at(self, tag):\n        return self.val if self.tag == tag else None\n\n    def field(self, tag):\n        return Field_(self, "val") if self.tag == tag else None\n\n    def copy(self):\n        v = copy_(self.val, self._vals[self.tag]) if self.tag in self._vals else self.val\n        return self.__class__(self.tag, v)\n\n    def set(self, other):\n        self.tag = other.tag\n        self.val = copy_(other.val, self._vals[other.tag]) if other.tag in self._vals else other.val\n\n    def swap(self, other):\n        self.tag, other.tag = other.tag, self.tag\n        self.val, other.val = other.val, self.val\n\n\ndef copy_(x, deep=0):\n    if deep:\n        return [copy_(e, deep - 1) for e in x]\n    if isinstance(x, (Struct_, Union_, bytearray, list)):\n        return x.copy()\n    if isinstance(x, tuple):\n        return tuple(copy_(e) for e in x)\n    return x\n\n\ndef set_(to, src, deep=0):\n    if deep:\n        for i, b in enumerate(src):\n            a = to[i]\n            if deep == 1 and (a is None or b is None or isinstance(a, tuple) or isinstance(b, tuple)):\n                to[i] = copy_(b)\n            else:\n                set_(a, b, deep - 1)\n    elif isinstance(to, (Struct_, Union_)):\n        to.set(src)\n    else:\n        to[:] = src\n\n\ndef swap_(a, b, deep=0):\n    if a is b:\n        return\n    if deep:\n        for i in range(len(a)):\n            x, y = a[i], b[i]\n            if deep == 1 and (x is None or y is None or isinstance(x, tuple) or isinstance(y, tuple)):\n                a[i], b[i] = y, x\n            else:\n                swap_(x, y, deep - 1)\n    elif isinstance(a, (Struct_, Union_)):\n        a.swap(b)\n    else:\n        a[:], b[:] = b[:], a[:]\n\n\ndef swap_box_(a, b):\n    a.v, b.v = b.v, a.v\n\n\ndef filled_(of, *parts):\n    for at, x in parts:\n        of[at] = x\n    return of\n\n\ndef len_vec_(b):\n    v = b.v\n    return 0 if v is None else len(v)\n\n\ndef vec_all_(b):\n    v = b.v\n    return [] if v is None else v\n\n\ndef buf_all_(b):\n    v = b.v\n    return bytearray() if v is None else v\n\n\ndef bytes_vec_(b):\n    v = b.v\n    return b"" if v is None else bytes(v)\n\n\ndef part_vec_(b, off, count):\n    v = b.v\n    return [] if v is None else v[off:off + count]\n\n\ndef part_buf_(b, off, count):\n    v = b.v\n    return bytearray() if v is None else v[off:off + count]\n\n\ndef part_bytes_(b, off, count):\n    v = b.v\n    return b"" if v is None else bytes(v[off:off + count])\n\n\ndef push_vec_(b, x):\n    v = b.v\n    if v is None:\n        v = b.v = []\n    v.append(x)\n\n\ndef push_buf_(b, x):\n    v = b.v\n    if v is None:\n        v = b.v = bytearray()\n    v.append(x)\n\n\ndef extend_vec_(b, items):\n    v = b.v\n    if v is None:\n        v = b.v = []\n    v.extend(items)\n\n\ndef extend_buf_(b, items):\n    v = b.v\n    if v is None:\n        v = b.v = bytearray()\n    v.extend(items)\n\n\ndef pop_vec_(b):\n    v = b.v\n    return v.pop() if v else None\n\n\ndef pop_double_(b):\n    v = b.v\n    return (v.pop(),) if v else None\n\n\ndef cut_vec_(b, n):\n    v = b.v\n    if v is not None:\n        del v[n:]\n\n\n_buf_pending_ = {}\n\n\ndef buf_next_(b, need):\n    v = b.v\n    if v is None:\n        v = b.v = bytearray()\n    buf = bytearray(need)\n    _buf_pending_[id(v)] = buf\n    return buf\n\n\ndef buf_commit_(b, n):\n    v = b.v\n    pending = None if v is None else _buf_pending_.pop(id(v), None)\n    if not n:\n        return\n    if pending is None or n > len(pending):\n        outside_(n, 0 if pending is None else len(pending))\n    v.extend(pending[:n])\n\n\ndef clear_vec_(b):\n    v = b.v\n    if v is not None:\n        v.clear()\n\n\ndef resize_buf_(b, n):\n    v = b.v\n    if v is None:\n        if not n:\n            return\n        v = b.v = bytearray()\n    if n < len(v):\n        del v[n:]\n    elif n > len(v):\n        v.extend(bytes(n - len(v)))\n\n\ndef resize_vec_(b, n, make):\n    v = b.v\n    if v is None:\n        if not n:\n            return\n        v = b.v = []\n    if n < len(v):\n        del v[n:]\n    elif n > len(v):\n        v.extend(make() for _ in range(n - len(v)))\n\n\ndef added_(b, x):\n    v = b.v\n    if v is None:\n        v = b.v = []\n    v.append(x)\n    return v[-1]\n\n\ndef added_box_(b, x):\n    v = b.v\n    if v is None:\n        v = b.v = []\n    v.append(x)\n    return Item_(v, len(v) - 1)\n\n\ndef added_buf_(b):\n    v = b.v\n    if v is None:\n        v = b.v = bytearray()\n    v.append(0)\n    return Item_(v, len(v) - 1)\n\n\ndef only_(b, pred):\n    v = b.v\n    if v is not None:\n        v[:] = [x for x in v if pred(x)]\n\n\ndef only_box_(b, pred):\n    v = b.v\n    if v is not None:\n        v[:] = [v[i] for i in range(len(v)) if pred(Item_(v, i))]\n\n\ndef vec_iter_(b):\n    v = b.v\n    return iter(() if v is None else v)\n\n\ndef has_map_(b, k):\n    d = b.v\n    return d is not None and k in d\n\n\ndef get_map_(b, k):\n    d = b.v\n    return None if d is None else d.get(k)\n\n\ndef get_double_(b, k):\n    d = b.v\n    return (d[k],) if d is not None and k in d else None\n\n\ndef find_map_(b, k):\n    d = b.v\n    return Item_(d, k) if d is not None and k in d else None\n\n\ndef put_map_(b, k, val):\n    d = b.v\n    if d is None:\n        d = b.v = {}\n    d[k] = val\n\n\ndef remove_map_(b, k):\n    d = b.v\n    if d is not None and k in d:\n        del d[k]\n        return True\n    return False\n\n\ndef clear_map_(b):\n    d = b.v\n    if d is not None:\n        d.clear()\n\n\ndef map_items_(b):\n    d = b.v\n    return [] if d is None else list(d.items())\n\n\ndef map_iter_(b):\n    d = b.v\n    return iter(() if d is None else list(d.items()))\n\n\ndef add_set_(b, k):\n    d = b.v\n    if d is None:\n        d = b.v = {}\n    d[k] = None\n\n\ndef set_items_(b):\n    d = b.v\n    return [] if d is None else list(d)\n\n\ndef set_iter_(b):\n    d = b.v\n    return iter(() if d is None else list(d))\n\n\ndef add_hashset_(b, k):\n    s = b.v\n    if s is None:\n        s = b.v = set()\n    s.add(k)\n\n\ndef remove_hashset_(b, k):\n    s = b.v\n    if s is not None and k in s:\n        s.remove(k)\n        return True\n    return False\n\n\nclass Iter_:\n    __slots__ = ("make", "args")\n\n    def __init__(self, make, *args):\n        self.make, self.args = make, args\n\n    def __iter__(self):\n        return self.make(*self.args)\n\n    def __call__(self, put):\n        for x in self:\n            if put(x):\n                return\n\n\n@dataclass(eq=False)\nclass c__wasi_ciovec(Struct_):\n    buf: object = None\n    buf_len: object = 0\n\n\n@dataclass(eq=False)\nclass c__wasi_iovec(Struct_):\n    buf: object = None\n    buf_len: object = 0\n\n\n@dataclass(eq=False)\nclass c__wasi_prestat(Struct_):\n    tag: object = 0\n    name_len: object = 0\n\n\n_WASI_ERRNO = {\n    errno.EACCES: 2,\n    errno.EAGAIN: 6,\n    errno.EBADF: 8,\n    errno.EEXIST: 20,\n    errno.EFAULT: 21,\n    errno.EINTR: 27,\n    errno.EINVAL: 28,\n    errno.EIO: 29,\n    errno.EISDIR: 31,\n    errno.ENAMETOOLONG: 37,\n    errno.ENOENT: 44,\n    errno.ENOMEM: 48,\n    errno.ENOTDIR: 54,\n    errno.EPERM: 63,\n    errno.ERANGE: 68,\n}\n\n\ndef wasi_errno_(code):\n    return _WASI_ERRNO.get(code, 29)\n\n\ndef get_bytes_(of, count):\n    if not count:\n        return b""\n    return bytes(of.of[of.at:of.at + count] if isinstance(of, Item_) else of[:count])\n\n\ndef put_bytes_(to, data):\n    if not data:\n        return\n    if isinstance(to, Item_):\n        to.of[to.at:to.at + len(data)] = data\n    else:\n        to[:len(data)] = data\n\n\ndef c__proc_exit(status):\n    ended_(status & 0xff)\n\n\ndef c__fd_read(fd, iovs, iovs_len, nread):\n    if not iovs_len:\n        nread.v = 0\n        return 0\n    vecs = [iovs[i] for i in range(iovs_len)] if isinstance(iovs, (list, Item_)) else [iovs]\n    for iov in vecs:\n        if not iov.buf_len:\n            continue\n        try:\n            got = os.read(fd, iov.buf_len)\n        except OSError as error:\n            return wasi_errno_(error.errno)\n        put_bytes_(iov.buf, got)\n        nread.v = len(got)\n        return 0\n    nread.v = 0\n    return 0\n\n\ndef c__fd_write(fd, iovs, iovs_len, nwritten):\n    if not iovs_len:\n        nwritten.v = 0\n        return 0\n    vecs = [iovs[i] for i in range(iovs_len)] if isinstance(iovs, (list, Item_)) else [iovs]\n    for iov in vecs:\n        if not iov.buf_len:\n            continue\n        try:\n            n = os.write(fd, get_bytes_(iov.buf, iov.buf_len))\n        except OSError as error:\n            return wasi_errno_(error.errno)\n        nwritten.v = n\n        return 0\n    nwritten.v = 0\n    return 0\n\n\ndef c__fd_close(fd):\n    try:\n        os.close(fd)\n        return 0\n    except OSError as error:\n        return wasi_errno_(error.errno)\n\n\ndef c__fd_prestat_get(fd, buf):\n    if fd in (3, 4):\n        buf.tag = 0\n        buf.name_len = 1\n        return 0\n    return 8\n\n\ndef c__fd_prestat_dir_name(fd, path, path_len):\n    if fd == 3:\n        put_bytes_(path, b"."[:path_len])\n        return 0\n    if fd == 4:\n        put_bytes_(path, b"/"[:path_len])\n        return 0\n    return 8\n\n\ndef c__path_open(dirfd, dirflags, path, path_len, oflags, rights_base, rights_inh, fdflags, opened_fd):\n    rel = get_bytes_(path, path_len)\n    if dirfd == 3:\n        full = rel\n    elif dirfd == 4:\n        full = b"/" if rel in (b".", b"") else b"/" + rel\n    else:\n        return 8\n    want_read = bool(rights_base & 0x2)\n    want_write = bool(rights_base & 0x40)\n    flags = getattr(os, "O_CLOEXEC", 0)\n    if want_read and want_write:\n        flags |= os.O_RDWR\n    elif want_write:\n        flags |= os.O_WRONLY\n    else:\n        flags |= os.O_RDONLY\n    if oflags & 1:\n        flags |= os.O_CREAT\n    if oflags & 2:\n        flags |= getattr(os, "O_DIRECTORY", 0)\n    if oflags & 4:\n        flags |= os.O_EXCL\n    if oflags & 8:\n        flags |= os.O_TRUNC\n    if fdflags & 1:\n        flags |= os.O_APPEND\n    try:\n        opened_fd.v = os.open(full, flags, 0o666)\n        return 0\n    except OSError as error:\n        return wasi_errno_(error.errno)\n\n\ndef c__clock_time_get(clock_id, precision, out_t):\n    out_t.v = time.time_ns() if clock_id == 0 else time.monotonic_ns()\n    return 0\n\n\nclass _JsonNum:\n    __slots__ = ("raw",)\n\n    def __init__(self, s):\n        self.raw = s.encode("ascii")\n\n\nclass _JsonObj:\n    __slots__ = ("pairs",)\n\n    def __init__(self, pairs):\n        self.pairs = pairs\n\n\ndef _json_bad_const(s):\n    raise ValueError("invalid JSON constant: " + s)\n\n\ndef py_parse_json_(raw, emit, out_line, out_col):\n    b = bytes(raw)\n    if b.startswith(b"\\xef\\xbb\\xbf"):\n        out_line.v, out_col.v = 1, 1\n        return b"unexpected UTF-8 BOM"\n    try:\n        text = b.decode("utf-8")\n    except UnicodeDecodeError as e:\n        out_line.v, out_col.v = 1, 1\n        return str(e).encode("utf-8")\n    try:\n        doc = json.loads(\n            text,\n            parse_int=_JsonNum,\n            parse_float=_JsonNum,\n            parse_constant=_json_bad_const,\n            object_pairs_hook=_JsonObj,\n        )\n    except json.JSONDecodeError as e:\n        out_line.v, out_col.v = e.lineno, e.colno\n        return e.msg.encode("utf-8")\n    except (ValueError, RecursionError) as e:\n        out_line.v, out_col.v = 1, 1\n        return str(e).encode("utf-8")\n\n    # Iterative traversal so deep nesting never hits Python recursion limits.\n    stack = [(0, doc, 0)]\n    while stack:\n        kind, val, depth = stack.pop()\n        if kind == 1:\n            if not emit(6, False, b""):\n                return b"aborted by sink"\n            continue\n        if kind == 2:\n            if not emit(8, False, b""):\n                return b"aborted by sink"\n            continue\n        if kind == 3:\n            try:\n                kb = val.encode("utf-8")\n            except UnicodeEncodeError:\n                return b"unpaired surrogate escape"\n            if not emit(4, False, kb):\n                return b"aborted by sink"\n            continue\n        if val is None:\n            if not emit(0, False, b""):\n                return b"aborted by sink"\n        elif isinstance(val, bool):\n            if not emit(1, val, b""):\n                return b"aborted by sink"\n        elif isinstance(val, _JsonNum):\n            if not emit(2, False, val.raw):\n                return b"aborted by sink"\n        elif isinstance(val, str):\n            try:\n                sb = val.encode("utf-8")\n            except UnicodeEncodeError:\n                return b"unpaired surrogate escape"\n            if not emit(3, False, sb):\n                return b"aborted by sink"\n        elif isinstance(val, list):\n            if depth >= 512:\n                return b"nesting too deep"\n            if not emit(5, False, b""):\n                return b"aborted by sink"\n            stack.append((1, None, depth))\n            for item in reversed(val):\n                stack.append((0, item, depth + 1))\n        elif isinstance(val, _JsonObj):\n            if depth >= 512:\n                return b"nesting too deep"\n            if not emit(7, False, b""):\n                return b"aborted by sink"\n            stack.append((2, None, depth))\n            for k, v in reversed(val.pairs):\n                stack.append((0, v, depth + 1))\n                stack.append((3, k, depth + 1))\n    return None\n\n\ndef py_parse_toml_(raw, emit):\n    b = bytes(raw)\n    if b.startswith(b"\\xef\\xbb\\xbf"):\n        b = b[3:]\n    try:\n        text = b.decode("utf-8")\n        doc = tomllib.loads(text)\n    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:\n        return str(e).encode("utf-8")\n\n    def walk_val(val, depth):\n        if isinstance(val, bool):\n            return None if emit(1, 3, b"true" if val else b"false") else b"aborted"\n        if isinstance(val, int):\n            if val < -(1 << 63) or val > (1 << 63) - 1:\n                return b"integer out of range"\n            return None if emit(1, 1, str(val).encode("ascii")) else b"aborted"\n        if isinstance(val, float):\n            if math.isnan(val):\n                sb = b"nan"\n            elif math.isinf(val):\n                sb = b"inf" if val > 0 else b"-inf"\n            else:\n                sb = repr(val).encode("ascii")\n            return None if emit(1, 2, sb) else b"aborted"\n        if isinstance(val, str):\n            return None if emit(1, 0, val.encode("utf-8")) else b"aborted"\n        if isinstance(val, datetime.datetime):\n            kind = 4 if val.tzinfo is not None else 5\n            return None if emit(1, kind, val.isoformat().encode("ascii")) else b"aborted"\n        if isinstance(val, datetime.date):\n            return None if emit(1, 6, val.isoformat().encode("ascii")) else b"aborted"\n        if isinstance(val, datetime.time):\n            s = val.isoformat()\n            if val.microsecond:\n                s = s.rstrip("0")\n            return None if emit(1, 7, s.encode("ascii")) else b"aborted"\n        if isinstance(val, list):\n            if depth >= 64:\n                return b"nesting too deep"\n            if not emit(2, 0, b""):\n                return b"aborted"\n            for item in val:\n                err = walk_val(item, depth + 1)\n                if err is not None:\n                    return err\n            return None if emit(3, 0, b"") else b"aborted"\n        if isinstance(val, dict):\n            if depth >= 64:\n                return b"nesting too deep"\n            if not emit(4, 0, b""):\n                return b"aborted"\n            for k, v in val.items():\n                if not emit(0, 0, k.encode("utf-8")):\n                    return b"aborted"\n                err = walk_val(v, depth + 1)\n                if err is not None:\n                    return err\n            return None if emit(5, 0, b"") else b"aborted"\n        return b"unsupported TOML value"\n\n    for k, v in doc.items():\n        if not emit(0, 0, k.encode("utf-8")):\n            return b"aborted"\n        err = walk_val(v, 0)\n        if err is not None:\n            return err\n    return None\n\n\ndef proc_run_(argv, stdin, out, err_out):\n    if not argv:\n        return -28\n    try:\n        got = subprocess.run(argv, input=bytes(stdin), capture_output=True)\n    except OSError as error:\n        return -wasi_errno_(error.errno)\n    out.v = got.stdout\n    err_out.v = got.stderr\n    return (128 - got.returncode) if got.returncode < 0 else got.returncode\n\n\ndef fs_abs_(path, out):\n    try:\n        out.v = os.fsencode(os.path.realpath(os.fsdecode(path)))\n        return 0\n    except OSError as error:\n        return wasi_errno_(error.errno)\n\n\ndef fs_is_dir_(path):\n    return os.path.isdir(path)\n\n\ndef fs_mkdir_all_(path):\n    if not path:\n        return 0\n    try:\n        os.makedirs(path, exist_ok=True)\n        return 0\n    except OSError as error:\n        return wasi_errno_(error.errno)\n\n\ndef fs_temp_dir_(prefix, out):\n    try:\n        d = tempfile.mkdtemp(prefix=os.fsdecode(prefix))\n        out.v = os.fsencode(os.path.realpath(d))\n        return 0\n    except OSError as error:\n        return wasi_errno_(error.errno)\n\n\ndef fs_remove_all_(path):\n    if not os.path.lexists(path):\n        return 0\n    try:\n        if os.path.isdir(path) and not os.path.islink(path):\n            shutil.rmtree(path)\n        else:\n            os.unlink(path)\n        return 0\n    except OSError as error:\n        return wasi_errno_(error.errno)\n\n\ndef fs_exists_(path):\n    return os.path.exists(path)\n\n\ndef fs_read_dir_(path, out):\n    try:\n        names = sorted(os.listdir(path))\n    except OSError as error:\n        return wasi_errno_(error.errno)\n    out.v = [os.fsencode(n) for n in names]\n    return 0\n\n\ndef os_get_env_(name, out):\n    v = os.environ.get(os.fsdecode(name))\n    if v is None:\n        return False\n    out.v = os.fsencode(v)\n    return True\n\n\nclass G:\n    pass\n\n\ndef run_(main):\n    def go():\n        try:\n            ended_(main([os.fsencode(arg) for arg in sys.argv]) & 0xff)\n        except BaseException:\n            sys.excepthook(*sys.exc_info())\n            ended_(70)\n\n    sys.setrecursionlimit(1 << 20)\n    threading.stack_size(1 << 28)\n    t = threading.Thread(target=go)\n    t.start()\n    t.join()\n'
G.USAGE = [b'usage: shiton cc -o OUT.wasm|OUT.go|OUT.py|OUT.ir [--name NAME]', b'           [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...', b'       shiton ar -o OUT.a [--c NAMES.json]... FILE...', b'       shiton ar -t LIB.a', b'       shiton bind CLANG OUT.json LIBC-INCLUDE [--of DIR|TAR] [--with DIR|TAR]... HEADER...', b'       shiton check [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...', b'       shiton fmt FILE.sk...']


if __name__ == "__main__":
    run_(main)

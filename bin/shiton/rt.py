# Runtime for Shiton compiled to Python (bin/shiton/python.sk), aimed at
# readable, idiomatic bootstrap code.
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


# What is done before a program is over, however it is: python.sk says it of
# one whose statements are counted, which writes down those it came to.
ending_ = []


def ended_(status):
    while ending_:
        ending_.pop()()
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

    def __hash__(self):
        return hash((id(self.of), self.name))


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

    def __hash__(self):
        return hash((id(self.of), self.at))

    def __getitem__(self, s):
        if isinstance(s, slice):
            stop = None if s.stop is None else self.at + s.stop
            return self.of[self.at + (s.start or 0):stop:s.step]
        return self.of[self.at + s]


class Span_:
    __slots__ = ("of", "at", "n")

    def __init__(self, of, at, n):
        if isinstance(of, (Item_, Span_)):
            self.of, self.at, self.n = of.of, of.at + at, n
        else:
            self.of, self.at, self.n = of, at, n

    def _view(self):
        return self.of[self.at:self.at + self.n]

    def __len__(self):
        return self.n

    def __bool__(self):
        return bool(self.n)

    def __bytes__(self):
        return bytes(self._view())

    def __iter__(self):
        for i in range(self.n):
            yield self.of[self.at + i]

    def __contains__(self, item):
        return item in self._view()

    def __getitem__(self, s):
        if isinstance(s, slice):
            a, b, step = s.indices(self.n)
            return self.of[self.at + a:self.at + b:step]
        if s < 0 or s >= self.n:
            raise IndexError(s)
        return self.of[self.at + s]

    def __setitem__(self, s, val):
        if isinstance(s, slice):
            a, b, step = s.indices(self.n)
            if step != 1 or len(val) != b - a:
                raise ValueError((a, b, step, len(val)))
            self.of[self.at + a:self.at + b] = val
            return
        if s < 0 or s >= self.n:
            raise IndexError(s)
        self.of[self.at + s] = val

    def _other(self, other):
        if isinstance(other, Span_):
            return other._view()
        if isinstance(other, (bytes, bytearray)) and isinstance(self.of, (bytes, bytearray)):
            return other
        return list(other) if isinstance(other, (bytes, bytearray)) else other

    def __eq__(self, other):
        if isinstance(other, (bytes, bytearray)):
            return bytes(self._view()) == other
        if isinstance(other, Span_):
            return self._view() == other._view()
        if isinstance(other, list):
            return self._view() == other
        return False

    def __lt__(self, other):
        return self._view() < self._other(other)

    def __le__(self, other):
        return self._view() <= self._other(other)

    def __gt__(self, other):
        return self._view() > self._other(other)

    def __ge__(self, other):
        return self._view() >= self._other(other)

    def startswith(self, prefix):
        return bytes(self._view()).startswith(bytes(prefix))

    def endswith(self, suffix):
        return bytes(self._view()).endswith(bytes(suffix))


class PtrKey_:
    __slots__ = ("v",)

    def __init__(self, v):
        self.v = v

    def __hash__(self):
        return id(self.v)

    def __eq__(self, other):
        return isinstance(other, PtrKey_) and self.v is other.v


class Struct_:
    _f = {}
    _vals = {}
    _keys = ()
    _const = {}
    _news = ()

    def __init_subclass__(cls):
        const, make = {}, []
        for k, v in cls._f.items():
            if callable(v):
                make.append((k, v))
            else:
                const[k] = v
        cls._keys = tuple(cls._f)
        cls._const = const
        cls._news = tuple(make)

    def __init__(self, /, *args, **kw):
        d = self.__dict__
        d.update(self._const)
        if args:
            for k, v in zip(self._keys, args):
                d[k] = v
        if kw:
            d.update(kw)
        for k, fn in self._news:
            if k not in d:
                d[k] = fn()

    def copy(self):
        out = self.__class__.__new__(self.__class__)
        d = out.__dict__
        vals = self._vals
        for k, v in self.__dict__.items():
            d[k] = copy_(v, vals[k]) if k in vals else v
        return out

    def set(self, other):
        d, od, vals = self.__dict__, other.__dict__, self._vals
        for k in self._f:
            v = od[k]
            if k in vals:
                cur = d[k]
                if cur is None or v is None or isinstance(cur, tuple) or isinstance(v, tuple):
                    d[k] = copy_(v, vals[k])
                else:
                    set_(cur, v, vals[k])
            else:
                d[k] = v

    def swap(self, other):
        if self is other:
            return
        d, od, vals = self.__dict__, other.__dict__, self._vals
        for k in self._f:
            a, b = d[k], od[k]
            if k in vals and not (a is None or b is None or isinstance(a, tuple) or isinstance(b, tuple)):
                swap_(a, b, vals[k])
            else:
                d[k], od[k] = b, a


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


def copy_slice_(to, src, deep=0):
    n = len(src)
    if n > len(to):
        raise IndexError(n)
    if not n:
        return
    if deep:
        set_(to, src, deep)
    else:
        to[:n] = src


def span_new_(p, n, empty):
    return empty if p is None else p[:n]


def span_mut_(p, n, empty):
    if p is None:
        return empty
    base, off = (p.of, p.at) if isinstance(p, (Item_, Span_)) else (p, 0)
    if off < 0 or n < 0 or off + n > len(base):
        raise IndexError((off, n, len(base)))
    return Span_(base, off, n)


def strlen_(text):
    n = 0
    while text[n] != 0:
        n += 1
    return n


def part_(s, off, n):
    if off < 0 or n < 0 or off + n > len(s):
        raise IndexError((off, n, len(s)))
    return s[off:off + n]


def part_mut_(s, off, n):
    if off < 0 or n < 0 or off + n > len(s):
        raise IndexError((off, n, len(s)))
    return Span_(s, off, n)


def rest_(s, off):
    if off < 0 or off > len(s):
        raise IndexError((off, len(s)))
    return s[off:]


def rest_mut_(s, off):
    if off < 0 or off > len(s):
        raise IndexError((off, len(s)))
    return Span_(s, off, len(s) - off)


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
    elif isinstance(to, (dict, set)):
        if to is not src:
            to.clear()
            to.update(src)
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
    elif isinstance(a, (dict, set)):
        t = a.copy()
        a.clear()
        a.update(b)
        b.clear()
        b.update(t)
    else:
        a[:], b[:] = b[:], a[:]


def swap_box_(a, b):
    a.v, b.v = b.v, a.v


def filled_(of, *parts):
    for at, x in parts:
        of[at] = x
    return of


def pop_(v):
    return v.pop() if v else None


def pop_double_(v):
    return (v.pop(),) if v else None


def cut_(v, n):
    del v[n:]


class Buf_(bytearray):
    __slots__ = ("_pending",)

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._pending = None

    def copy(self):
        return Buf_(self)


def buf_next_(v, need):
    buf = bytearray(need)
    v._pending = buf
    return buf


def buf_commit_(v, n):
    pending = v._pending
    v._pending = None
    if not n:
        return
    if pending is None or n > len(pending):
        raise IndexError(n)
    v.extend(pending[:n])


def resize_buf_(v, n):
    if n < len(v):
        del v[n:]
    elif n > len(v):
        v.extend(bytes(n - len(v)))


def resize_vec_(v, n, make):
    if n < len(v):
        del v[n:]
    elif n > len(v):
        v.extend(make() for _ in range(n - len(v)))


def added_(v, x):
    v.append(x)
    return v[-1]


def added_box_(v, x):
    v.append(x)
    return Item_(v, len(v) - 1)


def added_buf_(v):
    v.append(0)
    return Item_(v, len(v) - 1)


def only_(v, pred):
    v[:] = [x for x in v if pred(x)]


def only_box_(v, pred):
    v[:] = [v[i] for i in range(len(v)) if pred(Item_(v, i))]


def put_(d, k, val):
    d[k] = val


def get_double_(d, k):
    return (d[k],) if k in d else None


def find_map_(d, k):
    return Item_(d, k) if k in d else None


def remove_(m, k):
    if k in m:
        m.pop(k) if isinstance(m, dict) else m.remove(k)
        return True
    return False


def map_iter_(d):
    return iter(list(d.items()))


def map_ptr_iter_(d):
    return iter([(k.v, v) for k, v in d.items()])


def set_iter_(d):
    return iter(list(d))


def set_ptr_iter_(d):
    return iter([k.v for k in d])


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


class c__wasi_ciovec(Struct_):
    _f = {"buf": None, "buf_len": 0}


class c__wasi_iovec(Struct_):
    _f = {"buf": None, "buf_len": 0}


class c__wasi_prestat(Struct_):
    _f = {"tag": 0, "name_len": 0}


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
    out[:] = [os.fsencode(n) for n in names]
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

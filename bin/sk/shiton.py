# Runtime for Shiton compiled to Python (bin/shiton/python.sk), aimed at
# readable, idiomatic bootstrap code.
import errno
import json
import os
import sys
import threading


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


def cmp_(a, b):
    return (a > b) - (a < b)


class Box_:
    __slots__ = ("v",)

    def __init__(self, v):
        self.v = v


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


def pop_(v):
    return v.pop() if v else None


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


def only_box_(v, pred):
    v[:] = [v[i] for i in range(len(v)) if pred(Item_(v, i))]


def get_double_(d, k):
    return (d[k],) if k in d else None


def remove_(m, k):
    if k in m:
        m.pop(k) if isinstance(m, dict) else m.remove(k)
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


class Wrong(Struct_):
    _f = {'at': None, 'text': b''}

    def what(self):
        return fmtStr(lambda f: f.out_3(self))


class Token(Struct_):
    _f = {
        'kind': 0,
        'text': b'',
        'path': b'',
        'line': 0,
        'column': 0,
        'binds': 0,
        'word': False
    }

    def error(self, what):
        return Wrong(self, what)

    def error_2(self, what, of):
        return self.error(filled([what], [of]))

    def error_3(self, what, a):
        return self.error(filled_3(what, a, a))

    def says(self, what):
        return self.kind in (1, 5) and self.text == what

    def isHeader(self):
        if self.kind != 1 or not self.word:
            return False
        for word in split(b'if when match for while loop step block defer unsafe throw break', 32):
            if self.text == word:
                return True
        return self.text in (b'return', b'yield', b'tail')

    def said(self):
        if self.kind == 10:
            return b'the end of a line'
        if self.kind == 8:
            return b'a deeper line'
        return quoted(self.text)

    def error_4(self, what, a, b):
        return self.error(filled_3(what, a, b))

    def isBodyHeader(self):
        if self.kind != 1 or not self.word:
            return False
        for word in split(b'if when match for while loop step block defer unsafe', 32):
            if self.text == word:
                return True
        return False

    def isAssign(self):
        if self.kind != 5:
            return False
        for op in split(b'= += -= *= /= %= <<= >>= &= |= ^=', 32):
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
        s = part_(self.text, 1, len(self.text) - 2)
        made = Buf_()
        i = 0
        while i < len(s):
            if s[i] != 92:
                made.append(s[i])
                i += 1
            elif s[i + 1] == 120:
                if i + 3 >= len(s) or digit(s[i + 2]) > 15 or digit(s[i + 3]) > 15:
                    raise Thrown_(Err.make(self.error(b'\\x takes two digits of hex')))
                made.append(to_u8_2(digit(s[i + 2]) * 16 + digit(s[i + 3])))
                i += 4
            else:
                made.append(self.escaped(s[i + 1]))
                i += 2
        return bytes(made)

    def escaped(self, letter):
        if letter == 48:
            return 0
        of = b'a\x07b\x08f\x0cn\nr\rt\tv\x0b\\\\\'\'""'
        i = 0
        while i < len(of):
            if of[i] == letter:
                return of[i + 1]
            i += 2
        raise Thrown_(Err.make(self.error_2(b'no escape \\%', bytes(bytearray([letter])))))

    def error_7(self, what, of):
        return self.error(filled(what, [of]))

    def isNamed(self):
        if self.text == b'_':
            raise Thrown_(Err.make(self.error(b'_ is a local or a parameter nobody reads: it names nothing here')))

    def atNamed(self, name):
        return Token(kind=1, text=name, path=self.path, line=self.line, column=self.column)

    def bigNumber(self):
        s = self.text
        base = 10
        if len(s) > 2 and s[0] == 48:
            if s[1] in (120, 88):
                base = 16
            elif s[1] in (98, 66):
                base = 2
            else:
                base = 10
        digits = rest_(s, 0 if base == 10 else 2)
        small = 0
        big = BigInt()
        isBig = False
        bBig = BigInt.make(base)
        octal = BigInt()
        eight = BigInt.make(8)
        count = 0
        isOctal = True
        check8 = s[0] == 48 and base == 10
        for b in digits:
            if b != 95:
                x = digit(b)
                if x >= base:
                    raise Thrown_(Err.make(self.error_2(b'% is no number', self.text)))
                if not isBig:
                    if small <= (18446744073709551615 - x) // base:
                        small = small * base + x
                    else:
                        isBig = True
                        big = BigInt.make(small).mul(bBig.copy()).add(BigInt.make(x))
                else:
                    big = big.mul(bBig.copy()).add(BigInt.make(x))
                if check8:
                    octal = octal.mul(eight.copy()).add(BigInt.make(x))
                    isOctal = isOctal and x < 8
                count += 1
        if check8 and count > 1:
            if not isOctal:
                raise Thrown_(Err.make(self.error(b'a number begins with no 0')))
            raise Thrown_(Err.make(self.error_2(b'a number of base 8 is written in hex: %', octal.bigHexed())))
        if isBig:
            return big
        return BigInt.make(small)

    def checkCompilerStruct(self, id_, typeCount):
        got = 0
        targets = 0
        wantN = 0
        if id_ == b'str':
            got = 1
            targets = 6
        elif id_ == b'int':
            got = 2
            targets = 7
        elif id_ == b'fam':
            got = 3
            targets = 1
            wantN = 2
        elif id_ == b'span':
            got = 4
            targets = 6
            wantN = 1
        elif id_ == b'mutSpan':
            got = 5
            targets = 6
            wantN = 1
        elif id_ == b'vec':
            got = 6
            targets = 6
            wantN = 1
        elif id_ == b'hashmap':
            got = 7
            targets = 2
            wantN = 2
        elif id_ == b'map':
            got = 8
            targets = 4
            wantN = 2
        elif id_ == b'set':
            got = 9
            targets = 4
            wantN = 1
        elif id_ == b'hashset':
            got = 10
            targets = 6
            wantN = 1
        if got == 0 or targets & targetBit() == 0:
            raise Thrown_(Err.make(self.error_2(b'the compiler makes no struct @intrinsic("%")', id_)))
        if typeCount != wantN:
            raise Thrown_(Err.make(self.error_5(b'@intrinsic("%") takes % type parameters, not %', [id_, num_1(wantN).said(), num_1(typeCount).said()])))
        return got

    def isGlobalName(self):
        if not isUpperSnake(self.text):
            raise Thrown_(Err.make(self.error_2(b'% is not UPPER_SNAKE_CASE: a global is XYZ_ABC', self.text)))

    def isLocalName(self):
        if self.text != b'_' and not isCamelCase(self.text):
            raise Thrown_(Err.make(self.error_2(b'% is not camelCase: a local is camelCase', self.text)))

    def error_8(self, what, of):
        return self.error(filled(what, of))

    def agreedValues(self, values, what, nullHint, mixHint, deferNull):
        types = []
        for v in values:
            there_ = False
            for t in types:
                there_ = there_ or t is v.t
            if not there_:
                types.append(v.t)
        ways_ = []
        for t in types:
            if t.kind != 12:
                ways_.append(t)
        count = len(ways_)
        for i in range(count):
            if ways_[i].kind != 7:
                ways_.append(ways_[i].maybe())
        for t in ways_:
            right = True
            for v in values:
                right = right and v.goes(t)
            if right:
                return t
        if count == 0:
            if deferNull:
                return basic(12)
            raise Thrown_(Err.make(self.error(nullHint)))
        b = Buf_()
        for i in range(len(types)):
            if i != 0:
                b.extend(b' and ')
            b.extend(types[i].article())
        raise Thrown_(Err.make(self.error_5(b'% %: of which type is it? Say it, %', [what, bytes(b), mixHint])))

    def error_9(self, what):
        return self.error_7(what, b'')

    def agreedReady(self, values):
        return self.agreedValues(values, b'this function gives', b'which type is null of here? Say it: -> ?T', b'-> T', True)

    def worked(self, t, n):
        if t.kind == 0 and not t.holds(n):
            raise Thrown_(Err.make(self.error_5(b'% is no %', [n.said(), t.said()])))
        return n.constant(t, self)

    def agreed(self, label):
        values = []
        for x in label.gives:
            if v := x.value:
                values.append(v)
        return self.agreedValues(values, b'this block gives', b'which type is null of here? Say it: block -> ?T:', b'block -> T:', False)

    def areAll(self, name, count, given_):
        if count != given_:
            raise Thrown_(Err.make(self.error_5(b'% is of % types, not of %', [name, num_1(count).said(), num_1(given_).said()])))

    def begun(self):
        return Steps(at=self, label=newLabel(True, None))

    def no(self, what, of):
        return self.error(filled_2(b'the Go has no %', filled_4(what, [of])))


class Err(Union_):
    _tag0 = 'code'
    _val0 = staticmethod(lambda: 0)

    @classmethod
    def make(cls, x_):
        self = cls()
        self.set(Err('wrong', x_))
        return self

    @classmethod
    def make_2(cls, x_):
        self = cls()
        self.set(Err('code', x_))
        return self

    @classmethod
    def make_3(cls, x_):
        self = cls()
        self.set(Err('parse', x_))
        return self

    def what(self):
        return self.visit(What())

    def visit(self, vis_):
        if (v_ := self.get('code')) is not None:
            return vis_.visitValue(b'code', v_)
        if (v_ := self.get('msg')) is not None:
            return vis_.visitValue_2(b'msg', v_)
        if v_ := self.get('parse'):
            return vis_.visitValue_3(b'parse', v_)
        if v_ := self.get('wrong'):
            return vis_.visitValue_3(b'wrong', v_)
        while True:
            pass


class ParseError(Struct_):
    _f = {'line': 0, 'column': 0, 'message': b''}

    def what(self):
        return fmtStr(lambda f: f.out(b'line ').out_2(self.line).outChar(58).out_2(self.column).out(b': ').out(self.message))


class What(Struct_):

    def visitValue(self, _u_1, x):
        return what(x)

    def visitValue_2(self, _u_2, x):
        return what_2(x)

    def visitValue_3(self, _u_3, x):
        return x.what()


class Fmt(Struct_):
    _f = {'w': lambda: BufferedWriter()}

    @classmethod
    def make(cls, target):
        return cls(w=bufferedTarget(target))

    @classmethod
    def make_2(cls, target):
        return cls(w=bufferedTarget_2(target))

    def output(self, s):
        self.outBytes(s)

    def outBytes(self, data):
        if data:
            Writer.make(self.w).writeAll(data)
        return self

    def output_2(self, v):
        self.fmtU64Base(v, 10, False, 0, 48)

    def fmtU64Base(self, v, base, upper, width, fill):
        tmp = bytearray(64)
        at = len(tmp)
        left = v
        hexA = 65 if upper else 97
        _out_4 = False
        while True:
            while True:
                at -= 1
                d = to_u8(left % base)
                tmp[at] = 48 + d if d < 10 else hexA + (d - 10)
                left //= base
                if left == 0:
                    _out_4 = True
                    break
            if _out_4:
                break
            break
        dlen = len(tmp) - at
        pad = width - dlen if width > dlen else 0
        if pad > 64:
            self.outRepeat(fill, pad)
            pad = 0
        total = pad + dlen
        dst = self.w.next_(total)
        for i in range(pad):
            dst[i] = fill
        for i in range(dlen):
            dst[pad + i] = tmp[at + i]
        self.w.commit(total)

    def outRepeat(self, ch, count):
        left = count
        while left != 0:
            dst = self.w.next_(min(left, 64))
            n = min(left, len(dst))
            for i in range(n):
                dst[i] = ch
            self.w.commit(n)
            left -= n
        return self

    def outChar(self, ch):
        dst = self.w.next_(1)
        dst[0] = ch
        self.w.commit(1)
        return self

    def output_3(self, w):
        self.out(w.at.path)
        if w.at.line != 0:
            self.outChar(58).out_2(w.at.line).outChar(58).out_2(w.at.column)
        self.out(b': ')
        s = w.text
        for i in range(len(s)):
            self.outChar(s[i])
            if s[i] == 97 and (i == 0 or not isWord(s[i - 1])) and i + 3 < len(s) and s[i + 1] == 32 and isVowel(s[i + 2], s[i + 3]):
                self.outChar(110)

    def output_4(self, e):
        self.outBytes(e.what())

    def nl(self):
        return self.outChar(10)

    def flush(self):
        self.w.flush()

    def output_5(self, s):
        self.outBytes(s)

    def output_6(self, n):
        if n.below:
            self.outChar(45)
        self.out_7(n.size)

    def output_7(self, v):
        self.fmtU64Base(v, 10, False, 0, 48)

    def output_8(self, t):
        if t.kind == 6:
            self.out(b'*mut ' if t.changes else b'*').out_8(t.to())
        elif t.isSlice():
            self.out(b'[]mut ' if t.sliceMut() else b'[]').out_8(t.to())
        elif t.kind == 8:
            self.outChar(91).out_2(t.count).outChar(93).out_8(t.to())
        elif t.kind == 7:
            self.outChar(63).out_8(t.to())
        elif t.kind == 9:
            self.outChar(40)
            self.listed(t.of)
            self.outChar(41)
        elif item := t.iterated():
            self.out(b'TryIter<' if t.throws_ else b'Iter<').out_8(item).outChar(62)
        elif t.kind == 10:
            self.out(b'c.fn(' if t.isFnOfC() else b'fn(')
            self.listed(t.takes())
            if t.count != 0:
                self.out(b', ...' if len(t.of) > 1 else b'...')
            self.out(b') throws' if t.throws_ else b')')
            if t.to() is not nothing():
                self.out(b' -> ').out_8(t.to())
        elif t.kind == 15:
            self.out(b'a function')
        else:
            self.out(t.name)
            if t.of:
                self.outChar(60)
                self.listed(t.of)
                self.outChar(62)

    def listed(self, all_):
        for i in range(len(all_)):
            if i != 0:
                self.out(b', ')
            self.out_8(all_[i])

    def output_9(self, x):
        minI64 = BigInt.make_2(-9223372036854775808)
        maxI64 = BigInt.make_2(9223372036854775807)
        if x.copy().compare(minI64) >= 0 and x.copy().compare(maxI64) <= 0:
            self.fmtI64(to_i64(x.copy()))
            return
        if x.copy().bigIsNeg():
            self.outChar(45)
            mag = x.copy().neg()
        else:
            mag = x
        base = BigInt.make(1000000000)
        chunks = []
        left = mag
        while left.copy().compare(BigInt()) > 0:
            q, r = left.copy().bigDivRemMag(base.copy(), False, False)
            chunks.append(to_u32(to_u64(r)))
            left = q
        top = len(chunks) - 1
        self.fmtU64Base(chunks[top], 10, False, 0, 48)
        i = top
        while i > 0:
            i -= 1
            self.fmtU64Base(chunks[i], 10, False, 9, 48)

    def fmtI64(self, v):
        self.fmtI64Width(v, 0)

    def fmtI64Width(self, v, width):
        if v < 0:
            self.outChar(45)
            rem = width - 1 if width > 1 else 0
            self.fmtU64Base(signed_(0 - v, 64) & 18446744073709551615, 10, False, rem, 48)
        else:
            self.fmtU64Base(to_u64_2(v), 10, False, width, 48)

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
        self.output_4(x)
        return self

    def out_5(self, x):
        self.output_5(x)
        return self

    def out_6(self, x):
        self.output_6(x)
        return self

    def out_7(self, x):
        self.output_7(x)
        return self

    def out_8(self, x):
        self.output_8(x)
        return self

    def out_9(self, x):
        self.output_9(x)
        return self

    def outHex(self, v, width):
        self.fmtU64Base(fmtAsU64(v), 16, False, width, 48)
        return self

    def outHex_2(self, v, width):
        self.fmtU64Base(fmtAsU64_2(v), 16, False, width, 48)
        return self


class BufferedWriter(Struct_):
    _f = {'tbl_': None, 'obj_': None}

    @classmethod
    def make(cls, val_):
        return cls(tbl_=G.c2010__tbl_, obj_=val_)

    @classmethod
    def make_2(cls, val_):
        return cls(tbl_=G.c2049__tbl_, obj_=val_)

    def next_(self, need):
        return self.tbl_.next_(self.obj_, need)

    def commit(self, n):
        self.tbl_.commit(self.obj_, n)
        return

    def flush(self):
        self.tbl_.flush(self.obj_)
        return


class BufferedWriter_VTable(Struct_):
    _f = {
        'e0_': lambda: Writer_VTable(),
        'next_': None,
        'commit': None,
        'flush': None
    }


class Writer_VTable(Struct_):
    _f = {'write': None, 'asBuffered': None}


class Writer_Obj(Struct_):
    _f = {'tag_': 0}

    def unnamed(self, a0_):
        return write(self, a0_)

    def unnamed_2(self):
        return asBuffered(self)

    def unnamed_3(self, a0_):
        return write(self, a0_)

    def unnamed_4(self):
        return asBuffered(self)

    def unnamed_5(self, a0_):
        return self.write(a0_)

    def unnamed_6(self):
        return asBuffered_2(self)

    def unnamed_7(self, a0_):
        return self.write(a0_)

    def unnamed_8(self):
        return asBuffered(self)


class BufferedWriter_Obj(Struct_):
    _f = {'tag_': 0}

    def unnamed(self, a0_):
        return buf_next_(self, a0_)

    def unnamed_2(self, a0_):
        buf_commit_(self, a0_)

    def unnamed_3(self):
        flush(self)

    def unnamed_4(self, a0_):
        return self.next_(a0_)

    def unnamed_5(self, a0_):
        self.commit(a0_)

    def unnamed_6(self):
        self.flush()


class Writer(Struct_):
    _f = {'tbl_': None, 'obj_': None}

    @classmethod
    def make(cls, src_):
        return cls(tbl_=src_.tbl_.e0_, obj_=src_.obj_)

    @classmethod
    def make_2(cls, val_):
        return cls(tbl_=G.c2014__tbl_, obj_=val_)

    @classmethod
    def make_3(cls, val_):
        return cls(tbl_=G.c1964__tbl_, obj_=val_)

    def writeAll(self, bytes_):
        left = bytes_
        while left:
            n = self.write(left)
            if n == 0:
                onWriteZero()
            left = rest_(left, n)

    def write(self, data):
        return self.tbl_.write(self.obj_, data)

    def asBuffered(self):
        return self.tbl_.asBuffered(self.obj_)

    def bufferedFor(self):
        if bw := self.asBuffered():
            return bw
        return BufferedWriter.make_2(BufWriter.make(self))


class File(Struct_):
    _f = {'fd': 0}

    def close(self):
        if self.fd >= 0:
            c__fd_close(self.fd)
            self.fd = -1

    def read(self, buf):
        if len(buf) == 0:
            return 0
        iov = c__wasi_iovec(buf=(buf or None), buf_len=len(buf))
        n = Box_(0)
        err = failed(c__fd_read(self.fd, iov, 1, n))
        if err != 0:
            raise Thrown_(Err.make_2(err))
        return n.v

    def write(self, bytes_):
        if len(bytes_) == 0:
            return 0
        iov = c__wasi_ciovec(buf=(bytes_ or None), buf_len=len(bytes_))
        n = Box_(0)
        err = failed(c__fd_write(self.fd, iov, 1, n))
        if err != 0:
            raise Thrown_(Err.make_2(err))
        return n.v


class Reader(Struct_):
    _f = {'tbl_': None, 'obj_': None}

    @classmethod
    def make(cls, val_):
        return cls(tbl_=G.c1977__tbl_, obj_=val_)

    def readAll(self):
        got = Buf_()
        copy(Writer.make_2(got), self)
        return got.copy()

    def read(self, buf):
        return self.tbl_.read(self.obj_, buf)


class Reader_VTable(Struct_):
    _f = {'read': None}


class Reader_Obj(Struct_):
    _f = {'tag_': 0}

    def unnamed(self, a0_):
        return self.read(a0_)


class ArEntry(Struct_):
    _f = {'kind': 0, 'name': b'', 'data': b''}

    def unnamed(self, b):
        if self.name == b.name:
            return self.kind < b.kind
        return compare(self.name, b.name) < 0


class BufWriter(Struct_):
    _f = {'sink': Writer, 'buf': Buf_, 'chunk': 0}
    _vals = {'buf': 0}

    @classmethod
    def make(cls, sink):
        return cls(sink=sink, chunk=16384)

    def write(self, data):
        if len(data) == 0:
            return 0
        if len(self.buf) + len(data) < self.chunk:
            self.buf.extend(data)
            return len(data)
        self.flush()
        if len(data) < self.chunk:
            self.buf.extend(data)
            return len(data)
        self.sink.writeAll(data)
        return len(data)

    def flush(self):
        if self.buf:
            try:
                self.sink.writeAll(self.buf)
            finally:
                del self.buf[0:]

    def next_(self, need):
        if self.buf and len(self.buf) + need > self.chunk:
            self.flush()
        return buf_next_(self.buf, need)

    def commit(self, n):
        buf_commit_(self.buf, n)
        if len(self.buf) >= self.chunk:
            self.flush()


class Type(Struct_):
    _f = {
        'kind': 0,
        'name': b'',
        'of': list,
        'changes': False,
        'throws_': False,
        'count': 0,
        'id_': 0
    }
    _vals = {'of': 0}

    def theOne(self):
        if t := G.FORMED.get(Form(self)):
            return t
        self.id_ = len(G.FORMED)
        G.FORMED[Form(self)] = self
        return self

    def pointer(self, changes):
        return one(6, self, changes)

    def maybe(self):
        return one(7, self, False)

    def array(self, count):
        t = Type(kind=8, name=b'', count=count)
        t.of.append(self)
        return t.theOne()

    def functionOfC(self, takes, any_):
        t = Type(kind=10, name=b'c.fn', count=1 if any_ else 0)
        t.of.append(self)
        t.of.extend(takes)
        return t.theOne()

    def typing(self):
        return Typing('known', self)

    def replaced(self, l):
        if self.kind == 11:
            _got_5 = l.indexGet(self.name)
            if _got_5 is None:
                return self
            return _got_5
        if not self.isOpen():
            return self
        made = Type(kind=self.kind, name=self.name, changes=self.changes, throws_=self.throws_, count=self.count)
        for x in self.of:
            made.of.append(x.replaced(l))
        return made.theOne()

    def isOpen(self):
        if self.kind == 11:
            return True
        for x in self.of:
            if x.isOpen():
                return True
        return False

    def said(self):
        return fmtStr(lambda f: f.out_8(self))

    def to(self):
        return self.of[0]

    def isSlice(self):
        return self.kind == 4 and len(self.of) == 1 and (len(G.SPAN_NAME) != 0 and self.name == G.SPAN_NAME or len(G.MUT_SPAN_NAME) != 0 and self.name == G.MUT_SPAN_NAME)

    def sliceMut(self):
        return self.kind == 4 and len(self.of) == 1 and len(G.MUT_SPAN_NAME) != 0 and self.name == G.MUT_SPAN_NAME

    def iterated(self):
        if self.kind != 10 or len(self.of) != 2:
            return None
        put = self.of[1]
        if self.to() is not nothing() or put.kind != 10 or put.throws_ or len(put.of) != 2 or put.to() is not boolean() or self.isFnOfC() or put.isFnOfC():
            return None
        return put.of[1]

    def isFnOfC(self):
        return self.kind == 10 and self.name == b'c.fn'

    def takes(self):
        return rest_(self.of, 1)

    def slice_(self, changes):
        return compound(4, G.MUT_SPAN_NAME if changes else G.SPAN_NAME, [self])

    def isRecord(self):
        return self.kind in (4, 5)

    def relaxed(self, of, l, wrapMaybe):
        if wrapMaybe and of.kind == 7 and self.kind != 7:
            return self.relaxed(of.to(), l, True)
        if of.kind == 7:
            if self.kind != 7:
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
            if was := l.indexGet(of.name):
                return was is self
            l.indexPut(of.name, self)
            return True
        if self is of:
            return True
        if len(of.of) == 0 or self.kind != of.kind or self.changes != of.changes or self.throws_ != of.throws_ or self.count != of.count or len(self.of) != len(of.of) or self.name != of.name:
            return False
        for i in range(len(self.of)):
            if not self.of[i].unified(of.of[i], l):
                return False
        return True

    def isStrictParamType(self):
        if self.isStrictValueType():
            return True
        return self.kind == 6 and self.changes and self.to().isStrictValueType()

    def isStrictValueType(self):
        if self.kind in (0, 2, 3, 1):
            return True
        return self.isRecord() and not self.isSlice() and not self.isOpen()

    def lettersOf(self):
        if self.kind == 11:
            yield self.name
        for x in self.of:
            for name in x.lettersOf():
                yield name

    def there(self):
        if self.kind == 7:
            return self.to()
        return self

    def function(self, takes, throws_):
        t = Type(kind=10, name=b'', throws_=throws_)
        t.of.append(self)
        t.of.extend(takes)
        return t.theOne()

    def maybes(self):
        n = 0
        of = self
        while of.kind == 7:
            n += 1
            of = of.to()
        return n

    def relaxed_2(self, of, l):
        return self.relaxed(of, l, True)

    def article(self):
        if self.kind < 12 or self.kind == 17:
            return filled_2(b'a %', self.said())
        return self.said()

    def isLeafNonComptimeType(self):
        return self.kind in (0, 1, 2, 3, 17, 12, 11)

    def wrapped(self, n):
        bits = n.bitsOf() & 18446744073709551615 >> 64 - self.count
        if not self.isSigned() or bits >> self.count - 1 == 0:
            return num_2(bits)
        return ofBits(True, bits | (18446744073709551614 << self.count - 1 & 18446744073709551615))

    def isSigned(self):
        return indexAt(self.name, 0).v == 105

    def holds(self, n):
        if n.below:
            return self.isSigned() and n.size <= (1 << self.count - 1 & 18446744073709551615)
        bits = self.count - int(self.isSigned())
        return n.size <= 18446744073709551615 >> 64 - bits

    def ctNullVal(self):
        return CtKind('ctNull', self).ctVal()

    def ctIsMore(self, inner):
        cur = self
        while cur.kind == 7:
            cur = cur.to()
            if cur is inner:
                return True
        return False

    def says(self, letter):
        if self.kind == 11:
            return self.name == letter
        for x in self.of:
            if x.says(letter):
                return True
        return False

    def isNumeric(self):
        return self.kind == 0

    def isAddress(self):
        t = self.there()
        return t.kind == 6 or t.isFnOfC()

    def iterOf(self, throws_):
        put = boolean().function([self], False)
        return nothing().function([put], throws_)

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

    def widens(self, t):
        if self.isSigned() == t.isSigned():
            return self.count <= t.count
        return t.isSigned() and self.count < t.count

    def typeToShape(self, at):
        if self.kind == 6:
            return ptrShape(self.changes, self.to().typeToShape(at), at)
        if self.kind == 7:
            return MaybeOf(of=self.to().typeToShape(at)).asShape(at)
        if self.kind == 9:
            xs = []
            for x in self.of:
                xs.append(x.typeToShape(at))
            return TupleOf(items=xs).asShape(at)
        if self.kind == 8:
            return ArrayOf(count=indexLitExpr(self.count, at), of=self.to().typeToShape(at)).asShape(at)
        if self.kind == 10:
            ps = []
            for x in self.takes():
                ps.append(Param(None, x.typeToShape(at)))
            res = None
            if self.to() is not nothing():
                res = self.to().typeToShape(at)
            return FnOf(Head(params=ps, throws_=self.throws_, result=res)).asShape(at)
        args = []
        for x in self.of:
            args.append(x.typeToShape(at))
        return namedShape(self.name, args, at)

    def behind(self):
        if self.kind == 6:
            return self.to()
        return self

    def isNil(self):
        return self.kind == 7 and self.to().kind == 6


class Form(Struct_):
    _f = {'of': None}

    def __hash__(self):
        return self.hash_()

    def __eq__(self, o):
        return self.same(o)

    def hash_(self):
        t = self.of
        h = (hash(t.name) & 0xffffffff) ^ t.kind
        for x in t.of:
            h = ((h ^ x.id_) * 16777619) & 4294967295
        return (h + (t.count & 4294967295)) & 4294967295

    def same(self, b):
        s = self.of
        t = b.of
        _t_6 = s.kind == t.kind and s.changes == t.changes and s.throws_ == t.throws_ and s.count == t.count and len(s.of) == len(t.of) and s.name == t.name
        if _t_6:
            def _fn_7():
                for i in range(len(s.of)):
                    yield s.of[i] is t.of[i]
            _t_6 = all_(Iter_(_fn_7))
        return _t_6


class Options(Struct_):
    _f = {
        'flags': list,
        'names': None,
        'assets': dict,
        'archives': dict,
        'given': False,
        'files': list,
        'items': list,
        'name': None,
        'to': None,
        'llvm': False
    }
    _vals = {'flags': 0, 'files': 0, 'items': 0}

    def options(self, args):
        i = 0
        while i < len(args):
            arg = args[i]
            if same(arg, b'--flag'):
                if i + 1 >= len(args):
                    raise Thrown_(Err.make(placeOf(b'shiton', 0).error(b'--flag needs a value')))
                i += 1
                self.flags.append(args[i])
            elif same(arg, b'--c'):
                if i + 1 >= len(args):
                    raise Thrown_(Err.make(placeOf(b'shiton', 0).error(b'--c needs a value')))
                i += 1
                try:
                    of = readFile(args[i])
                except Thrown_ as _err_8:
                    e = _err_8.why.copy()
                    saidOf(args[i], e.copy())
                    raise Thrown_(e)
                self.names.add(bytes(of))
                self.given = True
            elif same(arg, b'--name'):
                if i + 1 >= len(args):
                    raise Thrown_(Err.make(placeOf(b'shiton', 0).error(b'--name needs a value')))
                i += 1
                self.name = args[i]
            elif same(arg, b'--llvm'):
                self.llvm = True
            elif same(arg, b'-o'):
                if i + 1 >= len(args):
                    raise Thrown_(Err.make(placeOf(b'shiton', 0).error(b'-o needs a value')))
                i += 1
                self.to = args[i]
            else:
                self.files.append(i)
            i += 1

    def loadArchive(self, path):
        if path in self.archives:
            return
        raw = readFile(path)
        entries = readArchive(path, raw)
        ar = LoadedArchive(path=path, entries=entries)
        self.archives[path] = ar
        for e in ar.entries:
            if e.kind == 2:
                self.names.add(e.data)
                self.given = True
            elif e.kind == 1:
                self.assets[e.name] = e.data

    def raiseAll(self):
        own = [b'go', b'python', b'wasm']
        ends_ = [b'.go', b'.py', b'.wasm']
        made = False
        if len(G.KNOWN) == 0:
            knowAll()
        if (to_ := self.to) is not None:
            for i in range(3):
                if to_.endswith(ends_[i]):
                    raise_(own[i])
                    made = True
            made
            if not made:
                raise Thrown_(Err.make(placeOf(to_, 0).error_2(b'what is made is a .go, .py or .wasm, as its %', b'name ends')))
        if not self.given:
            raise_(b'wasi')
        for flag in self.flags:
            for name in own:
                if flag == name:
                    raise Thrown_(Err.make(wrongFlag(flag, b'the compiler itself says it')))
            if not isFlag(flag):
                raise Thrown_(Err.make(wrongFlag(flag, b'a flag is a name')))
            raise_(flag)

    def parsedArchive(self, ar):
        for e in ar.entries:
            if e.kind == 0 and isBuilt(e.name, e.data):
                p = Parser.make_2(e.name, e.data)
                items = p.file()
                for j in range(len(items)):
                    if fnItem := items[j].is_.get('function'):
                        fnItem.said.fromArchive = True
                    elif glItem := items[j].is_.get('global'):
                        glItem.said.fromArchive = True
                if cv := G.COVERING:
                    cv.counted(filled_4(b'%/%', [pathBase(ar.path), e.name]), items)
                self.items.extend(items)

    def parsed(self, path):
        all_ = readFile(path)
        items = []
        have = False
        items
        all_
        have
        built = isBuilt(path, all_)
        if not built:
            return
        if not have:
            p = Parser.make_2(path, all_)
            items = p.file()
        if built:
            if cv := G.COVERING:
                cv.counted(path, items)
            self.items.extend(items)

    def counts(self, cv):
        said_ = False
        for item in self.items:
            if (g := item.is_.get('global')) and (id_ := g.said.intrinsic) is not None:
                said_ = said_ or id_ == b'cover.hits'
        if not said_:
            raise Thrown_(Err.make(wrongFlag(b'coverage', b'no file says what @intrinsic("cover.hits") is: lib/sk does')))
        if (to_ := self.to) is not None:
            name = orElse(self.name, pathStem(to_))
        else:
            name = b''
        if (to_ := self.to) is not None:
            of = pathExt(pathBase(to_))
        else:
            of = b''
        told = cv.told(name, of, self.flags)
        self.items.extend(told)


class NamesOfC(Struct_):
    _f = {'of': list, 'twice': dict}
    _vals = {'of': 0}

    def add(self, file):
        group = None
        at = 0
        for line in split(file, 10):
            s = rstrip(line)
            while True:
                if len(s) > 2 and s[0] == 34:
                    name = upTo(rest_(s, 1), 34)
                    rest__ = rest_(s, len(name) + 2)
                    if rest__ and rest__[len(rest__) - 1] == 44:
                        rest__ = part_(rest__, 0, len(rest__) - 1)
                    if same(rest__, b': {') or same(rest__, b': ['):
                        group = groupOf(name)
                        break
                    if (which_ := group) is not None:
                        self.put(which_, name, file, at + len(name) + 2, len(rest__))
                break
            at += len(line) + 1

    def put(self, group, name, file, from_, count):
        e = Entry(of=file, from_=from_, count=count, read=None)
        of = self.of[group]
        if (was := of.get(bytes(name))) and was.said() != e.said() and group != 7:
            self.twice[bytes(name)] = True
        of[bytes(name)] = e

    def record(self, name):
        made = Record(name=name, at=nowhere(name))
        layout = Layout(align=1, opaque=True)
        made.layout = layout
        if not (e := self.of[5].get(bytes(rest_(name, 2)))):
            return made
        of = e.json()
        fields = of.copy().must(b'fields').mustArr()
        rooms = []
        for field in fields:
            if not (room := self.room(field.mustArr()[1].copy())):
                return made
            rooms.append(room)
        size = of.copy().must(b'size').count()
        end = 0
        most = 1
        bitStart = []
        bitEnd = []
        for i in range(len(fields)):
            fa = fields[i].copy().mustArr()
            room = rooms[i]
            fname = fa[0].copy().mustStr()
            made.fields.append(Column(nowhere(fname), fa[1].copy().typeOfC().typing()))
            some = len(fa) == 4
            at_ = fa[2].copy().count()
            layout.at.append(at_)
            wide = fa[3].copy().count() if some else 0
            layout.wide.append(wide)
            if some:
                layout.bits.append(fname)
                bitStart.append(at_)
                bitEnd.append(at_ + wide)
            else:
                bitStart.append(at_ * 8)
                bitEnd.append((at_ + room.size) * 8)
            most = max(most, room.align)
            end = (end + room.align - 1) // room.align * room.align
            fits = end == at_ and room.size != 0
            end = end + room.size if fits else size + 1
        for i in range(len(bitStart)):
            if bitEnd[i] > bitStart[i]:
                _out_9 = False
                while True:
                    for j in range(len(bitStart)):
                        if i != j and bitStart[i] < bitEnd[j] and bitStart[j] < bitEnd[i]:
                            layout.overlaps.append(fields[i].copy().mustArr()[0].copy().mustStr())
                            _out_9 = True
                            break
                    if _out_9:
                        break
                    break
        layout.size = size
        layout.align = of.must(b'align').count()
        layout.opaque = False
        layout.plain = len(layout.bits) == 0 and most == layout.align and (end + most - 1) // most * most == size
        return made

    def room(self, j):
        if j.tag == 'str':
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
        arr = j.mustArr()
        kind = arr[0].copy().mustStr()
        if kind == b'struct':
            if not (e := self.of[5].get(arr[1].copy().mustStr())):
                return None
            of = e.json()
            return Room(of.copy().must(b'size').count(), of.must(b'align').count())
        if kind == b'[]':
            if not (of := self.room(arr[2].copy())):
                return None
            return Room(of.size * arr[1].copy().countOf(), of.align)
        return Room(4, 4)

    def find(self, name, from_, until_, at):
        s = rest_(name, 2)
        for group in range(from_, until_):
            if e := self.of[group].get(bytes(s)):
                if bytes(s) in self.twice:
                    raise Thrown_(Err.make(at.error_2(b'two libraries have a c.%, and each its own', bytes(s))))
                return Found(group, e.json())
        return None

    def value(self, name, at):
        got_ = self.find(name, 0, 4, at)
        _got_10 = got_
        if _got_10 is None:
            return self.none(name, at)
        return _got_10

    def none(self, name, at):
        if e := self.of[7].get(bytes(rest_(name, 2))):
            raise Thrown_(Err.make(at.error_5(b'% is %', [name, e.json().mustStr()])))
        raise Thrown_(Err.make(at.error_2(b'C has no %', name)))

    def called(self, name, at):
        got_ = self.find(name, 0, 1, at)
        _got_11 = got_
        if _got_11 is None:
            return self.none(name, at)
        return _got_11

    def typeNamed(self, name, at):
        got_ = self.find(name, 4, 7, at)
        if not (got := got_):
            return self.none(name, at).of.typeOfC()
        if got.group == 4:
            return got.of.copy().typeOfC()
        return structOfC(bytes(rest_(name, 2)))


class Entry(Struct_):
    _f = {'of': b'', 'from_': 0, 'count': 0, 'read': None}
    _vals = {'read': 0}

    def said(self):
        return part(self.of, self.from_, self.count)

    def json(self):
        if of := None if self.read is None else self.read.copy():
            return of
        s = self.said()
        raw = rest_(s, 1) if len(s) > 1 else b'0'
        try:
            of = parseJson(raw)
        except Thrown_:
            fatal(b'shiton: a file of names that is no JSON')
        self.read = of.copy()
        return of


class JsonValue(Union_):
    _tag0 = 'nil'
    _val0 = staticmethod(lambda: ())
    _vals = {'items': 0}

    def must(self, key):
        _got_12 = get(self, key)
        if _got_12 is None:
            fatal(key)
        return _got_12

    def mustArr(self):
        if (a := self.get('items')) is None:
            fatal(b'shiton: expected JSON array')
        return a

    def typeOfC(self):
        if (s := self.get('str')) is not None:
            if s == b'char':
                return int_(4)
            if s == b'void':
                return nothing()
            if s in (b'f32', b'f64'):
                return named(1, s)
            _got_13 = G.PLAIN.get(s)
            if _got_13 is None:
                fatal(b"shiton: a type of C's nobody knows")
            return _got_13
        arr = self.mustArr()
        kind = arr[0].copy().mustStr()
        of = arr[1].copy()
        if kind == b'struct':
            return structOfC(of.mustStr())
        if kind == b'[]':
            return arr[2].copy().typeOfC().array(of.countOf())
        if kind == b'fn':
            takes_ = []
            for x in of.copy().mustArr():
                takes_.append(x.typeOfC())
            return arr[2].copy().typeOfC().functionOfC(takes_, len(arr) > 3)
        to_ = of.typeOfC()
        if to_.kind == 10:
            return to_.maybe()
        return to_.pointer(kind == b'*mut').maybe()

    def mustStr(self):
        _got_14 = self.get('str')
        if _got_14 is None:
            fatal(b'shiton: expected JSON string')
        return _got_14

    def countOf(self):
        if self.tag == 'num':
            return self.count()
        return 0

    def count(self):
        _got_15 = number(self.mustNum())
        if _got_15 is None:
            fatal(b'shiton: a size that is no number')
        return _got_15

    def mustNum(self):
        _got_16 = self.get('num')
        if _got_16 is None:
            fatal(b'shiton: expected JSON number')
        return _got_16

    def isCallable(self, name, at):
        if self.copy().has(b'twice'):
            raise Thrown_(Err.make(at.error_2(b'% comes back twice: no function here does', name)))
        if self.has(b'inline'):
            raise Thrown_(Err.make(at.error_2(b"% is in a header of C's, and in no library", name)))

    def has(self, key):
        return get(self, key) is not None

    def takesOfC(self):
        all_ = Types()
        for param in self.must(b'params').mustArr():
            all_.of.append(param.mustArr()[1].copy().typeOfC())
        return all_

    def symbolOf(self, name):
        if of := get(self, b'symbol'):
            return of.mustStr()
        return name

    def firstField(self):
        if (obj := self.get('obj')) is not None:
            for k, v in list(obj.items()):
                return (k, v)
        fatal(b'shiton: empty JSON object')

    def numeral(self):
        s = self.mustNum()
        below = s[0] == 45
        n = 0
        for b in s:
            if b != 45:
                n = n * 10 + digit(b)
        return signed(below, n)


class LoadedArchive(Struct_):
    _f = {'path': b'', 'entries': list}
    _vals = {'entries': 0}


class Item(Struct_):
    _f = {'at': None, 'first': None, 'is_': lambda: ItemIs()}


class ItemIs(Union_):
    _tag0 = 'function'


class Function(Struct_):
    _f = {
        'types': list,
        'head': None,
        'body': None,
        'foreign': None,
        'said': lambda: Said()
    }
    _vals = {'types': 0, 'said': 0}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('function', self))


class Head(Struct_):
    _f = {'params': list, 'throws_': False, 'result': None}
    _vals = {'params': 0, 'result': 0}

    def headHasArray(self):
        for prm in self.params:
            if (of := None if prm.of is None else prm.of.copy()) and of.shapeHasArray():
                return True
        if (r := None if self.result is None else self.result.copy()) and r.shapeHasArray():
            return True
        return False


class Param(Struct_):
    _f = {'name': None, 'of': None}
    _vals = {'of': 0}


class Shape(Struct_):
    _f = {'at': None, 'is_': lambda: ShapeIs()}
    _vals = {'is_': 0}

    def shapeSame(self, b):
        if (ma := self.is_.get('maybeOf')) and (mb := b.is_.get('maybeOf')):
            return ma.of.shapeSame(mb.of)
        if (pa := self.is_.get('pointerTo')) and (pb := b.is_.get('pointerTo')):
            return pa.changes == pb.changes and pa.of.shapeSame(pb.of)
        if (sa := self.is_.get('sliceOf')) and (sb := b.is_.get('sliceOf')):
            return sa.changes == sb.changes and sa.of.shapeSame(sb.of)
        if (aa := self.is_.get('arrayOf')) and (ab := b.is_.get('arrayOf')):
            return aa.count.exprSame(ab.count) and aa.of.shapeSame(ab.of)
        if (ta := self.is_.get('tupleOf')) and (tb := b.is_.get('tupleOf')):
            return shapesSame(ta.items, tb.items)
        if (fa := self.is_.get('fnOf')) and (fb := b.is_.get('fnOf')):
            ha = fa.head
            hb = fb.head
            if ha.throws_ != hb.throws_ or len(ha.params) != len(hb.params):
                return False
            for i in range(len(ha.params)):
                if not maybeSame(None if ha.params[i].of is None else ha.params[i].of.copy(), None if hb.params[i].of is None else hb.params[i].of.copy()):
                    return False
            return maybeSame(None if ha.result is None else ha.result.copy(), None if hb.result is None else hb.result.copy())
        if (na := self.is_.get('named')) and (nb := b.is_.get('named')):
            return na.name == nb.name and shapesSame(na.args, nb.args)
        return False

    def shapeSubst(self, params, args):
        if len(params) == 0:
            return self.copy()
        if x := self.is_.get('maybeOf'):
            return MaybeOf(of=x.of.shapeSubst(params, args)).asShape(self.at)
        if x := self.is_.get('pointerTo'):
            return PointerTo(changes=x.changes, of=x.of.shapeSubst(params, args)).asShape(self.at)
        if x := self.is_.get('sliceOf'):
            return SliceOf(changes=x.changes, of=x.of.shapeSubst(params, args)).asShape(self.at)
        if x := self.is_.get('arrayOf'):
            return ArrayOf(count=x.count.copy(), of=x.of.shapeSubst(params, args)).asShape(self.at)
        if x := self.is_.get('tupleOf'):
            items = []
            for i in range(len(x.items)):
                items.append(x.items[i].shapeSubst(params, args))
            return TupleOf(items=items).asShape(self.at)
        if x := self.is_.get('fnOf'):
            h = x.head
            ps = []
            for i in range(len(h.params)):
                ps.append(Param(h.params[i].name, maybeSubst(None if h.params[i].of is None else h.params[i].of.copy(), params, args)))
            return FnOf(Head(params=ps, throws_=h.throws_, result=maybeSubst(None if h.result is None else h.result.copy(), params, args))).asShape(self.at)
        if x := self.is_.get('named'):
            if x.args:
                xs = []
                for i in range(len(x.args)):
                    xs.append(x.args[i].shapeSubst(params, args))
                return Named(name=x.name, args=xs).asShape(self.at)
            for i in range(len(params)):
                if x.name == params[i]:
                    return args[i].copy()
        return self.copy()

    def unsafeCastExpr(self, inner, at):
        castTypes = []
        castTypes.append(self)
        castArgs = Args()
        castArgs.of.append(inner)
        castCall = Call(on=None, name=b'cast', types=castTypes, args=castArgs).asExpr(at)
        unsafeBody = Body()
        unsafeBody.steps.append(Break(b'', castCall).asStep(at, at))
        blockBody = Body()
        blockBody.steps.append(Unsafe(unsafeBody).asStep(at, at))
        return Giving(at.atNamed(b'block'), b'', None, blockBody).asExpr(at)

    def shapeHasArray(self):
        if x := self.is_.get('maybeOf'):
            return x.of.shapeHasArray()
        elif x := self.is_.get('pointerTo'):
            return x.of.shapeHasArray()
        elif x := self.is_.get('sliceOf'):
            return x.of.shapeHasArray()
        elif self.is_.tag == 'arrayOf':
            return True
        elif x := self.is_.get('tupleOf'):
            for it in x.items:
                if it.shapeHasArray():
                    return True
            return False
        elif x := self.is_.get('fnOf'):
            return x.head.headHasArray()
        elif x := self.is_.get('named'):
            for a in x.args:
                if a.shapeHasArray():
                    return True
            return False
        while True:
            pass

    def typing(self):
        return Typing('said', self)


class ShapeIs(Union_):
    _tag0 = 'maybeOf'
    _vals = {'fnOf': 0}


class MaybeOf(Struct_):
    _f = {'of': Shape}
    _vals = {'of': 0}

    def asShape(self, at):
        return Shape(at, ShapeIs('maybeOf', self))


class PointerTo(Struct_):
    _f = {'changes': False, 'of': Shape}
    _vals = {'of': 0}

    def asShape(self, at):
        return Shape(at, ShapeIs('pointerTo', self))


class SliceOf(Struct_):
    _f = {'changes': False, 'of': Shape}
    _vals = {'of': 0}

    def asShape(self, at):
        return Shape(at, ShapeIs('sliceOf', self))


class ArrayOf(Struct_):
    _f = {'count': lambda: Expr(), 'of': Shape}
    _vals = {'count': 0, 'of': 0}

    def asShape(self, at):
        return Shape(at, ShapeIs('arrayOf', self))


class Expr(Struct_):
    _f = {'at': None, 'is_': lambda: ExprIs()}
    _vals = {'is_': 0}

    def ending(self):
        if binary := self.is_.get('binary'):
            return binary.right.ending()
        if unary := self.is_.get('unary'):
            return unary.of.ending()
        return self.is_.get('giving')

    def isOf(self):
        if of := self.is_.get('within'):
            return of.of.isOf()
        if (of := self.is_.get('unary')) and of.op == b'not':
            return not of.of.isOf()
        if (of := self.is_.get('binary')) and of.op in (b'and', b'or'):
            left = of.left.isOf()
            right = of.right.isOf()
            if of.op == b'and':
                return left and right
            return left or right
        if (of := self.is_.get('name')) and 46 not in of.name:
            G.FLAGS_ASKED.add(of.name)
            return isRaised(of.name)
        raise Thrown_(Err.make(self.at.error(b'what a file is of are flags, with and, or, not and brackets')))

    def unwrapped(self):
        of = self
        while True:
            if not (inner := of.is_.get('within')):
                return of
            of = inner.of

    def walk(self, look):
        what = look(None, self)
        return what == 2 or what == 0 and self.inner(look)

    def inner(self, look):
        if x := self.is_.get('binary'):
            return x.inner(look)
        elif x := self.is_.get('unary'):
            return x.inner(look)
        elif x := self.is_.get('within'):
            return x.inner(look)
        elif x := self.is_.get('several'):
            return x.inner(look)
        elif x := self.is_.get('listed'):
            return x.inner(look)
        elif x := self.is_.get('gather'):
            return x.inner(look)
        elif x := self.is_.get('field'):
            return x.inner(look)
        elif x := self.is_.get('index'):
            return x.inner(look)
        elif x := self.is_.get('call'):
            return x.inner(look)
        elif x := self.is_.get('lambda'):
            return x.inner(look)
        elif x := self.is_.get('sizeOf'):
            return x.inner(look)
        elif x := self.is_.get('whole'):
            return x.inner(look)
        elif x := self.is_.get('name'):
            return x.inner(look)
        elif x := self.is_.get('literal'):
            return x.inner(look)
        elif x := self.is_.get('giving'):
            return x.inner(look)
        elif x := self.is_.get('make'):
            return x.inner(look)
        while True:
            pass

    def exprSame(self, b):
        if (la := self.is_.get('literal')) and (lb := b.is_.get('literal')):
            return la.text == lb.text
        if (na := self.is_.get('name')) and (nb := b.is_.get('name')):
            return na.name == nb.name
        if (wa := self.is_.get('within')) and (wb := b.is_.get('within')):
            return wa.of.exprSame(wb.of)
        if (ua := self.is_.get('unary')) and (ub := b.is_.get('unary')):
            return ua.op == ub.op and ua.of.exprSame(ub.of)
        if (ba := self.is_.get('binary')) and (bb := b.is_.get('binary')):
            return ba.op == bb.op and ba.left.exprSame(bb.left) and ba.right.exprSame(bb.right)
        return False

    def pathExpr(self, path, at):
        cur = self
        for seg in path:
            cur = Field(of=cur, name=seg).asExpr(at)
        return cur

    def isString(self):
        return self.is_.tag == 'literal' and self.at.kind == 3

    def mentions(self, name):
        return self.walk(lambda s, e: isMention(s, e, name))

    def asGiven(self):
        return Given('said', self)

    def rootOf(self):
        if field := self.is_.get('field'):
            return field.of.rootOf()
        if index := self.is_.get('index'):
            return index.of.rootOf()
        if within := self.is_.get('within'):
            return within.of.rootOf()
        if name := self.is_.get('name'):
            return name.name
        return None

    def isSomewhere(self):
        if self.is_.tag == 'name':
            return True
        if x := self.is_.get('field'):
            return x.of.isSomewhere()
        if x := self.is_.get('within'):
            return x.of.isSomewhere()
        if x := self.is_.get('unary'):
            return x.op == b'*' and x.of.isSomewhere()
        return False


class ExprIs(Union_):
    _tag0 = 'binary'
    _vals = {'sizeOf': 0, 'whole': 0, 'name': 0, 'literal': 0, 'giving': 0}


class Binary(Struct_):
    _f = {'op': b'', 'binds': 0, 'left': Expr, 'right': Expr}
    _vals = {'left': 0, 'right': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('binary', self))

    def inner(self, look):
        return self.left.walk(look) or self.right.walk(look)


class Unary(Struct_):
    _f = {'op': b'', 'of': Expr}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('unary', self))

    def inner(self, look):
        return self.of.walk(look)


class Within(Struct_):
    _f = {'of': Expr}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('within', self))

    def inner(self, look):
        return self.of.walk(look)


class Several(Struct_):
    _f = {'items': list}
    _vals = {'items': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('several', self))

    def inner(self, look):
        return walk(self.items, look)


class Listed(Struct_):
    _f = {'items': list}
    _vals = {'items': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('listed', self))

    def inner(self, look):
        return walk(self.items, look)


class Gather(Struct_):
    _f = {'item': Expr, 'heads': list}
    _vals = {'item': 0, 'heads': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('gather', self))

    def inner(self, look):
        if self.item.walk(look):
            return True
        return len(self.heads) != 0 and self.heads[0].walk(look)


class Step(Struct_):
    _f = {'at': None, 'first': None, 'is_': lambda: StepIs()}
    _vals = {'is_': 0}

    def hasBody(self):
        return self.is_.tag == 'if_' or self.is_.tag == 'for_' or self.is_.tag == 'loop_' or self.is_.tag == 'stepping' or self.is_.tag == 'block_' or self.is_.tag == 'defer_' or self.is_.tag == 'unsafe_' or self.is_.tag == 'otherwise_' or self.is_.tag == 'match_'

    def walk(self, look):
        what = look(self, None)
        return what == 2 or what == 0 and self.inner(look)

    def inner(self, look):
        if x := self.is_.get('if_'):
            return x.inner(look)
        elif x := self.is_.get('for_'):
            return x.inner(look)
        elif x := self.is_.get('loop_'):
            return x.inner(look)
        elif x := self.is_.get('stepping'):
            return x.inner(look)
        elif x := self.is_.get('block_'):
            return x.inner(look)
        elif x := self.is_.get('defer_'):
            return x.inner(look)
        elif x := self.is_.get('unsafe_'):
            return x.inner(look)
        elif x := self.is_.get('break_'):
            return x.inner(look)
        elif x := self.is_.get('yield_'):
            return x.inner(look)
        elif x := self.is_.get('return_'):
            return x.inner(look)
        elif x := self.is_.get('tail_'):
            return x.inner(look)
        elif x := self.is_.get('throw_'):
            return x.inner(look)
        elif x := self.is_.get('const_'):
            return x.inner(look)
        elif x := self.is_.get('names_'):
            return x.inner(look)
        elif x := self.is_.get('assign_'):
            return x.inner(look)
        elif x := self.is_.get('say_'):
            return x.inner(look)
        elif x := self.is_.get('otherwise_'):
            return x.inner(look)
        elif x := self.is_.get('match_'):
            return x.inner(look)
        while True:
            pass

    def valueOf(self):
        if return_ := self.is_.get('return_'):
            return None if return_.value is None else return_.value.copy()
        if break_ := self.is_.get('break_'):
            return None if break_.value is None else break_.value.copy()
        if yield_ := self.is_.get('yield_'):
            return yield_.value.copy()
        if throw_ := self.is_.get('throw_'):
            return throw_.value.copy()
        if cs := self.is_.get('const_'):
            return cs.value.copy()
        if names := self.is_.get('names_'):
            return names.value.copy()
        if assign := self.is_.get('assign_'):
            return assign.value.copy()
        if say := self.is_.get('say_'):
            return say.value.copy()
        return None

    def mentions(self, name):
        return self.walk(lambda s, e: isMention(s, e, name))

    def nameIn(self):
        if names := self.is_.get('names_'):
            return names.names[0].text
        if (assign := self.is_.get('assign_')) and assign.op == b'=' and (name := assign.to.is_.get('name')):
            return name.name
        return b'value'

    def isWhenOpen(self):
        if (of := self.is_.get('if_')) and of.word == b'when':
            if not (other := of.otherwise):
                return True
            return len(other.body.steps) == 1 and other.body.steps[0].isWhenOpen()
        return False


class StepIs(Union_):
    _tag0 = 'if_'
    _vals = {'block_': 0, 'defer_': 0, 'unsafe_': 0, 'break_': 0, 'yield_': 0, 'return_': 0, 'tail_': 0, 'throw_': 0, 'say_': 0}


class If(Struct_):
    _f = {
        'word': b'',
        'name': None,
        'test': Expr,
        'body': None,
        'otherwise': None
    }
    _vals = {'test': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('if_', self))

    def inner(self, look):
        if self.test.walk(look) or self.body.walk(look):
            return True
        if other := self.otherwise:
            return other.body.walk(look)
        return False


class Body(Struct_):
    _f = {'steps': list, 'chains': False}
    _vals = {'steps': 0}

    def walk(self, look):
        for i in range(len(self.steps)):
            if self.steps[i].walk(look):
                return True
        return False

    def direct(self, f, args):
        if len(self.steps) != 1:
            return None
        if not (ret := self.steps[0].is_.get('return_')):
            return None
        if not (expr := None if ret.value is None else ret.value.copy()):
            return None
        counts = []
        for _u_17 in range(len(f.params)):
            counts.append(0)
        last = -1
        _t_21 = expr
        def _fn_18(_u_19, e):
            nonlocal last
            if of := e:
                if of.is_.tag == 'giving' or of.is_.tag == 'lambda' or of.is_.tag == 'gather':
                    return 2
                if (u := of.is_.get('unary')) and u.op == b'&':
                    return 2
                if (b := of.is_.get('binary')) and b.op in (b'and', b'or'):
                    return 2
                if nm := of.is_.get('name'):
                    for i in range(len(f.names)):
                        if (tok := f.names[i]) and tok.text == nm.name:
                            _p_20 = Item_(counts, i)
                            _p_20.v += 1
                            if not args[i].known():
                                if to_i32(i) < last:
                                    return 2
                                last = to_i32(i)
            return 0
        bad = _t_21.walk(_fn_18)
        if bad:
            return None
        for i in range(len(f.params)):
            if not args[i].known() and counts[i] != 1:
                return None
        return expr.copy()

    def yielding(self):
        found = None
        _t_23 = self
        def _fn_22(s, e):
            nonlocal found
            if (step_ := s) and step_.is_.tag == 'yield_':
                found = step_.at
                return 2
            if (of := e) and (of.is_.tag == 'lambda' or of.is_.tag == 'gather'):
                return 1
            return 0
        _t_23.walk(_fn_22)
        return found


class Else(Struct_):
    _f = {'word': None, 'body': None}


class For(Struct_):
    _f = {'names': list, 'of': Expr, 'body': None}
    _vals = {'names': 0, 'of': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('for_', self))

    def inner(self, look):
        return self.of.walk(look) or self.body.walk(look)


class Loop(Struct_):
    _f = {'test': None, 'body': None}
    _vals = {'test': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('loop_', self))

    def inner(self, look):
        return walk_2(None if self.test is None else self.test.copy(), look) or self.body.walk(look)


class Stepping(Struct_):
    _f = {'steps': list, 'body': None}
    _vals = {'steps': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('stepping', self))

    def inner(self, look):
        for i in range(len(self.steps)):
            if self.steps[i].walk(look):
                return True
        return self.body.walk(look)


class Block(Struct_):
    _f = {'name': b'', 'body': None}

    def asStep(self, at, first):
        return Step(at, first, StepIs('block_', self))

    def inner(self, look):
        return self.body.walk(look)


class Deferred(Struct_):
    _f = {'body': None}

    def asStep(self, at, first):
        return Step(at, first, StepIs('defer_', self))

    def inner(self, look):
        return self.body.walk(look)


class Unsafe(Struct_):
    _f = {'body': None}

    def asStep(self, at, first):
        return Step(at, first, StepIs('unsafe_', self))

    def inner(self, look):
        return self.body.walk(look)


class Break(Struct_):
    _f = {'name': b'', 'value': None}
    _vals = {'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('break_', self))

    def inner(self, look):
        return walk_2(None if self.value is None else self.value.copy(), look)


class Yield(Struct_):
    _f = {'value': Expr}
    _vals = {'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('yield_', self))

    def inner(self, look):
        return self.value.walk(look)


class Return(Struct_):
    _f = {'value': None}
    _vals = {'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('return_', self))

    def inner(self, look):
        return walk_2(None if self.value is None else self.value.copy(), look)


class Tail(Struct_):
    _f = {'value': Expr}
    _vals = {'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('tail_', self))

    def inner(self, look):
        return self.value.walk(look)


class Throw(Struct_):
    _f = {'value': Expr}
    _vals = {'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('throw_', self))

    def inner(self, look):
        return self.value.walk(look)


class Const(Struct_):
    _f = {'name': None, 'value': Expr}
    _vals = {'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('const_', self))

    def inner(self, look):
        return self.value.walk(look)


class Names(Struct_):
    _f = {'names': list, 'value': Expr}
    _vals = {'names': 0, 'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('names_', self))

    def inner(self, look):
        return self.value.walk(look)


class Assign(Struct_):
    _f = {'op': b'', 'to': Expr, 'value': Expr}
    _vals = {'to': 0, 'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('assign_', self))

    def inner(self, look):
        return self.to.walk(look) or self.value.walk(look)


class Say(Struct_):
    _f = {'value': Expr}
    _vals = {'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('say_', self))

    def inner(self, look):
        return self.value.walk(look)


class Otherwise(Struct_):
    _f = {'of': Step, 'value': Expr, 'error': None, 'body': None}
    _vals = {'of': 0, 'value': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('otherwise_', self))

    def inner(self, look):
        return self.of.walk(look) or self.body.walk(look)


class Match(Struct_):
    _f = {'of': Expr, 'arms': list}
    _vals = {'of': 0, 'arms': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('match_', self))

    def inner(self, look):
        if self.of.walk(look):
            return True
        for i in range(len(self.arms)):
            if self.arms[i].body.walk(look):
                return True
        return False


class Arm(Struct_):
    _f = {'first': None, 'name': None, 'kind': None, 'body': None}


class Field(Struct_):
    _f = {'of': Expr, 'name': b''}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('field', self))

    def inner(self, look):
        return self.of.walk(look)


class Index(Struct_):
    _f = {'of': Expr, 'index': Expr}
    _vals = {'of': 0, 'index': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('index', self))

    def inner(self, look):
        return self.of.walk(look) or self.index.walk(look)


class Call(Struct_):
    _f = {'on': None, 'name': b'', 'types': list, 'args': None}
    _vals = {'on': 0, 'types': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('call', self))

    def inner(self, look):
        return walk_2(None if self.on is None else self.on.copy(), look) or walk(self.args.of, look)


class Args(Struct_):
    _f = {'of': list, 'under': 0, 'chains': False}
    _vals = {'of': 0}


class Lambda(Struct_):
    _f = {'head': None, 'body': None}

    def asExpr(self, at):
        return Expr(at, ExprIs('lambda', self))

    def inner(self, look):
        return self.body.walk(look)


class SizeOf(Struct_):
    _f = {'of': Shape}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('sizeOf', self))

    def inner(self, _u_24):
        return False


class Whole(Struct_):
    _f = {'of': Shape, 'parts': None}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('whole', self))

    def inner(self, look):
        return self.parts.walk(look)


class Parts(Struct_):
    _f = {'of': list}
    _vals = {'of': 0}

    def walk(self, look):
        for i in range(len(self.of)):
            if walk_2(None if self.of[i].index is None else self.of[i].index.copy(), look) or self.of[i].value.walk(look):
                return True
        return False


class Part(Struct_):
    _f = {'first': None, 'name': b'', 'index': None, 'value': Expr}
    _vals = {'index': 0, 'value': 0}


class Name(Struct_):
    _f = {'name': b''}

    def asExpr(self, at):
        return Expr(at, ExprIs('name', self))

    def inner(self, _u_25):
        return False


class Literal(Struct_):
    _f = {'text': b''}

    def asExpr(self, at):
        return Expr(at, ExprIs('literal', self))

    def inner(self, _u_26):
        return False


class Giving(Struct_):
    _f = {'word': None, 'name': b'', 'of': None, 'body': None}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('giving', self))

    def inner(self, look):
        return self.body.walk(look)


class Make(Struct_):
    _f = {'of': Shape, 'args': None}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('make', self))

    def inner(self, look):
        return walk(self.args.of, look)


class TupleOf(Struct_):
    _f = {'items': list}
    _vals = {'items': 0}

    def asShape(self, at):
        return Shape(at, ShapeIs('tupleOf', self))


class FnOf(Struct_):
    _f = {'head': None}

    def asShape(self, at):
        return Shape(at, ShapeIs('fnOf', self))


class Named(Struct_):
    _f = {'name': b'', 'args': list}
    _vals = {'args': 0}

    def asShape(self, at):
        return Shape(at, ShapeIs('named', self))


class Said(Struct_):
    _f = {
        'cold': False,
        'inline': False,
        'comptime': False,
        'opaque': False,
        'zero': False,
        'nozero': False,
        'entry': False,
        'unsafe_': False,
        'intrinsic': None,
        'errorName': None,
        'errorAt': None,
        'auto_': False,
        'autoThrows': False,
        'fromArchive': False
    }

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


class Struct(Struct_):
    _f = {
        'types': list,
        'fields': list,
        'foreign': None,
        'isUnion': False,
        'said': Said
    }
    _vals = {'types': 0, 'fields': 0, 'said': 0}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('struct_', self))


class Slot(Struct_):
    _f = {'name': None, 'of': Shape}
    _vals = {'of': 0}


class Interface(Struct_):
    _f = {'types': list, 'embeds': list, 'methods': list, 'said': Said}
    _vals = {'types': 0, 'embeds': 0, 'methods': 0, 'said': 0}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('iface', self))


class IfaceMethod(Struct_):
    _f = {'first': None, 'name': None, 'head': None}


class Enum(Struct_):
    _f = {'members': list}
    _vals = {'members': 0}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('enum_', self))


class Member(Struct_):
    _f = {'name': None, 'value': None}
    _vals = {'value': 0}


class Alias(Struct_):
    _f = {'types': list, 'of': Shape, 'said': Said}
    _vals = {'types': 0, 'of': 0, 'said': 0}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('alias', self))


class Global(Struct_):
    _f = {'constant': False, 'value': Expr, 'said': Said}
    _vals = {'value': 0, 'said': 0}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('global', self))


class ConstBlock(Struct_):
    _f = {'body': None}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('constBlock', self))


class Cover(Struct_):
    _f = {
        'files': list,
        'fns': list,
        'all_': list,
        'ids': dict,
        'never': dict,
        'name': b''
    }
    _vals = {'files': 0, 'fns': 0, 'all_': 0}

    def counted(self, path, items):
        file = len(self.files)
        self.files.append(path)
        for item in items:
            if (g := item.is_.get('global')) and (id_ := g.said.intrinsic) is not None and id_ == b'cover.hits':
                return
        for item in items:
            before = len(self.all_)
            self.fns.append(CoverFn(file, item.at.line, item.at.text))
            if f := item.is_.get('function'):
                if body := f.body:
                    body.walk(lambda s, _u_27: self.seen(s))
            elif g := item.is_.get('global'):
                g.value.walk(lambda s, _u_28: self.seen(s))
            if len(self.all_) == before:
                pop_(self.fns)

    def seen(self, s):
        if not (step_ := s):
            return 0
        if of := step_.is_.get('stepping'):
            for i in range(len(of.steps)):
                self.never[of.steps[i].first] = True
        if (of := step_.is_.get('if_')) and of.word == b'when':
            return 0
        if (of := step_.is_.get('say_')) and (call := of.value.unwrapped().is_.get('call')) and call.name == b'assert':
            return 0
        at = step_.first
        if at in self.ids or at in self.never:
            return 0
        self.ids[at] = len(self.all_)
        self.all_.append(CoverAt(len(self.fns) - 1, at.line, at.column, False, False))
        return 0

    def told(self, program, made, flags):
        h = 14695981039346656037
        def _fn_29(o):
            o.out(program).out(made)
            for flag in flags:
                o.outChar(32).out(flag)
            for path in self.files:
                o.nl().out(path)
            for i in range(len(self.all_)):
                x = self.all_[i]
                o.nl().out_2(x.of).outChar(32).out_2(x.line).outChar(32).out_2(x.column)
        text = fmtStr(_fn_29)
        for b in text:
            h = ((h ^ b) * 1099511628211) & 18446744073709551615
        self.name = fmtStr(lambda o: o.out(program).outChar(45).outHex(h, 16))
        nameSrc = fmtStr(lambda o: o.out(b'const COVER_NAME = "').out(self.name).out(b'"\n'))
        p = Parser.make_2(b'coverage', nameSrc)
        items = []
        items.append(coverConstInt(b'COVER_COUNT', self.room(), 1))
        items.append(coverConstInt(b'COVER_BYTES', (self.room() + 7) // 8, 2))
        _t_30 = items
        tmp__18 = p.file()
        _t_30.extend(tmp__18)
        return items

    def room(self):
        if len(self.all_) == 0:
            return 1
        return len(self.all_)

    def said(self):
        def _fn_31(o):
            o.out(b'shiton coverage 1\nname ').out(self.name).out(b'\ncount ').out_2(len(self.all_)).nl()
            i = 0
            for file in range(len(self.files)):
                o.out(b'file ').out(self.files[file]).nl()
                first = True
                of = 0
                while i < len(self.all_) and self.fns[self.all_[i].of].file == file:
                    x = self.all_[i]
                    if first or of != x.of:
                        f = self.fns[x.of]
                        o.out(b'fn ').out_2(f.line).outChar(32).out(f.name).nl()
                    first = False
                    of = x.of
                    o.out(b'at ').out_2(i).outChar(32).out_2(x.line).outChar(32).out_2(x.column).outChar(32).out(x.said()).nl()
                    i += 1
        return fmtStr(_fn_31)


class CoverFn(Struct_):
    _f = {'file': 0, 'line': 0, 'name': b''}


class CoverAt(Struct_):
    _f = {
        'of': 0,
        'line': 0,
        'column': 0,
        'made': False,
        'known': False
    }

    def said(self):
        if self.known:
            return b'2'
        if self.made:
            return b'1'
        return b'0'


class Lexer(Struct_):
    _f = {
        'path': b'',
        'tokens': list,
        'comments': list,
        'depths': list,
        'brackets': list,
        'line': 0,
        'canDot': False,
        'dotComment': None
    }
    _vals = {'tokens': 0, 'comments': 0, 'depths': 0, 'brackets': 0}

    def wrongAt(self, column, what):
        return self.wrongAt_2(column, what, b'')

    def wrongAt_2(self, column, what, s):
        return self.token(0, s, column).error_3(what, quoted(s))

    def token(self, kind, of, column):
        t = Token(kind=kind, text=bytes(of), path=self.path, line=self.line, column=column)
        if kind in (1, 5) and (binds := G.KNOWN.get(bytes(of))) is not None:
            t.binds = binds
            t.word = kind == 1
        return t

    def read(self, line):
        at = while_(line, unnamed_2)
        if at == len(line):
            if len(self.brackets) == 0:
                self.canDot = False
                self.dotComment = None
            return
        if rest_(line, at).startswith(b'//'):
            self.comment(self.token(7, rstrip(rest_(line, at)), at + 1), True)
            if len(self.brackets) == 0:
                self.canDot = False
                self.dotComment = None
            return
        if line[at] == 9:
            raise Thrown_(Err.make(self.wrongAt(at + 1, b'a tab: a line is indented by spaces')))
        if len(self.brackets) == 0:
            if line[at] == 46 and at > self.depths[len(self.depths) - 1]:
                if cm := self.dotComment:
                    raise Thrown_(Err.make(cm.error_2(b'a comment within a continued line: it goes above the %', b'line, or after its end')))
                if self.canDot and self.tokens and self.tokens[len(self.tokens) - 1].kind == 10:
                    del self.tokens[len(self.tokens) - 1:]
                else:
                    self.indented(at)
            else:
                self.indented(at)
        more = 0
        lineComment = None
        while at < len(line):
            s = rest_(line, at)
            column = at + 1 - more
            of = tokenOf(s)
            kind, count = (of.kind, of.count)
            if s[0] == 35:
                raise Thrown_(Err.make(self.wrongAt(column, b'a comment begins with //')))
            if kind == 0:
                raise Thrown_(Err.make(self.wrongAt_2(column, b'no token begins with %', part_(s, 0, count))))
            at += count
            t = self.token(kind, rstrip(part_(s, 0, count)), column)
            if kind == 7:
                self.comment(t, False)
                lineComment = t
            elif kind != 6:
                self.bracket(t)
                self.tokens.append(t)
            if kind in (3, 4):
                more += count - width(part_(s, 0, count))
        if len(self.brackets) == 0:
            last = self.tokens[len(self.tokens) - 1]
            self.canDot = lineComment is None and not last.says(b':')
            self.dotComment = lineComment if not last.says(b':') else None
            self.put(10, len(line) + 1)

    def comment(self, t, own):
        self.comments.append(Comment(t, own))
        if self.brackets:
            raise Thrown_(Err.make(t.error_2(b'a comment within brackets: it goes above the line, or %', b'after its end')))

    def indented(self, at):
        if at > self.depths[len(self.depths) - 1]:
            self.depths.append(at)
            self.put(8, 1)
        while at < self.depths[len(self.depths) - 1]:
            del self.depths[len(self.depths) - 1:]
            self.put(9, 1)
        if at != self.depths[len(self.depths) - 1]:
            raise Thrown_(Err.make(self.wrongAt(at + 1, b'a line as deep as none before it')))

    def put(self, kind, column):
        self.tokens.append(self.token(kind, b'', column))

    def bracket(self, t):
        if t.kind != 5 or len(t.text) != 1:
            return
        b = indexAt(t.text, 0).v
        if b in (40, 91, 123):
            self.brackets.append(t)
        elif b in (41, 93, 125):
            if b == 41:
                opens = b'('
            elif b == 93:
                opens = b'['
            else:
                opens = b'{'
            if (open_ := pop_(self.brackets)) and open_.text == opens:
                return
            raise Thrown_(Err.make(t.error_3(b'% closes nothing', quoted(t.text))))


class Comment(Struct_):
    _f = {'token': None, 'own': False}


class TokSpan(Struct_):
    _f = {'kind': 0, 'count': 0}


class Parser(Struct_):
    _f = {
        'tokens': list,
        'comments': list,
        'i': 0,
        'inside': 0,
        'blocks': list,
        'others': 0,
        'inIf': False
    }
    _vals = {'tokens': 0, 'comments': 0, 'blocks': 0}

    @classmethod
    def make(cls, l):
        self = cls()
        self.takeOver(l)
        return self

    @classmethod
    def make_2(cls, path, of):
        self = cls()
        self.takeOver(lex(path, of))
        for x in self.comments:
            if x.token.line > 1 and begins(x.token.text, b'// sk:build'):
                raise Thrown_(Err.make(x.token.error_2(b'% is what a file begins with', b'// sk:build')))
        return self

    def takeOver(self, l):
        swap_(self.tokens, l.tokens)
        swap_(self.comments, l.comments)

    def expression(self):
        return self.expression_2(1, False)

    def expression_2(self, least, gives):
        at = self.now()
        left = Unary(op=at.text, of=self.expression_2(3, gives)).asExpr(at) if self.takes(b'not') else self.unary(gives)
        while True:
            if gives and self.ended():
                return left
            op = self.now()
            shifts = op.says(b'>') and self.ahead(1).says(b'>') and op.touch(self.ahead(1))
            binds = 8 if shifts else op.binds
            if binds < least:
                return left
            self.i += 2 if shifts else 1
            word = b'>>' if shifts else op.text
            right = self.expression_2(binds + 1, gives)
            left = Binary(op=word, binds=binds, left=left, right=right).asExpr(op)
            if binds == 4 and self.now().binds == 4:
                raise Thrown_(Err.make(self.now().error(b'a comparison of a comparison: say which with and')))

    def now(self):
        return self.tokens[self.i]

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
                raise Thrown_(Err.make(at.error_2(b'no block is here: one that gives a value is the last %', b'of what something is given, x = a + block:')))
            return self.giving(at)
        return self.postfix(self.primary())

    def giving(self, at):
        name = b'' if self.sees(b':') or self.sees(b'->') or self.now().isHeader() else self.name().text
        of = None
        if self.takes(b'->'):
            of = self.shape()
        return Giving(at, name, of, self.within(name, True)).asExpr(at)

    def name(self):
        t = self.now()
        if t.says(b'c'):
            raise Thrown_(Err.make(t.error_2(b"c is what all of C's is said by, c.open: another name is %", b'needed here')))
        if t.kind != 1 or t.word:
            raise Thrown_(Err.make(t.error_3(b'a name is needed here, not %', t.said())))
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
            items = []
            items.append(self.shape())
            while self.takes(b','):
                items.append(self.shape())
            self.need(b')')
            if len(items) == 1:
                return items[0].copy()
            return TupleOf(items=items.copy()).asShape(at)
        if self.takes(b'['):
            if self.takes(b']'):
                changes = self.takes(b'mut')
                return SliceOf(changes=changes, of=self.shape()).asShape(at)
            count = self.expression()
            self.need(b']')
            return ArrayOf(count=count, of=self.shape()).asShape(at)
        if self.takes(b'fn'):
            return FnOf(self.head(False, True)).asShape(at)
        args = []
        if self.sees(b'c'):
            name = self.ofC()
            while self.takes(b'.'):
                name = filled_3(b'%.%', name, self.member().text)
            return Named(name=name, args=args).asShape(at)
        name = self.name()
        if self.takes(b'<'):
            args = self.shapes()
        return Named(name=name.text, args=args).asShape(at)

    def need(self, what):
        t = self.now()
        if not self.takes(what):
            raise Thrown_(Err.make(t.error_4(b'% is needed here, not %', quoted(what), t.said())))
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
            head.params.append(param)
            if not self.sees(b')'):
                self.need(b',')
        head.throws_ = self.takes(b'throws')
        if self.takes(b'->'):
            head.result = self.shape()
        return head

    def ahead(self, count):
        return self.tokens[min(self.i + count, len(self.tokens) - 1)]

    def ofC(self):
        if not self.ahead(1).says(b'.'):
            self.name()
        self.i += 2
        return filled_2(b'c.%', self.member().text)

    def member(self):
        if self.now().kind != 1:
            return self.name()
        self.i += 1
        return self.tokens[self.i - 1]

    def shapes(self):
        all_ = []
        all_.append(self.shape())
        while self.takes(b','):
            all_.append(self.shape())
        self.need(b'>')
        return all_

    def within(self, name, gives):
        if gives or name and name != b'_':
            self.blocks.append(Around(name, gives))
            body = self.under(True, gives)
            pop_(self.blocks)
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
                body.steps.append(self.statement(False))
            self.inIf = was
            return
        if self.over() or not over and not self.now().isHeader():
            raise Thrown_(Err.make(self.now().error_4(b"':' is needed here, not %%", self.now().said(), b'' if self.over() else b': what goes on from this begins with a word, as block _ is')))
        body.chains = True
        chained = not other or not self.sees(b'if') and not self.sees(b'when')
        body.steps.append(self.statement(chained))

    def begins(self):
        if self.inside != 0:
            raise Thrown_(Err.make(self.now().error_2(b'no block is in brackets: what a function does there goes on %', b'from it, fn(x) return x, or it is under the call, f fn(x):')))
        if not self.takes_2(10):
            raise Thrown_(Err.make(self.now().error(b'a block begins on the next line')))
        if not self.takes_2(8):
            raise Thrown_(Err.make(self.now().error(b'a block is needed here, deeper than what it is of')))

    def takes_2(self, kind):
        if self.now().kind != kind:
            return False
        self.i += 1
        return True

    def statement(self, chained):
        at = self.now()
        if self.takes(b'if') or self.takes(b'when'):
            return self.condition(at, chained)
        if self.takes(b'match'):
            return self.matching(at)
        if self.takes(b'for'):
            body = Body()
            head_ = self.through(body)
            self.fill(body, False, False)
            return head_
        if self.takes(b'while'):
            test = self.expression()
            loop_ = Loop(test=test, body=self.under(False, False))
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
            self.others = len(self.blocks)
            body = self.under(True, False)
            self.others = others
            return Deferred(body).asStep(at, at)
        if self.takes(b'unsafe'):
            return Unsafe(self.under(True, False)).asStep(at, at)
        if self.takes(b'break'):
            return self.leaving(at)
        if self.takes(b'yield'):
            of = self.apart(at)
            return self.otherwise(Yield(of.copy()).asStep(at, at), of)
        if self.takes(b'return'):
            of = None
            if not self.over():
                of = self.apart(at)
            return self.otherwise(Return(None if of is None else of.copy()).asStep(at, at), of)
        if self.takes(b'tail'):
            of = self.expression()
            self.ends()
            if of.is_.tag != 'call':
                raise Thrown_(Err.make(at.error(b'tail is of a call')))
            return Tail(of).asStep(at, at)
        if self.takes(b'throw'):
            of = self.apart(at)
            return self.otherwise(Throw(of.copy()).asStep(at, at), of)
        if self.takes(b'const'):
            name = self.name()
            if self.takes(b':'):
                raise Thrown_(Err.make(self.tokens[self.i - 1].error(b'a const has no : T: say const x = T(...)')))
            self.need(b'=')
            of = self.value()
            self.end()
            return Const(name=name, value=of).asStep(name, at)
        if at.kind == 1 and self.ahead(1).says(b':') and self.ahead(2).kind != 10:
            raise Thrown_(Err.make(self.ahead(1).error_5(b'say % = T(), not %: T', [at.text, at.text])))
        left = self.given(self.expression())
        if self.sees(b',') and self.inside == 0:
            return self.names(left, at)
        op = self.now()
        if self.ended() or not op.isAssign():
            return self.otherwise(Say(left.copy()).asStep(at, at), left.copy())
        self.i += 1
        of = self.value() if op.text == b'=' else self.expression_2(1, True)
        return self.otherwise(Assign(op=op.text, to=left, value=of.copy()).asStep(op, at), of)

    def condition(self, at, chained):
        body = Body()
        head_ = self.tested(body)
        was = self.inIf
        self.inIf = not chained and not self.sees(b':') and not self.now().isBodyHeader()
        self.fill(body, False, False)
        self.inIf = was
        other = self.now()
        if not other.says(b'else'):
            return head_
        if chained or body.chains and body.steps[0].hasBody():
            raise Thrown_(Err.make(other.error_2(b'an else after headers in a row: of which? Give the if a %', b'block of its own')))
        self.i += 1
        if if_ := head_.is_.get('if_'):
            if_.otherwise = Else(other, self.under(True, True))
        return head_

    def tested(self, body):
        at = self.tokens[self.i - 1]
        name = None
        if self.now().kind == 1 and self.ahead(1).says(b'='):
            name = self.name()
            self.need(b'=')
            if at.says(b'when'):
                raise Thrown_(Err.make(at.error(b'a when names nothing: what it asks the compiler knows')))
        return If(word=at.text, name=name, test=self.expression(), body=body, otherwise=None).asStep(at, at)

    def matching(self, at):
        made = Match(of=self.expression(), arms=[])
        was = self.inIf
        self.need(b':')
        self.inIf = False
        self.begins()
        while not self.takes_2(9):
            first = self.name()
            name = None
            kind = first
            if self.takes(b'='):
                name = first
                kind = self.name()
            if not self.sees(b':'):
                raise Thrown_(Err.make(self.now().error_3(b"':' is needed here, not %", self.now().said())))
            made.arms.append(Arm(first, name, kind, self.under(False, False)))
        self.inIf = was
        return made.asStep(at, at)

    def through(self, body):
        at = self.tokens[self.i - 1]
        names = []
        names.append(self.name())
        while self.takes(b','):
            names.append(self.name())
        self.need(b'in')
        of = self.expression()
        return For(names=names, of=of, body=body).asStep(at, at)

    def stepping(self):
        steps = []
        while len(steps) == 0 or self.takes(b','):
            first = self.now()
            of = self.expression()
            op = self.now()
            if op.isAssign():
                self.i += 1
                given = Assign(op=op.text, to=of.copy(), value=self.expression())
                steps.append(given.asStep(op, first))
            else:
                steps.append(Say(of).asStep(first, first))
        return steps.copy()

    def leaving(self, at):
        named = self.now().kind == 1 and self.around(self.now().text) is not None
        nameless = self.around(b'') is not None
        i = len(self.blocks)
        while i > self.others and not named and not nameless:
            i -= 1
            if self.blocks[i].gives:
                raise Thrown_(Err.make(at.error_4(b'this block has a name, and its break says it: break %, %', self.blocks[i].name, b'and what it gives')))
        name = self.name().text if named or not nameless else b''
        if of := self.around(name):
            gives = of.gives
        else:
            gives = False
        if not gives:
            self.ends()
            return Break(name, None).asStep(at, at)
        if self.over():
            raise Thrown_(Err.make(at.error(b'this break gives no value, and its block is one')))
        of = self.apart(at)
        return self.otherwise(Break(name, of.copy()).asStep(at, at), of)

    def around(self, name):
        i = len(self.blocks)
        while i > self.others:
            i -= 1
            if self.blocks[i].name == name:
                return self.blocks[i]
        return None

    def ends(self):
        if not self.over():
            what = b'what a function in brackets does' if self.inside > 0 else b'a line'
            raise Thrown_(Err.make(self.now().error_4(b'% ends here, not with %', what, self.now().said())))
        self.takes_2(10)

    def over(self):
        if self.now().kind == 10:
            return True
        if self.inIf and self.sees(b'else'):
            return True
        return self.inside > 0 and (self.sees(b')') or self.sees(b']') or self.sees(b','))

    def apart(self, at):
        of = self.value()
        if last := of.ending():
            raise Thrown_(Err.make(last.word.error_4(b'each way of a block may % by itself: there is no value %', at.text, b'for it to give')))
        return of.copy()

    def value(self):
        if self.sees(b'fn'):
            return self.made()
        at = self.now()
        i = self.i
        addr = self.takes(b'&')
        shapeAt = self.now()
        of = None
        _t_33 = self
        def _fn_32():
            nonlocal of
            of = self.shape()
            return self.sees(b':') and self.fields()
        right = _t_33.tried(_fn_32)
        if (shape := None if of is None else of.copy()) and right:
            self.need(b':')
            self.begins()
            parts = self.parts()
            whole = Whole(shape, parts).asExpr(shapeAt)
            if addr:
                return Unary(op=b'&', of=whole).asExpr(at)
            return whole
        self.i = i
        return self.given(self.expression_2(1, True))

    def made(self):
        at = self.need(b'fn')
        head = self.head(True, False)
        others = self.others
        self.others = len(self.blocks)
        body = self.under(True, True)
        self.others = others
        return Lambda(head=head, body=body).asExpr(at)

    def fields(self):
        if self.ahead(1).kind != 10 or self.ahead(2).kind != 8:
            return True
        i = 3
        deep = 0
        if self.ahead(i).says(b'['):
            _out_34 = False
            while True:
                while self.ahead(i).kind != 10:
                    deep += 1 if self.ahead(i).says(b'[') else 0
                    deep -= 1 if self.ahead(i).says(b']') else 0
                    if deep == 0:
                        _out_34 = True
                        break
                    i += 1
                if _out_34:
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
            parts.of.append(Part(first, name, index, self.value()))
            self.end()
        return parts

    def end(self):
        if not self.ended():
            self.ends()

    def ended(self):
        kind = self.tokens[self.i - 1].kind
        return kind in (10, 9)

    def given(self, call):
        chains = self.sees(b'fn')
        if not chains and not self.sees(b':'):
            return call
        made = call.copy()
        types = []
        while True:
            if name := call.is_.get('name'):
                args = Args()
                made = Call(on=None, name=name.name, types=types.copy(), args=args).asExpr(call.at)
                _gives_35 = args
                break
            elif field := call.is_.get('field'):
                args = Args()
                on = field.of.copy()
                made = Call(on=on, name=field.name, types=types, args=args).asExpr(call.at)
                _gives_35 = args
                break
            elif other := call.is_.get('call'):
                _gives_35 = other.args
                break
            elif u := call.is_.get('unary'):
                if u.op == b'&' and (other := u.of.is_.get('call')):
                    _gives_35 = other.args
                    break
                return call
            return call
        args = _gives_35
        was = len(args.of)
        if chains:
            args.of.append(self.value())
        else:
            self.need(b':')
            self.begins()
            while not self.takes_2(9):
                args.of.append(self.value())
                self.end()
        args.under = len(args.of) - was
        args.chains = chains
        return made

    def otherwise(self, of, says):
        if not (value := says):
            self.end()
            return of
        if self.ended() or self.inIf or not self.takes(b'else'):
            self.end()
            return of
        error = None
        then = self.ahead(1)
        if self.now().kind == 1 and not self.now().word and (then.says(b':') or then.kind == 1 and then.binds == 0):
            error = self.name()
        body = self.under(True, False)
        return Otherwise(of=of.copy(), value=value, error=error, body=body).asStep(of.first, of.first)

    def names(self, left, at):
        all_ = []
        all_.append(left)
        while self.takes(b','):
            all_.append(self.expression())
        names = []
        for e in all_:
            if e.is_.tag != 'name':
                raise Thrown_(Err.make(e.at.error(b'a value of several is given to names')))
            names.append(e.at)
        self.need(b'=')
        of = self.value()
        return self.otherwise(Names(names=names, value=of.copy()).asStep(at, at), of)

    def primary(self):
        at = self.now()
        if at.kind in (2, 4, 3) or at.says(b'true') or at.says(b'false') or at.says(b'null'):
            self.i += 1
            return Literal(at.text).asExpr(at)
        if self.takes(b'sizeof'):
            self.need(b'(')
            of = self.shape()
            self.need(b')')
            return SizeOf(of).asExpr(at)
        if self.sees(b'('):
            of = None
            _t_37 = self
            def _fn_36():
                nonlocal of
                sh = self.shape()
                of = sh.copy()
                return sh.is_.tag == 'tupleOf' and self.sees(b'(')
            right = _t_37.tried(_fn_36)
            if (shape := None if of is None else of.copy()) and right:
                return Make(of=shape, args=self.args()).asExpr(at)
            self.need(b'(')
            first = self.argument()
            if self.sees(b'for'):
                gathered = self.gathered(first.copy())
                self.need(b')')
                return gathered
            if self.takes(b')'):
                return Within(of=first).asExpr(at)
            several = Several()
            several.items.append(first)
            while self.takes(b','):
                several.items.append(self.argument())
            self.need(b')')
            return several.asExpr(at)
        if self.sees(b'['):
            of = None
            _t_39 = self
            def _fn_38():
                nonlocal of
                of = self.shape()
                return self.sees(b'(')
            right = _t_39.tried(_fn_38)
            if (shape := None if of is None else of.copy()) and right:
                return Make(of=shape, args=self.args()).asExpr(at)
            self.need(b'[')
            list_ = Listed()
            while not self.takes(b']'):
                list_.items.append(self.argument())
                if self.sees(b'for'):
                    raise Thrown_(Err.make(self.now().error_2(b'[a, b] is an array of so many: what comes of a for %', b'is made a list of by its type, Vec(x for x in y)')))
                if not self.sees(b']'):
                    self.need(b',')
            return list_.asExpr(at)
        if self.sees(b'?'):
            of = self.shape()
            return Make(of=of, args=self.args()).asExpr(at)
        if self.sees(b'c'):
            return Name(self.ofC()).asExpr(at)
        if self.sees(b'sk'):
            return Name(self.flag()).asExpr(at)
        if self.sees(b'{'):
            raise Thrown_(Err.make(at.error(b'a value has no braces: T(a, b), or T: and its fields under it')))
        return Name(self.name().text).asExpr(at)

    def args(self):
        args = Args()
        self.need(b'(')
        while not self.takes(b')'):
            args.of.append(self.argument())
            if self.sees(b'for'):
                if len(args.of) > 1:
                    raise Thrown_(Err.make(self.now().error_2(b'what a for gives is in brackets of its own when it %', b'is not all that is given: f(a, (x for x in y))')))
                _t_40 = self.gathered(args.of[0].copy())
                args.of[0].set(_t_40)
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
        return made

    def gathered(self, item):
        all_ = Gather(item=item.copy())
        token = self.now()
        under = None
        while not self.sees(b')'):
            head = self.now()
            body = Body()
            if self.takes(b'for'):
                head_ = self.through(body)
            elif self.takes(b'if'):
                head_ = self.tested(body)
            else:
                raise Thrown_(Err.make(head.error_6(b'what a for gives goes on with a for or an if, or ends: % %', b"')' is needed here, not", head.said())))
            all_.heads.append(head_.copy())
            if around := under:
                around.steps.append(head_)
                around.chains = True
            under = body
        if last := under:
            last.steps.append(Yield(item).asStep(token, token))
        return all_.asExpr(token)

    def flag(self):
        if not self.ahead(1).says(b'.'):
            raise Thrown_(Err.make(self.now().error(b'sk is what the flags of the compiler are said by, sk.wasm')))
        self.i += 2
        name = self.name().text
        G.FLAGS_ASKED.add(name)
        return filled_2(b'sk.%', name)

    def postfix(self, first):
        left = first
        while True:
            at = self.now()
            if self.takes(b'.'):
                name = self.member()
                types = []
                if self.explicit(types) or self.sees(b'('):
                    left = self.called(left, name.text, types.copy(), name)
                else:
                    left = Field(of=left, name=name.text).asExpr(name)
            elif self.takes(b'['):
                index = self.argument()
                self.need(b']')
                left = Index(of=left, index=index).asExpr(at)
            elif name := left.is_.get('name'):
                types = []
                if not self.explicit(types) and not self.sees(b'('):
                    return left
                left = self.called(None, name.name, types.copy(), left.at)
            else:
                return left

    def explicit(self, types):
        if not self.sees(b'<'):
            return False
        _t_42 = self
        def _fn_41():
            self.need(b'<')
            all_ = self.shapes()
            swap_(types, all_)
            return self.sees(b'(') or self.sees(b':') or self.sees(b'fn')
        return _t_42.tried(_fn_41)

    def called(self, on, name, types, at):
        args = self.args() if self.sees(b'(') else Args()
        return Call(on=on, name=name, types=types, args=args).asExpr(at)

    def file(self):
        items = []
        while self.now().kind != 11:
            items.append(self.item())
        return items

    def item(self):
        first = self.now()
        noted = self.attributes()
        at = self.now()
        if self.takes(b'fn'):
            name = self.name()
            types = self.letters()
            head = self.head(True, True)
            if (word := noted.copy().typeAttr()) is not None:
                raise Thrown_(Err.make(at.error_3(b'@% is of a struct', word)))
            if noted.comptime:
                raise Thrown_(Err.make(at.error(b'@comptime is of a struct or union')))
            if noted.errorName is not None:
                raise Thrown_(Err.make(at.error(b'@error is of a struct, union or type')))
            foreign = None
            if self.now().kind == 10 or self.now().kind == 11:
                foreign = noted.intrinsic
            if foreign is not None:
                if (word := noted.copy().fnAttr()) is not None:
                    raise Thrown_(Err.make(at.error_3(b'@% is of a function that is written here', word)))
            elif noted.entry and noted.intrinsic is not None:
                raise Thrown_(Err.make(at.error(b'@entry is not an @intrinsic')))
            if noted.entry and noted.unsafe_:
                raise Thrown_(Err.make(at.error(b'@entry is not @unsafe')))
            if noted.cold and noted.inline:
                raise Thrown_(Err.make(at.error_2(b'@cold keeps a function out of who calls it, and %', b'@inline puts it there')))
            body = None
            if foreign is not None:
                self.ends()
            else:
                body = self.under(True, True)
            made = Function(types=types, head=head, body=body, foreign=foreign, said=noted.copy())
            return made.asItem(name, first)
        if self.takes(b'struct'):
            if (word := noted.copy().fnAttr()) is not None:
                raise Thrown_(Err.make(at.error_3(b'@% is of a function', word)))
            if noted.unsafe_:
                raise Thrown_(Err.make(at.error(b'@unsafe is of a function')))
            return self.struct_(first, at, False, noted)
        if self.takes(b'union'):
            if (word := noted.copy().fnAttr()) is not None:
                raise Thrown_(Err.make(at.error_3(b'@% is of a function', word)))
            if noted.unsafe_:
                raise Thrown_(Err.make(at.error(b'@unsafe is of a function')))
            return self.struct_(first, at, True, noted)
        if self.takes(b'interface'):
            if (word := noted.copy().fnAttr()) is not None:
                raise Thrown_(Err.make(at.error_3(b'@% is of a function', word)))
            if noted.unsafe_:
                raise Thrown_(Err.make(at.error(b'@unsafe is of a function')))
            if (word := noted.copy().typeAttr()) is not None:
                raise Thrown_(Err.make(at.error_3(b'@% is of a struct', word)))
            if noted.comptime:
                raise Thrown_(Err.make(at.error(b'@comptime is of a struct or union')))
            if noted.intrinsic is not None:
                raise Thrown_(Err.make(at.error(b'@intrinsic is not of an interface')))
            if noted.errorName is not None:
                raise Thrown_(Err.make(at.error(b'@error is of a struct, union or type')))
            return self.iface_(first, at, noted)
        if (word := noted.copy().typeAttr()) is not None:
            raise Thrown_(Err.make(at.error_3(b'@% is of a struct', word)))
        if noted.comptime:
            raise Thrown_(Err.make(at.error(b'@comptime is of a struct or union')))
        if (word := noted.copy().fnAttr()) is not None:
            raise Thrown_(Err.make(at.error_3(b'@% is of a function', word)))
        if noted.unsafe_:
            raise Thrown_(Err.make(at.error(b'@unsafe is of a function')))
        if self.takes(b'enum'):
            if noted.intrinsic is not None:
                raise Thrown_(Err.make(at.error(b'@intrinsic is not of an enum')))
            if noted.errorName is not None:
                raise Thrown_(Err.make(at.error(b'@error is of a struct, union or type')))
            members = []
            self.need(b':')
            self.begins()
            while not self.takes_2(9):
                name = self.name()
                value = None
                if self.takes(b'='):
                    value = self.expression()
                members.append(Member(name, value))
                self.ends()
            return Enum(members=members).asItem(at, first)
        if self.takes(b'type'):
            if noted.intrinsic is not None:
                raise Thrown_(Err.make(at.error(b'@intrinsic is not of a type alias')))
            name = self.name()
            types = self.letters()
            self.need(b'=')
            of = self.shape()
            self.ends()
            return Alias(types=types, of=of, said=noted).asItem(name, first)
        if self.takes(b'const') or self.takes(b'var'):
            constant = at.says(b'const')
            if constant and noted.intrinsic is not None:
                raise Thrown_(Err.make(at.error(b'@intrinsic is not of a const')))
            if noted.errorName is not None:
                raise Thrown_(Err.make(at.error(b'@error is of a struct, union or type')))
            if constant and self.sees(b':'):
                return ConstBlock(body=self.under(False, False)).asItem(at, first)
            name = self.name()
            if self.takes(b':'):
                word = b'const' if constant else b'var'
                raise Thrown_(Err.make(self.tokens[self.i - 1].error_5(b'say % % = T(), not % %: T', [word, name.text, word, name.text])))
            self.need(b'=')
            value = self.value()
            self.end()
            return Global(constant=constant, value=value, said=noted).asItem(name, first)
        if at.says(b'when'):
            raise Thrown_(Err.make(at.error_2(b'a when is in a function: which files are of a program %', b'their first lines say, // sk:build')))
        raise Thrown_(Err.make(at.error_7([b'a file is of functions, structs, unions, enums, types, consts ', b'and vars, not %'], at.said())))

    def attributes(self):
        noted = Said()
        while self.takes(b'@'):
            what = self.member()
            name = what.text
            if name == b'cold' and noted.cold or name == b'inline' and noted.inline or name == b'comptime' and noted.comptime or name == b'opaque' and noted.opaque or name == b'zero' and noted.zero or name == b'nozero' and noted.nozero or name == b'entry' and noted.entry or name == b'unsafe' and noted.unsafe_ or name == b'intrinsic' and noted.intrinsic is not None or name == b'error' and noted.errorName is not None:
                raise Thrown_(Err.make(what.error_3(b'@% is said twice', name)))
            if name == b'cold':
                noted.cold = True
            elif name == b'inline':
                noted.inline = True
            elif name == b'comptime':
                noted.comptime = True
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
                if self.now().kind != 3:
                    raise Thrown_(Err.make(self.now().error(b'@intrinsic takes a string')))
                noted.intrinsic = self.now().string()
                self.i += 1
                self.need(b')')
            elif name == b'error':
                self.need(b'(')
                if self.now().kind != 3:
                    raise Thrown_(Err.make(self.now().error(b'@error takes a string')))
                noted.errorName = self.now().string()
                noted.errorAt = self.now()
                self.i += 1
                self.need(b')')
            else:
                raise Thrown_(Err.make(what.error_3(b'no attribute %', name)))
            self.ends()
        return noted

    def letters(self):
        types = []
        if not self.takes(b'<'):
            return types
        _out_43 = False
        while True:
            while True:
                name = self.name()
                letter = name.text
                if len(letter) != 1 or letter[0] < 65 or letter[0] > 90:
                    raise Thrown_(Err.make(name.error(b'a type that something is of is one capital letter')))
                types.append(name.text)
                if not self.takes(b','):
                    _out_43 = True
                    break
            if _out_43:
                break
            break
        self.need(b'>')
        return types

    def struct_(self, first, at, isUnion, noted):
        name = self.name()
        types = self.letters()
        fields = []
        foreign = None
        if not isUnion and not self.sees(b':'):
            foreign = noted.intrinsic
        if foreign is not None:
            if noted.opaque:
                raise Thrown_(Err.make(at.error(b'@opaque is of a struct that is written here')))
            if noted.nozero:
                raise Thrown_(Err.make(at.error(b'@nozero is of a struct that is written here')))
            self.ends()
        elif not self.sees(b':'):
            if isUnion and noted.intrinsic is None:
                raise Thrown_(Err.make(at.error(b'a union needs variants')))
            if noted.opaque:
                raise Thrown_(Err.make(at.error(b'@opaque is of a struct that is written here')))
            if noted.zero:
                raise Thrown_(Err.make(at.error(b'@zero is of an @intrinsic struct without fields')))
            self.ends()
        else:
            if noted.zero:
                raise Thrown_(Err.make(at.error(b'@zero is of an @intrinsic struct without fields')))
            self.need(b':')
            self.begins()
            while not self.takes_2(9):
                part = self.name()
                self.need(b':')
                fields.append(Slot(part, self.shape()))
                self.ends()
        made = Struct(types=types, fields=fields.copy(), foreign=foreign, isUnion=isUnion, said=noted)
        return made.asItem(name, first)

    def iface_(self, first, _u_44, noted):
        name = self.name()
        types = self.letters()
        embeds = []
        methods = []
        self.need(b':')
        self.begins()
        while not self.takes_2(9):
            fnTok = self.now()
            if self.takes(b'fn'):
                mname = self.name()
                head = self.head(True, True)
                methods.append(IfaceMethod(fnTok, mname, head))
                self.ends()
            else:
                embeds.append(self.shape())
                self.ends()
        return Interface(types=types, embeds=embeds, methods=methods, said=noted).asItem(name, first)


class Around(Struct_):
    _f = {'name': b'', 'gives': False}


class Program(Struct_):
    _f = {
        'names': None,
        'assets': None,
        'records': dict,
        'aliases': dict,
        'globals_': dict,
        'functions': dict,
        'errVariants': list,
        'fielded': dict,
        'zeros': dict,
        'known': dict,
        'behind': dict,
        'seenBehind': list,
        'soundDepth': 0,
        'within': list,
        'closures': dict,
        'intFn': dict,
        'intRecord': dict,
        'intGlobal': dict,
        'entry': None,
        'initActs': list,
        'initVars': list,
        'initFn': None,
        'all_': list,
        'waiting': list,
        'pending': list,
        'pendingThrows': list,
        'probe': None,
        'checked': 0,
        'count': 0,
        'inlineDepth': 0,
        'spanOk': False,
        'mspanOk': False,
        'strOk': False,
        'madeBaseConstructs': False,
        'litPools': None,
        'ctorCacheCount': 0,
        'ctorRecIndexed': 0,
        'ctorGenericZero': list,
        'ctorByRec': dict,
        'ctorTypeCache': dict,
        'ctorRecOpenCache': dict,
        'ctorRecClosedCache': dict,
        'ctfe': None
    }
    _vals = {'errVariants': 0, 'seenBehind': 0, 'within': 0, 'initActs': 0, 'initVars': 0, 'all_': 0, 'waiting': 0, 'pending': 0, 'pendingThrows': 0, 'ctorGenericZero': 0}

    def registerLitPools(self, lp):
        self.litPools = lp
        if len(lp.ints) > 0:
            at = nowhere(b'__sk_ints')
            self.globals_[b'__sk_ints'] = Global_(name=b'__sk_ints', at=at, fixed=True)
        if len(lp.strs) > 0:
            at = nowhere(b'__sk_strs')
            self.globals_[b'__sk_strs'] = Global_(name=b'__sk_strs', at=at, fixed=True)

    def named(self, item):
        at = item.at
        self.free(at)
        if of := item.is_.get('struct_'):
            intId = 0
            if (id_ := of.foreign) is not None:
                intId = at.checkCompilerStruct(id_, len(of.types))
            record = Record(name=at.text, at=at, foreign=of.foreign is not None, isUnion=of.isUnion, comptime=of.said.comptime, opaque=of.said.opaque or of.foreign is not None, zero=of.said.zero, nozero=of.said.nozero, intrinsic=intId, errorName=of.said.errorName, errorAt=of.said.errorAt)
            record.types.extend(of.types)
            for i in range(len(of.fields)):
                field = of.fields[i]
                record.fields.append(Column(field.name, field.of.copy().typing()))
            if (id_ := of.foreign) is not None:
                if intId in (1, 2, 4, 5):
                    if intId in self.intRecord:
                        raise Thrown_(Err.make(at.error_2(b'@intrinsic("%") is already defined', id_)))
                    self.intRecord[intId] = record
                    if intId == 4:
                        G.SPAN_NAME = record.name
                    elif intId == 5:
                        G.MUT_SPAN_NAME = record.name
            elif (hook := of.said.intrinsic) is not None:
                record.intrinsic = self.registerHookStruct(record, hook)
            self.records[at.text] = record
        if of := item.is_.get('alias'):
            types = []
            types.extend(of.types)
            self.aliases[at.text] = Aliased(name=at.text, at=at, types=types, of=of.of.copy(), open_=False, errorName=of.said.errorName, errorAt=of.said.errorAt)
        if of := item.is_.get('global'):
            at.isGlobalName()
            g = Global_(name=at.text, at=at, fixed=of.constant, fromArchive=of.said.fromArchive, given=of.value.copy())
            if (hook := of.said.intrinsic) is not None:
                g.intrinsic = self.registerHookGlobal(g, hook)
            self.globals_[at.text] = g

    def free(self, at):
        at.isNamed()
        if self.isThere(at.text) or at.text in self.functions:
            raise Thrown_(Err.make(at.error_2(b'% is there already', at.text)))

    def isThere(self, name):
        return name in G.PLAIN or name in self.records or name in self.aliases or name in self.globals_

    def registerHookStruct(self, r, id_):
        if id_ == b'str':
            if 1 & targetBit() == 0:
                raise Thrown_(Err.make(r.at.error_2(b'no struct intrinsic "%"', id_)))
            if r.isUnion or r.types:
                raise Thrown_(Err.make(r.at.error_2(b'@intrinsic("%") takes 0 type parameters', id_)))
            if 1 in self.intRecord:
                raise Thrown_(Err.make(r.at.error_2(b'@intrinsic("%") is already defined', id_)))
            self.intRecord[1] = r
            return 1
        if id_ in (b'span', b'mutSpan'):
            if 1 & targetBit() == 0:
                raise Thrown_(Err.make(r.at.error_2(b'no struct intrinsic "%"', id_)))
            if r.isUnion or len(r.types) != 1:
                raise Thrown_(Err.make(r.at.error_2(b'@intrinsic("%") takes 1 type parameter', id_)))
            key = 5 if id_ == b'mutSpan' else 4
            if key in self.intRecord:
                raise Thrown_(Err.make(r.at.error_2(b'@intrinsic("%") is already defined', id_)))
            self.intRecord[key] = r
            if key == 5:
                G.MUT_SPAN_NAME = r.name
            else:
                G.SPAN_NAME = r.name
            return key
        if id_ == b'err':
            if not r.isUnion or r.types:
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("err") is a non-generic union')))
            if r.fields:
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("err") has no explicit variants: use @error("name")')))
            key = 124
            if key in self.intRecord:
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("err") is already defined')))
            self.intRecord[key] = r
            return key
        if id_ != b'error':
            raise Thrown_(Err.make(r.at.error_2(b'no struct intrinsic "%"', id_)))
        if len(r.types) != 1:
            raise Thrown_(Err.make(r.at.error(b'@intrinsic("error") takes 1 type parameter')))
        key = 125
        if key in self.intRecord:
            raise Thrown_(Err.make(r.at.error(b'@intrinsic("error") is already defined')))
        self.intRecord[key] = r
        return key

    def registerHookGlobal(self, g, id_):
        if id_ == b'gc.heap':
            key = 135
        elif id_ == b'cover.hits':
            key = 144
        else:
            raise Thrown_(Err.make(g.at.error_2(b'no var intrinsic "%"', id_)))
        if key in self.intGlobal:
            raise Thrown_(Err.make(g.at.error_2(b'@intrinsic("%") is already defined', id_)))
        self.intGlobal[key] = g
        return key

    def synthesizeBaseConstructs(self):
        if self.madeBaseConstructs:
            return
        self.madeBaseConstructs = True
        fns = self.constructFns()
        tType = named(11, b'T')
        zero = Fn(name=b'construct', at=nowhere(b'construct'), result=nothing(), maker=2)
        zero.letters.append(b'T')
        zero.names.append(None)
        zero.params.append(tType.pointer(True))
        fns.of.append(zero)
        copy__ = Fn(name=b'construct', at=nowhere(b'construct'), result=nothing(), maker=3)
        copy__.letters.append(b'T')
        copy__.names.append(None)
        copy__.names.append(None)
        copy__.params.append(tType.pointer(True))
        copy__.params.append(tType)
        fns.of.append(copy__)

    def constructFns(self):
        if fns := self.functions.get(b'construct'):
            return fns
        fns = Fns()
        self.functions[b'construct'] = fns
        return fns

    def function(self, at, of):
        name = at.text
        if self.isThere(name) or isOfLanguage(name):
            raise Thrown_(Err.make(at.error_2(b'% is there already', name)))
        head = of.head
        letters = asLetters(of.types)
        auto = []
        auto.extend(of.types)
        f = Fn(name=name, at=at, of=of, result=nothing(), throws_=head.throws_, autoThrows=of.said.autoThrows, maker=4 if of.said.auto_ else 0, foreign=of.foreign is not None, unsafe_=of.said.unsafe_, inferred=head.result is None and of.foreign is None, fromArchive=of.said.fromArchive)
        for param in head.params:
            f.names.append(param.name)
            if shape := None if param.of is None else param.of.copy():
                f.params.append(self.typeOf(shape, letters, auto))
        if shape := None if head.result is None else head.result.copy():
            f.result = self.typeOf(shape, letters, auto)
        f.letters.extend(auto)
        if body := of.body:
            gives = body.yielding()
        else:
            gives = None
        f.yields = gives is not None
        if (id_ := of.foreign) is not None:
            f.intrinsic = self.checkCompilerFn(f, id_)
        elif (hook := of.said.intrinsic) is not None:
            f.intrinsic = self.registerHookFn(f, hook)
        if of.said.entry:
            if self.entry:
                raise Thrown_(Err.make(at.error(b'@entry is already defined')))
            if r := self.intRecord.get(1):
                if 4 in self.intRecord:
                    strArg = compound(4, r.name, []).slice_(False)
                else:
                    strArg = nothing()
            else:
                strArg = nothing()
            if len(f.letters) > 0 or len(f.params) != 1 or f.params[0] is not strArg or not f.inferred and f.result is not int_(2) or f.throws_ or f.yields:
                raise Thrown_(Err.make(at.error(b'@entry is fn(args: []Str) -> i32')))
            self.entry = f
        if (yields := gives) and not f.inferred and (f.result is nothing() or f.result is basic(17)):
            raise Thrown_(Err.make(yields.error_5(b'% says what it yields: fn %(...) -> T', [name, name])))
        if name == b'construct':
            while True:
                if f.params and f.params[0].kind == 6:
                    to_ = f.params[0]
                    selfT = to_.to()
                    _gives_45 = to_.changes and selfT.kind not in (11, 17, 12) and f.result is nothing() and gives is None
                    break
                _gives_45 = False
                break
            right = _gives_45
            if not right:
                raise Thrown_(Err.make(at.error_9([b'construct makes what is behind its first parameter: fn ', b'construct(x: *mut T, ...), and gives nothing'])))
        for each in f.names:
            if param := each:
                param.isLocalName()
        all_ = orElse_4(self.functions.get(name), Fns())
        for other in all_.of:
            if self.takesAll(f, other) and self.takesAll(other, f):
                raise Thrown_(Err.make(at.error_5(b'% is there already, at %:%', [f.said(), other.at.path, num_1(other.at.line).said()])))
        all_.of.append(f)
        self.functions[name] = all_

    def typeOf(self, s, letters, auto):
        return self.typeOf_2(s, s.at, letters, auto)

    def typeOf_2(self, s, at, letters, auto):
        if x := s.is_.get('maybeOf'):
            return self.typeOf_3(x, at, letters, auto)
        elif x := s.is_.get('pointerTo'):
            return self.typeOf_4(x, at, letters, auto)
        elif x := s.is_.get('sliceOf'):
            return self.typeOf_5(x, at, letters, auto)
        elif x := s.is_.get('arrayOf'):
            return self.typeOf_8(x, at, letters, auto)
        elif x := s.is_.get('tupleOf'):
            return self.typeOf_9(x, at, letters, auto)
        elif x := s.is_.get('fnOf'):
            return self.typeOf_10(x, at, letters, auto)
        elif x := s.is_.get('named'):
            return self.typeOf_11(x, at, letters, auto)
        while True:
            pass

    def typeOf_3(self, s, at, letters, auto):
        of = self.typeOf(s.of, letters, auto)
        if of.kind == 17:
            raise Thrown_(Err.make(at.error(b'a ? is of what may be there: nothing is a Never')))
        return of.maybe()

    def typeOf_4(self, s, _u_46, letters, auto):
        return self.typeOf(s.of, letters, auto).pointer(s.changes)

    def typeOf_5(self, s, at, letters, auto):
        return self.spanOf(self.typeOf(s.of, letters, auto), s.changes, at)

    def spanOf(self, of, changes, at):
        key = 5 if changes else 4
        ok = self.mspanOk if changes else self.spanOk
        if not ok:
            if not (record := self.intRecord.get(key)):
                hook = b'mutSpan' if changes else b'span'
                raise Thrown_(Err.make(at.error_2(b'a slice needs @intrinsic("%")', hook)))
            name = record.name
            if not record.foreign:
                letter = record.types[0]
                made = compound(4, name, [named(11, letter)])
                fields = self.fieldsOf(made)
                wantP = named(11, letter).pointer(changes).maybe()
                if len(fields.names) != 2 or fields.types[0] is not wantP or fields.types[1] is not int_(6):
                    raise Thrown_(Err.make(record.at.error_5(b'% has fields of % and usize', [name, wantP.said()])))
            if changes:
                self.mspanOk = True
            else:
                self.spanOk = True
        return of.slice_(changes)

    def fieldsOf(self, t):
        if known_ := self.fielded.get(t):
            return known_
        record = self.record(t.name)
        letters = Letters()
        for i in range(len(record.types)):
            letters.indexPut(record.types[i], t.of[i])
        made = Fields()
        self.fielded[t] = made
        try:
            found = self.buildFields(t, record, letters)
        except Thrown_ as _err_47:
            e = _err_47.why.copy()
            remove_(self.fielded, t)
            raise Thrown_(e)
        self.fielded[t] = found
        if pr := self.probe:
            pr.fieldedKeys.append(t)
        return found

    def record(self, name):
        if record := self.records.get(name):
            return record
        made = self.names.record(name)
        self.records[name] = made
        return made

    def buildFields(self, t, record, letters):
        found = Fields()
        for i in range(len(record.fields)):
            field = record.fields[i]
            name = field.name.text
            if found.indexGet(name):
                raise Thrown_(Err.make(field.name.error_5(b'% has a % already', [t.name, name])))
            found.names.append(name)
            found.types.append(self.typeOf_6(field, letters))
        return found

    def typeOf_6(self, field, letters):
        if shape := field.of.get('said'):
            return self.typeOf_7(shape, letters)
        elif t := field.of.get('known'):
            return t.replaced(letters)
        while True:
            pass

    def typeOf_7(self, s, letters):
        return self.typeOf_2(s, s.at, letters, None)

    def typeOf_8(self, s, at, letters, auto):
        of = self.typeOf(s.of, letters, auto)
        nb = self.nobody()
        count = self.foldConst(nb.value(s.count), True)
        if not count.t.isNumeric() and (fns := self.functions.get(b'asIndex')):
            fit = []
            nb.fitting(fns, [count], [], False, fit)
            if len(fit) > 0:
                try:
                    idxVal = nb.chosenOp(b'asIndex', s.count.at, [count])
                except Thrown_:
                    raise Thrown_(Err.make(at.error(b'an array is of a number the compiler knows')))
                count = self.foldConst(idxVal, True)
        if (n := count.known()) and count.t.isNumeric() and not n.below and n.size != 0 and n.size < 2147483648:
            return of.array(n.size & 4294967295)
        raise Thrown_(Err.make(at.error(b'an array is of a number the compiler knows')))

    def nobody(self):
        k = Checker(p=self, letters=Letters())
        first = frameOf(b'nothing here', nothing(), False)
        first.named = True
        k.frames.append(first)
        return k

    def constructOverloads(self, target, recName, at):
        self.synthesizeBaseConstructs()
        if (n := recName) is not None:
            rName = n
        elif t := target:
            if t.isRecord():
                rName = t.name
            else:
                rName = None
        else:
            rName = None
        if (name := rName) is not None:
            rec = self.record(name)
            self.addRecordConstructs(rec)
            self.syncConstructCaches()
            kind_ = 5 if rec.isUnion else 4
            closed = self.isClosed(compound(kind_, name, []), at)
            if closed:
                if hit := self.ctorRecClosedCache.get(name):
                    return hit
            elif hit := self.ctorRecOpenCache.get(name):
                return hit
            of = Fns()
            of.of.extend(self.ctorGenericZero)
            if (bucket := self.ctorByRec.get(name)) is not None:
                for f in bucket:
                    if f.maker != 1 or not closed:
                        of.of.append(f)
            if closed:
                self.ctorRecClosedCache[name] = of
            else:
                self.ctorRecOpenCache[name] = of
            return of
        self.syncConstructCaches()
        if t := target:
            if hit := self.ctorTypeCache.get(t):
                return hit
            of = Fns()
            all_ = self.constructFns()
            for f in all_.of:
                selfT = f.params[0].to()
                if selfT.kind == 11:
                    of.of.append(f)
                elif not selfT.isRecord() and t.unified(selfT, Letters()):
                    of.of.append(f)
            self.ctorTypeCache[t] = of
            return of
        of = Fns()
        all_ = self.constructFns()
        for f in all_.of:
            if f.maker != 1:
                of.of.append(f)
        return of

    def addRecordConstructs(self, record):
        if record.madeAuto:
            return
        record.madeAuto = True
        if (layout := record.layout) and layout.opaque:
            return
        letters = asLetters(record.types)
        types = []
        for x in letters.types:
            if t := x:
                types.append(t)
        kind_ = 5 if record.isUnion else 4
        selfT = compound(kind_, record.name, types)
        selfP = selfT.pointer(True)
        right = not record.foreign and not record.isUnion and len(record.fields) > 0
        if layout := record.layout:
            right = layout.plain and len(record.fields) > 0
        if right:
            fields = Fn(name=b'construct', at=record.at, result=nothing(), maker=1)
            fields.letters.extend(record.types)
            fields.names.append(None)
            fields.params.append(selfP)
            for i in range(len(record.fields)):
                field = record.fields[i]
                fields.names.append(field.name)
                fields.params.append(self.typeOf_6(field, letters))
            self.addAutoConstruct(fields)
        copy__ = Fn(name=b'construct', at=record.at, result=nothing(), maker=3)
        copy__.letters.extend(record.types)
        copy__.names.append(None)
        copy__.names.append(None)
        copy__.params.append(selfP)
        copy__.params.append(selfT)
        self.addAutoConstruct(copy__)

    def addAutoConstruct(self, cand):
        fns = self.constructFns()
        for f in fns.of:
            if f.maker == 0 and self.takesAll(cand, f) and self.takesAll(f, cand):
                return
        fns.of.append(cand)

    def takesAll(self, f, g):
        if len(f.params) != len(g.params):
            return False
        opaque = Letters()
        for name in g.letters:
            opaque.indexPut(name, named(4, filled_2(b'% of another', name)))
        letters = Letters()
        for i in range(len(f.params)):
            if not g.params[i].replaced(opaque).relaxed(f.params[i], letters, False):
                return False
        return True

    def syncConstructCaches(self):
        all_ = self.constructFns()
        if self.ctorCacheCount != len(all_.of):
            self.ctorTypeCache.clear()
            self.ctorRecOpenCache.clear()
            self.ctorRecClosedCache.clear()
            self.ctorCacheCount = len(all_.of)
        if len(all_.of) < self.ctorRecIndexed:
            self.ctorGenericZero.clear()
            self.ctorByRec.clear()
            self.ctorRecIndexed = 0
        while self.ctorRecIndexed < len(all_.of):
            f = all_.of[self.ctorRecIndexed]
            selfT = f.params[0].to()
            if selfT.kind == 11 and f.maker == 2:
                self.ctorGenericZero.append(f)
            elif selfT.isRecord():
                bucket = orElse_3(self.ctorByRec.get(selfT.name), [])
                bucket.append(f)
                self.ctorByRec[selfT.name] = bucket
            self.ctorRecIndexed += 1

    def isClosed(self, t, at):
        if not t.isRecord():
            return False
        record = self.record(t.name)
        return record.foreign or record.at.path != at.path and record.opaque

    def sound(self, t, at):
        self.sound_2(t, at, False)

    def sound_2(self, t, at, behind):
        if not behind:
            for x in self.within:
                if x is t:
                    raise Thrown_(Err.make(at.error_5(b'a % has a % in it, which has no end: put it behind a *%', [t.said(), t.said(), t.said()])))
            if t in self.known:
                return
        else:
            if t in self.behind:
                return
            for x in self.seenBehind:
                if x is t:
                    return
        top = self.soundDepth == 0
        self.soundDepth += 1
        try:
            if behind:
                self.seenBehind.append(t)
            self.soundBody(t, at, behind)
            if not behind:
                self.known[t] = True
                if pr := self.probe:
                    pr.knownKeys.append(t)
            if top:
                for bt in self.seenBehind:
                    if bt not in self.behind:
                        self.behind[bt] = True
                        if pr := self.probe:
                            pr.behindKeys.append(bt)
        finally:
            self.soundDepth -= 1
            if top:
                self.seenBehind.clear()

    def soundBody(self, t, at, behind):
        if layout := self.layout(t):
            if layout.opaque and not behind:
                raise Thrown_(Err.make(at.error_2(b'C does not say what is in a %: it is only behind a pointer', t.said())))
            return
        if not t.isRecord():
            if t.kind == 10:
                self.sound_2(t.of[0], at, True)
                for i in range(1, len(t.of)):
                    if t.of[i].kind == 17:
                        raise Thrown_(Err.make(at.error(b'nothing is a Never')))
                    self.sound_2(t.of[i], at, False)
                return
            inner = t.kind == 6
            for of in t.of:
                if of.kind == 17:
                    raise Thrown_(Err.make(at.error(b'nothing is a Never')))
                self.sound_2(of, at, inner)
            return
        around = []
        swap_(around, self.within)
        if not behind:
            self.within.extend(around)
        if self.record(t.name).foreign and not t.isSlice() and t.of:
            for of in t.of:
                if of.kind == 17:
                    raise Thrown_(Err.make(at.error(b'nothing is a Never')))
                if (layout := self.layout(of)) and layout.opaque:
                    raise Thrown_(Err.make(at.error_2(b'C does not say what is in a %: it is only behind a pointer', of.said())))
                self.sound_2(of, at, True)
        self.within.append(t)
        fields = self.fieldsOf(t)
        for of in fields.types:
            if of.kind == 17:
                raise Thrown_(Err.make(at.error(b'nothing is a Never')))
            self.sound(of, at)
        swap_(around, self.within)

    def layout(self, t):
        if t.kind != 4:
            return None
        return self.record(t.name).layout

    def coverHits(self):
        return self.hookGlobal(144)

    def hookGlobal(self, id_):
        return self.intGlobal.get(id_)

    def knownGlobal(self, g):
        return self.knownGlobal_2(g, g.at)

    def knownGlobal_2(self, g, useAt):
        if not g.t and not g.given and g.name in (b'__sk_ints', b'__sk_strs'):
            if pr := self.probe:
                pr.poolGlobals.append(g)
            self.materializeLitPool(g, useAt)
        if (t := g.t) and (g.value or g.initDone or g.given is None):
            return t
        if g.open_:
            raise Thrown_(Err.make(g.at.error_2(b'% is given a value that is of itself', g.name)))
        g.open_ = True
        try:
            checker = self.nobody()
            if value := None if g.given is None else g.given.copy():
                checker.enter()
                got = checker.value_3(value, g.t)
                if not g.t and (name := got.fnName()) is not None:
                    got = checker.functionOf(got, name)
                if not g.t and got.t.kind in (13, 15):
                    got = checker.concrete(got)
                t = orElse_4(g.t, got.t)
                v = checker.given(got, t, value.at)
                checker.leave()
                g.t = t
                v = self.foldConst(v, g.fixed)
                if v.isConstant():
                    g.value = v
                else:
                    if g.fixed:
                        raise Thrown_(Err.make(value.at.error(b"a global's value is one the compiler knows")))
                    if g.intrinsic != 0:
                        raise Thrown_(Err.make(value.at.error(b"a global's value is one the compiler knows")))
                    g.value = None
                    g.initDone = True
                    loc = g.kGlobal().asValue(t, g.at)
                    loc.place = True
                    loc.changes = True
                    self.initActs.append(DoAssign(loc, v).asAct(g.at))
                    self.initVars.extend(checker.frames[0].vars_)
            t = orElse_4(g.t, nothing())
            if t.kind in (12, 13, 14):
                raise Thrown_(Err.make(g.at.error_5(b'which type is % of? Say it, % = T(...)', [g.name, g.name])))
            self.sound(t, g.at)
            g.open_ = False
            return t
        finally:
            g.open_ = False

    def materializeLitPool(self, g, useAt):
        if not (lp := self.litPools):
            return
        if g.name == b'__sk_ints':
            intT = self.intOf(useAt)
            arrT = intT.array(len(lp.ints))
            list_ = Kind('vList', ()).asValue(arrT, g.at)
            for v in lp.ints:
                list_.of.append(self.makeConstIntValue(v, intT, g.at))
            g.t = arrT
            g.value = list_
            self.sound(arrT, useAt)
            return
        if g.name == b'__sk_strs':
            strT = self.strOf(useAt)
            arrT = strT.array(len(lp.strs))
            list_ = Kind('vList', ()).asValue(arrT, g.at)
            for s in lp.strs:
                list_.of.append(kText(s).asValue(strT, g.at))
            g.t = arrT
            g.value = list_
            self.sound(arrT, useAt)

    def intOf(self, at):
        if not (r := self.intRecord.get(2)):
            raise Thrown_(Err.make(at.error(b'a number needs @intrinsic("int")')))
        return compound(4, r.name, [])

    def makeConstIntValue(self, val, intT, at):
        return VBig(val=val).kBig().asValue(intT, at)

    def strOf(self, at):
        if not (r := self.intRecord.get(1)):
            raise Thrown_(Err.make(at.error(b'a string needs @intrinsic("str")')))
        t = compound(4, r.name, [])
        if not self.strOk:
            if not r.foreign:
                fields = self.fieldsOf(t)
                if len(fields.types) != 1:
                    ok = False
                else:
                    famT = fields.types[0]
                    if self.typeIntrinsic(famT) != 3 or len(famT.of) != 2:
                        ok = False
                    else:
                        if famT.of[1] is not int_(4) or not famT.of[0].isRecord():
                            ok = False
                        else:
                            hf = self.fieldsOf(famT.of[0])
                            ok = len(hf.types) == 1 and hf.types[0] is int_(6)
                if not ok:
                    raise Thrown_(Err.make(r.at.error(b'@intrinsic("str") has one field of Fam<H, u8> with H = usize')))
            self.strOk = True
        return t

    def typeIntrinsic(self, t):
        if t.isRecord() and (rec := self.records.get(t.name)):
            return rec.intrinsic
        return 0

    def instance(self, f, letters, at):
        own = Letters()
        for name in f.letters:
            own.indexPut(name, letters.indexGet(name))
        for x in f.instances:
            if x.letters.isSame(own):
                return x
        self.count += 1
        made = Instance(fn_=f, letters=own, result=f.result.replaced(own), throws_=f.throws_, at=at, id_=self.count)
        for t in f.params:
            made.params.append(t.replaced(own))
        f.instances.append(made)
        if pr := self.probe:
            pr.instFns.append(f)
        if not f.foreign:
            self.all_.append(made)
            if f.isSynthMaker():
                self.fillAutoInstance(made)
        return made

    def fillAutoInstance(self, made):
        f = made.fn_
        at = orElse_4(made.at, f.at)
        for i in range(len(made.params)):
            if n := f.names[i]:
                vName = n.text
            else:
                vName = filled_4(b'p_%', [num_1(i).said()])
            vr = variable(vName, made.params[i], at, 0)
            vr.param = True
            made.vars_.append(vr)
        selfT = made.params[0].to()
        selfRef = made.vars_[0].kLocal().asValue(made.params[0], at)
        if f.maker == 3:
            lhs = Kind('vDeref', ()).asValue(selfT, at).with_(selfRef)
            rhs = made.vars_[1].kLocal().asValue(made.params[1], at)
            made.body.append(DoAssign(lhs, rhs).asAct(at))
        elif f.maker == 1:
            lhs = Kind('vDeref', ()).asValue(selfT, at).with_(selfRef)
            rhs = Kind('vMake', ()).asValue(selfT, at)
            for i in range(1, len(made.vars_)):
                rhs.of.append(made.vars_[i].kLocal().asValue(made.params[i], at))
            made.body.append(DoAssign(lhs, rhs).asAct(at))
        made.state = 3

    def ensureResolved(self, x, at):
        self.ensure(x)
        if x.state != 3:
            raise Thrown_(Err.make(at.error_2(b'% calls itself: say its return type, -> T', x.fn_.name)))

    def ensure(self, x):
        if x.state == 0 and (of := x.fn_.of) and (body := of.body):
            self.checks(x, body)

    def checks(self, x, body):
        if (pr := self.probe) and x.id_ <= pr.count:
            pr.ensured.append(x)
        x.state = 1
        try:
            waiting = self.runBody(x, body)
        except Thrown_ as _err_48:
            e = _err_48.why.copy()
            x.resetInstance()
            raise Thrown_(x.blamed(e))
        if x.fn_.inferred and self.patchFrame(waiting):
            x.state = 2
            x.waiting = waiting
            self.waiting.append(waiting)
        else:
            try:
                waiting.finishOne()
            except Thrown_ as _err_49:
                e = _err_49.why.copy()
                x.resetInstance()
                raise Thrown_(x.blamed(e))
        self.drainWaiting()
        self.patchCalls()

    def runBody(self, x, body):
        f = x.fn_
        k = Checker(p=self, of=x, letters=x.letters)
        want = None
        if not f.inferred:
            want = x.result
        first = frameOf(f.name, want, f.throws_ or f.autoThrows)
        first.named = True
        first.inUnsafe = f.unsafe_
        first.autoThrows = f.autoThrows
        k.frames.append(first)
        scope = Scope()
        k.scopes.append(scope)
        constructs = f.name == b'construct'
        for i in range(len(x.params)):
            if name := f.names[i]:
                t = x.params[i]
                self.sound(t, name)
                var_ = k.declared(name, t)
                var_.param = True
                var_.fixed = constructs and i == 0
        if constructs and (made := f.names[0]):
            k.wholeOf(f, made.text, x.params[0].to(), body)
        if not f.inferred:
            self.sound(x.result, f.at)
        x.vars_.extend(scope.of)
        leaves = k.block_(body, x.body)
        return Waiting(x=x, k=k, first=first, leaves=leaves, cur=None)

    def lacks(self, t):
        if t.kind in (6, 10):
            return filled_2(b'% is one', t.said())
        if t.kind in (8, 9):
            for x in t.of:
                if (why := self.lacks(x)) is not None:
                    return why
        if not t.isRecord():
            return None
        _got_50 = get_double_(self.zeros, t)
        if _got_50 is not None:
            known_ = _got_50[0]
            return known_
        self.zeros[t] = None
        why = self.lacksRecord(t)
        self.zeros[t] = why
        if pr := self.probe:
            pr.zeroKeys.append(t)
        return why

    def lacksRecord(self, t):
        rec = self.record(t.name)
        if rec.nozero:
            return filled_4(b'% is @nozero', [t.name])
        if rec.foreign and not rec.zero:
            return filled_4(b'% is not @zero', [t.name])
        fields = self.fieldsOf(t)
        count = min(len(fields.names), 1) if t.kind == 5 else len(fields.names)
        for i in range(count):
            of = fields.types[i]
            if (why := self.lacks(of)) is not None:
                if of.isRecord():
                    return why
                return filled_4(b'%.% is %', [t.name, fields.names[i], of.said()])
        return None

    def patchFrame(self, w):
        still = False
        for r in w.first.returns:
            if (v := r.value) and (of := v.pendingOf()):
                if of.state == 3:
                    v.t = of.result
                    self.sound(of.result, v.at)
                else:
                    still = True
        for tl in w.first.tails:
            if of := tl.value.pendingOf():
                if of.state == 3:
                    tl.value.t = of.result
                    self.sound(of.result, tl.value.at)
                else:
                    still = True
        return still

    def drainWaiting(self):
        if len(self.waiting) == 0:
            return
        blocked = []
        for i in range(len(self.waiting)):
            w = self.waiting[i]
            is_ = False
            for r in w.first.returns:
                if (v := r.value) and (of := v.pendingOf()) and of.state == 1:
                    is_ = True
            for tl in w.first.tails:
                if (of := tl.value.pendingOf()) and of.state == 1:
                    is_ = True
            blocked.append(is_)
        more = True
        while more:
            more = False
            for i in range(len(self.waiting)):
                if not blocked[i]:
                    w = self.waiting[i]
                    for r in w.first.returns:
                        if (v := r.value) and (of := v.pendingOf()) and of.state == 2:
                            for j in range(len(self.waiting)):
                                if self.waiting[j].x is of and blocked[j]:
                                    blocked[i] = True
                                    more = True
                    for tl in w.first.tails:
                        if (of := tl.value.pendingOf()) and of.state == 2:
                            for j in range(len(self.waiting)):
                                if self.waiting[j].x is of and blocked[j]:
                                    blocked[i] = True
                                    more = True
        ready = []
        kept = []
        for i in range(len(self.waiting)):
            if blocked[i]:
                kept.append(self.waiting[i])
            else:
                ready.append(self.waiting[i])
        if len(ready) == 0:
            return
        set_(self.waiting, kept.copy())
        self.resolveReady(ready)

    def resolveReady(self, ready):
        for w in ready:
            self.patchFrame(w)
        propagateReady(ready)
        seeded = False
        for w in ready:
            if w.cur is None and (w.first.bare or not w.leaves and not w.x.fn_.yields):
                w.cur = nothing()
                seeded = True
        if seeded:
            propagateReady(ready)
        types = []
        for w in ready:
            if not (t := w.cur):
                raise Thrown_(w.x.blamed(Err.make(w.x.fn_.at.error_2(b'% calls itself: say its return type, -> T', w.x.fn_.name))))
            if t.kind == 12:
                raise Thrown_(w.x.blamed(Err.make(w.x.fn_.at.error(b'which type is null of here? Say it: -> ?T'))))
            types.append(t)
        for i in range(len(ready)):
            w = ready[i]
            t = types[i]
            w.cur = t
            w.x.result = t
            w.x.state = 3
            w.x.waiting = None
            if len(w.x.fn_.letters) == 0:
                w.x.fn_.result = t
        for w in ready:
            self.patchFrame(w)
            try:
                w.finishOne()
            except Thrown_ as _err_51:
                e = _err_51.why.copy()
                raise Thrown_(w.x.blamed(e))

    def patchCalls(self):
        if self.pending:
            kept = []
            for call in self.pending:
                if call.target.state == 3:
                    call.value.t = call.target.result
                    self.sound(call.target.result, call.value.at)
                else:
                    kept.append(call)
            set_(self.pending, kept.copy())
        if self.pendingThrows:
            keptT = []
            for pt in self.pendingThrows:
                if pt.target.state != 3:
                    keptT.append(pt)
                elif pt.taken:
                    if pt.target.throws_ and not pt.frame.throws_:
                        raise Thrown_(Err.make(pt.unsaid()))
                    pt.value.throws_ = pt.target.throws_
                elif pt.target.throws_:
                    if not pt.frame.throws_:
                        if pt.deferred:
                            raise Thrown_(Err.make(pt.value.at.error_7([b'% throws, and a defer does not: an else ', b'takes the error'], pt.value.callee())))
                        raise Thrown_(Err.make(pt.unsaid()))
                    pt.value.raises = True
            set_(self.pendingThrows, keptT.copy())

    def foldConst(self, v, mustFold):
        return self.foldValue(v, mustFold, False)

    def foldValue(self, v, mustFold, inBranch):
        is_ = v.is_
        if v.known() or is_.tag == 'vText' or is_.tag == 'vBig' or is_.tag == 'vNull' or is_.tag == 'vUnit' or is_.tag == 'vLocal' or is_.tag == 'vFunction':
            return v
        if is_.tag == 'vAddress' or is_.tag == 'vSlice' or is_.tag == 'vItems':
            self.foldPlaceSubexprs(v.of[0], mustFold, inBranch)
            return v
        if (op := is_.get('vLogic')) is not None:
            v.of[0] = self.foldValue(v.of[0], mustFold, inBranch)
            if n0 := v.of[0].known():
                if op == b'and' and n0.isZero():
                    return Num(False, 0).constant(boolean(), v.at)
                if op == b'or' and not n0.isZero():
                    return Num(False, 1).constant(boolean(), v.at)
                v.of[1] = self.foldValue(v.of[1], mustFold, inBranch)
                if n1 := v.of[1].known():
                    return num(not n1.isZero()).constant(boolean(), v.at)
                return v
            v.of[1] = self.foldValue(v.of[1], mustFold, True)
            return v
        if blk := is_.get('vBlock'):
            self.foldActs(blk.body, mustFold, inBranch)
            if not mustFold and len(blk.body) == 1 and (br := blk.body[0].is_.get('doBreak')) and br.label is blk.label and (bv := br.value) and bv.isCtfeArgConst():
                return bv.reatConst(v.at)
            return v
        if lam := is_.get('vLambda'):
            self.foldActs(lam.body, False, True)
            return v
        if lat := is_.get('vLater'):
            lat.call = self.foldValue(lat.call, mustFold, True)
            return v
        for i in range(len(v.of)):
            v.of[i] = self.foldValue(v.of[i], mustFold, inBranch)
        if g := is_.get('vGlobal'):
            if g.fixed and (mustFold or self.isInlineFoldableConst(v.t)) and (cv := self.resolveConstValue(v)):
                return cv.reatConst(v.at)
            return v
        if is_.tag == 'vIndex' and v.of[0].t.kind == 8:
            if n := v.of[1].known():
                if n.below or n.size >= v.of[0].t.count:
                    raise Thrown_(Err.make(v.of[1].at.error_5(b'% of %', [n.said(), num_1(v.of[0].t.count).said()])))
                if (mustFold or self.isInlineFoldableConst(v.t)) and (cv := self.resolveConstValue(v)):
                    return cv.reatConst(v.at)
            return v
        if is_.tag == 'vField':
            if (mustFold or self.isInlineFoldableConst(v.t)) and (cv := self.resolveConstValue(v)):
                return cv.reatConst(v.at)
            return v
        if (vIdx := is_.get('vVariant')) is not None:
            if (aggV := self.resolveConstValue(v.of[0])) and (wh := aggV.is_.get('vWhole')):
                if len(aggV.of) > 0:
                    if wh.which[0].index == vIdx:
                        return Kind('vAs', ()).asValue(v.t, v.at).with_(aggV.of[0].reatConst(v.at))
                    return Kind('vNull', ()).asValue(v.t, v.at)
                if vIdx == 0 and (zv := self.zeroConstValue(v.t.to(), v.at)):
                    return Kind('vAs', ()).asValue(v.t, v.at).with_(zv)
                return Kind('vNull', ()).asValue(v.t, v.at)
            return v
        if is_.tag == 'vDeref':
            if v.of[0].is_.tag == 'vAddress' and v.of[0].of[0].isConstPlace() and (cv := self.resolveConstValue(v.of[0].of[0])):
                return cv.reatConst(v.at)
            return v
        if is_.tag == 'vWrap':
            if n := v.of[0].known():
                return v.t.wrapped(n).constant(v.t, v.at)
            return v
        if is_.tag == 'vNot':
            if n := v.of[0].known():
                return num(n.isZero()).constant(boolean(), v.at)
            return v
        if is_.tag == 'vFlip':
            if n := v.of[0].known():
                all_ = orElse_5(Num(True, 1).plus(n.minus()), Num(False, 0))
                return v.t.wrapped(all_).constant(v.t, v.at)
            return v
        if (op := is_.get('vCompare')) is not None:
            if (na := v.of[0].known()) and (nb := v.of[1].known()):
                if op == b'<':
                    r = na.isLess(nb)
                elif op == b'>':
                    r = nb.isLess(na)
                elif op == b'<=':
                    r = not nb.isLess(na)
                else:
                    r = not na.isLess(nb)
                return num(r).constant(boolean(), v.at)
            return v
        if (op := is_.get('vBinary')) is not None:
            if op in (b'/', b'%') and (nb := v.of[1].known()) and nb.isZero():
                raise Thrown_(Err.make(v.at.error(b'a division by 0')))
            if op in (b'<<', b'>>') and v.t.kind == 0 and (nb := v.of[1].known()) and (nb.below or nb.size >= v.t.count):
                raise Thrown_(Err.make(v.at.error_5(b'a shift by % of a %', [nb.said(), v.t.said()])))
            if (na := v.of[0].known()) and (nb := v.of[1].known()):
                if v.t is boolean():
                    return folded(op, na, nb, v.at, None).constant(boolean(), v.at)
                return v.at.worked(v.t, folded(op, na, nb, v.at, v.t))
            return v
        if ctor := is_.get('vConstruct'):
            if foldedCtor := self.evalConstructConst(ctor, v.of, v.t, v.at):
                return foldedCtor
            return v
        if cal := is_.get('vCall'):
            id_ = cal.fn_.intrinsic
            if id_ == 109:
                if (na := v.of[0].known()) and (nb := v.of[1].known()):
                    return num(na.same(nb)).constant(boolean(), v.at)
                if (ba := v.of[0].is_.get('vBig')) and (bb := v.of[1].is_.get('vBig')):
                    return num(ba.val.copy().same(bb.val.copy())).constant(boolean(), v.at)
            if id_ == 110:
                if (na := v.of[0].known()) and (nb := v.of[1].known()):
                    if na.isLess(nb):
                        r = Num(True, 1)
                    elif nb.isLess(na):
                        r = Num(False, 1)
                    else:
                        r = Num(False, 0)
                    return r.constant(int_(2), v.at)
                if (ba := v.of[0].is_.get('vBig')) and (bb := v.of[1].is_.get('vBig')):
                    cmpVal = ba.val.copy().compare(bb.val.copy())
                    if cmpVal < 0:
                        r = Num(True, 1)
                    elif cmpVal > 0:
                        r = Num(False, 1)
                    else:
                        r = Num(False, 0)
                    return r.constant(int_(2), v.at)
            if id_ in (94, 95, 96) and (na := v.of[0].known()) and (nb := v.of[1].known()):
                if id_ == 94:
                    raw = (na.bitsOf() + nb.bitsOf()) & 18446744073709551615
                elif id_ == 95:
                    raw = (na.bitsOf() - nb.bitsOf()) & 18446744073709551615
                else:
                    raw = (na.bitsOf() * nb.bitsOf()) & 18446744073709551615
                return v.t.wrapped(num_2(raw)).constant(v.t, v.at)
            if mustFold or not G.COVERING or self.instHasComptime(cal):
                reportTrap = mustFold or not inBranch
                if foldedCall := self.evalCallConst(cal, v.of, v.at, reportTrap, mustFold):
                    return foldedCall
        return v

    def foldPlaceSubexprs(self, v, mustFold, inBranch):
        is_ = v.is_
        if is_.tag == 'vIndex':
            self.foldPlaceSubexprs(v.of[0], mustFold, inBranch)
            v.of[1] = self.foldValue(v.of[1], mustFold, inBranch)
            return
        if is_.tag == 'vField' or is_.tag == 'vBits':
            self.foldPlaceSubexprs(v.of[0], mustFold, inBranch)
            return
        if is_.tag == 'vDeref':
            v.of[0] = self.foldValue(v.of[0], mustFold, inBranch)
            return
        if is_.tag == 'vLocal' or is_.tag == 'vGlobal':
            return
        if blk := is_.get('vBlock'):
            self.foldActs(blk.body, mustFold, inBranch)
            return
        for i in range(len(v.of)):
            v.of[i] = self.foldValue(v.of[i], mustFold, inBranch)

    def foldActs(self, acts, mustFold, inBranch):
        for i in range(len(acts)):
            is_ = acts[i].is_
            if s := is_.get('doLocal'):
                if val := s.value:
                    s.value = self.foldValue(val, mustFold, inBranch)
                    _t_52 = s.asAct(acts[i].at)
                    acts[i].set(_t_52)
            elif s := is_.get('doNames'):
                s.value = self.foldValue(s.value, mustFold, inBranch)
            elif s := is_.get('doAssign'):
                if s.hitOf() is None:
                    self.foldPlaceSubexprs(s.to, mustFold, inBranch)
                    s.value = self.foldValue(s.value, mustFold, inBranch)
                    _t_53 = s.copy().asAct(acts[i].at)
                    acts[i].set(_t_53)
            elif s := is_.get('doChange'):
                self.foldPlaceSubexprs(s.to, mustFold, inBranch)
                s.value = self.foldValue(s.value, mustFold, inBranch)
                if s.op in (b'/', b'%') and (nb := s.value.known()) and nb.isZero():
                    raise Thrown_(Err.make(acts[i].at.error(b'a division by 0')))
                if s.op in (b'<<', b'>>') and s.to.t.kind == 0 and (nb := s.value.known()) and (nb.below or nb.size >= s.to.t.count):
                    raise Thrown_(Err.make(acts[i].at.error_5(b'a shift by % of a %', [nb.said(), s.to.t.said()])))
                _t_54 = s.copy().asAct(acts[i].at)
                acts[i].set(_t_54)
            elif s := is_.get('doSay'):
                s.value = self.foldValue(s.value, mustFold, inBranch)
                _t_55 = s.asAct(acts[i].at)
                acts[i].set(_t_55)
            elif s := is_.get('doIf'):
                s.test = self.foldValue(s.test, mustFold, inBranch)
                self.foldActs(s.then, mustFold, True)
                self.foldActs(s.other, mustFold, True)
            elif s := is_.get('doLoop'):
                if tv := s.test:
                    s.test = self.foldValue(tv, mustFold, True)
                self.foldActs(s.body, mustFold, True)
            elif s := is_.get('doStep'):
                self.foldActs(s.body, mustFold, True)
                self.foldActs(s.steps, mustFold, True)
            elif s := is_.get('doBlock'):
                self.foldActs(s.body, mustFold, inBranch)
            elif s := is_.get('doBreak'):
                if bv := s.value:
                    s.value = self.foldValue(bv, mustFold, inBranch)
            elif s := is_.get('doReturn'):
                if rv := s.value:
                    s.value = self.foldValue(rv, mustFold, inBranch)
            elif s := is_.get('doTail'):
                for j in range(len(s.value.of)):
                    s.value.of[j] = self.foldValue(s.value.of[j], mustFold, inBranch)
            elif s := is_.get('doDefer'):
                self.foldActs(s.body, mustFold, inBranch)
            elif s := is_.get('doEach'):
                s.of = self.foldValue(s.of, mustFold, inBranch)
                self.foldActs(s.body, mustFold, True)
            elif s := is_.get('doYield'):
                s.value = self.foldValue(s.value, mustFold, inBranch)
                if st := s.stop:
                    s.stop = self.foldValue(st, mustFold, inBranch)
            elif s := is_.get('doOtherwise'):
                s.value = self.foldValue(s.value, mustFold, inBranch)
                self.foldActs(s.body, mustFold, True)
                if th := None if s.then is None else s.then.copy():
                    tmp = []
                    tmp.append(th)
                    self.foldActs(tmp, mustFold, inBranch)
                    s.then = tmp[0].copy()

    def isInlineFoldableConst(self, t):
        if t is nothing() or t.kind in (0, 2, 6, 10):
            return True
        if t.kind == 7:
            return self.isInlineFoldableConst(t.to())
        intId = self.typeIntrinsic(t)
        if intId in (1, 2, 3):
            return True
        return self.hasComptimeType(t)

    def hasComptimeType(self, t):
        if t.isLeafNonComptimeType():
            return False
        st = self.ctfeState()
        if (cached := st.comptimeCache.get(t)) is not None:
            return cached
        seen = set()
        work = []
        seen.add(t)
        work.append(t)
        wi = 0
        while wi < len(work):
            cur = work[wi]
            if cur.isRecord():
                if (rec := self.records.get(cur.name)) and rec.comptime:
                    st.comptimeCache[cur] = True
                    st.comptimeCache[t] = True
                    return True
                for sub in cur.of:
                    if st.enqueueType(seen, work, sub):
                        st.comptimeCache[t] = True
                        return True
                if not cur.isSlice() and (rec := self.records.get(cur.name)) and not rec.foreign and (fs := self.tryFieldsOf(cur)):
                    for ft in fs.types:
                        if st.enqueueType(seen, work, ft):
                            st.comptimeCache[t] = True
                            return True
            else:
                for sub in cur.of:
                    if st.enqueueType(seen, work, sub):
                        st.comptimeCache[t] = True
                        return True
            wi += 1
        for visited in work:
            st.comptimeCache[visited] = False
        return False

    def ctfeState(self):
        if st := self.ctfe:
            return st
        made = CtfeState()
        self.ctfe = made
        return made

    def tryFieldsOf(self, t):
        try:
            got = self.fieldsOf(t)
        except Thrown_:
            return None
        return got

    def resolveConstValue(self, v):
        if v.isCtfeArgConst():
            return v
        if (g := v.is_.get('vGlobal')) and g.fixed and not g.open_:
            if not self.tryKnownGlobal(g):
                return None
            if gv := g.value:
                return gv
        if v.is_.tag == 'vIndex' and v.of[0].t.kind == 8 and (n := v.of[1].known()) and not n.below and n.size < v.of[0].t.count and (arrV := self.resolveConstValue(v.of[0])):
            idx = to_u32(n.size)
            if arrV.is_.tag == 'vList' and idx < len(arrV.of):
                return arrV.of[idx]
            if wh := arrV.is_.get('vWhole'):
                for i in range(len(arrV.of)):
                    if wh.which[i].index == idx:
                        return arrV.of[i]
                if zv := self.zeroConstValue(v.t, v.at):
                    return zv
        if (wf := v.is_.get('vField')) and (aggV := self.resolveConstValue(v.of[0])):
            idx = wf.index
            if (aggV.is_.tag == 'vMake' or aggV.is_.tag == 'vTuple') and idx < len(aggV.of):
                return aggV.of[idx]
            if wh := aggV.is_.get('vWhole'):
                for i in range(len(aggV.of)):
                    if wh.which[i].index == idx:
                        return aggV.of[i]
                if zv := self.zeroConstValue(v.t, v.at):
                    return zv
        return None

    def tryKnownGlobal(self, g):
        try:
            self.knownGlobal(g)
        except Thrown_:
            return False
        return True

    def zeroConstValue(self, t, at):
        if t is nothing():
            return Kind('vUnit', ()).asValue(t, at)
        if t.kind in (0, 2):
            return Num(False, 0).constant(t, at)
        if t.kind == 7:
            return Kind('vNull', ()).asValue(t, at)
        if not self.tryZeroOk(t):
            return None
        intId = self.typeIntrinsic(t)
        if intId == 1:
            return Kind('vText', b'').asValue(t, at)
        if intId == 3:
            return VFam(head=None, items=[]).kFam().asValue(t, at)
        if intId == 2 and self.record(t.name).foreign:
            return VBig(val=BigInt()).kBig().asValue(t, at)
        return VWhole().kWhole().asValue(t, at)

    def tryZeroOk(self, t):
        try:
            why = self.lacks(t)
        except Thrown_:
            return False
        return why is None

    def evalConstructConst(self, inst, args, madeT, at):
        return self.evalConstructConst_2(inst, args, madeT, at, True)

    def evalConstructConst_2(self, inst, args, madeT, at, allowTrapThrow):
        if not self.canAttemptInst(inst):
            return None
        for a in args:
            if not a.isCtfeArgConst():
                return None
        st = self.ctfeState()
        fastKey = self.tryFastMemoKey(False, inst, args)
        strKey = None
        if (fk := fastKey) is not None:
            hitOpt = st.fastMemo.get(fk)
        else:
            skey = memoKeyOf(b'C', inst, args)
            strKey = skey
            hitOpt = st.memo.get(skey)
        if hit := hitOpt:
            if hit.trapKind != 0:
                if hit.trapKind == 1 and len(args) == 1 and (nt := self.constNumText(args[0])) is not None:
                    raise Thrown_(Err.make(at.error_5(b'% is no %', [nt, madeT.said()])))
                if not allowTrapThrow:
                    return None
                raise Thrown_(Err.make(at.error_2(b'%', hit.trapMsg)))
            if v := hit.val:
                if cv := G.COVERING:
                    for hid in hit.hits:
                        cv.all_[hid].known = True
                return v.reatConst(at)
            return None
        m = CtMachine(p=self)
        cArgs = []
        for a in args:
            if not (cv := m.valueToCt(a)):
                return None
            cArgs.append(cv)
        gotCt = m.evalConstructCt(inst, cArgs, madeT, at)
        if m.trapKind != 0:
            if not self.probe:
                entry = CtMemo(True, None, m.trapKind, m.trapMsg, [])
                if (fk := fastKey) is not None:
                    st.fastMemo[fk] = entry.copy()
                else:
                    skey = orElse(strKey, memoKeyOf(b'C', inst, args))
                    st.memo[skey] = entry
            if m.trapKind == 1 and len(args) == 1 and (nt := self.constNumText(args[0])) is not None:
                raise Thrown_(Err.make(at.error_5(b'% is no %', [nt, madeT.said()])))
            if not allowTrapThrow:
                return None
            raise Thrown_(Err.make(at.error_2(b'%', m.trapMsg)))
        while True:
            if cv := gotCt:
                if (mv := m.ctToValue(cv, at)) and mv.t is madeT:
                    _gives_56 = mv
                    break
                _gives_56 = None
                break
            _gives_56 = None
            break
        outVal = _gives_56
        if not self.probe:
            entry = CtMemo(True, outVal, 0, b'', m.coverHits.copy())
            if (fk := fastKey) is not None:
                st.fastMemo[fk] = entry.copy()
            else:
                skey = orElse(strKey, memoKeyOf(b'C', inst, args))
                st.memo[skey] = entry
        if res := outVal:
            if cv := G.COVERING:
                for hid in m.coverHits:
                    cv.all_[hid].known = True
            return res.reatConst(at)
        return None

    def canAttemptInst(self, inst):
        if inst.fn_.yields or inst.throws_ or not self.tryEnsureInst(inst):
            return False
        st = self.ctfeState()
        if (cached := st.purity.get(inst.id_)) is not None:
            return cached == 2
        impure = isObviouslyImpureActs(inst.body)
        res = 3 if impure else 2
        if not self.probe:
            st.purity[inst.id_] = res
        return not impure

    def tryEnsureInst(self, inst):
        if inst.fn_.foreign:
            return True
        if inst.state == 0:
            try:
                self.ensure(inst)
            except Thrown_:
                return False
        return inst.state == 3

    def tryFastMemoKey(self, isFn, inst, args):
        if len(args) != 1 or inst.id_ >= 1048576:
            return None
        _got_57 = self.fastArgKey(args[0])
        if _got_57 is None:
            return None
        k0, v0 = _got_57
        if v0 >= 1099511627776:
            return None
        top = 9223372036854775808 if isFn else 0
        return top | (k0 << 60 & 18446744073709551615) | (inst.id_ << 40 & 18446744073709551615) | v0

    def fastArgKey(self, v):
        if n := v.known():
            tag = 2 if n.below else 1
            return (tag, n.size)
        is_ = v.is_
        if is_.tag == 'vUnit':
            return (3, 0)
        if is_.tag == 'vNull':
            return (4, 0)
        if bg := is_.get('vBig'):
            limit = BigInt.make(1099511627775)
            if bg.val.copy().compare(BigInt()) >= 0 and bg.val.copy().compare(limit.copy()) <= 0:
                return (5, to_u64(bg.val.copy()))
            if bg.val.copy().compare(BigInt()) < 0 and bg.val.copy().neg().compare(limit) <= 0:
                return (6, to_u64(bg.val.copy().neg()))
            return None
        return None

    def constNumText(self, v):
        if n := v.known():
            return n.said()
        if bg := v.is_.get('vBig'):
            return bg.val.copy().toStr()
        return None

    def instHasComptime(self, inst):
        if self.hasComptimeType(inst.result):
            return True
        for pt in inst.params:
            if self.hasComptimeType(pt):
                return True
        return False

    def evalCallConst(self, inst, args, at, reportTrap, mustFold):
        if not self.canAttemptInst(inst) or inst.result is nothing():
            return None
        for a in args:
            if not a.isCtfeArgConst():
                return None
        st = self.ctfeState()
        fastKey = self.tryFastMemoKey(True, inst, args)
        strKey = None
        if (fk := fastKey) is not None:
            hitOpt = st.fastMemo.get(fk)
        else:
            skey = memoKeyOf(b'F', inst, args)
            strKey = skey
            hitOpt = st.memo.get(skey)
        if hit := hitOpt:
            if hit.trapKind != 0:
                if reportTrap:
                    raise Thrown_(Err.make(at.error_2(b'%', hit.trapMsg)))
                return None
            if v := hit.val:
                if (cv := G.COVERING) and (mustFold or self.instHasComptime(inst)):
                    for hid in hit.hits:
                        cv.all_[hid].known = True
                return v.reatConst(at)
            return None
        m = CtMachine(p=self)
        cArgs = []
        for a in args:
            if not (cv := m.valueToCt(a)):
                return None
            cArgs.append(cv)
        id_ = inst.fn_.intrinsic
        gotCt = m.evalIntrinsicCall(inst, cArgs, inst.result, at) if inst.fn_.foreign or id_ in (128, 129, 130, 131, 132) else m.evalInstance(inst, cArgs, None)
        if m.trapKind != 0:
            if not self.probe:
                entry = CtMemo(True, None, m.trapKind, m.trapMsg, [])
                if (fk := fastKey) is not None:
                    st.fastMemo[fk] = entry.copy()
                else:
                    skey = orElse(strKey, memoKeyOf(b'F', inst, args))
                    st.memo[skey] = entry
            if reportTrap:
                raise Thrown_(Err.make(at.error_2(b'%', m.trapMsg)))
            return None
        while True:
            if cv := gotCt:
                if (mv := m.ctToValue(cv, at)) and mv.t is inst.result:
                    _gives_58 = mv
                    break
                _gives_58 = None
                break
            _gives_58 = None
            break
        outVal = _gives_58
        if not self.probe:
            entry = CtMemo(True, outVal, 0, b'', m.coverHits.copy())
            if (fk := fastKey) is not None:
                st.fastMemo[fk] = entry.copy()
            else:
                skey = orElse(strKey, memoKeyOf(b'F', inst, args))
                st.memo[skey] = entry
        if res := outVal:
            if (cv := G.COVERING) and (mustFold or self.instHasComptime(inst)):
                for hid in m.coverHits:
                    cv.all_[hid].known = True
            return res.reatConst(at)
        return None

    def defaultCtor(self, t, at):
        if not t.isRecord():
            return None
        for f in self.constructFns().of:
            if len(f.params) == 1 and f.maker == 0 and not f.throws_ and not f.unsafe_ and not f.foreign:
                letters = Letters()
                if t.unified(f.params[0].to(), letters):
                    return self.instance(f, letters, at)
        return None

    def zeroed(self, t, at, what):
        if (why := self.lacks(t)) is not None:
            raise Thrown_(Err.make(at.error_5(b'%: there is no % of zeros, %', [what, t.said(), why])))

    def thrownType(self):
        if (f := self.hookFn(127)) and f.params:
            return f.params[0]
        return int_(2)

    def hookFn(self, id_):
        return self.intFn.get(id_)

    def errorOf(self, says_):
        t = nothing() if says_.kind == 17 else says_
        if rec := self.hookRecord(125):
            kind = 5 if rec.isUnion else 4
            return compound(kind, rec.name, [t])
        return compound(5, b'Error', [t])

    def hookRecord(self, id_):
        return self.intRecord.get(id_)

    def beginProbe(self):
        pr = Probe(prev=self.probe, allLen=len(self.all_), count=self.count)
        pr.waiting.extend(self.waiting)
        pr.pending.extend(self.pending)
        pr.pendingThrows.extend(self.pendingThrows)
        pr.within.extend(self.within)
        self.probe = pr
        return pr

    def endProbe(self, pr):
        i = len(pr.instFns)
        while i != 0:
            i -= 1
            pop_(pr.instFns[i].instances)
        for x in pr.ensured:
            x.resetInstance()
        for key in pr.globalKeys:
            remove_(self.globals_, key)
        for t in pr.closureKeys:
            remove_(self.closures, t)
        for t in pr.fieldedKeys:
            remove_(self.fielded, t)
        for t in pr.zeroKeys:
            remove_(self.zeros, t)
        for t in pr.knownKeys:
            remove_(self.known, t)
        for t in pr.behindKeys:
            remove_(self.behind, t)
        for g in pr.poolGlobals:
            g.t = None
            g.value = None
        del self.all_[pr.allLen:]
        self.waiting.clear()
        self.waiting.extend(pr.waiting)
        self.pending.clear()
        self.pending.extend(pr.pending)
        self.pendingThrows.clear()
        self.pendingThrows.extend(pr.pendingThrows)
        self.within.clear()
        self.within.extend(pr.within)
        self.count = pr.count
        self.probe = pr.prev

    def isOpaque(self, t):
        if layout := self.layout(t):
            return layout.opaque
        return False

    def typeOf_9(self, s, _u_59, letters, auto):
        of = []
        for x in s.items:
            of.append(self.typeOf(x, letters, auto))
        return compound(9, b'', of)

    def typeOf_10(self, s, _u_60, letters, auto):
        if shape := None if s.head.result is None else s.head.result.copy():
            result = self.typeOf(shape, letters, auto)
        else:
            result = nothing()
        takes_ = []
        for param in s.head.params:
            if shape := None if param.of is None else param.of.copy():
                takes_.append(self.typeOf(shape, letters, auto))
        return result.function(takes_, s.head.throws_)

    def typeOf_11(self, s, at, letters, auto):
        name = s.name
        if name.startswith(b'c.'):
            return self.names.typeNamed(name, at)
        if t := letters.indexGet(name):
            return t
        if (new_ := auto) is not None and (says(new_, name) or self.isLetter(name)):
            if not says(new_, name):
                new_.append(name)
            return named(11, name)
        args = []
        for x in s.args:
            args.append(self.typeOf(x, letters, auto))
        if (t := G.PLAIN.get(name)) and len(args) == 0:
            return t
        if record := self.records.get(name):
            at.areAll(name, len(record.types), len(args))
            kind_ = 5 if record.isUnion else 4
            return compound(kind_, name, args)
        if alias := self.aliases.get(name):
            at.areAll(name, len(alias.types), len(args))
            return self.aliased(alias, args, at)
        raise Thrown_(Err.make(at.error_2(b'no type is named %', name)))

    def isLetter(self, name):
        return len(name) == 1 and name[0] >= 65 and name[0] <= 90 and name not in self.records and name not in self.aliases

    def aliased(self, of, args, at):
        all_ = []
        for t in args:
            all_.append(t)
        return self.aliased_2(of, all_, at)

    def aliased_2(self, of, args, at):
        l = Letters()
        for i in range(len(args)):
            l.indexPut(of.types[i], args[i])
        if of.open_:
            raise Thrown_(Err.make(at.error_2(b'% is of itself', of.name)))
        of.open_ = True
        try:
            return self.typeOf_7(of.of, l)
        finally:
            of.open_ = False

    def checkCompilerFn(self, f, id_):
        got, targets = lookupCompilerFn(id_)
        if got == 0:
            raise Thrown_(Err.make(f.at.error_2(b'the compiler makes no @intrinsic("%")', id_)))
        if targets & targetBit() == 0:
            if isRaised(b'wasm') or targetBit() != 1:
                raise Thrown_(Err.make(f.at.error_2(b'the compiler makes no @intrinsic("%")', id_)))
            return got
        if not self.compilerFnFits(f, got):
            raise Thrown_(Err.make(f.at.error_5(b'@intrinsic("%") does not match %', [id_, f.said()])))
        return got

    def compilerFnFits(self, f, got):
        n = len(f.params)
        res = f.result
        u = int_(6)
        b = boolean()
        v = nothing()
        if f.throws_ and got not in (57, 84):
            return False
        makes = got in (20, 44, 56, 57, 83, 84, 111)
        if makes != (f.name == b'construct'):
            return False
        if got == 11:
            return n == 2 and f.params[0].isPtrTo(True) and f.params[1] is f.params[0] and f.params[0].to().kind == 11 and res is v
        if got == 12:
            return n == 2 and f.params[0].isSlice() and f.params[0].sliceMut() and f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[0].to() is f.params[1].to() and res is v
        if got == 13:
            return n == 3 and f.params[0].isPtrTo(True) and f.params[0].to() is int_(4) and f.params[1] is int_(2) and f.params[2] is u and res is v
        if got == 14:
            return n == 3 and f.params[0].isPtrTo(True) and f.params[0].to() is int_(4) and f.params[1].kind == 7 and f.params[1].to().kind == 6 and not f.params[1].to().changes and f.params[1].to().to() is int_(4) and f.params[2] is u and res is v
        if got == 15:
            return n == 2 and f.params[0].kind == 6 and f.params[0].to().kind == 11 and f.params[1] is u and res is f.params[0]
        if got == 16:
            return n == 1 and self.isPtrToInt(f.params[0], 3, False) and res.kind == 7 and res.to().kind == 6 and res.to().changes == f.params[0].changes and res.to().to() is f.params[0].to().of[0]
        if got == 17:
            return n == 3 and self.isPtrToInt(f.params[0], 3, False) and f.params[1].kind == 6 and f.params[1].changes == f.params[0].changes and f.params[1].to() is f.params[0].to().of[0] and f.params[2] is u and res.isSlice() and res.sliceMut() == f.params[0].changes and res.to() is f.params[0].to().of[1]
        if got == 18:
            return n == 3 and self.isPtrToInt(f.params[0], 3, True) and f.params[1] is u and f.params[2] is u and res is v
        if got == 19:
            return n == 3 and self.isPtrToInt(f.params[0], 3, True) and f.params[1] is u and f.params[2] is u and res.kind == 6 and res.changes and res.to() is f.params[0].to().of[0]
        if got == 20:
            return n == 2 and self.isPtrToInt(f.params[0], 1, True) and f.params[1].isByteSlice(False) and not f.params[1].sliceMut() and res is v
        if got == 21:
            return n == 1 and self.isTypeInt(f.params[0], 1) and res is u
        if got == 22:
            return n == 1 and self.isTypeInt(f.params[0], 1) and res.isByteSlice(False) and not res.sliceMut()
        if got == 23:
            return n == 2 and self.isTypeInt(f.params[0], 1) and (self.isTypeInt(f.params[1], 1) or f.params[1].isByteSlice(False) and not f.params[1].sliceMut()) and res is b
        if got == 24:
            return n == 1 and self.isTypeInt(f.params[0], 1) and res is u
        if got == 25:
            return n == 1 and f.params[0] is int_(7) and self.isTypeInt(res, 2)
        if got == 26:
            return n == 1 and f.params[0] is int_(3) and self.isTypeInt(res, 2)
        if got == 27:
            return n == 1 and self.isTypeInt(f.params[0], 2) and res is int_(7).maybe()
        if got == 28:
            return n == 1 and self.isTypeInt(f.params[0], 2) and res is int_(3).maybe()
        if got in (29, 30):
            return n == 1 and self.isTypeInt(f.params[0], 2) and self.isTypeInt(res, 2)
        if got in (31, 32, 33, 34, 35, 36, 37, 38):
            return n == 2 and self.isTypeInt(f.params[0], 2) and self.isTypeInt(f.params[1], 2) and self.isTypeInt(res, 2)
        if got in (39, 40):
            return n == 2 and self.isTypeInt(f.params[0], 2) and f.params[1] is u and self.isTypeInt(res, 2)
        if got == 41:
            return n == 2 and self.isTypeInt(f.params[0], 2) and self.isTypeInt(f.params[1], 2) and res is int_(2)
        if got == 42:
            return n == 1 and self.isTypeInt(f.params[0], 2) and res is u
        if got == 43:
            return n == 1 and self.isTypeInt(f.params[0], 2) and self.isTypeInt(res, 1)
        if got == 44:
            if not (n == 3 and f.params[0].isPtrTo(True) and res is v):
                return False
            st = f.params[0].to()
            return st.isSlice() and f.params[1] is st.to().pointer(st.sliceMut()).maybe() and f.params[2] is u
        if got == 45:
            return n == 1 and f.params[0].isSlice() and res is u
        if got == 46:
            return n == 1 and f.params[0].isSlice() and res is f.params[0].to().pointer(f.params[0].sliceMut()).maybe()
        if got == 47:
            return n == 3 and f.params[0].isSlice() and f.params[1] is u and f.params[2] is u and res is f.params[0]
        if got == 48:
            return n == 2 and f.params[0].isSlice() and f.params[1] is u and res is f.params[0]
        if got == 49:
            return n == 1 and f.params[0].isSlice() and res is f.params[0]
        if got == 50:
            return n == 1 and f.params[0].isSlice() and not f.params[0].sliceMut() and res is f.params[0].to().iterOf_2()
        if got == 51:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1].isImmutBytes() and res is b
        if got == 52:
            return n == 2 and f.params[0].isImmutBytes() and self.isTypeInt(f.params[1], 1) and res is b
        if got == 53:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1].isImmutBytes() and res is b
        if got == 54:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1] is int_(4) and res is b
        if got == 55:
            return n == 1 and f.params[0].isImmutBytes() and res is u
        if got == 56:
            return n == 2 and self.isPtrToInt(f.params[0], 6, True) and f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[1].to() is f.params[0].to().to() and res is v
        if got == 57:
            return n == 2 and self.isPtrToInt(f.params[0], 6, True) and f.params[1] is f.params[0].to().to().iterOf(f.throws_) and res is v
        if got in (58, 59):
            return n == 1 and self.isPtrToInt(f.params[0], 6, False) and res is u
        if got == 60:
            return n == 1 and self.isPtrToInt(f.params[0], 6, False) and res.isSlice() and res.sliceMut() == f.params[0].changes and res.to() is f.params[0].to().to()
        if got == 61:
            return n == 3 and self.isPtrToInt(f.params[0], 6, False) and f.params[1] is u and f.params[2] is u and res.isSlice() and res.sliceMut() == f.params[0].changes and res.to() is f.params[0].to().to()
        if got == 62:
            return n == 2 and self.isPtrToInt(f.params[0], 6, False) and f.params[1] is u and res.kind == 6 and res.changes == f.params[0].changes and res.to() is f.params[0].to().to()
        if got == 63:
            return n == 2 and self.isPtrToInt(f.params[0], 6, True) and f.params[1] is f.params[0].to().to() and res is v
        if got == 64:
            return n == 1 and self.isPtrToInt(f.params[0], 6, True) and res is f.params[0].to().to().maybe()
        if got == 65:
            if not (n == 2 and self.isPtrToInt(f.params[0], 6, True) and res is v):
                return False
            elem = f.params[0].to().to()
            return f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[1].to() is elem or elem is int_(4) and self.isTypeInt(f.params[1], 1)
        if got in (66, 67, 68):
            return n == 2 and self.isPtrToInt(f.params[0], 6, True) and f.params[1] is u and res is v
        if got == 69:
            return n == 1 and self.isPtrToInt(f.params[0], 6, True) and res is v
        if got == 70:
            return n == 1 and self.isPtrToInt(f.params[0], 6, True) and res is f.params[0].to().to().pointer(True)
        if got == 71:
            return n == 2 and self.isPtrToInt(f.params[0], 6, True) and f.params[0].to().to() is int_(4) and f.params[1] is u and res is int_(4).slice_(True)
        if got == 72:
            return n == 2 and self.isPtrToInt(f.params[0], 6, True) and f.params[0].to().to() is int_(4) and f.params[1] is u and res is v
        if got == 73:
            return n == 1 and self.isPtrToInt(f.params[0], 6, False) and res is f.params[0].to().to().iterOf_2()
        if got == 74:
            if not (n == 2 and self.isPtrToInt(f.params[0], 6, True) and res is v):
                return False
            elem = f.params[0].to().to()
            return f.params[1] is b.function([elem.pointer(False)], False)
        if got == 81:
            return n == 1 and self.isMapPtr(f.params[0], True) and res is v
        if got == 75:
            return n == 1 and self.isMapPtr(f.params[0], False) and res is u
        if got == 76:
            return n == 2 and self.isMapPtr(f.params[0], False) and res is b
        if got == 77:
            return n == 2 and self.isMapPtr(f.params[0], False) and res is f.params[0].to().of[1].maybe()
        if got == 78:
            return n == 2 and self.isMapPtr(f.params[0], False) and res is f.params[0].to().of[1].pointer(f.params[0].changes).maybe()
        if got == 79:
            return n == 3 and self.isMapPtr(f.params[0], True) and f.params[1] is f.params[0].to().of[0] and f.params[2] is f.params[0].to().of[1] and res is v
        if got == 80:
            return n == 2 and self.isMapPtr(f.params[0], True) and res is b
        if got == 82:
            if not (n == 1 and self.isMapPtr(f.params[0], False)):
                return False
            mt = f.params[0].to()
            return res is compound(9, b'', [mt.of[0], mt.of[1]]).iterOf_2()
        if got == 89:
            return n == 1 and self.isSetPtr(f.params[0], True) and res is v
        if got == 83:
            return n == 2 and self.isSetPtr(f.params[0], True) and f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[1].to() is f.params[0].to().to() and res is v
        if got == 84:
            return n == 2 and self.isSetPtr(f.params[0], True) and f.params[1] is f.params[0].to().to().iterOf(f.throws_) and res is v
        if got == 85:
            return n == 1 and self.isSetPtr(f.params[0], False) and res is u
        if got == 86:
            return n == 2 and self.isSetPtr(f.params[0], False) and res is b
        if got == 87:
            return n == 2 and self.isSetPtr(f.params[0], True) and f.params[1] is f.params[0].to().to() and res is v
        if got == 88:
            return n == 2 and self.isSetPtr(f.params[0], True) and res is b
        if got == 90:
            return n == 1 and self.isPtrToInt(f.params[0], 9, False) and res is f.params[0].to().to().iterOf_2()
        if got in (91, 92, 94, 95, 96):
            return n == 2 and f.params[0].kind == 11 and f.params[1] is f.params[0] and res is f.params[0]
        if got in (97, 98, 99, 100, 101):
            if n != 2 or f.letters or f.params[1] is not f.params[0] or res is not f.params[0]:
                return False
            a0 = f.params[0]
            return a0.kind == 0
        if got in (102, 103, 104):
            if n != 2 or f.letters or f.params[1] is not f.params[0] or res is not f.params[0]:
                return False
            a0 = f.params[0]
            return a0.kind == 0 or a0 is boolean()
        if got in (105, 106):
            if n != 2 or f.letters or res is not f.params[0]:
                return False
            a0 = f.params[0]
            a1 = f.params[1]
            return a0.kind == 0 and a1.kind == 0
        if got == 107:
            if n != 1 or f.letters or res is not f.params[0]:
                return False
            a0 = f.params[0]
            return a0.kind == 0 and a0.isSigned()
        if got == 108:
            if n != 1 or f.letters or res is not f.params[0]:
                return False
            a0 = f.params[0]
            return a0.kind == 0
        if got == 109:
            if n != 2 or f.params[1] is not f.params[0] or res is not boolean():
                return False
            a0 = f.params[0]
            return a0.kind == 0 or a0 is boolean() or self.isTypeInt(a0, 2) or a0.kind == 6 and a0.to().kind == 11 or a0.kind == 7 and a0.to().kind == 6 and a0.to().to().kind == 11
        if got == 110:
            if n != 2 or f.params[1] is not f.params[0] or res is not int_(2):
                return False
            a0 = f.params[0]
            return a0.kind == 0
        if got == 111:
            if n != 2 or f.letters or not f.params[0].isPtrTo(True) or res is not v:
                return False
            dst = f.params[0].to()
            src = f.params[1]
            return dst.kind == 0 and (src is boolean() or src.kind == 0 and src is not dst and src.widens(dst))
        if got == 93:
            return n == 1 and (f.params[0] is int_(6) or f.params[0] is int_(7)) and res is u
        if got == 112:
            return (n == 1 or n == 2 and f.params[1] is f.params[0]) and (f.params[0].kind == 11 or f.params[0] is u) and res is f.params[0].iterOf_2()
        if got == 113:
            return n == 4 and f.params[0].isImmutBytes() and f.params[1].kind == 10 and not f.params[1].throws_ and len(f.params[1].of) == 4 and f.params[1].of[0] is b and f.params[1].of[1] is int_(4) and f.params[1].of[2] is b and f.params[1].of[3].isImmutBytes() and f.params[2].isPtrTo(True) and f.params[2].to() is u and f.params[3].isPtrTo(True) and f.params[3].to() is u and res.kind == 7 and self.isTypeInt(res.to(), 1)
        if got == 114:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1].kind == 10 and not f.params[1].throws_ and len(f.params[1].of) == 4 and f.params[1].of[0] is b and f.params[1].of[1] is int_(4) and f.params[1].of[2] is int_(4) and f.params[1].of[3].isImmutBytes() and res.kind == 7 and self.isTypeInt(res.to(), 1)
        if got == 115:
            return n == 4 and f.params[0].isSlice() and not f.params[0].sliceMut() and self.isTypeInt(f.params[0].to(), 1) and f.params[1].isImmutBytes() and self.isPtrToInt(f.params[2], 1, True) and self.isPtrToInt(f.params[3], 1, True) and res is int_(2)
        if got in (116, 119):
            return n == 2 and self.isTypeInt(f.params[0], 1) and self.isPtrToInt(f.params[1], 1, True) and res is int_(2)
        if got in (117, 121):
            return n == 1 and self.isTypeInt(f.params[0], 1) and res is b
        if got == 123:
            return n == 2 and self.isTypeInt(f.params[0], 1) and self.isPtrToInt(f.params[1], 1, True) and res is b
        if got == 122:
            return n == 2 and self.isTypeInt(f.params[0], 1) and self.isPtrToInt(f.params[1], 6, True) and self.isTypeInt(f.params[1].to().of[0], 1) and res is int_(2)
        return n == 1 and self.isTypeInt(f.params[0], 1) and res is int_(2)

    def isPtrToInt(self, t, want, mutOnly):
        return t.isPtrTo(mutOnly) and self.typeIntrinsic(t.to()) == want

    def isTypeInt(self, t, want):
        return self.typeIntrinsic(t) == want

    def isMapPtr(self, t, mutOnly):
        return t.isPtrTo(mutOnly) and (self.typeIntrinsic(t.to()) == 8 or self.typeIntrinsic(t.to()) == 7)

    def isSetPtr(self, t, mutOnly):
        return t.isPtrTo(mutOnly) and (self.typeIntrinsic(t.to()) == 9 or self.typeIntrinsic(t.to()) == 10)

    def registerHookFn(self, f, id_):
        got = lookupHookFn(id_)
        if got == 0:
            raise Thrown_(Err.make(f.at.error_2(b'no function intrinsic "%"', id_)))
        if not self.hookFnFits(f, got):
            raise Thrown_(Err.make(f.at.error_5(b'@intrinsic("%") does not match %', [id_, f.said()])))
        if got in self.intFn:
            raise Thrown_(Err.make(f.at.error_2(b'@intrinsic("%") is already defined', id_)))
        if f.inferred:
            f.inferred = False
        self.intFn[got] = f
        return got

    def hookFnFits(self, f, got):
        if f.throws_ or f.yields:
            return False
        n = len(f.params)
        res = f.result
        u = int_(6)
        v = nothing()
        if got == 126:
            return len(f.letters) == 1 and n == 1 and f.params[0].kind == 11 and self.isTypeInt(res, 125) and res.of[0] is f.params[0]
        if got == 127:
            return len(f.letters) == 1 and n == 1 and f.params[0] is not nothing() and f.params[0].kind != 11 and self.isTypeInt(res, 125) and res.of[0].kind == 11
        if f.letters:
            return False
        if got in (128, 129, 130):
            return n == 0 and res is basic(17)
        if got == 131:
            return n == 2 and f.params[0] is u and f.params[1] is u and res is basic(17)
        if got == 132:
            return n == 3 and f.params[0] is u and f.params[1] is u and f.params[2] is u and res is v
        if got == 133:
            return n == 2 and f.params[0] is int_(7) and f.params[1] is int_(7) and res is int_(7)
        if got == 134:
            return n == 2 and f.params[0] is int_(3) and f.params[1] is int_(3) and res is int_(3)
        if got in (136, 137):
            return n == 2 and f.params[0] is u and f.params[1] is int_(4).pointer(False).maybe() and res.isPtrTo(True)
        if got == 138:
            return n == 1 and f.params[0] is u and res is v
        if got == 139:
            return n == 1 and f.params[0].isPtrTo(False) and res is int_(4).pointer(True)
        if got == 140:
            return n == 2 and f.params[0] is int_(4).pointer(False) and f.params[1] is u and res is v
        if got == 141:
            return n == 6 and f.params[0].kind == 7 and f.params[0].to().isPtrTo(True) and f.params[1] is u and f.params[2] is u and f.params[3] is u and f.params[4] is u and f.params[5] is int_(4).pointer(False).maybe() and res is f.params[0]
        if got == 142:
            return n == 0 and res.isSlice() and not res.sliceMut() and self.isTypeInt(res.to(), 1)
        if got == 143:
            return n == 1 and f.params[0] is int_(2) and res is v
        if got == 146:
            return n == 2 and self.isTypeInt(f.params[0], 1) and f.params[1] is f.params[0] and res is boolean()
        if got == 147:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1].isImmutBytes() and res is boolean()
        return n == 0 and res is v

    def synthesizeErr(self, items):
        found = []
        for item in items:
            if item.is_.tag == 'struct_':
                rec = self.record(item.at.text)
                if (ename := rec.errorName) is not None:
                    eat = orElse_4(rec.errorAt, rec.at)
                    if rec.types:
                        raise Thrown_(Err.make(eat.error(b'@error is not of a generic type')))
                    if rec.intrinsic == 124:
                        raise Thrown_(Err.make(eat.error(b'@error is not of @intrinsic("err")')))
                    eat.atNamed(ename).isNamed()
                    kind_ = 5 if rec.isUnion else 4
                    srcT = compound(kind_, rec.name, [])
                    boxed = rec.intrinsic != 1
                    fieldT = srcT.pointer(False) if boxed else srcT
                    found.append(ErrorVariant(ename, eat, srcT, fieldT, boxed))
            elif item.is_.tag == 'alias' and (alias := self.aliases.get(item.at.text)) and (ename := alias.errorName) is not None:
                eat = orElse_4(alias.errorAt, alias.at)
                if alias.types:
                    raise Thrown_(Err.make(eat.error(b'@error is not of a generic type')))
                eat.atNamed(ename).isNamed()
                none = []
                srcT = self.aliased(alias, none, eat)
                if srcT is nothing() or srcT.kind == 17:
                    raise Thrown_(Err.make(eat.error_2(b'@error is not of %', srcT.said())))
                if (errRec := self.hookRecord(124)) and srcT.kind == 5 and srcT.name == errRec.name:
                    raise Thrown_(Err.make(eat.error(b'@error is not of @intrinsic("err")')))
                boxed = srcT.isRecord() and self.typeIntrinsic(srcT) != 1
                fieldT = srcT.pointer(False) if boxed else srcT
                found.append(ErrorVariant(ename, eat, srcT, fieldT, boxed))
        if not (errRec := self.hookRecord(124)):
            if found:
                raise Thrown_(Err.make(found[0].at.error(b'@error requires @intrinsic("err") union Err')))
            return
        if len(found) == 0:
            raise Thrown_(Err.make(errRec.at.error(b'@intrinsic("err") has no @error types in the program')))
        for i in range(len(found)):
            for j in range(i):
                if found[i].name == found[j].name:
                    raise Thrown_(Err.make(found[i].at.error_2(b'error variant "%" is declared twice', found[i].name)))
                if found[i].srcT is found[j].srcT:
                    raise Thrown_(Err.make(found[i].at.error_5(b'error type % is already registered as @error("%")', [found[i].srcT.said(), found[j].name])))
                if found[i].boxed and found[j].srcT is found[i].fieldT or found[j].boxed and found[i].srcT is found[j].fieldT:
                    raise Thrown_(Err.make(found[i].at.error_5(b'error type % conflicts with @error("%")', [found[i].srcT.said(), found[j].name])))
        for i in range(1, len(found)):
            cur = found[i].copy()
            j = i
            while j > 0 and lessStr(cur.name, found[j - 1].name):
                _t_61 = found[j - 1].copy()
                found[j].set(_t_61)
                j -= 1
            _t_62 = cur.copy()
            found[j].set(_t_62)
        first = 0
        has0 = False
        for i in range(len(found)):
            if not has0 and self.lacks(found[i].fieldT) is None:
                first = i
                has0 = True
        if has0 and first != 0:
            lead = found[first].copy()
            j = first
            while j > 0:
                _t_63 = found[j - 1].copy()
                found[j].set(_t_63)
                j -= 1
            _t_64 = lead
            found[0].set(_t_64)
        set_(self.errVariants, found.copy())
        for v in self.errVariants:
            errRec.fields.append(Column(v.at.atNamed(v.name), v.fieldT.typing()))
        self.emitErrFns(errRec)

    def emitErrFns(self, errRec):
        fnames = []
        fats = []
        for v in self.errVariants:
            fnames.append(v.name)
            fats.append(v.at)
            f1 = errConstructFn(errRec.name, v.name, v.srcT, v.boxed, v.at)
            self.function(v.at.atNamed(b'construct'), f1)
            if v.boxed:
                f2 = errConstructFn(errRec.name, v.name, v.fieldT, False, v.at)
                self.function(v.at.atNamed(b'construct'), f2)
        none = []
        visitItem = emitUnionVisit(errRec.name, none, none, fnames, fats, errRec.at, errRec.at)
        if vf := visitItem.is_.get('function'):
            if (lp := self.litPools) and (bd := vf.body):
                vf.body = lp.desugarBody(bd)
            self.function(visitItem.at, vf)

    def apart(self):
        for name, record in list(self.records.items()):
            for i in range(len(record.fields)):
                part = record.fields[i].name
                fns = orElse_4(self.functions.get(part.text), Fns())
                for f in fns.of:
                    if f.params:
                        to_ = f.params[0].behind()
                        if to_.isRecord() and to_.name == name:
                            raise Thrown_(Err.make(f.at.error_5(b'% is a field of %: x.% would be two things', [part.text, name, part.text])))

    def checkZeroConstructs(self):
        if not (fns := self.functions.get(b'construct')):
            return
        for f in fns.of:
            if len(f.params) == 1 and f.maker == 0:
                selfT = f.params[0].to()
                seen = set()
                if not self.mayLack(selfT, seen):
                    raise Thrown_(Err.make(f.at.error_2(b'construct(x: *mut %) needs @nozero or a non-zeroable field', selfT.said())))

    def mayLack(self, t, seen):
        if t.kind in (11, 17, 6, 10):
            return True
        if t.kind in (8, 9):
            for x in t.of:
                if self.mayLack(x, seen):
                    return True
        if not t.isRecord():
            return False
        if t in seen:
            return False
        seen.add(t)
        rec = self.record(t.name)
        if rec.nozero or rec.foreign and not rec.zero:
            return True
        fields = self.fieldsOf(t)
        count = min(len(fields.names), 1) if t.kind == 5 else len(fields.names)
        for i in range(count):
            if self.mayLack(fields.types[i], seen):
                return True
        return False

    def synthesizeConstructs(self):
        self.synthesizeBaseConstructs()
        for _u_65, record in list(self.records.items()):
            self.addRecordConstructs(record)

    def makeInitFn(self):
        at = nowhere(b'__init_globals')
        f = Fn(name=b'__init_globals', at=at, result=nothing())
        self.count += 1
        inst = Instance(fn_=f, letters=Letters(), result=nothing(), id_=self.count, state=3)
        inst.vars_.extend(self.initVars)
        inst.body.extend([_x.copy() for _x in self.initActs])
        f.instances.append(inst)
        self.all_.append(inst)
        self.initFn = inst

    def checkAll(self):
        while self.checked < len(self.all_):
            instance = self.all_[self.checked]
            if instance.state == 0:
                self.ensure(instance)
            self.checked += 1

    def checkConst(self, body):
        k = Checker(p=self, letters=Letters())
        first = frameOf(b'const', nothing(), False)
        first.constBlock = True
        k.frames.append(first)
        acts = []
        k.block_(body, acts)

    def foldProgram(self):
        unmat = []
        for gname, g in list(self.globals_.items()):
            if not g.t and not g.given:
                unmat.append(gname)
        for gname in unmat:
            remove_(self.globals_, gname)
        for _u_66, g in list(self.globals_.items()):
            if (gv := g.value) and not g.fixed:
                g.value = self.foldValue(gv, False, False)
        for inst in self.all_:
            if inst.state == 3:
                self.foldActs(inst.body, False, False)
        self.optimizeComptimeProgram()

    def optimizeComptimeProgram(self):
        st = self.ctfeState()
        emptyVars = []
        st.propAllConsts = False
        for _u_67, g in list(self.globals_.items()):
            if (gv := g.value) and not g.fixed and self.valNeedsComptimeOpt(gv):
                env = {}
                g.value = self.propValue(emptyVars, gv, env, False)
        idx = 0
        while idx < len(self.all_):
            inst = self.all_[idx]
            if inst.state == 3 and not self.instHasComptime(inst) and self.instNeedsComptimeOpt(inst):
                st.propAllConsts = inst.id_ in st.specializedInsts
                env = {}
                self.propActs(inst.vars_, inst.body, env, False)
                inst.dceInstanceLocals()
            idx += 1
        st.propAllConsts = False

    def valNeedsComptimeOpt(self, v):
        if self.hasComptimeType(v.t):
            return True
        is_ = v.is_
        if (cal := is_.get('vCall')) and self.instHasComptime(cal):
            return True
        if (ctor := is_.get('vConstruct')) and self.instHasComptime(ctor):
            return True
        if (nctor := is_.get('vNewConstruct')) and self.instHasComptime(nctor):
            return True
        if (blk := is_.get('vBlock')) and self.actsNeedComptimeOpt(blk.body):
            return True
        if lam := is_.get('vLambda'):
            for vr in lam.vars_:
                if self.hasComptimeType(vr.t):
                    return True
            if self.actsNeedComptimeOpt(lam.body):
                return True
        if (lat := is_.get('vLater')) and (self.instHasComptime(lat.of) or self.valNeedsComptimeOpt(lat.call)):
            return True
        for sub in v.of:
            if self.valNeedsComptimeOpt(sub):
                return True
        return False

    def actsNeedComptimeOpt(self, acts):
        for i in range(len(acts)):
            is_ = acts[i].is_
            if s := is_.get('doLocal'):
                if self.hasComptimeType(s.named.t):
                    return True
                if (val := s.value) and self.valNeedsComptimeOpt(val):
                    return True
            elif s := is_.get('doNames'):
                for vr in s.named:
                    if self.hasComptimeType(vr.t):
                        return True
                if self.valNeedsComptimeOpt(s.value):
                    return True
            elif s := is_.get('doAssign'):
                if self.valNeedsComptimeOpt(s.to) or self.valNeedsComptimeOpt(s.value):
                    return True
            elif s := is_.get('doChange'):
                if self.valNeedsComptimeOpt(s.to) or self.valNeedsComptimeOpt(s.value):
                    return True
            elif s := is_.get('doSay'):
                if self.valNeedsComptimeOpt(s.value):
                    return True
            elif s := is_.get('doIf'):
                if (vr := s.named) and self.hasComptimeType(vr.t):
                    return True
                if self.valNeedsComptimeOpt(s.test) or self.actsNeedComptimeOpt(s.then) or self.actsNeedComptimeOpt(s.other):
                    return True
            elif s := is_.get('doLoop'):
                if (tv := s.test) and self.valNeedsComptimeOpt(tv):
                    return True
                if self.actsNeedComptimeOpt(s.body):
                    return True
            elif s := is_.get('doStep'):
                if self.actsNeedComptimeOpt(s.body) or self.actsNeedComptimeOpt(s.steps):
                    return True
            elif s := is_.get('doBlock'):
                if self.actsNeedComptimeOpt(s.body):
                    return True
            elif s := is_.get('doBreak'):
                if (bv := s.value) and self.valNeedsComptimeOpt(bv):
                    return True
            elif s := is_.get('doReturn'):
                if (rv := s.value) and self.valNeedsComptimeOpt(rv):
                    return True
            elif s := is_.get('doTail'):
                if self.valNeedsComptimeOpt(s.value):
                    return True
            elif s := is_.get('doDefer'):
                if self.actsNeedComptimeOpt(s.body):
                    return True
            elif s := is_.get('doEach'):
                for vr in s.named:
                    if self.hasComptimeType(vr.t):
                        return True
                if (er := s.err) and self.hasComptimeType(er.t):
                    return True
                if self.valNeedsComptimeOpt(s.of) or self.actsNeedComptimeOpt(s.body):
                    return True
            elif s := is_.get('doYield'):
                if self.valNeedsComptimeOpt(s.value):
                    return True
                if (st := s.stop) and self.valNeedsComptimeOpt(st):
                    return True
            elif s := is_.get('doOtherwise'):
                if self.valNeedsComptimeOpt(s.value) or self.actsNeedComptimeOpt(s.body):
                    return True
                if (th := None if s.then is None else s.then.copy()) and self.actsNeedComptimeOpt([th.copy()]):
                    return True
        return False

    def propValue(self, instVars, v, env, inBranch):
        is_ = v.is_
        if loc := is_.get('vLocal'):
            if cv := env.get(loc.id_):
                return cv.reatConst(v.at)
            return v
        if is_.tag == 'vAddress' or is_.tag == 'vSlice' or is_.tag == 'vItems':
            self.propPlaceSubexprs(instVars, v.of[0], env, inBranch)
            return self.foldValue(v, False, inBranch)
        if (op := is_.get('vLogic')) is not None:
            v.of[0] = self.propValue(instVars, v.of[0], env, inBranch)
            if n0 := v.of[0].known():
                if op == b'and' and n0.isZero():
                    return Num(False, 0).constant(boolean(), v.at)
                if op == b'or' and not n0.isZero():
                    return Num(False, 1).constant(boolean(), v.at)
                v.of[1] = self.propValue(instVars, v.of[1], env, inBranch)
                return self.foldValue(v, False, inBranch)
            envR = copyPropEnv(env)
            v.of[1] = self.propValue(instVars, v.of[1], envR, True)
            return self.foldValue(v, False, inBranch)
        if blk := is_.get('vBlock'):
            mod = {}
            collectAssignedVars(blk.body, mod)
            envB = copyPropEnv(env)
            self.propActs(instVars, blk.body, envB, inBranch)
            for vid in list(mod):
                remove_(env, vid)
            return self.foldValue(v, False, inBranch)
        if lam := is_.get('vLambda'):
            envL = immutablePropEnv(instVars, env)
            self.propActs(instVars, lam.body, envL, True)
            return v
        if lat := is_.get('vLater'):
            lat.call = self.propValue(instVars, lat.call, env, True)
            if (cal := lat.call.is_.get('vCall')) and (sc := self.trySpecializeInst(cal, lat.call.of, False)):
                lat.of = sc.inst
                lat.call.is_.set(sc.inst.kCall())
                set_(lat.call.of, sc.args.copy())
            return v
        for i in range(len(v.of)):
            v.of[i] = self.propValue(instVars, v.of[i], env, inBranch)
        foldedV = self.foldValue(v, False, inBranch)
        if cal := foldedV.is_.get('vCall'):
            if sc := self.trySpecializeInst(cal, foldedV.of, False):
                foldedV.is_.set(sc.inst.kCall())
                set_(foldedV.of, sc.args.copy())
                return self.foldValue(foldedV, False, inBranch)
        elif ctor := foldedV.is_.get('vConstruct'):
            if sc := self.trySpecializeInst(ctor, foldedV.of, True):
                foldedV.is_.set(sc.inst.kConstruct())
                set_(foldedV.of, sc.args.copy())
                return self.foldValue(foldedV, False, inBranch)
        elif (nctor := foldedV.is_.get('vNewConstruct')) and (sc := self.trySpecializeInst(nctor, foldedV.of, True)):
            foldedV.is_.set(sc.inst.kNewConstruct())
            set_(foldedV.of, sc.args.copy())
            return self.foldValue(foldedV, False, inBranch)
        return foldedV

    def propPlaceSubexprs(self, instVars, v, env, inBranch):
        is_ = v.is_
        if is_.tag == 'vIndex':
            self.propPlaceSubexprs(instVars, v.of[0], env, inBranch)
            v.of[1] = self.propValue(instVars, v.of[1], env, inBranch)
            return
        if is_.tag == 'vField' or is_.tag == 'vBits':
            self.propPlaceSubexprs(instVars, v.of[0], env, inBranch)
            return
        if is_.tag == 'vDeref':
            v.of[0] = self.propValue(instVars, v.of[0], env, inBranch)
            return
        if is_.tag == 'vLocal' or is_.tag == 'vGlobal':
            return
        if blk := is_.get('vBlock'):
            mod = {}
            collectAssignedVars(blk.body, mod)
            envB = copyPropEnv(env)
            self.propActs(instVars, blk.body, envB, inBranch)
            for vid in list(mod):
                remove_(env, vid)
            return
        for i in range(len(v.of)):
            v.of[i] = self.propValue(instVars, v.of[i], env, inBranch)

    def propActs(self, instVars, acts, env, inBranch):
        for i in range(len(acts)):
            is_ = acts[i].is_
            if s := is_.get('doLocal'):
                if val := s.value:
                    nval = self.propValue(instVars, val, env, inBranch)
                    s.value = nval
                    _t_68 = s.copy().asAct(acts[i].at)
                    acts[i].set(_t_68)
                    if self.canPropVar(s.named) and nval.isPropEnvConst():
                        env[s.named.id_] = nval
                    else:
                        remove_(env, s.named.id_)
                elif self.canPropVar(s.named):
                    if zv := self.zeroConstValue(s.named.t, acts[i].at):
                        env[s.named.id_] = zv
                    else:
                        remove_(env, s.named.id_)
                else:
                    remove_(env, s.named.id_)
            elif s := is_.get('doNames'):
                s.value = self.propValue(instVars, s.value, env, inBranch)
                if s.value.is_.tag == 'vTuple' and len(s.value.of) == len(s.named):
                    for k in range(len(s.named)):
                        vr = s.named[k]
                        part = s.value.of[k]
                        if self.canPropVar(vr) and part.isPropEnvConst():
                            env[vr.id_] = part
                        else:
                            remove_(env, vr.id_)
                else:
                    for vr in s.named:
                        remove_(env, vr.id_)
            elif s := is_.get('doAssign'):
                if s.hitOf() is None:
                    self.propPlaceSubexprs(instVars, s.to, env, inBranch)
                    s.value = self.propValue(instVars, s.value, env, inBranch)
                    _t_69 = s.copy().asAct(acts[i].at)
                    acts[i].set(_t_69)
                    if loc := s.to.is_.get('vLocal'):
                        if self.canPropVar(loc) and s.value.isPropEnvConst():
                            env[loc.id_] = s.value
                        else:
                            remove_(env, loc.id_)
                    elif s.to.is_.tag == 'vIndex' and s.to.of[0].is_.tag == 'vLocal' and s.to.of[0].t.kind == 8:
                        if loc := s.to.of[0].is_.get('vLocal'):
                            updated = False
                            if not loc.shared and s.value.isCtfeArgConst() and (prev := env.get(loc.id_)) and prev.is_.tag == 'vList' and (n := s.to.of[1].known()) and not n.below and n.size < len(prev.of):
                                nextList = prev.copied()
                                nextList.of[to_u32(n.size)] = s.value
                                env[loc.id_] = nextList
                                updated = True
                            if not updated:
                                remove_(env, loc.id_)
                    elif r := s.to.root:
                        remove_(env, r.id_)
            elif s := is_.get('doChange'):
                self.propPlaceSubexprs(instVars, s.to, env, inBranch)
                s.value = self.propValue(instVars, s.value, env, inBranch)
                _t_70 = s.copy().asAct(acts[i].at)
                acts[i].set(_t_70)
                if r := s.to.root:
                    remove_(env, r.id_)
            elif s := is_.get('doSay'):
                s.value = self.propValue(instVars, s.value, env, inBranch)
                _t_71 = s.asAct(acts[i].at)
                acts[i].set(_t_71)
            elif s := is_.get('doIf'):
                s.test = self.propValue(instVars, s.test, env, inBranch)
                foldedIf = False
                if not s.named and (n := s.test.known()):
                    chosen = s.then.copy() if not n.isZero() else s.other.copy()
                    self.propActs(instVars, chosen, env, inBranch)
                    if len(chosen) == 1:
                        _t_72 = chosen[0].copy()
                        acts[i].set(_t_72)
                    else:
                        _t_73 = DoBlock(name=b'', label=None, body=chosen.copy()).asAct(acts[i].at)
                        acts[i].set(_t_73)
                    foldedIf = True
                if not foldedIf:
                    if vr := s.named:
                        remove_(env, vr.id_)
                    mod = {}
                    collectAssignedVars(s.then, mod)
                    collectAssignedVars(s.other, mod)
                    envT = copyPropEnv(env)
                    envE = copyPropEnv(env)
                    self.propActs(instVars, s.then, envT, True)
                    self.propActs(instVars, s.other, envE, True)
                    for vid in list(mod):
                        remove_(env, vid)
            elif s := is_.get('doLoop'):
                mod = {}
                if tv := s.test:
                    tv.collectAssignedInVal(mod)
                collectAssignedVars(s.body, mod)
                for vid in list(mod):
                    remove_(env, vid)
                envL = copyPropEnv(env)
                if tv := s.test:
                    s.test = self.propValue(instVars, tv, envL, True)
                self.propActs(instVars, s.body, envL, True)
            elif s := is_.get('doStep'):
                mod = {}
                collectAssignedVars(s.body, mod)
                collectAssignedVars(s.steps, mod)
                for vid in list(mod):
                    remove_(env, vid)
                envL = copyPropEnv(env)
                self.propActs(instVars, s.body, envL, True)
                self.propActs(instVars, s.steps, envL, True)
            elif s := is_.get('doBlock'):
                mod = {}
                collectAssignedVars(s.body, mod)
                envB = copyPropEnv(env)
                self.propActs(instVars, s.body, envB, inBranch)
                for vid in list(mod):
                    remove_(env, vid)
            elif s := is_.get('doBreak'):
                if bv := s.value:
                    s.value = self.propValue(instVars, bv, env, inBranch)
            elif s := is_.get('doReturn'):
                if rv := s.value:
                    s.value = self.propValue(instVars, rv, env, inBranch)
            elif s := is_.get('doTail'):
                for j in range(len(s.value.of)):
                    s.value.of[j] = self.propValue(instVars, s.value.of[j], env, inBranch)
                if (cal := s.value.is_.get('vCall')) and (sc := self.trySpecializeInst(cal, s.value.of, False)):
                    s.value.is_.set(sc.inst.kCall())
                    set_(s.value.of, sc.args.copy())
                    _t_74 = s.copy().asAct(acts[i].at)
                    acts[i].set(_t_74)
            elif s := is_.get('doDefer'):
                envD = immutablePropEnv(instVars, env)
                self.propActs(instVars, s.body, envD, inBranch)
            elif s := is_.get('doEach'):
                s.of = self.propValue(instVars, s.of, env, inBranch)
                mod = {}
                for vr in s.named:
                    mod[vr.id_] = None
                if er := s.err:
                    mod[er.id_] = None
                collectAssignedVars(s.body, mod)
                for vid in list(mod):
                    remove_(env, vid)
                envL = copyPropEnv(env)
                self.propActs(instVars, s.body, envL, True)
            elif s := is_.get('doYield'):
                s.value = self.propValue(instVars, s.value, env, inBranch)
                if st := s.stop:
                    s.stop = self.propValue(instVars, st, env, inBranch)
            elif s := is_.get('doOtherwise'):
                s.value = self.propValue(instVars, s.value, env, inBranch)
                mod = {}
                collectAssignedVars(s.body, mod)
                envO = copyPropEnv(env)
                self.propActs(instVars, s.body, envO, True)
                for vid in list(mod):
                    remove_(env, vid)
                if th := None if s.then is None else s.then.copy():
                    tmp = []
                    tmp.append(th)
                    self.propActs(instVars, tmp, env, inBranch)
                    s.then = tmp[0].copy()

    def canPropVar(self, vr):
        return not vr.shared and (self.ctfeState().propAllConsts or self.hasComptimeType(vr.t))

    def trySpecializeInst(self, cal, callArgs, isCtor):
        if cal.fn_.foreign:
            return None
        if not self.tryEnsureInst(cal):
            return None
        offset = 1 if isCtor else 0
        anyComptime = False
        if len(cal.params) != len(callArgs) + offset:
            return None
        for i in range(offset, len(cal.params)):
            if self.hasComptimeType(cal.params[i]):
                anyComptime = True
                if not callArgs[i - offset].isCtfeArgConst():
                    return None
        if not anyComptime:
            return None
        kb = Buf_()
        kb.extend(b'S:')
        kb.extend(toStr(cal.id_))
        kb.append(40)
        keptArgs = []
        for i in range(offset, len(cal.params)):
            arg = callArgs[i - offset]
            if self.hasComptimeType(cal.params[i]):
                kb.extend(toStr(i))
                kb.append(61)
                appendConstKey(kb, arg)
                kb.append(59)
            else:
                keptArgs.append(arg)
        kb.append(41)
        skey = bytes(kb)
        st = self.ctfeState()
        if existing := st.specs.get(skey):
            return SpecCall(existing, keptArgs)
        ctx = CloneCtx()
        keptVars = []
        bindVars = []
        bindActs = []
        for vr in cal.vars_:
            ctx.cloneVar(vr)
        specFn = Fn(name=cal.fn_.name, at=cal.fn_.at, of=cal.fn_.of, result=cal.result, throws_=cal.throws_, autoThrows=cal.fn_.autoThrows, yields=cal.fn_.yields, maker=cal.fn_.maker, foreign=False, unsafe_=cal.fn_.unsafe_, inferred=False, fromArchive=cal.fn_.fromArchive, intrinsic=0)
        specParams = []
        for i in range(len(cal.params)):
            pt = cal.params[i]
            if i >= offset and self.hasComptimeType(pt):
                if origVar := cal.given(i):
                    pVar = ctx.cloneVar(origVar)
                    cArg = callArgs[i - offset]
                    pVar.param = False
                    pVar.fixed = False
                    bindVars.append(pVar)
                    bindActs.append(DoLocal(pVar, cArg.reatConst(pVar.at)).asAct(pVar.at))
            else:
                if origVar := cal.given(i):
                    keptVars.append(ctx.cloneVar(origVar))
                specParams.append(pt)
                specFn.params.append(pt)
                if i < len(cal.fn_.names):
                    specFn.names.append(cal.fn_.names[i])
                else:
                    specFn.names.append(None)
        finalVars = []
        finalVars.extend(keptVars)
        finalVars.extend(bindVars)
        for vr in cal.vars_:
            if not vr.param:
                finalVars.append(ctx.cloneVar(vr))
        clonedBody = ctx.cloneActs(cal.body)
        finalBody = []
        finalBody.extend([_x.copy() for _x in bindActs])
        finalBody.extend([_x.copy() for _x in clonedBody])
        self.count += 1
        specInst = Instance(fn_=specFn, letters=Letters(), params=specParams.copy(), result=cal.result, throws_=cal.throws_, vars_=finalVars.copy(), body=finalBody, leaves=cal.leaves, gives=cal.gives, at=cal.at, id_=self.count, state=3)
        specFn.instances.append(specInst)
        st.specs[skey] = specInst
        st.specializedInsts.add(specInst.id_)
        self.all_.append(specInst)
        return SpecCall(specInst, keptArgs)

    def instNeedsComptimeOpt(self, inst):
        for vr in inst.vars_:
            if self.hasComptimeType(vr.t):
                return True
        return self.actsNeedComptimeOpt(inst.body)

    def unthrown(self):
        prevCount = len(self.all_)
        e = Errors(p=self)
        i = 0
        more = True
        while more or i < len(self.all_):
            more = False
            for gname, g in list(self.globals_.items()):
                if gname not in e.globalsDone:
                    e.globalsDone[gname] = True
                    if v := g.value:
                        g.value = e.value(v)
                        more = True
            while i < len(self.all_):
                e.function(self.all_[i])
                i += 1
            self.checkAll()
        for k in range(prevCount, len(self.all_)):
            if self.all_[k].state == 3:
                self.foldActs(self.all_[k].body, False, False)

    def compactConstArrays(self):
        if not (entryFn := self.entry):
            return
        if len(entryFn.instances) == 0:
            return
        sc = ReachScan(p=self)
        for gname, g in list(self.globals_.items()):
            if g.fixed and g.intrinsic == 0 and (gt := g.t) and gt.kind == 8 and g.value:
                sc.arrays[gname] = ArrayUsage()
                sc.arrayNames.append(gname)
        if len(sc.arrays) == 0:
            return
        sc.addInstRoot(entryFn.instances[0])
        if init := self.initFn:
            sc.addInstRoot(init)
        for hid in range(124, 145 + 1):
            if hf := self.intFn.get(hid):
                for hInst in hf.instances:
                    sc.addInstRoot(hInst)
            if hg := self.intGlobal.get(hid):
                sc.addGlobRoot(hg)
        wi = 0
        wg = 0
        while wi < len(sc.workInst) or wg < len(sc.workGlob):
            while wi < len(sc.workInst):
                sc.scanActs(sc.workInst[wi].body)
                wi += 1
            while wg < len(sc.workGlob):
                g = sc.workGlob[wg]
                if g.name not in sc.arrays:
                    if gv := g.value:
                        sc.scanValue(gv)
                elif (usage := sc.arrays.get(g.name)) and usage.escapesWhole and (gv := g.value):
                    sc.scanValue(gv)
                wg += 1
            for gname in sc.arrayNames:
                if (usage := sc.arrays.get(gname)) and not usage.escapesWhole and gname in sc.seenGlob and (g := self.globals_.get(gname)) and (gt := g.t) and (gv := g.value):
                    while usage.scannedUpTo < len(usage.usedList):
                        idx = usage.usedList[usage.scannedUpTo]
                        if elem := self.extractConstArrayElem(gv, gt.to(), idx):
                            sc.scanValue(elem)
                        usage.scannedUpTo += 1
        toDelete = []
        anyCompacted = False
        for gname in sc.arrayNames:
            if (usage := sc.arrays.get(gname)) and not usage.escapesWhole and (g := self.globals_.get(gname)) and (gt := g.t) and (gv := g.value):
                keptCount = len(usage.usedIndices)
                if keptCount == 0:
                    toDelete.append(gname)
                elif keptCount < gt.count:
                    newElems = []
                    newIdx = 0
                    for oldIdx in range(gt.count):
                        if oldIdx in usage.usedIndices:
                            if elem := self.extractConstArrayElem(gv, gt.to(), oldIdx):
                                newElems.append(elem)
                                usage.remap[oldIdx] = newIdx
                                newIdx += 1
                            else:
                                usage.escapesWhole = True
                    if not usage.escapesWhole and len(newElems) == keptCount:
                        newT = gt.to().array(keptCount)
                        newList = Kind('vList', ()).asValue(newT, gv.at)
                        newList.of.extend(newElems)
                        g.t = newT
                        g.value = newList
                        usage.compacted = True
                        anyCompacted = True
        for gname in toDelete:
            remove_(self.globals_, gname)
        if anyCompacted:
            for inst in sc.workInst:
                sc.rewriteCompactedActs(inst.body)
            for g in sc.workGlob:
                if gv := g.value:
                    sc.rewriteCompactedValue(gv)

    def extractConstArrayElem(self, arrVal, elemT, idx):
        if arrVal.is_.tag == 'vList' and idx < len(arrVal.of):
            return arrVal.of[idx]
        if wh := arrVal.is_.get('vWhole'):
            for i in range(len(arrVal.of)):
                if wh.which[i].index == idx:
                    return arrVal.of[i]
            return self.zeroConstValue(elemT, arrVal.at)
        return None

    def checkNoComptimeSurvives(self):
        st = self.ctfeState()
        sc = ReachScan(p=self)
        if (entryFn := self.entry) and entryFn.instances:
            sc.addInstRoot(entryFn.instances[0])
            if init := self.initFn:
                sc.addInstRoot(init)
            for hid in range(124, 145 + 1):
                if hf := self.intFn.get(hid):
                    for hInst in hf.instances:
                        sc.addInstRoot(hInst)
                if hg := self.intGlobal.get(hid):
                    sc.addGlobRoot(hg)
        for inst in self.all_:
            if inst.state == 3 and not inst.fn_.fromArchive and not self.instHasComptime(inst) and inst.id_ not in st.ctfeEvaluatedInsts:
                sc.addInstRoot(inst)
        for _u_75, g in list(self.globals_.items()):
            if not g.fromArchive and not g.fixed:
                sc.addGlobRoot(g)
        wi = 0
        wg = 0
        while wi < len(sc.workInst) or wg < len(sc.workGlob):
            while wi < len(sc.workInst):
                sc.scanActs(sc.workInst[wi].body)
                wi += 1
            while wg < len(sc.workGlob):
                if gv := sc.workGlob[wg].value:
                    sc.scanValue(gv)
                wg += 1
        for inst in sc.workInst:
            at = orElse_4(inst.at, inst.fn_.at)
            for pt in inst.params:
                self.checkTypeNoComptime(pt, at)
            self.checkTypeNoComptime(inst.result, at)
            self.checkActsNoComptime(inst.body)
            for vr in inst.vars_:
                self.checkTypeNoComptime(vr.t, vr.at)
        for g in sc.workGlob:
            if gt := g.t:
                self.checkTypeNoComptime(gt, g.at)
            if gv := g.value:
                self.checkValueNoComptime(gv)

    def checkTypeNoComptime(self, t, at):
        if self.hasComptimeType(t):
            raise Thrown_(Err.make(at.error_2(b'% is @comptime: it cannot be used at runtime', t.said())))

    def checkActsNoComptime(self, acts):
        for i in range(len(acts)):
            is_ = acts[i].is_
            if s := is_.get('doLocal'):
                self.checkTypeNoComptime(s.named.t, s.named.at)
                if val := s.value:
                    self.checkValueNoComptime(val)
            elif s := is_.get('doNames'):
                for vr in s.named:
                    self.checkTypeNoComptime(vr.t, vr.at)
                self.checkValueNoComptime(s.value)
            elif s := is_.get('doAssign'):
                self.checkValueNoComptime(s.to)
                self.checkValueNoComptime(s.value)
            elif s := is_.get('doChange'):
                self.checkValueNoComptime(s.to)
                self.checkValueNoComptime(s.value)
            elif s := is_.get('doSay'):
                self.checkValueNoComptime(s.value)
            elif s := is_.get('doIf'):
                if vr := s.named:
                    self.checkTypeNoComptime(vr.t, vr.at)
                self.checkValueNoComptime(s.test)
                self.checkActsNoComptime(s.then)
                self.checkActsNoComptime(s.other)
            elif s := is_.get('doLoop'):
                if tv := s.test:
                    self.checkValueNoComptime(tv)
                self.checkActsNoComptime(s.body)
            elif s := is_.get('doStep'):
                self.checkActsNoComptime(s.body)
                self.checkActsNoComptime(s.steps)
            elif s := is_.get('doBlock'):
                self.checkActsNoComptime(s.body)
            elif s := is_.get('doBreak'):
                if bv := s.value:
                    self.checkValueNoComptime(bv)
            elif s := is_.get('doReturn'):
                if rv := s.value:
                    self.checkValueNoComptime(rv)
            elif s := is_.get('doTail'):
                self.checkValueNoComptime(s.value)
            elif s := is_.get('doDefer'):
                self.checkActsNoComptime(s.body)
            elif s := is_.get('doEach'):
                for vr in s.named:
                    self.checkTypeNoComptime(vr.t, vr.at)
                if er := s.err:
                    self.checkTypeNoComptime(er.t, er.at)
                self.checkValueNoComptime(s.of)
                self.checkActsNoComptime(s.body)
            elif s := is_.get('doYield'):
                self.checkValueNoComptime(s.value)
                if st := s.stop:
                    self.checkValueNoComptime(st)
            elif s := is_.get('doOtherwise'):
                self.checkValueNoComptime(s.value)
                self.checkActsNoComptime(s.body)
                if th := None if s.then is None else s.then.copy():
                    self.checkActsNoComptime([th])

    def checkValueNoComptime(self, v):
        self.checkTypeNoComptime(v.t, v.at)
        is_ = v.is_
        if szT := is_.get('vSize'):
            self.checkTypeNoComptime(szT, v.at)
        if blk := is_.get('vBlock'):
            self.checkActsNoComptime(blk.body)
        if lam := is_.get('vLambda'):
            for vr in lam.vars_:
                self.checkTypeNoComptime(vr.t, vr.at)
            self.checkActsNoComptime(lam.body)
        if lat := is_.get('vLater'):
            self.checkValueNoComptime(lat.call)
        if fam := is_.get('vFam'):
            if h := fam.head:
                self.checkValueNoComptime(h)
            for it in fam.items:
                self.checkValueNoComptime(it)
        for sub in v.of:
            self.checkValueNoComptime(sub)

    def madeAs(self, name, to_, llvm):
        if llvm and not isRaised(b'wasm'):
            raise Thrown_(Err.make(placeOf(to_, 0).error(b'--llvm makes a .wasm or .ll')))
        if isRaised(b'go'):
            return self.asGo(name)
        raise Thrown_(Err.make(placeOf(to_, 0).error(b'this compiler has no such output')))

    def asGo(self, name):
        way = self.wayIn(name)
        g = Go(p=self, at=way.fn_.at)
        words_2(g.words, G.GO_WORDS)
        for line in split(G.GO_RUNTIME, 10):
            if (of := after(line, b'func c__')) is not None:
                g.cs[bytes(upTo(of, 40))] = True
            elif (of := after(line, b'type c__')) is not None:
                g.cStructs[bytes(upTo(of, 32))] = True
        initName = None
        if init := self.initFn:
            initName = g.function(init)
        endName = None
        if (f := self.hookFn(145)) and f.instances:
            endName = g.function(f.instances[0])
        g.say(b'// ---- % ----', name)
        g.say_2(b'')
        g.say(b'func main() { run__(%) }', g.function(way))
        i = 0
        while i < len(g.todo):
            of = g.todo[i]
            g.say_2(b'')
            if x := of.of:
                g.body(x, of.name)
            elif t := of.struct_:
                g.structOf(t, of.name)
            i += 1
        if (name_ := initName) is not None:
            g.inits.append(filled_4(b'\t%()', [name_]))
        if (name_ := endName) is not None:
            g.inits.append(filled_4(b'\tatEnd__ = func() { %() }', [name_]))
        def _fn_76(o):
            o.out_5(G.GO_RUNTIME).nl()
            for line in g.lines:
                o.out(line).nl()
            o.nl()
            for line in g.globals_:
                o.out(line).nl()
            if g.inits:
                o.nl().out(b'func init() {').nl()
                for line in g.inits:
                    o.out(line).nl()
                o.outChar(125).nl()
        return fmtStr(_fn_76)

    def wayIn(self, name):
        if (f := self.entry) and f.instances:
            return f.instances[0]
        raise Thrown_(Err.make(noWayIn(name)))

    def gives(self, t):
        if t.throws_:
            return self.errorOf(t.to())
        return t.to()

    def hasCustomSame(self, t):
        if not (fns := self.functions.get(b'same')):
            return False
        for f in fns.of:
            if len(f.params) == 2 and f.intrinsic != 109:
                p0 = f.params[0]
                p1 = f.params[1]
                if p0.kind != 11 and p1.kind != 11:
                    l = Letters()
                    if t.unified(p0, l) and t.unified(p1, l):
                        return True
                    if t.isRecord():
                        l2 = Letters()
                        if t.unified(p0.behind(), l2) and t.unified(p1.behind(), l2):
                            return True
        return False

    def covered(self, s):
        if not (cv := G.COVERING):
            return
        if (n := s.hitOf()) is not None:
            cv.all_[n].made = True


class Record(Struct_):
    _f = {
        'name': b'',
        'at': None,
        'types': list,
        'fields': list,
        'foreign': False,
        'isUnion': False,
        'comptime': False,
        'opaque': False,
        'zero': False,
        'nozero': False,
        'madeAuto': False,
        'intrinsic': 0,
        'errorName': None,
        'errorAt': None,
        'layout': None
    }
    _vals = {'types': 0, 'fields': 0}


class Column(Struct_):
    _f = {'name': None, 'of': lambda: Typing()}
    _vals = {'of': 0}


class Typing(Union_):
    _tag0 = 'said'
    _val0 = staticmethod(lambda: Shape())
    _vals = {'said': 0}


class Layout(Struct_):
    _f = {
        'size': 0,
        'align': 0,
        'bits': list,
        'at': list,
        'wide': list,
        'overlaps': list,
        'plain': False,
        'opaque': False
    }
    _vals = {'bits': 0, 'at': 0, 'wide': 0, 'overlaps': 0}

    def hasOverlap(self, name):
        for x in self.overlaps:
            if x == name:
                return True
        return False

    def hasBits(self, name):
        for x in self.bits:
            if x == name:
                return True
        return False


class Aliased(Struct_):
    _f = {
        'name': b'',
        'at': None,
        'types': list,
        'of': Shape,
        'open_': False,
        'errorName': None,
        'errorAt': None
    }
    _vals = {'types': 0, 'of': 0}


class Global_(Struct_):
    _f = {
        'name': b'',
        'at': None,
        'fixed': False,
        'fromArchive': False,
        'given': None,
        't': None,
        'value': None,
        'open_': False,
        'initDone': False,
        'intrinsic': 0,
        'called': None
    }
    _vals = {'given': 0}

    def kGlobal(self):
        return Kind('vGlobal', self)


class Value(Struct_):
    _f = {
        'is_': lambda: Kind(),
        't': None,
        'at': None,
        'of': list,
        'place': False,
        'changes': False,
        'escapes': False,
        'root': None,
        'throws_': False,
        'raises': False
    }
    _vals = {'is_': 0, 'of': 0}

    def some(self):
        if self.t.kind == 17:
            raise Thrown_(Err.make(self.at.error(b'this gives nothing')))
        return self

    def isStrictArg(self):
        return self.t.kind != 16

    def quickCompatible(self, p):
        if self.t is p:
            return True
        if p.isStrictParamType() and self.isStrictArg():
            return False
        if p.kind == 6 and not p.changes and not p.to().isOpen():
            if self.t.kind == 6:
                return self.t.to() is p.to()
            return False
        return True

    def received(self, of, mat):
        t = self.t
        if of.kind == 11 or t.kind == 7:
            return self
        if of.kind == 6 and t.kind != 6:
            if self.place:
                if self.changes or not of.changes:
                    return self.address(self.at)
                return None
            if self.canMaterialize():
                mat.v = 1
                return Kind('vAddress', ()).asValue(t.pointer(True), self.at).with_(self)
            return None
        if of.isSlice() and t.kind in (8, 6):
            array_ = self.behind(self.at) if t.kind == 6 else self
            if array_.t.kind != 8:
                return None
            if array_.place:
                if of.sliceMut() and not array_.changes:
                    return None
                array_.address(self.at)
                s = array_.t.to().slice_(of.sliceMut())
                return Kind('vSlice', ()).asValue(s, self.at).with_(array_)
            mat.v = 3 if of.sliceMut() else 2
            return Kind('vSlice', ()).asValue(t.to().slice_(of.sliceMut()), self.at).with_(self)
        if t.kind == 6 and of.kind not in (6, 7):
            return self.behind(self.at)
        return self

    def address(self, at):
        if not self.place:
            raise Thrown_(Err.make(at.error(b'this is nowhere: name it, and then say where it is')))
        if bits := self.is_.get('vBits'):
            raise Thrown_(Err.make(at.error_2(b'% is some bits: no pointer is to them', bits.name)))
        made = Kind('vAddress', ()).asValue(self.t.pointer(self.changes), at).with_(self)
        if x := self.root:
            x.changed = True
            x.shared = True
        return made

    def with_(self, part):
        self.of.append(part)
        return self

    def canMaterialize(self):
        t = self.t
        if t.kind in (3, 7) or t.kind >= 11:
            return False
        return self.is_.tag != 'vBits' and self.is_.tag != 'vVariant'

    def behind(self, at):
        if self.t.kind == 7:
            raise Thrown_(Err.make(at.error_2(b'this is a %, which may be none: if x = ..., or an else', self.t.said())))
        if self.t.kind != 6:
            raise Thrown_(Err.make(at.error_2(b'a * is of a pointer, not of a %', self.t.said())))
        made = Kind('vDeref', ()).asValue(self.t.to(), at).with_(self)
        made.place = True
        made.changes = self.t.changes
        return made

    def untyped(self):
        if frame := self.is_.get('vLambda'):
            return frame.tree
        return None

    def as_(self, t):
        return Kind('vAs', ()).asValue(t, self.at).with_(self)

    def copied(self):
        made = Value(is_=self.is_.copy(), t=self.t, at=self.at, place=self.place, changes=self.changes, escapes=self.escapes, root=self.root, throws_=self.throws_, raises=self.raises)
        made.of.extend(self.of)
        return made

    def fnName(self):
        if self.t.kind == 14:
            return self.t.name
        return None

    def pendingOf(self):
        if self.t.kind != 18:
            return None
        return self.callOf()

    def callOf(self):
        if call := self.is_.get('vCall'):
            return call
        return None

    def goes(self, t):
        s = self.t
        if s is t:
            return True
        if t.kind == 7 and (s.kind == 12 or self.goes(t.to())):
            return True
        if s.kind == 13:
            if t.kind != 8 or t.count != len(self.of):
                return False
            for item in self.of:
                if not item.goes(t.to()):
                    return False
            return True
        return s.kind != 12 and s.relaxed_2(t, Letters())

    def callee(self):
        if self.is_.tag == 'vConstruct':
            return self.t.name
        if self.is_.tag == 'vNewConstruct':
            return self.t.to().name
        if of := self.callOf():
            return of.fn_.name
        if (of := self.is_.get('vThrough')) is not None:
            return of
        if of := self.is_.get('vLocal'):
            return of.name
        return b'this'

    def known(self):
        return self.is_.get('vConst')

    def isCtfeArgConst(self):
        if self.isConstant():
            return True
        is_ = self.is_
        if is_.tag == 'vAddress' or is_.tag == 'vSlice' or is_.tag == 'vItems':
            return self.of[0].isConstPlace()
        if is_.tag == 'vListed':
            return self.of[0].isCtfeArgConst()
        if is_.tag != 'vWhole' and is_.tag != 'vList' and is_.tag != 'vMake' and is_.tag != 'vTuple' and is_.tag != 'vAs' and is_.tag != 'vCast':
            return False
        for x in self.of:
            if not x.isCtfeArgConst():
                return False
        return True

    def isConstant(self):
        is_ = self.is_
        if self.known() or is_.tag == 'vUnit' or is_.tag == 'vNull' or is_.tag == 'vText' or is_.tag == 'vEmbed' or is_.tag == 'vBig' or is_.tag == 'vFunction' or is_.tag == 'vOfC':
            return True
        if fam := is_.get('vFam'):
            if (h := fam.head) and not h.isConstant():
                return False
            for item in fam.items:
                if not item.isConstant():
                    return False
            return True
        if is_.tag != 'vWhole' and is_.tag != 'vList' and is_.tag != 'vMake' and is_.tag != 'vTuple' and is_.tag != 'vAs' and is_.tag != 'vCast':
            return False
        for x in self.of:
            if not x.isConstant():
                return False
        return True

    def isConstPlace(self):
        if g := self.is_.get('vGlobal'):
            return g.fixed
        if self.is_.tag == 'vField':
            return self.of[0].isConstPlace()
        if self.is_.tag == 'vIndex' and self.of[0].t.kind == 8 and (n := self.of[1].known()):
            return not n.below and n.size < self.of[0].t.count and self.of[0].isConstPlace()
        return False

    def reatConst(self, at):
        made = self.reatConstSub(at)
        made.place = False
        return made

    def reatConstSub(self, at):
        made = self.copied()
        made.at = at
        made.changes = False
        made.root = None
        made.of.clear()
        for sub in self.of:
            made.of.append(sub.reatConstSub(at))
        return made

    def isObviouslyImpureVal(self):
        is_ = self.is_
        if is_.tag == 'vCallOfC' or is_.tag == 'vPlaceOfC' or is_.tag == 'vCast':
            return True
        if (g := is_.get('vGlobal')) and not g.fixed and g.intrinsic != 144:
            return True
        if cal := is_.get('vCall'):
            id_ = cal.fn_.intrinsic
            if id_ in (115, 116, 117, 118, 119, 120, 121, 122, 123, 136, 137, 138, 139, 140, 141, 142, 143, 145):
                return True
        for sub in self.of:
            if sub.isObviouslyImpureVal():
                return True
        if (lat := is_.get('vLater')) and lat.call.isObviouslyImpureVal():
            return True
        if (blk := is_.get('vBlock')) and isObviouslyImpureActs(blk.body):
            return True
        return False

    def isFixed(self):
        is_ = self.is_
        if of := is_.get('vBlock'):
            return not of.label.last
        return self.known() is not None or is_.tag == 'vUnit' or is_.tag == 'vNull' or is_.tag == 'vText' or is_.tag == 'vEmbed' or is_.tag == 'vFam' or is_.tag == 'vBig' or is_.tag == 'vFunction' or is_.tag == 'vSize' or is_.tag == 'vGot'

    def isYielding(self):
        if of := self.callOf():
            return of.fn_.yields
        return False

    def calleeSaid(self):
        if of := self.callOf():
            return of.fn_.said()
        return self.callee()

    def stepTarget(self):
        if x := self.is_.get('vLocal'):
            return StepTarget(x, None)
        if f := self.is_.get('vField'):
            if x := self.of[0].is_.get('vLocal'):
                return StepTarget(x, f.name)
            if inner := self.of[0].stepTarget():
                return StepTarget(inner.var_, inner.field)
            return None
        if self.is_.tag == 'vIndex':
            return self.of[0].stepTarget()
        return None

    def forbidStepMutVal(self, targets):
        if self.is_.tag == 'vAddress' and self.t.changes and (t := self.of[0].stepTarget()) and hasConflict(targets, t):
            raise Thrown_(Err.make(self.at.error_2(b'% is changed by step: not inside its block', t.var_.name)))
        for arg in self.of:
            arg.forbidStepMutVal(targets)
        if blk := self.is_.get('vBlock'):
            forbidStepMut(blk.body, targets)
        if lam := self.is_.get('vLambda'):
            forbidStepMut(lam.body, targets)

    def asGiven(self):
        return Given('got', self)

    def items(self, at):
        t = self.t.to().pointer(self.changes)
        self.address(at)
        return Kind('vItems', ()).asValue(t, at).with_(self)

    def later(self, of):
        return self.kLater(of).asValue(self.t.iterOf(self.throws_), self.at)

    def kLater(self, of):
        return Kind('vLater', VLater(call=self, of=of))

    def collectAssignedInVal(self, out):
        if blk := self.is_.get('vBlock'):
            collectAssignedVars(blk.body, out)
        for sub in self.of:
            sub.collectAssignedInVal(out)

    def isPropEnvConst(self):
        return self.is_.tag != 'vFunction' and self.isCtfeArgConst()

    def collectPinnedVal(self, pinned):
        added = False
        is_ = self.is_
        if (blk := is_.get('vBlock')) and collectPinnedActs(blk.body, pinned):
            added = True
        if lam := is_.get('vLambda'):
            for vr in lam.vars_:
                if vr.param and addPinnedId(pinned, vr.id_):
                    added = True
            if collectPinnedActs(lam.body, pinned):
                added = True
        if (lat := is_.get('vLater')) and lat.call.collectPinnedVal(pinned):
            added = True
        for sub in self.of:
            if sub.collectPinnedVal(pinned):
                added = True
        return added

    def isPureDiscardable(self, pinned):
        if self.isCtfeArgConst():
            return True
        is_ = self.is_
        if loc := is_.get('vLocal'):
            return loc.id_ not in pinned
        if is_.tag == 'vSize' or is_.tag == 'vGot':
            return True
        if is_.tag == 'vAddress' or is_.tag == 'vSlice' or is_.tag == 'vItems':
            return self.of[0].isPureDiscardable(pinned)
        if is_.tag == 'vField' or is_.tag == 'vAs' or is_.tag == 'vWrap':
            return self.of[0].isPureDiscardable(pinned)
        if is_.tag == 'vIndex' and self.of[0].t.kind == 8 and (n := self.of[1].known()):
            return not n.below and n.size < self.of[0].t.count and self.of[0].isPureDiscardable(pinned)
        if is_.tag == 'vList' or is_.tag == 'vListed' or is_.tag == 'vMake' or is_.tag == 'vTuple' or is_.tag == 'vWhole':
            for sub in self.of:
                if not sub.isPureDiscardable(pinned):
                    return False
            return True
        return False

    def deadStoreLocalOf(self):
        if loc := self.is_.get('vLocal'):
            if not loc.shared and not loc.param:
                return loc
            return None
        if self.is_.tag == 'vField' and self.of[0].t.kind == 4 and not self.of[0].t.isSlice():
            return self.of[0].deadStoreLocalOf()
        if self.is_.tag == 'vIndex' and self.of[0].t.kind == 8 and (n := self.of[1].known()) and not n.below and n.size < self.of[0].t.count:
            return self.of[0].deadStoreLocalOf()
        return None

    def countReadsVal(self, reads, decls):
        is_ = self.is_
        if loc := is_.get('vLocal'):
            reads[loc.id_] = None
            return
        if blk := is_.get('vBlock'):
            countReadsActs(blk.body, reads, decls)
            return
        if lam := is_.get('vLambda'):
            for vr in lam.vars_:
                if vr.param:
                    decls[vr.id_] = None
            countReadsActs(lam.body, reads, decls)
            return
        if lat := is_.get('vLater'):
            lat.call.countReadsVal(reads, decls)
            return
        for sub in self.of:
            sub.countReadsVal(reads, decls)

    def sweepDeadVal(self, reads, pinned):
        changed = False
        is_ = self.is_
        if (blk := is_.get('vBlock')) and sweepDeadActs(blk.body, reads, pinned):
            changed = True
        if (lam := is_.get('vLambda')) and sweepDeadActs(lam.body, reads, pinned):
            changed = True
        if (lat := is_.get('vLater')) and lat.call.sweepDeadVal(reads, pinned):
            changed = True
        for sub in self.of:
            if sub.sweepDeadVal(reads, pinned):
                changed = True
        return changed

    def pruneLambdaVarsVal(self, live):
        if blk := self.is_.get('vBlock'):
            pruneLambdaVarsActs(blk.body, live)
        if lam := self.is_.get('vLambda'):
            kept = []
            for vr in lam.vars_:
                if vr.param or vr.shared or vr.id_ in live:
                    kept.append(vr)
            set_(lam.vars_, kept.copy())
            pruneLambdaVarsActs(lam.body, live)
        if lat := self.is_.get('vLater'):
            lat.call.pruneLambdaVarsVal(live)
        for sub in self.of:
            sub.pruneLambdaVarsVal(live)

    def again(self, x):
        return self.is_.copy().asValue(self.t, x.at).with_(x)

    def isPlain(self):
        return self.is_.tag == 'vCall' or self.is_.tag == 'vThrough'

    def hasFunction(self):
        if self.is_.tag == 'vFunction':
            return True
        for of in self.of:
            if of.hasFunction():
                return True
        return False

    def isQuiet(self):
        is_ = self.is_
        if is_.tag == 'vCall' or is_.tag == 'vCallOfC' or is_.tag == 'vThrough' or is_.tag == 'vConstruct' or is_.tag == 'vNewConstruct' or is_.tag == 'vBlock' or is_.tag == 'vLater':
            return self.known() is not None
        for x in self.of:
            if not x.isQuiet():
                return False
        return True

    def isStill(self):
        is_ = self.is_
        if self.isFixed() or is_.tag == 'vLambda':
            return True
        if x := is_.get('vLocal'):
            return not x.shared
        if is_.tag == 'vAddress' or is_.tag == 'vSlice':
            return self.of[0].isStillThere()
        if is_.tag == 'vGlobal' or is_.tag == 'vDeref' or not self.isQuiet():
            return False
        if is_.tag == 'vIndex' and self.of[0].t.isSlice():
            return False
        for x in self.of:
            if not x.isStill():
                return False
        return True

    def isStillThere(self):
        is_ = self.is_
        if is_.tag == 'vLocal' or is_.tag == 'vGlobal':
            return True
        if is_.tag == 'vField':
            return self.of[0].isStillThere()
        if is_.tag == 'vDeref':
            return self.of[0].isStill()
        if is_.tag == 'vIndex':
            base = self.of[0]
            there_ = base.isStill() if base.t.isSlice() else base.isStillThere()
            return there_ and self.of[1].isStill()
        return self.isStill()

    def isCall(self):
        is_ = self.is_
        if call := is_.get('vCall'):
            return not call.fn_.foreign
        if ctor := is_.get('vConstruct'):
            return not ctor.fn_.foreign
        if ctor := is_.get('vNewConstruct'):
            return not ctor.fn_.foreign
        return is_.tag == 'vCallOfC' or is_.tag == 'vThrough' or is_.tag == 'vLater'

    def isMade(self):
        is_ = self.is_
        return is_.tag == 'vFunction' or is_.tag == 'vLambda' or is_.tag == 'vOfC' or is_.tag == 'vLater'

    def scanYieldVal(self, sc):
        if self.is_.tag == 'vLambda':
            sc.ok = False
            return
        if b := self.is_.get('vBlock'):
            scanYieldActs(b.body, sc)
        for arg in self.of:
            arg.scanYieldVal(sc)

    def hasTailVal(self):
        if self.is_.tag == 'vLambda':
            return False
        if (blk := self.is_.get('vBlock')) and hasTail(blk.body):
            return True
        for arg in self.of:
            if arg.hasTailVal():
                return True
        return False


class Kind(Union_):
    _tag0 = 'vConst'
    _val0 = staticmethod(lambda: Num())
    _vals = {'vOfC': 0, 'vPlaceOfC': 0, 'vField': 0, 'vCallOfC': 0}

    def asValue(self, t, at):
        return Value(is_=self, t=t, at=at)


class Num(Struct_):
    _f = {'below': False, 'size': 0}

    def said(self):
        return fmtStr(lambda f: f.out_6(self))

    def isZero(self):
        return self.size == 0

    def constant(self, t, at):
        return self.kConst().asValue(t, at)

    def kConst(self):
        return Kind('vConst', self)

    def bitsOf(self):
        if self.below:
            return (0 - self.size) & 18446744073709551615
        return self.size

    def minus(self):
        return signed(not self.below, self.size)

    def plus(self, b):
        if self.below == b.below:
            size = (self.size + b.size) & 18446744073709551615
            if size < self.size:
                return None
            return signed(self.below, size)
        if self.size >= b.size:
            return signed(self.below, self.size - b.size)
        return signed(b.below, b.size - self.size)

    def isLess(self, b):
        if self.below != b.below:
            return self.below
        if self.below:
            return b.size < self.size
        return self.size < b.size

    def times(self, b):
        size = (self.size * b.size) & 18446744073709551615
        if self.size != 0 and size // self.size != b.size:
            return None
        return signed(self.below != b.below, size)

    def ctNumVal(self, t):
        return CtKind('ctNum', CtNum(self, t)).ctVal()

    def same(self, b):
        return self.below == b.below and self.size == b.size


class VFam(Struct_):
    _f = {'head': None, 'items': list}
    _vals = {'items': 0}

    def kFam(self):
        return Kind('vFam', self)


class VBig(Struct_):
    _f = {'val': lambda: BigInt()}
    _vals = {'val': 0}

    def kBig(self):
        return Kind('vBig', self)


class BigInt(Struct_):
    _f = {'data': lambda: Fam()}
    _vals = {'data': 0}

    def __hash__(self):
        return self.hash_()

    def __eq__(self, o):
        return self.same(o)

    @classmethod
    def make(cls, x):
        self = cls()
        if x == 0:
            return self
        lo = x & 4294967295
        hi = x >> 32 & 4294967295
        if hi == 0:
            h = self.data.grownRaw(0, 1)
            h.signLen = 1
            limbs = self.data.items(h, 1)
            limbs[0] = lo
        else:
            h = self.data.grownRaw(0, 2)
            h.signLen = 2
            limbs = self.data.items(h, 2)
            limbs[0] = lo
            limbs[1] = hi
        return self

    @classmethod
    def make_2(cls, x):
        self = cls()
        if x == 0:
            return self
        neg = x < 0
        mag = (0 - (x & 18446744073709551615)) & 18446744073709551615 if neg else x & 18446744073709551615
        lo = mag & 4294967295
        hi = mag >> 32 & 4294967295
        if hi == 0:
            h = self.data.grownRaw(0, 1)
            h.signLen = -1 if neg else 1
            limbs = self.data.items(h, 1)
            limbs[0] = lo
        else:
            h = self.data.grownRaw(0, 2)
            h.signLen = -2 if neg else 2
            limbs = self.data.items(h, 2)
            limbs[0] = lo
            limbs[1] = hi
        return self

    def hash_(self):
        if not (h := self.data.head()):
            return (hash(0) & 0xffffffff)
        sl = h.signLen
        len_ = to_u32_2(0 - sl if sl < 0 else sl)
        acc = ((sl & 4294967295) * 2654435761) & 4294967295
        for w in self.data.items(h, len_):
            acc = ((acc ^ (hash(w) & 0xffffffff)) * 2246822507) & 4294967295
        return acc ^ acc >> 16

    def same(self, b):
        ha = self.data.head()
        hb = b.data.head()
        if ha is hb:
            return True
        if not (pa := ha):
            return False
        if not (pb := hb):
            return False
        if pa.signLen != pb.signLen:
            return False
        la = self.bigLimbs()
        lb = b.bigLimbs()
        i = 0
        while i < len(la):
            if la[i] != lb[i]:
                return False
            i += 1
        return True

    def bigLimbs(self):
        if h := self.data.head():
            sl = h.signLen
            len_ = to_u32_2(0 - sl if sl < 0 else sl)
            return self.data.items(h, len_)
        return []

    def mul(self, b):
        na = self.copy().bigLen()
        nb = b.copy().bigLen()
        if na == 0 or nb == 0:
            return BigInt()
        cap = na + nb
        neg = self.copy().bigIsNeg() != b.copy().bigIsNeg()
        out = BigInt()
        h = out.data.grownRaw(0, cap)
        dst = out.data.items(h, cap)
        la = self.bigLimbs()
        lb = b.bigLimbs()
        for i in range(na):
            ai = la[i]
            carry = 0
            for j in range(nb):
                cur = dst[i + j] + ai * lb[j] + carry
                dst[i + j] = cur & 4294967295
                carry = cur >> 32
            dst[i + nb] = carry & 4294967295
        n = bigTrimLen(dst)
        h.signLen = 0 - to_i32(n) if neg else to_i32(n)
        return out

    def bigLen(self):
        if h := self.data.head():
            sl = h.signLen
            return to_u32_2(0 - sl if sl < 0 else sl)
        return 0

    def bigIsNeg(self):
        if h := self.data.head():
            return h.signLen < 0
        return False

    def add(self, b):
        na = self.copy().bigLen()
        nb = b.copy().bigLen()
        if na == 0:
            return b
        if nb == 0:
            return self
        sa = self.copy().bigIsNeg()
        sb = b.copy().bigIsNeg()
        if sa == sb:
            return bigAddMag(sa, self, b)
        cmp = self.copy().bigCmpMag(b.copy())
        if cmp == 0:
            return BigInt()
        if cmp > 0:
            return bigSubMag(sa, self, b)
        return bigSubMag(sb, b, self)

    def bigCmpMag(self, b):
        na = self.copy().bigLen()
        nb = b.copy().bigLen()
        if na != nb:
            return cmp_(na, nb)
        la = self.bigLimbs()
        lb = b.bigLimbs()
        i = na
        while i > 0:
            i -= 1
            if la[i] != lb[i]:
                return cmp_(la[i], lb[i])
        return 0

    def bigHexed(self):
        if self.copy().same(BigInt()):
            return b'0x0'
        hexDigits = b'0123456789abcdef'
        rev = Buf_()
        left = self
        mask = BigInt.make(15)
        while left.copy().compare(BigInt()) > 0:
            nib = to_u32(to_u64(left.copy().bitAnd(mask.copy())))
            rev.append(hexDigits[nib])
            left = left.shr(4)
        def _fn_77(f):
            f.out(b'0x')
            i = len(rev)
            while i > 0:
                i -= 1
                f.outChar(rev[i])
        return fmtStr(_fn_77)

    def compare(self, b):
        if ha := self.data.head():
            sa = ha.signLen
        else:
            sa = 0
        if hb := b.data.head():
            sb = hb.signLen
        else:
            sb = 0
        if sa != sb:
            return cmp_(sa, sb)
        if sa == 0:
            return 0
        la = self.bigLimbs()
        lb = b.bigLimbs()
        i = len(la)
        while i > 0:
            i -= 1
            if la[i] != lb[i]:
                if sa > 0:
                    return cmp_(la[i], lb[i])
                return cmp_(lb[i], la[i])
        return 0

    def bitAnd(self, b):
        return self.bigBitOp(b, 0)

    def bigBitOp(self, b, op):
        w = max(self.copy().bigLen(), b.copy().bigLen()) + 1
        ta = []
        tb = []
        resize_vec_(ta, w, lambda: 0)
        resize_vec_(tb, w, lambda: 0)
        self.bigFillTwos(ta)
        b.bigFillTwos(tb)
        if op == 0:
            for i in range(w):
                ta[i] = ta[i] & tb[i]
        elif op == 1:
            for i in range(w):
                ta[i] = ta[i] | tb[i]
        else:
            for i in range(w):
                ta[i] = ta[i] ^ tb[i]
        return bigFromTwosVec(ta)

    def bigFillTwos(self, out):
        lx = self.copy().bigLimbs()
        nx = len(lx)
        w = len(out)
        if not self.bigIsNeg():
            for i in range(w):
                out[i] = lx[i] if i < nx else 0
            return
        seen = False
        for i in range(w):
            limb = lx[i] if i < nx else 0
            if not seen:
                if limb == 0:
                    out[i] = 0
                else:
                    out[i] = (0 - limb) & 4294967295
                    seen = True
            else:
                out[i] = limb ^ 4294967295

    def shr(self, by):
        if by == 0 or self.copy().same(BigInt()):
            return self
        if by > 1073741823:
            if self.copy().bigIsNeg():
                return BigInt.make_2(-1)
            return BigInt()
        return self.bigShrU32(by)

    def bigShrU32(self, by):
        if self.copy().bigLen() == 0 or by == 0:
            return self
        if not self.copy().bigIsNeg():
            return self.bigShrPos(by)
        one = bigFromWord(False, 1)
        dec = bigSubMag(False, self, one.copy())
        shifted = dec.bigShrPos(by)
        return bigAddMag(True, shifted, one)

    def bigShrPos(self, by):
        na = self.copy().bigLen()
        words = by >> 5
        if words >= na:
            return BigInt()
        bits = by & 31
        remN = na - words
        if bits == 0:
            return bigCopySuffix(False, self, words)
        out = BigInt()
        h = out.data.grownRaw(0, remN)
        dst = out.data.items(h, remN)
        la = self.bigLimbs()
        ls = 32 - bits
        for i in range(remN - 1):
            dst[i] = la[words + i] >> bits | (la[words + i + 1] << ls & 4294967295)
        dst[remN - 1] = la[words + remN - 1] >> bits
        n = bigTrimLen(dst)
        if n == 0:
            return BigInt()
        h.signLen = to_i32(n)
        return out

    def neg(self):
        na = self.copy().bigLen()
        if na == 0:
            return BigInt()
        return bigCopyPrefix(not self.copy().bigIsNeg(), self, na)

    def toStr(self):
        return fmtStr(lambda f: f.out_9(self.copy()))

    def bigDivRemMag(self, vVal, negQ, negR):
        cmp = self.copy().bigCmpMag(vVal.copy())
        if cmp < 0:
            return (BigInt(), bigCopyPrefix(negR, self.copy(), self.copy().bigLen()))
        if cmp == 0:
            return (bigFromWord(negQ, 1), BigInt())
        nu = self.copy().bigLen()
        nv = vVal.copy().bigLen()
        if nv == 1:
            q = []
            resize_vec_(q, nu, lambda: 0)
            u = self.copy().bigLimbs()
            d = vVal.copy().bigLimbs()[0]
            rem = 0
            i = nu
            while i > 0:
                i -= 1
                cur = (rem << 32 & 18446744073709551615) | u[i]
                q[i] = cur // d & 4294967295
                rem = cur % d
            return (bigFromVec(negQ, q, nu), bigFromWord(negR, rem & 4294967295))
        m = nu - nv
        vn = []
        un = []
        q = []
        resize_vec_(vn, nv, lambda: 0)
        resize_vec_(un, nu + 1, lambda: 0)
        resize_vec_(q, m + 1, lambda: 0)
        u = self.bigLimbs()
        v = vVal.bigLimbs()
        s = bigClz32(v[nv - 1])
        if s == 0:
            copy_slice_(vn, v)
            copy_slice_(part_mut_(un, 0, nu), u)
        else:
            rs = 32 - s
            for i in range(1, nv):
                vn[i] = (v[i] << s & 4294967295) | v[i - 1] >> rs
            vn[0] = (v[0] << s & 4294967295)
            un[nu] = u[nu - 1] >> rs
            for i in range(1, nu):
                un[i] = (u[i] << s & 4294967295) | u[i - 1] >> rs
            un[0] = (u[0] << s & 4294967295)
        base = 4294967296
        vn1 = vn[nv - 1]
        vn2 = vn[nv - 2]
        j = m + 1
        while j > 0:
            j -= 1
            num = (un[j + nv] << 32 & 18446744073709551615) | un[j + nv - 1]
            qhat = num // vn1
            rhat = num - qhat * vn1
            _out_78 = False
            while True:
                while True:
                    if qhat < base and qhat * vn2 <= ((rhat << 32 & 18446744073709551615)) + un[j + nv - 2]:
                        _out_78 = True
                        break
                    qhat -= 1
                    rhat += vn1
                    if rhat >= base:
                        _out_78 = True
                        break
                if _out_78:
                    break
                break
            k = 0
            for i in range(nv):
                p = qhat * vn[i]
                t = to_i64_2(un[j + i]) - k - to_i64_2(p & 4294967295)
                un[j + i] = t & 4294967295
                k = to_i64_2(p >> 32) - (t >> 32)
            tTop = to_i64_2(un[j + nv]) - k
            un[j + nv] = tTop & 4294967295
            if tTop < 0:
                qhat -= 1
                carry = 0
                for i in range(nv):
                    sum_ = un[j + i] + vn[i] + carry
                    un[j + i] = sum_ & 4294967295
                    carry = sum_ >> 32
                un[j + nv] = (un[j + nv] + (carry & 4294967295)) & 4294967295
            q[j] = qhat & 4294967295
        if s != 0:
            rs = 32 - s
            for i in range(nv - 1):
                un[i] = un[i] >> s | (un[i + 1] << rs & 4294967295)
            un[nv - 1] = un[nv - 1] >> s
        return (bigFromVec(negQ, q, m + 1), bigFromVec(negR, un, nv))

    def ctBigVal(self, t):
        return CtKind('ctBig', CtBigVal(self, t)).ctVal()

    def bitNot(self):
        return self.add(BigInt.make(1)).neg()

    def sub(self, b):
        na = self.copy().bigLen()
        nb = b.copy().bigLen()
        if nb == 0:
            return self
        if na == 0:
            return b.neg()
        sa = self.copy().bigIsNeg()
        sb = not b.copy().bigIsNeg()
        if sa == sb:
            return bigAddMag(sa, self, b)
        cmp = self.copy().bigCmpMag(b.copy())
        if cmp == 0:
            return BigInt()
        if cmp > 0:
            return bigSubMag(sa, self, b)
        return bigSubMag(sb, b, self)

    def div(self, b):
        if b.copy().bigLen() == 0:
            byZero()
        if self.copy().bigLen() == 0:
            return BigInt()
        q, _u_79 = self.copy().bigDivRemMag(b.copy(), self.copy().bigIsNeg() != b.bigIsNeg(), self.bigIsNeg())
        return q

    def rem(self, b):
        if b.copy().bigLen() == 0:
            byZero()
        if self.copy().bigLen() == 0:
            return BigInt()
        _u_80, r = self.copy().bigDivRemMag(b.copy(), self.copy().bigIsNeg() != b.bigIsNeg(), self.bigIsNeg())
        return r

    def bitOr(self, b):
        return self.bigBitOp(b, 1)

    def bitXor(self, b):
        return self.bigBitOp(b, 2)

    def shl(self, by):
        if by == 0 or self.copy().same(BigInt()):
            return self
        if by > 1073741823:
            pastShift()
        return self.bigShlU32(by)

    def bigShlU32(self, by):
        na = self.copy().bigLen()
        if na == 0 or by == 0:
            return self
        words = by >> 5
        bits = by & 31
        extra = 1 if bits != 0 else 0
        cap = words + na + extra
        neg = self.copy().bigIsNeg()
        out = BigInt()
        h = out.data.grownRaw(0, cap)
        dst = out.data.items(h, cap)
        la = self.bigLimbs()
        if bits == 0:
            copy_slice_(part_mut_(dst, words, na), la)
        else:
            rs = 32 - bits
            carry = 0
            for i in range(na):
                w = la[i]
                dst[words + i] = (w << bits & 4294967295) | carry
                carry = w >> rs
            dst[words + na] = carry
        n = bigTrimLen(dst)
        h.signLen = 0 - to_i32(n) if neg else to_i32(n)
        return out


class Fam(Struct_):
    _f = {'data': None}

    def head(self):
        if d := self.data:
            return d.head
        return None

    def items(self, h, count):
        if not (d := self.data):
            fatal(b'fam: empty')
        if count == len(d.items):
            return d.items
        return part_mut_(d.items, 0, count)

    def grownRaw(self, had, count):
        next_ = FamData()
        if old := self.data:
            next_.head.set(old.head.copy())
            n = min(min(had, count), len(old.items))
            if n != 0:
                next_.items.extend(part_mut_(old.items, 0, n))
        resize_vec_(next_.items, count, lambda: 0)
        self.data = next_
        return next_.head


class FamData(Struct_):
    _f = {'head': lambda: BigIntHead(), 'items': list}
    _vals = {'head': 0, 'items': 0}


class BigIntHead(Struct_):
    _f = {'signLen': 0}


class Instance(Struct_):
    _f = {
        'fn_': None,
        'letters': None,
        'params': list,
        'result': None,
        'throws_': False,
        'vars_': list,
        'body': list,
        'leaves': False,
        'gives': None,
        'at': None,
        'id_': 0,
        'state': 0,
        'waiting': None,
        'called': None
    }
    _vals = {'params': 0, 'vars_': 0, 'body': 0}

    def resetInstance(self):
        self.state = 0
        self.waiting = None
        self.leaves = False
        self.gives = None
        self.result = self.fn_.result.replaced(self.letters)
        self.throws_ = self.fn_.throws_
        self.vars_.clear()
        self.body.clear()
        if len(self.fn_.letters) == 0 and self.fn_.inferred:
            self.fn_.result = nothing()

    def blamed(self, e):
        if (at := self.at) and (error := e.get('wrong')) and self.letters.names:
            far = error.at.path == self.fn_.at.path and error.at.path != at.path
            by = error.at if far else at
            def _fn_81(o):
                o.out(error.text).out(b'\n    in ').out(self.fn_.name).out(b' of ')
                for i in range(len(self.letters.names)):
                    if i != 0:
                        o.out(b', ')
                    o.out(self.letters.names[i]).out(b' = ')
                    if t := self.letters.types[i]:
                        o.out_8(t)
                o.out(b', ').out(by.path).outChar(58).out_2(by.line).outChar(58).out_2(by.column)
            msg = fmtStr(_fn_81)
            return Err.make((at if far else error.at).error(msg))
        return e

    def given(self, i):
        names = self.fn_.names
        if len(names) == 0 or self.fn_.isSynthMaker():
            return self.vars_[i]
        if at := names[i]:
            for x in self.vars_:
                if x.name == at.text:
                    return x
        return None

    def kFunction(self):
        return Kind('vFunction', self)

    def kConstruct(self):
        return Kind('vConstruct', self)

    def kCall(self):
        return Kind('vCall', self)

    def throwsLater(self):
        return self.fn_.autoThrows and self.state != 3

    def kNewConstruct(self):
        return Kind('vNewConstruct', self)

    def dceInstanceLocals(self):
        pinned = {}
        for vr in self.vars_:
            if vr.param or vr.shared:
                pinned[vr.id_] = None
        morePin = True
        while morePin:
            morePin = collectPinnedActs(self.body, pinned)
        more = True
        while more:
            reads = {}
            decls = {}
            countReadsActs(self.body, reads, decls)
            more = sweepDeadActs(self.body, reads, pinned)
        reads = {}
        decls = {}
        countReadsActs(self.body, reads, decls)
        live = {}
        for id_ in list(reads):
            live[id_] = None
        for id_ in list(decls):
            live[id_] = None
        keptVars = []
        for vr in self.vars_:
            if vr.param or vr.shared or vr.id_ in live:
                keptVars.append(vr)
        set_(self.vars_, keptVars.copy())
        pruneLambdaVarsActs(self.body, live)

    def constructs(self, x, v):
        made = self.kCall().asValue(nothing(), v.at).with_(x)
        made.of.extend(v.of)
        return made

    def call(self, x):
        return self.kCall().asValue(self.result, x.at).with_(x)


class Fn(Struct_):
    _f = {
        'name': b'',
        'at': None,
        'names': list,
        'of': None,
        'letters': list,
        'params': list,
        'result': None,
        'throws_': False,
        'autoThrows': False,
        'yields': False,
        'maker': 0,
        'foreign': False,
        'unsafe_': False,
        'inferred': False,
        'fromArchive': False,
        'intrinsic': 0,
        'instances': list
    }
    _vals = {'names': 0, 'letters': 0, 'params': 0, 'instances': 0}

    def makeExactChoice(self, args):
        values = []
        values.extend(args)
        return Choice(f=self, letters=Letters(), values=values, materialize=0, recvRank=0, convRank=0)

    def isSynthMaker(self):
        return self.maker in (1, 2, 3)

    def blamedInline(self, at, e):
        got = e.copy()
        if error := e.get('wrong'):
            far = error.at.path == self.at.path and error.at.path != at.path
            by = error.at if far else at
            msg = fmtStr(lambda o: o.out(error.text).out(b'\n    in ').out(self.name).out(b', ').out(by.path).outChar(58).out_2(by.line).outChar(58).out_2(by.column))
            got = Err.make((at if far else error.at).error(msg))
        return got

    def said(self):
        def _fn_82(o):
            o.out(self.name).outChar(40)
            for i in range(len(self.params)):
                if i != 0:
                    o.out(b', ')
                if name := self.names[i]:
                    o.out(name.text).out(b': ')
                o.out_8(self.params[i])
            o.out(b') throws' if self.throws_ else b')')
            if self.result is not nothing():
                o.out(b' -> ').out_8(self.result)
        return fmtStr(_fn_82)

    def autoRank(self):
        if self.maker == 0:
            return 0
        if self.maker == 1:
            return 1
        return 2

    def directConstructExpr(self, args):
        if self.throws_ or self.yields:
            return None
        if not (of := self.of):
            return None
        if not (body := of.body):
            return None
        if len(body.steps) != 1:
            return None
        if not (a := body.steps[0].is_.get('assign_')):
            return None
        if a.op != b'=':
            return None
        if not (u := a.to.is_.get('unary')):
            return None
        if u.op != b'*':
            return None
        if not (nm := u.of.is_.get('name')):
            return None
        if not (tok0 := self.names[0]):
            return None
        if nm.name != tok0.text:
            return None
        expr = a.value.copy()
        counts = []
        for _u_83 in range(len(self.params)):
            counts.append(0)
        last = -1
        _t_86 = expr
        def _fn_84(s, e):
            nonlocal last
            if s:
                return 2
            if not (inner := e):
                return 0
            if inner.is_.tag == 'giving' or inner.is_.tag == 'lambda' or inner.is_.tag == 'gather':
                return 2
            if (un := inner.is_.get('unary')) and un.op == b'&':
                return 2
            if (bi := inner.is_.get('binary')) and bi.op in (b'and', b'or'):
                return 2
            if ref := inner.is_.get('name'):
                for i in range(len(self.names)):
                    if (tok := self.names[i]) and tok.text == ref.name:
                        if i == 0:
                            return 2
                        _p_85 = Item_(counts, i)
                        _p_85.v += 1
                        if not args[i].known():
                            if to_i32(i) < last:
                                return 2
                            last = to_i32(i)
            return 0
        bad = _t_86.walk(_fn_84)
        if bad:
            return None
        for i in range(1, len(self.params)):
            if not args[i].known() and counts[i] != 1:
                return None
        return expr.copy()


class Letters(Struct_):
    _f = {'names': list, 'types': list}
    _vals = {'names': 0, 'types': 0}

    def indexPut(self, name, t):
        if (i := self.which(name)) is not None:
            self.types[i] = t
        else:
            self.names.append(name)
            self.types.append(t)

    def which(self, name):
        for i in range(len(self.names)):
            if self.names[i] == name:
                return i
        return None

    def indexGet(self, name):
        if (i := self.which(name)) is None:
            return None
        return self.types[i]

    def isSame(self, b):
        for i in range(len(self.types)):
            if (x := self.types[i]) and (y := b.types[i]) and x is not y:
                return False
        return True

    def has(self, name):
        return self.which(name) is not None

    def copied(self):
        made = Letters()
        made.names.extend(self.names)
        made.types.extend(self.types)
        return made


class Var(Struct_):
    _f = {
        'id_': 0,
        'name': b'',
        't': None,
        'at': None,
        'depth': 0,
        'fixed': False,
        'param': False,
        'read': False,
        'number': 0,
        'changed': False,
        'shared': False,
        'escapes': False,
        'called': None,
        'boxed': False,
        'global_': None,
        'subst': None
    }

    def kLocal(self):
        return Kind('vLocal', self)

    def there(self, at):
        return Kind('vAddress', ()).asValue(self.t.pointer(True), at).with_(self.of(at))

    def of(self, at):
        v = self.kLocal().asValue(self.t, at)
        v.place = True
        v.changes = True
        v.root = self
        return v


class Act(Struct_):
    _f = {'at': None, 'is_': lambda: Do()}
    _vals = {'is_': 0}

    def done(self):
        return Done(self, False)


class Do(Union_):
    _tag0 = 'doIf'
    _vals = {'doTail': 0, 'doLocal': 0, 'doAssign': 0, 'doChange': 0, 'doSay': 0}


class DoIf(Struct_):
    _f = {'named': None, 'test': None, 'then': list, 'other': list}
    _vals = {'then': 0, 'other': 0}

    def asAct(self, at):
        return Act(at, Do('doIf', self))


class DoEach(Struct_):
    _f = {'named': list, 'of': None, 'body': list, 'err': None}
    _vals = {'named': 0, 'body': 0}

    def asAct(self, at):
        return Act(at, Do('doEach', self))


class DoLoop(Struct_):
    _f = {'test': None, 'body': list}
    _vals = {'body': 0}

    def asAct(self, at):
        return Act(at, Do('doLoop', self))


class DoStep(Struct_):
    _f = {'body': list, 'steps': list}
    _vals = {'body': 0, 'steps': 0}

    def asAct(self, at):
        return Act(at, Do('doStep', self))


class DoBlock(Struct_):
    _f = {'name': b'', 'label': None, 'body': list}
    _vals = {'body': 0}

    def asAct(self, at):
        return Act(at, Do('doBlock', self))


class Label(Struct_):
    _f = {
        'id_': 0,
        'used': False,
        'last': False,
        'passed': False,
        'gives': list,
        'want': None,
        'called': b'',
        'into': None
    }
    _vals = {'gives': 0}


class DoBreak(Struct_):
    _f = {'label': None, 'value': None}

    def asAct(self, at):
        return Act(at, Do('doBreak', self))


class DoDefer(Struct_):
    _f = {'body': list}
    _vals = {'body': 0}

    def asAct(self, at):
        return Act(at, Do('doDefer', self))


class DoYield(Struct_):
    _f = {'value': None, 'stop': None}

    def asAct(self, at):
        return Act(at, Do('doYield', self))


class DoReturn(Struct_):
    _f = {'value': None, 'thrown': False}

    def asAct(self, at):
        return Act(at, Do('doReturn', self))


class DoTail(Struct_):
    _f = {'value': None}

    def asAct(self, at):
        return Act(at, Do('doTail', self))


class DoLocal(Struct_):
    _f = {'named': None, 'value': None}

    def asAct(self, at):
        return Act(at, Do('doLocal', self))


class DoNames(Struct_):
    _f = {'named': list, 'value': None}
    _vals = {'named': 0}

    def asAct(self, at):
        return Act(at, Do('doNames', self))


class DoAssign(Struct_):
    _f = {'to': None, 'value': None}

    def asAct(self, at):
        return Act(at, Do('doAssign', self))

    def hitOf(self):
        if self.to.is_.tag != 'vIndex':
            return None
        if not (g := self.to.of[0].is_.get('vGlobal')):
            return None
        if g.intrinsic != 144:
            return None
        if not (n := self.to.of[1].known()):
            return None
        return to_u32(n.size)


class DoChange(Struct_):
    _f = {'to': None, 'value': None, 'op': b''}

    def asAct(self, at):
        return Act(at, Do('doChange', self))


class DoSay(Struct_):
    _f = {'value': None}

    def asAct(self, at):
        return Act(at, Do('doSay', self))


class DoOtherwise(Struct_):
    _f = {
        'value': None,
        'body': list,
        'then': None,
        'got': None,
        'told': None,
        'cold': False
    }
    _vals = {'body': 0, 'then': 0}

    def asAct(self, at):
        return Act(at, Do('doOtherwise', self))


class VGot(Struct_):
    _f = {'text': b'', 'home': 0, 'node': 0}

    def kGot(self):
        return Kind('vGot', self)


class Waiting(Struct_):
    _f = {
        'x': None,
        'k': None,
        'first': None,
        'leaves': False,
        'cur': None
    }

    def finishOne(self):
        x = self.x
        f = x.fn_
        k = self.k
        if f.inferred:
            x.result = k.finishFrame(self.first, f.at, f.yields)
            if f.name == b'construct' and x.result is not nothing():
                raise Thrown_(Err.make(f.at.error_9([b'construct makes what is behind its first parameter: fn ', b'construct(x: *mut T, ...), and gives nothing'])))
        if f.autoThrows:
            x.throws_ = self.first.threw
        x.leaves = self.leaves
        if not self.leaves and x.result is not nothing() and not f.yields:
            raise Thrown_(Err.make(f.at.error_5(b'% ends without the % it gives', [f.name, x.result.said()])))
        x.state = 3
        x.waiting = None
        if len(f.letters) == 0:
            f.result = x.result


class Checker(Struct_):
    _f = {
        'p': None,
        'of': None,
        'letters': None,
        'scopes': list,
        'labels': list,
        'ahead': list,
        'count': 0,
        'frames': list,
        'inTail': False
    }
    _vals = {'scopes': 0, 'labels': 0, 'ahead': 0, 'frames': 0}

    def value(self, e):
        return self.value_2(e, None, 0)

    def value_2(self, e, want, by):
        v = self.valued_Expr(e, e.at, want)
        mayPend = by in (3, 4)
        if v.pendingOf() and (not mayPend or v.isYielding()):
            self.resolved(v)
        if (of := v.callOf()) and of.fn_.yields:
            if by == 2:
                return v
            return v.later(of)
        if (of := v.callOf()) and of.throwsLater():
            self.p.pendingThrows.append(PendingThrow(v, of, self.frame(), by in (1, 4), self.frame().deferred))
        if v.throws_ and by not in (1, 4):
            self.goesOn(v)
        return v

    def valued_Expr(self, e, at, want):
        if x := e.is_.get('binary'):
            return self.valued_Binary(x, at, want)
        elif x := e.is_.get('unary'):
            return self.valued_Unary(x, at, want)
        elif x := e.is_.get('within'):
            return self.valued_Within(x, at, want)
        elif x := e.is_.get('several'):
            return self.valued_Several(x, at, want)
        elif x := e.is_.get('listed'):
            return self.valued_Listed(x, at, want)
        elif x := e.is_.get('gather'):
            return self.valued_Gather(x, at, want)
        elif x := e.is_.get('field'):
            return self.valued_Field(x, at, want)
        elif x := e.is_.get('index'):
            return self.valued_Index(x, at, want)
        elif x := e.is_.get('call'):
            return self.valued_Call(x, at, want)
        elif x := e.is_.get('lambda'):
            return self.valued_Lambda(x, at, want)
        elif x := e.is_.get('sizeOf'):
            return self.valued_SizeOf(x, at, want)
        elif x := e.is_.get('whole'):
            return self.valued_Whole(x, at, want)
        elif x := e.is_.get('name'):
            return self.valued_Name(x, at, want)
        elif x := e.is_.get('literal'):
            return self.valued_Literal(x, at, want)
        elif x := e.is_.get('giving'):
            return self.valued_Giving(x, at, want)
        elif x := e.is_.get('make'):
            return self.valued_Make(x, at, want)
        while True:
            pass

    def valued_Binary(self, e, at, _u_87):
        op = e.op
        if op in (b'and', b'or'):
            a = self.truth(self.value(e.left))
            b = self.truth(self.value(e.right))
            if (x := a.known()) and (y := b.known()):
                right = not x.isZero() and not y.isZero() if op == b'and' else not x.isZero() or not y.isZero()
                return num(right).constant(boolean(), at)
            return kLogic(op).asValue(boolean(), at).with_(a).with_(b)
        a = self.value(e.left).some()
        b = self.value(e.right).some()
        if e.binds == 4:
            return self.comparison(op, a, b, at)
        return self.mathBinary(op, a, b, at)

    def truth(self, v):
        v.some()
        if v.t is boolean():
            return v
        fns = self.p.constructOverloads(boolean(), None, v.at)
        return self.madeOfValues(b'bool', boolean(), boolean(), fns, [v], v.at)

    def madeOfValues(self, name, target, plain_, fns, vals, at):
        given_ = []
        given_.append(Kind('vUnit', ()).asValue(made(target), at))
        given_.extend(vals)
        one_ = self.choice(name, at, fns, given_, None, [])
        f = one_.f
        letters = one_.letters
        madeT = orElse_4(target, f.params[0].to().replaced(letters))
        self.p.sound(madeT, at)
        if f.maker == 2:
            if madeT.isRecord():
                self.p.zeroed(madeT, at, name)
            return self.zeroValue(madeT, at)
        if f.maker == 3:
            if madeT is nothing() and one_.values[1].is_.tag == 'vUnit':
                return one_.values[1]
            return Kind('vAs', ()).asValue(madeT, at).with_(one_.values[1])
        if f.maker == 1:
            got = Kind('vMake', ()).asValue(madeT, at)
            got.of.extend(rest_mut_(one_.values, 1))
            return got
        if f.intrinsic == 111 and (cv := self.p.resolveConstValue(one_.values[1])) and (n := cv.known()):
            return n.constant(madeT, at)
        if item := f.of:
            isInl = item.said.inline
        else:
            isInl = False
        restArgs = rest_mut_(one_.values, 1)
        if not f.foreign and not f.throws_ and not f.yields and len(restArgs) > 0:
            allConst = True
            constArgs = []
            for a in restArgs:
                if cv := self.p.resolveConstValue(a):
                    constArgs.append(cv.reatConst(a.at))
                else:
                    allConst = False
            if allConst:
                inst = self.p.instance(f, letters, at)
                self.p.ensure(inst)
                if inst.state == 3 and (folded := self.p.evalConstructConst_2(inst, constArgs, madeT, at, not isInl)):
                    return folded
        if isInl and not f.foreign and (item := f.of) and (body := item.body) and (expr := f.directConstructExpr(one_.values)):
            return self.inlineDirectConstruct(f, body, one_, madeT, expr, at)
        inst = self.p.instance(f, letters, at)
        got = inst.kConstruct().asValue(madeT, at)
        got.of.extend(restArgs)
        got.throws_ = f.throws_
        return got

    def choice(self, name, at, fns, args, on, types):
        all_ = []
        if first := on:
            all_.append(first)
        all_.extend(args)
        fit = []
        self.fitting(fns, all_, types, on is not None, fit)
        if len(fit) > 1:
            bestRank = fit[0].choiceRank()
            for one_ in fit:
                bestRank = min(bestRank, one_.choiceRank())
            kept = []
            for one_ in fit:
                if one_.choiceRank() == bestRank:
                    kept.append(one_)
            swap_(fit, kept)
        best = None
        count = 0
        for one_ in fit:
            least_ = True
            if len(fit) > 1:
                for other in fit:
                    if not self.p.takesAll(other.f, one_.f):
                        least_ = False
            if least_:
                best = one_
                count += 1
        if count == 1 and (got := best):
            return self.chose(got, name, at)
        self.unchosen(name, at, all_, on is not None, len(types) != 0, fit, fns)

    def fitting(self, fns, args, types, allowOn, to_):
        nArgs = len(args)
        if len(fns.of) >= 6:
            fns.syncFnsIndex()
            if not types and not allowOn:
                if nArgs == 2 and args[0].isStrictArg() and args[1].isStrictArg():
                    key = (args[0].t.id_ << 32 & 18446744073709551615) | args[1].t.id_
                    if hit := fns.exact2.get(key):
                        to_.append(hit.makeExactChoice(args))
                    for f in fns.other2:
                        if len(types) <= len(f.letters) and (one_ := self.fits(f, args, types, False)):
                            to_.append(one_)
                    return
                if nArgs == 1 and args[0].isStrictArg():
                    if hit := fns.exact1.get(args[0].t.id_):
                        to_.append(hit.makeExactChoice(args))
                    for f in fns.other1:
                        if len(types) <= len(f.letters) and (one_ := self.fits(f, args, types, False)):
                            to_.append(one_)
                    return
                if nArgs not in (1, 2):
                    for f in fns.otherArity:
                        if nArgs == len(f.params) and len(types) <= len(f.letters) and (one_ := self.fits(f, args, types, False)):
                            to_.append(one_)
                    return
        for f in fns.of:
            if nArgs == len(f.params) and len(types) <= len(f.letters):
                if one_ := self.fits(f, args, types, False):
                    to_.append(one_)
                elif allowOn and args[0].t is not f.params[0] and (one_ := self.fits(f, args, types, True)):
                    to_.append(one_)

    def fits(self, f, args, types, on):
        startIdx = 1 if on else 0
        for i in range(startIdx, len(args)):
            if not args[i].quickCompatible(f.params[i]):
                return None
        if not f.letters and not on and not types:
            allSame = True
            for i in range(len(args)):
                if args[i].t is not f.params[i] or not args[i].isStrictArg():
                    allSame = False
            if allSame:
                return f.makeExactChoice(args)
        mat = Box_(0)
        recvRank = 0
        firstVal = None
        if on:
            first_ = args[0].received(f.params[0], mat)
            if not (fv := first_):
                return None
            firstVal = fv
            if mat.v != 0:
                recvRank = 2
            elif fv is not args[0]:
                recvRank = 1
            else:
                recvRank = 0
            if not fv.quickCompatible(f.params[0]):
                return None
        values = []
        values.extend(args)
        if fv := firstVal:
            values[0] = fv
        letters = Letters()
        names = []
        for i in range(len(types)):
            letters.indexPut(f.letters[i], types[i])
            names.append(f.letters[i])
        if len(f.letters) > 0:
            for i in range(len(values)):
                of = f.params[i]
                if values[i].t.kind == 16:
                    if values[i].t.of:
                        for name in of.lettersOf():
                            names.append(name)
                elif of.kind == 6 or of.isSlice():
                    for name in of.lettersOf():
                        names.append(name)
        for i in range(len(values)):
            if not self.matches(values[i], f.params[i], letters, names):
                return None
        for t in letters.types:
            if t is None:
                return None
        for name in f.letters:
            if not letters.has(name):
                said_ = False
                for i in range(len(values)):
                    if values[i].t.kind == 15:
                        said_ = said_ or f.params[i].says(name)
                if not said_:
                    return None
        for i in range(len(values)):
            v = values[i]
            if v.t.kind in (12, 13):
                paramT = f.params[i].replaced(letters)
                if not self.matches(v, paramT, letters, names):
                    return None
        convRank = 0
        for i in range(len(values)):
            argT = values[i].t
            paramT = f.params[i].replaced(letters)
            if argT.kind == 8 and paramT.there().isSlice():
                convRank += 1
            if argT.kind == 12 and f.params[i].kind != 12:
                convRank += 1
            if argT.kind not in (7, 12) and paramT.kind == 7:
                convRank += 1
        return Choice(f=f, letters=letters, values=values.copy(), materialize=mat.v, recvRank=recvRank, convRank=convRank)

    def matches(self, v, of, letters, said_):
        t = v.t
        if t.kind == 16:
            if t.of:
                return t.to().unified(of.to(), letters)
            return True
        if e := v.untyped():
            return self.takes(v, e, of, letters)
        if of.kind == 7 and t.kind == 13:
            return self.matches(v, of.to(), letters, None)
        if of.kind == 11:
            was = letters.indexGet(of.name)
            if t.kind in (12, 13, 14):
                if x := was:
                    return self.fitted(v, x) is not None
                letters.indexPut(of.name, None)
                return True
            if not was:
                letters.indexPut(of.name, t)
                return True
            if (x := was) and (names := said_) is not None and says(names, of.name):
                if t.relaxed_2(x, Letters()):
                    return True
                if t.kind == 8 and v.place:
                    xt = x.there()
                    if xt.isSlice() and (not xt.sliceMut() or v.changes) and t.to() is xt.to():
                        return True
                if v.is_.tag == 'vOfC' and t.count == 0 and t.to().function(t.takes(), False) is x.there():
                    return True
        if t.kind == 12:
            return of.kind in (7, 12)
        if t.kind == 13:
            array_ = of.kind == 8 and of.count == len(v.of)
            if not array_ and (not of.isSlice() or of.sliceMut()):
                return False
            for item in v.of:
                if not self.matches(item, of.to(), letters, None):
                    return False
            return True
        if (named_ := v.fnName()) is not None:
            return self.isNamedSo(named_, of.there(), letters, v.at)
        if t.kind == 8 and v.place:
            to_ = of.there()
            if to_.isSlice() and (not to_.sliceMut() or v.changes) and t.to().unified(to_.to(), letters):
                return True
        return t.relaxed_2(of, letters)

    def takes(self, v, e, to_, letters):
        of = to_.there()
        says_ = self.saysOf(e)
        count = len(says_.types)
        if of.kind == 11:
            if t := letters.indexGet(of.name):
                return self.takes(v, e, t, letters)
            all_ = []
            for x in says_.types:
                if t := x:
                    all_.append(t)
            if len(all_) < count:
                return False
            t = all_[0].function(rest_mut_(all_, 1), e.head.throws_)
            asVal = Kind('vAs', ()).asValue(t, v.at)
            return self.matches(asVal, of, letters, None)
        if of.kind != 10 or count != len(of.of) or e.head.throws_ and not of.throws_:
            return False
        for i in range(count):
            if (t := says_.types[i]) and not t.unified(of.of[i], letters):
                return False
        return True

    def saysOf(self, e):
        all_ = Letters()
        result = None
        if shape := None if e.head.result is None else e.head.result.copy():
            result = self.p.typeOf_7(shape, self.letters)
        all_.types.append(result)
        for param in e.head.params:
            t = None
            if shape := None if param.of is None else param.of.copy():
                t = self.p.typeOf_7(shape, self.letters)
            all_.types.append(t)
        return all_

    def fitted(self, v, t):
        s = v.t
        if s is t:
            return v.some()
        if s.kind == 16:
            return v
        if t.kind == 7 and t.maybes() > s.maybes() and s.kind not in (12, 14):
            got_ = self.fitted(v, t.to())
            if not (got := got_):
                return None
            return got.as_(t)
        if (of := v.is_.get('vLambda')) and (puts := of.puts) and (item := t.iterated()):
            if s.throws_ != t.throws_:
                return None
            got_ = self.fitted(puts.value, item)
            if not (got := got_):
                return None
            puts.value = got
            made = v.copied()
            made.t = t
            return made
        if s.kind == 12:
            if t.kind == 7:
                return Kind('vNull', ()).asValue(t, v.at)
            return None
        if s.kind == 13:
            return self.listFitted(v, t)
        if of := v.untyped():
            if t.isFnOfC():
                raise Thrown_(Err.make(v.at.error(b'C is given a function of a name')))
            if t.isOpen() or not self.takes(v, of, t, Letters()):
                return None
            got = self.lambda_(v, of, t.takes(), t.to(), t.throws_)
            made = got.copied()
            made.t = t
            return made
        if (of := v.fnName()) is not None:
            return self.nameFitted(v, of, t)
        if v.is_.tag == 'vOfC' and s.count == 0 and s.to().function(s.takes(), False) is t:
            made = v.copied()
            made.t = t
            return made
        if s.kind == 8 and v.place:
            to_ = t.there()
            if to_.isSlice() and (not to_.sliceMut() or v.changes) and s.to() is to_.to():
                v.address(v.at)
                sl = Kind('vSlice', ()).asValue(to_, v.at).with_(v)
                return sl.as_(t)
        if s.relaxed_2(t, Letters()):
            return v.as_(t)
        return None

    def listFitted(self, v, t):
        if t.isSlice() and not t.sliceMut():
            of_ = self.fitted(v, t.to().array(len(v.of)))
            if not (of := of_):
                return None
            return Kind('vListed', ()).asValue(t, v.at).with_(of)
        if t.kind != 8 or t.count != len(v.of):
            return None
        made = Kind('vList', ()).asValue(t, v.at)
        for item in v.of:
            got_ = self.fitted(item, t.to())
            if not (got := got_):
                return None
            made.of.append(got)
        return made

    def lambda_(self, v, e, params, says_, throws_):
        frame = frameOf(b'this function', says_, throws_)
        frame.depth = self.depth()
        self.frames.append(frame)
        labels = []
        swap_(labels, self.labels)
        self.enter()
        for i in range(len(params)):
            if name := e.head.params[i].name:
                self.p.sound(params[i], name)
                x = self.declared(name, params[i])
                x.param = True
                frame.vars_.append(x)
        leaves = self.block_(e.body, frame.body)
        if of := says_:
            result = of
        else:
            result = self.finishFrame(frame, v.at, False)
        self.leave()
        swap_(labels, self.labels)
        pop_(self.frames)
        if not leaves and result is not nothing():
            raise Thrown_(Err.make(v.at.error_2(b'this function ends without the % it gives', result.said())))
        self.p.sound(result, v.at)
        t = result.function(params, throws_)
        if frame.closes:
            frame.result = result
            frame.leaves = leaves
            if t not in self.p.closures:
                if pr := self.p.probe:
                    pr.closureKeys.append(t)
                self.p.closures[t] = True
            return frame.kLambda().asValue(t, v.at)
        f = Fn(name=b'unnamed', at=v.at, result=result, throws_=throws_)
        self.p.count += 1
        made = Instance(fn_=f, letters=Letters(), result=result, throws_=throws_, id_=self.p.count)
        f.params.extend(params)
        made.params.extend(params)
        made.vars_.extend(frame.vars_)
        made.leaves = leaves
        swap_(made.body, frame.body)
        return made.kFunction().asValue(t, v.at)

    def depth(self):
        return len(self.scopes)

    def enter(self):
        self.scopes.append(Scope())

    def declared(self, at, given_):
        name = at.text
        if name == b'_':
            self.p.sound(given_, at)
            unread = variable(name, given_, at, self.depth())
            unread.read = True
            return unread
        at.isLocalName()
        if self.find(name):
            raise Thrown_(Err.make(at.error_2(b'% is there already', name)))
        if self.labelOf(name):
            raise Thrown_(Err.make(at.error_2(b'% is the name of a block around this', name)))
        if given_.kind in (12, 13):
            raise Thrown_(Err.make(at.error_5(b'which type is % of? Say it, % = T(...)', [name, name])))
        if given_.kind == 17:
            raise Thrown_(Err.make(at.error_2(b'this gives nothing to name %', name)))
        self.p.sound(given_, at)
        self.count += 1
        made = variable(name, given_, at, self.depth())
        made.number = self.count
        self.scopes[len(self.scopes) - 1].of.append(made)
        return made

    def find(self, name):
        i = len(self.scopes)
        while i != 0:
            i -= 1
            for x in self.scopes[i].of:
                if x.name == name:
                    return x
        return None

    def labelOf(self, name):
        i = len(self.labels)
        while i != 0:
            i -= 1
            if self.labels[i].name == name:
                return self.labels[i].label
        return None

    def block_(self, b, to_):
        self.enter()
        leaves = False
        chosen_ = False
        for i in range(len(b.steps)):
            s = b.steps[i]
            if chosen_:
                self.pass__Step(s, to_)
            elif leaves:
                raise Thrown_(Err.make(s.first.error(b'nothing comes here')))
            else:
                self.covers(s, to_)
                done = self.step__Step(s, s.at)
                to_.extend([_x.copy() for _x in self.ahead])
                self.ahead.clear()
                to_.append(done.act.copy())
                leaves = done.leaves
                chosen_ = leaves and s.isWhenOpen()
        self.leave()
        return leaves

    def pass__Step(self, step_, to_):
        unread = []
        _t_89 = step_
        def _fn_88(s, e):
            if (of := e) and (name := of.is_.get('name')) and (x := self.find(name.name)):
                if not x.read:
                    unread.append(x)
                x.read = True
            if (of := s) and (left := of.is_.get('break_')) and (label := self.labelOf(left.name)):
                label.passed = True
            return 0
        _t_89.walk(_fn_88)
        at = step_.at
        for x in unread:
            if not x.param and not x.global_:
                to_.append(DoSay(x.kLocal().asValue(x.t, at)).asAct(at))

    def covers(self, s, to_):
        if (cv := G.COVERING) and (id_ := cv.ids.get(s.first)) is not None and (g := self.p.coverHits()):
            at = s.first
            all_ = g.kGlobal().asValue(self.p.knownGlobal(g), at)
            all_.place = True
            all_.changes = True
            place = self.indexed(all_, num_1(id_).constant(int_(6), at), at, at)
            one_ = Num(False, 1).constant(place.t, at)
            to_.append(DoAssign(place, one_).asAct(at))

    def value_3(self, e, want):
        return self.value_2(e, want, 0)

    def functionOf(self, v, name):
        fns = orElse_4(self.p.functions.get(name), Fns())
        for f in fns.of:
            if f.yields:
                raise Thrown_(Err.make(v.at.error_2(b'% yields: it is what a for goes through', name)))
        if len(fns.of) != 1 or fns.of[0].letters:
            raise Thrown_(Err.make(v.at.error_2(b'which % is this? Give it a type', name)))
        f = fns.of[0]
        if f.foreign:
            raise Thrown_(Err.make(v.at.error_2(b'% is made by the compiler: wrap it in a fn(...)', name)))
        if f.unsafe_:
            raise Thrown_(Err.make(v.at.error_2(b'% is @unsafe: wrap it in a fn(...) with unsafe', name)))
        if f.inferred:
            inst = self.p.instance(f, Letters(), v.at)
            self.p.ensureResolved(inst, v.at)
        return self.given(v, f.result.function(f.params, f.throws_), v.at)

    def wholeOf(self, f, name, t, body):
        maybeLacks = self.p.lacks(t)
        if (lacks_ := maybeLacks) is None:
            return
        fields = self.p.fieldsOf(t)
        left = []
        if t.kind == 5:
            if fields.names:
                left.append(fields.names[0])
        else:
            for i in range(len(fields.names)):
                if self.p.lacks(fields.types[i]) is not None:
                    left.append(fields.names[i])
        if len(left) == 0:
            return
        for i in range(len(body.steps)):
            if left:
                s = body.steps[i]
                while True:
                    if (of := s.is_.get('assign_')) and of.op == b'=':
                        if field := of.to.is_.get('field'):
                            field = Box_(field)
                            if (to_ := field.v.of.is_.get('name')) and to_.name == name and not of.value.mentions(name):
                                only_box_(left, lambda y, *, field=field: y.v != field.v.name)
                                break
                        elif (star := of.to.is_.get('unary')) and star.op == b'*' and (to_ := star.of.is_.get('name')) and to_.name == name and not of.value.mentions(name):
                            left.clear()
                            break
                    if (say := s.is_.get('say_')) and (call := say.value.is_.get('call')) and call.name == b'construct':
                        target = None
                        start = 0
                        if onExpr := None if call.on is None else call.on.copy():
                            target = onExpr
                        elif call.args.of:
                            firstArg = call.args.of[0]
                            if u := firstArg.is_.get('unary'):
                                if u.op == b'&':
                                    target = u.of.copy()
                                else:
                                    target = firstArg.copy()
                            else:
                                target = firstArg.copy()
                            start = 1
                        if tgt := target:
                            clean = True
                            for j in range(start, len(call.args.of)):
                                if call.args.of[j].mentions(name):
                                    clean = False
                            if clean:
                                if field := tgt.is_.get('field'):
                                    field = Box_(field)
                                    if (to_ := field.v.of.is_.get('name')) and to_.name == name:
                                        only_box_(left, lambda y, *, field=field: y.v != field.v.name)
                                        break
                                elif (to_ := tgt.is_.get('name')) and to_.name == name:
                                    left.clear()
                                    break
                    if s.mentions(name) or s.mentions(None):
                        raise Thrown_(Err.make(s.first.error_8([b'%.% is said before this: it is of zeros, and % has ', b'none'], [name, left[0], lacks_])))
                    break
        if left:
            raise Thrown_(Err.make(f.at.error_5(b'this construct never says %.%, which there are no zeros of: %', [name, left[0], lacks_])))

    def finishFrame(self, frame, at, yields):
        if yields:
            if len(frame.yields) == 0:
                raise Thrown_(Err.make(at.error_5(b'% says what it yields: fn %(...) -> T', [frame.name, frame.name])))
            values = []
            for y in frame.yields:
                values.append(y.value)
            t = at.agreedValues(values, b'this function yields', b'which type is null of here? Say it: -> ?T', b'-> T', False)
            if t is nothing() or t is basic(17):
                raise Thrown_(Err.make(at.error_5(b'% says what it yields: fn %(...) -> T', [frame.name, frame.name])))
            for y in frame.yields:
                y.value = self.given(y.value, t, y.value.at)
            self.p.sound(t, at)
            return t
        if len(frame.returns) == 0 and len(frame.tails) == 0:
            if frame.autoThrows and not frame.bare:
                return basic(17)
            return nothing()
        values = []
        for r in frame.returns:
            if v := r.value:
                values.append(v)
        for tl in frame.tails:
            values.append(tl.value)
        t = at.agreedValues(values, b'this function gives', b'which type is null of here? Say it: -> ?T', b'-> T', False)
        if (bare := frame.bare) and t is not nothing():
            raise Thrown_(Err.make(bare.error_5(b'% gives a %', [frame.name, t.said()])))
        for r in frame.returns:
            if v := r.value:
                r.value = self.given(v, t, v.at)
        for tl in frame.tails:
            if tl.value.t is not t:
                raise Thrown_(Err.make(tl.at.error_5(b'a tail call gives what % does, a %: this is a %', [frame.name, t.said(), tl.value.t.said()])))
        self.p.sound(t, at)
        return t

    def given(self, v, t, at):
        v.some()
        got_ = self.fitted(v, t)
        _got_90 = got_
        if _got_90 is None:
            raise Thrown_(Err.make(at.error(self.misfit(v, t))))
        return _got_90

    def misfit(self, v, t):
        s = v.t
        if (s.kind == 0 or self.p.typeIntrinsic(s) == 2) and (t.kind == 0 or self.p.typeIntrinsic(t) == 2):
            return filled_4(b'this is a %, and a % is needed: say %(...)', [s.said(), t.said(), t.said()])
        if s.kind == 7 and t is s.to():
            return filled([b'this is a %, which may be none, and a % is needed: if x = ', b'..., or an else'], [s.said(), t.said()])
        if of := v.untyped():
            return filled_4(b'this is %, and a % is needed', [self.saidOf(of), t.said()])
        if (of := v.fnName()) is not None and t.there().kind == 10 and (fns := self.p.functions.get(of)):
            for f in fns.of:
                if f.unsafe_:
                    return filled_2(b'% is @unsafe: wrap it in a fn(...) with unsafe', of)
        return filled_4(b'this is %, and a % is needed', [s.article(), t.said()])

    def saidOf(self, of):
        b = Buf_()
        f = Fmt.make(b)
        f.out(b'fn(')
        for i in range(len(of.head.params)):
            if i != 0:
                f.out(b', ')
            if name := of.head.params[i].name:
                f.out(name.text)
            if shape := None if of.head.params[i].of is None else of.head.params[i].of.copy():
                f.out(b': ').out_8(self.p.typeOf_7(shape, self.letters))
        f.out(b') throws' if of.head.throws_ else b')')
        if shape := None if of.head.result is None else of.head.result.copy():
            f.out(b' -> ').out_8(self.p.typeOf_7(shape, self.letters))
        return bytes(b)

    def concrete(self, v):
        if of := v.untyped():
            return self.unplaced(v, of)
        if v.t.kind == 13:
            return self.listConcrete(v)
        if v.t.kind in (12, 14):
            raise Thrown_(Err.make(v.at.error(b'which type is this of? Say it, T(...)')))
        return v

    def unplaced(self, v, e):
        says_ = self.saysOf(e)
        params = []
        for i in range(len(e.head.params)):
            if name := e.head.params[i].name:
                if not (t := says_.types[i + 1]):
                    raise Thrown_(Err.make(name.error_5(b'what is %? Nothing says it here: fn(%: T)', [name.text, name.text])))
                params.append(t)
        return self.lambda_(v, e, params, says_.types[0], e.head.throws_)

    def listConcrete(self, v):
        if len(v.of) == 0:
            raise Thrown_(Err.make(v.at.error(b'an empty list has no type here')))
        types = []
        for item in v.of:
            there_ = False
            for t in types:
                there_ = there_ or t is item.t
            if not there_:
                types.append(item.t)
        if len(types) == 1 and types[0].kind == 13:
            first = self.listConcrete(v.of[0])
            return self.given(v, first.t.array(len(v.of)), v.at)
        ways_ = []
        for t in types:
            if t.kind not in (12, 13, 14, 15):
                ways_.append(t)
        count = len(ways_)
        for i in range(count):
            if ways_[i].kind != 7:
                ways_.append(ways_[i].maybe())
        for t in ways_:
            right = True
            for item in v.of:
                right = right and item.goes(t)
            if right:
                return self.given(v, t.array(len(v.of)), v.at)
        if count == 0:
            raise Thrown_(Err.make(v.at.error(b'which type is this list of?')))
        def _fn_91(f):
            for i in range(len(types)):
                if i != 0:
                    f.out(b' and ')
                f.out(types[i].article())
        parts = fmtStr(_fn_91)
        raise Thrown_(Err.make(v.at.error_2(b'this list has %: of which type is it?', parts)))

    def leave(self):
        if scope := pop_(self.scopes):
            for x in scope.of:
                if not x.read and not x.param:
                    raise Thrown_(Err.make(x.at.error_2(b'% is never read', x.name)))

    def indexed(self, v, index, indexAt, at):
        t = v.t
        if t.kind == 8:
            i = self.asIndex(index, indexAt)
            if (n := i.known()) and n.size >= t.count:
                raise Thrown_(Err.make(indexAt.error_5(b'% of %', [n.said(), num_1(t.count).said()])))
            made = Kind('vIndex', ()).asValue(t.to(), at).with_(v).with_(i)
            made.place = v.place
            made.changes = v.changes
            made.root = v.root
            return made
        if t.isSlice():
            i = self.asIndex(index, indexAt)
            made = Kind('vIndex', ()).asValue(t.to(), at).with_(v).with_(i)
            made.place = True
            made.changes = t.sliceMut()
            return made
        if t.kind == 7:
            raise Thrown_(Err.make(at.error_2(b'this is a %, which may be none: if x = ..., or an else', t.said())))
        fns = Fns()
        if ats := self.p.functions.get(b'indexAt'):
            fns.of.extend(ats.of)
        if gets := self.p.functions.get(b'indexGet'):
            fns.of.extend(gets.of)
        if len(fns.of) == 0:
            raise Thrown_(Err.make(at.error_2(b'% has no index', t.article())))
        got = self.chosenFrom(b'index', at, fns, [index], v, [], True)
        self.resolved(got)
        if (by := got.callOf()) and by.fn_.name == b'indexAt':
            if got.isYielding() or got.throws_:
                raise Thrown_(Err.make(at.error_9([b'an indexAt() of an index gives a pointer: it yields ', b'nothing and throws nothing'])))
            return got.behind(at)
        if got.t is nothing():
            raise Thrown_(Err.make(at.error(b'an indexGet() of an index gives a value')))
        return got

    def asIndex(self, index, indexAt):
        index.some()
        if index.t is int_(6):
            return index
        if fns := self.p.functions.get(b'asIndex'):
            fit = []
            self.fitting(fns, [index], [], False, fit)
            if len(fit) > 0:
                return self.given(self.chosenOp(b'asIndex', indexAt, [index]), int_(6), indexAt)
        return self.given(index, int_(6), indexAt)

    def chosenOp(self, name, at, args):
        fns = orElse_4(self.p.functions.get(name), Fns())
        return self.chosenFrom(name, at, fns, args, None, [], True)

    def chosenFrom(self, name, at, fns, args, on, types, inlineOp):
        one_ = self.choice(name, at, fns, args, on, types)
        f = one_.f
        self.sure(f, one_.letters, at)
        if f.maker == 2:
            selfT = one_.values[0].t.to()
            self.p.sound(selfT, at)
            self.p.zeroed(selfT, at, name)
        if inlineOp and f.intrinsic == 0 and not f.foreign and not f.yields and not f.throws_ and not f.autoThrows and (of := f.of) and of.said.inline and (body := of.body) and (expr := body.direct(f, one_.values)):
            return self.inlineDirectCall(f, body, expr, one_, at)
        if f.name == b'construct' and f.foreign:
            inst = self.p.instance(f, one_.letters, at)
            dstT = one_.values[0].t.to()
            dstVal = one_.values[0]
            acts = []
            if dstVal.isFixed():
                dstRef = dstVal
            else:
                dv = variable(b'p', dstVal.t, at, self.depth())
                self.frame().vars_.append(dv)
                acts.append(DoLocal(dv, dstVal).asAct(at))
                dstRef = dv.kLocal().asValue(dstVal.t, at)
            while True:
                if f.intrinsic == 111 and (n := one_.values[1].known()):
                    _gives_92 = n.constant(dstT, at)
                    break
                made = inst.kConstruct().asValue(dstT, at)
                made.of.extend(rest_mut_(one_.values, 1))
                made.throws_ = f.throws_
                _gives_92 = made
                break
            rhs = _gives_92
            lhs = Kind('vDeref', ()).asValue(dstT, at).with_(dstRef)
            acts.append(DoAssign(lhs, rhs).asAct(at))
            lbl = newLabel(False, nothing())
            unitVal = Kind('vUnit', ()).asValue(nothing(), at)
            brk = DoBreak(label=lbl, value=unitVal)
            lbl.gives.append(brk)
            acts.append(brk.asAct(at))
            blk = VBlock(name=b'', label=lbl, body=acts).kBlock().asValue(nothing(), at)
            blk.throws_ = f.throws_
            return blk
        if f.intrinsic == 109 and (x := one_.values[0].known()) and (y := one_.values[1].known()):
            return num(x.same(y)).constant(boolean(), at)
        if f.intrinsic == 110 and (x := one_.values[0].known()) and (y := one_.values[1].known()):
            if x.isLess(y):
                res = Num(True, 1)
            elif y.isLess(x):
                res = Num(False, 1)
            else:
                res = Num(False, 0)
            return res.constant(int_(2), at)
        if f.intrinsic == 107:
            v = one_.values[0]
            if n := v.known():
                return at.worked(v.t, n.minus())
            zero = Num(False, 0).constant(v.t, at)
            return Kind('vBinary', b'-').asValue(v.t, at).with_(zero).with_(v)
        if f.intrinsic == 108:
            v = one_.values[0]
            if n := v.known():
                all_ = orElse_5(Num(True, 1).plus(n.minus()), Num(False, 0))
                return v.t.wrapped(all_).constant(v.t, at)
            return Kind('vFlip', ()).asValue(v.t, at).with_(v)
        if f.intrinsic in (105, 106):
            op = b'<<' if f.intrinsic == 105 else b'>>'
            a = one_.values[0]
            b = one_.values[1]
            if (x := a.known()) and (y := b.known()):
                return at.worked(a.t, folded(op, x, y, at, a.t))
            if (y := b.known()) and (y.below or y.size >= a.t.count):
                raise Thrown_(Err.make(at.error_5(b'a shift by % of a %', [y.said(), a.t.said()])))
            return kBinary(op).asValue(a.t, at).with_(a).with_(b)
        if f.intrinsic in (97, 98, 99, 100, 101, 102, 103, 104):
            op = intrinsicMathOp(f.intrinsic)
            a = one_.values[0]
            b = one_.values[1]
            if a.t is boolean():
                if (x := a.known()) and (y := b.known()):
                    return folded(op, x, y, at, None).constant(boolean(), at)
                return kBinary(op).asValue(boolean(), at).with_(a).with_(b)
            if (x := a.known()) and (y := b.known()):
                return at.worked(a.t, folded(op, x, y, at, a.t))
            if op in (b'/', b'%') and (y := b.known()) and y.isZero():
                raise Thrown_(Err.make(at.error(b'a division by 0')))
            return kBinary(op).asValue(a.t, at).with_(a).with_(b)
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
        if f.intrinsic in (94, 95, 96) and (x := one_.values[0].known()) and (y := one_.values[1].known()):
            if f.intrinsic == 94:
                raw = (x.bitsOf() + y.bitsOf()) & 18446744073709551615
            elif f.intrinsic == 95:
                raw = (x.bitsOf() - y.bitsOf()) & 18446744073709551615
            else:
                raw = (x.bitsOf() * y.bitsOf()) & 18446744073709551615
            return result.wrapped(num_2(raw)).constant(result, at)
        made = instance.kCall().asValue(result, at)
        made.of.extend(one_.values)
        made.throws_ = instance.throws_
        return made

    def sure(self, f, letters, at):
        if not f.foreign:
            return
        if f.intrinsic in (94, 95, 96):
            if (t := letters.types[0]) and t.kind != 0:
                raise Thrown_(Err.make(at.error_5(b'% takes integers, not %', [f.name, t.said()])))
            return
        if not intrinsicNeedsZero(f.intrinsic):
            return
        for i in range(len(letters.names)):
            if (t := letters.types[i]) and self.p.lacks(t) is not None and not self.p.defaultCtor(t, at):
                self.p.zeroed(t, at, filled_2(b'% makes zeros', f.name))

    def inlineDirectCall(self, f, body, expr, one_, at):
        if self.p.inlineDepth >= 64:
            raise Thrown_(Err.make(at.error_2(b'compile-time inline of % is too deep', f.name)))
        self.p.inlineDepth += 1
        try:
            want = None
            if not f.inferred:
                w = f.result.replaced(one_.letters)
                self.p.sound(w, at)
                want = w
            sub = Checker(p=self.p, of=self.of, letters=one_.letters, count=self.count)
            frame = frameOf(f.name, want, False)
            frame.named = True
            frame.inUnsafe = f.unsafe_
            sub.frames.append(frame)
            sub.enter()
            for i in range(len(f.names)):
                if tok := f.names[i]:
                    val = one_.values[i]
                    if val.place:
                        val = val.copied()
                        val.place = False
                        val.changes = False
                    v_ = variable(tok.text, val.t, tok, sub.depth())
                    v_.param = True
                    v_.fixed = True
                    v_.subst = val
                    sub.scopes[0].of.append(v_)
            try:
                got = sub.value_3(expr, want)
            except Thrown_ as _err_93:
                e = _err_93.why.copy()
                raise Thrown_(f.blamedInline(at, e))
            while True:
                if t := want:
                    try:
                        _got_95 = sub.given(got, t, got.at)
                    except Thrown_ as _err_96:
                        e = _err_96.why.copy()
                        raise Thrown_(f.blamedInline(at, e))
                    else:
                        _gives_94 = _got_95
                        break
                elif got.t.kind != 12:
                    try:
                        _got_97 = sub.concrete(got)
                    except Thrown_ as _err_98:
                        e = _err_98.why.copy()
                        raise Thrown_(f.blamedInline(at, e))
                    else:
                        _gives_94 = _got_97
                        break
                else:
                    _gives_94 = got
                    break
                break
            res = _gives_94
            self.count = sub.count
            self.ahead.extend([_x.copy() for _x in sub.ahead])
            self.coversCalled(body.steps[0])
            out = res.copied()
            out.at = at
            return out
        finally:
            self.p.inlineDepth -= 1

    def coversCalled(self, s):
        if not (cv := G.COVERING):
            return
        if self.of:
            self.covers(s, self.ahead)
        elif (id_ := cv.ids.get(s.first)) is not None:
            cv.all_[id_].known = True

    def frame(self):
        return self.frames[len(self.frames) - 1]

    def resolved(self, v):
        if of := v.pendingOf():
            raise Thrown_(Err.make(v.at.error_2(b'% calls itself: say its return type, -> T', of.fn_.name)))

    def step__Step(self, s, at):
        if x := s.is_.get('if_'):
            return self.step__If(x, at)
        elif x := s.is_.get('for_'):
            return self.step__For(x, at)
        elif x := s.is_.get('loop_'):
            return self.step__Loop(x, at)
        elif x := s.is_.get('stepping'):
            return self.step__Stepping(x, at)
        elif x := s.is_.get('block_'):
            return self.step__Block(x, at)
        elif x := s.is_.get('defer_'):
            return self.step__Deferred(x, at)
        elif x := s.is_.get('unsafe_'):
            return self.step__Unsafe(x, at)
        elif x := s.is_.get('break_'):
            return self.step__Break(x, at)
        elif x := s.is_.get('yield_'):
            return self.step__Yield(x, at)
        elif x := s.is_.get('return_'):
            return self.step__Return(x, at)
        elif x := s.is_.get('tail_'):
            return self.step__Tail(x, at)
        elif x := s.is_.get('throw_'):
            return self.step__Throw(x, at)
        elif x := s.is_.get('const_'):
            return self.step__Const(x, at)
        elif x := s.is_.get('names_'):
            return self.step__Names(x, at)
        elif x := s.is_.get('assign_'):
            return self.step__Assign(x, at)
        elif x := s.is_.get('say_'):
            return self.step__Say(x, at)
        elif x := s.is_.get('otherwise_'):
            return self.step__Otherwise(x, at)
        elif x := s.is_.get('match_'):
            return self.step__Match(x, at)
        while True:
            pass

    def step__If(self, s, at):
        if s.word == b'when':
            return self.choice_2(s, at)
        named_ = None
        then = []
        other = []
        test = self.value(s.test)
        if name := s.name:
            v = test.some()
            if v.t.kind != 7:
                got = self.chosen(b'value', s.test.at, [], self.concrete(v), [])
                self.resolved(got)
                if got.t.kind != 7 or got.throws_ or got.isYielding():
                    raise Thrown_(Err.make(s.test.at.error_5(b'an if asks for a ?T, and this is a %: %', [got.t.said(), got.calleeSaid()])))
                v = got
            test = v
            x = self.fresh(name, v.t.to())
            named_ = x
            leaves = self.bound([x], s.body, then)
        else:
            test = self.truth(test)
            leaves = self.block_(s.body, then)
        if else_ := s.otherwise:
            others = self.block_(else_.body, other)
        else:
            others = False
        made = DoIf(named=named_, test=test, then=then.copy(), other=other.copy())
        return Done(made.asAct(at), leaves and others)

    def choice_2(self, s, at):
        body = []
        right = self.knows(s.test)
        if right:
            leaves = self.block_(s.body, body)
        else:
            self.pass__Body(s.body, body)
            leaves = False
        if other := s.otherwise:
            if right:
                self.pass__Body(other.body, body)
            else:
                leaves = self.block_(other.body, body)
        made = DoBlock(name=b'_', label=None, body=body.copy())
        return Done(made.asAct(at), leaves)

    def knows(self, e):
        return self.knows_2(e, b'a when')

    def knows_2(self, e, who):
        if of := e.is_.get('within'):
            return self.knows_2(of.of, who)
        if (of := e.is_.get('unary')) and of.op == b'not':
            return not self.knows_2(of.of, who)
        if of := e.is_.get('binary'):
            if of.op == b'and':
                return self.knows_2(of.left, who) and self.knows_2(of.right, who)
            if of.op == b'or':
                return self.knows_2(of.left, who) or self.knows_2(of.right, who)
            if self.isType(of.left) or self.isType(of.right):
                if of.op not in (b'==', b'!='):
                    raise Thrown_(Err.make(e.at.error_2(b'of two types % asks == or !=', who)))
                is_ = self.typeSaid(of.left, who) is self.typeSaid(of.right, who)
                return is_ == (of.op == b'==')
        v = self.p.foldConst(self.truth(self.value(e)), True)
        if not (n := v.known()):
            raise Thrown_(Err.make(e.at.error_7([b'% asks what the compiler knows: a flag, sk.wasm, a const, ', b"the size of a number's type, or which type one is"], who)))
        return not n.isZero()

    def isType(self, e):
        if not (of := e.is_.get('name')):
            return False
        return self.letters.has(of.name) or of.name in G.PLAIN or of.name in self.p.records or of.name in self.p.aliases

    def typeSaid(self, e, who):
        if not (of := e.is_.get('name')):
            raise Thrown_(Err.make(e.at.error_2(b'% asks of a type that has a name', who)))
        none = []
        named_ = Named(name=of.name, args=none).asShape(e.at)
        return self.p.typeOf_7(named_, self.letters)

    def pass__Body(self, b, to_):
        for i in range(len(b.steps)):
            self.pass__Step(b.steps[i], to_)

    def chosen(self, name, at, args, on, types):
        if name == b'construct':
            recName = None
            target = None
            if v := on:
                first = v
            elif args:
                first = args[0]
            else:
                first = None
            if v := first:
                t = v.t.to() if v.t.kind == 6 else v.t
                target = t
                if t.isRecord():
                    recName = t.name
            fns = self.p.constructOverloads(target, recName, at)
            return self.chosenFrom(name, at, fns, args, on, types, False)
        fns = orElse_4(self.p.functions.get(name), Fns())
        return self.chosenFrom(name, at, fns, args, on, types, False)

    def fresh(self, at, t):
        self.enter()
        made = self.declared(at, t)
        pop_(self.scopes)
        return made

    def bound(self, vars_, body, to_):
        self.enter()
        scope = self.scopes[len(self.scopes) - 1]
        for x in vars_:
            if x.name != b'_':
                scope.of.append(x)
        leaves = self.block_(body, to_)
        self.leave()
        return leaves

    def step__For(self, s, at):
        return self.each(s, at).done()

    def each(self, s, at):
        first = s.of.at
        of = self.value_2(s.of, None, 2).some()
        if of.t.kind == 13:
            for i in range(len(of.of)):
                if of.of[i].t.kind != 12:
                    of.of[i] = self.concrete(of.of[i])
        if of.t.iterated():
            of = self.concrete(of)
        elif not of.isYielding():
            of = self.chosen(b'each', first, [], of, [])
            self.resolved(of)
            if not of.isYielding() and not of.t.iterated():
                raise Thrown_(Err.make(first.error_2(b'% yields nothing', of.calleeSaid())))
        if of.throws_ or of.t.iterated() and of.t.throws_:
            self.passes(of)
        item = orElse_4(of.t.iterated(), of.t)
        types = []
        if len(s.names) == 1:
            types.append(item)
        elif item.kind == 9:
            types.extend(item.of)
        if len(types) != len(s.names):
            raise Thrown_(Err.make(s.names[0].error_5(b'a for is given a % here, not % values', [item.said(), num_1(len(s.names)).said()])))
        for i in range(len(s.names)):
            if s.names[i].text != b'_':
                for j in range(i):
                    if s.names[i].text == s.names[j].text:
                        raise Thrown_(Err.make(s.names[i].error_2(b'% is there already', s.names[i].text)))
        made = DoEach(of=of)
        for i in range(len(s.names)):
            x = self.fresh(s.names[i], types[i])
            x.fixed = True
            made.named.append(x)
        self.bound(made.named, s.body, made.body)
        return made.asAct(at)

    def passes(self, v):
        if self.frame().autoThrows:
            self.frame().threw = True
            return
        if not self.flies():
            if self.frame().deferred:
                raise Thrown_(Err.make(v.at.error_2(b'% throws, and a defer does not: an else takes the error', v.callee())))
            raise Thrown_(Err.make(v.at.error_5(b'% throws, and % does not say so: an else takes the error', [v.callee(), self.frame().name])))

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
        if e := None if s.test is None else s.test.copy():
            test = self.truth(self.value(e))
        body = []
        self.block_(s.body, body)
        return Done(DoLoop(test=test, body=body.copy()).asAct(at), test is None)

    def step__Stepping(self, s, at):
        body = []
        steps = []
        if self.block_(s.body, body):
            raise Thrown_(Err.make(at.error(b'this step is never done: what is under it always leaves')))
        for i in range(len(s.steps)):
            one_ = s.steps[i]
            done = self.step__Step(one_, one_.at)
            steps.extend([_x.copy() for _x in self.ahead])
            self.ahead.clear()
            if x := done.act.is_.get('doLocal'):
                raise Thrown_(Err.make(x.named.at.error_2(b'a step names nothing: % is to be there before it', x.named.at.text)))
            steps.append(done.act.copy())
        changed = []
        collectStepMut(steps, changed)
        if changed:
            forbidStepMut(body, changed)
        return DoStep(body=body.copy(), steps=steps).asAct(at).done()

    def step__Block(self, s, at):
        body = []
        if s.name == b'_' or len(s.name) == 0:
            leaves = self.block_(s.body, body)
            return Done(DoBlock(name=s.name, label=None, body=body.copy()).asAct(at), leaves)
        label = newLabel(False, None)
        leaves = self.labelled(s.name, s.body, at, label, body)
        if label.used:
            return DoBlock(name=s.name, label=label, body=body.copy()).asAct(at).done()
        if not label.passed:
            raise Thrown_(Err.make(at.error_2(b'no break is of %', s.name)))
        made = DoBlock(name=s.name, label=None, body=body.copy())
        return Done(made.asAct(at), leaves)

    def labelled(self, name, b, at, label, to_):
        if name:
            if self.labelOf(name):
                raise Thrown_(Err.make(at.error_2(b'a block % is around this one', name)))
            if self.find(name):
                raise Thrown_(Err.make(at.error_2(b"% is there already: a block's name is of nothing else", name)))
        self.labels.append(Labelled(name, label))
        leaves = self.block_(b, to_)
        del self.labels[len(self.labels) - 1:]
        return leaves

    def step__Deferred(self, s, at):
        frame = self.frame()
        wasDeferred = frame.deferred
        wasThrows = frame.throws_
        labels = []
        swap_(labels, self.labels)
        frame.deferred = True
        frame.throws_ = False
        body = []
        self.block_(s.body, body)
        frame.deferred = wasDeferred
        frame.throws_ = wasThrows
        swap_(labels, self.labels)
        return DoDefer(body=body.copy()).asAct(at).done()

    def step__Unsafe(self, s, at):
        frame = self.frame()
        wasUnsafe = frame.inUnsafe
        frame.inUnsafe = True
        body = []
        leaves = self.block_(s.body, body)
        frame.inUnsafe = wasUnsafe
        return Done(DoBlock(name=b'', label=None, body=body.copy()).asAct(at), leaves)

    def step__Break(self, s, at):
        label = self.left(s, at)
        if e := None if s.value is None else s.value.copy():
            return self.give(label, self.value_3(e, label.want), at)
        label.used = True
        return Done(DoBreak(label=label, value=None).asAct(at), True)

    def left(self, s, at):
        _got_99 = self.labelOf(s.name)
        if _got_99 is None:
            raise Thrown_(Err.make(at.error_2(b'no block % is around this', s.name)))
        return _got_99

    def give(self, label, of, at):
        v = of.some()
        if t := label.want:
            v = self.given(v, t, v.at)
        elif (name := v.fnName()) is not None:
            v = self.functionOf(v, name)
        elif v.t.kind != 12:
            v = self.concrete(v)
        made = DoBreak(label=label, value=v)
        label.used = True
        label.gives.append(made)
        return Done(made.asAct(at), True)

    def step__Yield(self, s, at):
        frame = self.frame()
        if frame.deferred:
            raise Thrown_(Err.make(at.error(b'a defer does not yield')))
        if frame.constBlock:
            raise Thrown_(Err.make(at.error(b'a const block does not yield')))
        if frame.gather:
            v = self.concrete(self.value(s.value).some())
            made = DoYield(value=v, stop=None)
            frame.puts = made
            return made.asAct(at).done()
        return self.yields(self.value_3(s.value, frame.result), at)

    def yields(self, of, at):
        if not self.frame().named:
            raise Thrown_(Err.make(at.error(b'what yields has a name: fn f(...) -> T')))
        frame = self.frame()
        if t := frame.result:
            v = self.given(of, t, of.at)
            return DoYield(value=v, stop=None).asAct(at).done()
        v = of.some()
        if (name := v.fnName()) is not None:
            v = self.functionOf(v, name)
        elif v.t.kind != 12:
            v = self.concrete(v)
        made = DoYield(value=v, stop=None)
        frame.yields.append(made)
        return made.asAct(at).done()

    def step__Return(self, s, at):
        frame = self.frame()
        if frame.deferred:
            raise Thrown_(Err.make(at.error(b'a defer does not return')))
        if frame.constBlock:
            raise Thrown_(Err.make(at.error(b'a const block does not return')))
        if not (e := None if s.value is None else s.value.copy()):
            if (t := frame.result) and t is not nothing() and not self.isYielding():
                raise Thrown_(Err.make(at.error_5(b'% gives a %', [frame.name, t.said()])))
            if frame.result is None and frame.bare is None:
                frame.bare = at
            return Done(DoReturn(value=None, thrown=False).asAct(at), True)
        self.gives(at)
        by = 3 if not frame.result and frame.named else 0
        return self.returns(self.value_2(e, frame.result, by), at)

    def isYielding(self):
        if x := self.of:
            return x.fn_.yields and self.frames[len(self.frames) - 1].named
        return False

    def gives(self, at):
        frame = self.frame()
        if self.isYielding():
            raise Thrown_(Err.make(at.error_2(b'% yields what it gives: its return has no value', frame.name)))
        if (t := frame.result) and t.kind == 17:
            raise Thrown_(Err.make(at.error_2(b'% gives nothing', frame.name)))

    def returns(self, v, at):
        frame = self.frame()
        if t := frame.result:
            got = self.given(v, t, v.at)
            return Done(DoReturn(value=got, thrown=False).asAct(at), True)
        if frame.autoThrows:
            if v.t.kind == 17:
                return Done(DoSay(v).asAct(at), True)
            if v.t is nothing():
                if frame.bare is None:
                    frame.bare = at
                steps = []
                steps.append(DoSay(v).asAct(at))
                steps.append(DoReturn(value=None, thrown=False).asAct(at))
                return Done(DoBlock(name=b'_', label=None, body=steps).asAct(at), True)
        got = v.some()
        if (name := got.fnName()) is not None:
            got = self.functionOf(got, name)
        elif got.t.kind not in (12, 18):
            got = self.concrete(got)
        made = DoReturn(value=got, thrown=False)
        frame.returns.append(made)
        return Done(made.asAct(at), True)

    def step__Tail(self, s, at):
        frame = self.frame()
        if frame.deferred:
            raise Thrown_(Err.make(at.error(b'a defer has no tail call')))
        if frame.constBlock:
            raise Thrown_(Err.make(at.error(b'a const block has no tail call')))
        if self.isYielding():
            raise Thrown_(Err.make(at.error_2(b'% yields: no call is the last', frame.name)))
        by = 4 if not frame.result and frame.named else 1
        self.inTail = True
        try:
            v = self.value_2(s.value, None, by)
            if v.is_.tag != 'vCall' and v.is_.tag != 'vThrough':
                raise Thrown_(Err.make(at.error(b'tail is of a call')))
            if of := v.callOf():
                later_ = of.throwsLater()
            else:
                later_ = False
            if not later_:
                if frame.throws_ and not v.throws_:
                    raise Thrown_(Err.make(at.error_2(b'% throws, and what it calls last does not', frame.name)))
                if v.throws_ and not frame.throws_:
                    self.passes(v)
            if t := frame.result:
                if v.t is not t:
                    raise Thrown_(Err.make(at.error_5(b'a tail call gives what % does, a %: this is a %', [frame.name, t.said(), v.t.said()])))
            else:
                frame.tails.append(Tails(at, v))
            return Done(DoTail(v).asAct(at), True)
        finally:
            self.inTail = False

    def step__Throw(self, s, at):
        return self.throws_(self.value(s.value), at)

    def throws_(self, of, at):
        if self.frame().deferred:
            raise Thrown_(Err.make(at.error(b'a defer does not throw')))
        if not self.flies():
            raise Thrown_(Err.make(at.error_2(b'% does not say it throws', self.frame().name)))
        v = self.toThrown(of, self.p.thrownType(), of.at)
        return Done(DoReturn(value=v, thrown=True).asAct(at), True)

    def toThrown(self, of, want, at):
        if got := self.fitted(of, want):
            return got
        if want.isRecord():
            makers = self.p.constructOverloads(want, want.name, at)
            fns = Fns()
            for f in makers.of:
                if f.maker == 0 and not f.throws_:
                    fns.of.append(f)
            if fns.of:
                given_ = [Kind('vUnit', ()).asValue(made(want), at), of.some()]
                one_ = self.choice(want.name, at, fns, given_, None, [])
                got = self.p.instance(one_.f, one_.letters, at).kConstruct().asValue(want, at)
                got.of.extend(rest_mut_(one_.values, 1))
                return got
        return self.given(of, want, at)

    def step__Const(self, s, at):
        name = s.name.text
        s.name.isNamed()
        if not isCamelCase(name) and not isUpperSnake(name):
            raise Thrown_(Err.make(s.name.error_2(b'% is not camelCase or UPPER_SNAKE_CASE', name)))
        if self.find(name):
            raise Thrown_(Err.make(s.name.error_2(b'% is there already', name)))
        if self.labelOf(name):
            raise Thrown_(Err.make(s.name.error_2(b'% is the name of a block around this', name)))
        v = self.value(s.value).some()
        if v.t.kind in (13, 15):
            v = self.concrete(v)
        v = self.p.foldConst(v, True)
        if not v.isConstant():
            raise Thrown_(Err.make(s.value.at.error(b"a const's value is one the compiler knows")))
        t = v.t
        if t.kind in (12, 13, 14):
            raise Thrown_(Err.make(s.name.error_5(b'which type is % of? Say it, const % = T(...)', [name, name])))
        self.p.sound(t, s.name)
        self.p.count += 1
        gname = filled_4(b'c%__%', [num_1(self.p.count).said(), name])
        g = Global_(name=gname, at=s.name, fixed=True, t=t, value=v)
        self.p.globals_[gname] = g
        if pr := self.p.probe:
            pr.globalKeys.append(gname)
        made = variable(name, t, s.name, self.depth())
        made.fixed = True
        made.global_ = g
        self.scopes[len(self.scopes) - 1].of.append(made)
        body = []
        return Done(DoBlock(name=b'_', label=None, body=body).asAct(at), False)

    def step__Names(self, s, at):
        return self.apart(s, at, self.value(s.value).some()).done()

    def apart(self, s, at, v):
        if v.t.kind != 9 or len(v.t.of) != len(s.names):
            raise Thrown_(Err.make(at.error_5(b'this is a %, and is given to % names', [v.t.said(), num_1(len(s.names)).said()])))
        made = DoNames(value=v)
        for i in range(len(s.names)):
            name = s.names[i]
            if self.find(name.text):
                raise Thrown_(Err.make(name.error_2(b'% is there already: a value of several is given to new names', name.text)))
            t = v.t.of[i]
            act = self.new_(name, t, kGot().asValue(t, name))
            if local := act.is_.get('doLocal'):
                made.named.append(local.named)
        return made.asAct(at)

    def new_(self, at, t, given_):
        return DoLocal(self.declared(at, t), given_).asAct(at)

    def step__Assign(self, s, at):
        e = s.value
        if s.op == b'=' and (name := s.to.is_.get('name')):
            if self.isNew(name.name):
                v = self.value(e).some()
                if (named_ := v.fnName()) is not None:
                    v = self.functionOf(v, named_)
                else:
                    v = self.concrete(v)
                return self.new_(s.to.at, v.t, v).done()
            if name.name == b'_':
                v = self.concrete(self.value(e).some())
                return self.new_(s.to.at, v.t, v).done()
        if s.op == b'=':
            return self.assign(s.to, e.asGiven(), at)
        return self.compound(s.to, s.op, e.asGiven(), at)

    def isNew(self, name):
        return name != b'_' and not name.startswith(b'c.') and self.find(name) is None and name not in self.p.globals_

    def assign(self, to_, given_, at):
        if idx := to_.unwrapped().is_.get('index'):
            name = to_.rootOf()
            if (of := name) is not None:
                x = self.find(of)
            else:
                x = None
            if of := x:
                was = of.read
            else:
                was = False
            v = self.value(idx.of).some()
            i = self.value(idx.index).some()
            t = v.t
            if t.kind != 8 and not t.isSlice() and t.kind != 7:
                atFit = self.indexFits(b'indexAt', [v, i])
                if atFit:
                    ats = orElse_4(self.p.functions.get(b'indexAt'), Fns())
                    gotAt = self.chosenFrom(b'indexAt', to_.at, ats, [i], v, [], True)
                    self.resolved(gotAt)
                    if gotAt.isYielding() or gotAt.throws_:
                        raise Thrown_(Err.make(to_.at.error_9([b'an indexAt() of an index gives a pointer: it ', b'yields nothing and throws nothing'])))
                    placeExpr = gotAt.behind(to_.at)
                    while True:
                        if g := given_.get('got'):
                            _gives_100 = g
                            break
                        elif e := given_.get('said'):
                            _gives_100 = self.value_3(e, placeExpr.t).some()
                            break
                        while True:
                            pass
                        break
                    val = _gives_100
                    putFit = self.indexFits(b'indexPut', [v, i, val])
                    if putFit:
                        both = []
                        both.extend(atFit)
                        both.extend(putFit)
                        self.unchosen(b'index', at, [v, i, val], True, False, both, Fns())
                    place = self.checkPlace(placeExpr, name, x, was, to_.at)
                    while True:
                        if given_.tag == 'got':
                            _gives_101 = at
                            break
                        elif e := given_.get('said'):
                            _gives_101 = e.at
                            break
                        while True:
                            pass
                        break
                    valAt = _gives_101
                    return DoAssign(place, self.given(val, place.t, valAt)).asAct(at).done()
                while True:
                    if g := given_.get('got'):
                        _gives_102 = g
                        break
                    elif e := given_.get('said'):
                        _gives_102 = self.value(e).some()
                        break
                    while True:
                        pass
                    break
                val = _gives_102
                putFit = self.indexFits(b'indexPut', [v, i, val])
                if putFit:
                    got = self.finishIndexCall(self.chosen(b'indexPut', at, [i, val], v, []), b'indexPut', at)
                    return Done(DoSay(got).asAct(at), got.t.kind == 17)
                all_ = Fns()
                if puts := self.p.functions.get(b'indexPut'):
                    all_.of.extend(puts.of)
                if ats := self.p.functions.get(b'indexAt'):
                    all_.of.extend(ats.of)
                if len(all_.of) == 0:
                    raise Thrown_(Err.make(to_.at.error_2(b'% has no index', t.article())))
                none = []
                self.unchosen(b'index', at, [v, i, val], True, False, none, all_)
            place = self.checkPlace(self.indexed(v, i, idx.index.at, to_.at), name, x, was, to_.at)
            while True:
                if g := given_.get('got'):
                    _gives_103 = self.given(g, place.t, at)
                    break
                elif e := given_.get('said'):
                    _gives_103 = self.given(self.value_3(e, place.t), place.t, e.at)
                    break
                while True:
                    pass
                break
            val = _gives_103
            return DoAssign(place, val).asAct(at).done()
        place = self.target(to_)
        while True:
            if g := given_.get('got'):
                _gives_104 = self.given(g, place.t, at)
                break
            elif e := given_.get('said'):
                _gives_104 = self.given(self.value_3(e, place.t), place.t, e.at)
                break
            while True:
                pass
            break
        val = _gives_104
        return DoAssign(place, val).asAct(at).done()

    def indexFits(self, opName, args):
        fit = []
        if fns := self.p.functions.get(opName):
            self.fitting(fns, args, [], True, fit)
        return fit.copy()

    def unchosen(self, name, at, given_, on, typed_, fit, all_):
        fns = []
        for one_ in fit:
            fns.append(one_.f)
        if len(fns) == 0:
            fns.extend(all_.of)
        if len(fns) == 1 and not typed_:
            self.misgiven(name, at, given_, on, fns[0])
        def _fn_105(o):
            first = True
            for v in given_:
                if v.t.kind != 16:
                    if not first:
                        o.out(b', ')
                    first = False
                    o.out_8(v.t)
        said_ = fmtStr(_fn_105)
        if len(fit) == 0 and len(fns) > 16:
            raise Thrown_(Err.make(at.error_5(b'no % takes (%)', [name, said_])))
        def _fn_106(o):
            for f in fns:
                o.out(b'\n    ').out(f.said())
        list_ = fmtStr(_fn_106)
        if fit:
            raise Thrown_(Err.make(at.error_5(b'each of these takes (%), and none is of less than the others%', [said_, list_])))
        raise Thrown_(Err.make(at.error_5(b'none of these takes (%)%', [said_, list_])))

    def misgiven(self, name, at, given_, on, f):
        if len(f.params) != len(given_):
            raise Thrown_(Err.make(at.error_5(b'% takes %, not %: %', [name, num_1(len(f.params)).said(), num_1(len(given_)).said(), f.said()])))
        letters = Letters()
        for i in range(len(given_)):
            v = given_[i]
            of = f.params[i]
            first = i == 0 and on
            asVal = v
            if first:
                mat = Box_(0)
                asIs = v.received(of, mat)
                _got_107 = asIs
                if _got_107 is None:
                    if v.place:
                        raise Thrown_(Err.make(at.error_8([b'% changes what it is of, and this is not to be ', b'changed: %'], [name, f.said()])))
                    raise Thrown_(Err.make(at.error_2(b'this is nowhere: name it, and then % it', name)))
                asVal = _got_107
            if first and v.t.kind == 7 and of.kind != 7:
                raise Thrown_(Err.make(at.error_2(b'this is a %, which may be none: if x = ..., or an else', v.t.said())))
            if not self.matches(asVal, of, letters, None):
                raise Thrown_(Err.make(v.at.error_5(b'%, by %', [self.misfit(asVal, of.replaced(letters)), f.said()])))

    def checkPlace(self, place, name, x, was, at):
        while True:
            if (of := x) and (root := place.root):
                _gives_108 = root is of
                break
            _gives_108 = False
            break
        own = _gives_108
        if (of := x) and own:
            of.read = was
        if not place.place:
            if place.is_.tag == 'vVariant':
                raise Thrown_(Err.make(at.error(b'a union is changed as a whole: u = U: variant = ...')))
            raise Thrown_(Err.make(at.error(b'this is no place to put a value in')))
        if place.changes:
            if of := place.root:
                of.changed = True
                for i in range(1, len(self.frames)):
                    of.shared = of.shared or of.depth <= self.frames[i].depth
            return place
        while True:
            if (of := name) is not None and (own or x is None):
                _gives_109 = of
                break
            _gives_109 = b'what is behind a *T, with no mut,'
            break
        what = _gives_109
        raise Thrown_(Err.make(at.error_2(b'% is not to be changed', what)))

    def finishIndexCall(self, got, opName, at):
        if got.isYielding():
            raise Thrown_(Err.make(at.error_2(b'an %() of an index yields nothing', opName)))
        if got.throws_:
            self.goesOn(got)
        if of := got.pendingOf():
            self.p.pending.append(PendingCall(got, of))
        return got

    def goesOn(self, v):
        self.passes(v)
        v.throws_ = False
        v.raises = True

    def target(self, e):
        name = e.rootOf()
        if (of := name) is not None:
            x = self.find(of)
        else:
            x = None
        if of := x:
            was = of.read
        else:
            was = False
        place = self.value(e)
        return self.checkPlace(place, name, x, was, e.at)

    def compound(self, to_, opText, given_, at):
        if idx := to_.unwrapped().is_.get('index'):
            name = to_.rootOf()
            if (of := name) is not None:
                x = self.find(of)
            else:
                x = None
            if of := x:
                was = of.read
            else:
                was = False
            v = self.value(idx.of).some()
            i = self.value(idx.index).some()
            t = v.t
            if t.kind != 8 and not t.isSlice() and t.kind != 7:
                atFit = self.indexFits(b'indexAt', [v, i])
                _t_110 = len(atFit) == 0
                if _t_110:
                    tmp__16 = self.indexFits(b'indexGet', [v, i])
                    _t_110 = len(tmp__16) != 0
                if _t_110:
                    ahead = []
                    base = self.aside(v, ahead)
                    key = self.hoistVal(i, ahead)
                    got = self.chosen(b'indexGet', to_.at, [key], base, [])
                    self.resolved(got)
                    if got.t is nothing():
                        raise Thrown_(Err.make(to_.at.error(b'an indexGet() of an index gives a value')))
                    got = self.finishIndexCall(got, b'indexGet', to_.at)
                    op = bytes(part_(opText, 0, len(opText) - 1))
                    shifts = op in (b'<<', b'>>')
                    want = None
                    if not shifts:
                        want = got.t
                    while True:
                        if g := given_.get('got'):
                            _gives_111 = g.some()
                            break
                        elif re := given_.get('said'):
                            _gives_111 = self.value_3(re, want).some()
                            break
                        while True:
                            pass
                        break
                    rhsVal = _gives_111
                    res = self.given(self.mathBinary(op, got, rhsVal, at), got.t, rhsVal.at)
                    put = self.finishIndexCall(self.chosen(b'indexPut', at, [key.copied(), res], base.copied(), []), b'indexPut', at)
                    ahead.append(DoSay(put).asAct(at))
                    if len(ahead) == 1:
                        return Done(ahead[0].copy(), put.t.kind == 17)
                    return Done(DoBlock(name=b'_', label=None, body=ahead.copy()).asAct(at), put.t.kind == 17)
            place = self.checkPlace(self.indexed(v, i, idx.index.at, to_.at), name, x, was, to_.at)
            want = None
            if opText not in (b'<<=', b'>>='):
                want = place.t
            while True:
                if g := given_.get('got'):
                    _gives_112 = g
                    break
                elif re := given_.get('said'):
                    _gives_112 = self.value_3(re, want)
                    break
                while True:
                    pass
                break
            rhsVal = _gives_112
            return self.change(place, opText, rhsVal, at).done()
        place = self.target(to_)
        t = place.t
        want = None
        if opText not in (b'<<=', b'>>='):
            want = t
        while True:
            if g := given_.get('got'):
                _gives_113 = g
                break
            elif re := given_.get('said'):
                _gives_113 = self.value_3(re, want)
                break
            while True:
                pass
            break
        rhsVal = _gives_113
        return self.change(place, opText, rhsVal, at).done()

    def aside(self, v, ahead):
        if v.throws_:
            of = v
        elif v.is_.tag == 'vLocal':
            return v
        elif v.place:
            of = v.address(v.at)
        else:
            of = self.concrete(v)
        t = of.t
        if v.throws_:
            t = self.p.errorOf(v.t)
            self.p.sound(t, v.at)
        self.count += 1
        name = filled_2(b'asked__%', num_1(self.count).said())
        x = variable(name, t, v.at, self.depth())
        x.number = self.count
        ahead.append(DoLocal(x, of).asAct(v.at))
        got = x.kLocal().asValue(x.t, v.at)
        got.place = True
        got.changes = True
        got.root = x
        return got

    def hoistVal(self, v, ahead):
        if v.t.kind >= 12 or v.known() or v.is_.tag == 'vLocal':
            return v
        self.count += 1
        name = filled_2(b'tmp__%', num_1(self.count).said())
        x = variable(name, v.t, v.at, self.depth())
        x.number = self.count
        x.read = True
        ahead.append(DoLocal(x, v).asAct(v.at))
        got = x.kLocal().asValue(x.t, v.at)
        got.place = True
        got.root = x
        return got

    def mathBinary(self, op, a, b, at):
        fnName = mathOpName(op)
        res = self.chosenOp(fnName, at, [a, b])
        return self.checkMathResult(res, fnName, op, at)

    def checkMathResult(self, res, fnName, op, at):
        self.resolved(res)
        if res.isYielding():
            raise Thrown_(Err.make(at.error_5(b'%() for % cannot yield', [fnName, op])))
        if res.throws_:
            raise Thrown_(Err.make(at.error_5(b'%() for % cannot throw', [fnName, op])))
        if res.t is nothing():
            raise Thrown_(Err.make(at.error_5(b'%() for % gives nothing', [fnName, op])))
        return res

    def change(self, place, op_, of, at):
        if bits := place.is_.get('vBits'):
            raise Thrown_(Err.make(at.error_2(b'% is some bits: it is given what it is by =', bits.name)))
        op = bytes(part_(op_, 0, len(op_) - 1))
        rhs = of.some()
        placeRead = place.copied()
        placeRead.place = False
        placeRead.changes = False
        rawRes = self.mathBinary(op, placeRead, rhs, at)
        res = self.given(rawRes, place.t, rhs.at)
        if (binOp := res.is_.get('vBinary')) is not None and binOp == op and res.t is place.t and res.of[0] is placeRead:
            return DoChange(place, res.of[1], op).asAct(at)
        if place.is_.tag == 'vLocal' or place.is_.tag == 'vGlobal':
            return DoAssign(place, res).asAct(at)
        self.count += 1
        name = filled_2(b'place__%', num_1(self.count).said())
        ptrVal = place.address(place.at)
        ptrVar = variable(name, ptrVal.t, place.at, self.depth())
        ptrVar.number = self.count
        ptrVar.read = True
        self.frame().vars_.append(ptrVar)
        readPtr = ptrVar.kLocal().asValue(ptrVar.t, place.at)
        placeRead.is_.set(Kind('vDeref', ()))
        placeRead.of.clear()
        placeRead.of.append(readPtr)
        lhsPtr = ptrVar.kLocal().asValue(ptrVar.t, place.at)
        lhs = Kind('vDeref', ()).asValue(place.t, place.at).with_(lhsPtr)
        lhs.place = True
        lhs.changes = True
        acts = []
        acts.append(DoLocal(ptrVar, ptrVal).asAct(place.at))
        acts.append(DoAssign(lhs, res).asAct(at))
        return DoBlock(name=b'_', label=None, body=acts).asAct(at)

    def step__Say(self, s, at):
        e = s.value.unwrapped()
        if e.is_.tag == 'index':
            raise Thrown_(Err.make(at.error(b'this says nothing by itself')))
        if (call := e.is_.get('call')) and call.name == b'assert':
            self.asserted(call, e.at)
            empty = []
            return DoBlock(name=b'_', label=None, body=empty).asAct(at).done()
        v = self.value_2(s.value, None, 3)
        inlinedCall = e.is_.tag == 'call' and (v.is_.tag == 'vBlock' or v.is_.tag == 'vUnit')
        if e.is_.tag == 'binary' or e.is_.tag == 'unary' or v.is_.tag != 'vCall' and v.is_.tag != 'vCallOfC' and v.is_.tag != 'vThrough' and not v.raises and not inlinedCall:
            raise Thrown_(Err.make(at.error(b'this says nothing by itself')))
        if of := v.pendingOf():
            self.p.pending.append(PendingCall(v, of))
        return Done(DoSay(v).asAct(at), v.t.kind == 17)

    def asserted(self, e, at):
        args = e.args.of
        if e.types or len(args) < 1 or len(args) > 2:
            raise Thrown_(Err.make(at.error(b'assert takes a condition, and an optional message string')))
        msg = None
        if len(args) == 2:
            if args[1].isString():
                msg = args[1].at.string()
            else:
                mv = self.p.foldConst(self.value(args[1]), True)
                if (text := mv.is_.get('vText')) is None:
                    raise Thrown_(Err.make(args[1].at.error(b"assert's message is a string")))
                msg = text
        if not self.knows_2(args[0], b'assert'):
            if (text := msg) is not None:
                raise Thrown_(Err.make(at.error_2(b'assert failed: %', text)))
            raise Thrown_(Err.make(at.error(b'assert failed')))

    def step__Otherwise(self, s, _u_114):
        e = s.value.copy()
        at = s.of.at
        v = self.value_2(e, None, 1)
        throws_ = v.throws_
        may = not throws_ and v.t.kind == 7
        ahead = []
        asked = v.some() if may else self.aside(v, ahead)
        test = asked if may else self.valueOf(asked, e.at)
        t = v.t if throws_ else test.t.there()
        told = VGot()
        made = DoOtherwise(value=test, got=told.kGot().asValue(t, v.at), told=told, cold=throws_)
        then = self.leaving(s.of, made.got, at)
        if name := s.error:
            if may:
                raise Thrown_(Err.make(name.error(b'null says nothing of why it is')))
            why = self.errorOf(asked, name)
            x = self.fresh(name, why.t)
            made.body.append(DoLocal(x, why).asAct(name))
            leaves = self.bound([x], s.body, made.body)
        else:
            leaves = self.block_(s.body, made.body)
        if not leaves and s.of.is_.tag != 'say_':
            raise Thrown_(Err.make(s.of.first.error_7([b'this else goes on, and there is no % then: it returns, ', b'throws or breaks'], s.of.nameIn())))
        if of := then:
            self.ahead.extend([_x.copy() for _x in ahead])
            made.then = of.act.copy()
            return Done(made.asAct(at), of.leaves)
        self.afterElse(s, made)
        self.ahead.extend([_x.copy() for _x in ahead])
        return made.asAct(at).done()

    def valueOf(self, x, at):
        got = self.chosen(b'value', at, [], x, [])
        self.resolved(got)
        if got.t.kind != 7 or got.throws_ or got.isYielding():
            raise Thrown_(Err.make(at.error_5(b'an else asks for a ?T, and this is a %: %', [got.t.said(), got.calleeSaid()])))
        return got

    def leaving(self, s, v, at):
        if of := s.is_.get('break_'):
            return self.give(self.left(of, at), v.some(), at)
        if s.is_.tag == 'return_':
            self.gives(at)
            return self.returns(v.some(), at)
        if s.is_.tag == 'yield_':
            return self.yields(v.some(), at)
        if s.is_.tag == 'throw_':
            return self.throws_(v.some(), at)
        return None

    def errorOf(self, x, at):
        got = self.chosen(b'error', at, [], x, [])
        self.resolved(got)
        if got.throws_ or got.isYielding() or got.t is nothing():
            raise Thrown_(Err.make(at.error_2(b'an else asks for a value, and this is %', got.calleeSaid())))
        return got.some()

    def afterElse(self, s, made):
        of = s.of
        at = of.first
        got = made.got
        if of.is_.tag == 'say_':
            return
        got.some()
        if names := of.is_.get('names_'):
            made.then = self.apart(names, of.at, got)
        if x := of.is_.get('assign_'):
            if x.op != b'=':
                made.then = self.compound(x.to, x.op, got.asGiven(), of.at).act
                return
            if (name := x.to.is_.get('name')) and (name.name == b'_' or self.isNew(name.name)):
                made.then = self.new_(x.to.at, got.t, got)
                return
            made.then = self.assign(x.to, got.asGiven(), at).act

    def step__Match(self, s, at):
        if not s.of.isSomewhere():
            raise Thrown_(Err.make(s.of.at.error(b'a match is of a name, or of what one has: name this before it')))
        of = self.value(s.of).some()
        t = of.t
        if t.kind == 6:
            t = t.to()
        if t.kind != 5:
            raise Thrown_(Err.make(s.of.at.error_2(b'a match is of a union, not of a %', of.t.said())))
        fields = self.p.fieldsOf(t)
        met = []
        arms = []
        leaves = True
        resize_vec_(met, len(fields.names), lambda: False)
        for i in range(len(s.arms)):
            arm = s.arms[i]
            if (j := fields.which(arm.kind.text)) is None:
                raise Thrown_(Err.make(arm.kind.error_5(b'a % has no %', [t.said(), arm.kind.text])))
            if met[j]:
                raise Thrown_(Err.make(arm.kind.error_2(b'% has an arm before this one', arm.kind.text)))
            met[j] = True
            test = self.fieldOf(self.value(s.of), arm.kind.text, arm.kind)
            then = []
            named_ = None
            if name := arm.name:
                x = self.fresh(name, test.t.to())
                named_ = x
                left = self.bound([x], arm.body, then)
            else:
                test = self.truth(test)
                left = self.block_(arm.body, then)
            leaves = leaves and left
            arms.append(DoIf(named=named_, test=test, then=then.copy(), other=[]))
        for j in range(len(met)):
            if not met[j]:
                raise Thrown_(Err.make(at.error_5(b'a match has an arm for each of what a % has, and none is for %', [t.said(), fields.names[j]])))
        i = len(arms) - 1
        if not s.arms[i].name:
            last = DoBlock(name=b'', label=None, body=arms[i].then.copy()).asAct(s.arms[i].first)
        else:
            arms[i].other.append(DoLoop(test=None, body=[]).asAct(at))
            last = arms[i].asAct(s.arms[i].first)
        while i != 0:
            i -= 1
            arms[i].other.append(last.copy())
            last = arms[i].asAct(s.arms[i].first)
        return Done(last, leaves)

    def fieldOf(self, of, name, at):
        of.some()
        v = of.behind(at) if of.t.kind in (6, 7) else of
        t = v.t
        if t.kind == 5:
            fields = self.p.fieldsOf(t)
            if (i := fields.which(name)) is None:
                raise Thrown_(Err.make(at.error_5(b'a % has no %', [t.said(), name])))
            if self.p.isClosed(t, at):
                raise Thrown_(Err.make(at.error_8([b'% is what a % knows of its memory: only its file uses ', b'it'], [name, t.said()])))
            to_ = fields.types[i]
            return kVariant(i).asValue(to_.maybe(), at).with_(v)
        fields = self.p.fieldsOf(t) if t.kind == 4 else Fields()
        if (i := fields.which(name)) is None:
            raise Thrown_(Err.make(at.error_5(b'% has no %', [t.article(), name])))
        to_ = fields.types[i]
        if self.p.isClosed(t, at):
            raise Thrown_(Err.make(at.error_5(b'% is what a % knows of its memory: only its file uses it', [name, t.said()])))
        got = kField(name, i).asValue(to_, at)
        if layout := self.p.layout(t):
            if layout.hasOverlap(name):
                self.needUnsafe(filled_4(b'field % of %', [name, t.said()]), at)
            if layout.hasBits(name):
                got.is_.set(kBits(name, layout.at[i], layout.wide[i]))
        got.of.append(v)
        got.place = v.place
        got.root = v.root
        got.changes = v.changes
        if to_.kind == 8 and to_.count == 0 and v.place:
            self.needUnsafe(filled_2(b'flexible array %', name), at)
            return got.items(at)
        return got

    def needUnsafe(self, what, at):
        if not self.inUnsafe():
            raise Thrown_(Err.make(at.error_2(b'% is only inside unsafe', what)))

    def inUnsafe(self):
        return self.frame().inUnsafe

    def nameFitted(self, v, name, t):
        to_ = t.there()
        if to_.kind != 10:
            return None
        asFn = to_.to().function(to_.takes(), to_.throws_)
        if fns := self.p.functions.get(name):
            for f in fns.of:
                if len(f.letters) == 0 and not f.yields and not f.foreign and not f.unsafe_ and f.throws_ == asFn.throws_ and len(f.params) == len(asFn.takes()):
                    sameParams = True
                    for i in range(len(f.params)):
                        if f.params[i] is not asFn.takes()[i]:
                            sameParams = False
                    if sameParams:
                        if f.inferred:
                            inst = self.p.instance(f, Letters(), v.at)
                            self.p.ensureResolved(inst, v.at)
                        if f.result is asFn.to():
                            of = self.p.instance(f, Letters(), None)
                            return of.kFunction().asValue(t, v.at)
        return None

    def isNamedSo(self, name, of, letters, at):
        known_ = Letters()
        for i in range(len(letters.names)):
            if t := letters.types[i]:
                known_.indexPut(letters.names[i], t)
        fits_ = None
        count = 0
        fns = orElse_4(self.p.functions.get(name), Fns())
        for f in fns.of:
            if len(f.letters) == 0 and not f.yields and not f.foreign and not f.unsafe_:
                asCopy = known_.copied()
                if f.inferred:
                    if of.kind == 10:
                        if f.throws_ == of.throws_ and len(f.params) == len(of.takes()):
                            paramsOk = True
                            for i in range(len(f.params)):
                                paramsOk = paramsOk and f.params[i].unified(of.takes()[i], asCopy)
                            if paramsOk:
                                inst = self.p.instance(f, Letters(), at)
                                self.p.ensureResolved(inst, at)
                                if f.result.unified(of.to(), asCopy):
                                    fits_ = asCopy
                                    count += 1
                    elif of.kind == 11:
                        inst = self.p.instance(f, Letters(), at)
                        self.p.ensureResolved(inst, at)
                        if f.result.function(f.params, f.throws_).unified(of, asCopy):
                            fits_ = asCopy
                            count += 1
                elif f.result.function(f.params, f.throws_).unified(of, asCopy):
                    fits_ = asCopy
                    count += 1
        if count != 1:
            return False
        if fit_ := fits_:
            for i in range(len(fit_.names)):
                letters.indexPut(fit_.names[i], fit_.types[i])
        return True

    def chose(self, got, name, at):
        if got.f.unsafe_:
            who = got.f.name if name == b'index' else name
            self.needUnsafe(filled_2(b'@unsafe %', who), at)
        self.inferred(got.f, got.values, got.letters)
        if got.materialize != 0:
            got.values[0] = self.materialized(got.values[0].of[0], got.materialize)
        given_ = []
        for i in range(len(got.values)):
            v = got.values[i]
            t = got.f.params[i].replaced(got.letters)
            given_.append(self.given(v, t, v.at))
        return Choice(f=got.f, letters=got.letters, values=given_, materialize=0, recvRank=0, convRank=0)

    def inferred(self, f, values, letters):
        for i in range(len(values)):
            if e := values[i].untyped():
                v = values[i]
                of = f.params[i].there()
                if of.kind == 10:
                    params = []
                    for t in of.takes():
                        params.append(t.replaced(letters))
                    for j in range(len(params)):
                        if params[j].isOpen() and (name := e.head.params[j].name):
                            raise Thrown_(Err.make(name.error_8([b'what is %? Nothing that is given here says it: ', b'fn(%: T)'], [name.text, name.text])))
                    if of.to().replaced(letters).isOpen():
                        result = self.lambda_(v, e, params, None, of.throws_).t.to()
                        if not result.relaxed_2(of.to(), letters):
                            raise Thrown_(Err.make(v.at.error_8([b'this function gives a %, and a % is needed, by ', b'%'], [result.said(), of.to().replaced(letters).said(), f.said()])))

    def materialized(self, on, kind_):
        self.count += 1
        name = filled_4(b'tmp__%', [num_1(self.count).said()])
        tmp = variable(name, on.t, on.at, self.depth())
        tmp.number = self.count
        tmp.read = True
        tmp.changed = True
        tmp.shared = True
        loc = tmp.kLocal().asValue(on.t, on.at)
        loc.place = True
        loc.changes = True
        loc.root = tmp
        res = Kind('vSlice', ()).asValue(on.t.to().slice_(kind_ == 3), on.at).with_(loc) if kind_ in (2, 3) else Kind('vAddress', ()).asValue(on.t.pointer(True), on.at).with_(loc)
        label = newLabel(True, None)
        label.last = True
        brk = DoBreak(label=label, value=res)
        label.gives.append(brk)
        body = []
        body.append(DoLocal(tmp, on).asAct(on.at))
        body.append(brk.asAct(on.at))
        return VBlock(name=b'block', label=label, body=body).kBlock().asValue(res.t, on.at)

    def zeroValue(self, t, at):
        if t.kind == 17:
            raise Thrown_(Err.make(at.error(b'nothing is a Never')))
        self.p.sound_2(t, at, False)
        self.p.zeroed(t, at, filled_4(b'%() is given no value', [t.said()]))
        if t is nothing():
            return Kind('vUnit', ()).asValue(t, at)
        if t.kind in (0, 2):
            return Num(False, 0).constant(t, at)
        if t.kind == 7:
            return self.given(Kind('vNull', ()).asValue(basic(12), at), t, at)
        return VWhole().kWhole().asValue(t, at)

    def inlineDirectConstruct(self, f, body, one_, made, expr, at):
        if self.p.inlineDepth >= 64:
            raise Thrown_(Err.make(at.error_2(b'compile-time inline of % is too deep', f.name)))
        self.p.inlineDepth += 1
        try:
            sub = Checker(p=self.p, of=self.of, letters=one_.letters, count=self.count)
            frame = frameOf(f.name, made, False)
            frame.named = True
            frame.inUnsafe = f.unsafe_
            sub.frames.append(frame)
            sub.enter()
            for i in range(1, len(f.names)):
                if tok := f.names[i]:
                    val = one_.values[i]
                    if val.place:
                        val = val.copied()
                        val.place = False
                        val.changes = False
                    v_ = variable(tok.text, val.t, tok, sub.depth())
                    v_.param = True
                    v_.fixed = True
                    v_.subst = val
                    sub.scopes[0].of.append(v_)
            try:
                got = sub.value_3(expr, made)
            except Thrown_ as _err_115:
                e = _err_115.why.copy()
                raise Thrown_(f.blamedInline(at, e))
            try:
                res = sub.given(got, made, got.at)
            except Thrown_ as _err_116:
                e = _err_116.why.copy()
                raise Thrown_(f.blamedInline(at, e))
            self.count = sub.count
            self.ahead.extend([_x.copy() for _x in sub.ahead])
            self.coversCalled(body.steps[0])
            out = res.copied()
            out.at = at
            return out
        finally:
            self.p.inlineDepth -= 1

    def comparison(self, op, a, b, at):
        if op in (b'==', b'!='):
            res = self.chosenOp(b'same', at, [a, b])
            self.resolved(res)
            if res.isYielding():
                raise Thrown_(Err.make(at.error_2(b'a same() of % cannot yield', op)))
            if res.throws_:
                raise Thrown_(Err.make(at.error_2(b'a same() of % cannot throw', op)))
            if res.t is not boolean():
                raise Thrown_(Err.make(at.error_5(b'same() for % gives a %, and a bool is needed', [op, res.t.said()])))
            if op == b'==':
                return res
            if n := res.known():
                return num(n.isZero()).constant(boolean(), at)
            return Kind('vNot', ()).asValue(boolean(), at).with_(res)
        res = self.chosenOp(b'compare', at, [a, b])
        self.resolved(res)
        if res.isYielding():
            raise Thrown_(Err.make(at.error_2(b'a compare() of % cannot yield', op)))
        if res.throws_:
            raise Thrown_(Err.make(at.error_2(b'a compare() of % cannot throw', op)))
        if res.t is not int_(2):
            raise Thrown_(Err.make(at.error_5(b'compare() for % gives a %, and an i32 is needed', [op, res.t.said()])))
        if x := res.known():
            return num(isRight(op, x, Num(False, 0))).constant(boolean(), at)
        return kCompare(op).asValue(boolean(), at).with_(res).with_(Num(False, 0).constant(int_(2), at))

    def valued_Unary(self, e, at, want):
        if e.op == b'*':
            return self.value(e.of).some().behind(at)
        if e.op == b'&':
            of = e.of.unwrapped()
            if field := of.is_.get('field'):
                return self.variantOrAddress(field, of.at, at)
            if whole := of.is_.get('whole'):
                return self.newWhole(whole, at)
            if make := of.is_.get('make'):
                return self.newMake(make, at)
            if (cal := of.is_.get('call')) and self.isTypeCall(cal, of.at):
                return self.newCall(cal, at)
            if of.is_.tag == 'listed' or of.is_.tag == 'several':
                inner = None
                if w := want:
                    base = w.there()
                    if base.kind == 6:
                        inner = base.to()
                v = self.value_3(e.of, inner).some()
                while True:
                    if (t := inner) and v.t.kind == 13 and t.kind == 8:
                        _gives_117 = self.given(v, t, at)
                        break
                    _gives_117 = self.concrete(v)
                    break
                v = _gives_117
                self.p.sound_2(v.t, at, False)
                return VNew().kNew().asValue(v.t.pointer(True), at).with_(v)
            return self.value(e.of).some().address(at)
        if e.op == b'not':
            v = self.truth(self.value(e.of))
            if n := v.known():
                return num(n.isZero()).constant(boolean(), at)
            return Kind('vNot', ()).asValue(boolean(), at).with_(v)
        return self.mathUnary(e.op, self.value(e.of).some(), at)

    def variantOrAddress(self, field, fieldAt, at):
        of = self.value(field.of).some()
        if of.t.kind == 5 or of.t.kind == 6 and of.t.to().kind == 5:
            raise Thrown_(Err.make(at.error(b'no pointer is to a variant of a union: read it by value')))
        return self.fieldOf(of, field.name, fieldAt).some().address(at)

    def newWhole(self, e, at):
        t = self.p.typeOf_7(e.of, self.letters)
        if t.kind == 17:
            raise Thrown_(Err.make(at.error(b'nothing is a Never')))
        self.p.sound_2(t, at, False)
        of = VNew()
        parts = []
        self.partsOf(e.parts, t, at, of.which, parts)
        made = of.kNew().asValue(t.pointer(True), at)
        made.of.extend(parts)
        return made

    def partsOf(self, parts, t, at, which, values):
        if not t.isRecord() and t.kind != 8:
            raise Thrown_(Err.make(at.error_2(b'a % has no parts', t.said())))
        if self.p.isClosed(t, at):
            raise Thrown_(Err.make(at.error_2(b'a % is what its file makes: nobody else knows of its memory', t.said())))
        fields = self.p.fieldsOf(t) if t.isRecord() else Fields()
        if t.kind == 5:
            if len(parts.of) > 1:
                raise Thrown_(Err.make(parts.of[1].first.error_2(b'a union % has one variant at a time', t.said())))
            part = parts.of[0]
            if part.index:
                raise Thrown_(Err.make(part.first.error_2(b'a % has no index', t.said())))
            if (i := fields.which(part.name)) is None:
                raise Thrown_(Err.make(part.first.error_5(b'a % has no %', [t.said(), part.name])))
            to_ = fields.types[i]
            which.append(Which(part.name, i))
            v = self.value_3(part.value, to_)
            values.append(self.given(v, to_, part.value.at))
            return
        for i in range(len(parts.of)):
            part = parts.of[i]
            one_ = Which(part.name, 0)
            if index := None if part.index is None else part.index.copy():
                n = self.partAt(t, index, part.first)
                one_.index = n
                to_ = t.to()
            else:
                if (j := fields.which(part.name)) is None:
                    raise Thrown_(Err.make(part.first.error_5(b'a % has no %', [t.said(), part.name])))
                one_.index = j
                to_ = fields.types[j]
            for x in which:
                if x.name == one_.name and x.index == one_.index:
                    raise Thrown_(Err.make(part.first.error_2(b'% is said twice', one_.said())))
            which.append(one_.copy())
            v = self.value_3(part.value, to_)
            values.append(self.given(v, to_, part.value.at))
        for i in range(len(fields.names) if t.kind == 4 else t.count):
            one_ = Which(fields.names[i], i) if t.kind == 4 else Which(b'', i)
            _out_118 = False
            while True:
                for x in which:
                    if x.name == one_.name and x.index == one_.index:
                        _out_118 = True
                        break
                if _out_118:
                    break
                of = fields.types[i] if t.kind == 4 else t.to()
                self.p.zeroed(of, at, filled_2(b'% is not said', one_.copy().said()))
                break

    def partAt(self, t, index, at):
        i = self.p.foldConst(self.asIndex(self.value(index), index.at), True)
        if t.kind != 8:
            raise Thrown_(Err.make(at.error_2(b'a % has no index', t.said())))
        if (n := i.known()) and n.size < t.count:
            return n.size & 4294967295
        raise Thrown_(Err.make(at.error_2(b'which of the % is this? A number the compiler knows says', num_1(t.count).said())))

    def newMake(self, e, at):
        v = self.valued_Make(e, at, None)
        if x := v.is_.get('vConstruct'):
            got = x.kNewConstruct().asValue(v.t.pointer(True), at)
            got.of.extend(v.of)
            got.throws_ = v.throws_
            return got
        if v.is_.tag == 'vWhole' or v.t is nothing():
            return VNew().kNew().asValue(v.t.pointer(True), at)
        return VNew().kNew().asValue(v.t.pointer(True), at).with_(v)

    def valued_Make(self, e, at, _u_119):
        return self.makeOfType(self.p.typeOf_7(e.of, self.letters), e.args, at)

    def makeOfType(self, t, args, at):
        tName = t.name if t.isRecord() else t.said()
        return self.madeOf(tName, t, args, at)

    def madeOf(self, name, said_, args, at):
        recName = None
        plain_ = nothing()
        if t := said_:
            if t.isRecord():
                recName = t.name
            plain_ = t
            target = t
        else:
            record = self.p.record(name)
            kind_ = 5 if record.isUnion else 4
            recName = name
            plain_ = compound(kind_, name, [])
            if len(record.types) == 0:
                target = plain_
            else:
                target = None
        if t := target:
            if t.kind == 17 and len(args.of) == 0:
                raise Thrown_(Err.make(at.error(b'nothing is a Never')))
            if t.kind == 17:
                raise Thrown_(Err.make(at.error_2(b'no % is made so', t.said())))
            if t.kind == 12:
                if args.of:
                    raise Thrown_(Err.make(at.error(b'Null() takes nothing')))
                return Kind('vNull', ()).asValue(basic(12), at)
            self.p.sound(t, at)
        fns = self.p.constructOverloads(target, recName, at)
        if len(fns.of) == 0:
            raise Thrown_(Err.make(at.error_5(b'%(...) is of a construct(x: *mut %, ...), and there is none', [name, name])))
        onlyAuto = len(args.of) == 1 and target is not None
        if onlyAuto:
            for f in fns.of:
                if f.maker == 0:
                    onlyAuto = False
        argWant = target if onlyAuto else None
        vals = []
        for i in range(len(args.of)):
            vals.append(self.value_3(args.of[i], argWant).some())
        if onlyAuto and (t := target) and not t.isRecord():
            v = self.given(vals[0], t, args.of[0].at)
            if t is nothing() and v.is_.tag == 'vUnit':
                return v
            return Kind('vAs', ()).asValue(t, at).with_(v)
        return self.madeOfValues(name, target, plain_, fns, vals, at)

    def isTypeCall(self, e, at):
        if e.on:
            return False
        name = e.name
        if name.startswith(b'c.'):
            if got := self.p.names.find(name, 0, 4, at):
                return self.isTypeCtorOfC(name, got, len(e.args.of), at)
            return True
        if self.find(name) or name in self.p.globals_:
            return False
        if name in G.PLAIN:
            return True
        p = self.p
        return name in p.records or name in p.aliases or self.letters.indexGet(name) is not None

    def isTypeCtorOfC(self, name, got, argc, at):
        if argc != 0:
            return False
        if self.p.names.find(name, 4, 7, at) is None:
            return False
        if got.group == 0:
            return len(got.of.copy().must(b'params').mustArr()) > 0
        if got.group == 3:
            return got.of.copy().typeOfC().kind != 10
        return True

    def newCall(self, e, at):
        made = self.valued_Call(e, at, None)
        t = made.t
        if x := made.is_.get('vConstruct'):
            got = x.kNewConstruct().asValue(t.pointer(True), at)
            got.of.extend(made.of)
            got.throws_ = made.throws_
            return got
        if made.is_.tag == 'vMake':
            fields = self.p.fieldsOf(t)
            of = VNew()
            for i in range(len(fields.names)):
                of.which.append(Which(fields.names[i], i))
            got = of.kNew().asValue(t.pointer(True), at)
            got.of.extend(made.of)
            return got
        if made.is_.tag == 'vWhole' or t is nothing():
            return VNew().kNew().asValue(t.pointer(True), at)
        return VNew().kNew().asValue(t.pointer(True), at).with_(made)

    def valued_Call(self, e, at, _u_120):
        name = e.name
        p = self.p
        on = None
        if of := None if e.on is None else e.on.copy():
            v = self.value(of).some()
            on = v
            t = v.t.to() if v.t.kind in (6, 7) else v.t
            if t.kind == 4 and not p.isClosed(t, at) and p.fieldsOf(t).indexGet(name):
                return self.through(self.fieldOf(v, name, at), e, at)
        elif name.startswith(b'c.'):
            return self.callIn(e, at)
        else:
            if self.find(name):
                return self.through(self.nameOf(name, at), e, at)
            if self.letters.indexGet(name):
                return self.makeOfType(self.saidIn(e, at), e.args, at)
            if name in p.globals_:
                return self.through(self.nameOf(name, at), e, at)
            if isOfLanguage(name):
                return self.ofLanguage(e, at)
            if t := G.PLAIN.get(name):
                if e.types:
                    raise Thrown_(Err.make(at.error_2(b'no % is made so', t.said())))
                return self.madeOf(name, t, e.args, at)
            if name in p.records or name in p.aliases or self.letters.indexGet(name):
                if (record := p.records.get(name)) and record.types and len(e.types) == 0:
                    return self.madeOf(name, None, e.args, at)
                return self.makeOfType(self.saidIn(e, at), e.args, at)
        if name not in p.functions:
            raise Thrown_(Err.make(at.error_2(b'no function is named %', name)))
        types = []
        for i in range(len(e.types)):
            types.append(p.typeOf_7(e.types[i], self.letters))
        args = []
        for i in range(len(e.args.of)):
            args.append(self.value(e.args.of[i]).some())
        return self.chosenFrom(name, at, orElse_4(self.p.functions.get(name), Fns()), args, on, types, not self.inTail)

    def through(self, v, e, at):
        if v.t.kind == 7:
            raise Thrown_(Err.make(at.error_5(b'% may be none: if f = %, or an else', [e.name, e.name])))
        if v.t.kind != 10:
            raise Thrown_(Err.make(at.error_2(b'% is not called', v.t.article())))
        if v.t.isFnOfC():
            self.needUnsafe(b'calling a c.fn', at)
        if v.t.count != 0:
            raise Thrown_(Err.make(at.error_7([b"% takes any arguments: only a function of C's by its name is ", b'called so'], e.name)))
        takes_ = v.t.takes()
        count = len(e.args.of)
        if len(takes_) != count:
            raise Thrown_(Err.make(at.error_5(b'% takes %, not %', [e.name, num_1(len(takes_)).said(), num_1(count).said()])))
        made = kThrough(e.name).asValue(v.t.to(), at).with_(v)
        for i in range(count):
            arg = e.args.of[i]
            made.of.append(self.given(self.value(arg), takes_[i], arg.at))
        made.throws_ = v.t.throws_
        return made

    def callIn(self, e, at):
        name = e.name
        if e.types:
            raise Thrown_(Err.make(at.error(b"what is C's is of no types")))
        if (got := self.p.names.find(name, 0, 4, at)) and not self.isTypeCtorOfC(name, got, len(e.args.of), at):
            v = self.ofC(name, at)
            if v.is_.tag != 'vOfC':
                return self.through(v, e, at)
            args = []
            for i in range(len(e.args.of)):
                args.append(self.value(e.args.of[i]).some())
            return self.callOfC(name, args, at)
        return self.makeOfType(self.saidIn(e, at), e.args, at)

    def ofC(self, name, at):
        names = self.p.names
        got = names.value(name, at)
        short_ = bytes(rest_(name, 2))
        what = got.of.copy()
        if got.group == 0:
            what.copy().isCallable(name, at)
            self.needUnsafe(name, at)
            takes_ = what.copy().takesOfC()
            t = what.copy().must(b'result').typeOfC().functionOfC(takes_.of, what.copy().has(b'variadic'))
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
            of = filled_2(b'c.%', val.mustStr())
            if how == b'is':
                return self.ofC(of, at)
            v = self.callOfC(of, [], at)
            if how == b'call':
                return v
            return v.as_(v.t.to()).behind(at)
        pair = what.mustArr()
        t = pair[0].copy().typeOfC()
        value = pair[1].copy()
        if t.kind == 1:
            raise Thrown_(Err.make(at.error_5(b'% is a %, and there are none in the language', [name, t.said()])))
        if t is boolean():
            bval = orElse(value.get('flag'), orElse(value.get('num'), b'') == b'1')
            return num(bval).constant(t, at)
        if t.kind == 0:
            return t.wrapped(value.numeral()).constant(t, at)
        if (s := value.get('str')) is not None:
            return kText(s).asValue(self.p.strOf(at), at)
        n = value.numeral()
        if n.size != 0:
            self.needUnsafe(name, at)
        return Kind('vCast', ()).asValue(t, at).with_(n.constant(int_(6), at))

    def callOfC(self, name, args, at):
        what = self.p.names.called(name, at).of
        what.copy().isCallable(name, at)
        self.needUnsafe(name, at)
        params = what.copy().takesOfC()
        count = len(params.of)
        any_ = what.copy().has(b'variadic')
        if len(args) != count and (not any_ or len(args) < count):
            raise Thrown_(Err.make(at.error_5(b'% takes %%, not %', [name, b'at least ' if any_ else b'', num_1(count).said(), num_1(len(args)).said()])))
        given_ = []
        for i in range(len(args)):
            v = args[i]
            if i < count:
                given_.append(self.given(v, params.of[i], v.at))
            else:
                given_.append(self.anything(name, v))
        t = basic(17) if what.copy().has(b'never') else what.copy().must(b'result').typeOfC()
        self.p.sound(t, at)
        symbol = what.copy().symbolOf(bytes(rest_(name, 2)))
        made = kCallOfC(symbol, what).asValue(t, at)
        made.of.extend(given_)
        return made

    def anything(self, name, v):
        v.some()
        t = v.t.there()
        if t.kind == 12:
            return self.given(v, int_(4).pointer(False).maybe(), v.at)
        if t.kind == 6:
            return Kind('vCast', ()).asValue(int_(4).pointer(False).maybe(), v.at).with_(v)
        if t.kind not in (0, 2, 1) and not t.isFnOfC():
            raise Thrown_(Err.make(v.at.error_5(b'% is given numbers and pointers, not %', [name, t.article()])))
        return v

    def saidIn(self, e, at):
        args = []
        args.extend([_x.copy() for _x in e.types])
        shape = Named(name=e.name, args=args).asShape(at)
        return self.p.typeOf_7(shape, self.letters)

    def nameOf(self, name, at):
        if name.startswith(b'c.'):
            return self.ofC(name, at)
        if name.startswith(b'sk.'):
            return num(isRaised(rest_(name, 3))).constant(boolean(), at)
        if x := self.find(name):
            x.read = True
            if sub := x.subst:
                return sub
            if g := x.global_:
                t = self.p.knownGlobal_2(g, at)
                if (value := g.value) and g.fixed and (n := value.known()):
                    return n.constant(t, at)
                v = g.kGlobal().asValue(t, at)
                v.place = True
                v.changes = False
                return v
            for i in range(1, len(self.frames)):
                if x.depth <= self.frames[i].depth:
                    self.frames[i].closes = True
            v = x.kLocal().asValue(x.t, at)
            v.place = True
            v.changes = not x.fixed
            v.root = x
            return v
        if g := self.p.globals_.get(name):
            t = self.p.knownGlobal_2(g, at)
            if (value := g.value) and g.fixed and (n := value.known()):
                return n.constant(t, at)
            v = g.kGlobal().asValue(t, at)
            v.place = True
            v.changes = not g.fixed
            return v
        if name in self.p.functions:
            return Kind('vUnit', ()).asValue(named(14, name), at)
        raise Thrown_(Err.make(at.error_2(b'nothing is named %', name)))

    def ofLanguage(self, e, at):
        if e.name == b'wrap':
            return self.wrapOf(e, at)
        if e.name == b'cast':
            return self.pointed(e, at)
        if e.name == b'embed':
            return self.embedded(e, at)
        if e.name == b'assert':
            raise Thrown_(Err.make(at.error(b'assert is a statement, not a value')))
        return self.compilesOf(e, at)

    def wrapOf(self, e, at):
        t = self.typeIn(e)
        if t.kind != 0 or len(e.args.of) != 1:
            raise Thrown_(Err.make(at.error(b'wrap<T>(x) is the bits of a number that a T has')))
        v = self.value(e.args.of[0]).some()
        if not v.t.isNumeric():
            raise Thrown_(Err.make(at.error_2(b'this is of numbers, not of %', v.t.article())))
        if n := v.known():
            return t.wrapped(n).constant(t, at)
        return Kind('vWrap', ()).asValue(t, at).with_(v)

    def typeIn(self, e):
        if len(e.types) != 1:
            return nothing()
        return self.p.typeOf_7(e.types[0], self.letters)

    def pointed(self, e, at):
        self.needUnsafe(b'cast', at)
        t = self.typeIn(e)
        size = int_(6)
        if not t.isAddress() and t is not size or len(e.args.of) != 1:
            raise Thrown_(Err.make(at.error_9([b'cast<*T>(p) is of a pointer, and cast<usize>(p) is where it ', b'is to'])))
        v = self.value(e.args.of[0]).some()
        if not v.t.isAddress() and (v.t is not size or t is size):
            raise Thrown_(Err.make(v.at.error_5(b'no % is made of % so', [t.said(), v.t.article()])))
        if v.t.kind == 7 and t.kind != 7 and t is not size:
            raise Thrown_(Err.make(v.at.error_2(b'this is a %, which may be none: if x = ..., or an else', v.t.said())))
        self.p.sound(t, at)
        return Kind('vCast', ()).asValue(t, at).with_(v)

    def embedded(self, e, at):
        args = e.args.of
        if len(args) != 1 or e.types or not args[0].isString():
            raise Thrown_(Err.make(at.error(b"embed takes a file's name, a string")))
        name = args[0].at.string()
        if 0 in name:
            raise Thrown_(Err.make(args[0].at.error(b'a file name has no 0 byte')))
        dir_ = pathDir(at.path)
        rawPath = name if dir_ == b'.' else pathJoin(dir_, name)
        bytesT = self.p.spanOf(int_(4), False, at)
        if (data := self.p.assets.get(pathClean(rawPath))) is not None:
            return kEmbed(data).asValue(bytesT, at)
        try:
            of = readFile(rawPath)
        except Thrown_:
            raise Thrown_(Err.make(args[0].at.error_2(b'there is no file %', name)))
        return kEmbed(bytes(of)).asValue(bytesT, at)

    def compilesOf(self, e, at):
        if e.types or len(e.args.of) != 1:
            raise Thrown_(Err.make(at.error(b'compiles takes one expression')))
        arg = e.args.of[0]
        _t_123 = arg
        def _fn_121(_u_122, ex):
            if (of := ex) and (name := of.is_.get('name')) and (x := self.find(name.name)):
                x.read = True
            return 0
        _t_123.walk(_fn_121)
        snaps = []
        for sc in self.scopes:
            for v in sc.of:
                snaps.append(VarSnap(v, v.changed, v.shared))
        p = self.p
        pr = p.beginProbe()
        try:
            sub = self.sandbox()
            _out_125 = False
            while True:
                try:
                    v = sub.value(arg)
                except Thrown_:
                    _gives_124 = False
                    break
                if v.t.kind not in (3, 17):
                    try:
                        cv = sub.concrete(v)
                    except Thrown_:
                        _gives_124 = False
                        break
                    try:
                        p.foldValue(cv, False, False)
                    except Thrown_:
                        _gives_124 = False
                        break
                elif v.t.kind == 3:
                    try:
                        p.foldValue(v, False, False)
                    except Thrown_:
                        _gives_124 = False
                        break
                idx = pr.allLen
                while idx < len(p.all_):
                    inst = p.all_[idx]
                    if inst.state == 0:
                        try:
                            p.ensure(inst)
                        except Thrown_:
                            _gives_124 = False
                            _out_125 = True
                            break
                    idx += 1
                if _out_125:
                    break
                _gives_124 = True
                break
            ok = _gives_124
            return num(ok).constant(boolean(), at)
        finally:
            p.endProbe(pr)
            for sn in snaps:
                sn.v.changed = sn.changed
                sn.v.shared = sn.shared

    def sandbox(self):
        sub = Checker(p=self.p, of=self.of, letters=self.letters, count=self.count)
        for sc in self.scopes:
            sc2 = Scope()
            sc2.of.extend(sc.of)
            sub.scopes.append(sc2)
        for lb in self.labels:
            cl = newLabel(lb.label.used, lb.label.want)
            cl.last = lb.label.last
            cl.passed = lb.label.passed
            sub.labels.append(Labelled(lb.name, cl))
        for f in self.frames:
            cf = Frame(name=f.name, result=f.result, throws_=f.throws_, autoThrows=f.autoThrows, threw=f.threw, deferred=f.deferred, inUnsafe=f.inUnsafe, gather=f.gather, constBlock=f.constBlock, depth=f.depth, named=f.named)
            sub.frames.append(cf)
        return sub

    def mathUnary(self, op, v, at):
        fnName = b'neg' if op == b'-' else b'bitNot'
        res = self.chosenOp(fnName, at, [v])
        return self.checkMathResult(res, fnName, op, at)

    def valued_Within(self, e, _u_126, want):
        return self.valued_Expr(e.of, e.of.at, want)

    def valued_Several(self, e, at, want):
        types = []
        items = []
        if t := want:
            u = t.there()
            if u.kind == 9 and len(u.of) == len(e.items):
                of = u
            else:
                of = None
        else:
            of = None
        for i in range(len(e.items)):
            if u := of:
                itemWant = u.of[i]
            else:
                itemWant = None
            v = self.value_3(e.items[i], itemWant).some()
            if wt := itemWant:
                v = self.given(v, wt, v.at)
            else:
                v = self.concrete(v)
            items.append(v)
            types.append(v.t)
        made = Kind('vTuple', ()).asValue(compound(9, b'', types), at)
        made.of.extend(items)
        return made

    def valued_Listed(self, e, at, want):
        item = None
        if (t := want) and t.kind == 8:
            item = t.to()
        made = Kind('vList', ()).asValue(basic(13), at)
        for i in range(len(e.items)):
            made.of.append(self.value_3(e.items[i], item))
        return made

    def valued_Gather(self, e, at, _u_127):
        frame = frameOf(b'what a for gives', nothing(), False)
        frame.depth = self.depth()
        frame.gather = True
        frame.inUnsafe = self.inUnsafe()
        self.frames.append(frame)
        steps = []
        body = Body()
        body.steps.append(e.heads[0].copy())
        self.block_(body, steps)
        pop_(self.frames)
        set_(frame.body, steps.copy())
        item = nothing()
        if puts := frame.puts:
            item = puts.value.t
        return frame.kLambda().asValue(item.iterOf(frame.throws_), at)

    def valued_Field(self, e, at, _u_128):
        return self.fieldOf(self.value(e.of), e.name, at)

    def valued_Index(self, e, at, _u_129):
        v = self.value(e.of).some()
        index = self.value(e.index).some()
        return self.indexed(v, index, e.index.at, at)

    def valued_Lambda(self, e, at, _u_130):
        frame = Frame(tree=e)
        return frame.kLambda().asValue(basic(15), at)

    def valued_SizeOf(self, e, at, _u_131):
        t = self.p.typeOf_7(e.of, self.letters)
        self.p.sound_2(t, at, True)
        if self.p.isOpaque(t) or t.kind == 17:
            raise Thrown_(Err.make(at.error_2(b'nobody says how large a % is', t.said())))
        if t is nothing() or t.kind == 12:
            return Num(False, 0).constant(int_(6), at)
        if t.kind == 0:
            return num_1(t.count // 8).constant(int_(6), at)
        return t.kSize().asValue(int_(6), at)

    def valued_Whole(self, e, at, _u_132):
        t = self.p.typeOf_7(e.of, self.letters)
        of = VWhole()
        parts = []
        self.partsOf(e.parts, t, at, of.which, parts)
        made = of.kWhole().asValue(t, at)
        made.of.extend(parts)
        return made

    def valued_Name(self, e, at, _u_133):
        return self.nameOf(e.name, at)

    def valued_Literal(self, _u_134, at, _u_135):
        if at.kind == 12:
            return num_1(at.binds).constant(int_(6), at)
        if at.text == b'null':
            return Kind('vNull', ()).asValue(basic(12), at)
        return num(at.text == b'true').constant(boolean(), at)

    def valued_Giving(self, e, _u_136, want):
        at = e.word
        if e.name == b'_':
            raise Thrown_(Err.make(at.error_9([b'a block that gives a value is left by a break: it is of no ', b'name, or of one'])))
        want_ = want
        if of := None if e.of is None else e.of.copy():
            t_ = self.p.typeOf_7(of, self.letters)
            self.p.sound(t_, at)
            want_ = t_
        label = newLabel(False, want_)
        body = []
        leaves = self.labelled(e.name, e.body, at, label, body)
        if len(label.gives) == 0:
            raise Thrown_(Err.make(at.error(b"no break gives this block's value")))
        if not leaves:
            raise Thrown_(Err.make(at.error_2(b'this block has a way with no value: each ends with a break, or %', b'leaves')))
        if of := want_:
            t = of
        else:
            t = at.agreed(label)
        for x in label.gives:
            if v := x.value:
                x.value = self.given(v, t, v.at)
        name = e.name if e.name else b'block'
        made = VBlock(name=name, label=label, body=body.copy())
        return made.kBlock().asValue(t, at)


class Scope(Struct_):
    _f = {'of': list}
    _vals = {'of': 0}


class Labelled(Struct_):
    _f = {'name': b'', 'label': None}


class Frame(Struct_):
    _f = {
        'name': b'',
        'result': None,
        'throws_': False,
        'autoThrows': False,
        'threw': False,
        'deferred': False,
        'inUnsafe': False,
        'gather': False,
        'constBlock': False,
        'depth': 0,
        'closes': False,
        'escapes': False,
        'named': False,
        'vars_': list,
        'body': list,
        'leaves': False,
        'puts': None,
        'bare': None,
        'returns': list,
        'yields': list,
        'tails': list,
        'tree': None
    }
    _vals = {'vars_': 0, 'body': 0, 'returns': 0, 'yields': 0, 'tails': 0}

    def kLambda(self):
        return Kind('vLambda', self)


class Tails(Struct_):
    _f = {'at': None, 'value': None}


class VOfC(Struct_):
    _f = {'name': b'', 'of': JsonValue}
    _vals = {'of': 0}


class VLater(Struct_):
    _f = {'call': None, 'of': None}


class Which(Struct_):
    _f = {'name': b'', 'index': 0}

    def said(self):
        if self.copy().isNamed():
            return self.name
        return filled_2(b'[%]', num_1(self.index).said())

    def isNamed(self):
        return len(self.name) != 0


class VBits(Struct_):
    _f = {'name': b'', 'at': 0, 'wide': 0}


class VWhole(Struct_):
    _f = {'which': list}
    _vals = {'which': 0}

    def kWhole(self):
        return Kind('vWhole', self)


class VNew(Struct_):
    _f = {'which': list}
    _vals = {'which': 0}

    def kNew(self):
        return Kind('vNew', self)


class VBlock(Struct_):
    _f = {'name': b'', 'label': None, 'body': list}
    _vals = {'body': 0}

    def kBlock(self):
        return Kind('vBlock', self)

    def lastOf(self):
        if self.label.last and len(self.body) > 0 and (left := self.body[len(self.body) - 1].is_.get('doBreak')):
            return left.value
        return None

    def allButLast(self):
        return part_(self.body, 0, len(self.body) - 1)


class Fns(Struct_):
    _f = {
        'of': list,
        'indexedCount': 0,
        'exact1': dict,
        'exact2': dict,
        'collided1': set,
        'collided2': set,
        'other1': list,
        'other2': list,
        'otherArity': list
    }
    _vals = {'of': 0, 'other1': 0, 'other2': 0, 'otherArity': 0}

    def syncFnsIndex(self):
        if len(self.of) < self.indexedCount:
            self.exact1.clear()
            self.exact2.clear()
            self.collided1.clear()
            self.collided2.clear()
            self.other1.clear()
            self.other2.clear()
            self.otherArity.clear()
            self.indexedCount = 0
        while self.indexedCount < len(self.of):
            f = self.of[self.indexedCount]
            n = len(f.params)
            if n == 1:
                if not f.letters and f.params[0].isStrictParamType():
                    key = f.params[0].id_
                    if key in self.collided1:
                        self.other1.append(f)
                    elif prev := self.exact1.get(key):
                        remove_(self.exact1, key)
                        self.collided1.add(key)
                        self.other1.append(prev)
                        self.other1.append(f)
                    else:
                        self.exact1[key] = f
                else:
                    self.other1.append(f)
            elif n == 2:
                if not f.letters and f.params[0].isStrictParamType() and f.params[1].isStrictParamType():
                    key = (f.params[0].id_ << 32 & 18446744073709551615) | f.params[1].id_
                    if key in self.collided2:
                        self.other2.append(f)
                    elif prev := self.exact2.get(key):
                        remove_(self.exact2, key)
                        self.collided2.add(key)
                        self.other2.append(prev)
                        self.other2.append(f)
                    else:
                        self.exact2[key] = f
                else:
                    self.other2.append(f)
            else:
                self.otherArity.append(f)
            self.indexedCount += 1


class ErrorVariant(Struct_):
    _f = {
        'name': b'',
        'at': None,
        'srcT': None,
        'fieldT': None,
        'boxed': False
    }


class Fields(Struct_):
    _f = {'names': list, 'types': list}
    _vals = {'names': 0, 'types': 0}

    def indexGet(self, name):
        if (i := self.which(name)) is None:
            return None
        return self.types[i]

    def which(self, name):
        for i in range(len(self.names)):
            if self.names[i] == name:
                return i
        return None


class PendingCall(Struct_):
    _f = {'value': None, 'target': None}


class PendingThrow(Struct_):
    _f = {
        'value': None,
        'target': None,
        'frame': None,
        'taken': False,
        'deferred': False
    }

    def unsaid(self):
        return self.value.at.error_5(b'% throws, and % does not say so: an else takes the error', [self.value.callee(), self.frame.name])


class Probe(Struct_):
    _f = {
        'prev': None,
        'allLen': 0,
        'count': 0,
        'waiting': list,
        'pending': list,
        'pendingThrows': list,
        'within': list,
        'instFns': list,
        'ensured': list,
        'globalKeys': list,
        'closureKeys': list,
        'fieldedKeys': list,
        'zeroKeys': list,
        'knownKeys': list,
        'behindKeys': list,
        'poolGlobals': list
    }
    _vals = {'waiting': 0, 'pending': 0, 'pendingThrows': 0, 'within': 0, 'instFns': 0, 'ensured': 0, 'globalKeys': 0, 'closureKeys': 0, 'fieldedKeys': 0, 'zeroKeys': 0, 'knownKeys': 0, 'behindKeys': 0, 'poolGlobals': 0}


class LitPools(Struct_):
    _f = {'ints': list, 'intMap': dict, 'strs': list, 'strMap': dict}
    _vals = {'ints': 0, 'strs': 0}

    def desugarBody(self, b):
        out = Body(chains=b.chains)
        for st in b.steps:
            out.steps.append(self.desugarStep(st))
        return out

    def desugarStep(self, s):
        at = s.at
        first = s.first
        if x := s.is_.get('if_'):
            otherBody = None
            if ob := x.otherwise:
                otherBody = Else(ob.word, self.desugarBody(ob.body))
            return If(word=x.word, name=x.name, test=self.desugarExpr(x.test.copy()), body=self.desugarBody(x.body), otherwise=otherBody).asStep(at, first)
        elif x := s.is_.get('for_'):
            names = []
            names.extend(x.names)
            return For(names=names, of=self.desugarExpr(x.of.copy()), body=self.desugarBody(x.body)).asStep(at, first)
        elif x := s.is_.get('loop_'):
            test = None
            if te := None if x.test is None else x.test.copy():
                test = self.desugarExpr(te)
            return Loop(test=test, body=self.desugarBody(x.body)).asStep(at, first)
        elif x := s.is_.get('stepping'):
            steps = []
            for st in x.steps:
                steps.append(self.desugarStep(st))
            return Stepping(steps=steps, body=self.desugarBody(x.body)).asStep(at, first)
        elif x := s.is_.get('block_'):
            return Block(x.name, self.desugarBody(x.body)).asStep(at, first)
        elif x := s.is_.get('defer_'):
            return Deferred(self.desugarBody(x.body)).asStep(at, first)
        elif x := s.is_.get('unsafe_'):
            return Unsafe(self.desugarBody(x.body)).asStep(at, first)
        elif x := s.is_.get('break_'):
            val = None
            if ve := None if x.value is None else x.value.copy():
                val = self.desugarExpr(ve)
            return Break(x.name, val).asStep(at, first)
        elif x := s.is_.get('yield_'):
            return Yield(self.desugarExpr(x.value.copy())).asStep(at, first)
        elif x := s.is_.get('return_'):
            val = None
            if ve := None if x.value is None else x.value.copy():
                val = self.desugarExpr(ve)
            return Return(val).asStep(at, first)
        elif x := s.is_.get('tail_'):
            return Tail(self.desugarExpr(x.value.copy())).asStep(at, first)
        elif x := s.is_.get('throw_'):
            return Throw(self.desugarExpr(x.value.copy())).asStep(at, first)
        elif x := s.is_.get('const_'):
            return Const(name=x.name, value=self.desugarExpr(x.value.copy())).asStep(at, first)
        elif x := s.is_.get('names_'):
            names = []
            names.extend(x.names)
            return Names(names=names, value=self.desugarExpr(x.value.copy())).asStep(at, first)
        elif x := s.is_.get('assign_'):
            return Assign(op=x.op, to=self.desugarExpr(x.to.copy()), value=self.desugarExpr(x.value.copy())).asStep(at, first)
        elif x := s.is_.get('say_'):
            return Say(self.desugarExpr(x.value.copy())).asStep(at, first)
        elif x := s.is_.get('otherwise_'):
            ofStep = self.desugarStep(x.of.copy())
            valExpr = orElse_2(ofStep.valueOf(), x.value.copy())
            return Otherwise(of=ofStep.copy(), value=valExpr, error=x.error, body=self.desugarBody(x.body)).asStep(at, first)
        elif x := s.is_.get('match_'):
            arms = []
            for arm in x.arms:
                arms.append(Arm(arm.first, arm.name, arm.kind, self.desugarBody(arm.body)))
            return Match(of=self.desugarExpr(x.of.copy()), arms=arms).asStep(at, first)
        while True:
            pass

    def desugarExpr(self, e):
        at = e.at
        if x := e.is_.get('binary'):
            return Binary(op=x.op, binds=x.binds, left=self.desugarExpr(x.left.copy()), right=self.desugarExpr(x.right.copy())).asExpr(at)
        elif x := e.is_.get('unary'):
            if x.op == b'-' and x.of.is_.tag == 'literal' and x.of.at.kind == 2:
                val = x.of.at.bigNumber().neg()
                idx = self.internInt(val)
                return poolRefExpr(b'__sk_ints', idx, at)
            return Unary(op=x.op, of=self.desugarExpr(x.of.copy())).asExpr(at)
        elif x := e.is_.get('within'):
            return Within(of=self.desugarExpr(x.of.copy())).asExpr(at)
        elif x := e.is_.get('several'):
            items = []
            for it in x.items:
                items.append(self.desugarExpr(it))
            return Several(items=items).asExpr(at)
        elif x := e.is_.get('listed'):
            items = []
            for it in x.items:
                items.append(self.desugarExpr(it))
            return Listed(items=items).asExpr(at)
        elif x := e.is_.get('gather'):
            heads = []
            for h in x.heads:
                heads.append(self.desugarStep(h))
            return Gather(item=self.desugarExpr(x.item.copy()), heads=heads).asExpr(at)
        elif x := e.is_.get('field'):
            return Field(of=self.desugarExpr(x.of.copy()), name=x.name).asExpr(at)
        elif x := e.is_.get('index'):
            return Index(of=self.desugarExpr(x.of.copy()), index=self.desugarExpr(x.index.copy())).asExpr(at)
        elif x := e.is_.get('call'):
            on = None
            if oe := None if x.on is None else x.on.copy():
                on = self.desugarExpr(oe)
            types = []
            for t in x.types:
                types.append(self.desugarShape(t))
            isEmbed = x.on is None and x.name == b'embed' and len(x.args.of) == 1
            args = self.desugarArgs(x.args, isEmbed)
            return Call(on=on, name=x.name, types=types, args=args).asExpr(at)
        elif x := e.is_.get('lambda'):
            return Lambda(head=self.desugarHead(x.head), body=self.desugarBody(x.body)).asExpr(at)
        elif x := e.is_.get('sizeOf'):
            return SizeOf(self.desugarShape(x.of.copy())).asExpr(at)
        elif x := e.is_.get('whole'):
            return Whole(self.desugarShape(x.of.copy()), self.desugarParts(x.parts)).asExpr(at)
        elif x := e.is_.get('name'):
            return x.asExpr(at)
        elif x := e.is_.get('literal'):
            if at.kind == 2:
                idx = self.internInt(at.bigNumber())
                return poolRefExpr(b'__sk_ints', idx, at)
            if at.kind == 4:
                s = at.literal()
                if len(s) != 1:
                    raise Thrown_(Err.make(at.error(b'a character is one byte')))
                idx = self.internInt(BigInt.make(indexAt(s, 0).v))
                byte = Args()
                byte.of.append(poolRefExpr(b'__sk_ints', idx, at))
                return Call(on=None, name=b'u8', types=[], args=byte).asExpr(at)
            if at.kind == 3:
                idx = self.internStr(at.literal())
                return poolRefExpr(b'__sk_strs', idx, at)
            return x.asExpr(at)
        elif x := e.is_.get('giving'):
            sh = None
            if of := None if x.of is None else x.of.copy():
                sh = self.desugarShape(of)
            return Giving(x.word, x.name, sh, self.desugarBody(x.body)).asExpr(at)
        elif x := e.is_.get('make'):
            return Make(of=self.desugarShape(x.of.copy()), args=self.desugarArgs(x.args, False)).asExpr(at)
        while True:
            pass

    def internInt(self, val):
        if (idx := self.intMap.get(val.copy())) is not None:
            return idx
        idx = len(self.ints)
        self.intMap[val.copy()] = idx
        self.ints.append(val)
        return idx

    def desugarShape(self, s):
        if not s.shapeHasArray():
            return s.copy()
        if x := s.is_.get('maybeOf'):
            return MaybeOf(of=self.desugarShape(x.of.copy())).asShape(s.at)
        elif x := s.is_.get('pointerTo'):
            return PointerTo(changes=x.changes, of=self.desugarShape(x.of.copy())).asShape(s.at)
        elif x := s.is_.get('sliceOf'):
            return SliceOf(changes=x.changes, of=self.desugarShape(x.of.copy())).asShape(s.at)
        elif x := s.is_.get('arrayOf'):
            return ArrayOf(count=self.desugarExpr(x.count.copy()), of=self.desugarShape(x.of.copy())).asShape(s.at)
        elif x := s.is_.get('tupleOf'):
            items = []
            for it in x.items:
                items.append(self.desugarShape(it))
            return TupleOf(items=items).asShape(s.at)
        elif x := s.is_.get('fnOf'):
            return FnOf(self.desugarHead(x.head)).asShape(s.at)
        elif x := s.is_.get('named'):
            args = []
            for a in x.args:
                args.append(self.desugarShape(a))
            return Named(name=x.name, args=args).asShape(s.at)
        while True:
            pass

    def desugarHead(self, h):
        if not h.headHasArray():
            return h
        params = []
        for prm in h.params:
            sh = None
            if of := None if prm.of is None else prm.of.copy():
                sh = self.desugarShape(of)
            params.append(Param(prm.name, sh))
        res = None
        if r := None if h.result is None else h.result.copy():
            res = self.desugarShape(r)
        return Head(params=params, throws_=h.throws_, result=res)

    def desugarArgs(self, a, skipFirstStr):
        out = Args(under=a.under, chains=a.chains)
        for i in range(len(a.of)):
            if i == 0 and skipFirstStr and a.of[i].isString():
                out.of.append(a.of[i].copy())
            else:
                out.of.append(self.desugarExpr(a.of[i].copy()))
        return out

    def desugarParts(self, pts):
        out = Parts()
        for pt in pts.of:
            idx = None
            if ie := None if pt.index is None else pt.index.copy():
                idx = self.desugarExpr(ie)
            out.of.append(Part(pt.first, pt.name, idx, self.desugarExpr(pt.value.copy())))
        return out

    def internStr(self, val):
        if (idx := self.strMap.get(val)) is not None:
            return idx
        idx = len(self.strs)
        self.strMap[val] = idx
        self.strs.append(val)
        return idx


class CtfeState(Struct_):
    _f = {
        'purity': dict,
        'memo': dict,
        'fastMemo': dict,
        'comptimeCache': dict,
        'specs': dict,
        'specializedInsts': set,
        'ctfeEvaluatedInsts': set,
        'propAllConsts': False
    }

    def enqueueType(self, seen, work, sub):
        if sub.isLeafNonComptimeType():
            return False
        if (cached := self.comptimeCache.get(sub)) is not None:
            return cached
        if sub not in seen:
            seen.add(sub)
            work.append(sub)
        return False


class CtMemo(Struct_):
    _f = {
        'done': False,
        'val': None,
        'trapKind': 0,
        'trapMsg': b'',
        'hits': list
    }
    _vals = {'hits': 0}


class IfaceInfo(Struct_):
    _f = {
        'name': b'',
        'at': None,
        'first': None,
        'ast': None,
        'state': 0,
        'isMut': False,
        'directEmbeds': list,
        'allEmbeds': list,
        'ownMethods': list,
        'slots': list
    }
    _vals = {'directEmbeds': 0, 'allEmbeds': 0, 'ownMethods': 0, 'slots': 0}

    def emitIfaceItems(self, takenLetters, out):
        at = self.at
        first = self.first
        objName = ifaceObjName(self.name)
        vtName = ifaceVtName(self.name)
        objTypes = []
        objFields = []
        objFields.append(Slot(at.atNamed(b'tag_'), simpleShape(b'u8', at)))
        objStruct = Struct(types=objTypes, fields=objFields, foreign=None, isUnion=False, said=Said())
        out.append(objStruct.asItem(at.atNamed(objName), first))
        vtTypes = []
        vtTypes.extend(self.ast.types)
        vtFields = []
        for emb in self.directEmbeds:
            subVt = namedShape(ifaceVtName(emb.target.name), emb.targetArgs, at)
            vtFields.append(Slot(at.atNamed(emb.fieldName), subVt))
        objSh = simpleShape(objName, at)
        for m in self.ownMethods:
            fnParams = []
            fnParams.append(Param(None, ptrShape(m.recMut, objSh.copy(), m.at)))
            for j in range(len(m.params)):
                fnParams.append(Param(None, None if m.params[j] is None else m.params[j].copy()))
            fnSh = FnOf(Head(params=fnParams.copy(), throws_=m.throws_, result=None if m.result is None else m.result.copy())).asShape(m.at)
            vtFields.append(Slot(m.at.atNamed(m.name), fnSh))
        vtStruct = Struct(types=vtTypes, fields=vtFields.copy(), foreign=None, isUnion=False, said=Said())
        out.append(vtStruct.asItem(at.atNamed(vtName), first))
        selfArgs = ifaceSelfArgs(self.ast.types, at)
        selfSh = namedShape(self.name, selfArgs, at)
        vtSelfSh = namedShape(vtName, selfArgs, at)
        ifaceTypes = []
        ifaceTypes.extend(self.ast.types)
        ifaceFields = []
        ifaceFields.append(Slot(at.atNamed(b'tbl_'), ptrShape(False, vtSelfSh, at)))
        ifaceFields.append(Slot(at.atNamed(b'obj_'), ptrShape(self.isMut, objSh.copy(), at)))
        ifaceStruct = Struct(types=ifaceTypes, fields=ifaceFields, foreign=None, isUnion=False, said=Said())
        out.append(ifaceStruct.asItem(at, first))
        for sl in self.slots:
            sat = sl.at
            p0Name = b'self_'
            if (tok := sl.paramNames[0]) and tok.text != b'_':
                p0Name = tok.text
            wParams = []
            wParams.append(Param(sat.atNamed(p0Name), selfSh.copy()))
            usedArgNames = set()
            usedArgNames.add(p0Name)
            for j in range(len(sl.params)):
                if (tok := sl.paramNames[j + 1]) and tok.text != b'_':
                    usedArgNames.add(tok.text)
            argNames = []
            genIdx = 0
            for j in range(len(sl.params)):
                wantName = None
                if (tok := sl.paramNames[j + 1]) and tok.text not in (b'_', p0Name):
                    dup = False
                    for prev in argNames:
                        if prev == tok.text:
                            dup = True
                    if not dup:
                        wantName = tok.text
                if (w := wantName) is not None:
                    an = w
                else:
                    cand = filled_4(b'a%_', [num_1(genIdx).said()])
                    while cand in usedArgNames:
                        genIdx += 1
                        cand = filled_4(b'a%_', [num_1(genIdx).said()])
                    genIdx += 1
                    usedArgNames.add(cand)
                    an = cand
                argNames.append(an)
                wParams.append(Param(sat.atNamed(an), None if sl.params[j] is None else sl.params[j].copy()))
            wHead = Head(params=wParams.copy(), throws_=sl.throws_, result=None if sl.result is None else sl.result.copy())
            wBody = Body()
            tblExpr = Field(of=Name(p0Name).asExpr(sat), name=b'tbl_').asExpr(sat).pathExpr(sl.path, sat)
            rawObj = Field(of=Name(p0Name).asExpr(sat), name=b'obj_').asExpr(sat)
            if sl.path:
                origObj = ptrShape(sl.recMut, simpleShape(ifaceObjName(sl.originName), sat), sat)
                objExpr = origObj.unsafeCastExpr(rawObj.copy(), sat)
            else:
                objExpr = rawObj
            wArgs = Args()
            wArgs.of.append(objExpr)
            for an in argNames:
                wArgs.of.append(Name(an).asExpr(sat))
            wCallTypes = []
            wCall = Call(on=tblExpr, name=sl.name, types=wCallTypes, args=wArgs).asExpr(sat)
            wBody.steps.append(Tail(wCall).asStep(sat, sat))
            wTypes = []
            wTypes.extend(self.ast.types)
            wSaid = Said(inline=True)
            wFn = Function(types=wTypes, head=wHead, body=wBody, foreign=None, said=wSaid)
            out.append(wFn.asItem(sat.atNamed(sl.name), sat))
        usedImpl = []
        usedImpl.extend(self.ast.types)
        usedImpl.extend(takenLetters)
        implLetter = pickImplLetter(usedImpl)
        cTypes = []
        cTypes.extend(self.ast.types)
        cTypes.append(implLetter)
        cParams = []
        cParams.append(Param(at.atNamed(b'self_'), ptrShape(True, selfSh.copy(), at)))
        cParams.append(Param(at.atNamed(b'val_'), ptrShape(self.isMut, simpleShape(implLetter, at), at)))
        cHead = Head(params=cParams, throws_=False, result=None)
        cBody = Body()
        vtExpr = self.buildVTableExpr(selfArgs, implLetter, at)
        cBody.steps.append(Const(name=at.atNamed(b'tbl_'), value=vtExpr).asStep(at, at))
        cBody.steps.append(Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'tbl_').asExpr(at), value=Unary(op=b'&', of=Name(b'tbl_').asExpr(at)).asExpr(at)).asStep(at, at))
        cBody.steps.append(Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'obj_').asExpr(at), value=ptrShape(self.isMut, objSh.copy(), at).unsafeCastExpr(Name(b'val_').asExpr(at), at)).asStep(at, at))
        cSaid = Said(inline=True)
        cFn = Function(types=cTypes, head=cHead, body=cBody, foreign=None, said=cSaid)
        out.append(cFn.asItem(at.atNamed(b'construct'), first))
        for emb in self.allEmbeds:
            sub = emb.target
            targetSh = namedShape(sub.name, emb.targetArgs, at)
            targetObj = ptrShape(sub.isMut, simpleShape(ifaceObjName(sub.name), at), at)
            nTypes = []
            nTypes.extend(self.ast.types)
            nParams = []
            nParams.append(Param(at.atNamed(b'self_'), ptrShape(True, targetSh, at)))
            nParams.append(Param(at.atNamed(b'src_'), selfSh.copy()))
            nHead = Head(params=nParams, throws_=False, result=None)
            nBody = Body()
            subTbl = Field(of=Name(b'src_').asExpr(at), name=b'tbl_').asExpr(at).pathExpr(emb.path, at)
            nBody.steps.append(Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'tbl_').asExpr(at), value=Unary(op=b'&', of=subTbl).asExpr(at)).asStep(at, at))
            nBody.steps.append(Assign(op=b'=', to=Field(of=Name(b'self_').asExpr(at), name=b'obj_').asExpr(at), value=targetObj.unsafeCastExpr(Field(of=Name(b'src_').asExpr(at), name=b'obj_').asExpr(at), at)).asStep(at, at))
            nSaid = Said(inline=True)
            nFn = Function(types=nTypes, head=nHead, body=nBody, foreign=None, said=nSaid)
            out.append(nFn.asItem(at.atNamed(b'construct'), first))

    def buildVTableExpr(self, typeArgs, implLetter, at):
        vtShape = namedShape(ifaceVtName(self.name), typeArgs, at)
        parts = Parts()
        for i in range(len(self.directEmbeds)):
            emb = self.directEmbeds[i]
            subArgs = []
            for j in range(len(emb.targetArgs)):
                subArgs.append(emb.targetArgs[j].shapeSubst(self.ast.types, typeArgs))
            subExpr = emb.target.buildVTableExpr(subArgs, implLetter, at)
            parts.of.append(Part(at, emb.fieldName, None, subExpr))
        objType = simpleShape(ifaceObjName(self.name), at)
        for m in self.ownMethods:
            mat = m.at
            objParam = ptrShape(m.recMut, objType.copy(), mat)
            lParams = []
            lParams.append(Param(mat.atNamed(b'obj_'), objParam))
            callArgs = Args()
            for j in range(len(m.params)):
                pt = maybeSubst(None if m.params[j] is None else m.params[j].copy(), self.ast.types, typeArgs)
                pn = filled_4(b'a%_', [num_1(j).said()])
                lParams.append(Param(mat.atNamed(pn), pt))
                callArgs.of.append(Name(pn).asExpr(mat))
            lRes = maybeSubst(None if m.result is None else m.result.copy(), self.ast.types, typeArgs)
            lHead = Head(params=lParams.copy(), throws_=m.throws_, result=None if lRes is None else lRes.copy())
            lBody = Body()
            implPtr = ptrShape(m.recMut, simpleShape(implLetter, mat), mat)
            castExpr = implPtr.unsafeCastExpr(Name(b'obj_').asExpr(mat), mat)
            lBody.steps.append(Assign(op=b'=', to=Name(b'p_').asExpr(mat.atNamed(b'p_')), value=castExpr).asStep(mat, mat))
            callTypes = []
            mCall = Call(on=Name(b'p_').asExpr(mat), name=m.name, types=callTypes, args=callArgs).asExpr(mat)
            if lRes:
                lBody.steps.append(Return(mCall.copy()).asStep(mat, mat))
            else:
                lBody.steps.append(Say(mCall).asStep(mat, mat))
            lam = Lambda(head=lHead, body=lBody).asExpr(mat)
            parts.of.append(Part(mat, m.name, None, lam))
        return Whole(vtShape, parts).asExpr(at)


class IfaceEmbedInfo(Struct_):
    _f = {'target': None, 'targetArgs': list, 'path': list, 'fieldName': b''}
    _vals = {'targetArgs': 0, 'path': 0}


class IfaceMethodInfo(Struct_):
    _f = {
        'name': b'',
        'at': None,
        'recMut': False,
        'params': list,
        'paramNames': list,
        'result': None,
        'throws_': False,
        'originName': b'',
        'originArgs': list,
        'path': list
    }
    _vals = {'params': 0, 'paramNames': 0, 'result': 0, 'originArgs': 0, 'path': 0}


class JsonDomSink(Struct_):
    _f = {
        'root': JsonValue,
        'isObj': list,
        'arrs': list,
        'objs': list,
        'keys': list
    }
    _vals = {'root': 0, 'isObj': 0, 'arrs': 0, 'objs': 0, 'keys': 0}

    def onNull(self):
        self.place(JsonValue('nil', ()))
        return True

    def place(self, val):
        if len(self.isObj) == 0:
            self.root.set(val.copy())
            return
        if self.isObj[len(self.isObj) - 1]:
            if (key := pop_(self.keys)) is None:
                fatal(b'parse: missing JSON object key')
            self.objs[len(self.objs) - 1][key] = val.copy()
        else:
            self.arrs[len(self.arrs) - 1].append(val)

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
        self.keys.append(bytes(key))
        return True

    def onArrayBegin(self):
        self.isObj.append(False)
        added_(self.arrs, [])
        return True

    def onArrayEnd(self):
        pop_(self.isObj)
        if (arr := pop_(self.arrs)) is None:
            fatal(b'parse: unbalanced JSON array')
        self.place(jsonArray(arr))
        return True

    def onObjectBegin(self):
        self.isObj.append(True)
        added_(self.objs, {})
        return True

    def onObjectEnd(self):
        pop_(self.isObj)
        if (obj := pop_(self.objs)) is None:
            fatal(b'parse: unbalanced JSON object')
        self.place(jsonObject(obj))
        return True


class JsonSink(Struct_):
    _f = {'tbl_': None, 'obj_': None}

    @classmethod
    def make(cls, val_):
        return cls(tbl_=G.c1999__tbl_, obj_=val_)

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


class JsonSink_VTable(Struct_):
    _f = {
        'onNull': None,
        'onBool': None,
        'onNumber': None,
        'onString': None,
        'onKey': None,
        'onArrayBegin': None,
        'onArrayEnd': None,
        'onObjectBegin': None,
        'onObjectEnd': None
    }


class JsonSink_Obj(Struct_):
    _f = {'tag_': 0}

    def unnamed(self):
        return self.onNull()

    def unnamed_2(self, a0_):
        return self.onBool(a0_)

    def unnamed_3(self, a0_):
        return self.onNumber(a0_)

    def unnamed_4(self, a0_):
        return self.onString(a0_)

    def unnamed_5(self, a0_):
        return self.onKey(a0_)

    def unnamed_6(self):
        return self.onArrayBegin()

    def unnamed_7(self):
        return self.onArrayEnd()

    def unnamed_8(self):
        return self.onObjectBegin()

    def unnamed_9(self):
        return self.onObjectEnd()


class Room(Struct_):
    _f = {'size': 0, 'align': 0}


class Choice(Struct_):
    _f = {
        'f': None,
        'letters': None,
        'values': list,
        'materialize': 0,
        'recvRank': 0,
        'convRank': 0
    }
    _vals = {'values': 0}

    def choiceRank(self):
        throwsPen = 0
        for i in range(len(self.values)):
            if (e := self.values[i].untyped()) and e.head.throws_ != self.f.params[i].there().throws_:
                throwsPen = 1
        return self.f.autoRank() * 1000 + self.recvRank * 100 + min(self.convRank, 49) * 2 + throwsPen


class CtMachine(Struct_):
    _f = {
        'p': None,
        'slots': list,
        'readOnly': list,
        'constGlobals': dict,
        'locals_': dict,
        'gots': list,
        'steps': 0,
        'callDepth': 0,
        'aborted': False,
        'trapKind': 0,
        'trapMsg': b'',
        'returning': False,
        'retVal': None,
        'breaking': None,
        'breakVal': None,
        'thrown': None,
        'stopYield': False,
        'coverHits': list
    }
    _vals = {'slots': 0, 'readOnly': 0, 'gots': 0, 'retVal': 0, 'breakVal': 0, 'thrown': 0, 'coverHits': 0}

    def valueToCt(self, v):
        if n := v.known():
            return n.ctNumVal(v.t)
        is_ = v.is_
        if (is_.tag == 'vIndex' or is_.tag == 'vField' or is_.tag == 'vGlobal') and self.p.isInlineFoldableConst(v.t) and (cv := self.p.resolveConstValue(v)):
            return self.valueToCt(cv)
        if is_.tag == 'vUnit':
            return CtVal(CtKind('ctUnit', ()))
        if is_.tag == 'vNull':
            if v.t.kind == 7:
                return CtKind('ctMaybe', CtMaybe(t=v.t, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
            return v.t.ctNullVal()
        if (s := is_.get('vText')) is not None:
            rec = self.p.record(v.t.name)
            if rec.foreign:
                return ctBytesVal(s, v.t)
            if not (fields := self.p.tryFieldsOf(v.t)):
                return None
            famT = fields.types[0]
            raw = s
            if len(raw) == 0:
                emptyFam = CtKind('ctFam', CtFam(t=famT, headSlot=0, itemsSlot=0, count=0, empty=True)).ctVal()
                fs = []
                fs.append(emptyFam)
                return CtKind('ctStruct', CtStruct(t=v.t, fields=fs)).ctVal()
            headT = famT.of[0]
            headFs = []
            headFs.append(num_1(len(raw)).ctNumVal(int_(6)))
            headVal = CtKind('ctStruct', CtStruct(t=headT, fields=headFs)).ctVal()
            items = []
            for b in raw:
                items.append(num_3(b).ctNumVal(int_(4)))
            itemsVal = CtKind('ctArray', CtArray(t=int_(4).array(len(raw)), items=items.copy())).ctVal()
            hSlot = self.allocSlot(headVal, True)
            iSlot = self.allocSlot(itemsVal, True)
            famVal = CtKind('ctFam', CtFam(t=famT, headSlot=hSlot, itemsSlot=iSlot, count=len(raw), empty=False)).ctVal()
            fs = []
            fs.append(famVal)
            return CtKind('ctStruct', CtStruct(t=v.t, fields=fs)).ctVal()
        if (s := is_.get('vEmbed')) is not None:
            return self.bytesToSliceCt(s, v.t)
        if b := is_.get('vBig'):
            return b.val.copy().ctBigVal(v.t)
        if fam := is_.get('vFam'):
            if not (hVal := fam.head):
                return CtKind('ctFam', CtFam(t=v.t, headSlot=0, itemsSlot=0, count=0, empty=True)).ctVal()
            if not (hCt := self.valueToCt(hVal)):
                return None
            items = []
            for item in fam.items:
                if not (ic := self.valueToCt(item)):
                    return None
                items.append(ic)
            itemsVal = CtKind('ctArray', CtArray(t=v.t.of[1].array(len(items)), items=items.copy())).ctVal()
            hSlot = self.allocSlot(hCt, True)
            iSlot = self.allocSlot(itemsVal, True)
            return CtKind('ctFam', CtFam(t=v.t, headSlot=hSlot, itemsSlot=iSlot, count=len(items), empty=False)).ctVal()
        if fnInst := is_.get('vFunction'):
            return CtKind('ctFn', fnInst).ctVal()
        if is_.tag == 'vAs':
            if not (inner := self.valueToCt(v.of[0])):
                return None
            curT = v.of[0].t
            if v.t.ctIsMore(curT):
                stack = []
                wt = v.t
                while wt.ctIsMore(curT):
                    stack.append(wt)
                    wt = wt.to()
                acc = inner.copy()
                k = len(stack)
                while k > 0:
                    k -= 1
                    acc = CtKind('ctMaybe', CtMaybe(t=stack[k], has=True, val=acc)).ctVal()
                return acc
            return inner.retypeCt(v.t)
        if is_.tag == 'vMake':
            fs = []
            for part in v.of:
                if not (pc := self.valueToCt(part)):
                    return None
                fs.append(pc)
            return CtKind('ctStruct', CtStruct(t=v.t, fields=fs)).ctVal()
        if is_.tag == 'vTuple':
            xs = []
            for part in v.of:
                if not (pc := self.valueToCt(part)):
                    return None
                xs.append(pc)
            return CtKind('ctTuple', CtTuple(t=v.t, items=xs)).ctVal()
        if is_.tag == 'vList':
            xs = []
            for part in v.of:
                if not (pc := self.valueToCt(part)):
                    return None
                xs.append(pc)
            return CtKind('ctArray', CtArray(t=v.t, items=xs)).ctVal()
        if w := is_.get('vWhole'):
            if v.t.kind == 5:
                if len(v.of) == 0:
                    return self.zeroCtVal(v.t)
                if not (pay := self.valueToCt(v.of[0])):
                    return None
                return CtKind('ctUnion', CtUnion(t=v.t, tag=w.which[0].index, payload=pay)).ctVal()
            if not (base := self.zeroCtVal(v.t)):
                return None
            if v.t.kind == 8:
                if not (ca := base.is_.get('ctArray')):
                    return None
                for i in range(len(v.of)):
                    if not (elem := self.valueToCt(v.of[i])):
                        return None
                    _t_137 = elem
                    ca.items[w.which[i].index].set(_t_137)
                return base
            if v.t.kind == 4:
                if len(v.of) == 0:
                    return base
                if not (cs := base.is_.get('ctStruct')):
                    return None
                if not (fields := self.p.tryFieldsOf(v.t)):
                    return None
                for i in range(len(v.of)):
                    if (fIdx := fields.which(w.which[i].name)) is None:
                        return None
                    if not (fv := self.valueToCt(v.of[i])):
                        return None
                    _t_138 = fv
                    cs.fields[fIdx].set(_t_138)
                return base
        if is_.tag == 'vAddress':
            if not (ptr := self.evalPlace(v.of[0])):
                return None
            return ptr.ctPtrVal()
        if is_.tag == 'vItems':
            if not (ptr := self.evalPlace(v.of[0])):
                return None
            return ptr.ptrWithStep(1, 0).ctPtrVal()
        if is_.tag == 'vSlice':
            baseT = v.of[0].t
            if baseT.kind != 8:
                return None
            if baseT.count == 0:
                return self.makeSliceCt(v.t, ctNullPtr(), 0)
            if not (ptr := self.evalPlace(v.of[0])):
                return None
            return self.makeSliceCt(v.t, ptr.ptrWithStep(1, 0), baseT.count)
        if is_.tag == 'vListed':
            if not (av := self.valueToCt(v.of[0])):
                return None
            if not (ca := av.is_.get('ctArray')):
                return None
            n = len(ca.items)
            if n == 0:
                return self.makeSliceCt(v.t, ctNullPtr(), 0)
            slot = self.allocSlot(av, True)
            path = []
            path.append(CtStep(1, 0))
            return self.makeSliceCt(v.t, CtPtr(slot, path, False), n)
        return None

    def allocSlot(self, val, ro):
        id_ = len(self.slots)
        self.slots.append(val)
        self.readOnly.append(ro)
        return id_

    def bytesToSliceCt(self, bytes_, sliceT):
        items = []
        for b in bytes_:
            items.append(num_3(b).ctNumVal(int_(4)))
        arrT = int_(4).array(len(bytes_))
        arrVal = CtKind('ctArray', CtArray(t=arrT, items=items.copy())).ctVal()
        slot = self.allocSlot(arrVal, True)
        if len(bytes_) > 0:
            path = []
            path.append(CtStep(1, 0))
            ptr = CtPtr(slot, path, False)
        else:
            ptr = ctNullPtr()
        return self.makeSliceCt(sliceT, ptr, len(bytes_))

    def makeSliceCt(self, sliceT, ptr, len_):
        if not (rec := self.p.intRecord.get(5 if sliceT.sliceMut() else 4)):
            return None
        if rec.foreign:
            return CtKind('ctSpan', CtSpan(t=sliceT, ptr=ptr, len_=len_)).ctVal()
        structT = compound(4, rec.name, [sliceT.to()])
        if not (fields := self.p.tryFieldsOf(structT)):
            return None
        ptrT = fields.types[0]
        optPtr = CtKind('ctMaybe', CtMaybe(t=ptrT, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal() if ptr.isNull else CtKind('ctMaybe', CtMaybe(t=ptrT, has=True, val=ptr.ctPtrVal())).ctVal()
        fs = []
        fs.append(optPtr)
        fs.append(num_1(len_).ctNumVal(int_(6)))
        return CtKind('ctStruct', CtStruct(t=sliceT, fields=fs)).ctVal()

    def zeroCtVal(self, t):
        if t is nothing():
            return CtVal(CtKind('ctUnit', ()))
        if t.kind in (0, 2):
            return Num(False, 0).ctNumVal(t)
        if t.kind == 7:
            return CtKind('ctMaybe', CtMaybe(t=t, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
        if t.kind == 8:
            if self.steps > 100000 or t.count > 65536 or t.count > 100000 - self.steps:
                self.aborted = True
                return None
            self.steps += t.count
            items = []
            if not (elem0 := self.zeroCtVal(t.to())):
                return None
            for _u_139 in range(t.count):
                items.append(elem0.copy().copyCt())
            return CtKind('ctArray', CtArray(t=t, items=items)).ctVal()
        if t.kind == 9:
            items = []
            for sub in t.of:
                if not (z := self.zeroCtVal(sub)):
                    return None
                items.append(z)
            return CtKind('ctTuple', CtTuple(t=t, items=items)).ctVal()
        if t.isSlice():
            return self.makeSliceCt(t, ctNullPtr(), 0)
        if t.isRecord():
            intId = self.p.typeIntrinsic(t)
            rec = self.p.record(t.name)
            if intId == 3:
                return CtKind('ctFam', CtFam(t=t, headSlot=0, itemsSlot=0, count=0, empty=True)).ctVal()
            if rec.foreign:
                if intId == 1:
                    return ctBytesVal(b'', t)
                if intId == 2:
                    return BigInt().ctBigVal(t)
                if intId in (4, 5):
                    return CtKind('ctSpan', CtSpan(t=t, ptr=ctNullPtr(), len_=0)).ctVal()
                if intId == 6:
                    return CtKind('ctVec', CtVec(t=t, items=[])).ctVal()
                return None
            if not (fields := self.p.tryFieldsOf(t)):
                return None
            if t.kind == 5:
                if len(fields.types) == 0:
                    return None
                if not (pay := self.zeroCtVal(fields.types[0])):
                    return None
                return CtKind('ctUnion', CtUnion(t=t, tag=0, payload=pay)).ctVal()
            vals = []
            for ft in fields.types:
                if not (fv := self.zeroCtVal(ft)):
                    return None
                vals.append(fv)
            return CtKind('ctStruct', CtStruct(t=t, fields=vals)).ctVal()
        return None

    def evalPlace(self, v):
        is_ = v.is_
        if loc := is_.get('vLocal'):
            if (slot := self.locals_.get(loc.id_)) is None:
                self.aborted = True
                return None
            return CtPtr(slot, [], False)
        if g := is_.get('vGlobal'):
            if (slot := self.constGlobalSlot(g)) is None:
                self.aborted = True
                return None
            return CtPtr(slot, [], False)
        if is_.tag == 'vDeref':
            if not (pv := self.evalExpr(v.of[0])):
                return None
            if not (p := pv.is_.get('ctPtr')):
                self.aborted = True
                return None
            if p.isNull:
                self.aborted = True
                return None
            return p.copyPtr()
        if wf := is_.get('vField'):
            if not (base := self.evalPlace(v.of[0])):
                return None
            return base.ptrWithStep(0, wf.index)
        if is_.tag == 'vIndex':
            baseT = v.of[0].t
            if not (iv := self.evalExpr(v.of[1])):
                return None
            if not (cn := iv.is_.get('ctNum')):
                self.aborted = True
                return None
            idx = to_u32(cn.n.size)
            if baseT.kind == 8:
                if cn.n.below or cn.n.size >= baseT.count:
                    self.recordTrap(4, filled_4(b'% of %', [cn.n.said(), num_1(baseT.count).said()]))
                    return None
                if not (base := self.evalPlace(v.of[0])):
                    return None
                return base.ptrWithStep(1, idx)
            if baseT.isSlice():
                if not (sv := self.evalExpr(v.of[0])):
                    return None
                _got_140 = sv.unpackSliceCt()
                if _got_140 is None:
                    self.aborted = True
                    return None
                sPtr, sLen = _got_140
                if cn.n.below or idx >= sLen:
                    self.recordTrap(4, filled_4(b'% of %', [cn.n.said(), num_1(sLen).said()]))
                    return None
                if not (ep := sPtr.offsetCtPtr(idx)):
                    self.aborted = True
                    return None
                return ep
        self.aborted = True
        return None

    def constGlobalSlot(self, g):
        if not g.fixed or g.open_:
            return None
        if (slot := self.constGlobals.get(g.name)) is not None:
            return slot
        if not self.p.tryKnownGlobal(g):
            return None
        if not (gv := g.value):
            return None
        if not (cv := self.valueToCt(gv)):
            return None
        slot = self.allocSlot(cv, True)
        self.constGlobals[g.name] = slot
        return slot

    def evalExpr(self, v):
        if self.aborted:
            return None
        self.steps += 1
        if self.steps > 100000:
            self.aborted = True
            return None
        if n := v.known():
            return n.ctNumVal(v.t)
        is_ = v.is_
        if (is_.tag == 'vIndex' or is_.tag == 'vField' or is_.tag == 'vGlobal') and self.p.isInlineFoldableConst(v.t) and (cv := self.p.resolveConstValue(v)):
            return self.valueToCt(cv)
        if is_.tag == 'vUnit' or is_.tag == 'vNull' or is_.tag == 'vText' or is_.tag == 'vEmbed' or is_.tag == 'vBig' or is_.tag == 'vFam' or is_.tag == 'vFunction':
            return self.valueToCt(v)
        if szT := is_.get('vSize'):
            if szT.kind == 2:
                return Num(False, 1).ctNumVal(int_(6))
            if szT.kind == 0:
                return num_1(szT.count // 8).ctNumVal(int_(6))
            self.aborted = True
            return None
        if loc := is_.get('vLocal'):
            if (slot := self.locals_.get(loc.id_)) is None:
                self.aborted = True
                return None
            return self.slots[slot].copy().copyCt()
        if g := is_.get('vGlobal'):
            if (slot := self.constGlobalSlot(g)) is None:
                self.aborted = True
                return None
            return self.slots[slot].copy().copyCt()
        if is_.tag == 'vDeref':
            if not (pv := self.evalExpr(v.of[0])):
                return None
            if not (p := pv.is_.get('ctPtr')):
                self.aborted = True
                return None
            return self.readPtr(p)
        if is_.tag == 'vAddress':
            if not (p := self.evalPlace(v.of[0])):
                return None
            return p.ctPtrVal()
        if is_.tag == 'vItems':
            if not (p := self.evalPlace(v.of[0])):
                return None
            return p.ptrWithStep(1, 0).ctPtrVal()
        if got := is_.get('vGot'):
            if not (gv := self.findGot(got)):
                self.aborted = True
                return None
            return gv
        if wf := is_.get('vField'):
            idx = wf.index
            if cv := self.p.resolveConstValue(v):
                return self.valueToCt(cv)
            if (loc := v.of[0].is_.get('vLocal')) and (slot := self.locals_.get(loc.id_)) is not None:
                baseVal = self.slots[slot].copy()
                if cs := baseVal.is_.get('ctStruct'):
                    return cs.fields[idx].copy().copyCt()
                if ct := baseVal.is_.get('ctTuple'):
                    return ct.items[idx].copy().copyCt()
            if not (agg := self.evalExpr(v.of[0])):
                return None
            if cs := agg.is_.get('ctStruct'):
                return cs.fields[idx].copy().copyCt()
            if ct := agg.is_.get('ctTuple'):
                return ct.items[idx].copy().copyCt()
            self.aborted = True
            return None
        if (vIdx := is_.get('vVariant')) is not None:
            if not (uv := self.evalExpr(v.of[0])):
                return None
            if not (cu := uv.is_.get('ctUnion')):
                self.aborted = True
                return None
            if cu.tag == vIdx:
                return CtKind('ctMaybe', CtMaybe(t=v.t, has=True, val=cu.payload.copy().copyCt())).ctVal()
            return CtKind('ctMaybe', CtMaybe(t=v.t, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
        if is_.tag == 'vIndex':
            baseT = v.of[0].t
            if not (iv := self.evalExpr(v.of[1])):
                return None
            if not (cn := iv.is_.get('ctNum')):
                self.aborted = True
                return None
            idx = to_u32(cn.n.size)
            if baseT.kind == 8:
                if cn.n.below or cn.n.size >= baseT.count:
                    self.recordTrap(4, filled_4(b'% of %', [cn.n.said(), num_1(baseT.count).said()]))
                    return None
                if arrV := self.p.resolveConstValue(v.of[0]):
                    if arrV.is_.tag == 'vList' and idx < len(arrV.of):
                        return self.valueToCt(arrV.of[idx])
                    if wh := arrV.is_.get('vWhole'):
                        for i in range(len(arrV.of)):
                            if wh.which[i].index == idx:
                                return self.valueToCt(arrV.of[i])
                        if zv := self.p.zeroConstValue(v.t, v.at):
                            return self.valueToCt(zv)
                if (loc := v.of[0].is_.get('vLocal')) and (slot := self.locals_.get(loc.id_)) is not None and (ca := self.slots[slot].is_.get('ctArray')):
                    return ca.items[idx].copy().copyCt()
                if not (av := self.evalExpr(v.of[0])):
                    return None
                if not (ca := av.is_.get('ctArray')):
                    self.aborted = True
                    return None
                return ca.items[idx].copy().copyCt()
            if baseT.isSlice():
                if not (sv := self.evalExpr(v.of[0])):
                    return None
                _got_141 = sv.unpackSliceCt()
                if _got_141 is None:
                    self.aborted = True
                    return None
                ptr, len_ = _got_141
                if cn.n.below or idx >= len_:
                    self.recordTrap(4, filled_4(b'% of %', [cn.n.said(), num_1(len_).said()]))
                    return None
                if not (ep := ptr.offsetCtPtr(idx)):
                    self.aborted = True
                    return None
                return self.readPtr(ep)
            self.aborted = True
            return None
        if is_.tag == 'vSlice':
            baseT = v.of[0].t
            if baseT.count == 0:
                return self.makeSliceCt(v.t, ctNullPtr(), 0)
            if not (p := self.evalPlace(v.of[0])):
                return None
            return self.makeSliceCt(v.t, p.ptrWithStep(1, 0), baseT.count)
        if is_.tag == 'vListed':
            if not (av := self.evalExpr(v.of[0])):
                return None
            if not (ca := av.is_.get('ctArray')):
                self.aborted = True
                return None
            n = len(ca.items)
            if n == 0:
                return self.makeSliceCt(v.t, ctNullPtr(), 0)
            slot = self.allocSlot(av, True)
            path = []
            path.append(CtStep(1, 0))
            return self.makeSliceCt(v.t, CtPtr(slot, path, False), n)
        if is_.tag == 'vAs':
            if not (inner := self.evalExpr(v.of[0])):
                return None
            curT = v.of[0].t
            if v.t.ctIsMore(curT):
                stack = []
                wt = v.t
                while wt.ctIsMore(curT):
                    stack.append(wt)
                    wt = wt.to()
                acc = inner.copy()
                k = len(stack)
                while k > 0:
                    k -= 1
                    acc = CtKind('ctMaybe', CtMaybe(t=stack[k], has=True, val=acc)).ctVal()
                return acc
            return inner.retypeCt(v.t)
        if is_.tag == 'vWrap':
            if not (inner := self.evalExpr(v.of[0])):
                return None
            if not (cn := inner.is_.get('ctNum')):
                self.aborted = True
                return None
            return v.t.wrapped(cn.n).ctNumVal(v.t)
        if is_.tag == 'vNot':
            if not (inner := self.evalExpr(v.of[0])):
                return None
            if not (cn := inner.is_.get('ctNum')):
                self.aborted = True
                return None
            return num(cn.n.isZero()).ctNumVal(boolean())
        if is_.tag == 'vFlip':
            if not (inner := self.evalExpr(v.of[0])):
                return None
            if not (cn := inner.is_.get('ctNum')):
                self.aborted = True
                return None
            all_ = orElse_5(Num(True, 1).plus(cn.n.minus()), Num(False, 0))
            return v.t.wrapped(all_).ctNumVal(v.t)
        if (op := is_.get('vLogic')) is not None:
            if not (a := self.evalExpr(v.of[0])):
                return None
            if not (ca := a.is_.get('ctNum')):
                self.aborted = True
                return None
            if op == b'and':
                if ca.n.isZero():
                    return Num(False, 0).ctNumVal(boolean())
                return self.evalExpr(v.of[1])
            if not ca.n.isZero():
                return Num(False, 1).ctNumVal(boolean())
            return self.evalExpr(v.of[1])
        if (op := is_.get('vCompare')) is not None:
            if not (a := self.evalExpr(v.of[0])):
                return None
            if not (b := self.evalExpr(v.of[1])):
                return None
            if not (ca := a.is_.get('ctNum')):
                self.aborted = True
                return None
            if not (cb := b.is_.get('ctNum')):
                self.aborted = True
                return None
            if op == b'<':
                r = ca.n.isLess(cb.n)
            elif op == b'>':
                r = cb.n.isLess(ca.n)
            elif op == b'<=':
                r = not cb.n.isLess(ca.n)
            else:
                r = not ca.n.isLess(cb.n)
            return num(r).ctNumVal(boolean())
        if (op := is_.get('vBinary')) is not None:
            if not (a := self.evalExpr(v.of[0])):
                return None
            if not (b := self.evalExpr(v.of[1])):
                return None
            if not (ca := a.is_.get('ctNum')):
                self.aborted = True
                return None
            if not (cb := b.is_.get('ctNum')):
                self.aborted = True
                return None
            return self.evalBinaryNum(op, ca.n, cb.n, v.t, v.at)
        if is_.tag == 'vMake':
            fs = []
            for part in v.of:
                if not (pv := self.evalExpr(part)):
                    return None
                fs.append(pv)
            return CtKind('ctStruct', CtStruct(t=v.t, fields=fs)).ctVal()
        if is_.tag == 'vTuple':
            xs = []
            for part in v.of:
                if not (pv := self.evalExpr(part)):
                    return None
                xs.append(pv)
            return CtKind('ctTuple', CtTuple(t=v.t, items=xs)).ctVal()
        if is_.tag == 'vList':
            xs = []
            for part in v.of:
                if not (pv := self.evalExpr(part)):
                    return None
                xs.append(pv)
            return CtKind('ctArray', CtArray(t=v.t, items=xs)).ctVal()
        if w := is_.get('vWhole'):
            if v.t.kind == 5:
                if len(v.of) == 0:
                    return self.zeroCtVal(v.t)
                if not (pay := self.evalExpr(v.of[0])):
                    return None
                return CtKind('ctUnion', CtUnion(t=v.t, tag=w.which[0].index, payload=pay)).ctVal()
            if not (base := self.zeroCtVal(v.t)):
                self.aborted = True
                return None
            if v.t.kind == 8:
                if not (ca := base.is_.get('ctArray')):
                    return None
                for i in range(len(v.of)):
                    if not (ev := self.evalExpr(v.of[i])):
                        return None
                    _t_142 = ev
                    ca.items[w.which[i].index].set(_t_142)
                return base
            if v.t.kind == 4:
                if len(v.of) == 0:
                    return base
                if not (cs := base.is_.get('ctStruct')):
                    return None
                if not (fields := self.p.tryFieldsOf(v.t)):
                    return None
                for i in range(len(v.of)):
                    if (fIdx := fields.which(w.which[i].name)) is None:
                        self.aborted = True
                        return None
                    if not (ev := self.evalExpr(v.of[i])):
                        return None
                    _t_143 = ev
                    cs.fields[fIdx].set(_t_143)
                return base
        if wn := is_.get('vNew'):
            elemT = v.t.to()
            if len(wn.which) == 0 and len(v.of) == 1:
                val = self.evalExpr(v.of[0])
            elif len(wn.which) == 0 and len(v.of) == 0:
                val = self.zeroCtVal(elemT)
            else:
                wh = VWhole()
                wh.which.extend([_x.copy() for _x in wn.which])
                tmp = wh.kWhole().asValue(elemT, v.at)
                tmp.of.extend(v.of)
                val = self.evalExpr(tmp)
            if not (cv := val):
                return None
            slot = self.allocSlot(cv, False)
            return CtPtr(slot, [], False).ctPtrVal()
        if ctor := is_.get('vConstruct'):
            cArgs = []
            for arg in v.of:
                if not (av := self.evalExpr(arg)):
                    return None
                cArgs.append(av)
            return self.evalConstructCt(ctor, cArgs, v.t, v.at)
        if ctor := is_.get('vNewConstruct'):
            cArgs = []
            for arg in v.of:
                if not (av := self.evalExpr(arg)):
                    return None
                cArgs.append(av)
            if not (cv := self.evalConstructCt(ctor, cArgs, v.t.to(), v.at)):
                return None
            slot = self.allocSlot(cv, False)
            return CtPtr(slot, [], False).ctPtrVal()
        if cal := is_.get('vCall'):
            cArgs = []
            for arg in v.of:
                if not (av := self.evalExpr(arg)):
                    return None
                cArgs.append(av)
            id_ = cal.fn_.intrinsic
            if cal.fn_.foreign or id_ in (128, 129, 130, 131, 132):
                return self.evalIntrinsicCall(cal, cArgs, v.t, v.at)
            return self.evalInstance(cal, cArgs, None)
        if is_.tag == 'vThrough':
            if not (fv := self.evalExpr(v.of[0])):
                return None
            if not (fnInst := fv.is_.get('ctFn')):
                self.aborted = True
                return None
            cArgs = []
            for i in range(1, len(v.of)):
                if not (av := self.evalExpr(v.of[i])):
                    return None
                cArgs.append(av)
            return self.evalInstance(fnInst, cArgs, None)
        if blk := is_.get('vBlock'):
            defers = []
            ok = self.evalActs(blk.body, defers, None)
            di = len(defers)
            while di > 0 and ok and not self.aborted:
                di -= 1
                unused = []
                ok = self.evalActs(defers[di], unused, None)
            if not ok or self.aborted:
                return None
            if self.breaking is blk.label:
                got = orElse_2(None if self.breakVal is None else self.breakVal.copy(), CtVal(CtKind('ctUnit', ())))
                self.breaking = None
                self.breakVal = None
                return got
            if blk.label.want is nothing():
                return CtVal(CtKind('ctUnit', ()))
            self.aborted = True
            return None
        self.aborted = True
        return None

    def readPtr(self, ptr):
        if ptr.isNull or ptr.slot >= len(self.slots):
            self.aborted = True
            return None
        got = self.slots[ptr.slot].copy().readAtCt(ptr.path)
        if not got:
            self.aborted = True
        return got

    def findGot(self, told):
        i = len(self.gots)
        while i > 0:
            i -= 1
            if self.gots[i].told is told:
                return self.gots[i].val.copy().copyCt()
        return None

    def recordTrap(self, kind, msg):
        if self.trapKind == 0:
            self.trapKind = kind
            self.trapMsg = msg
        self.aborted = True

    def evalBinaryNum(self, op, na, nb, resT, at):
        if op in (b'/', b'%') and nb.isZero():
            self.recordTrap(2, b'a division by 0')
            return None
        if op in (b'<<', b'>>') and resT.kind == 0 and (nb.below or nb.size >= resT.count):
            self.recordTrap(3, filled_4(b'a shift by % of a %', [nb.said(), resT.said()]))
            return None
        if resT is boolean():
            try:
                bf = folded(op, na, nb, at, None)
            except Thrown_:
                self.aborted = True
                return None
            return bf.ctNumVal(resT)
        try:
            got = folded(op, na, nb, at, resT)
        except Thrown_:
            self.recordTrap(1, b'a number does not fit')
            return None
        if resT.kind == 0 and not resT.holds(got):
            self.recordTrap(1, filled_4(b'% is no %', [got.said(), resT.said()]))
            return None
        return got.ctNumVal(resT)

    def evalConstructCt(self, inst, args, madeT, at):
        if inst.fn_.foreign:
            id_ = inst.fn_.intrinsic
            if id_ == 111:
                if not (cn := args[0].is_.get('ctNum')):
                    self.aborted = True
                    return None
                return cn.n.ctNumVal(madeT)
            if id_ == 20:
                if (bytes_ := self.sliceToBytes(args[0].copy())) is None:
                    self.aborted = True
                    return None
                return ctBytesVal(bytes(bytes_), madeT)
            if id_ == 44:
                if not (cm := args[0].is_.get('ctMaybe')):
                    self.aborted = True
                    return None
                if not (ln := args[1].is_.get('ctNum')):
                    self.aborted = True
                    return None
                if cm.has:
                    if not (p := cm.val.is_.get('ctPtr')):
                        self.aborted = True
                        return None
                    ptr = p.copyPtr()
                else:
                    ptr = ctNullPtr()
                return self.makeSliceCt(madeT, ptr, to_u32(ln.n.size))
            self.aborted = True
            return None
        if not (z := self.zeroCtVal(madeT)):
            self.aborted = True
            return None
        dstSlot = self.allocSlot(z, False)
        fullArgs = []
        fullArgs.append(CtPtr(dstSlot, [], False).ctPtrVal())
        fullArgs.extend([_x.copy() for _x in args])
        _got_144 = self.evalInstance(inst, fullArgs, None)
        if _got_144 is None:
            return None
        _got_144
        return self.slots[dstSlot].copy().copyCt()

    def sliceToBytes(self, sliceVal):
        _got_145 = sliceVal.unpackSliceCt()
        if _got_145 is None:
            return None
        ptr, len_ = _got_145
        out = Buf_()
        for i in range(len_):
            if not (ep := ptr.offsetCtPtr(i)):
                return None
            if not (ev := self.readPtr(ep)):
                return None
            if not (cn := ev.is_.get('ctNum')):
                return None
            out.append(to_u8(cn.n.size))
        return out

    def evalInstance(self, inst, args, sink):
        if self.aborted or self.callDepth >= 64:
            self.aborted = True
            return None
        if not self.p.tryEnsureInst(inst):
            self.aborted = True
            return None
        self.p.ctfeState().ctfeEvaluatedInsts.add(inst.id_)
        self.callDepth += 1
        try:
            savedLocals = self.locals_
            savedGotsLen = len(self.gots)
            savedReturning = self.returning
            savedRetVal = None if self.retVal is None else self.retVal.copy()
            savedBreaking = self.breaking
            savedBreakVal = None if self.breakVal is None else self.breakVal.copy()
            try:
                self.locals_ = {}
                self.returning = False
                self.retVal = None
                self.breaking = None
                self.breakVal = None
                for i in range(len(args)):
                    if pv := inst.given(i):
                        slot = self.allocSlot(args[i].copy().copyCt(), False)
                        self.locals_[pv.id_] = slot
                defers = []
                ok = self.evalActs(inst.body, defers, sink)
                if ok and not self.aborted:
                    savedRet = self.returning
                    savedVal = None if self.retVal is None else self.retVal.copy()
                    savedStop = self.stopYield
                    self.returning = False
                    self.retVal = None
                    self.stopYield = False
                    di = len(defers)
                    while di > 0 and ok and not self.aborted:
                        di -= 1
                        unused = []
                        ok = self.evalActs(defers[di], unused, None)
                    self.returning = savedRet
                    self.retVal = savedVal
                    self.stopYield = savedStop
                if not ok or self.aborted or self.thrown:
                    out = None
                else:
                    if r := None if self.retVal is None else self.retVal.copy():
                        out = r
                    else:
                        out = CtVal(CtKind('ctUnit', ()))
                self.locals_ = savedLocals
                self.returning = savedReturning
                self.retVal = savedRetVal
                self.breaking = savedBreaking
                self.breakVal = savedBreakVal
                return out
            finally:
                del self.gots[savedGotsLen:]
        finally:
            self.callDepth -= 1

    def evalActs(self, acts, defers, sink):
        for i in range(len(acts)):
            if self.aborted or self.returning or self.breaking or self.thrown or self.stopYield:
                return not self.aborted
            self.steps += 1
            if self.steps > 100000:
                self.aborted = True
                return False
            is_ = acts[i].is_
            if s := is_.get('doLocal'):
                if v := s.value:
                    init = self.evalExpr(v)
                else:
                    init = self.zeroCtVal(s.named.t)
                if not (cv := init):
                    self.aborted = True
                    return False
                slot = self.allocSlot(cv.copyCt(), False)
                self.locals_[s.named.id_] = slot
            elif s := is_.get('doNames'):
                if not (vv := self.evalExpr(s.value)):
                    return False
                if not (tup := vv.is_.get('ctTuple')):
                    self.aborted = True
                    return False
                for j in range(len(s.named)):
                    slot = self.allocSlot(tup.items[j].copy().copyCt(), False)
                    self.locals_[s.named[j].id_] = slot
            elif s := is_.get('doAssign'):
                if (hitId := s.hitOf()) is not None:
                    self.coverHits.append(hitId)
                else:
                    if not (rhs := self.evalExpr(s.value)):
                        return False
                    if not (ptr := self.evalPlace(s.to)):
                        return False
                    if not self.writePtr(ptr, rhs):
                        return False
            elif s := is_.get('doChange'):
                if not (rhs := self.evalExpr(s.value)):
                    return False
                if not (ptr := self.evalPlace(s.to)):
                    return False
                if not (cur := self.readPtr(ptr)):
                    return False
                if not (ca := cur.is_.get('ctNum')):
                    self.aborted = True
                    return False
                if not (cb := rhs.is_.get('ctNum')):
                    self.aborted = True
                    return False
                if not (next_ := self.evalBinaryNum(s.op, ca.n, cb.n, s.to.t, acts[i].at)):
                    return False
                if not self.writePtr(ptr, next_):
                    return False
            elif s := is_.get('doSay'):
                _got_146 = self.evalExpr(s.value)
                if _got_146 is None:
                    return False
                _got_146
            elif s := is_.get('doIf'):
                if not (tv := self.evalExpr(s.test)):
                    return False
                if named := s.named:
                    if not (cm := tv.is_.get('ctMaybe')):
                        self.aborted = True
                        return False
                    if cm.has:
                        slot = self.allocSlot(cm.val.copy().copyCt(), False)
                        self.locals_[named.id_] = slot
                        if not self.evalActs(s.then, defers, sink):
                            return False
                    elif not self.evalActs(s.other, defers, sink):
                        return False
                else:
                    if not (cn := tv.is_.get('ctNum')):
                        self.aborted = True
                        return False
                    branch = s.then if not cn.n.isZero() else s.other
                    if not self.evalActs(branch, defers, sink):
                        return False
            elif s := is_.get('doLoop'):
                _out_147 = False
                while True:
                    while not self.aborted:
                        self.steps += 1
                        if self.steps > 100000:
                            self.aborted = True
                            return False
                        if testExpr := s.test:
                            if not (tv := self.evalExpr(testExpr)):
                                return False
                            if not (cn := tv.is_.get('ctNum')):
                                self.aborted = True
                                return False
                            if cn.n.isZero():
                                _out_147 = True
                                break
                        if not self.evalActs(s.body, defers, sink):
                            return False
                        if self.returning or self.breaking or self.thrown or self.stopYield:
                            _out_147 = True
                            break
                    if _out_147:
                        break
                    break
            elif s := is_.get('doStep'):
                if not self.evalActs(s.body, defers, sink):
                    return False
                if not self.aborted and not self.returning and not self.breaking and not self.thrown and not self.stopYield and not self.evalActs(s.steps, defers, sink):
                    return False
            elif s := is_.get('doBlock'):
                if not self.evalActs(s.body, defers, sink):
                    return False
                if (lbl := s.label) and self.breaking is lbl:
                    self.breaking = None
                    self.breakVal = None
            elif s := is_.get('doBreak'):
                if v := s.value:
                    bv = self.evalExpr(v)
                else:
                    bv = CtVal(CtKind('ctUnit', ()))
                if not (val := bv):
                    return False
                self.breaking = s.label
                self.breakVal = val
            elif s := is_.get('doReturn'):
                if s.thrown:
                    self.aborted = True
                    return False
                if v := s.value:
                    rv = self.evalExpr(v)
                else:
                    rv = CtVal(CtKind('ctUnit', ()))
                if not (val := rv):
                    return False
                self.returning = True
                self.retVal = val
            elif s := is_.get('doTail'):
                if not (val := self.evalExpr(s.value)):
                    return False
                self.returning = True
                self.retVal = val
            elif s := is_.get('doDefer'):
                defers.append(s.body)
            elif s := is_.get('doYield'):
                if not (ys := sink):
                    self.aborted = True
                    return False
                if not (yv := self.evalExpr(s.value)):
                    return False
                genLocals = self.locals_
                genRet = self.returning
                genRetVal = None if self.retVal is None else self.retVal.copy()
                genBrk = self.breaking
                genBrkVal = None if self.breakVal is None else self.breakVal.copy()
                genStop = self.stopYield
                self.locals_ = ys.callerLocals
                self.returning = False
                self.retVal = None
                self.breaking = None
                self.breakVal = None
                self.stopYield = False
                ok = self.runEachStep(ys.named, ys.body, yv, ys.outerSink)
                ys.callerLocals = self.locals_
                ys.callerReturning = self.returning
                ys.callerRetVal = None if self.retVal is None else self.retVal.copy()
                ys.callerBreaking = self.breaking
                ys.callerBreakVal = None if self.breakVal is None else self.breakVal.copy()
                ys.callerStopped = self.stopYield
                self.locals_ = genLocals
                self.returning = genRet
                self.retVal = genRetVal
                self.breaking = genBrk
                self.breakVal = genBrkVal
                self.stopYield = genStop
                if not ok:
                    return False
                if ys.callerReturning or ys.callerBreaking or ys.callerStopped or self.thrown:
                    self.stopYield = True
            elif s := is_.get('doEach'):
                if not self.evalEach(s, sink):
                    return False
            elif s := is_.get('doOtherwise'):
                if not (tv := self.evalExpr(s.value)):
                    return False
                if not (cm := tv.is_.get('ctMaybe')):
                    self.aborted = True
                    return False
                if not cm.has:
                    if not self.evalActs(s.body, defers, sink):
                        return False
                elif th := None if s.then is None else s.then.copy():
                    prevLen = len(self.gots)
                    self.gots.append(CtGotPair(s.told, cm.val.copy().copyCt()))
                    okTh = self.evalActs([th], defers, sink)
                    del self.gots[prevLen:]
                    if not okTh:
                        return False
                else:
                    self.gots.append(CtGotPair(s.told, cm.val.copy().copyCt()))
            else:
                self.aborted = True
                return False
        return not self.aborted

    def writePtr(self, ptr, next_):
        if ptr.isNull or ptr.slot >= len(self.slots) or self.readOnly[ptr.slot]:
            self.aborted = True
            return False
        if not (updated := self.slots[ptr.slot].copy().writeAtCt(ptr.path, next_)):
            self.aborted = True
            return False
        _t_148 = updated
        self.slots[ptr.slot].set(_t_148)
        return True

    def runEachStep(self, named, body, item, sink):
        if not self.bindEachVars(named, item):
            return False
        defers = []
        if not self.evalActs(body, defers, sink):
            return False
        di = len(defers)
        while di > 0:
            di -= 1
            unused = []
            if not self.evalActs(defers[di], unused, None):
                return False
        return True

    def bindEachVars(self, named, item):
        if len(named) == 1:
            slot = self.allocSlot(item.copy().copyCt(), False)
            self.locals_[named[0].id_] = slot
            return True
        if not (tup := item.is_.get('ctTuple')):
            self.aborted = True
            return False
        if len(tup.items) != len(named):
            self.aborted = True
            return False
        for i in range(len(named)):
            slot = self.allocSlot(tup.items[i].copy().copyCt(), False)
            self.locals_[named[i].id_] = slot
        return True

    def evalEach(self, s, outerSink):
        ofT = s.of.t
        if ofT.kind == 8:
            if not (av := self.evalExpr(s.of)):
                return False
            if not (ca := av.is_.get('ctArray')):
                self.aborted = True
                return False
            for item in ca.items:
                if not self.runEachStep(s.named, s.body, item, outerSink):
                    return False
                if self.returning or self.breaking or self.thrown or self.stopYield:
                    return True
            return True
        if ofT.isSlice():
            if not (sv := self.evalExpr(s.of)):
                return False
            _got_149 = sv.unpackSliceCt()
            if _got_149 is None:
                self.aborted = True
                return False
            ptr, len_ = _got_149
            for i in range(len_):
                if not (ep := ptr.offsetCtPtr(i)):
                    self.aborted = True
                    return False
                if not (item := self.readPtr(ep)):
                    return False
                if not self.runEachStep(s.named, s.body, item, outerSink):
                    return False
                if self.returning or self.breaking or self.thrown or self.stopYield:
                    return True
            return True
        if lat := s.of.is_.get('vLater'):
            callVal = lat.call
        else:
            callVal = s.of
        if not (cal := callVal.is_.get('vCall')):
            self.aborted = True
            return False
        cArgs = []
        for arg in callVal.of:
            if not (av := self.evalExpr(arg)):
                return False
            cArgs.append(av)
        if cal.fn_.foreign:
            id_ = cal.fn_.intrinsic
            if id_ == 112:
                elemT = callVal.t.of[0]
                while True:
                    if len(cArgs) == 1:
                        if not (c0 := cArgs[0].is_.get('ctNum')):
                            self.aborted = True
                            return False
                        _gives_150 = (Num(False, 0), c0.n)
                        break
                    if not (c0 := cArgs[0].is_.get('ctNum')):
                        self.aborted = True
                        return False
                    if not (c1 := cArgs[1].is_.get('ctNum')):
                        self.aborted = True
                        return False
                    _gives_150 = (c0.n, c1.n)
                    break
                lo, hi = _gives_150
                cur = lo
                while cur.isLess(hi):
                    self.steps += 1
                    if self.steps > 100000:
                        self.aborted = True
                        return False
                    item = cur.ctNumVal(elemT)
                    if not self.runEachStep(s.named, s.body, item, outerSink):
                        return False
                    if self.returning or self.breaking or self.thrown or self.stopYield:
                        return True
                    if not (next_ := cur.plus(Num(False, 1))):
                        self.aborted = True
                        return False
                    cur = next_
                return True
            if id_ == 50:
                _got_151 = cArgs[0].copy().unpackSliceCt()
                if _got_151 is None:
                    self.aborted = True
                    return False
                ptr, len_ = _got_151
                for i in range(len_):
                    if not (ep := ptr.offsetCtPtr(i)):
                        self.aborted = True
                        return False
                    if not (item := self.readPtr(ep)):
                        return False
                    if not self.runEachStep(s.named, s.body, item, outerSink):
                        return False
                    if self.returning or self.breaking or self.thrown or self.stopYield:
                        return True
                return True
            if id_ == 73:
                if not (vPtr := cArgs[0].is_.get('ctPtr')):
                    self.aborted = True
                    return False
                if not (vv := self.readPtr(vPtr)):
                    return False
                if not (cv := vv.is_.get('ctVec')):
                    self.aborted = True
                    return False
                for item in cv.items:
                    if not self.runEachStep(s.named, s.body, item, outerSink):
                        return False
                    if self.returning or self.breaking or self.thrown or self.stopYield:
                        return True
                return True
            self.aborted = True
            return False
        sink = CtYieldSink(named=s.named, body=s.body, callerLocals=self.locals_, outerSink=outerSink)
        savedStop = self.stopYield
        self.stopYield = False
        self.evalInstance(cal, cArgs, sink)
        self.locals_ = sink.callerLocals
        self.stopYield = savedStop or sink.callerStopped
        if sink.callerReturning:
            self.returning = True
            self.retVal = None if sink.callerRetVal is None else sink.callerRetVal.copy()
        if sink.callerBreaking:
            self.breaking = sink.callerBreaking
            self.breakVal = None if sink.callerBreakVal is None else sink.callerBreakVal.copy()
        return not self.aborted

    def evalIntrinsicCall(self, inst, args, resT, at):
        id_ = inst.fn_.intrinsic
        if id_ == 128:
            self.recordTrap(1, b'a number does not fit')
            return None
        if id_ == 129:
            self.recordTrap(2, b'a division by 0')
            return None
        if id_ == 130:
            self.recordTrap(3, b'a shift by more than there is')
            return None
        if id_ == 131:
            if len(args) == 2 and (a0 := args[0].is_.get('ctNum')) and (a1 := args[1].is_.get('ctNum')):
                self.recordTrap(4, filled_4(b'% of %', [a0.n.said(), a1.n.said()]))
                return None
            self.recordTrap(4, b'index out of bounds')
            return None
        if id_ == 132:
            return CtVal(CtKind('ctUnit', ()))
        if id_ == 109:
            if (a := args[0].is_.get('ctNum')) and (b := args[1].is_.get('ctNum')):
                return num(a.n.same(b.n)).ctNumVal(boolean())
            if (a := args[0].is_.get('ctBig')) and (b := args[1].is_.get('ctBig')):
                return num(a.val.copy().same(b.val.copy())).ctNumVal(boolean())
            if (a := args[0].is_.get('ctPtr')) and (b := args[1].is_.get('ctPtr')):
                return num(a.ctPtrSame(b)).ctNumVal(boolean())
            if (a := args[0].is_.get('ctMaybe')) and (b := args[1].is_.get('ctMaybe')):
                if not a.has and not b.has:
                    return Num(False, 1).ctNumVal(boolean())
                if a.has != b.has:
                    return Num(False, 0).ctNumVal(boolean())
                if (pa := a.val.is_.get('ctPtr')) and (pb := b.val.is_.get('ctPtr')):
                    return num(pa.ctPtrSame(pb)).ctNumVal(boolean())
            self.aborted = True
            return None
        if id_ == 110:
            if (a := args[0].is_.get('ctNum')) and (b := args[1].is_.get('ctNum')):
                if a.n.isLess(b.n):
                    r = Num(True, 1)
                elif b.n.isLess(a.n):
                    r = Num(False, 1)
                else:
                    r = Num(False, 0)
                return r.ctNumVal(int_(2))
            if (a := args[0].is_.get('ctBig')) and (b := args[1].is_.get('ctBig')):
                cmpVal = a.val.copy().compare(b.val.copy())
                if cmpVal < 0:
                    r = Num(True, 1)
                elif cmpVal > 0:
                    r = Num(False, 1)
                else:
                    r = Num(False, 0)
                return r.ctNumVal(int_(2))
            self.aborted = True
            return None
        if id_ in (94, 95, 96):
            if not (a := args[0].is_.get('ctNum')):
                self.aborted = True
                return None
            if not (b := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            if id_ == 94:
                raw = (a.n.bitsOf() + b.n.bitsOf()) & 18446744073709551615
            elif id_ == 95:
                raw = (a.n.bitsOf() - b.n.bitsOf()) & 18446744073709551615
            else:
                raw = (a.n.bitsOf() * b.n.bitsOf()) & 18446744073709551615
            return resT.wrapped(num_2(raw)).ctNumVal(resT)
        if id_ in (91, 92):
            if not (a := args[0].is_.get('ctNum')):
                self.aborted = True
                return None
            if not (b := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            takeA = a.n.isLess(b.n) if id_ == 91 else b.n.isLess(a.n)
            return (a.n if takeA else b.n).ctNumVal(resT)
        if id_ == 11:
            if not (p1 := args[0].is_.get('ctPtr')):
                self.aborted = True
                return None
            if not (p2 := args[1].is_.get('ctPtr')):
                self.aborted = True
                return None
            if not (v1 := self.readPtr(p1)):
                return None
            if not (v2 := self.readPtr(p2)):
                return None
            if not self.writePtr(p1, v2) or not self.writePtr(p2, v1):
                return None
            return CtVal(CtKind('ctUnit', ()))
        if id_ == 12:
            _got_152 = args[0].copy().unpackSliceCt()
            if _got_152 is None:
                self.aborted = True
                return None
            dPtr, dLen = _got_152
            _got_153 = args[1].copy().unpackSliceCt()
            if _got_153 is None:
                self.aborted = True
                return None
            sPtr, sLen = _got_153
            n = min(dLen, sLen)
            vals = []
            for i in range(n):
                if not (sp := sPtr.offsetCtPtr(i)):
                    self.aborted = True
                    return None
                if not (sv := self.readPtr(sp)):
                    return None
                vals.append(sv)
            for i in range(n):
                if not (dp := dPtr.offsetCtPtr(i)):
                    self.aborted = True
                    return None
                if not self.writePtr(dp, vals[i].copy()):
                    return None
            return CtVal(CtKind('ctUnit', ()))
        if id_ == 15:
            if not (p := args[0].is_.get('ctPtr')):
                self.aborted = True
                return None
            if not (off := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            if not (ep := p.offsetCtPtr(to_u32(off.n.size))):
                self.aborted = True
                return None
            return ep.ctPtrVal()
        if id_ == 16:
            if not (fPtr := args[0].is_.get('ctPtr')):
                self.aborted = True
                return None
            if not (fv := self.readPtr(fPtr)):
                return None
            if not (cf := fv.is_.get('ctFam')):
                self.aborted = True
                return None
            if cf.empty:
                return CtKind('ctMaybe', CtMaybe(t=resT, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
            hp = CtPtr(cf.headSlot, [], False)
            return CtKind('ctMaybe', CtMaybe(t=resT, has=True, val=hp.ctPtrVal())).ctVal()
        if id_ == 17:
            if not (fPtr := args[0].is_.get('ctPtr')):
                self.aborted = True
                return None
            if not (fv := self.readPtr(fPtr)):
                return None
            if not (cf := fv.is_.get('ctFam')):
                self.aborted = True
                return None
            if not (cnt := args[2].is_.get('ctNum')):
                self.aborted = True
                return None
            n = to_u32(cnt.n.size)
            if n == 0:
                return self.makeSliceCt(resT, ctNullPtr(), 0)
            if cf.empty or n > cf.count:
                self.aborted = True
                return None
            path = []
            path.append(CtStep(1, 0))
            return self.makeSliceCt(resT, CtPtr(cf.itemsSlot, path, False), n)
        if id_ in (18, 19):
            if not (fPtr := args[0].is_.get('ctPtr')):
                self.aborted = True
                return None
            if not (fv := self.readPtr(fPtr)):
                return None
            if not (oldFam := fv.is_.get('ctFam')):
                self.aborted = True
                return None
            if not (hadN := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            if not (cntN := args[2].is_.get('ctNum')):
                self.aborted = True
                return None
            had = to_u32(hadN.n.size)
            count = to_u32(cntN.n.size)
            if id_ == 18 and count == 0:
                emptyFam = CtKind('ctFam', CtFam(t=oldFam.t, headSlot=0, itemsSlot=0, count=0, empty=True)).ctVal()
                if not self.writePtr(fPtr, emptyFam):
                    return None
                return CtVal(CtKind('ctUnit', ()))
            if self.steps > 100000 or count > 65536 or count > 100000 - self.steps:
                self.aborted = True
                return None
            self.steps += count
            headT = oldFam.t.of[0]
            elemT = oldFam.t.of[1]
            newHead = self.slots[oldFam.headSlot].copy().copyCt() if not oldFam.empty else self.zeroCtVal(headT)
            if not (headVal := newHead):
                self.aborted = True
                return None
            if not (elemZero := self.zeroCtVal(elemT)):
                self.aborted = True
                return None
            newItems = []
            copyN = min(min(had, count), oldFam.count) if not oldFam.empty else 0
            if copyN > 0:
                if not (oldArr := self.slots[oldFam.itemsSlot].is_.get('ctArray')):
                    self.aborted = True
                    return None
                for i in range(copyN):
                    newItems.append(oldArr.items[i].copy().copyCt())
            for _u_154 in range(copyN, count):
                newItems.append(elemZero.copy().copyCt())
            itemsVal = CtKind('ctArray', CtArray(t=elemT.array(count), items=newItems.copy())).ctVal()
            hSlot = self.allocSlot(headVal, False)
            iSlot = self.allocSlot(itemsVal, False)
            newFam = CtKind('ctFam', CtFam(t=oldFam.t, headSlot=hSlot, itemsSlot=iSlot, count=count, empty=False)).ctVal()
            if not self.writePtr(fPtr, newFam):
                return None
            if id_ == 19:
                return CtPtr(hSlot, [], False).ctPtrVal()
            return CtVal(CtKind('ctUnit', ()))
        if id_ == 21:
            if not (s := args[0].is_.get('ctBytes')):
                self.aborted = True
                return None
            return num_1(len(s.data)).ctNumVal(int_(6))
        if id_ == 22:
            if not (s := args[0].is_.get('ctBytes')):
                self.aborted = True
                return None
            return self.bytesToSliceCt(s.data, resT)
        if id_ == 23:
            if not (s := args[0].is_.get('ctBytes')):
                self.aborted = True
                return None
            if s2 := args[1].is_.get('ctBytes'):
                return num(s.data == s2.data).ctNumVal(boolean())
            if (b2 := self.sliceToBytes(args[1].copy())) is None:
                self.aborted = True
                return None
            return num(s.data == b2).ctNumVal(boolean())
        if id_ == 45:
            _got_155 = args[0].copy().unpackSliceCt()
            if _got_155 is None:
                self.aborted = True
                return None
            _u_156, len_ = _got_155
            return num_1(len_).ctNumVal(int_(6))
        if id_ == 46:
            _got_157 = args[0].copy().unpackSliceCt()
            if _got_157 is None:
                self.aborted = True
                return None
            ptr, _u_158 = _got_157
            if ptr.isNull:
                return CtKind('ctMaybe', CtMaybe(t=resT, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
            return CtKind('ctMaybe', CtMaybe(t=resT, has=True, val=ptr.ctPtrVal())).ctVal()
        if id_ == 47:
            _got_159 = args[0].copy().unpackSliceCt()
            if _got_159 is None:
                self.aborted = True
                return None
            ptr, len_ = _got_159
            if not (offN := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            if not (cntN := args[2].is_.get('ctNum')):
                self.aborted = True
                return None
            off = to_u32(offN.n.size)
            cnt = to_u32(cntN.n.size)
            if off > len_ or cnt > len_ - off:
                self.recordTrap(4, filled_4(b'% of %', [num_1((off + cnt) & 4294967295).said(), num_1(len_).said()]))
                return None
            if cnt == 0:
                return self.makeSliceCt(resT, ctNullPtr(), 0)
            if not (ep := ptr.offsetCtPtr(off)):
                self.aborted = True
                return None
            return self.makeSliceCt(resT, ep, cnt)
        if id_ == 48:
            _got_160 = args[0].copy().unpackSliceCt()
            if _got_160 is None:
                self.aborted = True
                return None
            ptr, len_ = _got_160
            if not (offN := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            off = to_u32(offN.n.size)
            if off > len_:
                self.recordTrap(4, filled_4(b'% of %', [num_1(off).said(), num_1(len_).said()]))
                return None
            cnt = len_ - off
            if cnt == 0:
                return self.makeSliceCt(resT, ctNullPtr(), 0)
            if not (ep := ptr.offsetCtPtr(off)):
                self.aborted = True
                return None
            return self.makeSliceCt(resT, ep, cnt)
        if id_ == 49:
            _got_161 = args[0].copy().unpackSliceCt()
            if _got_161 is None:
                self.aborted = True
                return None
            ptr, len_ = _got_161
            return self.makeSliceCt(resT, ptr, len_)
        if id_ in (51, 52, 53):
            if (b1 := self.sliceToBytes(args[0].copy())) is None:
                self.aborted = True
                return None
            if (b2 := self.sliceToBytes(args[1].copy())) is None:
                self.aborted = True
                return None
            if id_ == 51:
                ok = b1 == b2
            elif id_ == 52:
                ok = begins(b1, b2)
            else:
                ok = b1.endswith(bytes(b2))
            return num(ok).ctNumVal(boolean())
        if id_ == 54:
            if (b1 := self.sliceToBytes(args[0].copy())) is None:
                self.aborted = True
                return None
            if not (ch := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            return num(to_u8(ch.n.size) in b1).ctNumVal(boolean())
        if id_ == 25:
            if not (cn := args[0].is_.get('ctNum')):
                self.aborted = True
                return None
            return BigInt.make(cn.n.size).ctBigVal(resT)
        if id_ == 26:
            if not (cn := args[0].is_.get('ctNum')):
                self.aborted = True
                return None
            iv = signed_(cn.n.bitsOf(), 64)
            return BigInt.make_2(iv).ctBigVal(resT)
        if id_ == 27:
            if not (bg := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            maxU = BigInt.make(18446744073709551615)
            if bg.val.copy().compare(BigInt()) < 0 or bg.val.copy().compare(maxU) > 0:
                return CtKind('ctMaybe', CtMaybe(t=resT, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
            return CtKind('ctMaybe', CtMaybe(t=resT, has=True, val=num_2(to_u64(bg.val.copy())).ctNumVal(int_(7)))).ctVal()
        if id_ == 28:
            if not (bg := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            minI = BigInt.make_2(-9223372036854775808)
            maxI = BigInt.make_2(9223372036854775807)
            if bg.val.copy().compare(minI) < 0 or bg.val.copy().compare(maxI) > 0:
                return CtKind('ctMaybe', CtMaybe(t=resT, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
            iv = to_i64(bg.val.copy())
            nVal = signed(True, (0 - (iv & 18446744073709551615)) & 18446744073709551615) if iv < 0 else num_2(to_u64_2(iv))
            return CtKind('ctMaybe', CtMaybe(t=resT, has=True, val=nVal.ctNumVal(int_(3)))).ctVal()
        if id_ == 29:
            if not (bg := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            return bg.val.copy().neg().ctBigVal(resT)
        if id_ == 30:
            if not (bg := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            return bg.val.copy().bitNot().ctBigVal(resT)
        if id_ in (31, 32, 33, 34, 35, 36, 37, 38):
            if not (a := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            if not (b := args[1].is_.get('ctBig')):
                self.aborted = True
                return None
            if id_ in (34, 35) and b.val.copy().same(BigInt()):
                self.recordTrap(2, b'a division by 0')
                return None
            if id_ == 31:
                out = a.val.copy().add(b.val.copy())
            elif id_ == 32:
                out = a.val.copy().sub(b.val.copy())
            elif id_ == 33:
                out = a.val.copy().mul(b.val.copy())
            elif id_ == 34:
                out = a.val.copy().div(b.val.copy())
            elif id_ == 35:
                out = a.val.copy().rem(b.val.copy())
            elif id_ == 36:
                out = a.val.copy().bitAnd(b.val.copy())
            elif id_ == 37:
                out = a.val.copy().bitOr(b.val.copy())
            else:
                out = a.val.copy().bitXor(b.val.copy())
            return out.ctBigVal(resT)
        if id_ in (39, 40):
            if not (a := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            if not (bits := args[1].is_.get('ctNum')):
                self.aborted = True
                return None
            by = to_u32(bits.n.size)
            if by > 1073741823:
                self.recordTrap(3, b'a shift by more than there is')
                return None
            out = a.val.copy().shl(by) if id_ == 39 else a.val.copy().shr(by)
            return out.ctBigVal(resT)
        if id_ == 41:
            if not (a := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            if not (b := args[1].is_.get('ctBig')):
                self.aborted = True
                return None
            cmpVal = a.val.copy().compare(b.val.copy())
            if cmpVal < 0:
                r = Num(True, 1)
            elif cmpVal > 0:
                r = Num(False, 1)
            else:
                r = Num(False, 0)
            return r.ctNumVal(int_(2))
        if id_ == 42:
            if not (bg := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            return num_1(bg.val.copy().hash_()).ctNumVal(int_(6))
        if id_ == 43:
            if not (bg := args[0].is_.get('ctBig')):
                self.aborted = True
                return None
            return ctBytesVal(bg.val.copy().toStr(), resT)
        if id_ in (58, 62, 63, 64, 66, 68, 69, 60):
            if not (vPtr := args[0].is_.get('ctPtr')):
                self.aborted = True
                return None
            if not (vv := self.readPtr(vPtr)):
                return None
            if not (cv := vv.is_.get('ctVec')):
                self.aborted = True
                return None
            elemT = cv.t.of[0]
            if id_ == 58:
                return num_1(len(cv.items)).ctNumVal(int_(6))
            if id_ == 69:
                cv.items.clear()
                if not self.writePtr(vPtr, vv.copy()):
                    return None
                return CtVal(CtKind('ctUnit', ()))
            if id_ == 63:
                if len(cv.items) >= 65536:
                    self.aborted = True
                    return None
                cv.items.append(args[1].copy().copyCt())
                if not self.writePtr(vPtr, vv.copy()):
                    return None
                return CtVal(CtKind('ctUnit', ()))
            if id_ == 64:
                if len(cv.items) == 0:
                    return CtKind('ctMaybe', CtMaybe(t=resT, has=False, val=CtVal(CtKind('ctUnit', ())))).ctVal()
                if not (last := pop_(cv.items)):
                    return None
                if not self.writePtr(vPtr, vv.copy()):
                    return None
                return CtKind('ctMaybe', CtMaybe(t=resT, has=True, val=last)).ctVal()
            if id_ in (66, 68):
                if not (cntN := args[1].is_.get('ctNum')):
                    self.aborted = True
                    return None
                n = to_u32(cntN.n.size)
                if id_ == 68:
                    if n < len(cv.items):
                        del cv.items[n:]
                elif n < len(cv.items):
                    del cv.items[n:]
                elif n > len(cv.items):
                    grow = n - len(cv.items)
                    if self.steps > 100000 or n > 65536 or grow > 100000 - self.steps:
                        self.aborted = True
                        return None
                    self.steps += grow
                    if not (z := self.zeroCtVal(elemT)):
                        self.aborted = True
                        return None
                    for _u_162 in range(len(cv.items), n):
                        cv.items.append(z.copy().copyCt())
                if not self.writePtr(vPtr, vv):
                    return None
                return CtVal(CtKind('ctUnit', ()))
            if id_ == 62:
                if not (idxN := args[1].is_.get('ctNum')):
                    self.aborted = True
                    return None
                idx = to_u32(idxN.n.size)
                if idx >= len(cv.items):
                    self.recordTrap(4, filled_4(b'% of %', [idxN.n.said(), num_1(len(cv.items)).said()]))
                    return None
                if resT.changes:
                    self.aborted = True
                    return None
                tmpSlot = self.allocSlot(cv.items[idx].copy().copyCt(), True)
                return CtPtr(tmpSlot, [], False).ctPtrVal()
            if id_ == 60:
                if resT.sliceMut():
                    self.aborted = True
                    return None
                n = len(cv.items)
                if n == 0:
                    return self.makeSliceCt(resT, ctNullPtr(), 0)
                xs = []
                for it in cv.items:
                    xs.append(it.copyCt())
                arrVal = CtKind('ctArray', CtArray(t=elemT.array(n), items=xs.copy())).ctVal()
                aSlot = self.allocSlot(arrVal, True)
                path = []
                path.append(CtStep(1, 0))
                return self.makeSliceCt(resT, CtPtr(aSlot, path, False), n)
        self.aborted = True
        return None

    def ctToValue(self, val, at):
        if val.is_.tag == 'ctUnit':
            return Kind('vUnit', ()).asValue(nothing(), at)
        elif t := val.is_.get('ctNull'):
            return Kind('vNull', ()).asValue(t, at)
        elif cn := val.is_.get('ctNum'):
            return cn.n.constant(cn.t, at)
        elif cb := val.is_.get('ctBytes'):
            if cb.t.isSlice():
                return kEmbed(cb.data).asValue(cb.t, at)
            return kText(cb.data).asValue(cb.t, at)
        elif bg := val.is_.get('ctBig'):
            return VBig(val=bg.val.copy()).kBig().asValue(bg.t, at)
        elif val.is_.tag == 'ctPtr':
            return None
        elif val.is_.tag == 'ctSpan':
            return None
        elif val.is_.tag == 'ctVec':
            return None
        elif fnInst := val.is_.get('ctFn'):
            fnT = fnInst.result.function(fnInst.params, fnInst.throws_)
            return fnInst.kFunction().asValue(fnT, at)
        elif cm := val.is_.get('ctMaybe'):
            if not cm.has:
                return Kind('vNull', ()).asValue(cm.t, at)
            if not (inner := self.ctToValue(cm.val.copy(), at)):
                return None
            return Kind('vAs', ()).asValue(cm.t, at).with_(inner)
        elif ct := val.is_.get('ctTuple'):
            out = Kind('vTuple', ()).asValue(ct.t, at)
            for item in ct.items:
                if not (iv := self.ctToValue(item, at)):
                    return None
                out.of.append(iv)
            return out
        elif ca := val.is_.get('ctArray'):
            out = Kind('vList', ()).asValue(ca.t, at)
            for item in ca.items:
                if not (iv := self.ctToValue(item, at)):
                    return None
                out.of.append(iv)
            return out
        elif cu := val.is_.get('ctUnion'):
            if not (fields := self.p.tryFieldsOf(cu.t)):
                return None
            if cu.tag >= len(fields.names):
                return None
            if not (pay := self.ctToValue(cu.payload.copy(), at)):
                return None
            wh = VWhole()
            wh.which.append(Which(fields.names[cu.tag], cu.tag))
            return wh.kWhole().asValue(cu.t, at).with_(pay)
        elif cf := val.is_.get('ctFam'):
            if cf.empty:
                return VFam(head=None, items=[]).kFam().asValue(cf.t, at)
            return None
        elif cs := val.is_.get('ctStruct'):
            if cs.t.isSlice():
                if cs.t.to() is int_(4) and not cs.t.sliceMut():
                    if (bytes_ := self.sliceToBytes(val)) is None:
                        return None
                    return kEmbed(bytes(bytes_)).asValue(cs.t, at)
                return None
            if self.p.typeIntrinsic(cs.t) == 1 and len(cs.fields) == 1:
                if not (cf := cs.fields[0].is_.get('ctFam')):
                    return None
                if cf.empty:
                    return Kind('vText', b'').asValue(cs.t, at)
                if not (arr := self.slots[cf.itemsSlot].is_.get('ctArray')):
                    return None
                bytes_ = Buf_()
                for i in range(cf.count):
                    if not (cn := arr.items[i].is_.get('ctNum')):
                        return None
                    bytes_.append(to_u8(cn.n.size))
                return kText(bytes(bytes_)).asValue(cs.t, at)
            out = Kind('vMake', ()).asValue(cs.t, at)
            for fv in cs.fields:
                if not (iv := self.ctToValue(fv, at)):
                    return None
                out.of.append(iv)
            return out
        while True:
            pass


class CtVal(Struct_):
    _f = {'is_': lambda: CtKind()}
    _vals = {'is_': 0}

    def retypeCt(self, t):
        if n := self.is_.get('ctNum'):
            return n.n.ctNumVal(t)
        if b := self.is_.get('ctBytes'):
            return ctBytesVal(b.data, t)
        if bg := self.is_.get('ctBig'):
            return bg.val.copy().ctBigVal(t)
        if self.is_.tag == 'ctStruct':
            copied = self.copy().copyCt()
            if s2 := copied.is_.get('ctStruct'):
                s2.t = t
            return copied
        return self.copyCt()

    def copyCt(self):
        if self.is_.tag == 'ctUnit':
            return self
        elif self.is_.tag == 'ctNull':
            return self
        elif self.is_.tag == 'ctNum':
            return self
        elif self.is_.tag == 'ctBytes':
            return self
        elif self.is_.tag == 'ctBig':
            return self
        elif p := self.is_.get('ctPtr'):
            return p.copyPtr().ctPtrVal()
        elif cs := self.is_.get('ctStruct'):
            fs = []
            for x in cs.fields:
                fs.append(x.copyCt())
            return CtKind('ctStruct', CtStruct(t=cs.t, fields=fs)).ctVal()
        elif ct := self.is_.get('ctTuple'):
            xs = []
            for x in ct.items:
                xs.append(x.copyCt())
            return CtKind('ctTuple', CtTuple(t=ct.t, items=xs)).ctVal()
        elif ca := self.is_.get('ctArray'):
            xs = []
            for x in ca.items:
                xs.append(x.copyCt())
            return CtKind('ctArray', CtArray(t=ca.t, items=xs)).ctVal()
        elif cu := self.is_.get('ctUnion'):
            return CtKind('ctUnion', CtUnion(t=cu.t, tag=cu.tag, payload=cu.payload.copy().copyCt())).ctVal()
        elif cm := self.is_.get('ctMaybe'):
            inner = cm.val.copy().copyCt() if cm.has else CtVal(CtKind('ctUnit', ()))
            return CtKind('ctMaybe', CtMaybe(t=cm.t, has=cm.has, val=inner)).ctVal()
        elif cf := self.is_.get('ctFam'):
            return CtKind('ctFam', CtFam(t=cf.t, headSlot=cf.headSlot, itemsSlot=cf.itemsSlot, count=cf.count, empty=cf.empty)).ctVal()
        elif sp := self.is_.get('ctSpan'):
            return CtKind('ctSpan', CtSpan(t=sp.t, ptr=sp.ptr.copyPtr(), len_=sp.len_)).ctVal()
        elif cv := self.is_.get('ctVec'):
            xs = []
            for x in cv.items:
                xs.append(x.copyCt())
            return CtKind('ctVec', CtVec(t=cv.t, items=xs)).ctVal()
        return self

    def readAtCt(self, path):
        if len(path) == 0:
            return self.copyCt()
        st = path[0].copy()
        rest = rest_(path, 1)
        if st.kind == 0:
            if cs := self.is_.get('ctStruct'):
                if st.idx >= len(cs.fields):
                    return None
                return cs.fields[st.idx].copy().readAtCt(rest)
            if ct := self.is_.get('ctTuple'):
                if st.idx >= len(ct.items):
                    return None
                return ct.items[st.idx].copy().readAtCt(rest)
            return None
        if ca := self.is_.get('ctArray'):
            if st.idx >= len(ca.items):
                return None
            return ca.items[st.idx].copy().readAtCt(rest)
        return None

    def unpackSliceCt(self):
        if sp := self.is_.get('ctSpan'):
            return (sp.ptr.copyPtr(), sp.len_)
        if (cs := self.is_.get('ctStruct')) and len(cs.fields) == 2:
            if not (cm := cs.fields[0].is_.get('ctMaybe')):
                return None
            if not (ln := cs.fields[1].is_.get('ctNum')):
                return None
            if not cm.has:
                return (ctNullPtr(), to_u32(ln.n.size))
            if not (p := cm.val.is_.get('ctPtr')):
                return None
            return (p.copyPtr(), to_u32(ln.n.size))
        return None

    def writeAtCt(self, path, next_):
        if len(path) == 0:
            return next_.copyCt()
        st = path[0].copy()
        rest = rest_(path, 1)
        if st.kind == 0:
            if cs := self.is_.get('ctStruct'):
                if st.idx >= len(cs.fields):
                    return None
                if not (sub := cs.fields[st.idx].copy().writeAtCt(rest, next_.copy())):
                    return None
                _t_163 = sub
                cs.fields[st.idx].set(_t_163)
                return self
            if ct := self.is_.get('ctTuple'):
                if st.idx >= len(ct.items):
                    return None
                if not (sub := ct.items[st.idx].copy().writeAtCt(rest, next_.copy())):
                    return None
                _t_164 = sub
                ct.items[st.idx].set(_t_164)
                return self
            return None
        if ca := self.is_.get('ctArray'):
            if st.idx >= len(ca.items):
                return None
            if not (sub := ca.items[st.idx].copy().writeAtCt(rest, next_)):
                return None
            _t_165 = sub
            ca.items[st.idx].set(_t_165)
            return self
        return None


class CtKind(Union_):
    _tag0 = 'ctUnit'
    _val0 = staticmethod(lambda: ())
    _vals = {'ctBig': 0, 'ctPtr': 0}

    def ctVal(self):
        return CtVal(self)


class CtNum(Struct_):
    _f = {'n': Num, 't': None}


class CtBytes(Struct_):
    _f = {'data': b'', 't': None}


class CtBigVal(Struct_):
    _f = {'val': BigInt, 't': None}
    _vals = {'val': 0}


class CtPtr(Struct_):
    _f = {'slot': 0, 'path': list, 'isNull': False}
    _vals = {'path': 0}

    def ctPtrVal(self):
        return CtKind('ctPtr', self).ctVal()

    def copyPtr(self):
        path = []
        path.extend([_x.copy() for _x in self.path])
        return CtPtr(self.slot, path, self.isNull)

    def ptrWithStep(self, kind, idx):
        path = []
        path.extend([_x.copy() for _x in self.path])
        path.append(CtStep(kind, idx))
        return CtPtr(self.slot, path, self.isNull)

    def offsetCtPtr(self, delta):
        if self.isNull:
            if delta == 0:
                return self.copyPtr()
            return None
        path = []
        path.extend([_x.copy() for _x in self.path])
        if len(path) == 0:
            path.append(CtStep(1, delta))
        else:
            last = len(path) - 1
            if path[last].kind != 1:
                return None
            _t_166 = CtStep(1, path[last].idx + delta)
            path[last].set(_t_166)
        return CtPtr(self.slot, path.copy(), False)

    def ctPtrSame(self, b):
        if self.isNull and b.isNull:
            return True
        if self.isNull != b.isNull or self.slot != b.slot or len(self.path) != len(b.path):
            return False
        for i in range(len(self.path)):
            if self.path[i].kind != b.path[i].kind or self.path[i].idx != b.path[i].idx:
                return False
        return True


class CtStep(Struct_):
    _f = {'kind': 0, 'idx': 0}


class CtStruct(Struct_):
    _f = {'t': None, 'fields': list}
    _vals = {'fields': 0}


class CtTuple(Struct_):
    _f = {'t': None, 'items': list}
    _vals = {'items': 0}


class CtArray(Struct_):
    _f = {'t': None, 'items': list}
    _vals = {'items': 0}


class CtUnion(Struct_):
    _f = {'t': None, 'tag': 0, 'payload': CtVal}
    _vals = {'payload': 0}


class CtMaybe(Struct_):
    _f = {'t': None, 'has': False, 'val': CtVal}
    _vals = {'val': 0}


class CtFam(Struct_):
    _f = {
        't': None,
        'headSlot': 0,
        'itemsSlot': 0,
        'count': 0,
        'empty': False
    }


class CtSpan(Struct_):
    _f = {'t': None, 'ptr': CtPtr, 'len_': 0}
    _vals = {'ptr': 0}


class CtVec(Struct_):
    _f = {'t': None, 'items': list}
    _vals = {'items': 0}


class CtGotPair(Struct_):
    _f = {'told': None, 'val': CtVal}
    _vals = {'val': 0}


class CtYieldSink(Struct_):
    _f = {
        'named': list,
        'body': list,
        'callerLocals': dict,
        'outerSink': None,
        'callerReturning': False,
        'callerRetVal': None,
        'callerBreaking': None,
        'callerBreakVal': None,
        'callerStopped': False
    }
    _vals = {'callerRetVal': 0, 'callerBreakVal': 0}


class Done(Struct_):
    _f = {'act': Act, 'leaves': False}
    _vals = {'act': 0}


class StepTarget(Struct_):
    _f = {'var_': None, 'field': None}

    def conflicts(self, b):
        if self.var_ is not b.var_:
            return False
        if (fa := self.field) is not None and (fb := b.field) is not None:
            return fa == fb
        return True


class Given(Union_):
    _tag0 = 'said'


class Found(Struct_):
    _f = {'group': 0, 'of': JsonValue}
    _vals = {'of': 0}


class Types(Struct_):
    _f = {'of': list}
    _vals = {'of': 0}


class VarSnap(Struct_):
    _f = {'v': None, 'changed': False, 'shared': False}


class SpecCall(Struct_):
    _f = {'inst': None, 'args': list}
    _vals = {'args': 0}


class CloneCtx(Struct_):
    _f = {
        'vars_': dict,
        'labels': dict,
        'gots': list,
        'curFrame': None,
        'wantPuts': None
    }
    _vals = {'gots': 0}

    def cloneVar(self, v):
        if existing := self.vars_.get(v.id_):
            return existing
        nv = variable(v.name, v.t, v.at, v.depth)
        nv.fixed = v.fixed
        nv.param = v.param
        nv.read = v.read
        nv.number = v.number
        nv.changed = v.changed
        nv.shared = v.shared
        nv.escapes = v.escapes
        nv.boxed = v.boxed
        nv.global_ = v.global_
        self.vars_[v.id_] = nv
        return nv

    def cloneActs(self, acts):
        out = []
        for i in range(len(acts)):
            out.append(self.cloneAct(acts[i]))
        return out

    def cloneAct(self, act):
        at = act.at
        is_ = act.is_
        if s := is_.get('doLocal'):
            nv = self.cloneVar(s.named)
            nval = None
            if val := s.value:
                nval = self.cloneValue(val)
            return DoLocal(nv, nval).asAct(at)
        if s := is_.get('doNames'):
            nn = DoNames(value=self.cloneValue(s.value))
            for vr in s.named:
                nn.named.append(self.cloneVar(vr))
            return nn.asAct(at)
        if s := is_.get('doAssign'):
            return DoAssign(self.cloneValue(s.to), self.cloneValue(s.value)).asAct(at)
        if s := is_.get('doChange'):
            return DoChange(self.cloneValue(s.to), self.cloneValue(s.value), s.op).asAct(at)
        if s := is_.get('doSay'):
            return DoSay(self.cloneValue(s.value)).asAct(at)
        if s := is_.get('doIf'):
            nv = None
            if vr := s.named:
                nv = self.cloneVar(vr)
            return DoIf(named=nv, test=self.cloneValue(s.test), then=self.cloneActs(s.then), other=self.cloneActs(s.other)).asAct(at)
        if s := is_.get('doLoop'):
            nt = None
            if tv := s.test:
                nt = self.cloneValue(tv)
            return DoLoop(test=nt, body=self.cloneActs(s.body)).asAct(at)
        if s := is_.get('doStep'):
            return DoStep(body=self.cloneActs(s.body), steps=self.cloneActs(s.steps)).asAct(at)
        if s := is_.get('doBlock'):
            nl = None
            if lbl := s.label:
                nl = self.cloneLabel(lbl)
            return DoBlock(name=s.name, label=nl, body=self.cloneActs(s.body)).asAct(at)
        if s := is_.get('doDefer'):
            return DoDefer(body=self.cloneActs(s.body)).asAct(at)
        if s := is_.get('doBreak'):
            nl = self.cloneLabel(s.label)
            nv = None
            if bv := s.value:
                nv = self.cloneValue(bv)
            nb = DoBreak(label=nl, value=nv)
            nl.gives.append(nb)
            return nb.asAct(at)
        if s := is_.get('doYield'):
            ns = None
            if st := s.stop:
                ns = self.cloneValue(st)
            ny = DoYield(value=self.cloneValue(s.value), stop=ns)
            if cf := self.curFrame:
                cf.yields.append(ny)
                if (wp := self.wantPuts) and wp is s:
                    cf.puts = ny
            return ny.asAct(at)
        if s := is_.get('doReturn'):
            nv = None
            if rv := s.value:
                nv = self.cloneValue(rv)
            return DoReturn(value=nv, thrown=s.thrown).asAct(at)
        if s := is_.get('doTail'):
            return DoTail(self.cloneValue(s.value)).asAct(at)
        if s := is_.get('doEach'):
            ne = DoEach(of=self.cloneValue(s.of))
            for vr in s.named:
                ne.named.append(self.cloneVar(vr))
            if er := s.err:
                ne.err = self.cloneVar(er)
            set_(ne.body, self.cloneActs(s.body))
            return ne.asAct(at)
        if s := is_.get('doOtherwise'):
            ngot = self.cloneValue(s.got)
            ntold = self.cloneGot(s.told)
            nthen = None
            if th := None if s.then is None else s.then.copy():
                nthen = self.cloneAct(th)
            return DoOtherwise(value=self.cloneValue(s.value), body=self.cloneActs(s.body), then=nthen, got=ngot, told=ntold, cold=s.cold).asAct(at)
        return act.copy()

    def cloneValue(self, v):
        is_ = v.is_
        kind = v.is_.copy()
        if loc := is_.get('vLocal'):
            if mapped := self.vars_.get(loc.id_):
                kind = mapped.kLocal()
        elif gt := is_.get('vGot'):
            kind = self.cloneGot(gt).kGot()
        elif blk := is_.get('vBlock'):
            nl = self.cloneLabel(blk.label)
            nbody = self.cloneActs(blk.body)
            kind = VBlock(name=blk.name, label=nl, body=nbody).kBlock()
        elif lam := is_.get('vLambda'):
            nf = Frame(name=lam.name, result=lam.result, throws_=lam.throws_, autoThrows=lam.autoThrows, threw=lam.threw, deferred=lam.deferred, inUnsafe=lam.inUnsafe, gather=lam.gather, constBlock=lam.constBlock, depth=lam.depth, closes=lam.closes, escapes=lam.escapes, named=lam.named, leaves=lam.leaves, bare=lam.bare, tree=lam.tree)
            for lv in lam.vars_:
                nf.vars_.append(self.cloneVar(lv))
            savedFrame = self.curFrame
            savedPuts = self.wantPuts
            self.curFrame = nf
            self.wantPuts = lam.puts
            set_(nf.body, self.cloneActs(lam.body))
            self.curFrame = savedFrame
            self.wantPuts = savedPuts
            if not nf.puts and (op := lam.puts):
                nf.puts = DoYield(value=self.cloneValue(op.value), stop=None)
            kind = nf.kLambda()
        elif lat := is_.get('vLater'):
            kind = self.cloneValue(lat.call).kLater(lat.of)
        elif fam := is_.get('vFam'):
            nh = None
            if h := fam.head:
                nh = self.cloneValue(h)
            nitems = []
            for it in fam.items:
                nitems.append(self.cloneValue(it))
            kind = VFam(head=nh, items=nitems.copy()).kFam()
        elif wh := is_.get('vWhole'):
            nw = VWhole()
            nw.which.extend([_x.copy() for _x in wh.which])
            kind = nw.kWhole()
        elif vn := is_.get('vNew'):
            nn = VNew()
            nn.which.extend([_x.copy() for _x in vn.which])
            kind = nn.kNew()
        out = Value(is_=kind, t=v.t, at=v.at, place=v.place, changes=v.changes, escapes=v.escapes, throws_=v.throws_, raises=v.raises)
        if r := v.root:
            if mr := self.vars_.get(r.id_):
                out.root = mr
            else:
                out.root = r
        for sub in v.of:
            out.of.append(self.cloneValue(sub))
        return out

    def cloneGot(self, g):
        for pair in self.gots:
            if pair.old is g:
                return pair.new
        ng = VGot(text=g.text, home=g.home, node=g.node)
        self.gots.append(ClonedGot(g, ng))
        return ng

    def cloneLabel(self, lbl):
        if existing := self.labels.get(lbl.id_):
            return existing
        nl = newLabel(lbl.used, lbl.want)
        nl.last = lbl.last
        nl.passed = lbl.passed
        self.labels[lbl.id_] = nl
        return nl


class ClonedGot(Struct_):
    _f = {'old': None, 'new': None}


class Errors(Struct_):
    _f = {
        'p': None,
        'asked': dict,
        'within': list,
        'globalsDone': dict,
        'count': 0
    }
    _vals = {'within': 0}

    def value(self, v):
        is_ = v.is_
        if v.raises:
            return self.raised(v, None, v.at.begun(), False)
        if x := is_.get('vLater'):
            self.parts(x.call)
            x.call.throws_ = False
            return v
        self.parts(v)
        if x := is_.get('vBlock'):
            self.steps(x.body)
        if (x := is_.get('vFunction')) and x.fn_.of is None:
            self.function(x)
        if of_ := is_.get('vLambda'):
            says_ = orElse_4(of_.result, nothing())
            w = Thrower(says=says_, gives=self.p.errorOf(says_) if of_.throws_ else says_)
            of_.result = w.gives
            self.under(w, of_.body, of_.leaves, v.at)
        return v

    def raised(self, v, caught_, s, asStmt):
        self.parts(v)
        says_ = v.t
        made = None
        tried = v
        if of_ := v.is_.get('vConstruct'):
            x = self.local(b'made', says_, s.at)
            s.put_DoLocal(DoLocal(x, None))
            made = x
            tried = of_.constructs(x.there(s.at), v)
        if of_ := v.is_.get('vNewConstruct'):
            for i in range(len(v.of)):
                if not v.of[i].isFixed():
                    v.of[i] = self.aside(b'given', v.of[i], s).of(s.at)
            x = self.aside(b'made', VNew().kNew().asValue(says_, s.at), s)
            made = x
            tried = of_.constructs(x.of(s.at), v)
        tried.t = self.p.errorOf(tried.t)
        tried.throws_ = False
        tried.raises = False
        of_ = self.local(b'tried', tried.t, s.at)
        s.put_DoLocal(DoLocal(of_, tried))
        told = VGot()
        got = told.kGot().asValue(says_, s.at)
        asked = self.asks(of_, s.at)
        to_ = DoOtherwise(value=asked.value.again(of_.there(s.at)), got=got, told=told, cold=True)
        s.put_DoOtherwise(to_)
        why = asked.error.again(of_.there(s.at))
        if t := caught_:
            none = DoBreak(label=s.label, value=self.wrong_(t, why, s.at)).asAct(s.at)
            to_.body.append(none)
        else:
            self.throws_(why, to_.body, s.at)
        if x := made:
            gives_ = x.of(s.at)
            gives_.place = False
            if t := caught_:
                return s.gives(self.right(t, gives_, s.at), False)
            return s.gives(gives_, True)
        if asStmt:
            return v
        if says_ is nothing():
            return s.gives(Kind('vUnit', ()).asValue(nothing(), s.at), True)
        return s.gives(got, True)

    def parts(self, v):
        for i in range(len(v.of)):
            v.of[i] = self.value(v.of[i])

    def local(self, name, t, at):
        self.count += 1
        name_ = filled_4(b'%__%', [name, num_1(self.count).said()])
        x = variable(name_, t, at, 0)
        x.changed = True
        x.shared = True
        return x

    def aside(self, name, v, s):
        x = self.local(name, v.t, s.at)
        s.put_DoLocal(DoLocal(x, v))
        return x

    def asks(self, x, at):
        if known_ := self.asked.get(x.t):
            return known_
        k = self.p.nobody()
        value_ = k.valueOf(x.of(at), at)
        error_ = k.errorOf(x.of(at), at)
        made = Asks(value=value_, error=error_)
        self.asked[x.t] = made
        return made

    def wrong_(self, t, why, at):
        says_ = t.of[0]
        if not (f := self.p.hookFn(127)):
            raise Thrown_(Err.make(at.error(b'the library has no @intrinsic("error.why")')))
        letters = Letters()
        letters.indexPut(f.letters[0], says_)
        return self.p.instance(f, letters, at).call(why)

    def throws_(self, why, to_, at):
        w = self.frame()
        to_.append(DoReturn(value=self.wrong_(w.gives, why, at), thrown=False).asAct(at))

    def frame(self):
        return self.within[len(self.within) - 1]

    def right(self, t, v, at):
        says_ = t.of[0]
        of_ = orElse_4(v, Kind('vUnit', ()).asValue(nothing(), at))
        if not (f := self.p.hookFn(126)):
            raise Thrown_(Err.make(at.error(b'the library has no @intrinsic("error.ok")')))
        letters = Letters()
        letters.indexPut(f.letters[0], says_)
        return self.p.instance(f, letters, at).call(of_)

    def steps(self, all_):
        was = []
        swap_(was, all_)
        for i in range(len(was)):
            self.step__Act(was[i], was[i].at, all_)

    def step__Act(self, s, at, to_):
        if x := s.is_.get('doIf'):
            self.step__DoIf(x, at, to_)
        elif x := s.is_.get('doEach'):
            self.step__DoEach(x, at, to_)
        elif x := s.is_.get('doLoop'):
            self.step__DoLoop(x, at, to_)
        elif x := s.is_.get('doStep'):
            self.step__DoStep(x, at, to_)
        elif x := s.is_.get('doBlock'):
            self.step__DoBlock(x, at, to_)
        elif x := s.is_.get('doDefer'):
            self.step__DoDefer(x, at, to_)
        elif x := s.is_.get('doBreak'):
            self.step__DoBreak(x, at, to_)
        elif x := s.is_.get('doYield'):
            self.step__DoYield(x, at, to_)
        elif x := s.is_.get('doReturn'):
            self.step__DoReturn(x, at, to_)
        elif x := s.is_.get('doTail'):
            self.step__DoTail(x, at, to_)
        elif x := s.is_.get('doLocal'):
            self.step__DoLocal(x, at, to_)
        elif x := s.is_.get('doNames'):
            self.step__DoNames(x, at, to_)
        elif x := s.is_.get('doAssign'):
            self.step__DoAssign(x, at, to_)
        elif x := s.is_.get('doChange'):
            self.step__DoChange(x, at, to_)
        elif x := s.is_.get('doSay'):
            self.step__DoSay(x, at, to_)
        elif x := s.is_.get('doOtherwise'):
            self.step__DoOtherwise(x, at, to_)
        else:
            while True:
                pass

    def step__DoIf(self, s, at, to_):
        s.test = self.value(s.test)
        self.steps(s.then)
        self.steps(s.other)
        to_.append(s.asAct(at))

    def step__DoEach(self, s, at, to_):
        iterated_ = s.of.t.iterated() is not None
        throws_ = s.of.throws_ or iterated_ and s.of.t.throws_
        err = None
        if throws_:
            x = self.local(b'tried', self.p.errorOf(nothing()), at)
            to_.append(DoLocal(x, None).asAct(at))
            err = x
            s.err = x
        if iterated_:
            s.of = self.value(s.of)
        else:
            self.parts(s.of)
        s.of.throws_ = False
        self.steps(s.body)
        to_.append(s.asAct(at))
        if x := err:
            asked = self.asks(x, at)
            told = VGot()
            got = told.kGot().asValue(nothing(), at)
            other = DoOtherwise(value=asked.value.again(x.there(at)), got=got, told=told, cold=True)
            why = asked.error.again(x.there(at))
            self.throws_(why, other.body, at)
            to_.append(other.asAct(at))

    def step__DoLoop(self, s, at, to_):
        if test := s.test:
            s.test = self.value(test)
        self.steps(s.body)
        to_.append(s.asAct(at))

    def step__DoStep(self, s, at, to_):
        self.steps(s.body)
        self.steps(s.steps)
        to_.append(s.asAct(at))

    def step__DoBlock(self, s, at, to_):
        self.steps(s.body)
        to_.append(s.asAct(at))

    def step__DoDefer(self, s, at, to_):
        self.steps(s.body)
        to_.append(s.asAct(at))

    def step__DoBreak(self, s, at, to_):
        if v := s.value:
            s.value = self.value(v)
        to_.append(s.asAct(at))

    def step__DoYield(self, s, at, to_):
        s.value = self.value(s.value)
        w = self.frame()
        if w.gives is not w.says:
            s.stop = self.right(w.gives, None, at)
        to_.append(s.asAct(at))

    def step__DoReturn(self, s, at, to_):
        if s.thrown and (why := s.value):
            self.throws_(self.value(why), to_, at)
            return
        w = self.frame()
        more = w.gives is not w.says
        if not (v := s.value):
            if more:
                s.value = self.right(w.gives, None, at)
            to_.append(s.asAct(at))
            return
        if not more:
            s.value = self.value(v)
        elif v.raises and v.isPlain() and v.t is w.says:
            s.value = self.caught(v, w.gives)
        else:
            s.value = self.right(w.gives, self.value(v), at)
        to_.append(s.asAct(at))

    def caught(self, v, t):
        if v.is_.tag == 'vConstruct' or v.is_.tag == 'vNewConstruct':
            return self.raised(v, t, v.at.begun(), False)
        self.parts(v)
        v.t = t
        v.throws_ = False
        v.raises = False
        return v

    def step__DoTail(self, s, at, to_):
        v = s.value
        self.parts(v)
        if v.throws_:
            v.t = self.p.errorOf(v.t)
            v.throws_ = False
        to_.append(s.copy().asAct(at))

    def step__DoLocal(self, s, at, to_):
        if v := s.value:
            s.value = self.caught(v, s.named.t) if v.throws_ else self.value(v)
        to_.append(s.copy().asAct(at))

    def step__DoNames(self, s, at, to_):
        s.value = self.value(s.value)
        to_.append(s.asAct(at))

    def step__DoAssign(self, s, at, to_):
        s.value = self.value(s.value)
        s.to = self.value(s.to)
        to_.append(s.copy().asAct(at))

    def step__DoChange(self, s, at, to_):
        s.value = self.value(s.value)
        s.to = self.value(s.to)
        to_.append(s.copy().asAct(at))

    def step__DoSay(self, s, at, to_):
        v = s.value
        none = v.t is nothing() or v.t.kind == 17
        if none and v.raises:
            of_ = at.begun()
            self.raised(v, None, of_, True)
            made = DoBlock(name=b'_', label=None, body=of_.of.copy())
            to_.append(made.asAct(at))
            return
        s.value = self.value(v)
        to_.append(s.copy().asAct(at))

    def step__DoOtherwise(self, s, at, to_):
        s.value = self.value(s.value)
        self.steps(s.body)
        if then := None if s.then is None else s.then.copy():
            s.then = self.alone(then)
        to_.append(s.asAct(at))

    def alone(self, s):
        all_ = []
        self.step__Act(s, s.at, all_)
        return all_[0].copy()

    def function(self, x):
        f = x.fn_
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
        self.under(w, x.body, x.leaves, f.at)

    def under(self, w, of, leaves, at):
        self.within.append(w)
        self.steps(of)
        pop_(self.within)
        if not leaves and w.gives is not w.says:
            of.append(DoReturn(value=self.right(w.gives, None, at), thrown=False).asAct(at))


class Asks(Struct_):
    _f = {'value': None, 'error': None}


class Thrower(Struct_):
    _f = {'says': None, 'gives': None}


class Steps(Struct_):
    _f = {'at': None, 'label': None, 'of': list}
    _vals = {'of': 0}

    def gives(self, v, last):
        self.put_DoBreak(DoBreak(label=self.label, value=v))
        return self.asValue(v.t, last)

    def asValue(self, t, last):
        self.label.last = last
        made = VBlock(name=b'block', label=self.label, body=self.of.copy())
        return made.kBlock().asValue(t, self.at)

    def put_DoLocal(self, of_):
        self.of.append(of_.asAct(self.at))

    def put_DoOtherwise(self, of_):
        self.of.append(of_.asAct(self.at))

    def put_DoBreak(self, of_):
        self.of.append(of_.asAct(self.at))


class ReachScan(Struct_):
    _f = {
        'p': None,
        'seenInst': set,
        'seenGlob': set,
        'workInst': list,
        'workGlob': list,
        'arrays': dict,
        'arrayNames': list
    }
    _vals = {'workInst': 0, 'workGlob': 0, 'arrayNames': 0}

    def addInstRoot(self, inst):
        if inst.id_ not in self.seenInst:
            self.seenInst.add(inst.id_)
            self.workInst.append(inst)

    def addGlobRoot(self, g):
        if g.name not in self.seenGlob:
            self.seenGlob.add(g.name)
            self.workGlob.append(g)

    def scanActs(self, acts):
        for i in range(len(acts)):
            is_ = acts[i].is_
            if s := is_.get('doLocal'):
                if v := s.value:
                    self.scanValue(v)
            elif s := is_.get('doNames'):
                self.scanValue(s.value)
            elif s := is_.get('doAssign'):
                self.scanValue(s.to)
                self.scanValue(s.value)
            elif s := is_.get('doChange'):
                self.scanValue(s.to)
                self.scanValue(s.value)
            elif s := is_.get('doSay'):
                self.scanValue(s.value)
            elif s := is_.get('doIf'):
                self.scanValue(s.test)
                self.scanActs(s.then)
                self.scanActs(s.other)
            elif s := is_.get('doLoop'):
                if tv := s.test:
                    self.scanValue(tv)
                self.scanActs(s.body)
            elif s := is_.get('doStep'):
                self.scanActs(s.body)
                self.scanActs(s.steps)
            elif s := is_.get('doBlock'):
                self.scanActs(s.body)
            elif s := is_.get('doBreak'):
                if bv := s.value:
                    self.scanValue(bv)
            elif s := is_.get('doReturn'):
                if rv := s.value:
                    self.scanValue(rv)
            elif s := is_.get('doTail'):
                self.scanValue(s.value)
            elif s := is_.get('doDefer'):
                self.scanActs(s.body)
            elif s := is_.get('doEach'):
                self.scanValue(s.of)
                self.scanActs(s.body)
            elif s := is_.get('doYield'):
                self.scanValue(s.value)
                if st := s.stop:
                    self.scanValue(st)
            elif s := is_.get('doOtherwise'):
                self.scanValue(s.value)
                self.scanActs(s.body)
                if th := None if s.then is None else s.then.copy():
                    self.scanActs([th])

    def scanValue(self, v):
        is_ = v.is_
        if fnInst := is_.get('vFunction'):
            self.addInstRoot(fnInst)
        elif cal := is_.get('vCall'):
            if not cal.fn_.foreign:
                self.addInstRoot(cal)
        elif ctor := is_.get('vConstruct'):
            if not ctor.fn_.foreign:
                self.addInstRoot(ctor)
        elif nctor := is_.get('vNewConstruct'):
            if not nctor.fn_.foreign:
                self.addInstRoot(nctor)
        elif lat := is_.get('vLater'):
            self.addInstRoot(lat.of)
            self.scanValue(lat.call)
            return
        if is_.tag == 'vIndex' and (g := v.of[0].is_.get('vGlobal')) and (usage := self.arrays.get(g.name)):
            self.addGlobRoot(g)
            self.scanValue(v.of[1])
            if n := v.of[1].known():
                goodIdx = not n.below and n.size < v.of[0].t.count
            else:
                goodIdx = False
            if goodIdx:
                if n := v.of[1].known():
                    idx = to_u32(n.size)
                    if idx not in usage.usedIndices:
                        usage.usedIndices.add(idx)
                        usage.usedList.append(idx)
            else:
                usage.escapesWhole = True
            return
        if g := is_.get('vGlobal'):
            self.addGlobRoot(g)
            if usage := self.arrays.get(g.name):
                usage.escapesWhole = True
            return
        if blk := is_.get('vBlock'):
            self.scanActs(blk.body)
        if lam := is_.get('vLambda'):
            self.scanActs(lam.body)
        if fam := is_.get('vFam'):
            if h := fam.head:
                self.scanValue(h)
            for it in fam.items:
                self.scanValue(it)
        for sub in v.of:
            self.scanValue(sub)

    def rewriteCompactedActs(self, acts):
        for i in range(len(acts)):
            is_ = acts[i].is_
            if s := is_.get('doLocal'):
                if v := s.value:
                    self.rewriteCompactedValue(v)
            elif s := is_.get('doNames'):
                self.rewriteCompactedValue(s.value)
            elif s := is_.get('doAssign'):
                self.rewriteCompactedValue(s.to)
                self.rewriteCompactedValue(s.value)
            elif s := is_.get('doChange'):
                self.rewriteCompactedValue(s.to)
                self.rewriteCompactedValue(s.value)
            elif s := is_.get('doSay'):
                self.rewriteCompactedValue(s.value)
            elif s := is_.get('doIf'):
                self.rewriteCompactedValue(s.test)
                self.rewriteCompactedActs(s.then)
                self.rewriteCompactedActs(s.other)
            elif s := is_.get('doLoop'):
                if tv := s.test:
                    self.rewriteCompactedValue(tv)
                self.rewriteCompactedActs(s.body)
            elif s := is_.get('doStep'):
                self.rewriteCompactedActs(s.body)
                self.rewriteCompactedActs(s.steps)
            elif s := is_.get('doBlock'):
                self.rewriteCompactedActs(s.body)
            elif s := is_.get('doBreak'):
                if bv := s.value:
                    self.rewriteCompactedValue(bv)
            elif s := is_.get('doReturn'):
                if rv := s.value:
                    self.rewriteCompactedValue(rv)
            elif s := is_.get('doTail'):
                self.rewriteCompactedValue(s.value)
            elif s := is_.get('doDefer'):
                self.rewriteCompactedActs(s.body)
            elif s := is_.get('doEach'):
                self.rewriteCompactedValue(s.of)
                self.rewriteCompactedActs(s.body)
            elif s := is_.get('doYield'):
                self.rewriteCompactedValue(s.value)
                if st := s.stop:
                    self.rewriteCompactedValue(st)
            elif s := is_.get('doOtherwise'):
                self.rewriteCompactedValue(s.value)
                self.rewriteCompactedActs(s.body)
                if th := None if s.then is None else s.then.copy():
                    tmp = []
                    tmp.append(th)
                    self.rewriteCompactedActs(tmp)
                    s.then = tmp[0].copy()

    def rewriteCompactedValue(self, v):
        is_ = v.is_
        if lat := is_.get('vLater'):
            self.rewriteCompactedValue(lat.call)
            return
        if is_.tag == 'vIndex' and (g := v.of[0].is_.get('vGlobal')) and (usage := self.arrays.get(g.name)) and usage.compacted and (n := v.of[1].known()) and (newIdx := usage.remap.get(to_u32(n.size))) is not None:
            if gt := g.t:
                v.of[0].t = gt
            v.of[1] = num_1(newIdx).constant(v.of[1].t, v.of[1].at)
            return
        if blk := is_.get('vBlock'):
            self.rewriteCompactedActs(blk.body)
        if lam := is_.get('vLambda'):
            self.rewriteCompactedActs(lam.body)
        for sub in v.of:
            self.rewriteCompactedValue(sub)


class ArrayUsage(Struct_):
    _f = {
        'escapesWhole': False,
        'usedIndices': set,
        'usedList': list,
        'scannedUpTo': 0,
        'remap': dict,
        'compacted': False
    }
    _vals = {'usedList': 0}


class Go(Struct_):
    _f = {
        'p': None,
        'words': dict,
        'cs': dict,
        'cStructs': dict,
        'counts': dict,
        'types': dict,
        'todo': list,
        'globals_': list,
        'inits': list,
        'lines': list,
        'deep': 0,
        'count': 0,
        'defers': list,
        'at': None,
        'rest': list,
        'inlineEach': None,
        'within': list
    }
    _vals = {'todo': 0, 'globals_': 0, 'inits': 0, 'lines': 0, 'defers': 0, 'within': 0}

    def function(self, of):
        if (name := of.called) is not None:
            return name
        name = self.once(of.fn_.name)
        of.called = name
        self.todo.append(Todo(name, None, of))
        return name

    def once(self, name):
        count = orElse(self.counts.get(name), 0) + 1
        self.counts[name] = count
        return filled_4(b'%__%', [name, num_1(count).said()])

    def say(self, what, of):
        self.say_2(filled_4(what, [of]))

    def say_2(self, what):
        self.lines.append(fmtStr(lambda o: o.outRepeat(9, self.deep).out(what)))

    def body(self, of, name):
        f = of.fn_
        self.at = f.at
        vars_ = []
        named_ = []
        for i in range(len(of.params)):
            x = of.given(i)
            if y := x:
                named_.append(y)
            vars_.append(x)
        head = self.heads(vars_, of.params)
        if errT := of.gives:
            resT = errT
        else:
            resT = nothing()
        result = filled_4(b' func(func(%) bool) %', [self.goType(of.result), self.goType(resT)]) if f.yields else self.resulting(of.result)
        self.say_3(b'// %:%', [fileOf(f.at.path), num_1(f.at.line).said()])
        self.say_3(b'func %(%)% {', [name, head, result])
        self.deep += 1
        if f.yields:
            self.say_3(b'return func(yield__ func(%) bool) % {', [self.goType(of.result), self.goType(resT)])
            self.deep += 1
            for x in named_:
                if x.changed:
                    self.say_3(b'% := %', [self.local(x), self.local(x)])
        self.steps(of.body)
        if f.yields:
            self.lastly(resT)
            self.deep -= 1
            self.say_2(b'}')
        else:
            self.lastly(of.result)
        self.deep -= 1
        self.say_2(b'}')

    def heads(self, vars_, types):
        b = Buf_()
        o = Fmt.make(b)
        for i in range(len(types)):
            if i != 0:
                o.out(b', ')
            name = b'_'
            if x := vars_[i]:
                name = self.local(x)
            o.out(name).outChar(32).out(self.goType(types[i]))
        return bytes(b)

    def local(self, x):
        _got_167 = x.called
        if _got_167 is None:
            return self.own(x.name)
        return _got_167

    def own(self, name):
        if name in self.words:
            return filled_4(b'%__', [name])
        return name

    def goType(self, t):
        if (known_ := self.types.get(t)) is not None:
            return known_
        made = self.typeAs(t)
        self.types[t] = made
        return made

    def typeAs(self, t):
        kind = t.kind
        if kind == 0:
            return filled_4(b'int%' if t.isSigned() else b'uint%', [num_1(t.count).said()])
        if kind == 1:
            return filled_2(b'float%', rest_(t.name, 1))
        if kind == 2:
            return b'bool'
        if kind in (3, 12):
            return b'struct{}'
        if kind == 17:
            return b''
        if kind == 6:
            return filled_4(b'*%', [self.goType(t.to())])
        if kind == 7:
            of = self.goType(t.to())
            if t.isNil():
                return of
            return filled_4(b'maybe__[%]', [of])
        if t.isSlice():
            return filled_4(b'[]%', [self.goType(t.to())])
        if kind == 8:
            return filled_4(b'[%]%', [num_1(t.count).said(), self.goType(t.to())])
        if kind == 9:
            b = Buf_()
            o = Fmt.make(b)
            o.out(b'struct{')
            for i in range(len(t.of)):
                o.out(b'a' if i == 0 else b'; a').out_2(i).outChar(32).out(self.goType(t.of[i]))
            o.outChar(125)
            return bytes(b)
        if kind == 10:
            b = Buf_()
            o = Fmt.make(b)
            o.out(b'func(')
            takes_ = t.takes()
            for i in range(len(takes_)):
                if i != 0:
                    o.out(b', ')
                o.out(self.goType(takes_[i]))
            o.out(b') ').out(self.goType(self.p.gives(t)))
            return bytes(rstrip(b))
        return self.structAs(t)

    def structAs(self, t):
        ti = self.p.typeIntrinsic(t)
        if ti == 1:
            return b'string'
        if ti == 6:
            return filled_4(b'[]%', [self.goType(t.to())])
        if ti == 7:
            if not self.isComparableKey(t.of[0]):
                raise Thrown_(Err.make(self.at.no(b'HashMap of %, which Go cannot compare as a key: use Map', t.of[0].said())))
            return filled_4(b'map[%]%', [self.goType(t.of[0]), self.goType(t.of[1])])
        if ti == 10:
            if not self.isComparableKey(t.of[0]):
                raise Thrown_(Err.make(self.at.no(b'HashSet of %, which Go cannot compare as a key: use Set', t.of[0].said())))
            return filled_4(b'map[%]struct{}', [self.goType(t.of[0])])
        if self.p.layout(t):
            cname = rest_(t.name, 2)
            if bytes(cname) in self.cStructs:
                name = filled_4(b'c__%', [bytes(cname)])
                self.types[t] = name
                return name
            raise Thrown_(Err.make(self.at.no(b"%, a struct of C's", t.said())))
        name = self.once(t.name)
        self.todo.append(Todo(name, t, None))
        self.types[t] = name
        return name

    def isComparableKey(self, t):
        kind = t.kind
        if kind in (0, 2, 1):
            return True
        if kind == 6:
            return not self.p.hasCustomSame(t)
        if kind in (8, 7):
            return self.isComparableKey(t.to())
        if kind == 9:
            for x in t.of:
                if not self.isComparableKey(x):
                    return False
            return True
        if kind == 4:
            ti = self.p.typeIntrinsic(t)
            if ti == 1:
                return True
            if t.isSlice() or ti in (6, 8, 7, 9, 10):
                return False
            if self.p.layout(t) or self.p.hasCustomSame(t):
                return False
            for ft in self.p.fieldsOf(t).types:
                if not self.isComparableKey(ft):
                    return False
            return True
        return False

    def resulting(self, t):
        if t.kind == 17:
            return b''
        return filled_4(b' %', [self.goType(t)])

    def say_3(self, what, of):
        self.say_2(filled_4(what, of))

    def steps(self, all_):
        for i in range(len(all_)):
            self.at = all_[i].at
            self.rest = rest_(all_, i + 1)
            does(self, all_[i])
            if all_[i].is_.tag == 'doDefer':
                return

    def does_DoIf(self, s):
        if not (x := s.named):
            self.say(b'if % {', self.go(s.test))
            self.under(s.then)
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
        self.under(s.then)
        self.otherwise(s)

    def go(self, v):
        of = written(self, v.is_, v)
        if v.isMade() and v.t.kind == 7:
            return filled_4(b'some__[%](%)', [self.goType(v.t.to()), of])
        return of

    def onConst(self, n, v):
        if v.t.kind == 2:
            if n.isZero():
                return b'false'
            return b'true'
        return filled_4(b'%(%)', [self.goType(v.t), n.said()])

    def onUnit(self, _u_168):
        return b'struct{}{}'

    def onNull(self, v):
        t = self.goType(v.t)
        if v.t.isNil():
            return filled_4(b'(%)(nil)', [t])
        return filled_4(b'(%{})', [t])

    def onText(self, x, _u_169):
        return inGo(x)

    def onEmbed(self, x, _u_170):
        return filled_4(b'bytesOf__(%)', [inGo(x)])

    def onFam(self, _u_171, _u_172):
        fatal(b'shiton: VFam in Go')

    def onBig(self, _u_173, _u_174):
        fatal(b'shiton: VBig in Go')

    def onFunction(self, x, _u_175):
        return self.function(x)

    def onOfC(self, x, v):
        return self.ofC(x.name, v.at)

    def ofC(self, name, at):
        if name not in self.cs:
            raise Thrown_(Err.make(at.no(b'c.%: bin/shiton/rt.go is where it would be', name)))
        return filled_4(b'c__%', [name])

    def onPlaceOfC(self, x, v):
        raise Thrown_(Err.make(v.at.no(b'c.%', x.name)))

    def onSize(self, x, v):
        raise Thrown_(Err.make(v.at.no(b'size of a %', x.said())))

    def onLocal(self, x, _u_176):
        return self.local(x)

    def onGlobal(self, x, _u_177):
        of = x
        if (name := of.called) is not None:
            return name
        name = filled_4(b'%__g', [of.name])
        of.called = name
        t = self.p.knownGlobal(of)
        b = Buf_()
        o = Fmt.make(b)
        o.out(b'var ').out(name).outChar(32).out(self.goType(t))
        if v := of.value:
            val = self.go(v)
            if v.hasFunction():
                self.inits.append(filled_4(b'\t% = %', [name, val]))
            else:
                o.out(b' = ').out(val)
        self.globals_.append(bytes(b))
        return name

    def onLambda(self, x, v):
        if x.gather and (item := v.t.iterated()):
            resT = self.p.errorOf(nothing()) if v.t.throws_ else nothing()
            head = filled_4(b'func(yield__ func(%) bool) %', [self.goType(item), self.goType(resT)])
            return self.made(head, x.body, resT)
        t = v.t.there()
        result = orElse_4(x.result, nothing())
        vars_ = []
        for of in x.vars_:
            vars_.append(of)
        head = filled_4(b'func(%)%', [self.heads(vars_, t.takes()), self.resulting(result)])
        return self.made(head, x.body, result)

    def made(self, head, steps, t):
        was = []
        defers = []
        wasInl = self.inlineEach
        self.inlineEach = None
        swap_(was, self.lines)
        swap_(defers, self.defers)
        self.deep += 1
        self.steps(steps)
        self.lastly(t)
        self.deep -= 1
        swap_(defers, self.defers)
        swap_(was, self.lines)
        self.inlineEach = wasInl
        def _fn_178(o):
            o.outChar(40).out(head).out(b' {\n')
            for line in was:
                o.out(line).nl()
            o.outRepeat(9, self.deep).out(b'})')
        return fmtStr(_fn_178)

    def lastly(self, t):
        if t.kind == 17:
            return
        if self.lines:
            last = self.lines[len(self.lines) - 1]
            if rest_(last, min(self.deep, len(last))).startswith(b'return '):
                return
        if t is nothing():
            self.say_2(b'return struct{}{}')
            return
        self.say_2(b'panic("nothing comes here")')

    def onLater(self, x, _u_179):
        return self.go(x.call)

    def onAs(self, v):
        s = v.of[0].t
        t = v.t
        of = self.go(v.of[0])
        if self.goType(s) == self.goType(t):
            return of
        return filled_4(b'some__[%](%)', [self.goType(t.to()), of])

    def onWrap(self, v):
        form = b'bit__[%](%)' if v.of[0].t is boolean() else b'%(%)'
        return filled_4(form, [self.goType(v.t), self.go(v.of[0])])

    def onCast(self, v):
        s = v.of[0].t.there()
        t = v.t.there()
        of = self.go(v.of[0])
        if self.goType(v.of[0].t) == self.goType(v.t):
            return of
        if s.kind == 6 and t.kind == 6:
            return filled_4(b'(%)(unsafe.Pointer(%))', [self.goType(t), of])
        raise Thrown_(Err.make(v.at.no(b'cast of % so', v.of[0].t.article())))

    def onNot(self, v):
        return filled_4(b'!%', [self.go(v.of[0])])

    def onLogic(self, x, v):
        both_ = x == b'and'
        a = self.go(v.of[0])
        b = self.piece(v.of[1])
        if len(b.lines) == 0:
            return filled_4(b'(% && %)' if both_ else b'(% || %)', [a, b.text])
        got = self.kept(a)
        self.say(b'if % {' if both_ else b'if !% {', got)
        self.lines.extend(b.lines)
        self.say_3(b'\t% = %', [got, b.text])
        self.say_2(b'}')
        return got

    def piece(self, v):
        start = len(self.lines)
        text = self.go(v)
        made = GoPiece(text=text)
        if len(self.lines) > start:
            made.lines.extend(part_mut_(self.lines, start, len(self.lines) - start))
            del self.lines[start:]
        return made

    def kept(self, what):
        name = self.named(b't')
        self.say_3(b'% := %', [name, what])
        return name

    def named(self, name):
        self.count += 1
        return filled_4(b'%__%', [name, num_1(self.count).said()])

    def onCompare(self, x, v):
        a = v.of[0]
        b = v.of[1]
        if (call := a.is_.get('vCall')) and call.fn_.foreign and call.fn_.intrinsic == 110 and (n := b.known()) and n.isZero():
            two = self.several(a.of)
            return filled_4(b'(% % %)', [two.of[0], x, two.of[1]])
        two = self.several(v.of)
        return filled_4(b'(% % %)', [two.of[0], x, two.of[1]])

    def several(self, values):
        made = Texts()
        if len(values) == 1:
            made.of.append(self.go(values[0]))
            return made
        pieces = []
        for v in values:
            pieces.append(self.piece(v))
        lined = len(values)
        acts = len(values)
        while lined != 0 and len(pieces[lined - 1].lines) == 0:
            lined -= 1
        while acts != 0 and values[acts - 1].isQuiet():
            acts -= 1
        before = []
        resize_vec_(before, len(values), lambda: False)
        kept_ = False
        left = len(values)
        while left != 0:
            left -= 1
            i = left
            v = values[i]
            before[i] = i + 1 < lined and not v.isFixed() or i + 1 < acts and not v.isStill() and not v.isCall() or kept_ and not v.isQuiet()
            kept_ = kept_ or before[i]
        for i in range(len(values)):
            self.lines.extend(pieces[i].lines)
            if before[i]:
                made.of.append(self.kept(pieces[i].text))
            else:
                made.of.append(pieces[i].text)
        return made

    def onBinary(self, x, v):
        two = self.several(v.of)
        return self.worked(x, v.t, two.of[0], two.of[1], v.of[1])

    def worked(self, op, t, a, b, by):
        if t is boolean():
            if op == b'^':
                return filled_4(b'(% != %)', [a, b])
            return filled_4(b'and__(%, %)' if op == b'&' else b'or__(%, %)', [a, b])
        if op in (b'<<', b'>>'):
            if n := by.known():
                return filled_4(b'(% % %)', [a, op, n.said()])
            width_ = num_1(t.count).said()
            return filled_4(b'(% % by__(%, %))', [a, op, b, width_])
        if op in (b'&', b'|', b'^'):
            return filled_4(b'(% % %)', [a, op, b])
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
        return filled_4(form, [name, a, b])

    def onFlip(self, v):
        return filled_4(b'(^%)', [self.go(v.of[0])])

    def onField(self, x, v):
        of = v.of[0]
        self.goType(of.t)
        return filled_4(b'%.%', [self.base(of), self.own(x.name)])

    def base(self, v):
        if v.is_.tag == 'vDeref':
            of = v.of[0]
            if of.is_.tag == 'vAddress':
                return self.base(of.of[0])
            return within(self.go(of))
        return within(self.go(v))

    def onVariant(self, x, v):
        of = v.of[0]
        self.goType(of.t)
        fields = self.p.fieldsOf(of.t)
        fname = self.own(fields.names[x])
        if of.place:
            if of.isStillThere():
                u = self.base(of)
            else:
                if of.is_.tag == 'vDeref':
                    u = self.kept(self.go(of.of[0]))
                else:
                    if of.is_.tag == 'vIndex' and of.of[0].t.isSlice():
                        two = self.several(of.of)
                        u = self.kept(filled_4(b'at__(%, %)', [two.of[0], two.of[1]]))
                    else:
                        u = self.kept(filled_4(b'&%', [self.base(of)]))
        else:
            u = self.kept(self.go(of))
        got = self.named(b't')
        self.say_3(b'var % %', [got, self.goType(v.t)])
        self.say_3(b'if %.tag__ == % {', [u, num_1(x).said()])
        val = filled_4(b'%.%', [u, fname])
        of_ = val if v.t.isNil() else filled_4(b'some__(%)', [val])
        self.say_3(b'\t% = %', [got, of_])
        self.say_2(b'}')
        return got

    def onBits(self, x, v):
        raise Thrown_(Err.make(v.at.no(b'%, which is some bits', x.name)))

    def onIndex(self, v):
        of = v.of[0]
        at = v.of[1]
        if of.t.isSlice():
            two = self.several(v.of)
            return filled_4(b'(*at__(%, %))', [two.of[0], two.of[1]])
        index = self.piece(at)
        moved = len(index.lines) != 0 or not at.isQuiet()
        if moved and of.place and not of.isStillThere():
            base_ = self.kept(self.address(of))
        elif moved and not of.place and not of.isStill():
            base_ = self.kept(self.base(of))
        else:
            base_ = self.base(of)
        self.lines.extend(index.lines)
        if n := at.known():
            return filled_4(b'%[%]', [base_, n.said()])
        count = num_1(of.t.count).said()
        return filled_4(b'%[in__(%, %)]', [base_, index.text, count])

    def address(self, of):
        if of.is_.tag == 'vDeref':
            return self.go(of.of[0])
        if of.is_.tag == 'vIndex' and of.of[0].t.isSlice():
            two = self.several(of.of)
            return filled_4(b'at__(%, %)', [two.of[0], two.of[1]])
        return filled_4(b'&%', [self.go(of)])

    def onDeref(self, v):
        return self.behind(v.of[0])

    def behind(self, v):
        if v.is_.tag == 'vAddress':
            return self.go(v.of[0])
        return filled_4(b'(*%)', [self.go(v)])

    def onAddress(self, v):
        return self.address(v.of[0])

    def onItems(self, v):
        return filled_4(b'&%[0]', [self.base(v.of[0])])

    def onSlice(self, v):
        return filled_4(b'%[:]', [self.base(v.of[0])])

    def onListed(self, v):
        all_ = self.several(v.of[0].of)
        return filled_4(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onList(self, v):
        all_ = self.several(v.of)
        return filled_4(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onTuple(self, v):
        all_ = self.several(v.of)
        return filled_4(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onWhole(self, x, v):
        return filled_4(b'(%)', [self.whole(v.t, x.which, v)])

    def whole(self, t, which, v):
        all_ = self.several(v.of)
        if t.isSlice():
            return filled_4(b'(%)(nil)', [self.goType(t)])
        if t.kind == 4:
            ti = self.p.typeIntrinsic(t)
            if ti in (6, 7, 10):
                return filled_4(b'(%)(nil)', [self.goType(t)])
            if ti == 1:
                return b'""'
        b = Buf_()
        o = Fmt.make(b)
        o.out(self.goType(t)).outChar(123)
        if t.kind == 5:
            if which:
                o.out(b'tag__: ').out_2(which[0].index).out(b', ').out(self.own(which[0].name)).out(b': ').out(all_.of[0])
            o.outChar(125)
            return bytes(b)
        for i in range(len(which)):
            part__ = which[i].copy()
            if i != 0:
                o.out(b', ')
            if part__.copy().isNamed():
                o.out(self.own(part__.name))
            else:
                o.out_2(part__.index)
            o.out(b': ').out(all_.of[i])
        o.outChar(125)
        return bytes(b)

    def onNew(self, x, v):
        t = v.t.to()
        if len(x.which) == 0 and len(v.of) == 1:
            return filled_4(b'ptr__[%](%)', [self.goType(t), self.go(v.of[0])])
        if len(x.which) == 0 and len(v.of) == 0:
            return filled_4(b'new(%)', [self.goType(t)])
        return filled_4(b'(&%)', [self.whole(t, x.which, v)])

    def onMake(self, v):
        all_ = self.several(v.of)
        return filled_4(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onConstruct(self, x, v):
        args = self.given(v)
        if x.fn_.foreign:
            return self.foreign(x, v, args)
        return self.constructed(x, v.t, args, b'made__(%)')

    def given(self, v):
        all_ = self.several(v.of)
        return all_.of

    def foreign(self, of, v, args):
        id_ = of.fn_.intrinsic
        if id_ in (75, 85):
            return filled_4(b'uint32(len(*%))', [args[0]])
        if id_ in (81, 89):
            return filled_4(b'clearMap__(%)', [args[0]])
        if id_ == 79:
            return filled_4(b'putMap__(%, %, %)', [args[0], args[1], args[2]])
        if id_ == 87:
            return filled_4(b'putMap__(%, %, struct{}{})', [args[0], args[1]])
        if id_ in (76, 77, 80, 86, 88):
            hm = of.params[0].behind()
            k = hm.of[0]
            q = of.params[1]
            isBytes = self.p.typeIntrinsic(k) == 1 and q.isSlice() and q.to() is int_(4)
            if not isBytes and self.goType(q) != self.goType(k):
                kindName = b'HashSet lookup of %' if id_ in (86, 88) else b'HashMap lookup of %'
                raise Thrown_(Err.make(v.at.no(kindName, filled_4(b'% with %', [k.said(), q.said()]))))
            if id_ in (76, 86):
                fn_ = b'hasMapBytes__(%, %)' if isBytes else b'hasMap__(%, %)'
                return filled_4(fn_, [args[0], args[1]])
            if id_ in (80, 88):
                fn_ = b'removeMapBytes__(%, %)' if isBytes else b'removeMap__(%, %)'
                return filled_4(fn_, [args[0], args[1]])
            if v.t.isNil():
                fn_ = b'getMapBytesNil__(%, %)' if isBytes else b'getMapNil__(%, %)'
                return filled_4(fn_, [args[0], args[1]])
            fn_ = b'getMapBytesMaybe__(%, %)' if isBytes else b'getMapMaybe__(%, %)'
            return filled_4(fn_, [args[0], args[1]])
        if id_ == 20:
            return filled_4(b'string(%)', [args[0]])
        if id_ == 58:
            return filled_4(b'uint32(len(*%))', [args[0]])
        if id_ == 21:
            return filled_4(b'uint32(len(%))', [args[0]])
        if id_ == 59:
            return filled_4(b'uint32(cap(*%))', [args[0]])
        if id_ == 60:
            return filled_4(b'(*%)', [args[0]])
        if id_ == 22:
            return filled_4(b'bytesOf__(%)', [args[0]])
        if id_ == 23:
            if of.params[1].isSlice():
                return filled_4(b'(% == string(%))', [args[0], args[1]])
            return filled_4(b'(% == %)', [args[0], args[1]])
        if id_ == 62:
            return filled_4(b'at__(*%, %)', [args[0], args[1]])
        if id_ == 66:
            elem = of.params[0].behind().to()
            if ctor := self.p.defaultCtor(elem, v.at):
                return filled_4(b'resizeVecInit__(%, %, %)', [args[0], args[1], self.function(ctor)])
            return filled_4(b'resizeVec__(%, %)', [args[0], args[1]])
        if id_ == 70:
            elem = of.params[0].behind().to()
            if ctor := self.p.defaultCtor(elem, v.at):
                return filled_4(b'addedInit__(%, %)', [args[0], self.function(ctor)])
            return filled_4(b'added__(%)', [args[0]])
        if id_ == 71:
            return filled_4(b'bufNext__(%, %)', [args[0], args[1]])
        if id_ == 72:
            return filled_4(b'bufCommit__(%, %)', [args[0], args[1]])
        if id_ == 64:
            if v.t.isNil():
                return filled_4(b'popNil__(%)', [args[0]])
            return filled_4(b'popMaybe__(%)', [args[0]])
        if id_ == 44:
            return filled_4(b'unsafe.Slice(%, %)', [args[0], args[1]])
        if id_ == 45:
            return filled_4(b'uint32(len(%))', [args[0]])
        if id_ == 46:
            return filled_4(b'items__(%)', [args[0]])
        if id_ in (94, 95, 96):
            if id_ == 94:
                op = b'+'
            elif id_ == 95:
                op = b'-'
            else:
                op = b'*'
            return filled_4(b'(% % %)', [args[0], op, args[1]])
        if id_ == 109:
            return filled_4(b'(% == %)', [args[0], args[1]])
        if id_ == 110:
            return filled_4(b'cmp__(%, %)', [args[0], args[1]])
        if id_ == 111:
            form = b'bit__[%](%)' if v.of[0].t is boolean() else b'%(%)'
            return filled_4(form, [self.goType(of.params[0].to()), args[0]])
        if id_ == 11:
            helper = b'swap'
        else:
            if id_ == 12:
                helper = b'copy'
            else:
                if id_ == 47:
                    helper = b'part'
                else:
                    if id_ == 63:
                        helper = b'pushBack'
                    else:
                        if id_ == 65:
                            helper = b'append'
                        else:
                            if id_ == 67:
                                helper = b'reserve'
                            else:
                                if id_ == 68:
                                    helper = b'cut'
                                else:
                                    if id_ == 69:
                                        helper = b'clear'
                                    else:
                                        if id_ == 115:
                                            helper = b'procRun'
                                        else:
                                            if id_ == 116:
                                                helper = b'fsAbs'
                                            else:
                                                if id_ == 117:
                                                    helper = b'fsIsDir'
                                                else:
                                                    if id_ == 118:
                                                        helper = b'fsMkdirAll'
                                                    else:
                                                        if id_ == 119:
                                                            helper = b'fsTempDir'
                                                        else:
                                                            if id_ == 120:
                                                                helper = b'fsRemoveAll'
                                                            else:
                                                                if id_ == 121:
                                                                    helper = b'fsExists'
                                                                else:
                                                                    if id_ == 122:
                                                                        helper = b'fsReadDir'
                                                                    else:
                                                                        helper = b'osGetEnv'
        return filled_4(b'%__(%)', [helper, listed(args)])

    def constructed(self, of, t, args, form):
        if not of.fn_.throws_ and len(args) <= 2:
            fnName = self.function(of)
            isNew = form == b'madeNew__(%)'
            if not args:
                helper = b'madeNew0__' if isNew else b'made0__'
                return filled_4(b'%(%)', [helper, fnName])
            if len(args) == 1:
                helper = b'madeNew1__' if isNew else b'made1__'
                return filled_4(b'%(%, %)', [helper, fnName, args[0]])
            helper = b'madeNew2__' if isNew else b'made2__'
            return filled_4(b'%(%, %, %)', [helper, fnName, args[0], args[1]])
        all_ = []
        all_.append(b'x__')
        all_.extend(args)
        made = filled_4(b'func(x__ *%) { %(%) }', [self.goType(t), self.function(of), listed(all_)])
        return filled_4(form, [made])

    def onNewConstruct(self, x, v):
        args = self.given(v)
        if x.fn_.foreign:
            return filled_4(b'ptr__(%)', [self.foreign(x, v, args)])
        return self.constructed(x, v.t.to(), args, b'madeNew__(%)')

    def onCall(self, x, v):
        return self.called(x, v, self.given(v))

    def called(self, x, v, args):
        if x.fn_.foreign:
            return self.foreign(x, v, args)
        return filled_4(b'%(%)', [self.function(x), listed(args)])

    def onCallOfC(self, x, v):
        args = self.given(v)
        return filled_4(b'%(%)', [self.ofC(x.name, v.at), listed(args)])

    def onThrough(self, _u_180, v):
        return through(self.given(v))

    def onBlock(self, x, v):
        label = x.label
        if last := x.lastOf():
            self.steps(x.allButLast())
            return self.go(last)
        got = self.named(b'gives')
        label.into = got
        self.say_3(b'var % %', [got, self.goType(v.t)])
        self.left(label, x.body)
        return got

    def left(self, label, body):
        name = self.named(b'out')
        was = label.called
        label.called = name
        self.say(b'%:', name)
        self.say_2(b'switch {')
        self.say_2(b'default:')
        self.under(body)
        self.say_2(b'}')
        label.called = was

    def under(self, steps):
        self.deep += 1
        self.steps(steps)
        self.deep -= 1

    def onGot(self, x, _u_181):
        return x.text

    def otherwise(self, s):
        if s.other:
            self.say_2(b'} else {')
            self.under(s.other)
        self.say_2(b'}')

    def target(self, x):
        if x.name == b'_':
            x.called = b'_'
        return self.local(x)

    def does_DoEach(self, s):
        if not s.err and s.of.t.iterated() is None and (x := s.of.is_.get('vCall')):
            again = False
            for y in self.within:
                again = again or y is x
            if not again:
                sc = YieldScan(ok=True)
                scanYieldActs(x.body, sc)
                if sc.ok and sc.yields == 1:
                    self.inlineFor(s, x, sc.hasRet, sc.locals_)
                    return
        iter_ = self.kept(self.go(s.of))
        itemT = self.goType(orElse_4(s.of.t.iterated(), s.of.t))
        if err := s.err:
            of = filled_4(b'func(yield__ func(%) bool) { % = %(func(v__ %) bool { return !yield__(v__) }) }', [itemT, self.local(err), iter_, itemT])
        else:
            of = filled_4(b'func(yield__ func(%) bool) { _ = %(func(v__ %) bool { return !yield__(v__) }) }', [itemT, iter_, itemT])
        if len(s.named) == 1:
            name = self.target(s.named[0])
            if name == b'_':
                self.say(b'for range % {', of)
            else:
                self.say_3(b'for % := range % {', [name, of])
        else:
            got = self.named(b'got')
            self.say_3(b'for % := range % {', [got, of])
            self.say(b'\t_ = %', got)
            for i in range(len(s.named)):
                name = self.target(s.named[i])
                if name != b'_':
                    self.say_3(b'\t% := %.a%', [name, got, num_1(i).said()])
        self.under(s.body)
        self.say_2(b'}')

    def inlineFor(self, s, x, hasRet, locals_):
        args = []
        if s.of.of:
            got = self.several(s.of.of)
            args.extend(got.of)
        allVars = []
        allVars.extend(x.vars_)
        allVars.extend(locals_)
        saved = []
        for v in allVars:
            saved.append(v.called)
            if v.name != b'_':
                v.called = self.namedText(v.name)
        outLabel = b''
        if hasRet:
            outLabel = self.named(b'out')
            self.say(b'%:', outLabel)
            self.say_2(b'switch {')
            self.say_2(b'default:')
        else:
            self.say_2(b'{')
        self.deep += 1
        for i in range(len(x.params)):
            if p := x.given(i):
                name = self.local(p)
                self.say_3(b'% := %', [name, args[i]])
                self.say(b'_ = %', name)
            elif not s.of.of[i].isQuiet():
                self.say(b'_ = %', args[i])
        around = self.inlineEach
        e = GoEach(s=s, around=around, outLabel=outLabel)
        e.within.extend(self.within)
        self.inlineEach = e
        self.within.append(x)
        self.steps(x.body)
        pop_(self.within)
        self.inlineEach = around
        self.deep -= 1
        self.say_2(b'}')
        for i in range(len(allVars)):
            allVars[i].called = saved[i]

    def namedText(self, name):
        self.count += 1
        return filled_4(b'%__%', [name, num_1(self.count).said()])

    def does_DoLoop(self, s):
        if not (test := s.test):
            self.say_2(b'for {')
            self.under(s.body)
            self.say_2(b'}')
            return
        self.deep += 1
        of = self.piece(test)
        self.deep -= 1
        if len(of.lines) == 0:
            self.say(b'for % {', of.text)
            self.under(s.body)
            self.say_2(b'}')
            return
        self.say_2(b'for {')
        self.lines.extend(of.lines)
        self.say(b'\tif !% {', of.text)
        self.say_2(b'\t\tbreak')
        self.say_2(b'\t}')
        self.under(s.body)
        self.say_2(b'}')

    def does_DoStep(self, s):
        self.say_2(b'{')
        self.under(s.body)
        self.say_2(b'}')
        self.steps(s.steps)

    def does_DoBlock(self, s):
        self.blockOf(s)

    def blockOf(self, s):
        if not (label := s.label):
            self.say_2(b'{')
            self.under(s.body)
            self.say_2(b'}')
            return
        self.left(label, s.body)

    def does_DoDefer(self, d):
        self.deferred(d, self.rest)

    def deferred(self, d, rest):
        needFlag = hasTail(rest) or inlineHasTail(self.inlineEach)
        flag = None
        if needFlag:
            name = self.named(b'done')
            self.say(b'% := false', name)
            flag = name
        self.say_2(b'for range ending__(func() {')
        saved = []
        swap_(saved, self.defers)
        if (name := flag) is not None:
            self.deep += 1
            self.say(b'if !% {', name)
            self.under(d.body)
            self.say_2(b'}')
            self.deep -= 1
        else:
            self.under(d.body)
        swap_(saved, self.defers)
        self.say_2(b'}) {')
        if (name := flag) is not None:
            self.defers.append(GoDefer(d, name))
        self.deep += 1
        self.steps(rest)
        self.deep -= 1
        if flag is not None:
            pop_(self.defers)
        self.say_2(b'}')

    def does_DoBreak(self, s):
        label = s.label
        if (v := s.value) and (into := label.into) is not None:
            self.say_3(b'% = %', [into, self.go(v)])
        self.say(b'break %', label.called)

    def does_DoYield(self, s):
        if e := self.inlineEach:
            val = self.go(s.value)
            self.say_2(b'{')
            self.deep += 1
            if len(e.s.named) == 1:
                name = self.target(e.s.named[0])
                if name == b'_':
                    if not s.value.isQuiet():
                        self.say(b'_ = %', val)
                else:
                    self.say_3(b'% := %', [name, val])
            else:
                got = self.named(b'got')
                self.say_3(b'% := %', [got, val])
                self.say(b'_ = %', got)
                for i in range(len(e.s.named)):
                    name = self.target(e.s.named[i])
                    if name != b'_':
                        self.say_3(b'% := %.a%', [name, got, num_1(i).said()])
            self.inlineEach = e.around
            swap_(self.within, e.within)
            self.steps(e.s.body)
            swap_(self.within, e.within)
            self.inlineEach = e
            self.deep -= 1
            self.say_2(b'}')
            return
        self.say(b'if yield__(%) {', self.go(s.value))
        if stop := s.stop:
            self.say(b'\treturn %', self.go(stop))
        else:
            self.say_2(b'\treturn struct{}{}')
        self.say_2(b'}')

    def does_DoReturn(self, s):
        if e := self.inlineEach:
            self.say(b'break %', e.outLabel)
            return
        if v := s.value:
            self.say(b'return %', self.go(v))
        else:
            self.say_2(b'return struct{}{}')

    def does_DoTail(self, s):
        if self.defers:
            all_ = self.several(s.value.of)
            args = []
            for a in all_.of:
                args.append(self.kept(a))
            saved = []
            swap_(saved, self.defers)
            i = len(saved)
            while i != 0:
                i -= 1
                df = saved[i]
                self.say(b'% = true', df.flag)
                self.say_2(b'{')
                self.under(df.body.body)
                self.say_2(b'}')
            swap_(saved, self.defers)
            if x := s.value.is_.get('vCall'):
                expr = self.called(x, s.value, args)
            else:
                expr = through(args)
        else:
            expr = self.go(s.value)
        if s.value.t.kind == 17:
            self.say_2(expr)
            self.say_2(b'return')
        else:
            self.say(b'return %', expr)

    def does_DoLocal(self, s):
        x = s.named
        if v := s.value:
            of = self.go(v)
            name = self.target(x)
            self.say_3(b'% = %' if name == b'_' else b'% := %', [name, of])
        else:
            self.say_3(b'var % %', [self.target(x), self.goType(x.t)])
        if x.t.kind == 8 and self.local(x) != b'_':
            self.say(b'_ = %', self.local(x))

    def does_DoNames(self, s):
        got = self.kept(self.go(s.value))
        for i in range(len(s.named)):
            x = s.named[i]
            name = self.target(x)
            if name != b'_':
                self.say_3(b'% := %.a%', [name, got, num_1(i).said()])

    def does_DoAssign(self, s):
        self.p.covered(s)
        place = s.to
        v = self.go(s.value)
        to_ = self.piece(place)
        if to_.lines and not s.value.isFixed() or not place.isQuiet() and not s.value.isStill() or not s.value.isQuiet() and not place.isStillThere():
            v = self.kept(v)
        self.lines.extend(to_.lines)
        self.say_3(b'% = %', [to_.text, v])

    def does_DoChange(self, s):
        place = s.to
        by = self.go(s.value)
        if not s.value.isQuiet():
            by = self.kept(by)
        to_ = self.piece(place)
        if to_.lines and not s.value.isFixed() or not place.isQuiet() and not s.value.isStill():
            by = self.kept(by)
        self.lines.extend(to_.lines)
        name = to_.text
        if not place.isQuiet() or place.is_.tag == 'vIndex':
            name = filled_4(b'(*%)', [self.kept(filled_4(b'&%', [name]))])
        self.say_3(b'% = %', [name, self.worked(s.op, place.t, name, by, s.value)])

    def does_DoSay(self, s):
        t = s.value.t
        of = self.go(s.value)
        if t.kind == 17:
            self.say_2(of)
        else:
            self.say(b'_ = %', of)

    def does_DoOtherwise(self, s):
        t = s.value.t
        got = self.kept(self.go(s.value))
        s.told.text = got if t.isNil() else filled_4(b'%.v', [got])
        self.say(b'if % == nil {' if t.isNil() else b'if !%.ok {', got)
        self.under(s.body)
        self.say_2(b'}')
        if then := None if s.then is None else s.then.copy():
            does(self, then)

    def structOf(self, t, name):
        fields = self.p.fieldsOf(t)
        self.say(b'type % struct {', name)
        if t.kind == 5:
            self.say_2(b'\ttag__ uint32')
        for i in range(len(fields.names)):
            of = self.goType(fields.types[i])
            self.say_3(b'\t% %', [self.own(fields.names[i]), of])
        self.say_2(b'}')


class Todo(Struct_):
    _f = {'name': b'', 'struct_': None, 'of': None}


class GoDefer(Struct_):
    _f = {'body': None, 'flag': b''}


class GoEach(Struct_):
    _f = {'s': None, 'around': None, 'outLabel': b'', 'within': list}
    _vals = {'within': 0}


class GoPiece(Struct_):
    _f = {'text': b'', 'lines': list}
    _vals = {'lines': 0}


class Texts(Struct_):
    _f = {'of': list}
    _vals = {'of': 0}


class YieldScan(Struct_):
    _f = {'yields': 0, 'hasRet': False, 'ok': False, 'locals_': list}
    _vals = {'locals_': 0}


def main(args):
    status = 0
    if len(args) > 1:
        cmd = args[1]
        if same(cmd, b'fmt') and len(args) > 2:
            status
        if same(cmd, b'ar') and len(args) > 2:
            try:
                buildArchive(rest_(args, 2))
            except Thrown_:
                return 1
            return 0
        if same(cmd, b'bind') and len(args) > 2:
            pass
        if same(cmd, b'check') and len(args) > 2:
            try:
                program(rest_(args, 2), False)
            except Thrown_:
                return 1
            return 0
        if same(cmd, b'cc') and len(args) > 2:
            try:
                program(rest_(args, 2), True)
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
    rawPaths = []
    kinds = []
    i = 0
    while i < len(args):
        arg = args[i]
        if same(arg, b'-o'):
            if i + 1 >= len(args):
                e = placeOf(b'shiton ar', 0).error(b'-o needs a value')
                saidOf(b'shiton', Err.make(e))
                raise Thrown_(Err.make(e))
            i += 1
            outPath = args[i]
        elif same(arg, b'-t'):
            if i + 1 >= len(args):
                e = placeOf(b'shiton ar', 0).error(b'-t needs a value')
                saidOf(b'shiton', Err.make(e))
                raise Thrown_(Err.make(e))
            i += 1
            listPath = args[i]
        elif same(arg, b'--c'):
            if i + 1 >= len(args):
                e = placeOf(b'shiton ar', 0).error(b'--c needs a value')
                saidOf(b'shiton', Err.make(e))
                raise Thrown_(Err.make(e))
            i += 1
            rawPaths.append(args[i])
            kinds.append(2)
        else:
            rawPaths.append(args[i])
            if arg.endswith(b'.sk'):
                kinds.append(0)
            else:
                kinds.append(1)
        i += 1
    if (lp := listPath) is not None:
        try:
            listArchive(lp)
        except Thrown_ as _err_182:
            e = _err_182.why.copy()
            saidOf(lp, e.copy())
            raise Thrown_(e)
        return
    if (out := outPath) is None:
        e = placeOf(b'shiton ar', 0).error(b'missing -o OUT.a')
        saidOf(b'shiton', Err.make(e))
        raise Thrown_(Err.make(e))
    if len(rawPaths) == 0:
        e = placeOf(b'shiton ar', 0).error(b'no input files')
        saidOf(b'shiton', Err.make(e))
        raise Thrown_(Err.make(e))
    names = archiveNames(rawPaths)
    entries = []
    for j in range(len(rawPaths)):
        rawPath = rawPaths[j]
        kind = kinds[j]
        try:
            bytes_ = readFile(rawPath)
        except Thrown_ as _err_183:
            e = _err_183.why.copy()
            saidOf(rawPath, e.copy())
            raise Thrown_(e)
        if kind == 0:
            bytes_
        entries.append(ArEntry(kind, names[j], bytes(bytes_)))
    sortEntries(entries)
    for j in range(1, len(entries)):
        if entries[j - 1].name == entries[j].name:
            e = placeOf(entries[j].name, 0).error(b'duplicate archive entry')
            saidOf(b'shiton', Err.make(e))
            raise Thrown_(Err.make(e))
    packed = packArchive(entries)
    writeAs(out, bytes(packed))


def placeOf(path, line):
    return Token(text=b'', path=path, line=line, column=1)


def saidOf(path, e):
    if e.tag == 'wrong':
        said(b'', e.copy().what())
        return
    said(b'', fmtStr(lambda f: f.out(path).out(b': ').out_4(e.copy())))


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


def onWriteZero():
    raise Thrown_(Err('code', 29))


def to_u8(x):
    if x > 255:
        notFits()
    return x & 255


def notFits():
    stopped(b'a number does not fit')


def stopped(text):
    said(b'sk: ', text)
    abort()


def said(what, text):
    wasiStderr(what)
    wasiStderr(text)
    wasiStderr(b'\n')


def wasiStderr(bytes_):
    if len(bytes_) == 0:
        return
    iov = c__wasi_ciovec(buf=(bytes_ or None), buf_len=len(bytes_))
    written = Box_(0)
    c__fd_write(2, iov, 1, written)


def abort():
    leave(134)


def leave(status):
    c__proc_exit(left(status))


def left(status):
    try:
        return status
    finally:
        pass


def fmtStr(build):
    b = Buf_()
    f = Fmt.make(b)
    try:
        build(f)
    except Thrown_:
        fatal(b'sk: fmtStr failed on Buffer')
    return bytes(b)


def write(b, data):
    b.extend(data)
    return len(data)


def flush(_u_184):
    return


def fatal(text):
    said(b'', text)
    leave(1)


def isWord(b):
    return b >= 97 and b <= 122 or b >= 65 and b <= 90 or b == 95 or isDigit(b)


def isDigit(b):
    return b >= 48 and b <= 57


def isVowel(first, second):
    if first == 105:
        return isDigit(second)
    return first in b'AEIO' and isWord(second)


def listArchive(path):
    raw = readFile(path)
    entries = readArchive(path, raw)
    f = sysO()
    for e in entries:
        f.out(arKindName(e.kind)).outChar(9).out(e.name).nl()
    f.flush()


def readFile(path):
    f = File(openFile(path, 524288, 0))
    try:
        return Reader.make(f).readAll()
    finally:
        f.close()


def openFile(path, flags, _u_185):
    s = path
    if len(s) == 0:
        raise Thrown_(Err('code', 44))
    wasiInitPaths()
    dirfd = 3
    rel = s
    joined = Buf_()
    if s[0] == 47:
        dirfd = G.WASI_ROOT_FD
        while rel and rel[0] == 47:
            rel = rest_(rel, 1)
        if len(rel) == 0:
            rel = b'.'
    elif G.WASI_CWD_FD >= 0:
        dirfd = G.WASI_CWD_FD
    elif G.WASI_ROOT_FD >= 0 and G.WASI_CWD:
        dirfd = G.WASI_ROOT_FD
        cwd = G.WASI_CWD
        while cwd and cwd[0] == 47:
            cwd = rest_(cwd, 1)
        if cwd:
            joined.extend(cwd)
            joined.append(47)
        joined.extend(s)
        rel = joined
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
    opened = c__path_open(dirfd, 1, (rel or None), len(rel), oflags, rights, rights, fdflags, fd)
    err = failed(opened)
    if err != 0:
        raise Thrown_(Err.make_2(err))
    return fd.v


def wasiInitPaths():
    if G.WASI_INIT:
        return
    G.WASI_INIT = True
    fd = 3
    _out_186 = False
    while True:
        while True:
            ps = c__wasi_prestat()
            err = failed(c__fd_prestat_get(fd, ps))
            if err != 0:
                _out_186 = True
                break
            if ps.tag == 0:
                name = Buf_()
                resize_buf_(name, ps.name_len)
                ok = True
                if ps.name_len != 0:
                    err2 = c__fd_prestat_dir_name(fd, Item_(name, 0), ps.name_len)
                    if failed(err2) != 0:
                        ok = False
                if ok:
                    s = name
                    if same(s, b'.') and G.WASI_CWD_FD < 0:
                        G.WASI_CWD_FD = fd
                    elif (same(s, b'/') or len(s) == 0) and G.WASI_ROOT_FD < 0:
                        G.WASI_ROOT_FD = fd
            fd += 1
        if _out_186:
            break
        break
    if G.WASI_CWD_FD >= 0 or G.WASI_ROOT_FD < 0:
        return


def failed(err):
    return err


def copy(dst, src):
    total = 0
    if bw := dst.asBuffered():
        while True:
            room = bw.next_(16384)
            n = src.read(room)
            if n == 0:
                bw.commit(0)
                return total
            bw.commit(n)
            total += n
    buf = bytearray(16384)
    while True:
        n = src.read(buf)
        if n == 0:
            return total
        dst.writeAll(part_mut_(buf, 0, n))
        total += n


def readArchive(path, raw):
    if len(raw) < 12 or not same(part_(raw, 0, 4), b'SKAR'):
        raise Thrown_(Err.make(badArchive(path, b'not a shiton archive')))
    ver = getU32Le(raw, 4)
    if ver != 1:
        raise Thrown_(Err.make(badArchive(path, b'unsupported shiton archive version')))
    count = getU32Le(raw, 8)
    pos = 12
    entries = []
    for _u_187 in range(count):
        if pos > len(raw) or len(raw) - pos < 16:
            raise Thrown_(Err.make(badArchive(path, b'truncated shiton archive index')))
        kind = getU32Le(raw, pos)
        nameLen = getU32Le(raw, pos + 4)
        dataOff = getU32Le(raw, pos + 8)
        dataLen = getU32Le(raw, pos + 12)
        pos += 16
        if kind > 2 or nameLen > len(raw) - pos:
            raise Thrown_(Err.make(badArchive(path, b'corrupt shiton archive index')))
        name = bytes(part_(raw, pos, nameLen))
        pos += nameLen
        if dataOff > len(raw) or dataLen > len(raw) - dataOff:
            raise Thrown_(Err.make(badArchive(path, b'corrupt shiton archive data range')))
        data = bytes(part_(raw, dataOff, dataLen))
        entries.append(ArEntry(kind, name, data))
    return entries


def badArchive(path, why):
    return placeOf(path, 0).error(why)


def getU32Le(s, at):
    return s[at] | (s[at + 1] << 8 & 4294967295) | (s[at + 2] << 16 & 4294967295) | (s[at + 3] << 24 & 4294967295)


def sysO():
    return Fmt.make_2(File(fd=1))


def arKindName(kind):
    if kind == 0:
        return b'src'
    if kind == 1:
        return b'asset'
    return b'c'


def archiveNames(rawPaths):
    norms = []
    baseCounts = {}
    seenNorm = set()
    relUsed = set()
    allAbs = len(rawPaths) > 0
    for p in rawPaths:
        n = pathClean(p)
        norms.append(n)
        if len(n) == 0 or indexAt(n, 0).v != 47:
            allAbs = False
            relUsed.add(n)
        if n not in seenNorm:
            seenNorm.add(n)
            base = fileOf(n)
            baseCounts[base] = orElse(baseCounts.get(base), 0) + 1
    out = []
    drop = commonDir(norms) if allAbs else 0
    for n in norms:
        base = fileOf(n)
        if orElse(baseCounts.get(base), 0) == 1:
            out.append(base)
        elif allAbs:
            out.append(bytes(rest_(n, drop)))
        elif n and indexAt(n, 0).v == 47:
            full = rest_(n, 1)
            comps = 2
            cand = suffixComponents(n, comps)
            _out_188 = False
            while True:
                while cand != full:
                    clash = bytes(cand) in relUsed
                    if not clash:
                        for other in norms:
                            if other != n and other and indexAt(other, 0).v == 47 and suffixComponents(other, comps) == cand:
                                clash = True
                    if not clash:
                        _out_188 = True
                        break
                    comps += 1
                    cand = suffixComponents(n, comps)
                if _out_188:
                    break
                break
            out.append(bytes(cand))
        else:
            out.append(n)
    return out


def pathClean(path):
    s = path
    if len(s) == 0:
        return b'.'
    abs_ = s[0] == 47
    parts = []
    for seg in split(s, 47):
        if seg and not same(seg, b'.'):
            if same(seg, b'..'):
                if parts and not same(parts[len(parts) - 1], b'..'):
                    pop_(parts)
                elif not abs_:
                    parts.append(seg)
            else:
                parts.append(seg)
    if len(parts) == 0:
        if abs_:
            return b'/'
        return b'.'
    b = Buf_()
    if abs_:
        b.append(47)
    for i in range(len(parts)):
        if i != 0:
            b.append(47)
        b.extend(parts[i])
    return bytes(b)


def split(s, by):
    at = 0
    while at < len(s):
        item = upTo(rest_(s, at), by)
        yield item
        at += len(item) + 1


def upTo(s, b):
    for i in range(len(s)):
        if s[i] == b:
            return part_(s, 0, i)
    return s


def indexAt(s, i):
    return Item_(s, i)


def fileOf(path):
    name = b''
    for part__ in split(path, 47):
        name = part__
    return bytes(name)


def commonDir(paths):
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
        while k > 0 and first[k - 1] != 47:
            k -= 1
        best = k
    return best


def suffixComponents(p, count):
    seen = 0
    i = len(p)
    while i > 0:
        i -= 1
        if p[i] == 47:
            seen += 1
            if seen == count:
                return rest_(p, i + 1)
    return rest_(p, 1)


def sortEntries(entries):
    sort(entries, ArEntry.unnamed)


def compare(a, b):
    return compare_2(a, b)


def compare_2(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return cmp_(a[i], b[i])
    return cmp_(len(a), len(b))


def packArchive(entries):
    indexSize = 12
    for e in entries:
        indexSize += 16 + len(e.name)
    b = Buf_()
    b.extend(b'SKAR')
    pushU32Le(b, 1)
    pushU32Le(b, len(entries))
    off = indexSize
    for e in entries:
        pushU32Le(b, e.kind)
        pushU32Le(b, len(e.name))
        pushU32Le(b, off)
        pushU32Le(b, len(e.data))
        b.extend(e.name)
        off += len(e.data)
    for e in entries:
        b.extend(e.data)
    return b.copy()


def pushU32Le(b, n):
    b.append(to_u8_2(n & 255))
    b.append(to_u8_2(n >> 8 & 255))
    b.append(to_u8_2(n >> 16 & 255))
    b.append(to_u8_2(n >> 24 & 255))


def to_u8_2(x):
    if x > 255:
        notFits()
    return x & 255


def writeAs(path, of):
    try:
        writeFile(path, of)
    except Thrown_ as _err_189:
        e = _err_189.why.copy()
        saidOf(path, e.copy())
        raise Thrown_(e)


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
    if emit and o.to is None:
        e = placeOf(b'shiton cc', 0).error(b'missing -o OUT')
        saidOf(b'shiton', Err.make(e))
        raise Thrown_(Err.make(e))
    for i in o.files:
        path = args[i]
        if isArchivePath(path):
            try:
                o.loadArchive(path)
            except Thrown_ as _err_190:
                e = _err_190.why.copy()
                saidOf(path, e.copy())
                raise Thrown_(e)
    try:
        o.raiseAll()
    except Thrown_ as _err_191:
        e = _err_191.why.copy()
        saidOf(b'shiton', e.copy())
        raise Thrown_(e)
    if isRaised(b'coverage'):
        G.COVERING = Cover()
    seenAr = set()
    for i in o.files:
        path = args[i]
        if isArchivePath(path):
            if path not in seenAr and (ar := o.archives.get(path)):
                seenAr.add(path)
                try:
                    o.parsedArchive(ar)
                except Thrown_ as _err_192:
                    e = _err_192.why.copy()
                    saidOf(path, e.copy())
                    raise Thrown_(e)
        else:
            try:
                o.parsed(path)
            except Thrown_ as _err_193:
                e = _err_193.why.copy()
                saidOf(path, e.copy())
                raise Thrown_(e)
    if not o.given:
        o.names.add(bytes(G.WASI_NAMES))
    if cv := G.COVERING:
        try:
            o.counts(cv)
        except Thrown_ as _err_194:
            e = _err_194.why.copy()
            saidOf(b'shiton', e.copy())
            raise Thrown_(e)
    try:
        p = checked(o.items, o.names, o.assets)
    except Thrown_ as _err_195:
        e = _err_195.why.copy()
        saidOf(b'shiton', e.copy())
        raise Thrown_(e)
    if not isRaised(b'python'):
        try:
            p.unthrown()
        except Thrown_ as _err_196:
            e = _err_196.why.copy()
            saidOf(b'shiton', e.copy())
            raise Thrown_(e)
    p.compactConstArrays()
    try:
        p.checkNoComptimeSurvives()
    except Thrown_ as _err_197:
        e = _err_197.why.copy()
        saidOf(b'shiton', e.copy())
        raise Thrown_(e)
    if (to_ := o.to) is None:
        return
    outName = orElse(o.name, pathStem(to_))
    try:
        made = p.madeAs(outName, to_, o.llvm)
    except Thrown_ as _err_198:
        e = _err_198.why.copy()
        saidOf(b'shiton', e.copy())
        raise Thrown_(e)
    writeAs(to_, made)
    if cv := G.COVERING:
        writeAs(filled_2(b'%.cover', to_), cv.said())


def knowTypes():
    kind_ = 0
    for name in split(b'||bool|Unit|||||||||null|a list||||Never|pending', 124):
        G.BASICS.append(named(kind_, bytes(name)))
        kind_ += 1
    for name in split(b'i8 i16 i32 i64 u8 u16 u32 u64', 32):
        t = Type(kind=0, name=bytes(name), count=orElse(number(rest_(name, 1)), 0))
        G.INTS.append(t.theOne())
        G.PLAIN[t.name] = t.theOne()
    G.PLAIN[b'usize'] = int_(6)
    G.PLAIN[b'isize'] = int_(2)
    G.PLAIN[b'bool'] = boolean()
    G.PLAIN[b'Unit'] = nothing()
    G.PLAIN[b'Never'] = basic(17)
    G.PLAIN[b'Null'] = basic(12)


def named(kind, name):
    t = Type(kind=kind, name=name)
    return t.theOne()


def all_(items):
    for x in items:
        if not x:
            return False
    return True


def number(s):
    if (n := parseAccumU64(s, 10, 4294967295)) is None:
        return None
    return to_u32(n)


def parseAccumU64(digits, base, limit):
    if len(digits) == 0 or base < 2 or base > 36:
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
        if d >= b or d > limit:
            return None
        if val > (limit - d) // b:
            return None
        val = val * b + d
    return val


def to_u32(x):
    if x > 4294967295:
        notFits()
    return x & 4294967295


def int_(which):
    return G.INTS[which]


def boolean():
    return basic(2)


def basic(kind):
    return G.BASICS[kind]


def nothing():
    return basic(3)


def noNames():
    n = NamesOfC()
    for _u_199 in range(8):
        added_(n.of, {})
    return n


def rstrip(s):
    end = len(s)
    while end != 0 and isSpace(s[end - 1]):
        end -= 1
    return part_(s, 0, end)


def isSpace(b):
    return b == 32 or b >= 9 and b <= 13


def groupOf(name):
    i = 0
    for word in split(b'functions consts values vars types structs opaque absent', 32):
        if word == name:
            return i
        i += 1
    return None


def part(t, off, count):
    return part_(t, off, count)


def isArchivePath(path):
    return ends(path, b'.a')


def ends(s, with_):
    return s.endswith(with_)


def knowAll():
    know(b'fn struct union interface enum type const var if when else for in', 0)
    know(b'match', 0)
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
        G.KNOWN[bytes(word)] = binds


def raise_(flag):
    G.FLAGS_UP.add(flag)


def filled(what, of):
    def _fn_200(f):
        at = 0
        for part in what:
            for letter in part:
                if letter != 37:
                    f.outChar(letter)
                else:
                    f.out(of[at])
                    at += 1
    return fmtStr(_fn_200)


def wrongFlag(flag, what):
    return placeOf(filled_2(b'--flag %', flag), 0).error(what)


def filled_2(what, a):
    return filled_3(what, a, a)


def filled_3(what, a, b):
    def _fn_201(f):
        at = 0
        for letter in what:
            if letter != 37:
                f.outChar(letter)
            else:
                f.out_5(a if at == 0 else b)
                at += 1
    return fmtStr(_fn_201)


def isFlag(flag):
    s = flag
    for b in s:
        if not isWord(b):
            return False
    return len(s) > 0 and not isDigit(s[0]) and flag not in G.KNOWN


def isRaised(flag):
    return bytes(flag) in G.FLAGS_UP


def isBuilt(path, of):
    line = upTo(of, 10)
    count = len(b'// sk:build')
    if not begins(line, b'// sk:build'):
        return True
    asks = Buf_()
    for _u_202 in range(count):
        asks.append(32)
    asks.extend(rest_(line, count))
    l = lexer(path, while_(asks, unnamed))
    l.line = 1
    if len(asks) == count or asks[count] != 32:
        raise Thrown_(Err.make(l.wrongAt(count + 1, b'a flag is needed here, after a space')))
    l.read(asks)
    l.put(11, len(line) + 1)
    p = Parser.make(l)
    e = p.expression()
    p.ends()
    return e.isOf()


def begins(s, with_):
    return len(s) >= len(with_) and part_(s, 0, len(with_)) == with_


def unnamed(b):
    return b == 32


def while_(s, right):
    for i in range(len(s)):
        if not right(s[i]):
            return i
    return len(s)


def lexer(path, depth):
    if len(G.KNOWN) == 0:
        knowAll()
    l = Lexer(path=path)
    l.depths.append(depth)
    return l


def quoted(s):
    by = 34 if 39 in s and 34 not in s else 39
    return fmtStr(lambda f: f.outChar(by).out_5(s).outChar(by))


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
    if b in (34, 39):
        if (count := quotedIn(s)) is None:
            return TokSpan(0, 1)
        return TokSpan(3 if b == 34 else 4, count)
    if s.startswith(b'//'):
        return TokSpan(7, len(s))
    if len(s) > 1 and s[1] in b'=<>.':
        for mark in split(b'<<= >>= -> <= >= == != << += -= *= /= %= &= |= ^=', 32):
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
        i += 2 if s[i] == 92 else 1
    return None


def width(s):
    count = 0
    for b in s:
        if b & 192 != 128:
            count += 1
    return count


def lex(path, of):
    l = lexer(path, 0)
    for line in split(of, 10):
        l.line += 1
        l.read(line)
    if open_ := pop_(l.brackets):
        raise Thrown_(Err.make(open_.error_3(b'% is not closed', quoted(open_.text))))
    l.line += 1
    for _u_203 in range(1, len(l.depths)):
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


def pathBase(path):
    s = path
    if len(s) == 0:
        return b'.'
    while len(s) > 1 and s[len(s) - 1] == 47:
        s = part_(s, 0, len(s) - 1)
    if len(s) == 1 and s[0] == 47:
        return b'/'
    slash = len(s)
    for i in range(len(s)):
        if s[i] == 47:
            slash = i
    if slash == len(s):
        return bytes(s)
    return bytes(rest_(s, slash + 1))


def filled_4(what, of):
    return filled([what], of)


def walk(all_, look):
    for i in range(len(all_)):
        if all_[i].walk(look):
            return True
    return False


def walk_2(e, look):
    if of := e:
        return of.walk(look)
    return False


def pathStem(path):
    base = pathBase(path)
    ext = pathExt(base)
    return bytes(part_(base, 0, len(base) - len(ext)))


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
    return bytes(rest_(base, dot))


def fmtAsU64(v):
    return v


def coverConstInt(name, val, line):
    at = Token(kind=1, text=name, path=b'coverage', line=line, column=1)
    return Global(constant=True, value=indexLitExpr(val, at), said=Said()).asItem(at, at)


def indexLitExpr(idx, at):
    tok = Token(kind=12, text=b'', path=at.path, line=at.line, column=at.column, binds=idx)
    return Literal(b'').asExpr(tok)


def to_u32_2(x):
    if x < 0:
        notFits()
    return x & 4294967295


def checked(rawItems, names, assets):
    flatIfaces = desugarIfaces(rawItems)
    flatUnions = desugarUnions(flatIfaces)
    flatLits, litPools = desugarLiterals(flatUnions)
    items = flatLits
    p = Program(names=names, assets=assets)
    p.registerLitPools(litPools)
    G.SPAN_NAME = b''
    G.MUT_SPAN_NAME = b''
    for item in items:
        if item.is_.tag == 'function':
            item.at.isNamed()
        if struct_ := item.is_.get('struct_'):
            for i in range(len(struct_.fields)):
                struct_.fields[i].name.isNamed()
    for item in items:
        if item.is_.tag != 'function' and item.is_.tag != 'enum_' and item.is_.tag != 'constBlock':
            p.named(item)
    p.synthesizeBaseConstructs()
    for item in items:
        if f := item.is_.get('function'):
            p.function(item.at, f)
    for _u_204, alias in list(p.aliases.items()):
        letters = asLetters(alias.types)
        p.aliased_2(alias, letters.types, alias.at)
    p.synthesizeErr(items)
    p.apart()
    p.checkZeroConstructs()
    p.synthesizeConstructs()
    if er := p.hookRecord(124):
        errType = compound(5, er.name, [])
    else:
        errType = None
    for _u_205, fns in list(p.functions.items()):
        for f in fns.of:
            if len(f.letters) == 0 and not f.foreign and not f.isSynthMaker() and (not f.fromArchive or f.intrinsic != 0 or p.entry is f or G.COVERING or errType and len(f.params) == 1 and f.params[0] is errType):
                p.instance(f, Letters(), None)
    for _u_206, g in list(p.globals_.items()):
        if g.name not in (b'__sk_ints', b'__sk_strs') and (not g.fromArchive or not g.fixed or g.intrinsic != 0 or G.COVERING is not None):
            p.knownGlobal(g)
    if p.initActs:
        p.makeInitFn()
    for _u_207, record in list(p.records.items()):
        if len(record.types) == 0:
            for i in range(len(record.fields)):
                field = record.fields[i]
                p.sound(p.typeOf_6(field, Letters()), field.name)
    p.checkAll()
    for item in items:
        if cb := item.is_.get('constBlock'):
            p.checkConst(cb.body)
    p.checkAll()
    if (f := p.entry) and f.instances and f.instances[0].result is not int_(2):
        raise Thrown_(Err.make(f.at.error(b'@entry is fn(args: []Str) -> i32')))
    p.foldProgram()
    return p


def desugarIfaces(items):
    infos = {}
    order = []
    for i in range(len(items)):
        item = items[i]
        if iface := item.is_.get('iface'):
            name = item.at.text
            item.at.isNamed()
            if name in infos:
                raise Thrown_(Err.make(item.at.error_2(b'% is there already', name)))
            info = IfaceInfo(name=name, at=item.at, first=item.first, ast=iface)
            infos[name] = info
            order.append(info)
    out = []
    if len(order) == 0:
        out.extend(items)
        return out.copy()
    for info in order:
        resolveIface(infos, info)
    takenLetters = []
    for i in range(len(items)):
        item = items[i]
        if (item.is_.tag == 'struct_' or item.is_.tag == 'iface' or item.is_.tag == 'alias') and len(item.at.text) == 1:
            takenLetters.append(item.at.text)
    next_ = 0
    for i in range(len(items)):
        item = items[i]
        if item.is_.tag == 'iface':
            order[next_].emitIfaceItems(takenLetters, out)
            next_ += 1
        else:
            out.append(item)
    return out.copy()


def resolveIface(infos, info):
    if info.state == 2:
        return
    if info.state == 1:
        raise Thrown_(Err.make(info.at.error_2(b'interface % embeds itself', info.name)))
    info.state = 1
    selfArgs = ifaceSelfArgs(info.ast.types, info.at)
    selfSh = namedShape(info.name, selfArgs, info.at)
    for i in range(len(info.ast.embeds)):
        embSh = info.ast.embeds[i]
        if not (embNamed := embSh.is_.get('named')):
            raise Thrown_(Err.make(embSh.at.error_2(b'interface % embeds only interfaces', info.name)))
        if not (sub := infos.get(embNamed.name)):
            raise Thrown_(Err.make(embSh.at.error_5(b'interface % embeds only interfaces, not %', [info.name, embNamed.name])))
        if len(embNamed.args) != len(sub.ast.types):
            raise Thrown_(Err.make(embSh.at.error_5(b'% is of % types, not of %', [sub.name, num_1(len(sub.ast.types)).said(), num_1(len(embNamed.args)).said()])))
        resolveIface(infos, sub)
        if sub.isMut:
            info.isMut = True
        fname = filled_4(b'e%_', [num_1(i).said()])
        dPath = []
        dPath.append(fname)
        dArgs = []
        dArgs.extend([_x.copy() for _x in embNamed.args])
        info.directEmbeds.append(IfaceEmbedInfo(sub, dArgs, dPath, fname))
        hasDirect = False
        for prev in info.allEmbeds:
            if prev.target.name == sub.name and shapesSame(prev.targetArgs, embNamed.args):
                hasDirect = True
        if not hasDirect:
            eArgs = []
            ePath = []
            eArgs.extend([_x.copy() for _x in embNamed.args])
            ePath.append(fname)
            info.allEmbeds.append(IfaceEmbedInfo(sub, eArgs, ePath, fname))
        for te in sub.allEmbeds:
            tArgs = []
            for j in range(len(te.targetArgs)):
                tArgs.append(te.targetArgs[j].shapeSubst(sub.ast.types, embNamed.args))
            hasTrans = False
            for prev in info.allEmbeds:
                if prev.target.name == te.target.name and shapesSame(prev.targetArgs, tArgs):
                    hasTrans = True
            if not hasTrans:
                tPath = []
                tPath.append(fname)
                tPath.extend(te.path)
                info.allEmbeds.append(IfaceEmbedInfo(te.target, tArgs.copy(), tPath, fname))
        for sl in sub.slots:
            oArgs = []
            for j in range(len(sl.originArgs)):
                oArgs.append(sl.originArgs[j].shapeSubst(sub.ast.types, embNamed.args))
            dupSame = False
            for prev in info.slots:
                if prev.name == sl.name:
                    if prev.originName == sl.originName and shapesSame(prev.originArgs, oArgs):
                        dupSame = True
                    else:
                        raise Thrown_(Err.make(embSh.at.error_5(b'method % is declared twice in interface %', [sl.name, info.name])))
            if not dupSame:
                sParams = []
                for j in range(len(sl.params)):
                    sParams.append(maybeSubst(None if sl.params[j] is None else sl.params[j].copy(), sub.ast.types, embNamed.args))
                sNames = []
                sNames.extend(sl.paramNames)
                sRes = maybeSubst(None if sl.result is None else sl.result.copy(), sub.ast.types, embNamed.args)
                sPath = []
                sPath.append(fname)
                sPath.extend(sl.path)
                info.slots.append(IfaceMethodInfo(sl.name, sl.at, sl.recMut, sParams.copy(), sNames, sRes, sl.throws_, sl.originName, oArgs.copy(), sPath))
    for m in info.ast.methods:
        m.name.isNamed()
        for prev in info.slots:
            if prev.name == m.name.text:
                raise Thrown_(Err.make(m.name.error_5(b'method % is declared twice in interface %', [m.name.text, info.name])))
        first = None
        if m.head.params:
            first = None if m.head.params[0].of is None else m.head.params[0].of.copy()
        if not (sh0 := first):
            raise Thrown_(Err.make(m.name.error_5(b'first parameter of % in interface % is %, *% or *mut %', [m.name.text, info.name, info.name, info.name, info.name])))
        recMut = False
        recTo = sh0.copy()
        if ptr := sh0.is_.get('pointerTo'):
            recMut = ptr.changes
            recTo.set(ptr.of.copy())
        if not recTo.shapeSame(selfSh):
            raise Thrown_(Err.make(sh0.at.error_5(b'first parameter of % in interface % is %, *% or *mut %', [m.name.text, info.name, info.name, info.name, info.name])))
        if recMut:
            info.isMut = True
        sParams = []
        sNames = []
        sNames.append(m.head.params[0].name)
        for i in range(1, len(m.head.params)):
            sParams.append(None if m.head.params[i].of is None else m.head.params[i].of.copy())
            sNames.append(m.head.params[i].name)
        oArgs = ifaceSelfArgs(info.ast.types, m.name)
        emptyPath = []
        mi = IfaceMethodInfo(m.name.text, m.name, recMut, sParams.copy(), sNames.copy(), None if m.head.result is None else m.head.result.copy(), m.head.throws_, info.name, oArgs, emptyPath)
        info.ownMethods.append(mi)
        oArgs2 = ifaceSelfArgs(info.ast.types, m.name)
        sParams2 = []
        sNames2 = []
        emptyPath2 = []
        sParams2.extend([None if _x is None else _x.copy() for _x in sParams])
        sNames2.extend(sNames)
        info.slots.append(IfaceMethodInfo(m.name.text, m.name, recMut, sParams2, sNames2, None if m.head.result is None else m.head.result.copy(), m.head.throws_, info.name, oArgs2, emptyPath2))
    info.state = 2


def ifaceSelfArgs(types, at):
    out = []
    for t in types:
        out.append(simpleShape(t, at))
    return out


def simpleShape(name, at):
    none = []
    return Named(name=name, args=none).asShape(at)


def namedShape(name, args, at):
    xs = []
    xs.extend([_x.copy() for _x in args])
    return Named(name=name, args=xs).asShape(at)


def shapesSame(a, b):
    if len(a) != len(b):
        return False
    for i in range(len(a)):
        if not a[i].shapeSame(b[i]):
            return False
    return True


def maybeSame(a, b):
    if not (x := a):
        return b is None
    if not (y := b):
        return False
    return x.shapeSame(y)


def maybeSubst(s, params, args):
    if not (x := s):
        return None
    return x.shapeSubst(params, args)


def ifaceObjName(name):
    return filled_4(b'%_Obj', [name])


def ifaceVtName(name):
    return filled_4(b'%_VTable', [name])


def ptrShape(changes, to_, at):
    return PointerTo(changes=changes, of=to_).asShape(at)


def pickImplLetter(used):
    pool = b'IXYZUVWABCDEFGHJKLMNOPQRST'
    for i in range(len(pool)):
        cand = bytes(part_(pool, i, 1))
        taken = False
        for u in used:
            if u == cand:
                taken = True
        if not taken:
            return cand
    return b'Impl_'


def desugarUnions(items):
    takenLetters = []
    for i in range(len(items)):
        item = items[i]
        if (item.is_.tag == 'struct_' or item.is_.tag == 'iface' or item.is_.tag == 'alias') and len(item.at.text) == 1:
            takenLetters.append(item.at.text)
    out = []
    for i in range(len(items)):
        item = items[i]
        out.append(item)
        if (st := item.is_.get('struct_')) and st.isUnion and st.fields:
            fnames = []
            fats = []
            for j in range(len(st.fields)):
                fnames.append(st.fields[j].name.text)
                fats.append(st.fields[j].name)
            out.append(emitUnionVisit(item.at.text, st.types, takenLetters, fnames, fats, item.at, item.first))
    return out


def emitUnionVisit(name, types, takenLetters, fieldNames, fieldAts, at, first):
    usedVis = []
    usedVis.extend(types)
    usedVis.extend(takenLetters)
    visLetter = pickVisitorLetter(usedVis)
    fnTypes = []
    fnTypes.extend(types)
    fnTypes.append(visLetter)
    selfArgs = ifaceSelfArgs(types, at)
    selfSh = namedShape(name, selfArgs, at)
    params = []
    params.append(Param(at.atNamed(b'u_'), ptrShape(False, selfSh, at)))
    params.append(Param(at.atNamed(b'vis_'), simpleShape(visLetter, at)))
    body = Body()
    for i in range(len(fieldNames)):
        fname = fieldNames[i]
        fat = fieldAts[i]
        uExpr = Name(b'u_').asExpr(fat.atNamed(b'u_'))
        visExpr = Name(b'vis_').asExpr(fat.atNamed(b'vis_'))
        vExpr = Name(b'v_').asExpr(fat.atNamed(b'v_'))
        test = Field(of=uExpr, name=fname).asExpr(fat)
        callArgs = Args()
        callArgs.of.append(strLitExpr(fname, fat))
        callArgs.of.append(vExpr)
        callTypes = []
        call = Call(on=visExpr, name=b'visitValue', types=callTypes, args=callArgs).asExpr(fat)
        thenBody = Body()
        thenBody.steps.append(Return(call).asStep(fat, fat))
        ifStep = If(word=b'if', name=fat.atNamed(b'v_'), test=test, body=thenBody, otherwise=None).asStep(fat, fat)
        body.steps.append(ifStep)
    body.steps.append(Loop(test=None, body=Body()).asStep(at, at))
    head = Head(params=params, throws_=False, result=None)
    said = Said(auto_=True, autoThrows=True)
    return Function(types=fnTypes, head=head, body=body, foreign=None, said=said).asItem(at.atNamed(b'visit'), first)


def pickVisitorLetter(used):
    taken = False
    for u in used:
        if u == b'V':
            taken = True
    if not taken:
        return b'V'
    got = pickImplLetter(used)
    if got == b'Impl_':
        return b'Vis_'
    return got


def strLitExpr(text, at):
    quoted = filled_4(b'"%"', [text])
    tok = Token(kind=3, text=quoted, path=at.path, line=at.line, column=at.column)
    return Literal(quoted).asExpr(tok)


def desugarLiterals(items):
    lp = LitPools()
    out = []
    for i in range(len(items)):
        item = items[i]
        at = item.at
        first = item.first
        if x := item.is_.get('function'):
            body = None
            if bd := x.body:
                body = lp.desugarBody(bd)
            types = []
            types.extend(x.types)
            out.append(Function(types=types, head=lp.desugarHead(x.head), body=body, foreign=x.foreign, said=x.said.copy()).asItem(at, first))
        elif x := item.is_.get('struct_'):
            if (en := x.said.errorName) is not None:
                lp.internStr(en)
            fields = []
            for fl in x.fields:
                fields.append(Slot(fl.name, lp.desugarShape(fl.of.copy())))
            types = []
            types.extend(x.types)
            out.append(Struct(types=types, fields=fields.copy(), foreign=x.foreign, isUnion=x.isUnion, said=x.said.copy()).asItem(at, first))
        elif x := item.is_.get('iface'):
            out.append(x.asItem(at, first))
        elif x := item.is_.get('enum_'):
            prevName = b''
            for j in range(len(x.members)):
                m = x.members[j]
                mAt = m.name
                if given := None if m.value is None else m.value.copy():
                    valE = lp.desugarExpr(given)
                else:
                    if j == 0:
                        zIdx = lp.internInt(BigInt())
                        valE = poolRefExpr(b'__sk_ints', zIdx, mAt)
                    else:
                        oneIdx = lp.internInt(BigInt.make(1))
                        oneExpr = poolRefExpr(b'__sk_ints', oneIdx, mAt)
                        prevRef = Name(prevName).asExpr(mAt)
                        valE = Binary(op=b'+', binds=0, left=prevRef, right=oneExpr).asExpr(mAt)
                out.append(Global(constant=True, value=valE, said=Said()).asItem(mAt, mAt))
                prevName = mAt.text
        elif x := item.is_.get('alias'):
            if (en := x.said.errorName) is not None:
                lp.internStr(en)
            types = []
            types.extend(x.types)
            out.append(Alias(types=types, of=lp.desugarShape(x.of.copy()), said=x.said.copy()).asItem(at, first))
        elif x := item.is_.get('global'):
            out.append(Global(constant=x.constant, value=lp.desugarExpr(x.value.copy()), said=x.said.copy()).asItem(at, first))
        elif x := item.is_.get('constBlock'):
            out.append(ConstBlock(body=lp.desugarBody(x.body)).asItem(at, first))
        else:
            while True:
                pass
    return (out, lp)


def bigTrimLen(src):
    n = len(src)
    while n > 0 and src[n - 1] == 0:
        n -= 1
    return n


def to_i32(x):
    if x > 2147483647:
        notFits()
    return signed_(x, 32)


def bigAddMag(neg, a, b):
    na = a.copy().bigLen()
    nb = b.copy().bigLen()
    if na < nb:
        return bigAddMag(neg, b, a)
    if na == 0:
        return BigInt()
    cap = na + 1
    out = BigInt()
    h = out.data.grownRaw(0, cap)
    dst = out.data.items(h, cap)
    la = a.bigLimbs()
    lb = b.bigLimbs()
    carry = 0
    for i in range(nb):
        sum_ = la[i] + lb[i] + carry
        dst[i] = sum_ & 4294967295
        carry = sum_ >> 32
    for i in range(nb, na):
        sum_ = la[i] + carry
        dst[i] = sum_ & 4294967295
        carry = sum_ >> 32
    n = na
    if carry != 0:
        dst[na] = carry & 4294967295
        n = cap
    h.signLen = 0 - to_i32(n) if neg else to_i32(n)
    return out


def bigSubMag(neg, a, b):
    na = a.copy().bigLen()
    nb = b.copy().bigLen()
    if na == 0:
        return BigInt()
    out = BigInt()
    final = 0
    h = out.data.grownRaw(0, na)
    dst = out.data.items(h, na)
    la = a.bigLimbs()
    lb = b.bigLimbs()
    borrow = 0
    for i in range(nb):
        diff = (((la[i] - lb[i]) & 18446744073709551615) - borrow) & 18446744073709551615
        dst[i] = diff & 4294967295
        borrow = diff >> 63
    for i in range(nb, na):
        diff = (la[i] - borrow) & 18446744073709551615
        dst[i] = diff & 4294967295
        borrow = diff >> 63
    final = bigTrimLen(dst)
    if final == 0:
        return BigInt()
    h.signLen = 0 - to_i32(final) if neg else to_i32(final)
    if na - final > 2:
        return bigCopyPrefix(neg, out, final)
    return out


def bigCopyPrefix(neg, src, n):
    if n == 0:
        return BigInt()
    out = BigInt()
    h = out.data.grownRaw(0, n)
    h.signLen = 0 - to_i32(n) if neg else to_i32(n)
    copy_slice_(out.data.items(h, n), part_(src.bigLimbs(), 0, n))
    return out


def bigFromTwosVec(v):
    w = len(v)
    if w == 0:
        return BigInt()
    if v[w - 1] == 0:
        return bigFromVec(False, v, w - 1)
    seen = False
    for i in range(w):
        limb = v[i]
        if not seen:
            if limb != 0:
                v[i] = (0 - limb) & 4294967295
                seen = True
        else:
            v[i] = limb ^ 4294967295
    if not seen:
        return BigInt()
    return bigFromVec(True, v, w)


def bigFromVec(neg, v, limit):
    n = bigTrimLen(part_(v, 0, limit))
    if n == 0:
        return BigInt()
    out = BigInt()
    h = out.data.grownRaw(0, n)
    h.signLen = 0 - to_i32(n) if neg else to_i32(n)
    copy_slice_(out.data.items(h, n), part_(v, 0, n))
    return out


def to_u64(x):
    self = 0
    if not (h := x.data.head()):
        self = 0
        return self
    if h.signLen < 0 or h.signLen > 2:
        notFits()
    if h.signLen == 1:
        limbs = x.data.items(h, 1)
        self = limbs[0]
    else:
        limbs = x.data.items(h, 2)
        self = limbs[0] | (limbs[1] << 32 & 18446744073709551615)
    return self


def bigCopySuffix(neg, src, off):
    na = src.copy().bigLen()
    if off >= na:
        return BigInt()
    n = na - off
    out = BigInt()
    h = out.data.grownRaw(0, n)
    h.signLen = 0 - to_i32(n) if neg else to_i32(n)
    copy_slice_(out.data.items(h, n), rest_(src.bigLimbs(), off))
    return out


def bigFromWord(neg, w):
    if w == 0:
        return BigInt()
    out = BigInt()
    h = out.data.grownRaw(0, 1)
    h.signLen = -1 if neg else 1
    limbs = out.data.items(h, 1)
    limbs[0] = w
    return out


def poolRefExpr(poolName, idx, at):
    base = Name(poolName).asExpr(at)
    return Index(of=base, index=indexLitExpr(idx, at)).asExpr(at)


def nowhere(name):
    return Token(kind=1, text=name, path=b'<none>', line=1, column=1)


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


def one(kind, of, changes):
    t = Type(kind=kind, name=b'', changes=changes)
    t.of.append(of)
    return t.theOne()


def isOfLanguage(name):
    return name in (b'wrap', b'cast', b'embed', b'assert', b'compiles')


def asLetters(types):
    l = Letters()
    for name in types:
        l.indexPut(name, named(11, name))
    return l


def compound(kind, name, of):
    t = Type(kind=kind, name=name)
    t.of.extend(of)
    return t.theOne()


def parseJson(text):
    dom = JsonDomSink()
    parseJson_2(text, JsonSink.make(dom))
    return dom.root.copy()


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
    def _fn_208(tag, flag, data):
        if tag == 0:
            return sink.onNull()
        if tag == 1:
            return sink.onBool(flag)
        if tag == 2:
            return sink.onNumber(data)
        if tag == 3:
            return sink.onString(data)
        if tag == 4:
            return sink.onKey(data)
        if tag == 5:
            return sink.onArrayBegin()
        if tag == 6:
            return sink.onArrayEnd()
        if tag == 7:
            return sink.onObjectBegin()
        return sink.onObjectEnd()
    emit = _fn_208
    if (err := py_parse_json_(text, emit, line, col)) is not None:
        raise Thrown_(Err.make_3(ParseError(line.v, col.v, err)))


def get(v, key):
    if (o := v.get('obj')) is not None:
        return o.get(key)
    return None


def structOfC(name):
    return compound(4, filled_2(b'c.%', name), [])


def frameOf(name, result, throws_):
    return Frame(name=name, result=result, throws_=throws_)


def made(said_):
    if t := said_:
        return one(16, t, False)
    return basic(16)


def variable(name, t, at, depth_):
    G.NEXT_VAR_ID += 1
    return Var(id_=G.NEXT_VAR_ID, name=name, t=t, at=at, depth=depth_)


def isCamelCase(s):
    if len(s) == 0 or s[0] < 97 or s[0] > 122:
        return False
    for i in range(1, len(s)):
        if s[i] == 95 and i + 1 != len(s):
            return False
    return True


def kText(bytes_):
    return Kind('vText', bytes_)


def isMention(s, e, name):
    if (of := name) is not None:
        if (x := e) and (named_ := x.is_.get('name')) and named_.name == of:
            return 2
    else:
        if (x := e) and (x.is_.tag == 'lambda' or x.is_.tag == 'gather'):
            return 1
        if (step_ := s) and step_.is_.tag == 'return_':
            return 2
    return 0


def propagateReady(ready):
    more = True
    while more:
        more = False
        for w in ready:
            values = []
            for r in w.first.returns:
                if v := r.value:
                    if of := v.pendingOf():
                        if (tw := of.waiting) and (t := tw.cur):
                            values.append(kGot().asValue(t, v.at))
                    else:
                        values.append(v)
            for tl in w.first.tails:
                v = tl.value
                if of := v.pendingOf():
                    if (tw := of.waiting) and (t := tw.cur):
                        values.append(kGot().asValue(t, v.at))
                else:
                    values.append(v)
            if values:
                try:
                    got = w.x.fn_.at.agreedReady(values)
                except Thrown_ as _err_209:
                    e = _err_209.why.copy()
                    raise Thrown_(w.x.blamed(e))
                if w.cur is not got:
                    w.cur = got
                    more = True


def kGot():
    return VGot().kGot()


def num(is_):
    return Num(False, 1 if is_ else 0)


def ofBits(below, bits):
    return signed(below, (0 - bits) & 18446744073709551615 if below else bits)


def signed(below, size):
    return Num(below and size != 0, size)


def folded(op, a, b, at, t):
    got_ = foldedIn(op, a, b, at, t)
    _got_210 = got_
    if _got_210 is None:
        raise Thrown_(Err.make(at.error(b'a number too large for the compiler')))
    return _got_210


def foldedIn(op, a, b, at, t):
    if op == b'+':
        return a.plus(b)
    if op == b'-':
        return a.plus(b.minus())
    if op == b'*':
        return a.times(b)
    if op in (b'/', b'%'):
        if b.isZero():
            raise Thrown_(Err.make(at.error(b'a division by 0')))
        if op == b'/':
            return signed(a.below != b.below, a.size // b.size)
        return signed(a.below, a.size % b.size)
    if op in (b'<<', b'>>'):
        if of := t:
            width_ = of.count
        else:
            width_ = 64
        if b.below or b.size >= width_:
            if of := t:
                what = of.said()
            else:
                what = b'number'
            raise Thrown_(Err.make(at.error_5(b'a shift by % of a %', [b.said(), what])))
        by = b.size & 4294967295
        if op == b'<<':
            if of := t:
                return of.wrapped(num_2((a.bitsOf() * ((1 << by & 18446744073709551615))) & 18446744073709551615))
            return a.times(num_2((1 << by & 18446744073709551615)))
        if a.below:
            return signed(True, (a.size - 1 >> by) + 1)
        return num_2(a.size >> by)
    x = a.bitsOf()
    y = b.bitsOf()
    if op == b'&':
        return ofBits(a.below and b.below, x & y)
    if op == b'|':
        return ofBits(a.below or b.below, x | y)
    return ofBits(a.below != b.below, x ^ y)


def isObviouslyImpureActs(acts):
    for i in range(len(acts)):
        is_ = acts[i].is_
        if s := is_.get('doLocal'):
            if (v := s.value) and v.isObviouslyImpureVal():
                return True
        elif s := is_.get('doNames'):
            if s.value.isObviouslyImpureVal():
                return True
        elif s := is_.get('doAssign'):
            if s.hitOf() is None and (s.to.isObviouslyImpureVal() or s.value.isObviouslyImpureVal()):
                return True
        elif s := is_.get('doChange'):
            if s.to.isObviouslyImpureVal() or s.value.isObviouslyImpureVal():
                return True
        elif s := is_.get('doSay'):
            if s.value.isObviouslyImpureVal():
                return True
        elif s := is_.get('doIf'):
            if s.test.isObviouslyImpureVal() or isObviouslyImpureActs(s.then) or isObviouslyImpureActs(s.other):
                return True
        elif s := is_.get('doLoop'):
            if (v := s.test) and v.isObviouslyImpureVal():
                return True
            if isObviouslyImpureActs(s.body):
                return True
        elif s := is_.get('doStep'):
            if isObviouslyImpureActs(s.body) or isObviouslyImpureActs(s.steps):
                return True
        elif s := is_.get('doBlock'):
            if isObviouslyImpureActs(s.body):
                return True
        elif s := is_.get('doBreak'):
            if (v := s.value) and v.isObviouslyImpureVal():
                return True
        elif s := is_.get('doReturn'):
            if s.thrown:
                return True
            if (v := s.value) and v.isObviouslyImpureVal():
                return True
        elif s := is_.get('doTail'):
            if s.value.isObviouslyImpureVal():
                return True
        elif s := is_.get('doDefer'):
            if isObviouslyImpureActs(s.body):
                return True
        elif s := is_.get('doEach'):
            if s.of.isObviouslyImpureVal() or isObviouslyImpureActs(s.body):
                return True
        elif s := is_.get('doYield'):
            if s.value.isObviouslyImpureVal():
                return True
        elif s := is_.get('doOtherwise'):
            if s.value.isObviouslyImpureVal() or isObviouslyImpureActs(s.body):
                return True
            if (th := None if s.then is None else s.then.copy()) and isObviouslyImpureActs([th.copy()]):
                return True
        else:
            return True
    return False


def memoKeyOf(tag, inst, args):
    b = Buf_()
    b.extend(tag)
    b.append(58)
    b.extend(toStr(inst.id_))
    b.append(40)
    for a in args:
        appendConstKey(b, a)
        b.append(59)
    b.append(41)
    return bytes(b)


def toStr(n):
    room = bytearray(10)
    return bytes(digitsIn(n, room))


def digitsIn(n, room):
    at = len(room)
    left = n
    while True:
        at -= 1
        room[at] = 48 + to_u8_2(left % 10)
        left //= 10
        if left == 0:
            return rest_mut_(room, at)


def appendConstKey(b, v):
    b.extend(v.t.said())
    b.append(58)
    if n := v.known():
        b.append(78)
        b.extend(n.said())
        return
    is_ = v.is_
    if is_.tag == 'vUnit':
        b.append(85)
        return
    if is_.tag == 'vNull':
        b.append(48)
        return
    if (s := is_.get('vText')) is not None:
        b.append(83)
        b.extend(toStr(len(s)))
        b.append(58)
        b.extend(s)
        return
    if (s := is_.get('vEmbed')) is not None:
        b.append(69)
        b.extend(toStr(len(s)))
        b.append(58)
        b.extend(s)
        return
    if bg := is_.get('vBig'):
        b.append(66)
        b.extend(bg.val.copy().toStr())
        return
    if fam := is_.get('vFam'):
        b.append(70)
        if h := fam.head:
            appendConstKey(b, h)
            b.append(91)
            for it in fam.items:
                appendConstKey(b, it)
                b.append(44)
            b.append(93)
        else:
            b.append(48)
        return
    if fnInst := is_.get('vFunction'):
        b.append(80)
        b.extend(toStr(fnInst.id_))
        return
    if g := is_.get('vGlobal'):
        b.append(71)
        b.extend(g.name)
        b.append(59)
        return
    if wf := is_.get('vField'):
        b.append(46)
        b.extend(toStr(wf.index))
        b.append(58)
        appendConstKey(b, v.of[0])
        return
    if is_.tag == 'vIndex':
        b.append(73)
        appendConstKey(b, v.of[0])
        b.append(91)
        appendConstKey(b, v.of[1])
        b.append(93)
        return
    if is_.tag == 'vAddress':
        b.append(38)
        appendConstKey(b, v.of[0])
        return
    if is_.tag == 'vSlice':
        b.append(76)
        appendConstKey(b, v.of[0])
        return
    if is_.tag == 'vItems':
        b.append(77)
        appendConstKey(b, v.of[0])
        return
    if is_.tag == 'vListed':
        b.append(65)
        appendConstKey(b, v.of[0])
        return
    if w := is_.get('vWhole'):
        b.append(87)
        for i in range(len(v.of)):
            b.extend(w.which[i].name)
            b.append(35)
            b.extend(toStr(w.which[i].index))
            b.append(61)
            appendConstKey(b, v.of[i])
            b.append(44)
        return
    b.append(40)
    for sub in v.of:
        appendConstKey(b, sub)
        b.append(44)
    b.append(41)


def to_i64(x):
    self = 0
    if not (h := x.data.head()):
        self = 0
        return self
    neg = h.signLen < 0
    n = 0 - h.signLen if neg else h.signLen
    if n > 2:
        notFits()
    mag = 0
    if n == 1:
        limbs = x.data.items(h, 1)
        mag = limbs[0]
    else:
        limbs = x.data.items(h, 2)
        mag = limbs[0] | (limbs[1] << 32 & 18446744073709551615)
    lim = 9223372036854775808
    if neg:
        if mag > lim:
            notFits()
        self = signed_((0 - mag) & 18446744073709551615, 64)
    else:
        if mag >= lim:
            notFits()
        self = signed_(mag, 64)
    return self


def to_u64_2(x):
    if x < 0:
        notFits()
    return x & 18446744073709551615


def bigClz32(x):
    v = x
    n = 0
    if v & 4294901760 == 0:
        n += 16
        v = (v << 16 & 4294967295)
    if v & 4278190080 == 0:
        n += 8
        v = (v << 8 & 4294967295)
    if v & 4026531840 == 0:
        n += 4
        v = (v << 4 & 4294967295)
    if v & 3221225472 == 0:
        n += 2
        v = (v << 2 & 4294967295)
    if v & 2147483648 == 0:
        n += 1
    return n


def to_i64_2(x):
    if x > 9223372036854775807:
        notFits()
    return signed_(x, 64)


def ctBytesVal(s, t):
    return CtKind('ctBytes', CtBytes(s, t)).ctVal()


def ctNullPtr():
    return CtPtr(0, [], True)


def byZero():
    stopped(b'a division by 0')


def pastShift():
    stopped(b'a shift by more than there is')


def kEmbed(bytes_):
    return Kind('vEmbed', bytes_)


def intrinsicNeedsZero(id_):
    return id_ in (66, 70)


def newLabel(used_, want_):
    G.NEXT_LABEL_ID += 1
    return Label(id_=G.NEXT_LABEL_ID, used=used_, want=want_)


def kBinary(op):
    return Kind('vBinary', op)


def intrinsicMathOp(id_):
    if id_ == 97:
        return b'+'
    if id_ == 98:
        return b'-'
    if id_ == 99:
        return b'*'
    if id_ == 100:
        return b'/'
    if id_ == 101:
        return b'%'
    if id_ == 102:
        return b'&'
    if id_ == 103:
        return b'|'
    return b'^'


def collectStepMut(acts, out):
    for act in acts:
        is_ = act.is_
        if a := is_.get('doAssign'):
            if (t := a.to.stepTarget()) and not hasTarget(out, t):
                out.append(t)
        elif ch := is_.get('doChange'):
            if (t := ch.to.stepTarget()) and not hasTarget(out, t):
                out.append(t)
        elif b := is_.get('doBlock'):
            collectStepMut(b.body, out)


def hasTarget(targets, t):
    for y in targets:
        if y.var_ is t.var_:
            if y.field is None and t.field is None:
                return True
            if (fy := y.field) is not None and (ft := t.field) is not None and fy == ft:
                return True
    return False


def forbidStepMut(acts, targets):
    for act in acts:
        is_ = act.is_
        if a := is_.get('doAssign'):
            if (t := a.to.stepTarget()) and hasConflict(targets, t):
                raise Thrown_(Err.make(act.at.error_2(b'% is changed by step: not inside its block', t.var_.name)))
            a.to.forbidStepMutVal(targets)
            a.value.forbidStepMutVal(targets)
        elif ch := is_.get('doChange'):
            if (t := ch.to.stepTarget()) and hasConflict(targets, t):
                raise Thrown_(Err.make(act.at.error_2(b'% is changed by step: not inside its block', t.var_.name)))
            ch.to.forbidStepMutVal(targets)
            ch.value.forbidStepMutVal(targets)
        elif l := is_.get('doLocal'):
            if v := l.value:
                v.forbidStepMutVal(targets)
        elif n := is_.get('doNames'):
            n.value.forbidStepMutVal(targets)
        elif s := is_.get('doSay'):
            s.value.forbidStepMutVal(targets)
        elif i := is_.get('doIf'):
            i.test.forbidStepMutVal(targets)
            forbidStepMut(i.then, targets)
            forbidStepMut(i.other, targets)
        elif e := is_.get('doEach'):
            e.of.forbidStepMutVal(targets)
            forbidStepMut(e.body, targets)
        elif lp := is_.get('doLoop'):
            if t := lp.test:
                t.forbidStepMutVal(targets)
            forbidStepMut(lp.body, targets)
        elif st := is_.get('doStep'):
            forbidStepMut(st.body, targets)
            forbidStepMut(st.steps, targets)
        elif b := is_.get('doBlock'):
            forbidStepMut(b.body, targets)
        elif d := is_.get('doDefer'):
            forbidStepMut(d.body, targets)
        elif br := is_.get('doBreak'):
            if v := br.value:
                v.forbidStepMutVal(targets)
        elif y := is_.get('doYield'):
            y.value.forbidStepMutVal(targets)
        elif r := is_.get('doReturn'):
            if v := r.value:
                v.forbidStepMutVal(targets)
        elif t := is_.get('doTail'):
            t.value.forbidStepMutVal(targets)
        elif o := is_.get('doOtherwise'):
            o.value.forbidStepMutVal(targets)
            forbidStepMut(o.body, targets)
            if then := None if o.then is None else o.then.copy():
                forbidStepMut([then], targets)


def hasConflict(targets, t):
    for y in targets:
        if y.conflicts(t):
            return True
    return False


def mathOpName(op):
    if op == b'+':
        return b'add'
    if op == b'-':
        return b'sub'
    if op == b'*':
        return b'mul'
    if op == b'/':
        return b'div'
    if op == b'%':
        return b'rem'
    if op == b'&':
        return b'bitAnd'
    if op == b'|':
        return b'bitOr'
    if op == b'^':
        return b'bitXor'
    if op == b'<<':
        return b'shl'
    return b'shr'


def kVariant(tag):
    return Kind('vVariant', tag)


def kField(name, index):
    return Kind('vField', Which(name, index))


def kBits(name, at, wide):
    return Kind('vBits', VBits(name, at, wide))


def says(all_, name):
    for x in all_:
        if x == name:
            return True
    return False


def kLogic(op):
    return Kind('vLogic', op)


def isRight(op, a, b):
    if op == b'<':
        return a.isLess(b)
    if op == b'>':
        return b.isLess(a)
    if op == b'<=':
        return not b.isLess(a)
    return not a.isLess(b)


def kCompare(op):
    return Kind('vCompare', op)


def kThrough(name):
    return Kind('vThrough', name)


def kOfC(name, of):
    return Kind('vOfC', VOfC(name, of))


def kPlaceOfC(name, of):
    return Kind('vPlaceOfC', VOfC(name, of))


def kCallOfC(name, of):
    return Kind('vCallOfC', VOfC(name, of))


def pathDir(path):
    s = path
    if len(s) == 0:
        return b'.'
    while len(s) > 1 and s[len(s) - 1] == 47:
        s = part_(s, 0, len(s) - 1)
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
    return bytes(part_(s, 0, slash))


def pathJoin(a, b):
    if len(b) == 0:
        return a
    if len(a) == 0 or indexAt(b, 0).v == 47:
        return b
    sa = a
    while len(sa) > 1 and sa[len(sa) - 1] == 47:
        sa = part_(sa, 0, len(sa) - 1)
    out = Buf_()
    out.extend(sa)
    if sa[len(sa) - 1] != 47:
        out.append(47)
    out.extend(b)
    return bytes(out)


def lookupCompilerFn(id_):
    if id_ == b'swap':
        return (11, 7)
    if id_ == b'copy':
        return (12, 7)
    if id_ == b'mem.fill':
        return (13, 1)
    if id_ == b'mem.copy':
        return (14, 1)
    if id_ == b'ptr.offset':
        return (15, 1)
    if id_ == b'fam.head':
        return (16, 1)
    if id_ == b'fam.items':
        return (17, 1)
    if id_ == b'fam.resizeRaw':
        return (18, 1)
    if id_ == b'fam.grown':
        return (19, 1)
    if id_ == b'str.fromBytes':
        return (20, 6)
    if id_ == b'str.size':
        return (21, 6)
    if id_ == b'str.all':
        return (22, 6)
    if id_ == b'str.same':
        return (23, 6)
    if id_ == b'str.hash':
        return (24, 4)
    if id_ == b'int.fromU64':
        return (25, 7)
    if id_ == b'int.fromI64':
        return (26, 7)
    if id_ == b'int.toU64':
        return (27, 7)
    if id_ == b'int.toI64':
        return (28, 7)
    if id_ == b'int.neg':
        return (29, 7)
    if id_ == b'int.bitNot':
        return (30, 7)
    if id_ == b'int.add':
        return (31, 7)
    if id_ == b'int.sub':
        return (32, 7)
    if id_ == b'int.mul':
        return (33, 7)
    if id_ == b'int.div':
        return (34, 7)
    if id_ == b'int.rem':
        return (35, 7)
    if id_ == b'int.bitAnd':
        return (36, 7)
    if id_ == b'int.bitOr':
        return (37, 7)
    if id_ == b'int.bitXor':
        return (38, 7)
    if id_ == b'int.shl':
        return (39, 7)
    if id_ == b'int.shr':
        return (40, 7)
    if id_ == b'int.cmp':
        return (41, 7)
    if id_ == b'int.hash':
        return (42, 7)
    if id_ == b'int.toStr':
        return (43, 7)
    if id_ == b'span.new':
        return (44, 6)
    if id_ == b'span.size':
        return (45, 6)
    if id_ == b'span.items':
        return (46, 6)
    if id_ == b'span.part':
        return (47, 6)
    if id_ == b'span.rest':
        return (48, 4)
    if id_ == b'span.all':
        return (49, 4)
    if id_ == b'span.each':
        return (50, 4)
    if id_ == b'span.same':
        return (51, 4)
    if id_ == b'span.begins':
        return (52, 4)
    if id_ == b'span.ends':
        return (53, 4)
    if id_ == b'span.has':
        return (54, 4)
    if id_ == b'span.hash':
        return (55, 4)
    if id_ == b'vec.fromSlice':
        return (56, 4)
    if id_ == b'vec.fromIter':
        return (57, 4)
    if id_ == b'vec.size':
        return (58, 6)
    if id_ == b'vec.room':
        return (59, 2)
    if id_ == b'vec.all':
        return (60, 6)
    if id_ == b'vec.part':
        return (61, 4)
    if id_ == b'vec.at':
        return (62, 6)
    if id_ == b'vec.pushBack':
        return (63, 6)
    if id_ == b'vec.pop':
        return (64, 6)
    if id_ == b'vec.append':
        return (65, 6)
    if id_ == b'vec.resize':
        return (66, 6)
    if id_ == b'vec.reserve':
        return (67, 2)
    if id_ == b'vec.cut':
        return (68, 6)
    if id_ == b'vec.clear':
        return (69, 6)
    if id_ == b'vec.added':
        return (70, 6)
    if id_ == b'vec.next':
        return (71, 6)
    if id_ == b'vec.commit':
        return (72, 6)
    if id_ == b'vec.each':
        return (73, 4)
    if id_ == b'vec.only':
        return (74, 4)
    if id_ == b'map.size':
        return (75, 6)
    if id_ == b'map.has':
        return (76, 6)
    if id_ == b'map.get':
        return (77, 6)
    if id_ == b'map.find':
        return (78, 4)
    if id_ == b'map.put':
        return (79, 6)
    if id_ == b'map.remove':
        return (80, 6)
    if id_ == b'map.clear':
        return (81, 6)
    if id_ == b'map.each':
        return (82, 4)
    if id_ == b'set.fromSlice':
        return (83, 4)
    if id_ == b'set.fromIter':
        return (84, 4)
    if id_ == b'set.size':
        return (85, 6)
    if id_ == b'set.has':
        return (86, 6)
    if id_ == b'set.add':
        return (87, 6)
    if id_ == b'set.remove':
        return (88, 6)
    if id_ == b'set.clear':
        return (89, 6)
    if id_ == b'set.each':
        return (90, 4)
    if id_ == b'math.min':
        return (91, 4)
    if id_ == b'math.max':
        return (92, 4)
    if id_ == b'math.hash':
        return (93, 4)
    if id_ == b'math.wrapAdd':
        return (94, 7)
    if id_ == b'math.wrapSub':
        return (95, 7)
    if id_ == b'math.wrapMul':
        return (96, 7)
    if id_ == b'math.add':
        return (97, 7)
    if id_ == b'math.sub':
        return (98, 7)
    if id_ == b'math.mul':
        return (99, 7)
    if id_ == b'math.div':
        return (100, 7)
    if id_ == b'math.rem':
        return (101, 7)
    if id_ == b'math.bitAnd':
        return (102, 7)
    if id_ == b'math.bitOr':
        return (103, 7)
    if id_ == b'math.bitXor':
        return (104, 7)
    if id_ == b'math.shl':
        return (105, 7)
    if id_ == b'math.shr':
        return (106, 7)
    if id_ == b'math.neg':
        return (107, 7)
    if id_ == b'math.bitNot':
        return (108, 7)
    if id_ == b'eq':
        return (109, 7)
    if id_ == b'cmp':
        return (110, 7)
    if id_ == b'widen':
        return (111, 7)
    if id_ == b'iter.range':
        return (112, 4)
    if id_ == b'json.parse':
        return (113, 4)
    if id_ == b'toml.parse':
        return (114, 4)
    if id_ == b'proc.run':
        return (115, 6)
    if id_ == b'fs.abs':
        return (116, 6)
    if id_ == b'fs.isDir':
        return (117, 6)
    if id_ == b'fs.mkdirAll':
        return (118, 6)
    if id_ == b'fs.tempDir':
        return (119, 6)
    if id_ == b'fs.removeAll':
        return (120, 6)
    if id_ == b'fs.exists':
        return (121, 6)
    if id_ == b'fs.readDir':
        return (122, 6)
    if id_ == b'os.getEnv':
        return (123, 6)
    return (0, 0)


def lookupHookFn(id_):
    if id_ == b'error.ok':
        return 126
    if id_ == b'error.why':
        return 127
    if id_ == b'trap.notFits':
        return 128
    if id_ == b'trap.byZero':
        return 129
    if id_ == b'trap.pastShift':
        return 130
    if id_ == b'trap.outside':
        return 131
    if id_ == b'trap.insidePart':
        return 132
    if id_ == b'math.mulU64':
        return 133
    if id_ == b'math.mulI64':
        return 134
    if id_ == b'gc.new':
        return 136
    if id_ == b'gc.more':
        return 137
    if id_ == b'gc.room':
        return 138
    if id_ == b'gc.pushed':
        return 139
    if id_ == b'gc.marked':
        return 140
    if id_ == b'gc.resizedFam':
        return 141
    if id_ == b'rt.started':
        return 142
    if id_ == b'rt.ended':
        return 143
    if id_ == b'cover.saved':
        return 145
    if id_ == b'str.same':
        return 146
    if id_ == b'span.same':
        return 147
    return 0


def lessStr(a, b):
    sa = a
    sb = b
    n = min(len(sa), len(sb))
    for i in range(n):
        if sa[i] != sb[i]:
            return sa[i] < sb[i]
    return len(sa) < len(sb)


def errConstructFn(errName, variantName, paramT, boxArg, at):
    errSh = simpleShape(errName, at)
    paramSh = paramT.typeToShape(at)
    params = []
    params.append(Param(at.atNamed(b'e_'), ptrShape(True, errSh.copy(), at)))
    params.append(Param(at.atNamed(b'x_'), paramSh))
    xExpr = Name(b'x_').asExpr(at.atNamed(b'x_'))
    valExpr = Unary(op=b'&', of=xExpr.copy()).asExpr(at) if boxArg else xExpr
    parts = Parts()
    parts.of.append(Part(at, variantName, None, valExpr))
    whole = Whole(errSh, parts).asExpr(at)
    lhs = Unary(op=b'*', of=Name(b'e_').asExpr(at.atNamed(b'e_'))).asExpr(at)
    body = Body()
    body.steps.append(Assign(op=b'=', to=lhs, value=whole).asStep(at, at))
    types = []
    said = Said(inline=True)
    return Function(types=types, head=Head(params=params, throws_=False, result=None), body=body, foreign=None, said=said)


def collectAssignedVars(acts, out):
    for i in range(len(acts)):
        is_ = acts[i].is_
        if s := is_.get('doLocal'):
            out[s.named.id_] = None
            if val := s.value:
                val.collectAssignedInVal(out)
        elif s := is_.get('doNames'):
            for vr in s.named:
                out[vr.id_] = None
            s.value.collectAssignedInVal(out)
        elif s := is_.get('doAssign'):
            if s.hitOf() is None:
                if r := s.to.root:
                    out[r.id_] = None
                s.to.collectAssignedInVal(out)
                s.value.collectAssignedInVal(out)
        elif s := is_.get('doChange'):
            if r := s.to.root:
                out[r.id_] = None
            s.to.collectAssignedInVal(out)
            s.value.collectAssignedInVal(out)
        elif s := is_.get('doSay'):
            s.value.collectAssignedInVal(out)
        elif s := is_.get('doIf'):
            if vr := s.named:
                out[vr.id_] = None
            s.test.collectAssignedInVal(out)
            collectAssignedVars(s.then, out)
            collectAssignedVars(s.other, out)
        elif s := is_.get('doLoop'):
            if tv := s.test:
                tv.collectAssignedInVal(out)
            collectAssignedVars(s.body, out)
        elif s := is_.get('doStep'):
            collectAssignedVars(s.body, out)
            collectAssignedVars(s.steps, out)
        elif s := is_.get('doBlock'):
            collectAssignedVars(s.body, out)
        elif s := is_.get('doBreak'):
            if bv := s.value:
                bv.collectAssignedInVal(out)
        elif s := is_.get('doReturn'):
            if rv := s.value:
                rv.collectAssignedInVal(out)
        elif s := is_.get('doTail'):
            s.value.collectAssignedInVal(out)
        elif s := is_.get('doDefer'):
            collectAssignedVars(s.body, out)
        elif s := is_.get('doEach'):
            for vr in s.named:
                out[vr.id_] = None
            if er := s.err:
                out[er.id_] = None
            s.of.collectAssignedInVal(out)
            collectAssignedVars(s.body, out)
        elif s := is_.get('doYield'):
            s.value.collectAssignedInVal(out)
            if st := s.stop:
                st.collectAssignedInVal(out)
        elif s := is_.get('doOtherwise'):
            s.value.collectAssignedInVal(out)
            collectAssignedVars(s.body, out)
            if th := None if s.then is None else s.then.copy():
                collectAssignedVars([th], out)


def copyPropEnv(env):
    out = {}
    for k, v in list(env.items()):
        out[k] = v
    return out


def immutablePropEnv(vars_, env):
    out = {}
    for vr in vars_:
        if not vr.changed and (cv := env.get(vr.id_)):
            out[vr.id_] = cv
    return out


def collectPinnedActs(acts, pinned):
    added = False
    for i in range(len(acts)):
        is_ = acts[i].is_
        if s := is_.get('doLocal'):
            if (s.named.param or s.named.shared) and addPinnedId(pinned, s.named.id_):
                added = True
            if val := s.value:
                if val.collectPinnedVal(pinned):
                    added = True
                if not val.isPureDiscardable(pinned) and addPinnedId(pinned, s.named.id_):
                    added = True
        elif s := is_.get('doNames'):
            for vr in s.named:
                if addPinnedId(pinned, vr.id_):
                    added = True
            if s.value.collectPinnedVal(pinned):
                added = True
        elif s := is_.get('doAssign'):
            if s.hitOf() is None:
                if s.to.collectPinnedVal(pinned):
                    added = True
                if s.value.collectPinnedVal(pinned):
                    added = True
                if loc := s.to.deadStoreLocalOf():
                    if not s.value.isPureDiscardable(pinned) and addPinnedId(pinned, loc.id_):
                        added = True
                elif (r := s.to.root) and addPinnedId(pinned, r.id_):
                    added = True
        elif s := is_.get('doChange'):
            if (r := s.to.root) and addPinnedId(pinned, r.id_):
                added = True
            if s.to.collectPinnedVal(pinned):
                added = True
            if s.value.collectPinnedVal(pinned):
                added = True
        elif s := is_.get('doSay'):
            if s.value.collectPinnedVal(pinned):
                added = True
        elif s := is_.get('doIf'):
            if (vr := s.named) and addPinnedId(pinned, vr.id_):
                added = True
            if s.test.collectPinnedVal(pinned):
                added = True
            if collectPinnedActs(s.then, pinned):
                added = True
            if collectPinnedActs(s.other, pinned):
                added = True
        elif s := is_.get('doLoop'):
            if (tv := s.test) and tv.collectPinnedVal(pinned):
                added = True
            if collectPinnedActs(s.body, pinned):
                added = True
        elif s := is_.get('doStep'):
            if collectPinnedActs(s.body, pinned):
                added = True
            if collectPinnedActs(s.steps, pinned):
                added = True
        elif s := is_.get('doBlock'):
            if collectPinnedActs(s.body, pinned):
                added = True
        elif s := is_.get('doBreak'):
            if (bv := s.value) and bv.collectPinnedVal(pinned):
                added = True
        elif s := is_.get('doReturn'):
            if (rv := s.value) and rv.collectPinnedVal(pinned):
                added = True
        elif s := is_.get('doTail'):
            if s.value.collectPinnedVal(pinned):
                added = True
        elif s := is_.get('doDefer'):
            if collectPinnedActs(s.body, pinned):
                added = True
        elif s := is_.get('doEach'):
            for vr in s.named:
                if addPinnedId(pinned, vr.id_):
                    added = True
            if (er := s.err) and addPinnedId(pinned, er.id_):
                added = True
            if s.of.collectPinnedVal(pinned):
                added = True
            if collectPinnedActs(s.body, pinned):
                added = True
        elif s := is_.get('doYield'):
            if s.value.collectPinnedVal(pinned):
                added = True
            if (st := s.stop) and st.collectPinnedVal(pinned):
                added = True
        elif s := is_.get('doOtherwise'):
            if s.value.collectPinnedVal(pinned):
                added = True
            if collectPinnedActs(s.body, pinned):
                added = True
            if (th := None if s.then is None else s.then.copy()) and collectPinnedActs([th.copy()], pinned):
                added = True
    return added


def addPinnedId(pinned, id_):
    if id_ in pinned:
        return False
    pinned[id_] = None
    return True


def countReadsActs(acts, reads, decls):
    for i in range(len(acts)):
        is_ = acts[i].is_
        if s := is_.get('doLocal'):
            decls[s.named.id_] = None
            if val := s.value:
                val.countReadsVal(reads, decls)
        elif s := is_.get('doNames'):
            for vr in s.named:
                decls[vr.id_] = None
            s.value.countReadsVal(reads, decls)
        elif s := is_.get('doAssign'):
            if s.hitOf() is None:
                s.value.countReadsVal(reads, decls)
                if not s.to.deadStoreLocalOf():
                    s.to.countReadsVal(reads, decls)
        elif s := is_.get('doChange'):
            s.to.countReadsVal(reads, decls)
            s.value.countReadsVal(reads, decls)
        elif s := is_.get('doSay'):
            s.value.countReadsVal(reads, decls)
        elif s := is_.get('doIf'):
            if vr := s.named:
                decls[vr.id_] = None
            s.test.countReadsVal(reads, decls)
            countReadsActs(s.then, reads, decls)
            countReadsActs(s.other, reads, decls)
        elif s := is_.get('doLoop'):
            if tv := s.test:
                tv.countReadsVal(reads, decls)
            countReadsActs(s.body, reads, decls)
        elif s := is_.get('doStep'):
            countReadsActs(s.body, reads, decls)
            countReadsActs(s.steps, reads, decls)
        elif s := is_.get('doBlock'):
            countReadsActs(s.body, reads, decls)
        elif s := is_.get('doBreak'):
            if bv := s.value:
                bv.countReadsVal(reads, decls)
        elif s := is_.get('doReturn'):
            if rv := s.value:
                rv.countReadsVal(reads, decls)
        elif s := is_.get('doTail'):
            s.value.countReadsVal(reads, decls)
        elif s := is_.get('doDefer'):
            countReadsActs(s.body, reads, decls)
        elif s := is_.get('doEach'):
            for vr in s.named:
                decls[vr.id_] = None
            if er := s.err:
                decls[er.id_] = None
            s.of.countReadsVal(reads, decls)
            countReadsActs(s.body, reads, decls)
        elif s := is_.get('doYield'):
            s.value.countReadsVal(reads, decls)
            if st := s.stop:
                st.countReadsVal(reads, decls)
        elif s := is_.get('doOtherwise'):
            s.value.countReadsVal(reads, decls)
            countReadsActs(s.body, reads, decls)
            if th := None if s.then is None else s.then.copy():
                countReadsActs([th], reads, decls)


def sweepDeadActs(acts, reads, pinned):
    changed = False
    kept = []
    for i in range(len(acts)):
        act = acts[i].copy()
        is_ = act.is_
        drop = False
        if s := is_.get('doLocal'):
            if (val := s.value) and val.sweepDeadVal(reads, pinned):
                changed = True
            if not s.named.param and not s.named.shared and s.named.id_ not in pinned and s.named.id_ not in reads:
                if val := s.value:
                    ok = val.isPureDiscardable(pinned)
                else:
                    ok = True
                if ok:
                    drop = True
                    changed = True
        elif s := is_.get('doNames'):
            if s.value.sweepDeadVal(reads, pinned):
                changed = True
            allDead = s.value.isPureDiscardable(pinned)
            if allDead:
                for vr in s.named:
                    if vr.param or vr.shared or vr.id_ in reads:
                        allDead = False
            if allDead:
                drop = True
                changed = True
        elif s := is_.get('doAssign'):
            if s.hitOf() is None:
                if s.to.sweepDeadVal(reads, pinned):
                    changed = True
                if s.value.sweepDeadVal(reads, pinned):
                    changed = True
                if (loc := s.to.deadStoreLocalOf()) and loc.id_ not in pinned and loc.id_ not in reads and s.value.isPureDiscardable(pinned):
                    drop = True
                    changed = True
        elif s := is_.get('doChange'):
            if s.to.sweepDeadVal(reads, pinned):
                changed = True
            if s.value.sweepDeadVal(reads, pinned):
                changed = True
        elif s := is_.get('doSay'):
            if s.value.sweepDeadVal(reads, pinned):
                changed = True
            if s.value.isPureDiscardable(pinned):
                drop = True
                changed = True
        elif s := is_.get('doIf'):
            if s.test.sweepDeadVal(reads, pinned):
                changed = True
            if sweepDeadActs(s.then, reads, pinned):
                changed = True
            if sweepDeadActs(s.other, reads, pinned):
                changed = True
        elif s := is_.get('doLoop'):
            if (tv := s.test) and tv.sweepDeadVal(reads, pinned):
                changed = True
            if sweepDeadActs(s.body, reads, pinned):
                changed = True
        elif s := is_.get('doStep'):
            if sweepDeadActs(s.body, reads, pinned):
                changed = True
            if sweepDeadActs(s.steps, reads, pinned):
                changed = True
        elif s := is_.get('doBlock'):
            if sweepDeadActs(s.body, reads, pinned):
                changed = True
            if not s.label and len(s.body) == 0:
                drop = True
                changed = True
        elif s := is_.get('doBreak'):
            if (bv := s.value) and bv.sweepDeadVal(reads, pinned):
                changed = True
        elif s := is_.get('doReturn'):
            if (rv := s.value) and rv.sweepDeadVal(reads, pinned):
                changed = True
        elif s := is_.get('doTail'):
            if s.value.sweepDeadVal(reads, pinned):
                changed = True
        elif s := is_.get('doDefer'):
            if sweepDeadActs(s.body, reads, pinned):
                changed = True
        elif s := is_.get('doEach'):
            if s.of.sweepDeadVal(reads, pinned):
                changed = True
            if sweepDeadActs(s.body, reads, pinned):
                changed = True
        elif s := is_.get('doYield'):
            if s.value.sweepDeadVal(reads, pinned):
                changed = True
            if (st := s.stop) and st.sweepDeadVal(reads, pinned):
                changed = True
        elif s := is_.get('doOtherwise'):
            if s.value.sweepDeadVal(reads, pinned):
                changed = True
            if sweepDeadActs(s.body, reads, pinned):
                changed = True
            if th := None if s.then is None else s.then.copy():
                tmp = []
                tmp.append(th)
                if sweepDeadActs(tmp, reads, pinned):
                    changed = True
                if len(tmp) > 0:
                    s.then = tmp[0].copy()
                else:
                    s.then = None
        if not drop:
            kept.append(act)
    if changed:
        set_(acts, kept.copy())
    return changed


def pruneLambdaVarsActs(acts, live):
    for i in range(len(acts)):
        is_ = acts[i].is_
        if s := is_.get('doLocal'):
            if val := s.value:
                val.pruneLambdaVarsVal(live)
        elif s := is_.get('doNames'):
            s.value.pruneLambdaVarsVal(live)
        elif s := is_.get('doAssign'):
            s.to.pruneLambdaVarsVal(live)
            s.value.pruneLambdaVarsVal(live)
        elif s := is_.get('doChange'):
            s.to.pruneLambdaVarsVal(live)
            s.value.pruneLambdaVarsVal(live)
        elif s := is_.get('doSay'):
            s.value.pruneLambdaVarsVal(live)
        elif s := is_.get('doIf'):
            s.test.pruneLambdaVarsVal(live)
            pruneLambdaVarsActs(s.then, live)
            pruneLambdaVarsActs(s.other, live)
        elif s := is_.get('doLoop'):
            if tv := s.test:
                tv.pruneLambdaVarsVal(live)
            pruneLambdaVarsActs(s.body, live)
        elif s := is_.get('doStep'):
            pruneLambdaVarsActs(s.body, live)
            pruneLambdaVarsActs(s.steps, live)
        elif s := is_.get('doBlock'):
            pruneLambdaVarsActs(s.body, live)
        elif s := is_.get('doBreak'):
            if bv := s.value:
                bv.pruneLambdaVarsVal(live)
        elif s := is_.get('doReturn'):
            if rv := s.value:
                rv.pruneLambdaVarsVal(live)
        elif s := is_.get('doTail'):
            s.value.pruneLambdaVarsVal(live)
        elif s := is_.get('doDefer'):
            pruneLambdaVarsActs(s.body, live)
        elif s := is_.get('doEach'):
            s.of.pruneLambdaVarsVal(live)
            pruneLambdaVarsActs(s.body, live)
        elif s := is_.get('doYield'):
            s.value.pruneLambdaVarsVal(live)
            if st := s.stop:
                st.pruneLambdaVarsVal(live)
        elif s := is_.get('doOtherwise'):
            s.value.pruneLambdaVarsVal(live)
            pruneLambdaVarsActs(s.body, live)
            if th := None if s.then is None else s.then.copy():
                tmp = []
                tmp.append(th)
                pruneLambdaVarsActs(tmp, live)
                s.then = tmp[0].copy()


def noWayIn(name):
    return placeOf(name, 1).error(b'no way in: a program has an @entry fn(args: []Str) -> i32')


def words_2(of, all_):
    for line in all_:
        for word in split(line, 32):
            of[bytes(word)] = True


def after(s, start):
    return after_2(s, start)


def after_2(s, start):
    if not begins(s, start):
        return None
    return rest_(s, len(start))


def inGo(s):
    def _fn_211(o):
        o.outChar(34)
        for x in s:
            if x in (34, 92):
                o.outChar(92).outChar(x)
            elif x >= 32 and x < 127:
                o.outChar(x)
            else:
                o.out(b'\\x').outHex_2(x, 2)
        o.outChar(34)
    return fmtStr(_fn_211)


def fmtAsU64_2(v):
    return v


def within(s):
    first = indexAt(s, 0).v
    if first == 40 or isWord(first):
        return s
    return filled_4(b'(%)', [s])


def listed(all_):
    return join(b', ', all_)


def join(sep, items):
    b = Buf_()
    for i in range(len(items)):
        if i != 0:
            b.extend(sep)
        b.extend(items[i])
    return bytes(b)


def through(args):
    return filled_4(b'%(%)', [within(args[0]), listed(rest_(args, 1))])


def scanYieldActs(all_, sc):
    for a in all_:
        is_ = a.is_
        if y := is_.get('doYield'):
            sc.yields += 1
            y.value.scanYieldVal(sc)
        elif is_.tag == 'doReturn':
            sc.hasRet = True
        elif l := is_.get('doLocal'):
            sc.locals_.append(l.named)
            if v := l.value:
                v.scanYieldVal(sc)
        elif n := is_.get('doNames'):
            sc.locals_.extend(n.named)
            n.value.scanYieldVal(sc)
        elif as_ := is_.get('doAssign'):
            as_.to.scanYieldVal(sc)
            as_.value.scanYieldVal(sc)
        elif ch := is_.get('doChange'):
            ch.to.scanYieldVal(sc)
            ch.value.scanYieldVal(sc)
        elif e := is_.get('doSay'):
            e.value.scanYieldVal(sc)
        elif fi := is_.get('doIf'):
            if nm := fi.named:
                sc.locals_.append(nm)
            fi.test.scanYieldVal(sc)
            scanYieldActs(fi.then, sc)
            scanYieldActs(fi.other, sc)
        elif ea := is_.get('doEach'):
            sc.locals_.extend(ea.named)
            ea.of.scanYieldVal(sc)
            scanYieldActs(ea.body, sc)
        elif lp := is_.get('doLoop'):
            if t := lp.test:
                t.scanYieldVal(sc)
            scanYieldActs(lp.body, sc)
        elif st := is_.get('doStep'):
            scanYieldActs(st.body, sc)
            scanYieldActs(st.steps, sc)
        elif bl := is_.get('doBlock'):
            scanYieldActs(bl.body, sc)
        elif df := is_.get('doDefer'):
            scanYieldActs(df.body, sc)
        elif br := is_.get('doBreak'):
            if v := br.value:
                v.scanYieldVal(sc)
        elif ow := is_.get('doOtherwise'):
            ow.value.scanYieldVal(sc)
            scanYieldActs(ow.body, sc)
            if then := None if ow.then is None else ow.then.copy():
                scanYieldActs([then], sc)


def hasTail(all_):
    for i in range(len(all_)):
        is_ = all_[i].is_
        if is_.tag == 'doTail':
            return True
        if s := is_.get('doIf'):
            if s.test.hasTailVal() or hasTail(s.then) or hasTail(s.other):
                return True
        elif s := is_.get('doEach'):
            if s.of.hasTailVal() or hasTail(s.body):
                return True
        elif s := is_.get('doLoop'):
            if (v := s.test) and v.hasTailVal():
                return True
            if hasTail(s.body):
                return True
        elif s := is_.get('doStep'):
            if hasTail(s.body) or hasTail(s.steps):
                return True
        elif s := is_.get('doBlock'):
            if hasTail(s.body):
                return True
        elif s := is_.get('doBreak'):
            if (v := s.value) and v.hasTailVal():
                return True
        elif s := is_.get('doReturn'):
            if (v := s.value) and v.hasTailVal():
                return True
        elif s := is_.get('doLocal'):
            if (v := s.value) and v.hasTailVal():
                return True
        elif s := is_.get('doNames'):
            if s.value.hasTailVal():
                return True
        elif s := is_.get('doAssign'):
            if s.to.hasTailVal() or s.value.hasTailVal():
                return True
        elif s := is_.get('doChange'):
            if s.to.hasTailVal() or s.value.hasTailVal():
                return True
        elif s := is_.get('doSay'):
            if s.value.hasTailVal():
                return True
        elif s := is_.get('doOtherwise'):
            if s.value.hasTailVal() or hasTail(s.body):
                return True
            if (then := None if s.then is None else s.then.copy()) and hasTail([then.copy()]):
                return True
    return False


def inlineHasTail(e):
    cur = e
    while True:
        if not (of := cur):
            return False
        if hasTail(of.s.body):
            return True
        cur = of.around


def bufferedTarget(target):
    return BufferedWriter.make(target)


def bufferedTarget_2(target):
    return Writer.make_3(target).bufferedFor()


def asBuffered(w):
    return BufferedWriter.make(w)


def asBuffered_2(w):
    return None


def orElse(x, fallback):
    _got_212 = x
    if _got_212 is None:
        return fallback
    return _got_212


def orElse_2(x, fallback):
    _got_213 = x
    if _got_213 is None:
        return fallback
    return _got_213


def orElse_3(x, fallback):
    _got_214 = x
    if _got_214 is None:
        return fallback
    return _got_214


def orElse_4(x, fallback):
    _got_215 = x
    if _got_215 is None:
        return fallback
    return _got_215


def orElse_5(x, fallback):
    _got_216 = x
    if _got_216 is None:
        return fallback
    return _got_216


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
    half = end >> 1
    while root < half:
        child = ((root << 1 & 4294967295)) + 1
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


def does(o, s):
    if x := s.is_.get('doIf'):
        o.does_DoIf(x)
    elif x := s.is_.get('doEach'):
        o.does_DoEach(x)
    elif x := s.is_.get('doLoop'):
        o.does_DoLoop(x)
    elif x := s.is_.get('doStep'):
        o.does_DoStep(x)
    elif x := s.is_.get('doBlock'):
        o.does_DoBlock(x)
    elif x := s.is_.get('doDefer'):
        o.does_DoDefer(x)
    elif x := s.is_.get('doBreak'):
        o.does_DoBreak(x)
    elif x := s.is_.get('doYield'):
        o.does_DoYield(x)
    elif x := s.is_.get('doReturn'):
        o.does_DoReturn(x)
    elif x := s.is_.get('doTail'):
        o.does_DoTail(x)
    elif x := s.is_.get('doLocal'):
        o.does_DoLocal(x)
    elif x := s.is_.get('doNames'):
        o.does_DoNames(x)
    elif x := s.is_.get('doAssign'):
        o.does_DoAssign(x)
    elif x := s.is_.get('doChange'):
        o.does_DoChange(x)
    elif x := s.is_.get('doSay'):
        o.does_DoSay(x)
    elif x := s.is_.get('doOtherwise'):
        o.does_DoOtherwise(x)
    else:
        while True:
            pass


def written(o, x, v):
    if n := x.get('vConst'):
        return o.onConst(n, v)
    elif x.tag == 'vUnit':
        return o.onUnit(v)
    elif x.tag == 'vNull':
        return o.onNull(v)
    elif (y := x.get('vText')) is not None:
        return o.onText(y, v)
    elif (y := x.get('vEmbed')) is not None:
        return o.onEmbed(y, v)
    elif y := x.get('vFam'):
        return o.onFam(y, v)
    elif y := x.get('vBig'):
        return o.onBig(y, v)
    elif y := x.get('vFunction'):
        return o.onFunction(y, v)
    elif y := x.get('vOfC'):
        return o.onOfC(y, v)
    elif y := x.get('vPlaceOfC'):
        return o.onPlaceOfC(y, v)
    elif y := x.get('vSize'):
        return o.onSize(y, v)
    elif y := x.get('vLocal'):
        return o.onLocal(y, v)
    elif y := x.get('vGlobal'):
        return o.onGlobal(y, v)
    elif y := x.get('vLambda'):
        return o.onLambda(y, v)
    elif y := x.get('vLater'):
        return o.onLater(y, v)
    elif x.tag == 'vAs':
        return o.onAs(v)
    elif x.tag == 'vWrap':
        return o.onWrap(v)
    elif x.tag == 'vCast':
        return o.onCast(v)
    elif x.tag == 'vNot':
        return o.onNot(v)
    elif (y := x.get('vLogic')) is not None:
        return o.onLogic(y, v)
    elif (y := x.get('vCompare')) is not None:
        return o.onCompare(y, v)
    elif (y := x.get('vBinary')) is not None:
        return o.onBinary(y, v)
    elif x.tag == 'vFlip':
        return o.onFlip(v)
    elif y := x.get('vField'):
        return o.onField(y, v)
    elif (y := x.get('vVariant')) is not None:
        return o.onVariant(y, v)
    elif y := x.get('vBits'):
        return o.onBits(y, v)
    elif x.tag == 'vIndex':
        return o.onIndex(v)
    elif x.tag == 'vDeref':
        return o.onDeref(v)
    elif x.tag == 'vAddress':
        return o.onAddress(v)
    elif x.tag == 'vItems':
        return o.onItems(v)
    elif x.tag == 'vSlice':
        return o.onSlice(v)
    elif x.tag == 'vListed':
        return o.onListed(v)
    elif x.tag == 'vList':
        return o.onList(v)
    elif x.tag == 'vTuple':
        return o.onTuple(v)
    elif y := x.get('vWhole'):
        return o.onWhole(y, v)
    elif y := x.get('vNew'):
        return o.onNew(y, v)
    elif x.tag == 'vMake':
        return o.onMake(v)
    elif y := x.get('vConstruct'):
        return o.onConstruct(y, v)
    elif y := x.get('vNewConstruct'):
        return o.onNewConstruct(y, v)
    elif y := x.get('vCall'):
        return o.onCall(y, v)
    elif y := x.get('vCallOfC'):
        return o.onCallOfC(y, v)
    elif (y := x.get('vThrough')) is not None:
        return o.onThrough(y, v)
    elif y := x.get('vBlock'):
        return o.onBlock(y, v)
    elif y := x.get('vGot'):
        return o.onGot(y, v)
    while True:
        pass


G.c2010__tbl_ = BufferedWriter_VTable(e0_=Writer_VTable(write=Writer_Obj.unnamed, asBuffered=Writer_Obj.unnamed_2), next_=BufferedWriter_Obj.unnamed, commit=BufferedWriter_Obj.unnamed_2, flush=BufferedWriter_Obj.unnamed_3)
G.WASI_INIT = False
G.WASI_CWD_FD = -1
G.WASI_ROOT_FD = -1
G.WASI_CWD = b''
G.c1977__tbl_ = Reader_VTable(read=Reader_Obj.unnamed)
G.c2014__tbl_ = Writer_VTable(write=Writer_Obj.unnamed_3, asBuffered=Writer_Obj.unnamed_4)
G.c1964__tbl_ = Writer_VTable(write=Writer_Obj.unnamed_5, asBuffered=Writer_Obj.unnamed_6)
G.c2049__tbl_ = BufferedWriter_VTable(e0_=Writer_VTable(write=Writer_Obj.unnamed_7, asBuffered=Writer_Obj.unnamed_8), next_=BufferedWriter_Obj.unnamed_4, commit=BufferedWriter_Obj.unnamed_5, flush=BufferedWriter_Obj.unnamed_6)
G.BASICS = []
G.FORMED = {}
G.INTS = []
G.PLAIN = {}
G.KNOWN = {}
G.FLAGS_UP = set()
G.COVERING = None
G.FLAGS_ASKED = set()
G.WASI_NAMES = b'{\n"consts": {\n"EACCES": ["i32", 2],\n"EAGAIN": ["i32", 6],\n"EBADF": ["i32", 8],\n"EEXIST": ["i32", 20],\n"EFAULT": ["i32", 21],\n"EINTR": ["i32", 27],\n"EINVAL": ["i32", 28],\n"EIO": ["i32", 29],\n"EISDIR": ["i32", 31],\n"ENAMETOOLONG": ["i32", 37],\n"ENOENT": ["i32", 44],\n"ENOMEM": ["i32", 48],\n"ENOTDIR": ["i32", 54],\n"EPERM": ["i32", 63],\n"ERANGE": ["i32", 68],\n"O_APPEND": ["i32", 1024],\n"O_CLOEXEC": ["i32", 524288],\n"O_CREAT": ["i32", 64],\n"O_RDONLY": ["i32", 0],\n"O_RDWR": ["i32", 2],\n"O_TRUNC": ["i32", 512],\n"O_WRONLY": ["i32", 1],\n"STDERR_FILENO": ["i32", 2],\n"STDIN_FILENO": ["i32", 0],\n"STDOUT_FILENO": ["i32", 1],\n"WASI_CLOCK_MONOTONIC": ["u32", 1],\n"WASI_CLOCK_REALTIME": ["u32", 0],\n"WASI_FD_APPEND": ["u32", 1],\n"WASI_LOOKUP_SYMLINK_FOLLOW": ["u32", 1],\n"WASI_O_CREAT": ["u32", 1],\n"WASI_O_DIRECTORY": ["u32", 2],\n"WASI_O_EXCL": ["u32", 4],\n"WASI_O_TRUNC": ["u32", 8]\n},\n"values": {\n\n},\n"functions": {\n"args_get": {"params": [["argv", ["*mut", "u32"]], ["argv_buf", ["*mut", "u8"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"args_sizes_get": {"params": [["argc", ["*mut", "u32"]], ["argv_buf_size", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"clock_time_get": {"params": [["id", "u32"], ["precision", "u64"], ["time", ["*mut", "u64"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"environ_get": {"params": [["environ", ["*mut", "u32"]], ["environ_buf", ["*mut", "u8"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"environ_sizes_get": {"params": [["count", ["*mut", "u32"]], ["buf_size", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_close": {"params": [["fd", "i32"]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_prestat_dir_name": {"params": [["fd", "i32"], ["path", ["*mut", "u8"]], ["path_len", "u32"]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_prestat_get": {"params": [["fd", "i32"], ["buf", ["*mut", ["struct", "wasi_prestat"]]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_read": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_iovec"]]], ["iovs_len", "u32"], ["nread", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_write": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_ciovec"]]], ["iovs_len", "u32"], ["nwritten", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"gc_collect": {"params": [["full", "u32"]], "result": "void", "module": "shiton_gc", "collects": true},\n"gc_manual": {"params": [["on", "u32"]], "result": "void", "module": "shiton_gc"},\n"gc_new": {"params": [["size", "u32"], ["map", ["*", "u8"]]], "result": ["*mut", "u8"], "module": "shiton_gc", "collects": true},\n"gc_room": {"params": [["heap", ["*mut", "u8"]], ["size", "u32"]], "result": "void", "module": "shiton_gc"},\n"path_open": {"params": [["dirfd", "i32"], ["dirflags", "u32"], ["path", ["*", "u8"]], ["path_len", "u32"], ["oflags", "u32"], ["fs_rights_base", "u64"], ["fs_rights_inheriting", "u64"], ["fdflags", "u32"], ["opened_fd", ["*mut", "i32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"proc_exit": {"params": [["rval", "i32"]], "result": "void", "never": true, "module": "wasi_snapshot_preview1"}\n},\n"vars": {\n\n},\n"structs": {\n"wasi_ciovec": {"size": 8, "align": 4, "fields": [["buf", ["*", "u8"], 0], ["buf_len", "u32", 4]]},\n"wasi_iovec": {"size": 8, "align": 4, "fields": [["buf", ["*mut", "u8"], 0], ["buf_len", "u32", 4]]},\n"wasi_prestat": {"size": 8, "align": 4, "fields": [["tag", "u8", 0], ["name_len", "u32", 4]]}\n},\n"opaque": [\n\n],\n"types": {\n\n},\n"absent": {\n\n}\n}\n'
G.SPAN_NAME = b''
G.MUT_SPAN_NAME = b''
G.c1999__tbl_ = JsonSink_VTable(onNull=JsonSink_Obj.unnamed, onBool=JsonSink_Obj.unnamed_2, onNumber=JsonSink_Obj.unnamed_3, onString=JsonSink_Obj.unnamed_4, onKey=JsonSink_Obj.unnamed_5, onArrayBegin=JsonSink_Obj.unnamed_6, onArrayEnd=JsonSink_Obj.unnamed_7, onObjectBegin=JsonSink_Obj.unnamed_8, onObjectEnd=JsonSink_Obj.unnamed_9)
G.NEXT_VAR_ID = 0
G.NEXT_LABEL_ID = 0
G.GO_WORDS = [b'break case chan const continue default defer else for func go ', b'goto if import interface map package range return select ', b'struct switch type var any bool string true false nil iota len ', b'cap append copy make new min max clear close complex delete ', b'imag panic print println real recover int uint int8 int16 ', b'int32 int64 uint8 uint16 uint32 uint64 uintptr float32 float64 ', b'error byte rune comparable fallthrough debug fmt os syscall ', b'time unsafe main init']
G.GO_RUNTIME = b'//go:build go1.23\n\n// What a program of Shiton stands on, as Go: it is the first part of each file\n// bin/shiton/go.sk writes. What ends in __ or has c__ before it is ours: no name\n// of a program is so.\n//\n// A *T is a pointer of Go\'s, nil where a ?*T is none; what else may be none is\n// a maybe__. A []T is a slice, and so is a Vec, whose room is all its own. An\n// error is a panic, for the first who has an else.\npackage main\n\nimport (\n\t"bytes"\n\t"errors"\n\t"fmt"\n\t"os"\n\t"os/exec"\n\t"path/filepath"\n\t"runtime/debug"\n\t"syscall"\n\t"time"\n\t"unsafe"\n)\n\ntype signed__ interface {\n\t~int8 | ~int16 | ~int32 | ~int64\n}\n\ntype unsigned__ interface {\n\t~uint8 | ~uint16 | ~uint32 | ~uint64\n}\n\ntype int__ interface{ signed__ | unsigned__ }\n\ntype maybe__[T any] struct {\n\tv  T\n\tok bool\n}\n\nfunc some__[T any](x T) maybe__[T] { return maybe__[T]{x, true} }\n\n// ---- the end of a program ---------------------------------------------------\n\n// Of what the language does not let be, as a wasm has it: status 134 is an\n// abort\'s.\nfunc stop__(text string) {\n\tos.Stderr.WriteString("sk: " + text + "\\n")\n\tend__(134)\n}\n\n// What is done before a program is over, however it is: go.sk says it of one\n// whose statements are counted, which writes down those it came to.\nvar atEnd__ func()\n\nfunc ended__() {\n\tif end := atEnd__; end != nil {\n\t\tatEnd__ = nil\n\t\tend()\n\t}\n}\n\nfunc end__(status int) {\n\tended__()\n\tos.Exit(status)\n}\n\nfunc over__() { stop__("a number does not fit") }\n\nfunc outside__(at, count int) { stop__(fmt.Sprintf("%d of %d", at, count)) }\n\n// ---- numbers ----------------------------------------------------------------\n\nfunc cmp__[T int__](a, b T) int32 {\n\tif a < b {\n\t\treturn -1\n\t}\n\tif a > b {\n\t\treturn 1\n\t}\n\treturn 0\n}\n\nfunc add__[T signed__](a, b T) T {\n\tc := a + b\n\tif (c < a) != (b < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc addU__[T unsigned__](a, b T) T {\n\tc := a + b\n\tif c < a {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc sub__[T signed__](a, b T) T {\n\tc := a - b\n\tif (c > a) != (b < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc subU__[T unsigned__](a, b T) T {\n\tif b > a {\n\t\tover__()\n\t}\n\treturn a - b\n}\n\nfunc mul__[T signed__](a, b T) T {\n\tc := a * b\n\tif b != 0 && (c/b != a || b == -1 && a < 0 && c < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc mulU__[T unsigned__](a, b T) T {\n\tc := a * b\n\tif b != 0 && c/b != a {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc quotient__[T signed__](a, b T) T {\n\tif b == 0 {\n\t\tstop__("a division by 0")\n\t}\n\tif b == -1 && a < 0 && -a < 0 {\n\t\tover__()\n\t}\n\treturn a / b\n}\n\nfunc quotientU__[T unsigned__](a, b T) T {\n\tif b == 0 {\n\t\tstop__("a division by 0")\n\t}\n\treturn a / b\n}\n\nfunc rest__[T signed__](a, b T) T { return a - quotient__(a, b)*b }\n\nfunc restU__[T unsigned__](a, b T) T { return a - quotientU__(a, b)*b }\n\nfunc by__[T int__](x T, width uint64) uint64 {\n\tif x < 0 || uint64(x) >= width {\n\t\tstop__("a shift by more than there is")\n\t}\n\treturn uint64(x)\n}\n\nfunc bit__[T int__](x bool) T {\n\tif x {\n\t\treturn 1\n\t}\n\treturn 0\n}\n\nfunc and__(a, b bool) bool { return a && b }\nfunc or__(a, b bool) bool  { return a || b }\n\n// ---- places -----------------------------------------------------------------\n\nfunc in__(at, count uint32) uint32 {\n\tif at >= count {\n\t\toutside__(int(at), int(count))\n\t}\n\treturn at\n}\n\nfunc at__[T any](s []T, at uint32) *T {\n\tif uint64(at) >= uint64(len(s)) {\n\t\toutside__(int(at), len(s))\n\t}\n\treturn &s[at]\n}\n\n// Where the first is, or would be: of none of what there is room for, too.\nfunc items__[T any](s []T) *T { return unsafe.SliceData(s) }\n\nfunc part__[T any](s []T, off, count uint32) []T {\n\tif uint64(off) > uint64(len(s)) || uint64(count) > uint64(len(s))-uint64(off) {\n\t\toutside__(int(uint64(off)+uint64(count)), len(s))\n\t}\n\treturn s[off : off+count]\n}\n\nfunc pushBack__[T any](v *[]T, item T) struct{} {\n\t*v = append(*v, item)\n\treturn struct{}{}\n}\n\nfunc append__[T any](v *[]T, items []T) struct{} {\n\t*v = append(*v, items...)\n\treturn struct{}{}\n}\n\nfunc popNil__[T any](v *[]T) T {\n\tvar zero T\n\ts := *v\n\tn := len(s)\n\tif n == 0 {\n\t\treturn zero\n\t}\n\tx := s[n-1]\n\ts[n-1] = zero\n\t*v = s[:n-1]\n\treturn x\n}\n\nfunc popMaybe__[T any](v *[]T) maybe__[T] {\n\ts := *v\n\tn := len(s)\n\tif n == 0 {\n\t\treturn maybe__[T]{}\n\t}\n\tvar zero T\n\tx := s[n-1]\n\ts[n-1] = zero\n\t*v = s[:n-1]\n\treturn some__(x)\n}\n\nfunc reserve__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tn := int(count)\n\tif n > cap(s) {\n\t\tout := make([]T, len(s), n)\n\t\tcopy(out, s)\n\t\t*v = out\n\t}\n\treturn struct{}{}\n}\n\nfunc cut__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tif uint64(count) > uint64(len(s)) {\n\t\toutside__(int(count), len(s))\n\t}\n\tclear(s[count:])\n\t*v = s[:count]\n\treturn struct{}{}\n}\n\nfunc clear__[T any](v *[]T) struct{} {\n\tclear(*v)\n\t*v = nil\n\treturn struct{}{}\n}\n\nfunc hasMap__[K comparable, V any](m *map[K]V, k K) bool {\n\t_, ok := (*m)[k]\n\treturn ok\n}\n\nfunc hasMapBytes__[V any](m *map[string]V, k []byte) bool {\n\t_, ok := (*m)[string(k)]\n\treturn ok\n}\n\nfunc getMapNil__[K comparable, V any](m *map[K]V, k K) V {\n\treturn (*m)[k]\n}\n\nfunc getMapBytesNil__[V any](m *map[string]V, k []byte) V {\n\treturn (*m)[string(k)]\n}\n\nfunc getMapMaybe__[K comparable, V any](m *map[K]V, k K) maybe__[V] {\n\tv, ok := (*m)[k]\n\tif !ok {\n\t\treturn maybe__[V]{}\n\t}\n\treturn some__(v)\n}\n\nfunc getMapBytesMaybe__[V any](m *map[string]V, k []byte) maybe__[V] {\n\tv, ok := (*m)[string(k)]\n\tif !ok {\n\t\treturn maybe__[V]{}\n\t}\n\treturn some__(v)\n}\n\nfunc putMap__[K comparable, V any](m *map[K]V, k K, v V) struct{} {\n\tif *m == nil {\n\t\t*m = make(map[K]V)\n\t}\n\t(*m)[k] = v\n\treturn struct{}{}\n}\n\nfunc removeMap__[K comparable, V any](m *map[K]V, k K) bool {\n\tif *m == nil {\n\t\treturn false\n\t}\n\t_, ok := (*m)[k]\n\tif ok {\n\t\tdelete(*m, k)\n\t}\n\treturn ok\n}\n\nfunc removeMapBytes__[V any](m *map[string]V, k []byte) bool {\n\tif *m == nil {\n\t\treturn false\n\t}\n\t_, ok := (*m)[string(k)]\n\tif ok {\n\t\tdelete(*m, string(k))\n\t}\n\treturn ok\n}\n\nfunc clearMap__[K comparable, V any](m *map[K]V) struct{} {\n\tclear(*m)\n\treturn struct{}{}\n}\n\nfunc added__[T any](v *[]T) *T {\n\tvar zero T\n\t*v = append(*v, zero)\n\treturn &(*v)[len(*v)-1]\n}\n\nfunc addedInit__[T any](v *[]T, init func(*T) struct{}) *T {\n\tvar zero T\n\t*v = append(*v, zero)\n\tp := &(*v)[len(*v)-1]\n\tinit(p)\n\treturn p\n}\n\nfunc resizeVecInit__[T any](v *[]T, count uint32, init func(*T) struct{}) struct{} {\n\told := len(*v)\n\tresizeVec__(v, count)\n\tfor i := old; i < len(*v); i++ {\n\t\tinit(&(*v)[i])\n\t}\n\treturn struct{}{}\n}\n\nfunc copy__[T any](to, of []T) struct{} {\n\tif len(of) > len(to) {\n\t\toutside__(len(of), len(to))\n\t}\n\tcopy(to, of)\n\treturn struct{}{}\n}\n\nfunc resizeVec__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tn := int(count)\n\tif n <= len(s) {\n\t\tclear(s[n:])\n\t\t*v = s[:n]\n\t\treturn struct{}{}\n\t}\n\tif n <= cap(s) {\n\t\told := len(s)\n\t\t*v = s[:n]\n\t\tclear((*v)[old:])\n\t\treturn struct{}{}\n\t}\n\tmore := make([]T, n, max(cap(s)*2, n))\n\tcopy(more, s)\n\t*v = more\n\treturn struct{}{}\n}\n\nfunc bufNext__(v *[]byte, need uint32) []byte {\n\ts := *v\n\tn := len(s)\n\twant := n + int(need)\n\tif want > cap(s) {\n\t\tnc := cap(s) * 2\n\t\tif nc < want {\n\t\t\tnc = want\n\t\t}\n\t\tif nc < 64 {\n\t\t\tnc = 64\n\t\t}\n\t\tmore := make([]byte, n, nc)\n\t\tcopy(more, s)\n\t\t*v = more\n\t\ts = more\n\t}\n\treturn s[n:cap(s)]\n}\n\nfunc bufCommit__(v *[]byte, count uint32) struct{} {\n\ts := *v\n\tif uint64(len(s))+uint64(count) > uint64(cap(s)) {\n\t\toutside__(len(s)+int(count), cap(s))\n\t}\n\t*v = s[:len(s)+int(count)]\n\treturn struct{}{}\n}\n\nfunc swap__[T any](a, b *T) struct{} { *a, *b = *b, *a; return struct{}{} }\n\nfunc bytesOf__(text string) []byte { return unsafe.Slice(unsafe.StringData(text), len(text)) }\n\n// ---- what is made, and what ends --------------------------------------------\n\nfunc made__[T any](construct func(x *T)) T {\n\tvar x T\n\tconstruct(&x)\n\treturn x\n}\n\nfunc made0__[T any](construct func(*T) struct{}) T {\n\tvar x T\n\tconstruct(&x)\n\treturn x\n}\n\nfunc made1__[T, A any](construct func(*T, A) struct{}, a A) T {\n\tvar x T\n\tconstruct(&x, a)\n\treturn x\n}\n\nfunc made2__[T, A, B any](construct func(*T, A, B) struct{}, a A, b B) T {\n\tvar x T\n\tconstruct(&x, a, b)\n\treturn x\n}\n\nfunc madeNew__[T any](construct func(x *T)) *T {\n\tx := new(T)\n\tconstruct(x)\n\treturn x\n}\n\nfunc madeNew0__[T any](construct func(*T) struct{}) *T {\n\tx := new(T)\n\tconstruct(x)\n\treturn x\n}\n\nfunc madeNew1__[T, A any](construct func(*T, A) struct{}, a A) *T {\n\tx := new(T)\n\tconstruct(x, a)\n\treturn x\n}\n\nfunc madeNew2__[T, A, B any](construct func(*T, A, B) struct{}, a A, b B) *T {\n\tx := new(T)\n\tconstruct(x, a, b)\n\treturn x\n}\n\nfunc ptr__[T any](x T) *T { return &x }\n\n// A for of one turn, whose steps are those of a block: whatever leaves it, the\n// end is come to.\nfunc ending__(end func()) func(func() bool) {\n\treturn func(steps func() bool) {\n\t\tdefer end()\n\t\tsteps()\n\t}\n}\n\n// ---- WASI preview1 host runtime ---------------------------------------------\n\ntype c__wasi_ciovec struct {\n\tbuf     *uint8\n\tbuf_len uint32\n}\n\ntype c__wasi_iovec struct {\n\tbuf     *uint8\n\tbuf_len uint32\n}\n\ntype c__wasi_prestat struct {\n\ttag      uint8\n\tname_len uint32\n}\n\nvar startTime__ = time.Now()\n\nfunc wasiErrno__(err error) int32 {\n\tif err == nil {\n\t\treturn 0\n\t}\n\tif errors.Is(err, exec.ErrNotFound) {\n\t\treturn 44\n\t}\n\tvar e syscall.Errno\n\tif errors.As(err, &e) {\n\t\tswitch e {\n\t\tcase syscall.EACCES:\n\t\t\treturn 2\n\t\tcase syscall.EAGAIN:\n\t\t\treturn 6\n\t\tcase syscall.EBADF:\n\t\t\treturn 8\n\t\tcase syscall.EEXIST:\n\t\t\treturn 20\n\t\tcase syscall.EFAULT:\n\t\t\treturn 21\n\t\tcase syscall.EINTR:\n\t\t\treturn 27\n\t\tcase syscall.EINVAL:\n\t\t\treturn 28\n\t\tcase syscall.EIO:\n\t\t\treturn 29\n\t\tcase syscall.EISDIR:\n\t\t\treturn 31\n\t\tcase syscall.ENAMETOOLONG:\n\t\t\treturn 37\n\t\tcase syscall.ENOENT:\n\t\t\treturn 44\n\t\tcase syscall.ENOMEM:\n\t\t\treturn 48\n\t\tcase syscall.ENOTDIR:\n\t\t\treturn 54\n\t\tcase syscall.EPERM:\n\t\t\treturn 63\n\t\tcase syscall.ERANGE:\n\t\t\treturn 68\n\t\t}\n\t}\n\treturn 29\n}\n\nfunc c__proc_exit(status int32) { end__(int(status & 0xff)) }\n\nfunc c__fd_read(fd int32, iovs *c__wasi_iovec, iovs_len uint32, nread *uint32) int32 {\n\tif iovs_len == 0 {\n\t\t*nread = 0\n\t\treturn 0\n\t}\n\tvecs := unsafe.Slice(iovs, iovs_len)\n\tfor _, iov := range vecs {\n\t\tif iov.buf_len == 0 {\n\t\t\tcontinue\n\t\t}\n\t\tbuf := unsafe.Slice(iov.buf, iov.buf_len)\n\t\tfor {\n\t\t\tn, err := syscall.Read(int(fd), buf)\n\t\t\tif err == syscall.EINTR {\n\t\t\t\tcontinue\n\t\t\t}\n\t\t\tif err != nil {\n\t\t\t\treturn wasiErrno__(err)\n\t\t\t}\n\t\t\t*nread = uint32(n)\n\t\t\treturn 0\n\t\t}\n\t}\n\t*nread = 0\n\treturn 0\n}\n\nfunc c__fd_write(fd int32, iovs *c__wasi_ciovec, iovs_len uint32, nwritten *uint32) int32 {\n\tif iovs_len == 0 {\n\t\t*nwritten = 0\n\t\treturn 0\n\t}\n\tvecs := unsafe.Slice(iovs, iovs_len)\n\tfor _, iov := range vecs {\n\t\tif iov.buf_len == 0 {\n\t\t\tcontinue\n\t\t}\n\t\tbuf := unsafe.Slice(iov.buf, iov.buf_len)\n\t\tfor {\n\t\t\tn, err := syscall.Write(int(fd), buf)\n\t\t\tif err == syscall.EINTR {\n\t\t\t\tcontinue\n\t\t\t}\n\t\t\tif err != nil {\n\t\t\t\treturn wasiErrno__(err)\n\t\t\t}\n\t\t\t*nwritten = uint32(n)\n\t\t\treturn 0\n\t\t}\n\t}\n\t*nwritten = 0\n\treturn 0\n}\n\nfunc c__fd_close(fd int32) int32 {\n\treturn wasiErrno__(syscall.Close(int(fd)))\n}\n\nfunc c__fd_prestat_get(fd int32, buf *c__wasi_prestat) int32 {\n\tif fd == 3 || fd == 4 {\n\t\tbuf.tag = 0\n\t\tbuf.name_len = 1\n\t\treturn 0\n\t}\n\treturn 8\n}\n\nfunc c__fd_prestat_dir_name(fd int32, path *uint8, path_len uint32) int32 {\n\tvar ch byte\n\tswitch fd {\n\tcase 3:\n\t\tch = \'.\'\n\tcase 4:\n\t\tch = \'/\'\n\tdefault:\n\t\treturn 8\n\t}\n\tif path_len > 0 {\n\t\tunsafe.Slice(path, path_len)[0] = ch\n\t}\n\treturn 0\n}\n\nfunc c__path_open(dirfd int32, dirflags uint32, path *uint8, path_len uint32, oflags uint32, rightsBase uint64, rightsInh uint64, fdflags uint32, openedFd *int32) int32 {\n\trel := ""\n\tif path_len > 0 {\n\t\trel = string(unsafe.Slice(path, path_len))\n\t}\n\tvar full string\n\tswitch dirfd {\n\tcase 3:\n\t\tfull = rel\n\tcase 4:\n\t\tif rel == "." || rel == "" {\n\t\t\tfull = "/"\n\t\t} else {\n\t\t\tfull = "/" + rel\n\t\t}\n\tdefault:\n\t\treturn 8\n\t}\n\twantRead := rightsBase&0x2 != 0\n\twantWrite := rightsBase&0x40 != 0\n\tflags := syscall.O_CLOEXEC\n\tswitch {\n\tcase wantRead && wantWrite:\n\t\tflags |= syscall.O_RDWR\n\tcase wantWrite:\n\t\tflags |= syscall.O_WRONLY\n\tdefault:\n\t\tflags |= syscall.O_RDONLY\n\t}\n\tif oflags&1 != 0 {\n\t\tflags |= syscall.O_CREAT\n\t}\n\tif oflags&2 != 0 {\n\t\tflags |= syscall.O_DIRECTORY\n\t}\n\tif oflags&4 != 0 {\n\t\tflags |= syscall.O_EXCL\n\t}\n\tif oflags&8 != 0 {\n\t\tflags |= syscall.O_TRUNC\n\t}\n\tif fdflags&1 != 0 {\n\t\tflags |= syscall.O_APPEND\n\t}\n\tfor {\n\t\tfd, err := syscall.Open(full, flags, 0o666)\n\t\tif err == syscall.EINTR {\n\t\t\tcontinue\n\t\t}\n\t\tif err != nil {\n\t\t\treturn wasiErrno__(err)\n\t\t}\n\t\t*openedFd = int32(fd)\n\t\treturn 0\n\t}\n}\n\nfunc c__clock_time_get(id uint32, precision uint64, out *uint64) int32 {\n\tif id == 0 {\n\t\t*out = uint64(time.Now().UnixNano())\n\t} else {\n\t\t*out = uint64(time.Since(startTime__).Nanoseconds())\n\t}\n\treturn 0\n}\n\n// ---- host OS intrinsics -----------------------------------------------------\n\nfunc procRun__(argv []string, stdin []byte, out *string, errOut *string) int32 {\n\tif len(argv) == 0 {\n\t\treturn -28\n\t}\n\tcmd := exec.Command(argv[0], argv[1:]...)\n\tif len(stdin) > 0 {\n\t\tcmd.Stdin = bytes.NewReader(stdin)\n\t}\n\tvar so, se bytes.Buffer\n\tcmd.Stdout = &so\n\tcmd.Stderr = &se\n\terr := cmd.Run()\n\t*out = so.String()\n\t*errOut = se.String()\n\tif err == nil {\n\t\treturn 0\n\t}\n\tvar ee *exec.ExitError\n\tif errors.As(err, &ee) {\n\t\tif ws, ok := ee.Sys().(syscall.WaitStatus); ok && ws.Signaled() {\n\t\t\treturn 128 + int32(ws.Signal())\n\t\t}\n\t\tcode := ee.ExitCode()\n\t\tif code < 0 {\n\t\t\treturn 128\n\t\t}\n\t\treturn int32(code)\n\t}\n\treturn -wasiErrno__(err)\n}\n\nfunc fsAbs__(path string, out *string) int32 {\n\tabs, err := filepath.Abs(path)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tif resolved, err := filepath.EvalSymlinks(abs); err == nil {\n\t\tabs = resolved\n\t}\n\t*out = abs\n\treturn 0\n}\n\nfunc fsIsDir__(path string) bool {\n\tinfo, err := os.Stat(path)\n\treturn err == nil && info.IsDir()\n}\n\nfunc fsMkdirAll__(path string) int32 {\n\tif path == "" {\n\t\treturn 0\n\t}\n\treturn wasiErrno__(os.MkdirAll(path, 0o777))\n}\n\nfunc fsTempDir__(prefix string, out *string) int32 {\n\tdir, err := os.MkdirTemp("", prefix)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tif resolved, err := filepath.EvalSymlinks(dir); err == nil {\n\t\tdir = resolved\n\t}\n\t*out = dir\n\treturn 0\n}\n\nfunc fsRemoveAll__(path string) int32 {\n\treturn wasiErrno__(os.RemoveAll(path))\n}\n\nfunc fsExists__(path string) bool {\n\t_, err := os.Stat(path)\n\treturn err == nil\n}\n\nfunc fsReadDir__(path string, out *[]string) int32 {\n\tentries, err := os.ReadDir(path)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tnames := make([]string, len(entries))\n\tfor i, e := range entries {\n\t\tnames[i] = e.Name()\n\t}\n\t*out = names\n\treturn 0\n}\n\nfunc osGetEnv__(name string, out *string) bool {\n\tv, ok := os.LookupEnv(name)\n\tif ok {\n\t\t*out = v\n\t}\n\treturn ok\n}\n\n// ---- the program ------------------------------------------------------------\n\n// A program is a compiler, mostly, which is done before it has filled the memory:\n// the collector may come later than Go has it, unless GOGC says when.\nfunc run__(main func(args []string) int32) {\n\tif os.Getenv("GOGC") == "" {\n\t\tdebug.SetGCPercent(400)\n\t}\n\t// Of a panic too, which goes on after it.\n\tdefer ended__()\n\tc__proc_exit(main(os.Args))\n}\n'
G.USAGE = [b'usage: shiton cc -o OUT.wasm|OUT.go|OUT.py|OUT.ir [--name NAME]', b'           [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...', b'       shiton ar -o OUT.a [--c NAMES.json]... FILE...', b'       shiton ar -t LIB.a', b'       shiton bind CLANG OUT.json LIBC-INCLUDE [--of DIR|TAR] [--with DIR|TAR]... HEADER...', b'       shiton check [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...', b'       shiton fmt FILE.sk...']


if __name__ == "__main__":
    run_(main)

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


def part_(s, off, n):
    if off < 0 or n < 0 or off + n > len(s):
        raise IndexError((off, n, len(s)))
    return s[off:off + n]


def rest_(s, off):
    if off < 0 or off > len(s):
        raise IndexError((off, len(s)))
    return s[off:]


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
        return self.error(filled_3(what, a, a, a))

    def says(self, what):
        return self.kind in (1, 5) and self.text == what

    def isHeader(self):
        if self.kind != 1 or not self.word:
            return False
        for word in split(G.HEADERS, 32):
            if self.text == word:
                return True
        return self.text in (b'return', b'yield', b'tail')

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
        if self.kind != 1 or not self.word:
            return False
        for word in split(G.BODY_HEADERS, 32):
            if self.text == word:
                return True
        return False

    def isAssign(self):
        if self.kind != 5:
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
                made.append(digit(s[i + 2]) * 16 + digit(s[i + 3]))
                i += 4
            else:
                made.append(self.escaped(s[i + 1]))
                i += 2
        return bytes(made)

    def escaped(self, letter):
        if letter == 48:
            return 0
        of = G.ESCAPES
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
            raise Thrown_(Err.make(self.error_2(b'the compiler makes no struct @intrinsic("%")', id_)))
        if typeCount != wantN:
            raise Thrown_(Err.make(self.error_5(b'@intrinsic("%") takes % type parameters, not %', [id_, num_1(wantN).said(), num_1(typeCount).said()])))
        return got

    def isGlobalName(self):
        if not isUpperSnake(self.text):
            raise Thrown_(Err.make(self.error_2(b'% is not UPPER_SNAKE_CASE: a global is XYZ_ABC', self.text)))

    def areAll(self, name, count, given_):
        if count != given_:
            raise Thrown_(Err.make(self.error_5(b'% is of % types, not of %', [name, num_1(count).said(), num_1(given_).said()])))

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
        if len(types) == 1 and types[0].kind == 12:
            return types[0]
        ways_ = []
        for t in types:
            if t.kind not in (12, 13):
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
                return basic(13)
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

    def agreed(self, label):
        values = []
        for x in label.gives:
            if v := x.value:
                values.append(v)
        return self.agreedValues(values, b'this block gives', b'which type is null of here? Say it: block -> ?T:', b'block -> T:', False)

    def worked(self, t, n):
        if t.kind == 0 and not t.holds(n):
            raise Thrown_(Err.make(self.error_5(b'% is no %', [n.said(), t.said()])))
        return n.constant(t, self)

    def number(self):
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
        n = 0
        octal = 0
        count = 0
        isOctal = True
        for b in digits:
            if b != 95:
                x = digit(b)
                if x >= base:
                    raise Thrown_(Err.make(self.error_2(b'% is no number', self.text)))
                if n > (18446744073709551615 - x) // base:
                    raise Thrown_(Err.make(self.error(b'a number too large for the compiler')))
                n = n * base + x
                octal = (((octal * 8) & 18446744073709551615) + x) & 18446744073709551615
                isOctal = isOctal and x < 8
                count += 1
        if s[0] == 48 and base == 10 and count > 1:
            if not isOctal:
                raise Thrown_(Err.make(self.error(b'a number begins with no 0')))
            raise Thrown_(Err.make(self.error_2(b'a number of base 8 is written in hex: %', hexed(octal))))
        return num_3(n)

    def begun(self):
        return Steps(at=self, label=newLabel(True, None))

    def no(self, what, of):
        return self.error(filled_2(b'the Go has no %', filled_5(what, [of])))


class Err(Union_):
    _tag0 = 'code'
    _val0 = staticmethod(lambda: 0)

    @classmethod
    def make(cls, x_):
        return Err('wrong', x_)

    @classmethod
    def make_2(cls, x_):
        return Err('code', x_)

    @classmethod
    def make_3(cls, x_):
        return Err('parse', x_)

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
                d = left % base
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
        elif t.kind == 16:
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

    def outHex(self, v, width):
        self.fmtU64Base(fmtAsU64(v), 16, False, width, 48)
        return self

    def outHex_2(self, v, width):
        self.fmtU64Base(fmtAsU64_2(v), 16, False, width, 48)
        return self

    def outHex_3(self, v):
        self.fmtU64Base(fmtAsU64(v), 16, False, 0, 48)
        return self


class BufferedWriter(Struct_):
    _f = {'tbl_': None, 'obj_': None}

    @classmethod
    def make(cls, val_):
        return cls(tbl_=G.c2041__tbl_, obj_=val_)

    @classmethod
    def make_2(cls, val_):
        return cls(tbl_=G.c2011__tbl_, obj_=val_)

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
        return cls(tbl_=G.c2016__tbl_, obj_=val_)

    @classmethod
    def make_3(cls, val_):
        return cls(tbl_=G.c2003__tbl_, obj_=val_)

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
        if not buf:
            return 0
        iov = c__wasi_iovec(buf=(buf or None), buf_len=len(buf))
        n = Box_(0)
        err = failed(c__fd_read(self.fd, iov, 1, n))
        if err != 0:
            raise Thrown_(Err.make_2(err))
        return n.v

    def write(self, bytes_):
        if not bytes_:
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
        return cls(tbl_=G.c1999__tbl_, obj_=val_)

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
        if not data:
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

    def isNumeric(self):
        return self.kind in (0, 12)

    def article(self):
        if self.kind < 12 or self.kind == 17:
            return filled_2(b'a %', self.said())
        return self.said()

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

    def isRecord(self):
        return self.kind in (4, 5)

    def array(self, count):
        t = Type(kind=8, name=b'', count=count)
        t.of.append(self)
        return t.theOne()

    def functionOfC(self, takes, any_):
        t = Type(kind=10, name=b'c.fn', count=1 if any_ else 0)
        t.of.append(self)
        t.of.extend(takes)
        return t.theOne()

    def maybe(self):
        return one(7, self, False)

    def pointer(self, changes):
        return one(6, self, changes)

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

    def slice_(self, changes):
        return compound(4, G.MUT_SPAN_NAME if changes else G.SPAN_NAME, [self])

    def function(self, takes, throws_):
        t = Type(kind=10, name=b'', throws_=throws_)
        t.of.append(self)
        t.of.extend(takes)
        return t.theOne()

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
        if not of.of or self.kind != of.kind or self.changes != of.changes or self.throws_ != of.throws_ or self.count != of.count or len(self.of) != len(of.of) or self.name != of.name:
            return False
        for i in range(len(self.of)):
            if not self.of[i].unified(of.of[i], l):
                return False
        return True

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

    def widens(self, t):
        if self.isSigned() == t.isSigned():
            return self.count <= t.count
        return t.isSigned() and self.count < t.count

    def relaxed_2(self, of, l):
        return self.relaxed(of, l, True)

    def iterOf(self, throws_):
        put = boolean().function([self], False)
        return nothing().function([put], throws_)

    def says(self, letter):
        if self.kind == 11:
            return self.name == letter
        for x in self.of:
            if x.says(letter):
                return True
        return False

    def wrapped(self, n):
        bits = n.bitsOf() & 18446744073709551615 >> 64 - self.count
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
            numTok = Token(kind=2, text=num_1(self.count).said(), path=at.path, line=at.line, column=at.column)
            return ArrayOf(count=Literal(numTok.text).asExpr(numTok), of=self.to().typeToShape(at)).asShape(at)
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
        if s.kind != t.kind or s.changes != t.changes or s.throws_ != t.throws_ or s.count != t.count or len(s.of) != len(t.of) or s.name != t.name:
            return False
        for i in range(len(s.of)):
            if s.of[i] is not t.of[i]:
                return False
        return True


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
        'to': None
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
                except Thrown_ as _err_6:
                    e = _err_6.why
                    saidOf(args[i], e)
                    raise Thrown_(e)
                self.names.add(bytes(of))
                self.given = True
            elif same(arg, b'--name'):
                if i + 1 >= len(args):
                    raise Thrown_(Err.make(placeOf(b'shiton', 0).error(b'--name needs a value')))
                i += 1
                self.name = args[i]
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
        if not G.KNOWN:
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
                if cv := G.COVERING:
                    cv.counted(filled_5(b'%/%', [pathBase(ar.path), e.name]), items)
                self.items.extend(items)

    def parsed(self, path):
        all_ = readFile(path)
        all_
        built = isBuilt(path, all_)
        if not built:
            return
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
        p = Parser.make_2(b'coverage', told)
        _t_7 = self.items
        tmp__13 = p.file()
        _t_7.extend(tmp__13)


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
        for field in fields:
            if self.room(field.mustArr()[1].copy()) is None:
                return made
        size = of.copy().must(b'size').count()
        end = 0
        most = 1
        bitStart = []
        bitEnd = []
        for field in fields:
            fa = field.mustArr()
            if not (room := self.room(fa[1].copy())):
                return made
            fname = fa[0].copy().mustStr()
            made.fields.append(Column(nowhere(fname), None, fa[1].copy().typeOfC()))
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
                _out_8 = False
                while True:
                    for j in range(len(bitStart)):
                        if i != j and bitStart[i] < bitEnd[j] and bitStart[j] < bitEnd[i]:
                            layout.overlaps.append(fields[i].copy().mustArr()[0].copy().mustStr())
                            _out_8 = True
                            break
                    if _out_8:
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

    def typeNamed(self, name, at):
        got_ = self.find(name, 4, 7, at)
        if not (got := got_):
            return self.none(name, at).of.typeOfC()
        if got.group == 4:
            return got.of.copy().typeOfC()
        return structOfC(bytes(rest_(name, 2)))

    def find(self, name, from_, until_, at):
        s = rest_(name, 2)
        for group in range(from_, until_):
            if e := self.of[group].get(bytes(s)):
                if bytes(s) in self.twice:
                    raise Thrown_(Err.make(at.error_2(b'two libraries have a c.%, and each its own', bytes(s))))
                return Found(group, e.json())
        return None

    def none(self, name, at):
        if e := self.of[7].get(bytes(rest_(name, 2))):
            raise Thrown_(Err.make(at.error_5(b'% is %', [name, e.json().mustStr()])))
        raise Thrown_(Err.make(at.error_2(b'C has no %', name)))

    def value(self, name, at):
        got_ = self.find(name, 0, 4, at)
        _got_9 = got_
        if _got_9 is None:
            return self.none(name, at)
        return _got_9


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
        _got_10 = self.indexGet(key)
        if _got_10 is None:
            fatal(key)
        return _got_10

    def indexGet(self, key):
        return get(self, key)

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
            _got_11 = G.PLAIN.get(s)
            if _got_11 is None:
                fatal(b"shiton: a type of C's nobody knows")
            return _got_11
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
        _got_12 = self.get('str')
        if _got_12 is None:
            fatal(b'shiton: expected JSON string')
        return _got_12

    def countOf(self):
        if self.tag == 'num':
            return self.count()
        return 0

    def count(self):
        _got_13 = number(self.mustNum())
        if _got_13 is None:
            fatal(b'shiton: a size that is no number')
        return _got_13

    def mustNum(self):
        _got_14 = self.get('num')
        if _got_14 is None:
            fatal(b'shiton: expected JSON number')
        return _got_14

    def isCallable(self, name, at):
        if self.copy().has(b'twice'):
            raise Thrown_(Err.make(at.error_2(b'% comes back twice: no function here does', name)))
        if self.has(b'inline'):
            raise Thrown_(Err.make(at.error_2(b"% is in a header of C's, and in no library", name)))

    def has(self, key):
        return self.indexGet(key) is not None

    def takesOfC(self):
        all_ = Types()
        for param in self.must(b'params').mustArr():
            all_.of.append(param.mustArr()[1].copy().typeOfC())
        return all_

    def symbolOf(self, name):
        if of := self.indexGet(b'symbol'):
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
        'foreign': False,
        'said': lambda: Said()
    }
    _vals = {'types': 0, 'said': 0}

    def asItem(self, at, first):
        return Item(at, first, ItemIs('function', self))


class Head(Struct_):
    _f = {'params': list, 'throws_': False, 'result': None}
    _vals = {'params': 0, 'result': 0}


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
        if not params:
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
        if x := self.is_.get('unary'):
            return x.inner(look)
        if x := self.is_.get('within'):
            return x.inner(look)
        if x := self.is_.get('several'):
            return x.inner(look)
        if x := self.is_.get('listed'):
            return x.inner(look)
        if x := self.is_.get('gather'):
            return x.inner(look)
        if x := self.is_.get('field'):
            return x.inner(look)
        if x := self.is_.get('index'):
            return x.inner(look)
        if x := self.is_.get('call'):
            return x.inner(look)
        if x := self.is_.get('lambda'):
            return x.inner(look)
        if x := self.is_.get('sizeOf'):
            return x.inner(look)
        if x := self.is_.get('whole'):
            return x.inner(look)
        if x := self.is_.get('name'):
            return x.inner(look)
        if x := self.is_.get('literal'):
            return x.inner(look)
        if x := self.is_.get('giving'):
            return x.inner(look)
        if x := self.is_.get('make'):
            return x.inner(look)
        fatal(b'sk: an Expr of none')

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

    def mentions(self, name):
        return self.walk(lambda s, e: isMention(s, e, name))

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

    def isString(self):
        return self.is_.tag == 'literal' and self.at.kind == 3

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
    _f = {'op': b'', 'left': Expr, 'right': Expr}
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
        if x := self.is_.get('for_'):
            return x.inner(look)
        if x := self.is_.get('loop_'):
            return x.inner(look)
        if x := self.is_.get('stepping'):
            return x.inner(look)
        if x := self.is_.get('block_'):
            return x.inner(look)
        if x := self.is_.get('defer_'):
            return x.inner(look)
        if x := self.is_.get('unsafe_'):
            return x.inner(look)
        if x := self.is_.get('break_'):
            return x.inner(look)
        if x := self.is_.get('yield_'):
            return x.inner(look)
        if x := self.is_.get('return_'):
            return x.inner(look)
        if x := self.is_.get('tail_'):
            return x.inner(look)
        if x := self.is_.get('throw_'):
            return x.inner(look)
        if x := self.is_.get('const_'):
            return x.inner(look)
        if x := self.is_.get('names_'):
            return x.inner(look)
        if x := self.is_.get('assign_'):
            return x.inner(look)
        if x := self.is_.get('say_'):
            return x.inner(look)
        if x := self.is_.get('otherwise_'):
            return x.inner(look)
        if x := self.is_.get('match_'):
            return x.inner(look)
        fatal(b'sk: a Step of none')

    def mentions(self, name):
        return self.walk(lambda s, e: isMention(s, e, name))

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
            return len(other.steps) == 1 and other.steps[0].isWhenOpen()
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
        'other': None,
        'otherwise': None
    }
    _vals = {'test': 0}

    def asStep(self, at, first):
        return Step(at, first, StepIs('if_', self))

    def inner(self, look):
        if self.test.walk(look) or self.body.walk(look):
            return True
        if other := self.otherwise:
            return other.walk(look)
        return False


class Body(Struct_):
    _f = {'steps': list, 'chains': False}
    _vals = {'steps': 0}

    def walk(self, look):
        for i in range(len(self.steps)):
            if self.steps[i].walk(look):
                return True
        return False

    def canDirectInline(self, f, args):
        if len(self.steps) != 1:
            return False
        if not (ret := self.steps[0].is_.get('return_')):
            return False
        if not (expr := None if ret.value is None else ret.value.copy()):
            return False
        counts = []
        for _u_15 in range(len(f.params)):
            counts.append(0)
        last = -1
        _t_18 = expr
        def _fn_16(s, e):
            nonlocal last
            if s is not None:
                return 2
            if not (of := e):
                return 0
            if of.is_.tag == 'giving' or of.is_.tag == 'lambda' or of.is_.tag == 'gather':
                return 2
            if (u := of.is_.get('unary')) and u.op == b'&':
                return 2
            if (b := of.is_.get('binary')) and b.op in (b'and', b'or'):
                return 2
            if nm := of.is_.get('name'):
                for i in range(len(f.names)):
                    if (tok := f.names[i]) and tok.text == nm.name:
                        _p_17 = Item_(counts, i)
                        _p_17.v += 1
                        if args[i].known is None:
                            if i < last:
                                return 2
                            last = i
            return 0
        bad = _t_18.walk(_fn_16)
        if bad:
            return False
        for i in range(len(f.params)):
            if args[i].known is None and counts[i] != 1:
                return False
        return True

    def paramIsMutated(self, name):
        _t_20 = self
        def _fn_19(s, e):
            if (st := s) and (a := st.is_.get('assign_')) and (root := a.to.rootOf()) is not None and root == name:
                return 2
            if of := e:
                if (u := of.is_.get('unary')) and u.op == b'&' and (root := u.of.rootOf()) is not None and root == name:
                    return 2
                if (call_ := of.is_.get('call')) and (on := None if call_.on is None else call_.on.copy()) and (root := on.rootOf()) is not None and root == name:
                    return 2
            return 0
        return _t_20.walk(_fn_19)

    def yielding(self):
        found = None
        _t_22 = self
        def _fn_21(s, e):
            nonlocal found
            if (step_ := s) and step_.is_.tag == 'yield_':
                found = step_.at
                return 2
            if (of := e) and (of.is_.tag == 'lambda' or of.is_.tag == 'gather'):
                return 1
            return 0
        _t_22.walk(_fn_21)
        return found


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
    _f = {'of': Step, 'error': None, 'body': None}
    _vals = {'of': 0}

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

    def kUntyped(self):
        return Kind('vUntyped', self)


class SizeOf(Struct_):
    _f = {'of': Shape}
    _vals = {'of': 0}

    def asExpr(self, at):
        return Expr(at, ExprIs('sizeOf', self))

    def inner(self, _u_23):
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

    def inner(self, _u_24):
        return False


class Literal(Struct_):
    _f = {'text': b''}

    def asExpr(self, at):
        return Expr(at, ExprIs('literal', self))

    def inner(self, _u_25):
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
        'opaque': False,
        'zero': False,
        'nozero': False,
        'entry': False,
        'unsafe_': False,
        'intrinsic': None,
        'errorName': None,
        'errorAt': None,
        'auto_': False,
        'autoThrows': False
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
        'foreign': False,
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
                    body.walk(lambda s, _u_26: self.seen(s))
            elif g := item.is_.get('global'):
                g.value.walk(lambda s, _u_27: self.seen(s))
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
        def _fn_28(o):
            o.out(program).out(made)
            for flag in flags:
                o.outChar(32).out(flag)
            for path in self.files:
                o.nl().out(path)
            for i in range(len(self.all_)):
                x = self.all_[i]
                o.nl().out_2(x.of).outChar(32).out_2(x.line).outChar(32).out_2(x.column)
        text = fmtStr(_fn_28)
        for b in text:
            h = ((h ^ b) * 1099511628211) & 18446744073709551615
        self.name = fmtStr(lambda o: o.out(program).outChar(45).outHex(h, 16))
        return fmtStr(lambda o: o.out(b'const COVER_COUNT = u32(').out_2(self.room()).out(b')\nconst COVER_BYTES = u32(').out_2((self.room() + 7) // 8).out(b')\nconst COVER_NAME = "').out(self.name).out(b'"\n'))

    def room(self):
        if not self.all_:
            return 1
        return len(self.all_)

    def said(self):
        def _fn_29(o):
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
        return fmtStr(_fn_29)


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
            if not self.brackets:
                self.canDot = False
                self.dotComment = None
            return
        if rest_(line, at).startswith(b'//'):
            self.comment(self.token(7, rstrip(rest_(line, at)), at + 1), True)
            if not self.brackets:
                self.canDot = False
                self.dotComment = None
            return
        if line[at] == 9:
            raise Thrown_(Err.make(self.wrongAt(at + 1, b'a tab: a line is indented by spaces')))
        if not self.brackets:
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
        if not self.brackets:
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
            if x.token.line > 1 and begins(x.token.text, G.BUILDING):
                raise Thrown_(Err.make(x.token.error_2(b'% is what a file begins with', G.BUILDING)))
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
            left = Binary(op=word, left=left, right=self.expression_2(binds + 1, gives)).asExpr(op)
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
                name = filled_4(b'%.%', name, self.member().text)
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
            return self.otherwise(Yield(self.apart(at)).asStep(at, at), True)
        if self.takes(b'return'):
            of = None
            if not self.over():
                of = self.apart(at)
            return self.otherwise(Return(None if of is None else of.copy()).asStep(at, at), of is not None)
        if self.takes(b'tail'):
            of = self.expression()
            self.ends()
            if of.is_.tag != 'call':
                raise Thrown_(Err.make(at.error(b'tail is of a call')))
            return Tail(of).asStep(at, at)
        if self.takes(b'throw'):
            return self.otherwise(Throw(self.apart(at)).asStep(at, at), True)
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
            return self.otherwise(Say(left).asStep(at, at), True)
        self.i += 1
        of = self.value() if op.text == b'=' else self.expression_2(1, True)
        return self.otherwise(Assign(op=op.text, to=left, value=of).asStep(op, at), True)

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
            if_.other = other
            if_.otherwise = self.under(True, True)
        return head_

    def tested(self, body):
        at = self.tokens[self.i - 1]
        name = None
        if self.now().kind == 1 and self.ahead(1).says(b'='):
            name = self.name()
            self.need(b'=')
            if at.says(b'when'):
                raise Thrown_(Err.make(at.error(b'a when names nothing: what it asks the compiler knows')))
        return If(word=at.text, name=name, test=self.expression(), body=body, other=None, otherwise=None).asStep(at, at)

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
        while not steps or self.takes(b','):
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
        return self.otherwise(Break(name, self.apart(at)).asStep(at, at), True)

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
        _t_31 = self
        def _fn_30():
            nonlocal of
            of = self.shape()
            return self.sees(b':') and self.fields()
        right = _t_31.tried(_fn_30)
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
            _out_32 = False
            while True:
                while self.ahead(i).kind != 10:
                    deep += 1 if self.ahead(i).says(b'[') else 0
                    deep -= 1 if self.ahead(i).says(b']') else 0
                    if deep == 0:
                        _out_32 = True
                        break
                    i += 1
                if _out_32:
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
                _gives_33 = args
                break
            elif field := call.is_.get('field'):
                args = Args()
                on = field.of.copy()
                made = Call(on=on, name=field.name, types=types, args=args).asExpr(call.at)
                _gives_33 = args
                break
            elif other := call.is_.get('call'):
                _gives_33 = other.args
                break
            elif u := call.is_.get('unary'):
                if u.op == b'&' and (other := u.of.is_.get('call')):
                    _gives_33 = other.args
                    break
                return call
            return call
        args = _gives_33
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
        if not says or self.ended() or self.inIf or not self.takes(b'else'):
            self.end()
            return of
        error = None
        then = self.ahead(1)
        if self.now().kind == 1 and not self.now().word and (then.says(b':') or then.kind == 1 and then.binds == 0):
            error = self.name()
        body = self.under(True, False)
        return Otherwise(of=of.copy(), error=error, body=body).asStep(of.first, of.first)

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
        return self.otherwise(Names(names=names, value=self.value()).asStep(at, at), True)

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
            _t_35 = self
            def _fn_34():
                nonlocal of
                of = self.shape()
                if sh := None if of is None else of.copy():
                    return sh.is_.tag == 'tupleOf' and self.sees(b'(')
                return False
            right = _t_35.tried(_fn_34)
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
            _t_37 = self
            def _fn_36():
                nonlocal of
                of = self.shape()
                return self.sees(b'(')
            right = _t_37.tried(_fn_36)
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
                _t_38 = self.gathered(args.of[0].copy())
                args.of[0].set(_t_38)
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
        _t_40 = self
        def _fn_39():
            self.need(b'<')
            all_ = self.shapes()
            swap_(types, all_)
            return self.sees(b'(') or self.sees(b':') or self.sees(b'fn')
        return _t_40.tried(_fn_39)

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
            if noted.errorName is not None:
                raise Thrown_(Err.make(at.error(b'@error is of a struct, union or type')))
            foreign = noted.intrinsic is not None and (self.now().kind == 10 or self.now().kind == 11)
            if foreign:
                if (word := noted.copy().fnAttr()) is not None:
                    raise Thrown_(Err.make(at.error_3(b'@% is of a function that is written here', word)))
            elif noted.entry and noted.intrinsic is not None:
                raise Thrown_(Err.make(at.error(b'@entry is not an @intrinsic')))
            if noted.entry and noted.unsafe_:
                raise Thrown_(Err.make(at.error(b'@entry is not @unsafe')))
            if noted.cold and noted.inline:
                raise Thrown_(Err.make(at.error_2(b'@cold keeps a function out of who calls it, and %', b'@inline puts it there')))
            body = None
            if foreign:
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
            if noted.intrinsic is not None:
                raise Thrown_(Err.make(at.error(b'@intrinsic is not of an interface')))
            if noted.errorName is not None:
                raise Thrown_(Err.make(at.error(b'@error is of a struct, union or type')))
            return self.iface_(first, at, noted)
        if (word := noted.copy().typeAttr()) is not None:
            raise Thrown_(Err.make(at.error_3(b'@% is of a struct', word)))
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
            if name == b'cold' and noted.cold or name == b'inline' and noted.inline or name == b'opaque' and noted.opaque or name == b'zero' and noted.zero or name == b'nozero' and noted.nozero or name == b'entry' and noted.entry or name == b'unsafe' and noted.unsafe_ or name == b'intrinsic' and noted.intrinsic is not None or name == b'error' and noted.errorName is not None:
                raise Thrown_(Err.make(what.error_3(b'@% is said twice', name)))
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
        _out_41 = False
        while True:
            while True:
                name = self.name()
                letter = name.text
                if len(letter) != 1 or letter[0] < 65 or letter[0] > 90:
                    raise Thrown_(Err.make(name.error(b'a type that something is of is one capital letter')))
                types.append(name.text)
                if not self.takes(b','):
                    _out_41 = True
                    break
            if _out_41:
                break
            break
        self.need(b'>')
        return types

    def struct_(self, first, at, isUnion, noted):
        name = self.name()
        types = self.letters()
        fields = []
        foreign = not isUnion and noted.intrinsic is not None and not self.sees(b':')
        if foreign:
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

    def iface_(self, first, _u_42, noted):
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
        'strOk': False
    }
    _vals = {'errVariants': 0, 'seenBehind': 0, 'within': 0, 'initActs': 0, 'initVars': 0, 'all_': 0, 'waiting': 0, 'pending': 0, 'pendingThrows': 0}

    def named(self, item):
        at = item.at
        self.free(at)
        if of := item.is_.get('struct_'):
            intId = 0
            if of.foreign:
                if (id_ := of.said.intrinsic) is None:
                    fatal(b'shiton: intrinsic struct without id')
                intId = at.checkCompilerStruct(id_, len(of.types))
            record = Record(name=at.text, at=at, foreign=of.foreign, isUnion=of.isUnion, opaque=of.said.opaque or of.foreign, zero=of.said.zero, nozero=of.said.nozero, intrinsic=intId, errorName=of.said.errorName, errorAt=of.said.errorAt)
            record.types.extend(of.types)
            for i in range(len(of.fields)):
                field = of.fields[i]
                record.fields.append(Column(field.name, field.of.copy(), None))
            if of.foreign and intId in (1, 3, 4):
                if intId in self.intRecord:
                    id_ = orElse(of.said.intrinsic, b'')
                    raise Thrown_(Err.make(at.error_2(b'@intrinsic("%") is already defined', id_)))
                self.intRecord[intId] = record
                if intId == 3:
                    G.SPAN_NAME = record.name
                elif intId == 4:
                    G.MUT_SPAN_NAME = record.name
            elif not of.foreign and (hook := of.said.intrinsic) is not None:
                record.intrinsic = self.registerHookStruct(record, hook)
            self.records[at.text] = record
        if of := item.is_.get('alias'):
            types = []
            types.extend(of.types)
            self.aliases[at.text] = Aliased(name=at.text, at=at, types=types, of=of.of.copy(), open_=False, errorName=of.said.errorName, errorAt=of.said.errorAt)
        if of := item.is_.get('global'):
            at.isGlobalName()
            g = Global_(name=at.text, at=at, fixed=of.constant, given=of.value.copy())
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
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("str") takes 0 type parameters')))
            key = 1
            if key in self.intRecord:
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("str") is already defined')))
            self.intRecord[key] = r
            return key
        if id_ in (b'span', b'mutSpan'):
            if 1 & targetBit() == 0:
                raise Thrown_(Err.make(r.at.error_2(b'no struct intrinsic "%"', id_)))
            if r.isUnion or len(r.types) != 1:
                raise Thrown_(Err.make(r.at.error_2(b'@intrinsic("%") takes 1 type parameter', id_)))
            key = 4 if id_ == b'mutSpan' else 3
            if key in self.intRecord:
                raise Thrown_(Err.make(r.at.error_2(b'@intrinsic("%") is already defined', id_)))
            self.intRecord[key] = r
            if key == 4:
                G.MUT_SPAN_NAME = r.name
            else:
                G.SPAN_NAME = r.name
            return key
        if id_ == b'err':
            if not r.isUnion or r.types:
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("err") is a non-generic union')))
            if r.fields:
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("err") has no explicit variants: use @error("name")')))
            key = 91
            if key in self.intRecord:
                raise Thrown_(Err.make(r.at.error(b'@intrinsic("err") is already defined')))
            self.intRecord[key] = r
            return key
        if id_ != b'error':
            raise Thrown_(Err.make(r.at.error_2(b'no struct intrinsic "%"', id_)))
        if len(r.types) != 1:
            raise Thrown_(Err.make(r.at.error(b'@intrinsic("error") takes 1 type parameter')))
        key = 92
        if key in self.intRecord:
            raise Thrown_(Err.make(r.at.error(b'@intrinsic("error") is already defined')))
        self.intRecord[key] = r
        return key

    def registerHookGlobal(self, g, id_):
        if id_ == b'gc.heap':
            key = 102
        elif id_ == b'cover.hits':
            key = 111
        else:
            raise Thrown_(Err.make(g.at.error_2(b'no var intrinsic "%"', id_)))
        if key in self.intGlobal:
            raise Thrown_(Err.make(g.at.error_2(b'@intrinsic("%") is already defined', id_)))
        self.intGlobal[key] = g
        return key

    def enumerated(self, of):
        after = num_2(0)
        for i in range(len(of.members)):
            member = of.members[i]
            self.free(member.name)
            member.name.isGlobalName()
            if value := None if member.value is None else member.value.copy():
                got = self.nobody().value(value)
                while True:
                    if (n := got.known) and got.t.isNumeric():
                        _gives_43 = n
                        break
                    raise Thrown_(Err.make(value.at.error(b'a member of an enum is a number the compiler knows')))
                after = _gives_43
            g = Global_(name=member.name.text, at=member.name, fixed=True, t=basic(12), value=after.constant(basic(12), member.name))
            self.globals_[g.name] = g
            after = orElse_3(after.plus(num_2(1)), num_2(0))

    def nobody(self):
        k = Checker(p=self, letters=Letters())
        first = frameOf(b'nothing here', nothing(), False)
        first.named = True
        k.frames.append(first)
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
        for f in all_.of:
            selfT = f.params[0].to()
            if selfT.kind == 11:
                of.of.append(f)
            elif (name := recName) is not None and selfT.name == name and (f.maker != 1 or not closed):
                of.of.append(f)
        return of

    def record(self, name):
        if record := self.records.get(name):
            return record
        made = self.names.record(name)
        self.records[name] = made
        return made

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
                fields.params.append(self.typeOf(field, letters))
            self.addAutoConstruct(fields)
        copy__ = Fn(name=b'construct', at=record.at, result=nothing(), maker=3)
        copy__.letters.extend(record.types)
        copy__.names.append(None)
        copy__.names.append(None)
        copy__.params.append(selfP)
        copy__.params.append(selfT)
        self.addAutoConstruct(copy__)

    def typeOf(self, field, letters):
        if t := field.of:
            return t.replaced(letters)
        if not (shape := None if field.said is None else field.said.copy()):
            fatal(b'shiton: a field of no type')
        return self.typeOf_2(shape, letters)

    def typeOf_2(self, s, letters):
        return self.typeOf_3(s, s.at, letters, None)

    def typeOf_3(self, s, at, letters, auto):
        if x := s.is_.get('maybeOf'):
            return self.typeOf_4(x, at, letters, auto)
        if x := s.is_.get('pointerTo'):
            return self.typeOf_6(x, at, letters, auto)
        if x := s.is_.get('sliceOf'):
            return self.typeOf_7(x, at, letters, auto)
        if x := s.is_.get('arrayOf'):
            return self.typeOf_8(x, at, letters, auto)
        if x := s.is_.get('tupleOf'):
            return self.typeOf_9(x, at, letters, auto)
        if x := s.is_.get('fnOf'):
            return self.typeOf_10(x, at, letters, auto)
        if x := s.is_.get('named'):
            return self.typeOf_11(x, at, letters, auto)
        fatal(b'sk: a Shape of none')

    def typeOf_4(self, s, at, letters, auto):
        of = self.typeOf_5(s.of, letters, auto)
        if of.kind == 17:
            raise Thrown_(Err.make(at.error(b'a ? is of what may be there: nothing is a Never')))
        return of.maybe()

    def typeOf_5(self, s, letters, auto):
        return self.typeOf_3(s, s.at, letters, auto)

    def typeOf_6(self, s, _u_44, letters, auto):
        return self.typeOf_5(s.of, letters, auto).pointer(s.changes)

    def typeOf_7(self, s, at, letters, auto):
        return self.spanOf(self.typeOf_5(s.of, letters, auto), s.changes, at)

    def spanOf(self, of, changes, at):
        key = 4 if changes else 3
        ok = self.mspanOk if changes else self.spanOk
        if not ok:
            if not (record := self.intRecord.get(key)):
                hook = b'mutSpan' if changes else b'span'
                raise Thrown_(Err.make(at.error_2(b'a slice needs @intrinsic("%")', hook)))
            name = record.name
            if record.isUnion or len(record.types) != 1:
                raise Thrown_(Err.make(record.at.error_5(b'% is struct %<T>', [name, name])))
            if record.foreign:
                if len(record.fields) > 0:
                    raise Thrown_(Err.make(record.at.error_2(b'intrinsic % has no fields', name)))
            else:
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
        except Thrown_ as _err_45:
            e = _err_45.why
            remove_(self.fielded, t)
            raise Thrown_(e)
        self.fielded[t] = found
        if pr := self.probe:
            pr.fieldedKeys.append(t)
        return found

    def buildFields(self, t, record, letters):
        found = Fields()
        for i in range(len(record.fields)):
            field = record.fields[i]
            name = field.name.text
            if found.indexGet(name):
                raise Thrown_(Err.make(field.name.error_5(b'% has a % already', [t.name, name])))
            found.names.append(name)
            found.types.append(self.typeOf(field, letters))
        return found

    def typeOf_8(self, s, at, letters, auto):
        of = self.typeOf_5(s.of, letters, auto)
        count = self.nobody().value(s.count)
        if (n := count.known) and count.t.isNumeric() and not n.below and n.size != 0 and n.size < 2147483648:
            return of.array(n.size & 4294967295)
        raise Thrown_(Err.make(at.error(b'an array is of a number the compiler knows')))

    def typeOf_9(self, s, _u_46, letters, auto):
        of = []
        for x in s.items:
            of.append(self.typeOf_5(x, letters, auto))
        return compound(9, b'', of)

    def typeOf_10(self, s, _u_47, letters, auto):
        if shape := None if s.head.result is None else s.head.result.copy():
            result = self.typeOf_5(shape, letters, auto)
        else:
            result = nothing()
        takes_ = []
        for param in s.head.params:
            if shape := None if param.of is None else param.of.copy():
                takes_.append(self.typeOf_5(shape, letters, auto))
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
            args.append(self.typeOf_5(x, letters, auto))
        if (t := G.PLAIN.get(name)) and not args:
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
            return self.typeOf_2(of.of, l)
        finally:
            of.open_ = False

    def addAutoConstruct(self, cand):
        fns = self.constructFns()
        for f in fns.of:
            if f.maker == 0 and self.takesAll(cand, f) and self.takesAll(f, cand):
                return
        fns.of.append(cand)

    def constructFns(self):
        if fns := self.functions.get(b'construct'):
            return fns
        fns = Fns()
        self.functions[b'construct'] = fns
        return fns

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
        if t.kind == 12:
            raise Thrown_(Err.make(at.error(b'Int is only a compile-time parameter type')))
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

    def hookGlobal(self, id_):
        return self.intGlobal.get(id_)

    def knownGlobal(self, g):
        if (t := g.t) and (g.value is not None or g.initDone or not g.given):
            return t
        if g.open_:
            raise Thrown_(Err.make(g.at.error_2(b'% is given a value that is of itself', g.name)))
        g.open_ = True
        try:
            checker = self.nobody()
            if value := None if g.given is None else g.given.copy():
                checker.enter()
                got = checker.value_3(value, g.t)
                if g.t is None and got.t.kind == 15:
                    got = checker.functionOf(got)
                if g.t is None and (got.t.kind == 14 or not g.fixed and got.t.kind == 12 or got.is_.tag == 'vUntyped'):
                    got = checker.concrete(got)
                t = orElse_2(g.t, got.t)
                v = checker.given(got, t, value.at)
                checker.leave()
                g.t = t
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
            t = orElse_2(g.t, nothing())
            if t.kind in (13, 14, 15):
                raise Thrown_(Err.make(g.at.error_5(b'which type is % of? Say it, % = T(...)', [g.name, g.name])))
            if not (g.fixed and t.kind == 12):
                self.sound(t, g.at)
            g.open_ = False
            return t
        finally:
            g.open_ = False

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
        at = orElse_2(made.at, f.at)
        for i in range(len(made.params)):
            if n := f.names[i]:
                vName = n.text
            else:
                vName = filled_5(b'p_%', [num_1(i).said()])
            vr = variable(vName, made.params[i], at, 0)
            vr.param = True
            made.vars_.append(vr)
        selfT = made.params[0].to()
        selfRef = made.vars_[0].kLocal().asValue(made.params[0], at)
        if f.maker == 3:
            lhs = kDeref().asValue(selfT, at).with_(selfRef)
            rhs = made.vars_[1].kLocal().asValue(made.params[1], at)
            made.body.append(DoAssign(lhs, rhs).asAct(at))
        elif f.maker == 1:
            lhs = kDeref().asValue(selfT, at).with_(selfRef)
            rhs = kMake().asValue(selfT, at)
            for i in range(1, len(made.vars_)):
                rhs.of.append(made.vars_[i].kLocal().asValue(made.params[i], at))
            made.body.append(DoAssign(lhs, rhs).asAct(at))
        made.state = 3

    def ensureResolved(self, x, at):
        self.ensure(x)
        if x.state != 3:
            raise Thrown_(Err.make(at.error_2(b'% calls itself: say its return type, -> T', x.fn_.name)))

    def ensure(self, x):
        if x.state != 0:
            return
        if (pr := self.probe) and x.id_ <= pr.count:
            pr.ensured.append(x)
        x.state = 1
        try:
            w = self.runBody(x)
        except Thrown_ as _err_48:
            e = _err_48.why
            x.resetInstance()
            raise Thrown_(x.blamed(e))
        if not (waiting := w):
            x.state = 3
            return
        if x.fn_.inferred and self.patchFrame(waiting):
            x.state = 2
            x.waiting = waiting
            self.waiting.append(waiting)
        else:
            try:
                waiting.finishOne()
            except Thrown_ as _err_49:
                e = _err_49.why
                x.resetInstance()
                raise Thrown_(x.blamed(e))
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
        k.frames.append(first)
        scope = Scope()
        k.scopes.append(scope)
        if not (of := f.of):
            return None
        if not (body := of.body):
            return None
        constructs = f.name == b'construct'
        for i in range(len(x.params)):
            if name := f.names[i]:
                t = x.params[i]
                self.sound(t, name)
                var_ = k.declared(name, t)
                var_.param = True
                var_.fixed = constructs and i == 0
        if constructs:
            k.wholeOf(x.params[0].to(), body)
        if not f.inferred:
            self.sound(x.result, f.at)
        x.vars_.extend(scope.of)
        leaves = k.block_(body, x.body)
        return Waiting(x=x, k=k, first=first, leaves=leaves, cur=None)

    def lacks(self, t):
        if t.kind == 17:
            return b'Never has none'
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
        try:
            why = self.lacksRecord(t)
        except Thrown_ as _err_51:
            e = _err_51.why
            remove_(self.zeros, t)
            raise Thrown_(e)
        self.zeros[t] = why
        if pr := self.probe:
            pr.zeroKeys.append(t)
        return why

    def lacksRecord(self, t):
        rec = self.record(t.name)
        if rec.nozero:
            return filled_5(b'% is @nozero', [t.name])
        if rec.foreign and not rec.zero:
            return filled_5(b'% is not @zero', [t.name])
        fields = self.fieldsOf(t)
        count = min(len(fields.names), 1) if t.kind == 5 else len(fields.names)
        for i in range(count):
            of = fields.types[i]
            if (why := self.lacks(of)) is not None:
                if of.isRecord():
                    return why
                return filled_5(b'%.% is %', [t.name, fields.names[i], of.said()])
        return None

    def patchFrame(self, w):
        still = False
        for r in w.first.returns:
            if (v := r.value) and (of := v.pendingOf()):
                if of.state == 3:
                    v.patchPending(of.result)
                    self.sound(of.result, v.at)
                else:
                    still = True
        for tl in w.first.tails:
            if of := tl.value.pendingOf():
                if of.state == 3:
                    tl.value.patchPending(of.result)
                    self.sound(of.result, tl.value.at)
                else:
                    still = True
        return still

    def drainWaiting(self):
        if not self.waiting:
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
        if not ready:
            return
        set_(self.waiting, kept.copy())
        self.resolveReady(ready)

    def resolveReady(self, ready):
        for w in ready:
            self.patchFrame(w)
        propagateReady(ready)
        seeded = False
        for w in ready:
            if not w.cur and (w.first.bare is not None or not w.leaves and not w.x.fn_.yields):
                w.cur = nothing()
                seeded = True
        if seeded:
            propagateReady(ready)
        moreThrew = True
        while moreThrew:
            moreThrew = False
            for pt in self.pendingThrows:
                if not pt.taken and pt.frame.autoThrows and not pt.frame.threw:
                    tThrew = pt.target.throws_
                    if tw := pt.target.waiting:
                        tThrew = tThrew or tw.first.threw
                    if tThrew:
                        pt.frame.threw = True
                        moreThrew = True
        for w in ready:
            if not (t := w.cur):
                raise Thrown_(w.x.blamed(Err.make(w.x.fn_.at.error_2(b'% calls itself: say its return type, -> T', w.x.fn_.name))))
            if t.kind == 13:
                raise Thrown_(w.x.blamed(Err.make(w.x.fn_.at.error(b'which type is null of here? Say it: -> ?T'))))
            if t.kind == 12:
                w.cur = int_(2)
        for w in ready:
            if not (t := w.cur):
                fatal(b'shiton: ready type')
            w.x.result = t
            w.x.state = 3
            w.x.waiting = None
            if not w.x.fn_.letters:
                w.x.fn_.result = t
        for w in ready:
            self.patchFrame(w)
            try:
                w.finishOne()
            except Thrown_ as _err_52:
                e = _err_52.why
                raise Thrown_(w.x.blamed(e))

    def patchCalls(self):
        if self.pending:
            kept = []
            for call in self.pending:
                if call.target.state == 3:
                    call.value.patchPending(call.target.result)
                    self.sound(call.target.result, call.value.at)
                else:
                    kept.append(call)
            set_(self.pending, kept.copy())
        if self.pendingThrows:
            keptT = []
            for pt in self.pendingThrows:
                if pt.target.state == 3:
                    if pt.target.throws_:
                        if pt.taken:
                            pt.value.throws_ = True
                        else:
                            if pt.frame.autoThrows:
                                pt.frame.threw = True
                            elif not pt.frame.throws_:
                                if pt.deferred:
                                    raise Thrown_(Err.make(pt.value.at.error_7([b'% throws, and a defer does not: an ', b'else takes the error'], pt.value.callee())))
                                raise Thrown_(Err.make(pt.value.at.error_8([b'% throws, and % does not say so: an else ', b'takes the error'], [pt.value.callee(), pt.frame.name])))
                            inner = pt.value.copied()
                            inner.throws_ = True
                            pt.value.is_.set(kRaise())
                            pt.value.throws_ = False
                            pt.value.of.clear()
                            pt.value.of.append(inner)
                else:
                    keptT.append(pt)
            set_(self.pendingThrows, keptT.copy())

    def thrownType(self):
        if (f := self.hookFn(94)) and f.params:
            return f.params[0]
        return int_(2)

    def hookFn(self, id_):
        return self.intFn.get(id_)

    def errorOf(self, says_):
        t = nothing() if says_.kind == 17 else says_
        if rec := self.hookRecord(92):
            kind = 5 if rec.isUnion else 4
            return compound(kind, rec.name, [t])
        return compound(5, b'Error', [t])

    def hookRecord(self, id_):
        return self.intRecord.get(id_)

    def defaultCtor(self, t, at):
        if not t.isRecord():
            return None
        if not (fns := self.functions.get(b'construct')):
            return None
        for f in fns.of:
            if len(f.params) == 1 and f.maker == 0 and not f.throws_ and not f.unsafe_ and not f.foreign and f.params[0].to().name == t.name:
                letters = Letters()
                if t.unified(f.params[0].to(), letters):
                    return self.instance(f, letters, at)
        return None

    def zeroed(self, t, at, what):
        if (why := self.lacks(t)) is not None:
            raise Thrown_(Err.make(at.error_5(b'%: there is no % of zeros, %', [what, t.said(), why])))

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
                    if self.typeIntrinsic(famT) != 2 or len(famT.of) != 2:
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
        if not t.isRecord():
            return 0
        if rec := self.records.get(t.name):
            return rec.intrinsic
        return 0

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

    def function(self, at, of):
        name = at.text
        if self.isThere(name) or isOfLanguage(name):
            raise Thrown_(Err.make(at.error_2(b'% is there already', name)))
        head = of.head
        letters = asLetters(of.types)
        auto = []
        auto.extend(of.types)
        f = Fn(name=name, at=at, of=of, result=nothing(), throws_=head.throws_, autoThrows=of.said.autoThrows, maker=4 if of.said.auto_ else 0, foreign=of.foreign, unsafe_=of.said.unsafe_, inferred=head.result is None and not of.foreign)
        for param in head.params:
            f.names.append(param.name)
            if shape := None if param.of is None else param.of.copy():
                f.params.append(self.typeOf_5(shape, letters, auto))
        if shape := None if head.result is None else head.result.copy():
            f.result = self.typeOf_5(shape, letters, auto)
        f.letters.extend(auto)
        if body := of.body:
            gives = body.yielding()
        else:
            gives = None
        f.yields = gives is not None
        if f.foreign:
            if (id_ := of.said.intrinsic) is None:
                fatal(b'shiton: intrinsic fn without id')
            f.intrinsic = self.checkCompilerFn(f, id_)
        elif (hook := of.said.intrinsic) is not None:
            f.intrinsic = self.registerHookFn(f, hook)
        if of.said.entry:
            if self.entry is not None:
                raise Thrown_(Err.make(at.error(b'@entry is already defined')))
            if r := self.intRecord.get(1):
                if 3 in self.intRecord:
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
                    _gives_53 = to_.changes and to_.to().isRecord() and f.result is nothing() and gives is None
                    break
                _gives_53 = False
                break
            right = _gives_53
            if not right:
                raise Thrown_(Err.make(at.error_9([b'construct makes what is behind its first parameter: fn ', b'construct(x: *mut T, ...), and gives nothing'])))
        for each in f.names:
            if param := each:
                param.isLocalName()
        all_ = orElse_2(self.functions.get(name), Fns())
        for other in all_.of:
            if self.takesAll(f, other) and self.takesAll(other, f):
                raise Thrown_(Err.make(at.error_5(b'% is there already, at %:%', [f.said(), other.at.path, num_1(other.at.line).said()])))
        all_.of.append(f)
        self.functions[name] = all_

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
        if f.throws_ and got not in (37, 64):
            return False
        if got == 10:
            return n == 2 and f.params[0].isPtrTo(True) and f.params[1] is f.params[0] and f.params[0].to().kind == 11 and res is v
        if got == 11:
            return n == 2 and f.params[0].isSlice() and f.params[0].sliceMut() and f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[0].to() is f.params[1].to() and res is v
        if got == 12:
            return n == 3 and f.params[0].isPtrTo(True) and f.params[0].to() is int_(4) and f.params[1] is int_(2) and f.params[2] is u and res is v
        if got == 13:
            return n == 3 and f.params[0].isPtrTo(True) and f.params[0].to() is int_(4) and f.params[1].kind == 7 and f.params[1].to().kind == 6 and not f.params[1].to().changes and f.params[1].to().to() is int_(4) and f.params[2] is u and res is v
        if got == 14:
            return n == 2 and f.params[0].kind == 6 and f.params[0].to().kind == 11 and f.params[1] is u and res is f.params[0]
        if got == 15:
            return n == 1 and self.isPtrToInt(f.params[0], 2, False) and res.kind == 7 and res.to().kind == 6 and res.to().changes == f.params[0].changes and res.to().to() is f.params[0].to().of[0]
        if got == 16:
            return n == 3 and self.isPtrToInt(f.params[0], 2, False) and f.params[1].kind == 6 and f.params[1].changes == f.params[0].changes and f.params[1].to() is f.params[0].to().of[0] and f.params[2] is u and res.isSlice() and res.sliceMut() == f.params[0].changes and res.to() is f.params[0].to().of[1]
        if got == 17:
            return n == 3 and self.isPtrToInt(f.params[0], 2, True) and f.params[1] is u and f.params[2] is u and res is v
        if got == 18:
            return n == 3 and self.isPtrToInt(f.params[0], 2, True) and f.params[1] is u and f.params[2] is u and res.kind == 6 and res.changes and res.to() is f.params[0].to().of[0]
        if got == 19:
            return n == 2 and self.isPtrToInt(f.params[0], 1, True) and f.params[1].isByteSlice(False) and not f.params[1].sliceMut() and res is v
        if got == 20:
            return n == 1 and self.isTypeInt(f.params[0], 1) and res is u
        if got == 21:
            return n == 1 and self.isTypeInt(f.params[0], 1) and res.isByteSlice(False) and not res.sliceMut()
        if got == 22:
            return n == 2 and self.isTypeInt(f.params[0], 1) and (self.isTypeInt(f.params[1], 1) or f.params[1].isByteSlice(False) and not f.params[1].sliceMut()) and res is b
        if got == 23:
            return n == 1 and self.isTypeInt(f.params[0], 1) and res is u
        if got == 24:
            if not (n == 3 and f.params[0].isPtrTo(True) and res is v):
                return False
            st = f.params[0].to()
            return st.isSlice() and f.params[1] is st.to().pointer(st.sliceMut()).maybe() and f.params[2] is u
        if got == 25:
            return n == 1 and f.params[0].isSlice() and res is u
        if got == 26:
            return n == 1 and f.params[0].isSlice() and res is f.params[0].to().pointer(f.params[0].sliceMut()).maybe()
        if got == 27:
            return n == 3 and f.params[0].isSlice() and f.params[1] is u and f.params[2] is u and res is f.params[0]
        if got == 28:
            return n == 2 and f.params[0].isSlice() and f.params[1] is u and res is f.params[0]
        if got == 29:
            return n == 1 and f.params[0].isSlice() and res is f.params[0]
        if got == 30:
            return n == 1 and f.params[0].isSlice() and not f.params[0].sliceMut() and res is f.params[0].to().iterOf_2()
        if got == 31:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1].isImmutBytes() and res is b
        if got == 32:
            return n == 2 and f.params[0].isImmutBytes() and self.isTypeInt(f.params[1], 1) and res is b
        if got == 33:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1].isImmutBytes() and res is b
        if got == 34:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1] is int_(4) and res is b
        if got == 35:
            return n == 1 and f.params[0].isImmutBytes() and res is u
        if got == 36:
            return n == 2 and self.isPtrToInt(f.params[0], 5, True) and f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[1].to() is f.params[0].to().to() and res is v
        if got == 37:
            return n == 2 and self.isPtrToInt(f.params[0], 5, True) and f.params[1] is f.params[0].to().to().iterOf(f.throws_) and res is v
        if got in (38, 39):
            return n == 1 and self.isPtrToInt(f.params[0], 5, False) and res is u
        if got == 40:
            return n == 1 and self.isPtrToInt(f.params[0], 5, False) and res.isSlice() and res.sliceMut() == f.params[0].changes and res.to() is f.params[0].to().to()
        if got == 41:
            return n == 3 and self.isPtrToInt(f.params[0], 5, False) and f.params[1] is u and f.params[2] is u and res.isSlice() and res.sliceMut() == f.params[0].changes and res.to() is f.params[0].to().to()
        if got == 42:
            return n == 2 and self.isPtrToInt(f.params[0], 5, False) and f.params[1] is u and res.kind == 6 and res.changes == f.params[0].changes and res.to() is f.params[0].to().to()
        if got == 43:
            return n == 2 and self.isPtrToInt(f.params[0], 5, True) and f.params[1] is f.params[0].to().to() and res is v
        if got == 44:
            return n == 1 and self.isPtrToInt(f.params[0], 5, True) and res is f.params[0].to().to().maybe()
        if got == 45:
            if not (n == 2 and self.isPtrToInt(f.params[0], 5, True) and res is v):
                return False
            elem = f.params[0].to().to()
            return f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[1].to() is elem or elem is int_(4) and self.isTypeInt(f.params[1], 1)
        if got in (46, 47, 48):
            return n == 2 and self.isPtrToInt(f.params[0], 5, True) and f.params[1] is u and res is v
        if got == 49:
            return n == 1 and self.isPtrToInt(f.params[0], 5, True) and res is v
        if got == 50:
            return n == 1 and self.isPtrToInt(f.params[0], 5, True) and res is f.params[0].to().to().pointer(True)
        if got == 51:
            return n == 2 and self.isPtrToInt(f.params[0], 5, True) and f.params[0].to().to() is int_(4) and f.params[1] is u and res is int_(4).slice_(True)
        if got == 52:
            return n == 2 and self.isPtrToInt(f.params[0], 5, True) and f.params[0].to().to() is int_(4) and f.params[1] is u and res is v
        if got == 53:
            return n == 1 and self.isPtrToInt(f.params[0], 5, False) and res is f.params[0].to().to().iterOf_2()
        if got == 54:
            if not (n == 2 and self.isPtrToInt(f.params[0], 5, True) and res is v):
                return False
            elem = f.params[0].to().to()
            return f.params[1] is b.function([elem.pointer(False)], False)
        if got == 61:
            return n == 1 and self.isMapPtr(f.params[0], True) and res is v
        if got == 55:
            return n == 1 and self.isMapPtr(f.params[0], False) and res is u
        if got == 56:
            return n == 2 and self.isMapPtr(f.params[0], False) and res is b
        if got == 57:
            return n == 2 and self.isMapPtr(f.params[0], False) and res is f.params[0].to().of[1].maybe()
        if got == 58:
            return n == 2 and self.isMapPtr(f.params[0], False) and res is f.params[0].to().of[1].pointer(f.params[0].changes).maybe()
        if got == 59:
            return n == 3 and self.isMapPtr(f.params[0], True) and f.params[1] is f.params[0].to().of[0] and f.params[2] is f.params[0].to().of[1] and res is v
        if got == 60:
            return n == 2 and self.isMapPtr(f.params[0], True) and res is b
        if got == 62:
            if not (n == 1 and self.isMapPtr(f.params[0], False)):
                return False
            mt = f.params[0].to()
            return res is compound(9, b'', [mt.of[0], mt.of[1]]).iterOf_2()
        if got == 69:
            return n == 1 and self.isSetPtr(f.params[0], True) and res is v
        if got == 63:
            return n == 2 and self.isSetPtr(f.params[0], True) and f.params[1].isSlice() and not f.params[1].sliceMut() and f.params[1].to() is f.params[0].to().to() and res is v
        if got == 64:
            return n == 2 and self.isSetPtr(f.params[0], True) and f.params[1] is f.params[0].to().to().iterOf(f.throws_) and res is v
        if got == 65:
            return n == 1 and self.isSetPtr(f.params[0], False) and res is u
        if got == 66:
            return n == 2 and self.isSetPtr(f.params[0], False) and res is b
        if got == 67:
            return n == 2 and self.isSetPtr(f.params[0], True) and f.params[1] is f.params[0].to().to() and res is v
        if got == 68:
            return n == 2 and self.isSetPtr(f.params[0], True) and res is b
        if got == 70:
            return n == 1 and self.isPtrToInt(f.params[0], 8, False) and res is f.params[0].to().to().iterOf_2()
        if got in (71, 72, 74, 75, 76):
            return n == 2 and f.params[0].kind == 11 and f.params[1] is f.params[0] and res is f.params[0]
        if got == 77:
            if n != 2 or f.params[1] is not f.params[0] or res is not boolean():
                return False
            a0 = f.params[0]
            return a0.kind == 0 or a0 is boolean() or a0.kind == 12 or a0.kind == 6 and a0.to().kind == 11 or a0.kind == 7 and a0.to().kind == 6 and a0.to().to().kind == 11
        if got == 78:
            if n != 2 or f.params[1] is not f.params[0] or res is not int_(2):
                return False
            a0 = f.params[0]
            return a0.kind in (0, 12)
        if got == 73:
            return n == 1 and (f.params[0] is int_(6) or f.params[0] is int_(7)) and res is u
        if got == 79:
            return (n == 1 or n == 2 and f.params[1] is f.params[0]) and (f.params[0].kind == 11 or f.params[0] is u) and res is f.params[0].iterOf_2()
        if got == 80:
            return n == 4 and f.params[0].isImmutBytes() and f.params[1].kind == 10 and not f.params[1].throws_ and len(f.params[1].of) == 4 and f.params[1].of[0] is b and f.params[1].of[1] is int_(4) and f.params[1].of[2] is b and f.params[1].of[3].isImmutBytes() and f.params[2].isPtrTo(True) and f.params[2].to() is u and f.params[3].isPtrTo(True) and f.params[3].to() is u and res.kind == 7 and self.isTypeInt(res.to(), 1)
        if got == 81:
            return n == 2 and f.params[0].isImmutBytes() and f.params[1].kind == 10 and not f.params[1].throws_ and len(f.params[1].of) == 4 and f.params[1].of[0] is b and f.params[1].of[1] is int_(4) and f.params[1].of[2] is int_(4) and f.params[1].of[3].isImmutBytes() and res.kind == 7 and self.isTypeInt(res.to(), 1)
        if got == 82:
            return n == 4 and f.params[0].isSlice() and not f.params[0].sliceMut() and self.isTypeInt(f.params[0].to(), 1) and f.params[1].isImmutBytes() and self.isPtrToInt(f.params[2], 1, True) and self.isPtrToInt(f.params[3], 1, True) and res is int_(2)
        if got in (83, 86):
            return n == 2 and self.isTypeInt(f.params[0], 1) and self.isPtrToInt(f.params[1], 1, True) and res is int_(2)
        if got in (84, 88):
            return n == 1 and self.isTypeInt(f.params[0], 1) and res is b
        if got == 90:
            return n == 2 and self.isTypeInt(f.params[0], 1) and self.isPtrToInt(f.params[1], 1, True) and res is b
        if got == 89:
            return n == 2 and self.isTypeInt(f.params[0], 1) and self.isPtrToInt(f.params[1], 5, True) and self.isTypeInt(f.params[1].to().of[0], 1) and res is int_(2)
        if got in (85, 87):
            return n == 1 and self.isTypeInt(f.params[0], 1) and res is int_(2)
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
        if got == 93:
            return len(f.letters) == 1 and n == 1 and f.params[0].kind == 11 and self.isTypeInt(res, 92) and res.of[0] is f.params[0]
        if got == 94:
            return len(f.letters) == 1 and n == 1 and f.params[0] is not nothing() and f.params[0].kind != 11 and self.isTypeInt(res, 92) and res.of[0].kind == 11
        if f.letters:
            return False
        if got in (95, 96, 97):
            return n == 0 and res is basic(17)
        if got == 98:
            return n == 2 and f.params[0] is u and f.params[1] is u and res is basic(17)
        if got == 99:
            return n == 3 and f.params[0] is u and f.params[1] is u and f.params[2] is u and res is v
        if got == 100:
            return n == 2 and f.params[0] is int_(7) and f.params[1] is int_(7) and res is int_(7)
        if got == 101:
            return n == 2 and f.params[0] is int_(3) and f.params[1] is int_(3) and res is int_(3)
        if got in (103, 104):
            return n == 2 and f.params[0] is u and f.params[1] is int_(4).pointer(False).maybe() and res.isPtrTo(True)
        if got == 105:
            return n == 1 and f.params[0] is u and res is v
        if got == 106:
            return n == 1 and f.params[0].isPtrTo(False) and res is int_(4).pointer(True)
        if got == 107:
            return n == 2 and f.params[0] is int_(4).pointer(False) and f.params[1] is u and res is v
        if got == 108:
            return n == 6 and f.params[0].kind == 7 and f.params[0].to().isPtrTo(True) and f.params[1] is u and f.params[2] is u and f.params[3] is u and f.params[4] is u and f.params[5] is int_(4).pointer(False).maybe() and res is f.params[0]
        if got == 109:
            return n == 0 and res.isSlice() and not res.sliceMut() and self.isTypeInt(res.to(), 1)
        if got == 110:
            return n == 1 and f.params[0] is int_(2) and res is v
        if got == 112:
            return n == 0 and res is v
        return False

    def synthesizeErr(self, items):
        found = []
        for item in items:
            if item.is_.tag == 'struct_':
                rec = self.record(item.at.text)
                if (ename := rec.errorName) is not None:
                    eat = orElse_2(rec.errorAt, rec.at)
                    if rec.types:
                        raise Thrown_(Err.make(eat.error(b'@error is not of a generic type')))
                    if rec.intrinsic == 91:
                        raise Thrown_(Err.make(eat.error(b'@error is not of @intrinsic("err")')))
                    eat.atNamed(ename).isNamed()
                    kind_ = 5 if rec.isUnion else 4
                    srcT = compound(kind_, rec.name, [])
                    boxed = rec.intrinsic != 1
                    fieldT = srcT.pointer(False) if boxed else srcT
                    found.append(ErrorVariant(ename, eat, srcT, fieldT, boxed))
            elif item.is_.tag == 'alias':
                if not (alias := self.aliases.get(item.at.text)):
                    fatal(b'shiton: missing alias')
                if (ename := alias.errorName) is not None:
                    eat = orElse_2(alias.errorAt, alias.at)
                    if alias.types:
                        raise Thrown_(Err.make(eat.error(b'@error is not of a generic type')))
                    eat.atNamed(ename).isNamed()
                    none = []
                    srcT = self.aliased(alias, none, eat)
                    if srcT is nothing() or srcT.kind == 17:
                        raise Thrown_(Err.make(eat.error_2(b'@error is not of %', srcT.said())))
                    if (errRec := self.hookRecord(91)) and srcT.kind == 5 and srcT.name == errRec.name:
                        raise Thrown_(Err.make(eat.error(b'@error is not of @intrinsic("err")')))
                    boxed = srcT.isRecord() and self.typeIntrinsic(srcT) != 1
                    fieldT = srcT.pointer(False) if boxed else srcT
                    found.append(ErrorVariant(ename, eat, srcT, fieldT, boxed))
        if not (errRec := self.hookRecord(91)):
            if found:
                raise Thrown_(Err.make(found[0].at.error(b'@error requires @intrinsic("err") union Err')))
            return
        if not found:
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
                _t_54 = found[j - 1].copy()
                found[j].set(_t_54)
                j -= 1
            _t_55 = cur.copy()
            found[j].set(_t_55)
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
                _t_56 = found[j - 1].copy()
                found[j].set(_t_56)
                j -= 1
            _t_57 = lead
            found[0].set(_t_57)
        set_(self.errVariants, found.copy())
        for v in self.errVariants:
            errRec.fields.append(Column(v.at.atNamed(v.name), None, v.fieldT))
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
            self.function(visitItem.at, vf)

    def apart(self):
        for name, record in list(self.records.items()):
            for i in range(len(record.fields)):
                part = record.fields[i].name
                fns = orElse_2(self.functions.get(part.text), Fns())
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
        fns = self.constructFns()
        tNames = []
        tNames.append(b'T')
        tLetters = asLetters(tNames)
        if not (tType := tLetters.indexGet(b'T')):
            fatal(b'shiton: missing T letter')
        zero = Fn(name=b'construct', at=nowhere(b'construct'), result=nothing(), maker=2)
        zero.letters.append(b'T')
        zero.names.append(None)
        zero.params.append(tType.pointer(True))
        fns.of.append(zero)
        for _u_58, record in list(self.records.items()):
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
        if self.waiting or self.pending:
            fatal(b'shiton: pending left')

    def checkConst(self, body):
        k = Checker(p=self, letters=Letters())
        first = frameOf(b'const', nothing(), False)
        first.constBlock = True
        k.frames.append(first)
        acts = []
        k.block_(body, acts)

    def unthrown(self):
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

    def madeAs(self, name, to_):
        if isRaised(b'go'):
            return self.asGo(name)
        raise Thrown_(Err.make(placeOf(to_, 0).error(b'this compiler has no such output')))

    def asGo(self, name):
        g = Go(p=self)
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
        if (f := self.hookFn(112)) and f.instances:
            endName = g.function(f.instances[0])
        g.say(b'// ---- % ----', name)
        g.say_2(b'')
        g.say(b'func main() { run__(%) }', g.function(self.wayIn(name)))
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
            g.inits.append(filled_5(b'\t%()', [name_]))
        if (name_ := endName) is not None:
            g.inits.append(filled_5(b'\tatEnd__ = func() { %() }', [name_]))
        def _fn_59(o):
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
        return fmtStr(_fn_59)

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
            if len(f.params) == 2 and f.intrinsic != 77:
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
    _f = {'name': None, 'said': None, 'of': None}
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
        'known': None,
        'place': False,
        'changes': False,
        'escapes': False,
        'root': None,
        'throws_': False
    }
    _vals = {'is_': 0, 'of': 0}

    def truth(self):
        self.some()
        if self.t is boolean():
            return self
        if self.t.isNumeric() or self.t.kind == 7:
            made = kTruth().asValue(boolean(), self.at).with_(self)
            if n := self.known:
                made.known = num(not n.isZero())
            return made
        raise Thrown_(Err.make(self.at.error_2(b'a condition is a bool, a number or what may be none, not %', self.t.article())))

    def some(self):
        if self.t.kind == 17:
            raise Thrown_(Err.make(self.at.error(b'this gives nothing')))
        return self

    def with_(self, part):
        self.of.append(part)
        return self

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
                return kAddress().asValue(t.pointer(True), self.at).with_(self)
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
                return kSlice().asValue(s, self.at).with_(array_)
            if t.kind == 8 and self.canMaterialize():
                mat.v = 3 if of.sliceMut() else 2
                return kSlice().asValue(t.to().slice_(of.sliceMut()), self.at).with_(self)
            return None
        if t.kind == 6 and of.kind not in (6, 7):
            return self.behind(self.at)
        return self

    def address(self, at):
        if not self.place:
            raise Thrown_(Err.make(at.error(b'this is nowhere: name it, and then say where it is')))
        if (bits := self.is_.get('vBits')) is not None:
            raise Thrown_(Err.make(at.error_2(b'% is some bits: no pointer is to them', bits)))
        made = kAddress().asValue(self.t.pointer(self.changes), at).with_(self)
        if x := self.root:
            x.changed = True
            x.shared = True
        return made

    def canMaterialize(self):
        t = self.t
        if t.kind in (3, 7) or t.kind >= 11:
            return False
        return self.is_.tag != 'vBits' and self.is_.tag != 'vVariant' and self.is_.tag != 'vUntyped' and self.is_.tag != 'vMade'

    def behind(self, at):
        if self.t.kind == 7:
            raise Thrown_(Err.make(at.error_2(b'this is a %, which may be none: if x = ..., or an else', self.t.said())))
        if self.t.kind != 6:
            raise Thrown_(Err.make(at.error_2(b'a * is of a pointer, not of a %', self.t.said())))
        made = kDeref().asValue(self.t.to(), at).with_(self)
        made.place = True
        made.changes = self.t.changes
        return made

    def as_(self, t):
        return kAs().asValue(t, self.at).with_(self)

    def copied(self):
        made = Value(is_=self.is_.copy(), t=self.t, at=self.at, known=self.known, place=self.place, changes=self.changes, escapes=self.escapes, root=self.root, throws_=self.throws_)
        made.of.extend(self.of)
        return made

    def suits(self, t):
        if t.kind != 0:
            return False
        all_ = self.numbers()
        for n in all_.of:
            if not t.holds(n):
                return False
        if self.is_.tag == 'vBinary' and not self.known:
            return self.of[0].suits(t) and self.of[1].suits(t)
        return True

    def numbers(self):
        all_ = Vec_()
        if n := self.known:
            all_.of.append(n)
            return all_
        if (of := self.is_.get('vBinary')) is not None:
            a = self.of[0].numbers()
            b = self.of[1].numbers()
            for x in a.of:
                for y in b.of:
                    all_.of.append(folded(of, x, y, self.at, None))
            return all_
        for x in self.ways():
            got = x.numbers()
            all_.of.extend(got.of)
        return all_

    def ways(self):
        if (of := self.is_.get('vBlock')) and (label := of.label):
            for x in label.gives:
                if value := x.value:
                    yield value

    def numbered(self, t):
        if n := self.known:
            return n.constant(t, self.at)
        made = self.copied()
        made.t = t
        for i in range(len(made.of)):
            if made.of[i].t.kind == 12:
                made.of[i] = made.of[i].numbered(t)
        if (of := made.is_.get('vBlock')) and (label := of.label):
            for x in label.gives:
                if (val := x.value) and val.t.kind == 12:
                    x.value = val.numbered(t)
        return made

    def pendingOf(self):
        if self.t.kind != 18:
            return None
        if of := self.callOf():
            return of
        if self.is_.tag == 'vRaise' and (of := self.of[0].callOf()):
            return of
        return None

    def callOf(self):
        if call := self.is_.get('vCall'):
            return call
        return None

    def patchPending(self, t):
        self.t = t
        if self.is_.tag == 'vRaise':
            self.of[0].t = t

    def goes(self, t):
        s = self.t
        if s is t:
            return True
        if t.kind == 7 and (s.kind == 13 or self.goes(t.to())):
            return True
        if s.kind == 12:
            return self.suits(t)
        if s.kind == 0 and t.kind == 0 and s.widens(t):
            return True
        if s.kind == 14:
            if t.kind != 8 or t.count != len(self.of):
                return False
            for item in self.of:
                if not item.goes(t.to()):
                    return False
            return True
        return s.kind != 13 and s.relaxed_2(t, Letters())

    def callee(self):
        if self.is_.tag == 'vConstruct':
            return self.t.name
        if self.is_.tag == 'vNewConstruct':
            return self.t.to().name
        if of := self.callOf():
            return of.fn_.name
        if (of := self.is_.get('vThrough')) is not None:
            return of
        if of := self.is_.get('vCallOfC'):
            return of.name
        if of := self.is_.get('vLocal'):
            return of.name
        return b'this'

    def isNumber(self):
        return self.t.kind == 12

    def isConstant(self):
        is_ = self.is_
        if self.known is not None or is_.tag == 'vUnit' or is_.tag == 'vNull' or is_.tag == 'vText' or is_.tag == 'vEmbed' or is_.tag == 'vFunction' or is_.tag == 'vOfC':
            return True
        if is_.tag != 'vWhole' and is_.tag != 'vList' and is_.tag != 'vMake' and is_.tag != 'vTuple' and is_.tag != 'vAs' and is_.tag != 'vCast':
            return False
        for x in self.of:
            if not x.isConstant():
                return False
        return True

    def isYielding(self):
        if of := self.callOf():
            return of.fn_.yields
        return False

    def callee_(self):
        _got_60 = self.callOf()
        if _got_60 is None:
            fatal(b'shiton: a call of no function')
        return _got_60

    def stepTarget(self):
        if x := self.is_.get('vLocal'):
            return StepTarget(x, None)
        if (f := self.is_.get('vField')) is not None:
            if x := self.of[0].is_.get('vLocal'):
                return StepTarget(x, f)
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

    def numeric(self, at):
        self.some()
        if not self.t.isNumeric():
            raise Thrown_(Err.make(at.error_2(b'this is of numbers, not of %', self.t.article())))
        return self

    def items(self, at):
        t = self.t.to().pointer(self.changes)
        self.address(at)
        return kItems().asValue(t, at).with_(self)

    def later(self):
        return self.kLater().asValue(self.t.iterOf(self.throws_), self.at)

    def kLater(self):
        return Kind('vLater', self)

    def isFixed(self):
        is_ = self.is_
        if of := is_.get('vBlock'):
            if (label := of.label) and label.last:
                return False
            return True
        return self.known is not None or is_.tag == 'vUnit' or is_.tag == 'vNull' or is_.tag == 'vText' or is_.tag == 'vEmbed' or is_.tag == 'vFunction' or is_.tag == 'vSize' or is_.tag == 'vGot'

    def isPlain(self):
        return self.is_.tag == 'vCall' or self.is_.tag == 'vThrough'

    def hasTailVal(self):
        if self.is_.tag == 'vLambda':
            return False
        if (blk := self.is_.get('vBlock')) and hasTail(blk.body):
            return True
        for arg in self.of:
            if arg.hasTailVal():
                return True
        return False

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
            return self.known is not None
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


class Kind(Union_):
    _tag0 = 'vConst'
    _val0 = staticmethod(lambda: ())
    _vals = {'vOfC': 0, 'vPlaceOfC': 0, 'vMade': 0, 'vCallOfC': 0}

    def asValue(self, t, at):
        return Value(is_=self, t=t, at=at)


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
        if not self.fn_.letters and self.fn_.inferred:
            self.fn_.result = nothing()

    def blamed(self, e):
        if (at := self.at) and (error := e.get('wrong')) and self.letters.names:
            far = error.at.path == self.fn_.at.path and error.at.path != at.path
            by = error.at if far else at
            def _fn_61(o):
                o.out(error.text).out(b'\n    in ').out(self.fn_.name).out(b' of ')
                for i in range(len(self.letters.names)):
                    if i != 0:
                        o.out(b', ')
                    o.out(self.letters.names[i]).out(b' = ')
                    if t := self.letters.types[i]:
                        o.out_8(t)
                o.out(b', ').out(by.path).outChar(58).out_2(by.line).outChar(58).out_2(by.column)
            msg = fmtStr(_fn_61)
            return Err.make((at if far else error.at).error(msg))
        return e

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
        made.of.extend(v.of)
        return made

    def call(self, x):
        return self.kCall().asValue(self.result, x.at).with_(x)

    def given(self, i):
        names = self.fn_.names
        if not names or self.fn_.isSynthMaker():
            return self.vars_[i]
        if at := names[i]:
            for x in self.vars_:
                if x.name == at.text:
                    return x
        return None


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
        'intrinsic': 0,
        'instances': list
    }
    _vals = {'names': 0, 'letters': 0, 'params': 0, 'instances': 0}

    def isSynthMaker(self):
        return self.maker in (1, 2, 3)

    def said(self):
        def _fn_62(o):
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
        return fmtStr(_fn_62)

    def hasIntParam(self):
        for t in self.params:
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
        if not (error := e.get('wrong')):
            return e
        far = error.at.path == self.at.path and error.at.path != at.path
        by = error.at if far else at
        msg = fmtStr(lambda o: o.out(error.text).out(b'\n    in ').out(self.name).out(b', ').out(by.path).outChar(58).out_2(by.line).outChar(58).out_2(by.column))
        return Err.make((at if far else error.at).error(msg))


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
        return kAddress().asValue(self.t.pointer(True), at).with_(self.of(at))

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

    def hitOf(self):
        if s := self.is_.get('doAssign'):
            return s.hitOf()
        return None


class Do(Union_):
    _tag0 = 'doIf'
    _vals = {'doTail': 0, 'doThrow': 0, 'doLocal': 0, 'doAssign': 0, 'doChange': 0, 'doSay': 0}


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

    def kBlock(self):
        return Kind('vBlock', self)

    def allButLast(self):
        return part_(self.body, 0, len(self.body) - 1)

    def lastOf(self):
        if not (left := self.body[len(self.body) - 1].is_.get('doBreak')):
            fatal(b'shiton: a block whose last step does not leave it')
        _got_63 = left.value
        if _got_63 is None:
            fatal(b'shiton: a block that is left with nothing')
        return _got_63


class Label(Struct_):
    _f = {
        'id_': 0,
        'used': False,
        'last': False,
        'passed': False,
        'gives': list,
        'want': None,
        'called': None,
        'into': None,
        't': None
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
    _f = {'value': None}

    def asAct(self, at):
        return Act(at, Do('doReturn', self))


class DoTail(Struct_):
    _f = {'value': None}

    def asAct(self, at):
        return Act(at, Do('doTail', self))


class DoThrow(Struct_):
    _f = {'value': None}

    def asAct(self, at):
        return Act(at, Do('doThrow', self))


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
        if g.intrinsic != 111:
            return None
        if not (n := self.to.of[1].known):
            return None
        return n.size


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
        'cold': False
    }
    _vals = {'body': 0, 'then': 0}

    def asAct(self, at):
        return Act(at, Do('doOtherwise', self))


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
        if not f.letters:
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
        'frames': list
    }
    _vals = {'scopes': 0, 'labels': 0, 'ahead': 0, 'frames': 0}

    def value(self, e):
        return self.value_2(e, None, 0)

    def value_2(self, e, want, by):
        v = self.valued_Expr(e, e.at, want)
        mayPend = by in (3, 4)
        if v.pendingOf() is not None and (not mayPend or v.isYielding()):
            self.resolved(v)
        if v.isYielding():
            if by == 2:
                return v
            return v.later()
        if (of := v.callOf()) and of.fn_.autoThrows and of.state != 3:
            self.p.pendingThrows.append(PendingThrow(v, of, self.frame(), by in (1, 4), self.frame().deferred))
        if v.throws_ and by not in (1, 4):
            self.passes(v)
            return kRaise().asValue(v.t, v.at).with_(v)
        return v

    def valued_Expr(self, e, at, want):
        if x := e.is_.get('binary'):
            return self.valued_Binary(x, at, want)
        if x := e.is_.get('unary'):
            return self.valued_Unary(x, at, want)
        if x := e.is_.get('within'):
            return self.valued_Within(x, at, want)
        if x := e.is_.get('several'):
            return self.valued_Several(x, at, want)
        if x := e.is_.get('listed'):
            return self.valued_Listed(x, at, want)
        if x := e.is_.get('gather'):
            return self.valued_Gather(x, at, want)
        if x := e.is_.get('field'):
            return self.valued_Field(x, at, want)
        if x := e.is_.get('index'):
            return self.valued_Index(x, at, want)
        if x := e.is_.get('call'):
            return self.valued_Call(x, at, want)
        if x := e.is_.get('lambda'):
            return self.valued_Lambda(x, at, want)
        if x := e.is_.get('sizeOf'):
            return self.valued_SizeOf(x, at, want)
        if x := e.is_.get('whole'):
            return self.valued_Whole(x, at, want)
        if x := e.is_.get('name'):
            return self.valued_Name(x, at, want)
        if x := e.is_.get('literal'):
            return self.valued_Literal(x, at, want)
        if x := e.is_.get('giving'):
            return self.valued_Giving(x, at, want)
        if x := e.is_.get('make'):
            return self.valued_Make(x, at, want)
        fatal(b'sk: an Expr of none')

    def valued_Binary(self, e, at, _u_64):
        op = e.op
        if op in (b'and', b'or'):
            a = self.value(e.left).truth()
            b = self.value(e.right).truth()
            if (x := a.known) and (y := b.known):
                right = not x.isZero() and not y.isZero() if op == b'and' else not x.isZero() or not y.isZero()
                return num(right).constant(boolean(), at)
            return kLogic(op).asValue(boolean(), at).with_(a).with_(b)
        a = self.value(e.left).some()
        b = self.value(e.right).some()
        if bindsOf(op) == 4:
            return self.comparison(op, a, b, at)
        if a.t is boolean() and b.t is boolean() and op in (b'&', b'|', b'^'):
            if (x := a.known) and (y := b.known):
                return folded(op, x, y, at, None).constant(boolean(), at)
            return kBinary(op).asValue(boolean(), at).with_(a).with_(b)
        if op in (b'<<', b'>>'):
            return self.shift(op, a.numeric(at), b.numeric(at), at)
        two = self.peers(a, b, at)
        if (x := two.a.known) and (y := two.b.known):
            return at.worked(two.a.t, folded(op, x, y, at, two.a.t.typeKnown()))
        if op in (b'/', b'%'):
            if (y := two.b.known) and y.isZero():
                raise Thrown_(Err.make(at.error(b'a division by 0')))
            two = self.peers(self.settled(two.a), self.settled(two.b), at)
        return kBinary(op).asValue(two.a.t, at).with_(two.a).with_(two.b)

    def comparison(self, op, a, b, at):
        if op in (b'==', b'!='):
            res = self.chosen(b'same', at, [a, b], None, [])
            self.resolved(res)
            if res.isYielding():
                raise Thrown_(Err.make(at.error_2(b'a same() of % cannot yield', op)))
            if res.throws_:
                raise Thrown_(Err.make(at.error_2(b'a same() of % cannot throw', op)))
            if res.t is not boolean():
                raise Thrown_(Err.make(at.error_5(b'same() for % gives a %, and a bool is needed', [op, res.t.said()])))
            if op == b'==':
                return res
            made = kNot().asValue(boolean(), at).with_(res)
            if n := res.known:
                made.known = num(n.isZero())
            return made
        res = self.chosen(b'compare', at, [a, b], None, [])
        self.resolved(res)
        if res.isYielding():
            raise Thrown_(Err.make(at.error_2(b'a compare() of % cannot yield', op)))
        if res.throws_:
            raise Thrown_(Err.make(at.error_2(b'a compare() of % cannot throw', op)))
        if res.t is not int_(2):
            raise Thrown_(Err.make(at.error_5(b'compare() for % gives a %, and an i32 is needed', [op, res.t.said()])))
        if x := res.known:
            return num(isRight(op, x, num_2(0))).constant(boolean(), at)
        return kCompare(op).asValue(boolean(), at).with_(res).with_(num_2(0).constant(int_(2), at))

    def chosen(self, name, at, args, on, types):
        if name == b'construct':
            recName = None
            if v := on:
                first = v
            elif args:
                first = args[0]
            else:
                first = None
            if v := first:
                target = v.t.to() if v.t.kind == 6 else v.t
                if target.isRecord():
                    recName = target.name
            fns = self.p.constructOverloads(recName, at)
            return self.chosenFrom(name, at, fns, args, on, types)
        fns = orElse_2(self.p.functions.get(name), Fns())
        return self.chosenFrom(name, at, fns, args, on, types)

    def chosenFrom(self, name, at, fns, args, on, types):
        one_ = self.choice(name, at, fns, args, on, types)
        f = one_.f
        self.sure(f, one_.letters, at)
        if f.maker == 2:
            selfT = one_.values[0].t.to()
            self.p.sound(selfT, at)
            self.p.zeroed(selfT, at, name)
        if f.hasIntParam() and not f.foreign:
            return self.inlineIntCall(f, one_, at)
        if f.intrinsic == 77:
            if (x := one_.values[0].known) and (y := one_.values[1].known):
                return num(x.same(y)).constant(boolean(), at)
            if f.params[0].kind == 12:
                return self.chosen(b'same', at, [self.concrete(one_.values[0]), self.concrete(one_.values[1])], None, [])
        if f.intrinsic == 78:
            if (x := one_.values[0].known) and (y := one_.values[1].known):
                if x.isLess(y):
                    res = signed(True, 1)
                elif y.isLess(x):
                    res = num_2(1)
                else:
                    res = num_2(0)
                return res.constant(int_(2), at)
            if f.params[0].kind == 12:
                return self.chosen(b'compare', at, [self.concrete(one_.values[0]), self.concrete(one_.values[1])], None, [])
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
        if f.intrinsic in (74, 75, 76) and (x := one_.values[0].known) and (y := one_.values[1].known):
            if f.intrinsic == 74:
                op = b'+'
            elif f.intrinsic == 75:
                op = b'-'
            else:
                op = b'*'
            return result.wrapped(folded(op, x, y, at, None)).constant(result, at)
        made = instance.kCall().asValue(result, at)
        made.of.extend(one_.values)
        made.throws_ = instance.throws_
        return made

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
        if count != 1:
            self.unchosen(name, at, all_, on is not None, len(types) != 0, fit, fns)
        if not (got := best):
            fatal(b'shiton: no function was chosen')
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
            given_.append(self.given_2(v, t, v.at, got.f.maker == 1))
        return Choice(f=got.f, letters=got.letters, values=given_, materialize=0, recvRank=0, convRank=0)

    def fitting(self, fns, args, types, allowOn, to_):
        for f in fns.of:
            if len(args) == len(f.params) and len(types) <= len(f.letters):
                if one_ := self.fits(f, args, types, False):
                    to_.append(one_)
                elif allowOn and (one_ := self.fits(f, args, types, True)):
                    to_.append(one_)

    def fits(self, f, args, types, on):
        values = []
        values.extend(args)
        mat = Box_(0)
        recvRank = 0
        if on:
            first_ = args[0].received(f.params[0], mat)
            _got_65 = first_
            if _got_65 is None:
                return None
            values[0] = _got_65
            if mat.v != 0:
                recvRank = 2
            elif values[0] is not args[0]:
                recvRank = 1
            else:
                recvRank = 0
        letters = Letters()
        names = []
        for i in range(len(types)):
            letters.indexPut(f.letters[i], types[i])
            names.append(f.letters[i])
        for i in range(len(values)):
            of = f.params[i]
            if (of.kind == 6 or of.isSlice()) and values[i].is_.tag != 'vMade':
                for name in of.lettersOf():
                    names.append(name)
        widen = f.maker == 1
        for i in range(len(values)):
            if not self.matches(values[i], f.params[i], letters, names, widen):
                return None
        for t in letters.types:
            if not t:
                return None
        for name in f.letters:
            if not letters.has(name):
                said_ = False
                for i in range(len(values)):
                    if values[i].is_.tag == 'vUntyped':
                        said_ = said_ or f.params[i].says(name)
                if not said_:
                    return None
        for i in range(len(letters.types)):
            if (t := letters.types[i]) and t.kind == 12:
                letters.types[i] = int_(2)
        for i in range(len(values)):
            v = values[i]
            if v.t.kind in (12, 13, 14) and f.params[i].kind != 12:
                paramT = f.params[i].replaced(letters)
                if not self.matches(v, paramT, letters, names, widen):
                    return None
        convRank = 0
        for i in range(len(values)):
            argT = values[i].t
            paramT = f.params[i].replaced(letters)
            if argT.kind == 8 and paramT.there().isSlice():
                convRank += 1
            if argT.kind == 12 and f.params[i].kind != 12:
                convRank += 1
            if argT.kind == 13 and f.params[i].kind != 13:
                convRank += 1
            if argT.kind not in (7, 13) and paramT.kind == 7:
                convRank += 1
        return Choice(f=f, letters=letters, values=values.copy(), materialize=mat.v, recvRank=recvRank, convRank=convRank)

    def matches(self, v, of, letters, said_, widen):
        t = v.t
        if made := v.is_.get('vMade'):
            if x := made.of:
                return x.unified(of.to(), letters)
            return True
        if e := v.is_.get('vUntyped'):
            return self.takes(v, e, of, letters)
        if (lam := v.is_.get('vLambda')) and lam.gather and (item := t.iterated()) and item.kind == 12:
            if t.throws_ != of.throws_:
                return False
            if not (to_ := of.iterated()):
                return False
            if not (puts := lam.puts):
                fatal(b'shiton: a for that gives nothing')
            return self.matches(puts.value, to_, letters, None, widen)
        if of.kind == 7 and t.kind in (12, 14):
            return self.matches(v, of.to(), letters, None, widen)
        if of.kind == 11:
            was = letters.indexGet(of.name)
            if x := was:
                settled = x.kind != 12
            else:
                settled = False
            if t.kind in (12, 13, 14, 15):
                if (x := was) and settled:
                    return self.fitted(v, x, widen) is not None
                is_ = t.kind == 12 and (was is not None or not letters.has(of.name))
                letters.indexPut(of.name, None)
                if is_:
                    letters.indexPut(of.name, t)
                return True
            if not settled and (was is not None or not letters.has(of.name)):
                letters.indexPut(of.name, t)
                return True
            if was is None:
                letters.indexPut(of.name, t)
                return True
            if (x := was) and (names := said_) is not None and says(names, of.name) and t.relaxed_2(x, Letters()):
                return True
        if t.kind == 12:
            if of.kind == 12:
                return True
            return v.suits(of)
        if t.kind == 13:
            return of.kind in (7, 13)
        if t.kind == 14:
            array_ = of.kind == 8 and of.count == len(v.of)
            if not array_ and (not of.isSlice() or of.sliceMut()):
                return False
            for item in v.of:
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
            if to_.isSlice() and (not to_.sliceMut() or v.changes) and t.to().unified(to_.to(), letters):
                return True
        return t.relaxed_2(of, letters)

    def takes(self, v, e, to_, letters):
        of = to_.there()
        says_ = self.saysOf(e)
        count = len(says_.types)
        if of.kind == 11:
            if (t := letters.indexGet(of.name)) and t.kind != 12:
                return self.takes(v, e, t, letters)
            all_ = []
            for x in says_.types:
                if t := x:
                    all_.append(t)
            if len(all_) < count:
                return False
            t = all_[0].function(rest_(all_, 1), e.head.throws_)
            asVal = kAs().asValue(t, v.at)
            return self.matches_2(asVal, of, letters, None)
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
            result = self.p.typeOf_2(shape, self.letters)
        all_.types.append(result)
        for param in e.head.params:
            t = None
            if shape := None if param.of is None else param.of.copy():
                t = self.p.typeOf_2(shape, self.letters)
            all_.types.append(t)
        return all_

    def matches_2(self, v, of, letters, said_):
        return self.matches(v, of, letters, said_, False)

    def fitted(self, v, t, widen):
        s = v.t
        if s is t:
            return v.some()
        if v.is_.tag == 'vMade':
            return v
        if t.kind == 7 and t.maybes() > s.maybes() and s.kind not in (13, 15):
            got_ = self.fitted(v, t.to(), widen)
            if not (got := got_):
                return None
            return got.as_(t)
        if (of := v.is_.get('vLambda')) and of.gather and (item := t.iterated()):
            if s.throws_ != t.throws_:
                return None
            if not (puts := of.puts):
                fatal(b'shiton: a for that gives nothing')
            got_ = self.fitted(puts.value, item, widen)
            if not (got := got_):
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
        if of := v.is_.get('vUntyped'):
            to_ = t.there()
            if to_.isFnOfC():
                raise Thrown_(Err.make(v.at.error(b'C is given a function of a name')))
            if to_.isOpen() or not self.takes(v, of, to_, Letters()):
                return None
            got = self.lambda_(v, of, to_.takes(), to_.to(), to_.throws_)
            if got.is_.tag == 'vLambda' and t is not to_:
                return got.as_(t)
            made = got.copied()
            made.t = t
            return made
        if (of := v.is_.get('vNamed')) is not None:
            return self.nameFitted(v, of, t)
        if v.is_.tag == 'vOfC' and s.count == 0 and s.to().function(s.takes(), False) is t.there():
            made = v.copied()
            made.t = t
            return made
        if s.kind == 0 and t.kind == 0:
            if not widen or not s.widens(t):
                return None
            if n := v.known:
                return n.constant(t, v.at)
            return kWiden().asValue(t, v.at).with_(v)
        if s.kind == 8 and v.place:
            to_ = t.there()
            if to_.isSlice() and (not to_.sliceMut() or v.changes) and s.to() is to_.to():
                v.address(v.at)
                sl = kSlice().asValue(to_, v.at).with_(v)
                return sl.as_(t)
        if s.relaxed_2(t, Letters()):
            return v.as_(t)
        return None

    def listFitted(self, v, t, widen):
        if t.isSlice() and not t.sliceMut():
            of_ = self.fitted(v, t.to().array(len(v.of)), widen)
            if not (of := of_):
                return None
            return kListed().asValue(t, v.at).with_(of)
        if t.kind != 8 or t.count != len(v.of):
            return None
        made = kList().asValue(t, v.at)
        for item in v.of:
            got_ = self.fitted(item, t.to(), widen)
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
        if given_.kind in (13, 14):
            raise Thrown_(Err.make(at.error_5(b'which type is % of? Say it, % = T(...)', [name, name])))
        if given_.kind == 17:
            raise Thrown_(Err.make(at.error_2(b'this gives nothing to name %', name)))
        t = int_(2) if given_.kind == 12 else given_
        self.p.sound(t, at)
        self.count += 1
        made = variable(name, t, at, self.depth())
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
        _t_67 = step_
        def _fn_66(s, e):
            if (of := e) and (name := of.is_.get('name')) and (x := self.find(name.name)):
                if not x.read:
                    unread.append(x)
                x.read = True
            if (of := s) and (left := of.is_.get('break_')) and (label := self.labelOf(left.name)):
                label.passed = True
            return 0
        _t_67.walk(_fn_66)
        at = step_.at
        for x in unread:
            if not x.param and x.global_ is None:
                to_.append(DoSay(x.kLocal().asValue(x.t, at)).asAct(at))

    def covers(self, s, to_):
        if not (cv := G.COVERING):
            return
        if (id_ := cv.ids.get(s.first)) is None:
            return
        if not (g := self.p.hookGlobal(111)):
            return
        at = s.first
        all_ = g.kGlobal().asValue(self.p.knownGlobal(g), at)
        all_.place = True
        all_.changes = True
        place = self.indexed(all_, num_1(id_).constant(basic(12), at), at, at)
        one_ = self.given(num_2(1).constant(basic(12), at), place.t, at)
        to_.append(DoAssign(place, one_).asAct(at))

    def value_3(self, e, want):
        return self.value_2(e, want, 0)

    def functionOf(self, v):
        if (name := v.is_.get('vNamed')) is None:
            return v
        fns = orElse_2(self.p.functions.get(name), Fns())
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

    def wholeOf(self, t, body):
        if not (x := self.of):
            return
        maybeLacks = self.p.lacks(t)
        if (lacks_ := maybeLacks) is None:
            return
        f = x.fn_
        if not (first := f.names[0]):
            return
        name = first.text
        fields = self.p.fieldsOf(t)
        left = []
        if t.kind == 5:
            if fields.names:
                left.append(fields.names[0])
        else:
            for i in range(len(fields.names)):
                if self.p.lacks(fields.types[i]) is not None:
                    left.append(fields.names[i])
        if not left:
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
            if not frame.yields:
                raise Thrown_(Err.make(at.error_5(b'% says what it yields: fn %(...) -> T', [frame.name, frame.name])))
            values = []
            for y in frame.yields:
                values.append(y.value)
            t = at.agreedValues(values, b'this function yields', b'which type is null of here? Say it: -> ?T', b'-> T', False)
            if t.kind == 12:
                t = int_(2)
            if t is nothing() or t is basic(17):
                raise Thrown_(Err.make(at.error_5(b'% says what it yields: fn %(...) -> T', [frame.name, frame.name])))
            for y in frame.yields:
                y.value = self.given(y.value, t, y.value.at)
            self.p.sound(t, at)
            return t
        if not frame.returns and not frame.tails:
            if frame.autoThrows and frame.bare is None:
                return basic(17)
            return nothing()
        values = []
        for r in frame.returns:
            if v := r.value:
                values.append(v)
        for tl in frame.tails:
            values.append(tl.value)
        t = at.agreedValues(values, b'this function gives', b'which type is null of here? Say it: -> ?T', b'-> T', False)
        if t.kind == 12:
            t = int_(2)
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
        return self.given_2(v, t, at, True)

    def given_2(self, v, t, at, widen):
        v.some()
        got_ = self.fitted(v, t, widen)
        _got_68 = got_
        if _got_68 is None:
            raise Thrown_(Err.make(at.error(self.misfit(v, t))))
        return _got_68

    def misfit(self, v, t):
        s = v.t
        if s.kind == 12 and t.kind == 0:
            return filled_5(b'% is no %', [v.numbers().leastOut(t).said(), t.said()])
        if s.kind == 0 and t.kind == 0:
            return filled_5(b'this is a %, and a % is needed: say %(...)', [s.said(), t.said(), t.said()])
        if s.kind == 7 and t is s.to():
            return filled([b'this is a %, which may be none, and a % is needed: if x = ', b'..., or an else'], [s.said(), t.said()])
        if of := v.is_.get('vUntyped'):
            return filled_5(b'this is %, and a % is needed', [self.saidOf(of), t.said()])
        if (of := v.is_.get('vNamed')) is not None and t.there().kind == 10 and (fns := self.p.functions.get(of)):
            for f in fns.of:
                if f.unsafe_:
                    return filled_2(b'% is @unsafe: wrap it in a fn(...) with unsafe', of)
        return filled_5(b'this is %, and a % is needed', [s.article(), t.said()])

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
                f.out(b': ').out_8(self.p.typeOf_2(shape, self.letters))
        f.out(b') throws' if of.head.throws_ else b')')
        if shape := None if of.head.result is None else of.head.result.copy():
            f.out(b' -> ').out_8(self.p.typeOf_2(shape, self.letters))
        return bytes(b)

    def concrete(self, v):
        if v.isNumber():
            return self.given(v, int_(2), v.at)
        if (item := v.t.iterated()) and item.kind == 12:
            return self.given(v, int_(2).iterOf(v.t.throws_), v.at)
        if of := v.is_.get('vUntyped'):
            return self.unplaced(v, of)
        if v.t.kind == 14:
            return self.listConcrete(v)
        if v.t.kind in (13, 15):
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
        if not v.of:
            raise Thrown_(Err.make(v.at.error(b'an empty list has no type here')))
        types = []
        for item in v.of:
            there_ = False
            for t in types:
                there_ = there_ or t is item.t
            if not there_:
                types.append(item.t)
        if len(types) == 1 and types[0].kind == 12:
            return self.given(v, int_(2).array(len(v.of)), v.at)
        if len(types) == 1 and types[0].kind == 14:
            first = self.listConcrete(v.of[0])
            return self.given(v, first.t.array(len(v.of)), v.at)
        ways_ = []
        for t in types:
            if t.kind not in (12, 13, 14, 15, 16):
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
        def _fn_69(f):
            for i in range(len(types)):
                if i != 0:
                    f.out(b' and ')
                f.out(types[i].article())
        parts = fmtStr(_fn_69)
        raise Thrown_(Err.make(v.at.error_2(b'this list has %: of which type is it?', parts)))

    def leave(self):
        if not (scope := pop_(self.scopes)):
            return
        for x in scope.of:
            if not x.read and not x.param:
                raise Thrown_(Err.make(x.at.error_2(b'% is never read', x.name)))

    def indexed(self, v, index, indexAt, at):
        t = v.t
        if t.kind == 8:
            i = self.given(index, int_(6), indexAt)
            if (n := i.known) and compare_3(n.size, t.count) >= 0:
                raise Thrown_(Err.make(indexAt.error_5(b'% of %', [n.said(), num_1(t.count).said()])))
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
            raise Thrown_(Err.make(at.error_2(b'this is a %, which may be none: if x = ..., or an else', t.said())))
        fns = Fns()
        if ats := self.p.functions.get(b'indexAt'):
            fns.of.extend(ats.of)
        if gets := self.p.functions.get(b'indexGet'):
            fns.of.extend(gets.of)
        if not fns.of:
            raise Thrown_(Err.make(at.error_2(b'a % has no index', t.said())))
        got = self.chosenFrom(b'index', at, fns, [index], v, [])
        self.resolved(got)
        if (by := got.callOf()) and by.fn_.name == b'indexAt':
            if got.isYielding() or got.throws_:
                raise Thrown_(Err.make(at.error_9([b'an indexAt() of an index gives a pointer: it yields ', b'nothing and throws nothing'])))
            return got.behind(at)
        if got.t is nothing():
            raise Thrown_(Err.make(at.error(b'an indexGet() of an index gives a value')))
        return got

    def resolved(self, v):
        if of := v.pendingOf():
            raise Thrown_(Err.make(v.at.error_2(b'% calls itself: say its return type, -> T', of.fn_.name)))

    def step__Step(self, s, at):
        if x := s.is_.get('if_'):
            return self.step__If(x, at)
        if x := s.is_.get('for_'):
            return self.step__For(x, at)
        if x := s.is_.get('loop_'):
            return self.step__Loop(x, at)
        if x := s.is_.get('stepping'):
            return self.step__Stepping(x, at)
        if x := s.is_.get('block_'):
            return self.step__Block(x, at)
        if x := s.is_.get('defer_'):
            return self.step__Deferred(x, at)
        if x := s.is_.get('unsafe_'):
            return self.step__Unsafe(x, at)
        if x := s.is_.get('break_'):
            return self.step__Break(x, at)
        if x := s.is_.get('yield_'):
            return self.step__Yield(x, at)
        if x := s.is_.get('return_'):
            return self.step__Return(x, at)
        if x := s.is_.get('tail_'):
            return self.step__Tail(x, at)
        if x := s.is_.get('throw_'):
            return self.step__Throw(x, at)
        if x := s.is_.get('const_'):
            return self.step__Const(x, at)
        if x := s.is_.get('names_'):
            return self.step__Names(x, at)
        if x := s.is_.get('assign_'):
            return self.step__Assign(x, at)
        if x := s.is_.get('say_'):
            return self.step__Say(x, at)
        if x := s.is_.get('otherwise_'):
            return self.step__Otherwise(x, at)
        if x := s.is_.get('match_'):
            return self.step__Match(x, at)
        fatal(b'sk: a Step of none')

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
                    raise Thrown_(Err.make(s.test.at.error_5(b'an if asks for a ?T, and this is a %: %', [got.t.said(), got.callee_().fn_.said()])))
                v = got
            test = v
            x = self.fresh(name, v.t.to())
            named_ = x
            leaves = self.bound([x], s.body, then)
        else:
            test = test.truth()
            leaves = self.block_(s.body, then)
        if body := s.otherwise:
            others = self.block_(body, other)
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
                self.pass__Body(other, body)
            else:
                leaves = self.block_(other, body)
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
        v = self.value(e).truth()
        if not (n := v.known):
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
        return self.p.typeOf_2(named_, self.letters)

    def pass__Body(self, b, to_):
        for i in range(len(b.steps)):
            self.pass__Step(b.steps[i], to_)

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
        if of.t.kind == 14:
            for i in range(len(of.of)):
                if not of.of[i].isNumber() and of.of[i].t.kind != 13:
                    of.of[i] = self.concrete(of.of[i])
        if of.t.iterated():
            of = self.concrete(of)
        elif not of.isYielding():
            of = self.chosen(b'each', first, [], of, [])
            self.resolved(of)
            if not of.isYielding() and of.t.iterated() is None:
                if by := of.callOf():
                    what = by.fn_.said()
                else:
                    what = b''
                raise Thrown_(Err.make(first.error_2(b'% yields nothing', what)))
        if of.throws_ or of.t.iterated() is not None and of.t.throws_:
            self.passes(of)
        item = orElse_2(of.t.iterated(), of.t)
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

    def frame(self):
        return self.frames[len(self.frames) - 1]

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
            test = self.value(e).truth()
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
        if s.name == b'_' or not s.name:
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
        _got_70 = self.labelOf(s.name)
        if _got_70 is None:
            raise Thrown_(Err.make(at.error_2(b'no block % is around this', s.name)))
        return _got_70

    def give(self, label, of, at):
        v = of.some()
        if t := label.want:
            v = self.given(v, t, v.at)
        elif v.t.kind == 15:
            v = self.functionOf(v)
        elif v.t.kind not in (12, 13):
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
            v = self.value(s.value).some()
            if not v.isNumber():
                v = self.concrete(v)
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
        if v.t.kind == 15:
            v = self.functionOf(v)
        elif v.t.kind not in (12, 13):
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
            if not frame.result and not frame.bare:
                frame.bare = at
            if lbl := frame.inlineTo:
                lbl.used = True
                return Done(DoBreak(label=lbl, value=None).asAct(at), True)
            return Done(DoReturn(value=None).asAct(at), True)
        self.gives(at)
        by = 3 if frame.result is None and frame.named and frame.inlineTo is None else 0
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
        if lbl := frame.inlineTo:
            lbl.used = True
            if t := frame.result:
                got = self.given(v, t, v.at)
            else:
                g = v.some()
                if g.t.kind == 15:
                    g = self.functionOf(g)
                elif g.t.kind not in (12, 13):
                    g = self.concrete(g)
                got = g
            br = DoBreak(label=lbl, value=got)
            lbl.gives.append(br)
            return Done(br.asAct(at), True)
        if t := frame.result:
            got = self.given(v, t, v.at)
            return Done(DoReturn(value=got).asAct(at), True)
        if frame.autoThrows:
            if v.t.kind == 17:
                return Done(DoSay(v).asAct(at), True)
            if v.t is nothing():
                if not frame.bare:
                    frame.bare = at
                steps = []
                steps.append(DoSay(v).asAct(at))
                steps.append(DoReturn(value=None).asAct(at))
                return Done(DoBlock(name=b'_', label=None, body=steps).asAct(at), True)
        got = v.some()
        if got.t.kind == 15:
            got = self.functionOf(got)
        elif got.t.kind not in (12, 13, 18):
            got = self.concrete(got)
        made = DoReturn(value=got)
        frame.returns.append(made)
        return Done(made.asAct(at), True)

    def step__Tail(self, s, at):
        frame = self.frame()
        if frame.deferred:
            raise Thrown_(Err.make(at.error(b'a defer has no tail call')))
        if frame.constBlock:
            raise Thrown_(Err.make(at.error(b'a const block has no tail call')))
        if frame.gather:
            raise Thrown_(Err.make(at.error(b'what a for gives yields: no call is the last')))
        if frame.inlineTo is not None:
            raise Thrown_(Err.make(at.error(b'a function with an Int parameter has no tail call')))
        if frame.named:
            if not (x := self.of):
                fatal(b'shiton: a tail of nobody')
            if x.fn_.yields:
                raise Thrown_(Err.make(at.error_2(b'% yields: no call is the last', x.fn_.name)))
        by = 4 if frame.result is None and frame.named else 1
        v = self.value_2(s.value, None, by)
        if v.is_.tag != 'vCall' and v.is_.tag != 'vThrough':
            raise Thrown_(Err.make(at.error(b'tail is of a call')))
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

    def step__Throw(self, s, at):
        return self.throws_(self.value(s.value), at)

    def throws_(self, of, at):
        if self.frame().deferred:
            raise Thrown_(Err.make(at.error(b'a defer does not throw')))
        if not self.flies():
            raise Thrown_(Err.make(at.error_2(b'% does not say it throws', self.frame().name)))
        v = self.toThrown(of, self.p.thrownType(), of.at)
        return Done(DoThrow(v).asAct(at), True)

    def toThrown(self, of, want, at):
        if got := self.fitted(of, want, True):
            return got
        if want.isRecord():
            makers = self.p.constructOverloads(want.name, at)
            fns = Fns()
            for f in makers.of:
                if f.maker == 0 and not f.throws_:
                    fns.of.append(f)
            if fns.of:
                given_ = [kMade(want).asValue(want.pointer(True), at), of.some()]
                one_ = self.choice(want.name, at, fns, given_, None, [])
                got = self.p.instance(one_.f, one_.letters, at).kConstruct().asValue(want, at)
                got.of.extend(rest_(one_.values, 1))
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
        if v.t.kind == 14 or v.is_.tag == 'vUntyped':
            v = self.concrete(v)
        if not v.isConstant():
            raise Thrown_(Err.make(s.value.at.error(b"a const's value is one the compiler knows")))
        t = v.t
        if t.kind in (13, 14, 15):
            raise Thrown_(Err.make(s.name.error_5(b'which type is % of? Say it, const % = T(...)', [name, name])))
        self.p.sound(t, s.name)
        self.p.count += 1
        gname = filled_5(b'c%__%', [num_1(self.p.count).said(), name])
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
                v = self.functionOf(v) if v.t.kind == 15 else self.concrete(v)
                return self.new_(s.to.at, v.t, v).done()
            if name.name == b'_':
                v = self.concrete(self.value(e).some())
                return self.new_(s.to.at, v.t, v).done()
        if s.op == b'=':
            return self.assign(s.to, e, None, at)
        return self.compound(s.to, s.op, e, None, at)

    def isNew(self, name):
        return name != b'_' and not name.startswith(b'c.') and self.find(name) is None and name not in self.p.globals_

    def assign(self, to_, rhs, given_, at):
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
                    gotAt = self.chosen(b'indexAt', to_.at, [i], v, [])
                    self.resolved(gotAt)
                    if gotAt.isYielding() or gotAt.throws_:
                        raise Thrown_(Err.make(to_.at.error_9([b'an indexAt() of an index gives a pointer: it ', b'yields nothing and throws nothing'])))
                    placeExpr = gotAt.behind(to_.at)
                    while True:
                        if g := given_:
                            _gives_71 = g
                            break
                        elif e := rhs:
                            _gives_71 = self.value_3(e, placeExpr.t).some()
                            break
                        fatal(b'shiton: an assign of nothing')
                        break
                    val = _gives_71
                    putFit = self.indexFits(b'indexPut', [v, i, val])
                    if putFit:
                        both = []
                        both.extend(atFit)
                        both.extend(putFit)
                        self.unchosen(b'index', at, [v, i, val], True, False, both, Fns())
                    place = self.checkPlace(placeExpr, name, x, was, to_.at)
                    if e := rhs:
                        valAt = e.at
                    else:
                        valAt = at
                    return DoAssign(place, self.given(val, place.t, valAt)).asAct(at).done()
                while True:
                    if g := given_:
                        _gives_72 = g
                        break
                    elif e := rhs:
                        _gives_72 = self.value(e).some()
                        break
                    fatal(b'shiton: an assign of nothing')
                    break
                val = _gives_72
                putFit = self.indexFits(b'indexPut', [v, i, val])
                if putFit:
                    got = self.finishIndexCall(self.chosen(b'indexPut', at, [i, val], v, []), b'indexPut', at)
                    return Done(DoSay(got).asAct(at), got.t.kind == 17)
                all_ = Fns()
                if puts := self.p.functions.get(b'indexPut'):
                    all_.of.extend(puts.of)
                if ats := self.p.functions.get(b'indexAt'):
                    all_.of.extend(ats.of)
                if not all_.of:
                    raise Thrown_(Err.make(to_.at.error_2(b'a % has no index', t.said())))
                none = []
                self.unchosen(b'index', at, [v, i, val], True, False, none, all_)
            place = self.checkPlace(self.indexed(v, i, idx.index.at, to_.at), name, x, was, to_.at)
            while True:
                if g := given_:
                    _gives_73 = self.given(g, place.t, at)
                    break
                elif e := rhs:
                    _gives_73 = self.given(self.value_3(e, place.t), place.t, e.at)
                    break
                fatal(b'shiton: an assign of nothing')
                break
            val = _gives_73
            return DoAssign(place, val).asAct(at).done()
        place = self.target(to_)
        while True:
            if g := given_:
                _gives_74 = self.given(g, place.t, at)
                break
            elif e := rhs:
                _gives_74 = self.given(self.value_3(e, place.t), place.t, e.at)
                break
            fatal(b'shiton: an assign of nothing')
            break
        val = _gives_74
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
        if not fns:
            fns.extend(all_.of)
        if len(fns) == 1 and not typed_:
            self.misgiven(name, at, given_, on, fns[0])
        def _fn_75(o):
            first = True
            for v in given_:
                if v.is_.tag != 'vMade':
                    if not first:
                        o.out(b', ')
                    first = False
                    o.out_8(v.t)
        said_ = fmtStr(_fn_75)
        if not fit and len(fns) > 16:
            raise Thrown_(Err.make(at.error_5(b'no % takes (%)', [name, said_])))
        def _fn_76(o):
            for f in fns:
                o.out(b'\n    ').out(f.said())
        list_ = fmtStr(_fn_76)
        if fit:
            raise Thrown_(Err.make(at.error_5(b'each of these takes (%), and none is of less than the others%', [said_, list_])))
        raise Thrown_(Err.make(at.error_5(b'none of these takes (%)%', [said_, list_])))

    def misgiven(self, name, at, given_, on, f):
        if len(f.params) != len(given_):
            while True:
                if given_ and given_[0].is_.tag == 'vMade':
                    _gives_77 = 1
                    break
                _gives_77 = 0
                break
            more = _gives_77
            raise Thrown_(Err.make(at.error_5(b'% takes %, not %: %', [name, orElse_3(num_1(len(f.params)).plus(num_1(more).minus()), num_2(0)).said(), num_1(len(given_) - more).said(), f.said()])))
        letters = Letters()
        for i in range(len(given_)):
            v = given_[i]
            of = f.params[i]
            first = i == 0 and on
            asVal = v
            if first:
                mat = Box_(0)
                asIs = v.received(of, mat)
                _got_78 = asIs
                if _got_78 is None:
                    if v.place:
                        raise Thrown_(Err.make(at.error_8([b'% changes what it is of, and this is not to be ', b'changed: %'], [name, f.said()])))
                    raise Thrown_(Err.make(at.error_2(b'this is nowhere: name it, and then % it', name)))
                asVal = _got_78
            if first and v.t.kind == 7 and of.kind != 7:
                raise Thrown_(Err.make(at.error_2(b'this is a %, which may be none: if x = ..., or an else', v.t.said())))
            if not self.matches_2(asVal, of, letters, None):
                raise Thrown_(Err.make(v.at.error_5(b'%, by %', [self.misfit(asVal, of.replaced(letters)), f.said()])))

    def checkPlace(self, place, name, x, was, at):
        while True:
            if (of := x) and (root := place.root):
                _gives_79 = root is of
                break
            _gives_79 = False
            break
        own = _gives_79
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
            if (of := name) is not None and (own or not x):
                _gives_80 = of
                break
            _gives_80 = b'what is behind a *T, with no mut,'
            break
        what = _gives_80
        raise Thrown_(Err.make(at.error_2(b'% is not to be changed', what)))

    def finishIndexCall(self, got, opName, at):
        if got.isYielding():
            raise Thrown_(Err.make(at.error_2(b'an %() of an index yields nothing', opName)))
        if got.throws_:
            self.passes(got)
            got = kRaise().asValue(got.t, at).with_(got)
        if of := got.pendingOf():
            self.p.pending.append(PendingCall(got, of))
        return got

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

    def compound(self, to_, opText, rhsExpr, given_, at):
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
                _t_81 = len(atFit) == 0
                if _t_81:
                    tmp__17 = self.indexFits(b'indexGet', [v, i])
                    _t_81 = len(tmp__17) != 0
                if _t_81:
                    ahead = []
                    base = self.aside(v, ahead)
                    key = self.hoistVal(i, ahead)
                    got = self.chosen(b'indexGet', to_.at, [key], base, [])
                    self.resolved(got)
                    if got.t is nothing():
                        raise Thrown_(Err.make(to_.at.error(b'an indexGet() of an index gives a value')))
                    got = self.finishIndexCall(got, b'indexGet', to_.at)
                    got.numeric(at)
                    op = bytes(part_(opText, 0, len(opText) - 1))
                    shifts = op in (b'<<', b'>>')
                    want = None
                    if not shifts:
                        want = got.t
                    while True:
                        if g := given_:
                            _gives_82 = g.numeric(at)
                            break
                        elif re := rhsExpr:
                            _gives_82 = self.value_3(re, want).numeric(at)
                            break
                        fatal(b'shiton: a compound assign of nothing')
                        break
                    rhsRaw = _gives_82
                    rhs = self.concrete(rhsRaw) if shifts else self.given(rhsRaw, got.t, rhsRaw.at)
                    if n := rhs.known:
                        wrong_ = n.below or compare_3(n.size, got.t.count) >= 0 if shifts else n.isZero() and op in (b'/', b'%')
                        if wrong_:
                            raise Thrown_(Err.make(at.error_5(b'% % of a %', [opText, n.said(), got.t.said()])))
                    res = kBinary(op).asValue(got.t, at).with_(got).with_(rhs)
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
                if g := given_:
                    _gives_83 = g
                    break
                elif re := rhsExpr:
                    _gives_83 = self.value_3(re, want)
                    break
                fatal(b'shiton: a compound assign of nothing')
                break
            rhsVal = _gives_83
            return self.change(place, opText, rhsVal, at).done()
        place = self.target(to_)
        t = place.t
        want = None
        if opText not in (b'<<=', b'>>='):
            want = t
        while True:
            if g := given_:
                _gives_84 = g
                break
            elif re := rhsExpr:
                _gives_84 = self.value_3(re, want)
                break
            fatal(b'shiton: a compound assign of nothing')
            break
        rhsVal = _gives_84
        return self.change(place, opText, rhsVal, at).done()

    def aside(self, v, ahead):
        if v.throws_:
            t = self.p.errorOf(v.t)
            self.p.sound(t, v.at)
            of = kCaught().asValue(t, v.at).with_(v)
        elif v.is_.tag == 'vLocal':
            return v
        elif v.place:
            of = v.address(v.at)
        else:
            of = self.concrete(v)
        self.count += 1
        name = filled_2(b'asked__%', num_1(self.count).said())
        x = variable(name, of.t, v.at, self.depth())
        x.number = self.count
        ahead.append(DoLocal(x, of).asAct(v.at))
        got = x.kLocal().asValue(x.t, v.at)
        got.place = True
        got.changes = True
        got.root = x
        return got

    def hoistVal(self, v, ahead):
        if v.t.kind >= 12 or v.known is not None or v.is_.tag == 'vLocal':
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

    def change(self, place, op_, of, at):
        if (bits := place.is_.get('vBits')) is not None:
            raise Thrown_(Err.make(at.error_2(b'% is some bits: it is given what it is by =', bits)))
        place.numeric(at)
        t = place.t
        op = bytes(part_(op_, 0, len(op_) - 1))
        shifts = op in (b'<<', b'>>')
        v = of.numeric(at)
        v = self.concrete(v) if shifts else self.given(v, t, v.at)
        if n := v.known:
            wrong_ = n.below or compare_3(n.size, t.count) >= 0 if shifts else n.isZero() and op in (b'/', b'%')
            if wrong_:
                raise Thrown_(Err.make(at.error_5(b'% % of a %', [op_, n.said(), t.said()])))
        return DoChange(place, v, op).asAct(at)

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
        if v.is_.tag != 'vCall' and v.is_.tag != 'vCallOfC' and v.is_.tag != 'vThrough' and v.is_.tag != 'vRaise' and not inlinedCall:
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
            if not args[1].isString():
                raise Thrown_(Err.make(args[1].at.error(b"assert's message is a string")))
            msg = args[1].at.string()
        if not self.knows_2(args[0], b'assert'):
            if (text := msg) is not None:
                raise Thrown_(Err.make(at.error_2(b'assert failed: %', text)))
            raise Thrown_(Err.make(at.error(b'assert failed')))

    def step__Otherwise(self, s, _u_85):
        if not (e := s.of.valueOf()):
            fatal(b'shiton: an else of nothing')
        at = s.of.at
        v = self.value_2(e, None, 1)
        throws_ = v.throws_
        may = not throws_ and v.t.kind == 7
        ahead = []
        asked = v.some() if may else self.aside(v, ahead)
        test = asked if may else self.valueOf(asked, e.at)
        t = v.t if throws_ else test.t.there()
        made = DoOtherwise(value=test, got=kGot().asValue(t, v.at), cold=throws_)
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
        self.ahead.extend([_x.copy() for _x in ahead])
        if of := then:
            made.then = of.act.copy()
            return Done(made.asAct(at), of.leaves)
        self.afterElse(s, made)
        return made.asAct(at).done()

    def valueOf(self, x, at):
        got = self.chosen(b'value', at, [], x, [])
        self.resolved(got)
        if got.t.kind != 7 or got.throws_ or got.isYielding():
            raise Thrown_(Err.make(at.error_5(b'an else asks for a ?T, and this is a %: %', [got.t.said(), got.callee_().fn_.said()])))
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
            raise Thrown_(Err.make(at.error_2(b'an else asks for a value, and this is a %', got.callee_().fn_.said())))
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
                made.then = self.compound(x.to, x.op, None, got, of.at).act
                return
            if (name := x.to.is_.get('name')) and (name.name == b'_' or self.isNew(name.name)):
                made.then = self.new_(x.to.at, got.t, got)
                return
            made.then = self.assign(x.to, None, got, at).act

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
                test = test.truth()
                left = self.block_(arm.body, then)
            leaves = leaves and left
            arms.append(DoIf(named=named_, test=test, then=then.copy(), other=[]))
        for j in range(len(met)):
            if not met[j]:
                raise Thrown_(Err.make(at.error_5(b'a match has an arm for each of what a % has, and none is for %', [t.said(), fields.names[j]])))
        i = len(arms) - 1
        if s.arms[i].name is None:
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
        if not (to_ := fields.indexGet(name)):
            raise Thrown_(Err.make(at.error_5(b'a % has no %', [t.said(), name])))
        if self.p.isClosed(t, at):
            raise Thrown_(Err.make(at.error_5(b'% is what a % knows of its memory: only its file uses it', [name, t.said()])))
        isBits = False
        if layout := self.p.layout(t):
            if layout.hasOverlap(name):
                self.needUnsafe(filled_5(b'field % of %', [name, t.said()]), at)
            isBits = layout.hasBits(name)
        got = kBits(name).asValue(to_, at) if isBits else kField(name).asValue(to_, at)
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
        if not self.frames:
            return False
        return self.frames[len(self.frames) - 1].inUnsafe

    def nameFitted(self, v, name, t):
        to_ = t.there()
        if to_.kind != 10:
            return None
        asFn = to_.to().function(to_.takes(), to_.throws_)
        if not (fns := self.p.functions.get(name)):
            return None
        for f in fns.of:
            if not f.letters and not f.yields and not f.foreign and not f.unsafe_ and f.throws_ == asFn.throws_ and len(f.params) == len(asFn.takes()):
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
            if (t := letters.types[i]) and t.kind != 12:
                known_.indexPut(letters.names[i], t)
        fits_ = None
        count = 0
        fns = orElse_2(self.p.functions.get(name), Fns())
        for f in fns.of:
            if not f.letters and not f.yields and not f.foreign and not f.unsafe_ and not f.hasIntParam():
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

    def inferred(self, f, values, letters):
        for i in range(len(values)):
            if e := values[i].is_.get('vUntyped'):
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
        res = kSlice().asValue(on.t.to().slice_(kind_ == 3), on.at).with_(loc) if kind_ in (2, 3) else kAddress().asValue(on.t.pointer(True), on.at).with_(loc)
        label = newLabel(True, None)
        label.last = True
        brk = DoBreak(label=label, value=res)
        label.gives.append(brk)
        body = []
        body.append(DoLocal(tmp, on).asAct(on.at))
        body.append(brk.asAct(on.at))
        return DoBlock(name=b'block', label=label, body=body).kBlock().asValue(res.t, on.at)

    def sure(self, f, letters, at):
        if not f.foreign:
            return
        if f.intrinsic in (74, 75, 76):
            if (t := letters.types[0]) and t.kind != 0:
                raise Thrown_(Err.make(at.error_5(b'% takes integers, not %', [f.name, t.said()])))
            return
        if not intrinsicNeedsZero(f.intrinsic):
            return
        for i in range(len(letters.names)):
            if (t := letters.types[i]) and self.p.lacks(t) is not None and self.p.defaultCtor(t, at) is None:
                self.p.zeroed(t, at, filled_2(b'% makes zeros', f.name))

    def inlineIntCall(self, f, one_, at):
        if f.yields:
            raise Thrown_(Err.make(at.error(b'a function with an Int parameter cannot yield')))
        if f.throws_:
            raise Thrown_(Err.make(at.error(b'a function with an Int parameter cannot throw')))
        if self.p.inlineDepth >= 64:
            raise Thrown_(Err.make(at.error_2(b'compile-time inline of % is too deep', f.name)))
        self.p.inlineDepth += 1
        try:
            if not (of := f.of):
                fatal(b'shiton: Int fn has no body')
            if not (body := of.body):
                fatal(b'shiton: Int fn has no body')
            want = None
            if not f.inferred:
                w = f.result.replaced(one_.letters)
                self.p.sound(w, at)
                want = w
            sub = Checker(p=self.p, of=self.of, letters=one_.letters, count=self.count)
            if body.canDirectInline(f, one_.values):
                frame = frameOf(f.name, want, False)
                frame.named = True
                frame.inUnsafe = f.unsafe_
                sub.frames.append(frame)
                sub.enter()
                for i in range(len(f.names)):
                    if tok := f.names[i]:
                        val = one_.values[i]
                        if f.params[i].kind != 12 and val.place:
                            val = val.copied()
                            val.place = False
                            val.changes = False
                        v_ = variable(tok.text, val.t, tok, sub.depth())
                        v_.param = True
                        v_.fixed = True
                        v_.subst = val
                        sub.scopes[0].of.append(v_)
                if not (ret := body.steps[0].is_.get('return_')):
                    fatal(b'shiton: direct inline')
                if not (expr := None if ret.value is None else ret.value.copy()):
                    fatal(b'shiton: direct inline value')
                try:
                    got = sub.value_3(expr, want)
                except Thrown_ as _err_86:
                    e = _err_86.why
                    raise Thrown_(f.blamedInline(at, e))
                while True:
                    if t := want:
                        try:
                            _got_88 = sub.given(got, t, got.at)
                        except Thrown_ as _err_89:
                            e = _err_89.why
                            raise Thrown_(f.blamedInline(at, e))
                        else:
                            _gives_87 = _got_88
                            break
                    elif got.t.kind not in (12, 13):
                        try:
                            _got_90 = sub.concrete(got)
                        except Thrown_ as _err_91:
                            e = _err_91.why
                            raise Thrown_(f.blamedInline(at, e))
                        else:
                            _gives_87 = _got_90
                            break
                    else:
                        _gives_87 = got
                        break
                    break
                res = _gives_87
                self.count = sub.count
                self.ahead.extend([_x.copy() for _x in sub.ahead])
                self.coversCalled(body.steps[0])
                return res
            label = newLabel(False, want)
            frame = frameOf(f.name, want, False)
            frame.named = True
            frame.inUnsafe = f.unsafe_
            frame.inlineTo = label
            sub.frames.append(frame)
            sub.enter()
            acts = []
            for i in range(len(f.params)):
                if f.params[i].kind == 12:
                    if one_.values[i].known is None:
                        raise Thrown_(Err.make(one_.values[i].at.error(b'Int parameter needs a compile-time constant')))
                    if tok := f.names[i]:
                        v_ = variable(tok.text, one_.values[i].t, tok, sub.depth())
                        v_.param = True
                        v_.fixed = True
                        v_.subst = one_.values[i]
                        sub.scopes[0].of.append(v_)
                elif one_.values[i].known is not None and (f.names[i] is None or not body.paramIsMutated(orElse_2(f.names[i], at).text)):
                    if tok := f.names[i]:
                        v_ = variable(tok.text, one_.values[i].t, tok, sub.depth())
                        v_.param = True
                        v_.fixed = True
                        v_.subst = one_.values[i]
                        sub.scopes[0].of.append(v_)
                elif tok := f.names[i]:
                    t = f.params[i].replaced(one_.letters)
                    sub.p.sound(t, tok)
                    v_ = sub.declared(tok, t)
                    v_.param = True
                    v_.read = True
                    sub.frames[0].vars_.append(v_)
                    acts.append(DoLocal(v_, one_.values[i]).asAct(at))
                else:
                    acts.append(DoSay(one_.values[i]).asAct(at))
            try:
                leaves = sub.block_(body, acts)
            except Thrown_ as _err_92:
                e = _err_92.why
                raise Thrown_(f.blamedInline(at, e))
            self.count = sub.count
            for lv in sub.frames[0].vars_:
                if lv.name != b'_':
                    self.count += 1
                    lv.name = filled_5(b'%__%', [lv.name, num_1(self.count).said()])
                self.frame().vars_.append(lv)
            if t := want:
                if t is not nothing() and not leaves:
                    raise Thrown_(Err.make(f.at.error_5(b'% ends without a %', [f.name, t.said()])))
                resT = t
            elif not label.gives:
                resT = nothing()
            else:
                if not leaves:
                    raise Thrown_(Err.make(f.at.error_2(b'% can end without giving a value', f.name)))
                try:
                    t = at.agreed(label)
                except Thrown_ as _err_93:
                    e = _err_93.why
                    raise Thrown_(f.blamedInline(at, e))
                for br in label.gives:
                    if v := br.value:
                        while True:
                            if t.kind == 12:
                                _gives_94 = v
                                break
                            try:
                                _got_95 = sub.given(v, t, v.at)
                            except Thrown_ as _err_96:
                                e = _err_96.why
                                raise Thrown_(f.blamedInline(at, e))
                            else:
                                _gives_94 = _got_95
                                break
                            break
                        br.value = _gives_94
                resT = t
            kept = []
            for act in acts:
                noop = False
                if (blk := act.is_.get('doBlock')) and blk.label is None and not blk.body:
                    noop = True
                if not noop:
                    kept.append(act)
            set_(acts, kept.copy())
            self.coversCalled_2(acts, label)
            if len(acts) == 1 and (br := acts[0].is_.get('doBreak')) and br.label is label:
                if v := br.value:
                    return v
                return kUnit().asValue(nothing(), at)
            if not acts and resT is nothing():
                return kUnit().asValue(nothing(), at)
            if resT is nothing() and not leaves:
                if not label.used:
                    label.last = True
                acts.append(DoBreak(label=label, value=kUnit().asValue(nothing(), at)).asAct(at))
            made = DoBlock(name=f.name, label=label, body=acts.copy())
            return made.kBlock().asValue(resT, at)
        finally:
            self.p.inlineDepth -= 1

    def coversCalled(self, s):
        if not (cv := G.COVERING):
            return
        if self.of is not None:
            self.covers(s, self.ahead)
        elif (id_ := cv.ids.get(s.first)) is not None:
            cv.all_[id_].known = True

    def coversCalled_2(self, acts, label):
        if not (cv := G.COVERING):
            return
        hits = []
        rest = []
        for act in acts:
            if act.hitOf() is not None:
                hits.append(act.copy())
            else:
                rest.append(act.copy())
        if len(rest) > 1:
            return
        if len(rest) == 1:
            if not (br := rest[0].is_.get('doBreak')):
                return
            if br.label is not label:
                return
        if self.of is not None:
            self.ahead.extend([_x.copy() for _x in hits])
        else:
            for hit in hits:
                if (id_ := hit.hitOf()) is not None:
                    cv.all_[id_].known = True
        acts.clear()
        acts.extend([_x.copy() for _x in rest])

    def shift(self, op, a, b, at):
        if (x := a.known) and (y := b.known):
            return at.worked(a.t, folded(op, x, y, at, a.t.typeKnown()))
        if a.isNumber():
            raise Thrown_(Err.make(a.at.error(b'which type is shifted? Say it, u32(...)')))
        if (y := b.known) and (y.below or compare_3(y.size, a.t.count) >= 0):
            raise Thrown_(Err.make(at.error_5(b'a shift by % of a %', [y.said(), a.t.said()])))
        return kBinary(op).asValue(a.t, at).with_(a).with_(self.concrete(b))

    def peers(self, a, b, at):
        a.numeric(at)
        b.numeric(at)
        s = a.t
        t = b.t
        if s is t:
            return Pair(a, b)
        if a.isNumber() and not a.suits(t):
            raise Thrown_(Err.make(a.at.error_2(b'%, which it is with here', self.misfit(a, t))))
        if b.isNumber() and not b.suits(s):
            raise Thrown_(Err.make(b.at.error_2(b'%, which it is with here', self.misfit(b, s))))
        to_ = t if a.isNumber() or not b.isNumber() and s.widens(t) else s
        if not a.isNumber() and not b.isNumber() and (not s.widens(to_) or not t.widens(to_)):
            raise Thrown_(Err.make(at.error_8([b'a % and a %: neither has every value of the other. Say ', b'which it is, %(...)'], [s.said(), t.said(), s.said()])))
        return Pair(self.given(a, to_, a.at), self.given(b, to_, b.at))

    def settled(self, v):
        if v.isNumber() and not v.known:
            return self.concrete(v)
        return v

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
                    if (t := inner) and v.t.kind == 14 and t.kind == 8:
                        _gives_97 = self.given(v, t, at)
                        break
                    _gives_97 = self.concrete(v)
                    break
                v = _gives_97
                self.p.sound_2(v.t, at, False)
                return VNew().kNew().asValue(v.t.pointer(True), at).with_(v)
            return self.value(e.of).some().address(at)
        if e.op == b'not':
            v = self.value(e.of).truth()
            made = kNot().asValue(boolean(), at).with_(v)
            if n := v.known:
                made.known = num(n.isZero())
            return made
        v = self.settled(self.value(e.of).numeric(at))
        if e.op == b'-':
            if not v.isNumber() and not v.t.isSigned():
                raise Thrown_(Err.make(at.error_2(b'a % has no sign', v.t.said())))
            if n := v.known:
                return at.worked(v.t, n.minus())
            zero = num_2(0).constant(v.t, at)
            return kBinary(b'-').asValue(v.t, at).with_(zero).with_(v)
        if n := v.known:
            all_ = orElse_3(signed(True, 1).plus(n.minus()), num_2(0))
            if v.isNumber():
                return all_.constant(v.t, at)
            return v.t.wrapped(all_).constant(v.t, at)
        return kFlip().asValue(v.t, at).with_(v)

    def variantOrAddress(self, field, fieldAt, at):
        of = self.value(field.of).some()
        if of.t.kind == 5 or of.t.kind == 6 and of.t.to().kind == 5:
            raise Thrown_(Err.make(at.error(b'no pointer is to a variant of a union: read it by value')))
        return self.fieldOf(of, field.name, fieldAt).some().address(at)

    def newWhole(self, e, at):
        t = self.p.typeOf_2(e.of, self.letters)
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
            if not parts.of:
                self.p.zeroed(t, at, b'this is given no variant')
                return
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
            while True:
                if index := None if part.index is None else part.index.copy():
                    n = self.partAt(t, index, part.first)
                    one_.index = n
                    _gives_98 = t.to()
                    break
                _got_99 = fields.indexGet(part.name)
                if _got_99 is None:
                    raise Thrown_(Err.make(part.first.error_5(b'a % has no %', [t.said(), part.name])))
                _gives_98 = _got_99
                break
                break
            to_ = _gives_98
            for x in which:
                if x.name == one_.name and x.index == one_.index:
                    raise Thrown_(Err.make(part.first.error_2(b'% is said twice', one_.said())))
            which.append(one_.copy())
            v = self.value_3(part.value, to_)
            values.append(self.given(v, to_, part.value.at))
        for i in range(len(fields.names) if t.kind == 4 else t.count):
            one_ = Which(fields.names[i], 0) if t.kind == 4 else Which(b'', i)
            _out_100 = False
            while True:
                for x in which:
                    if x.name == one_.name and x.index == one_.index:
                        _out_100 = True
                        break
                if _out_100:
                    break
                of = fields.types[i] if t.kind == 4 else t.to()
                self.p.zeroed(of, at, filled_2(b'% is not said', one_.copy().said()))
                break

    def partAt(self, t, index, at):
        i = self.given(self.value(index), int_(6), index.at)
        if t.kind != 8:
            raise Thrown_(Err.make(at.error_2(b'a % has no index', t.said())))
        if (n := i.known) and compare_3(n.size, t.count) < 0:
            return n.size & 4294967295
        raise Thrown_(Err.make(at.error_2(b'which of the % is this? A number the compiler knows says', num_1(t.count).said())))

    def newMake(self, e, at):
        v = self.valued_Make(e, at, None)
        if v.is_.tag == 'vWhole':
            return VNew().kNew().asValue(v.t.pointer(True), at)
        return VNew().kNew().asValue(v.t.pointer(True), at).with_(v)

    def valued_Make(self, e, at, _u_101):
        t = self.p.typeOf_2(e.of, self.letters)
        if not e.args.of:
            return self.zeroValue(t, at)
        if len(e.args.of) == 1:
            self.p.sound_2(t, at, False)
            arg = e.args.of[0]
            return self.given(self.value_3(arg, t), t, arg.at)
        raise Thrown_(Err.make(at.error_2(b'no % is made so', t.said())))

    def zeroValue(self, t, at):
        if t.kind == 17:
            raise Thrown_(Err.make(at.error(b'nothing is a Never')))
        self.p.sound_2(t, at, False)
        self.p.zeroed(t, at, filled_5(b'%() is given no value', [t.said()]))
        if t is nothing():
            return kUnit().asValue(t, at)
        if t.kind in (0, 2):
            return num_2(0).constant(t, at)
        if t.kind == 7:
            return self.given(kNull().asValue(basic(13), at), t, at)
        return VWhole().kWhole().asValue(t, at)

    def isTypeCall(self, e, at):
        if e.on is not None:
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
        if not self.p.names.find(name, 4, 7, at):
            return False
        if got.group == 0:
            if ps := got.of.copy().indexGet(b'params'):
                return len(ps.mustArr()) > 0
            return False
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
            for name in fields.names:
                of.which.append(Which(name, 0))
            got = of.kNew().asValue(t.pointer(True), at)
            got.of.extend(made.of)
            return got
        if made.is_.tag == 'vWhole' or t is nothing():
            return VNew().kNew().asValue(t.pointer(True), at)
        return VNew().kNew().asValue(t.pointer(True), at).with_(made)

    def valued_Call(self, e, at, _u_102):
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
            if self.letters.indexGet(name) is not None:
                return self.makeOfType(self.saidIn(e, at), e.args, at)
            if name in p.globals_:
                return self.through(self.nameOf(name, at), e, at)
            if isOfLanguage(name):
                return self.ofLanguage(e, at)
            if t := G.PLAIN.get(name):
                if e.types:
                    raise Thrown_(Err.make(at.error_2(b'no % is made so', t.said())))
                if t.kind == 17 and not e.args.of:
                    raise Thrown_(Err.make(at.error(b'nothing is a Never')))
                if t.kind == 12:
                    raise Thrown_(Err.make(at.error(b'Int is only a compile-time parameter type')))
                if t.kind == 13:
                    if e.args.of:
                        raise Thrown_(Err.make(at.error(b'Null() takes nothing')))
                    return kNull().asValue(basic(13), at)
                return self.casting(e.args, t, at)
            if name in p.records or name in p.aliases or self.letters.indexGet(name) is not None:
                if (record := p.records.get(name)) and record.types and not e.types:
                    return self.madeOf(name, None, e.args, at)
                return self.makeOfType(self.saidIn(e, at), e.args, at)
        if name not in p.functions:
            raise Thrown_(Err.make(at.error_2(b'no function is named %', name)))
        types = []
        for i in range(len(e.types)):
            types.append(p.typeOf_2(e.types[i], self.letters))
        args = []
        for i in range(len(e.args.of)):
            args.append(self.value(e.args.of[i]).some())
        return self.chosen(name, at, args, on, types)

    def through(self, v, e, at):
        if v.t.kind == 7:
            raise Thrown_(Err.make(at.error_5(b'% may be none: if f = %, or an else', [e.name, e.name])))
        if v.t.kind != 10:
            raise Thrown_(Err.make(at.error_2(b'a % is not called', v.t.said())))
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
            made.of.append(self.given_2(self.value(arg), takes_[i], arg.at, False))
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
            return value.numeral().constant(basic(12), at)
        if (s := value.get('str')) is not None:
            return kText(s).asValue(self.p.strOf(at), at)
        n = value.numeral()
        if n.size != 0:
            self.needUnsafe(name, at)
        return kCast().asValue(t, at).with_(n.constant(int_(6), at))

    def callOfC(self, name, args, at):
        names = self.p.names
        got_ = names.find(name, 0, 1, at)
        if not (got := got_):
            names.none(name, at)
            return num_2(0).constant(nothing(), at)
        what = got.of.copy()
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
            for name_ in split(b'i32 u32 i64', 32):
                if (of := G.PLAIN.get(bytes(name_))) and v.suits(of):
                    return self.given(v, of, v.at)
            return self.given(v, int_(7), v.at)
        if t.kind == 13:
            return self.given(v, int_(4).pointer(False).maybe(), v.at)
        if t.kind == 6:
            return kCast().asValue(int_(4).pointer(False).maybe(), v.at).with_(v)
        if t.kind not in (0, 2, 1) and not t.isFnOfC():
            raise Thrown_(Err.make(v.at.error_5(b'% is given numbers and pointers, not %', [name, t.article()])))
        return v

    def saidIn(self, e, at):
        args = []
        args.extend([_x.copy() for _x in e.types])
        shape = Named(name=e.name, args=args).asShape(at)
        return self.p.typeOf_2(shape, self.letters)

    def makeOfType(self, t, args, at):
        if t.isRecord():
            return self.madeOf(t.name, t, args, at)
        if t.kind in (0, 2) or t is nothing():
            return self.casting(args, t, at)
        if not args.of:
            return self.zeroValue(t, at)
        if t.kind == 17:
            raise Thrown_(Err.make(at.error_2(b'no % is made so', t.said())))
        if t.kind == 12:
            raise Thrown_(Err.make(at.error(b'Int is only a compile-time parameter type')))
        if t.kind == 13:
            raise Thrown_(Err.make(at.error(b'Null() takes nothing')))
        if len(args.of) == 1:
            self.p.sound_2(t, at, False)
            arg = args.of[0]
            return self.given(self.value_3(arg, t), t, arg.at)
        raise Thrown_(Err.make(at.error_2(b'no % is made so', t.said())))

    def madeOf(self, name, said_, args, at):
        record = self.p.record(name)
        kind_ = 5 if record.isUnion else 4
        plain_ = compound(kind_, name, [])
        if t := said_:
            target = t
        elif not record.types:
            target = plain_
        else:
            target = None
        if t := target:
            self.p.sound(t, at)
        given_ = []
        given_.append(kMade(target).asValue(orElse_2(target, plain_).pointer(True), at))
        for i in range(len(args.of)):
            given_.append(self.value(args.of[i]).some())
        fns = self.p.constructOverloads(name, at)
        if not fns.of:
            raise Thrown_(Err.make(at.error_5(b'%(...) is of a construct(x: *mut %, ...), and there is none', [name, name])))
        one_ = self.choice(name, at, fns, given_, None, [])
        f = one_.f
        letters = one_.letters
        made = orElse_2(target, f.params[0].to().replaced(letters))
        self.p.sound(made, at)
        if f.maker == 2:
            self.p.zeroed(made, at, name)
            return self.zeroValue(made, at)
        if f.maker == 3:
            return kAs().asValue(made, at).with_(one_.values[1])
        if f.maker == 1:
            got = kMake().asValue(made, at)
            got.of.extend(rest_(one_.values, 1))
            return got
        got = self.p.instance(f, letters, at).kConstruct().asValue(made, at)
        got.of.extend(rest_(one_.values, 1))
        got.throws_ = f.throws_
        return got

    def casting(self, args, t, at):
        if t is nothing():
            if len(args.of) == 1:
                arg = args.of[0]
                v = self.value_3(arg, t)
                if v.t is nothing():
                    return self.given(v, t, arg.at)
            if args.of:
                raise Thrown_(Err.make(at.error(b'Unit() takes nothing')))
            return kUnit().asValue(nothing(), at)
        if not args.of and t.kind in (0, 2):
            return num_2(0).constant(t, at)
        if len(args.of) != 1 or t.kind not in (0, 2):
            raise Thrown_(Err.make(at.error_2(b'no % is made so', t.said())))
        v = self.value(args.of[0]).some()
        if t is boolean():
            return v.truth()
        if v.t is boolean():
            if n := v.known:
                return n.constant(t, at)
            return kWrap().asValue(t, at).with_(v)
        v.numeric(at)
        if v.isNumber():
            return self.given(v, t, at)
        if n := v.known:
            return at.worked(t, n)
        if v.t.widens(t):
            return kWiden().asValue(t, at).with_(v)
        return kTo().asValue(t, at).with_(v)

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
                t = self.p.knownGlobal(g)
                if (value := g.value) and g.fixed and (n := value.known):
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
            t = self.p.knownGlobal(g)
            if (value := g.value) and g.fixed and (n := value.known):
                return n.constant(t, at)
            v = g.kGlobal().asValue(t, at)
            v.place = True
            v.changes = not g.fixed
            return v
        if name in self.p.functions:
            return kNamed(name).asValue(named(15, name), at)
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
        v = self.settled(self.value(e.args.of[0]).numeric(at))
        if n := v.known:
            return t.wrapped(n).constant(t, at)
        return kWrap().asValue(t, at).with_(v)

    def typeIn(self, e):
        if len(e.types) != 1:
            return nothing()
        return self.p.typeOf_2(e.types[0], self.letters)

    def pointed(self, e, at):
        self.needUnsafe(b'cast', at)
        t = self.typeIn(e)
        size = int_(6)
        if not t.isAddress() and t is not size or len(e.args.of) != 1:
            raise Thrown_(Err.make(at.error_9([b'cast<*T>(p) is of a pointer, and cast<usize>(p) is where it ', b'is to'])))
        v = self.value(e.args.of[0]).some()
        if v.isNumber():
            v = self.given(v, size, v.at)
        if not v.t.isAddress() and (v.t is not size or t is size):
            raise Thrown_(Err.make(v.at.error_5(b'no % is made of % so', [t.said(), v.t.article()])))
        if v.t.kind == 7 and t.kind != 7 and t is not size:
            raise Thrown_(Err.make(v.at.error_2(b'this is a %, which may be none: if x = ..., or an else', v.t.said())))
        self.p.sound(t, at)
        return kCast().asValue(t, at).with_(v)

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
        _t_105 = arg
        def _fn_103(_u_104, ex):
            if (of := ex) and (name := of.is_.get('name')) and (x := self.find(name.name)):
                x.read = True
            return 0
        _t_105.walk(_fn_103)
        snaps = []
        for sc in self.scopes:
            for v in sc.of:
                snaps.append(VarSnap(v, v.changed, v.shared))
        p = self.p
        pr = p.beginProbe()
        try:
            sub = self.sandbox()
            _out_107 = False
            while True:
                try:
                    v = sub.value(arg)
                except Thrown_:
                    _gives_106 = False
                    break
                if v.t.kind not in (3, 17):
                    try:
                        sub.concrete(v)
                    except Thrown_:
                        _gives_106 = False
                        break
                idx = pr.allLen
                while idx < len(p.all_):
                    inst = p.all_[idx]
                    if inst.state == 0:
                        try:
                            p.ensure(inst)
                        except Thrown_:
                            _gives_106 = False
                            _out_107 = True
                            break
                    idx += 1
                if _out_107:
                    break
                _gives_106 = True
                break
            ok = _gives_106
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
        lblMap = {}
        for lb in self.labels:
            cl = newLabel(lb.label.used, lb.label.want)
            cl.last = lb.label.last
            cl.passed = lb.label.passed
            lblMap[lb.label.id_] = cl
            sub.labels.append(Labelled(lb.name, cl))
        for f in self.frames:
            inLbl = None
            if il := f.inlineTo:
                if mapped := lblMap.get(il.id_):
                    inLbl = mapped
                else:
                    cl = newLabel(il.used, il.want)
                    cl.last = il.last
                    cl.passed = il.passed
                    lblMap[il.id_] = cl
                    inLbl = cl
            cf = Frame(name=f.name, result=f.result, throws_=f.throws_, autoThrows=f.autoThrows, threw=f.threw, deferred=f.deferred, inUnsafe=f.inUnsafe, gather=f.gather, constBlock=f.constBlock, depth=f.depth, named=f.named, inlineTo=inLbl)
            sub.frames.append(cf)
        return sub

    def valued_Within(self, e, _u_108, want):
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
        made = kTuple().asValue(compound(9, b'', types), at)
        made.of.extend(items)
        return made

    def valued_Listed(self, e, at, want):
        item = None
        if (t := want) and t.kind == 8:
            item = t.to()
        made = kList().asValue(basic(14), at)
        for i in range(len(e.items)):
            made.of.append(self.value_3(e.items[i], item))
        return made

    def valued_Gather(self, e, at, _u_109):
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
        if not (puts := frame.puts):
            fatal(b'shiton: a for that gives nothing')
        set_(frame.body, steps.copy())
        t = puts.value.t.iterOf(frame.throws_)
        return frame.kLambda().asValue(t, at)

    def valued_Field(self, e, at, _u_110):
        return self.fieldOf(self.value(e.of), e.name, at)

    def valued_Index(self, e, at, _u_111):
        v = self.value(e.of).some()
        index = self.value(e.index).some()
        return self.indexed(v, index, e.index.at, at)

    def valued_Lambda(self, e, at, _u_112):
        return e.kUntyped().asValue(basic(16), at)

    def valued_SizeOf(self, e, at, _u_113):
        t = self.p.typeOf_2(e.of, self.letters)
        self.p.sound_2(t, at, True)
        if self.p.isOpaque(t) or t.kind == 17:
            raise Thrown_(Err.make(at.error_2(b'nobody says how large a % is', t.said())))
        made = t.kSize().asValue(int_(6), at)
        if t is nothing() or t.kind == 13:
            made.known = num_2(0)
        elif t.kind == 0:
            made.known = num_1(t.count // 8)
        return made

    def valued_Whole(self, e, at, _u_114):
        t = self.p.typeOf_2(e.of, self.letters)
        of = VWhole()
        parts = []
        self.partsOf(e.parts, t, at, of.which, parts)
        made = of.kWhole().asValue(t, at)
        made.of.extend(parts)
        return made

    def valued_Name(self, e, at, _u_115):
        return self.nameOf(e.name, at)

    def valued_Literal(self, _u_116, at, _u_117):
        if at.kind == 2:
            return at.number().constant(basic(12), at)
        if at.kind == 4:
            s = at.literal()
            if len(s) != 1:
                raise Thrown_(Err.make(at.error(b'a character is one byte')))
            return num_4(indexAt(s, 0).v).constant(basic(12), at)
        if at.kind == 3:
            return kText(at.string()).asValue(self.p.strOf(at), at)
        if at.text == b'null':
            return kNull().asValue(basic(13), at)
        return num(at.text == b'true').constant(boolean(), at)

    def valued_Giving(self, e, _u_118, want):
        at = e.word
        if e.name == b'_':
            raise Thrown_(Err.make(at.error_9([b'a block that gives a value is left by a break: it is of no ', b'name, or of one'])))
        want_ = want
        if of := None if e.of is None else e.of.copy():
            t_ = self.p.typeOf_2(of, self.letters)
            self.p.sound(t_, at)
            want_ = t_
        label = newLabel(False, want_)
        body = []
        leaves = self.labelled(e.name, e.body, at, label, body)
        if not label.gives:
            raise Thrown_(Err.make(at.error(b"no break gives this block's value")))
        if not leaves:
            raise Thrown_(Err.make(at.error_2(b'this block has a way with no value: each ends with a break, or %', b'leaves')))
        if of := want_:
            t = of
        else:
            t = at.agreed(label)
        for x in label.gives:
            if v := x.value:
                got = v if t.kind == 12 else self.given(v, t, v.at)
                x.value = got
        name = e.name if e.name else b'block'
        made = DoBlock(name=name, label=label, body=body.copy())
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
        'inlineTo': None
    }
    _vals = {'vars_': 0, 'body': 0, 'returns': 0, 'yields': 0, 'tails': 0}

    def kLambda(self):
        return Kind('vLambda', self)


class Tails(Struct_):
    _f = {'at': None, 'value': None}


class VOfC(Struct_):
    _f = {'name': b'', 'of': JsonValue}
    _vals = {'of': 0}


class VMade(Struct_):
    _f = {'of': None}


class VWhole(Struct_):
    _f = {'which': list}
    _vals = {'which': 0}

    def kWhole(self):
        return Kind('vWhole', self)


class Which(Struct_):
    _f = {'name': b'', 'index': 0}

    def said(self):
        if self.copy().isNamed():
            return self.name
        return filled_2(b'[%]', num_1(self.index).said())

    def isNamed(self):
        return len(self.name) != 0


class VNew(Struct_):
    _f = {'which': list}
    _vals = {'which': 0}

    def kNew(self):
        return Kind('vNew', self)


class VGot(Struct_):
    _f = {'id_': 0, 'text': None}


class Num(Struct_):
    _f = {'below': False, 'size': 0}

    def said(self):
        return fmtStr(lambda f: f.out_6(self))

    def isZero(self):
        return self.size == 0

    def constant(self, t, at):
        v = kConst().asValue(t, at)
        v.known = self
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
        if self.size != 0 and size // self.size != b.size:
            return None
        return signed(self.below != b.below, size)

    def bitsOf(self):
        if self.below:
            return (0 - self.size) & 18446744073709551615
        return self.size

    def isLess(self, b):
        if self.below != b.below:
            return self.below
        if self.below:
            return b.size < self.size
        return self.size < b.size

    def same(self, b):
        return self.below == b.below and self.size == b.size


class Fns(Struct_):
    _f = {'of': list}
    _vals = {'of': 0}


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
        'behindKeys': list
    }
    _vals = {'waiting': 0, 'pending': 0, 'pendingThrows': 0, 'within': 0, 'instFns': 0, 'ensured': 0, 'globalKeys': 0, 'closureKeys': 0, 'fieldedKeys': 0, 'zeroKeys': 0, 'knownKeys': 0, 'behindKeys': 0}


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
        objStruct = Struct(types=objTypes, fields=objFields, foreign=False, isUnion=False, said=Said())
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
        vtStruct = Struct(types=vtTypes, fields=vtFields.copy(), foreign=False, isUnion=False, said=Said())
        out.append(vtStruct.asItem(at.atNamed(vtName), first))
        selfArgs = ifaceSelfArgs(self.ast.types, at)
        selfSh = namedShape(self.name, selfArgs, at)
        vtSelfSh = namedShape(vtName, selfArgs, at)
        ifaceTypes = []
        ifaceTypes.extend(self.ast.types)
        ifaceFields = []
        ifaceFields.append(Slot(at.atNamed(b'tbl_'), ptrShape(False, vtSelfSh, at)))
        ifaceFields.append(Slot(at.atNamed(b'obj_'), ptrShape(self.isMut, objSh.copy(), at)))
        ifaceStruct = Struct(types=ifaceTypes, fields=ifaceFields, foreign=False, isUnion=False, said=Said())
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
                    cand = filled_5(b'a%_', [num_1(genIdx).said()])
                    while cand in usedArgNames:
                        genIdx += 1
                        cand = filled_5(b'a%_', [num_1(genIdx).said()])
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
            wFn = Function(types=wTypes, head=wHead, body=wBody, foreign=False, said=wSaid)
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
        cFn = Function(types=cTypes, head=cHead, body=cBody, foreign=False, said=cSaid)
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
            nFn = Function(types=nTypes, head=nHead, body=nBody, foreign=False, said=nSaid)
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
                pn = filled_5(b'a%_', [num_1(j).said()])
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
            if lRes is not None:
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
        self.place(jsonNull())
        return True

    def place(self, val):
        if not self.isObj:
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
        return cls(tbl_=G.c2026__tbl_, obj_=val_)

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


class Found(Struct_):
    _f = {'group': 0, 'of': JsonValue}
    _vals = {'of': 0}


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
            if (e := self.values[i].is_.get('vUntyped')) and e.head.throws_ != self.f.params[i].there().throws_:
                throwsPen = 1
        return self.f.autoRank() * 1000 + self.recvRank * 100 + min(self.convRank, 49) * 2 + throwsPen


class Vec_(Struct_):
    _f = {'of': list}
    _vals = {'of': 0}

    def leastOut(self, t):
        found = None
        any_ = None
        for n in self.of:
            any_ = lesser(any_, n)
            if not t.holds(n):
                found = lesser(found, n)
        return orElse_3(found, orElse_3(any_, num_2(0)))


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


class Pair(Struct_):
    _f = {'a': None, 'b': None}


class Types(Struct_):
    _f = {'of': list}
    _vals = {'of': 0}


class VarSnap(Struct_):
    _f = {'v': None, 'changed': False, 'shared': False}


class Errors(Struct_):
    _f = {
        'p': None,
        'asked': dict,
        'within': list,
        'made': dict,
        'globalsDone': dict,
        'count': 0
    }
    _vals = {'within': 0}

    def value(self, v):
        is_ = v.is_
        if is_.tag == 'vRaise':
            return self.raised(v.of[0], None, v.at.begun(), False)
        if is_.tag == 'vCaught':
            return self.caught(v)
        if x := is_.get('vLater'):
            self.parts(x)
            x.throws_ = False
            return v
        self.parts(v)
        if x := is_.get('vBlock'):
            self.steps(x.body)
        if (x := is_.get('vFunction')) and not x.fn_.of:
            self.function(x)
        if of_ := is_.get('vLambda'):
            says_ = orElse_2(of_.result, nothing())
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
        of_ = self.local(b'tried', tried.t, s.at)
        s.put_DoLocal(DoLocal(of_, tried))
        got = kGot().asValue(says_, s.at)
        asked = self.asks(of_, s.at)
        to_ = DoOtherwise(value=asked.value.call(of_.there(s.at)), got=got, cold=True)
        s.put_DoOtherwise(to_)
        why = asked.error.call(of_.there(s.at))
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
            return s.gives(kUnit().asValue(nothing(), s.at), True)
        return s.gives(got, True)

    def parts(self, v):
        for i in range(len(v.of)):
            v.of[i] = self.value(v.of[i])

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
        if known_ := self.asked.get(x.t):
            return known_
        k = self.p.nobody()
        value_ = k.valueOf(x.of(at), at)
        error_ = k.errorOf(x.of(at), at)
        made = Asks(value=value_.callee_(), error=error_.callee_())
        self.asked[x.t] = made
        return made

    def wrong_(self, t, why, at):
        says_ = t.of[0]
        if not (f := self.p.hookFn(94)):
            raise Thrown_(Err.make(at.error(b'the library has no @intrinsic("error.why")')))
        letters = Letters()
        letters.indexPut(f.letters[0], says_)
        return self.p.instance(f, letters, at).call(why)

    def throws_(self, why, to_, at):
        w = self.frame()
        to_.append(DoReturn(value=self.wrong_(w.gives, why, at)).asAct(at))

    def frame(self):
        return self.within[len(self.within) - 1]

    def right(self, t, v, at):
        says_ = t.of[0]
        of_ = orElse_2(v, kUnit().asValue(nothing(), at))
        if not (f := self.p.hookFn(93)):
            raise Thrown_(Err.make(at.error(b'the library has no @intrinsic("error.ok")')))
        letters = Letters()
        letters.indexPut(f.letters[0], says_)
        return self.p.instance(f, letters, at).call(of_)

    def caught(self, v):
        of_ = v.of[0]
        if of_.is_.tag == 'vConstruct' or of_.is_.tag == 'vNewConstruct':
            return self.raised(of_, v.t, v.at.begun(), False)
        self.parts(of_)
        of_.t = v.t
        of_.throws_ = False
        return of_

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
        elif x := s.is_.get('doThrow'):
            self.step__DoThrow(x, at, to_)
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
            fatal(b'sk: an Act of none')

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
            got = kGot().asValue(nothing(), at)
            other = DoOtherwise(value=asked.value.call(x.there(at)), got=got, cold=True)
            why = asked.error.call(x.there(at))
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
        w = self.frame()
        more = w.gives is not w.says
        if not (v := s.value):
            if more:
                s.value = self.right(w.gives, None, at)
            to_.append(s.asAct(at))
            return
        if not more:
            s.value = self.value(v)
        elif v.is_.tag == 'vRaise' and v.of[0].isPlain() and v.t is w.says:
            s.value = self.caught(kCaught().asValue(w.gives, v.at).with_(v.of[0]))
        else:
            s.value = self.right(w.gives, self.value(v), at)
        to_.append(s.asAct(at))

    def step__DoTail(self, s, at, to_):
        v = s.value
        self.parts(v)
        if v.throws_:
            v.t = self.p.errorOf(v.t)
            v.throws_ = False
        to_.append(s.copy().asAct(at))

    def step__DoThrow(self, s, at, to_):
        self.throws_(self.value(s.value), to_, at)

    def step__DoLocal(self, s, at, to_):
        if v := s.value:
            s.value = self.value(v)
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
        if none and v.is_.tag == 'vRaise':
            of_ = at.begun()
            self.raised(v.of[0], None, of_, True)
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
        if len(all_) == 1:
            return all_[0].copy()
        return DoBlock(name=b'_', label=None, body=all_.copy()).asAct(s.at)

    def function(self, x):
        f = x.fn_
        if f.foreign or x.id_ in self.made:
            return
        self.made[x.id_] = True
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
            of.append(DoReturn(value=self.right(w.gives, None, at)).asAct(at))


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
        made = DoBlock(name=b'block', label=self.label, body=self.of.copy())
        return made.kBlock().asValue(t, self.at)

    def put_DoLocal(self, of_):
        self.of.append(of_.asAct(self.at))

    def put_DoOtherwise(self, of_):
        self.of.append(of_.asAct(self.at))

    def put_DoBreak(self, of_):
        self.of.append(of_.asAct(self.at))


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
        return filled_5(b'%__%', [name, num_1(count).said()])

    def say(self, what, of):
        self.say_2(filled_5(what, [of]))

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
        result = filled_5(b' func(func(%) bool) %', [self.goType(of.result), self.goType(resT)]) if f.yields else self.resulting(of.result)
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
        _got_119 = x.called
        if _got_119 is None:
            return self.own(x.name)
        return _got_119

    def own(self, name):
        if name in self.words:
            return filled_5(b'%__', [name])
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
            return filled_5(b'int%' if t.isSigned() else b'uint%', [num_1(t.count).said()])
        if kind == 1:
            return filled_2(b'float%', rest_(t.name, 1))
        if kind == 2:
            return b'bool'
        if kind in (3, 13):
            return b'struct{}'
        if kind == 17:
            return b''
        if kind == 6:
            return filled_5(b'*%', [self.goType(t.to())])
        if kind == 7:
            of = self.goType(t.to())
            if t.isNil():
                return of
            return filled_5(b'maybe__[%]', [of])
        if t.isSlice():
            return filled_5(b'[]%', [self.goType(t.to())])
        if kind == 8:
            return filled_5(b'[%]%', [num_1(t.count).said(), self.goType(t.to())])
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
            if not self.isComparableKey(t.of[0]):
                if not (at := self.at):
                    fatal(b'shiton: a HashMap nowhere')
                raise Thrown_(Err.make(at.no(b'HashMap of %, which Go cannot compare as a key: use Map', t.of[0].said())))
            return filled_5(b'map[%]%', [self.goType(t.of[0]), self.goType(t.of[1])])
        if ti == 9:
            if not self.isComparableKey(t.of[0]):
                if not (at := self.at):
                    fatal(b'shiton: a HashSet nowhere')
                raise Thrown_(Err.make(at.no(b'HashSet of %, which Go cannot compare as a key: use Set', t.of[0].said())))
            return filled_5(b'map[%]struct{}', [self.goType(t.of[0])])
        if self.p.layout(t):
            cname = rest_(t.name, 2)
            if bytes(cname) in self.cStructs:
                name = filled_5(b'c__%', [bytes(cname)])
                self.types[t] = name
                return name
            if not (at := self.at):
                fatal(b"shiton: a struct of C's, nowhere")
            raise Thrown_(Err.make(at.no(b"%, a struct of C's", t.said())))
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
            if t.isSlice() or ti in (5, 7, 6, 8, 9):
                return False
            if self.p.layout(t) is not None or self.p.hasCustomSame(t):
                return False
            for ft in self.p.fieldsOf(t).types:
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
            if d := all_[i].is_.get('doDefer'):
                self.deferred(d, rest_(all_, i + 1))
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

    def named(self, name):
        self.count += 1
        return filled_5(b'%__%', [name, num_1(self.count).said()])

    def under(self, steps):
        self.deep += 1
        self.steps(steps)
        self.deep -= 1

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
        if not (n := v.known):
            of = written(self, v.is_, v)
            if v.isMade() and v.t.kind == 7:
                return filled_5(b'some__[%](%)', [self.goType(v.t.to()), of])
            return of
        if v.t.kind == 2:
            if n.isZero():
                return b'false'
            return b'true'
        if v.t.kind != 0:
            fatal(b'shiton: a number of no type, in Go')
        return filled_5(b'%(%)', [self.goType(v.t), n.said()])

    def onConst(self, _u_120):
        fatal(b'shiton: a number nobody knows, in Go')

    def onUnit(self, _u_121):
        return b'struct{}{}'

    def onNull(self, v):
        t = self.goType(v.t)
        if v.t.isNil():
            return filled_5(b'(%)(nil)', [t])
        return filled_5(b'(%{})', [t])

    def onText(self, x, _u_122):
        return inGo(x)

    def onEmbed(self, x, _u_123):
        return filled_5(b'bytesOf__(%)', [inGo(x)])

    def onFunction(self, x, _u_124):
        return self.function(x)

    def onOfC(self, x, v):
        return self.ofC(x.name, v.at)

    def ofC(self, name, at):
        if name not in self.cs:
            raise Thrown_(Err.make(at.no(b'c.%: bin/shiton/rt.go is where it would be', name)))
        return filled_5(b'c__%', [name])

    def onPlaceOfC(self, x, v):
        raise Thrown_(Err.make(v.at.no(b'c.%', x.name)))

    def onSize(self, x, v):
        if x.kind != 0:
            raise Thrown_(Err.make(v.at.no(b'size of a %', x.said())))
        return filled_5(b'%(%)', [self.goType(v.t), num_1(x.count // 8).said()])

    def onLocal(self, x, _u_125):
        return self.local(x)

    def onGlobal(self, x, _u_126):
        of = x
        if (name := of.called) is not None:
            return name
        name = filled_5(b'%__g', [of.name])
        of.called = name
        t = self.p.knownGlobal(of)
        b = Buf_()
        o = Fmt.make(b)
        o.out(b'var ').out(name).outChar(32).out(self.goType(t))
        if v := of.value:
            val = self.go(v)
            if v.hasFunction():
                self.inits.append(filled_5(b'\t% = %', [name, val]))
            else:
                o.out(b' = ').out(val)
        self.globals_.append(bytes(b))
        return name

    def onNamed(self, _u_127, _u_128):
        fatal(b'shiton: functions of a name, in Go')

    def onMade(self, _u_129, _u_130):
        fatal(b'shiton: what is to be made, in Go')

    def onUntyped(self, _u_131, _u_132):
        fatal(b'shiton: a function of no type, in Go')

    def onLambda(self, x, v):
        if x.gather:
            if not (item := v.t.iterated()):
                fatal(b'shiton: a for that gives nothing')
            resT = self.p.errorOf(nothing()) if v.t.throws_ else nothing()
            head = filled_5(b'func(yield__ func(%) bool) %', [self.goType(item), self.goType(resT)])
            return self.made(head, x.body, resT)
        t = v.t.there()
        result = orElse_2(x.result, nothing())
        vars_ = []
        for of in x.vars_:
            vars_.append(of)
        head = filled_5(b'func(%)%', [self.heads(vars_, t.takes()), self.resulting(result)])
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
        def _fn_133(o):
            o.outChar(40).out(head).out(b' {\n')
            for line in was:
                o.out(line).nl()
            o.outRepeat(9, self.deep).out(b'})')
        return fmtStr(_fn_133)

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

    def onLater(self, x, _u_134):
        return self.go(x)

    def onRaise(self, _u_135):
        fatal(b'shiton: a call that throws, in Go')

    def onCaught(self, _u_136):
        fatal(b'shiton: a call that throws, in Go')

    def onAs(self, v):
        s = v.of[0].t
        t = v.t
        of = self.go(v.of[0])
        if self.goType(s) == self.goType(t):
            return of
        if t.kind == 7:
            return filled_5(b'some__[%](%)', [self.goType(t.to()), of])
        raise Thrown_(Err.make(v.at.no(b'% of that', t.said())))

    def onWiden(self, v):
        return filled_5(b'%(%)', [self.goType(v.t), self.go(v.of[0])])

    def onWrap(self, v):
        form = b'bit__[%](%)' if v.of[0].t is boolean() else b'%(%)'
        return filled_5(form, [self.goType(v.t), self.go(v.of[0])])

    def onTo(self, v):
        form = b'bit__[%](%)' if v.of[0].t is boolean() else b'to__[%](%)'
        return filled_5(form, [self.goType(v.t), self.go(v.of[0])])

    def onCast(self, v):
        s = v.of[0].t.there()
        t = v.t.there()
        of = self.go(v.of[0])
        if self.goType(v.of[0].t) == self.goType(v.t):
            return of
        if s.kind == 6 and t.kind == 6:
            return filled_5(b'(%)(unsafe.Pointer(%))', [self.goType(t), of])
        raise Thrown_(Err.make(v.at.no(b'cast of % so', v.of[0].t.article())))

    def onTruth(self, v):
        of = v.of[0]
        if of.t.isNil():
            return filled_5(b'(% != nil)', [self.go(of)])
        if of.t.kind == 7:
            return filled_5(b'%.ok', [within(self.go(of))])
        return filled_5(b'(% != 0)', [self.go(of)])

    def onNot(self, v):
        return filled_5(b'!%', [self.go(v.of[0])])

    def onLogic(self, x, v):
        both_ = x == b'and'
        a = self.go(v.of[0])
        b = self.piece(v.of[1])
        if not b.lines:
            return filled_5(b'(% && %)' if both_ else b'(% || %)', [a, b.text])
        got = self.kept(a)
        self.say(b'if % {' if both_ else b'if !% {', got)
        self.lines.extend(b.lines)
        self.say_3(b'\t% = %', [got, b.text])
        self.say_2(b'}')
        return got

    def piece(self, v):
        made = GoPiece(text=b'')
        swap_(made.lines, self.lines)
        made.text = self.go(v)
        swap_(made.lines, self.lines)
        return made

    def kept(self, what):
        name = self.named(b't')
        self.say_3(b'% := %', [name, what])
        return name

    def onCompare(self, x, v):
        a = v.of[0]
        b = v.of[1]
        if (call := a.is_.get('vCall')) and call.fn_.foreign and call.fn_.intrinsic == 78 and (n := b.known) and n.isZero():
            two = self.several(a.of)
            return filled_5(b'(% % %)', [two.of[0], x, two.of[1]])
        if a.is_.tag != 'vNull' and b.is_.tag != 'vNull':
            two = self.several(v.of)
            return filled_5(b'(% % %)', [two.of[0], x, two.of[1]])
        of = a if a.is_.tag != 'vNull' else b
        if of.t.isNil():
            return filled_5(b'(% % nil)', [self.go(of), x])
        form = b'!%.ok' if x == b'==' else b'%.ok'
        return filled_5(form, [within(self.go(of))])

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
        while lined != 0 and not pieces[lined - 1].lines:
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
                return filled_5(b'(% != %)', [a, b])
            return filled_5(b'and__(%, %)' if op == b'&' else b'or__(%, %)', [a, b])
        if op in (b'<<', b'>>'):
            if n := by.known:
                return filled_5(b'(% % %)', [a, op, n.said()])
            width_ = num_1(t.count).said()
            return filled_5(b'(% % by__(%, %))', [a, op, b, width_])
        if op in (b'&', b'|', b'^'):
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
        return filled_5(b'(^%)', [self.go(v.of[0])])

    def onField(self, x, v):
        of = v.of[0]
        self.goType(of.t)
        return filled_5(b'%.%', [self.base(of), self.own(x)])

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
        raise Thrown_(Err.make(v.at.no(b'%, which is some bits', x)))

    def onIndex(self, v):
        of = v.of[0]
        at = v.of[1]
        if of.t.isSlice():
            two = self.several(v.of)
            return filled_5(b'(*at__(%, %))', [two.of[0], two.of[1]])
        index = self.piece(at)
        lined = len(index.lines) != 0
        base_ = self.base(of)
        if lined or not at.isQuiet():
            if of.place and not of.isStillThere():
                base_ = self.kept(filled_5(b'&%', [base_]))
            elif not of.place and not of.isStill():
                base_ = self.kept(base_)
        self.lines.extend(index.lines)
        if n := at.known:
            return filled_5(b'%[%]', [base_, n.said()])
        count = num_1(of.t.count).said()
        return filled_5(b'%[in__(%, %)]', [base_, index.text, count])

    def onDeref(self, v):
        return self.behind(v.of[0])

    def behind(self, v):
        if v.is_.tag == 'vAddress':
            return self.go(v.of[0])
        return filled_5(b'(*%)', [self.go(v)])

    def onAddress(self, v):
        of = v.of[0]
        if of.is_.tag == 'vDeref':
            return self.go(of.of[0])
        if of.is_.tag == 'vIndex' and of.of[0].t.isSlice():
            two = self.several(of.of)
            return filled_5(b'at__(%, %)', [two.of[0], two.of[1]])
        return filled_5(b'&%', [self.go(of)])

    def onItems(self, v):
        return filled_5(b'&%[0]', [self.base(v.of[0])])

    def onSlice(self, v):
        return filled_5(b'%[:]', [self.base(v.of[0])])

    def onListed(self, v):
        all_ = self.several(v.of[0].of)
        return filled_5(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onList(self, v):
        all_ = self.several(v.of)
        return filled_5(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onTuple(self, v):
        all_ = self.several(v.of)
        return filled_5(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onWhole(self, x, v):
        return filled_5(b'(%)', [self.whole(v.t, x.which, v)])

    def whole(self, t, which, v):
        all_ = self.several(v.of)
        if t.isSlice():
            return filled_5(b'(%)(nil)', [self.goType(t)])
        if t.kind == 1:
            return b'0'
        if t.kind == 4:
            ti = self.p.typeIntrinsic(t)
            if ti in (5, 6, 9):
                return filled_5(b'(%)(nil)', [self.goType(t)])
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
        if not x.which and len(v.of) == 1:
            return filled_5(b'ptr__[%](%)', [self.goType(t), self.go(v.of[0])])
        if not x.which and not v.of:
            return filled_5(b'new(%)', [self.goType(t)])
        ti = self.p.typeIntrinsic(t)
        if t.isSlice() or ti in (5, 6, 9, 1):
            return filled_5(b'ptr__(%)', [self.whole(t, x.which, v)])
        return filled_5(b'(&%)', [self.whole(t, x.which, v)])

    def onMake(self, v):
        all_ = self.several(v.of)
        return filled_5(b'(%{%})', [self.goType(v.t), listed(all_.of)])

    def onConstruct(self, _u_137, v):
        return self.call(v)

    def call(self, v):
        all_ = self.several(v.of)
        return self.called(v, all_.of)

    def called(self, v, args):
        if v.is_.tag == 'vThrough':
            return filled_5(b'%(%)', [within(args[0]), listed(rest_(args, 1))])
        if x := v.is_.get('vCallOfC'):
            return filled_5(b'%(%)', [self.ofC(x.name, v.at), listed(args)])
        if x := v.is_.get('vCall'):
            if x.fn_.foreign:
                return self.foreign(x, v, args)
            return filled_5(b'%(%)', [self.function(x), listed(args)])
        if x := v.is_.get('vConstruct'):
            if x.fn_.foreign:
                return self.foreign(x, v, args)
            return self.constructed(x, v.t, args, b'made__(%)')
        if x := v.is_.get('vNewConstruct'):
            if x.fn_.foreign:
                return filled_5(b'ptr__(%)', [self.foreign(x, v, args)])
            return self.constructed(x, v.t.to(), args, b'madeNew__(%)')
        fatal(b'shiton: a call of nothing')

    def foreign(self, of, v, args):
        id_ = of.fn_.intrinsic
        if id_ in (55, 65):
            return filled_5(b'uint32(len(*%))', [args[0]])
        if id_ in (61, 69):
            return filled_5(b'clearMap__(%)', [args[0]])
        if id_ == 59:
            return filled_5(b'putMap__(%, %, %)', [args[0], args[1], args[2]])
        if id_ == 67:
            return filled_5(b'putMap__(%, %, struct{}{})', [args[0], args[1]])
        if id_ in (56, 57, 60, 66, 68):
            hm = of.params[0].behind()
            k = hm.of[0]
            q = of.params[1]
            isBytes = self.p.typeIntrinsic(k) == 1 and q.isSlice() and q.to() is int_(4)
            if not isBytes and self.goType(q) != self.goType(k):
                kindName = b'HashSet lookup of %' if id_ in (66, 68) else b'HashMap lookup of %'
                raise Thrown_(Err.make(v.at.no(kindName, filled_5(b'% with %', [k.said(), q.said()]))))
            if id_ in (56, 66):
                fn_ = b'hasMapBytes__(%, %)' if isBytes else b'hasMap__(%, %)'
                return filled_5(fn_, [args[0], args[1]])
            if id_ in (60, 68):
                fn_ = b'removeMapBytes__(%, %)' if isBytes else b'removeMap__(%, %)'
                return filled_5(fn_, [args[0], args[1]])
            if v.t.isNil():
                fn_ = b'getMapBytesNil__(%, %)' if isBytes else b'getMapNil__(%, %)'
                return filled_5(fn_, [args[0], args[1]])
            fn_ = b'getMapBytesMaybe__(%, %)' if isBytes else b'getMapMaybe__(%, %)'
            return filled_5(fn_, [args[0], args[1]])
        if id_ == 19:
            return filled_5(b'string(%)', [args[0]])
        if id_ == 38:
            return filled_5(b'uint32(len(*%))', [args[0]])
        if id_ == 20:
            return filled_5(b'uint32(len(%))', [args[0]])
        if id_ == 39:
            return filled_5(b'uint32(cap(*%))', [args[0]])
        if id_ == 40:
            return filled_5(b'(*%)', [args[0]])
        if id_ == 21:
            return filled_5(b'bytesOf__(%)', [args[0]])
        if id_ == 22:
            if of.params[1].isSlice():
                return filled_5(b'(% == string(%))', [args[0], args[1]])
            return filled_5(b'(% == %)', [args[0], args[1]])
        if id_ == 42:
            return filled_5(b'at__(*%, %)', [args[0], args[1]])
        if id_ == 46:
            elem = of.params[0].behind().to()
            if ctor := self.p.defaultCtor(elem, v.at):
                return filled_5(b'resizeVecInit__(%, %, %)', [args[0], args[1], self.function(ctor)])
            return filled_5(b'resizeVec__(%, %)', [args[0], args[1]])
        if id_ == 50:
            elem = of.params[0].behind().to()
            if ctor := self.p.defaultCtor(elem, v.at):
                return filled_5(b'addedInit__(%, %)', [args[0], self.function(ctor)])
            return filled_5(b'added__(%)', [args[0]])
        if id_ == 51:
            return filled_5(b'bufNext__(%, %)', [args[0], args[1]])
        if id_ == 52:
            return filled_5(b'bufCommit__(%, %)', [args[0], args[1]])
        if id_ == 44:
            if v.t.isNil():
                return filled_5(b'popNil__(%)', [args[0]])
            return filled_5(b'popMaybe__(%)', [args[0]])
        if id_ == 24:
            return filled_5(b'unsafe.Slice(%, %)', [args[0], args[1]])
        if id_ == 25:
            return filled_5(b'uint32(len(%))', [args[0]])
        if id_ == 26:
            return filled_5(b'items__(%)', [args[0]])
        if id_ in (74, 75, 76):
            if id_ == 74:
                op = b'+'
            elif id_ == 75:
                op = b'-'
            else:
                op = b'*'
            return filled_5(b'(% % %)', [args[0], op, args[1]])
        if id_ == 77:
            return filled_5(b'(% == %)', [args[0], args[1]])
        if id_ == 78:
            return filled_5(b'cmp__(%, %)', [args[0], args[1]])
        while True:
            if id_ == 10:
                _gives_138 = b'swap'
                break
            if id_ == 11:
                _gives_138 = b'copy'
                break
            if id_ == 27:
                _gives_138 = b'part'
                break
            if id_ == 43:
                _gives_138 = b'pushBack'
                break
            if id_ == 45:
                _gives_138 = b'append'
                break
            if id_ == 47:
                _gives_138 = b'reserve'
                break
            if id_ == 48:
                _gives_138 = b'cut'
                break
            if id_ == 49:
                _gives_138 = b'clear'
                break
            if id_ == 82:
                _gives_138 = b'procRun'
                break
            if id_ == 83:
                _gives_138 = b'fsAbs'
                break
            if id_ == 84:
                _gives_138 = b'fsIsDir'
                break
            if id_ == 85:
                _gives_138 = b'fsMkdirAll'
                break
            if id_ == 86:
                _gives_138 = b'fsTempDir'
                break
            if id_ == 87:
                _gives_138 = b'fsRemoveAll'
                break
            if id_ == 88:
                _gives_138 = b'fsExists'
                break
            if id_ == 89:
                _gives_138 = b'fsReadDir'
                break
            if id_ == 90:
                _gives_138 = b'osGetEnv'
                break
            fatal(b'shiton: unhandled intrinsic in Go')
            break
        helper = _gives_138
        return filled_5(b'%__(%)', [helper, listed(args)])

    def constructed(self, of, t, args, form):
        all_ = []
        all_.append(b'x__')
        all_.extend(args)
        made = filled_5(b'func(x__ *%) { %(%) }', [self.goType(t), self.function(of), listed(all_)])
        return filled_5(form, [made])

    def onNewConstruct(self, _u_139, v):
        return self.call(v)

    def onCall(self, _u_140, v):
        return self.call(v)

    def onCallOfC(self, _u_141, v):
        return self.call(v)

    def onThrough(self, _u_142, v):
        return self.call(v)

    def onBlock(self, x, v):
        if not (label := x.label):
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
        if not (label := s.label):
            self.say_2(b'{')
            self.under(s.body)
            self.say_2(b'}')
            return
        name = self.named(b'out')
        was = label.called
        label.called = name
        self.say(b'%:', name)
        self.say_2(b'switch {')
        self.say_2(b'default:')
        self.under(s.body)
        self.say_2(b'}')
        label.called = was

    def onGot(self, x, _u_143):
        _got_144 = x.text
        if _got_144 is None:
            fatal(b'shiton: what an else is of, and nothing is there')
        return _got_144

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
        if s.err is None and not s.of.t.iterated() and (x := s.of.is_.get('vCall')):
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
        itemT = self.goType(orElse_2(s.of.t.iterated(), s.of.t))
        if err := s.err:
            of = filled_5(b'func(yield__ func(%) bool) { % = %(func(v__ %) bool { return !yield__(v__) }) }', [itemT, self.local(err), iter_, itemT])
        else:
            of = filled_5(b'func(yield__ func(%) bool) { _ = %(func(v__ %) bool { return !yield__(v__) }) }', [itemT, iter_, itemT])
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
        for i in range(len(x.params)):
            if p := x.given(i):
                name = self.target(p)
                if name == b'_':
                    if not s.of.of[i].isQuiet():
                        self.say(b'_ = %', args[i])
                else:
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
        return filled_5(b'%__%', [name, num_1(self.count).said()])

    def does_DoLoop(self, s):
        if not (test := s.test):
            self.say_2(b'for {')
            self.under(s.body)
            self.say_2(b'}')
            return
        self.deep += 1
        of = self.piece(test)
        self.deep -= 1
        if not of.lines:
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

    def does_DoDefer(self, _u_145):
        fatal(b'shiton: a defer, in Go')

    def does_DoBreak(self, s):
        label = s.label
        if (v := s.value) and (into := label.into) is not None and (t := label.t):
            of = v.numbered(t) if v.isNumber() else v
            self.say_3(b'% = %', [into, self.go(of)])
        if (name := label.called) is None:
            fatal(b'shiton: a break of no block')
        self.say(b'break %', name)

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
            if (lbl := e.outLabel) is not None:
                self.say(b'break %', lbl)
            else:
                fatal(b'shiton: a return in an inlined for with no label')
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
            expr = self.called(s.value, args)
        else:
            expr = self.go(s.value)
        if s.value.t.kind == 17:
            self.say_2(expr)
            self.say_2(b'return')
        else:
            self.say(b'return %', expr)

    def does_DoThrow(self, _u_146):
        fatal(b'shiton: a throw, in Go')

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
            name = filled_5(b'(*%)', [self.kept(filled_5(b'&%', [name]))])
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
        if not (told := s.got.is_.get('vGot')):
            fatal(b'shiton: an else of nothing')
        told.text = got if t.isNil() else filled_5(b'%.v', [got])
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
    _f = {'s': None, 'around': None, 'outLabel': None, 'within': list}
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
        except Thrown_ as _err_147:
            e = _err_147.why
            saidOf(lp, e)
            raise Thrown_(e)
        return
    if (out := outPath) is None:
        e = placeOf(b'shiton ar', 0).error(b'missing -o OUT.a')
        saidOf(b'shiton', Err.make(e))
        raise Thrown_(Err.make(e))
    if not rawPaths:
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
        except Thrown_ as _err_148:
            e = _err_148.why
            saidOf(rawPath, e)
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
        said(b'', e.what())
        return
    said(b'', fmtStr(lambda f: f.out(path).out(b': ').out_4(e)))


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
    raise Thrown_(Err.make_2(29))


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


def flush(_u_149):
    return


def fatal(text):
    said(b'', text)
    leave(1)


def said(what, text):
    wasiStderr(what)
    wasiStderr(text)
    wasiStderr(b'\n')


def wasiStderr(bytes_):
    if not bytes_:
        return
    iov = c__wasi_ciovec(buf=(bytes_ or None), buf_len=len(bytes_))
    written = Box_(0)
    c__fd_write(2, iov, 1, written)


def leave(status):
    c__proc_exit(left(status))


def left(status):
    try:
        return status
    finally:
        pass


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


def openFile(path, flags, _u_150):
    s = path
    if not s:
        raise Thrown_(Err.make_2(44))
    wasiInitPaths()
    dirfd = 3
    rel = s
    joined = Buf_()
    if s[0] == 47:
        dirfd = G.WASI_ROOT_FD
        while rel and rel[0] == 47:
            rel = rest_(rel, 1)
        if not rel:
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
    _out_151 = False
    while True:
        while True:
            ps = c__wasi_prestat()
            err = failed(c__fd_prestat_get(fd, ps))
            if err != 0:
                _out_151 = True
                break
            if ps.tag == 0:
                name = Buf_()
                resize_buf_(name, ps.name_len)
                ok = True
                if ps.name_len != 0:
                    err2 = c__fd_prestat_dir_name(fd, at(name, 0), ps.name_len)
                    if failed(err2) != 0:
                        ok = False
                if ok:
                    s = name
                    if same(s, b'.') and G.WASI_CWD_FD < 0:
                        G.WASI_CWD_FD = fd
                    elif (same(s, b'/') or not s) and G.WASI_ROOT_FD < 0:
                        G.WASI_ROOT_FD = fd
            fd += 1
        if _out_151:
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
        dst.writeAll(part_(buf, 0, n))
        total += n


def readArchive(path, raw):
    if len(raw) < 12 or not same(part_(raw, 0, 4), G.AR_MAGIC):
        raise Thrown_(Err.make(badArchive(path, b'not a shiton archive')))
    ver = getU32Le(raw, 4)
    if ver != 1:
        raise Thrown_(Err.make(badArchive(path, b'unsupported shiton archive version')))
    count = getU32Le(raw, 8)
    pos = 12
    entries = []
    for _u_152 in range(count):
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
        if not n or indexAt(n, 0).v != 47:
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
            _out_153 = False
            while True:
                while cand != full:
                    clash = bytes(cand) in relUsed
                    if not clash:
                        for other in norms:
                            if other != n and other and indexAt(other, 0).v == 47 and suffixComponents(other, comps) == cand:
                                clash = True
                    if not clash:
                        _out_153 = True
                        break
                    comps += 1
                    cand = suffixComponents(n, comps)
                if _out_153:
                    break
                break
            out.append(bytes(cand))
        else:
            out.append(n)
    return out


def pathClean(path):
    s = path
    if not s:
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
    if not parts:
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
    if not paths:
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
    if len(p) > 0 and p[0] == 47:
        return rest_(p, 1)
    return p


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
    b.extend(G.AR_MAGIC)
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
    b.append(n & 255)
    b.append(n >> 8 & 255)
    b.append(n >> 16 & 255)
    b.append(n >> 24 & 255)


def writeAs(path, of):
    try:
        writeFile(path, of)
    except Thrown_ as _err_154:
        e = _err_154.why
        saidOf(path, e)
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
            except Thrown_ as _err_155:
                e = _err_155.why
                saidOf(path, e)
                raise Thrown_(e)
    try:
        o.raiseAll()
    except Thrown_ as _err_156:
        e = _err_156.why
        saidOf(b'shiton', e)
        raise Thrown_(e)
    if isRaised(b'coverage'):
        G.COVERING = Cover()
    seenAr = set()
    for i in o.files:
        path = args[i]
        if isArchivePath(path):
            if path not in seenAr:
                seenAr.add(path)
                if not (ar := o.archives.get(path)):
                    fatal(b'shiton: missing archive')
                try:
                    o.parsedArchive(ar)
                except Thrown_ as _err_157:
                    e = _err_157.why
                    saidOf(path, e)
                    raise Thrown_(e)
        else:
            try:
                o.parsed(path)
            except Thrown_ as _err_158:
                e = _err_158.why
                saidOf(path, e)
                raise Thrown_(e)
    if not o.given:
        o.names.add(bytes(G.WASI_NAMES))
    if cv := G.COVERING:
        try:
            o.counts(cv)
        except Thrown_ as _err_159:
            e = _err_159.why
            saidOf(b'shiton', e)
            raise Thrown_(e)
    try:
        p = checked(o.items, o.names, o.assets)
    except Thrown_ as _err_160:
        e = _err_160.why
        saidOf(b'shiton', e)
        raise Thrown_(e)
    if not isRaised(b'python'):
        try:
            p.unthrown()
        except Thrown_ as _err_161:
            e = _err_161.why
            saidOf(b'shiton', e)
            raise Thrown_(e)
    if (to_ := o.to) is None:
        return
    outName = orElse(o.name, pathStem(to_))
    try:
        made = p.madeAs(outName, to_)
    except Thrown_ as _err_162:
        e = _err_162.why
        saidOf(b'shiton', e)
        raise Thrown_(e)
    writeAs(to_, made)
    if cv := G.COVERING:
        writeAs(filled_2(b'%.cover', to_), cv.said())


def knowTypes():
    kind_ = 0
    for name in split(G.KINDS, 124):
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
    G.PLAIN[b'Int'] = basic(12)
    G.PLAIN[b'Null'] = basic(13)


def named(kind, name):
    t = Type(kind=kind, name=name)
    return t.theOne()


def number(s):
    if (n := parseAccumU64(s, 10, 4294967295)) is None:
        return None
    return n


def parseAccumU64(digits, base, limit):
    if not digits or base < 2 or base > 36:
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
    for _u_163 in range(8):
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
    for word in split(G.C_GROUP_NAMES, 32):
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
    def _fn_164(f):
        at = 0
        for part in what:
            for letter in part:
                if letter != 37:
                    f.outChar(letter)
                else:
                    f.out(of[at])
                    at += 1
    return fmtStr(_fn_164)


def wrongFlag(flag, what):
    return placeOf(filled_2(b'--flag %', flag), 0).error(what)


def filled_2(what, a):
    return filled_3(what, a, a, a)


def filled_3(what, a, b, d):
    def _fn_165(f):
        at = 0
        for letter in what:
            if letter != 37:
                f.outChar(letter)
            else:
                _t_167 = f
                while True:
                    if at == 0:
                        _gives_166 = a
                        break
                    elif at == 1:
                        _gives_166 = b
                        break
                    _gives_166 = d
                    break
                _t_167.out_5(_gives_166)
                at += 1
    return fmtStr(_fn_165)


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
    count = len(G.BUILDING)
    if not begins(line, G.BUILDING):
        return True
    asks = Buf_()
    for _u_168 in range(count):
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
    if not G.KNOWN:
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
        i += 2 if s[i] == 92 else 1
    return None


def width(s):
    count = 0
    for b in s:
        if b & 192 != 128:
            count += 1
    return count


def filled_4(what, a, b):
    return filled_3(what, a, b, b)


def lex(path, of):
    l = lexer(path, 0)
    for line in split(of, 10):
        l.line += 1
        l.read(line)
    if open_ := pop_(l.brackets):
        raise Thrown_(Err.make(open_.error_3(b'% is not closed', quoted(open_.text))))
    l.line += 1
    for _u_169 in range(1, len(l.depths)):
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
    if not s:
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


def filled_5(what, of):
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


def checked(rawItems, names, assets):
    flatIfaces = desugarIfaces(rawItems)
    flat = desugarUnions(flatIfaces)
    items = flat
    p = Program(names=names, assets=assets)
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
    for item in items:
        if enum_ := item.is_.get('enum_'):
            p.enumerated(enum_)
    for item in items:
        if f := item.is_.get('function'):
            p.function(item.at, f)
    for _u_170, alias in list(p.aliases.items()):
        letters = asLetters(alias.types)
        p.aliased_2(alias, letters.types, alias.at)
    p.synthesizeErr(items)
    p.apart()
    p.checkZeroConstructs()
    p.synthesizeConstructs()
    for _u_171, fns in list(p.functions.items()):
        for f in fns.of:
            if not f.letters and not f.foreign and not f.isSynthMaker() and not f.hasIntParam():
                p.instance(f, Letters(), None)
    for _u_172, g in list(p.globals_.items()):
        p.knownGlobal(g)
    if p.initActs:
        p.makeInitFn()
    for _u_173, record in list(p.records.items()):
        if not record.types:
            for i in range(len(record.fields)):
                field = record.fields[i]
                p.sound(p.typeOf(field, Letters()), field.name)
    p.checkAll()
    for item in items:
        if cb := item.is_.get('constBlock'):
            p.checkConst(cb.body)
    p.checkAll()
    if (f := p.entry) and f.instances and f.instances[0].result is not int_(2):
        raise Thrown_(Err.make(f.at.error(b'@entry is fn(args: []Str) -> i32')))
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
    if not order:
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
        fname = filled_5(b'e%_', [num_1(i).said()])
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
    return filled_5(b'%_Obj', [name])


def ifaceVtName(name):
    return filled_5(b'%_VTable', [name])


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
        ifStep = If(word=b'if', name=fat.atNamed(b'v_'), test=test, body=thenBody, other=None, otherwise=None).asStep(fat, fat)
        body.steps.append(ifStep)
    body.steps.append(Loop(test=None, body=Body()).asStep(at, at))
    head = Head(params=params, throws_=False, result=None)
    said = Said(auto_=True, autoThrows=True)
    return Function(types=fnTypes, head=head, body=body, foreign=False, said=said).asItem(at.atNamed(b'visit'), first)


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
    if not s or s[0] < 65 or s[0] > 90 or s[len(s) - 1] == 95:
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
    _got_174 = G.KNOWN.get(op)
    if _got_174 is None:
        return 0
    return _got_174


def nowhere(name):
    return Token(kind=1, text=name, path=b'<none>', line=1, column=1)


def parseJson(text):
    dom = JsonDomSink()
    parseJson_2(text, JsonSink.make(dom))
    return dom.root.copy()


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
    def _fn_175(tag, flag, data):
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
    emit = _fn_175
    if (err := py_parse_json_(text, emit, line, col)) is not None:
        raise Thrown_(Err.make_3(ParseError(line.v, col.v, err)))


def get(v, key):
    if (o := v.get('obj')) is not None:
        return o.get(key)
    return None


def structOfC(name):
    return compound(4, filled_2(b'c.%', name), [])


def compound(kind, name, of):
    t = Type(kind=kind, name=name)
    t.of.extend(of)
    return t.theOne()


def one(kind, of, changes):
    t = Type(kind=kind, name=b'', changes=changes)
    t.of.append(of)
    return t.theOne()


def asLetters(types):
    l = Letters()
    for name in types:
        l.indexPut(name, named(11, name))
    return l


def says(all_, name):
    for x in all_:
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
    got_ = foldedIn(op, a, b, at, t)
    _got_176 = got_
    if _got_176 is None:
        raise Thrown_(Err.make(at.error(b'a number too large for the compiler')))
    return _got_176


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
        if b.below or compare_3(b.size, width_) >= 0:
            if of := t:
                what = of.said()
            else:
                what = b'number'
            raise Thrown_(Err.make(at.error_5(b'a shift by % of a %', [b.said(), what])))
        by = b.size & 4294967295
        if op == b'<<':
            return a.times(num_3((1 << by & 18446744073709551615)))
        if a.below:
            return signed(True, (a.size - 1 >> by) + 1)
        return num_3(a.size >> by)
    x = a.bitsOf()
    y = b.bitsOf()
    if op == b'&':
        return ofBits(a.below and b.below, x & y)
    if op == b'|':
        return ofBits(a.below or b.below, x | y)
    return ofBits(a.below != b.below, x ^ y)


def signed(below, size):
    return Num(below and size != 0, size)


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
    if not s or s[0] < 97 or s[0] > 122:
        return False
    for i in range(1, len(s)):
        b = s[i]
        if b == 95:
            if i + 1 != len(s):
                return False
        elif (b < 97 or b > 122) and (b < 65 or b > 90) and (b < 48 or b > 57):
            return False
    return True


def kMake():
    return Kind('vMake', ())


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


def lesser(a, b):
    if (x := a) and x.isLess(b):
        return x
    return b


def propagateReady(ready):
    more = True
    while more:
        more = False
        for w in ready:
            values = []
            for r in w.first.returns:
                if v := r.value:
                    if of := v.pendingOf():
                        if of.state == 3:
                            values.append(kGot().asValue(of.result, v.at))
                        elif (tw := of.waiting) and (t := tw.cur):
                            values.append(kGot().asValue(t, v.at))
                    else:
                        values.append(v)
            for tl in w.first.tails:
                v = tl.value
                if of := v.pendingOf():
                    if of.state == 3:
                        values.append(kGot().asValue(of.result, v.at))
                    elif (tw := of.waiting) and (t := tw.cur):
                        values.append(kGot().asValue(t, v.at))
                else:
                    values.append(v)
            if values:
                try:
                    got = w.x.fn_.at.agreedReady(values)
                except Thrown_ as _err_177:
                    e = _err_177.why
                    raise Thrown_(w.x.blamed(e))
                if w.cur is not got:
                    w.cur = got
                    more = True


def kGot():
    G.NEXT_GOT_ID += 1
    return Kind('vGot', VGot(id_=G.NEXT_GOT_ID))


def kRaise():
    return Kind('vRaise', ())


def kIndex():
    return Kind('vIndex', ())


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
        elif o := is_.get('doOtherwise'):
            collectStepMut(o.body, out)
            if then := None if o.then is None else o.then.copy():
                collectStepMut([then], out)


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
        elif th := is_.get('doThrow'):
            th.value.forbidStepMutVal(targets)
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


def newLabel(used_, want_):
    G.NEXT_LABEL_ID += 1
    return Label(id_=G.NEXT_LABEL_ID, used=used_, want=want_)


def kMade(of):
    return Kind('vMade', VMade(of))


def kCaught():
    return Kind('vCaught', ())


def kBinary(op):
    return Kind('vBinary', op)


def kVariant(tag):
    return Kind('vVariant', tag)


def kBits(name):
    return Kind('vBits', name)


def kField(name):
    return Kind('vField', name)


def kItems():
    return Kind('vItems', ())


def kWiden():
    return Kind('vWiden', ())


def intrinsicNeedsZero(id_):
    return id_ in (46, 50)


def kUnit():
    return Kind('vUnit', ())


def kNot():
    return Kind('vNot', ())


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


def kCast():
    return Kind('vCast', ())


def kCallOfC(name, of):
    return Kind('vCallOfC', VOfC(name, of))


def kText(bytes_):
    return Kind('vText', bytes_)


def kWrap():
    return Kind('vWrap', ())


def kTo():
    return Kind('vTo', ())


def kNamed(name):
    return Kind('vNamed', name)


def isOfLanguage(name):
    return name in (b'wrap', b'cast', b'embed', b'assert', b'compiles')


def pathDir(path):
    s = path
    if not s:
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
    if not b:
        return a
    if not a or indexAt(b, 0).v == 47:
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


def kEmbed(bytes_):
    return Kind('vEmbed', bytes_)


def kFlip():
    return Kind('vFlip', ())


def kTuple():
    return Kind('vTuple', ())


def hexed(n):
    return fmtStr(lambda f: f.out(b'0x').outHex_3(n))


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
    if id_ == b'fam.grown':
        return intHit(18, 1)
    if id_ == b'str.fromBytes':
        return intHit(19, 6)
    if id_ == b'str.size':
        return intHit(20, 6)
    if id_ == b'str.all':
        return intHit(21, 6)
    if id_ == b'str.same':
        return intHit(22, 6)
    if id_ == b'str.hash':
        return intHit(23, 4)
    if id_ == b'span.new':
        return intHit(24, 6)
    if id_ == b'span.size':
        return intHit(25, 6)
    if id_ == b'span.items':
        return intHit(26, 6)
    if id_ == b'span.part':
        return intHit(27, 6)
    if id_ == b'span.rest':
        return intHit(28, 4)
    if id_ == b'span.all':
        return intHit(29, 4)
    if id_ == b'span.each':
        return intHit(30, 4)
    if id_ == b'span.same':
        return intHit(31, 4)
    if id_ == b'span.begins':
        return intHit(32, 4)
    if id_ == b'span.ends':
        return intHit(33, 4)
    if id_ == b'span.has':
        return intHit(34, 4)
    if id_ == b'span.hash':
        return intHit(35, 4)
    if id_ == b'vec.fromSlice':
        return intHit(36, 4)
    if id_ == b'vec.fromIter':
        return intHit(37, 4)
    if id_ == b'vec.size':
        return intHit(38, 6)
    if id_ == b'vec.room':
        return intHit(39, 2)
    if id_ == b'vec.all':
        return intHit(40, 6)
    if id_ == b'vec.part':
        return intHit(41, 4)
    if id_ == b'vec.at':
        return intHit(42, 6)
    if id_ == b'vec.pushBack':
        return intHit(43, 6)
    if id_ == b'vec.pop':
        return intHit(44, 6)
    if id_ == b'vec.append':
        return intHit(45, 6)
    if id_ == b'vec.resize':
        return intHit(46, 6)
    if id_ == b'vec.reserve':
        return intHit(47, 2)
    if id_ == b'vec.cut':
        return intHit(48, 6)
    if id_ == b'vec.clear':
        return intHit(49, 6)
    if id_ == b'vec.added':
        return intHit(50, 6)
    if id_ == b'vec.next':
        return intHit(51, 6)
    if id_ == b'vec.commit':
        return intHit(52, 6)
    if id_ == b'vec.each':
        return intHit(53, 4)
    if id_ == b'vec.only':
        return intHit(54, 4)
    if id_ == b'map.size':
        return intHit(55, 6)
    if id_ == b'map.has':
        return intHit(56, 6)
    if id_ == b'map.get':
        return intHit(57, 6)
    if id_ == b'map.find':
        return intHit(58, 4)
    if id_ == b'map.put':
        return intHit(59, 6)
    if id_ == b'map.remove':
        return intHit(60, 6)
    if id_ == b'map.clear':
        return intHit(61, 6)
    if id_ == b'map.each':
        return intHit(62, 4)
    if id_ == b'set.fromSlice':
        return intHit(63, 4)
    if id_ == b'set.fromIter':
        return intHit(64, 4)
    if id_ == b'set.size':
        return intHit(65, 6)
    if id_ == b'set.has':
        return intHit(66, 6)
    if id_ == b'set.add':
        return intHit(67, 6)
    if id_ == b'set.remove':
        return intHit(68, 6)
    if id_ == b'set.clear':
        return intHit(69, 6)
    if id_ == b'set.each':
        return intHit(70, 4)
    if id_ == b'math.min':
        return intHit(71, 4)
    if id_ == b'math.max':
        return intHit(72, 4)
    if id_ == b'math.hash':
        return intHit(73, 4)
    if id_ == b'math.wrapAdd':
        return intHit(74, 7)
    if id_ == b'math.wrapSub':
        return intHit(75, 7)
    if id_ == b'math.wrapMul':
        return intHit(76, 7)
    if id_ == b'eq':
        return intHit(77, 7)
    if id_ == b'cmp':
        return intHit(78, 7)
    if id_ == b'iter.range':
        return intHit(79, 4)
    if id_ == b'json.parse':
        return intHit(80, 4)
    if id_ == b'toml.parse':
        return intHit(81, 4)
    if id_ == b'proc.run':
        return intHit(82, 6)
    if id_ == b'fs.abs':
        return intHit(83, 6)
    if id_ == b'fs.isDir':
        return intHit(84, 6)
    if id_ == b'fs.mkdirAll':
        return intHit(85, 6)
    if id_ == b'fs.tempDir':
        return intHit(86, 6)
    if id_ == b'fs.removeAll':
        return intHit(87, 6)
    if id_ == b'fs.exists':
        return intHit(88, 6)
    if id_ == b'fs.readDir':
        return intHit(89, 6)
    if id_ == b'os.getEnv':
        return intHit(90, 6)
    return intHit(0, 0)


def intHit(id_, targets):
    return (id_, targets)


def lookupHookFn(id_):
    if id_ == b'error.ok':
        return 93
    if id_ == b'error.why':
        return 94
    if id_ == b'trap.notFits':
        return 95
    if id_ == b'trap.byZero':
        return 96
    if id_ == b'trap.pastShift':
        return 97
    if id_ == b'trap.outside':
        return 98
    if id_ == b'trap.insidePart':
        return 99
    if id_ == b'math.mulU64':
        return 100
    if id_ == b'math.mulI64':
        return 101
    if id_ == b'gc.new':
        return 103
    if id_ == b'gc.more':
        return 104
    if id_ == b'gc.room':
        return 105
    if id_ == b'gc.pushed':
        return 106
    if id_ == b'gc.marked':
        return 107
    if id_ == b'gc.resizedFam':
        return 108
    if id_ == b'rt.started':
        return 109
    if id_ == b'rt.ended':
        return 110
    if id_ == b'cover.saved':
        return 112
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
    return Function(types=types, head=Head(params=params, throws_=False, result=None), body=body, foreign=False, said=said)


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


def noWayIn(name):
    return placeOf(name, 1).error(b'no way in: a program has an @entry fn(args: []Str) -> i32')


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
        elif s := is_.get('doYield'):
            if s.value.hasTailVal():
                return True
        elif s := is_.get('doReturn'):
            if (v := s.value) and v.hasTailVal():
                return True
        elif s := is_.get('doThrow'):
            if s.value.hasTailVal():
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


def inGo(s):
    def _fn_178(o):
        o.outChar(34)
        for x in s:
            if x in (34, 92):
                o.outChar(92).outChar(x)
            elif x >= 32 and x < 127:
                o.outChar(x)
            else:
                o.out(b'\\x').outHex_2(x, 2)
        o.outChar(34)
    return fmtStr(_fn_178)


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
    b = Buf_()
    for i in range(len(items)):
        if i != 0:
            b.extend(sep)
        b.extend(items[i])
    return bytes(b)


def scanYieldActs(all_, sc):
    for a in all_:
        is_ = a.is_
        if y := is_.get('doYield'):
            sc.yields += 1
            y.value.scanYieldVal(sc)
        elif r := is_.get('doReturn'):
            sc.hasRet = True
            if v := r.value:
                v.scanYieldVal(sc)
        elif is_.tag == 'doTail':
            sc.ok = False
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
            if er := ea.err:
                sc.locals_.append(er)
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


def bufferedTarget(target):
    return BufferedWriter.make(target)


def bufferedTarget_2(target):
    return Writer.make_3(target).bufferedFor()


def asBuffered(w):
    return BufferedWriter.make(w)


def asBuffered_2(w):
    return None


def at(v, i):
    return Item_(v, i)


def orElse(x, fallback):
    _got_179 = x
    if _got_179 is None:
        return fallback
    return _got_179


def orElse_2(x, fallback):
    _got_180 = x
    if _got_180 is None:
        return fallback
    return _got_180


def orElse_3(x, fallback):
    _got_181 = x
    if _got_181 is None:
        return fallback
    return _got_181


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
    elif x := s.is_.get('doThrow'):
        o.does_DoThrow(x)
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
    if y := x.get('vFunction'):
        return o.onFunction(y, v)
    if y := x.get('vOfC'):
        return o.onOfC(y, v)
    if y := x.get('vPlaceOfC'):
        return o.onPlaceOfC(y, v)
    if y := x.get('vSize'):
        return o.onSize(y, v)
    if y := x.get('vLocal'):
        return o.onLocal(y, v)
    if y := x.get('vGlobal'):
        return o.onGlobal(y, v)
    if (y := x.get('vNamed')) is not None:
        return o.onNamed(y, v)
    if y := x.get('vMade'):
        return o.onMade(y, v)
    if y := x.get('vUntyped'):
        return o.onUntyped(y, v)
    if y := x.get('vLambda'):
        return o.onLambda(y, v)
    if y := x.get('vLater'):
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
    if y := x.get('vWhole'):
        return o.onWhole(y, v)
    if y := x.get('vNew'):
        return o.onNew(y, v)
    if x.tag == 'vMake':
        return o.onMake(v)
    if y := x.get('vConstruct'):
        return o.onConstruct(y, v)
    if y := x.get('vNewConstruct'):
        return o.onNewConstruct(y, v)
    if y := x.get('vCall'):
        return o.onCall(y, v)
    if y := x.get('vCallOfC'):
        return o.onCallOfC(y, v)
    if (y := x.get('vThrough')) is not None:
        return o.onThrough(y, v)
    if y := x.get('vBlock'):
        return o.onBlock(y, v)
    if y := x.get('vGot'):
        return o.onGot(y, v)
    fatal(b'sk: a Kind of none')


G.c2041__tbl_ = BufferedWriter_VTable(e0_=Writer_VTable(write=Writer_Obj.unnamed, asBuffered=Writer_Obj.unnamed_2), next_=BufferedWriter_Obj.unnamed, commit=BufferedWriter_Obj.unnamed_2, flush=BufferedWriter_Obj.unnamed_3)
G.WASI_INIT = False
G.WASI_CWD_FD = -1
G.WASI_ROOT_FD = -1
G.WASI_CWD = b''
G.c1999__tbl_ = Reader_VTable(read=Reader_Obj.unnamed)
G.c2016__tbl_ = Writer_VTable(write=Writer_Obj.unnamed_3, asBuffered=Writer_Obj.unnamed_4)
G.AR_MAGIC = b'SKAR'
G.c2003__tbl_ = Writer_VTable(write=Writer_Obj.unnamed_5, asBuffered=Writer_Obj.unnamed_6)
G.c2011__tbl_ = BufferedWriter_VTable(e0_=Writer_VTable(write=Writer_Obj.unnamed_7, asBuffered=Writer_Obj.unnamed_8), next_=BufferedWriter_Obj.unnamed_4, commit=BufferedWriter_Obj.unnamed_5, flush=BufferedWriter_Obj.unnamed_6)
G.KINDS = b'||bool|Unit|||||||||a number|null|a list|||Never|pending'
G.BASICS = []
G.FORMED = {}
G.INTS = []
G.PLAIN = {}
G.C_GROUP_NAMES = b'functions consts values vars types structs opaque absent'
G.KNOWN = {}
G.FLAGS_UP = set()
G.COVERING = None
G.BUILDING = b'// sk:build'
G.TOKEN_MARKS = b'<<= >>= -> <= >= == != << += -= *= /= %= &= |= ^='
G.HEADERS = b'if when match for while loop step block defer unsafe throw break'
G.BODY_HEADERS = b'if when match for while loop step block defer unsafe'
G.ASSIGNS = b'= += -= *= /= %= <<= >>= &= |= ^='
G.FLAGS_ASKED = set()
G.ESCAPES = b'a\x07b\x08f\x0cn\nr\rt\tv\x0b\\\\\'\'""'
G.WASI_NAMES = b'{\n"consts": {\n"EACCES": ["i32", 2],\n"EAGAIN": ["i32", 6],\n"EBADF": ["i32", 8],\n"EEXIST": ["i32", 20],\n"EFAULT": ["i32", 21],\n"EINTR": ["i32", 27],\n"EINVAL": ["i32", 28],\n"EIO": ["i32", 29],\n"EISDIR": ["i32", 31],\n"ENAMETOOLONG": ["i32", 37],\n"ENOENT": ["i32", 44],\n"ENOMEM": ["i32", 48],\n"ENOTDIR": ["i32", 54],\n"EPERM": ["i32", 63],\n"ERANGE": ["i32", 68],\n"O_APPEND": ["i32", 1024],\n"O_CLOEXEC": ["i32", 524288],\n"O_CREAT": ["i32", 64],\n"O_RDONLY": ["i32", 0],\n"O_RDWR": ["i32", 2],\n"O_TRUNC": ["i32", 512],\n"O_WRONLY": ["i32", 1],\n"STDERR_FILENO": ["i32", 2],\n"STDIN_FILENO": ["i32", 0],\n"STDOUT_FILENO": ["i32", 1],\n"WASI_CLOCK_MONOTONIC": ["u32", 1],\n"WASI_CLOCK_REALTIME": ["u32", 0],\n"WASI_FD_APPEND": ["u32", 1],\n"WASI_LOOKUP_SYMLINK_FOLLOW": ["u32", 1],\n"WASI_O_CREAT": ["u32", 1],\n"WASI_O_DIRECTORY": ["u32", 2],\n"WASI_O_EXCL": ["u32", 4],\n"WASI_O_TRUNC": ["u32", 8]\n},\n"values": {\n\n},\n"functions": {\n"args_get": {"params": [["argv", ["*mut", "u32"]], ["argv_buf", ["*mut", "u8"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"args_sizes_get": {"params": [["argc", ["*mut", "u32"]], ["argv_buf_size", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"clock_time_get": {"params": [["id", "u32"], ["precision", "u64"], ["time", ["*mut", "u64"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"environ_get": {"params": [["environ", ["*mut", "u32"]], ["environ_buf", ["*mut", "u8"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"environ_sizes_get": {"params": [["count", ["*mut", "u32"]], ["buf_size", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_close": {"params": [["fd", "i32"]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_prestat_dir_name": {"params": [["fd", "i32"], ["path", ["*mut", "u8"]], ["path_len", "u32"]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_prestat_get": {"params": [["fd", "i32"], ["buf", ["*mut", ["struct", "wasi_prestat"]]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_read": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_iovec"]]], ["iovs_len", "u32"], ["nread", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"fd_write": {"params": [["fd", "i32"], ["iovs", ["*", ["struct", "wasi_ciovec"]]], ["iovs_len", "u32"], ["nwritten", ["*mut", "u32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"gc_collect": {"params": [["full", "u32"]], "result": "void", "module": "shiton_gc", "collects": true},\n"gc_manual": {"params": [["on", "u32"]], "result": "void", "module": "shiton_gc"},\n"gc_new": {"params": [["size", "u32"], ["map", ["*", "u8"]]], "result": ["*mut", "u8"], "module": "shiton_gc", "collects": true},\n"gc_room": {"params": [["heap", ["*mut", "u8"]], ["size", "u32"]], "result": "void", "module": "shiton_gc"},\n"path_open": {"params": [["dirfd", "i32"], ["dirflags", "u32"], ["path", ["*", "u8"]], ["path_len", "u32"], ["oflags", "u32"], ["fs_rights_base", "u64"], ["fs_rights_inheriting", "u64"], ["fdflags", "u32"], ["opened_fd", ["*mut", "i32"]]], "result": "i32", "module": "wasi_snapshot_preview1"},\n"proc_exit": {"params": [["rval", "i32"]], "result": "void", "never": true, "module": "wasi_snapshot_preview1"}\n},\n"vars": {\n\n},\n"structs": {\n"wasi_ciovec": {"size": 8, "align": 4, "fields": [["buf", ["*", "u8"], 0], ["buf_len", "u32", 4]]},\n"wasi_iovec": {"size": 8, "align": 4, "fields": [["buf", ["*mut", "u8"], 0], ["buf_len", "u32", 4]]},\n"wasi_prestat": {"size": 8, "align": 4, "fields": [["tag", "u8", 0], ["name_len", "u32", 4]]}\n},\n"opaque": [\n\n],\n"types": {\n\n},\n"absent": {\n\n}\n}\n'
G.SPAN_NAME = b''
G.MUT_SPAN_NAME = b''
G.c2026__tbl_ = JsonSink_VTable(onNull=JsonSink_Obj.unnamed, onBool=JsonSink_Obj.unnamed_2, onNumber=JsonSink_Obj.unnamed_3, onString=JsonSink_Obj.unnamed_4, onKey=JsonSink_Obj.unnamed_5, onArrayBegin=JsonSink_Obj.unnamed_6, onArrayEnd=JsonSink_Obj.unnamed_7, onObjectBegin=JsonSink_Obj.unnamed_8, onObjectEnd=JsonSink_Obj.unnamed_9)
G.NEXT_VAR_ID = 0
G.NEXT_GOT_ID = 0
G.NEXT_LABEL_ID = 0
G.GO_WORDS = [b'break case chan const continue default defer else for func go ', b'goto if import interface map package range return select ', b'struct switch type var any bool string true false nil iota len ', b'cap append copy make new min max clear close complex delete ', b'imag panic print println real recover int uint int8 int16 ', b'int32 int64 uint8 uint16 uint32 uint64 uintptr float32 float64 ', b'error byte rune comparable fallthrough debug fmt os syscall ', b'time unsafe main init']
G.GO_RUNTIME = b'//go:build go1.23\n\n// What a program of Shiton stands on, as Go: it is the first part of each file\n// bin/shiton/go.sk writes. What ends in __ or has c__ before it is ours: no name\n// of a program is so.\n//\n// A *T is a pointer of Go\'s, nil where a ?*T is none; what else may be none is\n// a maybe__. A []T is a slice, and so is a Vec, whose room is all its own. An\n// error is a panic, for the first who has an else.\npackage main\n\nimport (\n\t"bytes"\n\t"errors"\n\t"fmt"\n\t"os"\n\t"os/exec"\n\t"path/filepath"\n\t"runtime/debug"\n\t"syscall"\n\t"time"\n\t"unsafe"\n)\n\ntype signed__ interface {\n\t~int8 | ~int16 | ~int32 | ~int64\n}\n\ntype unsigned__ interface {\n\t~uint8 | ~uint16 | ~uint32 | ~uint64\n}\n\ntype int__ interface{ signed__ | unsigned__ }\n\ntype maybe__[T any] struct {\n\tv  T\n\tok bool\n}\n\nfunc some__[T any](x T) maybe__[T] { return maybe__[T]{x, true} }\n\n// ---- the end of a program ---------------------------------------------------\n\n// Of what the language does not let be, as a wasm has it: status 134 is an\n// abort\'s.\nfunc stop__(text string) {\n\tos.Stderr.WriteString("sk: " + text + "\\n")\n\tend__(134)\n}\n\n// What is done before a program is over, however it is: go.sk says it of one\n// whose statements are counted, which writes down those it came to.\nvar atEnd__ func()\n\nfunc ended__() {\n\tif end := atEnd__; end != nil {\n\t\tatEnd__ = nil\n\t\tend()\n\t}\n}\n\nfunc end__(status int) {\n\tended__()\n\tos.Exit(status)\n}\n\nfunc over__() { stop__("a number does not fit") }\n\nfunc outside__(at, count int) { stop__(fmt.Sprintf("%d of %d", at, count)) }\n\n// ---- numbers ----------------------------------------------------------------\n\nfunc cmp__[T int__](a, b T) int32 {\n\tif a < b {\n\t\treturn -1\n\t}\n\tif a > b {\n\t\treturn 1\n\t}\n\treturn 0\n}\n\nfunc add__[T signed__](a, b T) T {\n\tc := a + b\n\tif (c < a) != (b < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc addU__[T unsigned__](a, b T) T {\n\tc := a + b\n\tif c < a {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc sub__[T signed__](a, b T) T {\n\tc := a - b\n\tif (c > a) != (b < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc subU__[T unsigned__](a, b T) T {\n\tif b > a {\n\t\tover__()\n\t}\n\treturn a - b\n}\n\nfunc mul__[T signed__](a, b T) T {\n\tc := a * b\n\tif b != 0 && (c/b != a || b == -1 && a < 0 && c < 0) {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc mulU__[T unsigned__](a, b T) T {\n\tc := a * b\n\tif b != 0 && c/b != a {\n\t\tover__()\n\t}\n\treturn c\n}\n\nfunc quotient__[T signed__](a, b T) T {\n\tif b == 0 {\n\t\tstop__("a division by 0")\n\t}\n\tif b == -1 && a < 0 && -a < 0 {\n\t\tover__()\n\t}\n\treturn a / b\n}\n\nfunc quotientU__[T unsigned__](a, b T) T {\n\tif b == 0 {\n\t\tstop__("a division by 0")\n\t}\n\treturn a / b\n}\n\nfunc rest__[T signed__](a, b T) T { return a - quotient__(a, b)*b }\n\nfunc restU__[T unsigned__](a, b T) T { return a - quotientU__(a, b)*b }\n\nfunc by__[T int__](x T, width uint64) uint64 {\n\tif x < 0 || uint64(x) >= width {\n\t\tstop__("a shift by more than there is")\n\t}\n\treturn uint64(x)\n}\n\nfunc to__[T, S int__](x S) T {\n\ty := T(x)\n\tif S(y) != x || (y < 0) != (x < 0) {\n\t\tover__()\n\t}\n\treturn y\n}\n\nfunc bit__[T int__](x bool) T {\n\tif x {\n\t\treturn 1\n\t}\n\treturn 0\n}\n\nfunc and__(a, b bool) bool { return a && b }\nfunc or__(a, b bool) bool  { return a || b }\n\n// ---- places -----------------------------------------------------------------\n\nfunc in__(at, count uint32) uint32 {\n\tif at >= count {\n\t\toutside__(int(at), int(count))\n\t}\n\treturn at\n}\n\nfunc at__[T any](s []T, at uint32) *T {\n\tif uint64(at) >= uint64(len(s)) {\n\t\toutside__(int(at), len(s))\n\t}\n\treturn &s[at]\n}\n\n// Where the first is, or would be: of none of what there is room for, too.\nfunc items__[T any](s []T) *T { return unsafe.SliceData(s) }\n\nfunc part__[T any](s []T, off, count uint32) []T {\n\tif uint64(off) > uint64(len(s)) || uint64(count) > uint64(len(s))-uint64(off) {\n\t\toutside__(int(uint64(off)+uint64(count)), len(s))\n\t}\n\treturn s[off : off+count]\n}\n\nfunc pushBack__[T any](v *[]T, item T) struct{} {\n\t*v = append(*v, item)\n\treturn struct{}{}\n}\n\nfunc append__[T any](v *[]T, items []T) struct{} {\n\t*v = append(*v, items...)\n\treturn struct{}{}\n}\n\nfunc popNil__[T any](v *[]T) T {\n\tvar zero T\n\ts := *v\n\tn := len(s)\n\tif n == 0 {\n\t\treturn zero\n\t}\n\tx := s[n-1]\n\ts[n-1] = zero\n\t*v = s[:n-1]\n\treturn x\n}\n\nfunc popMaybe__[T any](v *[]T) maybe__[T] {\n\ts := *v\n\tn := len(s)\n\tif n == 0 {\n\t\treturn maybe__[T]{}\n\t}\n\tvar zero T\n\tx := s[n-1]\n\ts[n-1] = zero\n\t*v = s[:n-1]\n\treturn some__(x)\n}\n\nfunc reserve__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tn := int(count)\n\tif n > cap(s) {\n\t\tout := make([]T, len(s), n)\n\t\tcopy(out, s)\n\t\t*v = out\n\t}\n\treturn struct{}{}\n}\n\nfunc cut__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tif uint64(count) > uint64(len(s)) {\n\t\toutside__(int(count), len(s))\n\t}\n\tclear(s[count:])\n\t*v = s[:count]\n\treturn struct{}{}\n}\n\nfunc clear__[T any](v *[]T) struct{} {\n\tclear(*v)\n\t*v = nil\n\treturn struct{}{}\n}\n\nfunc hasMap__[K comparable, V any](m *map[K]V, k K) bool {\n\t_, ok := (*m)[k]\n\treturn ok\n}\n\nfunc hasMapBytes__[V any](m *map[string]V, k []byte) bool {\n\t_, ok := (*m)[string(k)]\n\treturn ok\n}\n\nfunc getMapNil__[K comparable, V any](m *map[K]V, k K) V {\n\treturn (*m)[k]\n}\n\nfunc getMapBytesNil__[V any](m *map[string]V, k []byte) V {\n\treturn (*m)[string(k)]\n}\n\nfunc getMapMaybe__[K comparable, V any](m *map[K]V, k K) maybe__[V] {\n\tv, ok := (*m)[k]\n\tif !ok {\n\t\treturn maybe__[V]{}\n\t}\n\treturn some__(v)\n}\n\nfunc getMapBytesMaybe__[V any](m *map[string]V, k []byte) maybe__[V] {\n\tv, ok := (*m)[string(k)]\n\tif !ok {\n\t\treturn maybe__[V]{}\n\t}\n\treturn some__(v)\n}\n\nfunc putMap__[K comparable, V any](m *map[K]V, k K, v V) struct{} {\n\tif *m == nil {\n\t\t*m = make(map[K]V)\n\t}\n\t(*m)[k] = v\n\treturn struct{}{}\n}\n\nfunc removeMap__[K comparable, V any](m *map[K]V, k K) bool {\n\tif *m == nil {\n\t\treturn false\n\t}\n\t_, ok := (*m)[k]\n\tif ok {\n\t\tdelete(*m, k)\n\t}\n\treturn ok\n}\n\nfunc removeMapBytes__[V any](m *map[string]V, k []byte) bool {\n\tif *m == nil {\n\t\treturn false\n\t}\n\t_, ok := (*m)[string(k)]\n\tif ok {\n\t\tdelete(*m, string(k))\n\t}\n\treturn ok\n}\n\nfunc clearMap__[K comparable, V any](m *map[K]V) struct{} {\n\tclear(*m)\n\treturn struct{}{}\n}\n\nfunc added__[T any](v *[]T) *T {\n\tvar zero T\n\t*v = append(*v, zero)\n\treturn &(*v)[len(*v)-1]\n}\n\nfunc addedInit__[T any](v *[]T, init func(*T) struct{}) *T {\n\tvar zero T\n\t*v = append(*v, zero)\n\tp := &(*v)[len(*v)-1]\n\tinit(p)\n\treturn p\n}\n\nfunc resizeVecInit__[T any](v *[]T, count uint32, init func(*T) struct{}) struct{} {\n\told := len(*v)\n\tresizeVec__(v, count)\n\tfor i := old; i < len(*v); i++ {\n\t\tinit(&(*v)[i])\n\t}\n\treturn struct{}{}\n}\n\nfunc copy__[T any](to, of []T) struct{} {\n\tif len(of) > len(to) {\n\t\toutside__(len(of), len(to))\n\t}\n\tcopy(to, of)\n\treturn struct{}{}\n}\n\nfunc resizeVec__[T any](v *[]T, count uint32) struct{} {\n\ts := *v\n\tn := int(count)\n\tif n <= len(s) {\n\t\tclear(s[n:])\n\t\t*v = s[:n]\n\t\treturn struct{}{}\n\t}\n\tif n <= cap(s) {\n\t\told := len(s)\n\t\t*v = s[:n]\n\t\tclear((*v)[old:])\n\t\treturn struct{}{}\n\t}\n\tmore := make([]T, n, max(cap(s)*2, n))\n\tcopy(more, s)\n\t*v = more\n\treturn struct{}{}\n}\n\nfunc bufNext__(v *[]byte, need uint32) []byte {\n\ts := *v\n\tn := len(s)\n\twant := n + int(need)\n\tif want > cap(s) {\n\t\tnc := cap(s) * 2\n\t\tif nc < want {\n\t\t\tnc = want\n\t\t}\n\t\tif nc < 64 {\n\t\t\tnc = 64\n\t\t}\n\t\tmore := make([]byte, n, nc)\n\t\tcopy(more, s)\n\t\t*v = more\n\t\ts = more\n\t}\n\treturn s[n:cap(s)]\n}\n\nfunc bufCommit__(v *[]byte, count uint32) struct{} {\n\ts := *v\n\tif uint64(len(s))+uint64(count) > uint64(cap(s)) {\n\t\toutside__(len(s)+int(count), cap(s))\n\t}\n\t*v = s[:len(s)+int(count)]\n\treturn struct{}{}\n}\n\nfunc swap__[T any](a, b *T) struct{} { *a, *b = *b, *a; return struct{}{} }\n\nfunc bytesOf__(text string) []byte { return unsafe.Slice(unsafe.StringData(text), len(text)) }\n\n// ---- what is made, and what ends --------------------------------------------\n\nfunc made__[T any](construct func(x *T)) T {\n\tvar x T\n\tconstruct(&x)\n\treturn x\n}\n\nfunc madeNew__[T any](construct func(x *T)) *T {\n\tx := new(T)\n\tconstruct(x)\n\treturn x\n}\n\nfunc ptr__[T any](x T) *T { return &x }\n\n// A for of one turn, whose steps are those of a block: whatever leaves it, the\n// end is come to.\nfunc ending__(end func()) func(func() bool) {\n\treturn func(steps func() bool) {\n\t\tdefer end()\n\t\tsteps()\n\t}\n}\n\n// ---- WASI preview1 host runtime ---------------------------------------------\n\ntype c__wasi_ciovec struct {\n\tbuf     *uint8\n\tbuf_len uint32\n}\n\ntype c__wasi_iovec struct {\n\tbuf     *uint8\n\tbuf_len uint32\n}\n\ntype c__wasi_prestat struct {\n\ttag      uint8\n\tname_len uint32\n}\n\nvar startTime__ = time.Now()\n\nfunc wasiErrno__(err error) int32 {\n\tif err == nil {\n\t\treturn 0\n\t}\n\tif errors.Is(err, exec.ErrNotFound) {\n\t\treturn 44\n\t}\n\tvar e syscall.Errno\n\tif errors.As(err, &e) {\n\t\tswitch e {\n\t\tcase syscall.EACCES:\n\t\t\treturn 2\n\t\tcase syscall.EAGAIN:\n\t\t\treturn 6\n\t\tcase syscall.EBADF:\n\t\t\treturn 8\n\t\tcase syscall.EEXIST:\n\t\t\treturn 20\n\t\tcase syscall.EFAULT:\n\t\t\treturn 21\n\t\tcase syscall.EINTR:\n\t\t\treturn 27\n\t\tcase syscall.EINVAL:\n\t\t\treturn 28\n\t\tcase syscall.EIO:\n\t\t\treturn 29\n\t\tcase syscall.EISDIR:\n\t\t\treturn 31\n\t\tcase syscall.ENAMETOOLONG:\n\t\t\treturn 37\n\t\tcase syscall.ENOENT:\n\t\t\treturn 44\n\t\tcase syscall.ENOMEM:\n\t\t\treturn 48\n\t\tcase syscall.ENOTDIR:\n\t\t\treturn 54\n\t\tcase syscall.EPERM:\n\t\t\treturn 63\n\t\tcase syscall.ERANGE:\n\t\t\treturn 68\n\t\t}\n\t}\n\treturn 29\n}\n\nfunc c__proc_exit(status int32) { end__(int(status & 0xff)) }\n\nfunc c__fd_read(fd int32, iovs *c__wasi_iovec, iovs_len uint32, nread *uint32) int32 {\n\tif iovs_len == 0 {\n\t\t*nread = 0\n\t\treturn 0\n\t}\n\tvecs := unsafe.Slice(iovs, iovs_len)\n\tfor _, iov := range vecs {\n\t\tif iov.buf_len == 0 {\n\t\t\tcontinue\n\t\t}\n\t\tbuf := unsafe.Slice(iov.buf, iov.buf_len)\n\t\tfor {\n\t\t\tn, err := syscall.Read(int(fd), buf)\n\t\t\tif err == syscall.EINTR {\n\t\t\t\tcontinue\n\t\t\t}\n\t\t\tif err != nil {\n\t\t\t\treturn wasiErrno__(err)\n\t\t\t}\n\t\t\t*nread = uint32(n)\n\t\t\treturn 0\n\t\t}\n\t}\n\t*nread = 0\n\treturn 0\n}\n\nfunc c__fd_write(fd int32, iovs *c__wasi_ciovec, iovs_len uint32, nwritten *uint32) int32 {\n\tif iovs_len == 0 {\n\t\t*nwritten = 0\n\t\treturn 0\n\t}\n\tvecs := unsafe.Slice(iovs, iovs_len)\n\tfor _, iov := range vecs {\n\t\tif iov.buf_len == 0 {\n\t\t\tcontinue\n\t\t}\n\t\tbuf := unsafe.Slice(iov.buf, iov.buf_len)\n\t\tfor {\n\t\t\tn, err := syscall.Write(int(fd), buf)\n\t\t\tif err == syscall.EINTR {\n\t\t\t\tcontinue\n\t\t\t}\n\t\t\tif err != nil {\n\t\t\t\treturn wasiErrno__(err)\n\t\t\t}\n\t\t\t*nwritten = uint32(n)\n\t\t\treturn 0\n\t\t}\n\t}\n\t*nwritten = 0\n\treturn 0\n}\n\nfunc c__fd_close(fd int32) int32 {\n\treturn wasiErrno__(syscall.Close(int(fd)))\n}\n\nfunc c__fd_prestat_get(fd int32, buf *c__wasi_prestat) int32 {\n\tif fd == 3 || fd == 4 {\n\t\tbuf.tag = 0\n\t\tbuf.name_len = 1\n\t\treturn 0\n\t}\n\treturn 8\n}\n\nfunc c__fd_prestat_dir_name(fd int32, path *uint8, path_len uint32) int32 {\n\tvar ch byte\n\tswitch fd {\n\tcase 3:\n\t\tch = \'.\'\n\tcase 4:\n\t\tch = \'/\'\n\tdefault:\n\t\treturn 8\n\t}\n\tif path_len > 0 {\n\t\tunsafe.Slice(path, path_len)[0] = ch\n\t}\n\treturn 0\n}\n\nfunc c__path_open(dirfd int32, dirflags uint32, path *uint8, path_len uint32, oflags uint32, rightsBase uint64, rightsInh uint64, fdflags uint32, openedFd *int32) int32 {\n\trel := ""\n\tif path_len > 0 {\n\t\trel = string(unsafe.Slice(path, path_len))\n\t}\n\tvar full string\n\tswitch dirfd {\n\tcase 3:\n\t\tfull = rel\n\tcase 4:\n\t\tif rel == "." || rel == "" {\n\t\t\tfull = "/"\n\t\t} else {\n\t\t\tfull = "/" + rel\n\t\t}\n\tdefault:\n\t\treturn 8\n\t}\n\twantRead := rightsBase&0x2 != 0\n\twantWrite := rightsBase&0x40 != 0\n\tflags := syscall.O_CLOEXEC\n\tswitch {\n\tcase wantRead && wantWrite:\n\t\tflags |= syscall.O_RDWR\n\tcase wantWrite:\n\t\tflags |= syscall.O_WRONLY\n\tdefault:\n\t\tflags |= syscall.O_RDONLY\n\t}\n\tif oflags&1 != 0 {\n\t\tflags |= syscall.O_CREAT\n\t}\n\tif oflags&2 != 0 {\n\t\tflags |= syscall.O_DIRECTORY\n\t}\n\tif oflags&4 != 0 {\n\t\tflags |= syscall.O_EXCL\n\t}\n\tif oflags&8 != 0 {\n\t\tflags |= syscall.O_TRUNC\n\t}\n\tif fdflags&1 != 0 {\n\t\tflags |= syscall.O_APPEND\n\t}\n\tfor {\n\t\tfd, err := syscall.Open(full, flags, 0o666)\n\t\tif err == syscall.EINTR {\n\t\t\tcontinue\n\t\t}\n\t\tif err != nil {\n\t\t\treturn wasiErrno__(err)\n\t\t}\n\t\t*openedFd = int32(fd)\n\t\treturn 0\n\t}\n}\n\nfunc c__clock_time_get(id uint32, precision uint64, out *uint64) int32 {\n\tif id == 0 {\n\t\t*out = uint64(time.Now().UnixNano())\n\t} else {\n\t\t*out = uint64(time.Since(startTime__).Nanoseconds())\n\t}\n\treturn 0\n}\n\n// ---- host OS intrinsics -----------------------------------------------------\n\nfunc procRun__(argv []string, stdin []byte, out *string, errOut *string) int32 {\n\tif len(argv) == 0 {\n\t\treturn -28\n\t}\n\tcmd := exec.Command(argv[0], argv[1:]...)\n\tif len(stdin) > 0 {\n\t\tcmd.Stdin = bytes.NewReader(stdin)\n\t}\n\tvar so, se bytes.Buffer\n\tcmd.Stdout = &so\n\tcmd.Stderr = &se\n\terr := cmd.Run()\n\t*out = so.String()\n\t*errOut = se.String()\n\tif err == nil {\n\t\treturn 0\n\t}\n\tvar ee *exec.ExitError\n\tif errors.As(err, &ee) {\n\t\tif ws, ok := ee.Sys().(syscall.WaitStatus); ok && ws.Signaled() {\n\t\t\treturn 128 + int32(ws.Signal())\n\t\t}\n\t\tcode := ee.ExitCode()\n\t\tif code < 0 {\n\t\t\treturn 128\n\t\t}\n\t\treturn int32(code)\n\t}\n\treturn -wasiErrno__(err)\n}\n\nfunc fsAbs__(path string, out *string) int32 {\n\tabs, err := filepath.Abs(path)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tif resolved, err := filepath.EvalSymlinks(abs); err == nil {\n\t\tabs = resolved\n\t}\n\t*out = abs\n\treturn 0\n}\n\nfunc fsIsDir__(path string) bool {\n\tinfo, err := os.Stat(path)\n\treturn err == nil && info.IsDir()\n}\n\nfunc fsMkdirAll__(path string) int32 {\n\tif path == "" {\n\t\treturn 0\n\t}\n\treturn wasiErrno__(os.MkdirAll(path, 0o777))\n}\n\nfunc fsTempDir__(prefix string, out *string) int32 {\n\tdir, err := os.MkdirTemp("", prefix)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tif resolved, err := filepath.EvalSymlinks(dir); err == nil {\n\t\tdir = resolved\n\t}\n\t*out = dir\n\treturn 0\n}\n\nfunc fsRemoveAll__(path string) int32 {\n\treturn wasiErrno__(os.RemoveAll(path))\n}\n\nfunc fsExists__(path string) bool {\n\t_, err := os.Stat(path)\n\treturn err == nil\n}\n\nfunc fsReadDir__(path string, out *[]string) int32 {\n\tentries, err := os.ReadDir(path)\n\tif err != nil {\n\t\treturn wasiErrno__(err)\n\t}\n\tnames := make([]string, len(entries))\n\tfor i, e := range entries {\n\t\tnames[i] = e.Name()\n\t}\n\t*out = names\n\treturn 0\n}\n\nfunc osGetEnv__(name string, out *string) bool {\n\tv, ok := os.LookupEnv(name)\n\tif ok {\n\t\t*out = v\n\t}\n\treturn ok\n}\n\n// ---- the program ------------------------------------------------------------\n\n// A program is a compiler, mostly, which is done before it has filled the memory:\n// the collector may come later than Go has it, unless GOGC says when.\nfunc run__(main func(args []string) int32) {\n\tif os.Getenv("GOGC") == "" {\n\t\tdebug.SetGCPercent(400)\n\t}\n\t// Of a panic too, which goes on after it.\n\tdefer ended__()\n\tc__proc_exit(main(os.Args))\n}\n'
G.USAGE = [b'usage: shiton cc -o OUT.wasm|OUT.go|OUT.py|OUT.ir [--name NAME]', b'           [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...', b'       shiton ar -o OUT.a [--c NAMES.json]... FILE...', b'       shiton ar -t LIB.a', b'       shiton bind CLANG OUT.json LIBC-INCLUDE [--of DIR|TAR] [--with DIR|TAR]... HEADER...', b'       shiton check [--flag NAME]... [--c NAMES.json]... FILE.sk|LIB.a...', b'       shiton fmt FILE.sk...']


if __name__ == "__main__":
    run_(main)

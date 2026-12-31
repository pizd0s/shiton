//go:build go1.23

// What a program of Shiton stands on, as Go: it is the first part of each file
// bin/shiton/go.sk writes. What ends in __ or has c__ before it is ours: no name
// of a program is so.
//
// A *T is a pointer of Go's, nil where a ?*T is none; what else may be none is
// a maybe__. A []T is a slice, and so is a Vec, whose room is all its own. An
// error is a panic, for the first who has an else.
package main

import (
	"bytes"
	"errors"
	"fmt"
	mathBig__ "math/big"
	"os"
	"os/exec"
	"path/filepath"
	"runtime/debug"
	"syscall"
	"time"
	"unsafe"
)

type signed__ interface {
	~int8 | ~int16 | ~int32 | ~int64
}

type unsigned__ interface {
	~uint8 | ~uint16 | ~uint32 | ~uint64
}

type int__ interface{ signed__ | unsigned__ }

type maybe__[T any] struct {
	v  T
	ok bool
}

func some__[T any](x T) maybe__[T] { return maybe__[T]{x, true} }

// ---- the end of a program ---------------------------------------------------

// Of what the language does not let be, as a wasm has it: status 134 is an
// abort's.
func stop__(text string) {
	os.Stderr.WriteString("sk: " + text + "\n")
	end__(134)
}

// What is done before a program is over, however it is: go.sk says it of one
// whose statements are counted, which writes down those it came to.
var atEnd__ func()

func ended__() {
	if end := atEnd__; end != nil {
		atEnd__ = nil
		end()
	}
}

func end__(status int) {
	ended__()
	os.Exit(status)
}

func over__() { stop__("a number does not fit") }

func outside__(at, count int) { stop__(fmt.Sprintf("%d of %d", at, count)) }

// ---- numbers ----------------------------------------------------------------

func cmp__[T int__](a, b T) int32 {
	if a < b {
		return -1
	}
	if a > b {
		return 1
	}
	return 0
}

func add__[T signed__](a, b T) T {
	c := a + b
	if (c < a) != (b < 0) {
		over__()
	}
	return c
}

func addU__[T unsigned__](a, b T) T {
	c := a + b
	if c < a {
		over__()
	}
	return c
}

func sub__[T signed__](a, b T) T {
	c := a - b
	if (c > a) != (b < 0) {
		over__()
	}
	return c
}

func subU__[T unsigned__](a, b T) T {
	if b > a {
		over__()
	}
	return a - b
}

func mul__[T signed__](a, b T) T {
	c := a * b
	if b != 0 && (c/b != a || b == -1 && a < 0 && c < 0) {
		over__()
	}
	return c
}

func mulU__[T unsigned__](a, b T) T {
	c := a * b
	if b != 0 && c/b != a {
		over__()
	}
	return c
}

func quotient__[T signed__](a, b T) T {
	if b == 0 {
		stop__("a division by 0")
	}
	if b == -1 && a < 0 && -a < 0 {
		over__()
	}
	return a / b
}

func quotientU__[T unsigned__](a, b T) T {
	if b == 0 {
		stop__("a division by 0")
	}
	return a / b
}

func rest__[T signed__](a, b T) T { return a - quotient__(a, b)*b }

func restU__[T unsigned__](a, b T) T { return a - quotientU__(a, b)*b }

func by__[T int__](x T, width uint64) uint64 {
	if x < 0 || uint64(x) >= width {
		stop__("a shift by more than there is")
	}
	return uint64(x)
}

func bit__[T int__](x bool) T {
	if x {
		return 1
	}
	return 0
}

func and__(a, b bool) bool { return a && b }
func or__(a, b bool) bool  { return a || b }

// ---- arbitrary-precision Int ------------------------------------------------

// Canonical value-comparable arbitrary-precision integer:
//   - big == "": small holds the exact int64 value (zero is {0, ""}).
//   - big != "": value is outside int64; small is +1 or -1 and big holds
//     canonical big-endian magnitude bytes without leading zeros.
type bigInt__ struct {
	small int64
	big   string
}

func (x bigInt__) toBig__() *mathBig__.Int {
	if x.big == "" {
		return mathBig__.NewInt(x.small)
	}
	z := new(mathBig__.Int).SetBytes([]byte(x.big))
	if x.small < 0 {
		z.Neg(z)
	}
	return z
}

func bigNorm__(z *mathBig__.Int) bigInt__ {
	if z.IsInt64() {
		return bigInt__{small: z.Int64()}
	}
	return bigInt__{small: int64(z.Sign()), big: string(z.Bytes())}
}

func bigFromU64__(x uint64) bigInt__ {
	if x <= 0x7fff_ffff_ffff_ffff {
		return bigInt__{small: int64(x)}
	}
	return bigNorm__(new(mathBig__.Int).SetUint64(x))
}

func bigFromI64__(x int64) bigInt__ {
	return bigInt__{small: x}
}

func bigToU64__(x bigInt__) maybe__[uint64] {
	if x.big == "" {
		if x.small < 0 {
			return maybe__[uint64]{}
		}
		return some__(uint64(x.small))
	}
	if x.small < 0 {
		return maybe__[uint64]{}
	}
	z := x.toBig__()
	if !z.IsUint64() {
		return maybe__[uint64]{}
	}
	return some__(z.Uint64())
}

func bigToI64__(x bigInt__) maybe__[int64] {
	if x.big != "" {
		return maybe__[int64]{}
	}
	return some__(x.small)
}

func bigNeg__(a bigInt__) bigInt__ {
	if a.big == "" {
		if a.small != -1<<63 {
			return bigInt__{small: -a.small}
		}
		return bigNorm__(new(mathBig__.Int).Neg(mathBig__.NewInt(a.small)))
	}
	return bigInt__{small: -a.small, big: a.big}
}

func bigBitNot__(a bigInt__) bigInt__ {
	if a.big == "" {
		return bigInt__{small: ^a.small}
	}
	z := a.toBig__()
	return bigNorm__(z.Not(z))
}

func bigAdd__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" {
		c := a.small + b.small
		if (c < a.small) == (b.small < 0) {
			return bigInt__{small: c}
		}
	}
	za := a.toBig__()
	return bigNorm__(za.Add(za, b.toBig__()))
}

func bigSub__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" {
		c := a.small - b.small
		if (c > a.small) == (b.small < 0) {
			return bigInt__{small: c}
		}
	}
	za := a.toBig__()
	return bigNorm__(za.Sub(za, b.toBig__()))
}

func bigMul__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" {
		if a.small == int64(int32(a.small)) && b.small == int64(int32(b.small)) {
			return bigInt__{small: a.small * b.small}
		}
	}
	za := a.toBig__()
	return bigNorm__(za.Mul(za, b.toBig__()))
}

func bigDiv__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" && !(a.small == -1<<63 && b.small == -1) {
		return bigInt__{small: a.small / b.small}
	}
	za := a.toBig__()
	return bigNorm__(za.Quo(za, b.toBig__()))
}

func bigRem__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" {
		if a.small == -1<<63 && b.small == -1 {
			return bigInt__{}
		}
		return bigInt__{small: a.small % b.small}
	}
	za := a.toBig__()
	return bigNorm__(za.Rem(za, b.toBig__()))
}

func bigBitAnd__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" {
		return bigInt__{small: a.small & b.small}
	}
	za := a.toBig__()
	return bigNorm__(za.And(za, b.toBig__()))
}

func bigBitOr__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" {
		return bigInt__{small: a.small | b.small}
	}
	za := a.toBig__()
	return bigNorm__(za.Or(za, b.toBig__()))
}

func bigBitXor__(a, b bigInt__) bigInt__ {
	if a.big == "" && b.big == "" {
		return bigInt__{small: a.small ^ b.small}
	}
	za := a.toBig__()
	return bigNorm__(za.Xor(za, b.toBig__()))
}

func bigShl__(a bigInt__, n uint32) bigInt__ {
	if a.big == "" && a.small == 0 {
		return a
	}
	za := a.toBig__()
	return bigNorm__(za.Lsh(za, uint(n)))
}

func bigShr__(a bigInt__, n uint32) bigInt__ {
	if a.big == "" {
		if n >= 63 {
			return bigInt__{small: a.small >> 63}
		}
		return bigInt__{small: a.small >> n}
	}
	za := a.toBig__()
	return bigNorm__(za.Rsh(za, uint(n)))
}

func bigCmp__(a, b bigInt__) int32 {
	if a.big == "" && b.big == "" {
		return cmp__(a.small, b.small)
	}
	if a.big == "" {
		return -int32(b.small)
	}
	if b.big == "" {
		return int32(a.small)
	}
	if a.small != b.small {
		return cmp__(a.small, b.small)
	}
	c := cmp__(int64(len(a.big)), int64(len(b.big)))
	if c == 0 {
		if a.big < b.big {
			c = -1
		} else if a.big > b.big {
			c = 1
		}
	}
	if a.small < 0 {
		return -c
	}
	return c
}

func bigHash__(x bigInt__) uint32 {
	u := uint64(x.small)
	u ^= u >> 33
	u *= 0xff51afd7ed558ccd
	u ^= u >> 33
	h := uint32(u)
	for i := 0; i < len(x.big); i++ {
		h = (h ^ uint32(x.big[i])) * 0x01000193
	}
	return h ^ (h >> 16)
}

// ---- places -----------------------------------------------------------------

func in__(at, count uint32) uint32 {
	if at >= count {
		outside__(int(at), int(count))
	}
	return at
}

func at__[T any](s []T, at uint32) *T {
	if uint64(at) >= uint64(len(s)) {
		outside__(int(at), len(s))
	}
	return &s[at]
}

// Where the first is, or would be: of none of what there is room for, too.
func items__[T any](s []T) *T { return unsafe.SliceData(s) }

func part__[T any](s []T, off, count uint32) []T {
	if uint64(off) > uint64(len(s)) || uint64(count) > uint64(len(s))-uint64(off) {
		outside__(int(uint64(off)+uint64(count)), len(s))
	}
	return s[off : off+count]
}

func pushBack__[T any](v *[]T, item T) struct{} {
	*v = append(*v, item)
	return struct{}{}
}

func append__[T any](v *[]T, items []T) struct{} {
	*v = append(*v, items...)
	return struct{}{}
}

func popNil__[T any](v *[]T) T {
	var zero T
	s := *v
	n := len(s)
	if n == 0 {
		return zero
	}
	x := s[n-1]
	s[n-1] = zero
	*v = s[:n-1]
	return x
}

func popMaybe__[T any](v *[]T) maybe__[T] {
	s := *v
	n := len(s)
	if n == 0 {
		return maybe__[T]{}
	}
	var zero T
	x := s[n-1]
	s[n-1] = zero
	*v = s[:n-1]
	return some__(x)
}

func reserve__[T any](v *[]T, count uint32) struct{} {
	s := *v
	n := int(count)
	if n > cap(s) {
		out := make([]T, len(s), n)
		copy(out, s)
		*v = out
	}
	return struct{}{}
}

func cut__[T any](v *[]T, count uint32) struct{} {
	s := *v
	if uint64(count) > uint64(len(s)) {
		outside__(int(count), len(s))
	}
	clear(s[count:])
	*v = s[:count]
	return struct{}{}
}

func clear__[T any](v *[]T) struct{} {
	clear(*v)
	*v = nil
	return struct{}{}
}

func hasMap__[K comparable, V any](m *map[K]V, k K) bool {
	_, ok := (*m)[k]
	return ok
}

func hasMapBytes__[V any](m *map[string]V, k []byte) bool {
	_, ok := (*m)[string(k)]
	return ok
}

func getMapNil__[K comparable, V any](m *map[K]V, k K) V {
	return (*m)[k]
}

func getMapBytesNil__[V any](m *map[string]V, k []byte) V {
	return (*m)[string(k)]
}

func getMapMaybe__[K comparable, V any](m *map[K]V, k K) maybe__[V] {
	v, ok := (*m)[k]
	if !ok {
		return maybe__[V]{}
	}
	return some__(v)
}

func getMapBytesMaybe__[V any](m *map[string]V, k []byte) maybe__[V] {
	v, ok := (*m)[string(k)]
	if !ok {
		return maybe__[V]{}
	}
	return some__(v)
}

func putMap__[K comparable, V any](m *map[K]V, k K, v V) struct{} {
	if *m == nil {
		*m = make(map[K]V)
	}
	(*m)[k] = v
	return struct{}{}
}

func removeMap__[K comparable, V any](m *map[K]V, k K) bool {
	if *m == nil {
		return false
	}
	_, ok := (*m)[k]
	if ok {
		delete(*m, k)
	}
	return ok
}

func removeMapBytes__[V any](m *map[string]V, k []byte) bool {
	if *m == nil {
		return false
	}
	_, ok := (*m)[string(k)]
	if ok {
		delete(*m, string(k))
	}
	return ok
}

func clearMap__[K comparable, V any](m *map[K]V) struct{} {
	clear(*m)
	return struct{}{}
}

func added__[T any](v *[]T) *T {
	var zero T
	*v = append(*v, zero)
	return &(*v)[len(*v)-1]
}

func addedInit__[T any](v *[]T, init func(*T) struct{}) *T {
	var zero T
	*v = append(*v, zero)
	p := &(*v)[len(*v)-1]
	init(p)
	return p
}

func resizeVecInit__[T any](v *[]T, count uint32, init func(*T) struct{}) struct{} {
	old := len(*v)
	resizeVec__(v, count)
	for i := old; i < len(*v); i++ {
		init(&(*v)[i])
	}
	return struct{}{}
}

func copy__[T any](to, of []T) struct{} {
	if len(of) > len(to) {
		outside__(len(of), len(to))
	}
	copy(to, of)
	return struct{}{}
}

func resizeVec__[T any](v *[]T, count uint32) struct{} {
	s := *v
	n := int(count)
	if n <= len(s) {
		clear(s[n:])
		*v = s[:n]
		return struct{}{}
	}
	if n <= cap(s) {
		old := len(s)
		*v = s[:n]
		clear((*v)[old:])
		return struct{}{}
	}
	more := make([]T, n, max(cap(s)*2, n))
	copy(more, s)
	*v = more
	return struct{}{}
}

func bufNext__(v *[]byte, need uint32) []byte {
	s := *v
	n := len(s)
	want := n + int(need)
	if want > cap(s) {
		nc := cap(s) * 2
		if nc < want {
			nc = want
		}
		if nc < 64 {
			nc = 64
		}
		more := make([]byte, n, nc)
		copy(more, s)
		*v = more
		s = more
	}
	return s[n:cap(s)]
}

func bufCommit__(v *[]byte, count uint32) struct{} {
	s := *v
	if uint64(len(s))+uint64(count) > uint64(cap(s)) {
		outside__(len(s)+int(count), cap(s))
	}
	*v = s[:len(s)+int(count)]
	return struct{}{}
}

func swap__[T any](a, b *T) struct{} { *a, *b = *b, *a; return struct{}{} }

func bytesOf__(text string) []byte { return unsafe.Slice(unsafe.StringData(text), len(text)) }

// ---- what is made, and what ends --------------------------------------------

func made__[T any](construct func(x *T)) T {
	var x T
	construct(&x)
	return x
}

func made0__[T any](construct func(*T) struct{}) T {
	var x T
	construct(&x)
	return x
}

func made1__[T, A any](construct func(*T, A) struct{}, a A) T {
	var x T
	construct(&x, a)
	return x
}

func made2__[T, A, B any](construct func(*T, A, B) struct{}, a A, b B) T {
	var x T
	construct(&x, a, b)
	return x
}

func madeNew__[T any](construct func(x *T)) *T {
	x := new(T)
	construct(x)
	return x
}

func madeNew0__[T any](construct func(*T) struct{}) *T {
	x := new(T)
	construct(x)
	return x
}

func madeNew1__[T, A any](construct func(*T, A) struct{}, a A) *T {
	x := new(T)
	construct(x, a)
	return x
}

func madeNew2__[T, A, B any](construct func(*T, A, B) struct{}, a A, b B) *T {
	x := new(T)
	construct(x, a, b)
	return x
}

func ptr__[T any](x T) *T { return &x }

// A for of one turn, whose steps are those of a block: whatever leaves it, the
// end is come to.
func ending__(end func()) func(func() bool) {
	return func(steps func() bool) {
		defer end()
		steps()
	}
}

// ---- WASI preview1 host runtime ---------------------------------------------

type c__wasi_ciovec struct {
	buf     *uint8
	buf_len uint32
}

type c__wasi_iovec struct {
	buf     *uint8
	buf_len uint32
}

type c__wasi_prestat struct {
	tag      uint8
	name_len uint32
}

var startTime__ = time.Now()

func wasiErrno__(err error) int32 {
	if err == nil {
		return 0
	}
	if errors.Is(err, exec.ErrNotFound) {
		return 44
	}
	var e syscall.Errno
	if errors.As(err, &e) {
		switch e {
		case syscall.EACCES:
			return 2
		case syscall.EAGAIN:
			return 6
		case syscall.EBADF:
			return 8
		case syscall.EEXIST:
			return 20
		case syscall.EFAULT:
			return 21
		case syscall.EINTR:
			return 27
		case syscall.EINVAL:
			return 28
		case syscall.EIO:
			return 29
		case syscall.EISDIR:
			return 31
		case syscall.ENAMETOOLONG:
			return 37
		case syscall.ENOENT:
			return 44
		case syscall.ENOMEM:
			return 48
		case syscall.ENOTDIR:
			return 54
		case syscall.EPERM:
			return 63
		case syscall.ERANGE:
			return 68
		}
	}
	return 29
}

func c__proc_exit(status int32) { end__(int(status & 0xff)) }

func c__fd_read(fd int32, iovs *c__wasi_iovec, iovs_len uint32, nread *uint32) int32 {
	if iovs_len == 0 {
		*nread = 0
		return 0
	}
	vecs := unsafe.Slice(iovs, iovs_len)
	for _, iov := range vecs {
		if iov.buf_len == 0 {
			continue
		}
		buf := unsafe.Slice(iov.buf, iov.buf_len)
		for {
			n, err := syscall.Read(int(fd), buf)
			if err == syscall.EINTR {
				continue
			}
			if err != nil {
				return wasiErrno__(err)
			}
			*nread = uint32(n)
			return 0
		}
	}
	*nread = 0
	return 0
}

func c__fd_write(fd int32, iovs *c__wasi_ciovec, iovs_len uint32, nwritten *uint32) int32 {
	if iovs_len == 0 {
		*nwritten = 0
		return 0
	}
	vecs := unsafe.Slice(iovs, iovs_len)
	for _, iov := range vecs {
		if iov.buf_len == 0 {
			continue
		}
		buf := unsafe.Slice(iov.buf, iov.buf_len)
		for {
			n, err := syscall.Write(int(fd), buf)
			if err == syscall.EINTR {
				continue
			}
			if err != nil {
				return wasiErrno__(err)
			}
			*nwritten = uint32(n)
			return 0
		}
	}
	*nwritten = 0
	return 0
}

func c__fd_close(fd int32) int32 {
	return wasiErrno__(syscall.Close(int(fd)))
}

func c__fd_prestat_get(fd int32, buf *c__wasi_prestat) int32 {
	if fd == 3 || fd == 4 {
		buf.tag = 0
		buf.name_len = 1
		return 0
	}
	return 8
}

func c__fd_prestat_dir_name(fd int32, path *uint8, path_len uint32) int32 {
	var ch byte
	switch fd {
	case 3:
		ch = '.'
	case 4:
		ch = '/'
	default:
		return 8
	}
	if path_len > 0 {
		unsafe.Slice(path, path_len)[0] = ch
	}
	return 0
}

func c__path_open(dirfd int32, dirflags uint32, path *uint8, path_len uint32, oflags uint32, rightsBase uint64, rightsInh uint64, fdflags uint32, openedFd *int32) int32 {
	rel := ""
	if path_len > 0 {
		rel = string(unsafe.Slice(path, path_len))
	}
	var full string
	switch dirfd {
	case 3:
		full = rel
	case 4:
		if rel == "." || rel == "" {
			full = "/"
		} else {
			full = "/" + rel
		}
	default:
		return 8
	}
	wantRead := rightsBase&0x2 != 0
	wantWrite := rightsBase&0x40 != 0
	flags := syscall.O_CLOEXEC
	switch {
	case wantRead && wantWrite:
		flags |= syscall.O_RDWR
	case wantWrite:
		flags |= syscall.O_WRONLY
	default:
		flags |= syscall.O_RDONLY
	}
	if oflags&1 != 0 {
		flags |= syscall.O_CREAT
	}
	if oflags&2 != 0 {
		flags |= syscall.O_DIRECTORY
	}
	if oflags&4 != 0 {
		flags |= syscall.O_EXCL
	}
	if oflags&8 != 0 {
		flags |= syscall.O_TRUNC
	}
	if fdflags&1 != 0 {
		flags |= syscall.O_APPEND
	}
	for {
		fd, err := syscall.Open(full, flags, 0o666)
		if err == syscall.EINTR {
			continue
		}
		if err != nil {
			return wasiErrno__(err)
		}
		*openedFd = int32(fd)
		return 0
	}
}

func c__clock_time_get(id uint32, precision uint64, out *uint64) int32 {
	if id == 0 {
		*out = uint64(time.Now().UnixNano())
	} else {
		*out = uint64(time.Since(startTime__).Nanoseconds())
	}
	return 0
}

// ---- host OS intrinsics -----------------------------------------------------

func procRun__(argv []string, stdin []byte, out *string, errOut *string) int32 {
	if len(argv) == 0 {
		return -28
	}
	cmd := exec.Command(argv[0], argv[1:]...)
	if len(stdin) > 0 {
		cmd.Stdin = bytes.NewReader(stdin)
	}
	var so, se bytes.Buffer
	cmd.Stdout = &so
	cmd.Stderr = &se
	err := cmd.Run()
	*out = so.String()
	*errOut = se.String()
	if err == nil {
		return 0
	}
	var ee *exec.ExitError
	if errors.As(err, &ee) {
		if ws, ok := ee.Sys().(syscall.WaitStatus); ok && ws.Signaled() {
			return 128 + int32(ws.Signal())
		}
		code := ee.ExitCode()
		if code < 0 {
			return 128
		}
		return int32(code)
	}
	return -wasiErrno__(err)
}

func fsAbs__(path string, out *string) int32 {
	abs, err := filepath.Abs(path)
	if err != nil {
		return wasiErrno__(err)
	}
	if resolved, err := filepath.EvalSymlinks(abs); err == nil {
		abs = resolved
	}
	*out = abs
	return 0
}

func fsIsDir__(path string) bool {
	info, err := os.Stat(path)
	return err == nil && info.IsDir()
}

func fsMkdirAll__(path string) int32 {
	if path == "" {
		return 0
	}
	return wasiErrno__(os.MkdirAll(path, 0o777))
}

func fsTempDir__(prefix string, out *string) int32 {
	dir, err := os.MkdirTemp("", prefix)
	if err != nil {
		return wasiErrno__(err)
	}
	if resolved, err := filepath.EvalSymlinks(dir); err == nil {
		dir = resolved
	}
	*out = dir
	return 0
}

func fsRemoveAll__(path string) int32 {
	return wasiErrno__(os.RemoveAll(path))
}

func fsExists__(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}

func fsReadDir__(path string, out *[]string) int32 {
	entries, err := os.ReadDir(path)
	if err != nil {
		return wasiErrno__(err)
	}
	names := make([]string, len(entries))
	for i, e := range entries {
		names[i] = e.Name()
	}
	*out = names
	return 0
}

func osGetEnv__(name string, out *string) bool {
	v, ok := os.LookupEnv(name)
	if ok {
		*out = v
	}
	return ok
}

// ---- the program ------------------------------------------------------------

// A program is a compiler, mostly, which is done before it has filled the memory:
// the collector may come later than Go has it, unless GOGC says when.
func run__(main func(args []string) int32) {
	if os.Getenv("GOGC") == "" {
		debug.SetGCPercent(400)
	}
	// Of a panic too, which goes on after it.
	defer ended__()
	c__proc_exit(main(os.Args))
}

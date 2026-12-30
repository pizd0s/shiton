package main

import (
	"encoding/binary"
	"syscall"
	"time"
)

// The host of a program that runs as code (native_linux_amd64.go): what
// lib/sk asks of WASI preview1 and of shiton_gc, each function by the module's
// name of it and its form, parameters and results, as the compiler writes one
// in a symbol: i is an i32 and I an i64. The arguments come as Go's
// convention has them, each in its register, and the result goes back in the
// first.
//
// As wazero has it for skrun, the program sees all the files of the machine
// under one directory it was given, 3, whose name is /.

// What a descriptor of the program is when it is no file of the host: closed,
// or the directory.
const (
	closed    = -1
	preopened = -2
)

type imported struct {
	form string
	run  func(a *[9]uint64)
}

// Errors, as WASI numbers them.
const (
	eBadf  = 8
	eFault = 21
	eInval = 28
	eIO    = 29
)

var errnos = map[syscall.Errno]uint64{
	syscall.E2BIG:        1,
	syscall.EACCES:       2,
	syscall.EAGAIN:       6,
	syscall.EBADF:        eBadf,
	syscall.EBUSY:        10,
	syscall.EEXIST:       20,
	syscall.EFAULT:       eFault,
	syscall.EFBIG:        22,
	syscall.EINTR:        27,
	syscall.EINVAL:       eInval,
	syscall.EIO:          eIO,
	syscall.EISDIR:       31,
	syscall.ELOOP:        32,
	syscall.EMFILE:       33,
	syscall.ENAMETOOLONG: 37,
	syscall.ENFILE:       41,
	syscall.ENODEV:       43,
	syscall.ENOENT:       44,
	syscall.ENOMEM:       48,
	syscall.ENOSPC:       51,
	syscall.ENOTDIR:      54,
	syscall.ENOTEMPTY:    55,
	syscall.ENXIO:        60,
	syscall.EPERM:        63,
	syscall.EPIPE:        64,
	syscall.ERANGE:       68,
	syscall.EROFS:        69,
	syscall.ESPIPE:       70,
	syscall.ETXTBSY:      74,
	syscall.EXDEV:        75,
}

func errno(err error) uint64 {
	if err == nil {
		return 0
	}

	if e, ok := err.(syscall.Errno); ok {
		if n, ok := errnos[e]; ok {
			return n
		}
	}

	return eIO
}

func nanotime() int64 {
	return time.Now().UnixNano()
}

// So many bytes of the program's memory, or none when they are not all in it.
func (n *Native) bytes(at, size uint32) []byte {
	end := uint64(at) + uint64(size)

	if end > n.size {
		return nil
	}

	// None at null are all of them, and that is no nil.
	if size == 0 {
		return []byte{}
	}

	if n.obj.flat && at < keptMarks {
		return nil
	}

	return n.reserved[at:end]
}

func (n *Native) put32(at, v uint32) bool {
	b := n.bytes(at, 4)

	if b != nil {
		binary.LittleEndian.PutUint32(b, v)
	}

	return b != nil
}

// The file of the host a descriptor of the program is.
func (n *Native) file(fd uint32) (int, bool) {
	if fd >= uint32(len(n.files)) || n.files[fd] == closed {
		return 0, false
	}

	return n.files[fd], true
}

// Strings as WASI gives them: how many there are and the bytes of all of
// them, each with its 0; then the address of each and the bytes.
func (n *Native) sizes(of []string, count, size uint32) uint64 {
	bytes := 0

	for _, s := range of {
		bytes += len(s) + 1
	}

	if !n.put32(count, uint32(len(of))) || !n.put32(size, uint32(bytes)) {
		return eFault
	}

	return 0
}

func (n *Native) strings(of []string, addresses, to uint32) uint64 {
	for _, s := range of {
		b := n.bytes(to, uint32(len(s)+1))

		if b == nil || !n.put32(addresses, to) {
			return eFault
		}

		b[copy(b, s)] = 0

		addresses += 4
		to += uint32(len(s) + 1)
	}

	return 0
}

// Reads or writes by the vectors of a list, until one is not all done.
func (n *Native) vectors(fd, list, count, done uint32, by func(fd int, b []byte) (int, error)) uint64 {
	host, ok := n.file(fd)

	if !ok || host == preopened {
		return eBadf
	}

	total := uint32(0)

	for k := range count {
		v := n.bytes(list+8*k, 8)

		if v == nil {
			return eFault
		}

		b := n.bytes(binary.LittleEndian.Uint32(v), binary.LittleEndian.Uint32(v[4:]))

		if b == nil {
			return eFault
		}

		if len(b) == 0 {
			continue
		}

		got, err := by(host, b)

		for err == syscall.EINTR {
			got, err = by(host, b)
		}

		if err != nil {
			if total != 0 {
				break
			}

			return errno(err)
		}

		total += uint32(got)

		if got < len(b) {
			break
		}
	}

	if !n.put32(done, total) {
		return eFault
	}

	return 0
}

func (n *Native) open(dir, path, size, flags uint32, rights uint64, how, to uint32) uint64 {
	if host, ok := n.file(dir); !ok || host != preopened {
		return eBadf
	}

	name := n.bytes(path, size)

	if name == nil || n.bytes(to, 4) == nil {
		return eFault
	}

	mode := syscall.O_CLOEXEC

	switch read, write := rights&2 != 0, rights&0x40 != 0; {
	case read && write:
		mode |= syscall.O_RDWR
	case write:
		mode |= syscall.O_WRONLY
	}

	for bit, of := range map[uint32]int{1: syscall.O_CREAT, 2: syscall.O_DIRECTORY, 4: syscall.O_EXCL, 8: syscall.O_TRUNC} {
		if flags&bit != 0 {
			mode |= of
		}
	}

	if how&1 != 0 {
		mode |= syscall.O_APPEND
	}

	host, err := syscall.Open("/"+string(name), mode, 0o666)

	for err == syscall.EINTR {
		host, err = syscall.Open("/"+string(name), mode, 0o666)
	}

	if err != nil {
		return errno(err)
	}

	fd := len(n.files)

	for k, f := range n.files {
		if f == closed {
			fd = k

			break
		}
	}

	if fd == len(n.files) {
		n.files = append(n.files, closed)
	}

	n.files[fd] = host
	n.put32(to, uint32(fd))

	return 0
}

func (n *Native) imports() map[string]imported {
	i32 := func(v uint64) uint32 { return uint32(v) }

	return map[string]imported{
		"shiton_gc.gc_new":     {"ii.i", func(a *[9]uint64) { a[0] = uint64(n.gc.gcNew(i32(a[0]), i32(a[1]))) }},
		"shiton_gc.gc_room":    {"ii.", func(a *[9]uint64) { n.gc.gcRoom(i32(a[0]), i32(a[1])) }},
		"shiton_gc.gc_collect": {"i.", func(a *[9]uint64) { n.gc.gcCollect(i32(a[0]) != 0) }},
		"shiton_gc.gc_manual":  {"i.", func(a *[9]uint64) { n.gc.gcManual(i32(a[0]) != 0) }},
		"shiton_gc.gc_tags":    {"i.", func(a *[9]uint64) { n.gc.gcTags(i32(a[0])) }},

		"wasi_snapshot_preview1.args_sizes_get": {"ii.i", func(a *[9]uint64) {
			a[0] = n.sizes(n.args, i32(a[0]), i32(a[1]))
		}},
		"wasi_snapshot_preview1.args_get": {"ii.i", func(a *[9]uint64) {
			a[0] = n.strings(n.args, i32(a[0]), i32(a[1]))
		}},
		"wasi_snapshot_preview1.environ_sizes_get": {"ii.i", func(a *[9]uint64) {
			a[0] = n.sizes(n.env, i32(a[0]), i32(a[1]))
		}},
		"wasi_snapshot_preview1.environ_get": {"ii.i", func(a *[9]uint64) {
			a[0] = n.strings(n.env, i32(a[0]), i32(a[1]))
		}},
		"wasi_snapshot_preview1.clock_time_get": {"iIi.i", func(a *[9]uint64) {
			now := nanotime()

			switch i32(a[0]) {
			case 0:
			case 1:
				now -= n.began
			default:
				a[0] = eInval

				return
			}

			b := n.bytes(i32(a[2]), 8)

			if b == nil {
				a[0] = eFault

				return
			}

			binary.LittleEndian.PutUint64(b, uint64(now))

			a[0] = 0
		}},
		"wasi_snapshot_preview1.fd_read": {"iiii.i", func(a *[9]uint64) {
			a[0] = n.vectors(i32(a[0]), i32(a[1]), i32(a[2]), i32(a[3]), syscall.Read)
		}},
		"wasi_snapshot_preview1.fd_write": {"iiii.i", func(a *[9]uint64) {
			a[0] = n.vectors(i32(a[0]), i32(a[1]), i32(a[2]), i32(a[3]), syscall.Write)
		}},
		"wasi_snapshot_preview1.fd_close": {"i.i", func(a *[9]uint64) {
			host, ok := n.file(i32(a[0]))

			if !ok {
				a[0] = eBadf

				return
			}

			n.files[i32(a[0])] = closed
			a[0] = 0

			if host != preopened {
				a[0] = errno(syscall.Close(host))
			}
		}},
		"wasi_snapshot_preview1.fd_prestat_get": {"ii.i", func(a *[9]uint64) {
			if host, ok := n.file(i32(a[0])); !ok || host != preopened {
				a[0] = eBadf

				return
			}

			// A directory, and its name of one byte.
			if !n.put32(i32(a[1]), 0) || !n.put32(i32(a[1])+4, 1) {
				a[0] = eFault

				return
			}

			a[0] = 0
		}},
		"wasi_snapshot_preview1.fd_prestat_dir_name": {"iii.i", func(a *[9]uint64) {
			if host, ok := n.file(i32(a[0])); !ok || host != preopened {
				a[0] = eBadf

				return
			}

			b := n.bytes(i32(a[1]), i32(a[2]))

			if len(b) == 0 {
				a[0] = eFault

				return
			}

			b[0] = '/'
			a[0] = 0
		}},
		"wasi_snapshot_preview1.path_open": {"iiiiiIIii.i", func(a *[9]uint64) {
			a[0] = n.open(i32(a[0]), i32(a[2]), i32(a[3]), i32(a[4]), a[5], i32(a[7]), i32(a[8]))
		}},
		"wasi_snapshot_preview1.proc_exit": {"i.", func(a *[9]uint64) {
			n.exit(int(i32(a[0])))
		}},
	}
}

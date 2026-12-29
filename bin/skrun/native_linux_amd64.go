package main

import (
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"runtime"
	"strings"
	"syscall"
	"unsafe"
)

// The loader of an object (object.go) and what runs its code.
//
// The compiler made the code for the kernel's vm, which runs it on a
// goroutine's own stack with a runtime of Go changed for that. Here the
// runtime is Go's as it is, and the code is never on a goroutine's stack: it
// has a stack of its own, and what it takes for Go's g, in R14, is a block of
// this loader (control), with what the code reads of a g where it reads it.
// It calls the host through the slots of its GOT in Go's convention of
// registers; each slot is a thunk here, which leaves the code as it is and
// goes back to Go (native_linux_amd64.s), and Go calls the host's function
// as any of its own and then goes on with the code. One program at a time
// runs so, on the goroutine that called runNative.

const (
	gInstance = 472 // where in Go's g the code keeps its instance

	// The header of the instance's block.
	atMemory = 0
	atSize   = 8
	atBound  = 16

	stackSize  = 1 << 30
	stackSpare = 64 << 10 // what a function that does not look, and the thunks, may take
	thunkSize  = 32
)

// The block R14 is at while the code runs. The code reads the first words and
// the instance as Go's g has them (aot.sk's G_STACK_HI, G_LIMIT, G_INSTANCE);
// the rest is the loader's own, for enter and called.
type control struct {
	lo, hi   uintptr // the code's stack
	limit    uintptr // and how far down a function may begin
	_        [gInstance - 24]byte
	instance uintptr // of the function that runs, which the code's thunks keep
	_        [512 - gInstance - 8]byte

	goSP, goBP, goG uintptr // Go's, while the code runs
	sp, bp          uintptr // the code's, while Go does
	call            uint64  // which of the host's functions the code called
	ints            [9]uint64
	floats          [15]uint64

	// The instance as the code reads it after the host: where its memory is
	// and the last address of it an access may begin at.
	memory uintptr
	bound  uint64
}

func enter(c *control)
func calledAt() uintptr
func finishedAt() uintptr
func movesAt() uintptr
func fillsAt() uintptr

const done = ^uint64(0)

// Why the code ends by itself, as the compiler numbers the reasons (aot.sk's
// TRAP_*), in wazero's words for them.
var traps = []string{
	1:  "unreachable",
	2:  "out of bounds memory access",
	3:  "integer overflow",
	4:  "integer divide by zero",
	5:  "invalid conversion to integer",
	6:  "indirect call type mismatch",
	7:  "invalid table access",
	8:  "invalid table access",
	9:  "stack overflow",
	10: "invalid table access",
}

const trapStack = 9

type Native struct {
	obj *Object
	gc  *GC

	text     uintptr // where the code is
	block    []byte  // the instance: its header, the globals and the table
	distance int     // from the block to the memory
	reserved []byte  // the memory, all that it may come to be
	size     uint64  // and how much of it there is
	opened   uintptr // and how much of it may be touched
	c        *control
	stack    []byte
	hosts    []func(a *[9]uint64)

	args, env []string
	files     []int
	began     int64

	ended  bool
	status int

	sampler *sampler
}

func mmap(size int, prot int) []byte {
	b, err := syscall.Mmap(-1, 0, size, prot, syscall.MAP_PRIVATE|syscall.MAP_ANON|syscall.MAP_NORESERVE)

	if err != nil {
		wrong("no memory for the program: %v", err)
	}

	return b
}

// Linux gives a program its memory when it is first touched, 4 KB for a fault
// each; or 2 MB, where that is asked for and all of them are open. Where it has
// no such pages, all is as it would be.
const hugePage = 2 << 20

func hugely(b []byte) {
	_ = syscall.Madvise(b, syscall.MADV_HUGEPAGE)
}

func protect(b []byte, prot int) {
	if len(b) == 0 {
		return
	}

	if err := syscall.Mprotect(b, prot); err != nil {
		wrong("no memory for the program: %v", err)
	}
}

func pages(n int) int {
	return (n + objectPage - 1) &^ (objectPage - 1)
}

func at(b []byte) uintptr {
	return uintptr(unsafe.Pointer(unsafe.SliceData(b)))
}

func runNative(file []byte, args []string, gc *GC, asked nativeOptions) (status int) {
	defer func() {
		if r := recover(); r != nil {
			m, ok := r.(malformed)

			if !ok {
				panic(r)
			}

			fmt.Fprintln(os.Stderr, m.Error())

			status = 1
		}
	}()

	obj, err := readObject(file)

	if err != nil {
		fmt.Fprintln(os.Stderr, err)

		return 1
	}

	n := &Native{obj: obj, gc: gc, args: args, env: environment(), files: []int{0, 1, 2, preopened}, began: nanotime()}

	gc.guest = n
	n.link()
	n.instantiate()

	if asked.perf {
		n.mapped(asked.perfLines)
	}

	start, ok := obj.exports[symExport+mangled("_start")+".."]

	if !ok {
		wrong("the module exports no _start")
	}

	if asked.allocs != "" {
		defer written(n.allocations(), asked.allocs)
	}

	if asked.cpu != "" {
		// The thread that is sampled is the one the code runs on.
		runtime.LockOSThread()

		s, err := n.samples()

		if err != nil {
			fmt.Fprintf(os.Stderr, "skrun: -cpu-profile: %v\n", err)

			return 1
		}

		n.sampler = s

		defer func() {
			s.end()
			written(s.t.p, asked.cpu)
		}()

		s.begin()
	}

	n.run(n.text + uintptr(start[0]))

	return n.status
}

// The code where it runs, with what it calls.
func (n *Native) link() {
	obj := n.obj
	head, text := obj.head, pages(max(obj.text, 1))
	image := mmap(head+text+pages(len(obj.image)-obj.rodata), syscall.PROT_READ|syscall.PROT_WRITE)

	copy(image, obj.image)

	n.text = at(image) + uintptr(head)

	// A descriptor says how far from itself its function's code is, and an
	// address from here on: a call by the table is of a descriptor's first
	// word. A function with no code of its own, an import nobody takes the
	// address of, has none.
	for k := range int(obj.count) {
		d := image[head+text+int(obj.functions)+k*descriptor:]

		if place := binary.LittleEndian.Uint64(d); place != 0 {
			binary.LittleEndian.PutUint64(d, uint64(at(d))+place)
		}
	}

	thunks := mmap(pages(thunkSize*(len(obj.got)+1)), syscall.PROT_READ|syscall.PROT_WRITE)
	got := image[head-8*len(obj.got) : head]

	for k, sym := range obj.got {
		to := uintptr(0)

		switch sym {
		case "str.memmove", "str.memcpy":
			to = movesAt()
		case "str.memset":
			to = fillsAt()
		default:
			// mov r12d, k; movabs r13, called; jmp r13
			t := thunks[k*thunkSize : k*thunkSize : (k+1)*thunkSize]

			t = append(t, 0x41, 0xbc)
			t = binary.LittleEndian.AppendUint32(t, uint32(k))
			t = append(t, 0x49, 0xbd)
			t = binary.LittleEndian.AppendUint64(t, uint64(calledAt()))
			t = append(t, 0x41, 0xff, 0xe5)

			to = at(t)
		}

		n.hosts = append(n.hosts, n.host(sym))

		binary.LittleEndian.PutUint64(got[8*k:], uint64(to))
	}

	protect(image[:head], syscall.PROT_READ)
	protect(image[head:head+text], syscall.PROT_READ|syscall.PROT_EXEC)
	protect(image[head+text:], syscall.PROT_READ)
	protect(thunks, syscall.PROT_READ|syscall.PROT_EXEC)
}

// Tells perf what the code's addresses are, where it looks for that of a
// program whose code no file has: /tmp/perf-PID.map, a line for each function,
// its address and size in hex and its name. With lines, a function is as many
// as the lines its code is from, each named with its file and line too: what
// perf counts by a name it then counts by a line.
func (n *Native) mapped(lines bool) {
	var b strings.Builder

	obj := n.obj
	next := 0

	for _, r := range obj.regions() {
		from := r.from

		for lines {
			for next < len(obj.lines) && obj.lines[next].pc <= from {
				next++
			}

			if next == len(obj.lines) || obj.lines[next].pc >= r.to {
				break
			}

			fmt.Fprintf(&b, "%x %x %s\n", n.text+uintptr(from), obj.lines[next].pc-from, obj.named(r, from))

			from = obj.lines[next].pc
		}

		name := r.name

		if lines {
			name = obj.named(r, from)
		}

		fmt.Fprintf(&b, "%x %x %s\n", n.text+uintptr(from), r.to-from, name)
	}

	if err := os.WriteFile(fmt.Sprintf("/tmp/perf-%d.map", os.Getpid()), []byte(b.String()), 0o644); err != nil {
		wrong("%v", err)
	}
}

// What a slot of the GOT is for the host: a function of the kernel's the code
// cannot do without, or an import of the module.
func (n *Native) host(sym string) func(a *[9]uint64) {
	switch sym {
	case "vm.trap", "vm.trap_at":
		return func(a *[9]uint64) { n.trap(uint32(a[0])) }
	case "vm.morestack":
		return func(*[9]uint64) { n.trap(trapStack) }
	case "vm.memory_grow":
		return func(a *[9]uint64) {
			was := uint32(n.size >> 16)

			if !n.Grow(uint32(a[0])) {
				was = 1<<32 - 1
			}

			a[0] = uint64(was)
		}
	case "vm.interrupt_call":
		// The code looks, after the host, whether somebody asked for it:
		// nobody does here.
		return func(*[9]uint64) { wrong("the code was interrupted, and nobody did") }
	case "str.memmove", "str.memcpy", "str.memset":
		return nil
	}

	if !strings.HasPrefix(sym, symImport) {
		wrong("the code calls %s, which this loader has not", sym)
	}

	for name, f := range n.imports() {
		module, function, _ := strings.Cut(name, ".")
		module, function = mangled(module), mangled(function)

		if strings.HasPrefix(sym, symImport+module+"."+function+".") {
			if sym != symImport+module+"."+function+"."+f.form {
				wrong("the import %s is not of the form %s", name, f.form)
			}

			return f.run
		}
	}

	wrong("the module imports %s, which this host has not", strings.TrimPrefix(sym, symImport))

	return nil
}

// The instance, a block below the memory and the memory after it: all the
// addresses it may ever have, of which those it has are open.
func (n *Native) instantiate() {
	obj := n.obj

	if !obj.memory {
		wrong("the module has no memory")
	}

	n.distance = pages(int(obj.instance) + 8)

	whole := mmap(n.distance+int(obj.most)<<16+objectPage, syscall.PROT_NONE)

	n.block, n.reserved = whole[:n.distance], whole[n.distance:]

	hugely(n.reserved)
	protect(n.block, syscall.PROT_READ|syscall.PROT_WRITE)

	put := func(to uint32, v uint64) {
		binary.LittleEndian.PutUint64(n.block[to:], v)
	}

	put(atMemory, uint64(at(n.reserved)))
	put(uint32(n.distance)-8, uint64(at(n.block)))

	for _, g := range obj.globals {
		put(g.at, g.bits)
	}

	if obj.table {
		// An entry is the address of its function's descriptor, or 0.
		descriptors := n.text + uintptr(pages(max(obj.text, 1))) + uintptr(obj.functions)
		table := mmap(pages(8*(int(obj.tableSize)+1)), syscall.PROT_READ|syscall.PROT_WRITE)

		for _, e := range obj.elements {
			for k, f := range e.funcs {
				binary.LittleEndian.PutUint64(table[8*(int(e.at)+k):], uint64(descriptors+uintptr(f)*descriptor))
			}
		}

		protect(table, syscall.PROT_READ)
		put(obj.tableAt, uint64(at(table)))
		put(obj.tableAt+8, obj.tableSize)
	}

	page := mmap(objectPage, syscall.PROT_READ|syscall.PROT_WRITE)

	n.c = (*control)(unsafe.Pointer(unsafe.SliceData(page)))
	n.stack = mmap(stackSize, syscall.PROT_READ|syscall.PROT_WRITE)

	protect(n.stack[:objectPage], syscall.PROT_NONE)

	n.c.lo, n.c.hi = at(n.stack), at(n.stack)+stackSize
	n.c.limit = n.c.lo + objectPage + stackSpare
	n.c.memory = at(n.reserved)

	if !n.Grow(uint32(obj.least)) {
		wrong("no memory for the program")
	}

	for _, s := range obj.data {
		copy(n.reserved[s.at:], s.bytes)
	}
}

func (n *Native) Memory() []byte {
	return n.reserved[:n.size]
}

// More of the memory. What the code may have written past the end that was is
// cleared: it is the memory's now. It is open to the end of a page of 2 MB, for
// that to be one: the code looks by itself where its memory ends.
func (n *Native) Grow(count uint32) bool {
	size := n.size + uint64(count)<<16

	if size > n.obj.most<<16 {
		return false
	}

	from := at(n.reserved)
	end := min((from+uintptr(size)+objectPage+hugePage-1)&^(hugePage-1)-from, uintptr(len(n.reserved)))

	if end > n.opened {
		if syscall.Mprotect(n.reserved[n.opened:end], syscall.PROT_READ|syscall.PROT_WRITE) != nil {
			return false
		}

		n.opened = end
	}

	if count != 0 && n.size != 0 {
		clear(n.reserved[n.size : n.size+slack])
	}

	n.size = size
	n.c.bound = size + n.obj.tail - slack

	binary.LittleEndian.PutUint64(n.block[atSize:], size)
	binary.LittleEndian.PutUint64(n.block[atBound:], n.c.bound)
	binary.LittleEndian.PutUint64(n.block[n.obj.tailEnd:], size+n.obj.tail)

	return true
}

func (n *Native) HeapBase() (uint32, bool) {
	g, ok := n.obj.exported["__heap_base"]

	if !ok {
		return 0, false
	}

	return binary.LittleEndian.Uint32(n.block[n.obj.globals[g].at:]), true
}

// Runs the function at an address, which takes its instance alone, to its
// end or the program's.
func (n *Native) run(function uintptr) {
	c := n.c
	top := n.stack[len(n.stack)-16:]

	binary.LittleEndian.PutUint64(top, uint64(function))
	binary.LittleEndian.PutUint64(top[8:], uint64(finishedAt()))

	c.sp, c.bp = at(top), 0
	c.ints[0] = uint64(uintptr(unsafe.Pointer(&c.memory)))

	for !n.ended {
		enter(c)

		if c.call == done {
			return
		}

		n.hosts[c.call](&c.ints)

		// What was sampled is counted while the code that called is there.
		if s := n.sampler; s != nil && s.pending() {
			s.drain(true)
		}
	}
}

func (n *Native) trap(code uint32) {
	why := fmt.Sprintf("trap %d", code)

	if code < uint32(len(traps)) && traps[code] != "" {
		why = traps[code]
	}

	fmt.Fprintf(os.Stderr, "skrun: %s\n", why)

	n.traced(os.Stderr)
	n.exit(1)
}

// The program ends. One that ends as what was not to be (134, an abort's) and
// says where its code is from is told where it was.
func (n *Native) exit(status int) {
	if status == 134 && !n.ended {
		n.traced(os.Stderr)
	}

	n.ended, n.status = true, status
}

// The most functions of those that run which are told of, from each end.
const traceMost = 48

// The places in the text the code is to go on from: of the function that
// called the host, of the one that called it, and so on to the first, each
// given to the caller, which says whether to go on. A function's code has so
// much of the stack at each place (the object's tables), and past that is
// where it returns to. What is no function of the module ends it: the code
// that enters the module, which the first was called by.
func (n *Native) Stack(each func(r region, pc uint32) bool) {
	obj, sp := n.obj, n.c.sp
	low, high := at(n.stack), at(n.stack)+uintptr(len(n.stack))

	// A function that calls itself is as many times the same place.
	var (
		was   uintptr
		r     region
		rel   uint32
		depth uint32
	)

	for sp >= low && sp+8 <= high {
		pc := *(*uintptr)(unsafe.Pointer(sp))

		if pc != was {
			if pc <= n.text || pc > n.text+uintptr(obj.text) {
				return
			}

			var ok bool

			// The call is before where it returns to, which may be another's.
			rel = uint32(pc-n.text) - 1

			if r, ok = obj.region(rel); !ok || !r.isFunction() {
				return
			}

			if depth, ok = obj.depth(r, rel); !ok {
				each(r, rel)

				return
			}

			was = pc
		}

		if !each(r, rel) {
			return
		}

		sp += 8 + uintptr(depth)
	}
}

// Says which functions run, the last called first, each with the file and
// line its code is from: for an object that says that of its code (it was
// made of a module with lines, cc -g), and nothing for another.
func (n *Native) traced(to io.Writer) {
	obj := n.obj

	if len(obj.lines) == 0 {
		return
	}

	// The first of them are said as they come, and the last are kept: the
	// program may be thousands of calls deep, or millions. Each is with the
	// functions that were put into it where it is, before it.
	var (
		last   [traceMost]uint32
		frames []frame
	)

	count := 0

	said := func(r region, pc uint32) {
		frames = obj.frames(r, pc, frames[:0])

		for _, f := range frames {
			fmt.Fprintf(to, "    at %s\n", f)
		}
	}

	n.Stack(func(r region, pc uint32) bool {
		if count < traceMost {
			said(r, pc)
		} else {
			last[count%traceMost] = pc
		}

		count++

		return true
	})

	if count > 2*traceMost {
		fmt.Fprintf(to, "    ... %d more\n", count-2*traceMost)
	}

	for k := max(traceMost, count-traceMost); k < count; k++ {
		pc := last[k%traceMost]
		r, _ := obj.region(pc)

		said(r, pc)
	}
}

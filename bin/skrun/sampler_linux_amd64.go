package main

import (
	"encoding/binary"
	"fmt"
	"os"
	"runtime"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"
)

// Where the code of an object is, for the profiles of pprof.go: the
// functions that run, as places of a profile, read off the code's stack by
// what the object says of it (Native.Stack); and where it spends its time
// (skrun -cpu-profile), by Linux's perf events.

// The most functions of those that run which a profile has for one count:
// the last called. What called them is told as one, deeper.
const profiledMost = 512

// A profile of the code: its places by where they are in the text, and what
// is told in place of functions that are not: those deeper than the most, and
// those of a stack that could not be read.
type profiled struct {
	n      *Native
	p      *Profile
	places map[uint32]uint64
	made   map[uint32]uint64 // places where a thing is made, from its type on
	deeper uint64
	unread uint64
	stack  []uint64
	frames []frame
}

func newProfiled(n *Native, p *Profile) *profiled {
	return &profiled{n: n, p: p, places: map[uint32]uint64{}, made: map[uint32]uint64{}, deeper: p.Place(frame{name: "[deeper]"}), unread: p.Place(frame{name: "[stack not read]"})}
}

func (t *profiled) place(r region, pc uint32) uint64 {
	place, ok := t.places[pc]

	if !ok {
		t.frames = t.n.obj.frames(r, pc, t.frames[:0])
		place = t.p.Place(t.frames...)
		t.places[pc] = place
	}

	return place
}

// The place where a thing is made, with none of the functions before the one
// that is named by its type (new T, as cc -g has it), or 0 if there is no such
// one there.
func (t *profiled) making(r region, pc uint32) uint64 {
	place, ok := t.made[pc]

	if !ok {
		t.frames = t.n.obj.frames(r, pc, t.frames[:0])

		for k, f := range t.frames {
			if strings.HasPrefix(f.name, "new ") {
				place = t.p.Place(t.frames[k:]...)

				break
			}
		}

		t.made[pc] = place
	}

	return place
}

// The functions that run now, after some that are counted already: the code
// is in a call of the host.
func (t *profiled) live(stack []uint64) []uint64 {
	most := len(stack) + profiledMost

	t.n.Stack(func(r region, pc uint32) bool {
		if len(stack) == most {
			stack = append(stack, t.deeper)

			return false
		}

		stack = append(stack, t.place(r, pc))

		return true
	})

	return stack
}

// Counts what the code makes to where it makes it: a thing in about every
// so many bytes, as all of them.
const allocRate = 64 << 10

// How many functions of the code may be of the language where a thing is made,
// the one with its type too.
const makingMost = 3

func (n *Native) allocations() *Profile {
	p := newProfile([][2]string{{"alloc_objects", "count"}, {"alloc_space", "bytes"}}, [2]string{"space", "bytes"}, allocRate, 1)
	t := newProfiled(n, p)

	// The first of the functions is the one that asks the host for what the
	// program has no room for, which is of the language and not told. Nor is
	// any other that is before the type of the thing, when the object has it:
	// then what is made is counted to its type first.
	n.gc.counts = newAllocCounts(allocRate, func(size uint32, bytes uint64) {
		t.stack = t.live(t.stack[:0])
		from, at := min(1, len(t.stack)), 0

		n.Stack(func(r region, pc uint32) bool {
			if place := t.making(r, pc); place != 0 {
				from, t.stack[at] = at, place

				return false
			}

			at++

			return at < min(makingMost, len(t.stack))
		})

		p.Add(t.stack[from:], int64(max(bytes/keptSize(size), 1)), int64(bytes))
	})

	return p
}

// What Linux counts for a program and tells of (perf_event_open(2)): the
// attributes of an event, as far as they are set here, and what the mapped
// pages of one begin with.
type perfAttr struct {
	kind, size uint32
	config     uint64
	period     uint64
	sample     uint64
	read       uint64
	flags      uint64
	wakeup, bp uint32
	config1    uint64
	config2    uint64
	branch     uint64
	registers  uint64
	stack      uint32
	clock      int32
}

const (
	perfHardware, perfCycles = 0, 0
	perfSoftware, perfClock  = 1, 1

	perfDisabled, perfNoKernel, perfNoHypervisor = 1 << 0, 1 << 5, 1 << 6

	perfIP, perfRegisters, perfStack = 1 << 0, 1 << 12, 1 << 13
	// The registers that are asked for: BP, SP and IP, which come in this
	// order.
	perfBP, perfSP, perfPC = 1 << 6, 1 << 7, 1 << 8

	perfLost, perfSample = 2, 9

	perfEnable, perfDisable = 0x2400, 0x2401
	perfCloseOnExec         = 8
	perfOpen                = 298 // the number of the system call

	perfPage           = 4096
	perfHead, perfTail = 1024, 1032
)

// The event counted: cycles, a sample every so many; or, where a machine
// counts none (some virtual ones), the time the thread runs, in nanoseconds.
// And how much of the stack comes with a sample: what is deeper is not told.
const (
	sampleCycles = 2_000_000
	sampleTime   = 1_000_000
	sampleStack  = 32 << 10
)

// Where the code spends its time: every so many cycles Linux notes where the
// thread is and what is on its stack then, in pages shared with it, and after
// each call of the host what was noted is counted. A sample in the code is
// read off what was copied of the code's stack; one in the host is of Go's
// functions, by their frame pointers, and then of the code that called the
// host, which is still there.
//
// The pages are few (a user may lock so many), and code that calls the host
// seldom fills them between two calls: so another thread counts what was
// noted when they are half full. It has no stack of the code to read, but
// then the samples are of the code and not of the host.
type sampler struct {
	t      *profiled
	fd     int
	pages  []byte
	data   []byte
	tail   uint64
	weight int64
	mu     sync.Mutex
	ends   chan struct{}
	ended  chan struct{}

	record  []byte
	goes    map[uintptr]*goPlace
	stack   []uint64
	samples uint64
	lost    uint64
	own     uint64
}

// A place in the host: the functions it is of (more than one when one is
// put into another), and whether it is where the code is run from, which is
// no more told than what is above it, or of the sampler itself.
type goPlace struct {
	places []uint64
	root   bool
	own    bool
}

func (n *Native) samples() (*sampler, error) {
	kinds := []struct {
		kind, config, period uint64
		unit                 [2]string
	}{
		{perfHardware, perfCycles, sampleCycles, [2]string{"cycles", "count"}},
		{perfSoftware, perfClock, sampleTime, [2]string{"cpu", "nanoseconds"}},
	}

	var err error

	for _, kind := range kinds {
		attr := perfAttr{
			kind: uint32(kind.kind), config: kind.config, period: kind.period,
			sample: perfIP | perfRegisters | perfStack, flags: perfDisabled | perfNoKernel | perfNoHypervisor,
			registers: perfBP | perfSP | perfPC, stack: sampleStack,
		}

		attr.size = uint32(unsafe.Sizeof(attr))

		fd, _, errno := syscall.Syscall6(perfOpen, uintptr(unsafe.Pointer(&attr)), 0, ^uintptr(0), ^uintptr(0), perfCloseOnExec, 0)

		if errno != 0 {
			err = errno

			continue
		}

		// As many pages as the user may have: fewer hold fewer samples
		// between two calls of the host.
		for size := 16 << 20; size >= 1<<20; size >>= 1 {
			var pages []byte

			if pages, err = syscall.Mmap(int(fd), 0, perfPage+size, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED); err == nil {
				p := newProfile([][2]string{{"samples", "count"}, kind.unit}, kind.unit, int64(kind.period), 1)

				return &sampler{
					t: newProfiled(n, p), fd: int(fd), pages: pages, data: pages[perfPage:], weight: int64(kind.period),
					record: make([]byte, 1<<16), goes: map[uintptr]*goPlace{},
				}, nil
			}
		}

		syscall.Close(int(fd))
	}

	return nil, fmt.Errorf("perf events: %v", err)
}

// Begins to sample, and to look every little while whether the pages fill.
func (s *sampler) begin() {
	s.ends, s.ended = make(chan struct{}), make(chan struct{})

	// What the other thread reads of the object is there before it begins.
	s.t.n.obj.regions()

	go func() {
		defer close(s.ended)

		every := time.NewTicker(5 * time.Millisecond)

		defer every.Stop()

		for {
			select {
			case <-s.ends:
				return
			case <-every.C:
				if s.head()-atomic.LoadUint64(&s.tail) > uint64(len(s.data))/2 {
					s.drain(false)
				}
			}
		}
	}()

	syscall.Syscall(syscall.SYS_IOCTL, uintptr(s.fd), perfEnable, 0)
}

// Ends it: all that was sampled is counted, and said if some was lost.
func (s *sampler) end() {
	syscall.Syscall(syscall.SYS_IOCTL, uintptr(s.fd), perfDisable, 0)
	close(s.ends)
	<-s.ended
	s.drain(true)

	if s.lost != 0 {
		fmt.Fprintf(os.Stderr, "skrun: -cpu-profile: %d samples, and %d more were lost\n", s.samples, s.lost)
	}
}

func (s *sampler) head() uint64 {
	return atomic.LoadUint64((*uint64)(unsafe.Pointer(&s.pages[perfHead])))
}

// Whether something was noted since all was counted.
func (s *sampler) pending() bool {
	return s.head() != atomic.LoadUint64(&s.tail)
}

// Counts all that was noted. The code is in a call of the host or ended, so
// what runs of it can be read (isLive), or it is not known to be.
func (s *sampler) drain(isLive bool) {
	var live []uint64

	s.mu.Lock()

	defer s.mu.Unlock()

	size := uint64(len(s.data))

	for head := s.head(); s.tail != head; {
		at := s.tail % size
		first := s.data[at:min(at+8, size)]

		if len(first) < 8 {
			first = append(append(s.record[:0], first...), s.data[:8-len(first)]...)
		}

		kind, length := binary.LittleEndian.Uint32(first), uint64(binary.LittleEndian.Uint16(first[6:]))
		record := s.data[at:min(at+length, size)]

		// One that goes over the end of the pages goes on at their start.
		if uint64(len(record)) < length {
			record = append(append(s.record[:0], record...), s.data[:length-uint64(len(record))]...)
		}

		switch kind {
		case perfSample:
			s.samples++

			if stack, called := s.sampled(record[8:]); stack != nil {
				if called && !isLive {
					stack = append(stack, s.t.unread)
				} else if called {
					if live == nil {
						live = s.t.live(make([]uint64, 0, 64))
					}

					stack = append(stack, live...)
				}

				s.t.p.Add(stack, 1, s.weight)
				s.stack = stack[:0]
			}
		case perfLost:
			s.lost += binary.LittleEndian.Uint64(record[16:])
		}

		atomic.AddUint64(&s.tail, length)
	}

	atomic.StoreUint64((*uint64)(unsafe.Pointer(&s.pages[perfTail])), s.tail)
}

// The functions of one sample, the last called first, and whether the code
// that runs now is to be told after them: it called them.
func (s *sampler) sampled(record []byte) ([]uint64, bool) {
	le := binary.LittleEndian
	stack := s.stack[:0]

	// Where it was, then the registers, if there are any, and the stack.
	if len(record) < 16 || le.Uint64(record[8:]) == 0 || len(record) < 48 {
		return append(stack, s.t.p.Place(frame{name: "[unknown]"})), false
	}

	bp, sp, pc := uintptr(le.Uint64(record[16:])), uintptr(le.Uint64(record[24:])), uintptr(le.Uint64(record[32:]))
	size := le.Uint64(record[40:])
	dump := record[48:]

	if size != 0 && uint64(len(dump)) >= size+8 {
		dump = dump[:min(le.Uint64(dump[size:]), size)]
	} else {
		dump = nil
	}

	n := s.t.n
	text, obj := n.text, n.obj
	isCode := pc-text < uintptr(obj.text)

	if low := at(n.stack); !isCode && (sp < low || sp >= low+uintptr(len(n.stack))) {
		return s.host(stack, pc, bp, sp, dump)
	}

	// In the code, or in what the code calls by its own convention (moves,
	// fills): what it returns to is on the code's stack, after as much as
	// the function has there.
	next := uint64(0)

	if isCode {
		r, ok := obj.region(uint32(pc - text))

		if !ok {
			return append(stack, s.t.p.Place(frame{name: "[code]"})), false
		}

		stack = append(stack, s.t.place(r, uint32(pc-text)))

		if r.isFunction() {
			depth, ok := obj.depth(r, uint32(pc-text))

			if !ok {
				return append(stack, s.t.unread), false
			}

			next = uint64(depth)
		}
	} else if stack = append(stack, s.goes_(pc+1).places...); len(stack) == 0 {
		return append(stack, s.t.unread), false
	}

	// All of them, to what the first was called by, which is no function of
	// the module, or to where the first returns. Linux is now and then wrong
	// about where the stack was (when a sample is taken as it turns to a
	// page that the code touches for the first time, on a virtual machine):
	// the function is right then, and what called it is not known.
	for last := len(stack); ; {
		if len(stack) >= profiledMost || next+8 > uint64(len(dump)) && len(dump) == sampleStack {
			return append(stack, s.t.deeper), false
		}

		if next+8 > uint64(len(dump)) {
			return append(stack[:last], s.t.unread), false
		}

		back := uintptr(le.Uint64(dump[next:])) - 1

		if back+1 == finishedAt() {
			return stack, false
		}

		if back-text >= uintptr(obj.text) {
			return append(stack[:last], s.t.unread), false
		}

		r, ok := obj.region(uint32(back - text))

		if !ok {
			return append(stack[:last], s.t.unread), false
		}

		if !r.isFunction() {
			return stack, false
		}

		depth, ok := obj.depth(r, uint32(back-text))

		if !ok {
			return append(stack[:last], s.t.unread), false
		}

		stack = append(stack, s.t.place(r, uint32(back-text)))
		next += 8 + uint64(depth)
	}
}

// A sample in the host: Go's functions, each of which has the frame pointer
// of the one that called it and then where it returns to, up to the one that
// runs the code.
func (s *sampler) host(stack []uint64, pc, bp, sp uintptr, dump []byte) ([]uint64, bool) {
	le := binary.LittleEndian

	for pc++; ; {
		place := s.goes_(pc)

		if place.own {
			s.own++

			return nil, false
		}

		if place.root {
			return stack, true
		}

		if place.places == nil {
			return append(stack, s.t.unread), false
		}

		stack = append(stack, place.places...)

		if bp < sp || uint64(bp-sp)+16 > uint64(len(dump)) || len(stack) >= profiledMost {
			return append(stack, s.t.unread), false
		}

		frame := dump[bp-sp:]
		above := uintptr(le.Uint64(frame))

		if pc = uintptr(le.Uint64(frame[8:])); above <= bp {
			above = 0
		}

		bp = above
	}
}

// A place in the host that a function returns to: with no functions, if it
// is none of Go's.
func (s *sampler) goes_(pc uintptr) *goPlace {
	place, ok := s.goes[pc]

	if ok {
		return place
	}

	place = &goPlace{}
	s.goes[pc] = place

	for frames := runtime.CallersFrames([]uintptr{pc}); ; {
		at, more := frames.Next()

		switch at.Function {
		case "main.(*Native).run":
			place.root = true
		case "main.(*sampler).drain":
			place.own = true
		case "":
			return place
		}

		place.places = append(place.places, s.t.p.Place(frame{at.Function, at.File, uint32(max(at.Line, 0))}))

		if !more {
			return place
		}
	}
}

func written(p *Profile, name string) {
	file, err := os.Create(name)

	if err == nil {
		if err = p.Write(file); err == nil {
			err = file.Close()
		}
	}

	if err != nil {
		fmt.Fprintf(os.Stderr, "skrun: %v\n", err)
	}
}

package main

import (
	"encoding/binary"
	"fmt"
	"io"
	"math"
	"math/bits"
	"time"
	"unsafe"
)

// Generational and compacting GC host ("shiton_gc") for Shiton wasm modules,
// whichever engine runs them (wazero.go, native.go). Mirrors the Heap / Kept /
// card-mark / tagged-union / FAM protocol emitted by bin/shiton/wasm.sk and
// lib/sk/gc_wasm.sk.

const (
	heapTop   = 0
	heapEnd   = 4
	heapStack = 8
	heapLimit = 12
	heapRoots = 16
	heapSaid  = 32

	pageSize  = 65536
	hugePage  = 2 << 20
	keptHead  = 8
	keptYoung = 128 << 10
	// What is new is as much as what is old, but no more than this: with
	// more, less of it is moved for having lived a little, with much more it
	// is in no cache.
	keptYoungMost = 16 << 20
	// All is collected when there is this much more than lived the last time,
	// or keptGrowth times that: most of what is old lives on, so it is all
	// moved for little, and what is small never comes to it.
	keptLeast  = 256 << 20
	keptGrowth = 3
	keptStack  = 32 << 10
	keptSpare  = 4 << 10
	keptPage   = 12
	keptBlock  = 7
	keptMarks  = 64 << 10
	keptTodo   = 64 << 10
	// The program is shown what is new a piece of this many bytes (1<<) at a
	// time: with less, it asks the host too often, with more, more is gone
	// over to find where a thing begins.
	keptPiece = 14

	keptTagged  = uint32(1 << 31)
	keptFam     = uint32(1 << 30)
	keptWide    = uint32(1 << 31)
	keptDynamic = uint32(2)
)

type gcFatal struct {
	msg string
}

func (e *gcFatal) Error() string { return e.msg }

type KeptStack struct {
	low, high uint32
}

// Guest is the program a collector serves, as its engine has it: all of its
// memory, which only grows and may be elsewhere after it did; the first 64 KB
// of it, the marks, which need not be with the rest; and where its heap may
// begin.
type Guest interface {
	Memory() []byte
	Marks() []byte
	Grow(pages uint32) bool
	HeapBase() (uint32, bool)
}

type GC struct {
	chaos        bool
	chaosInPlace bool
	memLimit     uint64

	guest  Guest
	begun  bool
	at     uint32
	low    uint32
	young  uint32
	limit  uint32
	whole  bool
	manual bool
	times  uint32
	stacks []KeptStack
	starts []uint32
	stats  *gcStats
	counts *allocCounts

	// What a collection needs is kept for the next one: where it puts what
	// lives, of all (space) and of what is new (spare), what it moved and is
	// yet to look into (todo), and where new things are, as parse finds it.
	space, spare []byte
	todo         []uint32
	begins       []uint64
	inside       []uint32
	seen         []uint32

	// Where what is new really ends: the program is shown no more of it than
	// to the end of a piece (as counted from where what is new begins), so
	// that it asks the host for the thing that goes over there, and the host
	// knows where a thing begins in each piece without going over the others.
	// firsts has, for each piece, the thing its first byte is in or begins
	// with, as long as what is new begins at firstsAt.
	end      uint32
	firsts   []uint32
	firstsAt uint32

	tagsState uint32
	tagsAt    uint32
	tagsCap   uint32
}

// What a collector did, for whoever asks when the program has ended (skrun
// -gc-stats): how many times it collected what was new (young) and how many
// times all (whole), how long that took, how many bytes the program made, how
// many of them a collection of the new found alive and made old (aged), how
// many were alive after the last collection of all, and how much memory the
// program has.
type gcStats struct {
	young, whole uint64
	spent        time.Duration
	made, aged   uint64
	lived        uint64
}

func (g *GC) report(to io.Writer) {
	s := g.stats
	if s == nil {
		return
	}
	made, memory := s.made, uint64(0)
	if g.begun {
		made += uint64(g.keptTop() - g.young)
		memory = uint64(len(g.mem()))
	}
	mb := func(n uint64) float64 { return float64(n) / (1 << 20) }
	fmt.Fprintf(to, "skrun: gc: young %d, whole %d, time %.3f s, made %.1f MiB, aged %.1f MiB, alive %.1f MiB, memory %.1f MiB\n",
		s.young, s.whole, s.spent.Seconds(), mb(made), mb(s.aged), mb(s.lived), mb(memory))
}

// Counts what the program makes, for whoever tells where it is made (skrun
// -alloc-profile): of all the bytes made, one in about every so many (rate)
// is counted, as that many, with the size of the thing it is of. The program
// is shown its nursery only as far as the next byte that is counted, so the
// thing that has it is asked of the host, which gives it where the program
// would have made it by itself: all is collected when it would be with nothing
// counted.
type allocCounts struct {
	rate  uint64
	count func(size uint32, bytes uint64)
	left  uint64 // how far the next counted byte is from where the top was shown
	from  uint32 // where the top was shown
	end   uint32 // where the nursery ends
	seed  uint64
}

func newAllocCounts(rate uint64, count func(size uint32, bytes uint64)) *allocCounts {
	c := &allocCounts{rate: rate, count: count, seed: 0x9e3779b97f4a7c15}
	c.left = c.next()

	return c
}

// How far the next counted byte is from the last: about the rate, but in
// step with nothing that the program does again and again, and the same each
// time the program runs.
func (c *allocCounts) next() uint64 {
	c.seed ^= c.seed << 13
	c.seed ^= c.seed >> 7
	c.seed ^= c.seed << 17

	return uint64(-math.Log(float64(c.seed>>11+1)/(1<<53))*float64(c.rate)) + 1
}

// The program made things by itself up to its top: the next counted byte is
// so much nearer.
func (g *GC) passed() {
	if c := g.counts; c != nil && g.begun {
		top := g.keptTop()
		c.left -= min(c.left, uint64(top-c.from))
		c.from = top
	}
}

// Shows the program where its nursery is: from the top to the end, or to the
// next byte that is counted, or to where the piece that the top is in ends.
func (g *GC) shows(top, end uint32) {
	g.end = end
	if c := g.counts; c != nil {
		c.from, c.end = top, end
		end = uint32(min(uint64(end), uint64(top)+c.left))
	}
	piece := (top - g.young) >> keptPiece
	at := g.young + piece<<keptPiece
	if at == top {
		g.first(piece, top)
	}
	end = uint32(min(uint64(end), uint64(at)+1<<keptPiece))
	g.put32(g.at+heapTop, top)
	g.put32(g.at+heapEnd, end)
}

// The thing that the first byte of a piece of what is new is in, or begins
// with: what was said of what was new before is of no use.
func (g *GC) first(piece, at uint32) {
	if g.firstsAt != g.young {
		g.firstsAt, g.firsts = g.young, g.firsts[:0]
	}
	for uint32(len(g.firsts)) <= piece {
		g.firsts = append(g.firsts, 0)
	}
	g.firsts[piece] = at
}

// A thing that the host put in what is new, from at to end: it is the first
// of the pieces that begin with it or in it. (The piece that begins where it
// ends has what comes next, as shows says when it is told the top.)
func (g *GC) put(at, end uint32) {
	piece := uint32((uint64(at-g.young) + 1<<keptPiece - 1) >> keptPiece)
	for ; uint64(g.young)+uint64(piece)<<keptPiece < uint64(end); piece++ {
		g.first(piece, at)
	}
}

// Counts a thing that is made now, if a counted byte is of it, and gives it
// if there is room for it where the program was not shown any.
func (g *GC) counted(size uint32, of uint32, need uint64) uint32 {
	c := g.counts
	g.passed()
	bytes := uint64(0)
	for c.left < need {
		bytes += c.rate
		c.left += c.next()
	}
	c.left -= need
	at := c.from
	if bytes == 0 {
		return 0
	}
	c.count(size, bytes)
	if uint64(at)+need > uint64(c.end) {
		return 0
	}
	b := g.mem()[at : at+uint32(need)]
	binary.LittleEndian.PutUint32(b, of)
	binary.LittleEndian.PutUint32(b[4:], size)
	clear(b[keptHead:])
	g.put(at, at+uint32(need))
	g.shows(at+uint32(need), c.end)
	return at + keptHead
}

func (g *GC) fail(msg string) {
	panic(&gcFatal{msg: msg})
}

func (g *GC) broken() {
	g.fail("gc: the heap is broken")
}

func (g *GC) mem() []byte {
	return g.guest.Memory()
}

func (g *GC) ensure(end uint64) bool {
	if end > math.MaxUint32 || (g.memLimit > 0 && end > g.memLimit) {
		return false
	}
	cur := uint64(len(g.mem()))
	if end <= cur {
		return true
	}
	// To the end of 2 MB, when there is so much: Linux gives a program its
	// memory by as many, if all of them are the program's.
	if more := (end + hugePage - 1) &^ (hugePage - 1); more <= math.MaxUint32 && (g.memLimit == 0 || more <= g.memLimit) {
		if g.guest.Grow(uint32((more - cur + pageSize - 1) / pageSize)) {
			return true
		}
	}
	return g.guest.Grow(uint32((end - cur + pageSize - 1) / pageSize))
}

func (g *GC) u32(at uint32) uint32 {
	b := g.mem()
	if uint64(at)+4 > uint64(len(b)) {
		g.broken()
	}
	return binary.LittleEndian.Uint32(b[at:])
}

func (g *GC) put32(at, v uint32) {
	b := g.mem()
	if uint64(at)+4 > uint64(len(b)) {
		g.broken()
	}
	binary.LittleEndian.PutUint32(b[at:], v)
}

func keptSize(size uint32) uint64 {
	return keptHead + (uint64(size)+7)&^7
}

func keptMost(old uint32) uint32 {
	return min(max(old, keptYoung), keptYoungMost)
}

func (g *GC) begin(at, size uint32) {
	base, ok := g.guest.HeapBase()
	if !ok || base < keptMarks {
		g.fail("gc: not a program with a GC")
	}
	low := (uint64(base) + 7) &^ 7
	if !g.ensure(low) {
		g.fail("out of memory")
	}
	if uint64(at)+heapSaid > uint64(len(g.mem())) {
		g.broken()
	}
	g.begun = true
	g.at = at
	g.low = uint32(low)
	g.young = uint32(low)
	g.moreStack(uint64(size))
	g.nursery(g.young)
	g.limit = g.young + keptLeast
}

func (g *GC) keptTop() uint32 {
	if !g.begun {
		g.fail("gc: not a program with a GC")
	}
	top := g.u32(g.at + heapTop)
	if top < g.young || top&7 != 0 || uint64(top) > uint64(len(g.mem())) {
		g.broken()
	}
	return top
}

// What the program asks of its host, as lib/sk/gc_wasm.sk names it.

func (g *GC) gcCollect(whole bool) {
	g.passed()
	g.collect(0, whole)
	g.nursery(g.young)
}

func (g *GC) gcManual(on bool) {
	g.manual = on
}

func (g *GC) gcTags(state uint32) {
	if state&3 != 0 || uint64(state)+8 > uint64(g.low) {
		g.broken()
	}
	if g.tagsState != 0 {
		if g.tagsState != state {
			g.broken()
		}
		return
	}
	g.tagsState = state
	top := g.keptTop()
	g.nursery(top)
}

func tagsNeeded(bytes uint64) uint32 {
	// Include 8 trailing guard bytes so 8-byte u64 tag reads at (addr >> 5)
	// stay strictly in bounds up to the end of linear memory.
	return uint32((((bytes + 31) >> 5) + 15) &^ 7)
}

func tagBit(tags []byte, addr, base uint32) bool {
	if addr < base {
		return false
	}
	d := addr - base
	i := d >> 5
	return i < uint32(len(tags)) && tags[i]&(1<<((d>>2)&7)) != 0
}

func setTagBit(tags []byte, addr, base uint32) {
	d := addr - base
	i := d >> 5
	if i < uint32(len(tags)) {
		tags[i] |= 1 << ((d >> 2) & 7)
	}
}

func clearTagBit(tags []byte, addr, base uint32) {
	d := addr - base
	i := d >> 5
	if i < uint32(len(tags)) {
		tags[i] &^= 1 << ((d >> 2) & 7)
	}
}

func copyTagBits(dst []byte, dstBase, dstAddr uint32, src []byte, srcBase, srcAddr, size uint32, clearZero bool) {
	n := size &^ 3
	if n == 0 || srcAddr < srcBase || dstAddr < dstBase {
		return
	}
	off := uint32(0)
	if (dstAddr-dstBase)&31 == (srcAddr-srcBase)&31 {
		for off < n && (srcAddr+off-srcBase)&31 != 0 {
			if tagBit(src, srcAddr+off, srcBase) {
				setTagBit(dst, dstAddr+off, dstBase)
			} else if clearZero {
				clearTagBit(dst, dstAddr+off, dstBase)
			}
			off += 4
		}
		if rem := (n - off) >> 5; rem > 0 {
			si := (srcAddr + off - srcBase) >> 5
			di := (dstAddr + off - dstBase) >> 5
			if si < uint32(len(src)) && di < uint32(len(dst)) {
				count := min(rem, uint32(len(src))-si, uint32(len(dst))-di)
				if clearZero {
					copy(dst[di:di+count], src[si:si+count])
				} else {
					i := uint32(0)
					for ; i+8 <= count; i += 8 {
						if w := binary.LittleEndian.Uint64(src[si+i:]); w != 0 {
							cur := binary.LittleEndian.Uint64(dst[di+i:])
							binary.LittleEndian.PutUint64(dst[di+i:], cur|w)
						}
					}
					for ; i < count; i++ {
						if b := src[si+i]; b != 0 {
							dst[di+i] |= b
						}
					}
				}
			}
			off += rem << 5
		}
		for ; off < n; off += 4 {
			if tagBit(src, srcAddr+off, srcBase) {
				setTagBit(dst, dstAddr+off, dstBase)
			} else if clearZero {
				clearTagBit(dst, dstAddr+off, dstBase)
			}
		}
		return
	}
	if !clearZero {
		for off < n && (srcAddr+off-srcBase)&31 != 0 {
			if tagBit(src, srcAddr+off, srcBase) {
				setTagBit(dst, dstAddr+off, dstBase)
			}
			off += 4
		}
		for off+256 <= n {
			si := (srcAddr + off - srcBase) >> 5
			if si+8 > uint32(len(src)) {
				break
			}
			w := binary.LittleEndian.Uint64(src[si:])
			for w != 0 {
				b := uint32(bits.TrailingZeros64(w))
				w &= w - 1
				setTagBit(dst, dstAddr+off+b*4, dstBase)
			}
			off += 256
		}
		for off+32 <= n {
			si := (srcAddr + off - srcBase) >> 5
			if si >= uint32(len(src)) {
				break
			}
			tb := src[si]
			for tb != 0 {
				b := uint32(bits.TrailingZeros8(tb))
				tb &= tb - 1
				setTagBit(dst, dstAddr+off+b*4, dstBase)
			}
			off += 32
		}
		for ; off < n; off += 4 {
			if tagBit(src, srcAddr+off, srcBase) {
				setTagBit(dst, dstAddr+off, dstBase)
			}
		}
		return
	}
	for ; off < n; off += 4 {
		if tagBit(src, srcAddr+off, srcBase) {
			setTagBit(dst, dstAddr+off, dstBase)
		} else {
			clearTagBit(dst, dstAddr+off, dstBase)
		}
	}
}

func clearTagBits(tags []byte, base, addr, size uint32) {
	n := size &^ 3
	if n == 0 || addr < base {
		return
	}
	off := uint32(0)
	for off < n && (addr+off-base)&31 != 0 {
		clearTagBit(tags, addr+off, base)
		off += 4
	}
	if rem := (n - off) >> 5; rem > 0 {
		i := (addr + off - base) >> 5
		if i < uint32(len(tags)) {
			count := min(rem, uint32(len(tags))-i)
			clear(tags[i : i+count])
		}
		off += rem << 5
	}
	for ; off < n; off += 4 {
		clearTagBit(tags, addr+off, base)
	}
}

func (g *GC) syncTags(top *uint32) {
	if g.tagsState == 0 {
		return
	}
	memLen := uint64(len(g.mem()))
	if g.tagsAt != 0 && uint64(g.tagsCap)*32 >= memLen {
		return
	}
	wantCap := max(tagsNeeded(memLen), g.tagsCap*2)
	for {
		need := keptSize(wantCap)
		end := uint64(*top) + need
		if end > math.MaxUint32 || !g.ensure(end) {
			g.fail("out of memory")
		}
		memLen = uint64(len(g.mem()))
		if uint64(wantCap)*32 >= memLen {
			break
		}
		wantCap = tagsNeeded(memLen)
	}
	at := *top
	need := keptSize(wantCap)
	mem := g.mem()
	put32(mem, at, 0)
	put32(mem, at+4, wantCap)
	clear(mem[at+keptHead : at+uint32(need)])
	if g.tagsAt != 0 && g.tagsCap > 0 {
		copy(mem[at+keptHead:], mem[g.tagsAt+keptHead:g.tagsAt+keptHead+g.tagsCap])
	}
	oldTop := at
	*top = at + uint32(need)
	if oldTop == g.young {
		g.holds(oldTop, *top)
	} else {
		g.put(oldTop, *top)
	}
	g.tagsAt = at
	g.tagsCap = wantCap
	put32(mem, g.tagsState, at+keptHead)
	put32(mem, g.tagsState+4, wantCap)
}

func (g *GC) gcNew(size, of uint32) uint32 {
	if size > 1<<30 {
		g.fail("out of memory")
	}
	need := keptSize(size)
	if g.counts != nil {
		if at := g.counted(size, of, need); at != 0 {
			return at
		}
	}
	if at := g.keptTop(); uint64(at)+need <= uint64(g.end) {
		// Only the piece ended: there is room yet.
		b := g.mem()[at : at+uint32(need)]
		binary.LittleEndian.PutUint32(b, of)
		binary.LittleEndian.PutUint32(b[4:], size)
		clear(b[keptHead:])
		g.put(at, at+uint32(need))
		g.shows(at+uint32(need), g.end)
		return at + keptHead
	}
	if !g.manual {
		g.collect(need, false)
	}
	at := g.keptTop()
	end := uint64(at) + need
	if end > math.MaxUint32 || !g.ensure(end) {
		g.collect(need, true)
		at = g.keptTop()
		end = uint64(at) + need
		if end > math.MaxUint32 || !g.ensure(end) {
			g.fail("out of memory")
		}
	}
	mem := g.mem()
	b := mem[at : at+uint32(need)]
	binary.LittleEndian.PutUint32(b, of)
	binary.LittleEndian.PutUint32(b[4:], size)
	clear(b[keptHead:])
	if !g.manual && at == g.young && need > keptYoung/4 {
		g.holds(at, uint32(end))
	} else {
		g.put(at, uint32(end))
	}
	g.nursery(uint32(end))
	return at + keptHead
}

func (g *GC) nursery(top uint32) {
	most := keptMost(g.young - g.low)
	end := uint64(g.young) + uint64(most)
	if end < uint64(top)+keptYoung/4 {
		if g.manual {
			step := min(max(uint64(top-g.young), uint64(512<<10)), 4<<20)
			end = uint64(top) + step
		} else {
			end = uint64(top) + keptYoung/4
		}
	}
	if g.chaos {
		end = uint64(top)
	}
	for cur := uint64(len(g.mem())); !g.ensure(end); {
		if end = uint64(top) + (end-uint64(top))/2; end < cur+pageSize {
			end = cur
			break
		}
	}
	if g.tagsState != 0 {
		g.syncTags(&top)
		if end < uint64(top) {
			end = uint64(top)
		}
		if !g.ensure(end) {
			end = uint64(len(g.mem()))
		}
		g.syncTags(&top)
		if end < uint64(top) {
			end = uint64(top)
		}
	}
	g.shows(top, uint32(min(end, math.MaxUint32)&^7))
}

func (g *GC) holds(at, end uint32) {
	g.starts = covers(g.starts, at, end)
	g.young = end
	if g.stats != nil {
		g.stats.made += uint64(end - at)
	}
}

// The old thing each block of 1<<keptBlock bytes begins in or with, for whoever
// has an address somewhere in a thing and looks for the thing (thingOf, page):
// a block is so much smaller than a page of marks that few things are gone
// over from its start.
func covers(starts []uint32, at, end uint32) []uint32 {
	first, last := (uint64(at)+1<<keptBlock-1)>>keptBlock, (uint64(end)+1<<keptBlock-1)>>keptBlock
	if last <= first {
		return starts
	}
	if uint64(len(starts)) < last {
		starts = append(starts, make([]uint32, last-uint64(len(starts)))...)
	}
	for block := first; block < last; block++ {
		starts[block] = at
	}
	return starts
}

func (g *GC) gcRoom(at, size uint32) {
	if !g.begun {
		g.begin(at, size)
		return
	}
	n := g.stackOf(g.u32(g.at + heapStack))
	if n < 0 {
		g.broken()
	}
	if s := g.stacks[n]; uint64(g.u32(g.at+heapStack)) >= uint64(s.low)+keptSpare+uint64(size) {
		g.put32(g.at+heapLimit, s.low+keptSpare)
		return
	}
	if n+1 < len(g.stacks) {
		if s := g.stacks[n+1]; uint64(s.high-s.low) >= uint64(size)+keptSpare {
			g.useStack(s)
			return
		}
	}
	g.passed()
	g.stacks = g.stacks[:n+1]
	g.moreStack(uint64(size))
	g.whole = true
	g.shows(g.young, g.young)
}

func (g *GC) stackOf(at uint32) int {
	for n := len(g.stacks) - 1; n >= 0; n-- {
		if s := g.stacks[n]; at >= s.low && at <= s.high && at&7 == 0 {
			return n
		}
	}
	return -1
}

func (g *GC) useStack(s KeptStack) {
	g.put32(g.at+heapStack, s.high)
	g.put32(g.at+heapLimit, s.low+keptSpare)
}

func (g *GC) moreStack(size uint64) {
	room := uint64(keptStack)
	for _, s := range g.stacks {
		room += 2 * uint64(s.high-s.low)
	}
	room = (max(room, size+2*keptSpare) + 7) &^ 7
	at := g.young
	if len(g.stacks) > 0 {
		at = g.keptTop()
		m := collection{g: g, from: g.mem(), top: at}
		for x := g.young; x < at; {
			end := x + m.sizeAt(x)
			g.holds(x, end)
			x = end
		}
	}
	end := uint64(at) + keptHead + room
	if end > math.MaxUint32 || !g.ensure(end) {
		g.fail("out of memory")
	}
	g.put32(at, 0)
	g.put32(at+4, uint32(room))
	g.holds(at, uint32(end))
	s := KeptStack{at + keptHead, uint32(end)}
	g.stacks = append(g.stacks, s)
	g.useStack(s)
}

// ---- collection -------------------------------------------------------------

type keptLine struct {
	lives  uint64
	before uint32
}

type collection struct {
	g        *GC
	from, to []byte
	own      []byte
	least    uint32
	top      uint32
	base     uint32
	next     uint32
	frames   []uint32
	starts   []uint32
	seen     []uint32 // how far each piece of what is new is in the GC's begins and inside
	stacks   []KeptStack
	lasts    []uint32
	went     []uint32

	marks, tells bool
	todo         []uint32
	missed       uint32
	lines        []keptLine

	oldTags     []byte
	newTags     []byte
	newTagsBase uint32
}

func (g *GC) collect(need uint64, whole bool) {
	top := g.keptTop()
	g.times++
	whole = whole || g.whole || uint64(g.young)+need > uint64(g.limit)
	if g.chaos {
		whole = whole || g.times%4 == 0
	}
	if s := g.stats; s != nil {
		began, was := time.Now(), g.young
		s.made += uint64(top - was)
		defer func() {
			s.spent += time.Since(began)
			if whole {
				s.whole++
				s.lived = uint64(g.young - g.low)
			} else if top > was {
				s.young++
				s.aged += uint64(g.young - was)
			}
		}()
	}
	if whole {
		g.collectAll(top, need)
	} else if top > g.young {
		g.collectYoung(top)
	}
}

func (g *GC) collectYoung(top uint32) {
	// There is room for all that is new to live, and when there is not, twice
	// as much is made, for more is new the more is old: a small program has
	// little of it, and a large one makes it a few times.
	if room := max(int(top-g.young), keptYoung); len(g.spare) < room {
		room = max(room, 2*len(g.spare))
		g.spare = nil
		g.spare = make([]byte, room)
	}
	mem := g.mem()
	m := collection{
		g: g, from: mem, to: g.spare, own: mem,
		least: g.young, top: top, base: g.young, next: g.young, starts: g.starts,
		todo: g.todo[:0],
	}
	if g.tagsState != 0 && g.tagsAt != 0 {
		m.oldTags = mem[g.tagsAt+keptHead : g.tagsAt+keptHead+g.tagsCap]
		m.newTagsBase = g.young &^ 31
		m.newTags = make([]byte, tagsNeeded(uint64(top-m.newTagsBase)+keptYoung))
	}
	m.chain()
	m.roots()
	newTagsObj := g.tagsAt
	if g.tagsState != 0 && g.tagsAt >= g.young {
		newTagsObj = m.moved(g.tagsAt)
	}
	for _, f := range m.frames {
		m.points(&m.from, get32(mem, f), f, get32(mem, get32(mem, f)))
	}
	m.noted()
	m.lives()
	if m.next > g.young {
		copy(mem[g.young:], m.to[:m.next-g.young])
	}
	if g.tagsState != 0 && g.tagsAt != 0 {
		if g.tagsAt >= g.young {
			g.tagsAt = newTagsObj
			put32(mem, g.tagsState, g.tagsAt+keptHead)
		}
		dstTags := mem[g.tagsAt+keptHead : g.tagsAt+keptHead+g.tagsCap]
		if m.next > g.young {
			copyTagBits(dstTags, 0, g.young, m.newTags, m.newTagsBase, g.young, m.next-g.young, true)
		}
		if top > m.next {
			clearTagBits(dstTags, 0, m.next, top-m.next)
		}
	}
	marks := min((uint64(len(mem))+1<<keptPage-1)>>keptPage, keptMarks)
	clear(g.guest.Marks()[:marks])
	if len(g.spare) > 2*keptYoungMost {
		g.spare = nil
	}
	g.starts, g.young = m.starts, m.next
	g.keeps(m.todo)
	g.tops(g.young)
}

func (g *GC) collectAll(top uint32, _ uint64) {
	mem := g.mem()
	m := collection{g: g, from: mem, own: mem, least: g.low, top: top}
	m.chain()
	stack, more := m.stack()
	g.ensure(uint64(top) + more)
	mem = g.mem()
	m.from = mem
	m.own = mem
	if g.tagsState != 0 && g.tagsAt != 0 {
		m.oldTags = append([]byte(nil), mem[g.tagsAt+keptHead:g.tagsAt+keptHead+g.tagsCap]...)
		m.newTags = make([]byte, tagsNeeded(uint64(top)+more))
		copyTagBits(m.newTags, 0, keptMarks, m.oldTags, 0, keptMarks, g.low-keptMarks, false)
	}

	if !g.chaosInPlace {
		// Copy-compact into a buffer, then write back into linear memory. The
		// buffer is as long as all there is, of which only what lives is ever
		// written, and it is the one of the last time when that is enough: no
		// more is asked of Go, and none of it is cleared, so settle and moved
		// leave nothing below m.next that they did not write.
		if bufLen := uint64(top-g.low) + more; uint64(len(g.space)) < bufLen {
			g.space = nil
			g.space = make([]byte, bufLen+bufLen/4)
		}
		m.to = g.space
		m.base = g.low
		m.todo = g.todo[:0]
		m.settle(stack)
		m.roots()
		m.lives()
		g.keeps(m.todo)
		if !g.ensure(uint64(m.next)) {
			g.fail("out of memory")
		}
		mem = g.mem()
		copy(mem[g.low:], m.to[:m.next-g.low])
		if m.next < top {
			clear(mem[m.next:top])
		}
	} else {
		m.to = mem
		m.slide(stack)
	}

	if g.tagsState != 0 {
		memLen := uint64(len(g.mem()))
		tagCap := tagsNeeded(memLen)
		for {
			needTags := keptSize(tagCap)
			if uint64(m.next)+needTags > math.MaxUint32 || !g.ensure(uint64(m.next)+needTags) {
				g.fail("out of memory")
			}
			memLen = uint64(len(g.mem()))
			if uint64(tagCap)*32 >= memLen {
				break
			}
			tagCap = tagsNeeded(memLen)
		}
		mem = g.mem()
		needTags := keptSize(tagCap)
		tagObj := m.next
		put32(mem, tagObj, 0)
		put32(mem, tagObj+4, tagCap)
		clear(mem[tagObj+keptHead : tagObj+uint32(needTags)])
		copy(mem[tagObj+keptHead:], m.newTags[:min(len(m.newTags), int(tagCap))])
		m.starts = covers(m.starts, tagObj, tagObj+uint32(needTags))
		g.tagsAt = tagObj
		g.tagsCap = tagCap
		m.next = tagObj + uint32(needTags)
		put32(mem, g.tagsState, tagObj+keptHead)
		put32(mem, g.tagsState+4, tagCap)
	}

	clear(g.guest.Marks())
	g.starts, g.young, g.whole = m.starts, m.next, false
	// The next whole collection is when there is keptGrowth times more than
	// lives now: each copies all that lives, so the fewer the better, and what
	// is dead meanwhile is only memory.
	g.limit = uint32(min(uint64(m.next)+max(keptGrowth*uint64(m.next-g.low), keptLeast), math.MaxUint32))
	g.tops(g.young)
}

// The list of what is to be looked into is kept for the next collection,
// unless it came to be long: then it is as rare as what made it so.
func (g *GC) keeps(todo []uint32) {
	if g.todo = todo[:0]; cap(todo) > keptTodo<<4 {
		g.todo = nil
	}
}

// The top is elsewhere, after what lives.
func (g *GC) tops(top uint32) {
	g.put32(g.at+heapTop, top)
	if c := g.counts; c != nil {
		c.from = top
	}
}

func get32(b []byte, at uint32) uint32 {
	return binary.LittleEndian.Uint32(b[at:])
}

func put32(b []byte, at, v uint32) {
	binary.LittleEndian.PutUint32(b[at:], v)
}

func (m *collection) sizeAt(at uint32) uint32 {
	if uint64(at)+keptHead > uint64(m.top) {
		m.g.broken()
	}
	size := keptSize(get32(m.from, at+4))
	if uint64(at)+size > uint64(m.top) {
		m.g.broken()
	}
	return uint32(size)
}

func (m *collection) chain() {
	f := get32(m.from, m.g.at+heapStack)
	n := m.g.stackOf(f)
	if n < 0 {
		m.g.broken()
	}
	for {
		s := m.g.stacks[n]
		for f < s.high {
			of := get32(m.from, f)
			if s.high-f < keptHead || uint64(of)+8 > uint64(m.g.low) {
				m.g.broken()
			}
			size := get32(m.own, of)
			if size < keptHead || size&7 != 0 || size > s.high-f {
				m.g.broken()
			}
			m.frames = append(m.frames, f)
			f += size
		}
		if n == 0 {
			return
		}
		if len(m.frames) == 0 {
			m.g.broken()
		}
		f = get32(m.from, m.frames[len(m.frames)-1]+4)
		was := m.g.stackOf(f)
		if was < 0 || was >= n {
			m.g.broken()
		}
		n = was
	}
}

func (m *collection) stack() (room, more uint64) {
	used, had := uint64(0), uint64(0)
	m.stacks, m.lasts = m.g.stacks, make([]uint32, len(m.g.stacks))
	for n, s := range m.stacks {
		had += keptHead + uint64(s.high-s.low)
		m.lasts[n] = s.high
	}
	for _, f := range m.frames {
		n := m.g.stackOf(f)
		m.lasts[n] = min(m.lasts[n], f)
	}
	for n, s := range m.stacks {
		used += uint64(s.high - m.lasts[n])
	}
	room = max(keptStack, 2*used+2*keptSpare)
	// A stack that was once so deep is so again, and when it is made longer
	// all is collected: so it is never made shorter here, whatever little of
	// it is used now. But where each collection is asked for, to see all the
	// ways there are, it is, and so is made longer again.
	if !m.g.chaos {
		room = max(room, had-keptHead*uint64(len(m.stacks)))
	}
	return room, max(keptHead+room, had) - had
}

func (m *collection) settle(room uint64) {
	g := m.g
	end := uint64(g.low) + keptHead + room
	at := uint32(end)
	m.went = make([]uint32, len(m.stacks))
	for n, s := range m.stacks {
		m.went[n] = at - s.high
		at -= s.high - m.lasts[n]
		copy(m.to[at-m.base:], m.from[m.lasts[n]:s.high])
	}
	put32(m.to, g.low-m.base, 0)
	put32(m.to, g.low-m.base+4, uint32(room))
	clear(m.to[g.low-m.base+keptHead : at-m.base])
	m.starts = covers(nil, g.low, uint32(end))
	m.next = uint32(end)
	for _, f := range m.frames {
		now := f + m.went[g.stackOf(f)]
		size := get32(m.own, get32(m.to, now-m.base))
		put32(m.to, now-m.base+4, now+size)
		m.points(&m.to, get32(m.to, now-m.base), now-m.base, size)
	}
	g.stacks = []KeptStack{{g.low + keptHead, uint32(end)}}
	put32(m.own, g.at+heapStack, at)
	put32(m.own, g.at+heapLimit, g.stacks[0].low+keptSpare)
}

func (m *collection) roots() {
	if at := get32(m.own, m.g.at+heapRoots); at != 0 {
		low := uint64(m.g.low)
		if uint64(at)+4 > low {
			m.g.broken()
		}
		raw := get32(m.own, at)
		count := raw &^ keptTagged
		if uint64(at)+4+4*uint64(count) > low {
			m.g.broken()
		}
		for n := range count {
			x := get32(m.own, at+4+4*n)
			if uint64(x&^1)+4 > low {
				m.g.broken()
			}
			m.point(&m.own, x&^1, x&1 != 0)
		}
		if raw&keptTagged != 0 {
			pos := uint64(at) + 4 + 4*uint64(count)
			if pos+4 > low {
				m.g.broken()
			}
			tagCount := get32(m.own, uint32(pos))
			pos += 4
			if pos+16*uint64(tagCount) > low {
				m.g.broken()
			}
			tags := unsafe.Slice((*uint32)(unsafe.Pointer(&m.own[pos])), 4*tagCount)
			for i := 0; i < len(tags); i += 4 {
				if sub, subAt := m.tagged(m.own, 0, m.g.low, tags[i:i+4]); sub != 0 {
					m.points(&m.own, sub, subAt, get32(m.own, sub))
				}
			}
		}
	}
	if m.oldTags != nil && m.g.low > keptMarks {
		if m.least == m.g.low {
			m.scanDynamic(&m.own, 0, keptMarks, m.g.low-keptMarks, m.oldTags, 0)
		} else {
			marks := m.g.guest.Marks()
			end := (uint64(m.g.low) + 1<<keptPage - 1) >> keptPage
			for page := uint64(keptMarks) >> keptPage; page < end; {
				if page&7 == 0 && page+8 <= end && binary.LittleEndian.Uint64(marks[page%keptMarks:]) == 0 {
					page += 8
					continue
				}
				if marks[page%keptMarks] != 0 {
					from := max(uint32(page<<keptPage), keptMarks)
					to := min(uint32((page+1)<<keptPage), m.g.low)
					m.scanDynamic(&m.own, 0, from, to-from, m.oldTags, 0)
				}
				page++
			}
		}
	}
}

func (m *collection) scanDynamic(in *[]byte, baseAddr, at, size uint32, tags []byte, tagsBase uint32) {
	n := size &^ 3
	if n == 0 {
		return
	}
	guestAt := baseAddr + at
	if guestAt < tagsBase {
		return
	}
	off := uint32(0)
	for off < n && (guestAt+off-tagsBase)&31 != 0 {
		if tagBit(tags, guestAt+off, tagsBase) {
			if to := get32(*in, at+off); to-m.least <= m.top-m.least {
				m.point(in, at+off, true)
			}
		}
		off += 4
	}
	for off+256 <= n {
		bi := (guestAt + off - tagsBase) >> 5
		if bi+8 > uint32(len(tags)) {
			break
		}
		w := binary.LittleEndian.Uint64(tags[bi:])
		for w != 0 {
			b := uint32(bits.TrailingZeros64(w))
			w &= w - 1
			o := off + b*4
			if to := get32(*in, at+o); to-m.least <= m.top-m.least {
				m.point(in, at+o, true)
			}
		}
		off += 256
	}
	for off+32 <= n {
		bi := (guestAt + off - tagsBase) >> 5
		if bi >= uint32(len(tags)) {
			break
		}
		tb := tags[bi]
		for tb != 0 {
			b := uint32(bits.TrailingZeros8(tb))
			tb &= tb - 1
			o := off + b*4
			if to := get32(*in, at+o); to-m.least <= m.top-m.least {
				m.point(in, at+o, true)
			}
		}
		off += 32
	}
	for ; off < n; off += 4 {
		if tagBit(tags, guestAt+off, tagsBase) {
			if to := get32(*in, at+off); to-m.least <= m.top-m.least {
				m.point(in, at+off, true)
			}
		}
	}
}

func (m *collection) noted() {
	marks := m.g.guest.Marks()
	end := (uint64(m.least) + 1<<keptPage - 1) >> keptPage
	for page := uint64(m.g.low) >> keptPage; page < end; {
		if page&7 == 0 && page+8 <= end && binary.LittleEndian.Uint64(marks[page%keptMarks:]) == 0 {
			page += 8
			continue
		}
		if marks[page%keptMarks] != 0 {
			m.page(uint32(page))
		}
		page++
	}
}

func (m *collection) page(page uint32) {
	from := max(page<<keptPage, m.g.low)
	end := uint32(min(uint64(page+1)<<keptPage, uint64(m.least)))
	at := m.g.low
	if from > at {
		at = m.g.starts[from>>keptBlock]
	}
	for at < end {
		size := m.sizeAt(at)
		if of := get32(m.from, at); of != 0 {
			if of == keptDynamic {
				if m.oldTags != nil {
					objFrom := (max(at+keptHead, from) + 3) &^ 3
					objEnd := min(at+keptHead+(get32(m.from, at+4)&^3), end)
					if objFrom < objEnd {
						m.scanDynamic(&m.from, 0, objFrom, objEnd-objFrom, m.oldTags, 0)
					}
				}
			} else {
				m.part(of, at+keptHead, get32(m.from, at+4), from, end)
			}
		}
		at += size
	}
}

func (m *collection) part(of, at, size, from, end uint32) {
	if tailOff, headMap, tailMap, ok := m.fam(of); ok {
		if headMap != 0 {
			headSize := m.famHeadSize(headMap, tailOff, size)
			if at < end && at+headSize > from {
				m.part(headMap, at, headSize, from, end)
			}
		}
		if tailMap != 0 && size > tailOff {
			if at+tailOff < end && at+size > from {
				m.part(tailMap, at+tailOff, size-tailOff, from, end)
			}
		}
		return
	}
	each, leaves, tags := m.leaves(of)
	if at < from {
		n := (from - at) / each * each
		if n >= size {
			return
		}
		at, size = at+n, size-n
	}
	for ; size >= each && at < end; size -= each {
		for _, x := range leaves {
			off := x &^ 1
			if off >= each {
				m.g.broken()
			}
			if at+off >= from && at+off < end {
				m.point(&m.from, at+off, x&1 != 0)
			}
		}
		for i := 0; i < len(tags); i += 4 {
			if sub, subAt := m.tagged(m.from, at, each, tags[i:i+4]); sub != 0 {
				m.part(sub, subAt, get32(m.own, sub), from, end)
			}
		}
		at += each
	}
}

// Looks into all that was moved, which moves what it has. What was moved last
// is looked into first, and of what a thing has, the first: so a thing is
// looked into while it is in the cache yet, not after all that was moved
// before it, and what it has comes to be near it for the program too.
func (m *collection) lives() {
	for len(m.todo) > 0 {
		at := m.todo[len(m.todo)-1]
		m.todo = m.todo[:len(m.todo)-1]
		from, size := len(m.todo), get32(m.to, at-m.base+4)
		if of := get32(m.to, at-m.base); of != keptDynamic {
			m.points(&m.to, of, at-m.base+keptHead, size)
		} else if m.newTags != nil {
			m.scanDynamic(&m.to, m.base, at-m.base+keptHead, size, m.newTags, m.newTagsBase)
		}
		for n, last := from, len(m.todo)-1; n < last; n, last = n+1, last-1 {
			m.todo[n], m.todo[last] = m.todo[last], m.todo[n]
		}
	}
}

func (m *collection) fam(of uint32) (uint32, uint32, uint32, bool) {
	low := uint64(m.g.low)
	if of&3 != 0 || uint64(of)+8 > low {
		m.g.broken()
	}
	raw := get32(m.own, of+4)
	if raw&keptFam == 0 {
		return 0, 0, 0, false
	}
	if raw != keptFam || uint64(of)+16 > low {
		m.g.broken()
	}
	return get32(m.own, of), get32(m.own, of+8), get32(m.own, of+12), true
}

func (m *collection) famHeadSize(headMap, tailOff, size uint32) uint32 {
	low := uint64(m.g.low)
	if headMap&3 != 0 || uint64(headMap)+8 > low || get32(m.own, headMap+4)&keptFam != 0 {
		m.g.broken()
	}
	headSize := get32(m.own, headMap)
	if headSize > tailOff || headSize > size {
		m.g.broken()
	}
	return headSize
}

func (m *collection) leaves(of uint32) (uint32, []uint32, []uint32) {
	low := uint64(m.g.low)
	if of&3 != 0 || uint64(of)+8 > low {
		m.g.broken()
	}
	each, raw := get32(m.own, of), get32(m.own, of+4)
	if raw&keptFam != 0 {
		m.g.broken()
	}
	count := raw &^ keptTagged
	if each < 4 || count > each/4 || uint64(of)+8+4*uint64(count) > low {
		m.g.broken()
	}
	flat := unsafe.Slice((*uint32)(unsafe.Pointer(&m.own[of])), 2+count)[2:]
	if raw&keptTagged == 0 {
		return each, flat, nil
	}
	pos := uint64(of) + 8 + 4*uint64(count)
	if pos+4 > low {
		m.g.broken()
	}
	tagCount := get32(m.own, uint32(pos))
	pos += 4
	if pos+16*uint64(tagCount) > low {
		m.g.broken()
	}
	return each, flat, unsafe.Slice((*uint32)(unsafe.Pointer(&m.own[pos])), 4*tagCount)
}

func (m *collection) tagged(in []byte, at, each uint32, d []uint32) (uint32, uint32) {
	tagOff := d[0] &^ keptWide
	wide := d[0]&keptWide != 0
	payOff, variants, table := d[1], d[2], d[3]
	tagSize := uint32(1)
	if wide {
		tagSize = 2
	}
	if uint64(tagOff)+uint64(tagSize) > uint64(each) || payOff > each || variants == 0 {
		m.g.broken()
	}
	if table&3 != 0 || uint64(table)+4*uint64(variants) > uint64(m.g.low) {
		m.g.broken()
	}
	var tag uint32
	if wide {
		tag = uint32(binary.LittleEndian.Uint16(in[at+tagOff:]))
	} else {
		tag = uint32(in[at+tagOff])
	}
	if tag >= variants {
		m.g.broken()
	}
	sub := get32(m.own, table+4*tag)
	if sub == 0 {
		return 0, 0
	}
	if sub&3 != 0 || uint64(sub)+8 > uint64(m.g.low) {
		m.g.broken()
	}
	if uint64(payOff)+uint64(get32(m.own, sub)) > uint64(each) {
		m.g.broken()
	}
	return sub, at + payOff
}

func (m *collection) points(in *[]byte, of, at, size uint32) {
	if tailOff, headMap, tailMap, ok := m.fam(of); ok {
		if headMap != 0 {
			headSize := m.famHeadSize(headMap, tailOff, size)
			m.points(in, headMap, at, headSize)
		}
		if tailMap != 0 && size > tailOff {
			m.points(in, tailMap, at+tailOff, size-tailOff)
		}
		return
	}
	each, leaves, tags := m.leaves(of)
	for ; size >= each; size -= each {
		for _, x := range leaves {
			off := x &^ 1
			if off >= each {
				m.g.broken()
			}
			if to := get32(*in, at+off); to-m.least <= m.top-m.least {
				m.point(in, at+off, x&1 != 0)
			}
		}
		for i := 0; i < len(tags); i += 4 {
			if sub, subAt := m.tagged(*in, at, each, tags[i:i+4]); sub != 0 {
				m.points(in, sub, subAt, get32(m.own, sub))
			}
		}
		at += each
	}
}

func (m *collection) point(in *[]byte, at uint32, anywhere bool) {
	to := get32(*in, at)
	if to < m.least+keptHead || to > m.top {
		return
	}
	if m.tells {
		put32(*in, at, m.now(to))
		return
	}
	thing := to - keptHead
	if !anywhere {
		if to&7 != 0 {
			m.g.broken()
		}
	} else {
		if m.went != nil {
			if n := m.framed(to); n >= 0 {
				put32(*in, at, to+m.went[n])
				return
			}
		}
		thing = m.thingOf(to)
	}
	if m.marks {
		m.mark(thing)
		return
	}
	dst := m.moved(thing) + to - thing
	put32(*in, at, dst)
}

func (m *collection) framed(to uint32) int {
	for n, s := range m.stacks {
		if to >= s.low && to <= s.high {
			return n
		}
	}
	return -1
}

// The thing that has an address in it, or ends there.
func (m *collection) thingOf(to uint32) uint32 {
	g, x := m.g, to-keptHead
	if x >= g.young {
		return m.newOf(x)
	}
	at := g.low
	if block := x >> keptBlock; block > at>>keptBlock {
		at = g.starts[block]
	}
	for {
		next := at + m.sizeAt(at)
		if next > x {
			return at
		}
		at = next
	}
}

// The new thing that has an address in it: the last of those that begin before
// or there, which is seen without looking at any of them, once its piece was
// gone over that far.
func (m *collection) newOf(x uint32) uint32 {
	g := m.g
	x -= g.young
	if piece := x >> keptPiece; piece >= uint32(len(m.seen)) || m.seen[piece] <= x {
		m.parse(piece, x)
	}
	x >>= 3
	word := x >> 6
	if set := g.begins[word] << (63 - x&63); set != 0 {
		return g.young + 8*(x-uint32(bits.LeadingZeros64(set)))
	}
	for ; word&(1<<(keptPage-9)-1) != 0; word-- {
		if set := g.begins[word-1]; set != 0 {
			return g.young + 8*(word<<6-1-uint32(bits.LeadingZeros64(set)))
		}
	}
	return g.inside[word>>(keptPage-9)]
}

// Goes over a piece of what is new as far as the thing that x is in, for
// newOf: begins has a bit for each 8 bytes of it, whether a thing begins
// there, and inside has, for each 1<<keptPage bytes that no thing begins
// with, the one that goes on there. seen is where the next thing of the piece
// begins: most pieces are not asked about at all, or not to their end.
func (m *collection) parse(piece, x uint32) {
	g := m.g
	if m.seen == nil {
		size := m.top - g.young
		if words := int(size>>9 + 1); words > len(g.begins) {
			g.begins = make([]uint64, words+words/4)
			g.inside = make([]uint32, len(g.begins)>>(keptPage-9)+1)
		} else {
			clear(g.begins[:words])
		}
		pieces := int(size>>keptPiece + 1)
		if pieces > len(g.seen) {
			g.seen = make([]uint32, pieces+pieces/4)
		}
		m.seen = g.seen[:pieces]
		clear(m.seen)
	}
	at := m.seen[piece]
	if at == 0 && piece > 0 {
		if g.firstsAt != g.young || piece >= uint32(len(g.firsts)) || g.firsts[piece] < g.young {
			g.broken()
		}
		at = g.firsts[piece] - g.young
	}
	from, last := piece<<(keptPiece-keptPage), (uint64(piece)+1)<<keptPiece
	for at <= x {
		end := at + m.sizeAt(g.young+at)
		g.begins[at>>9] |= 1 << (at >> 3 & 63)
		for page := max(at>>keptPage+1, from); uint64(page)<<keptPage < min(uint64(end), last); page++ {
			g.inside[page] = g.young + at
		}
		at = end
	}
	m.seen[piece] = at
}

func (m *collection) moved(at uint32) uint32 {
	of := get32(m.from, at)
	if of&1 != 0 {
		return of &^ 1
	}
	size, to := m.sizeAt(at), m.next
	copy(m.to[to-m.base:to-m.base+size], m.from[at:at+size])
	put32(m.from, at, to|1)
	if of == keptDynamic && m.oldTags != nil && m.newTags != nil {
		rawSize := get32(m.to, to-m.base+4)
		need := tagsNeeded(uint64(to-m.newTagsBase) + uint64(size))
		if uint64(need) > uint64(len(m.newTags)) {
			grow := max(uint64(need), uint64(len(m.newTags))*2)
			buf := make([]byte, grow)
			copy(buf, m.newTags)
			m.newTags = buf
		}
		copyTagBits(m.newTags, m.newTagsBase, to+keptHead, m.oldTags, 0, at+keptHead, rawSize, false)
	}
	if (to-1)>>keptBlock != (to+size-1)>>keptBlock {
		m.starts = covers(m.starts, to, to+size)
	}
	m.next += size
	if of != 0 {
		m.todo = append(m.todo, to)
	}
	return to
}

// ---- sliding compaction in place --------------------------------------------

func (m *collection) slide(room uint64) {
	g := m.g
	m.next, m.missed, m.marks = g.low, math.MaxUint32, true
	stacks := m.pieces(room)
	m.roots()
	for _, f := range m.frames {
		of := get32(m.own, f)
		m.points(&m.own, of, f, get32(m.own, of))
	}
	m.look()
	for m.missed != math.MaxUint32 {
		at := m.missed
		m.missed = math.MaxUint32
		for ; at < m.top; at += m.sizeAt(at) {
			if of := get32(m.from, at); of&1 != 0 && of != 1 {
				m.looks(at)
				m.look()
			}
		}
	}
	m.lay()
	m.marks, m.tells = false, true
	m.roots()
	for n, f := range m.frames {
		of := get32(m.own, f)
		size := get32(m.own, of)
		last := f + size
		if n+1 < len(m.frames) {
			last = m.frames[n+1]
		}
		m.points(&m.own, of, f, size)
		put32(m.own, f+4, m.now(last))
	}
	for n, s := range stacks {
		stacks[n] = KeptStack{m.now(s.low), m.now(s.high)}
	}
	g.stacks = stacks
	put32(m.own, g.at+heapStack, m.now(get32(m.own, g.at+heapStack)))
	put32(m.own, g.at+heapLimit, stacks[len(stacks)-1].low+keptSpare)
	m.down()
}

func (m *collection) pieces(room uint64) []KeptStack {
	var stacks []KeptStack
	for n, s := range m.stacks {
		if n == 0 || m.lasts[n] != s.high {
			put32(m.own, s.low-keptHead, 1)
			stacks = append(stacks, s)
		}
	}
	if s := &stacks[len(stacks)-1]; uint64(s.high-s.low) > room {
		low := s.high - uint32(room)
		put32(m.own, s.low-keptHead, 0)
		put32(m.own, s.low-4, low-keptHead-s.low)
		put32(m.own, low-keptHead, 1)
		put32(m.own, low-4, uint32(room))
		s.low = low
	}
	return stacks
}

func (m *collection) mark(at uint32) {
	of := get32(m.from, at)
	if of&1 != 0 {
		return
	}
	put32(m.from, at, of|1)
	if of == 0 {
		return
	}
	if len(m.todo) < keptTodo {
		m.todo = append(m.todo, at)
	} else {
		m.missed = min(m.missed, at)
	}
}

func (m *collection) looks(at uint32) {
	m.sizeAt(at)
	of := get32(m.from, at) &^ 1
	if of == keptDynamic {
		if m.oldTags != nil {
			m.scanDynamic(&m.from, 0, at+keptHead, get32(m.from, at+4), m.oldTags, 0)
		}
		return
	}
	m.points(&m.from, of, at+keptHead, get32(m.from, at+4))
}

func (m *collection) look() {
	for len(m.todo) > 0 {
		at := m.todo[len(m.todo)-1]
		m.todo = m.todo[:len(m.todo)-1]
		m.looks(at)
	}
}

func (m *collection) lay() {
	low := m.g.low
	m.lines = make([]keptLine, (m.top-low)>>9+1)
	for at := low; at < m.top; {
		end := at
		for end < m.top && get32(m.from, end)&1 == 0 {
			end += m.sizeAt(end)
		}
		if end > at {
			put32(m.from, at, 0)
			put32(m.from, at+4, end-at-keptHead)
			at = end
			continue
		}
		size := m.sizeAt(at)
		for x, end := (at-low)>>3, (at+size-low)>>3; x < end; {
			n := min(64-x&63, end-x)
			m.lines[x>>6].lives |= (uint64(1)<<n - 1) << (x & 63)
			x += n
		}
		m.starts = covers(m.starts, m.next, m.next+size)
		m.next += size
		at += size
	}
	before := low
	for n := range m.lines {
		m.lines[n].before = before
		before += 8 * uint32(bits.OnesCount64(m.lines[n].lives))
	}
}

func (m *collection) now(to uint32) uint32 {
	x := to - keptHead - m.g.low
	line := &m.lines[x>>9]
	return line.before + 8*uint32(bits.OnesCount64(line.lives&(1<<(x>>3&63)-1))) + x&7 + keptHead
}

func (m *collection) down() {
	next := m.g.low
	for at := next; at < m.top; {
		size := m.sizeAt(at)
		if of := get32(m.from, at); of&1 != 0 {
			put32(m.from, at, of-1)
			if of-1 == keptDynamic {
				if m.oldTags != nil {
					rawSize := get32(m.from, at+4)
					m.scanDynamic(&m.from, 0, at+keptHead, rawSize, m.oldTags, 0)
					copyTagBits(m.newTags, 0, next+keptHead, m.oldTags, 0, at+keptHead, rawSize, false)
				}
			} else if of != 1 {
				m.points(&m.from, of-1, at+keptHead, get32(m.from, at+4))
			}
			if next != at {
				copy(m.from[next:], m.from[at:at+size])
			}
			next += size
		}
		at += size
	}
}

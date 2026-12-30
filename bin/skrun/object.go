package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"sort"
	"strings"
)

// An object of the kernel's compiler (pizd0s/kernel, bin/aot/aot.sk): a module
// of WebAssembly as code of x86-64, and what a loader is told of the module.
// The file is, in order,
//
//	a header of 48 bytes: "PZO4", the version, where the text begins (a page
//	    or more in), the sizes of the text and of the constants, and where in
//	    the text the module's own functions are;
//	the slots of the GOT, the last of them ending where the text begins;
//	the text, to the end of its page, and the constants: a descriptor of 16
//	    bytes for each function, how far from itself its code is and what form
//	    it is of;
//	the module's data, each segment by its address and size, to one of no size;
//	four parts, each from a multiple of 8: tables for Go's runtime, of which
//	    this loader reads where each function is and its name (regions), the
//	    names those tables have, the names of the GOT's slots, each ended by
//	    a 0, and the note on the module;
//	a trailer of 84 bytes: where each part is and its size, where the data
//	    begins and ends, and "PZO4" again.
//
// The note is numbers of LEB128 and names by their sizes, as note() reads it.

const (
	objectMagic   = "PZO4"
	objectVersion = 2
	objectHeader  = 48
	objectTrailer = 84
	objectPage    = 4096
	slack         = 1024 // how far past its end the memory goes on, for the code
	descriptor    = 16

	symImport = "vm.import."
	symExport = "vm.export."
)

type segment struct {
	at    uint32
	bytes []byte
}

type global struct {
	at   uint32 // where in the instance
	bits uint64 // what it begins as
}

type element struct {
	at    uint32
	funcs []uint32
}

// A function's code in the text, what it is called, and where in the tables
// is how much of the stack it has at each place of its code.
type region struct {
	from, to uint32
	name     string
	stack    uint32
}

// Where the text is from, from a place in it on: a line of one of the files,
// and the site it came with, if it is of a function that the compiler put
// into the one it is in (inlined), or 0.
type lineAt struct {
	pc, file, line, site uint32
}

// A function put into another: its name, the file and line it was called
// at, and the site that call came with, or 0 for the function's own code.
type site struct {
	name       string
	file, line uint32
	by         uint32
}

// A function that runs, as it is told of: by its name, at a line of a file,
// if that is known.
type frame struct {
	name, file string
	line       uint32
}

type Object struct {
	image  []byte // the header's pages, the text and the constants
	head   int    // where the text begins in the image
	text   int    // its size
	rodata int    // where the constants begin in the image

	got  []string
	data []segment

	tables, names []byte // what regions reads
	functions_    []region
	files         []string // of what the module was made, if it says (cc -g)
	lines         []lineAt // in the order of the text
	sites         []site   // by their numbers, which are from 1

	instance  uint32 // the size of the instance's block
	memory    bool
	guarded   bool   // the code does not look whether an address is in it
	flat      bool   // and has it where its addresses say
	least     uint64 // the memory's pages
	most      uint64
	tail      uint64 // how far past its end the memory goes on
	tailEnd   uint32 // where the instance says where that ends
	table     bool
	tableAt   uint32
	tableSize uint64
	globals   []global
	exported  map[string]uint32 // the globals the module exports
	functions uint32            // where the descriptors begin in the constants
	count     uint32            // and how many there are
	elements  []element
	exports   map[string][2]uint32 // the text of each exported function's thunk
}

type malformed string

func (m malformed) Error() string { return "skrun: " + string(m) }

func wrong(format string, args ...any) {
	panic(malformed(fmt.Sprintf(format, args...)))
}

// A reader of the note.
type note struct {
	bytes []byte
	at    int
}

func (n *note) leb() uint64 {
	v, shift := uint64(0), 0

	for {
		if n.at >= len(n.bytes) || shift > 63 {
			wrong("malformed object: its note")
		}

		b := n.bytes[n.at]
		n.at++
		v |= uint64(b&127) << shift
		shift += 7

		if b < 128 {
			return v
		}
	}
}

func (n *note) u32() uint32 {
	v := n.leb()

	if v > 1<<32-1 {
		wrong("malformed object: its note")
	}

	return uint32(v)
}

func (n *note) name() string {
	size := n.leb()

	if size > uint64(len(n.bytes)-n.at) {
		wrong("malformed object: its note")
	}

	n.at += int(size)

	return string(n.bytes[n.at-int(size) : n.at])
}

func readObject(file []byte) (obj *Object, err error) {
	defer func() {
		if r := recover(); r != nil {
			m, ok := r.(malformed)

			if !ok {
				panic(r)
			}

			obj, err = nil, m
		}
	}()

	le := binary.LittleEndian

	if len(file) < objectPage+objectTrailer || string(file[:4]) != objectMagic || string(file[len(file)-4:]) != objectMagic {
		wrong("not an object of the kernel's compiler")
	}

	if v := le.Uint32(file[4:]); v != objectVersion {
		wrong("an object of version %d, not %d", v, objectVersion)
	}

	head, text, rodata := le.Uint64(file[8:]), le.Uint64(file[16:]), le.Uint64(file[24:])
	trailer := uint64(len(file) - objectTrailer)

	if head < objectHeader || head%objectPage != 0 || head >= 1<<31 || text >= 1<<31 || rodata >= 1<<31 {
		wrong("malformed object: its header")
	}

	constants := head + (max(text, 1)+objectPage-1)&^(objectPage-1)
	end := constants + rodata

	if end > trailer {
		wrong("malformed object: its header")
	}

	part := func(k int) []byte {
		at, size := le.Uint64(file[trailer+uint64(16*k):]), le.Uint64(file[trailer+uint64(16*k)+8:])

		if at < end || at > trailer || size > trailer-at {
			wrong("malformed object: its trailer")
		}

		return file[at : at+size]
	}

	obj = &Object{image: file[:end], head: int(head), text: int(text), rodata: int(constants), tables: part(0), names: part(1)}

	if names := part(2); len(names) > 0 {
		if names[len(names)-1] != 0 {
			wrong("malformed object: the names of its GOT")
		}

		obj.got = strings.Split(string(names[:len(names)-1]), "\x00")
	}

	if objectHeader+8*uint64(len(obj.got)) > head {
		wrong("malformed object: its GOT")
	}

	obj.note(part(3))

	if uint64(obj.functions)+descriptor*uint64(obj.count) > rodata {
		wrong("malformed object: its descriptors")
	}

	for _, e := range obj.elements {
		if uint64(e.at)+uint64(len(e.funcs)) > obj.tableSize {
			wrong("malformed object: its table")
		}

		for _, f := range e.funcs {
			if f >= obj.count {
				wrong("malformed object: its table")
			}
		}
	}

	for name, at := range obj.exports {
		if at[0] >= at[1] || uint64(at[1]) > text {
			wrong("malformed object: %s is not in its text", name)
		}
	}

	at, last := le.Uint64(file[trailer+64:]), le.Uint64(file[trailer+72:])

	if at < end || at > last || last > trailer {
		wrong("malformed object: its data")
	}

	for {
		if at+8 > last {
			wrong("malformed object: its data")
		}

		to, size := le.Uint32(file[at:]), uint64(le.Uint32(file[at+4:]))
		at += 8

		if size == 0 {
			break
		}

		if !obj.memory || uint64(to)+size > obj.least<<16 || at+size > last {
			wrong("malformed object: its data")
		}

		obj.data = append(obj.data, segment{to, file[at : at+size]})
		at += size
	}

	return obj, nil
}

// What the compiler says of the module (aot.sk's encodeMeta).
func (obj *Object) note(bytes []byte) {
	n := &note{bytes: bytes}

	obj.instance = n.u32()

	if n.leb() != 0 {
		obj.memory, obj.least, obj.most = true, n.leb(), n.leb()

		if obj.most > 65536 || obj.least > obj.most {
			wrong("a memory of %d..%d pages", obj.least, obj.most)
		}
	}

	switch n.leb() {
	case 0:
	case 1:
		obj.table, obj.tableAt, obj.tableSize = true, n.u32(), n.leb()

		if obj.tableSize > 1<<24 || uint64(obj.tableAt)+16 > uint64(obj.instance) {
			wrong("a table of %d elements", obj.tableSize)
		}
	default:
		wrong("more tables than one")
	}

	for range n.leb() {
		g := global{at: n.u32()}

		n.leb() // its type: all of them are 8 bytes of the instance
		n.leb() // whether it changes
		g.bits = n.leb()

		if uint64(g.at)+8 > uint64(obj.instance) {
			wrong("malformed object: its globals")
		}

		obj.globals = append(obj.globals, g)
	}

	if n.leb() != 0 {
		wrong("the module imports what is no function")
	}

	obj.exported = map[string]uint32{}

	for range n.leb() {
		kind, name, of := n.leb(), n.name(), n.u32()

		if kind == 3 {
			if of >= uint32(len(obj.globals)) {
				wrong("malformed object: its exports")
			}

			obj.exported[name] = of
		}
	}

	flags := n.leb()

	if flags&1 == 0 || flags&(2|4) != 0 || flags > 2047 {
		wrong("an object of a mode that is not run here: it is to be made as dev/aot.py makes one")
	}

	obj.guarded, obj.flat = flags&512 != 0, flags&1024 != 0

	obj.tail, obj.tailEnd = n.leb(), n.u32()

	if obj.tail != slack || obj.tailEnd&7 != 0 || uint64(obj.tailEnd)+8 > uint64(obj.instance) {
		wrong("malformed object: its memory's end")
	}

	if flags&8 != 0 {
		for range n.leb() {
			obj.files = append(obj.files, n.name())
		}

		pc := uint64(0)

		for range n.leb() {
			pc += n.leb()

			if pc > 1<<31 {
				wrong("malformed object: its lines")
			}

			obj.lines = append(obj.lines, lineAt{pc: uint32(pc), file: n.u32(), line: n.u32()})
		}
	}

	if flags&16 != 0 {
		obj.functions, obj.count = n.u32(), n.u32()
	}

	if flags&64 != 0 {
		for range n.leb() {
			e := element{at: n.u32()}

			for range n.leb() {
				e.funcs = append(e.funcs, n.u32())
			}

			obj.elements = append(obj.elements, e)
		}
	}

	obj.exports = map[string][2]uint32{}

	for range n.leb() {
		name := n.name()

		obj.exports[name] = [2]uint32{n.u32(), n.u32()}
	}

	// The site of each line, and the sites: what the module has of them, as
	// the compiler of Shiton wrote it (its part sk.inlined), after its size.
	if flags&256 != 0 {
		for k := range obj.lines {
			obj.lines[k].site = n.u32()
		}

		if size := n.leb(); size != uint64(len(n.bytes)-n.at) {
			wrong("malformed object: its note")
		}

		names := make([]string, n.leb())

		for k := range names {
			names[k] = n.name()
		}

		obj.sites = make([]site, 1, n.leb()+1)

		for range cap(obj.sites) - 1 {
			name, file, line, by := n.u32(), n.u32(), n.u32(), n.u32()

			if name >= uint32(len(names)) || file >= uint32(len(obj.files)) || by >= uint32(len(obj.sites)) {
				wrong("malformed object: its sites")
			}

			obj.sites = append(obj.sites, site{names[name], file, line, by})
		}

		for _, at := range obj.lines {
			if at.site >= uint32(len(obj.sites)) {
				wrong("malformed object: its sites")
			}
		}
	}

	if n.at != len(n.bytes) {
		wrong("malformed object: its note")
	}
}

// Where each function's code is, in the order of the text: the tables begin
// with 8 words, how many functions there are first and, the fifth, where
// their entries are, a function's place in the text and where its record is;
// the sixth word is where the records are, whose second word is where the
// function's name is among the names.
func (obj *Object) regions() []region {
	if obj.functions_ != nil {
		return obj.functions_
	}

	le, t := binary.LittleEndian, obj.tables

	if len(t) < 32 {
		wrong("malformed object: its tables")
	}

	count, entries, records := uint64(le.Uint32(t)), uint64(le.Uint32(t[16:])), uint64(le.Uint32(t[20:]))

	if entries+8*(count+1) > uint64(len(t)) {
		wrong("malformed object: its tables")
	}

	out := make([]region, count)

	for k := range out {
		e := t[entries+8*uint64(k):]
		record := records + uint64(le.Uint32(e[4:]))

		if record+20 > uint64(len(t)) {
			wrong("malformed object: its tables")
		}

		name := uint64(le.Uint32(t[record+4:]))

		if name >= uint64(len(obj.names)) {
			wrong("malformed object: its tables")
		}

		rest := obj.names[name:]

		out[k] = region{le.Uint32(e), le.Uint32(e[8:]), string(rest[:max(bytes.IndexByte(rest, 0), 0)]), le.Uint32(t[record+16:])}
	}

	obj.functions_ = out

	return out
}

// The function a place in the text is in.
func (obj *Object) region(pc uint32) (region, bool) {
	all := obj.regions()
	k := sort.Search(len(all), func(k int) bool { return all[k].to > pc })

	if k == len(all) || all[k].from > pc {
		return region{}, false
	}

	return all[k], true
}

// How much of the stack a function has at a place in its code, the address
// it returns to not counted. The tables have it as Go's runtime reads it:
// from the function's start and -1, how much more it is and for how much of
// the code, each a number of LEB128 and the first of them with its sign as
// the lowest bit, to a difference of 0 that is not the first.
func (obj *Object) depth(r region, pc uint32) (uint32, bool) {
	t := obj.tables

	if uint64(r.stack)+32 > uint64(len(t)) {
		return 0, false
	}

	t = t[32+r.stack:]
	value, to := int64(-1), uint64(r.from)

	for first := true; ; first = false {
		by, size := binary.Uvarint(t)

		if size <= 0 || by == 0 && !first {
			return 0, false
		}

		t = t[size:]
		value += int64(by>>1) ^ -int64(by&1)

		code, size := binary.Uvarint(t)

		if size <= 0 {
			return 0, false
		}

		t = t[size:]
		to += code

		if uint64(pc) < to {
			return uint32(value), value >= 0 && value < 1<<31
		}
	}
}

// How far a function's name is its number in the module, which the object
// has before the name the module gives it: f12:name. Nothing for what is no
// function of the module, which the object has code for too.
func (r region) number() int {
	k := strings.IndexByte(r.name, ':')

	if k < 2 || r.name[0] != 'f' || strings.Trim(r.name[1:k], "0123456789") != "" {
		return 0
	}

	return k + 1
}

func (r region) isFunction() bool {
	return r.number() != 0
}

// A function as it is told of in a word: its name, without its number, and
// where a place of its code is from, if the object says.
func (obj *Object) named(r region, pc uint32) string {
	name := r.name[r.number():]

	if file, line, _ := obj.from(r, pc); line != 0 {
		return fmt.Sprintf("%s (%s:%d)", name, file, line)
	}

	return name
}

func (f frame) String() string {
	if f.line != 0 {
		return fmt.Sprintf("%s (%s:%d)", f.name, f.file, f.line)
	}

	return f.name
}

// The functions that a place in the text is of, the innermost first: the
// function whose code it is, the last, and before it those that the compiler
// put into it there, each at the line it is at and the next at the line it
// called that one.
func (obj *Object) frames(r region, pc uint32, to []frame) []frame {
	file, line, at := obj.from(r, pc)

	for at != 0 {
		its := obj.sites[at]
		to = append(to, frame{its.name, file, line})
		file, line, at = obj.files[its.file], its.line, its.by
	}

	return append(to, frame{r.name[r.number():], file, line})
}

// Where a place in the text is from: the file and its line, and the site it
// came with, if the object says and it is of the function's own. What a
// function begins with, before the first of its lines, is of that one.
func (obj *Object) from(r region, pc uint32) (string, uint32, uint32) {
	k := sort.Search(len(obj.lines), func(k int) bool { return obj.lines[k].pc > pc })

	if k == 0 || obj.lines[k-1].pc < r.from {
		if k == len(obj.lines) || obj.lines[k].pc >= r.to {
			return "", 0, 0
		}

		k++
	}

	at := obj.lines[k-1]

	if at.file >= uint32(len(obj.files)) {
		return "", 0, 0
	}

	return obj.files[at.file], at.line, at.site
}

// A name as the compiler writes one in a symbol: what is no letter or digit
// is _ and its two hex digits.
func mangled(name string) string {
	var b strings.Builder

	for _, ch := range []byte(name) {
		if ch >= 'a' && ch <= 'z' || ch >= 'A' && ch <= 'Z' || ch >= '0' && ch <= '9' {
			b.WriteByte(ch)
		} else {
			fmt.Fprintf(&b, "_%02X", ch)
		}
	}

	return b.String()
}

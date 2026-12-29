package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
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

// A function's code in the text, and what it is called.
type region struct {
	from, to uint32
	name     string
}

type Object struct {
	image  []byte // the header's pages, the text and the constants
	head   int    // where the text begins in the image
	text   int    // its size
	rodata int    // where the constants begin in the image

	got  []string
	data []segment

	tables, names []byte // what regions reads

	instance  uint32 // the size of the instance's block
	memory    bool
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

	if flags&1 == 0 || flags&(2|4) != 0 {
		wrong("an object of a mode that is not run here: it is to be made with no option of the compiler's (dev/aot.py)")
	}

	obj.tail, obj.tailEnd = n.leb(), n.u32()

	if obj.tail != slack || obj.tailEnd&7 != 0 || uint64(obj.tailEnd)+8 > uint64(obj.instance) {
		wrong("malformed object: its memory's end")
	}

	if flags&8 != 0 {
		for range n.leb() {
			n.name()
		}

		for range n.leb() {
			n.leb()
			n.leb()
			n.leb()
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

		if record+8 > uint64(len(t)) {
			wrong("malformed object: its tables")
		}

		name := uint64(le.Uint32(t[record+4:]))

		if name >= uint64(len(obj.names)) {
			wrong("malformed object: its tables")
		}

		rest := obj.names[name:]

		out[k] = region{le.Uint32(e), le.Uint32(e[8:]), string(rest[:max(bytes.IndexByte(rest, 0), 0)])}
	}

	return out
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

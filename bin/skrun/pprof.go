package main

import (
	"compress/gzip"
	"encoding/binary"
	"io"
	"time"
)

// A profile as pprof reads one (go tool pprof FILE; the format is
// profile.proto of github.com/google/pprof): what the program did, counted by
// the functions that ran then, each with its file and line. It is written
// here by hand: a few messages of protocol buffers, zipped.
type Profile struct {
	kinds  [][2]string // what each sample counts, and in what
	period [2]string   // what a sample is taken by, and in what
	every  int64       // and by how many of that
	main   int         // which of the kinds is told when none is asked for

	strings   map[string]uint64
	table     []string
	functions map[[2]uint64]uint64
	places    map[string]uint64 // by the functions and their lines
	lines     [][][2]uint64
	files     []uint64 // of each function, after its name
	samples   map[string]int
	key       []byte
	stacks    [][]uint64
	values    [][]int64
	began     time.Time
}

func newProfile(kinds [][2]string, period [2]string, every int64, main int) *Profile {
	p := &Profile{kinds: kinds, period: period, every: every, main: main, began: time.Now()}

	p.strings, p.functions, p.places, p.samples = map[string]uint64{}, map[[2]uint64]uint64{}, map[string]uint64{}, map[string]int{}
	p.text("")

	return p
}

func (p *Profile) text(s string) uint64 {
	n, ok := p.strings[s]

	if !ok {
		n = uint64(len(p.table))
		p.strings[s] = n
		p.table = append(p.table, s)
	}

	return n
}

// A place in the program: a function by its name, in a file if that is known,
// and a line of it or 0; before it, the functions that were put into it there
// (inlined), the innermost first, each at its line.
func (p *Profile) Place(frames ...frame) uint64 {
	lines := make([][2]uint64, len(frames))
	key := make([]byte, 0, 16*len(frames))

	for k, f := range frames {
		of := [2]uint64{p.text(f.name), p.text(f.file)}
		function, ok := p.functions[of]

		if !ok {
			p.files = append(p.files, of[0], of[1])
			function = uint64(len(p.files) / 2)
			p.functions[of] = function
		}

		lines[k] = [2]uint64{function, uint64(f.line)}
		key = binary.LittleEndian.AppendUint64(binary.LittleEndian.AppendUint64(key, function), uint64(f.line))
	}

	place, ok := p.places[string(key)]

	if !ok {
		p.lines = append(p.lines, lines)
		place = uint64(len(p.lines))
		p.places[string(key)] = place
	}

	return place
}

// Counts so much, of each kind, to the functions that ran: their places, the
// last called first.
func (p *Profile) Add(stack []uint64, values ...int64) {
	key := p.key[:0]

	for _, place := range stack {
		key = append(key, byte(place), byte(place>>8), byte(place>>16), byte(place>>24))
	}

	p.key = key
	k, ok := p.samples[string(key)]

	if !ok {
		k = len(p.stacks)
		p.samples[string(key)] = k
		p.stacks = append(p.stacks, append([]uint64(nil), stack...))
		p.values = append(p.values, make([]int64, len(p.kinds)))
	}

	for i, value := range values {
		p.values[k][i] += value
	}
}

// A message of protocol buffers: fields by their numbers, each a number
// (varint) or bytes with their length before them.
type message []byte

func (m *message) varint(x uint64) {
	for ; x >= 128; x >>= 7 {
		*m = append(*m, byte(x)|128)
	}

	*m = append(*m, byte(x))
}

func (m *message) number(field int, x uint64) {
	if x != 0 {
		m.varint(uint64(field) << 3)
		m.varint(x)
	}
}

func (m *message) bytes(field int, of []byte) {
	m.varint(uint64(field)<<3 | 2)
	m.varint(uint64(len(of)))

	*m = append(*m, of...)
}

// Numbers one after another, as one field.
func (m *message) numbers(field int, all []uint64) {
	var packed message

	for _, x := range all {
		packed.varint(x)
	}

	m.bytes(field, packed)
}

func (m *message) kind(field int, p *Profile, kind [2]string) {
	var of message

	of.number(1, p.text(kind[0]))
	of.number(2, p.text(kind[1]))
	m.bytes(field, of)
}

func (p *Profile) Write(to io.Writer) error {
	var all message

	for _, kind := range p.kinds {
		all.kind(1, p, kind)
	}

	for k, stack := range p.stacks {
		var sample message

		values := make([]uint64, len(p.kinds))

		for i, value := range p.values[k] {
			values[i] = uint64(value)
		}

		sample.numbers(1, stack)
		sample.numbers(2, values)
		all.bytes(2, sample)
	}

	for k, lines := range p.lines {
		var place message

		place.number(1, uint64(k+1))

		for _, at := range lines {
			var line message

			line.number(1, at[0])
			line.number(2, at[1])
			place.bytes(4, line)
		}

		all.bytes(4, place)
	}

	for k := 0; k < len(p.files); k += 2 {
		var function message

		// With no other name for the system, the name is as it is here: pprof
		// takes away of one what is in brackets, as if it were of C++.
		function.number(1, uint64(k/2+1))
		function.number(2, p.files[k])
		function.number(4, p.files[k+1])
		all.bytes(5, function)
	}

	all.kind(11, p, p.period)
	all.number(12, uint64(p.every))
	all.number(9, uint64(p.began.UnixNano()))
	all.number(10, uint64(time.Since(p.began)))
	all.number(14, p.text(p.kinds[p.main][0]))

	// The strings are the last: the kinds above are among them.
	for _, s := range p.table {
		all.bytes(6, []byte(s))
	}

	zipped := gzip.NewWriter(to)

	if _, err := zipped.Write(all); err != nil {
		return err
	}

	return zipped.Close()
}

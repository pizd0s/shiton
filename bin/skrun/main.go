package main

import (
	"bytes"
	"fmt"
	"os"
	"strconv"
	"strings"
)

// skrun runs a program of Shiton with the host it needs, WASI preview1 and
// shiton_gc: a module of WebAssembly by wazero (wazero.go), or the code the
// kernel's compiler made of one, by itself (native.go).

func usage() {
	fmt.Fprintln(os.Stderr, "usage: skrun [-interpreter] [-chaos] [-chaos-inplace] [-memory SIZE] [-gc-stats] [-perf] [-perf-lines] [-cpu-profile FILE] [-alloc-profile FILE] module.wasm|module.aot [args...]")
	os.Exit(2)
}

// What is asked of the code of an object, and not of a module: that perf is
// told its functions (-perf), each line by itself (-perf-lines), and that
// where it spends its time and where it makes what it makes are written, as
// pprof reads them (-cpu-profile, -alloc-profile).
type nativeOptions struct {
	perf, perfLines bool
	cpu, allocs     string
}

func parseSize(s string) (uint64, bool) {
	if s == "" {
		return 0, false
	}
	mult := uint64(1)
	switch s[len(s)-1] {
	case 'K', 'k':
		mult, s = 1<<10, s[:len(s)-1]
	case 'M', 'm':
		mult, s = 1<<20, s[:len(s)-1]
	case 'G', 'g':
		mult, s = 1<<30, s[:len(s)-1]
	}
	n, err := strconv.ParseUint(s, 10, 64)
	if err != nil || n == 0 {
		return 0, false
	}
	return n * mult, true
}

func run(args []string) (code int) {
	defer func() {
		if r := recover(); r != nil {
			if gf, ok := r.(*gcFatal); ok {
				fmt.Fprintln(os.Stderr, gf.msg)
				code = 134
				return
			}
			panic(r)
		}
	}()

	interpreter, chaos, chaosInPlace, stats := false, false, false, false
	var memLimit uint64
	var native nativeOptions

	for len(args) > 0 && strings.HasPrefix(args[0], "-") {
		switch args[0] {
		case "-interpreter":
			interpreter = true
		case "-chaos":
			chaos = true
		case "-chaos-inplace":
			chaos = true
			chaosInPlace = true
		case "-perf":
			native.perf = true
		case "-perf-lines":
			native.perf, native.perfLines = true, true
		case "-cpu-profile", "-alloc-profile":
			if len(args) < 2 {
				usage()
			}
			if args[0] == "-cpu-profile" {
				native.cpu = args[1]
			} else {
				native.allocs = args[1]
			}
			args = args[1:]
		case "-gc-stats":
			stats = true
		case "-memory":
			if len(args) < 2 {
				usage()
			}
			v, ok := parseSize(args[1])
			if !ok {
				usage()
			}
			memLimit = v
			args = args[1:]
		case "--":
			args = args[1:]
			goto doneFlags
		default:
			usage()
		}

		args = args[1:]
	}
doneFlags:

	if len(args) == 0 {
		usage()
	}

	program, err := os.ReadFile(args[0])
	if err != nil {
		fmt.Fprintf(os.Stderr, "skrun: %v\n", err)
		return 1
	}

	gc := &GC{chaos: chaos, chaosInPlace: chaosInPlace, memLimit: memLimit}

	if stats {
		gc.stats = &gcStats{}

		defer gc.report(os.Stderr)
	}

	if bytes.HasPrefix(program, []byte(objectMagic)) {
		if interpreter {
			usage()
		}
		return runNative(program, args, gc, native)
	}

	if native != (nativeOptions{}) {
		usage()
	}

	return runWazero(program, args, gc, interpreter)
}

// What the program has of the environment: all of it, and where it is run.
func environment() []string {
	cwd, err := os.Getwd()
	if err != nil {
		cwd = "/"
	}

	env := []string{"PWD=" + cwd}

	for _, entry := range os.Environ() {
		if !strings.HasPrefix(entry, "PWD=") {
			env = append(env, entry)
		}
	}

	return env
}

func main() {
	os.Exit(run(os.Args[1:]))
}

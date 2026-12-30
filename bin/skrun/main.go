package main

import (
	"context"
	"crypto/rand"
	"errors"
	"fmt"
	"os"
	"strconv"
	"strings"

	"github.com/tetratelabs/wazero"
	"github.com/tetratelabs/wazero/api"
	"github.com/tetratelabs/wazero/experimental"
	"github.com/tetratelabs/wazero/imports/wasi_snapshot_preview1"
	"github.com/tetratelabs/wazero/sys"
)

func usage() {
	fmt.Fprintln(os.Stderr, "usage: skrun [-interpreter] [-chaos] [-chaos-inplace] [-memory SIZE] module.wasm [args...]")
	os.Exit(2)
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

	interpreter, chaos, chaosInPlace := false, false, false
	var memLimit uint64

	for len(args) > 0 && strings.HasPrefix(args[0], "-") {
		switch args[0] {
		case "-interpreter":
			interpreter = true
		case "-chaos":
			chaos = true
		case "-chaos-inplace":
			chaos = true
			chaosInPlace = true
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

	wasmPath := args[0]
	wasmBytes, err := os.ReadFile(wasmPath)
	if err != nil {
		fmt.Fprintf(os.Stderr, "skrun: %v\n", err)
		return 1
	}

	ctx := context.Background()
	features := api.CoreFeaturesV2 | experimental.CoreFeaturesTailCall
	var cfg wazero.RuntimeConfig
	if interpreter {
		cfg = wazero.NewRuntimeConfigInterpreter()
	} else {
		cfg = wazero.NewRuntimeConfigCompiler()
	}
	cfg = cfg.WithCoreFeatures(features)

	rt := wazero.NewRuntimeWithConfig(ctx, cfg)
	defer rt.Close(ctx)

	if _, err := wasi_snapshot_preview1.Instantiate(ctx, rt); err != nil {
		fmt.Fprintf(os.Stderr, "skrun: wasi: %v\n", err)
		return 1
	}

	gc := &GC{chaos: chaos, chaosInPlace: chaosInPlace, memLimit: memLimit}
	if err := gc.register(ctx, rt); err != nil {
		fmt.Fprintf(os.Stderr, "skrun: shiton_gc: %v\n", err)
		return 1
	}

	compiled, err := rt.CompileModule(ctx, wasmBytes)
	if err != nil {
		fmt.Fprintf(os.Stderr, "skrun: compile: %v\n", err)
		return 1
	}

	cwd, err := os.Getwd()
	if err != nil {
		cwd = "/"
	}

	modCfg := wazero.NewModuleConfig().
		WithArgs(args...).
		WithStdin(os.Stdin).
		WithStdout(os.Stdout).
		WithStderr(os.Stderr).
		WithFSConfig(wazero.NewFSConfig().WithDirMount("/", "/")).
		WithSysNanotime().
		WithSysWalltime().
		WithSysNanosleep().
		WithRandSource(rand.Reader).
		WithEnv("PWD", cwd)

	for _, entry := range os.Environ() {
		name, value, _ := strings.Cut(entry, "=")
		if name != "PWD" {
			modCfg = modCfg.WithEnv(name, value)
		}
	}

	_, err = rt.InstantiateModule(ctx, compiled, modCfg)
	if err != nil {
		var exitErr *sys.ExitError
		if errors.As(err, &exitErr) {
			return int(exitErr.ExitCode())
		}
		var gcErr *gcFatal
		if errors.As(err, &gcErr) {
			fmt.Fprintln(os.Stderr, gcErr.msg)
			return 134
		}
		fmt.Fprintf(os.Stderr, "skrun: %v\n", err)
		return 1
	}

	return 0
}

func main() {
	os.Exit(run(os.Args[1:]))
}

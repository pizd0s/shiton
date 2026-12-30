package main

import (
	"context"
	"crypto/rand"
	"errors"
	"fmt"
	"os"
	"strings"

	"github.com/tetratelabs/wazero"
	"github.com/tetratelabs/wazero/api"
	"github.com/tetratelabs/wazero/experimental"
	"github.com/tetratelabs/wazero/imports/wasi_snapshot_preview1"
	"github.com/tetratelabs/wazero/sys"
)

// A module of WebAssembly as wazero runs it: its compiler's code, or its
// interpreter's.

type wazeroGuest struct {
	mod api.Module
}

func (w wazeroGuest) Memory() []byte {
	m := w.mod.Memory()
	b, ok := m.Read(0, m.Size())
	if !ok {
		panic(&gcFatal{msg: "gc: the heap is broken"})
	}
	return b
}

func (w wazeroGuest) Marks() []byte {
	return w.Memory()[:keptMarks]
}

func (w wazeroGuest) Grow(pages uint32) bool {
	_, ok := w.mod.Memory().Grow(pages)
	return ok
}

func (w wazeroGuest) HeapBase() (uint32, bool) {
	hb := w.mod.ExportedGlobal("__heap_base")
	if hb == nil {
		return 0, false
	}
	return uint32(hb.Get()), true
}

func registerGC(ctx context.Context, rt wazero.Runtime, g *GC) error {
	i32 := api.ValueTypeI32
	of := func(f func(stack []uint64)) api.GoModuleFunc {
		return func(_ context.Context, mod api.Module, stack []uint64) {
			g.guest = wazeroGuest{mod}
			f(stack)
		}
	}
	_, err := rt.NewHostModuleBuilder("shiton_gc").
		NewFunctionBuilder().
		WithGoModuleFunction(of(func(s []uint64) { s[0] = uint64(g.gcNew(uint32(s[0]), uint32(s[1]))) }), []api.ValueType{i32, i32}, []api.ValueType{i32}).
		Export("gc_new").
		NewFunctionBuilder().
		WithGoModuleFunction(of(func(s []uint64) { g.gcRoom(uint32(s[0]), uint32(s[1])) }), []api.ValueType{i32, i32}, nil).
		Export("gc_room").
		NewFunctionBuilder().
		WithGoModuleFunction(of(func(s []uint64) { g.gcCollect(uint32(s[0]) != 0) }), []api.ValueType{i32}, nil).
		Export("gc_collect").
		NewFunctionBuilder().
		WithGoModuleFunction(of(func(s []uint64) { g.gcManual(uint32(s[0]) != 0) }), []api.ValueType{i32}, nil).
		Export("gc_manual").
		NewFunctionBuilder().
		WithGoModuleFunction(of(func(s []uint64) { g.gcTags(uint32(s[0])) }), []api.ValueType{i32}, nil).
		Export("gc_tags").
		Instantiate(ctx)
	return err
}

func runWazero(wasmBytes []byte, args []string, gc *GC, interpreter bool) int {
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

	if err := registerGC(ctx, rt, gc); err != nil {
		fmt.Fprintf(os.Stderr, "skrun: shiton_gc: %v\n", err)
		return 1
	}

	compiled, err := rt.CompileModule(ctx, wasmBytes)
	if err != nil {
		fmt.Fprintf(os.Stderr, "skrun: compile: %v\n", err)
		return 1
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
		WithRandSource(rand.Reader)

	for _, entry := range environment() {
		name, value, _ := strings.Cut(entry, "=")
		modCfg = modCfg.WithEnv(name, value)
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

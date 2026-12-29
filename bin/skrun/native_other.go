//go:build !(linux && amd64)

package main

import (
	"fmt"
	"os"
)

// The code of an object is of x86-64 and its loader of Linux.
func runNative(_ []byte, _ []string, _ *GC, _ nativeOptions) int {
	fmt.Fprintln(os.Stderr, "skrun: an object of the kernel's compiler runs on linux/amd64 only")

	return 1
}

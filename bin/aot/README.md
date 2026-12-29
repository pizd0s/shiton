# aot

`aot.sk` is the kernel's ahead-of-time compiler of WebAssembly to x86-64:
`bin/aot/aot.sk` of [pizd0s/kernel](https://github.com/pizd0s/kernel), one
program of Shiton. It is kept here for now, to be changed together with what
runs its objects (`bin/skrun`), and is to go back to the kernel.

It was taken as it is at the kernel's commit
`cd89b44a432221061286146e2ecdaf07f9ac17b6` (sha256 of the file
`6cf3ec630e0a7e3e3df7985faa0713108b798827dca5c686c83abd596adf43dd`).

## What is changed here

- The column of a line (`.debug_line`) is kept with the line, through the
  three passes, and a part of the module named `sk.inlined` is read as it is.
  When a module has both, the note of its object has them after all else,
  under the flag 256: the column of each of the note's lines, in their order,
  then the size of the part and the part. The compiler of Shiton says with
  them which function, put into another, a line is of (`cc -g`, `linesTo` and
  `sitesTo` of `bin/shiton/wasm.sk`), and `skrun` reads them
  (`bin/skrun/object.go`). The object of a module with no such part is as it
  was, byte for byte.
- `--guarded` makes an object whose code does not look whether an address is in
  the memory. Whoever runs it is to have closed all that is past the memory's
  end, to 8 GB from its beginning (an address of 32 bits and what is added to
  it, of as many), and to end the program when the processor says that it went
  there. `R13`, where the end of the memory was, and `RBP`, which was left to
  Go's frames, are then as `RBX` to the code, but in a module with exceptions
  or `setjmp`. The note of such an object has the flag 512 and nothing more.
  `dev/aot.py` makes objects so, as `skrun` does all of that
  (`bin/skrun/native_linux_amd64.go`); the kernel's vm does not. With no such
  option the object is as it was, byte for byte.

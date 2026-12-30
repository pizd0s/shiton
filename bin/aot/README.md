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
- With `--guarded`, the code of a module that takes something of `shiton_gc`
  is flat as well: an address of its memory is the machine's own. A load or a
  store needs no register for where the memory begins, and its address may be
  a sum that the instruction adds up itself, as numbers of 32 bits: of two
  values, one of them 2, 4 or 8 times, and of numbers. The first 64 KB of such
  a memory are the collector's marks and nothing else (data there is refused),
  and Linux gives these addresses to nobody. Code that is known to go to a
  mark, by a number or by the ranges of values, goes to it by `R15` as before:
  the marks are after the instance. Whatever else goes to the first 64 KB ends
  the program, where its module would read or write a mark: by null, or to copy
  or fill there. So does what goes before the first byte. No read is put before
  a loop then (`versionMemoryLoops`): it may be at null, where the loop would
  not come to it. Whoever runs such an object is to have its memory at address
  0, and so to be elsewhere itself (`skrun` is linked past the first 8 GB,
  `build.py`), with the marks after the instance and as much closed after them
  as after the memory. The note has the flag 1024 then. Of the compiler
  compiling itself this takes 2% to 3% of the cycles off.
- Where a branch is by whether a value is 0, and one of its two ways soon
  reads or writes the memory at that value, the value is where something is,
  and that is seldom nowhere: the other way is written after the rest of the
  function, as the ways that only call or trap are (`reads`,
  `tryRareBranch`). The code that is mostly run then has no jump there. Where
  that way cannot be moved, the two are in the order they were in. Of the
  compiler compiling itself this takes 1% to 2% of the cycles off; its object
  is 0.7% larger.

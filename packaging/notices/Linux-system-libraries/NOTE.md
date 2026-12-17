# Linux system libraries (DEB Depends — NOT bundled)

The DEB declares its runtime libraries as package dependencies; apt installs
them from the target distribution. They are **not** redistributed inside this
package, so no license texts are shipped for them here. Each library retains
its own license (examples: glibc — LGPL-2.1+; XCB libraries — MIT-style X11
licenses; Wayland libraries — MIT; Mesa EGL/GL loader — MIT-style; libdrm —
MIT-style).

The exact dependency list and its provenance (ELF NEEDED scan → package
mapping) is documented in the header of `packaging/linux/build_deb.sh` and in
`DEPENDENCY_LICENSE_REPORT.md`.
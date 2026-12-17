# Development / build-only tools — NOT redistributed

Used to build and test the application but **not shipped** inside the
installer or the DEB:

| Tool | Version | License |
|---|---|---|
| pytest | 9.2.0 | MIT |
| pyinstaller-hooks-contrib | 2026.11 | mixed (see its LICENSE — per-hook-file terms) |
| altgraph | 0.17.5 | MIT-style |
| setuptools / pip / packaging / tomli | (build env) | MIT / BSD-style / PSF-style |

# PyInstaller (build tool whose BOOTLOADER is embedded)

PyInstaller 6.22.3 is licensed GPLv2-or-later, **but** its COPYING.txt
(included verbatim in `../PyInstaller/`) contains the **Bootloader
Exception**:

> "In addition to the permissions in the GNU General Public License, the
> authors give you unlimited permission to link or embed compiled bootloader
> and related files into combinations with other programs, and to distribute
> those combinations without any restriction coming from the use of those
> files."

The frozen executables embed only the bootloader and related loader files
(plus run-time hooks, which are Apache-2.0). Therefore the application's
own MIT license is **not** affected by PyInstaller's GPL terms, and no GPL
source-code obligations arise for the application code.
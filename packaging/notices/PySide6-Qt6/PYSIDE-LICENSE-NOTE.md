# PySide6 / Qt 6 — license notice

Components bundled by the application (in `_internal/`):
PySide6 6.12.1, PySide6_Essentials 6.12.1, Shiboken6 6.12.1 (Qt 6 runtime
libraries + plugins).

- Wheel metadata `License-Expression`:
  `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`
- Compliance path used: **LGPL-3.0-only** (full text: `LICENSE.LGPL-3.0.txt`
  in this directory).

Redistribution obligations and how this package meets them:

1. License text shipped with the application (installer: `licenses\`;
   DEB: `/usr/share/doc/camera-calibration/licenses/`).
2. Qt libraries ship as **separate dynamically linked files**
   (`_internal/PySide6/Qt/lib/libQt6*.so*`, `Qt6*.dll`, plugin `.so`/`.dll`),
   so a user can replace or relink them (LGPL-3.0 §§4-5 accommodation for
   dynamic linking). No static linking of Qt is performed.
3. No further restrictions are imposed on the Qt components beyond the
   LGPL-3.0 terms.

Sources (same license terms):

- Qt 6.12.1: https://download.qt.io / https://www.qt.io (Qt Company)
- PySide6 (Qt for Python): https://code.qt.io/pyside/pyside-setup
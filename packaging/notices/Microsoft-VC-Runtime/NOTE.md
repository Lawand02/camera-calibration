# Microsoft Visual C++ runtime (Windows bundle only)

Files (when present in `_internal/`): `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`
(and any other Microsoft redistributables pulled in by the PySide6/OpenCV
wheels, e.g. UCRT API sets resolved against the OS).

These Microsoft redistributable files may be redistributed unmodified with
the application under the Microsoft Visual Studio / Windows SDK
redistributable license terms. No license text is bundled with them;
reference:

https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files
# Test-machine environment record

**Captured:** 14 December 2026 during the final workspace review.  
**Scope:** current Windows host profile; it is not stamped into the archived per-run manifests.

| Item | Observed value | How it was read |
|---|---|---|
| Operating system | Windows 10 x64, version `10.0.19045`, build `19045` | Python `platform.win32_ver()` and `platform.platform()` |
| CPU | Intel Core i5-7300HQ CPU @ 2.50 GHz | Windows processor registry value `HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0\ProcessorNameString` |
| Logical processors | 4 | Python `os.cpu_count()` |
| OS-visible physical memory | 17,059,426,304 bytes (15.89 GiB) | Windows `GlobalMemoryStatusEx`, `MEMORYSTATUSEX.ullTotalPhys` |
| Python | CPython 3.12.10, 64-bit, MSC v.1943 | `sys.version` and `sys.maxsize` |
| SQLite runtime | 3.49.1 | `sqlite3.sqlite_version` |
| NumPy | 2.5.5 | `numpy.__version__` |
| Matplotlib | 3.11.2 | `matplotlib.__version__` |

The Windows Management Instrumentation queries were denied in this environment, so the CPU and memory values were obtained through the registry and documented Windows API instead. The 15.89 GiB value is the memory visible to Windows, not a claim about the memory module's marketed capacity.

The archived experiment manifests do not contain per-run host metadata. Group members must confirm that this was the machine and runtime used for the cited runs and correct the report if the stored results came from a different host or software version. The Windows build is recorded, but its update revision and the full kernel patch level were not available in this review.

### Rechecked for the 15 December Windows campaign

The registry processor name, OS build, Python and SQLite versions matched this record. The campaign recorded Windows loopback process metrics and read-only TCP state. It did not alter the kernel or shared host settings.

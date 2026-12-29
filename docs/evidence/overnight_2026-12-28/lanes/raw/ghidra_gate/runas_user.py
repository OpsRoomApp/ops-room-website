import ctypes, sys, time
from ctypes import wintypes
adv = ctypes.WinDLL("advapi32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
                ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD), ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
                ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]
class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE), ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]
def run(user, pw, cmdline, cwd=None, wait=True):
    si = STARTUPINFOW(); si.cb = ctypes.sizeof(si)
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer(cmdline)
    ok = adv.CreateProcessWithLogonW(user, None, pw, 0x00000001, None, cmd, 0x08000000, None, cwd, ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        raise OSError(ctypes.get_last_error(), "CreateProcessWithLogonW failed")
    if wait:
        k32.WaitForSingleObject(pi.hProcess, 0xFFFFFFFF)
        code = wintypes.DWORD()
        k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
        return pi.dwProcessId, code.value
    return pi.dwProcessId, None
if __name__ == "__main__":
    pw = open(r"C:\Users\Public\opsqa_pw.txt").read().strip()
    wait = "--no-wait" not in sys.argv
    args = [a for a in sys.argv[1:] if a != "--no-wait"]
    cwd = r"C:\Users\opsqa" if __import__("os").path.isdir(r"C:\Users\opsqa") else r"C:\Users\Public"
    pid, code = run("opsqa", pw, " ".join(args) if len(args) > 1 else args[0], cwd=cwd, wait=wait)
    print("PID", pid, "EXIT", code)

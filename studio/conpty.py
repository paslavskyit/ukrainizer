"""A program in a Windows pseudo console (ConPTY): what ЇҐЄ Studio's built-in terminal runs Claude Code in.
Standard library only (ctypes). Windows 10 1809+.

    t = Pty(['cmd.exe', '/c', 'echo hi'], cwd='C:/', cols=120, rows=30)
    t.write('text typed by the user'); t.resize(100, 40); t.read_from(0) -> (offset, bytes); t.stop()

Output is kept in a ring buffer, so a page that reconnects (or a second window) replays what it missed.
"""
import ctypes, subprocess, threading, time
from ctypes import wintypes as W

K32 = ctypes.WinDLL('kernel32', use_last_error=True)
EXTENDED_STARTUPINFO_PRESENT, CREATE_UNICODE_ENVIRONMENT, STARTF_USESTDHANDLES = 0x80000, 0x400, 0x100
PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x20016
KEEP = 1 << 20  # bytes of output kept for replay


class COORD(ctypes.Structure): _fields_ = [('X', W.SHORT), ('Y', W.SHORT)]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [('cb', W.DWORD), ('lpReserved', W.LPWSTR), ('lpDesktop', W.LPWSTR), ('lpTitle', W.LPWSTR),
                ('dwX', W.DWORD), ('dwY', W.DWORD), ('dwXSize', W.DWORD), ('dwYSize', W.DWORD),
                ('dwXCountChars', W.DWORD), ('dwYCountChars', W.DWORD), ('dwFillAttribute', W.DWORD),
                ('dwFlags', W.DWORD), ('wShowWindow', W.WORD), ('cbReserved2', W.WORD), ('lpReserved2', ctypes.c_void_p),
                ('hStdInput', W.HANDLE), ('hStdOutput', W.HANDLE), ('hStdError', W.HANDLE), ('lpAttributeList', ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [('hProcess', W.HANDLE), ('hThread', W.HANDLE), ('dwProcessId', W.DWORD), ('dwThreadId', W.DWORD)]


K32.CreatePseudoConsole.argtypes = [COORD, W.HANDLE, W.HANDLE, W.DWORD, ctypes.POINTER(ctypes.c_void_p)]
K32.CreatePseudoConsole.restype = ctypes.c_long
K32.ResizePseudoConsole.argtypes = [ctypes.c_void_p, COORD]
K32.ClosePseudoConsole.argtypes = [ctypes.c_void_p]
K32.CreatePipe.argtypes = [ctypes.POINTER(W.HANDLE), ctypes.POINTER(W.HANDLE), ctypes.c_void_p, W.DWORD]
K32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.POINTER(ctypes.c_size_t)]
K32.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, W.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t,
                                          ctypes.c_void_p, ctypes.c_void_p]
K32.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, W.BOOL, W.DWORD, ctypes.c_void_p,
                               W.LPCWSTR, ctypes.POINTER(STARTUPINFOEXW), ctypes.POINTER(PROCESS_INFORMATION)]
K32.ReadFile.argtypes = [W.HANDLE, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD), ctypes.c_void_p]
K32.WriteFile.argtypes = [W.HANDLE, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD), ctypes.c_void_p]
K32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
K32.TerminateProcess.argtypes = [W.HANDLE, W.UINT]
K32.CloseHandle.argtypes = [W.HANDLE]


def _check(ok, what):
    if not ok: raise OSError(f'{what}: {ctypes.FormatError(ctypes.get_last_error())}')


class Pty:
    kind = 'term'

    def __init__(self, argv, cwd, cols=120, rows=30, env=None):
        self.out = bytearray(); self.start = 0  # self.start = offset of self.out[0] in the whole output
        self.cond = threading.Condition(); self.alive = True; self._closed = False; self.ended = None; self.started = time.time()
        in_r, in_w, out_r, out_w = W.HANDLE(), W.HANDLE(), W.HANDLE(), W.HANDLE()
        _check(K32.CreatePipe(ctypes.byref(in_r), ctypes.byref(in_w), None, 0), 'CreatePipe')
        _check(K32.CreatePipe(ctypes.byref(out_r), ctypes.byref(out_w), None, 0), 'CreatePipe')
        self.hpc = ctypes.c_void_p()
        hr = K32.CreatePseudoConsole(COORD(cols, rows), in_r, out_w, 0, ctypes.byref(self.hpc))
        if hr: raise OSError(f'CreatePseudoConsole: 0x{hr & 0xffffffff:08x}')
        K32.CloseHandle(in_r); K32.CloseHandle(out_w)  # the console owns its ends now
        self.w, self.r = in_w, out_r
        size = ctypes.c_size_t()
        K32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        attrs = ctypes.create_string_buffer(size.value)
        _check(K32.InitializeProcThreadAttributeList(attrs, 1, 0, ctypes.byref(size)), 'InitializeProcThreadAttributeList')
        _check(K32.UpdateProcThreadAttribute(attrs, 0, PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE, self.hpc,
                                             ctypes.sizeof(ctypes.c_void_p), None, None), 'UpdateProcThreadAttribute')
        si = STARTUPINFOEXW(); si.cb = ctypes.sizeof(si); si.lpAttributeList = ctypes.cast(attrs, ctypes.c_void_p)
        si.dwFlags = STARTF_USESTDHANDLES  # empty std handles: never inherit Studio's own (pythonw has none)
        block = None
        if env is not None:
            block = ctypes.create_unicode_buffer(''.join(f'{k}={v}\0' for k, v in env.items()) + '\0')
        pi = PROCESS_INFORMATION()
        cmd = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        _check(K32.CreateProcessW(None, cmd, None, None, False, EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT,
                                  block, cwd, ctypes.byref(si), ctypes.byref(pi)), 'CreateProcess')
        K32.CloseHandle(pi.hThread); self.proc = pi.hProcess; self._attrs = attrs
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._waiter, daemon=True).start()

    def _reader(self):
        buf = ctypes.create_string_buffer(65536); n = W.DWORD()
        while K32.ReadFile(self.r, buf, len(buf), ctypes.byref(n), None) and n.value:
            with self.cond:
                self.out += buf.raw[:n.value]
                if len(self.out) > KEEP:
                    cut = len(self.out) - KEEP; del self.out[:cut]; self.start += cut
                self.cond.notify_all()
        K32.CloseHandle(self.r)
        with self.cond: self.alive = False; self.ended = time.time(); self.cond.notify_all()

    def _waiter(self):
        K32.WaitForSingleObject(self.proc, 0xFFFFFFFF)
        self._close()  # the reader then reaches the end of the output

    def _close(self):
        with self.cond:
            if self._closed: return
            self._closed = True
        K32.ClosePseudoConsole(self.hpc); K32.CloseHandle(self.w)

    def read_from(self, pos, timeout=10):
        """-> (new_pos, bytes after pos); waits up to timeout for something new. Empty bytes + not alive = finished."""
        with self.cond:
            if pos >= self.start + len(self.out) and self.alive: self.cond.wait(timeout)
            pos = max(pos, self.start)
            return self.start + len(self.out), bytes(self.out[pos - self.start:])

    def write(self, text):
        data = text.encode('utf-8'); n = W.DWORD()
        if self.alive and not self._closed: K32.WriteFile(self.w, data, len(data), ctypes.byref(n), None)

    def resize(self, cols, rows):
        if not self._closed: K32.ResizePseudoConsole(self.hpc, COORD(max(20, int(cols)), max(5, int(rows))))

    def __del__(self):  # nobody uses this terminal any more
        if getattr(self, 'proc', None): K32.CloseHandle(self.proc)

    def stop(self):
        """Close the console: every program in it gets the close signal, like closing a terminal tab."""
        self._close()
        if K32.WaitForSingleObject(self.proc, 3000): K32.TerminateProcess(self.proc, 1)

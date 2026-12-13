"""Graphics card load and memory on Windows for any card maker, from the counters Task Manager uses."""
import ctypes
import ctypes.wintypes as wintypes
import re


class WindowsGpuCounters:
    """Keep one PDH query open; call read() about once a second (the first call has no load yet)."""
    def __init__(self):
        self._query = None
        self._engine = None
        self._memory = None
        self._failed = False
        self._identity = None

    def _open(self):
        pdh = ctypes.WinDLL("pdh")
        # Define function prototypes
        pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        pdh.PdhOpenQueryW.restype = wintypes.DWORD
        pdh.PdhAddEnglishCounterW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        pdh.PdhAddEnglishCounterW.restype = wintypes.DWORD
        pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
        pdh.PdhCollectQueryData.restype = wintypes.DWORD

        query = wintypes.HANDLE()
        engine = wintypes.HANDLE()
        memory = wintypes.HANDLE()

        # Open query
        if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != 0:
            self._failed = True
            return
        # Add engine counter
        if pdh.PdhAddEnglishCounterW(query,
                                     r"\GPU Engine(*engtype_3D)\Utilization Percentage",
                                     0,
                                     ctypes.byref(engine)) != 0:
            self._failed = True
            return
        # Add memory counter
        if pdh.PdhAddEnglishCounterW(query,
                                     r"\GPU Adapter Memory(*)\Dedicated Usage",
                                     0,
                                     ctypes.byref(memory)) != 0:
            self._failed = True
            return
        # Collect initial data
        if pdh.PdhCollectQueryData(query) != 0:
            self._failed = True
            return

        self._query = query
        self._engine = engine
        self._memory = memory

    def _counter_values(self, counter):
        """{instance name: value} via PdhGetFormattedCounterArrayW"""
        pdh = ctypes.WinDLL("pdh")
        PDH_FMT_DOUBLE = 0x00000200
        PDH_MORE_DATA = 0x800007D2

        pdh.PdhGetFormattedCounterArrayW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p
        ]
        pdh.PdhGetFormattedCounterArrayW.restype = wintypes.DWORD

        size = wintypes.DWORD()
        count = wintypes.DWORD()

        # First call to get buffer size
        ret = pdh.PdhGetFormattedCounterArrayW(counter,
                                                PDH_FMT_DOUBLE,
                                                ctypes.byref(size),
                                                ctypes.byref(count),
                                                None)
        if ret != PDH_MORE_DATA:
            return {}

        # Allocate buffer
        buffer = ctypes.create_string_buffer(size.value)
        ret = pdh.PdhGetFormattedCounterArrayW(counter,
                                                PDH_FMT_DOUBLE,
                                                ctypes.byref(size),
                                                ctypes.byref(count),
                                                ctypes.byref(buffer))
        if ret != 0:
            return {}

        # Define structures
        class PDH_FMT_COUNTERVALUE(ctypes.Structure):
            class _Value(ctypes.Union):
                _fields_ = [
                    ("longValue", ctypes.c_long),
                    ("doubleValue", ctypes.c_double),
                    ("largeValue", ctypes.c_longlong),
                    ("AnsiStringValue", ctypes.c_char_p),
                    ("WideStringValue", ctypes.c_wchar_p)
                ]
            _anonymous_ = ("value",)
            _fields_ = [
                ("CStatus", wintypes.DWORD),
                ("value", _Value)
            ]

        class PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
            _fields_ = [
                ("szName", ctypes.c_wchar_p),
                ("FmtValue", PDH_FMT_COUNTERVALUE)
            ]

        # Cast buffer to array of items
        array_type = PDH_FMT_COUNTERVALUE_ITEM_W * count.value
        items = ctypes.cast(buffer, ctypes.POINTER(array_type)).contents

        result = {}
        for item in items:
            if item.FmtValue.CStatus == 0:
                result[item.szName] = item.FmtValue.doubleValue
        return result

    @staticmethod
    def _luid(instance):
        match = re.search(r"luid_0x[0-9a-fA-F]+_0x[0-9a-fA-F]+", instance, re.IGNORECASE)
        return match.group(0) if match else ""

    @staticmethod
    def adapter_identity():
        """(name, dedicated memory bytes) of the card with the most memory, from the registry."""
        try:
            import winreg
            base_key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            )
            best_name = ""
            best_mem = None
            i = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(base_key, i)
                except OSError:
                    break
                i += 1
                if not re.fullmatch(r"\d{4}", subkey_name):
                    continue
                try:
                    subkey = winreg.OpenKey(base_key, subkey_name)
                    name, _ = winreg.QueryValueEx(subkey, "DriverDesc")
                    if "Microsoft Basic" in name:
                        continue
                    try:
                        mem_val, mem_type = winreg.QueryValueEx(subkey, "HardwareInformation.qwMemorySize")
                    except FileNotFoundError:
                        mem_val, mem_type = winreg.QueryValueEx(subkey, "HardwareInformation.MemorySize")
                    if mem_type == winreg.REG_BINARY:
                        memory = int.from_bytes(mem_val, "little")
                    elif mem_type in (winreg.REG_QWORD, winreg.REG_DWORD):
                        memory = int(mem_val)
                    else:
                        continue
                    if best_mem is None or memory > best_mem:
                        best_mem = memory
                        best_name = name
                except OSError:
                    continue
            return (best_name, best_mem)
        except (OSError, ImportError):
            return ("", None)

    def read(self):
        """{"name", "vendor", "driver", "vram_total", "vram_used", "busy", "temperature", "temperature_label"} or None."""
        try:
            if self._failed:
                return None
            if self._query is None:
                self._open()
                if self._failed:
                    return None
            pdh = ctypes.WinDLL("pdh")
            pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
            pdh.PdhCollectQueryData.restype = wintypes.DWORD
            if pdh.PdhCollectQueryData(self._query) != 0:
                return None

            busy_by_luid = {}
            used_by_luid = {}

            engine_vals = self._counter_values(self._engine)
            for instance, val in engine_vals.items():
                luid = self._luid(instance)
                if luid:
                    busy_by_luid[luid] = busy_by_luid.get(luid, 0) + val

            mem_vals = self._counter_values(self._memory)
            for instance, val in mem_vals.items():
                luid = self._luid(instance)
                if luid:
                    used_by_luid[luid] = max(used_by_luid.get(luid, 0), int(val))

            busy = None
            if busy_by_luid:
                busy = min(100.0, max(busy_by_luid.values()))
            vram_used = None
            if used_by_luid:
                vram_used = max(used_by_luid.values())

            if self._identity is None:
                self._identity = self.adapter_identity()
            name, total = self._identity

            lower_name = name.lower()
            if "amd" in lower_name or "radeon" in lower_name:
                vendor = "AMD"
            elif "nvidia" in lower_name:
                vendor = "NVIDIA"
            elif "intel" in lower_name:
                vendor = "Intel"
            else:
                vendor = "Unknown"

            return {
                "name": name or "Graphics card",
                "vendor": vendor,
                "driver": "Windows",
                "vram_total": total,
                "vram_used": vram_used,
                "busy": busy,
                "temperature": None,
                "temperature_label": "Windows doesn't report this card's temperature"
            }
        except (OSError, ValueError, AttributeError, TypeError):
            return None

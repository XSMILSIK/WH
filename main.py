import ctypes
import sys
import time
import tkinter as tk

try:
    import pymem
except ImportError:
    print("pip install pymem")
    sys.exit(1)

PROCESS_NAME = "cs2.exe"

OFFSETS = {
    "dwEntityList": 0x1A26C00,
    "dwLocalPlayerPawn": 0x173A6E8,
    "dwViewMatrix": 0x1A0F1D0,
}

ENT = {
    "m_iHealth": 0x344,
    "m_iTeamNum": 0x3E3,
    "m_lifeState": 0x338,
    "m_pGameSceneNode": 0x328,
    "m_vecAbsOrigin": 0xDC,
}

SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
COLOR_ENEMY = "#00FF00"
COLOR_TEAM = "#FF0000"


class ViewMatrix:
    def __init__(self, data):
        self.m = data

    def world_to_screen(self, x, y, z):
        m = self.m
        w = m[12] * x + m[13] * y + m[14] * z + m[15]
        if w < 0.01:
            return None
        sx = (m[0] * x + m[1] * y + m[2] * z + m[3]) / w
        sy = (m[4] * x + m[5] * y + m[6] * z + m[7]) / w
        px = (sx + 1.0) * 0.5 * SCREEN_WIDTH
        py = (1.0 - sy) * 0.5 * SCREEN_HEIGHT
        return px, py


def read_matrix(pm, base):
    try:
        raw = pm.read_bytes(base + OFFSETS["dwViewMatrix"], 64)
        vals = []
        for i in range(0, 64, 4):
            vals.append(ctypes.c_float.from_buffer_copy(raw[i:i + 4]).value)
        return ViewMatrix(vals)
    except Exception:
        return None


def read_entities(pm, base, local_pawn):
    result = []
    try:
        list_ptr = pm.read_longlong(base + OFFSETS["dwEntityList"])
    except Exception:
        return result
    if not list_ptr:
        return result
    for i in range(1, 65):
        try:
            chunk = pm.read_longlong(list_ptr + 8 * (i >> 9) + 0x10)
            if not chunk:
                continue
            pawn = pm.read_longlong(chunk + 0x78 * (i & 0x1FF))
            if not pawn or pawn == local_pawn:
                continue
            health = pm.read_int(pawn + ENT["m_iHealth"])
            team = pm.read_int(pawn + ENT["m_iTeamNum"])
            life = pm.read_uchar(pawn + ENT["m_lifeState"])
            if health <= 0 or health > 100 or life != 0:
                continue
            scene = pm.read_longlong(pawn + ENT["m_pGameSceneNode"])
            if not scene:
                continue
            raw = pm.read_bytes(scene + ENT["m_vecAbsOrigin"], 12)
            ox = ctypes.c_float.from_buffer_copy(raw[0:4]).value
            oy = ctypes.c_float.from_buffer_copy(raw[4:8]).value
            oz = ctypes.c_float.from_buffer_copy(raw[8:12]).value
            result.append({"pos": (ox, oy, oz), "health": health, "team": team})
        except Exception:
            continue
    return result


class Overlay:
    def __init__(self, root):
        self.root = root
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", "black")
        self.root.overrideredirect(True)
        self.root.geometry(f"{SCREEN_WIDTH}x{SCREEN_HEIGHT}+0+0")
        self.canvas = tk.Canvas(root, bg="black", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

    def draw(self, boxes):
        self.canvas.delete("all")
        for x, y, w, h, color in boxes:
            self.canvas.create_rectangle(x, y, x + w, y + h, outline=color, width=2)
        self.root.update_idletasks()


def main():
    try:
        pm = pymem.Pymem(PROCESS_NAME)
    except Exception:
        print("CS2 not running")
        return
    try:
        module = pymem.process.module_from_name(pm.process_handle, PROCESS_NAME)
        base = module.lpBaseOfDll
    except Exception:
        print("module not found")
        return

    root = tk.Tk()
    overlay = Overlay(root)

    def tick():
        boxes = []
        try:
            local_pawn = pm.read_longlong(base + OFFSETS["dwLocalPlayerPawn"])
            if local_pawn:
                local_team = pm.read_int(local_pawn + ENT["m_iTeamNum"])
                vm = read_matrix(pm, base)
                if vm:
                    for ent in read_entities(pm, base, local_pawn):
                        ox, oy, oz = ent["pos"]
                        head = vm.world_to_screen(ox, oy, oz + 72)
                        feet = vm.world_to_screen(ox, oy, oz)
                        if head and feet:
                            x1, y1 = head
                            x2, y2 = feet
                            w = abs(x2 - x1) + 40
                            h = abs(y2 - y1)
                            color = COLOR_ENEMY if ent["team"] != local_team else COLOR_TEAM
                            boxes.append((x1 - w / 2, y1, w, h, color))
        except Exception:
            pass
        overlay.draw(boxes)
        root.after(16, tick)

    tick()
    root.mainloop()


if __name__ == "__main__":
    main()
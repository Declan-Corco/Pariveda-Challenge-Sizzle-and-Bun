# PyInstaller recipe for "Sizzle and Bun.exe", a single file with everything inside. Run Build\build.bat.
#
# The game finds its files relative to its own code, so the build keeps the same shape inside the EXE:
#   - the client's data files (menu.csv, menu layouts, each game's levels, pictures and sounds) sit at the same
#     relative spots as next to the code (data/, menus/layouts/, games/<game>/)
#   - Assets/ is packed in too; while the EXE runs, the engine looks for it in the folder the EXE unpacks into
#     (see PROJECT_DIR in Engine/engine.py)
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

BUILD = os.path.abspath(SPECPATH)
ROOT = os.path.dirname(BUILD)                       # Source Code/Client
CLIENT = os.path.join(ROOT, "Client")
ENGINE = os.path.join(ROOT, "Engine")
ASSETS = os.path.join(ROOT, "Assets")
# So the module lists below can find the Engine package and its plain top-level modules
sys.path[0:0] = [ROOT, ENGINE, CLIENT]

# Assets the game doesn't need at run time: Blender source files, empty folders, and caches it rebuilds itself
SKIPPED_ASSETS = ["Blender", "New Folder", "_generated"]


# Every file under `folder` except code (and the skipped folders), each kept at its place under `inside`
def files_in(folder, inside, skipped):
    found = []
    for current, subfolders, files in os.walk(folder):
        subfolders[:] = [name for name in subfolders if name not in skipped and name != "__pycache__"]
        for name in files:
            if name.endswith((".py", ".pyc")):
                continue
            relative = os.path.relpath(current, folder)
            found.append((os.path.join(current, name), os.path.normpath(os.path.join(inside, relative))))
    return found


datas = files_in(CLIENT, ".", []) + files_in(ASSETS, "Assets", SKIPPED_ASSETS) + collect_data_files("trimesh")

# The engine is imported both as the Engine package and as plain top-level modules (ui, effects, scenes...),
# and actors are found by scanning their package at run time, so all of those are listed explicitly
hidden = (collect_submodules("Engine") + collect_submodules("actors") + collect_submodules("glcontext")
          + ["panda3d.core", "panda3d.bullet"])

# Pulled in by trimesh's optional extras but never used by the game; leaving them out makes the EXE smaller
# and quicker to start
excluded = ["tkinter", "pandas", "Cython", "lxml", "matplotlib", "IPython", "pytest", "notebook", "jinja2"]

a = Analysis(
    [os.path.join(CLIENT, "app.py")],
    pathex=[ROOT, ENGINE, CLIENT],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    excludes=excluded,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Sizzle and Bun",
    icon=os.path.join(BUILD, "icon.ico"),
    console=False,
)

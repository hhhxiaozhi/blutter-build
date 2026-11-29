#!/usr/bin/env python3
# v8: MSVC explicit + correct blutter cmake cwd + compat macros
import sys, os, shutil, subprocess, glob

sys.path.insert(0, '.')

DART_VERSION = '3.13.1'
SNAPSHOT_HASH = '0451907c2eaa8467e848c0067bfe8ed4'
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))

print(f'Dart: {DART_VERSION}, Snapshot: {SNAPSHOT_HASH}')

# ============ [1] Checkout Dart SDK ============
from dartvm_fetch_build import checkout_dart, DartLibInfo

info = DartLibInfo(
    version=DART_VERSION,
    os_name='android',
    arch='arm64',
    has_compressed_ptrs=True,
    snapshot_hash=SNAPSHOT_HASH
)

clonedir = checkout_dart(info)
print(f'Dart SDK at: {clonedir}')

# ==== interface param patch ====
r = subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, 'post_checkout_patch.py'), clonedir],
                   capture_output=True, text=True, timeout=60)
print(r.stdout)
if r.returncode != 0:
    print('!! post_checkout_patch failed')
    print(r.stderr[:500])
    sys.exit(1)

# ============ [2] C++ standard ============
run_clang_tidy = os.path.join(clonedir, 'runtime', 'tools', 'run_clang_tidy.dart')
cpp_std = '17'
if os.path.exists(run_clang_tidy):
    content = open(run_clang_tidy, 'r').read()
    pos = content.find('-std=c++')
    if pos != -1:
        cpp_std = content[pos+8:pos+10]
print(f'C++ std: {cpp_std}')

# ============ [3] CMakeLists.txt from template ============
CMAKE_TEMPLATE = os.path.join(SCRIPT_DIR, 'scripts', 'CMakeLists.txt')
tpl_code = open(CMAKE_TEMPLATE, 'r').read()
with open(os.path.join(clonedir, 'CMakeLists.txt'), 'w') as f:
    f.write(tpl_code.replace('VERSION_PLACE_HOLDER', info.version).replace('CXX_STD_PLACE_HOLDER', cpp_std))
print(f'CMakeLists.txt written (cpp{cpp_std})')

# ============ [4] Config.cmake.in ============
with open(os.path.join(clonedir, 'Config.cmake.in'), 'w') as f:
    f.write('@PACKAGE_INIT@\n\n')
    f.write('include ( "${CMAKE_CURRENT_LIST_DIR}/dartvmTarget.cmake" )\n\n')

# ============ [5] sourcelist.cmake ============
CREATE_SRCLIST = os.path.join(SCRIPT_DIR, 'scripts', 'dartvm_create_srclist.py')
subprocess.run([sys.executable, CREATE_SRCLIST, clonedir], check=True)
sl = os.path.join(clonedir, 'sourcelist.cmake')
if not os.path.exists(sl):
    print('!! sourcelist.cmake not found')
    sys.exit(1)
print(f'sourcelist.cmake: {os.path.getsize(sl)} bytes')

# ============ [6] Compiler detection ============
ICU_DIR = os.path.join(SCRIPT_DIR, 'external', 'icu-windows')
if not os.path.isdir(ICU_DIR):
    subprocess.run([sys.executable, 'scripts/init_env_win.py'], cwd=SCRIPT_DIR)
if not os.path.isdir(ICU_DIR):
    print('!! ICU missing')
    sys.exit(1)
icu_abs = os.path.normpath(ICU_DIR).replace('\\', '/')
print(f'ICU: {icu_abs}')

cl_path = shutil.which('cl')
if cl_path:
    print(f'MSVC: {cl_path}')
    COMPILER = ['-DCMAKE_C_COMPILER=cl', '-DCMAKE_CXX_COMPILER=cl']
else:
    gcc = shutil.which('g++') or shutil.which('c++')
    print(f'!! No MSVC found, falling back to {gcc}')
    COMPILER = []

# ============ [7] cmake + ninja Dart VM ============
BUILD_DIR = os.path.join(SCRIPT_DIR, 'build', info.lib_name)
os.makedirs(BUILD_DIR, exist_ok=True)

cmake_args = [
    'cmake', '-GNinja',
    '-B', os.path.normpath(BUILD_DIR).replace('\\', '/'),
] + COMPILER + [
    f'-DTARGET_OS={info.os_name}',
    f'-DTARGET_ARCH={info.arch}',
    f'-DCOMPRESSED_PTRS={1 if info.has_compressed_ptrs else 0}',
    '-DCMAKE_BUILD_TYPE=Release',
    f'-DICU_ROOT={icu_abs}',
]

print(f'cmake: {cmake_args}')
r = subprocess.run(cmake_args, cwd=clonedir)
if r.returncode != 0:
    print('!! Dart VM cmake failed')
    sys.exit(1)
print('Dart VM cmake OK')

r = subprocess.run(['ninja'], cwd=BUILD_DIR)
if r.returncode != 0:
    print('!! Dart VM ninja failed')
    sys.exit(1)
print('Dart VM built')

r = subprocess.run(['cmake', '--install', '.'], cwd=BUILD_DIR)
if r.returncode != 0:
    print('!! cmake install failed')
    sys.exit(1)
print('Dart VM installed to packages/')

# Verify package lib
if os.name == 'nt':
    pkg_lib = os.path.join(SCRIPT_DIR, 'packages', 'lib', info.lib_name + '.lib')
else:
    pkg_lib = os.path.join(SCRIPT_DIR, 'packages', 'lib', 'lib' + info.lib_name + '.a')
if not os.path.exists(pkg_lib):
    for f in glob.glob(os.path.join(SCRIPT_DIR, 'packages', '**/*.lib'), recursive=True):
        pkg_lib = f; break
    for f in glob.glob(os.path.join(SCRIPT_DIR, 'packages', '**/*.a'), recursive=True):
        pkg_lib = f; break
print(f'package lib: {pkg_lib} ({os.path.getsize(pkg_lib) if os.path.exists(pkg_lib) else "MISSING"} bytes)')

# ============ [8] compat macros ============
try:
    from blutter import find_compat_macro
    compat_macros = find_compat_macro(info.version, True)
    print(f'compat macros: {compat_macros}')
except Exception as e:
    print(f'find_compat_macro error: {e}')
    compat_macros = []

# ============ [9] cmake + ninja blutter main ============
blutter_src = os.path.join(SCRIPT_DIR, 'blutter')
blutter_build = os.path.join(SCRIPT_DIR, 'build', 'blutter_main')
os.makedirs(blutter_build, exist_ok=True)

cmake_args2 = [
    'cmake', '-GNinja',
    '-B', os.path.normpath(blutter_build).replace('\\', '/'),
] + COMPILER + [
    f'-DDARTLIB={info.lib_name}',
    '-DNAME_SUFFIX=',
    '-DCMAKE_BUILD_TYPE=Release',
    f'-DICU_ROOT={icu_abs}',
    '-DNO_CODE_ANALYSIS=1',
] + compat_macros

print(f'blutter cmake: {cmake_args2}')
r = subprocess.run(cmake_args2, cwd=blutter_src)
if r.returncode != 0:
    print('!! blutter cmake failed')
    sys.exit(1)
print('blutter cmake OK')

r = subprocess.run(['ninja'], cwd=blutter_build)
if r.returncode != 0:
    print('!! blutter ninja failed')
    sys.exit(1)
print('blutter built')

# ============ [10] install to bin/ ============
r = subprocess.run(['cmake', '--install', '.'], cwd=blutter_build)
if r.returncode != 0:
    print('cmake install blutter failed, doing manual copy')
    for f in os.listdir(blutter_build):
        if f.endswith('.exe'):
            shutil.copy2(os.path.join(blutter_build, f), os.path.join(BIN_DIR, f))

BIN_DIR = os.path.join(SCRIPT_DIR, 'bin')
os.makedirs(BIN_DIR, exist_ok=True)

# DLLs
CAPSTONE_DIR = os.path.join(SCRIPT_DIR, 'external', 'capstone')
for dll_dir in [CAPSTONE_DIR, os.path.join(ICU_DIR, 'bin64'), os.path.join(ICU_DIR, 'lib64')]:
    if os.path.isdir(dll_dir):
        for f in os.listdir(dll_dir):
            if f.endswith('.dll'):
                dst = os.path.join(BIN_DIR, f)
                if not os.path.exists(dst):
                    shutil.copy2(os.path.join(dll_dir, f), dst)

print(f'\nDONE - bin/ contents:')
for f in sorted(os.listdir(BIN_DIR)):
    print(f'  {f} ({os.path.getsize(os.path.join(BIN_DIR, f))} bytes)')

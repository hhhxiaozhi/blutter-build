#!/usr/bin/env python3
# Hardcoded Dart 3.13.1 build - WITH all cmake preparation steps
import sys, os, shutil, subprocess, glob, mmap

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

# ==== interface param name patch (Windows basetyps.h #define interface struct) ====
import re, glob
vm_dir = os.path.join(clonedir, 'runtime', 'vm')
patched = 0
for f in glob.glob(vm_dir + '/**/*.h', recursive=True) + glob.glob(vm_dir + '/**/*.cc', recursive=True):
    try:
        txt2 = open(f, encoding='utf-8', errors='replace').read()
    except:
        continue
    orig = txt2
    txt2 = re.sub(r'(const\s+\w+&\s+)interface', r'interface_cls', txt2)
    txt2 = re.sub(r'(const\s+\w+\*\s+)interface', r'interface_cls', txt2)
    txt2 = re.sub(r'(\w+&\s+)interface\s*=', r'interface_cls =', txt2)
    if txt2 != orig:
        txt2 = re.sub(r'interface(\s*[\.\^,;)])', r'interface_cls', txt2)
    if txt2 != orig:
        open(f, 'w', encoding='utf-8').write(txt2)
        patched += 1
        print(f'  patched: {os.path.basename(f)}')
print(f'interface patch: {patched} files')


# ============ [2] Determine C++ standard ============
run_clang_tidy = os.path.join(clonedir, 'runtime', 'tools', 'run_clang_tidy.dart')
cpp_std = '17'
if os.path.exists(run_clang_tidy):
    content = open(run_clang_tidy, 'r').read()
    pos = content.find('-std=c++')
    if pos != -1:
        cpp_std = content[pos+8:pos+10]
print(f'C++ std: {cpp_std}')

# ============ [3] Create CMakeLists.txt from template ============
CMAKE_TEMPLATE = os.path.join(SCRIPT_DIR, 'scripts', 'CMakeLists.txt')
tpl_code = open(CMAKE_TEMPLATE, 'r').read()

cmakelists_path = os.path.join(clonedir, 'CMakeLists.txt')
with open(cmakelists_path, 'w') as f:
    f.write(tpl_code.replace('VERSION_PLACE_HOLDER', info.version).replace('CXX_STD_PLACE_HOLDER', cpp_std))
print(f'CMakeLists.txt written (cpp{cpp_std})')

# ============ [4] Create Config.cmake.in ============
with open(os.path.join(clonedir, 'Config.cmake.in'), 'w') as f:
    f.write('@PACKAGE_INIT@\n\n')
    f.write('include ( "${CMAKE_CURRENT_LIST_DIR}/dartvmTarget.cmake" )\n\n')
print('Config.cmake.in written')

# ============ [5] Generate sourcelist.cmake ============
CREATE_SRCLIST = os.path.join(SCRIPT_DIR, 'scripts', 'dartvm_create_srclist.py')
r = subprocess.run([sys.executable, CREATE_SRCLIST, clonedir], check=True)
print('sourcelist.cmake generated')

# Verify it exists
sl = os.path.join(clonedir, 'sourcelist.cmake')
if os.path.exists(sl):
    sz = os.path.getsize(sl)
    print(f'  sourcelist.cmake: {sz} bytes')
else:
    print('!! sourcelist.cmake not found')
    sys.exit(1)

# ============ [6] cmake Dart VM ============
BUILD_DIR = os.path.join(SCRIPT_DIR, 'build', info.lib_name)
os.makedirs(BUILD_DIR, exist_ok=True)

ICU_DIR = os.path.join(SCRIPT_DIR, 'external', 'icu-windows')
if not os.path.isdir(ICU_DIR):
    print(f'!! ICU missing, running init_env_win.py...')
    subprocess.run([sys.executable, 'scripts/init_env_win.py'], cwd=SCRIPT_DIR)

if not os.path.isdir(ICU_DIR):
    print(f'!! ICU still missing')
    sys.exit(1)

icu_abs = os.path.normpath(ICU_DIR).replace('\\', '/')
print(f'ICU: {icu_abs}')

cmake_args = [
    'cmake', '-GNinja',
    '-B', os.path.normpath(BUILD_DIR).replace('\\', '/'),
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

# ============ [7] ninja + install ============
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

# ============ [8] Build blutter main program ============
blutter_src = os.path.join(SCRIPT_DIR, 'blutter')
blutter_build = os.path.join(SCRIPT_DIR, 'build', 'blutter_main')
os.makedirs(blutter_build, exist_ok=True)

# CMakeLists.txt for blutter main
# The template already has DARTLIB placeholder
# Check if blutter/CMakeLists.txt already exists from the repo
if not os.path.exists(os.path.join(blutter_src, 'CMakeLists.txt')):
    # Copy the same template (it's shared between Dart VM and blutter)
    shutil.copy(CMAKE_TEMPLATE, os.path.join(blutter_src, 'CMakeLists.txt'))
    print('blutter CMakeLists.txt copied')

# Find packages
pkg_lib = os.path.join(SCRIPT_DIR, 'packages', 'lib', f'lib{info.lib_name}.a')
if not os.path.exists(pkg_lib):
    # Search for the static lib
    for f in glob.glob(os.path.join(SCRIPT_DIR, 'packages', '**/*.a'), recursive=True):
        pkg_lib = f
        print(f'found: {f}')
        break
    for f in glob.glob(os.path.join(SCRIPT_DIR, 'packages', '**/*.lib'), recursive=True):
        pkg_lib = f
        break

print(f'packages lib: {pkg_lib}')

CAPSTONE_DIR = os.path.join(SCRIPT_DIR, 'external', 'capstone')
cap_inc = os.path.join(CAPSTONE_DIR, 'include')
cap_lib = None
for f in glob.glob(os.path.join(CAPSTONE_DIR, '*.lib')) + glob.glob(os.path.join(CAPSTONE_DIR, '**/*.lib'), recursive=True):
    cap_lib = f
    break

cmake_args2 = [
    'cmake', '-GNinja',
    '-B', os.path.normpath(blutter_build).replace('\\', '/'),
    f'-DDARTLIB={info.lib_name}',
    '-DCMAKE_BUILD_TYPE=Release',
    f'-DICU_ROOT={icu_abs}',
]

if cap_lib and os.path.exists(cap_lib):
    cap_lib_f = os.path.normpath(cap_lib).replace('\\', '/')
    cap_inc_f = os.path.normpath(cap_inc).replace('\\', '/')
    cmake_args2.append(f'-DCAPSTONE_INCLUDE_DIRS={cap_inc_f}')
    cmake_args2.append(f'-DCAPSTONE_LIBRARIES={cap_lib_f}')
    print(f'capstone: {cap_lib_f}')

print(f'blutter cmake: {cmake_args2}')
r = subprocess.run(cmake_args2, cwd=SCRIPT_DIR)
if r.returncode != 0:
    print('!! blutter cmake failed')
    sys.exit(1)

r = subprocess.run(['ninja', '-C', os.path.normpath(blutter_build)], cwd=SCRIPT_DIR)
if r.returncode != 0:
    print('!! blutter ninja failed')
    sys.exit(1)
print('blutter built')

# ============ [9] Copy to bin/ ============
BIN_DIR = os.path.join(SCRIPT_DIR, 'bin')
os.makedirs(BIN_DIR, exist_ok=True)

for f in os.listdir(blutter_build):
    if f.endswith('.exe') or f.endswith('.dll') or f.endswith('.lib') or f.endswith('.a'):
        shutil.copy2(os.path.join(blutter_build, f), os.path.join(BIN_DIR, f))
        print(f'copied {f}')

# DLLs
for dll_dir in [CAPSTONE_DIR, os.path.join(ICU_DIR, 'bin64'), os.path.join(ICU_DIR, 'lib64')]:
    if os.path.isdir(dll_dir):
        for f in os.listdir(dll_dir):
            if f.endswith('.dll'):
                shutil.copy2(os.path.join(dll_dir, f), os.path.join(BIN_DIR, f))

print(f'\nDONE - bin/ contents:')
for f in sorted(os.listdir(BIN_DIR)):
    print(f'  {f} ({os.path.getsize(os.path.join(BIN_DIR, f))} bytes)')

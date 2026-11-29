#!/usr/bin/env python3
# Hardcoded Dart 3.13.1 build with ICU fix - replaces broken fetch_and_build call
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

checkout_dart(info)
print('Dart SDK checked out')

# ============ [2] cmake Dart VM with ICU_ROOT ============
SDK_DIR = os.path.join(SCRIPT_DIR, 'dartsdk', 'v' + DART_VERSION)
BUILD_DIR = os.path.join(SCRIPT_DIR, 'build', f'dartvm{DART_VERSION}_android_arm64')
os.makedirs(BUILD_DIR, exist_ok=True)

ICU_DIR = os.path.join(SCRIPT_DIR, 'external', 'icu-windows')
CAPSTONE_DIR = os.path.join(SCRIPT_DIR, 'external', 'capstone')

if not os.path.isdir(ICU_DIR):
    print(f'!! ICU not found at {ICU_DIR}')
    # Try running init_env_win.py first
    subprocess.run([sys.executable, 'scripts/init_env_win.py'], cwd=SCRIPT_DIR)
    if not os.path.isdir(ICU_DIR):
        print('!! ICU still missing after init_env_win')
        sys.exit(1)

icu_abs = os.path.normpath(ICU_DIR).replace('\\', '/')

cmake_args = [
    'cmake', '-GNinja',
    '-B', os.path.normpath(BUILD_DIR).replace('\\', '/'),
    '-DTARGET_OS=android',
    '-DTARGET_ARCH=arm64',
    '-DCOMPRESSED_PTRS=1',
    '-DCMAKE_BUILD_TYPE=Release',
    f'-DICU_ROOT={icu_abs}',
]

print(f'cmake args: {cmake_args}')
r = subprocess.run(cmake_args, cwd=SDK_DIR)
if r.returncode != 0:
    print('!! Dart VM cmake failed')
    sys.exit(1)
print('Dart VM cmake OK')

# ============ [3] ninja build Dart VM ============
r = subprocess.run(['ninja', '-C', os.path.normpath(BUILD_DIR)], cwd=SDK_DIR)
if r.returncode != 0:
    print('!! Dart VM ninja failed')
    sys.exit(1)
print('Dart VM built')

# ============ [4] cmake + ninja blutter main ============
# Find the static lib produced by Dart VM build
lib_name = f'dartvm{DART_VERSION}_android_arm64'
lib_file = os.path.join(BUILD_DIR, f'lib{lib_name}.a')
if not os.path.exists(lib_file):
    # Search for it
    for f in glob.glob(os.path.join(BUILD_DIR, '*.a')) + glob.glob(os.path.join(BUILD_DIR, '*.lib')):
        lib_file = f
        print(f'Found lib: {f}')
        break

if not os.path.exists(lib_file):
    # Maybe it's in a subdirectory
    for f in glob.glob(os.path.join(BUILD_DIR, '**/*.a'), recursive=True):
        lib_file = f
        break
    for f in glob.glob(os.path.join(BUILD_DIR, '**/*.lib'), recursive=True):
        lib_file = f
        break

print(f'Dart VM lib: {lib_file} ({os.path.getsize(lib_file) if os.path.exists(lib_file) else 0} bytes)')

# Copy CMakeLists template for blutter
tpl = os.path.join(SCRIPT_DIR, 'scripts', 'CMakeLists.txt')
blutter_src = os.path.join(SCRIPT_DIR, 'blutter')
blutter_build = os.path.join(SCRIPT_DIR, 'build', 'blutter_main')
os.makedirs(blutter_build, exist_ok=True)

# Copy template with version substitution
tpl_txt = open(tpl, encoding='utf-8').read()
tpl_txt = tpl_txt.replace('VERSION_PLACE_HOLDER', DART_VERSION)
tpl_txt = tpl_txt.replace('CXX_STD_PLACE_HOLDER', '20')
open(os.path.join(blutter_src, 'CMakeLists.txt'), 'w', encoding='utf-8').write(tpl_txt)

# Find packages directory for the Dart lib
pkg_dir = os.path.join(SCRIPT_DIR, 'packages')
os.makedirs(os.path.join(pkg_dir, 'lib'), exist_ok=True)
os.makedirs(os.path.join(pkg_dir, 'include'), exist_ok=True)

# Copy the Dart VM lib to packages
pkg_lib = os.path.join(pkg_dir, 'lib', f'lib{lib_name}.a')
if os.path.exists(lib_file) and not os.path.exists(pkg_lib):
    shutil.copy2(lib_file, pkg_lib)
    print(f'Copied to {pkg_lib}')

cmake_args2 = [
    'cmake', '-GNinja',
    '-B', os.path.normpath(blutter_build).replace('\\', '/'),
    '-DDARTLIB=' + lib_name,
    '-DCMAKE_BUILD_TYPE=Release',
    f'-DICU_ROOT={icu_abs}',
]

# Capstone
cap_inc = os.path.join(CAPSTONE_DIR, 'include')
cap_lib = os.path.join(CAPSTONE_DIR, 'capstone.lib')
if not os.path.exists(cap_lib):
    for f in glob.glob(os.path.join(CAPSTONE_DIR, '**/*.lib'), recursive=True):
        cap_lib = f
        break
    for f in glob.glob(os.path.join(CAPSTONE_DIR, '**/*.a'), recursive=True):
        cap_lib = f
        break

if os.path.exists(cap_lib):
    cmake_args2.append(f'-DCAPSTONE_INCLUDE_DIRS={os.path.normpath(cap_inc).replace(chr(92), "/")}')
    cmake_args2.append(f'-DCAPSTONE_LIBRARIES={os.path.normpath(cap_lib).replace(chr(92), "/")}')
    print(f'capstone: {cap_lib}')
else:
    print('!! capstone lib not found, searching...')
    for root, dirs, files in os.walk(CAPSTONE_DIR):
        for f in files:
            print(f'  {os.path.join(root, f)}')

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

# ============ [5] Copy to bin/ ============
BIN_DIR = os.path.join(SCRIPT_DIR, 'bin')
os.makedirs(BIN_DIR, exist_ok=True)

for f in os.listdir(blutter_build):
    if f.endswith('.exe') or f.endswith('.dll'):
        shutil.copy2(os.path.join(blutter_build, f), os.path.join(BIN_DIR, f))
        print(f'copied {f}')

# DLLs
for dll_dir in [CAPSTONE_DIR, os.path.join(ICU_DIR, 'bin64'), os.path.join(ICU_DIR, 'lib64')]:
    if os.path.isdir(dll_dir):
        for f in os.listdir(dll_dir):
            if f.endswith('.dll'):
                shutil.copy2(os.path.join(dll_dir, f), os.path.join(BIN_DIR, f))

print(f'\nDONE - bin/ contents:')
for f in os.listdir(BIN_DIR):
    print(f'  {f} ({os.path.getsize(os.path.join(BIN_DIR, f))} bytes)')

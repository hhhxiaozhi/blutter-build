#!/usr/bin/env python3
# Hardcode Dart 3.13.1 build - bypasses .so detection
import sys, os, shutil, subprocess

sys.path.insert(0, '.')
from dartvm_fetch_build import DartLibInfo, fetch_and_build

info = DartLibInfo(
    version='3.13.1',
    os_name='android',
    arch='arm64',
    has_compressed_ptrs=True,
    snapshot_hash='0451907c2eaa8467e848c0067bfe8ed4'
)
print('Dart version:', info.version)
print('Snapshot:', info.snapshot_hash)
print('Target:', info.os_name, info.arch)
print('lib_name:', info.lib_name)

fetch_and_build(info)
print('Dart VM built successfully')

# Now build blutter main program
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
BLUTTER_SRC = os.path.join(SCRIPT_DIR, 'blutter')
BLUTTER_BUILD = os.path.join(SCRIPT_DIR, 'build', 'blutter_main')
os.makedirs(BLUTTER_BUILD, exist_ok=True)

# Copy CMakeLists template
tpl = os.path.join(SCRIPT_DIR, 'scripts', 'CMakeLists.txt')
dst_tpl = os.path.join(BLUTTER_SRC, 'CMakeLists.txt')
if os.path.exists(tpl) and not os.path.exists(dst_tpl):
    shutil.copy(tpl, dst_tpl)
    print('CMakeLists copied')

env = os.environ.copy()

# Find capstone and icu
CAPSTONE_DIR = os.path.join(SCRIPT_DIR, 'external', 'capstone')
ICU_DIR = os.path.join(SCRIPT_DIR, 'external', 'icu-windows')

cmake_args = [
    'cmake', '-GNinja',
    '-B', BLUTTER_BUILD,
    '-S', BLUTTER_SRC,
    '-DDARTLIB=' + info.lib_name,
    '-DCMAKE_BUILD_TYPE=Release',
]

if os.path.isdir(CAPSTONE_DIR):
    cap_inc = os.path.join(CAPSTONE_DIR, 'include')
    cap_lib = os.path.join(CAPSTONE_DIR, 'capstone.lib')
    if not os.path.exists(cap_lib):
        cap_lib = os.path.join(CAPSTONE_DIR, 'lib', 'capstone.lib')
    if os.path.exists(cap_lib):
        cmake_args.append('-DCAPSTONE_INCLUDE_DIRS=' + cap_inc)
        cmake_args.append('-DCAPSTONE_LIBRARIES=' + cap_lib)
        print('capstone: ' + cap_lib)
    else:
        # search for it
        for root, dirs, files in os.walk(CAPSTONE_DIR):
            for f in files:
                if f.endswith('.lib') or f.endswith('.a'):
                    print('  found: ' + os.path.join(root, f))

if os.path.isdir(ICU_DIR):
    cmake_args.append('-DICU_ROOT=' + ICU_DIR)
    # Also set specific paths
    icu_inc = os.path.join(ICU_DIR, 'include')
    icu_lib = os.path.join(ICU_DIR, 'lib64', 'icuuc.lib')
    if os.path.exists(icu_lib):
        cmake_args.append('-DICU_INCLUDE_DIR=' + icu_inc)
        cmake_args.append('-DICU_LIBRARY=' + icu_lib)
    print('icu: ' + ICU_DIR)

print()
print('cmake command:')
print('  ' + ' '.join(cmake_args))
print()

r = subprocess.run(cmake_args, cwd=SCRIPT_DIR, env=env)
if r.returncode != 0:
    print('!! cmake failed')
    sys.exit(1)
print('cmake blutter OK')

# ninja build
r = subprocess.run(['ninja', '-C', BLUTTER_BUILD], cwd=SCRIPT_DIR, env=env)
if r.returncode != 0:
    print('!! ninja failed')
    sys.exit(1)
print('blutter built successfully')

# Copy exe and libs to bin/
BIN_DIR = os.path.join(SCRIPT_DIR, 'bin')
os.makedirs(BIN_DIR, exist_ok=True)

for f in os.listdir(BLUTTER_BUILD):
    if f.endswith('.exe'):
        shutil.copy2(os.path.join(BLUTTER_BUILD, f), os.path.join(BIN_DIR, f))
        print('copied ' + f + ' -> bin/')

# Copy DLLs
for dll_dir in [CAPSTONE_DIR, os.path.join(ICU_DIR, 'bin64'), os.path.join(ICU_DIR, 'lib64')]:
    if os.path.isdir(dll_dir):
        for f in os.listdir(dll_dir):
            if f.endswith('.dll'):
                shutil.copy2(os.path.join(dll_dir, f), os.path.join(BIN_DIR, f))
                print('copied ' + f + ' -> bin/')

print()
print('DONE - blutter.exe ready in bin/')
print('Files in bin/:')
for f in os.listdir(BIN_DIR):
    print('  ' + f + ' (' + str(os.path.getsize(os.path.join(BIN_DIR, f))) + ' bytes)')

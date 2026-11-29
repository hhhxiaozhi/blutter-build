#!/usr/bin/env python3
import os

# Fix Dart 3.x symbol name
f = 'extract_dart_info.py'
txt = open(f, encoding='utf-8').read()
old = "dynsym.get_symbol_by_name('_kDartVmSnapshotData')[0]"
new = "(dynsym.get_symbol_by_name('_kDartVmSnapshotData') or dynsym.get_symbol_by_name('_kDartSnapshotData'))[0]"
if old in txt:
    txt = txt.replace(old, new, 1)
    open(f, 'w', encoding='utf-8').write(txt)
    print('PATCHED: symbol name')
else:
    print('symbol already patched or different')

# Fix: remove any bad ICU_ROOT reference if present
f2 = 'dartvm_fetch_build.py'
txt2 = open(f2, encoding='utf-8').read()
if "f'-DICU_ROOT={icu_path}'" in txt2:
    txt2 = txt2.replace("f'-DICU_ROOT={icu_path}', ", "")
    open(f2, 'w', encoding='utf-8').write(txt2)
    print('PATCHED: removed bad ICU_ROOT')

print('All patches done')

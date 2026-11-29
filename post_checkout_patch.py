#!/usr/bin/env python3
# Post-checkout patch: rename "interface" identifiers to "interface_cls"
# Root cause: Windows basetyps.h does #define interface struct
# This MUST run after checkout_dart() and BEFORE cmake

import os, re, glob, sys

def patch_interface_names(clonedir):
    vm_dir = os.path.join(clonedir, 'runtime', 'vm')
    if not os.path.isdir(vm_dir):
        print('!! vm dir not found: ' + vm_dir)
        return 0

    patched = 0
    pattern_files = glob.glob(vm_dir + '/**/*.h', recursive=True) + \
                    glob.glob(vm_dir + '/**/*.cc', recursive=True)

    for f in pattern_files:
        try:
            with open(f, 'r', encoding='utf-8', errors='replace') as fh:
                txt = fh.read()
        except:
            continue

        orig = txt

        # Pattern 1: "const Xxx& interface" as function parameter
        # e.g. "void MarkImplemented(const Class& interface);"
        txt = re.sub(
            r'(const\s+\w+&\s+)interface\b',
            r'\g<1>interface_cls',
            txt
        )

        # Pattern 2: "const Xxx* interface" as function parameter
        txt = re.sub(
            r'(const\s+\w+\*\s+)interface\b',
            r'\g<1>interface_cls',
            txt
        )

        # Pattern 3: "Xxx& interface = Xxx::Handle(zone);" local variable
        txt = re.sub(
            r'(\w+&\s+)interface\s*=',
            r'\g<1>interface_cls =',
            txt
        )

        # Pattern 4: If file was modified, also replace standalone references
        # "interface ^=" / "interface." / "interface," / "interface)" etc
        if txt != orig:
            txt = re.sub(
                r'\binterface\b(\s*[\.\^,;)])',
                r'interface_cls\g<1>',
                txt
            )

        if txt != orig:
            with open(f, 'w', encoding='utf-8') as fh:
                fh.write(txt)
            patched += 1
            print('  patched: ' + os.path.basename(f))

    print('interface patch: ' + str(patched) + ' files')
    return patched

if __name__ == '__main__':
    if len(sys.argv) > 1:
        patch_interface_names(sys.argv[1])
    else:
        print('usage: python post_checkout_patch.py <dart_sdk_dir>')

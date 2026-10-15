import re, os

cogs_path = "cogs"
all_cmds = {}

for fname in sorted(os.listdir(cogs_path)):
    if not fname.endswith(".py") or fname.startswith("__"):
        continue
    with open(os.path.join(cogs_path, fname), encoding="utf-8") as f:
        content = f.read()
    pattern = r'app_commands\.command\(name="([^"]+)",\s*description="([^"]+)"'
    matches = re.findall(pattern, content)
    if matches:
        all_cmds[fname] = matches

# also main.py
with open("main.py", encoding="utf-8") as f:
    content = f.read()
pattern = r'tree\.command\(name="([^"]+)",\s*description="([^"]+)"'
matches = re.findall(pattern, content)
if matches:
    all_cmds["main.py"] = matches

for fname, cmds in all_cmds.items():
    print(f"\n=== {fname} ({len(cmds)} comandos) ===")
    for name, desc in cmds:
        print(f"  /{name}")
        print(f"    {desc}")

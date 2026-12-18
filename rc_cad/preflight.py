from pathlib import Path
import ast

def preflight(root):
    modules = {}
    imports = []
    for path in Path(root).glob("*.py"):
        tree = ast.parse(path.read_bytes(), str(path))
        compile(tree, str(path), "exec")
        names = modules[path.stem] = set()
        for node in tree.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                names.update(t.id for t in node.targets if isinstance(t, ast.Name))
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(a.asname or a.name for a in node.names)
                if getattr(node, "level", 0):
                    imports.extend((node.module, a.name) for a in node.names)
    for module, name in imports + [("runner", "execute")]:
        if module is None and name in modules:
            continue
        if name not in modules.get(module, set()):
            raise ValueError(f"missing local dependency {module}.{name}")

from pathlib import Path

p = Path(__file__).parent / "app" / "templates" / "results.html"
s = p.read_text(encoding="utf-8")
assert "field.value[:20]" not in s
assert "rows[:100]" not in s
assert "field.value is not mapping" in s
assert "loop.index <= 20" in s
assert "loop.index <= 100 and row is mapping" in s
print("v15.1 template hotfix OK")
